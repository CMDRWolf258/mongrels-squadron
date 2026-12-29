"""Read-only DSS display projection. Never ranks, values or credits a body."""
from datetime import datetime, timezone
import re
import math
from frame_contract import mapping, label, fresh
from mining_frame import number

BASIS = "provisional_dss_gain_and_arrival_distance_heuristic_not_eta"
MAX_SAFE = 9007199254740991

def address(value):
    if type(value) not in (str, int):
        return None
    raw = str(value)
    if not re.fullmatch(r"[0-9]{1,20}",raw):
        return None
    result = int(raw)
    return result if 0 < result < 2**64 else None

def observed_time(value):
    if not isinstance(value,str) or len(value)>64:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z","+00:00"))
        return stamp if stamp.tzinfo is not None else None
    except ValueError:
        return None

def integer(value, low, high):
    return value if type(value) is int and low <= value <= high else None

def sanitize_overview(value):
    row=mapping(value)
    clean={}
    for k in ("known","reported","scanned","mapped","bioWorlds"):
        v=integer(row.get(k),0,1000000)
        if v is not None: clean[k]=v
    estimate=integer(row.get("estimate"),0,MAX_SAFE)
    if estimate is not None: clean["estimate"]=estimate
    if type(row.get("fssComplete")) is bool: clean["fssComplete"]=row["fssComplete"]
    return clean or None

# Only explicit local journal observations are shown. This layer never
# infers a first footfall, a purchaseable payout or the identity of a species.
DISCOVERY_KINDS=("first_discovery_system","first_discovery_body","hmc_bio","bio_signals","high_value_body")
ALERT_WEIGHT={"first_discovery_system":3,"high_value_body":2,"hmc_bio":1,"bio_signals":1}
MAX_DISCOVERY_LOG=40
ALERT_SECONDS=12
ROSTER_STATUS=("completed","sampling","identified","genus_confirmed","possible_genus")
ROSTER_COVERAGE=("identified_species","partial_habitat_catalog","unfiltered_published_genus","unmodeled_genus")
def sanitize_roster(value):
    if not isinstance(value,list) or len(value)>4:return []
    result=[]
    for raw in value:
        r=mapping(raw); genus=label(r.get("genus")); species=label(r.get("species"))
        state=r.get("status"); coverage=r.get("coverage")
        if not genus or state not in ROSTER_STATUS or coverage not in ROSTER_COVERAGE:continue
        exact=state in ROSTER_STATUS[:3]
        if exact!=(species is not None) or exact!=(coverage=="identified_species"):continue
        out={"genus":genus,"status":state,"coverage":coverage}
        if exact:out["species"]=species
        lo=integer(r.get("minBase"),0,MAX_SAFE);hi=integer(r.get("maxBase"),0,MAX_SAFE)
        if lo is not None and hi is not None and lo<=hi and (not exact or lo==hi):
            out.update(minBase=lo,maxBase=hi)
        if genus.casefold() not in {v["genus"].casefold() for v in result}:result.append(out)
    return result

def _roster(body):
    raw=body.get("genusOverview")
    if not isinstance(raw,list) or len(raw)>200:return [],0
    confirmed=body.get("confirmedGenuses")
    confirmed={v.casefold() for r in confirmed if (v:=label(mapping(r).get("name")))} if isinstance(confirmed,list) else set()
    rows=[]
    for item in raw:
        r=mapping(item);genus=label(r.get("genus"))
        if not genus:continue
        if r.get("exact") is True:
            state=r.get("sampleStatus")
        elif r.get("exact") is False:
            state="genus_confirmed" if genus.casefold() in confirmed else "possible_genus"
        else:continue
        cleaned=sanitize_roster([{"genus":genus,"species":r.get("species"),"status":state,
           "coverage":r.get("rangeCoverage"),"minBase":r.get("minBase"),"maxBase":r.get("maxBase")}])
        if cleaned and genus.casefold() not in {v["genus"].casefold() for v in rows}:rows+=cleaned
    # Active and identified specimens first, then outstanding confirmed
    # genera, then predictions, then completed specimens.
    priority={"sampling":0,"identified":1,"genus_confirmed":2,"possible_genus":3,"completed":4}
    rows.sort(key=lambda r:(priority[r["status"]],r["genus"].casefold()))
    return rows[:4],max(0,len(rows)-4)

def body_id(value):
    if type(value) not in (int,str):return None
    raw=str(value)
    return int(raw) if re.fullmatch(r"[0-9]{1,10}",raw) and int(raw)<=2**31-1 else None

def _gain(row,low_key,high_key):
    lo=integer(row.get(low_key),1,MAX_SAFE);hi=integer(row.get(high_key),1,MAX_SAFE)
    return (lo,hi) if lo is not None and hi is not None and lo<=hi else None

def sanitize_body(value,historical):
    r=mapping(value); name=label(r.get("name")); focus=r.get("focus")
    if historical or not name or focus not in ("surface","destination","last_observed"):return None
    out={"name":name,"focus":focus}
    for key in ("planetClass","atmosphere","starType","terraformState"):
        v=label(r.get(key))
        if v:out[key]=v
    for key in ("landable","personallyScanned","personallyMapped"):
        if type(r.get(key)) is bool:out[key]=r[key]
    for key,hi in (("gravityG",100000),("temperatureK",1e9),("distanceLs",1e12)):
        v=number(r.get(key),0,hi)
        if v is not None:out[key]=v
    signals=integer(r.get("bioSignals"),0,1000000)
    if signals is not None:out["bioSignals"]=signals
    if out.get("personallyMapped") is True or out.get("personallyScanned") is True:
        value=integer(r.get("currentValue"),0,MAX_SAFE)
        if value is not None:out["currentValue"]=value
    if out.get("personallyScanned") is True and out.get("personallyMapped") is False:
        gain=_gain(r,"mappingGainMin","mappingGainMax")
        if gain:out.update(mappingGainMin=gain[0],mappingGainMax=gain[1])
    return out

def _scoped_surface(snapshot,system,now):
    """Use Scout's already-fenced surface presentation, not split Status
    polls. Its short hold can preserve body identity, never authorize new
    coordinates, a sample, or a mining write.
    """
    display=mapping(snapshot.get("surfaceDisplay"))
    read=mapping(snapshot.get("surfaceRead"))
    status=mapping(snapshot.get("status"))
    body=label(display.get("bodyName"));name=label(system.get("name"))
    when=observed_time(display.get("surfaceObservedAt"))
    if (not name or not body or not body.casefold().startswith((name+" ").casefold())
            or address(display.get("systemAddress"))!=address(system.get("address"))
            or display.get("hasLatLong") is not True or when is None
            or not -2<= (now-when).total_seconds()<=30
            or read.get("state") not in ("live","brief_surface_gap","clock_lead_display_only")
            or number(display.get("latitude"),-90,90) is None
            or number(display.get("longitude"),-180,180) is None):
        return None
    flags=status.get("flags")
    raw_address=address(status.get("systemAddress"))
    if (raw_address is not None and raw_address!=address(system.get("address"))
            or status.get("supercruise") is True or status.get("docked") is True
            or type(flags) is int and flags&((1<<0)|(1<<4)|(1<<30))):
        return None
    # A newer explicit contradictory body defeats a held fix. A fast direct
    # live fix may be newer than the slower status body and is authoritative
    # for presentation only.
    raw_name=label(status.get("bodyName"));raw_time=observed_time(status.get("timestamp"))
    if raw_name and raw_name.casefold()!=body.casefold() and raw_time is not None and raw_time>=when:
        return None
    return display

def _body_focus(survey,snapshot,system,historical,now,surface=None):
    """Choose one body identity per frame, independent of either panel."""
    if historical:return None
    raw=survey.get("bodies")
    scoped=[]
    if isinstance(raw,list) and len(raw)<=1000:
        for item in raw:
            r=mapping(item);stamp=observed_time(r.get("lastDataAcquiredAt"))
            if (address(r.get("systemAddress"))==address(system.get("address")) and body_id(r.get("bodyId")) is not None
                    and label(r.get("name")) and stamp is not None and stamp<=now
                    and (r.get("personallyScanned") is True or r.get("personallyMapped") is True)):
                scoped.append((r,stamp))
    rows=mapping(survey.get("exobiology")).get("biologicalBodies")
    rows=[r for r in rows if isinstance(r,dict) and label(r.get("bodyName"))] if isinstance(rows,list) and len(rows)<=1000 else []
    status=mapping(snapshot.get("status"));when=observed_time(status.get("timestamp"))
    fresh_status=when is not None and 0<=(now-when).total_seconds()<=30
    current=label(status.get("bodyName"))
    local=fresh_status and current and address(status.get("systemAddress"))==address(system.get("address"))
    cruising=status.get("supercruise") is True
    grounded=not cruising and any(status.get(key) is True for key in ("landed","inSrv","onFootOnPlanet"))

    def choose(name,focus,did=None):
        # Destination IDs can also refer to stations. Require matching names
        # and, when known, IDs; never borrow another planet's data.
        require_id=did is not None
        matches=[r for r,_ in scoped if label(r.get("name")).casefold()==name.casefold()
                 and (did is None or body_id(r.get("bodyId"))==did)]
        record=matches[0] if len(matches)==1 else None
        if record is not None:did=body_id(record.get("bodyId"))
        bio=[r for r in rows if label(r.get("bodyName")).casefold()==name.casefold()
             and (did is None or body_id(r.get("bodyId"))==did
                  or (not require_id and r.get("bodyId") is None))]
        return name,focus,record,bio[0] if len(bio)==1 else None

    # Grounded commanders need their actual world even with another target
    # selected. Coordinates can disappear at any time in orbital flight;
    # their presence alone must never supersede a selected destination.
    # A confirmed same-body surface lease also covers low-altitude ship/Nomad
    # flight, not just the Landed/SRV/on-foot flags. Real orbital/supercruise
    # targets still win once that scoped fix is explicitly lost.
    if surface is not None:
        return choose(label(surface["bodyName"]),"surface")
    modern="surfaceDisplay" in snapshot
    # Grounded journal-associated identity is still usable without a full
    # position after a missing-field (rather than contradictory-mode) read.
    # The modern distance path below never falls back to these coordinates.
    reason=mapping(snapshot.get("surfaceRead")).get("reason")
    if local and grounded and (not modern or
            reason in ("surface_fields_missing","status_read_gap")):
        return choose(current,"surface")
    # Frontier Status.json GuiFocus=9 is FSS. In this explicit mode the
    # selected flight destination and transient Status body are not evidence
    # of which body the scanner just resolved. Keep the latest personal scan
    # labelled LAST AVAILABLE SCAN, not a surface or flight destination.
    fss=(fresh_status and cruising and not grounded
         and status.get("association")=="current_journal_session"
         and address(status.get("systemAddress"))==address(system.get("address"))
         and type(status.get("guiFocus")) is int and status["guiFocus"]==9)
    if fss:
        if not scoped:return None
        r=max(scoped,key=lambda x:(x[1],x[0]["name"].casefold()))[0]
        return choose(label(r.get("name")),"last_observed",body_id(r.get("bodyId")))
    dest=mapping(status.get("destination"));dn=label(dest.get("name"));did=body_id(dest.get("bodyId"))
    if fresh_status and dn and did is not None and address(dest.get("systemAddress"))==address(system.get("address")):
        return choose(dn,"destination",did)
    if local and (cruising or status.get("hasLatLong") is True or grounded):
        return choose(current,"last_observed" if cruising or modern else "surface")
    # In transit without a qualified target, prefer a unique active
    # specimen over the latest scan, but display that same body on both.
    active=[r for r in rows if label(r.get("activeSpeciesId"))]
    if len(active)==1:
        r=active[0]
        return choose(label(r.get("bodyName")),"last_observed",body_id(r.get("bodyId")))
    # A completed sample is journal evidence, not a position reading.
    # If the last observation is the collection itself, keep its world as
    # last observed through a longer fix loss. A newer scan or actual target
    # takes precedence; never borrow that specimen for a different body.
    latest_completed=None
    for row in rows:
        specimens=row.get("sampledSpecies")
        if not isinstance(specimens,list) or len(specimens)>2000:continue
        for raw_sample in specimens:
            r=mapping(raw_sample);when=observed_time(r.get("lastScanAt"))
            if (r.get("samples")==3 and r.get("completed") is True and label(r.get("species"))
                    and when is not None and when<=now):
                key=(when,label(row["bodyName"]).casefold())
                if latest_completed is None or key>latest_completed[0]:
                    latest_completed=(key,row)
    latest_scan=max(scoped,key=lambda x:(x[1],x[0]["name"].casefold())) if scoped else None
    if latest_completed is not None:
        key,row=latest_completed
        if latest_scan is None or key[0]>latest_scan[1]:
            return choose(label(row["bodyName"]),"last_observed",body_id(row.get("bodyId")))
    if latest_scan:
        r=latest_scan[0]
        return choose(label(r.get("name")),"last_observed",body_id(r.get("bodyId")))
    return None

def _body_intel(selection):
    if selection is None:return None
    name,focus,r,_=selection
    if r is None:return {"name":name,"focus":focus}
    out={**r,"focus":focus}
    # Compact AtmosphereType is useful when a descriptive Atmosphere is
    # absent. Do not guess pressure/thickness from composition.
    if not label(out.get("atmosphere")) and label(r.get("atmosphereType")):
        out["atmosphere"]=r["atmosphereType"]
    # Scout omits personallyMapped entirely until a personal DSS completes.
    # Its computed mappingStatus distinguishes that absence from a mapped
    # record; mirror the existing ledger's own ownership interpretation.
    if "personallyMapped" not in r and r.get("mappingStatus") in ("previously_mapped","potential_first_mapping","unknown","not_applicable"):
        out["personallyMapped"]=False
    g=number(r.get("surfaceGravity"),0,980665)
    if g is not None:out["gravityG"]=round(g/9.80665,2)
    out["temperatureK"]=r.get("surfaceTemperature")
    signals=r.get("signals")
    if isinstance(signals,list) and len(signals)<=100:
        counts=[integer(mapping(x).get("count"),0,1000000) for x in signals
            if "biolog" in str(mapping(x).get("type","")).casefold()]
        if None not in counts:out["bioSignals"]=sum(counts)
    return sanitize_body(out,False)

def _discovery_event(value):
    r=mapping(value);kind=r.get("kind");name=label(r.get("name"));stamp=observed_time(r.get("timestamp"))
    if kind not in DISCOVERY_KINDS or not name or stamp is None:return None
    out={"kind":kind,"name":name,"timestamp":stamp.isoformat()}
    if kind in ("hmc_bio","bio_signals"):
        signals=integer(r.get("signals"),1,1000000)
        if signals is None:return None
        out["signals"]=signals
    if kind=="high_value_body":
        planet=label(r.get("planetClass"));gain=_gain(r,"dssGainMin","dssGainMax")
        if not planet:return None
        out["planetClass"]=planet
        if gain:out.update(dssGainMin=gain[0],dssGainMax=gain[1])
    return out

def _discovery_key(row):
    # A generic signal can be refined to HMC without triggering a second alert.
    return ("bio" if row["kind"] in ("bio_signals","hmc_bio") else row["kind"],row["name"].casefold())

def _discovery_rows(raw,limit):
    if not isinstance(raw,list) or len(raw)>limit:return None
    rows={}
    for item in raw:
        row=_discovery_event(item)
        if row:
            key=_discovery_key(row)
            if key not in rows or row["kind"]=="hmc_bio":rows[key]=row
    return list(rows.values())

def sanitize_discoveries(value,historical):
    if historical:return None
    r=mapping(value);events=_discovery_rows(r.get("events"),3)
    if events is None:return None
    result={"events":events}
    log=_discovery_rows(r.get("log"),MAX_DISCOVERY_LOG)
    if log is not None:result["log"]=log
    banner=_discovery_event(r.get("banner"))
    if banner and banner["kind"] in ALERT_WEIGHT:
        phase=mapping(r.get("banner")).get("phase")
        if phase in ("active","dim"):banner["phase"]=phase
        result["banner"]=banner
    count=integer(r.get("count"),len(events),1000000)
    if count is not None:result["count"]=count
    target=mapping(r.get("valuable"))
    name=label(target.get("name")); gain=_gain(target,"dssGainMin","dssGainMax")
    if name and gain and gain[0]>=200000:result["valuable"]={"name":name,"dssGainMin":gain[0],"dssGainMax":gain[1]}
    return result

class DiscoveryAlertQueue:
    """Source-side visit-local, sequential alerts. Only allowlisted display
    events enter this state; the pipe contains one active/dimmed banner."""
    def __init__(self):
        self.scope=None
        self.seen=set()
        self.pending=[]
        self.active=None
        self.last=None
        self.started=0

    def update(self,scope,events,now,clock):
        changed=scope!=self.scope
        initial=self.scope is None
        if changed:
            self.scope=scope
            self.seen.clear();self.pending.clear()
            self.active=self.last=None
        majors={_discovery_key(r):r for r in events if r["kind"] in ALERT_WEIGHT}
        # Refresh pending/active descriptions in place (e.g. bio -> HMC)
        # without resetting their twelve-second allocation.
        self.pending=[majors.get(_discovery_key(r),r) for r in self.pending]
        if self.active:self.active=majors.get(_discovery_key(self.active),self.active)
        if self.last:self.last=majors.get(_discovery_key(self.last),self.last)
        new=[r for key,r in majors.items() if key not in self.seen
             and (not initial or 0<=(now-observed_time(r["timestamp"])).total_seconds()<=ALERT_SECONDS)]
        self.seen.update(majors)
        # New arrivals join the queue. Priority breaks ties within a batch;
        # never interrupt a cue already showing or jump ahead of queued items.
        new.sort(key=lambda r:(-ALERT_WEIGHT[r["kind"]],observed_time(r["timestamp"]),r["name"].casefold()))
        self.pending.extend(new)
        if self.active and clock-self.started>=ALERT_SECONDS:
            self.last=self.active;self.active=None
        if self.active is None and self.pending:
            self.active=self.pending.pop(0);self.started=clock
        if self.active:return {**self.active,"phase":"active"}
        if self.last:return {**self.last,"phase":"dim"}
        return None

def _discoveries(survey,advisor,historical,now,*,queue=None,queue_scope=None,clock=None,log_limit="10"):
    if historical:return None
    raw=survey.get("explorationAlerts")
    system=mapping(survey.get("system"));visit=observed_time(system.get("explorationVisitStartedAt"))
    if visit is not None and visit>now:visit=None
    events=[]
    if isinstance(raw,list) and len(raw)<=512:
        for item in raw:
            r=mapping(item);stamp=observed_time(r.get("timestamp"))
            if stamp is None or stamp>now or visit is not None and stamp<visit:continue
            cleaned=_discovery_event({**r,"signals":r.get("biologicalSignals")})
            if cleaned:events.append(cleaned)
    events=_discovery_rows(events,512) or []
    events.sort(key=lambda x:observed_time(x["timestamp"]),reverse=True)
    totals=mapping(survey.get("explorationAlertCounts"))
    nums=[integer(totals.get(k,0),0,1000000) for k in DISCOVERY_KINDS]
    count=max(len(events),sum(nums)) if None not in nums else len(events)
    targets=advisor.get("targets")
    valuable=None
    if advisor.get("rankingBasis")==BASIS and isinstance(targets,list) and len(targets)<=8:
        for item in targets:
            r=mapping(item); gain=_gain(r,"dssGainMin","dssGainMax")
            if r.get("tier")=="high" and label(r.get("name")) and gain and gain[0]>=200000:
                valuable=r;break
    # Older Scout versions do not persist broad bio/high-value discoveries.
    # Preserve the previous recent-body alert behavior as a compatibility
    # fallback only. Don't backfill historical scans into the new visit log.
    candidates=list(events)
    recent=lambda stamp: stamp is not None and 0<=(now-stamp).total_seconds()<=ALERT_SECONDS
    bodies=survey.get("bodies")
    if survey.get("explorationAlertSchema")!=2 and isinstance(bodies,list) and len(bodies)<=1000:
        for item in bodies:
            r=mapping(item);when=observed_time(r.get("lastDataAcquiredAt"))
            if (not recent(when) or address(r.get("systemAddress"))!=address(system.get("address"))
                    or not label(r.get("name")) or r.get("personallyScanned") is not True
                    or r.get("personallyMapped") is True):continue
            name=r["name"];planet=label(r.get("planetClass"));gain=_gain(r,"mappingGainMin","mappingGainMax")
            if planet and (planet.casefold() in ("earthlike body","earth-like world","water world","ammonia world")
                    or gain and gain[0]>=1000000):
                v={"kind":"high_value_body","name":name,"timestamp":when.isoformat(),"planetClass":planet}
                if gain:v.update(dssGainMin=gain[0],dssGainMax=gain[1])
                candidates.append(v)
            signals=r.get("signals")
            if isinstance(signals,list) and len(signals)<=100:
                nums=[integer(mapping(v).get("count"),0,1000000) for v in signals if "biolog" in str(mapping(v).get("type","")).casefold()]
                if nums and None not in nums and 0<sum(nums)<=1000000:
                    candidates.append({"kind":"bio_signals","name":name,"timestamp":when.isoformat(),"signals":sum(nums)})
    candidates=_discovery_rows(candidates,2512) or []
    if queue is not None and clock is not None:
        banner=queue.update((*queue_scope, address(system.get("address")),visit),candidates,now,clock)
    else:
        banner=max((r for r in candidates if r["kind"] in ALERT_WEIGHT and recent(observed_time(r["timestamp"]))),
                   key=lambda r:(ALERT_WEIGHT[r["kind"]],observed_time(r["timestamp"])),default=None)
    if not isinstance(raw,list) and valuable is None and banner is None:return None
    priority=sorted((r for r in events if r["kind"] in ALERT_WEIGHT),
                    key=lambda r:(ALERT_WEIGHT[r["kind"]],observed_time(r["timestamp"])),reverse=True)
    ordinary=[r for r in events if r["kind"]=="first_discovery_body"]
    limit=int(log_limit) if log_limit in ("5","10","15") else MAX_DISCOVERY_LOG if log_limit=="all" else 10
    log=(priority+ordinary[:limit])[:MAX_DISCOVERY_LOG]
    return sanitize_discoveries({"events":events[:3],"log":log,"count":count,"valuable":valuable,"banner":banner},False)

def sanitize_biology(value,historical):
    if historical:return None
    row=mapping(value)
    body=label(row.get("body"))
    if not body or row.get("focus") not in ("surface","destination","last_observed"):
        return None
    result={"body":body,"focus":row["focus"]}
    signals=integer(row.get("signals"),0,1000000)
    if signals is not None: result["signals"]=signals
    name=label(row.get("species"))
    samples=integer(row.get("samples"),1,3)
    if name and samples is not None:
        result.update(species=name,samples=samples)
        base=integer(row.get("baseEstimate"),0,MAX_SAFE)
        if base is not None: result["baseEstimate"]=base
        required=number(row.get("requiredMeters"),1,100000)
        if not historical and samples<3 and required is not None:
            result["requiredMeters"]=required
            nearest=number(row.get("nearestMeters"),0,1e10)
            if row["focus"]=="surface" and nearest is not None:
                result["nearestMeters"]=nearest
                bearing=number(row.get("nearestBearing"),0,360)
                if bearing is not None and bearing<360 and nearest>0:
                    result["nearestBearing"]=bearing
    roster=sanitize_roster(row.get("roster"))
    if roster:
        result["roster"]=roster
        more=integer(row.get("rosterMore"),0,1000000)
        if more is not None:result["rosterMore"]=more
    return result

def _position(row):
    row=mapping(row)
    lat=number(row.get("latitude"),-90,90)
    lon=number(row.get("longitude"),-180,180)
    radius=number(row.get("radius"),1,1e9)
    return (lat,lon,radius) if None not in (lat,lon,radius) else None

def _nearest_sample(sample,status,now):
    # Every prior sampling location is required. A missing coordinate or
    # duplicated fix cannot produce a green "distance met" indication.
    positions=sample.get("samplePositions")
    n=sample.get("samples")
    if not isinstance(positions,list) or len(positions)!=n or n not in (1,2):
        return None
    cur=_position({**status,"radius":status.get("planetRadius")})
    stamp=observed_time(sample.get("lastScanAt"))
    if cur is None or stamp is None or stamp>now: return None
    points=[];times=[]
    for row in positions:
        pos=_position(row)
        t=observed_time(mapping(row).get("observedAt"))
        if pos is None or t is None or t>now or abs(pos[2]-cur[2])/pos[2]>.01:
            return None
        points.append(pos);times.append(t)
    if (len(set(points))!=n or len(set(times))!=n or times!=sorted(times)
            or abs((times[-1]-stamp).total_seconds())>15):
        return None
    lat,lon,radius=cur
    nearest=float("inf"); bearing=None
    for a,b,_ in points:
        dlat,dlon=math.radians(a-lat),math.radians(b-lon)
        h=math.sin(dlat/2)**2+math.cos(math.radians(a))*math.cos(math.radians(lat))*math.sin(dlon/2)**2
        distance=2*radius*math.asin(math.sqrt(max(0,min(1,h))))
        if distance<nearest:
            nearest=distance
            y=math.sin(dlon)*math.cos(math.radians(a))
            x=math.cos(math.radians(lat))*math.sin(math.radians(a))-math.sin(math.radians(lat))*math.cos(math.radians(a))*math.cos(dlon)
            # Initial great-circle bearing is undefined at coincident or
            # antipodal fixes (and at the geographic poles).
            bearing=(math.degrees(math.atan2(y,x))+360)%360 if abs(lat)<90 and math.hypot(x,y)>1e-12 else None
    # Floor measured distance so rounding never declares a premature threshold.
    return math.floor(nearest*10)/10,bearing

def _biology(selection,snapshot,historical,now,surface=None):
    if selection is None or historical:return None
    name,focus,record,body=selection
    status=mapping(snapshot.get("status"))
    if body is None:
        # Keep the selected body's name rather than showing an active
        # specimen from another world. Unknown signals stay unknown.
        intel=_body_intel(selection) or {}
        return sanitize_biology({"body":name,"focus":focus,"signals":intel.get("bioSignals")},historical)
    out={"body":name,"focus":focus,"signals":body.get("signals")}
    out["roster"],out["rosterMore"]=_roster(body)
    specimens=body.get("sampledSpecies")
    if not isinstance(specimens,list) or len(specimens)>2000:return sanitize_biology(out,historical)
    aid=label(body.get("activeSpeciesId"))
    def known_sample(row):
        row=mapping(row); stamp=observed_time(row.get("lastScanAt"))
        return label(row.get("species")) and stamp is not None and stamp<=now
    candidates=[r for r in specimens if isinstance(r,dict) and known_sample(r) and aid and
                r.get("speciesId")==aid and integer(r.get("samples"),1,2) is not None and r.get("completed") is False]
    if not aid:
        # Completed scans remain valid for this exact selected/last observed
        # world even without a position fix. Never resurrect a lost specimen
        # on another body, and do not show a distance for a completed sample.
        candidates=[r for r in specimens if isinstance(r,dict) and known_sample(r) and r.get("samples")==3 and r.get("completed") is True]
        candidates=sorted(candidates,key=lambda r:observed_time(r["lastScanAt"]),reverse=True)[:1]
    if len(candidates)==1:
        sample=candidates[0]
        out.update(species=sample.get("species"),samples=sample["samples"],baseEstimate=sample.get("estimatedBaseValue"),
                   requiredMeters=sample.get("geneticDistanceMeters"))
        if focus=="surface" and sample["samples"]<3:
            # A held/future/expired display fix can retain identity and sample
            # count but cannot declare genetic spacing met. In modern Scout
            # use direct same-body coordinates even when moving in a ship/SRV;
            # legacy compatibility retains the original on-foot guard.
            current_fix=None
            if surface is not None and mapping(snapshot.get("surfaceRead")).get("state")=="live":
                when=observed_time(surface.get("surfaceObservedAt"))
                if when is not None and 0<=(now-when).total_seconds()<=5:
                    current_fix=surface
            elif "surfaceDisplay" not in snapshot and status.get("hasLatLong") is True and status.get("onFootOnPlanet") is True:
                current_fix=status
            if current_fix is not None:
                fix=_nearest_sample(sample,current_fix,now)
                if fix is not None:
                    out["nearestMeters"],out["nearestBearing"]=fix
    return sanitize_biology(out,historical)

def sanitize_expedition(value,historical):
    """Allow only bounded, separately labelled ledger estimates and receipts."""
    row=mapping(value)
    if historical or type(row.get("active")) is not bool:
        return None
    if not row["active"]:
        return {"active":False}
    stamp=observed_time(row.get("startedAt"))
    if stamp is None:return None
    result={"active":True,"startedAt":stamp.isoformat()}
    for key in ("estimate","countedScans","countedMaps"):
        v=integer(row.get(key),0,MAX_SAFE)
        if v is not None:result[key]=v
    bio=mapping(row.get("exobiology"))
    clean={}
    for key in ("completedSpecies","estimatedBase","potentialFirstLoggedBonus","confirmedVistaSales","uncertainValues"):
        v=integer(bio.get(key),0,MAX_SAFE)
        if v is not None:clean[key]=v
    if clean:result["exobiology"]=clean
    return result

def _expedition(survey,historical,now):
    row=mapping(survey.get("expedition"))
    if historical:return None
    if row.get("active") is False:return {"active":False}
    stamp=observed_time(row.get("startedAt"))
    if row.get("active") is not True or stamp is None or stamp>now:return None
    # Source semantics distinguish observed gains from sales, not an
    # unsold balance or guaranteed first-logged awards.
    data={"active":True,"startedAt":row["startedAt"]}
    if row.get("valueMeaning")=="estimated_new_scan_and_mapping_gains_not_guaranteed_unsold":
        data.update({k:row.get(k) for k in ("estimate","countedScans","countedMaps")})
    bio=mapping(row.get("exobiology"))
    clean={}
    if bio.get("basis")=="completed_since_start_not_proof_of_unsold":
        clean.update({k:bio.get(k) for k in ("completedSpecies","estimatedBase","uncertainValues")})
        if bio.get("bonusBasis")=="possible_first_logged_if_eligible":
            clean["potentialFirstLoggedBonus"]=bio.get("potentialFirstLoggedBonus")
    if bio.get("salesBasis")=="sold_during_expedition_not_origin_reconciled":
        clean["confirmedVistaSales"]=bio.get("confirmedVistaSales")
    data["exobiology"]=clean
    return sanitize_expedition(data,historical)


DIRECTOR_LIMIT=128
DIRECTOR_MODES=("combined","cartography","biology")
DIRECTOR_SORTS=("value","signals","distance")


def director_settings(value):
    r=mapping(value)
    return {"mode":r["mode"] if r.get("mode") in DIRECTOR_MODES else "combined",
            "mappingCount":integer(r.get("mappingCount"),1,5) or 3,
            "bioCount":integer(r.get("bioCount"),1,5) or 3,
            "bioSort":r["bioSort"] if r.get("bioSort") in DIRECTOR_SORTS else "value",
            "showCompleted":r.get("showCompleted") is True}


def director_mapping_row(raw,rank):
    r=mapping(raw)
    name,planet=label(r.get("name")),label(r.get("planetClass"))
    gain=_gain(r,"dssGainMin","dssGainMax")
    signals=integer(r.get("bioSignals"),0,1000000)
    if (not name or not planet or not gain or r.get("rank")!=rank or type(r.get("rank")) is not int
            or type(r.get("bioComplete")) is not bool or type(r.get("firstMappingCandidate")) is not bool):
        return None
    return {"rank":rank,"name":name,"planetClass":planet,"distanceLs":number(r.get("distanceLs"),0,1e12),
            "dssGainMin":gain[0],"dssGainMax":gain[1],"bioSignals":signals,
            "bioComplete":r["bioComplete"] if signals is not None else False,
            "firstMappingCandidate":r["firstMappingCandidate"]}


def director_bio_row(raw):
    r=mapping(raw)
    name,planet=label(r.get("name")),label(r.get("planetClass"))
    signals,done=(integer(r.get(k),0,1000000) for k in ("signals","completed"))
    remaining=integer(r.get("remainingSignals"),0,1000000)
    coverage=r.get("coverage")
    if (not name or not planet or signals is None or done is None
            or type(r.get("collectionComplete")) is not bool or type(r.get("hmc")) is not bool
            or coverage not in ("unknown","partial","modeled","identified","complete")
            or remaining!=(max(0,signals-done) if signals else None)
            or r["collectionComplete"]!=(coverage=="complete")
            or r["collectionComplete"] and (not signals or done<signals)):
        return None
    base=_gain(r,"bioBaseMin","bioBaseMax")
    if (coverage in ("unknown","complete"))!=(base is None):return None
    carto=_gain(r,"dssGainMin","dssGainMax")
    return {"name":name,"planetClass":planet,"distanceLs":number(r.get("distanceLs"),0,1e12),
            "signals":signals,"completed":done,"remainingSignals":remaining,
            "collectionComplete":r["collectionComplete"],"coverage":coverage,"hmc":r["hmc"],
            "bioBaseMin":base[0] if base else None,"bioBaseMax":base[1] if base else None,
            "dssGainMin":carto[0] if carto else None,"dssGainMax":carto[1] if carto else None}


def _director_rows(raw,limit,cleaner):
    if not isinstance(raw,list) or len(raw)>limit:return None
    rows=[cleaner(row,i) for i,row in enumerate(raw,1)]
    if any(r is None for r in rows) or len({r["name"].casefold() for r in rows})!=len(rows):return None
    return rows


def sanitize_director(value,historical,mapping_total):
    # Receiver accepts only bounded display values; an invalid optional
    # director must never suppress the existing validated survey instruments.
    if historical:return None
    r=mapping(value)
    if type(r.get("schema")) is not int or r["schema"]!=1:return None
    settings=director_settings(r)
    if any(r.get(k)!=v or type(r.get(k)) is not type(v) for k,v in settings.items()):return None
    mt,bt=(integer(r.get(k),0,1000000) for k in ("mappingTotal","bioTotal"))
    if mt!=mapping_total or bt is None:return None
    maps=_director_rows(r.get("mappingTargets"),settings["mappingCount"],director_mapping_row)
    bios=_director_rows(r.get("bioTargets"),settings["bioCount"],lambda row,i:director_bio_row(row))
    if (maps is None or bios is None or len(maps)>mt or len(bios)>bt
            or (settings["mode"]=="biology" and maps) or (settings["mode"]=="cartography" and bios)
            or not settings["showCompleted"] and any(b["collectionComplete"] for b in bios)):
        return None
    return {"schema":1,**settings,"mappingTotal":mt,"bioTotal":bt,"mappingTargets":maps,"bioTargets":bios}


def _project_director(raw,historical,total,settings):
    if historical:return None
    r=mapping(raw)
    if type(r.get("schema")) is not int or r["schema"]!=1:return None
    mt,bt,it=(integer(r.get(k),0,1000000) for k in ("mappingTotal","bioTotal","bioIncompleteTotal"))
    if mt!=total or bt is None or it is None or it>bt:return None
    maps=_director_rows(r.get("mappingTargets"),DIRECTOR_LIMIT,director_mapping_row)
    bios=_director_rows(r.get("bioTargets"),DIRECTOR_LIMIT,lambda row,i:director_bio_row(row))
    if maps is None or bios is None or len(maps)!=min(mt,DIRECTOR_LIMIT) or len(bios)!=min(bt,DIRECTOR_LIMIT):
        return None
    incomplete=sum(not b["collectionComplete"] for b in bios)
    if incomplete!=min(it,DIRECTOR_LIMIT):return None
    settings=director_settings(settings)
    bios=[b for b in bios if settings["showCompleted"] or not b["collectionComplete"]]
    def key(b):
        distance=(b["distanceLs"] is None,b["distanceLs"] or 0)
        value=(b["bioBaseMin"] is None,-(b["bioBaseMax"] or 0),-(b["bioBaseMin"] or 0))
        signals=-(b["remainingSignals"] if b["remainingSignals"] is not None else b["signals"])
        rank=(distance,value,signals) if settings["bioSort"]=="distance" else (signals,value,distance) if settings["bioSort"]=="signals" else (value,signals,distance)
        return (b["collectionComplete"],*rank,b["name"].casefold())
    bios.sort(key=key)
    clean={"schema":1,**settings,"mappingTotal":mt,"bioTotal":bt if settings["showCompleted"] else it,
           "mappingTargets":maps[:settings["mappingCount"]] if settings["mode"]!="biology" else [],
           "bioTargets":bios[:settings["bioCount"]] if settings["mode"]!="cartography" else []}
    return sanitize_director(clean,historical,total)

def sanitize_survey(value, frame):
    """Receiver-side allowlist. Source verifies system ID and provenance."""
    value = mapping(value)
    system = label(frame.get("currentSystem"))
    survey_system = label(value.get("system"))
    if (frame.get("connected") is not True or value.get("verifiedSystem") is not True
            or not system or not survey_system or survey_system.casefold()!=system.casefold()
            or type(value.get("historicalOnly")) is not bool):
        return None
    rows = value.get("targets")
    total = integer(value.get("eligibleCount"),0,1000000)
    if not isinstance(rows,list) or len(rows)>3 or total is None or len(rows)!=min(3,total):
        return None
    targets = []
    for rank,raw in enumerate(rows,1):
        row = mapping(raw)
        name = label(row.get("name"))
        planet = label(row.get("planetClass"))
        if not name or not planet or type(row.get("rank")) is not int or row["rank"]!=rank:
            return None
        low = integer(row.get("dssGainMin"),1,MAX_SAFE)
        high = integer(row.get("dssGainMax"),1,MAX_SAFE)
        valid_gain = low is not None and high is not None and low<=high
        distance = number(row.get("distanceLs"),0,1e12)
        targets.append({"rank":rank,"name":name,"planetClass":planet,
                        "dssGainMin":low if valid_gain else None,
                        "dssGainMax":high if valid_gain else None,"distanceLs":distance})
    if len({row["name"].casefold() for row in targets})!=len(targets):
        return None
    out={"verifiedSystem":True,"system":survey_system,"historicalOnly":value["historicalOnly"],
         "eligibleCount":total,"targets":targets}
    director=sanitize_director(value.get("director"),value["historicalOnly"],total)
    if director is not None:out["director"]=director
    overview=sanitize_overview(value.get("overview"))
    biology=sanitize_biology(value.get("biology"),value["historicalOnly"])
    if overview:out["overview"]=overview
    if biology:out["biology"]=biology
    expedition=sanitize_expedition(value.get("expedition"),value["historicalOnly"])
    if expedition is not None:out["expedition"]=expedition
    body=sanitize_body(value.get("bodyIntel"),value["historicalOnly"])
    if body:out["bodyIntel"]=body
    discoveries=sanitize_discoveries(value.get("discoveries"),value["historicalOnly"])
    if discoveries is not None:out["discoveries"]=discoveries
    if value.get("advisorAvailable") is False:
        if total!=0 or targets:return None
        out["advisorAvailable"]=False
    return out

def survey_frame(snapshot, *, connected, age, now=None, discovery_queue=None, discovery_clock=None, discovery_log_limit="10", target_director_settings=None):
    available = fresh(connected,age)
    frame = {"schema":1,"connected":available}
    if not available:
        return frame
    snapshot = mapping(snapshot)
    current = mapping(snapshot.get("system"))
    survey = mapping(snapshot.get("exploration"))
    system = mapping(survey.get("system"))
    current_name = label(current.get("name"))
    system_name = label(system.get("name"))
    current_address = address(current.get("address"))
    when = observed_time(system.get("lastObservedAt"))
    now = datetime.now(timezone.utc) if now is None else now
    if (not current_name or not system_name or current_name.casefold()!=system_name.casefold()
            or current_address is None or current_address!=address(system.get("address"))
            or when is None or when>now):
        return frame
    # Explicit historical projection wins even when replayed journal data is
    # for the current system. Legacy Scout uses the local journal source flag.
    historical = survey.get("historicalOnly")
    if historical is True:
        pass
    elif historical is False and survey.get("persistentLedger") is True:
        pass
    elif historical is None and survey.get("source")=="frontier_journal_local":
        historical = False
    else:
        return frame
    advisor = mapping(survey.get("mappingAdvisor"))
    bio=mapping(survey.get("exobiology"))
    bodies=bio.get("biologicalBodies")
    omitted=integer(bio.get("biologicalBodiesTruncated"),0,1000000)
    bio_worlds=len(bodies)+omitted if isinstance(bodies,list) and omitted is not None else None
    coverage=integer(survey.get("currentSystemValueCoverage"),1,1000000)
    overview=sanitize_overview({"known":survey.get("knownBodies"),"reported":system.get("bodyCount"),
        "scanned":survey.get("personallyScannedBodies"),"mapped":survey.get("personallyMappedBodies"),
        "estimate":survey.get("currentSystemEstimate") if coverage is not None else None,
        "fssComplete":system.get("fssComplete"),"bioWorlds":bio_worlds})
    surface=_scoped_surface(snapshot,system,now) if not historical else None
    selection=_body_focus(survey,snapshot,system,historical,now,surface)
    biology=_biology(selection,snapshot,historical,now,surface)
    expedition=_expedition(survey,historical,now)
    body_intel=_body_intel(selection)
    discoveries=_discoveries(survey,advisor,historical,now,queue=discovery_queue,
        queue_scope=(snapshot.get("sessionId"),snapshot.get("commander")),clock=discovery_clock,log_limit=discovery_log_limit)
    advisor_available=bool(advisor)
    if not advisor_available and not (overview or biology or expedition or body_intel or discoveries is not None):return frame
    if advisor_available and advisor.get("rankingBasis")!=BASIS:return frame
    rows = advisor.get("targets") if advisor_available else []
    total = integer(advisor.get("eligibleCount"),0,1000000) if advisor_available else 0
    if (not isinstance(rows,list) or total is None or len(rows)!=min(total,8)):
        return frame
    # Keep the existing advisor ordering and first three rows. Community
    # catalog hints are deliberately not mixed into personal scan targets.
    projected = []
    for raw in rows[:3]:
        row = mapping(raw)
        projected.append({**row,"distanceLs":row.get("distanceLs")
            if row.get("distanceStatus")=="journal_confirmed_from_arrival" else None})
    clean = sanitize_survey({"verifiedSystem":True,"system":system_name,
                            "historicalOnly":historical,"eligibleCount":total,"targets":projected,
                            "overview":overview,"biology":biology,"expedition":expedition,"bodyIntel":body_intel,"discoveries":discoveries,"advisorAvailable":advisor_available},
                           {"connected":True,"currentSystem":current_name})
    if clean is not None:
        director=_project_director(survey.get("targetDirector"),historical,total,target_director_settings)
        if director is not None:clean["director"]=director
        frame["survey"] = clean
    return frame
