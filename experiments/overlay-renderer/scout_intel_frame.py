"""Read-only Scout Network and local journal evidence. No provider requests."""
from datetime import datetime,timezone
import math
from frame_contract import mapping,fresh,label
from logistics_frame import display_label
from game_labels import enum_display,security_display,government_display
from survey_frame import observed_time,address
from mining_frame import number

LIMIT=8
MAX_SAFE=9007199254740991
def count(v):
    return v if type(v) is int and 0<=v<=MAX_SAFE else None

def fields(row,keys):
    return {k:v for k in keys.split() if (v:=display_label(row.get(k)))}

def coords(value):
    if not isinstance(value,list) or len(value)!=3: return None
    if any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1e6 for v in value): return None
    return value

def job(row,current,nearby=False):
    row=mapping(row)
    result=fields(row,"system observedAt latestScoutAt")
    if source:=enum_display(row.get("coordinateSource"),"coordinateSource"):result["coordinateSource"]=source
    if not result.get("system"): return None
    if current:
        result.update(fields(row,"status bonusReason claimExpiresAt"))
        if type(row.get("claimMine")) is bool: result["claimMine"]=row["claimMine"]
        for key in ("rewardMillions","bonusMillions"):
            v=number(row.get(key),0,MAX_SAFE)
            if v is not None: result[key]=v
        if nearby:
            v=number(row.get("distanceLy"),0,4e6)
            if v is None: return None
            result["distanceLy"]=v
    return result

def sanitize_board(value,connected,nearby=False):
    row=mapping(value)
    state=row.get("state")
    if state not in ("CURRENT","STALE / UNVERIFIED") or (state=="CURRENT" and connected is not True): return None
    if nearby and state!="CURRENT": return None
    rows=row.get("jobs")
    if not isinstance(rows,list): return None
    items=[]
    for raw in rows[:LIMIT]:
        item=job(raw,state=="CURRENT",nearby)
        if item is None: return None
        items.append(item)
    omitted=count(row.get("omitted"))
    if omitted and len(items)!=LIMIT: return None
    result={"state":state,"jobs":items,"omitted":max(0,len(rows)-LIMIT)+(omitted or 0)}
    result.update(fields(row,"generatedAt origin originSource"))
    if nearby and (not result.get("origin") or result.get("originSource") not in ("LOCAL SYSTEM","WEBSITE ORIGIN")): return None
    if state=="CURRENT" and not nearby:
        summary=mapping(row.get("summary"))
        result["summary"]={k:count(summary.get(k)) for k in ("available","claimed","priority","fresh")}
    return result

def sanitize_local(value,frame):
    row=mapping(value)
    system=label(frame.get("currentSystem"))
    if (frame.get("connected") is not True or row.get("verifiedSystem") is not True or
            not system or system.casefold()!=(label(row.get("system")) or "").casefold() or
            not observed_time(row.get("timestamp"))): return None
    result={"verifiedSystem":True,"system":system,"timestamp":row["timestamp"]}
    result.update(fields(row,"controllingFaction"))
    for key,value in (("security",security_display(row.get("security"),row.get("securityLocalized"))),
                      ("government",government_display(row.get("government"),row.get("governmentLocalized"))),
                      ("allegiance",enum_display(row.get("allegiance"),"allegiance")),
                      ("economy",enum_display(row.get("economy"),"economy"))):
        if value:result[key]=value
    population=count(row.get("population"))
    if population is not None: result["population"]=population
    rows=row.get("factions")
    if rows is None: return result
    if not isinstance(rows,list): return None
    result["factions"]=[]
    for raw in rows[:LIMIT]:
        faction=mapping(raw)
        item=fields(faction,"name")
        for key in ("state","government","allegiance"):
            value=enum_display(faction.get(key),key)
            if value:item[key]=value
        if not item.get("name"): return None
        influence=number(faction.get("influence"),0,100)
        if influence is not None: item["influence"]=influence
        result["factions"].append(item)
    prior=count(row.get("omitted"))
    if prior and len(result["factions"])!=LIMIT: return None
    result["omitted"]=max(0,len(rows)-LIMIT)+(prior or 0)
    return result

def scout_intel_frame(snapshot,*,connected,age,now=None):
    available=fresh(connected,age)
    frame={"schema":1,"connected":available}
    state=mapping(snapshot)
    now=now or datetime.now(timezone.utc)
    feed=mapping(state.get("siteFeed"))
    status=mapping(state.get("siteFeedStatus"))
    generated=observed_time(feed.get("generatedAt"))
    current=available and status.get("ok") is True and generated is not None and -5<=(now-generated).total_seconds()<=300
    scout=mapping(feed.get("scout"))
    raw=scout.get("jobs")
    local=mapping(state.get("system"))
    if isinstance(raw,list):
        rows=[r for r in raw if isinstance(r,dict) and display_label(r.get("system"))]
        board=sanitize_board({"state":"CURRENT" if current else "STALE / UNVERIFIED","jobs":rows,
            "summary":scout.get("summary"),"generatedAt":feed.get("generatedAt")},available)
        if board is not None: frame["scoutBoard"]=board
        if current:
            origin=coords(local.get("starPos"))
            name=label(local.get("name"))
            source="LOCAL SYSTEM"
            if not origin or not name:
                o=mapping(scout.get("origin"))
                origin=coords(o.get("coords"))
                name=label(o.get("system"))
                source="WEBSITE ORIGIN"
            if origin is not None and name:
                ranked=[]
                for r in rows:
                    destination=coords(r.get("coords"))
                    if destination is None or label(r["system"]).casefold()==name.casefold(): continue
                    distance=math.dist(origin,destination)
                    reward=number(r.get("rewardMillions"),0,MAX_SAFE)
                    ranked.append((distance,-(reward or 0),r["system"],{**r,"distanceLy":round(distance,2)}))
                ranked.sort(key=lambda x:x[:3])
                near=sanitize_board({"state":"CURRENT","jobs":[r[3] for r in ranked],"origin":name,
                     "originSource":source,"generatedAt":feed.get("generatedAt")},available,True)
                if near is not None: frame["scoutNearby"]=near
    obs=mapping(state.get("journalSystem"))
    name=label(local.get("name"))
    ident=address(local.get("address"))
    stamp=observed_time(obs.get("timestamp"))
    if (available and name and ident and ident==address(obs.get("address")) and
            name.casefold()==(label(obs.get("system")) or "").casefold() and stamp is not None and stamp<=now):
        data={**obs,"verifiedSystem":True,"system":name}
        projected=sanitize_local(data,{"connected":True,"currentSystem":name})
        if projected is not None: frame["localIntel"]=projected
    return frame
