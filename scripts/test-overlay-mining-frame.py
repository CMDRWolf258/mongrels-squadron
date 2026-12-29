"""Offline mining frame contract regression."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/overlay-renderer"))
from mining_frame import mining_frame, CENTRAL_ADDRESS, CENTRAL_SYSTEM

state = {"system":{"address":CENTRAL_ADDRESS,"name":CENTRAL_SYSTEM},
         "status":{"bodyName":CENTRAL_SYSTEM+" 3 A","latitude":0,"longitude":0,
                   "planetRadius":1000000,"heading":0}}
target = {"systemName":CENTRAL_SYSTEM,"systemAddress":"","body":"3a","signal":2,
          "latitude":0,"longitude":0,"commodity":"Platinum","notes":"private","id":123}
nav = {"targetType":"deposit","target":target,"distance":0,"bearing":0,"relative":0}
center = {**nav,"targetType":"center"}
def project(s=state, n=nav, c=center, **kw):
    return mining_frame(s, **{"connected":True,"age":0,"signal":2,
                               "location_nav":c,"deposit_nav":n,**kw})
frame = project()
assert frame["mining"]["deposit"] == {"commodity":"Platinum","nav":{"distance":0,"bearing":0,"relative":0}}
assert frame["mining"]["center"] == {"nav":{"distance":0,"bearing":0,"relative":0}}
assert not any(k in json.dumps(frame) for k in ('"notes"', '"id"', '"latitude"', '"systemAddress"'))
assert project(age=5.01) == {"schema":1,"connected":False}
assert project(connected=False) == {"schema":1,"connected":False}
assert project(age=-1) == {"schema":1,"connected":False}
assert "mining" not in project({**state,"status":{**state["status"],"bodyName":"Other 3 A"}})
assert "mining" not in project({**state,"system":{**state["system"],"address":"123"}})
assert "deposit" not in project(n={**nav,"target":{**target,"body":"4a"}})["mining"]
assert "deposit" not in project(n={**nav,"target":{**target,"signal":3}})["mining"]
assert "deposit" not in project(n={**nav,"target":{**target,"systemAddress":"123"}})["mining"]
assert "deposit" not in project(n={**nav,"targetType":"center"})["mining"]
assert "deposit" not in project(n={**nav,"target":{**target,"latitude":True}})["mining"]
assert "deposit" not in project(signal=None)["mining"]
no_heading = {**state,"status":{**state["status"],"heading":None}}
assert project(no_heading)["mining"]["deposit"]["nav"] == {"distance":0,"bearing":0}
no_radius = {**state,"status":{**state["status"],"planetRadius":None}}
assert project(no_radius)["mining"]["deposit"] == {"commodity":"Platinum","nav":{"bearing":0,"relative":0}}
assert "nav" not in project(n={**nav,"distance":float("nan"),"bearing":360})["mining"]["deposit"]
local = {"system":{"name":"Other","address":"123"},"status":{**state["status"],"bodyName":"Other 3 A"}}
local_nav = {**nav,"target":{**target,"systemName":"Other","systemAddress":"123","body":"Other 3 A"}}
assert project(local,local_nav)["mining"]["localOnly"] is True
assert project(local,local_nav)["mining"]["deposit"]["nav"]["distance"] == 0
assert "deposit" not in project(local,{**local_nav,"target":{**local_nav["target"],"body":"3a"}})["mining"]
print("Mining frame contract: scope, signal, zero, freshness, heading, privacy and unknown observations passed")


# Reproduce laptop case: compact archive body 9a, live body 9 A, a
# pinned browser row without private system metadata, and new polls between
# each renderer tick. Both pointers are recomputed directly, not reused
# from a legacy canvas. No need for a current Cargo event or HUD draw.
from mining_frame import target_projection
from live_navigation_bridge import capture_mining_selection,capture_panels
from frame_transport import encode,decode
from threading import RLock
from types import SimpleNamespace
from datetime import datetime,timezone
from copy import deepcopy
import time

state={"system":{"address":CENTRAL_ADDRESS,"name":CENTRAL_SYSTEM},
       "status":{"bodyName":CENTRAL_SYSTEM+" 9 A","systemAddress":CENTRAL_ADDRESS,
                 "hasLatLong":True,"latitude":-55.2468,"longitude":-157.3512,
                 "heading":43,"planetRadius":1000000},
       "updatedAt":datetime.now(timezone.utc).isoformat(),"sessionId":"fixture"}
chosen={"status":"queued","systemAddress":CENTRAL_ADDRESS,"systemName":CENTRAL_SYSTEM,
        "body":"9a","signal":3,
        "center":{"id":51,"body":"9 a","signal":3,"latitude":-55.25,"longitude":-157.3},
        "deposit":{"id":52,"body":"9a","signal":3,"latitude":-55.24,"longitude":-157.35,
                   "commodity":"Monazite","notes":"PRIVATE"}}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={
    "miningBrowserPendingNavigation":chosen,"profile":"surface"}),
    snapshot=SimpleNamespace(connected=True,data=state),last_scout_success_monotonic=time.monotonic(),
    target_scan_status={},layout_snapshot=lambda:{"masterVisible":True,"panels":{"surface":{"visible":True,"profiles":["surface"]}}})
f0=decode(encode(capture_panels(app,None,selected=("miningCompass",))))
assert f0["miningNavigation"]["status"]=="active"
assert f0["mining"]["signal"]==3 and f0["mining"]["deposit"]["commodity"]=="Monazite"
for kind in ("center","deposit"):
    assert set(f0["mining"][kind]["nav"])=={"distance","bearing","relative"}
assert "PRIVATE" not in json.dumps(f0) and '"latitude"' not in json.dumps(f0)
for i in range(1,20):
    observed=deepcopy(state)
    observed["status"]["heading"]=43+i
    app.snapshot=SimpleNamespace(connected=True,data=observed)
    app.last_scout_success_monotonic=time.monotonic()
    f=decode(encode(capture_panels(app,None,selected=("miningCompass",))))
    assert "nav" in f["mining"]["center"] and "nav" in f["mining"]["deposit"]
    assert f["mining"]["deposit"]["nav"]["relative"]!=f0["mining"]["deposit"]["nav"]["relative"]
    assert all(f["mining"][k]["motionScope"]==f0["mining"][k]["motionScope"] for k in ("center","deposit"))
# Different deposits at the same signal/commodity must snap, not interpolate
# across targets. The token is stable only for the current process/session.
different=deepcopy(chosen)
different["deposit"]["latitude"]+=.0001
changed=decode(encode({**target_projection(state,different,connected=True,age=0,browser=True),"currentSystem":CENTRAL_SYSTEM}))
assert changed["mining"]["deposit"]["motionScope"]!=f0["mining"]["deposit"]["motionScope"]
assert changed["mining"]["center"]["motionScope"]==f0["mining"]["center"]["motionScope"]
new_session=decode(encode({**target_projection({**state,"sessionId":"fresh"},chosen,connected=True,age=0,browser=True),"currentSystem":CENTRAL_SYSTEM}))
assert new_session["mining"]["deposit"]["motionScope"]!=f0["mining"]["deposit"]["motionScope"]
assert "latitude" not in json.dumps(changed) and "PRIVATE" not in json.dumps(changed)
invalid=deepcopy(f0);invalid["mining"]["deposit"]["motionScope"]="raw private coordinate"
assert "motionScope" not in decode(encode(invalid))["mining"]["deposit"]
assert app.store.data["miningBrowserPendingNavigation"]==chosen # no settings mutation
for changed in (
    {"system":{**state["system"],"address":"999"}},
    {"status":{**state["status"],"bodyName":CENTRAL_SYSTEM+" 8 A"}},
    {"status":{**state["status"],"systemAddress":"999"}},
):
    wrong=target_projection({**state,**changed},chosen,connected=True,age=0,browser=True)
    assert wrong["miningNavigation"]["status"]=="queued" and "mining" not in wrong
for changed_status in (
    {"latitude":None},{"hasLatLong":False},{"longitude":float("nan")},
):
    partial=target_projection({**state,"status":{**state["status"],**changed_status}},chosen,connected=True,age=0,browser=True)
    assert all("nav" not in partial["mining"][k] for k in ("center","deposit"))
partial=target_projection({**state,"status":{**state["status"],"planetRadius":None}},chosen,connected=True,age=0,browser=True)
assert set(partial["mining"]["deposit"]["nav"])=={"bearing","relative"}
assert target_projection(state,chosen,connected=True,age=6,browser=True)=={"schema":1,"connected":False}
center_only={**chosen,"deposit":None}
f=target_projection(state,center_only,connected=True,age=0,browser=True)
assert "nav" in f["mining"]["center"] and "deposit" not in f["mining"]
wrong_row={**chosen,"deposit":{**chosen["deposit"],"body":"8a"}}
f=target_projection(state,wrong_row,connected=True,age=0,browser=True)
assert "deposit" not in f["mining"] and "nav" in f["mining"]["center"]
# A manual selection also uses the actual newest status, with no legacy render.
app.store.data.pop("miningBrowserPendingNavigation")
app.sites_for_current_body=lambda state:[chosen["deposit"]]
app.centers_for_current_body=lambda state:[chosen["center"]]
app._mining_selection=lambda state:(3,52)
f=decode(encode(capture_panels(app,None,selected=("miningCompass",))))
assert "miningNavigation" not in f and "nav" in f["mining"]["center"] and "nav" in f["mining"]["deposit"]
print("Live pinned/manual compass: 20 replaced snapshots, current heading, independent targeting, absent radius, scope guards, and no renderer dependency passed")

# Real controller mode: never let a known body or an auto-picked database
# row make an unselected compass active. Older Scouts report no equipment.
app.mining_compass_mode=lambda:"automatic"
def current(equipment=None,body=None,fix=True):
    snapshot=deepcopy(state)
    if equipment is not None:
        snapshot["ship"]={"surfaceMiningEquipment":equipment}
    if body is not None:
        snapshot["status"]["bodyName"]=body
    if not fix:
        snapshot["status"]["hasLatLong"]=False
    app.snapshot=SimpleNamespace(connected=True,data=snapshot)
    app.last_scout_success_monotonic=time.monotonic()
    return decode(encode(capture_panels(app,None,selected=("miningCompass",))))
for equipment in ("large_hangar","rhino_observed","other_hangar",None):
    f=current(equipment)
    assert f["miningPresentation"]=="standby" and f["presentationPanels"]==["mining"]
    assert "mining" not in f and "miningNavigation" not in f
f=current("no_hangar")
assert "miningPresentation" not in f and "mining" not in f["presentationPanels"]
app.mining_compass_mode=lambda:"always"
assert current("no_hangar")["miningPresentation"]=="standby"
app.mining_compass_mode=lambda:"automatic"
app.store.data["miningCompassLocalIntent"]={"address":CENTRAL_ADDRESS,"body":state["status"]["bodyName"].casefold()}
assert current("no_hangar")["miningPresentation"]=="active"
assert current("rhino_observed",fix=False)["miningPresentation"]=="waiting"
assert current("large_hangar",body=CENTRAL_SYSTEM+" 8 A")["miningPresentation"]=="standby"
app.store.data["miningCompassLocalIntent"]=False
assert current("large_hangar")["miningPresentation"]=="standby"
app.store.data.pop("miningCompassLocalIntent")
app.store.data["miningBrowserPendingNavigation"]=chosen
assert current("large_hangar",body=CENTRAL_SYSTEM+" 8 A")["miningPresentation"]=="waiting"
assert current("large_hangar",fix=False)["miningPresentation"]=="waiting"
assert current("large_hangar")["miningPresentation"]=="active"
assert current("rhino_observed")["miningPresentation"]=="active"
app.layout_snapshot=lambda:{"masterVisible":False,"panels":{"surface":{"visible":True}}}
f=current("rhino_observed")
assert "mining" not in f["presentationPanels"] and "miningPresentation" not in f and "miningNavigation" not in f
app.layout_snapshot=lambda:{"masterVisible":True,"panels":{"surface":{"visible":False}}}
f=current("rhino_observed")
assert "mining" in f["presentationPanels"] and f["miningPresentation"]=="active"
assert "mining" not in capture_panels(app,None,selected=())["presentationPanels"]
# Transport separately enforces standby stripping and permission.
active={**f0,"miningPresentation":"active"}
for dirty in ({**active,"presentationPanels":[]},{**active,"presentationPanels":None}):
    clean=decode(encode(dirty))
    assert "mining" not in clean and "miningNavigation" not in clean and "miningPresentation" not in clean
clean=decode(encode({**active,"miningPresentation":"standby","presentationPanels":["mining"]}))
assert "mining" not in clean and "miningNavigation" not in clean and clean["miningPresentation"]=="standby"
print("Activity-aware compass: standby, explicit site, cross-body queue, lost fix, ship/Rhino, clear, manual permission and old Scout passed")

# Exercise the actual Python callback without requiring Qt. A permission
# change during the web render must not resurrect a visible stale pointer.
from qt_live_mining import MiningPanel,projection
class Widget:
    def __init__(self): self.visible=False;self.opacity=1.
    def isVisible(self): return self.visible
    def show(self): self.visible=True
    def hide(self): self.visible=False
    def setWindowOpacity(self,opacity): self.opacity=opacity
    def windowOpacity(self): return self.opacity
class Page:
    def setVisible(self,visible): pass
    def runJavaScript(self,script,world,callback=None): self.callback=callback
panel=MiningPanel.__new__(MiningPanel)
panel.widget=Widget();panel.page=Page()
panel.loaded=True;panel.pending=False;panel.started=0;panel.last=None
panel.body=None;panel.ghost=False;panel.presentation_allowed=False;panel.base_opacity=.8
panel.view=SimpleNamespace(zoomFactor=lambda:1.)
panel.report=lambda **kw:None
panel.shutdown=lambda *args: (_ for _ in ()).throw(AssertionError(args))
panel.fit_frame=lambda observed:True
box=SimpleNamespace(closed=False,frame=clean)
box.current=lambda:box.frame
panel.box=box
def finish():
    p=projection(box.frame)
    m=p.get("mining",{});i=p.get("miningNavigation",{})
    def pointer(k):
        nav=m.get(k,{}).get("nav",{})
        return "RELATIVE" if "relative" in nav else "NORTH-UP" if "bearing" in nav else "NO FIX"
    status="SELECT MINING SITE" if p.get("miningPresentation")=="standby" else "BODY VERIFIED" if m else "OFFLINE"
    return json.dumps({"state":status,"body":m.get("body","—"),"fits":True,"sideBySide":True,
                       "centerMode":pointer("center"),"depositMode":pointer("deposit")})
panel.tick(box.frame);panel.page.callback(finish())
assert panel.widget.visible and panel.ghost and abs(panel.widget.opacity-.16)<1e-10
box.frame=decode(encode({**active,"presentationPanels":["mining"]}))
panel.tick(box.frame);render=finish()
panel.page.callback(render)
assert panel.widget.visible and not panel.ghost and panel.widget.opacity==.8
box.frame={**box.frame,"mining":{**box.frame["mining"],"center":{**box.frame["mining"]["center"],"nav":{"bearing":123}}}}
panel.tick(box.frame);render=finish()
box.frame=decode(encode({**box.frame,"presentationPanels":[]}))
panel.tick(box.frame)
assert not panel.widget.visible
panel.page.callback(render)
assert not panel.widget.visible
# Reopen, then switch to a distinct same-signal/commodity deposit while an old
# bearing is in flight. Late completion must not reveal the old target.
box.frame=decode(encode({**active,"presentationPanels":["mining"]}))
panel.tick(box.frame);panel.page.callback(finish())
assert panel.widget.visible
box.frame=deepcopy(box.frame);box.frame["mining"]["deposit"]["nav"]["bearing"]=84
panel.tick(box.frame);render=finish()
box.frame=deepcopy(box.frame);box.frame["mining"]["deposit"]["motionScope"]="123456789abcdef0"
panel.tick(box.frame);assert not panel.widget.visible
panel.page.callback(render);assert not panel.widget.visible
panel.tick(box.frame);panel.page.callback(finish());assert panel.widget.visible
print("Actual mining render callback: ghost opacity, active opacity, and late hide/target-change callbacks passed")

from qt_live_utility import MiningIntelPanel
intel=MiningIntelPanel.__new__(MiningIntelPanel)
intel.widget=Widget();intel.page=Page()
intel.loaded=True;intel.pending=False;intel.started=0;intel.last=None
intel.body=None;intel.ghost=False;intel.presentation_allowed=False;intel.base_opacity=.8
intel.view=SimpleNamespace(zoomFactor=lambda:1.)
intel.report=lambda **kw:None
intel.shutdown=lambda *args: (_ for _ in ()).throw(AssertionError(args))
intel.fit_frame=lambda observed:True
intel.box=box
data={"body":CENTRAL_SYSTEM+" 7 b","signal":10,"total":1,
      "rows":[{"commodity":"Monazite","selected":True,"preferred":False,"rigs":2,"distance":100}]}
initial={"schema":1,"connected":True,"currentSystem":CENTRAL_SYSTEM,"presentationPanels":["miningIntel"],"miningIntel":data}
box.frame=initial
def intel_render():
    return json.dumps({**intel.model(box.frame),"fits":True})
intel.tick(box.frame);intel.page.callback(intel_render())
assert intel.widget.visible and not intel.ghost
for n in range(101,121):
    box.frame={**initial,"miningIntel":{**data,"rows":[{**data["rows"][0],"distance":n}]}}
    intel.tick(box.frame);render=intel_render()
    # Another movement update lands before the renderer ack.
    box.frame={**initial,"miningIntel":{**data,"rows":[{**data["rows"][0],"distance":n+1}]}}
    intel.page.callback(render)
    assert intel.widget.visible and not intel.ghost and intel.widget.opacity==.8
# New site and manual hide must not reveal the old active render.
intel.tick(box.frame);render=intel_render()
box.frame={**initial,"presentationPanels":[]}
intel.page.callback(render)
assert not intel.widget.visible
print("Mining intel asynchronous distance refresh remains visible; permission invalidation clears the old render")
