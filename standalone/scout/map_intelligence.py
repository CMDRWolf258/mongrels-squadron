"""Local, bounded map intelligence. The existing collector owns all SQL reads.

Only exact name/address associations are considered; positions and visits come
from the qualified map. No provider requests, raw records or route authority.
"""
from datetime import datetime, timezone
import json
import math
import re
from queue import Empty, Full, Queue
from time import monotonic

from navigation_observation import address, coordinates, label

FIELDS=("population","controllingFaction","government","security","economy","secondaryEconomy","allegiance")
BATCH=8
MAX_MARKERS=96
MAX_STATIONS=4
MAX_DISPLAY_BYTES=24000
FIXED_TYPES={
 "coriolis":"Coriolis Starport","coriolisstarport":"Coriolis Starport",
 "orbis":"Orbis Starport","orbisstarport":"Orbis Starport",
 "ocellus":"Ocellus Starport","ocellusstarport":"Ocellus Starport",
 "dodecstarport":"Dodec Starport","outpost":"Outpost","asteroidbase":"Asteroid Base",
 "craterport":"Planetary Port","planetaryport":"Planetary Port",
 "dockableplanetstation":"Planetary Station","planetarystation":"Planetary Station","crateroutpost":"Planetary Outpost",
 "planetaryoutpost":"Planetary Outpost","onfootsettlement":"Settlement",
 "settlement":"Settlement","surfacesettlement":"Surface Settlement",
}
SECURITY={"$system_security_high;":"High Security","$system_security_medium;":"Medium Security",
          "$system_security_low;":"Low Security","$galaxy_map_security_low_criminal;":"Low Criminal",
          "$galaxy_map_security_medium_criminal;":"Medium Criminal","$galaxy_map_security_high_criminal;":"High Criminal"}

def mapping(v):return v if isinstance(v,dict) else {}

def text(v,n=140):
    return label(v)[:n]

def date(v,now):
    if not isinstance(v,str) or len(v)>64:return None
    try:
        d=datetime.fromisoformat(v.replace("Z","+00:00"))
        # Cached providers may use offset-less UTC timestamps.
        d=d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
        return d if d<=now else None
    except (ValueError,OverflowError):return None

def live(v):
    return isinstance(v,str) and len(v)<=80 and re.fullmatch(r"\d{1,3}(?:\.\d{1,9}){1,4}",v.strip()) is not None and int(v.split(".")[0])>=4

def key(row):
    r=mapping(row)
    a,n=address(r.get("address")),label(r.get("name"))
    return (a,n.casefold()) if a and n else None

def candidates(raw,system):
    """Only bounded journal-owned map markers, never arbitrary user inputs."""
    raw=mapping(raw)
    current={"address":system.get("address"),"name":system.get("name"),"coordinates":system.get("coordinates")}
    windows=raw.get("route") if isinstance(raw.get("route"),list) else []
    full=raw.get("fullRoute") if isinstance(raw.get("fullRoute"),list) else []
    nearby=mapping(raw.get("history")).get("nearby")
    visits=raw.get("visits")
    browser=mapping(raw.get("browser"))
    matches=browser.get("rows")
    bookmarks=mapping(browser.get("bookmarks"))
    ordered=[current,*windows[:2],*(full[:1]+full[-1:] if full else []),
             *[bookmarks[k] for k in ("home","hq") if k in bookmarks],
             *(matches[:20] if isinstance(matches,list) else []),
             *(nearby[:24] if isinstance(nearby,list) else []),
             *(list(reversed(visits[-16:])) if isinstance(visits,list) else []),*windows[2:25]]
    result={}
    for row in ordered:
        ident=key(row)
        if ident and coordinates(row.get("coordinates")) is not None:
            result.setdefault(ident,{"address":ident[0],"name":label(row["name"]),"coordinates":coordinates(row["coordinates"])})
    return list(result.values())[:MAX_MARKERS]

def fact_value(field,v):
    if field=="population":
        return v if type(v) is int and 0<=v<=9007199254740991 else None
    v=text(v)
    if not v or v.casefold() in ("unknown","unreported","n/a","—"):return None
    if field=="security" and v.casefold() in SECURITY:return SECURITY[v.casefold()]
    if v.startswith("$") and v.endswith(";"):
        # Only recognized journal vocabulary, not arbitrary internal tokens.
        m=re.fullmatch(r"\$(?:government|economy|allegiance)_([a-zA-Z_]+);",v)
        if not m:return None
        v=m[1].replace("_"," ").title()
    return v

def empty(ident):
    return {"address":ident[0],"name":ident[1],"fields":{},"stations":{}}

def add_field(out,field,value,stamp,source,now):
    when=date(stamp,now)
    value=fact_value(field,value)
    if when is None or value is None:return
    old=out["fields"].get(field)
    if not old or when>date(old["at"],now):
        out["fields"][field]={"value":value,"at":when.isoformat(),"source":source}

def add_station(out,name,kind,market,stamp,now):
    name=text(name,100)
    kind=FIXED_TYPES.get(re.sub(r"[^a-z0-9]","",text(kind).casefold()))
    market=address(market)
    if not name or not kind or not market:return
    # Do not treat stale carrier/construction locations as fixed facilities.
    if re.search(r"(?:^|\b)construction (?:site|depot)(?:$|\b)|^system coloni[sz]ation ship\b",name,re.I):return
    when=date(stamp,now)
    if stamp and when is None:return
    old=out["stations"].get(market)
    if old is None or when is not None and (old["at"] is None or when>date(old["at"],now)):
        if old is not None or len(out["stations"])<500:
            out["stations"][market]={"name":name,"type":kind,"at":when.isoformat() if when else None}

def add_report(out,saved,now):
    saved=mapping(saved);r=mapping(saved.get("data"))
    fetched=saved.get("fetchedAt")
    if (key(r)!=key(out) or type(fetched) not in (int,float) or not math.isfinite(fetched)
            or not 0<fetched<=now.timestamp() or r.get("partial") is True):return
    meta=mapping(r.get("bgsFields"))
    for f in FIELDS:
        m=meta.get(f)
        stamp=mapping(m).get("updatedAt") if f in meta else r.get("updatedAt")
        source=text(mapping(m).get("source") if f in meta else r.get("source"),40) or "Community cache"
        add_field(out,f,r.get(f),stamp,source,now)
    stations=r.get("stations")
    if isinstance(stations,list):
        for s in stations[:500]:
            s=mapping(s)
            add_station(out,s.get("name"),s.get("type"),s.get("marketId"),s.get("updatedAt"),now)

def add_observation(out,record,now):
    r=mapping(record);scope=mapping(r.get("scope"));f=mapping(r.get("fields"))
    if not live(r.get("gameVersion")) or key({"name":scope.get("StarSystem"),"address":scope.get("SystemAddress")})!=key(out):return
    # Explicit contradictory field scope is never treated as this system.
    if ("StarSystem" in f and label(f["StarSystem"]).casefold()!=out["name"]
            or "SystemAddress" in f and address(f["SystemAddress"])!=out["address"]):return
    stamp=r.get("timestamp")
    if date(stamp,now) is None:return
    def val(k):return f.get(k+"_Localised") or f.get(k)
    if r.get("event") in ("Location","FSDJump","CarrierJump"):
        for field,raw in (("population",f.get("Population")),("controllingFaction",f.get("SystemFactionName")),
                         ("government",val("SystemGovernment")),("security",val("SystemSecurity")),
                         ("economy",val("SystemEconomy")),("secondaryEconomy",val("SystemSecondEconomy")),("allegiance",val("SystemAllegiance"))):
            add_field(out,field,raw,stamp,"Local journal",now)
    if r.get("event")=="Docked" or r.get("event") in ("Location","CarrierJump") and f.get("Docked") is True:
        add_station(out,f.get("StationName"),f.get("StationType"),f.get("MarketID"),stamp,now)

def compact(out):
    stations=sorted(out["stations"].values(),key=lambda s:(s["name"].casefold(),s["type"]))
    return {"address":out["address"],"name":out["name"],"fields":out["fields"],
            "stations":stations[:MAX_STATIONS],"knownStations":len(stations)}

def read_cache(store,identities,now=None):
    """Called exclusively by the existing intelligence collector thread."""
    now=now or datetime.now(timezone.utc)
    if not isinstance(identities,list) or not 0<len(identities)<=BATCH:return []
    targets={k:empty(k) for row in identities if (k:=key(row))}
    if not targets:return []
    try:
        for k,out in targets.items():
            try:add_report(out,store.recall(*k),now)
            except (ValueError,TypeError,OverflowError,RecursionError):pass
        # Single bounded scan for this small batch; only recent system/station
        # events, and no more than eight rows per system/category. No new writes.
        ids=list({k[0] for k in targets})
        sql="""SELECT payload FROM observations WHERE rowid IN (
            SELECT rowid FROM (SELECT rowid, row_number() OVER
             (PARTITION BY system,category ORDER BY observed DESC,rowid DESC) AS n
             FROM observations WHERE system IN (%s) AND category IN ('system','services')
             AND observed BETWEEN ? AND ?) WHERE n<=8)""" % ",".join("?" for _ in ids)
        for (raw,) in store.db.execute(sql,(*ids,now.timestamp()-store.days*86400,now.timestamp())):
            try:
                row=json.loads(raw);scope=mapping(mapping(row).get("scope"))
                k=key({"address":scope.get("SystemAddress"),"name":scope.get("StarSystem")})
                if k in targets:add_observation(targets[k],row,now)
            except (ValueError,TypeError,OverflowError,RecursionError):pass
    except Exception:
        # Failure of optional cache reads cannot interrupt collector replay
        # or affect live journal capture. Keep any independently validated facts.
        pass
    return [compact(out) for out in targets.values()]

class MapCache:
    """Journal worker schedules small nonblocking jobs; never waits for SQLite."""
    def __init__(self,submit,clock=monotonic):
        self.submit,self.clock=submit,clock
        self.entries={}
        self.pending=None
        self.next_request=0.
    def view(self,rows):
        now=self.clock()
        wanted={k:r for r in rows if (k:=key(r))}
        if self.pending is not None:
            batch,reply=self.pending
            try:results=reply.get_nowait()
            except Empty:pass
            else:
                self.pending=None
                returned={key(r):r for r in results if isinstance(r,dict)} if isinstance(results,list) else {}
                for k in batch:self.entries[k]=(now,returned.get(k))
        self.entries={k:v for k,v in self.entries.items() if now-v[0]<=300}
        missing=[r for k,r in wanted.items() if k not in self.entries or now-self.entries[k][0]>=120]
        if self.pending is None and missing and now>=self.next_request:
            batch=missing[:BATCH];reply=Queue(1)
            self.next_request=now+2.
            try:
                if self.submit(batch,reply):
                    self.pending=([key(r) for r in batch],reply)
            except (Full,RuntimeError):pass
        return [self.entries[k][1] for k in wanted if k in self.entries and self.entries[k][1] is not None]

def project(raw,tactical,system,hud,observed_at,now=None):
    """Qualified visible marker identities; output no addresses or raw evidence."""
    now=now or datetime.now(timezone.utc)
    if tactical.get("status")=="unavailable":return []
    raw=mapping(raw);hud=mapping(hud)
    # Only exact visible names/coordinates can receive cached facts.
    def position(r):
        r=mapping(r);pos=coordinates(r.get("coordinates"));n=label(r.get("name"))
        return (n[:140],tuple(pos)) if n and pos is not None else None
    visible=[tactical.get("current"),*tactical.get("route",[]),*tactical.get("nearby",[]),*tactical.get("trail",[])]
    overview=mapping(tactical.get("overview"))
    visible.extend([overview.get("origin"),overview.get("destination")])
    browser=mapping(tactical.get("browser"))
    visible.extend(browser.get("rows",[]))
    visible.extend(mapping(browser.get("bookmarks")).values())
    positions={position(r) for r in visible if position(r)}
    by_pos={}
    for row in candidates(raw,system):
        p=position(row)
        if p in positions:by_pos.setdefault(p,set()).add(key(row))
    rows=raw.get("cachedIntelligence")
    cached={key(r):r for r in rows[:MAX_MARKERS] if key(r)} if isinstance(rows,list) else {}
    current_key=key({"address":system.get("address"),"name":system.get("name")})
    from system_intelligence import project_system
    local=project_system(hud.get("journalSystem"),system,now)
    stamp_limit=date(observed_at,now)
    visits={}
    recent=raw.get("visits");saved=mapping(raw.get("history")).get("nearby")
    raw_browser=mapping(raw.get("browser"))
    matches=raw_browser.get("rows")
    for visit in [*(recent[-120:] if isinstance(recent,list) else []),*(saved[:24] if isinstance(saved,list) else []),
                  *(matches[:20] if isinstance(matches,list) else []),*mapping(raw_browser.get("bookmarks")).values()]:
        v=mapping(visit);k=key(v);stamp=date(v.get("observedAt"),now)
        if k and position(v) in positions and k in by_pos.get(position(v),set()) and stamp and stamp_limit and stamp<=stamp_limit and (k not in visits or stamp>visits[k]):visits[k]=stamp
    result=[];size=0
    for p,ids in by_pos.items():
        if len(ids)!=1:continue
        k=next(iter(ids));out=empty(k)
        src=mapping(cached.get(k))
        for f in FIELDS:
            row=mapping(mapping(src.get("fields")).get(f))
            add_field(out,f,row.get("value"),row.get("at"),text(row.get("source"),40),now)
        stations=src.get("stations")
        known=src.get("knownStations")
        # Compact collector output is still aggressively revalidated.
        accepted=[]
        if isinstance(stations,list) and len(stations)<=MAX_STATIONS:
            for row in stations:
                row=mapping(row);name=text(row.get("name"),100)
                typ=FIXED_TYPES.get(re.sub(r"[^a-z0-9]","",text(row.get("type")).casefold()))
                if name and typ and (not row.get("at") or date(row["at"],now)):accepted.append({"name":name,"type":typ})
        count=known if isinstance(stations,list) and len(accepted)==len(stations) and type(known) is int and len(accepted)<=known<=500 else len(accepted)
        if k==current_key:
            if local:
                for f in FIELDS:
                    value=local.get(f)
                    if f=="security":value=SECURITY.get(str(value).casefold()) or local.get("securityLocalized") or value
                    if f=="government":value=local.get("governmentLocalized") or value
                    add_field(out,f,value,local["timestamp"],"Local journal",now)
            facilities=hud.get("journalFacilities")
            if isinstance(facilities,list):
                for fac in facilities[:24]:
                    fac=mapping(fac)
                    if key({"address":fac.get("address"),"name":fac.get("system")})==k and stamp_limit and date(fac.get("timestamp"),now) and date(fac.get("timestamp"),now)<=stamp_limit:
                        add_station(out,fac.get("name"),fac.get("type"),fac.get("marketId"),fac.get("timestamp"),now)
            for fac in out["stations"].values():
                item={"name":fac["name"],"type":fac["type"]}
                if item not in accepted:accepted.append(item)
            count=max(count,len(accepted))
        values={f:v["value"] for f,v in out["fields"].items()}
        last=visits.get(k)
        if not values and not accepted and last is None:continue
        row={"name":p[0],"coordinates":list(p[1]),"fields":values,"stations":accepted[:MAX_STATIONS],
             "knownStations":count,"lastVisited":last.isoformat() if last else None}
        size+=len(json.dumps(row,ensure_ascii=True,separators=(",",":")).encode("ascii"))+1
        if size>MAX_DISPLAY_BYTES:break
        result.append(row)
    return result
