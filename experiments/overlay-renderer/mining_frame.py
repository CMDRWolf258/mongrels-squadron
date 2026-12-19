"""Read-only projection of precomputed HUD compass observations.

Caller must supply the same stable snapshot used for the navigation results.
Never call selection helpers, compute new bearings or perform I/O here.
"""
import math
import re
from frame_contract import mapping, label, fresh

CENTRAL_ADDRESS = "560820275507"
CENTRAL_SYSTEM = "NGC 2546 Sector UZ-G d10-16"

def number(v, low, high):
    return v if type(v) in (int, float) and low <= v <= high and math.isfinite(v) else None

def sanitize_mining_navigation(value,connected):
    row=mapping(value)
    if connected is not True or row.get("status") not in ("queued","active"): return None
    system=label(row.get("systemName"))
    body=label(row.get("body"))
    signal=row.get("signal")
    if not system or not body or type(signal) is not int or not 1<=signal<=999: return None
    if not body.casefold().startswith((system+" ").casefold()):
        if system.casefold()!=CENTRAL_SYSTEM.casefold() or not re.fullmatch(r"[a-z]?\s*\d+(?:\s*[a-z]+)?",body,re.I): return None
        body=system+" "+body
    result={"status":row["status"],"systemName":system,"body":body,"signal":signal}
    commodity=label(row.get("commodity"))
    if commodity: result["commodity"]=commodity
    return result

def mining_frame(snapshot, *, connected, age, signal=None, location_nav=None, deposit_nav=None):
    available = fresh(connected, age)
    frame = {"schema": 1, "connected": available}
    if not available:
        return frame
    snapshot = mapping(snapshot)
    system = mapping(snapshot.get("system"))
    status = mapping(snapshot.get("status"))
    address = str(system.get("address") or "")
    name = label(system.get("name"))
    body = label(status.get("bodyName"))
    if not re.fullmatch(r"[0-9]{1,20}", address) or int(address) == 0 or not name or not body:
        return frame
    if not body.casefold().startswith((name + " ").casefold()):
        return frame
    central = address == CENTRAL_ADDRESS
    if central != (name.casefold() == CENTRAL_SYSTEM.casefold()):
        return frame
    mining = {"verifiedBody": True, "body": body, "localOnly": not central}
    frame["mining"] = mining
    if type(signal) is not int or not 1 <= signal <= 1000000:
        return frame
    mining["signal"] = signal
    position = (number(status.get("latitude"), -90, 90) is not None
                and number(status.get("longitude"), -180, 180) is not None
                and number(status.get("planetRadius"), 1, 1e10) is not None)
    for kind, raw in (("center", location_nav), ("deposit", deposit_nav)):
        nav = mapping(raw)
        target = mapping(nav.get("target"))
        target_name = label(target.get("systemName"))
        target_body = label(target.get("body"))
        target_address = str(target.get("systemAddress") or "")
        if (nav.get("targetType") != kind or type(target.get("signal")) is not int
                or target["signal"] != signal or not target_name or not target_body
                or target_name.casefold() != name.casefold()):
            continue
        if central:
            match = re.fullmatch(r"(\d+)\s*([a-z]*)", body[len(name):].strip(), re.I)
            short = "".join(match.groups()).casefold() if match else None
            if target_address not in ("", address) or target_body.casefold() not in (body.casefold(), short):
                continue
        elif target_address != address or target_body.casefold() != body.casefold():
            continue
        if number(target.get("latitude"), -90, 90) is None or number(target.get("longitude"), -180, 180) is None:
            continue
        result = {}
        mining[kind] = result
        if kind == "deposit" and label(target.get("commodity")):
            result["commodity"] = label(target["commodity"])
        if not position:
            continue
        values = {}
        distance = number(nav.get("distance"), 0, 1e10)
        bearing = number(nav.get("bearing"), 0, 360)
        relative = number(nav.get("relative"), -180, 180)
        if distance is not None:
            values["distance"] = distance
        if bearing is not None and bearing < 360:
            values["bearing"] = bearing
            if number(status.get("heading"), 0, 360) is not None and relative is not None:
                values["relative"] = relative
        if values:
            result["nav"] = values
    return frame
