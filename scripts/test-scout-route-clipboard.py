"""Isolated local neutron waypoint auto-copy regression test, without EDMC or Windows."""
from __future__ import annotations
import importlib.util
import sys
import types
from pathlib import Path
from datetime import datetime, timezone, timedelta

class Config:
    values = {}
    def get_int(self,key): return self.values.get(key,0)
    def get_bool(self,key): return bool(self.get_int(key))
    def get_str(self,key): return str(self.values.get(key, ""))
    def set(self,key,value): self.values[key] = value

config = Config()
tk = types.ModuleType("tkinter")
for name in ("Label","Frame","IntVar","StringVar"):
    setattr(tk,name,type(name,(),{}))
tk.TclError = RuntimeError
sys.modules["tkinter"] = tk
sys.modules["myNotebook"] = types.ModuleType("myNotebook")
sys.modules["timeout_session"] = types.SimpleNamespace(new_session=lambda timeout=8: object())
sys.modules["config"] = types.SimpleNamespace(config=config)
sys.modules["monitor"] = types.SimpleNamespace(monitor=None)

path=Path(__file__).resolve().parents[1]/"downloads/mongrel-scout/load.py"
spec=importlib.util.spec_from_file_location("route_clipboard_scout",path)
scout=importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(scout)

class FakeWidget:
    def __init__(self):
        self.clipboard=""
        self.copies=[]
    def after(self,wait,fn):
        assert wait==0
        fn()
    def clipboard_clear(self): self.clipboard=""
    def clipboard_append(self,value):
        self.clipboard+=value
        self.copies.append(value)
    def update_idletasks(self): pass

widget=FakeWidget()
scout._status_label=widget
route={
    "id":"route-example",
    "ship":"Leaf On the Wind",
    "destination":"Diaba",
    "autoCopy":True,
    "routeType":"neutron_replot_waypoints",
    "estimatedTotalJumps":13,
    "waypoints":[
        {"system":"NGC 2546 Sector UZ-G d10-16"},
        {"system":"TEST NEUTRON A"},
        {"system":"Diaba"},
    ],
}
scout._hud_state["ship"]={"name":"Leaf On the Wind"}
scout._hud_state["system"]={"name":"NGC 2546 Sector UZ-G d10-16"}
scout._hud_state["siteFeedStatus"]={"ok":True}
scout._hud_state["updatedAt"]=datetime.now(timezone.utc).isoformat()
scout._hud_state["siteFeed"]={"navigationRoute":route}
scout._refresh_route_navigation()
assert widget.copies==["TEST NEUTRON A"],widget.copies
assert scout._hud_state["navigation"]["nextSystem"]=="TEST NEUTRON A"
assert scout._hud_state["navigation"]["routeType"]=="neutron_replot_waypoints"
assert scout._hud_state["navigation"]["estimatedTotalJumps"]==13
assert scout._hud_state["navigation"]["navigationTargetCount"]==2

# Normal polling must never overwrite the clipboard with the same waypoint.
scout._refresh_route_navigation()
assert widget.copies==["TEST NEUTRON A"],widget.copies

# Serenity live-test finding: plotting the first neutron waypoint in Albatross
# produced a nine-jump in-game route. Reproduce eight ordinary hops without
# changing the next neutron target or repeatedly copying it.
for jump in range(1, 9):
    scout._hud_state["system"]={"name":f"ORDINARY JUMP SYSTEM {jump}"}
    scout._refresh_route_navigation()
    assert scout._hud_state["navigation"]["nextSystem"]=="TEST NEUTRON A",jump
    assert scout._hud_state["navigation"]["waypointIndex"]==0,jump
    assert widget.copies==["TEST NEUTRON A"],widget.copies
    # Repeated site-feed updates between jumps must not advance or copy.
    scout._refresh_route_navigation()
    assert widget.copies==["TEST NEUTRON A"],widget.copies

# Jump nine arrives at the listed neutron waypoint: advance exactly once.
scout._hud_state["system"]={"name":"TEST NEUTRON A"}
scout._refresh_route_navigation()
assert widget.copies==["TEST NEUTRON A","Diaba"],widget.copies
assert scout._hud_state["navigation"]["waypointIndex"]==1
assert scout._hud_state["navigation"]["nextSystem"]=="Diaba"
scout._refresh_route_navigation()
assert widget.copies==["TEST NEUTRON A","Diaba"],widget.copies

# An arbitrary jump may not skip past the next requested waypoint.
scout._hud_state["system"]={"name":"UNPLANNED SYSTEM"}
scout._refresh_route_navigation()
assert widget.copies==["TEST NEUTRON A","Diaba"]

# Explicit cancel immediately clears state and suppresses further copy.
scout._hud_state["siteFeed"]={"navigationRoute":None}
scout._refresh_route_navigation()
assert scout._hud_state["navigation"] is None

# Reactivating the same route must recopy the first waypoint after cancel.
scout._hud_state["system"]={"name":"NGC 2546 Sector UZ-G d10-16"}
scout._hud_state["siteFeed"]={"navigationRoute":route}
scout._refresh_route_navigation()
assert widget.copies==["TEST NEUTRON A","Diaba","TEST NEUTRON A"],widget.copies
scout._hud_state["siteFeed"]={"navigationRoute":None}
scout._refresh_route_navigation()

# A route for the wrong ship cannot take control of clipboard.
scout._hud_state["system"]={"name":"NGC 2546 Sector UZ-G d10-16"}
scout._hud_state["ship"]={"name":"Different Ship"}
scout._hud_state["siteFeed"]={"navigationRoute":route}
scout._refresh_route_navigation()
assert widget.copies==["TEST NEUTRON A","Diaba","TEST NEUTRON A"]
assert scout._hud_state["navigation"]["active"] is False

# Commander can disable the optional clipboard behavior in EDMC preferences.
scout._hud_state["ship"]={"name":"Leaf On the Wind"}
config.set(scout.KEY_NAV_AUTO_COPY,-1)
scout._refresh_route_navigation()
assert widget.copies==["TEST NEUTRON A","Diaba","TEST NEUTRON A"]
assert scout._hud_state["navigation"]["autoCopyEnabled"] is False

# A deferred UI copy must not fire after cancellation, even if Tk hasn't run
# the queued callback yet. This can happen during normal site feed refreshes.
class DeferredWidget(FakeWidget):
    def __init__(self):
        super().__init__()
        self.callbacks=[]
    def after(self,wait,fn):
        assert wait==0
        self.callbacks.append(fn)

deferred=DeferredWidget()
scout._status_label=deferred
config.set(scout.KEY_NAV_AUTO_COPY,0)
scout._hud_state["siteFeed"]={"navigationRoute":None}
scout._refresh_route_navigation()
scout._hud_state["siteFeed"]={"navigationRoute":route}
scout._refresh_route_navigation()
assert len(deferred.callbacks)==1
scout._hud_state["siteFeed"]={"navigationRoute":None}
scout._refresh_route_navigation()
for callback in deferred.callbacks:
    callback()
assert deferred.copies==[],deferred.copies

# A full flight can survive EDMC restarting between neutron waypoints.
# Use a fresh activation to avoid inheriting the previous test's route state.
widget=FakeWidget()
scout._status_label=widget
config.set(scout.KEY_NAV_AUTO_COPY,0)
scout._hud_state["ship"]={"name":"Leaf On the Wind"}
restart_route={
    **route, "id":"reliable-route", "activatedAt":"2026-10-10T05:00:00Z",
    "waypoints":[
        {"system":"START"},{"system":"NEUTRON 1","neutron":True},
        {"system":"NEUTRON 2","neutron":True},{"system":"Diaba"},
    ],
}
scout._hud_state["siteFeed"]={"navigationRoute":None}
scout._refresh_route_navigation()
scout._hud_state["siteFeed"]={"navigationRoute":restart_route}
scout._hud_state["system"]={"name":"START"}
scout._refresh_route_navigation()
assert widget.copies==["NEUTRON 1"],widget.copies
scout._hud_state["system"]={"name":"NEUTRON 1"}
scout._refresh_route_navigation()
assert scout._hud_state["navigation"]["waypointIndex"]==1
assert widget.copies[-1]=="NEUTRON 2"
checkpoint=scout._route_checkpoint()
assert checkpoint["index"]==1 and checkpoint["waypoint"]=="NEUTRON 1"
# One of several ordinary hops to the next listed replot target.
scout._hud_state["system"]={"name":"ORDINARY BRIDGE SYSTEM"}
scout._nav_id=""
scout._nav_index=0
scout._nav_copied=""
scout._nav_pending=""
scout._refresh_route_navigation()
assert scout._hud_state["navigation"]["waypointIndex"]==1,scout._hud_state["navigation"]
assert scout._hud_state["navigation"]["nextSystem"]=="NEUTRON 2"
assert widget.copies[-1]=="NEUTRON 2",widget.copies
# A manual button may re-copy even when automatic copying has been disabled.
config.set(scout.KEY_NAV_AUTO_COPY,-1)
count=len(widget.copies)
result=scout._refresh_route_navigation(force_copy=True)
assert result["ok"] is True and result["nextSystem"]=="NEUTRON 2",result
assert len(widget.copies)==count+1
assert widget.copies[-1]=="NEUTRON 2"
config.set(scout.KEY_NAV_AUTO_COPY,0)
# Finishing the route must not copy phantom next targets.
scout._hud_state["system"]={"name":"NEUTRON 2"}
scout._refresh_route_navigation()
assert scout._hud_state["navigation"]["waypointIndex"]==2
before_final=len(widget.copies)
scout._hud_state["system"]={"name":"Diaba"}
scout._refresh_route_navigation()
assert scout._hud_state["navigation"]["completed"] is True
assert scout._hud_state["navigation"]["remainingTargets"]==0
assert scout._hud_state["navigation"]["estimatedRemainingJumps"] is None
assert len(widget.copies)==before_final
scout._hud_state["siteFeed"]={"navigationRoute":None}
scout._refresh_route_navigation()
assert scout._route_checkpoint()=={}
assert scout._hud_state["navigation"]["completed"] is True

# An old activation's checkpoint must never attach to a different route or
# a new activation of the same job.
scout._hud_state["siteFeed"]={"navigationRoute":restart_route}
scout._hud_state["system"]={"name":"ORDINARY BRIDGE SYSTEM"}
scout._nav_id=""
scout._refresh_route_navigation()
assert scout._hud_state["navigation"]["reason"]=="off_route_without_checkpoint"
assert widget.copies[-1]=="Diaba"

# Exact-jump Galaxy mode must hold at a confirmed Spansh refueling stop,
# including manual Copy Next, until the main tank is genuinely refilled.
widget=FakeWidget()
scout._status_label=widget
config.set(scout.KEY_NAV_AUTO_COPY,0)
galaxy_route={
    **restart_route, "id":"galaxy-refuel-test", "activatedAt":"2026-10-10T06:00:00Z",
    "routeType":"galaxy_exact_jumps",
    "waypoints":[
        {"system":"START","fuelInTank":32},
        {"system":"SCOOP STAR","fuelStop":True,"fuelInTank":2.1},
        {"system":"FINISH","fuelInTank":28},
    ],
}
scout._hud_state["siteFeed"]={"navigationRoute":None}
scout._refresh_route_navigation()
scout._hud_state["siteFeed"]={"navigationRoute":galaxy_route}
scout._hud_state["ship"]={"name":"Leaf On the Wind","fuelCapacity":32}
scout._hud_state["lastEvent"]={"timestamp":"2026-10-10T06:01:00Z"}
scout._hud_state["status"]={"fuelMain":32,"timestamp":"2026-10-10T06:00:00Z"}
scout._hud_state["system"]={"name":"START"}
scout._refresh_route_navigation()
assert widget.copies==["SCOOP STAR"],widget.copies
scout._hud_state["system"]={"name":"SCOOP STAR"}
scout._hud_state["status"]={"fuelMain":3.0,"timestamp":"2026-10-10T06:01:30Z"}
scout._refresh_route_navigation()
assert scout._hud_state["navigation"]["refuelPending"] is True
assert scout._hud_state["navigation"]["nextFuelStop"]==""
assert widget.copies==["SCOOP STAR"]
assert scout._refresh_route_navigation(force_copy=True)["error"]=="refuel_before_next_jump"
assert widget.copies==["SCOOP STAR"]
scout._hud_state["status"]={"fuelMain":32.0,"timestamp":"2026-10-10T06:02:00Z"}
scout._refresh_route_navigation()
assert scout._hud_state["navigation"]["refuelPending"] is False
assert widget.copies==["SCOOP STAR","FINISH"],widget.copies
# A regular jump must never trigger an imaginary refuel.
assert scout._hud_state["navigation"]["scheduledFuelStops"]==1

print("Scout neutron and fuel-aware Galaxy route clipboard, checkpoint and refuel checks passed")

# Verified flight manifest survives a restart but never activates from disk.
scout._hud_state["siteFeed"]={"navigationRoute":None}
scout._refresh_route_navigation()
saved_route={**restart_route,"id":"12345678-1234-1234-1234-123456789abc"}
scout._hud_state["commander"]="Fixture"
scout._hud_state["ship"]={"name":"Leaf On the Wind","shipId":"987"}
scout._hud_state["system"]={"name":"START"}
scout._hud_state["siteFeed"]={"navigationRoute":saved_route}
scout._refresh_route_navigation()
scout._hud_state["system"]={"name":"NEUTRON 1"}
scout._refresh_route_navigation()
assert scout._saved_flight_view(scout._hud_state)["nextSystem"]=="NEUTRON 2"
checkpoint=scout._route_checkpoint()
copies=len(widget.copies)
scout._hud_state["siteFeedStatus"]={"ok":False}
scout._hud_state["siteFeed"]=None
scout._nav_saved_manifest=None
scout._hud_state["system"]={"name":"NEUTRON 2"}
assert scout._refresh_route_navigation(force_copy=True)["error"]=="route_activation_unverified"
assert scout._route_checkpoint()==checkpoint and len(widget.copies)==copies
saved=scout._saved_flight_view(scout._hud_state)
assert saved["savedOnly"] and saved["waypointIndex"]==1 and saved["nextSystem"]=="NEUTRON 2"
assert scout._saved_flight_view({**scout._hud_state,"commander":"Other"}) is None
assert scout._saved_flight_view({**scout._hud_state,"ship":{"name":"Leaf On the Wind","shipId":"999"}}) is None
scout._hud_state["siteFeedStatus"]={"ok":True}
scout._hud_state["siteFeed"]={"navigationRoute":saved_route}
scout._refresh_route_navigation()
assert scout._hud_state["navigation"]["waypointIndex"]==2
scout._hud_state["siteFeed"]={"navigationRoute":None}
scout._refresh_route_navigation()
assert scout._saved_flight_view(scout._hud_state) is None
assert config.get_str(scout.KEY_NAV_SAVED)==""
print("Saved flight manifest restart, outage freeze, scope, recovery and cancellation passed")

# Reactivation of the same job without an intervening inactive feed resets progress.
scout._hud_state["siteFeed"]={"navigationRoute":saved_route}
scout._hud_state["system"]={"name":"START"}
scout._refresh_route_navigation()
scout._hud_state["system"]={"name":"NEUTRON 1"}
scout._refresh_route_navigation()
assert scout._hud_state["navigation"]["waypointIndex"]==1
scout._hud_state["siteFeed"]={"navigationRoute":{**saved_route,"activatedAt":"2026-10-10T08:00:00Z"}}
scout._hud_state["system"]={"name":"START"}
scout._refresh_route_navigation()
assert scout._hud_state["navigation"]["waypointIndex"]==0
assert scout._saved_flight_view(scout._hud_state)["nextSystem"]=="NEUTRON 1"

# R5: fresh HTTP/feed state does not make an old observation current.
before=len(widget.copies)
scout._hud_state["updatedAt"]=(datetime.now(timezone.utc)-timedelta(seconds=360)).isoformat()
assert scout._refresh_route_navigation(force_copy=True)["error"]=="route_activation_unverified"
assert scout._hud_state["navigation"] is None
assert len(widget.copies)==before
assert scout._saved_flight_view(scout._hud_state)["nextSystem"]=="NEUTRON 1"
scout._hud_state["updatedAt"]=datetime.now(timezone.utc).isoformat()
assert scout._refresh_route_navigation(force_copy=True)["ok"]
assert len(widget.copies)==before+1
# A queued copy can cross the observation expiry while waiting on Tk.
queued=DeferredWidget()
scout._status_label=queued
assert scout._refresh_route_navigation(force_copy=True)["ok"]
assert len(queued.callbacks)==1
scout._hud_state["updatedAt"]=(datetime.now(timezone.utc)-timedelta(seconds=360)).isoformat()
queued.callbacks[0]()
assert queued.copies==[]
print("R5 legacy Scout: stale observation and queued callback blocked; fresh recovery verified")

# A paired copy must carry the displayed context through the owner-thread
# callback, not silently resolve a new next target on the same route.
scout._hud_state["updatedAt"]=datetime.now(timezone.utc).isoformat()
scout._hud_state["system"]={"name":"START"}
scout.config.set(scout.KEY_NAV_AUTO_COPY,-1)
scout._refresh_route_navigation()
expected=scout._route_copy_context(scout._hud_state)
assert expected and expected["nextSystem"]=="NEUTRON 1"
assert scout._hud_route_control("copy")["error"]=="route_context_changed"
queued=DeferredWidget()
scout._status_label=queued
assert scout._hud_route_control("copy",copy_context=expected)["ok"]
scout._hud_state["system"]={"name":"NEUTRON 1"}
scout._refresh_route_navigation()
queued.callbacks[0]()
assert queued.copies==[]
assert scout._hud_route_control("copy",copy_context=expected)["error"]=="route_context_changed"
fresh=scout._route_copy_context(scout._hud_state)
assert fresh["nextSystem"]=="NEUTRON 2"
assert scout._hud_route_control("copy",copy_context=fresh)["ok"]
queued.callbacks[-1]()
assert queued.copies==["NEUTRON 2"]
print("R5 bound manual copy: obsolete displayed and queued waypoint blocked, current target copied once")
