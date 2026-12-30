"""Development-only bridge from the existing HUD snapshot to an inherited pipe.

No polling, API, input or game commands. The caller owns the HUD instance
and explicitly starts/stops this preview. Not wired into shipped startup.
"""
import importlib.util
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread
import time
from frame_contract import navigation_frame, mapping
from frame_transport import encode, encode_resilient, PAUSED, OFFLINE, UNIFIED_MAX_BYTES
from race_guidance_frame import sanitize_race_guidance
from surface_observation import SurfaceObservation
from mining_frame import target_projection, mining_activity
from survey_frame import survey_frame, DiscoveryAlertQueue
from combat_frame import combat_frame, sanitize_bounties,sanitize_loadout,project_ax_equipment,project_foot_equipment
from carrier_frame import carrier_frame
from logistics_frame import project_logistics
from logistics_flight_frame import project_flight
from cargo_mining_frame import cargo_mining_frame
from backpack_frame import project_foot_backpack
from operations_frame import operations_frame
from foot_mission_frame import project_foot_missions
from scout_intel_frame import scout_intel_frame
from alerts_frame import alerts_frame
from utility_frame import mining_intel,route_itinerary,sanitize_notes

def capture_navigation(app,clock=None,*,itinerary=False,coordinates=True):
    # Capture connection, timestamp, and route projection under the SAME
    # HUD lock. Never copy or serialize the full private snapshot.
    with app.lock:
        state=mapping(app.snapshot.data)
        connected=app.snapshot.connected is True
        if clock is None:
            stamp=getattr(app,"last_scout_success_monotonic",None)
            now=time.monotonic()
        else:
            # Explicit injected wall clock for legacy-shaped offline fixtures.
            stamp=getattr(app,"last_scout_success",None)
            now=clock()
        age=now-stamp if type(stamp) in (int,float) else None
        nav=mapping(state.get("navigation"))
        route=mapping(mapping(state.get("siteFeed")).get("navigationRoute"))
        saved=state.get("savedNavigation")
        # The legacy HUD freezes a saved manifest before showing live guidance.
        # Otherwise require the existing route ID and a matching waypoint.
        # Transport health alone is not evidence of current navigation.
        # Match the legacy HUD's journal-age/feed-health rule. Keep the
        # frame's transport bit independent for other selected instruments.
        try:
            observed=datetime.fromisoformat(state.get("updatedAt","").replace("Z","+00:00"))
            if observed.tzinfo is None: observed=observed.replace(tzinfo=timezone.utc)
            wall_now=time.time() if clock is None else now
            observation_fresh=-5<=wall_now-observed.timestamp()<=300
        except (AttributeError,TypeError,ValueError,OverflowError,OSError):
            observation_fresh=False
        observation_fresh=observation_fresh and mapping(state.get("siteFeedStatus")).get("ok") is not False
        if not observation_fresh:
            if not isinstance(saved,dict) and nav.get("active") is True:
                saved={"destination":nav.get("destination"),"nextSystem":nav.get("nextSystem")}
            nav={}
        if isinstance(saved,dict):
            nav={}
        else:
            waypoints=route.get("waypoints")
            index=nav.get("waypointIndex")
            route_id=route.get("id")
            matched=(isinstance(route_id,str) and bool(route_id) and nav.get("routeId")==route_id
                     and isinstance(waypoints,list) and type(index) is int
                     and 0<=index<len(waypoints) and route.get("destination")==nav.get("destination")
                     and route.get("routeType")==nav.get("routeType"))
            if matched and nav.get("active") is True:
                matched=index+1<len(waypoints) and mapping(waypoints[index+1]).get("system")==nav.get("nextSystem")
            elif matched and nav.get("completed") is True:
                matched=index==len(waypoints)-1 and mapping(waypoints[index]).get("system")==nav.get("destination")
            if not matched:
                nav={}
        frame=navigation_frame({"system":state.get("system"),"navigation":nav,"savedNavigation":saved},
                                connected=connected,age=age)
        reader=getattr(app,"coordinate_navigation_view_locked",None)
        if coordinates and frame["connected"] and callable(reader):
            with projection_guard(app,frame,"coordinateNavigation","coordinateNavigation"):
                guidance=reader().get("guidance")
                if guidance is not None: frame["coordinateNavigation"]=guidance
        if coordinates and frame["connected"]:
            with projection_guard(app,frame,"raceGuidance","raceGuidance"):
                race=sanitize_race_guidance(state.get("raceGuidance"),frame)
                if race is not None:frame["raceGuidance"]=race
        if itinerary and frame.get("navigation"):
            with projection_guard(app,frame,"routeItinerary","routeItinerary"):
                data=route_itinerary(frame,route,nav.get("waypointIndex"),getattr(app,"navigation_arrival",{}),time.monotonic())
                if data is not None:frame["routeItinerary"]=data
        return frame

def panel_enabled(app,panel_id,*,studio_selected=False):
    """Studio owns unified selection; retain the common master and legacy gates."""
    with app.store.lock:
        layout=app.layout_snapshot()
        profile=str(app.store.data.get("profile","combat"))
    panel=mapping(mapping(layout.get("panels")).get(panel_id))
    return (layout.get("masterVisible") is True and (studio_selected or
            panel.get("visible",True) is True and profile in (panel.get("profiles") or [])))

def dss_enabled(app):
    return panel_enabled(app,"surveyor_dss")

def capture_carrier(app,*,studio_selected=False):
    """Read existing carrier state without nesting HUD and store locks."""
    if not panel_enabled(app,"navcarrier",studio_selected=studio_selected):
        return {}
    with app.lock:
        source=app.snapshot
        owner=mapping(mapping(source.data).get("ownerCarrier"))
        owner_id=str(owner.get("carrierId") or "")
        if not owner_id or source.connected is not True or mapping(app.target_scan_status).get("phase")=="capturing":
            return {}
    observed=app.carrier_preview_observation(owner_id)
    if not panel_enabled(app,"navcarrier",studio_selected=studio_selected):
        return {}
    with app.lock:
        # Snapshot replacement alone is not an owner change. Validate the
        # current owner and freshness again, rather than dropping every poll.
        current=app.snapshot
        current_owner=str(mapping(mapping(current.data).get("ownerCarrier")).get("carrierId") or "")
        if current_owner!=owner_id or current.connected is not True or mapping(app.target_scan_status).get("phase")=="capturing":
            return {}
        stamp=getattr(app,"last_scout_success_monotonic",None)
        age=time.monotonic()-stamp if type(stamp) in (int,float) else None
        result=carrier_frame(connected=current.connected,age=age,owner_id=owner_id,**observed)
        if "carrier" in result: result["_ownerScope"]=owner_id
        return result

def capture_mining_selection(app,*,mode=None):
    """Snapshot pinned target or current manual selection outside the HUD lock.

    Never call active_* or render callbacks: those mutate selection and depend
    on separate legacy canvases. A new Scout poll cannot invalidate a target;
    its scope is checked again when guidance is calculated.
    """
    from copy import deepcopy
    with app.store.lock:
        data=app.store.data
        local_intent=deepcopy(data.get("miningCompassLocalIntent"))
        if mode is not None and local_intent is False:
            return {},False
        target=data.get("miningBrowserPendingNavigation")
        if not isinstance(target,dict):
            target=data.get("miningBrowserNavigation")
        if isinstance(target,dict) and target:
            return deepcopy(target),True
    with app.lock:
        state=app.snapshot.data
        if not app.snapshot.connected:
            return {},False
        # Immutable detached scope; helpers never consult a second system.
        state={"system":deepcopy(state.get("system")),
               "status":deepcopy(state.get("surfaceDisplay") if "surfaceDisplay" in state else state.get("status"))}
    if not mapping(state.get("status")).get("bodyName"):
        return {},False
    if mode is not None and local_intent!={
            "address":str(mapping(state.get("system")).get("address") or ""),
            "body":str(mapping(state.get("status")).get("bodyName") or "").casefold()}:
        return {},False
    methods=[getattr(app,key,None) for key in ("sites_for_current_body","centers_for_current_body","_mining_selection")]
    if not all(callable(method) for method in methods):
        return {},False
    sites,centers,selection=[method(state) for method in methods]
    signal,site_id=selection
    signals={row.get("signal") for row in sites+centers if type(row.get("signal")) is int and 1<=row["signal"]<=999}
    if signal not in signals:
        signal=next(iter(signals)) if len(signals)==1 else None
    if signal is None:
        return {},False
    deposits=[row for row in sites if row.get("signal")==signal]
    deposit=next((row for row in deposits if row.get("id")==site_id),None)
    if deposit is None and len(deposits)==1:
        deposit=deposits[0]
    center=next((row for row in centers if row.get("signal")==signal),None)
    system=mapping(state.get("system"))
    return {"systemAddress":system.get("address"),"systemName":system.get("name"),
            "body":mapping(state.get("status")).get("bodyName"),"signal":signal,
            "center":center,"deposit":deposit},False


from activity_focus import candidates as focus_candidates,FocusLatch

# A failed optional projection is not a failed telemetry connection. Keep
# failure counters bounded (fixed names, no player data or exception text).
PROJECTION_ERRORS=(AttributeError,TypeError,ValueError,KeyError,OverflowError,OSError,ArithmeticError,RecursionError)

def projection_failure(app,key):
    diagnostic=getattr(app,"_scout_poll_count",None)
    if callable(diagnostic):
        diagnostic("frameProjectionFailures")
        diagnostic("projection_"+key)

@contextmanager
def projection_guard(app,frame,key,*fields):
    try:
        yield
    except PROJECTION_ERRORS:
        for field in fields: frame.pop(field,None)
        projection_failure(app,key)

def protected_projection(app,key,default,fn):
    try:
        return fn()
    except PROJECTION_ERRORS:
        projection_failure(app,key)
        return default

def capture_panels(app, surface, *, combat=False, carrier=False, logistics=False, inventory=False, operations=False, intel=False, local_intel=False, alerts=False, selected=None, activity_modes=None, focus_latch=None, profile=None):
    """Capture projected panels against the same Scout observation."""
    with app.lock:
        if mapping(app.target_scan_status).get("phase")=="capturing":
            if focus_latch is not None: focus_latch.reset()
            return dict(OFFLINE)
        until=getattr(app,"_presentation_pause_until",None)
        if selected is not None and not app.snapshot.connected and type(until) in (int,float) and time.monotonic()<=until:
            return dict(PAUSED)
    unified=selected is not None
    selected=frozenset(selected or ())
    def want(key,mode):
        return key in selected if unified else mode
    carrier=want("carrier",carrier)
    carrier_observation=protected_projection(app,"carrier",{},lambda:capture_carrier(app,studio_selected=unified)) if carrier else {}
    show_faction_alerts=panel_enabled(app,"alerts",studio_selected=unified) if want("factionAlerts",alerts) else False
    show_order_alerts=panel_enabled(app,"orderalerts",studio_selected=unified) if want("orderAlerts",alerts) else False
    show_board=panel_enabled(app,"scoutboard",studio_selected=unified) if want("scoutBoard",intel) else False
    show_nearby=panel_enabled(app,"scoutnearby",studio_selected=unified) if want("scoutNearby",intel) else False
    with app.store.lock:
        show_local=want("localIntel",local_intel) and app.layout_snapshot().get("masterVisible") is True
    show_logistics=panel_enabled(app,"colonization",studio_selected=unified) if want("logistics",logistics) else False
    show_mission=panel_enabled(app,"mission",studio_selected=unified) if want("mission",operations) else False
    show_trade=panel_enabled(app,"trade",studio_selected=unified) if want("trade",operations) else False
    foot_mission=unified and profile=="onfoot" and show_mission
    mission_filter=protected_projection(app,"mission","all",app.mission_system_filter) if show_mission and not foot_mission else "all"
    trade_selection=protected_projection(app,"trade",None,app.trade_route_selection) if show_trade else None
    show_cargo=panel_enabled(app,"cargo",studio_selected=unified) if want("cargo",inventory) else False
    show_session=panel_enabled(app,"miningsession",studio_selected=unified) if want("miningSession",inventory) else False
    surface_mode=not (combat or carrier or logistics or inventory or operations or intel or local_intel or alerts)
    show_survey=panel_enabled(app,"surveyor_dss",studio_selected=unified) if want("dss",surface_mode) else False
    with app.store.lock:
        master=app.layout_snapshot().get("masterVisible") is True
    # New instruments are configured only in Studio; don't require enabling
    # their overlapping legacy windows in the old layout as well.
    show_exploration=master and want("explorationSummary",False)
    show_biology=master and want("exobiology",False)
    show_body=master and want("bodyIntelligence",False)
    show_discoveries=master and want("discoveryAlerts",False)
    show_discovery_log=master and want("discoveryLog",False)
    show_loadout=master and want("targetLoadout",False)
    show_rank=master and want("miningIntel",False)
    show_itinerary=master and want("routeItinerary",False)
    show_coordinates=master and want("surfaceNavigation",False)
    show_notes=master and want("notes",False)
    notes_reader=getattr(app,"notes_text",None)
    notes=protected_projection(app,"notes",None,lambda:sanitize_notes(notes_reader())) if show_notes and callable(notes_reader) else None
    limit_reader=getattr(app,"discovery_log_limit",None)
    discovery_limit=protected_projection(app,"survey","10",limit_reader) if show_discovery_log and callable(limit_reader) else "10"
    director_reader=getattr(app,"target_director_settings",None)
    director_settings=protected_projection(app,"survey",None,director_reader) if show_survey and callable(director_reader) else None
    show_mining=panel_enabled(app,"surface",studio_selected=unified) if unified and want("miningCompass",surface_mode) else False
    show_carrier=panel_enabled(app,"navcarrier",studio_selected=unified) if unified and carrier else False
    show_own=panel_enabled(app,"own",studio_selected=unified) if want("own",combat) else False
    show_target=panel_enabled(app,"target",studio_selected=unified) if want("target",combat) else False
    show_bounties=panel_enabled(app,"bounties",studio_selected=unified) if unified and want("bounties",False) else False
    with app.lock:
        bounty_state=dict(app.snapshot.data) if show_bounties else {}
    bounty=protected_projection(app,"bounties",{},lambda:app.bounty_ledger(bounty_state)) if show_bounties else None
    # Selection and coordinates are separate: read the selected record once,
    # then compute both bearings against the latest single Scout snapshot.
    mode_reader=getattr(app,"mining_compass_mode",None)
    mining_mode=protected_projection(app,"mining",None,mode_reader) if unified and callable(mode_reader) else None
    mining_selection,from_browser=protected_projection(app,"mining",({},False),lambda:capture_mining_selection(app,mode=mining_mode)) if (show_mining if unified else want("miningCompass",surface_mode)) else ({},False)
    rank_selection,rank_rows={},[]
    if show_rank:
        rank_selection,_=protected_projection(app,"miningIntel",({},False),lambda:capture_mining_selection(app))
        # Scope the record read to a detached body snapshot. Revalidate each
        # row and selection against the latest live snapshot below.
        with app.lock:
            from copy import deepcopy
            rank_state={k:deepcopy(app.snapshot.data.get(k)) for k in ("system","status","surfaceDisplay") if k in app.snapshot.data}
            rank_connected=app.snapshot.connected
        reader=getattr(app,"sites_for_current_body",None)
        if rank_connected and rank_selection and callable(reader):
            rank_rows=protected_projection(app,"miningIntel",[],lambda:reader(rank_state))
    owner_scope=carrier_observation.get("_ownerScope")
    with app.lock:
        if mapping(app.target_scan_status).get("phase")=="capturing":
            if focus_latch is not None: focus_latch.reset()
            return dict(OFFLINE)
        until=getattr(app,"_presentation_pause_until",None)
        if unified and not app.snapshot.connected and type(until) in (int,float) and time.monotonic()<=until:
            return dict(PAUSED)
        stamp=getattr(app,"last_scout_success_monotonic",None)
        age=time.monotonic()-stamp if type(stamp) in (int,float) else None
        try:
            frame=capture_navigation(app,itinerary=show_itinerary,coordinates=show_coordinates)
        except PROJECTION_ERRORS:
            # A navigation/coordinate projection is optional; verified
            # connection and system identity are independently available.
            projection_failure(app,"navigation")
            frame=navigation_frame({"system":mapping(app.snapshot.data).get("system")},
                connected=app.snapshot.connected is True,age=age)
        discovery_queue=getattr(app,"_advanced_discovery_queue",None)
        if show_discoveries and discovery_queue is None:
            discovery_queue=app._advanced_discovery_queue=DiscoveryAlertQueue()
        elif not show_discoveries:
            # Keep visit-local resting/queued alerts across profile toggles;
            # only a new verified visit resets them.
            discovery_queue=None
        if frame["connected"]:
            stamp=getattr(app,"last_scout_success_monotonic",None)
            age=time.monotonic()-stamp if type(stamp) in (int,float) else None
            with projection_guard(app,frame,'miningIntel', 'miningIntel'):
                if show_rank:
                    rank=mining_intel(app.snapshot.data,rank_selection,rank_rows,connected=True,age=age)
                    if rank is not None:frame["miningIntel"]=rank
            with projection_guard(app,frame,'mining', 'mining', 'miningNavigation', 'miningPresentation'):
                if (show_mining if unified else want("miningCompass",surface_mode)):
                    mining=target_projection(app.snapshot.data,mining_selection,connected=True,age=age,browser=from_browser)
                    if mining_mode is not None:
                        equipment=mapping(app.snapshot.data.get("ship")).get("surfaceMiningEquipment")
                        mining,show_mining=mining_activity(mining,equipment,mining_mode)
                    for key in ("mining","miningNavigation","miningPresentation"):
                        if key in mining:
                            frame[key]=mining[key]
            with projection_guard(app,frame,'survey', 'survey'):
                if (show_survey or show_exploration or show_biology or show_body or show_discoveries or show_discovery_log) and mapping(app.target_scan_status).get("phase")!="capturing":
                    survey=survey_frame(app.snapshot.data,connected=True,age=age,discovery_queue=discovery_queue,
                        discovery_clock=time.monotonic(),discovery_log_limit=discovery_limit,target_director_settings=director_settings)
                    if "survey" in survey:
                        frame["survey"]=survey["survey"]
            observed={}
            if show_own:
                with projection_guard(app,frame,"own","own"):
                    own,status,_=app.own_ship_display(app.snapshot.data)
                    data=combat_frame(app.snapshot.data,connected=True,age=age,own=own,status=status,include_target=False)
                    if "own" in data: frame["own"]=data["own"]
            if show_target or show_loadout:
                with projection_guard(app,frame,"target","target"):
                    observed=combat_frame(app.snapshot.data,connected=True,age=age,include_own=False)
                    if show_target and "target" in observed: frame["target"]=observed["target"]
            # In AX this same window shows current own-ship fittings; it is
            # not gated by a target lock or a manual screenshot scan.
            with projection_guard(app,frame,'targetLoadout', 'targetLoadout'):
                if show_loadout and profile=="ax":
                    frame["targetLoadout"]=project_ax_equipment(app.snapshot.data) or sanitize_loadout({"mode":"AX","state":"WAITING"},True)
                elif show_loadout and profile=="onfoot":
                    frame["targetLoadout"]=project_foot_equipment(app.snapshot.data) or sanitize_loadout({"mode":"FOOT","state":"WAITING"},True)
                elif show_loadout and observed.get("target") and callable(getattr(app,"target_loadout_observation",None)):
                    loadout=sanitize_loadout(app.target_loadout_observation(),True)
                    if loadout is not None: frame["targetLoadout"]=loadout
            with projection_guard(app,frame,'bounties', 'bounties'):
                if show_bounties:
                    # Never attach a previous system/commander's faction to a new frame.
                    if any(bounty_state.get(k)!=app.snapshot.data.get(k) for k in ("commander","system","journalSystem")):
                        bounty={k:v for k,v in bounty.items() if k!="controllingFaction"}
                    clean=sanitize_bounties(bounty,True)
                    if clean is not None: frame["bounties"]=clean
            with projection_guard(app,frame,'logisticsFlight', 'logisticsFlight'):
                if show_cargo and profile!="onfoot" and mapping(app.target_scan_status).get("phase")!="capturing":
                    flight=project_flight(app.snapshot.data,True,age)
                    if flight is not None:frame["logisticsFlight"]=flight
            with projection_guard(app,frame,'inventory', 'cargo', 'miningSession'):
                if (show_cargo or show_session) and mapping(app.target_scan_status).get("phase")!="capturing":
                    observed=cargo_mining_frame(app.snapshot.data,connected=True,age=age)
                    for key,enabled in (("cargo",show_cargo),("miningSession",show_session)):
                        if enabled and key=="cargo" and unified and profile=="onfoot":
                            frame[key]=project_foot_backpack(app.snapshot.data) or {"mode":"FOOT","state":"WAITING"}
                        elif enabled and key in observed:
                            frame[key]=observed[key]
            if carrier and owner_scope and owner_scope==str(mapping(mapping(app.snapshot.data).get("ownerCarrier")).get("carrierId") or "") and "carrier" in carrier_observation:
                frame["carrier"]=carrier_observation["carrier"]
        with projection_guard(app,frame,'logistics', 'logistics'):
            if show_logistics and mapping(app.target_scan_status).get("phase")!="capturing":
                cart=mapping(mapping(app.snapshot.data).get("colonization"))
                mode=cart.get("mode","continuous")
                if mode=="continuous" or (mode=="automatic" and cart.get("autoVisible") is True):
                    data=project_logistics(cart,frame["connected"])
                    if data is not None: frame["logistics"]=data
        with projection_guard(app,frame,'operations', 'mission', 'trade'):
            if (show_mission or show_trade) and mapping(app.target_scan_status).get("phase")!="capturing":
                stamp=getattr(app,"last_scout_success_monotonic",None)
                age=time.monotonic()-stamp if type(stamp) in (int,float) else None
                observed=operations_frame(app.snapshot.data,connected=app.snapshot.connected,age=age,
                                          mission_filter=mission_filter,trade_selection=trade_selection) if (show_trade or not foot_mission) else {}
                for key,enabled in (("mission",show_mission),("trade",show_trade)):
                    if key=="mission" and foot_mission:
                        if frame["connected"]:frame[key]=project_foot_missions(app.snapshot.data)
                    elif enabled and key in observed: frame[key]=observed[key]
        with projection_guard(app,frame,'intel', 'scoutBoard', 'scoutNearby', 'localIntel'):
            if (show_board or show_nearby or show_local) and mapping(app.target_scan_status).get("phase")!="capturing":
                stamp=getattr(app,"last_scout_success_monotonic",None)
                age=time.monotonic()-stamp if type(stamp) in (int,float) else None
                observed=scout_intel_frame(app.snapshot.data,connected=app.snapshot.connected,age=age)
                for key,enabled in (("scoutBoard",show_board),("scoutNearby",show_nearby),("localIntel",show_local)):
                    if enabled and key in observed: frame[key]=observed[key]
        with projection_guard(app,frame,'alerts', 'factionAlerts', 'orderAlerts'):
            if (show_faction_alerts or show_order_alerts) and mapping(app.target_scan_status).get("phase")!="capturing":
                stamp=getattr(app,"last_scout_success_monotonic",None)
                age=time.monotonic()-stamp if type(stamp) in (int,float) else None
                observed=alerts_frame(app.snapshot.data,connected=app.snapshot.connected,age=age)
                for key,enabled in (("factionAlerts",show_faction_alerts),("orderAlerts",show_order_alerts)):
                    if enabled and key in observed: frame[key]=observed[key]
        if unified and frame["connected"] and mapping(app.target_scan_status).get("phase")!="capturing":
            cart=mapping(mapping(app.snapshot.data).get("colonization"))
            logistics_idle=(show_logistics and cart.get("enabled") is True and
                            (cart.get("mode","continuous")=="continuous" or
                             cart.get("mode")=="automatic" and cart.get("autoVisible") is True))
            frame["presentationPanels"]=[key for key,enabled in (
                ("navigation",want("navigation",False)),("surfaceNavigation",show_coordinates),("mining",show_mining),
                ("survey",show_survey),("own",show_own),("target",show_target),
                ("carrier",show_carrier),("logistics",logistics_idle),("cargo",show_cargo),
                ("miningSession",show_session),("mission",show_mission),("trade",show_trade),
                ("scoutBoard",show_board),("scoutNearby",show_nearby),("localIntel",show_local),
                ("factionAlerts",show_faction_alerts),("orderAlerts",show_order_alerts),("bounties",show_bounties),("explorationSummary",show_exploration),("exobiology",show_biology),("bodyIntelligence",show_body),("discoveryAlerts",show_discoveries),("discoveryLog",show_discovery_log),("targetLoadout",show_loadout),("miningIntel",show_rank),("routeItinerary",show_itinerary)) if enabled]
        # Notes are a local, explicitly enabled instrument independent of
        # Scout availability. The early capture gate suppresses them too.
        if show_notes and notes is not None:
            frame["notes"]=notes
            frame.setdefault("presentationPanels",[]).append("notes")
        with projection_guard(app,frame,'activityFocus', 'activityFocus'):
            if activity_modes and focus_latch is not None:
                state=app.snapshot.data
                scope=(state.get("sessionId"),state.get("commander"),mapping(state.get("system")).get("address"),
                       frame.get("currentSystem"),mapping(state.get("ship")).get("shipId")) if frame.get("connected") and state.get("sessionId") and state.get("commander") else None
                keys=focus_candidates(frame,state,activity_modes,age) if frame.get("presentationPanels") else ()
                focus=focus_latch.update(keys,scope,time.monotonic())
                if focus: frame["activityFocus"]=focus
        return frame

class NavigationPreview:
    def __init__(self,app,interval=.25,*,combat=False,carrier=False,logistics=False,inventory=False,operations=False,intel=False,local_intel=False,alerts=False,studio_path=None,studio_profile=None,unified=False,health=False):
        self.app=app
        self.unified=bool(unified)
        self.selected=None
        self.activity_modes=None
        self.focus_latch=FocusLatch()
        self.health_enabled=bool(health)
        if self.health_enabled and not self.unified: raise ValueError('health requires unified mode')
        self.watchdog=None
        self.health_reader=None
        if self.unified and studio_path is None: raise ValueError("unified requires Studio layout")
        self.studio_path=studio_path
        self.studio_profile=studio_profile
        if (studio_path is None)!=(studio_profile is None): raise ValueError('Studio path and profile required')
        self.combat=bool(combat)
        self.carrier=bool(carrier)
        self.logistics=bool(logistics)
        self.inventory=bool(inventory)
        self.operations=bool(operations)
        self.intel=bool(intel)
        self.local_intel=bool(local_intel)
        self.alerts=bool(alerts)
        if sum((self.combat,self.carrier,self.logistics,self.inventory,self.operations,self.intel,self.local_intel,self.alerts,self.unified))>1: raise ValueError("conflicting_preview_modes")
        if not .1<=interval<=1:
            raise ValueError("preview_interval_out_of_range")
        self.interval=interval
        self.stop_event=Event()
        self.proc=None
        self.worker=None
        self.surface=SurfaceObservation(app)
    def studio_visible(self):
        if self.studio_path is None: return True
        with self.app.store.lock:
            return (self.app.store.data.get("profile","combat")==self.studio_profile and
                    self.app.layout_snapshot().get("masterVisible") is True)

    def launch_spec(self):
        """Source-only preview by default; installed adapter supplies its own verified command."""
        if getattr(sys,"frozen",False) or sys.platform!="win32" or importlib.util.find_spec("PySide6") is None:
            raise RuntimeError("preview_requires_source_windows_qt")
        child=Path(__file__).with_name("qt_live_navigation.py")
        return [sys.executable,str(child)],{}

    def start(self):
        if self.proc is not None:
            raise RuntimeError("preview_already_started")
        command,options=self.launch_spec()
        studio_options=[]
        if self.studio_path is not None:
            from studio_layout import load,PROFILES
            if self.studio_profile not in PROFILES or not load(self.studio_path)["enabled"]:
                raise ValueError("Studio layout not enabled")
            if self.unified:
                from studio_runtime import selected_keys
                self.selected=selected_keys(load(self.studio_path),self.studio_profile)
                from studio_activity import load as load_activity
                modes=load_activity(self.studio_path)[self.studio_profile]
                self.activity_modes={k:v for k,v in modes.items() if v=="intelligent" and k in self.selected}
                if not self.selected: raise ValueError("no selected instruments")
            studio_options=["--studio-layout",str(self.studio_path),"--studio-profile",self.studio_profile]
        if getattr(self.app,"surface_preview_observer",None) is not None:
            raise RuntimeError("surface_preview_already_installed")
        if self.health_enabled:
            from health_watchdog import HealthWatchdog
            from renderer_health import read_health
            self.watchdog=HealthWatchdog(self.selected)
            studio_options.append("--health")
        self.proc=subprocess.Popen([*command,*(["--unified"] if self.unified else ["--alerts"] if self.alerts else ["--intel"] if self.intel else ["--local-intel"] if self.local_intel else ["--operations"] if self.operations else ["--inventory"] if self.inventory else ["--logistics"] if self.logistics else ["--carrier"] if self.carrier else ["--combat"] if self.combat else ["--mining","--survey"]),*studio_options],stdin=subprocess.PIPE,
            stdout=subprocess.PIPE if self.health_enabled else subprocess.DEVNULL,stderr=subprocess.DEVNULL,**options)
        if self.watchdog is not None:
            self.health_reader=Thread(target=read_health,args=(self.proc.stdout,self.watchdog.lease),name='MongrelRendererHealth',daemon=True)
            self.health_reader.start()
        self.worker=Thread(target=self._produce,name="MongrelAdvancedOverlayPreview",daemon=True)
        self.worker.start()
    def _produce(self):
        try:
            while not self.stop_event.is_set() and self.proc.poll() is None:
                try:
                    frame=capture_panels(self.app,self.surface,combat=self.combat,carrier=self.carrier,logistics=self.logistics,inventory=self.inventory,operations=self.operations,intel=self.intel,local_intel=self.local_intel,alerts=self.alerts,selected=self.selected,activity_modes=self.activity_modes,focus_latch=self.focus_latch,profile=self.studio_profile) if self.studio_visible() else OFFLINE
                    if not self.studio_visible(): frame=OFFLINE
                    if frame.get("connected") is not True and frame!=PAUSED: self.focus_latch.reset()
                except (AttributeError,TypeError,ValueError,OverflowError):
                    frame=OFFLINE
                    self.focus_latch.reset()
                    diagnostic=getattr(self.app,"_scout_poll_count",None)
                    if callable(diagnostic): diagnostic("frameCaptureFailures")
                try:
                    raw=encode_resilient(frame,UNIFIED_MAX_BYTES if self.unified else 16384,
                        on_drop=lambda key:projection_failure(self.app,key))
                except ValueError:
                    self.focus_latch.reset()
                    raw=encode(OFFLINE)
                    diagnostic=getattr(self.app,"_scout_poll_count",None)
                    if callable(diagnostic): diagnostic("frameEncodeFailures")
                self.proc.stdin.write(raw)
                self.proc.stdin.flush()
                # Only a selected live race justifies closer tracking of the
                # existing ~200 ms Scout feed. No extra HTTP or Status poll.
                race=frame.get("raceGuidance") or {}
                interval=min(self.interval,.18) if race.get("state")=="live" else self.interval
                self.stop_event.wait(interval)
        except (OSError,ValueError):
            pass
        finally:
            try: self.proc.stdin.close()
            except OSError: pass
    def health_status(self):
        return self.watchdog.status() if self.watchdog is not None else 'running'

    def stop(self):
        self.stop_event.set()
        if self.watchdog is not None: self.watchdog.lease.close()
        if getattr(self.app,"surface_preview_observer",None) is self.surface:
            self.app.surface_preview_observer=None
            self.surface()
        if self.proc is None: return
        # A dead or hung consumer cannot block HUD shutdown.
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=2)
        finally:
            if self.worker: self.worker.join(timeout=1)
            if self.health_reader: self.health_reader.join(timeout=1)
