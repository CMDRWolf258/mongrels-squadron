"""Read-only HUD snapshot and explicit development integration fixtures."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch
import importlib.util
import types

# Headless Linux site CI need not install Tk. The Windows qualification
# workflow separately exercises the real Tk backend.
try:
    import tkinter
    from tkinter import ttk, simpledialog, messagebox
except ModuleNotFoundError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    tk = types.ModuleType("tkinter")
    tk.ttk = types.SimpleNamespace()
    tk.simpledialog = types.SimpleNamespace(askstring=Mock())
    tk.messagebox = types.SimpleNamespace(showerror=Mock())
    tk.Menu = Mock()
    sys.modules["tkinter"] = tk

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "standalone" / "scout"))
from hud_dev_integration import capture_hud_snapshot, fetch_hud_comparison, HudDevelopmentComparison
from hud_dev_launcher import development_app_class, ExclusiveControllerServer, main
from http.server import BaseHTTPRequestHandler
from dev_bridge import Bridge

# Actual HUD class and snapshot contract, without constructor/worker/network I/O.
spec = importlib.util.spec_from_file_location("hud_integration_fixture", root / "downloads/mongrel-hud/mongrel_hud.py")
hud = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = hud
spec.loader.exec_module(hud)
app = hud.MongrelHudApp.__new__(hud.MongrelHudApp)
app.lock = threading.RLock()
stamp = datetime.now(timezone.utc).isoformat()
prod = {"sessionId":"fixture","commander":"Pilot","updatedAt":stamp,
        "system":{"name":"Diaba","secret":"not copied"},
        "ship":{"name":"Albatross","type":"Type8","shipId":8,"cargoCapacity":395},
        "cargo":{"used":30,"vessel":"Ship","updatedAt":stamp,"capacity":395,"free":365,"limpets":5,
                 "items":[{"key":"steel","count":25,"missionId":"not copied"}],"stolenItems":[]},
        "credentials":"not copied"}
app.snapshot = hud.ScoutSnapshot(prod, True)
app.last_scout_success = time.time()
copied = capture_hud_snapshot(app)
assert copied["system"] == {"name":"Diaba","address":None}
assert "credentials" not in copied and "items" not in copied["cargo"]
assert copied["cargo"]["comparisonTotals"] == {"drones":5,"steel":25}
copied["system"]["name"] = "Other"
assert prod["system"]["name"] == "Diaba"
assert capture_hud_snapshot(app, app.last_scout_success+6) == {}
app.snapshot.connected = False
assert capture_hud_snapshot(app) == {}
app.snapshot.connected = True
bridge = Bridge()
endpoint = bridge.start()
try:
    bridge.publish({"status":"observed","observation":{"commander":"Pilot","system":"Diaba",
                    "timestamp":stamp,"system_timestamp":stamp,"system_source":"Location"},
                    "inventory":{"ship":{"ShipName":"Albatross","type":"Type8","shipId":8,
                                 "CargoCapacity":395,"timestamp":stamp,"source":"Loadout"},
                                 "cargo":{"count":30,"timestamp":stamp,"source":"journal",
                                          "items":[{"name":"steel","count":25},{"name":"drones","count":5}]}}})
    result = fetch_hud_comparison(app, endpoint, bridge.token)
    assert result["productionSource"] == "hud_cached_edmc_snapshot"
    assert result["fields"]["cargoCount"]["status"] == "match"
    assert result["fields"]["cargoManifest"]["status"] == "match"
    assert result["fields"]["cargoFree"]["status"] == "match"
    assert result["historicalOnly"] and not result["reportingEnabled"]
    assert fetch_hud_comparison(app,endpoint,"x"*43)["status"] == "connection_or_contract_error"
    app.snapshot.connected = False
    assert fetch_hud_comparison(app,endpoint,bridge.token)["status"] == "production_unavailable"
    assert app.snapshot.data is prod
finally:
    bridge.close()

app.root = Mock()
factory = Mock()
factory.return_value.closed = False
panel = HudDevelopmentComparison(app, dialog_factory=factory)
with patch("tkinter.simpledialog.askstring", side_effect=["http://127.0.0.1:12345","x"*43]) as ask:
    panel.open()
    panel.open()
    assert ask.call_count == 2 and factory.call_count == 1
    assert ask.call_args.kwargs["show"] == "*"
    factory.return_value.window.lift.assert_called_once()
panel.close()
factory.return_value.close.assert_called_once()
assert panel.dialog is None
with patch("tkinter.simpledialog.askstring", return_value=None) as ask:
    panel.open()
    ask.assert_not_called()
panel = HudDevelopmentComparison(app, dialog_factory=factory)
with patch("tkinter.simpledialog.askstring", side_effect=["http://127.0.0.1:43857","x"*43]), patch("tkinter.messagebox.showerror") as error:
    panel.open()
    error.assert_called_once()
assert factory.call_count == 1

class Base:
    def refresh_ui(self):
        self.refreshes += 1
    def _set_update_status(self, **kwargs):
        self.update = kwargs

dev = development_app_class(SimpleNamespace(MongrelHudApp=Base))()
dev.root = Mock()
dev.refreshes = 0
with patch("hud_dev_launcher.tk.Menu") as menu:
    dev.refresh_ui()
    dev.refresh_ui()
    assert menu.call_count == 1 and dev.refreshes == 2
    dev.root.protocol.assert_called_once()
dev.check_for_update()
assert dev.update["error"] == "source_development_build"
dev.close_development()
assert dev.root is None and dev.development_panel.closed
# Occupied controller port fails before HUD construction or worker startup.
server = ExclusiveControllerServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
try:
    try:
        duplicate = ExclusiveControllerServer(server.server_address, BaseHTTPRequestHandler)
    except OSError:
        pass
    else:
        duplicate.server_close()
        raise AssertionError("Second development controller bound the same port")
    fake_hud = SimpleNamespace(CONTROLLER_HOST="127.0.0.1", CONTROLLER_PORT=server.server_port,
                               MongrelHudApp=Mock())
    with patch.dict(sys.modules, {"mongrel_hud":fake_hud}), patch.object(sys, "argv",
            ["hud_dev_launcher.py","--enable-development-comparison"]):
        try:
            main()
        except SystemExit as exc:
            assert "exit the normal HUD first" in str(exc)
        else:
            raise AssertionError("Launcher accepted an occupied controller port")
    fake_hud.MongrelHudApp.assert_not_called()
finally:
    server.server_close()
print("HUD development snapshot isolation, loopback comparison and explicit desktop menu fixtures passed")


# Independent exploration read works with EDMC disconnected; scope and
# publication guards remove old details rather than leaving stale rows.
from surveyor_view import fetch_surveyor, surveyor_view, presentation
from exploration_diagnostics import COUNTS
from datetime import timedelta
from unittest.mock import patch
bridge=Bridge()
endpoint=bridge.start()
try:
    current=datetime.now(timezone.utc)
    stamp=current.isoformat()
    context={"name":"Diaba","address":"123"}
    survey={"status":"observed","accepted":1,"eventCounts":{**dict.fromkeys(COUNTS,0),"arrivals":1},
            "systemContext":context,"systemDetail":{**context,"lastObservedAt":stamp,
              "bodies":[{"bodyId":"2","systemAddress":"123","name":"Diaba 2","currentValue":100}],
              "bodyCountTruncated":0,"knownBodies":1}}
    sample={"status":"observed","observation":{"commander":"Pilot","system":"Diaba","timestamp":stamp,
              "system_timestamp":stamp,"system_source":"Location"},
            "navigationObservation":{"system":{**context,"source":"Location","observedAt":stamp}},
            "shadowSurveyor":survey}
    bridge.publish(sample)
    with patch("hud_comparison.read_json",wraps=__import__("hud_comparison").read_json) as read:
        result=fetch_surveyor(endpoint,bridge.token)
        assert result["status"]=="historical_ready"
        assert read.call_count==1 and read.call_args.args[1]=="/dev/v1/state"
    assert result["survey"]["systemDetail"]["name"]=="Diaba"
    assert any(row[0]=="Diaba 2" for row in presentation(result)["System"])
    assert fetch_surveyor(endpoint,"x"*43)["status"]=="connection_unavailable"
    raw={**bridge._state,"lastPublishedAt":stamp}
    assert surveyor_view(raw,current+timedelta(seconds=6))["status"]=="stale_publication"
    assert surveyor_view({**raw,"recovering":True},current)["survey"] is None
    assert surveyor_view({**raw,"shutdownObserved":True},current)["survey"] is None
    assert surveyor_view({**raw,"system":"Other"},current)["survey"]["systemDetail"] is None
    assert surveyor_view({**raw,"reportingEnabled":True},current)["status"]=="invalid_contract"
    assert all(not rows for rows in presentation({"status":"stale_publication"}).values())
finally:
    bridge.close()

factory=Mock()
factory.return_value.closed=False
panel=HudDevelopmentComparison(app,surveyor_factory=factory)
with patch("tkinter.simpledialog.askstring",side_effect=["http://127.0.0.1:12345","x"*43]) as ask:
    panel.open_surveyor()
    panel.open_surveyor()
    assert ask.call_count==2 and factory.call_count==1
    assert ask.call_args.kwargs["show"]=="*"
    factory.return_value.window.lift.assert_called_once()
panel.close()
factory.return_value.close.assert_called_once()
assert panel.surveyor is None
print("Standalone-only Surveyor read and development HUD menu fixtures passed")


# Existing paired-device guard is reused by the source-only controller adapter.
from surveyor_controller import ControllerSurveyor, add_controller_link, development_handler, PAGE, API
from surveyor_view import unavailable
from http.server import ThreadingHTTPServer
import http.client
import json
clock=[100.0]
fetch=Mock(return_value=unavailable("reader_not_ready"))
service=ControllerSurveyor(fetcher=fetch,clock=lambda:clock[0])
app.authorized_controller_token=lambda token:token=="paired"
app.controller_html=add_controller_link("<html><body>Existing controller</body></html>")
assert PAGE in app.controller_html
server=ThreadingHTTPServer(("127.0.0.1",0),development_handler(hud.make_handler(app),service))
thread=threading.Thread(target=server.serve_forever,daemon=True)
thread.start()
def request(path,method="GET",paired=False,headers=None):
    c=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
    try:
        h=dict(headers or {})
        if paired:
            h["Cookie"]="mongrel_hud=paired"
        c.request(method,path,headers=h)
        res=c.getresponse()
        return res.status,res.read(),dict(res.getheaders())
    finally:
        c.close()
try:
    assert request(API)[0]==401
    assert request(API,paired=True,headers={"Origin":"http://other.invalid"})[0]==403
    assert request(API+"?x=1",paired=True)[0]==403
    assert request(API,"POST",paired=True)[0]==405
    assert request(API,"DELETE",paired=True)[0]==405
    assert json.loads(request(API,paired=True)[1])["status"]=="disabled"
    fetch.assert_not_called()
    service.connect("http://127.0.0.1:12345","x"*43)
    status,raw,headers=request(API,paired=True)
    assert status==200 and json.loads(raw)["status"]=="reader_not_ready"
    assert b"x"*43 not in raw and b"12345" not in raw
    assert headers["Cache-Control"]=="no-store"
    assert json.loads(request(API,paired=True)[1])["status"]=="rate_limited"
    fetch.assert_called_once_with("http://127.0.0.1:12345","x"*43)
    status,raw,headers=request(PAGE)
    assert status==200 and b"Development Surveyor" not in raw[:10] and b"/dev/api/surveyor" in raw
    assert b"x"*43 not in raw and "Content-Security-Policy" in headers
    assert b"Existing controller" in request("/")[1]
    service.disconnect()
    assert json.loads(request(API,paired=True)[1])["status"]=="disabled"
    service.connect("http://127.0.0.1:12345","x"*43)
    fetch.side_effect=lambda *args:(service.disconnect() or unavailable("reader_not_ready"))
    assert service.read()["status"]=="disabled"
finally:
    service.close()
    server.shutdown()
    server.server_close()
    thread.join(3)
print("Development Surveyor paired read-only controller and revocation fixtures passed")


# Source selection is explicit, no fallback after a failure, bounded
# local polling and a race-safe EDMC command guard.
from surveyor_overlay import OverlaySource,SourceConflict,compact_rows,PANELS
from concurrent.futures import Future
clock=[100.0]
worker=Mock()
future=Future()
worker.submit.return_value=future
overlay=OverlaySource(clock=lambda:clock[0],worker=worker)
command=Mock(return_value={"ok":True})
assert overlay.production_command(command,"start")=={"ok":True}
overlay.tick()
worker.submit.assert_not_called()
overlay.select("http://127.0.0.1:12345","x"*43)
try:
    overlay.production_command(command,"end")
    raise AssertionError("EDMC command allowed in standalone mode")
except SourceConflict:
    pass
assert command.call_count==1
overlay.tick()
overlay.tick()
worker.submit.assert_called_once()
future.set_result(unavailable("reader_not_ready"))
overlay.tick()
assert overlay.view()["status"]=="reader_not_ready"
assert overlay.active
clock[0]+=6
assert overlay.view()["status"]=="stale_publication"
assert "unavailable" in compact_rows("surveyor",overlay.view())[0][0].lower()
assert compact_rows("surveyor_alert",overlay.view())[0][0]=="Live discovery alerts unavailable"
overlay.disable()
assert overlay.production_command(command,"end")=={"ok":True}
def in_flight():
    try:
        overlay.select("http://127.0.0.1:12345","x"*43)
        raise AssertionError("Source switched while EDMC command in flight")
    except SourceConflict:
        return "blocked"
assert overlay.production_command(in_flight)=="blocked"
overlay.close()
assert not overlay.active
worker.shutdown.assert_called_once_with(wait=False,cancel_futures=True)

# Actual source-only HUD subclass routing; no production data or mutation
# is invoked when overlay source is selected.
class OverlayBase:
    def __init__(self):
        self.original_render=Mock()
        self.original_command=Mock(return_value={"ok":True})
    def _render_panel_canvas(self,*args):
        return self.original_render(*args)
    def surveyor_control(self,*args):
        return self.original_command(*args)
dev=development_app_class(SimpleNamespace(MongrelHudApp=OverlayBase,HudRequestError=hud.HudRequestError))()
try:
    canvas=Mock()
    dev._render_panel_canvas("surveyor",canvas,1,False)
    dev.original_render.assert_called_once()
    dev.development_overlay.select("http://127.0.0.1:12345","x"*43)
    with patch("hud_dev_launcher.render_overlay") as render:
        for panel_id in PANELS:
            dev._render_panel_canvas(panel_id,canvas,1,False)
        assert render.call_count==len(PANELS)
    assert dev.original_render.call_count==1
    try:
        dev.surveyor_control("start")
        raise AssertionError("Legacy control forwarded")
    except hud.HudRequestError as exc:
        assert exc.status==409 and exc.error_code=="development_source_read_only"
    dev.original_command.assert_not_called()
    dev.development_overlay.disable()
    assert dev.surveyor_control("start")=={"ok":True}
    dev.original_command.assert_called_once()
finally:
    dev.development_overlay.close()
print("Development overlay source isolation and command ownership safeguards passed")


# PC command window pins the selected source, rejects legacy dispatch and
# requires a fresh permit with explicit confirmation.
from expedition_command_ui import CommandSession
from expedition_command_client import prepare as prepare_command,execute as execute_command
source=OverlaySource(worker=Mock())
source.select("http://127.0.0.1:12345","x"*43)
lease,endpoint=source.begin_command()
assert endpoint=="http://127.0.0.1:12345"
for operation in (source.disable,lambda:source.select(endpoint,"y"*43),source.begin_command):
    try:
        operation()
        raise AssertionError("Source switched during command lease")
    except SourceConflict:
        pass
source.end_command(object())
assert source.command_lease is lease
source.end_command(lease)
source.disable()
source.close()
clock=[100.]
worker=Mock()
future=Future()
worker.submit.return_value=future
session=CommandSession(endpoint,"z"*43,clock=lambda:clock[0],worker=worker)
assert not session.confirm()
assert session.request("start") and not session.request("end")
assert not session.close()
future.set_result({"status":"prepared","action":"start","permit":"p"*43,"expiresInSeconds":20,
                   "commander":"Pilot","system":"Diaba"})
preview=session.poll()
assert preview["status"]=="prepared" and "permit" not in preview
assert session.confirm() and not session.confirm()
assert not session.close()
done=Future()
session.future=done
done.set_result({"status":"unknown"})
assert session.poll()["status"]=="unknown" and not session.request("start") and not session.close()
assert session.acknowledge()
assert session.close() and session.token is None
# Command result contract never treats a malformed success as confirmed.
with patch("expedition_command_client.post",return_value=(200,{"ok":True,"action":"start"})):
    assert execute_command(endpoint,"z"*43,{"permit":"p"*43,"action":"start"})["status"]=="unknown"
with patch("expedition_command_client.post",return_value=(200,{"ok":True,"status":"executed_local_development",
        "action":"start","historicalOnly":True,"reportingEnabled":False})):
    assert execute_command(endpoint,"z"*43,{"permit":"p"*43,"action":"start"})["status"]=="executed"
print("PC command dialog source lease and explicit confirmation fixtures passed")


# Idle Status.json is display-only after 30 seconds, never route authority.
from datetime import timedelta
from hud_observation import dashboard_projection,ship_display
now=datetime.now(timezone.utc)
old=(now-timedelta(seconds=60)).isoformat()
load=(now-timedelta(seconds=120)).isoformat()
snapshot={"dashboard":{"status":"observed","timestamp":old,"Flags":(1<<24)|(1<<3),
                       "Flags2":0,"cargo":12,"fuel":{"FuelMain":10,"FuelReservoir":0.5},"pips":[2,2,2]},
          "hudObservation":{"loadAt":load,"dashboardInvalidatedAt":load},
          "inventory":{"ship":{"source":"Loadout","timestamp":load}}}
ship={"shipId":8,"cargoCapacity":30,"fuelCapacity":32,"fuelReserveCapacity":1,"unladenMass":100}
assert dashboard_projection(snapshot,dict(ship),None,now) is None
display=ship_display(snapshot,ship,None,now)
assert display["lastObserved"] and display["cargo"]==12 and display["currentMass"]==122.5
assert display["shieldsUp"] and display["pips"]==[2,2,2]
idle=ship_display(snapshot,ship,None,now+timedelta(hours=5))
assert idle["cargo"]==12 and idle["currentMass"]==122.5 and idle["lastObserved"]
assert dashboard_projection(snapshot,dict(ship),None,now+timedelta(hours=5)) is None
snapshot["hudObservation"]["dashboardInvalidatedAt"]=now.isoformat()
assert ship_display(snapshot,ship,None,now) is None
state={"source":"standalone-scout-hud-compatibility","ship":ship,"status":None,"shipDisplay":display}
app.snapshot=hud.ScoutSnapshot(state,True)
own,status,note=app.own_ship_display(state)
assert own["currentMass"]==122.5 and status["cargo"]==12 and note=="LAST OBSERVED"
assert state["status"] is None and "currentMass" not in state["ship"]
app.snapshot.connected=False
own,status,note=app.own_ship_display(state)
assert "currentMass" not in own and "cargo" not in status and note=="TELEMETRY UNAVAILABLE"
print("Idle standalone HUD telemetry display, scope invalidation and authority isolation passed")


# Frontier can emit Cargo as 0.000000 or another integral JSON float.
from journal_reader import status_snapshot
from tempfile import TemporaryDirectory
import json
with TemporaryDirectory() as temp:
    folder=Path(temp)
    for value,expected in ((0.0,0),(12.0,12),(12.5,None),(True,None),(-1,None)):
        (folder/"Status.json").write_text(json.dumps({"event":"Status","timestamp":old,
            "Flags":(1<<24)|(1<<3),"Cargo":value}))
        assert status_snapshot(folder)["cargo"]==expected
snapshot["hudObservation"]["dashboardInvalidatedAt"]=load
snapshot["inventory"]["ship"]["jumpModel"]={"optimalMass":1000,"maxFuelPerJump":5,
    "ratingConstant":12,"powerConstant":2,"guardianBoost":0}
display=ship_display(snapshot,ship,None,now)
assert display["currentMass"]==122.5 and display["currentJumpRange"]>0
assert dashboard_projection(snapshot,dict(ship),None,now) is None
snapshot["dashboard"]["cargo"]=None
assert ship_display(snapshot,ship,None,now).get("currentMass") is None
manifest={"used":12,"updatedAt":load}
display=ship_display(snapshot,ship,manifest,now)
assert display["cargo"]==12 and display["currentJumpRange"]>0
state["shipDisplay"]=display
app.snapshot=hud.ScoutSnapshot(state,True)
own,status,note=app.own_ship_display(state)
assert own["currentJumpRange"]==display["currentJumpRange"] and note=="LAST OBSERVED"
assert "currentJumpRange" not in state["ship"]
print("Integral JSON float cargo, display-only jump calculation and quiet idle overlay passed")

# Feed the same current observation through the actual compatibility bridge,
# Command Deck and the HUD's detached controller presentation.
from copy import deepcopy
from hud_bridge import project_state
from command_deck_model import frame
when=datetime.now(timezone.utc)
iso=when.isoformat()
observed=deepcopy(snapshot)
observed.update(status="observed",unread=False,hudCompatibilityReady=True,
    observation={"commander":"Pilot","system":"Diaba","timestamp":iso},
    navigationObservation={"system":{"source":"FSDJump","name":"Diaba","address":"123",
        "coordinates":[1,2,3],"observedAt":iso}})
observed["hudObservation"].update(loadAt=iso,dashboardInvalidatedAt=iso)
observed["inventory"]["ship"].update(source="Loadout",timestamp=iso,shipId=8,
    UnladenMass=100,CargoCapacity=30,FuelCapacity={"Main":32,"Reserve":1},MaxJumpRange=25.62)
observed["inventory"]["cargo"]={"count":0,"items":[],"timestamp":iso,"source":"journal"}
observed["dashboard"].update(timestamp=iso,cargo=0)
publication=project_state(observed,"telemetry-parity")
assert publication is not None and publication["shipDisplay"]["cargo"]==0
app.snapshot=hud.ScoutSnapshot(publication,True)
local=frame(observed,None,age=1)["telemetry"]
bridged=frame(observed,publication,age=1,bridge_open=True)["telemetry"]
display=app.controller_ship_display(publication)
for key in ("currentMass","currentJumpRange","shieldsUp"):
    assert local[key]==bridged[key]==display["ship"][key],key
for key in ("fuelMain","fuelReserve","cargo","pips"):
    assert local[key]==bridged[key]==display["status"][key],key
assert local["currentMass"]==110.5
assert local["cargo"]==0
assert local["currentJumpRange"]>0
before=deepcopy(publication)
app.snapshot.connected=False
display=app.controller_ship_display(publication)
assert display["ship"]["currentMass"] is None and display["status"]["cargo"] is None
assert publication==before
print("Cross-component ship telemetry parity, zero cargo and disconnected presentation passed")

# Real local HTTP endpoint: qualified journal compatibility publication,
# positive-field demand access, header/origin checks and stale scope rejection.
from hud_bridge import HudBridge
from personal_bookmarks import BookmarkStore
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import json
with TemporaryDirectory() as temp:
    directory=Path(temp)
    now=time.monotonic()
    bridge=HudBridge(port=0,preferences_root=directory,clock=lambda:now)
    url=bridge.start()
    try:
        # This real compatibility fixture carries an epoch and a fresh named
        # commander. Explicitly create the native library record, then query it.
        obs=deepcopy(observed)
        obs["observation"].update(system_timestamp=iso,system_source="FSDJump")
        obs["hudObservation"].update(epoch="bookmark-fixture",latest=0,events=[])
        row=BookmarkStore(directory,"Pilot").save({"system":"Diaba","body":"","name":"Private fixture note",
            "category":"General","notes":"DO NOT INCLUDE IN TELEMETRY","favorite":False})
        bridge.publish(obs,surface_directory=directory)
        with urlopen(url+"/v1/state",timeout=3) as response:published=json.load(response)
        assert "personalBookmarksV1" in published["supportedCapabilities"]
        assert "squadBookmarksV1" in published["supportedCapabilities"]
        assert "DO NOT INCLUDE" not in json.dumps(published)
        token=published["personalBookmarkScope"]
        body={"action":"list","scope":token,"query":"","page":0,"kind":"","favorites":False}
        def request_bookmarks(body,headers):
            with urlopen(Request(url+"/v1/personal-bookmarks",data=json.dumps(body).encode(),
                                  headers={"Content-Type":"application/json",**headers}),timeout=3) as reply:
                return json.load(reply)
        for headers in ({},{"X-Mongrel-HUD-Bookmarks":"1","Origin":"https://example.invalid"}):
            try:request_bookmarks(body,headers)
            except HTTPError as exc:assert exc.code==403
            else:raise AssertionError("Missing local-client guard")
        headers={"X-Mongrel-HUD-Bookmarks":"1"}
        result=request_bookmarks(body,headers)
        assert result["ok"] and result["rows"][0]["id"]==row["id"]
        from squad_bookmark_controller import SquadBookmarkController
        from test_standalone_scout_squad_bookmark_controller import WebFixture, Credentials
        web=WebFixture()
        bridge.squad_bookmarks=SquadBookmarkController(directory,transport=web,credential_factory=Credentials)
        squad_body={"action":"list","scope":token,"query":"","category":"","kind":"","cursor":""}
        def request_squad(headers):
            with urlopen(Request(url+"/v1/squad-bookmarks",data=json.dumps(squad_body).encode(),
                                 headers={"Content-Type":"application/json",**headers}),timeout=3) as reply:
                return json.load(reply)
        squad_headers={"X-Mongrel-HUD-Squad-Bookmarks":"1"}
        for bad in ({},{**squad_headers,"Origin":"https://example.invalid"}):
            try:request_squad(bad)
            except HTTPError as exc:assert exc.code==403
            else:raise AssertionError("Missing squad local-client guard")
        assert not web.calls
        result=request_squad(squad_headers);assert result["ok"] and "ownerId" not in result
        # A slow website lookup must not delay the real state endpoint.
        entered=threading.Event();release=threading.Event();out=[]
        web.hook=lambda:(entered.set(),release.wait(2))
        worker=threading.Thread(target=lambda:out.append(request_squad(squad_headers)))
        worker.start();assert entered.wait(1)
        with urlopen(url+"/v1/state",timeout=1) as reply:assert json.load(reply)["personalBookmarkScope"]==token
        now+=6;release.set();worker.join(3)
        assert out and not out[0]["ok"]
        assert not request_bookmarks(body,headers)["ok"]
        bridge.publish(obs,surface_directory=directory)
        assert not request_bookmarks(body,headers)["ok"]
        with urlopen(url+"/v1/state",timeout=3) as response:assert json.load(response)["personalBookmarkScope"]!=token
        bridge.publish(None,surface_directory=directory)
        assert not request_bookmarks(body,headers)["ok"]
    finally:bridge.close()
print("Bookmark bridge real local HTTP, private state projection and publication lease passed")


# On-foot Status.json readings only inside a fresh and consistent on-foot
# context. A valid zero is distinct from an absent or malformed reading.
with TemporaryDirectory() as temp:
    folder=Path(temp)
    now=datetime.now(timezone.utc)
    when=(now-timedelta(seconds=2)).isoformat()
    start=(now-timedelta(seconds=60)).isoformat()
    raw={"event":"Status","timestamp":when,"Flags":(1<<21)|(1<<22),
         "Flags2":1|(1<<4)|(1<<6)|(1<<8)|(1<<15),
         "Oxygen":0.35,"Health":0,"Temperature":282.5,"Gravity":0.15,
         "SelectedWeapon":"Test Carbine","BodyName":"Diaba 1","Latitude":1.5,"Longitude":-2.5}
    def read_foot(overrides=None,remove=()):
        data={**raw,**(overrides or {})}
        for key in remove:data.pop(key,None)
        (folder/"Status.json").write_text(json.dumps(data))
        dash=status_snapshot(folder)
        snap={"dashboard":dash,"hudObservation":{"loadAt":start,"dashboardInvalidatedAt":start}}
        return dash,dashboard_projection(snap,{},None,now),snap
    dash,view,snap=read_foot()
    foot=view["onFootStatus"]
    assert foot=={"oxygen":.35,"health":0,"temperatureKelvin":282.5,"gravityG":.15,
        "selectedWeapon":"Test Carbine","lowOxygen":True,"lowHealth":False,
        "cold":True,"hot":False,"veryCold":False,"veryHot":False,"aimDownSight":False,"breathableAtmosphere":False}
    assert view["onFoot"] and view["inDanger"] and "fuelMain" not in view
    assert dash["onFootStatus"]==foot
    assert dashboard_projection(snap,{},None,now+timedelta(seconds=31)) is None
    snap["hudObservation"]["dashboardInvalidatedAt"]=now.isoformat()
    assert dashboard_projection(snap,{},None,now) is None
    dash,view,_=read_foot({"Oxygen":True,"Health":1.01,"Temperature":-1,"Gravity":float("nan"),
                            "SelectedWeapon":"bad\nweapon"})
    assert not set(("oxygen","health","temperatureKelvin","gravityG","selectedWeapon"))&set(view["onFootStatus"])
    dash,view,_=read_foot(remove=("Oxygen","Health","Temperature","Gravity","SelectedWeapon"))
    assert not set(("oxygen","health","temperatureKelvin","gravityG","selectedWeapon"))&set(view["onFootStatus"])
    for overrides in ({"Flags2":0},{"Flags":1<<24},{"Flags":1<<26},{"Flags2":1|2},{"Flags2":1|(1<<12)},{"Flags2":False}):
        dash,view,_=read_foot(overrides)
        assert "onFootStatus" not in dash and "onFootStatus" not in view
    # The docked bit may describe the parked ship; it is not proof of a
    # player being aboard when Flags2 explicitly says on foot.
    dash,view,_=read_foot({"Flags":1,"Flags2":1|(1<<3)|(1<<13)|(1<<16)})
    assert view["onFootStatus"]["breathableAtmosphere"] is True
    assert view["onFootStatus"]["lowOxygen"] is False
    dash,view,snap=read_foot()
    snap["dashboard"]["onFootStatus"]["health"]=4
    assert "health" not in dashboard_projection(snap,{},None,now)["onFootStatus"]
    # Actual compatibility view carries the current display readings;
    # existing website ship reporting remains ineligible while disembarked.
    from ship_link import payload as ship_payload
    from dev_bridge import project
    current=deepcopy(observed)
    current["observation"]["timestamp"]=when
    current["hudObservation"].update(loadAt=start,dashboardInvalidatedAt=start)
    current["dashboard"]=read_foot()[0]
    local_foot=project_state(current,"foot-parity")
    assert local_foot["status"]["onFootStatus"]==foot
    assert ship_payload(current,"Pilot",now) is None
    assert "onFootStatus" not in json.dumps(project(current))
    # Selected membership is independent of the saved/owned collection.
    from personal_equipment import PersonalEquipment
    gear=PersonalEquipment();suit_id=2**53+19;loadout_id=2**53+23;weapon_id=2**53+21
    def gear_event(offset,kind,**fields):
        gear.observe({"timestamp":(now-timedelta(seconds=60-offset)).isoformat(),"event":kind,**fields},"Wolf")
    gear_event(0,"LoadGame",Commander="Wolf")
    weapon={"SuitModuleID":weapon_id,"ModuleName":"wpn_s_pistol_kinetic_sauto","Class":2,"WeaponMods":["weapon_handling"],"SlotName":"SecondaryWeapon"}
    selected={"SuitID":suit_id,"LoadoutID":loadout_id,"LoadoutName":"Settlement operations",
              "SuitName":"utilitysuit_class3","SuitMods":["suit_improvedradar"],"Modules":[weapon]}
    gear_event(1,"SwitchSuitLoadout",**selected)
    fitted=gear.active_loadout()
    assert fitted["suit"]["grade"]==3 and fitted["weapons"][0]["slot"]=="Secondary"
    assert fitted["suit"]["mods"] and fitted["weapons"][0]["mods"]
    assert all(str(i) not in json.dumps(fitted) for i in (suit_id,loadout_id,weapon_id))
    gear_event(2,"CreateSuitLoadout",**{**selected,"LoadoutID":loadout_id+1,"LoadoutName":"Other"})
    assert gear.active_loadout()["name"]=="Settlement operations"
    gear_event(3,"RenameSuitLoadout",LoadoutID=loadout_id,SuitID=suit_id,LoadoutName="Mining")
    assert gear.active_loadout()["name"]=="Mining"
    gear_event(4,"LoadoutRemoveModule",LoadoutID=loadout_id+1,SuitID=suit_id,**weapon)
    assert gear.active_loadout()["weapons"]
    gear_event(5,"LoadoutRemoveModule",LoadoutID=loadout_id,SuitID=suit_id,**weapon)
    assert gear.active_loadout()["weapons"]==[]
    gear_event(6,"LoadoutEquipModule",LoadoutID=loadout_id,SuitID=suit_id,
               **{**weapon,"SuitModuleID":weapon_id+1,"WeaponMods":None})
    assert gear.active_loadout()["weapons"][0]["mods"] is None
    current["activeFootLoadout"]={**gear.active_loadout(),"privateId":suit_id}
    assert project_state(current,"foot-parity")["footEquipment"]==gear.active_loadout()
    assert "footEquipment" not in json.dumps(project(current)) and "activeFootLoadout" not in json.dumps(project(current))
    for invalid in ("2000-01-01T00:00:00Z",(now+timedelta(minutes=1)).isoformat()):
        assert project_state({**current,"activeFootLoadout":{**gear.active_loadout(),"observedAt":invalid}},"foot-parity")["footEquipment"] is None
    gear_event(7,"SellWeapon",SuitModuleID=weapon_id+1)
    assert gear.active_loadout() is None
    gear_event(8,"SuitLoadout",**selected);assert gear.active_loadout()
    gear_event(9,"LoadoutEquipModule",**weapon);assert gear.active_loadout() is None
    gear_event(10,"SuitLoadout",**{**selected,"Modules":[weapon,weapon]});assert gear.active_loadout() is None
    gear_event(11,"SuitLoadout",**selected);assert gear.active_loadout()
    gear_event(12,"Died");assert gear.active_loadout() is None
    gear_event(13,"SuitLoadout",**selected);assert gear.active_loadout()
    gear.invalidate_continuity();assert gear.active_loadout() is None
    gear_event(14,"SuitLoadout",**selected);assert gear.active_loadout()
    gear_event(15,"LoadGame",Commander="Wolf");assert gear.active_loadout() is None
    gear_event(16,"SuitLoadout",**selected);assert gear.active_loadout()
    gear_event(17,"DeleteSuitLoadout",LoadoutID=loadout_id,SuitID=suit_id);assert gear.active_loadout() is None
    # Exercise the actual journal reader, including replay and shutdown.
    from journal_reader import JournalReader
    with TemporaryDirectory() as journal_tmp:
        journal_root=Path(journal_tmp)
        epoch=now-timedelta(seconds=20)
        journal=journal_root/("Journal."+epoch.strftime("%Y-%m-%dT%H%M%S")+".01.log")
        def append_foot(sec,kind,**fields):
            with journal.open("a",encoding="utf-8") as stream:
                stream.write(json.dumps({"timestamp":(epoch+timedelta(seconds=sec)).isoformat(),"event":kind,**fields})+"\n")
        append_foot(0,"Fileheader",gameversion="4.5.0.2",part=1)
        append_foot(1,"LoadGame",Commander="Wolf",GameMode="Solo",Ship="Type8",ShipID=42)
        append_foot(2,"Location",StarSystem="Diaba",SystemAddress=12,StarPos=[0,0,0])
        append_foot(3,"SuitLoadout",**selected)
        reader=JournalReader(journal_root)
        replay=reader.poll()["activeFootLoadout"]
        assert replay["name"]=="Settlement operations" and replay["weapons"][0]["slot"]=="Secondary"
        assert JournalReader(journal_root).poll()["activeFootLoadout"]==replay
        append_foot(3,"MissionAccepted",MissionID=987654321234,Name="Mission_Collect",LocalisedName="Recover building schematic",
                    DestinationSystem="Diaba",DestinationSettlement="Fixture research settlement")
        append_foot(3,"MissionAccepted",MissionID=987654321235,Name="Mission_Delivery",LocalisedName="Other mission",DestinationStation="Port")
        append_foot(3,"Missions",Active=[{"MissionID":987654321234},{"MissionID":987654321235}])
        # Current backpack is independently verified; locker-only quantities
        # and mission IDs never cross the regular compatibility projection.
        empty={"Components":[],"Items":[],"Data":[],"Consumables":[]}
        append_foot(4,"ShipLocker",**{**empty,"Components":[{"Name":"graphene","Count":345},
             {"Name":"lockerprivate","Name_Localised":"Private locker row","Count":99}]})
        append_foot(5,"Backpack",**{**empty,"Components":[{"Name":"graphene","Count":2}],
             "Items":[{"Name":"buildingschematic","Count":1,"MissionID":987654321234}],
             "Data":[{"Name":"accidentlogs","Count":3}],"Consumables":[{"Name":"energycell","Count":4}]})
        mission_snapshot=reader.poll();inventory=mission_snapshot["odysseyInventory"]
        assert inventory["backpack"]["status"]=="ready"
        foot_missions=mission_snapshot["footMissions"]
        assert foot_missions["activeCount"]==1 and foot_missions["otherCount"]==1 and foot_missions["fullBoard"]
        assert foot_missions["rows"][0]["taggedCarried"]==1 and foot_missions["rows"][0]["destinationSettlement"]=="Fixture research settlement"
        assert "987654321234" not in json.dumps(foot_missions)
        current["footMissions"]=foot_missions
        assert "footMissions" not in json.dumps(project(current))
        current["odysseyInventory"]=inventory
        backpack=project_state(current,"foot-parity")["footBackpack"]
        assert backpack["totals"]==[
            {"category":"asset","count":2,"missionCount":0},{"category":"good","count":1,"missionCount":1},
            {"category":"data","count":3,"missionCount":0},{"category":"consumable","count":4,"missionCount":0}]
        assert backpack["items"][0]["name"]=="Building Schematic"
        assert all(not token in json.dumps(backpack) for token in ("Private locker row","987654321234","locker","MissionID"))
        assert "footBackpack" not in json.dumps(project(current)) and "odysseyInventory" not in json.dumps(project(current))
        assert "odysseyInventory" not in project_state(current,"foot-parity")
        foot_compat=project_state(current,"foot-parity")["footMissions"]
        assert foot_compat["rows"][0]["taggedCarried"]==1
        bad={**current,"footMissions":{**foot_missions,"privateId":987654321234,"rows":[{**foot_missions["rows"][0],"id":987654321234}]}}
        assert "987654321234" not in json.dumps(project_state(bad,"foot-parity")["footMissions"])
        assert "taggedCarried" not in project_state({**current,"odysseyInventory":None},"foot-parity")["footMissions"]["rows"][0]
        assert "footMissions" in project_state(current,"foot-parity")["supportedCapabilities"]
        from hud_bridge import HudBridge
        from urllib.request import urlopen
        backpack_bridge=HudBridge(port=0);url=backpack_bridge.start()
        try:
            backpack_bridge.publish(current)
            with urlopen(url+"/v1/state",timeout=2) as reply:compatibility=json.load(reply)
            assert compatibility["footBackpack"]==backpack and "odysseyInventory" not in compatibility
            assert "Private locker row" not in json.dumps(compatibility)
        finally:backpack_bridge.close()
        append_foot(6,"BackpackChange",Added=[{"Name":"graphene","Count":2,"Category":"Component"}],Removed=[{"Name":"energycell","Count":1,"Category":"Consumable"}])
        delta=reader.poll()["odysseyInventory"];current["odysseyInventory"]=delta
        changed=project_state(current,"foot-parity")["footBackpack"]
        assert changed["totals"][0]["count"]==4 and changed["totals"][3]["count"]==3
        assert JournalReader(journal_root).poll()["odysseyInventory"]==delta
        # Untrusted metadata and totals are unavailable, never zero.
        for bad in ({**delta,"backpack":{**delta["backpack"],"status":"review"}},
                    {**delta,"backpack":{**delta["backpack"],"updatedAt":"2000-01-01T00:00:00Z"}},
                    {**delta,"backpack":{**delta["backpack"],"updatedAt":(now+timedelta(seconds=5)).isoformat()}},
                    {**delta,"rows":[{**delta["rows"][0],"backpack":True}]},
                    {**delta,"rows":[delta["rows"][0],delta["rows"][0]]}):
            assert project_state({**current,"odysseyInventory":bad},"foot-parity")["footBackpack"] is None
        # Oversized display list remains bounded; totals still represent every entry.
        many=[{"key":"asset_"+str(i),"category":"asset","name":"Asset "+str(i),"backpack":i+1,"backpackMission":0} for i in range(20)]
        bounded=project_state({**current,"odysseyInventory":{**delta,"rows":many}},"foot-parity")["footBackpack"]
        assert bounded["totals"][0]["count"]==210 and len(bounded["items"])==12 and bounded["itemsOmitted"]==8
        append_foot(7,"Died")
        current["odysseyInventory"]=reader.poll()["odysseyInventory"]
        assert project_state(current,"foot-parity")["footBackpack"] is None
        append_foot(8,"Backpack",**empty)
        current["odysseyInventory"]=reader.poll()["odysseyInventory"]
        confirmed_empty=project_state(current,"foot-parity")["footBackpack"]
        assert confirmed_empty["items"]==[] and all(r["count"]==0 for r in confirmed_empty["totals"])
        append_foot(9,"Shutdown")
        assert reader.poll()["activeFootLoadout"] is None and reader.poll()["odysseyInventory"] is None
    current["dashboard"]["Flags2"]=0
    current["dashboard"]["Flags"]=1<<24
    assert "onFootStatus" not in project_state(current,"foot-parity")["status"]
    assert project_state(current,"foot-parity")["footEquipment"] is None
    assert project_state(current,"foot-parity")["footBackpack"] is None
print("On-foot backpack: actual inventory replay, mission counts, independent locker privacy, bounded totals, unknown/empty distinction, death and shutdown passed")
print("On-foot observed health, oxygen, temperature, gravity and weapon; malformed readings, unknown values and context/age fences passed")


# The display-only assumption must not overwrite the active Rhino identity
# or use the Rhino's onboard dashboard for missing mother-ship readings.
saved={"source":"standalone-scout-hud-compatibility","ship":{"name":"Rhino","type":"MEV_Rhino","shipId":700,
       "fuelCapacity":10,"hullHealth":95},"status":{"cargo":3,"pips":[4,0,2],"fuelMain":9},
       "shipDisplay":{"timestamp":old,"lastObserved":True,"mothership":True,"assumedMothership":True,
                      "retainedShip":{"name":"Test mothership","type":"Anaconda Mk II","fuelCapacity":64,"cargoCapacity":480},
                      "fuelMain":61,"cargo":151,"shieldsUp":True}}
app.snapshot=hud.ScoutSnapshot(saved,True)
own,status,note=app.own_ship_display(saved)
assert note=="MOTHERSHIP" and own["name"]=="Test mothership" and own["fuelCapacity"]==64
assert "hullHealth" not in own and "pips" not in status and status["fuelMain"]==61 and status["cargo"]==151
assert saved["ship"]["shipId"]==700 and saved["status"]["cargo"]==3
app.snapshot.connected=False
own,status,note=app.own_ship_display(saved)
assert note=="TELEMETRY UNAVAILABLE" and "fuelMain" not in status and own["name"]=="Rhino"
print("Assumed mothership HUD presentation preserves actual Rhino telemetry and fails closed on disconnect")
