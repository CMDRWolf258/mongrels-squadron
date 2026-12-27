"""Bounded, private wishlist itinerary preview. No navigation or provider writes.

The objective is lexicographic: keep manual choices, prefer the nearby region
when selected, prefer evidence of access,
minimize distinct workshops, then minimize open-path straight-line LY. This is
not a jump plot or an unlock/permit guarantee.
"""
import math
from engineer_assignment import ENGINEERS, actual_position, eligible, progress_view

ACCESS = {"ready": 0, "rank_up": 1, "rank_unknown": 2, "unknown": 3}
# Bounded exact set-cover search; exact path ordering only for small stop sets.
COVER_LIMIT = 6000
EXACT_STOPS = 11

def origin(snapshot):
    nav=(snapshot or {}).get("navigationObservation")
    system=nav.get("system") if isinstance(nav,dict) else None
    xyz=actual_position(snapshot)
    name=system.get("name") if isinstance(system,dict) else None
    if xyz is None or not isinstance(name,str) or not name.strip() or len(name)>256:
        return None
    return {"name":name,"xyz":list(xyz)}

def context_key(snapshot):
    start=origin(snapshot)
    progress,_=progress_view(snapshot)
    return (start,tuple(sorted((k,tuple(v)) for k,v in progress.items())))

def route_length(order,start,positions):
    distance=0.0
    for key in order:
        distance+=math.dist(start,positions[key])
        start=positions[key]
    return distance

def nearest_order(keys,start,positions,predecessors=None):
    pending=set(keys);visited=set();order=[]
    predecessors=predecessors or {}
    while pending:
        choices=[k for k in pending if predecessors.get(k,set())<=visited]
        if not choices:return None
        key=min(choices,key=lambda k:(math.dist(start,positions[k]),k))
        order.append(key);pending.remove(key);visited.add(key);start=positions[key]
    return order

def cover(options,start,positions,limit=COVER_LIMIT):
    """Minimum distinct providers under the already-filtered access tiers.

    Search branches on the least flexible uncovered task. Greedy incumbent
    guarantees a complete solution even if bounded enumeration is exhausted.
    """
    if not options:return set(),True
    # Repeated fleet tasks with identical provider sets do not change the
    # covering problem. Coalesce the search only; retain every actual job.
    options=[list(keys) for keys in dict.fromkeys(tuple(sorted(choices)) for choices in options)]
    masks={}
    for i,choices in enumerate(options):
        for key in choices:masks[key]=masks.get(key,0)|(1<<i)
    full=(1<<len(options))-1
    forced={x[0] for x in options if len(x)==1}
    initial=0
    for key in forced:initial|=masks[key]
    greedy=set(forced);covered=initial
    while covered!=full:
        candidates=[k for k in masks if masks[k]&~covered]
        key=min(candidates,key=lambda k:(-(masks[k]&~covered).bit_count(),math.dist(start,positions[k]),k))
        greedy.add(key);covered|=masks[key]
    def score(chosen):
        order=nearest_order(chosen,start,positions)
        return (len(chosen),route_length(order,start,positions),tuple(sorted(chosen)))
    best=greedy;best_score=score(best);seen=set();steps=0;limited=False
    def visit(chosen,covered):
        nonlocal best,best_score,steps,limited
        if steps>=limit:
            limited=True;return
        state=frozenset(chosen)
        if state in seen:return
        seen.add(state);steps+=1
        if covered==full:
            candidate=score(chosen)
            if candidate<best_score:best=set(chosen);best_score=candidate
            return
        if len(chosen)>=best_score[0]:return
        remaining=full&~covered
        gain=max((m&remaining).bit_count() for m in masks.values())
        if len(chosen)+(remaining.bit_count()+gain-1)//gain>best_score[0]:return
        i=min((i for i in range(len(options)) if remaining&(1<<i)),key=lambda i:(len(options[i]),i))
        for k in sorted(options[i],key=lambda k:(-(masks[k]&remaining).bit_count(),math.dist(start,positions[k]),k)):
            visit(chosen|{k},covered|masks[k])
            if limited:return
    visit(forced,initial)
    return best,not limited

def order_workshops(keys,start,positions,predecessors):
    """Open-path order with first-grade-before-experimental constraints.

    Exact dynamic programming for small acyclic sets; deterministic nearest
    feasible neighbor and bounded 2-opt for larger ones. Cycles are reported
    to the task scheduler, which can schedule necessary revisits.
    """
    keys=sorted(keys)
    if not keys:return [],True
    order=nearest_order(keys,start,positions,predecessors)
    if order is None:return None,False
    if len(keys)<=EXACT_STOPS:
        n=len(keys);idx={k:i for i,k in enumerate(keys)}
        need=[sum(1<<idx[p] for p in predecessors.get(k,set())) for k in keys]
        dist=[[math.dist(positions[a],positions[b]) for b in keys] for a in keys]
        dp={}
        for i,k in enumerate(keys):
            if not need[i]:dp[1<<i,i]=(math.dist(start,positions[k]),(k,))
        for mask in range(1,1<<n):
            for i in range(n):
                previous=dp.get((mask,i))
                if previous is None:continue
                for j,k in enumerate(keys):
                    if mask&(1<<j) or need[j]&~mask:continue
                    key=(mask|(1<<j),j);candidate=(previous[0]+dist[i][j],previous[1]+(k,))
                    if key not in dp or candidate<dp[key]:dp[key]=candidate
        return list(min(value for (mask,_),value in dp.items() if mask==(1<<n)-1)[1]),True
    # Improve a feasible path without breaking precedence.
    def feasible(path):
        rank={k:i for i,k in enumerate(path)}
        return all(rank[p]<rank[k] for k in path for p in predecessors.get(k,set()))
    for _ in range(5):
        old=route_length(order,start,positions);best=order;cost=old
        for i in range(len(order)-1):
            for j in range(i+1,len(order)):
                trial=order[:i]+order[i:j+1][::-1]+order[j+1:]
                if feasible(trial):
                    value=route_length(trial,start,positions)
                    if value+1e-8<cost:best=trial;cost=value
        if best is order:break
        order=best
    return order,False

def travel_region(key):
    return "Colonia" if ENGINEERS[str(key)]["region"]=="Colonia" else "Bubble / Witch Head"

def preview(entries,assignment,snapshot,preference="local"):
    """Compact indexes refer to assignment.work in the same wishlist frame."""
    start=origin(snapshot)
    nearby=None
    if start is not None:
        nearest=min((int(k) for k in ENGINEERS),key=lambda k:(math.dist(start["xyz"],ENGINEERS[str(k)]["xyz"]),k))
        nearby=travel_region(nearest)
    work=assignment["work"];progress=assignment["progress"]
    items={e["id"]:e for e in entries}
    vendors=[];deferred={};choices={};grade_by_item={}
    for i,t in enumerate(work):
        if t["work"]=="vendor":vendors.append(i);continue
        if t["work"]=="grade":grade_by_item[t["item"]]=i
        selected=t.get("selected")
        if selected is not None:
            state=eligible(progress,selected,t.get("grade"))
            if state not in ACCESS:deferred[i]="manual_"+state
            else:choices[i]=[selected]
            continue
        options=[k for k in t["options"] if eligible(progress,k,t.get("grade")) in ACCESS]
        if not options:
            deferred[i]="no_provider" if not t["options"] else "unlock_required"
            continue
        # Avoid a potentially 22,000-LY automatic detour when viable
        # compatibility exists near the commander. All-regions mode puts
        # access first regardless of distance. Manual choices remain pinned.
        def tier(k):
            remote=bool(preference=="local" and nearby and travel_region(k)!=nearby)
            return remote,ACCESS[eligible(progress,k,t.get("grade"))],bool(ENGINEERS[str(k)]["permit"])
        best=min(map(tier,options))
        choices[i]=[k for k in options if tier(k)==best]
    dependencies={}
    for i,t in enumerate(work):
        if t["work"]=="experimental" and items[t["item"]]["from"]==0:
            grade=grade_by_item.get(t["item"])
            if grade is not None:
                if grade not in choices:
                    choices.pop(i,None);deferred.setdefault(i,"blueprint_first")
                elif i in choices:dependencies[i]=grade
    result={"status":"preview","origin":start["name"] if start else None,"stops":[],
            "vendors":vendors,"deferred":[[i,reason] for i,reason in sorted(deferred.items())],
            "workshops":0,"distanceLy":None,"coverExact":False,"orderExact":False,
            "preference":preference,"nearby":nearby}
    if not choices:
        result["status"]="no_visits";return result
    if start is None:
        result["status"]="no_position";return result
    xyz=start["xyz"];positions={int(k):v["xyz"] for k,v in ENGINEERS.items()}
    selected,exact=cover(list(choices.values()),xyz,positions)
    # Select from the optimal/bounded covering set, preferring co-location
    # of the grade and experimental whenever the grade has a route choice.
    assigned={}
    for i in choices:
        t=work[i];grade=grade_by_item.get(t["item"])
        same=assigned.get(grade) if t["work"]=="experimental" else None
        assigned[i]=min(set(choices[i])&selected,key=lambda k:(k!=same,math.dist(xyz,positions[k]),k))
    per_stop={}
    for i,k in assigned.items():per_stop.setdefault(k,[]).append(i)
    predecessors={k:set() for k in per_stop}
    for dependent,prior in dependencies.items():
        a,b=assigned[prior],assigned[dependent]
        if a!=b:predecessors[b].add(a)
    order,path_exact=order_workshops(per_stop,xyz,positions,predecessors)
    # Cyclic dependencies may require revisiting a workshop. Preserve the
    # first-grade condition instead of silently publishing an impossible order.
    if order is None:
        order,_=order_workshops(per_stop,xyz,positions,{})
        path_exact=False
    completed=set();late={};stops=[];last=xyz;total=0.0
    def add_stop(key,indices):
        nonlocal last,total
        if not indices:return
        indices=sorted(indices,key=lambda i:(work[i]["work"]=="experimental",i))
        distance=math.dist(last,positions[key]);total+=distance;last=positions[key]
        jobs=[]
        for i in indices:
            task=work[i];state=eligible(progress,key,task.get("grade"))
            flags=[]
            if state!="ready":flags.append(state)
            if ENGINEERS[str(key)]["permit"]:flags.append("permit")
            if nearby and travel_region(key)!=nearby:flags.append("remote_region")
            if task.get("variant"):flags.append("variant")
            if i in dependencies:
                prior=dependencies[i];pk=assigned[prior]
                if eligible(progress,pk,work[prior].get("grade"))!="ready" or ENGINEERS[str(pk)]["permit"]:
                    flags.append("blueprint_review")
            jobs.append([i,flags]);completed.add(i)
        stops.append({"engineer":key,"legLy":round(distance,2),"jobs":jobs})
    for key in order:
        now=[]
        for i in sorted(per_stop[key],key=lambda i:(work[i]["work"]=="experimental",i)):
            prior=dependencies.get(i)
            if prior is not None and prior not in completed and prior not in now:
                late.setdefault(key,[]).append(i)
            else:now.append(i)
        add_stop(key,now)
    if late:
        path_exact=False
        for key in nearest_order(late,last,positions):add_stop(key,late[key])
    result.update(stops=stops,workshops=len(per_stop),distanceLy=round(total,2),
                  coverExact=exact,orderExact=path_exact)
    return result
