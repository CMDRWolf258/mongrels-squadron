"""Private last-known Odyssey equipment observations, never live inventory."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from engineer_progress import instant
from personal_equipment import PersonalEquipment, item_id, equipment, modification_list
from ship_engineering import unique_object, reject_nonfinite
from ship_fleet_history import FleetScan, MODES, scan as scan_journals

LIMIT=128
PAGE=16
MAX_BYTES=256*1024
EVENTS={"SuitLoadout","SwitchSuitLoadout","CreateSuitLoadout","LoadoutEquipModule",
        "UpgradeSuit","UpgradeWeapon","SellSuit","SellWeapon","ApplySuitMod","ApplyWeaponMod"}
ERRORS=(OSError,ValueError,TypeError,RecursionError,UnicodeError,OverflowError)

def key(row):
    return row["kind"],row["id"]

def validated(row):
    if not isinstance(row,dict) or set(row)!={"kind","id","equipment","grade","mods","at","state"}:
        raise ValueError("Invalid gear observation")
    k,id_=key(row);base=row["equipment"];grade=row["grade"];mods=row["mods"];state=row["state"]
    if (k not in ("suit","weapon") or not isinstance(id_,str) or item_id(id_)!=id_
            or not isinstance(base,str) or equipment(base,k)!=(base,None)
            or type(grade) is not int or not 1<=grade<=5 or not instant(row["at"])
            or state not in ("ready","review","sold")
            or mods is not None and modification_list(mods,grade)!=mods
            or state=="ready" and mods is None or state=="review" and mods is not None):
        raise ValueError("Invalid gear observation")
    return deepcopy(row)

def live_rows(snapshot):
    if not isinstance(snapshot,dict) or snapshot.get("status")!="ready" or not isinstance(snapshot.get("rows"),list):return {}
    result={}
    for row in snapshot["rows"]:
        try:value=validated(row)
        except ERRORS:continue
        result[key(value)]=value
    return result

def retain(rows,value):
    prior=rows.get(key(value))
    if prior is not None and instant(prior["at"])>=instant(value["at"]):return False
    rows[key(value)]=value
    if len(rows)>LIMIT:
        del rows[min(rows,key=lambda k:(instant(rows[k]["at"]),k))]
        return True
    return False

class Collector:
    gap=False
    def __init__(self):
        self.tracker=PersonalEquipment();self.rows={};self.eligible=False;self.truncated=False
    def observe(self,commander,event):
        kind=event.get("event")
        if kind=="LoadGame":
            self.eligible=event.get("GameMode") in MODES
        if not self.eligible:return
        self.tracker.observe(event,commander)
        if kind not in EVENTS:return
        observed=live_rows(self.tracker.snapshot())
        # Sales/upgrades can identify an item not loaded in this session.
        # Retain a complete identity/grade if supplied, never invent mods.
        if kind in ("SellSuit","SellWeapon","UpgradeSuit","UpgradeWeapon") and self.tracker.active:
            typ="suit" if kind.endswith("Suit") else "weapon"
            id_=item_id(event.get("SuitID" if typ=="suit" else "SuitModuleID"))
            base,suffix=equipment(event.get("Name"),typ);grade=event.get("Class",suffix)
            if (id_ and base and type(grade) is int and 1<=grade<=5 and (typ,id_) not in observed
                    and (kind.startswith("Upgrade") or suffix is None or grade==suffix)):
                observed[(typ,id_)]={"kind":typ,"id":id_,"equipment":base,"grade":grade,"mods":None,
                                     "at":event["timestamp"],"state":"sold" if kind.startswith("Sell") else "review"}
        for k,value in observed.items():
            old=self.rows.get(k)
            if old and instant(old["at"])==instant(value["at"]):
                # Preserve the tracker's explicit same-time review or sale.
                self.rows[k]=value
            else:self.truncated |= retain(self.rows,value)
    def context(self):
        return (list(self.rows.values()),self.truncated) if self.eligible and not self.gap else None

def scan(directory,active_file,commander,cutoff,**kwargs):
    return scan_journals(directory,active_file,commander,cutoff,collector_factory=Collector,
                         retain=retain,limit_key="gearLimit",**kwargs)

class GearScan(FleetScan):
    scan=staticmethod(scan)

def path_for(root,owner):
    return Path(root)/("engineering-gear-"+sha256(owner.strip().casefold().encode()).hexdigest()+".json")

def fingerprint(row):
    return sha256(json.dumps(row,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def read(path):
    try:
        with path.open("rb") as stream:raw=stream.read(MAX_BYTES+1)
    except FileNotFoundError:return {}
    if len(raw)>MAX_BYTES:raise ValueError("Gear archive too large")
    data=json.loads(raw,object_pairs_hook=unique_object,parse_constant=reject_nonfinite)
    if (not isinstance(data,dict) or set(data)!={"schema","rows"} or type(data["schema"]) is not int
            or data["schema"]!=1 or not isinstance(data["rows"],list) or len(data["rows"])>LIMIT):raise ValueError("Invalid gear archive")
    rows={}
    for r in data["rows"]:
        value=validated(r)
        if key(value) in rows:raise ValueError("Duplicate gear observation")
        rows[key(value)]=value
    return rows

class GearArchive:
    def __init__(self,root):
        self.root=root;self.identity=None;self.rows={};self.error=False
    def sync(self,identity):
        if identity==self.identity:return
        self.identity=identity;self.rows={};self.error=False
        if identity:
            try:self.rows=read(path_for(self.root,identity[1]))
            except ERRORS:self.error=True
    def _write(self,rows):
        if self.error or not self.identity:raise ValueError("Gear archive unavailable")
        path=path_for(self.root,self.identity[1]);temp=None
        try:
            raw=json.dumps({"schema":1,"rows":list(rows.values())},ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
            if len(raw)>MAX_BYTES:raise ValueError("Gear archive size")
            path.parent.mkdir(parents=True,exist_ok=True)
            with NamedTemporaryFile(dir=path.parent,prefix=path.name+".",delete=False) as stream:
                temp=Path(stream.name);stream.write(raw);stream.flush();os.fsync(stream.fileno())
            if read(path)!=self.rows:raise ValueError("Gear archive changed")
            os.replace(temp,path);self.rows=rows
        except ERRORS:
            self.error=True;raise ValueError("Gear archive could not be changed")
        finally:
            if temp is not None and temp.exists():temp.unlink()
    def observe(self,current):
        if self.error or not self.identity:return
        rows=dict(self.rows)
        for k,r in live_rows(current).items():
            old=rows.get(k)
            if old is not None and instant(old["at"])<=instant(r["at"]) or old is None and len(rows)<LIMIT:
                rows[k]=r
        if rows!=self.rows:
            try:self._write(rows)
            except ValueError:pass
    def recover(self,values):
        if self.error or not self.identity:raise ValueError("Gear archive unavailable")
        rows=dict(self.rows);counts={"added":0,"updated":0,"unchanged":0,"capacitySkipped":0}
        for r in sorted(map(validated,values),key=lambda r:(instant(r["at"]),key(r)),reverse=True):
            k=key(r);old=rows.get(k)
            if old and instant(old["at"])>=instant(r["at"]):counts["unchanged"]+=1;continue
            if old is None and len(rows)>=LIMIT:counts["capacitySkipped"]+=1;continue
            rows[k]=r;counts["updated" if old else "added"]+=1
        if rows!=self.rows:self._write(rows)
        return counts
    def remove(self,k,expected,current):
        r=self.rows.get(k)
        if k in live_rows(current) or not r or fingerprint(r)!=expected:raise ValueError("Gear observation changed or is current")
        rows=dict(self.rows);del rows[k];self._write(rows)
    def project(self,page,current):
        live=live_rows(current);rows={} if self.error else dict(self.rows)
        for k,r in live.items():
            if k not in rows or instant(r["at"])>=instant(rows[k]["at"]):rows[k]=r
        values=sorted(rows.values(),key=lambda r:(instant(r["at"]),key(r)),reverse=True)
        page=min(page,max(0,(len(values)-1)//PAGE))
        return {"rows":[{**r,"current":live.get(key(r))==r,
                         "fingerprint":fingerprint(r) if key(r) not in live and key(r) in self.rows else None}
                        for r in values[page*PAGE:(page+1)*PAGE]],"page":page,"total":len(values),
                "more":(page+1)*PAGE<len(values),"saved":0 if self.error else len(self.rows),"limit":LIMIT,"error":self.error}
