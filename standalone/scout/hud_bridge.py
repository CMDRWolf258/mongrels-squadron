"""Explicit local-only bridge for the existing HUD's core state contract.

This is not the full EDMC plugin replacement. Unsupported routes fail closed.
The old bridge port is exclusively owned; no forwarding to EDMC or website.
"""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
import json
import os
import tempfile
import re
import secrets
import socket
import sys
import threading
import time
from urllib.parse import urlsplit,parse_qs
from collections import deque
from concurrent.futures import Future,TimeoutError,ThreadPoolExecutor
from route_controls import RouteControls,normalize_request,fail,carrier_preview
from ship_link import payload as current_ship_payload
from hud_observation import dashboard_projection,ship_display,MAX_EVENTS,DASHBOARD_AGE
from journal_reader import status_snapshot
from fuel_estimate import main_ship
from system_intelligence import project_system
from combat_observation import project_target
from mission_observation import merged_requirements,cargo_priority_view

from dev_bridge import LocalServer,project
from inventory import stamp
from mothership_continuity import MothershipContinuity
from ax_equipment import view as ax_equipment_view
from inventory_comparison import quantity,commodity_key
from navigation_observation import label
from hud_navigation import NavigationRuntime,route_observation_fresh,route_navigation_verified,unverified_navigation
from hud_exploration import exploration_state
from mining_archive import read_archive,write_archive,personal_sync,PERSONAL_SYNC_LIMIT,PATHS as MINING_PATHS,WRITE_PATHS as MINING_WRITE_PATHS
from hud_alerts import acknowledge,normalize as normalize_alert_ack,known_ids
from community_lookup import CommunityLookup,ACTIONS as COMMUNITY_ACTIONS
from bookmark_controller import BookmarkController
from squad_bookmark_controller import SquadBookmarkController
from race_courses import qualified_fix,authoring_fix
from race_guidance import project as race_guidance_projection,TARGET_LEASE,FINISH_LEASE

PORT=43857
MAX_AGE=5
DISPLAY_CATCHUP_LEASE=5.0  # Presentation notice only; state/events remain unavailable.
MAX_BODY=3*1024*1024
SURFACE_FIELDS=("latitude","longitude","heading","altitude","planetRadius")
SURFACE_GRACE=.65  # Existing compatibility flight-status lease; do not widen.
SURFACE_DISPLAY_GRACE=2.0
SURFACE_CLOCK_LEAD=2.0  # Presentation only; never authorizes a save.
SURFACE_READ_GAPS=("changing","invalid","unavailable","missing")
SURFACE_UNSAFE_FLAGS=(1<<0)|(1<<4)|(1<<30)
SURFACE_SRV_FLAG=1<<26
ALTITUDE_FROM_RADIUS=1<<29
RACE_CACHE_AGE=.25


def race_mode(source):
    """Race-only vehicle authority; never widen mining or navigation modes."""
    flags=source.get("Flags");flags2=source.get("Flags2")
    if type(flags) is not int or type(flags2) is not int or flags&SURFACE_UNSAFE_FLAGS or flags2&7:
        return None,False
    vehicle=("fighter" if flags&(1<<25) and not flags&((1<<24)|(1<<26))
             else surface_vehicle(source))
    if vehicle is not None and (flags2&(1<<12) or vehicle in ("ship","fighter") and flags&(1<<1)):
        return vehicle,False
    return vehicle,vehicle is not None


RACE_VEHICLE_NAMES={"ship":"Ship","fighter":"Fighter","srv":"SRV"}


def race_transition_matches(source,transition):
    if transition is None:return True
    boundary,expected,_=transition
    when=stamp(source.get("timestamp"))
    mode,_=race_mode(source)
    return (when is not None and stamp(boundary) is not None and when>=stamp(boundary)
            and (mode in ("ship","srv") if expected=="not_fighter" else mode==expected))


def race_sample(base,mining,source,scope_token,observed,now):
    if mining is None:return None
    mode,eligible=race_mode(source)
    if mode is None:return None
    # Reuse the strict direct surface capture checks. The existing public
    # projection stays unchanged, including all held display behavior.
    fix=qualified_fix({**base,"surfaceMining":mining,"surfaceRead":{"state":"live"}},0,base["commander"],now)
    if fix is None:return None
    when=stamp(source["timestamp"])
    fix.update(commander=base["commander"],vehicle=RACE_VEHICLE_NAMES[mode],eligible=eligible,
               scopeToken=scope_token,sampleTime=observed,sourceTime=when.timestamp())
    if "heading" in mining:fix["heading"]=mining["heading"]
    if "altitude" in mining:
        fix.update(altitude=mining["altitude"],
                   altitudeDatum="radius" if source["Flags"]&ALTITUDE_FROM_RADIUS else "terrain")
    return fix


def race_authoring_sample(base,source,scope,generation,now,*,fence=0):
    """Explicit course capture from a stable, post-fence Status.json report.

    A stale timestamp alone does not make coordinates unusable as authored
    waypoints. This function cannot authorize practice or a HUD gate crossing.
    """
    if not isinstance(source,dict) or race_mode(source)[0] is None or source.get("Flags2",0)&(1<<12):
        return None
    if scope[5] is None:
        body=source.get("bodyName")
        if not isinstance(body,str) or not body.casefold().startswith((base["system"]["name"]+" ").casefold()):
            return None
        scope=(*scope[:5],body.casefold(),*scope[6:])
    mining=surface_display(source,scope,now)
    if mining is None:return None
    fix=authoring_fix({**base,"surfaceMining":mining,"surfaceRead":{"state":"live"}},0,base["commander"],now)
    if fix is None:return None
    when=stamp(source["timestamp"])
    fix.update(commander=base["commander"],sourceTime=when.timestamp(),
               reportedAgeSeconds=(now-when).total_seconds(),scopeToken=(generation,fence,scope),
               vehicle=RACE_VEHICLE_NAMES[race_mode(source)[0]],eligible=race_mode(source)[1])
    if "altitude" in mining:
        fix.update(altitude=mining["altitude"],
                   altitudeDatum="radius" if source["Flags"]&ALTITUDE_FROM_RADIUS else "terrain")
    return fix


def surface_vehicle(source):
    """Qualified surface vehicle family; a mode change cannot retain a fix."""
    flags=source.get("Flags",0);flags2=source.get("Flags2",0)
    if flags&SURFACE_UNSAFE_FLAGS or flags2&((1<<0)|(1<<1)|(1<<2)):
        return None
    if flags&SURFACE_SRV_FLAG and not flags&((1<<24)|(1<<25)):
        return "srv"
    if main_ship(flags,flags2):
        return "ship"
    return None


def surface_time(source,boundary,now,*,display=False):
    when=stamp(source.get("timestamp"))
    if when is None or when<boundary:
        return False
    lead=SURFACE_CLOCK_LEAD if display and surface_vehicle(source) else 0
    return (when-now).total_seconds()<=lead


def surface_scope(snapshot,state,directory,previous=None):
    """Establish an exact journal/session fence, independent of file rewrites."""
    if directory is None or not state:
        return None
    system=state["system"]
    dashboard=(snapshot or {}).get("dashboard") or {}
    body=dashboard.get("bodyName")
    hud=(snapshot or {}).get("hudObservation") or {}
    loaded=stamp(hud.get("loadAt"))
    invalidated=stamp(hud.get("dashboardInvalidatedAt"))
    surface_boundary=stamp(hud.get("surfaceInvalidatedAt")) or loaded
    if not loaded or not invalidated or not system.get("address") or not system.get("name"):
        return None
    boundary=max(loaded,invalidated,surface_boundary)
    prefix=(Path(directory),state["sessionId"],state["commander"],hud.get("epoch"),system["address"])
    suffix=(state["ship"].get("shipId"),boundary)
    previous_body=(previous[5] if previous and previous[:5]==prefix and previous[6:]==suffix
                   and isinstance(previous[5],str) and previous[5].startswith((system["name"]+" ").casefold()) else None)
    if dashboard.get("status") in SURFACE_READ_GAPS:
        # Keep the known body, or allow the fast local Status read to acquire
        # the first full body in this freshly qualified journal context.
        return (*prefix,previous_body,*suffix)
    if dashboard.get("status")!="observed" or dashboard.get("Flags",0)&SURFACE_UNSAFE_FLAGS:
        return None
    # Preserve the existing display scope for ship/SRV reports, including
    # legacy or partial Status frames without Flags2. Fighter eligibility is
    # additive; race authority still requires the strict private race_mode.
    has_surface_vehicle=surface_vehicle(dashboard) or race_mode(dashboard)[0]=="fighter"
    if not surface_time(dashboard,boundary,datetime.now(timezone.utc),display=True):
        # A slower poll can precede the journal's embark/dock fence. Keep
        # only the unresolved *new* scope for a direct post-fence fix.
        # No prior fix crosses the boundary, and a fresh fast read is required.
        return (*prefix,None,*suffix) if has_surface_vehicle else None
    if isinstance(body,str) and body.casefold().startswith((system["name"]+" ").casefold()):
        return (*prefix,body.casefold(),*suffix)
    if not body and has_surface_vehicle:
        # A live SRV or main-ship frame can temporarily omit body/position fields.
        # No new body is inferred; the fast reader must prove the full name.
        return (*prefix,previous_body,*suffix)
    return None


def surface_display(source,scope,now,*,allow_clock_lead=False):
    """A full scoped fix. A small SRV clock lead is display-only."""
    if (source.get("status")!="observed" or not surface_time(source,scope[-1],now,display=allow_clock_lead)
            or not scope[5] or str(source.get("bodyName","")).casefold()!=scope[5]
            or source.get("Flags",0)&SURFACE_UNSAFE_FLAGS
            or not source.get("Flags",0)&(1<<21)
            or "latitude" not in source or "longitude" not in source):
        return None
    return {"bodyName":source["bodyName"],"systemAddress":scope[4],"hasLatLong":True,
            "surfaceObservedAt":source["timestamp"],**{key:source[key] for key in SURFACE_FIELDS if key in source}}


def surface_gap(source,scope,now,previous):
    """Only short read failures or incomplete samples in the same vehicle hold a display."""
    if source.get("status") in SURFACE_READ_GAPS:
        return True
    if (source.get("status")!="observed" or not surface_vehicle(source)
            or surface_vehicle(source)!=surface_vehicle(previous)
            or not surface_time(source,scope[-1],now,display=True)):
        return False
    body=source.get("bodyName")
    return not body or (isinstance(body,str) and body.casefold()==scope[5])


def surface_status(base,source,scope,now):
    """Replace only display coordinates. Never refresh journal/ship authority."""
    result={k:v for k,v in base.items() if k not in SURFACE_FIELDS}
    result["hasLatLong"]=False
    result["flags"]=base["flags"]&~(1<<21)
    when=stamp(source.get("timestamp"))
    baseline=stamp(base.get("timestamp"))
    if (source.get("status")!="observed" or when is None or baseline is None
            or when<max(baseline,scope[-1]) or not 0<=(now-when).total_seconds()<=DASHBOARD_AGE
            or str(source.get("bodyName","")).casefold()!=scope[5]):
        result.pop("bodyName",None)
        return result
    result["surfaceObservedAt"]=source["timestamp"]
    if (source["Flags"]&(1<<21) and "latitude" in source and "longitude" in source):
        result.update({key:source[key] for key in SURFACE_FIELDS if key in source})
        result["hasLatLong"]=True
        result["flags"]|=1<<21
    return result


def _route_copy_context(state):
    nav = state.get("navigation") or {}
    route = (state.get("siteFeed") or {}).get("navigationRoute") or {}
    ship = state.get("ship") or {}
    context = {"sessionId":state.get("sessionId"),"routeId":route.get("id"),
               "activatedAt":route.get("activatedAt"),"waypointIndex":nav.get("waypointIndex"),
               "nextSystem":nav.get("nextSystem"),"commander":state.get("commander"),
               "shipId":str(ship.get("shipId") or ""),"ship":ship.get("name")}
    if (not all(isinstance(context[k],str) and 0<len(context[k])<=180
                for k in ("sessionId","routeId","activatedAt","nextSystem","commander","ship"))
            or type(context["waypointIndex"]) is not int
            or not 0<=context["waypointIndex"]<512):
        return None
    return context

def ship_type(value):
    value=label(value)
    if value.casefold()=="mediumsmuggler01":
        return "Copperhead"
    if re.sub(r"[^a-z0-9]","",value.casefold())=="anacondamkii":
        return "Anaconda Mk II"
    return value

def mothership_cargo(inventory,ship):
    raw=inventory.get("mothershipCargo")
    if not inventory.get("inSrv") or not isinstance(raw,dict) or not isinstance(raw.get("items"),dict):
        return None
    if ship.get("shipId") is None or stamp(raw.get("timestamp")) is None:
        return None
    items=raw["items"]
    if not all(isinstance(k,str) and quantity(v) is not None for k,v in items.items()):
        return None
    used=sum(items.values())
    capacity=quantity(ship.get("cargoCapacity"))
    if capacity is not None and used>capacity:
        return None
    partial=raw.get("partial") is True
    return {"vessel":"Ship","used":used,"capacity":None if partial else capacity,
            "free":None if partial or capacity is None else capacity-used,
            "limpets":None if partial else items.get("drones",0),
            "items":[{"key":k,"name":k,"count":v} for k,v in sorted(items.items()) if k!="drones"],
            "updatedAt":raw["timestamp"],"partial":partial,"transferTracked":True}


def mothership_display(snapshot,ship,cargo):
    inventory=snapshot.get("inventory") or {}
    if not inventory.get("inSrv") or ship.get("shipId") is None:
        return None
    inv=inventory.get("ship") or {}
    observed=stamp(inv.get("timestamp"))
    if observed is None or observed>datetime.now(timezone.utc):
        return None
    retained=inventory.get("mothershipDashboard")
    # The saved main-ship Status was captured before leaving the cockpit.
    # Never use SRV dashboard fuel, shield or pips for the mothership.
    display={}
    if isinstance(retained,dict):
        copy={**snapshot,"dashboard":retained,
            "hudObservation":{**(snapshot.get("hudObservation") or {}),
              "dashboardInvalidatedAt":inv["timestamp"]}}
        seen=stamp(retained.get("timestamp"))
        if seen is not None and seen>=observed:
            display=ship_display(copy,ship,None,now=seen) or {}
    result={**display,"timestamp":(cargo or {}).get("updatedAt") or display.get("timestamp") or inv["timestamp"],
            "lastObserved":True,"mothership":True}
    if cargo is not None:
        result.update(cargo=cargo["used"],cargoPartial=cargo.get("partial",False))
        result.pop("currentMass",None)
        result.pop("currentJumpRange",None)
    return result


def foot_equipment_view(snapshot,status):
    from inventory import stamp
    from datetime import datetime,timezone
    selection=snapshot.get("activeFootLoadout")
    hud=snapshot.get("hudObservation") or {}
    if not isinstance(selection,dict) or not isinstance(status,dict) or status.get("onFoot") is not True:
        return None
    at=stamp(selection.get("observedAt"));loaded=stamp(hud.get("loadAt"))
    if (snapshot.get("hudCompatibilityReady") is not True or snapshot.get("unread") is not False
            or at is None or loaded is None or not loaded<=at<=datetime.now(timezone.utc)):
        return None
    # Only the bounded presentation contract reaches the compatibility API;
    # never forward raw item or loadout identifiers, even if added upstream.
    def clean_text(value):
        return value.strip() if isinstance(value,str) and 0<len(value.strip())<=180 and all(ord(c)>=32 and ord(c)!=127 for c in value) else None
    def clean_item(row,slot):
        if not isinstance(row,dict) or row.get("slot")!=slot:return None
        name=clean_text(row.get("name"));grade=row.get("grade");mods=row.get("mods")
        if not name or type(grade) is not int or not 1<=grade<=5:return None
        if mods is not None:
            if not isinstance(mods,list) or len(mods)>grade-1 or not all(clean_text(m) for m in mods):return None
            mods=[clean_text(m) for m in mods]
            if len(set(mods))!=len(mods):return None
        return {"slot":slot,"name":name,"grade":grade,"mods":mods}
    suit=clean_item(selection.get("suit"),"Suit");name=clean_text(selection.get("name"))
    weapons=selection.get("weapons")
    if not suit or not name or not isinstance(weapons,list) or len(weapons)>3:return None
    clean=[];slots=set()
    for row in weapons:
        if not isinstance(row,dict):return None
        slot=row.get("slot")
        if slot not in ("Primary 1","Primary 2","Secondary") or slot in slots:return None
        item=clean_item(row,slot)
        if item is None:return None
        slots.add(slot);clean.append(item)
    return {"name":name,"observedAt":selection["observedAt"],"suit":suit,"weapons":clean}

def foot_backpack_view(snapshot,status):
    """Bounded current carried stock; never export locker quantities or mission IDs."""
    from material_inventory import count,symbol,label
    from odyssey_inventory import MAX_ROWS,FIELDS
    from inventory import stamp
    from datetime import datetime,timezone
    if not isinstance(status,dict) or status.get("onFoot") is not True:
        return None
    source=snapshot.get("odysseyInventory")
    if not isinstance(source,dict):return None
    meta=source.get("backpack")
    if not isinstance(meta,dict) or meta.get("status")!="ready":return None
    at=stamp(meta.get("updatedAt"))
    load=stamp((snapshot.get("hudObservation") or {}).get("loadAt"))
    if (snapshot.get("hudCompatibilityReady") is not True or snapshot.get("unread") is not False
            or at is None or load is None or not load<=at<=datetime.now(timezone.utc)):
        return None
    categories=tuple(FIELDS.values())
    totals={c:{"category":c,"count":0,"missionCount":0} for c in categories}
    rows=source.get("rows")
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:return None
    seen=set();items=[]
    for row in rows:
        if not isinstance(row,dict):return None
        kind=row.get("category");key=symbol(row.get("key"))
        if kind not in categories or not key or (kind,key) in seen:return None
        seen.add((kind,key))
        free,mission=count(row.get("backpack")),count(row.get("backpackMission"))
        if free is None or mission is None:return None
        qty=free+mission
        if not qty:continue
        name=label(row.get("name"))
        if not name or count(qty) is None:return None
        totals[kind]["count"]+=qty;totals[kind]["missionCount"]+=mission
        items.append({"category":kind,"name":name,"count":qty,"missionCount":mission})
    if sum(row["count"] for row in totals.values())>10**9:return None
    # Mission cargo first, then stable category and alphabetical display order.
    items.sort(key=lambda row:(not row["missionCount"],categories.index(row["category"]),row["name"].casefold(),row["name"]))
    return {"observedAt":meta["updatedAt"],"totals":list(totals.values()),
            "items":items[:12],"itemsOmitted":max(0,len(items)-12)}

def project_state(snapshot,session):
    if (not isinstance(snapshot,dict) or snapshot.get("status")!="observed"
            or snapshot.get("unread") is not False or snapshot.get("hudCompatibilityReady") is not True):
        return None
    dev=project(snapshot)
    nav=dev["navigationObservation"]
    system=nav["system"]
    if not dev["commander"] or dev["shutdownObserved"] or not system:
        return None
    observed=stamp(dev["observedAt"])
    if observed is None or observed>datetime.now(timezone.utc):
        return None
    ship=dict(dev["ship"])
    ship["type"]=ship_type(ship["type"])
    ship["timestamp"]=ship.pop("observedAt")
    ship.pop("source",None)
    # Dashboard identity is not independently verified. Do not advertise
    # conditional fuel estimates as current flight or route authority.
    inventory=snapshot.get("inventory") or {}
    equipment_source=inventory.get("ship") or {}
    equipment=equipment_source.get("surfaceMiningEquipment")
    if equipment_source.get("shipId")==ship.get("shipId") and equipment in ("large_hangar","other_hangar","no_hangar","rhino_observed"):
        ship["surfaceMiningEquipment"]=equipment
    raw=inventory.get("cargo")
    cargo=None
    if isinstance(raw,dict) and not inventory.get("cargoAwaitingSidecar"):
        totals=dev["cargoTotals"]
        used=dev["cargoCount"]
        capacity=ship["cargoCapacity"]
        if totals is not None and used is not None:
            # Preserve explicit stolen counts. Unknown breakdowns remain absent.
            items=[]
            stolen=[]
            limpets=0
            valid=True
            for row in raw.get("items",[]):
                name=label(row.get("name"))
                count=quantity(row.get("count"))
                theft=quantity(row.get("stolen",0))
                if not name or count is None or theft is None or theft>count:
                    valid=False
                    break
                key=commodity_key(name)
                if theft:
                    stolen.append({"name":name,"key":key,"count":theft})
                clean=count-theft
                if key=="drones":
                    limpets+=clean
                elif clean:
                    items.append({"name":name,"key":key,"count":clean})
            if valid:
                cargo={"vessel":"Ship","used":used,"capacity":capacity,
                    "free":capacity-used if capacity is not None and capacity>=used else None,
                    "items":items,"stolenItems":stolen,"limpets":limpets,
                    "updatedAt":dev["cargoObservedAt"]}
    station=snapshot.get("hudObservedStation")
    if not isinstance(station,dict):
        station=None
    else:
        station={k:station[k] for k in ("name","type","faction","market") if k in station}
        if not label(station.get("name")):
            station=None
    hud=snapshot.get("hudObservation") or {}
    if isinstance(hud.get("station"),dict):
        station=dict(hud["station"])
    elif station:
        station["marketId"]=station.pop("market",None)
    cargo_display=mothership_cargo(inventory,ship)
    status=dashboard_projection(snapshot,ship,cargo)
    if status is not None:
        ship["shieldsUp"]=status.get("shieldsUp")
        status["systemAddress"]=system["address"]
    footprint=foot_backpack_view(snapshot,status)
    # Foot mission rows already contain only display fields. Do not publish
    # even exact tagged quantities without qualified current on-foot inventory.
    foot_missions=snapshot.get("footMissions")
    if isinstance(foot_missions,dict):
        foot_missions={k:foot_missions[k] for k in ("state","observedAt","currentSystem","fullBoard","activeCount","otherCount","rowsOmitted","backpackObservedAt","rows","latestOutcome") if k in foot_missions}
        qualified=footprint is not None and footprint.get("observedAt")==foot_missions.get("backpackObservedAt")
        if not qualified:foot_missions.pop("backpackObservedAt",None)
        if isinstance(foot_missions.get("rows"),list):
            allowed=("name","faction","destinationSystem","destinationStation","destinationSettlement","target","targetType","targetCount","expiry","delivery")
            if qualified:allowed+=("taggedCarried",)
            foot_missions["rows"]=[{k:r[k] for k in allowed if k in r} for r in foot_missions["rows"] if isinstance(r,dict)]
            for r in foot_missions["rows"]:
                if isinstance(r.get("delivery"),dict):
                    r["delivery"]={k:r["delivery"][k] for k in ("required","delivered") if k in r["delivery"]}
        if isinstance(foot_missions.get("latestOutcome"),dict):
            foot_missions["latestOutcome"]={k:foot_missions["latestOutcome"][k] for k in ("name","outcome","observedAt") if k in foot_missions["latestOutcome"]}
    return {"source":"standalone-scout-hud-compatibility","sessionId":session,
            "bridgeVersion":1,"pluginVersion":"","commander":dev["commander"],
            "updatedAt":dev["observedAt"],"system":{"name":system["name"],"address":system["address"],
            "starPos":system["coordinates"]},"ship":ship,"cargo":cargo,"station":station,
            "status":status,"shipDisplay":mothership_display(snapshot,ship,cargo_display) or ship_display(snapshot,ship,cargo),"cargoDisplay":cargo_display,"siteFeed":None,"navigation":None,"exploration":exploration_state(snapshot,system),
            "missionIntelligence":snapshot.get("missionIntelligence"),
            "miningSession":snapshot.get("miningSession") or {"status":"waiting"},
            "target":project_target(hud.get("target"),system),
            "axEquipment":ax_equipment_view(snapshot,ship,status),
            "footEquipment":foot_equipment_view(snapshot,status),
            "footBackpack":footprint,"footMissions":foot_missions,
            "journalSystem":project_system(hud.get("journalSystem"),system),
            "journalFacilities":[row for row in hud.get("journalFacilities",[])[:24]
                if row.get("address")==system.get("address") and row.get("system")==system.get("name")],
            "ownerCarrier":hud.get("ownerCarrier"),"docking":hud.get("docking"),
            "supercruise":hud.get("supercruise"),
            "siteFeedStatus":{"ok":False,"error":"not_implemented"},
            "reportingEnabled":False,"compatibilityPartial":True,
            "supportedCapabilities":["system","ship","cargo","station","events","dashboard","miningSession","combatTarget","axEquipment","footEquipment","footBackpack","footMissions","journalSystem","hudStateReceipt","materialInventory","odysseyInventory","engineeringTrip"],
            "unsupportedCapabilities":["siteFeed","navigationControl","missionSync","raven","mining","explorationControl"]}

class ExclusiveServer(ThreadingMixIn,LocalServer):
    daemon_threads=True
    block_on_close=False
    slots=None

    def process_request(self,request,client_address):
        if self.slots is None:
            self.slots=threading.BoundedSemaphore(8)
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request,client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self,request,client_address):
        try:
            super().process_request_thread(request,client_address)
        finally:
            self.slots.release()

    allow_reuse_address=False
    allow_reuse_port=False

    def server_bind(self):
        if sys.platform=="win32":
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

class HudBridge:
    def __init__(self,port=PORT,*,clock=time.monotonic,preferences_root=None,raven_enabled=False):
        self.port=port
        self.clock=clock
        self.session=secrets.token_hex(16)
        self.lock=threading.Lock()
        self.state=None
        self.material_view=None
        self.odyssey_view=None
        self.engineering_trip_view=None
        self.published=None
        self.display_catchup=None
        self.connection_gaps={"qualified":0,"unavailable":0,"recovered":0}
        self.hud_receipt=None
        self.surface_scope=None
        self.surface_lock=threading.Lock()
        self.surface_sample=None
        self.surface_optional={}
        self.surface_generation=0
        self.race_fix=None
        self.race_read_at=None
        self.race_mode=None
        self.race_fence=0
        self.race_transition=None
        self.race_target=None
        self.race_target_at=None
        self.server=None
        self.thread=None
        self.reader_epoch=None
        self.reader_cursor=0
        self.event_base=0
        self.events=deque(maxlen=MAX_EVENTS)
        self.latest_seq=0
        self.preferences_root=preferences_root
        self.bookmarks=BookmarkController(preferences_root)
        self.squad_bookmarks=SquadBookmarkController(preferences_root)
        self.mothership_cache=None
        self.mothership_cache_written=None
        self.ship_hold_continuity=MothershipContinuity(preferences_root,clock)
        self.intelligence=None
        self.community=CommunityLookup()
        self.mining_reader=read_archive
        self.mining_writer=write_archive
        self.personal_mining_sync=personal_sync
        self.alert_writer=acknowledge
        self.mining_authority=None
        self.mining_lock=threading.Lock()
        self.mining_closed=False
        self.navigation=NavigationRuntime(preferences_root)
        self.completion_executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutRouteCompletion") if preferences_root is not None else None
        self.completion_future=None
        self.completion_key=None
        self.route_controls=RouteControls(preferences_root) if preferences_root is not None else None
        self.route_authority=None
        self.route_ship_ready=False
        self.route_pending=None
        self.route_hold=None
        self.route_busy=False
        self.route_copied=None
        self.surveyor_pending=None
        self.surveyor_enabled=False
        self.feed_worker=None
        self.mission_worker=None
        self.cargo_priority=""
        self.cargo_priority_scope=None
        self.cargo_priority_inputs=None
        self.raven=None
        if raven_enabled and preferences_root is not None:
            from raven_runtime import RavenRuntime
            self.raven=RavenRuntime(preferences_root,clock=clock)
        if preferences_root is not None:
            from hud_website_feed import HudFeedWorker,fetch_mission_requirements,MISSION_REFRESH_SECONDS
            self.feed_worker=HudFeedWorker(preferences_root)
            self.mission_worker=HudFeedWorker(preferences_root,fetcher=fetch_mission_requirements,
                refresh_seconds=MISSION_REFRESH_SECONDS,expiry_seconds=600)

    def configure_intelligence(self,directory,enabled,version):
        # GUI-owned lifecycle; swap before closing so HTTP never accesses a
        # newly closed service through the bridge.
        with self.lock:
            old,self.intelligence=self.intelligence,None
        if old is not None:
            old.close()
        if not enabled:
            return True
        if self.preferences_root is None or self.server is None:
            return False
        try:
            from local_intelligence import LocalIntelligence
            service=LocalIntelligence(self.preferences_root,directory,version)
        except (OSError,RuntimeError,ValueError,ImportError):
            return False
        with self.lock:
            self.intelligence=service
        return True

    def publish(self,snapshot,*,route_authority=None,mining_authority=None,surface_directory=None,logistics_flight=None,logistics_pickup=None):
        try:
            state=project_state(snapshot,self.session)
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
            state=None
        # One bounded protected-file fingerprint per publish. Both read caches
        # invalidate together on local credential replacement/removal; keep the
        # fingerprint internal and leave all reporting credentials untouched.
        website_revision=None
        if state is not None and self.feed_worker is not None:
            from website_credentials import CredentialStore
            website_revision=CredentialStore(self.preferences_root).revision()
        if surface_directory is not None:
            if state is not None:
                self.retain_mothership_readings(snapshot,state,surface_directory)
            # Display-only persistence can also see qualified ship-switch/death
            # invalidation while the compatibility state is temporarily absent.
            # Cache failures must never interrupt live telemetry (including
            # mining). Stage its two display fields before publishing.
            try:
                cached=None if state is None else {**state,
                    "shipDisplay":dict(state["shipDisplay"]) if isinstance(state.get("shipDisplay"),dict) else None}
                self.ship_hold_continuity.apply(snapshot,cached,surface_directory)
                if cached is not None:
                    for key in ("shipDisplay","cargoDisplay"):
                        if key in cached:state[key]=cached[key]
            except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError,ArithmeticError):
                pass
        with self.lock:
            hud=(snapshot or {}).get("hudObservation") or {}
            epoch=hud.get("epoch")
            latest=hud.get("latest")
            # Remember only a qualified same-reader, same-commander/system
            # append. Do not prolong the lease on repeated incomplete reads.
            obs=(snapshot or {}).get("observation")
            obs=obs if isinstance(obs,dict) else {}
            nav=(snapshot or {}).get("navigationObservation")
            nav=nav.get("system") if isinstance(nav,dict) else None
            nav=nav if isinstance(nav,dict) else {}
            scope=(epoch,obs.get("commander"),nav.get("name"),nav.get("address"))
            base=self.state
            prev=self.display_catchup
            now=self.clock()
            eligible=(state is None and (snapshot or {}).get("liveAppendCatchup") is True
                and (snapshot or {}).get("status")=="observed" and (snapshot or {}).get("unread") is True
                and (snapshot or {}).get("replayingPriorPart") is not True
                and ((snapshot or {}).get("journalClock") is None
                     or (snapshot or {}).get("journalClock")=="waiting"
                     and (snapshot or {}).get("journalClockPresentationSafe") is True)
                and isinstance(epoch,str) and epoch==self.reader_epoch
                and type(latest) is int and latest>=self.reader_cursor
                and all(v is not None and v!="" for v in scope)
                and not obs.get("shutdown_observed"))
            if eligible and base is not None and self.published is not None:
                system=base.get("system") or {}
                if scope==(epoch,base.get("commander"),system.get("name"),system.get("address")) and 0<=now-self.published<=DISPLAY_CATCHUP_LEASE:
                    self.display_catchup=(scope,self.published,self.session)
                else:self.display_catchup=None
            elif not (eligible and prev and prev[0]==scope and prev[2]==self.session and 0<=now-prev[1]<=DISPLAY_CATCHUP_LEASE):
                self.display_catchup=None
            paused=self.display_catchup is not None
            recovering=bool(state is not None and prev and prev[0]==scope and prev[2]==self.session
                            and type(latest) is int and latest>=self.reader_cursor
                            and 0<=now-prev[1]<=DISPLAY_CATCHUP_LEASE)
            if paused and prev is None:self.connection_gaps["qualified"]+=1
            elif not paused and not recovering and (prev is not None or state is None and base is not None):
                self.connection_gaps["unavailable"]+=1
            elif recovering:self.connection_gaps["recovered"]+=1
            if isinstance(epoch,str) and type(latest) is int and latest>=0:
                if self.reader_epoch!=epoch or latest<self.reader_cursor:
                    # Never replay observations made before enabling this bridge
                    # or from a different reader/commander session.
                    if self.reader_epoch is not None:
                        self.session=secrets.token_hex(16)
                    self.reader_epoch=epoch
                    self.reader_cursor=self.event_base=latest
                    self.events.clear()
                    self.latest_seq=0
                elif state is not None:
                    for event in hud.get("events",[]):
                        seq=event.get("readerSeq")
                        if type(seq) is int and self.reader_cursor<seq<=latest:
                            self.events.append({k:v for k,v in event.items() if k!="readerSeq"} |
                                {"seq":seq-self.event_base,"sessionId":self.session})
                            self.reader_cursor=seq
                    self.latest_seq=latest-self.event_base
                    self.reader_cursor=latest
            if state is not None:
                state["sessionId"]=self.session
                state["supportedCapabilities"].extend(("logisticsFlightV1","logisticsPickupV1"))
                # The explicitly accepted, already scoped local projection is
                # passed separately, never in a reporting or journal payload.
                if isinstance(logistics_flight,dict) and logistics_flight.get("version")==1:
                    state["logisticsFlight"]=logistics_flight
                if isinstance(logistics_pickup,dict) and logistics_pickup.get("version")==1:
                    state["logisticsPickup"]=logistics_pickup
                if self.intelligence is not None:
                    state["supportedCapabilities"].append("localIntelligence")
                state["seq"]=self.latest_seq
                if self.events:
                    last=self.events[-1]
                    state["lastEvent"]={k:last[k] for k in ("type","journalEvent","timestamp","seq")}
            website_scope=(self.session,state["commander"],website_revision) if state is not None else None
            batch=None
            if self.feed_worker is not None:
                from hud_website_feed import WebsiteReadBatch,scope_scout_bgs
                if website_scope is not None:
                    batch=WebsiteReadBatch(self.preferences_root,state["commander"])
                # No new remote request and no current publication during a
                # proven short same-session append. Keep the read-only cache
                # and its original expiry; recovery revalidates credential revision.
                if not paused:
                    if prev is not None and not recovering and website_scope is not None:self.feed_worker.tick(None)
                    self.feed_worker.tick(website_scope,batch=batch,context_system=(state.get("system") or {}).get("name") if state is not None else None)
                if state is not None:
                    state["siteFeed"],state["siteFeedStatus"]=self.feed_worker.view()
                    if state["siteFeed"] is not None:
                        state["siteFeed"]=scope_scout_bgs(state["siteFeed"],state)
                        state["supportedCapabilities"].append("siteFeed")
                        state["unsupportedCapabilities"].remove("siteFeed")
            local=(snapshot or {}).get("cargoMissions") or {}
            remote=[]
            mission_status={"ok":False,"error":"local_only"}
            if self.mission_worker is not None:
                # Remote requirements need a current, complete Frontier board.
                active=local.get("activeIds")
                scope=website_scope if isinstance(active,list) and active else None
                if not paused:
                    if prev is not None and not recovering and scope is not None:self.mission_worker.tick(None)
                    self.mission_worker.tick(scope,batch=batch if scope is not None else None)
                if scope is not None:
                    cached,mission_status=self.mission_worker.view()
                    if cached is not None:
                        remote=cached["missions"]
            scope=(self.session,state["commander"],self.reader_epoch) if state is not None and self.reader_epoch else None
            if (scope!=self.cargo_priority_scope or scope is None or state["cargo"] is None
                    or not isinstance(local.get("activeIds"),list) or self.published is None
                    or not 0<=self.clock()-self.published<=MAX_AGE):
                self.cargo_priority=""
            self.cargo_priority_scope=scope
            self.cargo_priority_inputs=None
            if state is not None:
                from live_reporting import LIVE_RELEASE_ENABLED
                writer_available=bool(LIVE_RELEASE_ENABLED and mining_authority)
                state["missionSyncStatus"]={**mission_status,"writeEnabled":writer_available}
                if writer_available:
                    state["supportedCapabilities"].append("missionSyncWrite")
                    if state["siteFeedStatus"].get("ok"):
                        state["supportedCapabilities"].append("alertAcknowledgement")
                if isinstance(local,dict):
                    state["supportedCapabilities"].append("missionIntelligence")
                    requirements=merged_requirements(local,remote)
                    if state["cargo"] is not None:
                        inventory=(snapshot.get("inventory") or {}).get("cargo") or {}
                        items=inventory.get("items",[])
                        # The existing projection has already validated the manifest.
                        view=cargo_priority_view(requirements,items,self.cargo_priority)
                        self.cargo_priority=view["priorityFaction"]
                        state["cargo"].update(view)
                        if scope is not None and isinstance(local.get("activeIds"),list):
                            self.cargo_priority_inputs=([dict(row) for row in requirements],[dict(row) for row in items])
                            state["supportedCapabilities"].append("cargoPriority")
                if mission_status.get("ok"):
                    state["supportedCapabilities"].append("missionSyncRead")
            if state is not None and self.preferences_root is not None and LIVE_RELEASE_ENABLED:
                state["supportedCapabilities"].extend(["personalMiningSyncV1","personalMiningSyncV2"])
            self.route_authority=(route_authority or {}).get("credential") if state is not None else None
            self.mining_authority=mining_authority if state is not None else None
            if state is not None and self.mining_authority:
                state["supportedCapabilities"].extend(("miningArchiveWrite","miningAutoPublishV1"))
            self.route_ship_ready=False
            if self.route_authority:
                current=current_ship_payload(snapshot,state["commander"])
                confirmed=route_authority.get("telemetry")
                if current and isinstance(confirmed,dict):
                    at=stamp(confirmed.get("observedAt"))
                    self.route_ship_ready=bool(at and 0<=(datetime.now(timezone.utc)-at).total_seconds()<=120
                        and all(current.get(k)==confirmed.get(k) for k in ("system","ship","cargo","jumpModel","fuelCapacity","unladenMass","fuelScoopInstalled"))
                        and abs(current["fuel"]-confirmed["fuel"])<=.05)
            if state is not None:
                state["navigation"]=self.navigation.publish(state,snapshot)
                self._apply_route_hold(state)
                if self.route_controls is not None:
                    state["supportedCapabilities"].append("navigationControlRead")
                if self.route_authority:
                    state["supportedCapabilities"].append("navigationControl")
                    state["unsupportedCapabilities"].remove("navigationControl")
                if state["navigation"] is not None:
                    state["navigation"]["autoCopyEnabled"]=bool(route_navigation_verified(state)
                        and state["navigation"].get("active") is True
                        and not state["navigation"].get("refuelPending")
                        and self.route_authority and self.route_hold is None
                        and self.route_controls is not None and not self.route_busy)
                if state["navigation"] is not None:
                    state["supportedCapabilities"].append("navigationRead")
                if state["exploration"] is not None:
                    state["supportedCapabilities"].append("explorationRead")
                    persistent=state["exploration"].get("persistentLedger") is True
                    if persistent and self.surveyor_enabled:
                        state["supportedCapabilities"].append("explorationControl")
                        state["supportedCapabilities"].append("communityExploration")
                        state["explorationCommunityEnabled"]=bool(snapshot.get("explorationCommunityEnabled"))
                        state["unsupportedCapabilities"].remove("explorationControl")
                    state["explorationStatus"]={"ok":True,"historicalOnly":not persistent,
                        "coverage":"migrated_and_observed_journal" if persistent else "bounded_replay"}
                else:
                    state["explorationStatus"]={"ok":False,"error":"local_surveyor_unavailable"}
            else:
                # A missing reader snapshot can conceal an identity transition.
                # Require a fresh observed waypoint after recovery.
                self.navigation.clear()
            if self.raven is not None:
                scope=(self.session,state["commander"]) if state is not None else None
                # A known same-file live append can be temporarily incomplete.
                # Do not discard an armed writer/cursor in that case. The bridge
                # is unavailable until catch-up, so no new writes or commands run.
                obs=(snapshot or {}).get("observation") or {}
                paused_append=(state is None and (snapshot or {}).get("liveAppendCatchup") is True
                    and epoch==self.reader_epoch and self.raven.scope==(self.session,obs.get("commander"))
                    and not obs.get("shutdown_observed"))
                if not paused_append:
                    raven=self.raven.publish(scope,snapshot,state)
                if state is not None:
                    state["colonization"]=raven
                    state["supportedCapabilities"].append("ravenRead")
            # Receipt remains historical evidence through the bounded gap, but
            # receipt_confirmed_locked() still requires current state. Do not
            # make a healthy client prove a brand-new connection every catch-up.
            if not paused and not recovering and (state is None or self.state is None or
                    (state.get("sessionId"),state.get("commander")) !=
                    (self.state.get("sessionId"),self.state.get("commander"))):
                self.hud_receipt=None
            scope=surface_scope(snapshot,state,surface_directory,self.surface_scope)
            if scope!=self.surface_scope:
                # A gap/change followed by a return to the same tuple must
                # not resurrect an earlier sample or in-flight file read.
                self.surface_generation+=1
                self.surface_sample=None
                self.surface_optional={}
                self.race_fix=None
                self.race_read_at=None
                self.race_mode=None
                self.race_target=None
                self.race_target_at=None
            self.surface_scope=scope
            transition=(snapshot.get("hudObservation") or {}).get("raceVehicleTransition") if state is not None else None
            self._race_transition(transition)
            if self.published is None or not 0<=self.clock()-self.published<=MAX_AGE:
                self.bookmarks.publish(None,None,None,None)
            bookmark_scope=self.bookmarks.publish(snapshot,state,self.reader_epoch,surface_directory)
            if bookmark_scope is not None:
                state["personalBookmarkScope"]=bookmark_scope
                state["supportedCapabilities"].extend(["personalBookmarksV1","squadBookmarksV1"])
            self.state=state
            self.material_view=(snapshot.get("materialInventory") if state is not None else None)
            self.odyssey_view=(snapshot.get("odysseyInventory") if state is not None else None)
            self.engineering_trip_view=(snapshot.get("engineeringTrip") if state is not None else None)
            self.published=self.clock()
            self._tick_completion()

    def retain_mothership_readings(self,snapshot,state,directory):
        """Private display cache for Scout restart while the commander is in an SRV.
        
        Scope includes the current journal session, ship, loadout, system and
        folder. Never restore cargo, mass, route estimates or writer authority.
        """
        if self.preferences_root is None:
            return
        ship=state.get("ship") or {}
        hud=snapshot.get("hudObservation") or {}
        scope=[str(Path(directory).absolute()),state.get("commander"),hud.get("loadAt"),
               ship.get("shipId"),ship.get("timestamp"),(state.get("system") or {}).get("address")]
        if any(v is None or v=="" for v in scope):
            return
        path=Path(self.preferences_root)/"mothership-display.json"
        if self.mothership_cache is None:
            try:
                with path.open("rb") as file:
                    raw=file.read(8193)
                data=json.loads(raw) if len(raw)<=8192 else {}
                self.mothership_cache=data if isinstance(data,dict) else {}
            except (OSError,ValueError,RecursionError):
                self.mothership_cache={}
        display=state.get("shipDisplay")
        if not isinstance(display,dict):
            return
        keys=("fuelMain","fuelReserve","shieldsUp","pips")
        if display.get("mothership") is True:
            prior=self.mothership_cache
            sample=prior.get("display") if prior.get("scope")==scope else None
            when=stamp((sample or {}).get("timestamp")) if isinstance(sample,dict) else None
            loaded=stamp(scope[2])
            loadout=stamp(scope[4])
            if when is not None and loaded is not None and loadout is not None and max(loaded,loadout)<=when<=datetime.now(timezone.utc):
                # Validate individual restored presentation fields; never use
                # the cache's timestamps to renew a flight observation.
                from inventory import amount
                for key,cap_key in (("fuelMain","fuelCapacity"),("fuelReserve","fuelReserveCapacity")):
                    value=amount(sample.get(key));cap=amount(ship.get(cap_key))
                    if key not in display and value is not None and cap is not None and value<=cap+.001:
                        display[key]=value
                if "shieldsUp" not in display and type(sample.get("shieldsUp")) is bool:
                    display["shieldsUp"]=sample["shieldsUp"]
                pips=sample.get("pips")
                if ("pips" not in display and isinstance(pips,list) and len(pips)==3
                        and all(type(v) in (int,float) and 0<=v<=4 and v*2==int(v*2) for v in pips)):
                    display["pips"]=pips
            return
        when=stamp(display.get("timestamp"))
        if when is None or not 0<=(datetime.now(timezone.utc)-when).total_seconds()<=30:
            return
        candidate={"scope":scope,"display":{"timestamp":display["timestamp"],
            **{k:display[k] for k in keys if k in display}}}
        if not any(k in candidate["display"] for k in keys):
            return
        previous=self.mothership_cache
        self.mothership_cache=candidate
        now=self.clock()
        if (previous.get("scope")==scope and self.mothership_cache_written is not None
                and 0<=now-self.mothership_cache_written<15):
            return
        # Atomic, bounded local preference; no append-only records or remote I/O.
        temp=None
        try:
            path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as file:
                temp=Path(file.name)
                json.dump(candidate,file,ensure_ascii=True,allow_nan=False)
            os.replace(temp,path)
            self.mothership_cache_written=now
        except (OSError,ValueError):
            pass
        finally:
            if temp is not None:
                try: temp.unlink(missing_ok=True)
                except OSError: pass

    def catchup_scope_locked(self):
        """Presentation only; caller holds lock. Never returns command authority."""
        gap=self.display_catchup
        if self.state is None and gap and gap[2]==self.session and 0<=self.clock()-gap[1]<=DISPLAY_CATCHUP_LEASE:
            return gap[0]
        return None

    def _state_unavailable_notice_locked(self):
        # Sample the presentation-only catch-up classification with the
        # state/age, not a second read of the mutable publication.
        if self.catchup_scope_locked() is not None:
            return {"ok":False,"error":"standalone_journal_catchup","sessionId":self.session}
        return {"ok":False,"error":"standalone_state_unavailable"}

    def state_unavailable_notice(self):
        with self.lock:
            return self._state_unavailable_notice_locked()

    def _race_transition(self,transition):
        # Called under the authority lock. The occurrence revision also
        # detects an out-and-back switch between two Status.json reads.
        if transition!=self.race_transition:
            self.race_transition=transition
            self.race_fence+=1
            self.race_mode=None
            self.race_fix=self.race_read_at=None
            self.race_target=self.race_target_at=None

    def _race_mode_fence(self,source,scope):
        mode=(race_mode(source),str(source.get("bodyName") or scope[5]).casefold())
        if mode!=self.race_mode:
            self.race_fence+=1
            self.race_mode=mode
            self.race_fix=self.race_read_at=None
            self.race_target=self.race_target_at=None

    def race_context_token(self):
        with self.lock:
            return (self.surface_generation,self.race_fence,self.surface_scope)

    def read_state(self,*,include_notice=False):
        # The HTTP caller needs the unavailable classification from the
        # same publication sample. Native callers retain the two-field API.
        # /state is read by the HUD every 200 ms. Read the tiny Status.json
        # independently of the slower GUI/journal/reporting poll. Disk I/O is
        # outside the authority lock. Only display data can use the short hold.
        with self.surface_lock:
            with self.lock:
                scope=self.surface_scope
                generation=self.surface_generation
                transition=self.race_transition
                base=self.state
                age=self.clock()-self.published if self.published is not None else None
            source=status_snapshot(scope[0]) if scope is not None and base is not None and age is not None and 0<=age<=MAX_AGE else None
            with self.lock:
                base=self.state
                age=self.clock()-self.published if self.published is not None else None
                display=mining=None
                self.race_fix=None
                self.race_read_at=self.clock()
                reason="scope_unavailable"
                retained_fields=[]
                detail="journal_scope_unavailable"
                if (source is not None and scope==self.surface_scope and generation==self.surface_generation
                        and base is not None and age is not None and 0<=age<=MAX_AGE):
                    now=datetime.now(timezone.utc)
                    observed=self.clock()
                    # When a slower poll encountered a partial write before
                    # the first fix, the direct reader can establish the body
                    # using the same exact current system + journal boundary.
                    if scope[5] is None and source.get("status")=="observed":
                        body=source.get("bodyName")
                        name=base["system"]["name"]
                        if isinstance(body,str) and body.casefold().startswith((name+" ").casefold()):
                            candidate=(*scope[:5],body.casefold(),*scope[6:])
                            if surface_display(source,candidate,now,allow_clock_lead=True) is not None:
                                scope=self.surface_scope=candidate
                    prior=self.surface_sample
                    if prior is not None and prior[0]!=scope:
                        prior=self.surface_sample=None
                        self.surface_optional={}
                    direct=surface_display(source,scope,now,allow_clock_lead=True)
                    file_status=source.get("status")
                    if file_status!="observed":
                        detail="status_read_gap"
                    elif source.get("Flags",0)&SURFACE_UNSAFE_FLAGS:
                        detail="surface_mode_changed"
                    elif source.get("bodyName") and str(source["bodyName"]).casefold()!=scope[5]:
                        detail="body_not_current"
                    elif not surface_time(source,scope[-1],now,display=True):
                        detail="surface_timestamp_unqualified"
                    elif direct is None:
                        detail="surface_fields_missing"
                    else:
                        detail="qualified"
                    # Older timestamps cannot rewind a moving compass or
                    # authorize a save after a newer accepted observation.
                    if prior is not None and file_status=="observed" and surface_vehicle(source)!=surface_vehicle(prior[2]):
                        # Never carry optional fields or a lease from the SRV
                        # into the cockpit (or vice versa), even before the
                        # next journal publishes the transition.
                        prior=self.surface_sample=None
                        self.surface_optional={}
                    if direct is not None and prior is not None:
                        when=stamp(source.get("timestamp"))
                        prior_when=stamp(prior[2].get("timestamp"))
                        if prior_when is not None and when<prior_when:
                            direct=None
                            detail="older_surface_sample"
                    legacy_source=source
                    hold=SURFACE_DISPLAY_GRACE if prior is not None and surface_vehicle(prior[2]) else SURFACE_GRACE
                    if direct is not None:
                        self.surface_sample=(scope,observed,source)
                        display=dict(direct)
                        mining=surface_display(source,scope,now)
                        reason="live" if mining is not None else "clock_lead_display_only"
                        if mining is None:detail="small_clock_lead"
                        # Heading/altitude/radius occasionally disappear
                        # independently of a valid lat/long. Keep only
                        # unexpired same-body values, not invented zeros.
                        for key in ("heading","altitude","planetRadius"):
                            if key in direct:
                                self.surface_optional[key]=(observed,direct[key])
                            elif key in self.surface_optional:
                                at,value=self.surface_optional[key]
                                if 0<=observed-at<=SURFACE_DISPLAY_GRACE:
                                    display[key]=value
                                    retained_fields.append(key)
                                else:
                                    self.surface_optional.pop(key,None)
                    elif (prior is not None and surface_gap(source,scope,now,prior[2])
                            and 0<=observed-prior[1]<=hold):
                        display=surface_display(prior[2],scope,now,allow_clock_lead=True)
                        if display is not None:
                            for key,(at,value) in self.surface_optional.items():
                                if key not in display and 0<=observed-at<=SURFACE_DISPLAY_GRACE:
                                    display[key]=value
                            reason="brief_surface_gap"
                        # Keep the existing legacy flight-status lease for
                        # parse/read gaps only. Do not renew it from display.
                        if source.get("status") in SURFACE_READ_GAPS and observed-prior[1]<=SURFACE_GRACE:
                            legacy_source=prior[2]
                    else:
                        # Explicit loss, contradictory body, transition,
                        # unqualified clock or expired hold discards the fix.
                        self.surface_sample=None
                        self.surface_optional={}
                        reason="surface_unavailable"
                    # Fence observed mode/body transitions even if they occur
                    # between native race polls. Never retain altitude or fix.
                    if transition==self.race_transition:
                        if file_status=="observed" and surface_time(source,scope[-1],now):
                            self._race_mode_fence(source,scope)
                        if race_transition_matches(source,transition):
                            self.race_fix=race_sample(base,mining,source,(generation,self.race_fence,scope),observed,now)
                    self.race_read_at=observed
                    # Separate surface capture authority from the display.
                    # This changes neither journal freshness nor flight state.
                    base={**base,"surfaceDisplay":display,"surfaceMining":mining,
                          "surfaceRead":{"state":reason,"reason":detail,"retainedFields":retained_fields,"fileStatus":file_status},
                          "status":surface_status(base["status"],legacy_source,scope,now) if base.get("status") else None}
                elif base is not None:
                    # A scope changed during the read; no old frame survives.
                    base={**base,"surfaceDisplay":None,"surfaceMining":None,
                          "surfaceRead":{"state":reason,"reason":detail,"retainedFields":[]}}
                # The native race owner publishes only its current gate under
                # a short lease. Solve guidance on this direct read; never
                # use retained display position or create a new sensor poller.
                if self.race_target is not None:
                    target=self.race_target
                    lease=FINISH_LEASE if target["phase"]=="finished" else TARGET_LEASE
                    token=(self.surface_generation,self.race_fence,self.surface_scope)
                    if (target["scopeToken"]!=token or self.race_target_at is None
                            or not 0<=self.clock()-self.race_target_at<=lease
                            or base is None or age is None or not 0<=age<=MAX_AGE):
                        self.race_target=self.race_target_at=None
                    else:
                        guidance=race_guidance_projection(target,self.race_fix,token,datetime.now(timezone.utc).timestamp())
                        if guidance is not None:base={**base,"raceGuidance":guidance}
                notice=(self._state_unavailable_notice_locked() if include_notice
                        and (base is None or age is None or not 0<=age<=MAX_AGE) else None)
            if base is not None and not route_observation_fresh(base):
                base={**base,"navigation":unverified_navigation(base)}
            return (base,age,notice) if include_notice else (base,age)

    def race_capture_observation(self):
        """Native explicit authoring read; does not renew any live race lease."""
        with self.surface_lock:
            with self.lock:
                scope=self.surface_scope
                generation=self.surface_generation
                transition=self.race_transition
                if scope is None or self.state is None or self.published is None or not 0<=self.clock()-self.published<=MAX_AGE:
                    return None
            source=status_snapshot(scope[0])
            with self.lock:
                if (scope!=self.surface_scope or generation!=self.surface_generation
                        or transition!=self.race_transition or not race_transition_matches(source,transition)
                        or self.state is None or self.published is None or not 0<=self.clock()-self.published<=MAX_AGE):
                    return None
                prior=self.surface_sample
                if prior is not None and prior[0]==scope:
                    before=stamp(prior[2].get("timestamp"));current=stamp(source.get("timestamp"))
                    if before is not None and current is not None and current<before:return None
                fix=race_authoring_sample(self.state,source,scope,generation,datetime.now(timezone.utc),fence=self.race_fence)
                if fix is None:return None
                # Acquire the same body and control-mode fence as a live read,
                # without creating a live observation or renewing its lease.
                scope=self.surface_scope=fix["scopeToken"][2]
                self._race_mode_fence(source,scope)
                fix["scopeToken"]=(generation,self.race_fence,scope)
                return fix

    def race_observation(self):
        """Private native consumer; reuse the HUD's most recent disk read."""
        with self.lock:
            refresh=self.race_read_at is None or not 0<=self.clock()-self.race_read_at<=RACE_CACHE_AGE
        if refresh:self.read_state()
        with self.lock:
            fix=self.race_fix
            if (fix is None or self.state is None or self.published is None
                    or not 0<=self.clock()-self.published<=MAX_AGE
                    or not 0<=self.clock()-self.race_read_at<=RACE_CACHE_AGE
                    or fix["scopeToken"]!=(self.surface_generation,self.race_fence,self.surface_scope)
                    or not 0<=datetime.now(timezone.utc).timestamp()-fix["sourceTime"]<=MAX_AGE):
                return None
            return dict(fix)

    def publish_race_guidance(self,target):
        """Native UI writer only. No HTTP command or route/target mutation."""
        with self.lock:
            token=(self.surface_generation,self.race_fence,self.surface_scope)
            if target is None or self.state is None or target["scopeToken"]!=token:
                self.race_target=self.race_target_at=None
                return False
            self.race_target={**target,"gate":dict(target["gate"])}
            self.race_target_at=self.clock()
            return True

    def set_cargo_priority(self,body):
        # Called on the local HTTP thread under the same lock as publish.
        if not isinstance(body,dict) or set(body)!={"faction"} or not isinstance(body["faction"],str) or len(body["faction"])>160:
            return 400,{"ok":False,"error":"invalid_cargo_priority"}
        requested=" ".join(body["faction"].split())
        if requested.casefold()=="auto":
            requested=""
        with self.lock:
            if (self.state is None or self.published is None or not 0<=self.clock()-self.published<=MAX_AGE
                    or self.cargo_priority_inputs is None):
                return 409,{"ok":False,"error":"cargo_not_ready"}
            requirements,items=self.cargo_priority_inputs
            view=cargo_priority_view(requirements,items,requested)
            if requested and not view["priorityFaction"]:
                return 409,{"ok":False,"error":"cargo_priority_not_current"}
            self.cargo_priority=view["priorityFaction"]
            self.state["cargo"].update(view)
            return 200,{"ok":True,"cargo":json.loads(json.dumps(self.state["cargo"]))}

    def surveyor_context(self):
        state=self.state or {}
        exploration=state.get("exploration") or {}
        system=state.get("system") or {}
        if (not self.surveyor_enabled or not exploration.get("persistentLedger")
                or not self.reader_epoch or self.published is None
                or not 0<=self.clock()-self.published<=MAX_AGE):
            return None
        return (self.reader_epoch,state.get("commander"),system.get("name"),system.get("address"))

    def surveyor_command(self,body):
        from persistent_surveyor import ACTIONS
        if not isinstance(body,dict) or body.get("action") not in ACTIONS+COMMUNITY_ACTIONS:
            return fail("invalid_expedition_action")
        action,value=body["action"],body.get("value")
        if action=="include_previous":
            if (not isinstance(value,dict) or not isinstance(value.get("systemAddress"),str)
                    or not isinstance(value.get("bodyIds"),list) or not 1<=len(value["bodyIds"])<=30
                    or any(not isinstance(v,str) or not v or len(v)>80 for v in value["bodyIds"])):
                return fail("invalid_prestart_selection")
            value={"systemAddress":value["systemAddress"],"bodyIds":list(value["bodyIds"])}
        elif action=="record_quote":
            if type(value) is not int or not 0<=value<=2000000000:
                return fail("invalid_carto_quote")
        else:
            value=None
        with self.lock:
            context=self.surveyor_context()
            if context is None:
                return fail("surveyor_unavailable")
            requested=body.get("system")
            if not isinstance(requested,str) or (requested and requested.casefold()!=context[2].casefold()):
                return fail("surveyor_context_changed")
            if action=="include_previous" and value["systemAddress"]!=context[3]:
                return fail("surveyor_context_changed")
            if self.surveyor_pending is not None:
                return fail("surveyor_command_busy")
            future=Future()
            self.surveyor_pending=(context,action,value,future)
        try:
            return future.result(timeout=4)
        except TimeoutError:
            return fail("surveyor_unavailable" if future.cancel() else "surveyor_outcome_unknown")
        except Exception:
            return fail("surveyor_unavailable")

    def take_surveyor_command(self):
        with self.lock:
            pending,self.surveyor_pending=self.surveyor_pending,None
            if pending is None:
                return None
            if pending[3].cancelled():
                return None
            if self.surveyor_context()!=pending[0]:
                if pending[3].set_running_or_notify_cancel():
                    pending[3].set_result(fail("surveyor_context_changed"))
                return None
            return pending

    def acknowledge_alerts(self,body):
        ids=normalize_alert_ack(body)
        if ids is None:
            return fail("invalid_alert_ack")
        # Share the existing explicit-write lock; reporting stop and bridge
        # shutdown already invalidate its authority and drain this lock.
        if not self.mining_lock.acquire(blocking=False):
            return fail("alert_request_busy")
        try:
            with self.lock:
                context=self._route_context()
                authority=self.mining_authority
                if self.mining_closed or context is None or not authority:
                    return fail("alert_reporting_handoff_required")
                if not set(ids)<=known_ids(self.state.get("siteFeed")):
                    return fail("alert_not_current")
            def guard():
                with self.lock:
                    current=self._route_context()
                    return bool(not self.mining_closed and current and current[:2]==context[:2]
                                and self.mining_authority==authority)
            result=self.alert_writer(self.preferences_root,ids,context[1],authority,guard=guard)
            if result.get("ok") is True:
                with self.lock:
                    current=self._route_context()
                    if current and current[:2]==context[:2] and self.mining_authority==authority:
                        # A normal subsequent feed read is authoritative. Do
                        # not fabricate a local receipt or alter reward state.
                        if self.feed_worker is not None:
                            self.feed_worker.next_at=self.feed_worker.clock()
            return result
        finally:
            self.mining_lock.release()

    def mining_write(self,path,body):
        if not self.mining_lock.acquire(blocking=False):
            return fail("mining_request_busy")
        try:
            with self.lock:
                context=self._mining_context()
                authority=self.mining_authority
                if self.mining_closed or context is None or not authority:
                    return fail("mining_reporting_handoff_required")
                # New automated reports bind the request to the commander who
                # captured the point. Legacy explicit requests still work.
                if path=="/v1/mining/auto-report":
                    expected=body.get("expectedCommander") if isinstance(body,dict) else None
                    if (not isinstance(expected,str) or not expected
                            or expected.casefold()!=context[1].casefold()):
                        return fail("mining_context_changed")
                    # The dedicated endpoint fails closed against older Scout
                    # builds rather than ignoring the new commander binding.
                    path="/v1/mining/report"
            # Historical saved off-system points are intentionally allowed.
            # Scope the request to the active commander, not their current body.
            def guard():
                with self.lock:
                    current=self._mining_context()
                    return bool(not self.mining_closed and current and current==context
                                and self.mining_authority==authority)
            return self.mining_writer(self.preferences_root,path,body,context[1],authority,guard=guard)
        finally:
            self.mining_lock.release()

    def mining_personal_exchange(self,body):
        from live_reporting import LIVE_RELEASE_ENABLED
        if not LIVE_RELEASE_ENABLED or self.preferences_root is None:
            return fail("standalone_capability_unavailable")
        if not self.mining_lock.acquire(blocking=False):
            return fail("mining_request_busy")
        try:
            with self.lock:
                context=self._mining_context()
                if self.mining_closed or context is None:
                    return fail("mining_sync_context_changed")
            def guard():
                with self.lock:
                    current=self._mining_context()
                    return bool(not self.mining_closed and current and current==context)
            return self.personal_mining_sync(self.preferences_root,body,context[1],guard=guard)
        finally:
            self.mining_lock.release()

    def mining_read(self,path):
        if not self.mining_lock.acquire(blocking=False):
            return fail("mining_request_busy")
        try:
            with self.lock:
                if self.mining_closed:
                    return fail("mining_archive_unavailable")
                health=urlsplit(path).path=="/v1/mining/health"
                context=self._route_context() if health else None
                if health and context is None:
                    return fail("site_admin_required")
            def guard():
                with self.lock:
                    return not self.mining_closed and (not health or self._route_context()==context)
            return self.mining_reader(self.preferences_root,path,context[1] if context else None,guard=guard)
        finally:
            self.mining_lock.release()

    def _tick_completion(self):
        # GUI thread under self.lock. Never perform network work here.
        from live_reporting import LIVE_RELEASE_ENABLED
        if self.completion_future is not None:
            if not self.completion_future.done():
                return
            try:
                result=self.completion_future.result()
            except Exception:
                result={}
            confirmed=(result.get("ok") is True and result.get("completed") is True
                       and result.get("active") is False)
            self.navigation.store.resolve(self.completion_key,"confirmed" if confirmed else "review")
            self.completion_future=self.completion_key=None
            self.route_busy=False
            if self.feed_worker is not None:
                self.feed_worker.next_at=0
        if (not LIVE_RELEASE_ENABLED or not self.route_authority or self.state is None
                or self.route_controls is None or self.route_busy or self.route_hold is not None):
            return
        candidate=self.navigation.completion_request(self.state)
        if candidate is None:
            return
        key,command=candidate
        context=self._route_context()
        authority=self.route_authority
        if context is None or not self.navigation.store.claim(key):
            return
        self.route_busy=True
        self.completion_key=key
        def guard():
            with self.lock:
                state=self.state or {}
                route=(state.get("siteFeed") or {}).get("navigationRoute") or {}
                nav=state.get("navigation") or {}
                return (self._route_context()==context and self.route_authority==authority
                        and self.navigation.key==key and nav.get("completed") is True
                        and route.get("id")==command["routeId"]
                        and route.get("activatedAt")==command["activatedAt"])
        self.completion_future=self.completion_executor.submit(
            self.route_controls.request,context[1],command,authority,guard)

    def _apply_route_hold(self,state):
        if self.route_hold is None:
            return
        expected,requested,old_activation=self.route_hold
        feed=state.get("siteFeed") or {}
        route=feed.get("navigationRoute")
        generated=stamp(feed.get("generatedAt"))
        if (state.get("siteFeedStatus",{}).get("ok") and generated and not self.route_busy and generated>requested
                and ((expected=="" and route is None) or (expected and isinstance(route,dict)
                    and route.get("id")==expected and stamp(route.get("activatedAt")) is not None
                    and stamp(route["activatedAt"])>=requested-timedelta(seconds=5)
                    and route.get("activatedAt")!=old_activation))):
            self.route_hold=None
        else:
            state["navigation"]=None

    def invalidate_route_authority(self,*,include_mining=True):
        with self.lock:
            self.route_authority=None
            if include_mining:self.mining_authority=None
            self.route_ship_ready=False
            if self.route_pending is not None:
                self.route_pending[1].cancel()
                self.route_pending=None

    def _mining_context(self):
        """Current journal/commander scope, independent of ship or Scout Link."""
        if (self.state is None or self.published is None
                or not 0<=self.clock()-self.published<=MAX_AGE):
            return None
        return self.session,self.state["commander"]

    def _route_context(self):
        scope=self._mining_context()
        if scope is None:return None
        return (*scope,(self.state.get("ship") or {}).get("shipId"),
                (self.state.get("system") or {}).get("name"))

    def route_command(self,body):
        command=normalize_request(body)
        if command is None:
            return fail("invalid_route_action")
        action=command["action"]
        preview=carrier_preview(command)
        # Completion is internal-only and requires a durable observed arrival.
        if action=="complete":
            return fail("invalid_route_action")
        from live_reporting import LIVE_RELEASE_ENABLED
        with self.lock:
            context=self._route_context()
            authority=self.route_authority
            if context is None or self.route_controls is None:
                return fail("standalone_state_unavailable")
            if action!="read" and (not LIVE_RELEASE_ENABLED or (not preview and not authority)):
                return fail("route_reporting_handoff_required")
            if self.route_busy:
                return fail("route_command_busy")
            needs_ship=action=="start" or (action=="plot" and command.get("mode")!="carrier")
            if needs_ship and not self.route_ship_ready:
                return fail("ship_telemetry_stale")
            if action=="copy":
                nav=self.state.get("navigation") or {}
                if not nav.get("active") or nav.get("refuelPending") or self.route_hold is not None:
                    return fail("route_or_fuel_unavailable")
                if self.route_pending is not None:
                    return fail("route_command_busy")
                copy_context=self._copy_context()
                if copy_context is None:
                    return fail("route_or_fuel_unavailable")
                if (command["routeId"] and command["routeId"]!=copy_context[1]) or command.get("copyContext")!=_route_copy_context(self.state):
                    return fail("route_context_changed")
                future=Future()
                self.route_pending=(copy_context,future)
            else:
                future=None
                self.route_busy=True
                requested=datetime.now(timezone.utc)
                previous_hold=self.route_hold
                if action in ("start","stop"):
                    prior=((self.state.get("siteFeed") or {}).get("navigationRoute") or {}).get("activatedAt")
                    self.route_hold=(command["routeId"] if action=="start" else "",requested,prior)
        if future is not None:
            try:
                return future.result(timeout=3)
            except TimeoutError:
                return fail("clipboard_unavailable" if future.cancel() else "route_outcome_unknown")
            except Exception:
                return fail("clipboard_unavailable")
        def guard():
            with self.lock:
                return self._route_context()==context and (action=="read" or preview or
                    self.route_authority==authority and (not needs_ship or self.route_ship_ready))
        result=fail("route_outcome_unknown" if action!="read" else "route_unavailable")
        try:
            result=self.route_controls.request(context[1],command,authority,guard)
            return result
        finally:
            with self.lock:
                self.route_busy=False
                if action in ("start","stop"):
                    if result.get("ok") or result.get("error")=="route_outcome_unknown":
                        if self.state is not None:
                            self.state["navigation"]=None
                        if self.feed_worker is not None:
                            self.feed_worker.next_at=0
                    else:
                        self.route_hold=previous_hold

    def _copy_context(self):
        nav=(self.state or {}).get("navigation") or {}
        route=((self.state or {}).get("siteFeed") or {}).get("navigationRoute") or {}
        if (not self.route_authority or self.route_hold is not None or self._route_context() is None
                or self.route_controls is None or self.route_busy
                or not route_navigation_verified(self.state)
                or self.state.get("sessionId")!=self.session
                or nav.get("active") is not True or nav.get("autoCopyEnabled") is not True
                or nav.get("refuelPending") or not nav.get("nextSystem")
                or not route.get("id") or nav.get("routeId")!=route["id"]
                or route.get("autoCopy") is not True
                or stamp(route.get("activatedAt")) is None):
            return None
        return (self._route_context(),route.get("id"),route.get("activatedAt"),nav.get("waypointIndex"),nav["nextSystem"])

    def process_clipboard(self,copy):
        """Desktop owner thread only. Revalidate immediately before copying."""
        from live_reporting import LIVE_RELEASE_ENABLED
        with self.lock:
            pending,self.route_pending=self.route_pending,None
            context=self._copy_context() if LIVE_RELEASE_ENABLED else None
            future=pending[1] if pending else None
            explicit=bool(future and future.set_running_or_notify_cancel())
            if explicit and (context is None or pending[0]!=context):
                future.set_result(fail("route_context_changed"))
                return
            # Scope deduplication to the current commander/ship/session, but
            # not intermediate systems on the same neutron replot leg.
            marker=(context[0][:3],*context[1:]) if context else None
            if context is None or (not explicit and marker==self.route_copied):
                return
            try:
                copy(context[-1])
                self.route_copied=marker
                result={"ok":True,"nextSystem":context[-1]}
            except Exception:
                result=fail("clipboard_unavailable")
            if explicit:
                future.set_result(result)

    def activate_raven_reporting(self,key,*,confirmed=False):
        with self.lock:
            if self.raven is None or self.state is None or self.published is None or not 0<=self.clock()-self.published<=MAX_AGE:
                raise PermissionError("Raven or current journal unavailable")
            self.raven.activate_reporting(key,confirmed=confirmed)

    def resume_raven_reporting(self,key,commander,*,claim=None):
        """A protected clean-exit/update receipt may restore a healthy, drained writer only after
        the new bridge has a qualified, matching journal and initialized cursor.
        Never clear a real review marker during automatic restoration.
        """
        from raven_runtime import update_review_required
        with self.lock:
            runtime=self.raven
            if runtime is None:
                return "unavailable"
            if update_review_required(self.preferences_root,commander):
                return "review"
            if (self.state is None or self.published is None
                    or not 0<=self.clock()-self.published<=MAX_AGE or runtime.cursor is None):
                return "waiting"
            if self.state.get("commander")!=commander or runtime.scope!=(self.session,commander):
                return "scope_changed"
            if runtime.writer is not None:
                return "restored" if not runtime.writer.blocked and runtime.writer.key==key else "review"
            if claim is not None and not claim():
                return "storage_failed"
            try:
                runtime.activate_reporting(key,confirmed=True,resume=True)
                return "restored"
            except (ValueError,PermissionError):
                return "review"

    def stop_raven_reporting(self):
        with self.lock:
            if self.raven is not None:
                self.raven.stop_reporting()

    def mission_restore(self):
        # Called on the GUI thread; the journal worker receives a detached
        # owner/reader-scoped snapshot, never a live shared mission object.
        if self.mission_worker is None or self.state is None:
            return None
        from website_credentials import CredentialStore
        scope=(self.session,self.state["commander"],CredentialStore(self.preferences_root).revision())
        if self.mission_worker.scope!=scope:
            return None
        cached,status=self.mission_worker.view()
        if cached is None or not status.get("ok"):
            return None
        return {"epoch":self.reader_epoch,"commander":self.state["commander"],
                "ownerKey":cached.get("ownerKey"),"missions":[dict(row) for row in cached["missions"]]}

    def receipt_confirmed_locked(self):
        """Caller holds lock. Local receipt is evidence, not authentication or renderer health."""
        now=self.clock()
        return (self.state is not None and self.published is not None
                and 0<=now-self.published<=MAX_AGE and self.hud_receipt is not None
                and self.hud_receipt[:2]==(self.state.get("sessionId"),self.state.get("commander"))
                and 0<=now-self.hud_receipt[2]<=8)

    def record_hud_receipt(self,session):
        with self.lock:
            now=self.clock()
            if (self.state is None or self.published is None or not 0<=now-self.published<=MAX_AGE
                    or session!=self.state.get("sessionId")):
                return False
            self.hud_receipt=(session,self.state.get("commander"),now)
            return True

    def bookmark_command(self,body):
        # Same publication lock as commander transitions. SQLite's bounded
        # transaction is only opened on an explicit paired-controller request.
        with self.lock:
            fresh=self.state is not None and self.published is not None and 0<=self.clock()-self.published<=MAX_AGE
            return self.bookmarks.control(body,fresh=fresh)

    def squad_bookmark_command(self,body):
        def locked_scope():
            if (self.state is None or self.published is None or not 0<=self.clock()-self.published<=MAX_AGE
                    or self.bookmarks.context is None or self.bookmarks.token is None):
                return None
            return self.bookmarks.token,self.bookmarks.context[-1]
        def current():
            with self.lock:return locked_scope()
        def local(expected, operation):
            with self.lock:
                if locked_scope()!=expected:raise ValueError("Commander changed")
                return operation()
        # Network I/O is outside self.lock; ordinary HUD state never waits.
        return self.squad_bookmarks.control(body,current,local)

    def start(self):
        if self.server is not None:
            raise RuntimeError("HUD compatibility already started")
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def reply(self,code,data):
                raw=json.dumps(data,ensure_ascii=True,allow_nan=False).encode("ascii")
                if len(raw)>MAX_BODY:
                    code,raw=503,b'{"ok":false,"error":"state_too_large"}'
                self.send_response(code)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(raw)))
                self.send_header("Cache-Control","no-store")
                self.send_header("Connection","close")
                self.end_headers()
                self.wfile.write(raw)
                self.close_connection=True

            def local_client(self):
                return (self.headers.get_all("Host")==["127.0.0.1:"+str(self.server.server_port)]
                        and self.headers.get("Origin") is None
                        and self.headers.get("Sec-Fetch-Site") in (None,"none"))

            def do_GET(self):
                if not self.local_client():
                    return self.reply(403,{"ok":False,"error":"local_client_required"})
                path=urlsplit(self.path)
                if path.path=="/v1/materials":
                    if path.query:return self.reply(400,{"ok":False,"error":"invalid_material_query"})
                    with owner.lock:
                        state=owner.state
                        age=owner.clock()-owner.published if owner.published is not None else None
                        material=owner.material_view
                        response=({"ok":True,"sessionId":state["sessionId"],"inventory":material}
                                  if state is not None and age is not None and 0<=age<=MAX_AGE
                                  and isinstance(material,dict) else None)
                    return self.reply(200,response) if response is not None else self.reply(
                        503,{"ok":False,"error":"material_inventory_unavailable"})
                if path.path=="/v1/odyssey-materials":
                    if path.query:return self.reply(400,{"ok":False,"error":"invalid_odyssey_query"})
                    with owner.lock:
                        state=owner.state
                        age=owner.clock()-owner.published if owner.published is not None else None
                        material=owner.odyssey_view
                        response=({"ok":True,"sessionId":state["sessionId"],"inventory":material}
                                  if state is not None and age is not None and 0<=age<=MAX_AGE
                                  and isinstance(material,dict) else None)
                    return self.reply(200,response) if response is not None else self.reply(
                        503,{"ok":False,"error":"odyssey_inventory_unavailable"})
                if path.path=="/v1/engineering-trip":
                    if path.query:return self.reply(400,{"ok":False,"error":"invalid_engineering_query"})
                    with owner.lock:
                        state=owner.state
                        age=owner.clock()-owner.published if owner.published is not None else None
                        trip=owner.engineering_trip_view
                        response=({"ok":True,"sessionId":state["sessionId"],"trip":trip}
                                  if state is not None and age is not None and 0<=age<=MAX_AGE
                                  and isinstance(trip,dict) else None)
                    return self.reply(200,response) if response is not None else self.reply(
                        503,{"ok":False,"error":"engineering_trip_unavailable"})
                if path.path=="/v1/state-receipt":
                    sessions=self.headers.get_all("X-Mongrel-HUD-Session") or []
                    if path.query or len(sessions)!=1 or not re.fullmatch(r"[0-9a-f]{32}",sessions[0]):
                        return self.reply(400,{"ok":False,"error":"invalid_receipt"})
                    confirmed=owner.record_hud_receipt(sessions[0])
                    return self.reply(200 if confirmed else 409,{"ok":confirmed})
                if path.path in MINING_PATHS:
                    return self.reply(200,owner.mining_read(self.path))
                if path.path=="/v1/route":
                    try:
                        q=parse_qs(path.query,strict_parsing=True,max_num_fields=1)
                        if set(q)-{"routeId"} or len(q.get("routeId",[""]))!=1:
                            raise ValueError("query")
                        result=owner.route_command({"action":"read","routeId":q.get("routeId",[""])[0]})
                        return self.reply(200,result)
                    except ValueError:
                        return self.reply(400,fail("invalid_route_id"))
                if path.path not in ("/v1/state","/v1/events"):
                    return self.reply(501,{"ok":False,"error":"standalone_capability_unavailable"})
                if path.path=="/v1/state":
                    state,_,notice=owner.read_state(include_notice=True)
                    if notice is not None:
                        return self.reply(503,notice)
                    return self.reply(200,state)
                invalid_cursor=False
                with owner.lock:
                    state=owner.state
                    age=owner.clock()-owner.published if owner.published is not None else None
                    if path.path=="/v1/events" and state is not None:
                        try:
                            query=parse_qs(path.query,strict_parsing=True,max_num_fields=2)
                            raw=query.get("after",["0"])
                            if len(raw)!=1 or not re.fullmatch(r"[0-9]{1,15}",raw[0]):
                                raise ValueError("cursor")
                            after=int(raw[0])
                            if after>owner.latest_seq:
                                raise ValueError("cursor")
                            state={"sessionId":owner.session,"after":after,"latestSeq":owner.latest_seq,
                                   "events":[e for e in owner.events if e["seq"]>after]}
                        except ValueError:
                            invalid_cursor=True
                # No socket response (including a rejected cursor) may hold
                # the publication lock while another client reads telemetry.
                if invalid_cursor:
                    return self.reply(400,{"ok":False,"error":"invalid_event_cursor"})
                if state is None or age is None or not 0<=age<=MAX_AGE:
                    return self.reply(503,{"ok":False,"error":"standalone_state_unavailable"})
                self.reply(200,state)

            def reject(self):
                self.reply(501,{"ok":False,"error":"standalone_capability_unavailable"})
            def intelligence_post(self):
                from local_intelligence import MAX_REQUEST
                with owner.lock:
                    service=owner.intelligence
                keys=self.headers.get_all("X-Mongrel-Intelligence") or []
                if not self.local_client() or service is None or len(keys)!=1 or not service.authorized(keys[0]):
                    return self.reply(403,fail("local_access_required"))
                try:
                    lengths=self.headers.get_all("Content-Length")
                    if (not lengths or len(lengths)!=1 or not re.fullmatch(r"[0-9]{1,7}",lengths[0])
                            or self.headers.get("Transfer-Encoding") is not None
                            or self.headers.get("Content-Type","").split(";")[0].strip().lower()!="application/json"):
                        raise ValueError("invalid request")
                    length=int(lengths[0])
                    if not 0<length<=MAX_REQUEST: raise ValueError("invalid size")
                    self.connection.settimeout(2)
                    raw=self.rfile.read(length)
                    if len(raw)!=length: raise ValueError("incomplete request")
                    result=service.request(json.loads(raw))
                    return self.reply(200,{"ok":True,"result":result})
                except (ValueError,TypeError,UnicodeError,RecursionError):
                    return self.reply(400,fail("invalid_request"))
                except Exception:
                    return self.reply(503,fail("local_store_busy"))

            def do_POST(self):
                if self.path=="/v1/intelligence":
                    return self.intelligence_post()
                route=self.path=="/v1/route"
                surveyor=self.path=="/v1/exploration/control"
                mining=self.path in MINING_WRITE_PATHS or self.path=="/v1/mining/auto-report"
                personal_mining=self.path=="/v1/mining/personal-sync"
                cargo_priority=self.path=="/v1/cargo-priority"
                alert_ack=self.path=="/v1/site-feed/ack"
                bookmarks=self.path=="/v1/personal-bookmarks"
                squad_bookmarks=self.path=="/v1/squad-bookmarks"
                if squad_bookmarks:
                    header="X-Mongrel-HUD-Squad-Bookmarks"
                elif bookmarks:
                    header="X-Mongrel-HUD-Bookmarks"
                elif personal_mining:
                    header="X-Mongrel-HUD-Personal-Mining"
                elif alert_ack:
                    if owner.mining_authority is None:
                        return self.reject()
                    header=None
                elif cargo_priority:
                    # Existing trusted native HUD request, no custom header.
                    header=None
                elif mining:
                    if owner.mining_authority is None:
                        return self.reject()
                    # Legacy Python HUD requests use application/json without
                    # a custom header. Origin checks and denied OPTIONS prevent
                    # browser cross-origin requests.
                    header=None
                elif surveyor:
                    if not owner.surveyor_enabled:
                        return self.reject()
                    header="X-Mongrel-HUD-Surveyor-Action"
                elif route:
                    if owner.route_controls is None:
                        return self.reject()
                    # Authorize by action only after the local-client/header
                    # and request validation. Carrier previews independently
                    # verify the saved owner credential; ship mutations still
                    # require the armed reporting and telemetry authority.
                    header="X-Mongrel-HUD-Route-Action"
                elif self.path=="/v1/colonization/control" and owner.raven is not None:
                    header="X-Mongrel-HUD-Raven-Action"
                else:
                    return self.reject()
                if not self.local_client() or (header is not None and self.headers.get_all(header)!=["1"]):
                    return self.reply(403,{"ok":False,"error":"local_client_required"})
                try:
                    lengths=self.headers.get_all("Content-Length")
                    if (not lengths or len(lengths)!=1 or not re.fullmatch(r"[0-9]{1,6}" if personal_mining else r"[0-9]{1,5}",lengths[0])
                            or self.headers.get("Transfer-Encoding") is not None
                            or self.headers.get("Content-Type","").split(";")[0].strip().lower()!="application/json"):
                        raise ValueError("invalid request")
                    length=int(lengths[0])
                    if not 0<length<=(PERSONAL_SYNC_LIMIT if personal_mining else 16384):
                        raise ValueError("invalid request")
                    self.connection.settimeout(2)
                    raw=self.rfile.read(length)
                    if len(raw)!=length: raise ValueError("invalid request")
                    body=json.loads(raw)
                    if squad_bookmarks:
                        return self.reply(200,owner.squad_bookmark_command(body))
                    if bookmarks:
                        return self.reply(200,owner.bookmark_command(body))
                    if personal_mining:
                        return self.reply(200,owner.mining_personal_exchange(body))
                    if alert_ack:
                        return self.reply(200,owner.acknowledge_alerts(body))
                    if cargo_priority:
                        code,result=owner.set_cargo_priority(body)
                        return self.reply(code,result)
                    if route:
                        result=owner.route_command(body)
                        code=403 if result.get("error") in ("route_reporting_handoff_required","site_admin_required") else 200
                        return self.reply(code,result)
                    if surveyor:
                        return self.reply(200,owner.surveyor_command(body))
                    if mining:
                        return self.reply(200,owner.mining_write(self.path,body))
                    with owner.lock:
                        if (owner.state is None or owner.published is None
                                or not 0<=owner.clock()-owner.published<=MAX_AGE):
                            code,result=503,{"ok":False,"error":"standalone_state_unavailable"}
                        else:
                            code,result=200,owner.raven.control(body)
                    self.reply(code,result)
                except (ValueError,TypeError,UnicodeError,RecursionError,OSError):
                    self.reply(400,{"ok":False,"error":"invalid_raven_control"})

            do_PUT=do_PATCH=do_DELETE=do_OPTIONS=reject

        self.server=ExclusiveServer(("127.0.0.1",self.port),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,
            kwargs={"poll_interval":0.2},name="ScoutHudCompatibility",daemon=True)
        self.thread.start()
        return "http://127.0.0.1:"+str(self.server.server_port)

    def close(self):
        self.configure_intelligence(None,False,None)
        self.community.close()
        with self.lock:
            self.mining_closed=True
        with self.mining_lock:
            pass
        with self.lock:
            self.surveyor_enabled=False
            if self.surveyor_pending is not None:
                self.surveyor_pending[3].cancel()
                self.surveyor_pending=None
        self.invalidate_route_authority()
        if self.route_controls is not None:
            self.route_controls.close()
        if self.completion_executor is not None:
            self.completion_executor.shutdown(wait=True,cancel_futures=True)
            self.completion_executor=None
            if self.completion_future is not None:
                try:
                    result=self.completion_future.result()
                except Exception:
                    result={}
                confirmed=(result.get("ok") is True and result.get("completed") is True
                           and result.get("active") is False)
                self.navigation.store.resolve(self.completion_key,"confirmed" if confirmed else "review")
                self.completion_future=self.completion_key=None
        if self.raven is not None:
            self.raven.close()
            self.raven=None
        if self.mission_worker is not None:
            self.mission_worker.close()
            self.mission_worker=None
        if self.feed_worker is not None:
            self.feed_worker.close()
            self.feed_worker=None
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(3)
            self.server=self.thread=None
        with self.lock:
            self.state=self.published=None
            self.bookmarks.publish(None,None,None,None)
            self.material_view=None
            self.odyssey_view=None
            self.engineering_trip_view=None
            self.surface_scope=None
            self.surface_generation+=1
            self.surface_sample=None
            self.surface_optional={}
            self.race_fix=None
            self.race_read_at=None
            self.race_mode=None
            self.race_target=self.race_target_at=None
            self.hud_receipt=None
