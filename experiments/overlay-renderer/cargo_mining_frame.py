"""Read-only inventory and mining projections, never a cargo or price authority."""
from datetime import datetime,timezone
from frame_contract import mapping,fresh
from logistics_frame import display_label
from commodity_labels import commodity_display
from survey_frame import observed_time
from mining_frame import number
from backpack_frame import sanitize_backpack

MAX_ROWS=12
MAX_COUNT=10**9
MAX_CREDITS=9007199254740991

def count(v,limit=MAX_COUNT):
    return v if type(v) is int and 0<=v<=limit else None

def manifest(rows,kind):
    if not isinstance(rows,list): return None,0
    clean=[]
    for raw in rows[:MAX_ROWS]:
        row=mapping(raw)
        name=commodity_display(row.get("name"),row.get("key"))
        qty=count(row.get("count"))
        if not name or qty is None: return None,0
        item={"name":name,"count":qty}
        if kind=="cargo":
            reserved=count(row.get("missionCount"))
            item["missionCount"]=reserved if reserved is not None and reserved<=qty else None
        clean.append(item)
    return clean,max(0,len(rows)-MAX_ROWS)

def clean_hold(value):
    row=mapping(value)
    used,capacity,free,limpets=(count(row.get(k)) for k in ("used","capacity","free","limpets"))
    if used is None: return None
    if capacity is None or used>capacity:
        capacity=free=None
    elif free!=capacity-used:
        free=None
    if limpets is not None and limpets>used: limpets=None
    return {"used":used,"capacity":capacity,"free":free,"limpets":limpets}

def sanitize_cargo(value,connected):
    row=mapping(value)
    if row.get("mode")=="FOOT":return sanitize_backpack(row,connected)
    if connected is not True or row.get("verifiedShipHold") is not True: return None
    hold=clean_hold(row)
    if hold is None: return None
    result={"verifiedShipHold":True,**hold}
    if row.get("transferTracked") is True:
        result.update(transferTracked=True,partial=row.get("partial") is True)
    if row.get("lastObserved") is True:
        result.update(lastObserved=True,partial=row.get("partial") is True)
    stamp=display_label(row.get("updatedAt"))
    if stamp: result["updatedAt"]=stamp
    for key,kind in (("items","cargo"),("stolenItems","stolen")):
        rows,extra=manifest(row.get(key),kind)
        if rows is not None:
            prior=count(row.get(key+"Omitted"))
            if prior is not None and prior and len(rows)!=MAX_ROWS: return None
            result[key]=rows
            result[key+"Omitted"]=extra+(prior or 0)
    needs=row.get("missionNeeds")
    if isinstance(needs,list) and row.get("lastObserved") is not True:
        result["missionNeeds"]=[]
        for raw in needs[:MAX_ROWS]:
            n=mapping(raw)
            name=commodity_display(n.get("name"),n.get("key"))
            if not name: return None
            item={"name":name,"faction":display_label(n.get("faction")) or "Faction unknown",
                  "nextRun":n.get("nextRun") is True}
            for k in ("inHold","remaining","stillNeeded"): item[k]=count(n.get(k))
            result["missionNeeds"].append(item)
        prior=count(row.get("missionNeedsOmitted"))
        if prior and len(result["missionNeeds"])!=MAX_ROWS: return None
        result["missionNeedsOmitted"]=max(0,len(needs)-MAX_ROWS)+(prior or 0)
    return result

def sanitize_session(value,connected):
    row=mapping(value)
    if connected is not True or row.get("status") not in ("active","ended"): return None
    elapsed=count(row.get("elapsedSeconds"))
    total=count(row.get("refinedTons"))
    if elapsed is None or total is None: return None
    result={"status":row["status"],"elapsedSeconds":elapsed,"refinedTons":total,
            "refinedPerHour":number(row.get("refinedPerHour"),0,MAX_COUNT) if elapsed>=60 else None}
    # Additive source breakdown: old Scout versions have only the aggregate.
    # Never hide valid aggregate output because an optional split is absent
    # or inconsistent; the renderer simply omits the split.
    ship, surface = (count(row.get(k)) for k in ("shipRefinedTons","surfaceRefinedTons"))
    if ship is not None and surface is not None and ship + surface == total:
        result.update(shipRefinedTons=ship,surfaceRefinedTons=surface)
    for k in ("system","endReason"):
        v=display_label(row.get(k))
        if v: result[k]=v
    for key in ("refined","surfacePickups"):
        rows,extra=manifest(row.get(key),"mining")
        if rows is None: return None
        prior=count(row.get(key+"Omitted"))
        if prior and len(rows)!=MAX_ROWS: return None
        result[key]=rows
        result[key+"Omitted"]=extra+(prior or 0)
    displayed=sum(r["count"] for r in result["refined"])
    if displayed>total or not result["refinedOmitted"] and displayed!=total: return None
    source=mapping(row.get("priceSource"))
    timestamp=display_label(source.get("timestamp"))
    station=display_label(source.get("station"))
    if timestamp and station and observed_time(timestamp):
        result["priceSource"]={"station":station,"timestamp":timestamp}
        system=display_label(source.get("system"))
        if system: result["priceSource"]["system"]=system
        result["outputValue"]=count(row.get("outputValue"),MAX_CREDITS)
        result["revenuePerHour"]=count(row.get("revenuePerHour"),MAX_CREDITS) if elapsed>=60 else None
    else:
        result["outputValue"]=result["revenuePerHour"]=None
    # Hold metrics belong to the cargo panel; never conflate inventory and output.
    return result

def cargo_mining_frame(snapshot,*,connected,age,now=None):
    available=fresh(connected,age)
    frame={"schema":1,"connected":available}
    if not available: return frame
    now=now or datetime.now(timezone.utc)
    snapshot=mapping(snapshot)
    cargo=mapping(snapshot.get("cargo") or snapshot.get("cargoDisplay"))
    retained=mapping(snapshot.get("cargoDisplay"))
    if (mapping(snapshot.get("shipDisplay")).get("assumedMothership") is True
            and retained.get("lastObserved") is True and retained.get("used")==cargo.get("used")):
        cargo=retained
    stamp=observed_time(cargo.get("updatedAt"))
    if cargo.get("vessel")=="Ship" and cargo.get("mode")!="FOOT" and stamp is not None and stamp<=now:
        clean=sanitize_cargo({**cargo,"verifiedShipHold":True},True)
        if clean is not None: frame["cargo"]=clean
    session=mapping(snapshot.get("miningSession"))
    if session.get("status") in ("active","ended"):
        last=observed_time(session.get("lastAt"))
        started=observed_time(session.get("startedAt"))
        if started is None or last is None or not started<=last<=now: return frame
        current=display_label(mapping(snapshot.get("system")).get("name"))
        if session["status"]=="active" and (not current or current!=display_label(session.get("system"))): return frame
        price=observed_time(mapping(session.get("priceSource")).get("timestamp"))
        if price is None or not 0<=(now-price).total_seconds()<=21600:
            session={**session,"priceSource":None}
        clean=sanitize_session(session,True)
        if clean is not None: frame["miningSession"]=clean
    return frame
