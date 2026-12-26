"""Owner-local Odyssey inventory. Journal markers qualify sidecars, not vice versa.

ShipLocker snapshots are authoritative; action events only invalidate old stock.
BackpackChange and TransferMicroResources change the backpack after its baseline.
Unknown or conflicting evidence is never treated as a confirmed quantity.
"""
from pathlib import Path
import json
import os
from material_inventory import instant, symbol, count, label
from odyssey_catalogue import CATALOGUE

FIELDS = {"Components":"asset", "Items":"good", "Data":"data", "Consumables":"consumable"}
ALIASES = {**{k.casefold():v for k,v in FIELDS.items()},
           "component":"asset", "item":"good", "consumable":"consumable"}
MAX_ROWS = 384
MAX_FILE = 256*1024
MAX_QUEUE = 1024
LOCKER_ACTIONS = {"BuyMicroResource", "BuyMicroResources", "SellMicroResources",
                  "TradeMicroResources", "UpgradeSuit", "UpgradeWeapon",
                  "ApplySuitMod", "ApplyWeaponMod", "TransferMicroResources"}

def category(value):
    if not isinstance(value,str):return None
    key=value.casefold().strip()
    if key.startswith("$microresource_category_") and key.endswith(";"):
        key=key[len("$microresource_category_"):-1]
    return ALIASES.get(key)

def entry(row,cat=None,positive=False):
    if not isinstance(row,dict):raise ValueError("row")
    key=symbol(row.get("Name"));qty=count(row.get("Count"),positive)
    cat=cat or category(row.get("Category"))
    mission=row.get("MissionID",0)
    if (not key or qty is None or cat not in FIELDS.values()
        or type(mission) is not int or not 0<=mission<2**64):raise ValueError("identity")
    info=CATALOGUE.get(key)
    if info and info[0]!=cat:raise ValueError("catalogue category conflict")
    name=label(row.get("Name_Localised"))
    if not name or name.startswith("$"):name=info[1] if info else key.replace("_"," ").title()
    return (cat,key,mission),qty,name

def complete(event):
    result={}
    for field,cat in FIELDS.items():
        values=event.get(field)
        if not isinstance(values,list) or len(values)>MAX_ROWS:raise ValueError("snapshot")
        for row in values:
            ident,qty,name=entry(row,cat)
            total=result.get(ident,(0,name))[0]+qty
            if count(total) is None:raise ValueError("quantity")
            result[ident]=(total,name)
            if len(result)>MAX_ROWS:raise ValueError("snapshot limit")
    return result

def movements(event):
    kind=event["event"]
    result=[]
    if kind=="BackpackChange":
        if "Added" not in event and "Removed" not in event:raise ValueError("change")
        groups=[(event.get("Added",[]),1),(event.get("Removed",[]),-1)]
    else:
        transfers=event.get("Transfers")
        if not isinstance(transfers,list) or len(transfers)>MAX_ROWS:raise ValueError("transfer")
        groups=[]
        for row in transfers:
            direction=row.get("Direction") if isinstance(row,dict) else None
            if direction not in ("ToBackpack","ToShipLocker","ToLocker"):raise ValueError("direction")
            groups.append(([row],1 if direction=="ToBackpack" else -1))
    for values,sign in groups:
        if not isinstance(values,list) or len(values)>MAX_ROWS:raise ValueError("change limit")
        for row in values:
            ident,qty,name=entry(row,positive=True)
            result.append((ident,sign*qty,name))
            if len(result)>MAX_ROWS:raise ValueError("change limit")
    return result

def apply(rows,changes):
    staged=dict(rows)
    for ident,delta,name in changes:
        total=staged.get(ident,(0,name))[0]+delta
        if count(total) is None:raise ValueError("stock underflow or overflow")
        if total:staged[ident]=(total,name)
        else:staged.pop(ident,None)
        if len(staged)>MAX_ROWS:raise ValueError("stock limit")
    return staged

def sidecar(directory,filename,expected,kinds):
    try:
        with (Path(directory)/filename).open("rb") as stream:
            before=os.fstat(stream.fileno())
            raw=stream.read(MAX_FILE+1)
            after=os.fstat(stream.fileno())
        if (len(raw)>MAX_FILE or len(raw)!=after.st_size
            or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns)):return None
        event=json.loads(raw)
        if (not isinstance(event,dict) or event.get("event") not in kinds
            or instant(event.get("timestamp"))!=instant(expected)):return None
        return complete(event)
    except (OSError,ValueError,TypeError,UnicodeError,RecursionError):return None

class Location:
    def __init__(self):
        self.rows={};self.updated=None;self.status="waiting"
        self.pending=None;self.queued=[];self.marker=None;self.inline=False
        self.last_kind=None;self.last_change=None;self.touched=set()
    def review(self):
        self.pending=None;self.queued=[]
        self.status="review" if self.updated else "waiting"
    def set(self,rows,ts):
        self.rows=rows;self.updated=ts;self.status="ready"
        self.pending=None;self.queued=[]
        self.last_kind=None;self.last_change=None;self.touched=set()
    def observe_full(self,event):
        ts=event["timestamp"];self.marker=ts
        self.inline=any(field in event for field in FIELDS)
        if self.inline:
            try:self.set(complete(event),ts)
            except ValueError:self.review()
        else:
            self.review();self.pending=ts
    def mutate(self,ts):
        # A sidecar marker can be emitted alongside its action in either
        # order within one second. A later action requires fresh evidence.
        if not self.inline and self.marker and instant(self.marker)==instant(ts):
            return
        self.review()
    def change(self,event,changes):
        ts=event["timestamp"];kind=event["event"];keys={x[0] for x in changes}
        if instant(self.last_change)==instant(ts) and self.last_kind!=kind and self.touched&keys:
            # Mixed representations of the same transaction are ambiguous.
            self.review();return
        if instant(self.last_change)!=instant(ts):self.touched=set()
        self.last_kind=kind;self.last_change=ts;self.touched.update(keys)
        if self.pending:
            if sum(len(c) for _,c in self.queued)+len(changes)>MAX_QUEUE or len(self.queued)>=MAX_QUEUE:
                self.review();return
            self.queued.append((ts,changes));return
        if self.status!="ready":return
        try:self.rows=apply(self.rows,changes);self.updated=ts
        except ValueError:self.review()
    def resolve(self,directory,filename,kinds):
        if self.pending is None:return
        rows=sidecar(directory,filename,self.pending,kinds)
        if rows is None:return
        ts=self.pending
        try:
            for stamp,changes in self.queued:
                rows=apply(rows,changes);ts=stamp
        except ValueError:self.review();return
        # Preserve mixed-event detection across polls.
        last=(self.last_kind,self.last_change,self.touched)
        self.set(rows,ts)
        self.last_kind,self.last_change,self.touched=last
    def meta(self):
        return {"status":self.status,"updatedAt":self.updated}

class OdysseyInventory:
    def __init__(self):
        self.reset()
    def reset(self):
        self.owner=None;self.seen=None
        self.locker=Location();self.backpack=Location();self._view=None
    def observe(self,event,commander):
        kind=event.get("event")
        owner=commander.strip().casefold() if isinstance(commander,str) and commander.strip() else None
        if owner!=self.owner or kind=="LoadGame":
            self.reset();self.owner=owner
        if not owner:return
        if kind=="Shutdown":self.reset();return
        if kind=="LoadGame":
            if event.get("OnFoot") is False and instant(event.get("timestamp")):
                self.backpack.set({},event["timestamp"])
            return
        locker_action=kind in LOCKER_ACTIONS
        if kind=="MissionCompleted":
            rewards=event.get("MaterialsReward")
            locker_action=("MicroResourcesReward" in event or
                isinstance(rewards,list) and any(isinstance(r,dict) and category(r.get("Category")) for r in rewards))
        if kind=="EngineerContribution":
            locker_action=str(event.get("Type","")).casefold() in ("microresource","microresources")
        if not locker_action and kind not in ("ShipLocker","Backpack","BackpackMaterials","Resupply","BackpackChange","Embark","Disembark","Died"):
            return
        ts=event.get("timestamp");when=instant(ts);self._view=None
        if when is None or self.seen is not None and when<self.seen:
            self.locker.review();self.backpack.review();return
        self.seen=when
        if kind=="ShipLocker":self.locker.observe_full(event);return
        if kind in ("Backpack","BackpackMaterials","Resupply"):
            self.backpack.observe_full(event);return
        if locker_action:self.locker.mutate(ts)
        if kind in ("TransferMicroResources","BackpackChange"):
            try:self.backpack.change(event,movements(event))
            except ValueError:self.backpack.review()
        if kind=="Embark":
            if event.get("SRV") is False and event.get("Taxi") is False and event.get("Multicrew") is False:
                if self.backpack.rows or self.backpack.status!="ready":self.locker.mutate(ts)
                self.backpack.set({},ts)
                self.backpack.marker=None;self.backpack.inline=True
            else:self.backpack.review()
        if kind=="Disembark":
            if not self.backpack.marker or instant(self.backpack.marker)!=when:
                self.backpack.review()
        if kind=="Died":self.backpack.review()
    def resolve(self,directory):
        pending=(self.locker.pending,self.backpack.pending)
        self.locker.resolve(directory,"ShipLocker.json",("ShipLocker",))
        self.backpack.resolve(directory,"Backpack.json",("Backpack","BackpackMaterials","Resupply"))
        if pending!=(self.locker.pending,self.backpack.pending):self._view=None
    def snapshot(self):
        if self._view is not None:return self._view
        # Mission IDs are private and never exported. Mission-bound stock
        # cannot satisfy a wishlist.
        def aggregate(loc):
            result={}
            for (cat,key,mission),(qty,name) in loc.rows.items():
                free,bound,_=result.get((cat,key),(0,0,name))
                result[(cat,key)]=(free+(qty if not mission else 0),bound+(qty if mission else 0),name)
            return result
        l,b=aggregate(self.locker),aggregate(self.backpack)
        keys=set(l)|set(b)|{(cat,key) for key,(cat,_) in CATALOGUE.items()}
        rows=[]
        if self.locker.updated or self.backpack.updated:
            for cat,key in sorted(keys):
                known=CATALOGUE.get(key)
                name=(l.get((cat,key)) or b.get((cat,key)) or (0,0,known[1]))[2]
                lf,lm,_=l.get((cat,key),(0,0,name));bf,bm,_=b.get((cat,key),(0,0,name))
                rows.append({"key":key,"category":cat,"name":name,
                    "locker":lf if self.locker.updated else None,
                    "backpack":bf if self.backpack.updated else None,
                    "lockerMission":lm if self.locker.updated else None,
                    "backpackMission":bm if self.backpack.updated else None})
        # A pathological payload is withheld rather than exposed partially.
        if len(rows)>MAX_ROWS or any(count(r[k]) is None for r in rows for k in ("locker","backpack","lockerMission","backpackMission") if r[k] is not None):
            self._view={"locker":{"status":"waiting","updatedAt":None},"backpack":{"status":"waiting","updatedAt":None},"rows":[]}
        else:self._view={"locker":self.locker.meta(),"backpack":self.backpack.meta(),"rows":rows}
        return self._view
