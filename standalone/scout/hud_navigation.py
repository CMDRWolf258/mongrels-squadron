"""Standalone HUD route progress from an authenticated active route.

No remote activation, route completion writes, or implicit clipboard action.
A new route needs a unique observed waypoint; subsequent progress is sequential.
"""
from datetime import datetime,timezone
import math
import re

from inventory import stamp
from navigation_observation import label
from route_store import RouteStore,route_key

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

def route_observation_fresh(state,now=None):
    """Journal observation age, independent of repeated transport publication."""
    if not isinstance(state,dict) or (state.get("siteFeedStatus") or {}).get("ok") is not True:
        return False
    observed=stamp(state.get("updatedAt"))
    now=now or datetime.now(timezone.utc)
    return observed is not None and -5<=(now-observed).total_seconds()<=300


def route_navigation_verified(state,now=None):
    if not route_observation_fresh(state,now):
        return False
    route=active_route((state.get("siteFeed") or {}).get("navigationRoute"))
    nav=state.get("navigation") or {}
    if not route or nav.get("routeId")!=route["id"]:
        return False
    if nav.get("completed") is True:
        return nav.get("active") is not True
    index=nav.get("waypointIndex")
    return bool(nav.get("active") is True and type(index) is int
                and 0<=index<len(route["waypoints"])-1
                and nav.get("nextSystem")==route["waypoints"][index+1]["system"])


def unverified_navigation(state):
    route=active_route((state.get("siteFeed") or {}).get("navigationRoute"))
    return {"active":False,"completed":False,"autoCopyEnabled":False,
            "reason":"route_observation_unverified","routeId":route["id"]} if route else None


class NavigationRuntime:
    def __init__(self,root=None):
        self.store=RouteStore(root) if root is not None else None
        self.scope=None
        self.key=None
        self.index=None
        self.arrived=None
        self.last=None
        self.saved=None
        self.completion_candidate=None

    def clear(self):
        self.scope=self.index=self.arrived=self.last=self.key=self.saved=self.completion_candidate=None

    def completion_request(self,state,now=None):
        now=now or datetime.now(timezone.utc)
        route=active_route((state.get("siteFeed") or {}).get("navigationRoute"))
        nav=state.get("navigation") or {}
        if (not self.store or not route or not nav.get("completed") or not self.completion_candidate
                or not route_navigation_verified(state,now)):
            return None
        key,arrival=self.completion_candidate
        if key!=self.key or not 0<=(now-arrival).total_seconds()<=120:
            return None
        if self.store.completion(key) is not None:
            return None
        return key,{"action":"complete","routeId":route["id"],"ship":route["ship"],
            "system":route["destination"],"activatedAt":route["activatedAt"]}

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
        if not route_observation_fresh(state):
            self.last=None
            self.completion_candidate=None
            return unverified_navigation(state)
        ship=state.get("ship") or {}
        current=(state.get("system") or {}).get("name")
        nav=(snapshot.get("navigationObservation") or {}).get("system") or {}
        arrived=stamp(nav.get("observedAt"))
        now=datetime.now(timezone.utc)
        if (not current or ship.get("shipId") is None or not ship.get("name")
                or ship["name"].casefold()!=route["ship"].casefold()
                or arrived is None or arrived>now or stamp(route["activatedAt"])>now
                or nav.get("source") not in ("Location","FSDJump","CarrierJump")):
            self.last=None
            self.completion_candidate=None
            return {"active":False,"reason":"ship_or_location_unavailable"}
        names=[w["system"] for w in route["waypoints"]]
        scope=(state["commander"].casefold(),ship["shipId"],route["id"],route["activatedAt"],tuple(names))
        matches=[i for i,name in enumerate(names) if name.casefold()==current.casefold()]
        key=route_key(scope,route)
        recovered=False
        if scope!=self.scope or key!=self.key:
            self.scope,self.key=scope,key
            self.index=matches[0] if len(matches)==1 else None
            self.arrived=arrived
            self.saved=None
            self.completion_candidate=None
            record=self.store.load(key) if self.store else None
            if record is not None:
                idx,prior,system,observed=record
                prior,observed=stamp(prior),stamp(observed)
                # Recover an intermediate neutron leg only at the same last
                # observed system, never across an unobserved change of location.
                if (type(idx) is int and 0<=idx<len(names) and prior and observed
                        and prior<=observed<=arrived and isinstance(system,str)
                        and system.casefold()==current.casefold()
                        and (not matches or idx in matches)
                        and (route["routeType"]!="galaxy_exact_jumps" or idx in matches)):
                    self.index,self.arrived=idx,prior
                    recovered=True
        elif self.index is not None and self.index+1<len(names) and arrived>self.arrived and nav.get("source")=="FSDJump" and names[self.index+1].casefold()==current.casefold():
            self.index+=1
            self.arrived=arrived
            if self.index==len(names)-1:
                # A historical location or a replayed final jump is not proof
                # of a fresh completion. Require the reader's live append event.
                events=(snapshot.get("hudObservation") or {}).get("events",[])
                if arrived>=stamp(route["activatedAt"]) and any(
                    isinstance(e,dict) and e.get("journalEvent")=="FSDJump"
                    and stamp(e.get("timestamp"))==arrived
                    and e.get("commander")==state["commander"]
                    and e.get("system")==current
                    and e.get("systemAddress")==nav.get("address")
                    and nav.get("address") is not None for e in events):
                    self.completion_candidate=(key,arrived)
        elif self.index is not None and matches and self.index not in matches:
            # Suppress guidance at skipped/backwards waypoints without
            # destroying the last verified sequential checkpoint.
            self.completion_candidate=None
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
        if not completed:
            self.completion_candidate=None
        checkpoint=(key,index,self.arrived.isoformat(),current,arrived.isoformat())
        if self.store and (on_waypoint or (not exact and not matches)) and checkpoint!=self.saved:
            if self.store.save(*checkpoint):
                self.saved=checkpoint
        completion_status=self.store.completion(key) if self.store and completed else None
        fuel_pending=False
        if exact and route["waypoints"][index].get("fuelStop") is True:
            status=state.get("status") or {}
            fuel=number(status.get("fuelMain"))
            cap=number(ship.get("fuelCapacity"))
            sample=stamp(status.get("timestamp"))
            fuel_pending=(fuel is None or cap is None or cap<=0 or not cap-.05<=fuel<=cap+.05
                          or sample is None or not self.arrived<sample<=now)
        remaining=route["waypoints"][index+1:]
        jumps=[w.get("estimatedJumpsFromPrevious") for w in remaining]
        active=bool(next_system) and (on_waypoint or (not exact and not matches))
        result={"active":active,"completed":completed,"routeId":route["id"],"destination":route["destination"],
            "waypointIndex":index,"waypointCount":len(names),"completedTargets":index,
            "remainingTargets":len(remaining),"navigationTargetCount":len(names)-1,
            "routeType":route["routeType"],"estimatedTotalJumps":route.get("estimatedTotalJumps"),
            "estimatedRemainingJumps":sum(jumps) if jumps and all(type(n) is int for n in jumps) else None,
            "currentSystem":current,"previousWaypoint":names[index],"nextSystem":next_system if active else "",
            "autoCopyEnabled":False,"refuelPending":fuel_pending,
            "scheduledFuelStops":sum(w.get("fuelStop") is True for w in route["waypoints"]) if exact else None,
            "nextFuelStop":next((w["system"] for w in remaining if w.get("fuelStop") is True),"") if exact else "",
            "localProgressOnly":True,"checkpointRecovered":recovered,
            "completionStatus":completion_status or ("awaiting_confirmation" if completed else None)}
        if not on_waypoint and (exact or matches):
            result["reason"]="off_route_replot_required"
        self.last=result
        return result
