"""Local current-loadout evidence and bounded, explicit target-build import.

No provider calls. Imported builds are never current-ship evidence.
"""
from copy import deepcopy
from hashlib import sha256
import json
import math
import re
from engineer_progress import instant, account
from engineering_catalogue import DATA
from ship_engineering_symbols import ITEM_GROUP, DISPLAY_GROUP

MAX_IMPORT = 256 * 1024
MAX_MODULES = 96
PAGE = 16
BP = {k.casefold(): k for k in DATA["blueprints"]}
EX = {k.casefold(): k for k in DATA["experimentals"]}
SYMBOL = re.compile(r"[a-z0-9_]+\Z")
MUTATIONS = {"ShipyardSwap","ShipyardBuy","ShipyardNew","ShipyardSell","ShipyardTransfer","Died",
             "ModuleBuy","ModuleSell","ModuleSwap","ModuleStore","ModuleRetrieve","MassModuleStore",
             "EngineerCraft","EngineerLegacyConvert","EngineerApply","EngineerExperimental","Shutdown"}

def symbol(value):
    if not isinstance(value,str) or not 0 < len(value) <= 110: return ""
    value=value.strip().casefold()
    if value.startswith("$") and value.endswith(";"): value=value[1:-1]
    return value if SYMBOL.fullmatch(value) else ""

def label(value,default="",limit=80):
    if not isinstance(value,str): return default
    value=" ".join(value.split())[:limit]
    return value if value and all(ord(c)>=32 and ord(c)!=127 for c in value) else default

def engineering_fields(raw,group):
    """Preserve unsupported work as a visible review row, not a guessed recipe."""
    if raw is None:
        return {"blueprint":None,"grade":0,"quality":None,"experimental":None,"issue":None}
    if not isinstance(raw,dict):
        return {"blueprint":None,"grade":None,"quality":None,"experimental":None,"issue":"Malformed engineering fields"}
    bp=symbol(raw.get("BlueprintName"));grade=raw.get("Level")
    quality=raw.get("Quality");effect=symbol(raw.get("ExperimentalEffect"))
    if type(quality) not in (float,int) or not 0<=quality<=1 or not math.isfinite(quality):quality=None
    if type(grade) is not int or not 1<=grade<=5:grade=None
    canonical=BP.get(bp)
    experimental=EX.get(effect)
    info=DATA["groups"].get(group,{})
    issue=None
    if not info:issue="Unsupported or special module"
    elif not canonical or canonical not in info["blueprints"] or grade is None or str(grade) not in DATA["blueprints"][canonical]["grades"]:
        issue="Blueprint or grade not in catalogue"
    elif raw.get("ExperimentalEffect") not in (None,"") and (not experimental or experimental not in info["experimentals"]):
        issue="Experimental effect not in catalogue"
    return {"blueprint":canonical or bp or None,"grade":grade,"quality":quality,
            "experimental":experimental or effect or None,"issue":issue}

def loadout(data):
    if not isinstance(data,dict):raise ValueError("Invalid ship loadout")
    hull=symbol(data.get("Ship"))
    mods=data.get("Modules")
    if not hull or not isinstance(mods,list) or not 1<=len(mods)<=MAX_MODULES:raise ValueError("Missing or oversized module list")
    rows=[];seen=set()
    for module in mods:
        if not isinstance(module,dict):raise ValueError("Invalid module")
        slot=symbol(module.get("Slot"));item=symbol(module.get("Item"))
        if not slot or not item or slot in seen:raise ValueError("Invalid or duplicate module slot")
        seen.add(slot)
        group=ITEM_GROUP.get(item)
        eng=engineering_fields(module.get("Engineering"),group)
        rows.append({"slot":slot,"item":item,"group":group,**eng})
    return {"hull":hull,"name":label(data.get("ShipName"),hull,70),"rows":rows}

class CurrentShipEngineering:
    def __init__(self):
        self.owner="";self.active=False;self.ship_id=None;self.load_time=None
        self.data=None;self.status="waiting";self.revision=0
    def invalidate_continuity(self):
        self.data=None;self.status="review";self.revision+=1
    def observe(self,event,commander):
        owner=account(commander);kind=event.get("event")
        if owner!=self.owner or kind=="Commander":
            self.__init__();self.owner=owner
        if not owner:return
        when=instant(event.get("timestamp"))
        if kind=="LoadGame":
            self.invalidate_continuity();self.status="waiting"
            self.active=when is not None and account(event.get("Commander"))==owner
            self.load_time=when;self.ship_id=None
            sid=event.get("ShipID")
            if type(sid) is int and 0<sid<2**53:self.ship_id=sid
            return
        if kind in MUTATIONS:
            self.invalidate_continuity()
            if kind in ("ShipyardSwap","ShipyardBuy","ShipyardNew","Died"):self.ship_id=None
            if kind=="Shutdown":self.active=False
            if when is not None and (self.load_time is None or when>=self.load_time):self.load_time=when
            return
        if kind!="Loadout" or not self.active:return
        sid=event.get("ShipID")
        if (when is None or self.load_time is None or when<self.load_time or type(sid) is not int
                or not 0<sid<2**53 or self.ship_id is not None and sid!=self.ship_id):
            self.invalidate_continuity();return
        try:result=loadout(event)
        except (ValueError,TypeError,RecursionError):
            self.invalidate_continuity();return
        self.ship_id=sid;self.load_time=when;self.revision+=1
        self.data={**result,"shipId":sid,"timestamp":event["timestamp"]}
        self.status="ready"
    def snapshot(self):
        return {"status":self.status,"revision":self.revision,**(deepcopy(self.data) if self.data else {})}

def unique_object(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("Duplicate JSON field")
        result[k]=v
    return result

def reject_nonfinite(value):raise ValueError("Nonfinite JSON")

def native_build(value):
    """Coriolis detailed export has no reliable journal-slot/item identity.
    Use explicit FD blueprint and effect identifiers; never subtract current work.
    """
    comp=value.get("components")
    if not isinstance(comp,dict) or not isinstance(comp.get("standard"),dict):raise ValueError("Invalid Coriolis components")
    rows=[]
    core={"bulkheads":"bulkheads","powerPlant":"powerPlants","thrusters":"thrusters","frameShiftDrive":"frameShiftDrives",
          "lifeSupport":"lifeSupports","powerDistributor":"powerDistributors","sensors":"sensors"}
    def add(slot,module,group):
        if module is None or isinstance(module,str):return
        if not isinstance(module,dict):raise ValueError("Invalid Coriolis module")
        bp=module.get("blueprint")
        if not bp and not module.get("modifications"):return
        raw=None
        if isinstance(bp,dict) and bp:
            special=bp.get("special");effect=None
            if isinstance(special,dict) and special.get("id")!=-1:
                effect=special.get("edname") or "unidentified_effect"
            elif special not in (None,{},-1) and not isinstance(special,dict):effect="unidentified_effect"
            raw={"BlueprintName":bp.get("fdname"),"Level":bp.get("grade"),"Quality":bp.get("quality"),"ExperimentalEffect":effect}
        else:raw={}
        eng=engineering_fields(raw,group)
        if not bp:eng["issue"]="Modified stats have no explicit blueprint"
        rows.append({"slot":slot,"item":label(module.get("name"),label(module.get("group"),slot),70),
                     "group":group,**eng})
    for key,group in core.items():
        module=comp["standard"].get(key)
        if isinstance(module,dict) and key=="frameShiftDrive":
            variant=label(module.get("name")).casefold()
            if "sco" in variant:group="frameShiftDrivesSCO"
            elif variant and variant!="frame shift drive":group=None
        if isinstance(module,dict) and key in ("powerPlant","thrusters","powerDistributor"):
            variant=label(module.get("name")).casefold()
            if variant:group=DISPLAY_GROUP.get(variant)
        add(key,module,group)
    for category in ("hardpoints","utility","internal"):
        modules=comp.get(category)
        if not isinstance(modules,list) or len(modules)>MAX_MODULES:raise ValueError("Invalid Coriolis module array")
        for i,module in enumerate(modules,1):
            group=None
            if isinstance(module,dict):
                name=label(module.get("name")).casefold()
                group=DISPLAY_GROUP.get(name) if name else DISPLAY_GROUP.get(label(module.get("group")).casefold())
                # Coriolis labels the ordinary hardpoint family using these variants.
                if not name:
                    group=group or {"multi cannon":"multiCannons","railgun":"railGuns","missile rack":"missiles","torpedo":"torpedoes",
                        "manifest scanner":"manifestScanners","wake scanner":"wakeScanners"}.get(label(module.get("group")).casefold())
            add(category+str(i),module,group)
    if len(rows)>MAX_MODULES:raise ValueError("Oversized Coriolis build")
    return {"name":label(value.get("name"),"Coriolis build",70),"hull":label(value.get("ship"),"Unknown hull"),
            "rows":rows,"source":"Coriolis JSON","exact":False}

def import_build(text):
    if not isinstance(text,str) or len(text)>MAX_IMPORT or len(text.encode("utf-8"))>MAX_IMPORT:
        raise ValueError("Build export exceeds 256 KB")
    try:raw=json.loads(text.lstrip("\ufeff"),object_pairs_hook=unique_object,parse_constant=reject_nonfinite)
    except (ValueError,RecursionError,TypeError) as exc:raise ValueError("Clipboard must contain exported build JSON, not a link") from exc
    if isinstance(raw,list):
        if len(raw)!=1:raise ValueError("Export one build at a time")
        raw=raw[0]
    if not isinstance(raw,dict):raise ValueError("Invalid build JSON")
    if isinstance(raw.get("components"),dict):return native_build(raw)
    source="Loadout JSON"
    if "data" in raw and "header" in raw:
        header=raw.get("header")
        if not isinstance(header,dict):raise ValueError("Invalid SLEF header")
        source=label(header.get("appName"),"SLEF",40)+" SLEF"
        raw=raw["data"]
    result=loadout(raw)
    return {**result,"source":source,"exact":True}

def fingerprint(current):
    if not isinstance(current,dict) or current.get("status")!="ready":return None
    return sha256(json.dumps(current,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def compare_build(target,current,use_current):
    if use_current and (not target["exact"] or not fingerprint(current) or current.get("hull")!=target["hull"]):
        raise ValueError("Compare requires SLEF and an observed current ship of the same hull")
    observed={m["slot"]:m for m in current["rows"]} if use_current else {}
    items=[];reviews=[]
    for row in target["rows"]:
        # Unengineered target modules do not imply undo/removal or planned work.
        if row["grade"]==0 and not row["issue"]:continue
        slot=row["slot"];old=observed.get(slot);bp=row["blueprint"];grade=row["grade"]
        detail={**row,"from":0,"currentGrade":None,"currentQuality":None,"currentEffect":None,"state":"review","note":row["issue"]}
        if row["issue"]:
            reviews.append(detail);continue
        match=old is not None and row["item"]==old["item"] and not old["issue"] and bp==old["blueprint"]
        start=0;effect=row["experimental"]
        if match:
            level=old["grade"]
            detail.update(currentGrade=level,currentQuality=old["quality"],currentEffect=old["experimental"])
            # A partial/unknown grade is not marked finished. Budget full rolls
            # for that grade; prior grades need not be repeated in the game.
            start=min(grade,level if old["quality"]==1 else max(0,level-1))
            if old["experimental"]==effect:effect=None
        detail["from"]=start
        if start==grade and effect is None:
            detail.update(state="complete",note="Observed target already satisfied")
            reviews.append(detail);continue
        notes=[]
        if use_current and not match:notes.append("No exact matching engineering; plan from G0")
        if match and old["quality"]!=1 and old["grade"]<=grade:notes.append("Partial or unverified grade; full remaining-grade roll estimate")
        if row["quality"] is not None and row["quality"]<1:notes.append("Target partial grade estimated as full grade")
        detail.update(state="remaining",note="; ".join(notes) or None)
        entry={"kind":"ship","equipment":row["group"],"label":label(slot+" · "+DATA["groups"][row["group"]]["name"],limit=70),
               "quantity":1,"from":start,"to":grade,"blueprint":bp,"rolls":[g if start<g<=grade else 0 for g in range(1,6)],
               "mods":[effect] if effect else [],"existingSlots":0}
        items.append(entry);reviews.append(detail)
    return {"name":target["name"],"hull":target["hull"],"source":target["source"],"comparison":use_current,
            "basis":fingerprint(current) if use_current else None,"rows":reviews,"entries":items,
            "ignored":len(target["rows"])-len(reviews)}
