"""Exact-item Odyssey engineering observations, private to the local planner.

A loadout isn't a complete suit/weapon inventory. Unknown modification lists
are never treated as empty. IDs stay decimal strings across the JS bridge.
"""
import re
from engineer_progress import instant, account
from engineering_catalogue import DATA

MAX_ITEMS=32
KEY=re.compile(r"[a-z0-9_]{1,100}\Z")

def item_id(value):
    if type(value) is int and 0<value<2**64:return str(value)
    if isinstance(value,str) and re.fullmatch(r"[1-9][0-9]{0,19}",value) and int(value)<2**64:return value
    return None

def equipment(value,kind):
    if not isinstance(value,str):return None,None
    name=value.lower()
    match=re.fullmatch(r"(.+)_class([1-5])",name)
    base=match[1] if match else name
    item=DATA["equipment"].get(base)
    return (base,int(match[2]) if match else None) if item and item["kind"]==kind else (None,None)

def modification_list(value,grade):
    if not isinstance(value,list) or len(value)>grade-1 or any(not isinstance(x,str) or not KEY.fullmatch(x.lower()) for x in value):return None
    mods=sorted(x.lower() for x in value)
    return mods if len(set(mods))==len(mods) else None

def find_row(snapshot,kind,id_):
    if not isinstance(snapshot,dict) or snapshot.get("status")!="ready":return None
    return next((r for r in snapshot["rows"] if r["kind"]==kind and r["id"]==id_),None)

class PersonalEquipment:
    def __init__(self):
        self.owner="";self.active=False;self.start=None;self.rows={}
    def invalidate_continuity(self):
        self.rows={}
    def _put(self,row):
        key=(row["kind"],row["id"]);old=self.rows.get(key)
        when=instant(row["at"])
        if old and when<instant(old["at"]):return
        if old and old["state"]=="sold":return
        # A contradictory full observation at the same time isn't reliable.
        if old and when==instant(old["at"]) and old!=row and row["state"]=="ready" and old["state"]=="ready":
            row={**row,"state":"review","mods":None}
        self.rows[key]=row
        if len(self.rows)>MAX_ITEMS:
            self.rows.pop(min(self.rows,key=lambda k:instant(self.rows[k]["at"])))
    def _full(self,event,kind,id_field,name_field,mod_field,at):
        id_=item_id(event.get(id_field));base,suffix=equipment(event.get(name_field),kind)
        grade=event.get("Class",suffix)
        if not id_ or not base or type(grade) is not int or not 1<=grade<=5 or suffix is not None and suffix!=grade:return
        mods=modification_list(event.get(mod_field),grade)
        self._put({"kind":kind,"id":id_,"equipment":base,"grade":grade,"mods":mods,"at":at,"state":"ready" if mods is not None else "review"})
    def observe(self,event,commander):
        owner=account(commander);kind=event.get("event");at=event.get("timestamp");when=instant(at)
        if owner!=self.owner or kind=="Commander":
            self.__init__();self.owner=owner
        if not owner:return
        if kind=="LoadGame":
            self.invalidate_continuity();self.active=when is not None and account(event.get("Commander"))==owner;self.start=when;return
        if kind=="Shutdown":self.active=False;self.invalidate_continuity();return
        if not self.active or when is None or when<self.start:return
        if kind in ("SuitLoadout","SwitchSuitLoadout","CreateSuitLoadout"):
            self._full(event,"suit","SuitID","SuitName","SuitMods",at)
            for mod in event.get("Modules",[]) if isinstance(event.get("Modules"),list) else []:
                if isinstance(mod,dict):self._full(mod,"weapon","SuitModuleID","ModuleName","WeaponMods",at)
        elif kind=="LoadoutEquipModule":
            self._full(event,"weapon","SuitModuleID","ModuleName","WeaponMods",at)
        elif kind in ("UpgradeSuit","UpgradeWeapon","SellSuit","SellWeapon","ApplySuitMod","ApplyWeaponMod"):
            typ="suit" if kind.endswith("Suit") or kind=="ApplySuitMod" else "weapon"
            id_=item_id(event.get("SuitID" if typ=="suit" else "SuitModuleID"))
            old=self.rows.get((typ,id_))
            if not old:return
            if kind.startswith("Sell"):
                self._put({**old,"state":"sold","at":at})
            elif kind.startswith("Upgrade"):
                base,_=equipment(event.get("Name"),typ);grade=event.get("Class")
                # Class is the upgraded class; Name can still contain the old class.
                if base==old["equipment"] and type(grade) is int and old["grade"]<=grade<=5:
                    self._put({**old,"grade":grade,"at":at})
                else:self._put({**old,"state":"review","mods":None,"at":at})
            else:
                # Only a subsequent full mod list can confirm a modification.
                self._put({**old,"state":"review","mods":None,"at":at})
    def snapshot(self):
        return {"status":"ready" if self.active else "waiting","rows":sorted(self.rows.values(),key=lambda r:(r["kind"],r["equipment"],r["id"]))} if self.active else None
