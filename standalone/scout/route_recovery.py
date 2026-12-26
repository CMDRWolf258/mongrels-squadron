"""Conservative local recovery of the game's plotted route, never activation."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import json
import math
import os
from pathlib import Path
from time import monotonic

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



# Local Command Deck briefing only. The existing historical bridge summary
# intentionally retains its stricter origin-bound behavior.
BRIEFING_LIMIT=8
SCOOP_CLASSES=frozenset("OBAFGKM")
BRIEFING_STATES={"not_observed","awaiting_route","route_unverified","cleared","diverged",
                 "tracked","arrived","recovering","unavailable"}


def _matches(location,row):
    if not isinstance(location,dict):return False
    pos=coordinates(location.get("coordinates"))
    return (address(location.get("address"))==row["address"] and
            label(location.get("name")).casefold()==row["name"].casefold() and
            pos is not None and math.dist(pos,row["coordinates"])<=MAX_COORDINATE_SKEW_LY)


def _briefing_empty(status="not_observed"):
    return {"status":status,"plan":None}


class FlightBriefing:
    """Track only consecutive observed jumps on a uniquely matched game plot.

    A pending route may obtain its sidecar after a jump in the same poll.
    Verify that bounded arrival sequence *before* displaying progress.
    Never infer a replot or execute a route; no persisted navigation authority.
    """
    def __init__(self):
        self.reset()

    def reset(self,status="not_observed"):
        self.status=status
        self.reference=None
        self.route=None
        self.index=0
        self.arrivals=[]
        self.target=None
        self.location=None
        self.next_retry=0.0

    def attach(self,reference):
        self.reference=deepcopy(reference)
        self.location=deepcopy(reference["origin"])
        self.status="awaiting_route"

    def advance(self,kind,location,stamp):
        if not self.route:return
        rows=self.route["waypoints"]
        previous=instant(self.location.get("observedAt")) if self.location else None
        if previous is None or stamp<previous:
            self.reset("diverged");return
        if kind=="Location":
            if not _matches(location,rows[self.index]):
                self.reset("diverged");return
        elif kind=="FSDJump":
            if self.index+1>=len(rows) or not _matches(location,rows[self.index+1]):
                self.reset("diverged");return
            self.index+=1
        else:
            self.reset("diverged");return
        self.location=deepcopy(location)
        self.status="arrived" if self.index==len(rows)-1 else "tracked"

    def observe(self,event,commander,system):
        kind=event.get("event")
        if not commander or kind in ("LoadGame","Shutdown","Died"):
            self.reset();return
        if kind=="NavRouteClear":
            self.reset("cleared");return
        if kind=="NavRoute":
            self.reset("route_unverified");return
        if self.reference is None:return
        stamp=instant(event.get("timestamp"))
        if kind in ARRIVALS:
            self.target=None
            if (stamp is None or stamp<instant(self.reference["observedAt"]) or
                    not isinstance(system,dict) or not label(system.get("name")) or
                    address(system.get("address")) is None or coordinates(system.get("coordinates")) is None
                    or instant(system.get("observedAt"))!=stamp or kind=="CarrierJump"):
                self.reset("diverged");return
            if self.route:
                self.advance(kind,system,stamp)
            elif len(self.arrivals)<MAX_WAYPOINTS:
                self.arrivals.append((kind,deepcopy(system),stamp))
            else:self.reset("diverged")
        elif kind=="FSDTarget":
            self.target=None
            if stamp is not None and stamp>=instant(self.reference["observedAt"]):
                self.target={"name":label(event.get("Name")),"address":address(event.get("SystemAddress")),
                    "remaining":event.get("RemainingJumpsInRoute"),"stamp":stamp}

    def resolve(self,directory,reference,matched):
        if self.reference is None or self.route is not None:return
        # Share the result when the legacy recovery just read this reference.
        if self.reference==reference:
            if matched is None:return
            route=matched
        else:
            # Once the original location has changed, retry the still-pending
            # sidecar at a bounded cadence rather than reading on every poll.
            now=monotonic()
            if now<self.next_retry:return
            self.next_retry=now+2.0
            _,route=read_route(directory,self.reference)
            if route is None:return
        self.route=deepcopy(route)
        self.status="tracked"
        arrivals=self.arrivals
        self.arrivals=[]
        for kind,system,stamp in arrivals:
            self.advance(kind,system,stamp)
            if self.route is None:break

    def view(self,*,recovering=False):
        if recovering:return _briefing_empty("recovering")
        if self.route is None:return _briefing_empty(self.status)
        rows=self.route["waypoints"]
        legs=[math.dist(a["coordinates"],b["coordinates"]) for a,b in zip(rows,rows[1:])]
        left=len(legs)-self.index
        upcoming=[]
        for i in range(self.index+1,min(len(rows),self.index+1+BRIEFING_LIMIT)):
            w=rows[i]
            upcoming.append({"name":w["name"],"starClass":w["starClass"],"legLy":round(legs[i-1],3),
                             "jump":i,"scoopClass":w["starClass"] in SCOOP_CLASSES})
        candidate=next(({"name":w["name"],"starClass":w["starClass"],"jumpsAhead":i-self.index}
                        for i,w in enumerate(rows) if i>self.index and w["starClass"] in SCOOP_CLASSES),None)
        target="unobserved"
        if self.target and left:
            expected=rows[self.index+1]
            if self.target["stamp"]>=instant(self.location["observedAt"]):
                if self.target["address"] is not None and self.target["name"]:
                    target="matched" if (self.target["address"]==expected["address"] and
                        self.target["name"].casefold()==expected["name"].casefold()) else "different"
                    count=self.target["remaining"]
                    if target=="matched" and type(count) is int and 0<=count<=100000 and count!=left:
                        target="count_differs"
        return {"status":self.status,"plan":{"observedAt":self.route["observedAt"],
            "locationAt":self.location["observedAt"],"current":rows[self.index]["name"],"currentAddress":rows[self.index]["address"],
            "destination":rows[-1]["name"],"completed":self.index,"total":len(legs),
            "remaining":left,"totalLy":round(sum(legs),3),"remainingLy":round(sum(legs[self.index:]),3),
            "targetStatus":target,"upcoming":upcoming,"nextScoopClass":candidate}}


def briefing_projection(value,system,observed_at):
    """Bounded read-only frame; no IDs, coordinates, raw events or route actions."""
    if not isinstance(value,dict) or not isinstance(value.get("status"),str) or value["status"] not in BRIEFING_STATES:return _briefing_empty("unavailable")
    status=value["status"]
    if status not in ("tracked","arrived"):return _briefing_empty(status)
    p=value.get("plan")
    if not isinstance(p,dict) or not isinstance(system,dict):return _briefing_empty("unavailable")
    plotted,location_at,now=(instant(v) for v in (p.get("observedAt"),p.get("locationAt"),observed_at))
    current,destination=label(p.get("current")),label(p.get("destination"))
    done,total,left=(p.get(k) for k in ("completed","total","remaining"))
    def distance(x):return type(x) in (int,float) and math.isfinite(x) and 0<=x<=2e9
    dl,rl=p.get("totalLy"),p.get("remainingLy")
    upcoming=p.get("upcoming")
    target=p.get("targetStatus")
    if (None in (plotted,location_at,now) or plotted>now or location_at>now
            or location_at!=instant(system.get("observedAt")) or not current
            or current.casefold()!=label(system.get("name")).casefold() or address(p.get("currentAddress")) is None or address(p.get("currentAddress"))!=address(system.get("address")) or not destination
            or any(type(v) is not int for v in (done,total,left)) or not 1<=total<MAX_WAYPOINTS
            or not 0<=done<=total or left!=total-done or (status=="arrived")!=(left==0)
            or not distance(dl) or not distance(rl) or rl>dl or (left==0 and rl!=0)
            or target not in ("unobserved","matched","different","count_differs")
            or not isinstance(upcoming,list) or len(upcoming)!=min(left,BRIEFING_LIMIT)):
        return _briefing_empty("unavailable")
    rows=[]
    for i,row in enumerate(upcoming,done+1):
        if not isinstance(row,dict) or type(row.get("jump")) is not int or row["jump"]!=i or not label(row.get("name")) or not distance(row.get("legLy")):
            return _briefing_empty("unavailable")
        cls=label(row.get("starClass"))
        rows.append({"jump":i,"name":label(row["name"])[:140],"starClass":cls[:40],"legLy":row["legLy"],"scoopClass":cls in SCOOP_CLASSES})
    if left<=BRIEFING_LIMIT and rows and rows[-1]["name"].casefold()!=destination[:140].casefold():return _briefing_empty("unavailable")
    if left==0 and current.casefold()!=destination.casefold():return _briefing_empty("unavailable")
    # If the upcoming list covers the entire route, verify the claimed distance
    # within the per-leg display rounding error.
    if sum(r["legLy"] for r in rows)>rl+.001*len(rows) or left<=BRIEFING_LIMIT and abs(sum(r["legLy"] for r in rows)-rl)>.001*(len(rows)+1):
        return _briefing_empty("unavailable")
    next_class=p.get("nextScoopClass")
    known=next((r for r in rows if r["scoopClass"]),None)
    if next_class is not None:
        if not isinstance(next_class,dict) or not label(next_class.get("name")) or not isinstance(next_class.get("starClass"),str) or next_class["starClass"] not in SCOOP_CLASSES:
            return _briefing_empty("unavailable")
        ahead=next_class.get("jumpsAhead")
        if type(ahead) is not int or not 1<=ahead<=left:return _briefing_empty("unavailable")
        if ahead<=len(rows) and (known is None or known["jump"]!=done+ahead or known["name"]!=label(next_class["name"])[:140] or known["starClass"]!=next_class["starClass"]):
            return _briefing_empty("unavailable")
        if known is not None and known["jump"]!=done+ahead:return _briefing_empty("unavailable")
        next_class={"name":label(next_class["name"])[:140],"starClass":next_class["starClass"],"jumpsAhead":ahead}
    elif known is not None:return _briefing_empty("unavailable")
    return {"status":status,"plan":{"observedAt":p["observedAt"],"locationAt":p["locationAt"],
        "current":current[:140],"destination":destination[:140],"completed":done,"total":total,"remaining":left,
        "totalLy":dl,"remainingLy":rl,"targetStatus":target,"upcoming":rows,"nextScoopClass":next_class}}


# Local map only. No raw journal or navigation authority crosses the Deck pipe.
TRAVEL_LIMIT=120
TACTICAL_TRAIL_LIMIT=16
TACTICAL_NEARBY_LIMIT=24
TACTICAL_ROUTE_LIMIT=24
TACTICAL_NEARBY_LY=100.0


def tactical_projection(value, system, briefing, observed_at):
    """A bounded spatial projection, independent of the historical HTTP route summary."""
    empty={"status":"unavailable","current":None,"trail":[],"nearby":[],"route":[],"routeOmitted":0,"historyStatus":"unavailable","overview":None}
    if not isinstance(value,dict) or not isinstance(system,dict):
        return empty
    observed=instant(observed_at)
    location_at=instant(system.get("observedAt"))
    pos=coordinates(system.get("coordinates"))
    name=label(system.get("name"))
    mid=address(system.get("address"))
    if None in (observed,location_at,pos,mid) or location_at>observed or not name:
        return empty
    def reading(row,stamp_required=True):
        if not isinstance(row,dict):return None
        name=label(row.get("name"))
        mid=address(row.get("address"))
        pos=coordinates(row.get("coordinates"))
        stamp=instant(row.get("observedAt")) if stamp_required else None
        if not name or mid is None or pos is None or stamp_required and (stamp is None or stamp>location_at):
            return None
        cls=label(row.get("starClass"))[:12]
        return {"name":name[:140],"coordinates":pos,"starClass":cls,"address":mid,
                "observedAt":row.get("observedAt") if stamp_required else None,
                "arrival":row.get("arrival") if row.get("arrival") in ARRIVALS else "Location"}
    def public(row):
        return {k:row[k] for k in ("name","coordinates","starClass","arrival")}
    current={"name":name[:140],"coordinates":pos,"starClass":"","arrival":system.get("source","Location")}
    result={**empty,"status":"local","current":current}
    unique={}
    visits=value.get("visits")
    if isinstance(visits,list) and 0<len(visits)<=TRAVEL_LIMIT:
        records=[reading(row) for row in visits]
        if (all(row is not None for row in records) and
            all(instant(a["observedAt"])<=instant(b["observedAt"]) for a,b in zip(records,records[1:])) and
            records[-1]["address"]==mid and records[-1]["name"].casefold()==name[:140].casefold() and
            instant(records[-1]["observedAt"])==location_at and math.dist(records[-1]["coordinates"],pos)<=MAX_COORDINATE_SKEW_LY):
            current.update(public(records[-1]))
            result["trail"]=[public(r) for r in records[-TACTICAL_TRAIL_LIMIT:]]
            # One marker per system, nearest known locations only. The ordered
            # route of actual arrivals is retained separately for the trail.
            for r in records[:-1]:
                if r["address"]!=mid:unique[r["address"]]=r
            # Saved observations are only catalogue markers. They never
            # enter the ordered, current-session flight trail.
            history=value.get("history")
            if isinstance(history,dict) and history.get("status") in ("ready","storage_warning"):
                result["historyStatus"]=history["status"]
                saved=history.get("nearby")
                if history["status"]=="ready" and isinstance(saved,list) and len(saved)<=TACTICAL_NEARBY_LIMIT:
                    for item in saved:
                        r=reading(item)
                        if r is not None and r["address"]!=mid and r["address"] not in unique:
                            r["historical"]=True
                            unique[r["address"]]=r
            nearby=sorted((r for r in unique.values() if math.dist(pos,r["coordinates"])<=TACTICAL_NEARBY_LY),
                          key=lambda r:math.dist(pos,r["coordinates"]))
            result["nearby"]=[{**public(r),"historical":r.get("historical") is True,
                "lastVisited":r["observedAt"]} for r in nearby[:TACTICAL_NEARBY_LIMIT]]
    plan=briefing.get("plan") if isinstance(briefing,dict) else None
    # A conflicting FSD target is not a confidently active plotted route.
    if not isinstance(plan,dict) or plan.get("targetStatus") in ("different","count_differs"):
        return result
    raw=value.get("route")
    if (not isinstance(raw,list) or len(raw)!=1+min(plan["remaining"],TACTICAL_ROUTE_LIMIT)):
        return result
    rows=[reading(r,False) for r in raw]
    if (any(r is None for r in rows) or len({r["address"] for r in rows})!=len(rows) or
        rows[0]["address"]!=mid or rows[0]["name"].casefold()!=name[:140].casefold() or
        math.dist(rows[0]["coordinates"],pos)>MAX_COORDINATE_SKEW_LY):
        return result
    legs=[math.dist(a["coordinates"],b["coordinates"]) for a,b in zip(rows,rows[1:])]
    if any(d<=0 or not math.isfinite(d) for d in legs):return result
    for row,leg,upcoming in zip(rows[1:],legs,plan["upcoming"]):
        if (row["name"]!=upcoming["name"] or row["starClass"]!=upcoming["starClass"][:12] or abs(leg-upcoming["legLy"])>.001):
            return result
    omitted=plan["remaining"]-len(legs)
    if sum(legs)>plan["remainingLy"]+.001 or not omitted and (
        abs(sum(legs)-plan["remainingLy"])>.001 or rows[-1]["name"]!=plan["destination"]):
        return result
    if rows[0]["starClass"]:current["starClass"]=rows[0]["starClass"]
    result.update(status="route" if legs else "arrived",route=[{**public(row),"jump":plan["completed"]+i,
                  "legLy":round(legs[i-1],3) if i else None} for i,row in enumerate(rows)],
                  routeOmitted=omitted)
    # The overview uses the complete, original plot, not the truncated
    # tactical window or the unrelated historical visit catalogue. Validate
    # the whole route against the independent qualified briefing and window.
    full=value.get("fullRoute")
    if not isinstance(full,list) or len(full)!=plan["total"]+1 or len(full)>MAX_WAYPOINTS:
        return result
    full_rows=[reading(r,False) for r in full]
    done=plan["completed"]
    if (any(r is None for r in full_rows) or len({r["address"] for r in full_rows})!=len(full_rows)
            or full_rows[done:done+len(rows)]!=rows or full_rows[-1]["name"]!=plan["destination"]):
        return result
    full_legs=[math.dist(a["coordinates"],b["coordinates"]) for a,b in zip(full_rows,full_rows[1:])]
    if (any(d<=0 or not math.isfinite(d) for d in full_legs)
            or abs(sum(full_legs)-plan["totalLy"])>.001
            or abs(sum(full_legs[done:])-plan["remainingLy"])>.001):
        return result
    # Coordinates alone keep all legs cheap to transmit; only the principal
    # marker metadata is needed in this view. No system IDs cross the Deck pipe.
    result["overview"]={"points":[r["coordinates"] for r in full_rows],
                        "origin":public(full_rows[0]),"destination":public(full_rows[-1])}
    return result


class RouteRecovery:
    def __init__(self):
        self.briefing=FlightBriefing()
        self.reset()

    def reset(self):
        self.briefing.reset()
        self.clear_travel()
        self._reset_sample()

    def clear_travel(self):
        self.visits=[]

    def record_travel(self,event,commander,system):
        kind=event.get("event")
        if not commander or kind in ("LoadGame","Shutdown","Died"):
            self.clear_travel()
            return
        if kind not in ARRIVALS:return
        system=system if isinstance(system,dict) else {}
        when=instant(event.get("timestamp"))
        pos=coordinates(system.get("coordinates"))
        name=label(system.get("name"))
        mid=address(system.get("address"))
        if (when is None or when!=instant(system.get("observedAt")) or not name or mid is None or pos is None):
            self.clear_travel()
            return
        previous=self.visits[-1] if self.visits else None
        if previous and when<instant(previous["observedAt"]):
            self.clear_travel()
            previous=None
        row={"name":name,"address":mid,"coordinates":pos,"starClass":label(event.get("StarClass")),
             "observedAt":system["observedAt"],"arrival":kind}
        if previous and _matches(system,previous):
            # A repeat Location is not another flight leg or jump animation.
            row["arrival"]=previous["arrival"]
            row["starClass"]=row["starClass"] or previous["starClass"]
            self.visits[-1]=row
        else:
            self.visits.append(row)
            self.visits=self.visits[-TRAVEL_LIMIT:]

    def map_view(self):
        route=self.briefing.route
        rows=route["waypoints"][self.briefing.index:self.briefing.index+TACTICAL_ROUTE_LIMIT+1] if route else []
        return {"visits":deepcopy(self.visits),"route":deepcopy(rows),
                "fullRoute":deepcopy(route["waypoints"]) if route else []} if self.visits or rows else None

    def _reset_sample(self):
        self.reference = None
        self.route = None
        self.status = "not_observed"

    def observe(self, event, commander, system):
        kind = event.get("event")
        self.record_travel(event,commander,system)
        self.briefing.observe(event,commander,system)
        if kind in (*ARRIVALS, "LoadGame", "Shutdown", "Died", "NavRouteClear", "NavRoute"):
            self._reset_sample()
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
        self.briefing.attach(self.reference)

    def resolve(self, directory):
        # Retry a pending association only after complete journal recovery.
        # A matched historical sample remains immutable until a new journal event.
        if self.reference is not None and self.route is None:
            self.status, self.route = read_route(directory, self.reference)
        self.briefing.resolve(directory,self.reference,self.route)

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
