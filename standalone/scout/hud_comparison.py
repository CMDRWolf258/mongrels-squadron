"""Development-only Scout comparison client for HUD diagnostics.

No production HUD mutations, persistent settings, reporting, or background polling.
"""
from __future__ import annotations

from datetime import datetime, timezone
import http.client
import json
import re
from urllib.parse import urlsplit
from inventory_comparison import amount, boolean, free_space, production_totals, validated_totals
from navigation_observation import address, project_navigation
from route_recovery import validate_summary
from fuel_estimate import project_estimate, main_ship, close_times
from exploration_diagnostics import project_exploration
from expedition_session import project_session
from expedition_credits import project_credits

MAX_BODY = 16 * 1024
MAX_PRODUCTION_BODY = 4 * 1024 * 1024
MAX_AGE = 5
MAX_OBSERVATION_SKEW = 5
PRODUCTION_PORT = 43857
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}\Z")


def endpoint_port(endpoint):
    parsed = urlsplit(endpoint)
    if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1"
            or parsed.username is not None or parsed.password is not None
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        raise ValueError("invalid_development_endpoint")
    port = parsed.port
    if port is None or port == PRODUCTION_PORT or port == 43858 or not 1 <= port <= 65535:
        raise ValueError("invalid_development_port")
    if parsed.netloc != f"127.0.0.1:{port}":
        raise ValueError("invalid_development_endpoint")
    return port


def read_json(port, path, limit, token=None):
    # http.client never follows redirects or uses configured HTTP proxies.
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        headers = {"Accept": "application/json", "Connection": "close"}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError("http_" + str(response.status))
        if response.getheader("Content-Type", "").split(";")[0].strip() != "application/json":
            raise ValueError("invalid_content_type")
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("response_too_large")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("invalid_response")
        return data
    finally:
        connection.close()


def timestamp(value):
    if not isinstance(value, str) or len(value) > 64:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp if stamp.tzinfo is not None else None
    except ValueError:
        return None


def mapping(value):
    return value if isinstance(value, dict) else {}


def label(value):
    return value.strip() if isinstance(value, str) and len(value) <= 256 else ""


def count(value):
    return value if type(value) is int and 0 <= value < 2**31 else None


def compare(development, production, now=None):
    now = now or datetime.now(timezone.utc)
    dev, prod = mapping(development), mapping(production)
    result = {"source": "standalone-scout-comparison", "historicalOnly": True,
              "reportingEnabled": False, "status": "unavailable", "fields": {}}
    if (type(dev.get("schemaVersion")) is not int or dev["schemaVersion"] != 1
            or dev.get("source") != "standalone-scout-development"
            or dev.get("historicalOnly") is not True
            or dev.get("liveGalaxyVerified") is not False
            or dev.get("reportingEnabled") is not False):
        result["status"] = "invalid_development_contract"
        return result
    published = timestamp(dev.get("lastPublishedAt"))
    if published is None:
        result["status"] = "no_publication"
        return result
    age = (now - published).total_seconds()
    result["publicationAgeSeconds"] = round(age, 2)
    if age < -2 or age > MAX_AGE:
        result["status"] = "stale_development"
        return result
    if (dev.get("readerStatus") != "observed" or dev.get("recovering") is not False
            or dev.get("shutdownObserved") is not False):
        result["status"] = "development_not_ready"
        return result
    if not label(prod.get("sessionId")) or not label(prod.get("commander")):
        result["status"] = "production_unavailable"
        return result
    if not label(dev.get("commander")) or label(dev["commander"]).casefold() != label(prod["commander"]).casefold():
        result["status"] = "commander_not_matched"
        return result
    dev_time = timestamp(dev.get("observedAt"))
    prod_time = timestamp(prod.get("updatedAt"))
    if dev_time is None or prod_time is None or abs((dev_time-prod_time).total_seconds()) > MAX_OBSERVATION_SKEW:
        # EDMC updatedAt can be a dashboard event; standalone observedAt is
        # a journal event. Do not discard safe diagnostic values or treat
        # asynchronous snapshots as qualified matches.
        result["status"] = "observation_times_not_aligned"
        result["observationTimes"] = {
            "standalone": dev_time.isoformat() if dev_time else None,
            "production": prod_time.isoformat() if prod_time else None,
            "skewSeconds": round(abs((dev_time-prod_time).total_seconds()), 2)
                if dev_time and prod_time else None,
        }
        a_ship, b_ship = mapping(dev.get("ship")), mapping(prod.get("ship"))
        b_cargo = mapping(prod.get("cargo"))
        a_nav = mapping(mapping(dev.get("navigationObservation")).get("system"))
        pairs = {
            "system": (label(dev.get("system")), label(mapping(prod.get("system")).get("name"))),
            "systemAddress": (address(a_nav.get("address")), address(mapping(prod.get("system")).get("address"))),
            "shipName": (label(a_ship.get("name")), label(b_ship.get("name"))),
            "shipType": (label(a_ship.get("type")), label(b_ship.get("type"))),
            "shipId": (count(a_ship.get("shipId")), count(b_ship.get("shipId"))),
            "shipIdent": (label(a_ship.get("ident")), label(b_ship.get("ident"))),
            **{key: (amount(a_ship.get(key)), amount(b_ship.get(key)))
               for key in ("maxJumpRange", "unladenMass", "fuelCapacity", "fuelReserveCapacity")},
            "fuelScoopInstalled": (boolean(a_ship.get("fuelScoopInstalled")), boolean(b_ship.get("fuelScoopInstalled"))),
            "cargoCapacity": (count(a_ship.get("cargoCapacity")), count(b_ship.get("cargoCapacity"))),
            "cargoCount": (count(dev.get("cargoCount")), count(b_cargo.get("used"))),
        }
        result["fields"] = {key: {"standalone": a, "production": b,
                                  "status": "unknown", "reason": "snapshot_times_not_aligned"}
                            for key, (a, b) in pairs.items()}
        return result
    # Matching timestamps are not evidence of live play. Historical comparisons only.
    dev_ship, prod_ship = mapping(dev.get("ship")), mapping(prod.get("ship"))
    prod_cargo = mapping(prod.get("cargo"))
    dev_cargo_stamp = timestamp(dev.get("cargoObservedAt"))
    prod_cargo_stamp = timestamp(prod_cargo.get("updatedAt"))
    dev_ship_id, prod_ship_id = count(dev_ship.get("shipId")), count(prod_ship.get("shipId"))
    ship_mismatch = dev_ship_id is not None and prod_ship_id is not None and dev_ship_id != prod_ship_id
    # Production system/ship fields have no reliable field-specific timestamps.
    # Their values can agree at snapshot level only, not prove event parity.
    pairs = {
        "system": (label(dev.get("system")), label(mapping(prod.get("system")).get("name")),
                   dev.get("systemObservedAt"), dev.get("systemSource"), None),
        "shipName": (label(dev_ship.get("name")), label(prod_ship.get("name")),
                     dev_ship.get("observedAt"), dev_ship.get("source"), None),
        "shipType": (label(dev_ship.get("type")), label(prod_ship.get("type")),
                     dev_ship.get("observedAt"), dev_ship.get("source"), None),
        "cargoCapacity": (count(dev_ship.get("cargoCapacity")), count(prod_ship.get("cargoCapacity")),
                          dev_ship.get("observedAt"), dev_ship.get("source"), None),
        "shipId": (dev_ship_id, prod_ship_id, dev_ship.get("observedAt"), dev_ship.get("source"), None),
        "shipIdent": (label(dev_ship.get("ident")), label(prod_ship.get("ident")),
                      dev_ship.get("observedAt"), dev_ship.get("source"), None),
        **{key: (amount(dev_ship.get(key)), amount(prod_ship.get(key)),
                 dev_ship.get("observedAt"), dev_ship.get("source"), None)
           for key in ("maxJumpRange", "unladenMass", "fuelCapacity", "fuelReserveCapacity")},
        "fuelScoopInstalled": (boolean(dev_ship.get("fuelScoopInstalled")), boolean(prod_ship.get("fuelScoopInstalled")),
                               dev_ship.get("observedAt"), dev_ship.get("source"), None),
        "cargoCount": (count(dev.get("cargoCount")), count(prod_cargo.get("used")),
                       dev.get("cargoObservedAt"), dev.get("cargoSource"), prod_cargo.get("updatedAt")),
    }
    for key, (a, b, observed, source, production_observed) in pairs.items():
        dev_stamp = timestamp(observed)
        allowed = (("Location", "FSDJump", "CarrierJump") if key == "system" else
                   ("journal", "matchedCargoSidecar") if key == "cargoCount" else ("LoadGame", "Loadout"))
        source = source if source in allowed else None
        reason = "snapshot_values_only"
        if key not in ("system", "shipId") and ship_mismatch:
            reason = "ship_identity_mismatch"
        elif a is None or b is None or a == "" or b == "":
            reason = "value_unavailable"
        elif dev_stamp is None or source is None:
            reason = "standalone_provenance_missing"
        elif dev_stamp > dev_time:
            reason = "standalone_field_after_snapshot"
        elif key == "cargoCount":
            if prod_cargo.get("vessel") != "Ship":
                reason = "production_ship_hold_unverified"
            elif dev_cargo_stamp is None or prod_cargo_stamp is None:
                reason = "cargo_time_missing"
            elif abs((dev_cargo_stamp - prod_cargo_stamp).total_seconds()) > MAX_OBSERVATION_SKEW:
                reason = "cargo_times_not_aligned"
            elif prod_cargo_stamp > now:
                reason = "production_cargo_after_sample"
            else:
                reason = "cargo_timestamps_aligned"
        comparable = reason in {"snapshot_values_only", "cargo_timestamps_aligned"}
        if not comparable:
            state = "unknown"
        elif (abs(a-b) <= 0.01 if key in ("maxJumpRange", "unladenMass", "fuelCapacity", "fuelReserveCapacity")
              else a.casefold() == b.casefold() if isinstance(a, str) and isinstance(b, str) else a == b):
            state = "match"
        else:
            state = "difference"
        result["fields"][key] = {
            "standalone": a, "production": b, "status": state, "reason": reason,
            "standaloneObservedAt": dev_stamp.isoformat() if dev_stamp else None,
            "standaloneSource": source,
            "productionObservedAt": prod_cargo_stamp.isoformat() if key == "cargoCount" and prod_cargo_stamp else None,
        }
    # Production system address is comparable at snapshot level; production
    # combat target and squadron route are not the game FSD target/route.
    nav = project_navigation(dev.get("navigationObservation") and {
        "system": mapping(dev.get("navigationObservation")).get("system"),
        "target": mapping(dev.get("navigationObservation")).get("target"),
        "route_signal": mapping(dev.get("navigationObservation")).get("routeSignal"),
    })
    location = nav["system"] or {}
    loc_stamp = timestamp(location.get("observedAt"))
    valid_location = (loc_stamp is not None and loc_stamp <= dev_time and
                      loc_stamp == timestamp(dev.get("systemObservedAt")) and
                      location.get("source") == dev.get("systemSource") and
                      label(location.get("name")).casefold() == label(dev.get("system")).casefold())
    a_address = address(location.get("address")) if valid_location else None
    b_address = address(mapping(prod.get("system")).get("address"))
    state = "unknown" if a_address is None or b_address is None else "match" if a_address == b_address else "difference"
    result["fields"]["systemAddress"] = {**result["fields"]["system"],
        "standalone":a_address,"production":b_address,"status":state,
        "reason":"snapshot_values_only" if state != "unknown" else "value_unavailable"}
    for key in ("target","routeSignal"):
        sample = nav[key]
        if sample is not None and timestamp(sample["observedAt"]) > dev_time:
            nav[key] = None
    nav["system"] = location if valid_location else None
    result["navigationObservation"] = nav
    result["navigationHistoricalOnly"] = True
    result["routeRecovery"] = validate_summary(dev.get("routeRecovery"), nav["routeSignal"], nav["system"], dev_time)
    # Cargo details inherit the existing timestamp/vessel gate, and additionally
    # require matching explicit ship IDs and independently reconciled totals.
    cargo_field = result["fields"]["cargoCount"]
    reason = cargo_field["reason"]
    if reason == "cargo_timestamps_aligned" and (dev_ship_id is None or prod_ship_id is None):
        reason = "ship_identity_unverified"
    a_totals = validated_totals(dev.get("cargoTotals"), dev.get("cargoCount"))
    b_totals = (validated_totals(prod_cargo.get("comparisonTotals"), prod_cargo.get("used"))
                if "comparisonTotals" in prod_cargo else production_totals(prod_cargo))
    manifest_reason = reason
    if manifest_reason == "cargo_timestamps_aligned" and (a_totals is None or b_totals is None):
        manifest_reason = "cargo_manifest_unverified"
    def detail(a, b, why, equal=None):
        status = "unknown"
        if why == "cargo_timestamps_aligned":
            status = "match" if (a == b if equal is None else equal) else "difference"
        return {**cargo_field, "standalone":a, "production":b, "reason":why, "status":status}
    result["fields"]["cargoManifest"] = detail(
        len(a_totals) if a_totals is not None else None,
        len(b_totals) if b_totals is not None else None, manifest_reason, a_totals == b_totals)
    result["cargoCommodities"] = []
    if manifest_reason == "cargo_timestamps_aligned":
        for key in sorted(a_totals.keys() | b_totals.keys()):
            result["cargoCommodities"].append({"key":key, **detail(a_totals.get(key, 0), b_totals.get(key, 0), manifest_reason)})
    a_free = free_space(dev_ship.get("cargoCapacity"), dev.get("cargoCount"))
    b_free = free_space(prod_cargo.get("capacity"), prod_cargo.get("used"))
    free_reason = reason
    ship_stamp = timestamp(dev_ship.get("observedAt"))
    if free_reason == "cargo_timestamps_aligned" and (
            a_free is None or b_free is None or count(prod_cargo.get("free")) != b_free
            or ship_stamp is None or dev_ship.get("source") not in ("LoadGame", "Loadout")
            or ship_stamp > dev_cargo_stamp):
        free_reason = "cargo_capacity_unverified"
    result["fields"]["cargoFree"] = detail(a_free, b_free, free_reason)
    fuel = project_estimate(dev.get("fuelEstimate"))
    e = fuel["estimate"]
    prod_status = mapping(prod.get("status"))
    fuel_reason = "fuel_estimate_unavailable"
    dev_fuel_time = timestamp(e.get("observedAt")) if e else None
    prod_fuel_time = timestamp(prod_status.get("timestamp"))
    if e:
        if (e["shipId"] != dev_ship_id or dev_ship_id is None or prod_ship_id != dev_ship_id
                or e["cargo"] != count(dev.get("cargoCount"))
                or timestamp(e["shipObservedAt"]) != timestamp(dev_ship.get("observedAt"))
                or timestamp(e["cargoObservedAt"]) != dev_cargo_stamp):
            fuel_reason = "fuel_identity_unverified"
        elif (not close_times(dev_fuel_time,dev_time) or dev_fuel_time > now
              or not close_times(dev_fuel_time,prod_fuel_time) or prod_fuel_time > now
              or not main_ship(prod_status.get("flags"),prod_status.get("flags2",0))
              or count(prod_status.get("cargo")) != e["cargo"]):
            fuel_reason = "fuel_samples_not_aligned"
        else:
            fuel_reason = "fuel_historical_only"
    result["fuelEstimate"] = fuel if fuel_reason == "fuel_historical_only" else {
        "historicalOnly":True,"commanderVerified":False,"status":fuel["status"],"estimate":None}
    for key, b in (("fuelMain",prod_status.get("fuelMain")),("fuelReserve",prod_status.get("fuelReserve")),
                   ("currentMass",prod_ship.get("currentMass")),("jumpFuelUsed",prod_ship.get("jumpFuelUsed")),
                   ("currentJumpRange",prod_ship.get("currentJumpRange"))):
        a, b = amount(e.get(key)) if e else None, amount(b)
        reason = fuel_reason
        # Production formula values are derived from the dashboard but do not
        # carry independent field timestamps; require ship timestamp alignment.
        if reason == "fuel_historical_only" and key not in ("fuelMain","fuelReserve") and timestamp(prod_ship.get("timestamp")) != prod_fuel_time:
            reason = "fuel_samples_not_aligned"
        status = "unknown"
        if reason == "fuel_historical_only" and a is not None and b is not None:
            status = "match" if abs(a-b) <= 0.01 else "difference"
        elif reason == "fuel_historical_only":
            reason = "value_unavailable"
        result["fields"][key] = {"standalone":a,"production":b,"status":status,"reason":reason,
                                 "standaloneObservedAt":dev_fuel_time.isoformat() if dev_fuel_time else None,
                                 "productionObservedAt":prod_fuel_time.isoformat() if prod_fuel_time else None,
                                 "standaloneSource":"conditionalStatusEstimate" if e else None}
    # Persistent production totals and bounded replay have different scopes.
    survey = project_exploration(dev.get("explorationDiagnostics"))
    detail = survey["systemDetail"]
    location = nav["system"] or {}
    if detail is not None and (detail["address"] != address(location.get("address"))
            or detail["name"].casefold() != label(location.get("name")).casefold()
            or timestamp(detail["lastObservedAt"]) > dev_time):
        survey["systemDetail"] = None
    result["explorationDiagnostics"] = survey
    result["expeditionDevelopment"] = project_session(dev.get("expeditionDevelopment"))
    result["expeditionCredits"] = project_credits(dev.get("expeditionCredits")) if result["expeditionDevelopment"]["status"] in ("active","ended") else project_credits(None)
    result["status"] = "compared_historical"
    return result


def validate_connection(endpoint, token):
    port = endpoint_port(endpoint)
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        raise ValueError("invalid_session_token")
    return port


def fetch_development(endpoint, token):
    return read_json(validate_connection(endpoint, token), "/dev/v1/state", MAX_BODY, token)


def unavailable_comparison(status="connection_or_contract_error"):
    return {"source": "standalone-scout-comparison", "historicalOnly": True,
            "reportingEnabled": False, "status": status, "fields": {}}


def fetch_comparison(endpoint, token):
    try:
        development = fetch_development(endpoint, token)
        production = read_json(PRODUCTION_PORT, "/v1/state", MAX_PRODUCTION_BODY)
        return compare(development, production)
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        return unavailable_comparison()


def main():
    import argparse
    from getpass import getpass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("endpoint", help="Development bridge loopback URL")
    args = parser.parse_args()
    token = getpass("Development session token: ")
    result = fetch_comparison(args.endpoint, token)
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0 if result["status"] == "compared_historical" else 1


if __name__ == "__main__":
    raise SystemExit(main())
