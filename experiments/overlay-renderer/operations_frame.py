"""Display only: existing site feed owns order progress and trade estimates."""
from datetime import datetime,timezone
from frame_contract import mapping,fresh
from logistics_frame import display_label
from commodity_labels import commodity_display
from mining_frame import number
from survey_frame import observed_time
from foot_mission_frame import sanitize_foot_missions

MAX=9007199254740991
STATES=("CURRENT","STALE / UNVERIFIED","SAVED / UNVERIFIED")
def count(v,limit=1000000):
    return v if type(v) is int and 0<=v<=limit else None

def text_fields(row,keys):
    return {k:v for k in keys.split() if (v:=display_label(row.get(k))) is not None}

def order(row,current,now=None):
    row=mapping(row)
    result=text_fields(row,"system task priority faction")
    if "task" not in result: return None
    result.setdefault("system","Squad-wide")
    if current:
        cycle=observed_time(row.get("workCycleEndsAt"))
        if cycle is not None:result["workCycleEndsAt"]=cycle.isoformat()
        p=mapping(row.get("progress"))
        target=number(p.get("target"),0,MAX)
        done=number(p.get("current"),0,MAX)
        percent=number(p.get("percent"),0,100)
        status=p.get("coverageState")
        if status not in ("complete","partial","unavailable","no_sources","stale"): status="unavailable"
        observed=observed_time(p.get("observedAt"))
        if observed is None: status="unavailable"
        elif now is not None and not -5<=(now-observed).total_seconds()<=600: status="stale"
        if cycle is not None and now is not None and now>=cycle:status="stale"
        if status=="complete" and target and done is not None:
            result["progress"]={"target":target,"current":done,"percent":percent,
                "met":p.get("met") if type(p.get("met")) is bool else None,
                "coverageState":status,**text_fields(p,"unit observedAt cacheStatus")}
        elif target is not None or p.get("coverageState"):
            result["progress"]={"coverageState":status,**text_fields(p,"unit observedAt cacheStatus")}
            subtotal=number(p.get("recordedSubtotal"),-MAX,MAX)
            if status in ("partial","no_sources") and subtotal is not None:
                result["progress"]["recordedSubtotal"]=subtotal
            if target is not None: result["progress"]["target"]=target
    return result

def route(row,current):
    row=mapping(row)
    result=text_fields(row,"title state priority")
    if not result.get("title"): return None
    if current:
        for k in ("loopProfit","profitPerTon"):
            v=number(row.get(k),-MAX,MAX)
            if v is not None: result[k]=v
    legs=row.get("legs")
    if not isinstance(legs,list) or not legs:
        legs=[{"commodity":row.get("commodity"),"sourceSystem":row.get("originSystem"),
               "sourceStation":row.get("originStation"),"destinationSystem":row.get("destinationSystem"),
               "destinationStation":row.get("destinationStation")}]
    result["legs"]=[]
    for raw in legs[:3]:
        leg=mapping(raw)
        item=text_fields(leg,"sourceSystem sourceStation destinationSystem destinationStation")
        if commodity:=commodity_display(leg.get("commodity")):item["commodity"]=commodity
        if current:
            for k in ("buyPrice","sellPrice","profitPerTon","tripProfit"):
                v=number(leg.get(k),-MAX if "Profit" in k or k=="profitPerTon" else 0,MAX)
                if v is not None: item[k]=v
        result["legs"].append(item)
    prior=count(row.get("legsOmitted"))
    if prior and len(result["legs"])!=3: return None
    result["legsOmitted"]=max(0,len(legs)-3)+(prior or 0)
    return result

def sanitize(value,connected,kind,now=None):
    row=mapping(value)
    state=row.get("state")
    if state not in STATES or (state=="CURRENT" and connected is not True): return None
    if kind=="trade" and state=="SAVED / UNVERIFIED": return None
    key,limit,fn=("orders",5,order) if kind=="mission" else ("routes",4,route)
    raw=row.get(key)
    if not isinstance(raw,list): return None
    items=[]
    for item in raw[:limit]:
        clean=fn(item,state=="CURRENT",now) if kind=="mission" else fn(item,state=="CURRENT")
        if clean is None: return None
        items.append(clean)
    omitted=count(row.get("omitted"))
    if kind!="mission" and omitted and len(items)!=limit: return None
    result={"state":state,key:items,"omitted":max(0,len(raw)-limit)+(omitted or 0),
            "total":count(row.get("total"))}
    if result["total"] is not None and result["total"]<len(items)+result["omitted"]: result["total"]=None
    if kind=="mission" and row.get("coverageUnknown") is True:result["coverageUnknown"]=True
    result.update(text_fields(row,"generatedAt filter"))
    return result

def sanitize_mission(value,connected,now=None):
    if mapping(value).get("mode")=="FOOT":return sanitize_foot_missions(value,connected)
    return sanitize(value,connected,"mission",now)
def sanitize_trade(value,connected): return sanitize(value,connected,"trade")

def mission_view(mission,selected="all",context=""):
    """Project a display scope without treating the server cap as the full board."""
    raw=mission.get("orders")
    rows=[r for r in raw if isinstance(r,dict)] if isinstance(raw,list) else []
    def norm(v):return " ".join(v.split()).casefold() if isinstance(v,str) else ""
    priority={"critical":0,"urgent":0,"high":1,"priority":1,"normal":2,"standard":2,"medium":2,"low":3}
    context=norm(context)
    total=count(mission.get("orderCount"),10**7)
    if total is not None and total<len(rows):total=None
    if selected!="all":
        wanted=norm(selected)
        systems=mission.get("systems")
        names={norm(v) for v in systems if isinstance(v,str)} if isinstance(systems,list) else set()
        names.update(norm(r.get("system")) for r in rows)
        if wanted not in names and total==len(rows):selected="all"
    if selected!="all":
        wanted=norm(selected)
        filtered=[r for r in rows if norm(r.get("system"))==wanted]
        full=total==len(rows)
        coverage=mapping(mission.get("orderCoverage"))
        values=coverage.get("systemCounts")
        qualified=(total is not None and count(coverage.get("total"),10**7)==total and
                   count(coverage.get("returned"),10**7)==len(rows) and count(coverage.get("omitted"),10**7)==total-len(rows))
        matches=[count(r.get("count"),10**7) for r in values if isinstance(r,dict) and norm(r.get("system"))==wanted] if qualified and isinstance(values,list) else []
        scoped=matches[0] if len(matches)==1 and matches[0] is not None and len(filtered)<=matches[0]<=total else None
        total=len(filtered) if full else scoped
        rows=filtered
    def sort_key(row):
        rank=priority.get(norm(row.get("priority")),4)
        local=bool(context and norm(row.get("system"))==context)
        return (0 if rank==0 else 1 if local else 2,rank,not local,norm(row.get("system")),norm(row.get("id")),norm(row.get("task")))
    rows=sorted(rows,key=sort_key)
    return {"orders":rows,"total":total,"filter":selected,
            "omitted":max(0,total-len(rows)) if total is not None else 0,
            "coverageUnknown":total is None}

def operations_frame(snapshot,*,connected,age,mission_filter="all",trade_selection=None,now=None):
    available=fresh(connected,age)
    frame={"schema":1,"connected":available}
    state=mapping(snapshot)
    feed=mapping(state.get("siteFeed"))
    status=mapping(state.get("siteFeedStatus"))
    now=now or datetime.now(timezone.utc)
    generated=observed_time(feed.get("generatedAt"))
    current=available and status.get("ok") is True and generated is not None and -5<=(now-generated).total_seconds()<=300
    evidence="CURRENT" if current else "STALE / UNVERIFIED"
    mission=mapping(feed.get("mission"))
    raw=mission.get("orders")
    if isinstance(raw,list):
        location=mapping(state.get("system")).get("name") if available else ""
        value={"state":evidence,**mission_view(mission,mission_filter,location),
               "generatedAt":feed.get("generatedAt")}
    else:
        saved=mapping(state.get("savedSquadron"))
        value={"state":"SAVED / UNVERIFIED","orders":saved.get("orders"),"generatedAt":saved.get("generatedAt")} if saved.get("readOnly") is True else None
    projected=sanitize_mission(value,available,now)
    if projected is not None: frame["mission"]=projected
    trade=mapping(feed.get("trade"))
    raw=trade.get("routes")
    if isinstance(raw,list):
        rows=[r for r in raw if isinstance(r,dict)]
        selection=mapping(trade_selection)
        custom=selection.get("mode")=="custom"
        if custom:
            ids=selection.get("selectedIds")
            ids=set(v for v in ids if isinstance(v,str)) if isinstance(ids,list) else set()
            rows=[r for r in rows if isinstance(r.get("id"),str) and r["id"] in ids]
        projected=sanitize_trade({"state":evidence,"routes":rows,
            "total":len(rows) if custom else trade.get("activeCount"),
            "filter":"selected" if custom else "all","generatedAt":feed.get("generatedAt")},available)
        if projected is not None: frame["trade"]=projected
    return frame
