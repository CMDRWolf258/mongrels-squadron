"""Private, owner-scoped engineering wishlist and material calculation.

Only typed local planner operations. Itineraries are previews; no game, reporting, provider or navigation writes.
Catalogue choices are validated again in the engine, never trusted from the UI.
"""
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
from tempfile import NamedTemporaryFile
from time import monotonic
from engineering_catalogue import DATA,NOTICE
from engineer_assignment import static_directory,tasks,task_id,engineer_id,assignment_view,MAX_ASSIGNMENTS
from engineer_route import preview as route_preview,context_key as route_context
from engineering_trip import (ActiveTrip,combined_entry_id,combined_plan_id,item_label,work_label,source_detail,
                              MAX_SOURCE_PLANS,MAX_SOURCE_ENTRIES,MAX_TRIP_TASKS,MAX_TRIP_PAGE,PAGE as TRIP_PAGE)
from ship_engineering import (import_build,compare_build,fingerprint,PAGE as SHIP_PAGE,
                              validated_target,library_path,read_library,write_library,MAX_SAVED_BUILDS,
                              FleetArchive,historical_fingerprint)
from ship_fleet_history import FleetScan
from ship_build_export import FORMATS
from personal_equipment_history import GearArchive,GearScan
from fleet_engineering_overview import overview as fleet_overview,observations as fleet_observations,grouped_targets
from engineer_progress import instant
from ship_wishlist_progress import (validate_bindings,bind,effective_plan,reconcile,display_tracking,status as tracking_status,bind_personal,target_key,personal)
from personal_equipment import item_id,find_row
from material_catalogue import CATALOGUE as SHIP_MATERIALS
from odyssey_catalogue import CATALOGUE as ODYSSEY_MATERIALS

MAX_WIRE=4096
MAX_FILE=512*1024
MAX_PLANS=MAX_SOURCE_PLANS
MAX_ENTRIES=MAX_SOURCE_ENTRIES
PAGE_SIZE=40
ID=re.compile(r"[a-f0-9]{32}\Z")
MAX_REVISION=2**53-1
MESSAGE={"create":"Wishlist created","select":"Wishlist selected","rename":"Wishlist renamed",
         "delete":"Wishlist deleted","add":"Upgrade added","edit":"Upgrade updated","remove":"Upgrade removed","assign":"Engineer choice saved","route":"Itinerary preview requested"}

def identifier(v):
    return isinstance(v,str) and ID.fullmatch(v) is not None

def clean(v,limit=70,empty=False):
    if not isinstance(v,str) or len(v)>limit or any(ord(c)<32 or ord(c)==127 for c in v):raise ValueError("text")
    v=v.strip()
    if not v and not empty:raise ValueError("text")
    return v

def number(v,low,high):
    if type(v) is not int or not low<=v<=high:raise ValueError("number")
    return v

def material_name(domain,key):
    info=(SHIP_MATERIALS if domain=="ship" else ODYSSEY_MATERIALS).get(key)
    if info:return info[2] if domain=="ship" else info[1]
    return DATA["fallbackNames"][domain].get(key,key.replace("_"," ").title())

def material_catalogue():
    """Static menu delivered once to the isolated renderer, not the fast frame."""
    return {**{k:DATA[k] for k in ("revision","groups","blueprints","experimentals","equipment","modifications","omittedSpecialBlueprints")},"notice":NOTICE,**static_directory()}

def validate_entry(value):
    if not isinstance(value,dict):raise ValueError("entry")
    fields={"kind","equipment","label","quantity","from","to","blueprint","rolls","mods","existingSlots"}
    if set(value)!=fields:raise ValueError("entry fields")
    kind=value["kind"];equipment=value["equipment"]
    if kind not in ("ship","suit","weapon") or not isinstance(equipment,str):raise ValueError("equipment")
    qty=number(value["quantity"],1,20);name=clean(value["label"],70,True)
    blueprint=value["blueprint"];rolls=value["rolls"];mods=value["mods"]
    if not isinstance(mods,list) or len(mods)>4 or any(not isinstance(m,str) for m in mods) or len(set(mods))!=len(mods):raise ValueError("modifications")
    if not isinstance(rolls,list) or len(rolls)!=5 or any(type(r) is not int or not 0<=r<=30 for r in rolls):raise ValueError("roll counts")
    if kind=="ship":
        group=DATA["groups"].get(equipment)
        if not group or not isinstance(blueprint,str) or blueprint not in group["blueprints"]:raise ValueError("blueprint not offered")
        grades=DATA["blueprints"][blueprint]["grades"]
        start=number(value["from"],0,5);end=number(value["to"],1,max(map(int,grades)))
        if start>end or not all(str(g) in grades and rolls[g-1]>0 for g in range(start+1,end+1)):raise ValueError("grade range")
        if start==end and not mods:raise ValueError("no planned work")
        if len(mods)>1 or any(m not in group["experimentals"] for m in mods):raise ValueError("experimental not offered")
        if value["existingSlots"]!=0 or type(value["existingSlots"]) is not int:raise ValueError("slots")
        # Reset irrelevant roll inputs, preserve only actual planned work.
        rolls=[r if start<g<=end else 0 for g,r in enumerate(rolls,1)]
        slots=0
    else:
        item=DATA["equipment"].get(equipment)
        if not item or item["kind"]!=kind or blueprint!="" or any(rolls):raise ValueError("personal equipment")
        start=number(value["from"],1,5);end=number(value["to"],start,5)
        slots=number(value["existingSlots"],0,start-1)
        if slots+len(mods)>end-1 or any(m not in item["mods"] for m in mods):raise ValueError("modification or slot limit")
        if start==end and not mods:raise ValueError("no planned work")
        if any(str(g) not in item["grades"] for g in range(start+1,end+1)):raise ValueError("missing recipe")
    return {"kind":kind,"equipment":equipment,"label":name,"quantity":qty,"from":start,"to":end,
            "blueprint":blueprint,"rolls":rolls,"mods":list(mods),"existingSlots":slots}

def requirements(entries):
    """Return exact sums for chosen roll assumptions, not inferred rep or upgrades."""
    needed=defaultdict(int);coins=0
    for raw in entries:
        e=validate_entry({k:v for k,v in raw.items() if k!="id"})
        domain="ship" if e["kind"]=="ship" else "odyssey"
        qty=e["quantity"]
        def add(cost,n=1):
            for key,count in cost.items():needed[domain,key]+=count*n*qty
        if domain=="ship":
            recipe=DATA["blueprints"][e["blueprint"]]["grades"]
            for grade in range(e["from"]+1,e["to"]+1):
                cost=recipe[str(grade)];rolls=e["rolls"][grade-1]
                add(cost["materials"],rolls);coins+=cost["merc"]*rolls*qty
            for m in e["mods"]:add(DATA["experimentals"][m]["materials"])
        else:
            recipe=DATA["equipment"][e["equipment"]]["grades"]
            for grade in range(e["from"]+1,e["to"]+1):add(recipe[str(grade)])
            for m in e["mods"]:add(DATA["modifications"][m]["materials"])
    return dict(needed),coins

def coverage(entries,ship,odyssey):
    needed,coins=requirements(entries)
    return coverage_needed(needed,coins,ship,odyssey)

def coverage_needed(needed,coins,ship,odyssey):
    ship=ship if isinstance(ship,dict) else {}
    odyssey=odyssey if isinstance(odyssey,dict) else {}
    ship_ready=ship.get("status")=="ready" and isinstance(ship.get("rows"),list)
    ody_ready=all(isinstance(odyssey.get(k),dict) and odyssey[k].get("status")=="ready" for k in ("locker","backpack")) and isinstance(odyssey.get("rows"),list)
    sm={r["key"]:r.get("count") for r in ship.get("rows",[]) if isinstance(r,dict) and isinstance(r.get("key"),str)} if ship_ready else {}
    om={r["key"]:r for r in odyssey.get("rows",[]) if isinstance(r,dict) and isinstance(r.get("key"),str)} if ody_ready else {}
    rows=[]
    for (domain,key),required in needed.items():
        available=None
        if domain=="ship" and ship_ready:
            n=sm.get(key)
            if type(n) is int and n>=0:available=n
        if domain=="odyssey" and ody_ready:
            r=om.get(key,{})
            a,b=r.get("locker"),r.get("backpack")
            if type(a) is int and type(b) is int and a>=0 and b>=0:available=a+b
        rows.append({"domain":domain,"key":key,"name":material_name(domain,key),"required":required,
                     "owned":available,"missing":None if available is None else max(0,required-available)})
    rows.sort(key=lambda r:(r["missing"] is not None, -(r["missing"] or 0),r["name"].casefold(),r["domain"]))
    return rows,coins

def combined_conflicts(plans,selected):
    slots=defaultdict(list)
    for p in plans:
        if p["id"] not in selected:continue
        for b in p.get("tracking",{}).values():slots[target_key(b)].append(p["id"])
    return [{"ship":ship_id,"slot":slot,"plans":ids} for (ship_id,slot),ids in slots.items() if len(ids)>1]

def personal_review(plan):
    return any(personal(b) and not b["matched"] for b in (plan or {}).get("tracking",{}).values())


def combined_plan(plans,selected):
    """Freeze the selected remaining work, preserving per-wishlist identity."""
    if not selected or set(selected)-{p["id"] for p in plans} or combined_conflicts(plans,selected):
        raise ValueError("Combined selection unavailable or overlapping")
    if any(personal_review(p) for p in plans if p["id"] in selected):raise ValueError("On-foot equipment target needs review")
    names={p["id"]:p["name"] for p in plans if p["id"] in selected}
    out={"id":combined_plan_id(names),"name":"Combined itinerary ("+str(len(names))+" wishlists)",
         "entries":[],"assignments":{},"tracking":{},"sourcePlans":names,"sourceEntries":{}}
    for p in plans:
        if p["id"] not in names:continue
        effective=effective_plan(p)
        for e in effective["entries"]:
            eid=combined_entry_id(p["id"],e["id"])
            if eid in out["sourceEntries"]:raise ValueError("Combined entry identity collision")
            out["sourceEntries"][eid]=[p["id"],e["id"]]
            out["entries"].append({**e,"id":eid})
            if e["id"] in effective["tracking"]:out["tracking"][eid]=effective["tracking"][e["id"]]
            for t in tasks([e]):
                old=task_id(t)
                if old in p.get("assignments",{}):
                    out["assignments"][eid+":"+t["work"]]=p["assignments"][old]
    if not out["entries"]:raise ValueError("No remaining work")
    return out

def combined_route_view(plan,route,token,stale,page,snapshot):
    """Keep a fleet-wide route within the bounded local display frame."""
    work=tasks(plan["entries"]);entries={e["id"]:e for e in plan["entries"]}
    stops=[];ordered=[]
    for index,s in enumerate(route["stops"]):
        stops.append({"index":index,"engineer":s["engineer"],"legLy":s["legLy"],"count":len(s["jobs"])})
        ordered.extend((j,index,flags,None) for j,flags in s["jobs"])
    ordered.extend((j,None,[],"vendor") for j in route["vendors"])
    ordered.extend((j,None,[],reason) for j,reason in route["deferred"])
    included={x[0] for x in ordered}
    # No qualified starting position: retain unscheduled tasks for review,
    # but disallow activation until a complete plan can be generated.
    ordered.extend((j,None,[],"no_position") for j in range(len(work)) if j not in included)
    page=min(page,max(0,(len(ordered)-1)//TRIP_PAGE))
    jobs=[]
    for j,stop,flags,reason in ordered[page*TRIP_PAGE:(page+1)*TRIP_PAGE]:
        t=work[j];e=entries[t["item"]]
        jobs.append({"item":item_label(e),"work":work_label(t,e),"quantity":e["quantity"],"stop":stop,
                     "flags":flags,"reason":reason,**source_detail(plan,e,(snapshot or {}).get("shipEngineering"))})
    return {**{k:route[k] for k in ("status","origin","workshops","distanceLy","coverExact","orderExact","preference","nearby")},
            "previewId":token,"stale":stale,"stops":stops,"jobs":jobs,"page":page,"total":len(ordered),
            "more":(page+1)*TRIP_PAGE<len(ordered),"vendors":len(route["vendors"]),"deferred":len(route["deferred"]),
            "review":sum(bool(flags) or reason not in (None,"vendor") for _,_,flags,reason in ordered)}

def combined_requirements(plans,selected,ship,odyssey):
    """Sum outstanding work once against the commander's single inventory.

    A known physical slot in two selected plans may represent alternatives,
    not two modules. Do not produce misleading totals until the user resolves
    the overlap. Manual entries without verified identities stay independent.
    """
    summaries=[];entries=[]
    for p in plans:
        effective=effective_plan(p)["entries"]
        summaries.append({"id":p["id"],"name":p["name"],"count":len(p["entries"]),"remaining":len(effective)})
        if p["id"] not in selected:continue
        entries.extend(effective)
    conflicts=combined_conflicts(plans,selected)
    rows,coins=coverage(entries,ship,odyssey) if not conflicts else ([],None)
    return summaries,rows,coins,len(conflicts),conflicts[:5]

def validate_request(v):
    if not isinstance(v,dict):raise ValueError("request")
    kind=v.get("kind")
    if kind in ("open","close"):
        if set(v)!={"kind","sequence"}:raise ValueError("fields")
        return {"kind":kind,"sequence":number(v["sequence"],1,MAX_REVISION)}
    trip_kinds=("trip_activate","combined_activate","trip_progress","trip_skip","trip_restore","trip_end","trip_copy","trip_page")
    ship_kinds=("ship_export","ship_preview","ship_import","ship_clear","ship_page","ship_save","ship_saved_open","ship_saved_delete","ship_refresh","ship_fleet_select","ship_fleet_page","ship_fleet_remove","ship_fleet_recover","ship_fleet_cancel")
    gear_kinds=("gear_page","gear_recover","gear_cancel","gear_remove")
    overview_kinds=("overview_select","overview_page","overview_plan","overview_targets_page","overview_materials_page","overview_build","overview_open_plan")
    if kind not in ("create","select","rename","delete","add","personal_add","edit","remove","page","assign","route","trip_mode","combined_select","combined_page","combined_route","combined_route_page")+trip_kinds+ship_kinds+overview_kinds+gear_kinds:raise ValueError("kind")
    base={"kind","scope","revision","sequence"}
    extra={"create":{"name"},"select":{"plan"},"rename":{"plan","name"},"delete":{"plan"},
           "add":{"plan","entry"},"personal_add":{"plan","entry","gear","observed"},"edit":{"plan","item","entry"},"remove":{"plan","item"},"page":{"page"},"assign":{"plan","task","engineer"},"route":{"plan","preference"},
           "trip_activate":{"plan","preview","trip","tripRevision"},"trip_progress":{"trip","tripRevision","task","completed"},
           "trip_skip":{"trip","tripRevision","stop"},"trip_restore":{"trip","tripRevision","stop"},
           "ship_preview":{"compare"},"ship_import":{"preview"},"ship_clear":set(),"ship_page":{"page"},
           "ship_export":{"format","token"},
           "ship_save":{"preview"},"ship_saved_open":{"build","compare"},"ship_saved_delete":{"build"},"ship_refresh":{"preview","compare"},
           "ship_fleet_select":{"ship"},"ship_fleet_page":{"page"},"ship_fleet_remove":{"ship","fingerprint"},
           "ship_fleet_recover":set(),"ship_fleet_cancel":set(),"combined_select":{"plans"},"combined_page":{"page"},"combined_route":{"preference"},"combined_route_page":{"page"},"combined_activate":{"preview","trip","tripRevision"},
           "overview_select":{"ship"},"overview_page":{"page"},"overview_plan":{"ship","plan"},"overview_targets_page":{"page"},"overview_materials_page":{"page"},"overview_build":{"ship"},"overview_open_plan":{"ship","plan"},
           "gear_page":{"page"},"gear_recover":set(),"gear_cancel":set(),"gear_remove":{"itemKind","gear","fingerprint"},
           "trip_mode":{"mode"},"trip_end":{"trip","tripRevision"},"trip_copy":{"trip","tripRevision"},"trip_page":{"trip","tripRevision","page"}}[kind]
    if set(v)!=base|extra or not identifier(v["scope"]):raise ValueError("fields")
    r={k:v[k] for k in base};number(r["revision"],0,MAX_REVISION);number(r["sequence"],1,MAX_REVISION)
    if kind=="ship_export":
        if v["format"] not in FORMATS or not identifier(v["token"]):raise ValueError("ship export")
        r.update(format=v["format"],token=v["token"])
    for k in ("plan","item"):
        if k in extra:
            if not (kind=="overview_plan" and k=="plan" and v[k] is None) and not identifier(v[k]):raise ValueError("identity")
            r[k]=v[k]
    if "name" in extra:r["name"]=clean(v["name"])
    if "entry" in extra:r["entry"]=validate_entry(v["entry"])
    if kind=="personal_add":
        if r["entry"]["kind"] not in ("suit","weapon") or not isinstance(v["gear"],str) or not item_id(v["gear"]) or instant(v["observed"]) is None:raise ValueError("equipment identity")
        r["gear"]=v["gear"];r["observed"]=v["observed"]
    if kind=="gear_remove":
        if v["itemKind"] not in ("suit","weapon") or not isinstance(v["gear"],str) or not item_id(v["gear"]):raise ValueError("equipment identity")
        r["itemKind"]=v["itemKind"];r["gear"]=v["gear"]
    if "page" in extra:r["page"]=number(v["page"],0,MAX_TRIP_PAGE if kind in ("trip_page","combined_route_page") else 100)
    if kind=="trip_mode":
        if v["mode"] not in ("planner","trip","ship","combined","overview","gear"):raise ValueError("trip view mode")
        r["mode"]=v["mode"]
    if "plans" in extra:
        vals=v["plans"]
        if not isinstance(vals,list) or len(vals)>MAX_PLANS or any(not identifier(p) for p in vals) or len(set(vals))!=len(vals):
            raise ValueError("wishlist selection")
        r["plans"]=list(vals)
    if "compare" in extra:
        if type(v["compare"]) is not bool:raise ValueError("compare")
        r["compare"]=v["compare"]
    if kind in ("ship_import","ship_save","ship_refresh"):
        if not identifier(v["preview"]):raise ValueError("preview identity")
        r["preview"]=v["preview"]
    if "build" in extra:
        if not identifier(v["build"]):raise ValueError("saved build identity")
        r["build"]=v["build"]
    if "ship" in extra:
        if v["ship"] is None and kind=="ship_fleet_select":r["ship"]=None
        else:r["ship"]=number(v["ship"],1,MAX_REVISION)
    if "fingerprint" in extra:
        if not isinstance(v["fingerprint"],str) or not re.fullmatch(r"[a-f0-9]{64}",v["fingerprint"]):raise ValueError("Fleet observation identity")
        r["fingerprint"]=v["fingerprint"]
    if kind in trip_kinds:
        if v["trip"] is None:
            if kind not in ("trip_activate","combined_activate"):raise ValueError("trip identity")
        elif not identifier(v["trip"]):raise ValueError("trip identity")
        r["trip"]=v["trip"];r["tripRevision"]=number(v["tripRevision"],0,MAX_REVISION)
        if kind in ("trip_activate","combined_activate"):
            if not identifier(v["preview"]):raise ValueError("preview identity")
            r["preview"]=v["preview"]
        for k in ("task","stop","completed"):
            if k in extra:r[k]=number(v[k],0,MAX_TRIP_TASKS-1 if k=="task" else 119 if k=="stop" else 20)
    if kind in ("route","combined_route"):
        if v["preference"] not in ("local","all"):raise ValueError("route preference")
        r["preference"]=v["preference"]
    if kind=="assign":
        task=v["task"];engineer=v["engineer"]
        if not isinstance(task,str) or not re.fullmatch(r"[a-f0-9]{32}:[a-z0-9_]{1,70}",task):raise ValueError("task identity")
        if engineer is not None and not engineer_id(engineer):raise ValueError("engineer identity")
        r.update(task=task,engineer=engineer)
    return r

def encode_request(v):
    raw=b"eng:"+json.dumps(validate_request(v),ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")+b"\n"
    if len(raw)>MAX_WIRE:raise ValueError("request too large")
    return raw

def decode_request(raw):
    if len(raw)>MAX_WIRE or not raw.startswith(b"eng:") or not raw.endswith(b"\n"):raise ValueError("framing")
    return validate_request(json.loads(raw[4:-1].decode("ascii")))

class EngineeringGate:
    def __init__(self,clock=monotonic):
        self.clock=clock;self.last=None
    def accept(self,v):
        validate_request(v);now=self.clock()
        if self.last is not None and now-self.last<.25:return False
        self.last=now;return True

def empty_store():return {"schema":1,"revision":0,"active":None,"plans":[]}
def owner_path(root,owner):
    # Never use user/commander text as a path.
    return Path(root)/("engineering-"+sha256(owner.strip().casefold().encode("utf-8")).hexdigest()+".json")

def validated_store(v):
    if not isinstance(v,dict) or set(v)!={"schema","revision","active","plans"} or v["schema"]!=1:raise ValueError("store")
    number(v["revision"],0,MAX_REVISION)
    if not isinstance(v["plans"],list) or len(v["plans"])>MAX_PLANS:raise ValueError("plans")
    ids=set()
    for p in v["plans"]:
        if not isinstance(p,dict) or not {"id","name","entries"}<=set(p)<={"id","name","entries","assignments","tracking"} or not identifier(p["id"]) or p["id"] in ids:raise ValueError("plan")
        ids.add(p["id"]);clean(p["name"])
        if not isinstance(p["entries"],list) or len(p["entries"])>MAX_ENTRIES:raise ValueError("entries")
        seen=set()
        for e in p["entries"]:
            if not isinstance(e,dict) or not identifier(e.get("id")) or e["id"] in seen:raise ValueError("item")
            seen.add(e["id"]);validate_entry({k:v for k,v in e.items() if k!="id"})
        validate_bindings(p.get("tracking",{}),p["entries"])
        # Older wishlists have no assignments field. A removed catalogue
        # provider is ignored by the projection; preserve the underlying plan.
        assigned=p.get("assignments",{})
        if not isinstance(assigned,dict) or len(assigned)>MAX_ASSIGNMENTS:raise ValueError("assignments")
        if any(not isinstance(k,str) or not re.fullmatch(r"[a-f0-9]{32}:[a-z0-9_]{1,70}",k)
               or k.split(":")[0] not in seen or type(v) is not int or not 0<v<2**53 for k,v in assigned.items()):
            raise ValueError("assignment")
    if v["active"] not in ids and not(v["active"] is None and not ids):raise ValueError("active")
    return v

def read_store(path):
    try:
        with path.open("rb") as f:raw=f.read(MAX_FILE+1)
    except FileNotFoundError:return empty_store()
    if len(raw)>MAX_FILE:raise ValueError("store size")
    return validated_store(json.loads(raw))

def write_store(path,value):
    validated_store(value)
    raw=json.dumps(value,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    if len(raw)>MAX_FILE:raise ValueError("store size")
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with NamedTemporaryFile(dir=path.parent,prefix=path.name+".",delete=False) as f:
            temp=Path(f.name);f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():temp.unlink()

class EngineeringWorkspace:
    def __init__(self,root):
        self.root=Path(root);self.visible=False;self.identity=None;self.token=None
        self.store=None;self.error=False;self.page=0;self.result=None
        self._cached=None;self._cache_inputs=None
        self._combined_selected=[];self._combined_page=0;self._combined_cache=self._combined_inputs=None
        self._clear_combined_route();self._reset_overview()
        self._assignment_cache=None;self._assignment_inputs=None
        self._route=None;self._route_context=None;self._route_requested=False;self._route_preference="local";self._route_token=None
        self.trip=ActiveTrip(self.root);self.fleet=FleetArchive(self.root);self.gear=GearArchive(self.root);self.mode="planner"
        self._ship_preview=None;self._ship_token=None;self._ship_page=0
        self._ship_target=None;self._ship_saved_id=None;self._ship_library=None;self._ship_library_error=False
        self._fleet_selected=None;self._fleet_page=0
        self._fleet_scan=None;self._fleet_recovery={"status":"idle"}
        self._gear_scan=None;self._gear_recovery={"status":"idle"};self._gear_page=0
    def invalidate(self):
        self._cancel_fleet_scan()
        self._cancel_gear_scan();self._gear_recovery={"status":"idle"};self._gear_page=0
        self._fleet_recovery={"status":"idle"}
        self.identity=self.token=self.store=self.result=None;self.error=False;self.page=0
        self._cached=self._cache_inputs=None
        self._combined_selected=[];self._combined_page=0;self._combined_cache=self._combined_inputs=None
        self._clear_combined_route();self._reset_overview()
        self._assignment_cache=self._assignment_inputs=None
        self._route=self._route_context=None;self._route_requested=False;self._route_preference="local";self._route_token=None
        self.trip.sync(None);self.fleet.sync(None);self.gear.sync(None);self.mode="planner"
        self._ship_preview=None;self._ship_token=None;self._ship_page=0
        self._ship_target=None;self._ship_saved_id=None;self._ship_library=None;self._ship_library_error=False
        self._fleet_selected=None;self._fleet_page=0
    def synchronize(self,identity):
        if identity==self.identity:return
        self.invalidate()
        if not identity:return
        self.identity=identity;self.token=secrets.token_hex(16);self.trip.sync(identity);self.fleet.sync(identity);self.gear.sync(identity)
        if self.trip.trip is not None or self.trip.error:self.mode="trip"
        try:self.store=read_store(owner_path(self.root,identity[1]))
        except (OSError,ValueError,TypeError,RecursionError,UnicodeError):self.error=True
        try:self._ship_library=read_library(library_path(self.root,identity[1]))
        except (OSError,ValueError,TypeError,RecursionError,UnicodeError,OverflowError):self._ship_library_error=True
    def _cancel_gear_scan(self):
        if self._gear_scan is not None:
            self._gear_scan.cancel();self._gear_scan=None
    def _finish_gear_scan(self):
        worker=self._gear_scan
        if worker is None or worker.result is None:return
        self._gear_scan=None
        rows,stats,failed=worker.result
        try:
            if failed:raise ValueError("scan failed")
            counts=self.gear.recover(rows)
            self._gear_recovery={"status":"complete",**stats,**counts}
        except (OSError,ValueError,TypeError,RecursionError):
            self._gear_recovery={"status":"error"}
    def _cancel_fleet_scan(self):
        if self._fleet_scan is not None:
            self._fleet_scan.cancel()
            self._fleet_scan=None
    def _finish_fleet_scan(self):
        worker=self._fleet_scan
        if worker is None or worker.result is None:return
        self._fleet_scan=None
        rows,stats,failed=worker.result
        if failed:
            self._fleet_recovery={"status":"error"};return
        try:
            counts=self.fleet.recover(rows)
            self._fleet_recovery={"status":"complete",**stats,**counts}
        except (OSError,ValueError,TypeError,RecursionError):
            self._fleet_recovery={"status":"error"}
    def _fleet_scan_view(self):
        if self._fleet_scan is not None:
            return {"status":"scanning",**self._fleet_scan.progress}
        return self._fleet_recovery
    def _reset_overview(self):
        self._overview_selected=self._overview_plan=None
        self._overview_ship_page=self._overview_target_page=self._overview_material_page=0
        self._overview_cache=self._overview_inputs=None
    def _overview_archive(self):
        return (self.fleet.data or {}).get("ships",[]) if not self.fleet.error else []
    def _clear_combined_route(self):
        self._combined_route=self._combined_route_plan=self._combined_route_token=None
        self._combined_route_basis=None;self._combined_route_page=0
    def _combined_basis(self,snapshot):
        return (self.store["revision"],tuple(self._combined_selected),route_context(snapshot))
    def _clear_ship_preview(self):
        self._ship_preview=self._ship_target=self._ship_saved_id=self._ship_token=None;self._ship_page=0
    def _baseline(self,current):
        return current if self._fleet_selected is None else self.fleet.get(self._fleet_selected)
    def _comparison_stale(self,preview,current):
        if not preview["comparison"]:return False
        baseline=self._baseline(current)
        digest=historical_fingerprint(baseline) if preview.get("historical") else fingerprint(baseline)
        return preview["basis"]!=digest
    def _preview_ship(self,target,current,compare,saved_id=None):
        target=validated_target(target)
        preview=compare_build(target,self._baseline(current),compare,historical=self._fleet_selected is not None)
        preview["entries"]=[validate_entry(e) for e in preview["entries"]]
        self._ship_target=target;self._ship_preview=preview;self._ship_token=secrets.token_hex(16)
        self._ship_saved_id=saved_id;self._ship_page=0
    def _write_ship_library(self,value):
        if self._ship_library_error or self._ship_library is None:
            raise ValueError("Saved builds unavailable")
        try:self._ship_library=write_library(library_path(self.root,self.identity[1]),value,self._ship_library)
        except (OSError,ValueError,TypeError,RecursionError,UnicodeError,OverflowError):
            self._ship_library_error=True
            raise ValueError("Saved builds could not be changed; reopen Engineering")
    def _observe_progress(self,snapshot):
        if not self.store or self.error:return
        current=(snapshot or {}).get("shipEngineering")
        gear=(snapshot or {}).get("personalEquipment")
        if not isinstance(current,dict) and not isinstance(gear,dict):return
        # Reconciliation is absolute, not an increment. Persist only new
        # observations, including while the workspace is closed. Avoid
        # invalidating an itinerary on timestamp-only refreshes.
        data=None;changed=False
        for index,plan in enumerate(self.store["plans"]):
            old=plan.get("tracking",{})
            if not old:continue
            updated,material_changed=reconcile(old,plan["entries"],current,gear)
            if updated!=old:
                if data is None:data=deepcopy(self.store)
                data["plans"][index]["tracking"]=updated;changed|=material_changed
        if data is None:return
        if changed:data["revision"]+=1
        try:write_store(owner_path(self.root,self.identity[1]),data)
        except (OSError,ValueError,TypeError,RecursionError):
            self.error=True;return
        self.store=data
        if changed:
            self._cached=self._cache_inputs=None
            self._assignment_cache=self._assignment_inputs=None
            self._route=self._route_context=self._route_token=None;self._route_requested=False
    def request(self,v,identity,snapshot=None,clipboard=None,read_build=None,history_source=None,export_build=None):
        r=validate_request(v);kind=r["kind"]
        if kind=="close":self.visible=False;self.invalidate();return True
        if kind=="open":
            self.visible=True;self.synchronize(identity);return True
        if not self.visible:return False
        self.synchronize(identity)
        self._observe_progress(snapshot)
        self.trip.reconcile_progress(snapshot)
        if not self.store or self.error or r["scope"]!=self.token:return False
        if r["revision"]!=self.store["revision"]:
            self.result={"sequence":r["sequence"],"ok":False,"message":"Wishlist changed. Review and try again."};return False
        try:
            message=None
            if kind.startswith("gear_"):
                if self.mode!="gear":raise ValueError("Open On-foot gear first")
                current=(snapshot or {}).get("personalEquipment")
                if kind=="gear_page":
                    self._gear_page=r["page"];message="Gear page loaded"
                elif kind=="gear_recover":
                    if self.gear.error or self._gear_scan is not None:raise ValueError("Gear recovery unavailable")
                    cutoff=instant(((snapshot or {}).get("observation") or {}).get("timestamp"))
                    if history_source is None or cutoff is None:
                        self._gear_recovery={"status":"unavailable"}
                        raise ValueError("No qualified journal source")
                    directory,active_file=map(Path,history_source)
                    if active_file.parent.resolve()!=directory.resolve():raise ValueError("Journal folder changed")
                    self._gear_scan=GearScan(directory,active_file,identity[1],cutoff)
                    self._gear_recovery={"status":"scanning"}
                    message="Historical gear scan started; journals are read-only"
                elif kind=="gear_cancel":
                    if self._gear_scan is None:raise ValueError("No gear scan running")
                    self._cancel_gear_scan();self._gear_recovery={"status":"cancelled"}
                    message="Gear recovery cancelled; no recovered observations applied"
                elif kind=="gear_remove":
                    if self._gear_scan is not None:raise ValueError("Cancel or finish gear recovery first")
                    self.gear.remove((r["itemKind"],r["gear"]),r["fingerprint"],current)
                    message="Historical observation removed; wishlists are unchanged"
            elif kind.startswith("ship_"):
                if self.mode!="ship":raise ValueError("Open Ship builds first")
                current=(snapshot or {}).get("shipEngineering")
                if kind=="ship_export":
                    if (not current or current.get("status")!="ready" or current.get("exportToken")!=r["token"]
                            or self._fleet_selected is not None or self._ship_preview is not None or export_build is None):
                        self.result={"sequence":r["sequence"],"ok":False,"message":"Select the current ship and wait for a complete loadout."}
                        return False
                    try:
                        export_build(identity, r["token"], r["format"])
                    except (ValueError,OSError):
                        self.result={"sequence":r["sequence"],"ok":False,
                                     "message":"Could not copy. Check the current ship and clipboard, or try Loadout JSON for a large build."}
                        return False
                    title={"edsy":"EDSY link","coriolis":"Coriolis link","json":"Loadout JSON"}[r["format"]]
                    message=title+" copied. Paste into your browser." if r["format"]!="json" else "Loadout JSON copied."
                elif kind in ("ship_preview","ship_saved_open","ship_refresh"):
                    if kind=="ship_preview":
                        self._clear_ship_preview()
                        if read_build is None:raise ValueError("Clipboard unavailable")
                    try:
                        saved_id=None
                        if kind=="ship_preview":target=import_build(read_build())
                        elif kind=="ship_saved_open":
                            if self._ship_library_error or self._ship_library is None:raise ValueError("Saved builds unavailable")
                            build=next((b for b in self._ship_library["builds"] if b["id"]==r["build"]),None)
                            if not build:raise ValueError("Saved build unavailable")
                            target=build["target"];saved_id=build["id"]
                        else:
                            if not self._ship_target or self._ship_token!=r["preview"]:raise ValueError("Build preview changed")
                            target=self._ship_target;saved_id=self._ship_saved_id
                        # Opening or refreshing keeps the preceding preview
                        # intact on failure; a different clipboard import does not.
                        self._preview_ship(target,current,r["compare"],saved_id)
                    except (ValueError,TypeError,RecursionError,UnicodeError,OverflowError) as exc:
                        self.result={"sequence":r["sequence"],"ok":False,"message":clean(str(exc) or "Invalid build export",150)};return False
                    message="Build preview ready; no wishlist has been changed"
                elif kind=="ship_fleet_select":
                    if r["ship"] is not None and self.fleet.get(r["ship"]) is None:raise ValueError("Fleet observation unavailable")
                    self._fleet_selected=r["ship"];self._ship_page=0
                    message="Historical loadout selected; compare for review only" if r["ship"] is not None else "Current verified loadout selected"
                elif kind=="ship_fleet_page":
                    self._fleet_page=r["page"];message="Fleet page loaded"
                elif kind=="ship_fleet_recover":
                    if self.fleet.error or self._fleet_scan is not None:raise ValueError("Fleet recovery unavailable")
                    cutoff=instant(((snapshot or {}).get("observation") or {}).get("timestamp"))
                    if history_source is None or cutoff is None:
                        self._fleet_recovery={"status":"unavailable"}
                        raise ValueError("No qualified journal source")
                    directory,active_file=map(Path,history_source)
                    if active_file.parent.resolve()!=directory.resolve():raise ValueError("Journal folder changed")
                    self._fleet_scan=FleetScan(directory,active_file,identity[1],cutoff)
                    self._fleet_recovery={"status":"scanning"}
                    message="Historical fleet scan started; journals are read-only"
                elif kind=="ship_fleet_cancel":
                    if self._fleet_scan is None:raise ValueError("No fleet scan running")
                    self._cancel_fleet_scan();self._fleet_recovery={"status":"cancelled"}
                    message="Fleet recovery cancelled; no recovered observations applied"
                elif kind=="ship_fleet_remove":
                    if self._fleet_scan is not None:raise ValueError("Cancel or finish fleet recovery first")
                    if isinstance(current,dict) and current.get("status")=="ready" and current.get("shipId")==r["ship"]:
                        raise ValueError("Cannot remove the currently observed ship")
                    self.fleet.remove(r["ship"],r["fingerprint"])
                    if self._fleet_selected==r["ship"]:self._fleet_selected=None;self._ship_page=0
                    message="Historical observation removed; saved targets and wishlists are unchanged"
                elif kind=="ship_save":
                    if not self._ship_target or self._ship_token!=r["preview"]:raise ValueError("Build preview changed")
                    if self._ship_library_error or self._ship_library is None:raise ValueError("Saved builds unavailable")
                    target=self._ship_target
                    existing=next((b for b in self._ship_library["builds"] if b["target"]==target),None)
                    if existing:self._ship_saved_id=existing["id"];message="This build is already saved"
                    else:
                        if len(self._ship_library["builds"])>=MAX_SAVED_BUILDS:raise ValueError("Saved build limit reached")
                        saved_id=secrets.token_hex(16);data=deepcopy(self._ship_library)
                        data["builds"].append({"id":saved_id,"target":target})
                        self._write_ship_library(data);self._ship_saved_id=saved_id
                        message="Build target saved; no engineering progress or wishlist changed"
                elif kind=="ship_saved_delete":
                    if self._ship_library_error or self._ship_library is None:raise ValueError("Saved builds unavailable")
                    data=deepcopy(self._ship_library);before=len(data["builds"])
                    data["builds"]=[b for b in data["builds"] if b["id"]!=r["build"]]
                    if len(data["builds"])==before:raise ValueError("Saved build unavailable")
                    self._write_ship_library(data)
                    if self._ship_saved_id==r["build"]:self._ship_saved_id=None
                    message="Saved target removed; existing wishlists are unchanged"
                elif kind=="ship_clear":
                    self._clear_ship_preview();message="Returned to selected loadout"
                elif kind=="ship_page":
                    self._ship_page=r["page"];message="Page loaded"
                else:
                    preview=self._ship_preview
                    if not preview or self._ship_token!=r["preview"] or self._comparison_stale(preview,current):
                        raise ValueError("Build preview changed")
                    if preview.get("historical"):
                        self.result={"sequence":r["sequence"],"ok":False,"message":"Historical comparison is review only. Recalculate against the verified current ship or without credit."};return False
                    entries=preview["entries"];count=(len(entries)+MAX_ENTRIES-1)//MAX_ENTRIES
                    if not count or len(self.store["plans"])+count>MAX_PLANS:
                        raise ValueError("No work to import or wishlist capacity reached")
                    # Explicit import creates new independent wishlists; never
                    # overwrite an existing one or mutate an active itinerary.
                    data=deepcopy(self.store);created=[]
                    # A current, exact comparison explicitly binds each
                    # unfinished target to the observed ship and module slot.
                    # Native or from-scratch imports remain manual plans.
                    tracked=bool(preview["comparison"] and self._ship_target["exact"])
                    planned_rows=[r for r in preview["rows"] if r["state"]=="remaining"]
                    if len(planned_rows)!=len(entries):raise ValueError("build preview changed")
                    for i in range(count):
                        name=preview["name"]
                        if count>1:name=name[:62]+" ("+str(i+1)+"/"+str(count)+")"
                        plan={"id":secrets.token_hex(16),"name":clean(name),"entries":[
                            {"id":secrets.token_hex(16),**entry} for entry in entries[i*MAX_ENTRIES:(i+1)*MAX_ENTRIES]]}
                        if tracked:
                            plan["tracking"]={e["id"]:bind(e,row,current) for e,row in zip(plan["entries"],planned_rows[i*MAX_ENTRIES:(i+1)*MAX_ENTRIES])}
                        data["plans"].append(plan);created.append(plan["id"])
                    data["active"]=created[0];data["revision"]+=1
                    write_store(owner_path(self.root,identity[1]),data)
                    self.store=data;self.mode="planner";self.page=0;self._cached=None
                    self._clear_ship_preview()
                    self._route=self._route_context=self._route_token=None;self._route_requested=False;self._route_preference="local"
                    message="Created "+str(count)+" wishlist"+("s" if count!=1 else "")+" from remaining engineering"+("; verified ship progress enabled" if tracked else "")
            elif kind.startswith("overview_"):
                if self.mode!="overview":raise ValueError("Open fleet overview first")
                if kind=="overview_page":self._overview_ship_page=r["page"]
                elif kind=="overview_targets_page":self._overview_target_page=r["page"]
                elif kind=="overview_materials_page":self._overview_material_page=r["page"]
                else:
                    groups,_=grouped_targets(self.store["plans"])
                    known,live=fleet_observations(self._overview_archive(),(snapshot or {}).get("shipEngineering"))
                    ship=r["ship"]
                    if ship not in known and ship not in groups:raise ValueError("Fleet ship unavailable")
                    if kind=="overview_select":
                        self._overview_selected=ship;self._overview_plan=None
                        self._overview_target_page=self._overview_material_page=0
                        message="Fleet ship selected"
                    elif kind=="overview_plan":
                        if ship!=self._overview_selected or (r["plan"] is not None and r["plan"] not in {p["id"] for p,_,_ in groups.get(ship,[])}):
                            raise ValueError("Target wishlist unavailable")
                        self._overview_plan=r["plan"];self._overview_target_page=self._overview_material_page=0
                        message="Target wishlist filter selected"
                    elif kind=="overview_build":
                        if live and ship==live["shipId"]:self._fleet_selected=None
                        elif self.fleet.get(ship) is not None:self._fleet_selected=ship
                        else:raise ValueError("No observed loadout is available")
                        self._clear_ship_preview();self.mode="ship";message="Ship build view selected"
                    elif kind=="overview_open_plan":
                        if r["plan"] not in {p["id"] for p,_,_ in groups.get(ship,[])}:
                            raise ValueError("Target wishlist unavailable")
                        if self.store["active"]!=r["plan"]:
                            data=deepcopy(self.store);data["active"]=r["plan"];data["revision"]+=1
                            write_store(owner_path(self.root,identity[1]),data);self.store=data
                            self.page=0;self._cached=None
                            self._route=self._route_context=self._route_token=None;self._route_requested=False;self._route_preference="local"
                        self.mode="planner";message="Tracked wishlist opened"
            elif kind.startswith("combined_"):
                if self.mode!="combined":raise ValueError("Open combined wishlists first")
                if kind=="combined_select":
                    wanted=set(r["plans"])
                    known={p["id"] for p in self.store["plans"]}
                    if not wanted<=known:raise ValueError("Wishlist unavailable")
                    self._combined_selected=[p["id"] for p in self.store["plans"] if p["id"] in wanted]
                    self._combined_page=0;self._clear_combined_route()
                    message="Combined material requirements updated"
                elif kind=="combined_page":self._combined_page=r["page"];message="Page loaded"
                elif kind=="combined_route_page":
                    if self._combined_route is None:raise ValueError("Route unavailable")
                    self._combined_route_page=r["page"];message="Itinerary page loaded"
                elif kind=="combined_route":
                    plan=combined_plan(self.store["plans"],self._combined_selected)
                    result=route_preview(plan["entries"],assignment_view(plan["entries"],plan["assignments"],snapshot),snapshot,r["preference"])
                    self._combined_route=result;self._combined_route_plan=plan
                    self._combined_route_basis=self._combined_basis(snapshot);self._combined_route_token=secrets.token_hex(16);self._combined_route_page=0
                    message="Combined engineer itinerary preview ready"
                elif kind=="combined_activate":
                    if (self._combined_route is None or self._combined_route_token!=r["preview"]
                            or self._combined_route_basis!=self._combined_basis(snapshot)):
                        raise ValueError("Combined itinerary preview changed")
                    # Refresh timestamp-only tracking information without
                    # changing the exact effective work in the approved route.
                    plan=combined_plan(self.store["plans"],self._combined_selected)
                    self.trip.activate(plan,self._combined_route,r["trip"],r["tripRevision"])
                    self.mode="trip";self._clear_combined_route();message="Combined engineering itinerary activated"
            elif kind=="trip_activate":
                p=next((p for p in self.store["plans"] if p["id"]==self.store["active"]),None)
                if (p is None or personal_review(p) or p["id"]!=r["plan"] or not self._route or self._route_token!=r["preview"]
                        or self._route_context!=route_context(snapshot)):
                    raise ValueError("preview changed")
                self.trip.activate(effective_plan(p),self._route,r["trip"],r["tripRevision"]);self.mode="trip";message="Engineering itinerary activated"
            elif kind=="trip_mode":
                if r["mode"]=="trip" and self.trip.trip is None and not self.trip.error:raise ValueError("No active itinerary")
                self.mode=r["mode"];message="Engineering view selected"
                if self.mode!="ship":self._clear_ship_preview()
                if self.mode!="gear" and self._gear_scan is not None:
                    self._cancel_gear_scan();self._gear_recovery={"status":"cancelled"}
            elif kind.startswith("trip_"):
                message=self.trip.change(kind,r,clipboard)
                if kind=="trip_end":self.mode="planner"
            elif kind=="page":self.page=r["page"];self._cached=None
            elif kind=="route":
                if r["plan"]!=self.store["active"]:raise ValueError("Select wishlist first")
                if personal_review(next((p for p in self.store["plans"] if p["id"]==r["plan"]),None)):
                    self.result={"sequence":r["sequence"],"ok":False,"message":"On-foot equipment target needs review before routing. Reobserve or revise the target."};return False
                self._route_requested=True;self._route_preference=r["preference"];self._route=self._route_context=self._route_token=None
            else:
                data=deepcopy(self.store);plans=data["plans"]
                plan=next((p for p in plans if p["id"]==r.get("plan")),None)
                if kind=="create":
                    if len(plans)>=MAX_PLANS:raise ValueError("Wishlist limit reached")
                    plan={"id":secrets.token_hex(16),"name":r["name"],"entries":[]};plans.append(plan);data["active"]=plan["id"]
                elif plan is None:raise ValueError("Wishlist unavailable")
                elif kind=="select":data["active"]=plan["id"]
                elif plan["id"]!=data["active"]:raise ValueError("Select wishlist first")
                elif kind=="rename":plan["name"]=r["name"]
                elif kind=="delete":
                    plans.remove(plan);data["active"]=plans[0]["id"] if plans else None
                elif kind=="assign":
                    task=next((x for x in tasks(effective_plan(plan)["entries"]) if task_id(x)==r["task"]),None)
                    if task is None or task["work"]=="vendor":raise ValueError("work unavailable")
                    assigned=plan.setdefault("assignments",{})
                    if r["engineer"] is None:assigned.pop(r["task"],None)
                    elif r["engineer"] in task["options"]:assigned[r["task"]]=r["engineer"]
                    else:raise ValueError("incompatible engineer")
                elif kind in ("add","personal_add"):
                    if len(plan["entries"])>=MAX_ENTRIES:raise ValueError("Upgrade limit reached")
                    entry={"id":secrets.token_hex(16),**r["entry"]}
                    if kind=="personal_add":
                        row=find_row((snapshot or {}).get("personalEquipment"),entry["kind"],r["gear"])
                        if not row or row["at"]!=r["observed"]:raise ValueError("Personal equipment observation changed")
                        binding=bind_personal(entry,row)
                        if any(target_key(b)==target_key(binding) for b in plan.get("tracking",{}).values()):raise ValueError("Item already tracked")
                        plan.setdefault("tracking",{})[entry["id"]]=binding
                        message="Verified equipment target added"
                    plan["entries"].append(entry)
                else:
                    item=next((e for e in plan["entries"] if e["id"]==r["item"]),None)
                    if item is None:raise ValueError("Upgrade unavailable")
                    assigned=plan.get("assignments")
                    if isinstance(assigned,dict):
                        for key in list(assigned):
                            if key.startswith(item["id"]+":"):assigned.pop(key)
                    tracking=plan.get("tracking",{})
                    detached=tracking.pop(item["id"],None) is not None
                    if not tracking:plan.pop("tracking",None)
                    if kind=="remove":plan["entries"].remove(item)
                    elif kind=="edit":
                        plan["entries"][plan["entries"].index(item)]={"id":item["id"],**r["entry"]}
                        if detached:message="Upgrade updated; automatic tracking disabled for this item"
                data["revision"]+=1
                write_store(owner_path(self.root,identity[1]),data)
                self.store=data;self.page=0;self._cached=None
                self._route=self._route_context=self._route_token=None;self._route_requested=False;self._route_preference="local"
            self.result={"sequence":r["sequence"],"ok":True,"message":message or MESSAGE.get(kind,"Page loaded")}
            return True
        except (ValueError,OSError,TypeError,RecursionError):
            self.result={"sequence":r["sequence"],"ok":False,"message":"Engineering request could not be applied. Check current scope and progress."}
            return False
    def trip_hud_view(self,identity,snapshot):
        self.synchronize(identity)
        if not identity:return None
        # Record only a ready current-loadout projection during a qualified
        # live poll, even if the Engineering view is closed.
        self.fleet.observe((snapshot or {}).get("shipEngineering"))
        self.gear.observe((snapshot or {}).get("personalEquipment"))
        self._finish_gear_scan()
        self._finish_fleet_scan()
        self._observe_progress(snapshot)
        self.trip.observe(snapshot)
        return self.trip.project(snapshot,hud=True)
    def view(self,identity,snapshot):
        if not self.visible:return None
        self.synchronize(identity)
        if not identity:return {"status":"waiting"}
        self._finish_fleet_scan()
        self._observe_progress(snapshot)
        self.trip.reconcile_progress(snapshot)
        if self.error:return {"status":"storage_error"}
        if self.store is None:return {"status":"waiting"}
        data=self.store
        if self.mode=="gear":
            current=(snapshot or {}).get("personalEquipment")
            self.gear.observe(current);self._finish_gear_scan()
            gear=self.gear.project(self._gear_page,current);self._gear_page=gear["page"]
            gear["recovery"]={"status":"scanning",**self._gear_scan.progress} if self._gear_scan is not None else self._gear_recovery
            trip=self.trip.project(snapshot)
            summary={k:trip[k] for k in ("status","id","revision","name","unitsDone","unitsTotal") if k in trip}
            return {"status":"ready","mode":"gear","scope":self.token,"revision":data["revision"],"owner":identity[1],
                    "active":data["active"],"result":self.result,"trip":summary,"gear":gear}
        if self.mode=="overview":
            snap=snapshot or {};archive=self._overview_archive()
            current=snap.get("shipEngineering");stock=snap.get("materialInventory")
            inputs=(data,archive,current,stock,self.fleet.error,self._overview_ship_page,self._overview_selected,
                    self._overview_plan,self._overview_target_page,self._overview_material_page)
            if self._overview_cache is None or inputs!=self._overview_inputs:
                self._overview_cache=fleet_overview(data["plans"],archive,current,stock,coverage,self._overview_ship_page,
                    self._overview_selected,self._overview_plan,self._overview_target_page,self._overview_material_page,self.fleet.error)
                self._overview_inputs=inputs
            result=self._overview_cache
            self._overview_selected=result["selected"];self._overview_ship_page=result["fleet"]["page"]
            if result["detail"]:
                d=result["detail"];self._overview_plan=d["plan"]
                self._overview_target_page=d["work"]["page"];self._overview_material_page=d["materials"]["page"]
            trip=self.trip.project(snap)
            summary={k:trip[k] for k in ("status","id","revision","name","unitsDone","unitsTotal") if k in trip}
            return {"status":"ready","mode":"overview","scope":self.token,"revision":data["revision"],"owner":identity[1],
                    "active":data["active"],"result":self.result,"trip":summary,"overview":result}
        if self.mode=="combined":
            snap=snapshot or {}
            # A removed wishlist must not remain selected, and must never
            # silently be replaced by the newly active wishlist.
            known={p["id"] for p in data["plans"]}
            selected=[p for p in self._combined_selected if p in known]
            if selected!=self._combined_selected:self._combined_selected=selected;self._combined_page=0;self._clear_combined_route()
            ship=snap.get("materialInventory");ody=snap.get("odysseyInventory")
            inputs=(data["revision"],tuple(selected),ship,ody)
            if self._combined_cache is None or self._combined_inputs!=inputs:
                self._combined_cache=combined_requirements(data["plans"],selected,ship,ody)
                self._combined_inputs=inputs
            plans,rows,coins,conflict_count,conflicts=self._combined_cache
            page=min(self._combined_page,max(0,(len(rows)-1)//PAGE_SIZE));self._combined_page=page
            chosen=[p for p in plans if p["id"] in selected]
            last_verified=sum(tracking_status(b,snap.get("shipEngineering"),snap.get("personalEquipment"))!="live"
                              for p in data["plans"] if p["id"] in selected for b in p.get("tracking",{}).values())
            trip=self.trip.project(snap)
            summary={k:trip[k] for k in ("status","id","revision","name","unitsDone","unitsTotal") if k in trip}
            itinerary=None
            if self._combined_route is not None:
                itinerary=combined_route_view(self._combined_route_plan,self._combined_route,self._combined_route_token,
                    self._combined_route_basis!=self._combined_basis(snapshot),self._combined_route_page,snap)
                self._combined_route_page=itinerary["page"]
            combined={"plans":plans,"selected":selected,"conflictCount":conflict_count,"conflicts":conflicts,"itinerary":itinerary,
                      "remaining":sum(p["remaining"] for p in chosen),"complete":sum(p["count"]-p["remaining"] for p in chosen),
                      "lastVerified":last_verified,"rows":rows[page*PAGE_SIZE:(page+1)*PAGE_SIZE],
                      "page":page,"total":len(rows),"more":(page+1)*PAGE_SIZE<len(rows),"merc":coins,
                      "covered":sum(r["missing"]==0 for r in rows),"short":sum(r["missing"] is not None and r["missing"]>0 for r in rows),
                      "unknown":sum(r["missing"] is None for r in rows)}
            return {"status":"ready","mode":"combined","scope":self.token,"revision":data["revision"],"owner":identity[1],
                    "active":data["active"],"result":self.result,"trip":summary,"combined":combined}
        if self.mode=="ship":
            snap=(snapshot or {}).get("shipEngineering")
            current=snap if isinstance(snap,dict) and snap.get("status")=="ready" else None
            preview=self._ship_preview
            baseline=self._baseline(current)
            rows=preview["rows"] if preview else (baseline["rows"] if baseline else [])
            fleet=self.fleet.project(self._fleet_page,self._fleet_selected)
            self._fleet_page=fleet["page"];fleet["selectedShipId"]=self._fleet_selected
            fleet["recovery"]=self._fleet_scan_view()
            page=min(self._ship_page,max(0,(len(rows)-1)//SHIP_PAGE));self._ship_page=page
            trip=self.trip.project(snapshot)
            summary={k:trip[k] for k in ("status","id","revision","name","unitsDone","unitsTotal") if k in trip}
            ship={"status":snap.get("status","waiting") if isinstance(snap,dict) else "waiting",
                  "current":{k:current[k] for k in ("hull","name","timestamp","shipId")} if current else None,
                  "rows":rows[page*SHIP_PAGE:(page+1)*SHIP_PAGE],"page":page,"total":len(rows),"more":(page+1)*SHIP_PAGE<len(rows),
                  "preview":None,"slotsAvailable":MAX_PLANS-len(data["plans"]),"fleet":fleet,
                  "savedBuilds":[{"id":b["id"],"name":b["target"]["name"],"hull":b["target"]["hull"],
                                  "source":b["target"]["source"],"exact":b["target"]["exact"]}
                                 for b in (self._ship_library or {}).get("builds",[])],
                  "savedLimit":MAX_SAVED_BUILDS,"savedError":self._ship_library_error}
            if current and not preview and self._fleet_selected is None and identifier(current.get("exportToken")):
                ship["exportToken"]=current["exportToken"]
            if preview:
                count=len(preview["entries"])
                ship["preview"]={k:preview[k] for k in ("name","hull","source","comparison","ignored")}
                ship["preview"].update(id=self._ship_token,remaining=count,
                    savedId=self._ship_saved_id,exact=self._ship_target["exact"],
                    complete=sum(r["state"]=="complete" for r in rows),
                    review=sum(r["state"]=="review" for r in rows),
                    wishlistCount=(count+MAX_ENTRIES-1)//MAX_ENTRIES,
                    historical=preview.get("historical",False),
                    tracks=bool(preview["comparison"] and not preview.get("historical") and self._ship_target["exact"]),
                    stale=self._comparison_stale(preview,current))
            return {"status":"ready","mode":"ship","scope":self.token,"revision":data["revision"],"owner":identity[1],
                    "active":data["active"],"result":self.result,"trip":summary,"ship":ship}
        if self.mode=="trip":
            return {"status":"ready","mode":"trip","scope":self.token,"revision":data["revision"],"owner":identity[1],
                    "active":data["active"],"result":self.result,"trip":self.trip.project(snapshot)}
        p=next((p for p in data["plans"] if p["id"]==data["active"]),None)
        plan=effective_plan(p)
        entries=plan["entries"] if plan else []
        # Completed tracked rows remain visible and editable (an edit makes
        # them manual), but never contribute to requirements or routing.
        projected={e["id"]:e for e in entries}
        display=[projected.get(e["id"],e) for e in p["entries"]] if p else []
        tracking=display_tracking(p,(snapshot or {}).get("shipEngineering"),(snapshot or {}).get("personalEquipment"))
        ship=(snapshot or {}).get("materialInventory");ody=(snapshot or {}).get("odysseyInventory")
        inputs=(data["revision"],ship,ody)
        if self._cached is None or self._cache_inputs!=inputs:
            self._cached=coverage(entries,ship,ody);self._cache_inputs=inputs
        rows,coins=self._cached
        # Recalculate only on actual plan, location or engineer evidence change.
        snap=snapshot or {}
        nav=snap.get("navigationObservation")
        system=nav.get("system") if isinstance(nav,dict) else None
        position=system.get("coordinates") if isinstance(system,dict) else None
        assignment_inputs=(data["revision"],snap.get("engineerProgress"),position)
        if self._assignment_cache is None or self._assignment_inputs!=assignment_inputs:
            self._assignment_cache=assignment_view(entries,p.get("assignments",{}) if p else {},snap)
            self._assignment_inputs=assignment_inputs
        # Only an explicit preview request computes an itinerary. A jump or
        # access change marks the old preview stale rather than reordering it.
        if self._route_requested:
            self._route=route_preview(entries,self._assignment_cache,snap,self._route_preference)
            self._route_context=route_context(snap)
            self._route_token=secrets.token_hex(16)
            self._route_requested=False
        itinerary=None
        if self._route is not None:
            itinerary={**self._route,"stale":self._route_context!=route_context(snap),"previewId":self._route_token}
        page=min(self.page,max(0,(len(rows)-1)//PAGE_SIZE));self.page=page
        trip=self.trip.project(snap)
        summary={k:trip[k] for k in ("status","id","revision","name","unitsDone","unitsTotal") if k in trip}
        return {"status":"ready","mode":"planner","scope":self.token,"revision":data["revision"],"owner":identity[1],
                "plans":[{"id":x["id"],"name":x["name"],"count":len(x["entries"])} for x in data["plans"]],
                "active":data["active"],"entries":display,"tracking":tracking,"personalEquipment":(snapshot or {}).get("personalEquipment"),"rows":rows[page*PAGE_SIZE:(page+1)*PAGE_SIZE],
                "page":page,"total":len(rows),"more":(page+1)*PAGE_SIZE<len(rows),"merc":coins,
                "covered":sum(r["missing"]==0 for r in rows),"short":sum(r["missing"] is not None and r["missing"]>0 for r in rows),
                "unknown":sum(r["missing"] is None for r in rows),"result":self.result,"engineers":self._assignment_cache,"itinerary":itinerary,"trip":summary}
