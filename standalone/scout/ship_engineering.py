"""Local current-loadout evidence and bounded, explicit target-build import.

No provider calls. Imported builds are never current-ship evidence.
"""
from copy import deepcopy
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from engineer_progress import instant, account
from engineering_catalogue import DATA
from ship_engineering_symbols import ITEM_GROUP, DISPLAY_GROUP
from ship_build_links import read_link,validate_mapped_identity
from ship_build_export import fitted_json, planner_text

MAX_IMPORT = 256 * 1024
MAX_MODULES = 96
MAX_SAVED_BUILDS = 16
MAX_LIBRARY_BYTES = 1024 * 1024
MAX_FLEET = 64
FLEET_PAGE = 16
MAX_FLEET_BYTES = 4 * 1024 * 1024
BUILD_ID = re.compile(r"[a-f0-9]{32}\Z")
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
    return {"hull":hull,"name":label(data.get("ShipName"),hull[:70],70),"rows":rows}

class CurrentShipEngineering:
    def __init__(self):
        self.owner="";self.active=False;self.ship_id=None;self.load_time=None
        self.data=None;self.status="waiting";self.revision=0
        self._export=None
        # A direct Rhino login identifies the vehicle, not the mothership.
        self.srv_login=False;self.srv_id=None;self.srv_dock_at=None
    def invalidate_continuity(self):
        self._export=None
        self.data=None;self.status="review";self.revision+=1
        self.srv_dock_at=None
    def _craft(self,event,when):
        """Apply only a complete, exact journal craft to a verified fitted slot.

        Frontier reports the cumulative blueprint grade/quality, not a
        roll counter. Unknown or conflicting evidence requires a new Loadout.
        """
        if (not self.active or self.status!="ready" or not self.data or when is None
                or self.load_time is None or when<self.load_time or self.ship_id!=self.data["shipId"]):return False
        if "ShipID" in event and (type(event["ShipID"]) is not int or event["ShipID"]!=self.ship_id):return False
        slot=symbol(event.get("Slot"));item=symbol(event.get("Module"))
        row=next((r for r in self.data["rows"] if r["slot"]==slot and r["item"]==item),None)
        if not row or not row["group"] or row["issue"]:return False
        bp=BP.get(symbol(event.get("BlueprintName")));level=event.get("Level");quality=event.get("Quality")
        if not bp or type(level) is not int or not 1<=level<=5 or type(quality) not in (int,float) or not 0<=quality<=1:return False
        same=bp==row["blueprint"]
        if same and (level<row["grade"] or (level==row["grade"] and row["quality"] is not None and quality<row["quality"])):return False
        # A normal roll retains the effect on that same blueprint. A new
        # blueprint cannot inherit a previous effect. Only the documented
        # explicit effect field can confirm a newly installed experimental.
        effect=row["experimental"] if same else None
        if "ApplyExperimentalEffect" in event:
            effect=EX.get(symbol(event["ApplyExperimentalEffect"]))
            if not effect:return False
        if "ExperimentalEffect" in event and symbol(event["ExperimentalEffect"])!=symbol(effect):return False
        eng=engineering_fields({"BlueprintName":bp,"Level":level,"Quality":quality,"ExperimentalEffect":effect},row["group"])
        if eng["issue"]:return False
        if all(row[k]==v for k,v in eng.items()) and when==self.load_time:return True
        row.update(eng);self.load_time=when;self.data["timestamp"]=event["timestamp"];self.revision+=1
        return True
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
            self.srv_login=symbol(event.get("Ship"))=="mev_rhino"
            self.srv_id=None;self.srv_dock_at=None
            if type(sid) is int and 0<sid<2**53:
                if self.srv_login:self.srv_id=sid
                else:self.ship_id=sid
            return
        if self.srv_login and kind in ("DockSRV","LaunchSRV","Embark","Disembark"):
            self.srv_dock_at=None
            if (kind=="DockSRV" and self.active and self.srv_id is not None
                    and type(event.get("ID")) is int and event["ID"]==self.srv_id
                    and symbol(event.get("SRVType"))=="mev_rhino"
                    and when is not None and self.load_time is not None and when>=self.load_time):
                self.srv_dock_at=when
            return
        if kind=="EngineerCraft" and self._craft(event,when):
            # Progress can be known without a complete updated modifier list.
            self._export=None
            return
        if kind in MUTATIONS:
            self.invalidate_continuity()
            if kind in ("ShipyardSwap","ShipyardBuy","ShipyardNew","Died"):
                self.ship_id=None;self.srv_login=False;self.srv_id=None
            if kind=="Shutdown":
                self.active=False;self.srv_login=False;self.srv_id=None
            if when is not None and (self.load_time is None or when>=self.load_time):self.load_time=when
            return
        if kind!="Loadout" or not self.active:return
        sid=event.get("ShipID")
        if (when is None or self.load_time is None or when<self.load_time or type(sid) is not int
                or not 0<sid<2**53 or self.ship_id is not None and sid!=self.ship_id
                or symbol(event.get("Ship"))=="mev_rhino"):
            self.invalidate_continuity();return
        if self.srv_login:
            # Require the same exact Rhino's observed dock followed by
            # its immediate real mothership loadout. A mismatched ID,
            # delayed loadout, gap or vehicle transition cannot bind it.
            if (self.srv_dock_at is None or sid==self.srv_id
                    or not 0<=(when-self.srv_dock_at).total_seconds()<=5):
                self.invalidate_continuity();return
        try:result=loadout(event)
        except (ValueError,TypeError,RecursionError):
            self.invalidate_continuity();return
        self.srv_login=False;self.srv_id=None;self.srv_dock_at=None
        self.ship_id=sid;self.load_time=when;self.revision+=1
        self.data={**result,"shipId":sid,"timestamp":event["timestamp"]}
        self.status="ready"
        self._export=None
        try:
            fitted=fitted_json(event)
            # Identical journal replay must produce an identical snapshot.
            basis=json.dumps([self.revision,sid,event["timestamp"],fitted],separators=(",",":"))
            self._export=(sha256(basis.encode("ascii")).hexdigest()[:32],fitted)
        except (ValueError,TypeError,OverflowError,KeyError):
            # Planner compatibility must never interrupt the journal or HUD.
            pass
    def can_export(self, commander, token):
        source=self._export
        return bool(source and self.status=="ready" and account(commander)==self.owner and source[0]==token)
    def export(self, commander, token, target):
        source=self._export
        if not source or not self.can_export(commander,token):
            raise ValueError("Loadout changed")
        return planner_text(source[1],target)
    def snapshot(self):
        return {"status":self.status,"revision":self.revision,**(deepcopy(self.data) if self.data else {}),
                **({"exportToken":self._export[0]} if self._export else {})}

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
        rows.append({"slot":slot,"item":label(module.get("name"),label(module.get("group"),slot,70),70),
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
    text=text.lstrip("\ufeff").strip()
    link_source=None
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]*://",text):
        link_source,payload,native=read_link(text)
        if native:
            name,hull,records,journal_hull=payload
            # All engineering-intent rows must have distinct provider-verified
            # journal positions and item identities. Otherwise retain the
            # original plan-from-scratch representation, never infer credit.
            exact=bool(journal_hull and records and all(
                journal_slot and journal_item
                for _,_,group,_,issue,journal_slot,journal_item in records)
                and len({r[5] for r in records})==len(records))
            rows=[]
            for slot,item,group,raw,issue,journal_slot,journal_item in records:
                # A known item that does not belong to the recipe family in
                # our qualified catalogue is review-only. The exact symbol
                # is useful for inspection, never authority to price special
                # module variants as an ordinary recipe.
                if journal_item and ITEM_GROUP.get(journal_item)!=group and not issue:
                    issue="Provider item outside the qualified engineering family"
                if exact:
                    slot,item=journal_slot,journal_item
                    group=ITEM_GROUP.get(item)
                # Provider share codes use a generic overcharged weapon ID;
                # Scout's multicannon recipe has the same material costs.
                if group=="multiCannons" and raw.get("BlueprintName")=="weapon_overcharged":
                    raw={**raw,"BlueprintName":"MC_Overcharged"}
                eng=engineering_fields(raw,group)
                if issue:eng["issue"]=issue
                rows.append({"slot":slot,"item":item,"group":group,**eng})
            return {"name":label(name,hull[:70],70),"hull":journal_hull if exact else label(hull,"Unknown hull"),
                    "rows":rows,"source":link_source+" (mapped)" if exact else link_source,"exact":exact}
        text=payload.lstrip("\ufeff")
    try:raw=json.loads(text,object_pairs_hook=unique_object,parse_constant=reject_nonfinite)
    except (ValueError,RecursionError,TypeError) as exc:raise ValueError("Clipboard must contain one supported build link or exported build JSON") from exc
    if isinstance(raw,list):
        if len(raw)!=1:raise ValueError("Export one build at a time")
        raw=raw[0]
    if not isinstance(raw,dict):raise ValueError("Invalid build JSON")
    if isinstance(raw.get("components"),dict):
        result=native_build(raw)
        if link_source:result["source"]=link_source
        return result
    source="Loadout JSON"
    if "data" in raw and "header" in raw:
        header=raw.get("header")
        if not isinstance(header,dict):raise ValueError("Invalid SLEF header")
        source=label(header.get("appName"),"SLEF",40)+" SLEF"
        raw=raw["data"]
    result=loadout(raw)
    return {**result,"source":link_source or source,"exact":True}

def fingerprint(current):
    if not isinstance(current,dict) or current.get("status")!="ready":return None
    return sha256(json.dumps(current,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def historical_fingerprint(value):
    if not isinstance(value,dict) or value.get("status")!="historical":return None
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def compare_build(target,current,use_current,*,historical=False):
    # Historical comparisons are explicitly labeled estimates; the caller must
    # prevent them from creating a credit-bearing wishlist.
    basis=(historical_fingerprint(current) if historical else fingerprint(current)) if use_current else None
    if use_current and not target["exact"]:
        raise ValueError("This build lacks fully verified journal slots/items; uncheck Compare to plan from scratch, or import SLEF JSON.")
    if use_current and (not basis or current.get("hull")!=target["hull"]):
        raise ValueError("Compare requires exact module/slot identities and an observed ship of the same hull")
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
            detail.update(state="complete",note="Last observed target satisfied" if historical else "Observed target already satisfied")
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
            "basis":basis,"historical":bool(use_current and historical),"rows":reviews,"entries":items,
            "ignored":len(target["rows"])-len(reviews)}


def validated_target(value):
    """Revalidate the normalized target before use or persistence.

    Saved targets are intent, never qualified journal evidence. Recheck
    catalogue compatibility and preserve already-excluded rows conservatively.
    """
    if not isinstance(value,dict) or set(value)!={"name","hull","source","exact","rows"}:
        raise ValueError("Invalid saved build")
    exact=value["exact"]
    if type(exact) is not bool:raise ValueError("Invalid saved build type")
    def checked_text(text,limit):
        if not isinstance(text,str) or not text or label(text,limit=limit)!=text:
            raise ValueError("Invalid saved build text")
        return text
    name=checked_text(value["name"],70);source=checked_text(value["source"],45)
    hull=checked_text(value["hull"],110 if exact else 80)
    if exact and source in ("EDSY share link","Coriolis share link","Coriolis JSON"):
        raise ValueError("Native share codes lack exact journal identity")
    if exact and symbol(hull)!=hull:raise ValueError("Invalid ship hull")
    if not exact and source not in ("Coriolis JSON","EDSY share link","Coriolis share link","EDSY import link","Coriolis import link"):
        raise ValueError("Invalid native source")
    rows=value["rows"]
    if not isinstance(rows,list) or len(rows)>MAX_MODULES or (exact and not rows):
        raise ValueError("Invalid saved modules")
    result=[];seen=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"slot","item","group","blueprint","grade","quality","experimental","issue"}:
            raise ValueError("Invalid saved module")
        slot=checked_text(row["slot"],110);item=checked_text(row["item"],110 if exact else 70)
        if slot in seen or (exact and (symbol(slot)!=slot or symbol(item)!=item)) or (not exact and not re.fullmatch(r"[A-Za-z0-9]+",slot)):
            raise ValueError("Invalid saved module identity")
        seen.add(slot)
        group=row["group"]
        if group is not None and (not isinstance(group,str) or not symbol(group)):
            raise ValueError("Invalid saved module group")
        # Exact journal symbols are authoritative for group identity. Native
        # exports retain only the previously recognized family.
        group=ITEM_GROUP.get(item) if exact else group if group in DATA["groups"] else None
        grade=row["grade"];quality=row["quality"];bp=row["blueprint"];effect=row["experimental"];issue=row["issue"]
        if grade is not None and (type(grade) is not int or not 0<=grade<=5):raise ValueError("Invalid saved grade")
        if quality is not None and (type(quality) not in (int,float) or not 0<=quality<=1 or not math.isfinite(quality)):
            raise ValueError("Invalid saved quality")
        for token in (bp,effect):
            if token is not None and not symbol(token):raise ValueError("Invalid saved recipe")
        if issue is not None:checked_text(issue,100)
        if grade==0 and not issue:
            if bp is not None or effect is not None or quality is not None:raise ValueError("Invalid unengineered module")
            fields=engineering_fields(None,group)
        else:
            fields=engineering_fields({"BlueprintName":bp,"Level":grade,"Quality":quality,"ExperimentalEffect":effect},group)
            if issue:fields["issue"]=issue
        result.append({"slot":slot,"item":item,"group":group,**fields})
    if source in ("EDSY share link (mapped)","Coriolis share link (mapped)") and (
            not exact or not validate_mapped_identity(source,hull,result)):
        raise ValueError("Saved share-link mapping is no longer qualified; re-import the original link")
    return {"name":name,"hull":hull,"source":source,"exact":exact,"rows":result}

def library_path(root,owner):
    return Path(root)/("engineering-builds-"+sha256(owner.strip().casefold().encode("utf-8")).hexdigest()+".json")

def validated_library(value):
    if not isinstance(value,dict) or set(value)!={"schema","builds"} or type(value["schema"]) is not int or value["schema"]!=1:
        raise ValueError("Invalid saved build library")
    builds=value["builds"]
    if not isinstance(builds,list) or len(builds)>MAX_SAVED_BUILDS:raise ValueError("Saved build limit")
    seen=set();result=[]
    for build in builds:
        if not isinstance(build,dict) or set(build)!={"id","target"} or not isinstance(build["id"],str) or not BUILD_ID.fullmatch(build["id"]) or build["id"] in seen:
            raise ValueError("Invalid saved build identity")
        seen.add(build["id"]);result.append({"id":build["id"],"target":validated_target(build["target"])})
    return {"schema":1,"builds":result}

def read_library(path):
    try:
        with path.open("rb") as stream:raw=stream.read(MAX_LIBRARY_BYTES+1)
    except FileNotFoundError:return {"schema":1,"builds":[]}
    if len(raw)>MAX_LIBRARY_BYTES:raise ValueError("Saved build library size")
    return validated_library(json.loads(raw,object_pairs_hook=unique_object,parse_constant=reject_nonfinite))

def write_library(path,value,expected):
    checked=validated_library(value)
    raw=json.dumps(checked,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    if len(raw)>MAX_LIBRARY_BYTES:raise ValueError("Saved build library size")
    path.parent.mkdir(parents=True,exist_ok=True);temp=None
    try:
        with NamedTemporaryFile(dir=path.parent,prefix=path.name+".",delete=False) as stream:
            temp=Path(stream.name);stream.write(raw);stream.flush();os.fsync(stream.fileno())
        if read_library(path)!=expected:raise ValueError("Saved build library changed; reopen Engineering")
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():temp.unlink()
    return checked

def fleet_path(root,owner):
    return Path(root)/("engineering-fleet-"+sha256(owner.strip().casefold().encode("utf-8")).hexdigest()+".json")

def validated_fleet_entry(value):
    if not isinstance(value,dict) or set(value)!={"shipId","hull","name","timestamp","rows"}:
        raise ValueError("Invalid fleet observation")
    if type(value["shipId"]) is not int or not 0<value["shipId"]<2**53 or not instant(value["timestamp"]):
        raise ValueError("Invalid fleet observation identity or time")
    target=validated_target({"exact":True,"source":"Loadout JSON",**{k:value[k] for k in ("hull","name","rows")}})
    return {"shipId":value["shipId"],"timestamp":value["timestamp"],**{k:target[k] for k in ("hull","name","rows")}}

def validated_fleet(value):
    if not isinstance(value,dict) or set(value)!={"schema","ships"} or type(value["schema"]) is not int or value["schema"]!=1:
        raise ValueError("Invalid fleet archive")
    if not isinstance(value["ships"],list) or len(value["ships"])>MAX_FLEET:raise ValueError("Invalid fleet size")
    ships=[validated_fleet_entry(x) for x in value["ships"]]
    if len({s["shipId"] for s in ships})!=len(ships):raise ValueError("Duplicate ship identity")
    return {"schema":1,"ships":ships}

def read_fleet(path):
    try:
        with path.open("rb") as stream:raw=stream.read(MAX_FLEET_BYTES+1)
    except FileNotFoundError:return {"schema":1,"ships":[]}
    if len(raw)>MAX_FLEET_BYTES:raise ValueError("Fleet archive too large")
    return validated_fleet(json.loads(raw,object_pairs_hook=unique_object,parse_constant=reject_nonfinite))

def write_fleet(path,value,expected):
    checked=validated_fleet(value)
    raw=json.dumps(checked,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    if len(raw)>MAX_FLEET_BYTES:raise ValueError("Fleet archive too large")
    path.parent.mkdir(parents=True,exist_ok=True);temp=None
    try:
        with NamedTemporaryFile(dir=path.parent,prefix=path.name+".",delete=False) as stream:
            temp=Path(stream.name);stream.write(raw);stream.flush();os.fsync(stream.fileno())
        if read_fleet(path)!=expected:raise ValueError("Fleet archive changed; reopen Engineering")
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():temp.unlink()
    return checked

class FleetArchive:
    """Commander-local last observations, never a ship roster or live evidence."""
    def __init__(self,root):
        self.root=root;self.identity=None;self.data=None;self.error=False;self._last=None
    def sync(self,identity):
        if identity==self.identity:return
        self.identity=identity;self.data=None;self.error=False;self._last=None
        if identity:
            try:self.data=read_fleet(fleet_path(self.root,identity[1]))
            except (OSError,ValueError,TypeError,RecursionError,UnicodeError,OverflowError):self.error=True
    def _write(self,data):
        if self.error or self.data is None or not self.identity:raise ValueError("Fleet archive unavailable")
        try:self.data=write_fleet(fleet_path(self.root,self.identity[1]),data,self.data)
        except (OSError,ValueError,TypeError,RecursionError,UnicodeError,OverflowError):
            self.error=True
            raise ValueError("Fleet archive could not be changed; reopen Engineering")
    def observe(self,current):
        # Caller supplies only a scoped, qualified live snapshot from the
        # journal reader. No planned build or historical record can enter here.
        if self.error or self.data is None or not isinstance(current,dict) or current.get("status")!="ready" or current==self._last:return
        try:
            value=validated_fleet_entry({k:current[k] for k in ("shipId","hull","name","timestamp","rows")})
        except (KeyError,ValueError,TypeError,RecursionError,UnicodeError,OverflowError):return
        self._last=deepcopy(current)
        prior=next((s for s in self.data["ships"] if s["shipId"]==value["shipId"]),None)
        if prior==value or prior and instant(prior["timestamp"])>instant(value["timestamp"]):return
        if prior is None and len(self.data["ships"])>=MAX_FLEET:return
        data=deepcopy(self.data)
        data["ships"]=[s for s in data["ships"] if s["shipId"]!=value["shipId"]]+[value]
        try:self._write(data)
        except ValueError:pass
    def recover(self,values):
        """Merge explicit historical observations, never replacing equal/newer
        live evidence or evicting archived ships. One guarded atomic write."""
        if self.error or self.data is None:raise ValueError("Fleet archive unavailable")
        data=deepcopy(self.data);ships={s["shipId"]:s for s in data["ships"]}
        counts={"added":0,"updated":0,"unchanged":0,"capacitySkipped":0}
        for value in sorted((validated_fleet_entry(v) for v in values),
                            key=lambda v:(instant(v["timestamp"]),v["shipId"]),reverse=True):
            prior=ships.get(value["shipId"])
            if prior is not None and instant(prior["timestamp"])>=instant(value["timestamp"]):
                counts["unchanged"]+=1;continue
            if prior is None and len(ships)>=MAX_FLEET:
                counts["capacitySkipped"]+=1;continue
            ships[value["shipId"]]=value
            counts["updated" if prior is not None else "added"]+=1
        if counts["added"] or counts["updated"]:
            self._write({"schema":1,"ships":list(ships.values())})
        return counts
    def get(self,ship):
        if self.error or self.data is None:return None
        value=next((s for s in self.data["ships"] if s["shipId"]==ship),None)
        # Never give archival evidence status="ready", including for active ships.
        return {"status":"historical",**deepcopy(value)} if value else None
    def remove(self,ship,expected):
        value=self.get(ship)
        if value is None or historical_fingerprint(value)!=expected:raise ValueError("Fleet observation changed")
        data=deepcopy(self.data);data["ships"]=[s for s in data["ships"] if s["shipId"]!=ship]
        self._write(data);self._last=None
    def project(self,page,selected):
        ships=[] if self.error or self.data is None else sorted(self.data["ships"],key=lambda s:(instant(s["timestamp"]),s["shipId"]),reverse=True)
        page=min(page,max(0,(len(ships)-1)//FLEET_PAGE))
        def meta(s):
            return {k:s[k] for k in ("shipId","hull","name","timestamp")}
        selected_value=self.get(selected)
        return {"ships":[meta(s) for s in ships[page*FLEET_PAGE:(page+1)*FLEET_PAGE]],
                "page":page,"total":len(ships),"more":(page+1)*FLEET_PAGE<len(ships),
                "limit":MAX_FLEET,"error":self.error,
                "selected":{**meta(selected_value),"fingerprint":historical_fingerprint(selected_value)} if selected_value else None}
