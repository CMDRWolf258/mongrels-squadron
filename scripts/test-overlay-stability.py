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
for i in range(23):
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
for _ in range(23):
    tick(.2);assert box.push(paused) and gui.current()["presentationPaused"]
tick(.5);assert box.push(paused) and gui.current()==wire.OFFLINE
assert box.push(live) and gui.current()["connected"]
for stop in ("offline","invalid","eof","stale"):
    box,gui=reader();box.push(live);gui.current()
    if stop=="offline":box.push(offline)
    elif stop=="invalid":assert not box.push(b"bad\n")
    elif stop=="eof":box.close()
    else:tick(5.1)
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

# Full reader -> publication -> local HTTP -> renderer regression. Opening
# System Map (GuiFocus + Music) and rapid ShipTargeted entries use an actual
# append-only journal; pause at a partial line, not a mocked renderer target.
from tempfile import TemporaryDirectory
from datetime import timedelta
from journal_reader import JournalReader
from hud_website_feed import HudFeedWorker
from operations_view import project as dashboard_project
from command_deck_credentials import SavedCredentialCheck
from urllib.request import urlopen
from urllib.error import HTTPError
class Shadow:
    def reset(self,*args):pass
    def observe(self,*args):pass
    def snapshot(self):return {}

with TemporaryDirectory() as temp:
    root=Path(temp)
    path=root/("Journal."+datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S")+".01.log")
    def record(kind,*,at=None,**fields):
        return (json.dumps({"timestamp":(at or datetime.now(timezone.utc)).isoformat(),"event":kind,**fields})+"\n").encode()
    def add_bytes(data):
        with path.open("ab") as stream:stream.write(data)
    def status(focus):
        (root/"Status.json").write_text(json.dumps({"event":"Status","timestamp":datetime.now(timezone.utc).isoformat(),
            "Flags":(1<<24)|(1<<4),"Flags2":0,"GuiFocus":focus}),encoding="utf-8")
    add_bytes(record("Fileheader",gameversion="4.5.0.2",part=1)+record("LoadGame",Commander="Pilot",GameMode="Solo",Ship="Type8",ShipID=42)
        +record("Location",StarSystem="Canyon",SystemAddress=42,StarPos=[0,0,0]))
    status(0)
    jr=JournalReader(root,shadow_surveyor=Shadow())
    jr.poll()
    add_bytes(record("Cargo",Vessel="Ship",Count=0,Inventory=[]))
    b=HudBridge(port=0,clock=now)
    b.preferences_root=root
    requests=[]
    def fetch(*args,**kwargs):
        requests.append(1)
        return "ok",{"generatedAt":datetime.now(timezone.utc).isoformat(),"bgsIntelligence":[]}
    b.feed_worker=HudFeedWorker(root,fetcher=fetch,clock=now)
    url=b.start()
    try:
        def pub():
            snap=jr.poll()
            snap["hudCompatibilityReady"]=jr.reporting_evidence(snap,require_recent=False)
            b.publish(snap,surface_directory=root)
            return snap
        def unavailable():
            try:
                urlopen(url+"/v1/state",timeout=2)
            except HTTPError as exc:
                with exc:return exc.code,json.load(exc)
            raise AssertionError("Unqualified journal served live state")
        snap=pub()
        assert b.state is not None
        b.feed_worker.future.result(timeout=2)
        pub()
        assert len(requests)==1 and b.state["siteFeedStatus"]["ok"]
        scope=b.feed_worker.scope
        feed=b.feed_worker.feed
        deadline=b.feed_worker.next_at
        assert b.record_hud_receipt(b.session)
        for i in range(6):
            # A map focus change and a target scan may be interleaved with a
            # short write. Neither should invalidate unrelated read caches.
            status(6 if i%2==0 else 0)
            line=record("Music",MusicTrack="SystemMap" if i%2==0 else "Supercruise") if i%3==0 else record(
                "ShipTargeted",TargetLocked=True,Ship="CobraMkIII",ScanStage=i%3,PilotName="Contact")
            add_bytes(line[:-1])
            snap=pub()
            assert snap["liveAppendCatchup"] and b.state is None
            assert b.catchup_scope_locked() is not None
            assert unavailable()[1]["error"]=="standalone_journal_catchup"
            assert b.feed_worker.scope==scope and b.feed_worker.feed is feed and b.feed_worker.next_at==deadline
            assert not b.receipt_confirmed_locked() and b.route_authority is None and b.mining_authority is None
            view=dashboard_project(snap,{"journalCatchup":True,"connectionGaps":dict(b.connection_gaps)},age=0,bridge_open=True)
            tiles={r["label"]:r for r in view["services"]}
            assert tiles["HUD bridge"]["state"]=="Connected · data paused"
            assert tiles["Squadron feed"]["state"]=="Refresh paused"
            # Exercise the actual multi-poll interval that exceeded the old
            # two-second hold. Repeated incomplete publications cannot renew it.
            tick(2.4)
            pub()
            assert unavailable()[1]["error"]=="standalone_journal_catchup"
            assert b.feed_worker.scope==scope and b.feed_worker.feed is feed
            add_bytes(line[-1:])
            snap=pub()
            assert b.state is not None and b.state["siteFeedStatus"]["ok"]
            assert b.receipt_confirmed_locked() and b.feed_worker.feed is feed
            assert b.record_hud_receipt(b.session)
        assert len(requests)==1 and b.connection_gaps=={"qualified":6,"unavailable":0,"recovered":6}
        # Rapid full target scan bursts and map focus changes should not
        # generate even a pause when complete current records are available.
        for burst in range(10):
            status(6 if burst%2==0 else 0)
            add_bytes(b"".join(record("ShipTargeted",TargetLocked=bool(i%3),Ship="CobraMkIII",
                  ScanStage=i%4,PilotName=f"Contact {i}") for i in range(8)))
            pub()
            assert b.state is not None and b.feed_worker.feed is feed
        assert len(requests)==1 and b.connection_gaps=={"qualified":6,"unavailable":0,"recovered":6}
        # Real clock wait for a complete observation-only Music event.
        add_bytes(record("Music",at=datetime.now(timezone.utc)+timedelta(seconds=.6),MusicTrack="SystemMap"))
        snap=pub()
        assert snap["journalClock"]=="waiting" and snap["journalClockPresentationSafe"]
        assert unavailable()[1]["error"]=="standalone_journal_catchup"
        assert b.feed_worker.feed is feed and not b.receipt_confirmed_locked()
        time.sleep(.65)
        pub()
        assert b.state is not None and b.feed_worker.feed is feed
        # Reproduce the read/classification race deterministically on the
        # real HTTP handler. The journal completes after the state is read
        # but before a 503 reply. Do not misclassify that sampled catch-up
        # as a hard disconnect just because the next publication is ready.
        line=record("Music",MusicTrack="SystemMap")
        add_bytes(line[:-1])
        assert pub()["liveAppendCatchup"] and b.state is None
        session=b.session
        read=b.read_state
        def recover_after_sample(*args,**kwargs):
            result=read(*args,**kwargs)
            add_bytes(line[-1:])
            pub()
            assert b.state is not None and b.session==session
            return result
        with patch.object(b,"read_state",side_effect=recover_after_sample):
            assert unavailable()==(503,{"ok":False,"error":"standalone_journal_catchup","sessionId":session})
        with urlopen(url+"/v1/state",timeout=2) as reply:
            assert json.load(reply)["sessionId"]==session
        # Conversely, a genuine unavailable sample must not borrow a new
        # catch-up lease from a later valid publication, even in one session.
        b.publish(None,surface_directory=root)
        assert b.state is None and b.catchup_scope_locked() is None
        assert b.feed_worker.scope is None and b.feed_worker.feed is None and len(requests)==1
        line=record("Music",MusicTrack="Supercruise")
        def later_pause(*args,**kwargs):
            result=read(*args,**kwargs)
            pub()
            assert b.state is not None
            add_bytes(line[:-1])
            assert pub()["liveAppendCatchup"] and b.catchup_scope_locked() is not None
            return result
        with patch.object(b,"read_state",side_effect=later_pause):
            assert unavailable()==(503,{"ok":False,"error":"standalone_state_unavailable"})
        add_bytes(line[-1:]);pub()
        assert b.state is not None

        # Hold an HTTP error response at its real socket boundary. The
        # authority lock must already be free, and a separate state request
        # must complete even while this client has not received its response.
        from threading import Event, Thread
        from urllib.request import Request
        def blocked_error(request,path,code,expected_state,expected_error):
            entered,release=Event(),Event()
            handler=b.server.RequestHandlerClass
            send_response=handler.send_response
            replies=[]
            def delayed(self,status,*args,**kwargs):
                if self.path==path and status==code:
                    entered.set()
                    assert release.wait(5)
                return send_response(self,status,*args,**kwargs)
            def ask():
                try:
                    with urlopen(request,timeout=6) as reply:replies.append((reply.status,json.load(reply)))
                except HTTPError as exc:
                    with exc:replies.append((exc.code,json.load(exc)))
                except Exception as exc:
                    replies.append(exc)
            with patch.object(handler,"send_response",delayed):
                worker=Thread(target=ask,daemon=True)
                worker.start()
                try:
                    assert entered.wait(2)
                    assert b.lock.acquire(blocking=False), "HTTP error response held telemetry lock"
                    b.lock.release()
                    if expected_state:
                        with urlopen(url+"/v1/state",timeout=2) as reply:
                            assert json.load(reply)["sessionId"]==b.session
                    else:
                        assert unavailable()==(503,{"ok":False,"error":"standalone_state_unavailable"})
                finally:
                    release.set();worker.join(7)
                assert not worker.is_alive() and replies==[(code,{"ok":False,"error":expected_error})]
        path_events="/v1/events?after=invalid"
        blocked_error(url+path_events,path_events,400,True,"invalid_event_cursor")

        # Hard invalidation must clear read-only identity and do no new fetch.
        b.publish(None,surface_directory=root)
        assert b.state is None and b.feed_worker.scope is None and b.feed_worker.feed is None
        assert unavailable()[1]["error"]=="standalone_state_unavailable"
        # Check Raven's stale-state error without real credentials or commands.
        # It must not hold the authority lock during a response either.
        b.raven=SimpleNamespace(control=lambda _:fail(),close=lambda:None)
        path_raven="/v1/colonization/control"
        request=Request(url+path_raven,data=b"{}",headers={"Content-Type":"application/json","X-Mongrel-HUD-Raven-Action":"1"})
        blocked_error(request,path_raven,503,False,"standalone_state_unavailable")
        assert not b.receipt_confirmed_locked() and b.route_authority is None and b.mining_authority is None
    finally:b.close()

    # The Command Deck's local credential check also previously forgot the
    # owner on the first incomplete poll. A paused view is not verified, and
    # does not expose the feed; actual scope/token verification is unchanged.
    svc=SavedCredentialCheck(root,clock=now)
    try:
        svc.verified=((3,"Pilot"),"digest",now())
        svc.status="commander_matched"
        svc.feed={"private":"fixture"};svc.feed_at=now();svc.feed_status="feed_ready"
        assert svc.can_pause((3,"Pilot")) and not svc.can_pause((4,"Pilot"))
        assert not svc.can_pause((3,"Other"))
        view=svc.paused_view()
        assert not view["websiteVerified"] and view["feed"] is None
        assert svc.verified is not None and svc.feed is not None
        svc.poll(None)
        assert svc.verified is None and svc.feed is None
    finally:svc.close()
print("Connection lifecycle: real map/target journal append, sampled HTTP pause across publication races, nonblocking HTTP errors, no feed refetch, receipt/command fences, scoped website verification and hard invalidation passed.")

# Exercise the actual Advanced HUD polling loop's typed HTTP catch-up handling.
# A healthy 3-second-old observation must still provide passive presentation;
# an ordinary 503 must not. No navigation/event authority survives either gap.
# Site smoke runners intentionally do not install Tk. Compile the exact
# production methods and constants (same approach as HUD refinement tests)
# without constructing a desktop/window or loading optional OCR libraries.
import ast
import http.client
import urllib.request
import urllib.error
source=ROOT/"downloads/mongrel-hud/mongrel_hud.py"
tree=ast.parse(source.read_text(encoding="utf-8"))
constants={"POLL_SECONDS","SCOUT_PRESENTATION_GRACE"}
nodes=[node for node in tree.body if isinstance(node,ast.Assign)
       and any(isinstance(t,ast.Name) and t.id in constants for t in node.targets)]
nodes.extend(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in ("scout_transport_interrupted","scout_idle_wait","scout_desktop_status"))
nodes.extend(method for node in tree.body if isinstance(node,ast.ClassDef) and node.name=="MongrelHudApp"
             for method in node.body if isinstance(method,ast.FunctionDef) and method.name in ("poll_scout","_scout_display_catchup"))
scope={"time":time,"urllib":urllib,"http":http,"json":json}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),"exec"),scope)
session="fixture-session"
def poll_once(error,age):
    prior=SimpleNamespace(data={"sessionId":session},connected=True,error="")
    client=SimpleNamespace(lock=RLock(),snapshot=prior,navigation_arrival={"old":True},
        last_scout_success_monotonic=time.monotonic()-age,_scout_poll_count=lambda *_:None)
    client._scout_display_catchup=lambda exc:scope["_scout_display_catchup"](client,exc)
    def reject_state():raise error
    client._read_scout_state=reject_state
    with patch.object(time,"sleep",side_effect=StopIteration):
        try:scope["poll_scout"](client)
        except StopIteration:pass
    assert client.snapshot.connected is False and client.navigation_arrival=={}
    return client
def unavailable_error(code,session_id):
    return HTTPError("http://127.0.0.1/v1/state",503,"Unavailable",{},io.BytesIO(
        json.dumps({"ok":False,"error":code,"sessionId":session_id}).encode()))
c=poll_once(unavailable_error("standalone_journal_catchup",session),3)
assert c._presentation_pause_until>time.monotonic()
assert scope["scout_desktop_status"](False,c._scout_wait_kind,c._presentation_pause_until,time.monotonic())=="Scout: RECONNECTING"
assert poll_once(unavailable_error("standalone_journal_catchup",session),5.1)._presentation_pause_until is None
assert poll_once(unavailable_error("standalone_journal_catchup","different"),1)._presentation_pause_until is None
idle=poll_once(unavailable_error("standalone_state_unavailable",session),1)
assert idle._presentation_pause_until is None
assert scope["scout_desktop_status"](False,idle._scout_wait_kind,idle._presentation_pause_until,time.monotonic())=="Scout: WAITING FOR LIVE DATA"
assert poll_once(TimeoutError("test interruption"),3)._presentation_pause_until is not None
assert poll_once(TimeoutError("test expired"),5.1)._presentation_pause_until is None
assert poll_once(ConnectionRefusedError("test refusal"),1)._presentation_pause_until is None
invalid=poll_once(ValueError("test invalid frame"),1)
assert invalid._presentation_pause_until is None
assert scope["scout_desktop_status"](False,invalid._scout_wait_kind,invalid._presentation_pause_until,time.monotonic())=="Scout: DATA UNAVAILABLE · Check Scout"
print("Actual HUD state poll: short scoped pause and socket retry, strict telemetry disconnection, hard error and expiry passed.")
