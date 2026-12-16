"""Experimental allowlisted overlay frame projection; no I/O or authority.

The caller must supply an atomically captured Scout snapshot, connection
state and age (seconds since the last successful local HUD poll).
This module is not connected to the production HUD yet.
"""
import math

SCHEMA = 1
MAX_AGE_SECONDS = 5
MAX_COUNT = 1000000
ROUTE_TYPES = frozenset(("galaxy_exact_jumps", "neutron_replot_waypoints"))

def mapping(value):
    return value if isinstance(value, dict) else {}

def label(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if 0 < len(value) <= 180 and all(ord(c)>=32 and ord(c)!=127 for c in value) else None

def count(value):
    return value if type(value) is int and 0 <= value <= MAX_COUNT else None

def fresh(connected, age):
    return connected is True and type(age) in (int,float) and 0 <= age <= MAX_AGE_SECONDS and math.isfinite(age)

def navigation_frame(snapshot, *, connected, age):
    state = mapping(snapshot)
    available = fresh(connected, age)
    system = label(mapping(state.get("system")).get("name")) if available else None
    frame = {"schema": SCHEMA, "connected": available, "currentSystem": system}
    # Saved manifests are read-only and explicitly unverified, even offline.
    saved = mapping(state.get("savedNavigation"))
    saved_destination = label(saved.get("destination"))
    saved_next = label(saved.get("nextSystem"))
    if saved_destination and saved_next:
        frame["savedNavigation"] = {"destination": saved_destination, "nextSystem": saved_next}
    if not available:
        return frame
    nav = mapping(state.get("navigation"))
    destination = label(nav.get("destination"))
    next_system = label(nav.get("nextSystem"))
    kind = nav.get("routeType")
    # Never reconstruct a route from stale or contradictory observations.
    # Only display progress for the existing active/completed local route.
    active = nav.get("active") is True and nav.get("completed") is False
    arrived = nav.get("completed") is True and nav.get("active") is False
    current = label(nav.get("currentSystem"))
    if (not system or not current or current.casefold()!=system.casefold()
            or not destination or not isinstance(kind,str) or kind not in ROUTE_TYPES
            or not (active or arrived) or (active and not next_system)
            or (arrived and destination.casefold()!=system.casefold())):
        return frame
    projected = {"active": active, "completed": arrived, "destination": destination,
                 "routeType": kind, "refuelPending": active and nav.get("refuelPending") is True}
    if active:
        projected["nextSystem"] = next_system
        jumps = count(nav.get("estimatedRemainingJumps"))
        if jumps is not None:
            projected["estimatedRemainingJumps"] = jumps
    total,done,left = (count(nav.get(k)) for k in ("navigationTargetCount","completedTargets","remainingTargets"))
    if (total is not None and total > 0 and done is not None and left is not None
            and left == total-done and ((active and left>0) or (arrived and left==0))):
        projected.update(navigationTargetCount=total, completedTargets=done, remainingTargets=left)
    frame["navigation"] = projected
    return frame
