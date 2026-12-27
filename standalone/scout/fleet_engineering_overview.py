"""Read-only local fleet engineering overview.

Observed fitted-loadout metrics and explicitly tracked wishlist targets are
different evidence. Never infer a ship's desired build or completion from
its hull/name, from unbound entries, or from a historical journal observation.
"""
from collections import Counter,defaultdict
from engineer_progress import instant
from ship_engineering import validated_fleet_entry
from ship_wishlist_progress import effective_entry,status as tracking_status

SHIP_PAGE=12
TARGET_PAGE=12
MATERIAL_PAGE=24

def observations(archive,current):
    known={s["shipId"]:{**s,"status":"historical"} for s in archive}
    live=None
    if isinstance(current,dict) and current.get("status")=="ready":
        try:
            live={**validated_fleet_entry({k:current[k] for k in ("shipId","hull","name","timestamp","rows")}),"status":"ready"}
        except (KeyError,ValueError,TypeError,RecursionError,UnicodeError,OverflowError):pass
        if live:
            old=known.get(live["shipId"])
            if old is None or instant(live["timestamp"])>=instant(old["timestamp"]):
                known[live["shipId"]]=live
    return known,live

def grouped_targets(plans):
    groups=defaultdict(list);unbound=[]
    for plan in plans:
        manual=personal=0
        for entry in plan["entries"]:
            binding=plan.get("tracking",{}).get(entry["id"])
            if binding and "shipId" in binding:
                groups[binding["shipId"]].append((plan,entry,binding))
            elif entry["kind"]=="ship":manual+=1
            else:personal+=1
        if manual or personal:unbound.append({"id":plan["id"],"name":plan["name"],"ship":manual,"personal":personal})
    return groups,unbound

def observed_metrics(value):
    if not value:return None
    rows=value["rows"]
    engineered=[r for r in rows if not r["issue"] and type(r["grade"]) is int and r["grade"]>0]
    return {"fitted":len(rows),"engineered":len(engineered),"g5":sum(r["grade"]==5 and r["quality"]==1 for r in engineered),
            "effects":sum(bool(r["experimental"]) for r in engineered),"review":sum(bool(r["issue"]) for r in rows)}

def target_summary(targets,observed,current,stock,coverage):
    current=current if observed and observed["status"]=="ready" else None
    hulls={b["hull"] for _,_,b in targets}
    slots=Counter(b["slot"] for _,_,b in targets)
    conflicts={slot for slot,n in slots.items() if n>1}
    identity_conflict=len(hulls)>1 or bool(observed and hulls and observed["hull"] not in hulls)
    remaining=[]
    for _,e,b in targets:
        r=effective_entry(e,b)
        if r is not None:remaining.append(r)
    blocked=bool(conflicts or identity_conflict)
    # No stock totals for alternative or contradictory physical targets.
    rows,coins=coverage(remaining,stock,None) if targets and not blocked else ([],None)
    complete=len(targets)-len(remaining)
    summary={"count":len(targets),"complete":None if blocked else complete,"remaining":None if blocked else len(remaining),
             "percent":(100*complete//len(targets)) if targets and not blocked else None,
             "overlaps":len(conflicts),"identityConflict":identity_conflict,
             "lastVerified":sum(tracking_status(b,current)=="last_verified" for _,_,b in targets),
             "unmatched":sum(not b["matched"] for _,_,b in targets),
             "newerArchive":sum(bool(observed and observed["status"]=="historical" and instant(observed["timestamp"])>instant(b["at"]))
                                for _,_,b in targets),
             "short":None if blocked or not targets else sum(r["missing"] is not None and r["missing"]>0 for r in rows),
             "unknown":None if blocked or not targets else sum(r["missing"] is None for r in rows),"merc":coins}
    return summary,rows,conflicts

def page_slice(items,page,size):
    page=min(page,max(0,(len(items)-1)//size))
    return {"rows":items[page*size:(page+1)*size],"page":page,"total":len(items),"more":(page+1)*size<len(items)}

def overview(plans,archive,current,stock,coverage,ship_page,selected,plan_id,target_page,material_page,archive_error):
    known,live=observations(archive,current)
    groups,unbound=grouped_targets(plans)
    ids=set(known)|set(groups)
    live_id=live["shipId"] if live else None
    order=sorted(ids,key=lambda ship:(ship!=live_id,ship not in groups,
                 (known.get(ship) or {}).get("name","").casefold(),ship))
    if selected not in ids:
        selected=order[0] if order else None
        plan_id=None;target_page=material_page=0
    ships=[];detail=None
    for ship in order:
        observed=known.get(ship);targets=groups.get(ship,[])
        hulls={b["hull"] for _,_,b in targets}
        summary,rows,conflicts=target_summary(targets,observed,live,stock,coverage)
        record={"shipId":ship,"name":observed["name"] if observed else "Ship #"+str(ship),
                "hull":observed["hull"] if observed else next(iter(hulls)) if len(hulls)==1 else None,
                "timestamp":observed["timestamp"] if observed else None,
                "status":observed["status"] if observed else "unobserved","current":ship==live_id,
                "canOpenBuild":ship==live_id or ship in known,
                "observed":observed_metrics(observed),"targets":summary}
        ships.append(record)
        if ship!=selected:continue
        options={}
        for p,e,b in targets:
            option=options.setdefault(p["id"],{"id":p["id"],"name":p["name"],"count":0})
            option["count"]+=1
        if plan_id not in options:plan_id=None
        chosen=[t for t in targets if plan_id is None or t[0]["id"]==plan_id]
        if plan_id is not None:summary,rows,conflicts=target_summary(chosen,observed,live,stock,coverage)
        target_rows=[]
        for p,e,b in chosen:
            target_rows.append({"plan":p["id"],"slot":b["slot"],"item":e["label"],"group":e["equipment"],
                "blueprint":e["blueprint"],"grade":b["credit"],"to":e["to"],"effect":b["effect"],"effectDone":b["effectDone"],
                "matched":b["matched"],"complete":effective_entry(e,b) is None,"status":tracking_status(b,live if observed and observed["status"]=="ready" else None),
                "at":b["at"],"hull":b["hull"],"overlap":b["slot"] in conflicts})
        target_rows.sort(key=lambda r:(r["complete"],r["slot"],r["plan"]))
        detail={"ship":record,"plan":plan_id,"plans":list(options.values()),"targets":summary,
                "work":page_slice(target_rows,target_page,TARGET_PAGE),"materials":page_slice(rows,material_page,MATERIAL_PAGE)}
    return {"fleet":page_slice(ships,ship_page,SHIP_PAGE),"selected":selected,"detail":detail,
            "observedCount":len(known),"trackedCount":len(groups),"archiveError":archive_error,
            "unbound":unbound}
