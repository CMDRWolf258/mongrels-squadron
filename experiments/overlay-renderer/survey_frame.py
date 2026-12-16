"""Read-only DSS display projection. Never ranks, values or credits a body."""
from datetime import datetime, timezone
import re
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
    return {"verifiedSystem":True,"system":survey_system,"historicalOnly":value["historicalOnly"],
            "eligibleCount":total,"targets":targets}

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
    if advisor.get("rankingBasis")!=BASIS:
        return frame
    rows = advisor.get("targets")
    total = integer(advisor.get("eligibleCount"),0,1000000)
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
                            "historicalOnly":historical,"eligibleCount":total,"targets":projected},
                           {"connected":True,"currentSystem":current_name})
    if clean is not None:
        frame["survey"] = clean
    return frame
