"""Standalone HUD route progress from an authenticated active route.

No remote activation, route completion writes, or implicit clipboard action.
A new route needs a unique observed waypoint; subsequent progress is sequential.
"""
from datetime import datetime,timezone
import math
import re

from inventory import stamp
from navigation_observation import label

ROUTE_ID=re.compile(r"[0-9a-fA-F-]{24,64}\Z")
TYPES=("neutron_replot_waypoints","galaxy_exact_jumps")

def number(value):
    return value if type(value) in (int,float) and 0<=value<=1e9 and math.isfinite(value) else None

def active_route(value):
    if not isinstance(value,dict) or value.get("autoCopy") is not True:
        return None
    ident=value.get("id")
    kind=value.get("routeType","neutron_replot_waypoints")
    activated=stamp(value.get("activatedAt"))
    ship,source,destination=(label(value.get(k)) for k in ("ship","source","destination"))
    rows=value.get("waypoints")
    if (not isinstance(ident,str) or not ROUTE_ID.fullmatch(ident) or kind not in TYPES
            or activated is None or not ship or not source or not destination
            or not isinstance(rows,list) or not 2<=len(rows)<=512):
        return None
    waypoints=[]
    for raw in rows:
        if not isinstance(raw,dict) or not label(raw.get("system")):
            return None
        row={"system":label(raw["system"])}
        for key in ("neutron","scoopable","fuelStop"):
            if type(raw.get(key)) is bool:
                row[key]=raw[key]
        for key in ("distance","distanceToArrival","distanceRemaining","fuelInTank","fuelUsed","estimatedJumpsFromPrevious"):
            n=number(raw.get(key))
            if n is not None and (key!="estimatedJumpsFromPrevious" or type(n) is int):
                row[key]=n
        waypoints.append(row)
    if waypoints[0]["system"].casefold()!=source.casefold() or waypoints[-1]["system"].casefold()!=destination.casefold():
        return None
    return {"id":ident,"ship":ship,"source":source,"destination":destination,
            "routeType":kind,"activatedAt":value["activatedAt"],"autoCopy":True,
            "waypoints":waypoints,"estimatedTotalJumps":number(value.get("estimatedTotalJumps"))}

class NavigationRuntime:
    def __init__(self):
        self.scope=None
        self.index=None
        self.arrived=None
        self.last=None

    def clear(self):
        self.scope=self.index=self.arrived=self.last=None

    def publish(self,state,snapshot):
        feed=state.get("siteFeed") or {}
        route=active_route(feed.get("navigationRoute"))
        if not state.get("siteFeedStatus",{}).get("ok") or route is None:
            # Retain progress during temporary network errors, but never show
            # active navigation from an unavailable feed.
            if state.get("siteFeedStatus",{}).get("ok"):
                self.clear()
            self.last=None
            return None
        ship=state.get("ship") or {}
        current=(state.get("system") or {}).get("name")
        nav=(snapshot.get("navigationObservation") or {}).get("system") or {}
        arrived=stamp(nav.get("observedAt"))
        if (not current or ship.get("shipId") is None or not ship.get("name")
                or ship["name"].casefold()!=route["ship"].casefold()
                or arrived is None or nav.get("source") not in ("Location","FSDJump","CarrierJump")):
            self.last=None
            return {"active":False,"reason":"ship_or_location_unavailable"}
        names=[w["system"] for w in route["waypoints"]]
        scope=(state["commander"].casefold(),ship["shipId"],route["id"],route["activatedAt"],tuple(names))
        matches=[i for i,name in enumerate(names) if name.casefold()==current.casefold()]
        if scope!=self.scope:
            self.scope=scope
            self.index=matches[0] if len(matches)==1 else None
            self.arrived=arrived
        elif self.index is not None and self.index+1<len(names) and arrived>self.arrived and nav.get("source")=="FSDJump" and names[self.index+1].casefold()==current.casefold():
            self.index+=1
            self.arrived=arrived
        if self.index is None:
            self.last=None
            return {"active":False,"reason":"off_route_without_checkpoint","routeId":route["id"]}
        index=self.index
        # A neutron replot waypoint may require ordinary intermediate jumps.
        # Exact-jump routes cannot recommend the next leg from another system.
        on_waypoint=names[index].casefold()==current.casefold()
        exact=route["routeType"]=="galaxy_exact_jumps"
        next_system=names[index+1] if index+1<len(names) else ""
        completed=not next_system and on_waypoint
        fuel_pending=False
        if exact and route["waypoints"][index].get("fuelStop") is True:
            status=state.get("status") or {}
            fuel=number(status.get("fuelMain"))
            cap=number(ship.get("fuelCapacity"))
            sample=stamp(status.get("timestamp"))
            fuel_pending=(fuel is None or cap is None or fuel<cap-.05 or sample is None or sample<=self.arrived)
        remaining=route["waypoints"][index+1:]
        jumps=[w.get("estimatedJumpsFromPrevious") for w in remaining]
        active=bool(next_system) and (on_waypoint or not exact)
        result={"active":active,"completed":completed,"routeId":route["id"],"destination":route["destination"],
            "waypointIndex":index,"waypointCount":len(names),"completedTargets":index,
            "remainingTargets":len(remaining),"navigationTargetCount":len(names)-1,
            "routeType":route["routeType"],"estimatedTotalJumps":route.get("estimatedTotalJumps"),
            "estimatedRemainingJumps":sum(jumps) if jumps and all(type(n) is int for n in jumps) else None,
            "currentSystem":current,"previousWaypoint":names[index],"nextSystem":next_system if active else "",
            "autoCopyEnabled":False,"refuelPending":fuel_pending,
            "scheduledFuelStops":sum(w.get("fuelStop") is True for w in route["waypoints"]) if exact else None,
            "nextFuelStop":next((w["system"] for w in remaining if w.get("fuelStop") is True),"") if exact else "",
            "localProgressOnly":True}
        if exact and not on_waypoint:
            result["reason"]="off_route_replot_required"
        self.last=result
        return result
