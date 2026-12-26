"""Wishlist work units, verified catalogue candidates and local access evidence.

Recommendations are per work unit, not an optimized travel route. No navigation
authority, provider requests or writes beyond the existing local wishlist.
"""
import math
from engineer_catalogue import DATA

ENGINEERS=DATA["engineers"]
MAX_ASSIGNMENTS=120
STATES={"unlocked","invited","known","barred","unknown","locked"}

def static_directory():
    # This is the once-per-renderer, non-personal reference data.
    return {"engineers":ENGINEERS,"engineerRevision":DATA["revision"]}

def engineer_id(value):
    return type(value) is int and str(value) in ENGINEERS

def units(entry):
    """Each work item carries an explicit candidate set; never infer new recipes."""
    item=entry["id"];result=[]
    def add(work,grade,options,variant=None):
        result.append({"item":item,"work":work,"grade":grade,"options":options,"variant":variant})
    if entry["kind"]=="ship":
        group=entry["equipment"];bp=entry["blueprint"]
        if entry["from"]<entry["to"]:
            grades=DATA["shipGrades"].get(group,{}).get(bp,{})
            lists=[set(grades.get(str(g),[])) for g in range(entry["from"]+1,entry["to"]+1)]
            opts=sorted(set.intersection(*lists)) if lists else []
            add("grade",entry["to"],opts)
        for effect in entry["mods"]:
            opts=DATA["experimentals"].get(group,{}).get(effect,[])
            add("experimental",1,opts,DATA["variant"].get(effect) if group=="missiles" else None)
    else:
        if entry["from"]<entry["to"]:add("vendor",None,[])
        for mod in entry["mods"]:add(mod,None,DATA["ody"].get(mod,[]))
    return result

def task_id(task):
    return task["item"]+":"+task["work"]

def tasks(entries):
    return [task for entry in entries for task in units(entry)]

def eligible(progress,key,grade=None):
    state,rank,_=progress.get(str(key),["unknown",None,None])
    if state=="unlocked":
        if grade is None:return "ready"
        if rank is None:return "rank_unknown"
        return "ready" if rank>=grade else "rank_up"
    return "unknown" if state=="unknown" else state

def progress_view(snapshot):
    v=(snapshot or {}).get("engineerProgress")
    if not isinstance(v,dict) or v.get("status") not in ("observed","partial"):
        return {},None
    raw=v.get("rows")
    if not isinstance(raw,dict):return {},None
    rows={}
    for key,row in raw.items():
        if key not in ENGINEERS or not isinstance(row,list) or len(row)!=3:continue
        state,rank,towards=row
        if not isinstance(state,str) or state not in STATES:continue
        if rank is not None and (type(rank) is not int or not 1<=rank<=5):continue
        if towards is not None and (type(towards) is not int or not 0<=towards<=100):continue
        if state!="unlocked" or ENGINEERS[key]["kind"]=="odyssey":rank=towards=None
        rows[key]=[state,rank,towards]
    updated=v.get("updatedAt")
    return rows,updated if isinstance(updated,str) and len(updated)<=40 else None

def actual_position(snapshot):
    nav=(snapshot or {}).get("navigationObservation")
    sys=nav.get("system") if isinstance(nav,dict) else None
    coords=sys.get("coordinates") if isinstance(sys,dict) else None
    if isinstance(coords,list) and len(coords)==3 and all(type(x) in (int,float) and math.isfinite(x) and abs(x)<1e6 for x in coords):
        return coords
    return None

def assignment_view(entries,saved,snapshot):
    progress,observed=progress_view(snapshot)
    coords=actual_position(snapshot)
    ranked={"ready":0,"rank_up":1,"rank_unknown":2,"unknown":3}
    preferred={}
    rows=[]
    for task in tasks(entries):
        grade=task["grade"];options=task["options"]
        selected=saved.get(task_id(task))
        if selected not in options:selected=None
        def sort_key(key):
            state=eligible(progress,key,grade)
            match=preferred.get(task["item"])==key and task["work"]=="experimental"
            eng=ENGINEERS[str(key)]
            dist=math.dist(coords,eng["xyz"]) if coords is not None else 0
            return (ranked.get(state,9),not match,dist,eng["name"].casefold())
        ordered=sorted(options,key=sort_key)
        # Do not automatically assign someone explicitly blocked, invited
        # or merely known. Unknown access may be suggested, never certified.
        suggested=next((key for key in ordered if eligible(progress,key,grade) in ranked),None)
        if task["work"]=="grade":preferred[task["item"]]=selected or suggested
        rows.append({k:v for k,v in {**task,"options":ordered,"selected":selected,"suggested":suggested}.items() if v is not None})
    return {"work":rows,"progress":progress,"observedAt":observed,"distanceAvailable":coords is not None}
