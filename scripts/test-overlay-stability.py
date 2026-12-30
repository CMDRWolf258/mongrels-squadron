"""Shared HUD flicker regressions: journal/transport/presentation/error boundaries.

No Windows device or live Elite session required. Existing Windows overlay
qualification separately runs the native renderer and checks real windows.
"""
import io
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"experiments/overlay-renderer"),str(ROOT/"standalone/scout")]
import frame_transport as wire
import live_navigation_bridge as producer
from combat_frame import combat_frame
from qt_live_combat import combat_scope,loadout_scope
from qt_live_mining import MiningPanel
from hud_bridge import HudBridge
from health_watchdog import HealthWatchdog
from renderer_health import encode_health,validate
from host import fixtures

clock=[100.]
def tick(seconds):clock[0]+=seconds
def now():return clock[0]
stamp=datetime.now(timezone.utc).isoformat()
nav=fixtures()[0][0]
system=nav["currentSystem"]
state={"system":{"name":system,"address":"42"},"target":{"locked":True,"timestamp":stamp,"pilotName":"Contact","ship":"Chieftain","scanStage":3},
       "cargo":{"vessel":"Ship","updatedAt":stamp,"used":20,"capacity":100,"free":80,"limpets":0,"items":[],"stolenItems":[],"missionNeeds":[]}}
own={"name":"Triad","type":"Corsair","fuelCapacity":16,"shieldsUp":True}
status={"pips":[2.5,1.5,2],"cargo":20,"fuelMain":10}
keys=("own","target","cargo","bounties","targetLoadout","navigation")
layout={"masterVisible":True,"panels":{k:{"visible":True,"profiles":["combat"]} for k in ("own","target","cargo","bounties")}}
counts={}
def count(k):counts[k]=counts.get(k,0)+1
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),layout_snapshot=lambda:layout,
    snapshot=SimpleNamespace(data=state,connected=True),last_scout_success_monotonic=time.monotonic(),target_scan_status={},
    own_ship_display=lambda s:(own,status,""),bounty_ledger=lambda s:{"unclaimed":10000,"runEarned":0,"runKills":0,"last":0},
    _scout_poll_count=count)
def capture():return producer.capture_panels(app,None,selected=keys,profile="combat")
baseline=capture()
assert baseline["connected"] and {"own","target","cargo","bounties"}<=baseline.keys()
def fail(*a,**k):raise ValueError("injected projection fault")

# Repeated fast target transitions, scan-stage updates, missing locks and
# unrelated payload faults must never invalidate own/cargo/bounty identity.
for i in range(80):
    state["target"]={**state["target"],"locked":i%4!=0,"pilotName":f"Contact {i//4}","scanStage":i%4}
    app.last_scout_success_monotonic=time.monotonic()
    rendered=capture()
    assert rendered["connected"] and rendered["own"]==baseline["own"] and rendered["cargo"]==baseline["cargo"]
    assert ("target" in rendered)==(i%4!=0)
    if i%4:
        assert combat_scope(rendered,"target")[1]==state["target"]["pilotName"]
    if i%5==0:
        with patch.object(producer,"combat_frame",side_effect=lambda *a,**k:fail() if k.get("include_own") is False else combat_frame(*a,**k)):
            f=capture()
            assert f["connected"] and "target" not in f and f["own"]==baseline["own"] and f["cargo"]==baseline["cargo"]
for field,attr in (("own","own_ship_display"),("bounties","bounty_ledger"),("targetLoadout","target_loadout_observation")):
    with patch.object(app,attr,side_effect=ValueError("injected"),create=True):
        f=capture()
        assert f["connected"] and field not in f and f["cargo"]==baseline["cargo"]
        if field!="own":assert f["own"]==baseline["own"]
with patch.object(producer,"capture_navigation",side_effect=ValueError("injected")):
    f=capture()
    assert f["connected"] and f["own"]==baseline["own"]
assert counts["projection_target"] and counts["projection_own"] and counts["projection_bounties"] and counts["projection_navigation"]
# The transport fall-back omits only a broken group. Receiver remains strict.
original=wire.sanitize_target
with patch.object(wire,"sanitize_target",side_effect=lambda d,c:fail() if d is not None else original(d,c)):
    dropped=[]
    payload=wire.encode_resilient(baseline,wire.UNIFIED_MAX_BYTES,on_drop=dropped.append)
    clean=wire.decode(payload,wire.UNIFIED_MAX_BYTES)
    assert clean["connected"] and "target" not in clean and clean["own"]==baseline["own"] and dropped==["target"]
assert wire.decode(wire.encode_resilient(baseline,wire.UNIFIED_MAX_BYTES),wire.UNIFIED_MAX_BYTES)==wire.decode(wire.encode(baseline,wire.UNIFIED_MAX_BYTES),wire.UNIFIED_MAX_BYTES)
# Command authority remains disconnected through a qualified journal gap.
def bridge():
    b=HudBridge(port=0,clock=now)
    b.reader_epoch="epoch"
    b.reader_cursor=5
    b.state={"sessionId":b.session,"commander":"Pilot","system":{"name":"Canyon","address":"42"}}
    b.published=now()
    return b
def append(**overrides):
    return {"status":"observed","unread":True,"liveAppendCatchup":True,"observation":{"commander":"Pilot","shutdown_observed":False},
            "navigationObservation":{"system":{"name":"Canyon","address":"42"}},"hudObservation":{"epoch":"epoch","latest":6},**overrides}
b=bridge()
b.publish(append())
assert b.state is None and b.state_unavailable_notice()=={"ok":False,"error":"standalone_journal_catchup","sessionId":b.session}
for i in range(7):
    tick(.2)
    b.publish(append())
    assert b.state_unavailable_notice()["error"]=="standalone_journal_catchup"
tick(.7);b.publish(append())
assert b.state_unavailable_notice()["error"]=="standalone_state_unavailable"
for changed in ({"liveAppendCatchup":False},{"journalClock":"ahead"},{"journalClock":"waiting"},
                {"hudObservation":{"epoch":"different","latest":6}},{"hudObservation":{"epoch":"epoch","latest":4}},
                {"observation":{"commander":"Other"}},{"observation":{"commander":"Pilot","shutdown_observed":True}},
                {"navigationObservation":{"system":{"name":"Elsewhere","address":"99"}}},
                {"navigationObservation":{"system":None}}):
    b=bridge(); b.publish(append(**changed))
    assert b.state is None and b.state_unavailable_notice()["error"]=="standalone_state_unavailable",changed
# Producer sends an authority-free pause only while its typed short lease
# is valid; manual capture suppression and true disconnection take priority.
app.snapshot.connected=False
app._presentation_pause_until=time.monotonic()+1
assert capture()==wire.PAUSED
app.target_scan_status={"phase":"capturing"}
assert capture()==wire.OFFLINE
app.target_scan_status={}
app._presentation_pause_until=time.monotonic()-1
assert capture()["connected"] is False and capture()!=wire.PAUSED
# Reader bounded/nonrenewing hold, no live guidance or target, raw mailbox
# disconnected, hard OFFLINE/invalid wire/EOF clears even if GUI missed it.
live=wire.encode(baseline,wire.UNIFIED_MAX_BYTES)
paused=wire.encode(wire.PAUSED,wire.UNIFIED_MAX_BYTES)
offline=wire.encode(wire.OFFLINE,wire.UNIFIED_MAX_BYTES)
def reader():
    box=wire.LatestFrame(clock=now,limit=wire.UNIFIED_MAX_BYTES)
    return box,wire.RendererFrameReader(box)
box,gui=reader()
assert box.push(paused) and gui.current()==wire.OFFLINE
assert box.push(live) and box.push(paused)
p=gui.current()
assert box.current()==wire.PAUSED and not box.current()["connected"]
assert p["presentationPaused"] and p["own"]==baseline["own"]
assert not any(key in p for key in ("target","targetLoadout","navigation","raceGuidance","coordinateNavigation","routeItinerary","mining"))
assert not any(key in p["presentationPanels"] for key in ("target","targetLoadout","navigation","survey"))
for _ in range(8):
    tick(.2);assert box.push(paused) and gui.current()["presentationPaused"]
tick(.5);assert box.push(paused) and gui.current()==wire.OFFLINE
assert box.push(live) and gui.current()["connected"]
for stop in ("offline","invalid","eof","stale"):
    box,gui=reader();box.push(live);gui.current()
    if stop=="offline":box.push(offline)
    elif stop=="invalid":assert not box.push(b"bad\n")
    elif stop=="eof":box.close()
    else:tick(3)
    box.push(paused)
    assert gui.current()==wire.OFFLINE,stop
# A producer recovery interleaved with the GUI read cannot manufacture a
# hard offline frame between a valid pause token and its predecessor.
box,gui=reader();box.push(live);box.push(paused)
snapshot=box.presentation_snapshot
def interleave():
    pair=snapshot()
    box.push(live)
    return pair
with patch.object(box,"presentation_snapshot",side_effect=interleave):
    assert gui.current()["presentationPaused"]
assert gui.current()["connected"] and not gui.current().get("presentationPaused")
# All ordinary data panels use stable identity scopes; measurement updates,
# timestamp refreshes and new totals cannot restart native visibility.
from qt_live_combat import bounty_scope
from qt_live_operations import operation_scope
from qt_live_scout_intel import intel_scope
from qt_live_logistics import logistics_scope
from qt_live_cargo_mining import cargo_mining_scope
from qt_live_backpack import backpack_scope
from qt_live_foot_missions import foot_mission_scope
scope_cases=[
    (lambda f:operation_scope(f,"mission"),"mission",{"state":"CURRENT","filter":"all","orders":[{"system":"Canyon","task":"Trade","progress":{"current":2}}]}, {"generatedAt":"new","orders":[{"system":"Canyon","task":"Trade","progress":{"current":3}}]}, {"orders":[{"system":"Canyon","task":"Different"}]}),
    (lambda f:operation_scope(f,"trade"),"trade",{"state":"CURRENT","filter":"all","routes":[{"title":"Route A","legs":[],"loopProfit":2}]},{"generatedAt":"new","routes":[{"title":"Route A","legs":[],"loopProfit":3}]},{"routes":[{"title":"Route B","legs":[]}]}),
    (lambda f:intel_scope(f,"scoutBoard"),"scoutBoard",{"state":"CURRENT","generatedAt":"old"},{"generatedAt":"new"},{"state":"STALE / UNVERIFIED"}),
    (lambda f:intel_scope(f,"scoutNearby"),"scoutNearby",{"state":"CURRENT","origin":"Canyon","originSource":"journal"},{"generatedAt":"new"},{"origin":"Elsewhere"}),
    (lambda f:intel_scope(f,"localIntel"),"localIntel",{"state":"JOURNAL OBSERVED","system":"Canyon","timestamp":"old"},{"timestamp":"new"},{"system":"Elsewhere"}),
    (logistics_scope,"logistics",{"state":"CURRENT","projects":[{"name":"A"}],"projectsOmitted":0,"showShip":True,"showCarrier":False,"remaining":10},{"remaining":9},{"projects":[{"name":"B"}]}),
    (lambda f:cargo_mining_scope(f,"cargo"),"cargo",{"used":10,"updatedAt":"old"},{"used":11,"updatedAt":"new"},{"lastObserved":True}),
    (lambda f:cargo_mining_scope(f,"miningSession"),"miningSession",{"status":"active","elapsedSeconds":10},{"elapsedSeconds":11},{"status":"ended"}),
    (backpack_scope,"cargo",{"mode":"FOOT","state":"CURRENT","total":10},{"total":11},{"state":"WAITING"}),
    (foot_mission_scope,"mission",{"mode":"FOOT","state":"CURRENT","total":10},{"total":11},{"state":"WAITING"}),
    (bounty_scope,"bounties",{"unclaimed":100,"controllingFaction":{"name":"A"}},{"unclaimed":200},{"controllingFaction":{"name":"B"}}),
]
for scope_fn,key,original,update,transition in scope_cases:
    original_frame={"schema":1,"connected":True,"currentSystem":"Canyon",key:original}
    scope=scope_fn(original_frame)
    assert scope is not None
    assert scope_fn({**original_frame,key:{**original,**update}})==scope,key
    assert scope_fn({**original_frame,key:{**original,**transition}})!=scope,key
# Real HTTP status and body remain unambiguously unavailable to all clients;
# the notification is scoped only to the state endpoint, not event authority.
import urllib.request,urllib.error
b=bridge();b.publish(append())
url=b.start()
try:
    def get_unavailable(endpoint):
        try:urllib.request.urlopen(url+endpoint,timeout=2)
        except urllib.error.HTTPError as exc:
            assert exc.code==503
            with exc:return json.load(exc)
        raise AssertionError("unavailable state unexpectedly returned HTTP 200")
    assert get_unavailable("/v1/state")["error"]=="standalone_journal_catchup"
    assert get_unavailable("/v1/events")["error"]=="standalone_state_unavailable"
finally:b.close()

# No dim/show calls for regular same-scope updates; an in-flight callback
# still cannot resurrect an instrument whose permission disappeared.
class Widget:
    def __init__(self):self.visible=True;self.opacity=[];self.shows=0
    def isVisible(self):return self.visible
    def setWindowOpacity(self,v):self.opacity.append(v)
    def hide(self):self.visible=False
    def show(self):self.visible=True;self.shows+=1
panel=MiningPanel.__new__(MiningPanel)
panel.widget=Widget();panel.page=SimpleNamespace(setVisible=lambda _:None)
panel.ghost=False;panel.base_opacity=1;panel._focus_opacity=1;panel.body=("same",);panel.presentation_allowed=True
panel.box=SimpleNamespace(current=lambda:{"connected":True,"presentationPanels":["own"]})
panel.begin_presentation(panel.box.current(),"own",False)
panel.finish_presentation("own",False,("same",),same_scope=True)
assert panel.widget.opacity==[] and panel.widget.shows==0 and panel.widget.isVisible()
panel.dim();panel.dim();assert panel.widget.opacity==[.2]
panel.box.current=lambda:{"connected":True,"presentationPanels":[]}
panel.finish_presentation("own",False,("same",),same_scope=True)
assert not panel.widget.isVisible()
# A quarantined panel is neither verified nor healthy; unaffected panels
# continue, but a stale/closed heartbeat still stops the renderer.
ok={"loaded":True,"pending":False,"visible":True,"verified":True}
fault={"loaded":False,"pending":False,"visible":False,"verified":False,"fault":True}
watch=HealthWatchdog(("own","target"),clock=now)
assert watch.lease.push(encode_health(1,{"own":ok,"target":ok})) and watch.status()=="running"
assert watch.lease.push(encode_health(2,{"own":ok,"target":fault})) and watch.status()=="degraded"
assert watch.lease.snapshot()["own"]["verified"] and not watch.lease.snapshot()["target"]["verified"]
try:encode_health(3,{"own":ok,"target":{**fault,"visible":True}})
except ValueError:pass
else:raise AssertionError("fault incorrectly advertised visible")
tick(2.1);assert watch.status()=="health_timeout"
print("Overlay stability: 80 rapid target transitions, isolated projection/encode faults, catch-up authority and identity fences, bounded presentation hold, hard invalidation, same-scope callback and degraded health passed.")
