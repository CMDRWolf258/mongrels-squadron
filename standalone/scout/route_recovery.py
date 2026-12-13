"""Conservative local recovery of the game's plotted route, never activation."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import json
import math
import os
from pathlib import Path

from navigation_observation import ARRIVALS, address, coordinates, label, timestamp

MAX_ROUTE_BYTES = 512 * 1024
MAX_WAYPOINTS = 512
MAX_COORDINATE_SKEW_LY = 0.05


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if timestamp(value) else None


def waypoint(row):
    if not isinstance(row, dict):
        return None
    name, system_id, pos = label(row.get("StarSystem")), address(row.get("SystemAddress")), coordinates(row.get("StarPos"))
    if not name or system_id is None or pos is None:
        return None
    return {"name":name,"address":system_id,"coordinates":pos,"starClass":label(row.get("StarClass"))}


def read_route(directory: Path, reference):
    try:
        with (directory / "NavRoute.json").open("rb") as stream:
            before = os.fstat(stream.fileno())
            raw = stream.read(MAX_ROUTE_BYTES + 1)
            after = os.fstat(stream.fileno())
        if len(raw) > MAX_ROUTE_BYTES:
            return "oversized", None
        if len(raw) != after.st_size or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            return "changing", None
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("event") != "NavRoute":
            return "invalid", None
        if instant(data.get("timestamp")) != instant(reference["observedAt"]):
            return "timestamp_mismatch", None
        rows = data.get("Route")
        if not isinstance(rows, list) or not 2 <= len(rows) <= MAX_WAYPOINTS:
            return "invalid_waypoint_count", None
        route = [waypoint(row) for row in rows]
        if any(row is None for row in route):
            return "invalid_waypoint", None
        origin = reference["origin"]
        first = route[0]
        if (first["address"] != origin["address"] or first["name"].casefold() != origin["name"].casefold()
                or math.dist(first["coordinates"], origin["coordinates"]) > MAX_COORDINATE_SKEW_LY):
            return "origin_mismatch", None
        if len({row["address"] for row in route}) != len(route):
            return "repeated_waypoint", None
        distances = [math.dist(a["coordinates"], b["coordinates"]) for a,b in zip(route,route[1:])]
        if any(d <= 0 for d in distances):
            return "invalid_waypoint", None
        return "matched_historical", {"source":"matchedNavRouteSidecar","observedAt":reference["observedAt"],
             "historicalOnly":True,"waypoints":route,"jumpCount":len(route)-1,
             "distanceLy":round(sum(distances),3)}
    except FileNotFoundError:
        return "missing", None
    except OSError:
        return "unavailable", None
    except (ValueError, UnicodeError, RecursionError, OverflowError):
        return "invalid", None


class RouteRecovery:
    def __init__(self):
        self.reset()

    def reset(self):
        self.reference = None
        self.route = None
        self.status = "not_observed"

    def observe(self, event, commander, system):
        kind = event.get("event")
        if kind in (*ARRIVALS, "LoadGame", "Shutdown", "Died", "NavRouteClear", "NavRoute"):
            self.reset()
        if kind != "NavRoute" or not commander:
            return
        stamp = timestamp(event.get("timestamp"))
        origin = system if isinstance(system, dict) else {}
        origin_time = instant(origin.get("observedAt"))
        if (not stamp or origin_time is None or origin_time > instant(stamp)
                or not label(origin.get("name")) or address(origin.get("address")) is None
                or coordinates(origin.get("coordinates")) is None):
            self.status = "origin_unverified"
            return
        self.reference = {"observedAt":stamp,"origin":deepcopy(origin)}
        self.status = "awaiting_sidecar"

    def resolve(self, directory):
        # Retry a pending association only after complete journal recovery.
        # A matched historical sample remains immutable until a new journal event.
        if self.reference is not None and self.route is None:
            self.status, self.route = read_route(directory, self.reference)

    def snapshot(self, *, recovering=False):
        if recovering:
            return {"historicalOnly":True,"status":"recovering","route":None}
        return {"historicalOnly":True,"status":self.status,"route":deepcopy(self.route)}


STATUSES = {"not_observed","recovering","origin_unverified","awaiting_sidecar","missing",
            "changing","oversized","unavailable","invalid","timestamp_mismatch",
            "invalid_waypoint_count","invalid_waypoint","origin_mismatch","repeated_waypoint",
            "matched_historical"}


def route_summary(value):
    """Small allowlisted summary for the existing 16 KiB development bridge."""
    value = value if isinstance(value, dict) else {}
    status = value.get("status")
    status = status if isinstance(status, str) and status in STATUSES else "not_observed"
    result = {"historicalOnly":True,"status":status,"route":None}
    if status != "matched_historical":
        return result
    route = value.get("route")
    if not isinstance(route, dict) or route.get("source") != "matchedNavRouteSidecar" or not timestamp(route.get("observedAt")):
        return {**result,"status":"invalid"}
    rows = route.get("waypoints")
    if not isinstance(rows, list) or not 2 <= len(rows) <= MAX_WAYPOINTS:
        return {**result,"status":"invalid"}
    normalized = [waypoint({"StarSystem":row.get("name"),"SystemAddress":row.get("address"),
                           "StarPos":row.get("coordinates"),"StarClass":row.get("starClass")})
                  if isinstance(row,dict) else None for row in rows]
    if any(row is None for row in normalized) or len({row["address"] for row in normalized}) != len(normalized):
        return {**result,"status":"invalid"}
    distances = [math.dist(a["coordinates"],b["coordinates"]) for a,b in zip(normalized,normalized[1:])]
    if any(d <= 0 for d in distances):
        return {**result,"status":"invalid"}
    result["route"] = {"source":"matchedNavRouteSidecar","observedAt":route["observedAt"],
                      "origin":normalized[0]["name"],"originAddress":normalized[0]["address"],
                      "destination":normalized[-1]["name"],"destinationAddress":normalized[-1]["address"],
                      "jumpCount":len(normalized)-1,"distanceLy":round(sum(distances),3)}
    return result


def validate_summary(value, signal, location, observed_at):
    """Reject unassociated summaries instead of presenting stale route facts."""
    if not isinstance(value, dict) or value.get("historicalOnly") is not True:
        return {"historicalOnly":True,"status":"not_observed","route":None}
    status = value.get("status")
    if not isinstance(status,str) or status not in STATUSES:
        status = "invalid"
    result = {"historicalOnly":True,"status":status,"route":None}
    if status != "matched_historical":
        return result
    route = value.get("route")
    signal = signal if isinstance(signal,dict) else {}
    location = location if isinstance(location,dict) else {}
    if not isinstance(route,dict):
        return {**result,"status":"invalid"}
    stamp = instant(route.get("observedAt"))
    origin_id, dest_id = address(route.get("originAddress")), address(route.get("destinationAddress"))
    count, distance = route.get("jumpCount"), route.get("distanceLy")
    if (route.get("source") != "matchedNavRouteSidecar" or stamp is None or observed_at is None
            or stamp > observed_at or signal.get("event") != "NavRoute" or stamp != instant(signal.get("observedAt"))
            or origin_id is None or origin_id != address(location.get("address"))
            or not label(route.get("origin")) or label(route.get("origin")).casefold() != label(location.get("name")).casefold()
            or dest_id is None or not label(route.get("destination"))
            or type(count) is not int or not 1 <= count < MAX_WAYPOINTS
            or type(distance) not in (int,float) or not 0 < distance <= 2e9 or not math.isfinite(distance)):
        return {**result,"status":"invalid"}
    result["route"] = {"source":"matchedNavRouteSidecar","observedAt":route["observedAt"],
                      "origin":label(route["origin"]),"originAddress":origin_id,
                      "destination":label(route["destination"]),"destinationAddress":dest_id,
                      "jumpCount":count,"distanceLy":distance}
    return result
