"""Read-only alert display contract. Never acknowledge, dismiss or create alerts."""
from datetime import datetime,timezone
from frame_contract import mapping,fresh
from logistics_frame import display_label
from survey_frame import observed_time

LIMIT=10
KINDS=("faction","orders")
STATES=("CURRENT","STALE / UNVERIFIED","SAVED / UNVERIFIED")
SEVERITY={"critical":"CRITICAL","urgent":"CRITICAL","high":"HIGH","warning":"WARNING",
          "warn":"WARNING","info":"INFO","information":"INFO","notice":"INFO","normal":"INFO",
          "low":"INFO"}
RANK={"CRITICAL":0,"HIGH":1,"WARNING":2,"UNKNOWN":3,"INFO":4}

def count(v):
    return v if type(v) is int and 0<=v<=1000000 else None

def row_projection(raw,current):
    row=mapping(raw)
    title=display_label(row.get("title"))
    if not title: return None
    item={"title":title}
    for key in ("detail","source"):
        v=display_label(row.get(key))
        if v: item[key]=v
    if observed_time(row.get("createdAt")):
        item["createdAt"]=row["createdAt"]
    if current:
        severity=row.get("severity")
        item["severity"]=SEVERITY.get(severity.strip().casefold(),"UNKNOWN") if isinstance(severity,str) else "UNKNOWN"
        ack=row.get("acknowledged")
        item["acknowledged"]=ack if type(ack) is bool else None
    return item

def sanitize_alerts(value,connected,kind):
    row=mapping(value)
    state=row.get("state")
    if kind not in KINDS or row.get("kind")!=kind or state not in STATES or (state=="CURRENT" and connected is not True):
        return None
    raw=row.get("alerts")
    if not isinstance(raw,list): return None
    rows=[]
    for entry in raw[:LIMIT]:
        item=row_projection(entry,state=="CURRENT")
        if item is None: return None
        rows.append(item)
    prior=count(row.get("omitted"))
    if prior and len(rows)!=LIMIT: return None
    omitted=max(0,len(raw)-LIMIT)+(prior or 0)
    total=count(row.get("total"))
    if total!=len(rows)+omitted: return None
    result={"state":state,"kind":kind,"alerts":rows,"total":total,"omitted":omitted}
    if observed_time(row.get("generatedAt")): result["generatedAt"]=row["generatedAt"]
    if state=="CURRENT":
        new,ack,unknown=(count(row.get(k)) for k in ("new","acknowledged","unknown"))
        if None in (new,ack,unknown) or new+ack+unknown!=total: return None
        seen=[r["acknowledged"] for r in rows]
        if seen.count(False)>new or seen.count(True)>ack or seen.count(None)>unknown: return None
        result.update(new=new,acknowledged=ack,unknown=unknown)
    return result

def alerts_frame(snapshot,*,connected,age,now=None):
    available=fresh(connected,age)
    frame={"schema":1,"connected":available}
    state=mapping(snapshot)
    feed=mapping(state.get("siteFeed"))
    status=mapping(state.get("siteFeedStatus"))
    saved=mapping(state.get("savedSquadron"))
    now=now or datetime.now(timezone.utc)
    stamp=observed_time(feed.get("generatedAt"))
    current=available and status.get("ok") is True and stamp is not None and -5<=(now-stamp).total_seconds()<=300
    raw=feed.get("alerts")
    if isinstance(raw,list):
        evidence="CURRENT" if current else "STALE / UNVERIFIED"
        generated=feed.get("generatedAt")
    elif saved.get("readOnly") is True and isinstance(saved.get("alerts"),list):
        evidence="SAVED / UNVERIFIED"
        raw=saved["alerts"]
        generated=saved.get("generatedAt")
    else: return frame
    for kind,key in (("faction","factionAlerts"),("orders","orderAlerts")):
        matches=[r for r in raw if isinstance(r,dict) and isinstance(r.get("type"),str) and r["type"].casefold()==kind]
        rows=[row_projection(r,evidence=="CURRENT") for r in matches]
        if any(r is None for r in rows): continue
        value={"state":evidence,"kind":kind,"alerts":rows,"total":len(rows),"generatedAt":generated}
        if evidence=="CURRENT":
            states=[r["acknowledged"] for r in rows]
            value.update(new=states.count(False),acknowledged=states.count(True),unknown=states.count(None))
            # Keep unacknowledged critical warnings ahead of ordinary and acknowledged notices.
            # Preserve source order for equal priorities; never turn unknown acknowledgement into new.
            rows.sort(key=lambda r:(0 if r["acknowledged"] is False else 1 if r["acknowledged"] is None else 2,RANK[r["severity"]]))
        result=sanitize_alerts(value,available,kind)
        if result is not None: frame[key]=result
    return frame
