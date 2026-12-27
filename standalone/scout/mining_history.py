"""Local-only live mining checkpoints, independent of inventory and reporting.

SQLite records are replacement checkpoints (not incrementing credits). Archive
scope is exact commander and journal folder. No historical replay, server
writes, inferred deposit association or payout attribution.
"""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import sqlite3
import time

PAGE_SIZE=8
MAX_COMMODITIES=8
MAX_PAGE=100000
MAX_COUNT=2**38
INSIGHT_WINDOW=100
INSIGHT_LIMIT=4
INSIGHT_MODES=("all","ship","surface","rhino","mixed")
INSIGHT_CACHE_SECONDS=30
MAX_VALUE=10**18
ACTIONS=("mining_history_newer","mining_history_older","mining_history_refresh")
ID=re.compile(r"[0-9a-f]{32,64}")

def owner_key(value):
    return value.strip().casefold() if isinstance(value,str) and 0<len(value.strip())<=160 else ""

def folder_key(folder):
    return sha256(os.path.normcase(os.path.abspath(os.fspath(folder))).encode("utf-8")).hexdigest()

def amount(value,limit=MAX_COUNT):
    return value if type(value) is int and 0<=value<=limit else None

def label(value,limit=140):
    return "".join(c for c in value[:limit] if c.isprintable()) if isinstance(value,str) else ""

def timestamp(value):
    if not isinstance(value,str) or len(value)>45:return None
    try:
        t=datetime.fromisoformat(value.replace("Z","+00:00"))
        return t if t.tzinfo is not None else None
    except (ValueError,OverflowError):return None

def clean_rows(value,total=None):
    if not isinstance(value,list) or len(value)>128:return None
    result=[]
    for row in value:
        if not isinstance(row,dict):return None
        name,n=label(row.get("name"),100),amount(row.get("count"))
        if not name or not n:return None
        result.append({"name":name,"count":n})
    if total is not None and sum(r["count"] for r in result)!=total:return None
    return result

def record(value):
    """Validate durable source shape and remove non-display fields."""
    if not isinstance(value,dict):return None
    ident=value.get("id")
    start,last,end=(timestamp(value.get(k)) for k in ("startedAt","lastAt","endedAt"))
    status=value.get("status")
    if not isinstance(ident,str) or not ID.fullmatch(ident) or status not in ("active","ended","interrupted"):return None
    if start is None or last is None or last<start or (status=="active")!=(end is None) or end is not None and end<last:return None
    system=label(value.get("system"))
    total,ship,surface,rhino=(amount(value.get(k)) for k in ("refinedTons","shipRefinedTons","surfaceRefinedTons","rhinoRefinedTons"))
    if not system or None in (total,ship,surface,rhino) or ship+surface!=total or rhino>surface:return None
    rows=clean_rows(value.get("refined"),total)
    pickups=clean_rows(value.get("surfacePickups"))
    if rows is None or pickups is None or not total and not pickups:return None
    elapsed=max(0,int(((end or last)-start).total_seconds()))
    if elapsed>366*86400:return None
    intervals=amount(value.get("productionSeconds"),elapsed)
    if intervals is None:return None
    estimate=amount(value.get("outputValue"),MAX_VALUE)
    source=value.get("priceSource")
    quote=timestamp(source.get("timestamp")) if isinstance(source,dict) else None
    station=label(source.get("station")) if isinstance(source,dict) else ""
    # Quotes must qualify at the historical endpoint (not a new market today).
    if estimate is None or quote is None or not station or not 0<=((end or last)-quote).total_seconds()<=21600:
        estimate=source=None
    else:
        source={"timestamp":source["timestamp"],"station":station,"system":label(source.get("system"))}
    return {"id":ident,"status":status,"startedAt":value["startedAt"],"lastAt":value["lastAt"],
            "endedAt":value.get("endedAt"),"endReason":label(value.get("endReason"),80),
            "system":system,"refinedTons":total,"shipRefinedTons":ship,"surfaceRefinedTons":surface,
            "rhinoRefinedTons":rhino,"refined":rows,"surfacePickups":pickups,"elapsedSeconds":elapsed,
            "productionSeconds":intervals,"refinedPerHour":round(total*3600/elapsed,1) if total and elapsed>=60 else None,
            "outputValue":estimate,"priceSource":source}

def display_row(row,current_id):
    result=dict(row)
    if result["status"]=="active" and result["id"]!=current_id:
        # No witnessed ending after the last checkpoint: never invent one.
        result.update(status="interrupted",endReason="Observation stopped")
    result["refinedOmitted"]=max(0,len(row["refined"])-MAX_COMMODITIES)
    result["refined"]=sorted(row["refined"],key=lambda r:(-r["count"],r["name"]))[:MAX_COMMODITIES]
    result["surfacePickupCount"]=sum(r["count"] for r in row["surfacePickups"])
    result.pop("surfacePickups")
    return result

def empty(status="unavailable"):
    return {"status":status,"page":0,"more":False,"total":0,"rows":[]}


def _read_checkpoint(raw):
    if not isinstance(raw,str) or len(raw)>65536:raise ValueError("invalid mining history record")
    row=record(json.loads(raw))
    if row is None:raise ValueError("invalid mining history record")
    return row


def _rate(tons,seconds):
    return round(tons*3600/seconds,1) if seconds else None


def _metric(name):
    return {"name":name,"sessions":0,"tons":0,"rateSessions":0,"rateTons":0,"rateSeconds":0}


def _accumulate(metric,row):
    metric["sessions"]+=1
    metric["tons"]+=row["refinedTons"]
    if row["elapsedSeconds"]>=60:
        metric["rateSessions"]+=1
        metric["rateTons"]+=row["refinedTons"]
        metric["rateSeconds"]+=row["elapsedSeconds"]


def summarize(records):
    """Bounded, completed refinery sessions only; system not deposit attribution.

    Rank tonnage independently from rate. Weighted rates exclude short sessions
    from both numerator and denominator; a fastest location needs two samples.
    Commodity rows contain no inferred commodity-specific mining duration.
    """
    groups={mode:{"summary":_metric(""),"systems":{},"commodities":{}} for mode in INSIGHT_MODES}
    for row in records[:INSIGHT_WINDOW]:
        if row["status"]!="ended" or not row["refinedTons"]:continue
        ship,surface,rhino=(row[k] for k in ("shipRefinedTons","surfaceRefinedTons","rhinoRefinedTons"))
        modes=["all"]
        if ship and surface:modes.append("mixed")
        elif ship:modes.append("ship")
        else:
            modes.append("surface")
            if rhino==surface:modes.append("rhino")
        unique={}
        for commodity in row["refined"]:
            key=commodity["name"].casefold()
            item=unique.setdefault(key,{"name":commodity["name"],"tons":0})
            item["tons"]+=commodity["count"]
        for mode in modes:
            group=groups[mode]
            _accumulate(group["summary"],row)
            metric=group["systems"].setdefault(row["system"].casefold(),_metric(row["system"]))
            _accumulate(metric,row)
            for key,item in unique.items():
                commodity=group["commodities"].setdefault(key,{"name":item["name"],"tons":0,"sessions":0})
                commodity["tons"]+=item["tons"]
                commodity["sessions"]+=1
    result={"sampled":min(len(records),INSIGHT_WINDOW),"window":INSIGHT_WINDOW,"groups":{}}
    def by_tons(metric):
        return (-metric["tons"],metric["name"].casefold())
    for mode,group in groups.items():
        systems=list(group["systems"].values())
        commodities=list(group["commodities"].values())
        fastest=sorted((r for r in systems if r["rateSessions"]>=2),
                       key=lambda r:(-r["rateTons"]/r["rateSeconds"],-r["rateSessions"],r["name"].casefold()))
        result["groups"][mode]={**{k:v for k,v in group["summary"].items() if k!="name"},"systemCount":len(systems),"commodityCount":len(commodities),
            "systems":sorted(systems,key=by_tons)[:INSIGHT_LIMIT],"fastest":fastest[:INSIGHT_LIMIT],
            "commodities":sorted(commodities,key=by_tons)[:INSIGHT_LIMIT]}
    return result


def project_insights(value):
    """Validate and bound the comparison data separately from the session page."""
    if not isinstance(value,dict) or value.get("window")!=INSIGHT_WINDOW:return None
    sampled=amount(value.get("sampled"),INSIGHT_WINDOW)
    groups=value.get("groups")
    if sampled is None or not isinstance(groups,dict) or set(groups)!=set(INSIGHT_MODES):return None
    result={"sampled":sampled,"window":INSIGHT_WINDOW,"groups":{}}
    def metric(source,*,named=False,commodity=False):
        if not isinstance(source,dict):return None
        name=label(source.get("name"),100 if commodity else 140) if named else ""
        sessions=amount(source.get("sessions"),sampled)
        tons=amount(source.get("tons"),MAX_COUNT*INSIGHT_WINDOW)
        if None in (sessions,tons) or named and (not name or not sessions or not tons) or bool(sessions)!=bool(tons):return None
        out={"sessions":sessions,"tons":tons}
        if named:out["name"]=name
        if commodity:return out
        n=amount(source.get("rateSessions"),sessions)
        t=amount(source.get("rateTons"),tons)
        sec=amount(source.get("rateSeconds"),366*86400*sampled)
        if None in (n,t,sec) or bool(n)!=bool(t) or bool(n)!=bool(sec) or sec<60*n:return None
        return {**out,"rateSessions":n,"rateTons":t,"rateSeconds":sec,"rate":_rate(t,sec)}
    for mode in INSIGHT_MODES:
        group=groups[mode]
        summary=metric(group)
        if summary is None:return None
        ns=amount(group.get("systemCount"),sampled)
        nc=amount(group.get("commodityCount"),128*sampled)
        if ns is None or nc is None or ns>summary["sessions"] or bool(ns)!=bool(summary["sessions"]) or bool(nc)!=bool(summary["sessions"]):return None
        clean={**summary,"systemCount":ns,"commodityCount":nc}
        for key in ("systems","fastest","commodities"):
            rows=group.get(key)
            if not isinstance(rows,list) or len(rows)>INSIGHT_LIMIT or len(rows)>(nc if key=="commodities" else ns):return None
            entries=[]
            for row in rows:
                entry=metric(row,named=True,commodity=key=="commodities")
                if entry is None or entry["tons"]>summary["tons"] or entry["sessions"]>summary["sessions"]:return None
                if key!="commodities" and (entry["rateSessions"]>summary["rateSessions"] or entry["rateTons"]>summary["rateTons"] or entry["rateSeconds"]>summary["rateSeconds"]):return None
                if key=="fastest" and entry["rateSessions"]<2:return None
                entries.append(entry)
            if len({r["name"].casefold() for r in entries})!=len(entries):return None
            clean[key]=entries
        result["groups"][mode]=clean
    return result

class MiningHistory:
    def __init__(self,root,folder):
        self.path=Path(root)/"mining-history-v1.sqlite3"
        self.folder=folder_key(folder)
        self.pending={}
        self.saved={}
        self.cached=None
        self.insight_cache=None
        self.last_error=False

    def stage(self,owner,value):
        clean=record(value)
        owner=owner_key(owner)
        if clean is None or not owner:
            if value is not None and owner: self.last_error=True
            return
        key=(owner,clean["id"])
        if self.saved.get(key)!=clean:
            # Bounded pending retries after an unavailable disk. Do not silently
            # evict accepted checkpoints: raise a visible storage warning.
            if key not in self.pending and len(self.pending)>=256:
                self.last_error=True
                return
            self.pending[key]=clean

    def view(self,owner,current_id,page=0):
        owner=owner_key(owner)
        if not owner and not self.pending:return empty()
        page=page if type(page) is int and 0<=page<=MAX_PAGE else 0
        key=(owner,current_id,page)
        now=time.monotonic()
        if not self.pending and self.cached and key==self.cached[0] and now-self.cached[1]<10:
            return self.cached[2]
        try:
            # No database creation before a genuine live mining checkpoint.
            if not self.path.exists() and not self.pending:
                result=empty("storage_warning" if self.last_error else "ready")
                result["insights"]=summarize([])
                self.cached=(key,now,result)
                return result
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with closing(sqlite3.connect(self.path,timeout=.25)) as db:
                with db:
                    db.execute("CREATE TABLE IF NOT EXISTS mining_session (folder TEXT NOT NULL, owner TEXT NOT NULL, id TEXT NOT NULL, started REAL NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(folder,owner,id))")
                    db.execute("CREATE INDEX IF NOT EXISTS mining_session_recent ON mining_session(folder,owner,started DESC,id DESC)")
                    for (who,ident),row in self.pending.items():
                        db.execute("INSERT INTO mining_session VALUES(?,?,?,?,?) ON CONFLICT(folder,owner,id) DO UPDATE SET payload=excluded.payload",
                            (self.folder,who,ident,timestamp(row["startedAt"]).timestamp(),json.dumps(row,ensure_ascii=True,separators=(",",":"),allow_nan=False)))
                # Only committed checkpoints leave the retry queue.
                # Invalidate on finalized changes, or a newly recorded checkpoint
                # changing the bounded sample. Active progress alone cannot
                # affect a completed-only comparison.
                if any(who==owner and (row["status"]!="active" or (who,ident) not in self.saved)
                       for (who,ident),row in self.pending.items()):
                    self.insight_cache=None
                self.saved.update(self.pending)
                self.pending.clear()
                if len(self.saved)>256:
                    self.saved={k:v for k,v in self.saved.items() if k==(owner,current_id)}
                if not owner:return empty()
                total=db.execute("SELECT COUNT(*) FROM mining_session WHERE folder=? AND owner=?",(self.folder,owner)).fetchone()[0]
                page=min(page,max(0,(total-1)//PAGE_SIZE))
                rows=db.execute("SELECT payload FROM mining_session WHERE folder=? AND owner=? ORDER BY started DESC,id DESC LIMIT ? OFFSET ?",
                    (self.folder,owner,PAGE_SIZE,page*PAGE_SIZE)).fetchall()
                if self.insight_cache and self.insight_cache[0]==owner and now-self.insight_cache[1]<INSIGHT_CACHE_SECONDS:
                    insights=self.insight_cache[2]
                else:
                    recent=db.execute("SELECT payload FROM mining_session WHERE folder=? AND owner=? ORDER BY started DESC,id DESC LIMIT ?",
                        (self.folder,owner,INSIGHT_WINDOW)).fetchall()
                    try:
                        insights=summarize([_read_checkpoint(raw) for (raw,) in recent])
                    except (ValueError,TypeError,OverflowError):
                        # An older corrupt checkpoint should disable comparative
                        # analytics, not hide an otherwise usable history page.
                        insights=None
                    self.insight_cache=(owner,now,insights)
            records=[display_row(_read_checkpoint(raw),current_id) for (raw,) in rows]
            result={"status":"storage_warning" if self.last_error else "ready","page":page,"more":(page+1)*PAGE_SIZE<total,"total":total,"rows":records,"insights":insights}
            self.cached=(key,now,result)
            return result
        except (OSError,sqlite3.Error,ValueError,TypeError,OverflowError):
            self.cached=None
            self.insight_cache=None
            return empty("storage_warning")

def project(value):
    """Explicit bounded display contract. Never relay SQLite metadata."""
    if not isinstance(value,dict):return empty()
    status=value.get("status")
    if status not in ("ready","storage_warning"):return empty()
    total,page=amount(value.get("total")),amount(value.get("page"),MAX_PAGE)
    rows=value.get("rows")
    if total is None or page is None or type(value.get("more")) is not bool or not isinstance(rows,list) or len(rows)>PAGE_SIZE:
        return empty()
    result={"status":status,"page":page,"more":value["more"],"total":total,"rows":[]}
    for source in rows:
        if not isinstance(source,dict):return empty("storage_warning")
        ident=source.get("id")
        if not isinstance(ident,str) or not ID.fullmatch(ident):return empty("storage_warning")
        state=source.get("status")
        if state not in ("active","ended","interrupted"):return empty("storage_warning")
        start,last=(timestamp(source.get(key)) for key in ("startedAt","lastAt"))
        system=label(source.get("system"))
        total_t,ship,surface,rhino=(amount(source.get(k)) for k in ("refinedTons","shipRefinedTons","surfaceRefinedTons","rhinoRefinedTons"))
        elapsed=amount(source.get("elapsedSeconds"),366*86400)
        production=amount(source.get("productionSeconds"),elapsed or 0)
        commodities=clean_rows(source.get("refined"))
        omitted=amount(source.get("refinedOmitted"),128)
        pickups=amount(source.get("surfacePickupCount"))
        if (start is None or last is None or last<start or not system or None in (total_t,ship,surface,rhino,elapsed,production,omitted,pickups)
                or ship+surface!=total_t or rhino>surface or commodities is None or len(commodities)>MAX_COMMODITIES
                or sum(r["count"] for r in commodities)>total_t or not omitted and sum(r["count"] for r in commodities)!=total_t):
            return empty("storage_warning")
        end=timestamp(source.get("endedAt"))
        if (source.get("endedAt") is not None and (end is None or end<last)) or state=="ended" and end is None or state=="active" and end is not None:
            return empty("storage_warning")
        if elapsed!=int(((end or last)-start).total_seconds()):return empty("storage_warning")
        quote=source.get("priceSource")
        value_est=amount(source.get("outputValue"),10**15)
        quote_stamp=timestamp(quote.get("timestamp")) if isinstance(quote,dict) else None
        station=label(quote.get("station")) if isinstance(quote,dict) else ""
        if value_est is None or quote_stamp is None or not station or not 0<=((end or last)-quote_stamp).total_seconds()<=21600:
            value_est=quote=None
        else:
            quote={"timestamp":quote["timestamp"],"station":station,"system":label(quote.get("system"))}
        result["rows"].append({"id":ident,"status":state,"startedAt":source["startedAt"],"lastAt":source["lastAt"],
            "endReason":label(source.get("endReason"),80),"system":system,"refinedTons":total_t,
            "shipRefinedTons":ship,"surfaceRefinedTons":surface,"rhinoRefinedTons":rhino,"refined":commodities,
            "refinedOmitted":omitted,"surfacePickupCount":pickups,"elapsedSeconds":elapsed,"productionSeconds":production,
            "refinedPerHour":round(total_t*3600/elapsed,1) if total_t and elapsed>=60 else None,
            "outputValue":value_est,"priceSource":quote})
    result["insights"]=project_insights(value.get("insights"))
    return result

def project_live(value):
    if not isinstance(value,dict) or value.get("status")!="active":return None
    total,ship,surface=(amount(value.get(k)) for k in ("refinedTons","shipRefinedTons","surfaceRefinedTons"))
    if None in (total,ship,surface) or ship+surface!=total:return None
    hold=value.get("hold")
    fill=amount(value.get("fillSeconds"),366*86400)
    if isinstance(hold,dict):
        used,capacity,free=(amount(hold.get(k)) for k in ("used","capacity","free"))
        if None in (used,capacity,free) or used+free!=capacity:hold=None
        else:hold={"used":used,"capacity":capacity,"free":free}
    else:hold=None
    if not hold or surface or value.get("surfacePickups"):fill=None
    return {"shipRefinedTons":ship,"surfaceRefinedTons":surface,"fillSeconds":fill,"hold":hold,
            **({"recoveredFromJournal":True} if value.get("recoveredFromJournal") is True else {})}
