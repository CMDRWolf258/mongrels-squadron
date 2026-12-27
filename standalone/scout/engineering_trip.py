"""Commander-local active engineering itinerary, separate from editable wishlists."""
from collections import defaultdict
from copy import deepcopy
from datetime import datetime,timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import secrets
from tempfile import NamedTemporaryFile
from engineer_assignment import ENGINEERS,tasks,eligible,progress_view,actual_position
from engineering_catalogue import DATA
from inventory import stamp
from ship_wishlist_progress import (validate_bindings,reconcile,effective_entry,review_needed,status as tracking_status,personal,task_done)

MAX_FILE=1024*1024
PAGE=12
MAX_SOURCE_PLANS=12
MAX_SOURCE_ENTRIES=24
MAX_TRIP_ENTRIES=MAX_SOURCE_PLANS*MAX_SOURCE_ENTRIES
MAX_TRIP_TASKS=MAX_TRIP_ENTRIES*5
MAX_TRIP_PAGE=(MAX_TRIP_TASKS-1)//PAGE
ID=re.compile(r"[a-f0-9]{32}\Z")
REASONS={"manual_invited","manual_known","manual_barred","manual_locked","unlock_required","no_provider","blueprint_first"}

def ident(value):return isinstance(value,str) and ID.fullmatch(value) is not None

def integer(value,lo,hi):return type(value) is int and lo<=value<=hi

def combined_entry_id(plan_id,entry_id):
    # Domain-separated namespace: independently persisted wishlists can
    # contain the same entry ID. Preserve the original pair separately.
    return sha256(("combined-entry:"+plan_id+":"+entry_id).encode("ascii")).hexdigest()[:32]

def combined_plan_id(plan_ids):
    return sha256(("combined-plan:"+":".join(sorted(plan_ids))).encode("ascii")).hexdigest()[:32]

def path_for(root,owner):
    return Path(root)/("engineering-trip-"+sha256(owner.strip().casefold().encode("utf-8")).hexdigest()+".json")

def validate(value):
    # Imports here avoid a planner/active-trip import cycle.
    from engineering_planner import validate_entry,clean
    if not isinstance(value,dict) or set(value)!={"schema","trip"} or type(value["schema"]) is not int or value["schema"]!=1:
        raise ValueError("trip schema")
    trip=value["trip"]
    if trip is None:return value
    if not isinstance(trip,dict) or not {"id","revision","name","plan","createdAt","entries","stops","vendors","deferred","progress","visited","skipped"}<=set(trip)<={"id","revision","name","plan","createdAt","entries","stops","vendors","deferred","progress","visited","skipped","tracking","sourcePlans","sourceEntries"}:
        raise ValueError("trip fields")
    if not ident(trip["id"]) or not ident(trip["plan"]) or not integer(trip["revision"],1,2**53-1) or stamp(trip["createdAt"]) is None:
        raise ValueError("trip identity")
    clean(trip["name"])
    entries=trip["entries"]
    combined="sourcePlans" in trip or "sourceEntries" in trip
    if not isinstance(entries,list) or not 1<=len(entries)<=(MAX_TRIP_ENTRIES if combined else MAX_SOURCE_ENTRIES):raise ValueError("trip entries")
    seen=set()
    for e in entries:
        if not isinstance(e,dict) or not ident(e.get("id")) or e["id"] in seen:raise ValueError("entry id")
        seen.add(e["id"]);validate_entry({k:v for k,v in e.items() if k!="id"})
    if combined:
        source_plans=trip.get("sourcePlans");source_entries=trip.get("sourceEntries")
        if (not isinstance(source_plans,dict) or not 1<=len(source_plans)<=MAX_SOURCE_PLANS
                or any(not ident(k) for k in source_plans) or not isinstance(source_entries,dict)
                or set(source_entries)!=seen or trip["plan"]!=combined_plan_id(source_plans)):
            raise ValueError("combined trip sources")
        for name in source_plans.values():clean(name)
        counts=defaultdict(int)
        for key,pair in source_entries.items():
            if (not isinstance(pair,list) or len(pair)!=2 or any(not ident(x) for x in pair)
                    or pair[0] not in source_plans or combined_entry_id(*pair)!=key):
                raise ValueError("combined trip source entry")
            counts[pair[0]]+=1
        if any(n>MAX_SOURCE_ENTRIES for n in counts.values()):raise ValueError("combined trip source limit")
    bindings=validate_bindings(trip.get("tracking",{}),entries)
    work=tasks(entries);qty={e["id"]:e["quantity"] for e in entries}
    if len(work)>MAX_TRIP_TASKS:raise ValueError("trip tasks")
    assigned=set()
    def accept(i):
        if not integer(i,0,len(work)-1) or i in assigned:raise ValueError("duplicate/invalid trip task")
        assigned.add(i)
        return work[i]
    if not isinstance(trip["stops"],list) or len(trip["stops"])>120:raise ValueError("stops")
    for stop in trip["stops"]:
        if not isinstance(stop,dict) or set(stop)!={"engineer","jobs"} or type(stop["engineer"]) is not int or str(stop["engineer"]) not in ENGINEERS:
            raise ValueError("workshop")
        if not isinstance(stop["jobs"],list) or not stop["jobs"]:raise ValueError("jobs")
        for i in stop["jobs"]:
            t=accept(i)
            if stop["engineer"] not in t["options"]:raise ValueError("incompatible provider")
    if not isinstance(trip["vendors"],list) or not isinstance(trip["deferred"],list):raise ValueError("unrouted work")
    for i in trip["vendors"]:
        if accept(i)["work"]!="vendor":raise ValueError("vendor")
    for row in trip["deferred"]:
        if not isinstance(row,list) or len(row)!=2 or not isinstance(row[1],str) or row[1] not in REASONS or accept(row[0])["work"]=="vendor":
            raise ValueError("deferred")
    if assigned!=set(range(len(work))):raise ValueError("missing tasks")
    progress=trip["progress"]
    if not isinstance(progress,list) or len(progress)!=len(work) or any(not integer(n,0,qty[t["item"]]) for n,t in zip(progress,work)):
        raise ValueError("progress")
    byid={e["id"]:e for e in entries}
    for i,t in enumerate(work):
        b=bindings.get(t["item"])
        if b and progress[i]!=int(task_done(byid[t["item"]],b,t["work"])):
            raise ValueError("tracked trip progress mismatch")
    for key in ("visited","skipped"):
        rows=trip[key]
        if not isinstance(rows,list) or any(not integer(i,0,len(trip["stops"])-1) for i in rows) or len(set(rows))!=len(rows):
            raise ValueError("stop status")
    return value

def read(path):
    try:
        with path.open("rb") as f:raw=f.read(MAX_FILE+1)
    except FileNotFoundError:return None
    if len(raw)>MAX_FILE:raise ValueError("trip size")
    return validate(json.loads(raw))["trip"]

def write(path,trip):
    data=validate({"schema":1,"trip":trip})
    raw=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    if len(raw)>MAX_FILE:raise ValueError("trip size")
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with NamedTemporaryFile(dir=path.parent,prefix=path.name+".",delete=False) as f:
            temp=Path(f.name);f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():temp.unlink()

def work_label(task,entry):
    if task["work"]=="grade":
        return DATA["blueprints"][entry["blueprint"]]["name"]+" · G"+str(entry["from"])+" → G"+str(entry["to"])
    if task["work"]=="experimental":return DATA["experimentals"][entry["mods"][0]]["name"]
    if task["work"]=="vendor":return "Pioneer Supplies · G"+str(entry["from"])+" → G"+str(entry["to"])
    return DATA["modifications"][task["work"]]["name"]

def item_label(entry):
    return entry["label"] or (DATA["groups"] if entry["kind"]=="ship" else DATA["equipment"])[entry["equipment"]]["name"]

def source_detail(plan,entry,current):
    """Only local Scout view: originating wishlist and observed ship context."""
    sources=plan.get("sourceEntries",{})
    pair=sources.get(entry["id"])
    if pair is None:return {}
    detail={"source":plan["sourcePlans"][pair[0]]}
    b=plan.get("tracking",{}).get(entry["id"])
    if b and personal(b):
        detail["shipState"]="personal"
    elif b:
        ready=isinstance(current,dict) and current.get("status")=="ready"
        state=("unverified" if not ready else "current" if current.get("shipId")==b["shipId"] and current.get("hull")==b["hull"] else "other")
        detail.update(ship=b["shipId"],shipState=state)
    elif entry["kind"]=="ship":detail["shipState"]="manual"
    return detail

def remaining_requirements(entries,work,progress,tracking=None):
    """Manual whole units and verified absolute grade/effect state."""
    needed=defaultdict(int);coins=0
    byid={e["id"]:e for e in entries};tracking=tracking or {}
    # Tracked entries are recalculated once from their complete target,
    # including work not in the frozen route if prior credit was lost.
    from engineering_planner import requirements
    tracked=[remaining for e in entries if e["id"] in tracking and (remaining:=effective_entry(e,tracking[e["id"]])) is not None]
    auto,auto_coins=requirements(tracked)
    needed.update(auto);coins+=auto_coins
    for i,t in enumerate(work):
        if t["item"] in tracking:continue
        e=byid[t["item"]];qty=e["quantity"]-progress[i]
        if not qty:continue
        ship=e["kind"]=="ship";domain="ship" if ship else "odyssey"
        def add(cost,rolls=1):
            for key,n in cost.items():needed[domain,key]+=n*rolls*qty
        kind=t["work"]
        if kind=="grade":
            for grade in range(e["from"]+1,e["to"]+1):
                recipe=DATA["blueprints"][e["blueprint"]]["grades"][str(grade)];rolls=e["rolls"][grade-1]
                add(recipe["materials"],rolls);coins+=recipe["merc"]*rolls*qty
        elif kind=="experimental":add(DATA["experimentals"][e["mods"][0]]["materials"])
        elif kind=="vendor":
            for g in range(e["from"]+1,e["to"]+1):add(DATA["equipment"][e["equipment"]]["grades"][str(g)])
        else:add(DATA["modifications"][kind]["materials"])
    return dict(needed),coins

def next_index(trip):
    tracked=trip.get("tracking",{})
    if any(review_needed(e,tracked[e["id"]]) for e in trip["entries"] if e["id"] in tracked):return None
    work=tasks(trip["entries"]);qty={e["id"]:e["quantity"] for e in trip["entries"]}
    return next((i for i,s in enumerate(trip["stops"]) if i not in trip["skipped"] and
                 any(trip["progress"][j]<qty[work[j]["item"]] for j in s["jobs"])),None)

def exact_dock(snapshot,engineer):
    nav=(snapshot or {}).get("navigationObservation")
    sys=nav.get("system") if isinstance(nav,dict) else None
    hud=(snapshot or {}).get("hudObservation")
    station=hud.get("station") if isinstance(hud,dict) else None
    if not isinstance(sys,dict) or not isinstance(station,dict):return False
    return str(sys.get("address") or "")==engineer["systemAddress"] and str(station.get("marketId") or "")==engineer["marketId"]

class ActiveTrip:
    def __init__(self,root):
        self.root=Path(root);self.scope=None;self.trip=None;self.error=False;self.page=0
        self.cache=None;self.cache_key=None
    def sync(self,scope):
        if self.scope==scope:return
        self.scope=scope;self.trip=None;self.error=False;self.page=0;self.cache=self.cache_key=None
        if scope:
            try:self.trip=read(path_for(self.root,scope[1]))
            except (OSError,ValueError,TypeError,RecursionError):self.error=True
    def save(self,value):
        if not self.scope or self.error:raise ValueError("trip unavailable")
        write(path_for(self.root,self.scope[1]),value)
        self.trip=value;self.cache=self.cache_key=None
    def matches(self,ident,revision):
        return not self.error and (self.trip["id"] if self.trip else None)==ident and (self.trip["revision"] if self.trip else 0)==revision
    def activate(self,plan,route,expected,revision):
        if not self.matches(expected,revision) or route["status"] not in ("preview","no_visits"):raise ValueError("trip changed")
        work=tasks(plan["entries"])
        candidate={"id":secrets.token_hex(16),"revision":1,"name":plan["name"],"plan":plan["id"],
            "createdAt":datetime.now(timezone.utc).isoformat(),"entries":deepcopy(plan["entries"]),
            "stops":[{"engineer":s["engineer"],"jobs":[j[0] for j in s["jobs"]]} for s in route["stops"]],
            "vendors":list(route["vendors"]),"deferred":deepcopy(route["deferred"]),"progress":[0]*len(work),"visited":[],"skipped":[]}
        if plan.get("tracking"):candidate["tracking"]=deepcopy(plan["tracking"])
        for field in ("sourcePlans","sourceEntries"):
            if field in plan:candidate[field]=deepcopy(plan[field])
        self.save(candidate);self.page=0
    def reconcile_progress(self,snapshot):
        if not self.trip or self.error or not self.trip.get("tracking"):return
        old=self.trip["tracking"];updated,changed=reconcile(old,self.trip["entries"],(snapshot or {}).get("shipEngineering"),(snapshot or {}).get("personalEquipment"))
        if updated==old:return
        candidate=deepcopy(self.trip);candidate["tracking"]=updated
        byid={e["id"]:e for e in candidate["entries"]}
        for i,t in enumerate(tasks(candidate["entries"])):
            b=updated.get(t["item"])
            if b:candidate["progress"][i]=int(task_done(byid[t["item"]],b,t["work"]))
        if changed:candidate["revision"]+=1
        try:self.save(candidate)
        except (OSError,ValueError,TypeError,RecursionError):self.error=True
    def observe(self,snapshot):
        self.reconcile_progress(snapshot)
        if not self.trip or self.error:return
        i=next_index(self.trip)
        if i is None or i in self.trip["visited"]:return
        e=ENGINEERS[str(self.trip["stops"][i]["engineer"])]
        if exact_dock(snapshot,e):
            candidate=deepcopy(self.trip);candidate["visited"].append(i);candidate["revision"]+=1
            try:self.save(candidate)
            except (OSError,ValueError,TypeError,RecursionError):self.error=True
    def change(self,kind,request,clipboard=None):
        if not self.trip or not self.matches(request["trip"],request["tripRevision"]):raise ValueError("trip changed")
        t=self.trip
        if kind=="trip_page":
            self.page=request["page"];return "Trip page loaded"
        if kind=="trip_copy":
            idx=next_index(t)
            if idx is None or clipboard is None:raise ValueError("next system unavailable")
            clipboard(ENGINEERS[str(t["stops"][idx]["engineer"])]["system"])
            return "Next engineer system copied"
        if kind=="trip_end":
            self.save(None);self.page=0;return "Engineering trip ended"
        candidate=deepcopy(t)
        if kind=="trip_progress":
            work=tasks(t["entries"]);qty={e["id"]:e["quantity"] for e in t["entries"]}
            i=request["task"];n=request["completed"]
            if not integer(i,0,len(work)-1) or not integer(n,0,qty[work[i]["item"]]):raise ValueError("task progress")
            if work[i]["item"] in t.get("tracking",{}):raise ValueError("Tracked work requires verified journal evidence")
            candidate["progress"][i]=n
        elif kind=="trip_skip":
            i=next_index(t)
            if i is None or i!=request["stop"]:raise ValueError("stop changed")
            candidate["skipped"].append(i)
        elif kind=="trip_restore":
            if request["stop"] not in t["skipped"]:raise ValueError("stop not skipped")
            candidate["skipped"].remove(request["stop"])
        else:raise ValueError("trip action")
        candidate["revision"]+=1
        self.save(candidate)
        return "Trip progress saved"
    def project(self,snapshot,*,hud=False):
        if self.error:return {"status":"storage_error"}
        if self.trip is None:return {"status":"none"}
        t=self.trip;work=tasks(t["entries"]);byid={e["id"]:e for e in t["entries"]}
        qty=[byid[j["item"]]["quantity"] for j in work];progress=t["progress"]
        bindings=t.get("tracking",{})
        review=sum(review_needed(byid[key],b) for key,b in bindings.items())
        current=next_index(t);complete=sum(progress)==sum(qty) and not review
        state="complete" if complete else "active" if current is not None else "remaining"
        stop_for={j:i for i,s in enumerate(t["stops"]) for j in s["jobs"]}
        live_progress,_=progress_view(snapshot)
        pos=actual_position(snapshot)
        deferred=dict(t["deferred"])
        def row(j):
            task=work[j];entry=byid[task["item"]];s=stop_for.get(j)
            status=None
            if s is not None:
                key=t["stops"][s]["engineer"];eng=ENGINEERS[str(key)]
                flags=[]
                access=eligible(live_progress,key,task.get("grade"))
                if access!="ready":flags.append(access)
                if eng["permit"]:flags.append("permit")
                if task.get("variant"):flags.append("variant")
                status=" · ".join(flags) or None
            result={"task":j,"item":item_label(entry),"work":work_label(task,entry),"quantity":qty[j],"completed":progress[j],
                    "stop":s,"reason":status if s is not None else deferred.get(j,"vendor")}
            detail=source_detail(t,entry,(snapshot or {}).get("shipEngineering"))
            if not hud:result.update(detail)
            elif detail:
                # Existing HUD contract: retain the bounded item/work fields,
                # not private plan/item IDs or raw ship records.
                prefix=detail["source"][:28]
                if detail.get("shipState")=="other":prefix+=" · other ship"
                elif detail.get("shipState")=="unverified":prefix+=" · ship unverified"
                elif detail.get("shipState")=="manual":prefix+=" · ship unbound"
                result["item"]=prefix+" · "+result["item"]
            if not hud and task["item"] in bindings:
                b=bindings[task["item"]];result["tracking"]=tracking_status(b,(snapshot or {}).get("shipEngineering"),(snapshot or {}).get("personalEquipment"))
                if task["work"] in ("grade","vendor"):result["verifiedGrade"]=b["credit"]
            return result
        stops=[]
        for i,s in enumerate(t["stops"]):
            eng=ENGINEERS[str(s["engineer"])]
            done=all(progress[j]==qty[j] for j in s["jobs"])
            stops.append({"index":i,"engineer":eng["name"],"system":eng["system"],"station":eng["station"],
                          "done":done,"visited":i in t["visited"],"skipped":i in t["skipped"]})
        nxt=None
        if current is not None:
            e=ENGINEERS[str(t["stops"][current]["engineer"])]
            jobs=[j for j in t["stops"][current]["jobs"] if progress[j]<qty[j]]
            nxt={**stops[current],"docked":exact_dock(snapshot,e),"distanceLy":round(math.dist(pos,e["xyz"]),2) if pos is not None else None,
                 "jobs":[row(j) for j in jobs[:8]],"jobCount":len(jobs)}
        from engineering_planner import coverage_needed
        ship=(snapshot or {}).get("materialInventory");ody=(snapshot or {}).get("odysseyInventory")
        key=(t["id"],t["revision"],ship,ody)
        if self.cache is None or self.cache_key!=key:
            needed,coins=remaining_requirements(t["entries"],work,progress,bindings)
            rows,_=coverage_needed(needed,coins,ship,ody)
            self.cache={"shortageCount":sum(r["missing"] is not None and r["missing"]>0 for r in rows),
                        "unknownCount":sum(r["missing"] is None for r in rows),
                        "shortages":[{"name":r["name"],"missing":r["missing"]} for r in rows if r["missing"] is not None and r["missing"]>0][:8]}
            self.cache_key=key
        out={"status":state,"name":t["name"],"unitsDone":sum(progress),"unitsTotal":sum(qty),
             "visitsDone":len(t["visited"]),"stopsDone":sum(s["done"] for s in stops),"stopsTotal":len(stops),
             "next":nxt,**self.cache}
        if hud:
            if nxt:
                out["next"]={k:v for k,v in nxt.items() if k!="index"}
                out["next"]["jobs"]=[{k:v for k,v in j.items() if k not in ("task","stop")} for j in nxt["jobs"]]
            return out
        # Compact page keeps a full wishlist plus active trip inside the Deck frame cap.
        ordered=sorted(range(len(work)),key=lambda j:(current is None or stop_for.get(j)!=current,progress[j]==qty[j],j))
        self.page=min(self.page,max(0,(len(ordered)-1)//PAGE))
        return {**out,"id":t["id"],"revision":t["revision"],"sourceCount":len(t.get("sourcePlans",{})),"trackingCount":len(bindings),"trackingReview":review,
                "trackingLastVerified":sum(tracking_status(b,(snapshot or {}).get("shipEngineering"),(snapshot or {}).get("personalEquipment"))!="live" for b in bindings.values()),"stops":[{k:v for k,v in s.items() if k not in ("station","system","engineer")} | {"engineer":s["engineer"]} for s in stops],
                "jobs":[row(j) for j in ordered[self.page*PAGE:(self.page+1)*PAGE]],"page":self.page,"total":len(ordered),"more":(self.page+1)*PAGE<len(ordered)}
