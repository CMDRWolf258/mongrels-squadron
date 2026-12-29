"""Read-only, owner-matched website feed for the standalone HUD bridge.

One worker per explicitly enabled bridge. No writes, no EDMC token import,
no carrier update query parameters, no automatic route activation.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import http.client
import json
import math
import time
from threading import Lock
from urllib.parse import urlencode
from mission_observation import normalize_requirement

from website_credentials import CredentialStore
from website_identity import _get,identity_record,PATH,MAX_RESPONSE
from website_feed import FEED,FEED_LIMIT,project as validate_feed,progress_fields,mission_coverage,mission_systems,feed_path,system_name
from inventory import stamp

REFRESH_SECONDS=60
FAILURE_SECONDS=120
EXPIRY_SECONDS=300
MAX_FEED_BYTES=2*1024*1024
MISSION_SYNC_PATH='/api/operations/scout-mission-sync'
MISSION_REFRESH_SECONDS=240

# The existing server is authoritative for these public-to-the-owner HUD
# sections. Retain their original field names and types, not raw credentials
# or arbitrary new top-level properties. Active routes are read-only here.
def fields(row,strings="",numbers="",booleans=""):
    if not isinstance(row,dict):
        raise ValueError("invalid row")
    out={}
    for key in strings.split():
        val=row.get(key)
        if isinstance(val,str) and len(val)<=1000:
            out[key]=val
    for key in numbers.split():
        val=row.get(key)
        if type(val) in (int,float) and abs(val)<=1e16 and math.isfinite(val):
            out[key]=val
    for key in booleans.split():
        if type(row.get(key)) is bool:
            out[key]=row[key]
    return out

def rows(value,limit,fn):
    if not isinstance(value,list) or len(value)>limit:
        raise ValueError("invalid rows")
    return [fn(row) for row in value]

def coords(value):
    if isinstance(value,list) and len(value)==3 and all(type(n) in (int,float)
            and math.isfinite(n) and abs(n)<=1e6 for n in value):
        return value
    return None

def order(row,now=None):
    out=fields(row,"id system faction priority task detail status workCycleId workCycleEndsAt","revision")
    if isinstance(row.get("reporting"),dict):
        out["reporting"]=fields(row["reporting"],"type","target","blitz")
    if isinstance(row.get("progress"),dict):
        raw=row["progress"]
        qualified=progress_fields(raw,now,row.get("workCycleEndsAt"))
        out["progress"]={**fields(raw,"unit cacheStatus","target manual verified"),
                         **{k:v for k,v in qualified.items() if v is not None}}
    return out

def attention(row):
    out=fields(row,"system objective dataCondition","influence")
    alerts=row.get("alerts",[])
    if not isinstance(alerts,list):
        raise ValueError("invalid alerts")
    out["alerts"]=[v for v in alerts[:4] if isinstance(v,str) and len(v)<=1000]
    return out

def route(row):
    out=fields(row,"id title commodity originSystem originStation destinationSystem destinationStation priority state updatedAt",
               "profitPerTon loopProfit","official")
    out["legs"]=rows(row.get("legs",[]),3,lambda leg:fields(leg,
        "commodity sourceSystem sourceStation destinationSystem destinationStation",
        "index buyPrice sellPrice profitPerTon tripProfit"))
    return out

def scout_location(row):
    out=fields(row,"system coordinateSource observedAt latestScoutAt")
    out["coords"]=coords(row.get("coords"))
    return out

def job(row):
    return {**scout_location(row),**fields(row,"status bonusReason claimCommander claimExpiresAt",
            "rewardMillions bonusMillions","claimMine")}

def dialogue(row):
    out=fields(row,"carrierId","starterSeedVersion")
    out["settings"]=fields(row.get("settings",{}),"","hangarMinSeconds hangarMaxSeconds concourseMinSeconds concourseMaxSeconds",
                            "sharedEnabled ambientEnabled")
    out["lines"]=rows(row.get("lines",[]),1500,lambda line:fields(line,"id category audience rarity text","weight","enabled"))
    prefs=row.get("voicePreferences") or {}
    if not isinstance(prefs,dict):
        raise ValueError("invalid voice preferences")
    role=lambda v:fields(v,"voiceProvider voiceId voiceName","","enabled")
    roles=prefs.get("roles") or {}
    cues=prefs.get("cues") or {}
    if not isinstance(roles,dict) or not isinstance(cues,dict) or len(cues)>32:
        raise ValueError("invalid voice preferences")
    out["voicePreferences"]={
        "roles":{k:role(roles[k]) for k in ("announcement","atc") if k in roles},
        "concourseVoices":rows(prefs.get("concourseVoices",[]),4,role),
        "cues":{k:fields(v,"","minDelay maxDelay cooldown offsetSeconds","enabled") for k,v in cues.items()
                if isinstance(k,str) and k.startswith(("docking.","carrier.")) and len(k)<=40}
    }
    return out

def project_scout_bgs(value, now=None):
    """Only approved, bounded system intel; optional so older feeds still work."""
    now=now or datetime.now(timezone.utc)
    if not isinstance(value,list) or len(value)>128:
        return []
    result=[]
    seen=set()
    for row in value:
        if not isinstance(row,dict):
            continue
        name,address,updated=row.get("name"),row.get("address"),row.get("updatedAt")
        if (not isinstance(name,str) or not name.strip() or len(name)>140
                or not isinstance(address,str) or not address.isascii() or not address.isdecimal()
                or len(address)>16 or not 0<int(address)<=2**53-1 or str(int(address))!=address
                or not isinstance(updated,str) or len(updated)>64):
            continue
        observed=stamp(updated)
        if observed is None or observed>now:
            continue
        key=(address,name.casefold())
        if key in seen:
            continue
        seen.add(key)
        entry=fields(row,"name address updatedAt security government controllingFaction")
        population=row.get("population")
        if type(population) is int and 0<=population<=2**53-1:
            entry["population"]=population
        entry["factions"]=[]
        entry["bgsFactionsKnown"]=False
        raw=row.get("factions")
        if row.get("bgsFactionsKnown") is True and isinstance(raw,list) and 1<=len(raw)<=20:
            factions=[]
            names=set()
            for f in raw:
                if not isinstance(f,dict):
                    break
                n=f.get("name")
                inf=f.get("influence")
                if (not isinstance(n,str) or not n.strip() or len(n)>120 or n.casefold() in names
                        or type(inf) not in (int,float) or not math.isfinite(inf) or not 0<=inf<=100):
                    break
                names.add(n.casefold())
                values={k:f.get(k) for k in ("states","pending","recovering")}
                if any(not isinstance(v,list) or len(v)>12 or any(not isinstance(x,str) or not x or len(x)>80 for x in v) for v in values.values()):
                    break
                factions.append({**fields(f,"name state government","influence"),**values})
            if len(factions)==len(raw) and "regiment of imperial mongrels" in names and abs(sum(f["influence"] for f in factions)-100)<=1:
                entry["factions"]=factions
                entry["bgsFactionsKnown"]=True
        result.append(entry)
    return result if len(json.dumps(result,ensure_ascii=True,allow_nan=False).encode("ascii"))<=192*1024 else []


def scope_scout_bgs(feed,state):
    """Send at most the two relevant observations to the one-second HUD state."""
    if not isinstance(feed,dict):
        return feed
    current=state.get("system") or {}
    target=(state.get("status") or {}).get("destination") or {}
    def scope(name,address):
        return (name.casefold(),str(address)) if isinstance(name,str) and name and address else None
    keys={scope(current.get("name"),current.get("address")),scope(target.get("name"),target.get("systemAddress"))}-{None}
    data=feed.get("bgsIntelligence") or []
    return {**feed,"bgsIntelligence":[r for r in data if isinstance(r,dict) and scope(r.get("name"),r.get("address")) in keys][:2]}


def project_hud_feed(data,owner,commander,now=None):
    try:
        if not isinstance(data,dict):
            return "invalid_response",None
        checked=validate_feed(data,owner,commander,now=now)
        if checked.get("status")!="feed_ready":
            return checked["status"],None
        mission,trade,scout=(data[k] for k in ("mission","trade","scout"))
        carriers=rows(data["carriers"],300,lambda row:fields(row,
            "id marketId callsign name commanderName ownershipType custodianName role relationship personality","","official"))
        coverage=mission_coverage(mission)
        result={"generatedAt":checked["generatedAt"],
                "viewer":fields(data["viewer"],"commander spokenName access"),
                "mission":{**fields(mission,"title updatedAt cycleId","attentionCount"),
                    "orderCount":coverage["total"],"orderCoverage":coverage,
                    "systems":mission_systems(mission,coverage),
                    "orders":rows(mission["orders"],24,lambda row:order(row,now or datetime.now(timezone.utc))),
                    "attention":rows(mission.get("attention",[]),8,attention)},
                "trade":{**fields(trade,"","activeCount"),"routes":rows(trade["routes"],8,route)},
                "scout":{"summary":fields(scout.get("summary",{}),"","available claimed fresh priority coordinates"),
                    "origin":scout_location(scout["origin"]) if isinstance(scout.get("origin"),dict) else None,
                    "jobs":rows(scout["jobs"],250,job)},
                "carriers":carriers,
                "alerts":rows(data["alerts"],40,lambda row:fields(row,
                    "id type severity title detail createdAt acknowledgedAt source indicator","","acknowledged")),
                **fields(data,"carrierDialogueUpdatedAt","unacknowledgedCount")}
        result["bgsIntelligence"]=project_scout_bgs(data.get("bgsIntelligence"),now)
        library=data.get("carrierDialogue",{})
        if not isinstance(library,dict):
            raise ValueError("invalid dialogue")
        result["carrierDialogue"]={r["id"]:dialogue(library[r["id"]]) for r in carriers
            if r.get("id") in library}
        if result["viewer"].get("access")=="site_admin":
            from hud_navigation import active_route
            nav=active_route(data.get("navigationRoute"))
            if nav is not None:
                result["navigationRoute"]=nav
        raw=json.dumps(result,ensure_ascii=True,allow_nan=False).encode("ascii")
        if len(raw)>MAX_FEED_BYTES and result["bgsIntelligence"]:
            result["bgsIntelligence"]=[]
            raw=json.dumps(result,ensure_ascii=True,allow_nan=False).encode("ascii")
        if len(raw)>MAX_FEED_BYTES:
            return "feed_too_large",None
        return "ok",result
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError,OverflowError):
        return "invalid_response",None

class WebsiteReadBatch:
    """One GUI publish cycle, one credential/identity read, no TTL or global cache.

    Only scheduled read-only workers for this exact root and commander share it.
    Each protected website endpoint still authenticates the actual request.
    """
    def __init__(self,root,commander,*,store_factory=CredentialStore,connection_factory=http.client.HTTPSConnection):
        self.root=root
        self.commander=commander
        self.store_factory=store_factory
        self.connection_factory=connection_factory
        self.lock=Lock()
        self.result=None

    def identity(self,root,commander):
        if root!=self.root or commander!=self.commander:
            return "commander_mismatch",None,None
        with self.lock:
            if self.result is None:
                self.result=self.check()
            return self.result

    def check(self):
        token,state=self.store_factory(self.root).load()
        if state!="loaded" or not token:
            return "credential_"+state,None,None
        status,data=_get(token,PATH,MAX_RESPONSE,connection_factory=self.connection_factory)
        if data is None:
            return status["status"],None,None
        record=identity_record(data)
        if not record:
            return "invalid_response",None,None
        if record[1].casefold()!=self.commander.casefold():
            return "commander_mismatch",None,None
        return "ok",token,record


def fetch_hud_feed(root,commander,*,context_system=None,store_factory=CredentialStore,connection_factory=http.client.HTTPSConnection,batch=None):
    batch=batch or WebsiteReadBatch(root,commander,store_factory=store_factory,connection_factory=connection_factory)
    status,token,record=batch.identity(root,commander)
    if status!="ok":
        return status,None
    status,data=_get(token,feed_path(context_system),FEED_LIMIT,connection_factory=batch.connection_factory)
    if data is None:
        return status["status"],None
    return project_hud_feed(data,record[0],commander)


def fetch_mission_requirements(root,commander,*,store_factory=CredentialStore,connection_factory=http.client.HTTPSConnection,batch=None):
    """Read the existing private mission cache; never send cargo or mission changes."""
    batch=batch or WebsiteReadBatch(root,commander,store_factory=store_factory,connection_factory=connection_factory)
    status,token,record=batch.identity(root,commander)
    if status!="ok":
        return status,None
    path=MISSION_SYNC_PATH+"?"+urlencode({"commander":record[1]})
    status,data=_get(token,path,512*1024,connection_factory=batch.connection_factory)
    if data is None:
        return status["status"],None
    missions=data.get("missions")
    if data.get("version")!=1 or not isinstance(missions,list) or len(missions)>128:
        return "invalid_response",None
    result=[]
    for raw in missions:
        row=normalize_requirement(raw)
        if row is None:
            return "invalid_response",None
        result.append(row)
    from report_rehearsal import digest
    return "ok",{"generatedAt":datetime.now(timezone.utc).isoformat(),"missions":result,
                 "ownerKey":digest([record[0]])}


class HudFeedWorker:
    """GUI-owned scheduling, single worker, no automatic requests on import."""
    def __init__(self,root,*,fetcher=fetch_hud_feed,clock=time.monotonic,refresh_seconds=REFRESH_SECONDS,expiry_seconds=EXPIRY_SECONDS):
        self.root=root
        self.fetcher=fetcher
        self.clock=clock
        self.refresh_seconds=refresh_seconds
        self.expiry_seconds=expiry_seconds
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutHudFeed")
        self.future=None
        self.pending_scope=None
        self.scope=None
        self.next_at=0
        self.feed=None
        self.updated=None
        self.error="not_started"
        self.closed=False

    def tick(self,scope,*,batch=None,context_system=None):
        now=self.clock()
        if self.closed:
            return
        if scope!=self.scope:
            self.scope=scope
            self.feed=None
            self.updated=None
            self.error="not_started"
            self.next_at=now
            if self.future is not None:
                self.pending_scope=None
                self.future.cancel()
        if self.future is not None and self.future.done():
            try:
                status,feed=self.future.result()
            except Exception:
                status,feed="connection_unavailable",None
            if scope is not None and scope==self.pending_scope:
                self.feed=feed if status=="ok" else None
                if self.feed is not None:
                    self.updated=datetime.now(timezone.utc).isoformat()
                self.error="" if self.feed is not None else status
                self.next_at=now+(self.refresh_seconds if self.feed is not None else FAILURE_SECONDS)
            self.future=None
            self.pending_scope=None
        if scope is not None and self.future is None and now>=self.next_at:
            self.pending_scope=scope
            kwargs={"batch":batch} if batch is not None else {}
            if system_name(context_system):kwargs["context_system"]=system_name(context_system)
            self.future=self.executor.submit(self.fetcher,self.root,scope[1],**kwargs)

    def view(self,now=None):
        now=now or datetime.now(timezone.utc)
        feed=self.feed
        if feed is not None:
            generated=stamp(feed.get("generatedAt"))
            if generated is None or not -5<=(now-generated).total_seconds()<=self.expiry_seconds:
                feed=None
        return feed,{"ok":feed is not None,"updatedAt":self.updated,
                     "refreshing":self.future is not None and self.pending_scope==self.scope and self.scope is not None,
                     "error":"" if feed is not None else self.error or "feed_expired"}

    def close(self):
        self.closed=True
        self.scope=self.pending_scope=self.feed=None
        if self.future is not None:
            self.future.cancel()
        self.executor.shutdown(wait=False,cancel_futures=True)
