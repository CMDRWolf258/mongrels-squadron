"""Conservative historical FSD estimates; no live or navigation authority."""
from datetime import datetime, timezone
from inventory_comparison import amount, quantity
from inventory import stamp
from ship_model import _update_current_jump_range_locked

MAX_SKEW_SECONDS = 5
MAIN_SHIP = 1 << 24
FIGHTER_OR_SRV = (1 << 25) | (1 << 26)
ON_FOOT_OR_TAXI = (1 << 0) | (1 << 1) | (1 << 2)

STATUSES = {"not_observed","recovering","session_unverified","dashboard_unavailable",
            "dashboard_not_main_ship","observation_times_not_aligned","ship_unverified",
            "cargo_unverified","fuel_unverified","model_unverified","estimated_historical"}


def mapping(value):
    return value if isinstance(value, dict) else {}


def unknown(status):
    return {"historicalOnly":True,"commanderVerified":False,"status":status,"estimate":None}


def close_times(a,b):
    return a is not None and b is not None and abs((a-b).total_seconds()) <= MAX_SKEW_SECONDS


def main_ship(flags, flags2):
    return (type(flags) is int and 0 <= flags < 2**64 and bool(flags & MAIN_SHIP)
            and not flags & FIGHTER_OR_SRV and type(flags2) is int and 0 <= flags2 < 2**64
            and not flags2 & ON_FOOT_OR_TAXI)


def estimate(snapshot, now=None):
    now = now or datetime.now(timezone.utc)
    if not isinstance(snapshot,dict) or snapshot.get("status") != "observed":
        return unknown("not_observed")
    if snapshot.get("unread"):
        return unknown("recovering")
    obs, inv, dashboard = (mapping(snapshot.get(k)) for k in ("observation","inventory","dashboard"))
    if not obs.get("commander") or obs.get("shutdown_observed"):
        return unknown("session_unverified")
    if dashboard.get("status") != "observed":
        return unknown("dashboard_unavailable")
    if not main_ship(dashboard.get("Flags"), dashboard.get("Flags2", 0)):
        return unknown("dashboard_not_main_ship")
    journal_time, dash_time = stamp(obs.get("timestamp")), stamp(dashboard.get("timestamp"))
    # Status.json contains no commander or ship ID. Timestamp proximity is
    # necessary but not identity proof; estimates remain conditional.
    if not close_times(journal_time,dash_time) or dash_time > now:
        return unknown("observation_times_not_aligned")
    ship, cargo = mapping(inv.get("ship")), mapping(inv.get("cargo"))
    ship_id = quantity(ship.get("shipId"))
    ship_time, cargo_time = stamp(ship.get("timestamp")), stamp(cargo.get("timestamp"))
    if (ship_id is None or ship.get("source") != "Loadout" or ship_time is None
            or ship_time > journal_time or ship_time > dash_time):
        return unknown("ship_unverified")
    cap, used = quantity(ship.get("CargoCapacity")), quantity(cargo.get("count"))
    if (cap is None or used is None or used > cap or used != quantity(dashboard.get("cargo"))
            or cargo.get("source") not in ("journal","matchedCargoSidecar")
            or cargo_time is None or cargo_time > journal_time or cargo_time > dash_time
            or cargo_time < ship_time):
        return unknown("cargo_unverified")
    fuel, tanks = mapping(dashboard.get("fuel")), mapping(ship.get("FuelCapacity"))
    main, reserve, main_cap, reserve_cap = (amount(v) for v in (
        fuel.get("FuelMain"),fuel.get("FuelReservoir"),tanks.get("Main"),tanks.get("Reserve")))
    if (None in (main,reserve,main_cap,reserve_cap) or main > main_cap + 0.001
            or reserve > reserve_cap + 0.001):
        return unknown("fuel_unverified")
    model = mapping(ship.get("jumpModel"))
    mass = amount(ship.get("UnladenMass"))
    fields = ("optimalMass","maxFuelPerJump","ratingConstant","powerConstant","guardianBoost")
    values = {k:amount(model.get(k)) for k in fields}
    if (mass is None or mass <= 0 or any(v is None for v in values.values())
            or any(values[k] <= 0 for k in fields[:-1]) or not 1 <= values["powerConstant"] <= 5):
        return unknown("model_unverified")
    # Preserve production model parity, not a claim about usable main-tank fuel.
    # The shared formula includes reserve in fuel available. Do not publish
    # a range when reserve would be needed to reach the model's jump fuel.
    if main < min(main + reserve, values["maxFuelPerJump"]):
        return unknown("fuel_unverified")
    candidate = {"jumpModel":values,"unladenMass":mass}
    _update_current_jump_range_locked(candidate,{"fuelMain":main,"fuelReserve":reserve,"cargo":used})
    result = {k:amount(candidate.get(k)) for k in ("currentMass","jumpFuelUsed","currentJumpRange")}
    if any(v is None for v in result.values()):
        return unknown("model_unverified")
    return {**unknown("estimated_historical"),"estimate":{
        **result,"shipId":ship_id,"fuelMain":main,"fuelReserve":reserve,"cargo":used,
        "observedAt":dashboard["timestamp"],"shipObservedAt":ship["timestamp"],
        "cargoObservedAt":cargo["timestamp"],"method":"elite_fsd_formula"}}


def project_estimate(value):
    value = mapping(value)
    status = value.get("status")
    if not isinstance(status,str) or status not in STATUSES:
        status = "not_observed"
    result = unknown(status)
    if status != "estimated_historical":
        return result
    e = mapping(value.get("estimate"))
    fields = ("currentMass","jumpFuelUsed","currentJumpRange","fuelMain","fuelReserve")
    amounts = {k:amount(e.get(k)) for k in fields}
    dates = {k:e.get(k) for k in ("observedAt","shipObservedAt","cargoObservedAt")}
    ship_id, cargo = quantity(e.get("shipId")), quantity(e.get("cargo"))
    if (value.get("historicalOnly") is not True or value.get("commanderVerified") is not False
            or e.get("method") != "elite_fsd_formula" or ship_id is None or cargo is None
            or any(v is None for v in amounts.values()) or any(stamp(v) is None for v in dates.values())
            or not stamp(dates["shipObservedAt"]) <= stamp(dates["cargoObservedAt"]) <= stamp(dates["observedAt"])
            or amounts["jumpFuelUsed"] > amounts["fuelMain"] + 0.000001):
        return unknown("model_unverified")
    result["estimate"] = {**amounts,**dates,"shipId":ship_id,"cargo":cargo,"method":"elite_fsd_formula"}
    return result
