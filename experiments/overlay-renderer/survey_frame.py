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

def sanitize_biology(value,historical):
    if historical:return None
    row=mapping(value)
    body=label(row.get("body"))
    if not body or row.get("focus") not in ("surface","last_observed"):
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

def _biology(survey,snapshot,system,historical,now):
    bio=mapping(survey.get("exobiology"))
    rows=bio.get("biologicalBodies")
    if not isinstance(rows,list) or len(rows)>1000:return None
    rows=[r for r in rows if isinstance(r,dict) and label(r.get("bodyName"))]
    if not rows:return None
    status=mapping(snapshot.get("status"))
    when=observed_time(status.get("timestamp"))
    current=label(status.get("bodyName"))
    fix=(not historical and current and status.get("hasLatLong") is True
         and address(status.get("systemAddress"))==address(system.get("address"))
         and when is not None and 0<=(now-when).total_seconds()<=30)
    scoped=[r for r in rows if fix and r["bodyName"].casefold()==current.casefold()]
    if len(scoped)>1:return None
    body=scoped[0] if scoped else None
    focus="surface" if body else "last_observed"
    # In transit a unique explicitly active specimen is useful, but never
    # claim a live surface position or select a guessed biological world.
    if body is None and not historical:
        active=[r for r in rows if label(r.get("activeSpeciesId"))]
        if len(active)==1:body=active[0]
    if body is None:return None
    out={"body":body["bodyName"],"focus":focus,"signals":body.get("signals")}
    specimens=body.get("sampledSpecies")
    if not isinstance(specimens,list) or len(specimens)>2000:return sanitize_biology(out,historical)
    aid=label(body.get("activeSpeciesId"))
    def known_sample(row):
        row=mapping(row); stamp=observed_time(row.get("lastScanAt"))
        return label(row.get("species")) and stamp is not None and stamp<=now
    candidates=[r for r in specimens if isinstance(r,dict) and known_sample(r) and aid and
                r.get("speciesId")==aid and integer(r.get("samples"),1,2) is not None and r.get("completed") is False]
    if not aid and focus=="surface":
        candidates=[r for r in specimens if isinstance(r,dict) and known_sample(r) and r.get("samples")==3 and r.get("completed") is True]
        candidates=sorted(candidates,key=lambda r:observed_time(r["lastScanAt"]),reverse=True)[:1]
    if len(candidates)==1:
        sample=candidates[0]
        out.update(species=sample.get("species"),samples=sample["samples"],baseEstimate=sample.get("estimatedBaseValue"),
                   requiredMeters=sample.get("geneticDistanceMeters"))
        if focus=="surface" and status.get("onFootOnPlanet") is True and sample["samples"]<3:
            fix=_nearest_sample(sample,status,now)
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
    overview=sanitize_overview(value.get("overview"))
    biology=sanitize_biology(value.get("biology"),value["historicalOnly"])
    if overview:out["overview"]=overview
    if biology:out["biology"]=biology
    expedition=sanitize_expedition(value.get("expedition"),value["historicalOnly"])
    if expedition is not None:out["expedition"]=expedition
    if value.get("advisorAvailable") is False:
        if total!=0 or targets:return None
        out["advisorAvailable"]=False
    return out

def survey_frame(snapshot, *, connected, age, now=None):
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
    biology=_biology(survey,snapshot,system,historical,now)
    expedition=_expedition(survey,historical,now)
    advisor_available=bool(advisor)
    if not advisor_available and not (overview or biology or expedition):return frame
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
                            "overview":overview,"biology":biology,"expedition":expedition,"advisorAvailable":advisor_available},
                           {"connected":True,"currentSystem":current_name})
    if clean is not None:
        frame["survey"] = clean
    return frame
