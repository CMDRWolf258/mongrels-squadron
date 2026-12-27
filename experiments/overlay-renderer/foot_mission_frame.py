"""Bounded local Odyssey mission display, independent of squadron orders."""
from datetime import datetime, timezone
from frame_contract import mapping,label
from survey_frame import observed_time,integer
from combat_frame import project_foot
import math

LIMIT=6
OUTCOMES=("MissionCompleted","MissionFailed","MissionAbandoned")
def sanitize_foot_missions(value,connected):
    row=mapping(value)
    if connected is not True or row.get("mode")!="FOOT":return None
    state=row.get("state")
    if state in ("WAITING","UNSUPPORTED"):return {"mode":"FOOT","state":state}
    if state!="OBSERVED":return None
    system=label(row.get("currentSystem"));at=observed_time(row.get("observedAt"))
    totals=[integer(row.get(k),0,128) for k in ("activeCount","otherCount","rowsOmitted")]
    rows=row.get("rows")
    if (not system or at is None or any(v is None for v in totals) or
            type(row.get("fullBoard")) is not bool or not isinstance(rows,list) or len(rows)>LIMIT):
        return None
    active,other,omitted=totals
    if active+other>128 or active!=len(rows)+omitted or omitted and len(rows)!=LIMIT:return None
    result={"mode":"FOOT","state":"OBSERVED","currentSystem":system,"observedAt":row["observedAt"],
            "fullBoard":row["fullBoard"],"activeCount":active,"otherCount":other,"rowsOmitted":omitted,"rows":[]}
    backpack_at=observed_time(row.get("backpackObservedAt"))
    if "backpackObservedAt" in row:
        if backpack_at is None:return None
        result["backpackObservedAt"]=row["backpackObservedAt"]
    for raw in rows:
        raw=mapping(raw);name=label(raw.get("name"))
        if not name:return None
        item={"name":name}
        for key in ("faction","destinationSystem","destinationStation","destinationSettlement","target","targetType"):
            if key in raw:
                if not (v:=label(raw[key])):return None
                item[key]=v
        item["local"]=item.get("destinationSystem","").casefold()==system.casefold()
        if "targetCount" in raw:
            n=integer(raw["targetCount"],0,10**9)
            if n is None:return None
            item["targetCount"]=n
        if "delivery" in raw:
            d=mapping(raw["delivery"]);required=integer(d.get("required"),1,10**9);delivered=integer(d.get("delivered"),0,10**9)
            if required is None or delivered is None or delivered>required:return None
            item["delivery"]={"required":required,"delivered":delivered}
        if "expiry" in raw:
            expiry=observed_time(raw["expiry"]);mins=integer(raw.get("minutesRemaining"),0,10**8)
            if expiry is None or mins is None or type(raw.get("deadlinePassed")) is not bool or (raw["deadlinePassed"] and mins!=0):return None
            item.update(expiry=raw["expiry"],minutesRemaining=mins,deadlinePassed=raw["deadlinePassed"])
        elif "minutesRemaining" in raw or "deadlinePassed" in raw:return None
        if "taggedCarried" in raw:
            n=integer(raw["taggedCarried"],0,10**9)
            if backpack_at is None or n is None:return None
            item["taggedCarried"]=n
        result["rows"].append(item)
    if backpack_at is not None and any("taggedCarried" not in item for item in result["rows"]):return None
    if "latestOutcome" in row:
        outcome=mapping(row["latestOutcome"]);name=label(outcome.get("name"));when=observed_time(outcome.get("observedAt"))
        if not name or outcome.get("outcome") not in OUTCOMES or when is None or when>at:return None
        result["latestOutcome"]={"name":name,"outcome":outcome["outcome"],"observedAt":outcome["observedAt"]}
    return result

def project_foot_missions(snapshot,now=None):
    now=now or datetime.now(timezone.utc)
    state=mapping(snapshot)
    caps=state.get("supportedCapabilities")
    if (state.get("source")!="standalone-scout-hud-compatibility" or not isinstance(caps,list)
            or "footMissions" not in caps or "footMissions" in (state.get("unsupportedCapabilities") or ())):
        return {"mode":"FOOT","state":"UNSUPPORTED"}
    waiting={"mode":"FOOT","state":"WAITING"}
    source=mapping(state.get("footMissions"))
    if source.get("state")!="OBSERVED":return waiting
    at=observed_time(source.get("observedAt"))
    if at is None or at>now or source.get("currentSystem")!=mapping(state.get("system")).get("name"):return waiting
    rows=source.get("rows")
    if not isinstance(rows,list) or len(rows)>LIMIT:return waiting
    backpack=observed_time(source.get("backpackObservedAt"))
    qualified=(backpack is not None and backpack<=now and project_foot(state,now) is not None
               and source.get("backpackObservedAt")==mapping(state.get("footBackpack")).get("observedAt"))
    result={**source,"mode":"FOOT","rows":[]}
    if not qualified:result.pop("backpackObservedAt",None)
    for raw in rows:
        if not isinstance(raw,dict):return waiting
        item=dict(raw)
        if not qualified:item.pop("taggedCarried",None)
        if "expiry" in raw:
            expiry=observed_time(raw["expiry"])
            if expiry is None:return waiting
            seconds=(expiry-now).total_seconds()
            item.update(deadlinePassed=seconds<=0,minutesRemaining=max(0,math.ceil(seconds/60)))
        result["rows"].append(item)
    return sanitize_foot_missions(result,True) or waiting
