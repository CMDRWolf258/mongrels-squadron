"""Exact-item Odyssey engineering observations, private to the local planner.

A loadout isn't a complete suit/weapon inventory. Unknown modification lists
are never treated as empty. IDs stay decimal strings across the JS bridge.
"""
import re
from engineer_progress import instant, account
from engineering_catalogue import DATA

MAX_ITEMS=32
SLOTS={"primaryweapon1":"Primary 1","primaryweapon2":"Primary 2","secondaryweapon":"Secondary"}

def slot_key(value):
    return value.lower() if isinstance(value,str) and value.lower() in SLOTS else None

def loadout_name(value):
    return value.strip()[:80] if isinstance(value,str) and value.strip() and not any(ord(c)<32 or ord(c)==127 for c in value) else "Active loadout"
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
        self.owner="";self.active=False;self.start=None;self.rows={};self.selected=None;self.selection_at=None
    def invalidate_continuity(self):
        self.rows={};self.selected=None;self.selection_at=None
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
            if not old:
                self._active_update(event,kind,at,when)
                return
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
        self._active_update(event,kind,at,when)
    def _selected_row(self,event,kind,id_field,name_field,at):
        ident=item_id(event.get(id_field));base,suffix=equipment(event.get(name_field),kind)
        grade=event.get("Class",suffix)
        row=self.rows.get((kind,ident))
        if (not ident or not base or type(grade) is not int or not 1<=grade<=5
                or suffix is not None and suffix!=grade or not row
                or row["at"]!=at or row["state"]=="sold"
                or row["equipment"]!=base or row["grade"]!=grade):
            return None
        return row
    def _active_update(self,event,kind,at,when):
        # The selected membership is independent of the planner's owned-item
        # observations. Creating/editing a different saved build never selects it.
        if kind in ("SuitLoadout","SwitchSuitLoadout"):
            if self.selection_at is not None and when<self.selection_at:
                self.selected=None
                return
            self.selected=None;self.selection_at=when
            suit=item_id(event.get("SuitID"));loadout=item_id(event.get("LoadoutID"))
            modules=event.get("Modules")
            row=self._selected_row(event,"suit","SuitID","SuitName",at)
            if not suit or not loadout or not row or not isinstance(modules,list) or len(modules)>len(SLOTS):
                return
            slots={}
            for module in modules:
                if not isinstance(module,dict):return
                key=slot_key(module.get("SlotName"));wid=item_id(module.get("SuitModuleID"));weapon=self._selected_row(module,"weapon","SuitModuleID","ModuleName",at)
                if not key or key in slots or not wid or wid in slots.values() or not weapon:
                    return
                slots[key]=wid
            self.selected={"id":loadout,"suit":suit,"name":loadout_name(event.get("LoadoutName")),"slots":slots,"at":at}
            return
        if kind=="Died":
            self.selected=None;self.selection_at=when
            return
        selected=self.selected
        if not selected:return
        if kind in ("SellSuit","SellWeapon"):
            suit_sale=kind=="SellSuit"
            ident=item_id(event.get("SuitID" if suit_sale else "SuitModuleID"))
            if (ident==selected["suit"] if suit_sale else ident in selected["slots"].values()):
                self.selected=None;self.selection_at=when
            return
        if kind not in ("LoadoutEquipModule","LoadoutRemoveModule","DeleteSuitLoadout","RenameSuitLoadout","CreateSuitLoadout"):return
        loadout=item_id(event.get("LoadoutID"));suit=item_id(event.get("SuitID"))
        if loadout!=selected["id"]:
            # An unscoped edit of the same suit might modify the selected build.
            if loadout is None and suit in (None,selected["suit"]):self.selected=None;self.selection_at=when
            return
        if when<self.selection_at or suit!=selected["suit"] or kind in ("DeleteSuitLoadout","CreateSuitLoadout"):
            self.selected=None;self.selection_at=when
            return
        self.selection_at=when;selected["at"]=at
        if kind=="RenameSuitLoadout":
            selected["name"]=loadout_name(event.get("LoadoutName",event.get("Loadoutname")))
            return
        key=slot_key(event.get("SlotName"));wid=item_id(event.get("SuitModuleID"))
        slots=selected["slots"]
        if not key or not wid:
            self.selected=None
        elif kind=="LoadoutRemoveModule":
            if slots.get(key)!=wid:self.selected=None
            else:del slots[key]
        else:
            weapon=self._selected_row(event,"weapon","SuitModuleID","ModuleName",at)
            if not weapon or any(k!=key and value==wid for k,value in slots.items()):
                self.selected=None
            else:slots[key]=wid

    def active_loadout(self):
        # Export only presentation labels, never raw owned or loadout IDs.
        selected=self.selected
        if not self.active or selected is None:return None
        rows=[("Suit",self.rows.get(("suit",selected["suit"])))]
        rows.extend((title,self.rows.get(("weapon",selected["slots"][key])))
                    for key,title in SLOTS.items() if key in selected["slots"])
        items=[];at=selected["at"]
        for slot,row in rows:
            if not row or row["state"]=="sold":return None
            spec=DATA["equipment"].get(row["equipment"])
            if not spec:return None
            mods=row["mods"]
            names=None
            if row["state"]=="ready" and mods is not None and all(m in spec["mods"] and m in DATA["modifications"] for m in mods):
                names=[DATA["modifications"][m]["name"] for m in mods]
            items.append({"slot":slot,"name":spec["name"],"grade":row["grade"],"mods":names})
            if instant(row["at"])>instant(at):at=row["at"]
        return {"name":selected["name"],"observedAt":at,"suit":items[0],"weapons":items[1:]}

    def snapshot(self):
        return {"status":"ready" if self.active else "waiting","rows":sorted(self.rows.values(),key=lambda r:(r["kind"],r["equipment"],r["id"]))} if self.active else None
