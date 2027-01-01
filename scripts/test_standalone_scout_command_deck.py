"""Display contract, private-data exclusion, and bounded framing."""
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from command_deck_model import frame,encode,decode,MAX_FRAME
from command_deck_host import script_for
snapshot={"status":"observed","unread":False,"hudCompatibilityReady":True,
          "observation":{"commander":"Wolf <test>","system":"Diaba","last_event":"FSDJump","secret":"PRIVATE"},
          "inventory":{"ship":{"ShipName":"Copperhead","CargoCapacity":40},"cargo":{"count":0}},
          "token":"PRIVATE"}
bridge={"ship":{"fuelCapacity":32,"fuelReserveCapacity":1,"cargoCapacity":40,"maxJumpRange":25.62,"token":"PRIVATE"},
        "shipDisplay":{"fuelMain":32,"fuelReserve":.6,"cargo":0,"currentMass":300,"currentJumpRange":25,
                       "shieldsUp":True,"pips":[1,4,1],"private":"PRIVATE"},
        "routeAuthority":"PRIVATE"}
model=frame(snapshot,bridge,age=1,bridge_open=True)
assert model["commander"]=="Wolf <test>" and model["telemetry"]["cargo"]==0
assert model["telemetry"]["currentMass"]==300 and model["telemetry"]["fuelMain"]==32
assert model["telemetry"]["cargoPartial"] is False
partial=frame(snapshot,{**bridge,"shipDisplay":{**bridge["shipDisplay"],"cargo":135,"cargoPartial":True,"pips":[2.5,1.5,2]}},age=1,bridge_open=True)
assert partial["telemetry"]["cargo"]==135 and partial["telemetry"]["cargoPartial"] is True
assert partial["telemetry"]["pips"]==[2.5,1.5,2]
for invalid in ([1.2,2,2],[True,2,2],[1,4,5],[1,2],None):
    assert frame(snapshot,{**bridge,"shipDisplay":{**bridge["shipDisplay"],"pips":invalid}},age=1,bridge_open=True)["telemetry"]["pips"] is None
assert frame(snapshot,bridge,age=7)["telemetry"]["cargoPartial"] is None
assert b"PRIVATE" not in encode(model)
assert decode(encode(model))==model
assert frame(snapshot,bridge,age=7)["telemetry"]["cargo"] is None
assert frame(None,None,age=None)["telemetry"]["currentMass"] is None
assert script_for(model).startswith("window.renderScout(JSON.parse(")
for raw in (b'{}\n',b'x'*(MAX_FRAME+2),b'{"schema":1}'):
    try:
        decode(raw)
        raise AssertionError("Invalid frame accepted")
    except ValueError:
        pass
try:
    encode({"oversized":"x"*MAX_FRAME})
    raise AssertionError("Oversized frame accepted")
except ValueError:
    pass
print("Command Deck projection and framing checks passed")

# Requests never carry data, commands, credentials or arbitrary method names.
from command_deck_actions import ACTIONS,encode_action,decode_action,ActionGate,dispatch
from unittest.mock import Mock,patch
for action in ACTIONS:
    assert decode_action(encode_action(action))==action
for action in ("start_reporting","connect_hud","set_token","open_url","website_dialog\nsettings",{},None):
    try:
        encode_action(action)
        raise AssertionError("Unexpected action accepted")
    except ValueError:
        pass
for raw in (b"website_dialog\nsettings\n",b"website_dialog",b"x"*65+b"\n"):
    try:
        decode_action(raw)
        raise AssertionError("Invalid action frame accepted")
    except ValueError:
        pass
clock=[0.0]
gate=ActionGate(lambda:clock[0])
assert gate.accept("website_dialog") and not gate.accept("settings")
clock[0]=1.1
assert gate.accept("settings")
app=Mock()
app.closed=False
with patch("release_policy.REPORTING_CAPABLE",False):
    assert dispatch(app,"website_dialog")
    app.open_deck_dialog.assert_called_once_with("website_dialog")
    with patch("webbrowser.open_new_tab",return_value=True) as launch:
        assert dispatch(app,"open_mining_review")
        launch.assert_called_once_with("https://ten16-archive.pages.dev/mining-review.html")

    app.show_window.assert_not_called()
    app.command_shell.show.assert_not_called()
    app.toggle_hud_bridge.assert_not_called()
    app.start_reporting.assert_not_called()
    app.closed=True
    assert not dispatch(app,"website_dialog")
app.closed=False
with patch("release_policy.REPORTING_CAPABLE",True):
    assert not dispatch(app,"website_dialog")
assert app.open_deck_dialog.call_count==1
print("Command Deck allowlist, pacing and native confirmation boundaries passed")

# Web settings are explicit desired states; never accept arbitrary arguments.
from command_deck_actions import PREFERENCES
from lifecycle import load_deck_preferences,save_deck_preferences,save_background_preferences,load_background_preferences
from tempfile import TemporaryDirectory
for action in PREFERENCES:
    assert decode_action(encode_action(action))==action
with TemporaryDirectory() as folder:
    root=Path(folder)
    assert load_deck_preferences(root)=={"theme":"imperial","animations":True,"compact":False}
    save_background_preferences(root,True,False)
    save_deck_preferences(root,"arctic",False,True)
    assert load_deck_preferences(root)=={"theme":"arctic","animations":False,"compact":True}
    assert load_background_preferences(root)==(True,False)
    try:
        save_deck_preferences(root,"https://example.com",True,False)
        raise AssertionError("Invalid theme accepted")
    except ValueError:
        pass
    assert load_deck_preferences(root)["theme"]=="arctic"
    (root/"settings.json").write_text('{"schema":99}')
    try:
        save_deck_preferences(root,"imperial",True,False)
        raise AssertionError("Unsupported settings overwritten")
    except OSError:
        pass
    assert (root/"settings.json").read_text()=='{"schema":99}'
app=Mock()
app.closed=False
app.apply_deck_preference.return_value=True
with patch("release_policy.REPORTING_CAPABLE",False):
    assert dispatch(app,"theme_arctic")
    app.apply_deck_preference.assert_called_once_with("theme","arctic")
    app.show_window.assert_not_called()
with patch("release_policy.REPORTING_CAPABLE",True):
    assert not dispatch(app,"startup_on")
    assert app.apply_deck_preference.call_count==1
settings=frame(None,None,age=None,preferences={"theme":"arctic","animations":False,"compact":True,
    "closeToTray":False,"trayAvailable":True,"token":"PRIVATE","startWithWindows":1,
    "result":{"sequence":1,"key":"theme","ok":True,"message":"Preference saved","private":"PRIVATE"}})
assert settings["settings"]["theme"]=="arctic"
assert settings["settings"]["animations"] is False
assert settings["settings"]["result"]["ok"] is True
assert "startWithWindows" not in settings["settings"]
assert b"PRIVATE" not in encode(settings)
print("Command Deck saved settings, desired state requests and result framing passed")

from datetime import datetime,timezone
from copy import deepcopy
now=datetime.now(timezone.utc).isoformat()
local=deepcopy(snapshot)
local["inventory"]["ship"].update(source="Loadout",timestamp=now,shipId=8,UnladenMass=100,
    FuelCapacity={"Main":32,"Reserve":1},MaxJumpRange=25.62)
local["hudObservation"]={"loadAt":now,"dashboardInvalidatedAt":now}
local["dashboard"]={"status":"observed","timestamp":now,"Flags":(1<<24)|(1<<3),"Flags2":0,
    "cargo":0,"fuel":{"FuelMain":32,"FuelReservoir":.6},"pips":[1,4,1]}
standalone=frame(local,None,age=1,bridge_open=False)
assert standalone["telemetry"]["cargo"]==0
assert abs(standalone["telemetry"]["currentMass"]-132.6)<.001
assert frame(local,None,age=8)["telemetry"]["cargo"] is None
row={"time":now,"category":"Trade","event":"MarketSell","system":"Diaba","station":"Port",
     "status":"qualified","value":1234567890,"unit":"Cr","secret":"PRIVATE"}
local["commanderActivity"]={"sessions":[{"session":"Test","rows":[row]*20,"closed":False,
    "totals":{"Trade":{"count":20,"qualifiedValue":1234567890}},"omitted":0}]}
m=frame(local,None,age=1,connections={"websiteSaved":True,"ravenSaved":False,"token":"PRIVATE"})
assert len(m["activity"][0]["rows"])==15
assert m["activity"][0]["totals"]["Trade"]["qualifiedValue"]==1234567890
assert m["connections"]=={"websiteSaved":True,"ravenSaved":False}
assert b"PRIVATE" not in encode(m)
assert frame(local,None,age=8)["activity"]==[]
print("Command Deck local ship telemetry, bounded activity timeline and protected setup indicators passed")

local["navigationObservation"]={"system":{"source":"FSDJump","name":"Diaba","address":"123",
    "coordinates":[-20.5,40,0],"observedAt":now},"target":{"source":"FSDTarget","name":"Target",
    "address":"456","starClass":"K","remainingJumps":4,"observedAt":now}}
location=frame(local,None,age=1)["location"]
assert location=={"name":"Diaba","coordinates":[-20.5,40,0],"target":"Target","starClass":"K","remainingJumps":4}
assert frame(local,None,age=8)["location"]["coordinates"] is None
local["navigationObservation"]["target"]["source"]="unverified"
assert frame(local,None,age=1)["location"]["target"]=="—"
print("Qualified local navigation context and stale clearing passed")

from command_deck_lifecycle import transition
from lifecycle import load_deck_primary,save_deck_primary
with TemporaryDirectory() as folder:
    root=Path(folder)
    assert load_deck_primary(root) is False
    save_deck_preferences(root,"arctic",False,True)
    save_deck_primary(root,True)
    assert load_deck_primary(root) is True
    assert load_deck_preferences(root)["theme"]=="arctic"
    save_deck_preferences(root,"imperial",True,False)
    assert load_deck_primary(root) is True
    save_deck_primary(root,False)
    assert load_deck_primary(root) is False
    try:
        save_deck_primary(root,"yes")
        raise AssertionError("Non-boolean preference accepted")
    except ValueError:
        pass
    (root/"settings.json").write_text('{"schema":99}')
    assert load_deck_primary(root) is False
    try:
        save_deck_primary(root,True)
        raise AssertionError("Unsupported settings overwritten")
    except OSError:
        pass
base={"available":True,"ready":False,"hidden":False,"deadline":35,"now":10,"dialog_open":False}
def check(**changes):
    return transition(**{**base,**changes})
assert check()=="keep"
assert check(ready=True)=="hide"
assert check(ready=True,dialog_open=True)=="cancel"
assert check(now=36)=="timeout"
assert check(available=False,hidden=True)=="recover"
assert check(available=False)=="cancel"
assert check(deadline=None,ready=True)=="keep"
assert check(deadline=None,hidden=True,ready=True)=="keep"
assert check(deadline=None,hidden=True,available=False)=="recover"
app=Mock()
app.closed=False
app.request_deck_focus.return_value=True
with patch("release_policy.REPORTING_CAPABLE",False):
    assert dispatch(app,"return_to_deck")
    app.request_deck_focus.assert_called_once_with()
    assert dispatch(app,"legacy_window")
    app.show_window.assert_called_once_with()
with patch("release_policy.REPORTING_CAPABLE",True):
    assert not dispatch(app,"return_to_deck")
    assert not dispatch(app,"exit_scout")
assert app.request_deck_focus.call_count==1
app.close.assert_not_called()
assert frame(None,None,age=None,preferences={"primaryDeck":True})["settings"]["primaryDeck"] is True
assert "primaryDeck" not in frame(None,None,age=None,preferences={"primaryDeck":1})["settings"]
try:
    decode_action(b"renderer_ready\n")
    raise AssertionError("Readiness accepted as an engine command")
except ValueError:
    pass
print("Primary presentation persistence, readiness, recovery and channel boundaries passed")

# The renderer receives fixed verification messages, never secrets or remote data.
app=Mock()
app.closed=False
app.check_deck_website.return_value=True
with patch("release_policy.REPORTING_CAPABLE",False):
    assert dispatch(app,"verify_saved_website")
    app.check_deck_website.assert_called_once_with()
    app.show_window.assert_not_called()
with patch("release_policy.REPORTING_CAPABLE",True):
    assert not dispatch(app,"verify_saved_website")
assert app.check_deck_website.call_count==1
v=frame(None,None,age=None,connections={"websiteSaved":True,"websiteStatus":"commander_matched",
    "websiteVerified":True,"websiteMessage":"PRIVATE","busy":False,"sequence":4,"token":"PRIVATE"})
assert v["connections"]["websiteVerified"] is True
assert v["connections"]["sequence"]==4
assert b"PRIVATE" not in encode(v)
v=frame(None,None,age=None,connections={"websiteStatus":"expired","websiteVerified":True})
assert v["connections"]["websiteVerified"] is False
v=frame(None,None,age=None,connections={"websiteStatus":"PRIVATE","websiteVerified":True})
assert "websiteStatus" not in v["connections"]
assert b"PRIVATE" not in encode(v)
print("Command Deck saved credential dispatch and redacted verification presentation passed")

app=Mock()
app.closed=False
app.request_deck_surveyor.return_value=True
with patch("release_policy.REPORTING_CAPABLE",False):
    assert dispatch(app,"surveyor_enable")
    assert dispatch(app,"surveyor_pause")
    assert app.request_deck_surveyor.call_args_list[0].args==(True,)
    assert app.request_deck_surveyor.call_args_list[1].args==(False,)
with patch("release_policy.REPORTING_CAPABLE",True):
    assert not dispatch(app,"surveyor_enable")
    assert app.request_deck_surveyor.call_count==2
view=frame(None,None,age=None,controls={"surveyorActive":False,"surveyorBusy":True,"surveyorAvailable":1,"private":"PRIVATE"})
assert view["controls"]=={"surveyorActive":False,"surveyorBusy":True}
assert "Local outbox" in view["reportDetail"]
assert all("recovery" in s and "evidence" in s for s in view["services"])
assert b"PRIVATE" not in encode(view)
print("Explicit Surveyor state, operational recovery and candidate channel gate passed")

# Candidate presentation is independently stamped. The old blocked candidate
# remains blocked by default; a qualified candidate can access the same
# fixed native-dialog actions without receiving any reporting authority.
from release_policy import command_deck_available
app=Mock()
app.closed=False
with patch("release_policy.REPORTING_CAPABLE",True),patch("release_policy.COMMAND_DECK_CAPABLE",False):
    assert not command_deck_available()
    assert not dispatch(app,"website_dialog")
with patch("release_policy.REPORTING_CAPABLE",True),patch("release_policy.COMMAND_DECK_CAPABLE",True):
    assert command_deck_available()
    assert dispatch(app,"website_dialog")
    assert dispatch(app,"raven_dialog")
    assert dispatch(app,"report_review")
    from unittest.mock import call
    assert app.open_deck_dialog.call_args_list==[call("website_dialog"),call("raven_dialog"),call("report_review")]
    app.show_window.assert_not_called()
    app.command_shell.show.assert_not_called()
    for command in ("start_reporting","start_raven","submit_report","activate_route","set_token","acknowledge_report"):
        try: dispatch(app,command)
        except ValueError: pass
        else: raise AssertionError("Unexpected direct reporting command accepted")
    app.start_reporting.assert_not_called()
    app.toggle_hud_bridge.assert_not_called()
    app.closed=True
    assert not dispatch(app,"website_dialog")
with patch("release_policy.REPORTING_CAPABLE",False),patch("release_policy.COMMAND_DECK_CAPABLE",False):
    assert command_deck_available()
print("Independent candidate presentation capability and native reporting boundaries passed")

# Application control is an allowlisted request, never a renderer-supplied path.
from hud_application import STATUS_MESSAGES, command_for
from pathlib import Path
app=Mock(); app.closed=False
with patch("release_policy.REPORTING_CAPABLE",True),patch("release_policy.COMMAND_DECK_CAPABLE",True),patch("hud_application.request_launch",return_value=True) as request:
    assert dispatch(app,"hud_application")
    request.assert_called_once_with(app)
    app.toggle_hud_bridge.assert_not_called()
    app.start_reporting.assert_not_called()
with patch("release_policy.REPORTING_CAPABLE",True),patch("release_policy.COMMAND_DECK_CAPABLE",False),patch("hud_application.request_launch") as request:
    assert not dispatch(app,"hud_application")
    request.assert_not_called()
model=frame(None,None,age=None,connections={"hudApplication":"requested","hudApplicationMessage":"PRIVATE","hudPath":"PRIVATE"})
assert model["connections"]["hudApplicationMessage"]==STATUS_MESSAGES["requested"]
assert b"PRIVATE" not in encode(model)
assert "hudApplication" not in frame(None,None,age=None,connections={"hudApplication":"PRIVATE"})["connections"]
args,env=command_for(Path("C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"),"param()\n",Path("C:/Scout/MongrelScout.exe"),Path("C:/HUD/it's safe/MongrelHUD.exe"),123)
import base64
command=base64.b64decode(args[-1]).decode("utf-16-le")
assert args[-2]=="-EncodedCommand" and "-HudOnly" in command and "it's safe" not in command
assert env["MONGREL_SUITE_HUD_EXE"].endswith("MongrelHUD.exe") and env["MONGREL_SUITE_SCOUT_PID"]=="123"
assert env["PYINSTALLER_RESET_ENVIRONMENT"]=="1"
# The browser receives only a bounded channel identifier, not the local path.
assert frame(None,None,age=None,connections={"hudApplicationChannel":"advanced"})["connections"]["hudApplicationChannel"]=="advanced"
assert "hudApplicationChannel" not in frame(None,None,age=None,connections={"hudApplicationChannel":"PRIVATE"})["connections"]
from tempfile import TemporaryDirectory
from hud_application import advanced_launcher,launch_channel,request_launch
from unittest.mock import Mock,patch
import os
from types import SimpleNamespace
with TemporaryDirectory() as directory:
    root=Path(directory)
    launcher=root/"MongrelHUD-Advanced"/"MongrelHUDAdvanced.exe"
    launcher.parent.mkdir()
    fixture=root/"Start-Mongrel.ps1";fixture.write_text("param()")
    app=Mock();app.closed=False;app._hud_launch_status="idle"
    process=Mock();process.poll.return_value=0
    with patch.dict(os.environ,{"LOCALAPPDATA":directory,"SystemRoot":"C:/Windows"}),patch("hud_application.available",return_value=True),patch("hud_application.launcher_path",return_value=fixture),patch("hud_application.subprocess.Popen",return_value=process) as popen,patch("tkinter.filedialog.askopenfilename") as picker,patch("tkinter.messagebox.askyesno") as confirm:
        assert advanced_launcher() is None and launch_channel()=="stable"
        launcher.write_bytes(b"inert")
        assert advanced_launcher()==launcher and launch_channel()=="advanced"
        assert request_launch(app)
        assert app._hud_launch_status=="launching"
        assert not request_launch(app)  # concurrent clicks do not launch again
        picker.assert_not_called();confirm.assert_not_called();app.show_window.assert_not_called()
        argv=popen.call_args.args[0];env=popen.call_args.kwargs["env"]
        assert "-AdvancedHud" in base64.b64decode(argv[-1]).decode("utf-16-le")
        assert env["MONGREL_SUITE_HUD_EXE"]==str(launcher)
        app.root.after.call_args.args[1]()
        assert app._hud_launch_status=="requested"
        # A damaged advanced install must not silently choose stable.
        launcher.unlink();launcher.mkdir()
        popen.reset_mock()
        assert not request_launch(app) and app._hud_launch_status=="blocked"
        popen.assert_not_called();picker.assert_not_called()
        launcher.rmdir()
        stable=root/"MongrelHUD.exe";stable.write_bytes(b"inert")
        picker.return_value=str(stable);confirm.return_value=True
        process.poll.return_value=3
        assert request_launch(app)
        assert "-AdvancedHud" not in base64.b64decode(popen.call_args.args[0][-1]).decode("utf-16-le")
        picker.assert_called_once();confirm.assert_called_once()
        app.root.after.call_args.args[1]()
        assert app._hud_launch_status=="blocked_port"
        app.toggle_hud_bridge.assert_not_called();app.start_reporting.assert_not_called()
print("Native Advanced HUD discovery, fixed invocation, stable fallback, conflict status and redacted result passed")

# Exercise actual Windows PowerShell argument transport with an inert fixture,
# not the real launcher. No application or writer is started.
if sys.platform=="win32":
    import os,subprocess
    ps=Path(os.environ["SystemRoot"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    fixture=r"""param([string]$ScoutExe,[string]$HudExe,[switch]$HudOnly,[int]$ScoutPid)
if (-not $HudOnly -or $ScoutPid -ne 123 -or $ScoutExe -ne 'C:\Fixture Folder\MongrelScout.exe' -or $HudExe -ne "C:\HUD's Folder\MongrelHUD.exe") { throw 'bad arguments' }
"""
    args,env=command_for(ps,fixture,r"C:\Fixture Folder\MongrelScout.exe",r"C:\HUD's Folder\MongrelHUD.exe",123)
    assert subprocess.run(args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20).returncode==0
    args,env=command_for(ps,fixture,"wrong","wrong",123)
    assert subprocess.run(args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20).returncode!=0
    # Verify the exact retryable errors, not every conflict mentioning a
    # running process. These inert throw fixtures never execute a real app.
    for message,expected in (
        ("Another Mongrel launcher is already running.",6),
        ("An Advanced HUD launcher, updater or renderer is busy. Wait or close it before retrying.",6),
        ("Advanced HUD installation changed during launch. Try again.",6),
        ("EDMC is running. Complete your manual handoff first; no processes were stopped.",2),
        ("Port 43858 has an unverified owner. No process will be displaced.",3),
        ("Another or unverified MongrelHUDCandidate.exe process is running. Resolve the conflict manually.",4),
        ("A stable HUD is running. Exit it before launching Advanced HUD.",4),
        ("The requesting Scout is no longer verified. No application will be started.",5),
        ("Unfamiliar failure",1)):
        script="param([string]$ScoutExe,[string]$HudExe,[switch]$HudOnly,[int]$ScoutPid)\nthrow '"+message+"'"
        args,env=command_for(ps,script,"scout","hud",123)
        assert subprocess.run(args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=20).returncode==expected,message
    print("Native PowerShell invocation transported paths and classified retryable versus hard failures safely")

# The private renderer gets its own profile and explicitly reports a failed
# startup, never a success exit after its loaded-event timeout.
from unittest.mock import patch
from command_deck_host import main as renderer_main
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from threading import Event
class FakeEvent:
    def __init__(self): self.callbacks=[]
    def __iadd__(self,callback): self.callbacks.append(callback); return self
    def wait(self,timeout): return False
class FakeWindow:
    def __init__(self):
        self.events=SimpleNamespace(**{k:FakeEvent() for k in ("shown","before_load","loaded","closing")})
        self.gui=SimpleNamespace(renderer="edgechromium")
        self.destroyed=Event()
    def destroy(self): self.destroyed.set()
profiles=[]
window=FakeWindow()
def start(callback,**options):
    profile=Path(options["storage_path"])
    assert profile.is_dir() and options["private_mode"] and options["gui"]=="edgechromium"
    profiles.append(profile)
    for fn in window.events.shown.callbacks: fn()
    callback()
    assert window.destroyed.wait(3)
with TemporaryDirectory() as directory:
    report=Path(directory)/"failure.json"
    fake=SimpleNamespace(create_window=lambda *a,**k:window,start=start)
    with patch.dict(sys.modules,{"webview":fake}):
        assert renderer_main(["--self-test",str(report)])==1
    result=json.loads(report.read_text(encoding="utf-8"))
    assert result=={"ok":False,"stage":"wait_loaded","events":{"shown":True,"before_load":False,"loaded":False},"renderer":"edgechromium"}
    assert len(profiles)==1 and not profiles[0].exists()
print("Private WebView2 profile, startup failure exit and diagnostic checkpoint passed")


# Packaged qualified candidates default to Command Deck, persist explicit
# opt-out, and never launch an unavailable candidate renderer.
from lifecycle import primary_deck_on_launch
with TemporaryDirectory() as folder:
    root=Path(folder)
    with patch("release_policy.REPORTING_CAPABLE",True),patch("release_policy.COMMAND_DECK_CAPABLE",True):
        assert primary_deck_on_launch(root,packaged=True)
        assert not primary_deck_on_launch(root,packaged=False)
        save_deck_primary(root,False)
        assert not primary_deck_on_launch(root,packaged=True)
        save_deck_primary(root,True)
        assert primary_deck_on_launch(root,packaged=True)
    with patch("release_policy.REPORTING_CAPABLE",True),patch("release_policy.COMMAND_DECK_CAPABLE",False):
        assert not primary_deck_on_launch(root,packaged=True)
    (root/"settings.json").write_text('{"schema":99}')
    with patch("release_policy.REPORTING_CAPABLE",True),patch("release_policy.COMMAND_DECK_CAPABLE",True):
        assert not primary_deck_on_launch(root,packaged=True)

# The native and web Settings controls use the same owner-thread update
# controller. Check again without a popup, and recheck reporting blockers
# both before downloading and before applying the verified package.
from update_ui import UpdateController
from concurrent.futures import Future
from types import SimpleNamespace
with TemporaryDirectory() as folder:
    root=Path(folder)
    app=SimpleNamespace(preferences_root=root,reporting_owned=False,reporting_action=None,
        reporting=SimpleNamespace(capture=None),hud_bridge=None,website_dialog=None,raven_dialog=None,
        surveyor_action=None,pending_update_setup=None,close=Mock())
    offer={"sequence":200,"commit":"a"*40,"url":"PRIVATE","sha256":"PRIVATE"}
    stage=root/"staging"/"MongrelScoutSetup.exe"
    stage.parent.mkdir()
    stage.touch()
    with patch("update_ui.sys.frozen",True,create=True),patch("update_ui.updater.BUILD_SEQUENCE",199),patch(
            "update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.updater.check",side_effect=[None,offer]) as check,patch(
            "update_ui.updater.download",return_value=stage) as download:
        controller=UpdateController(app)
        try:
            assert controller.view()["canCheck"] and not controller.view()["canInstall"]
            assert controller.check() and not controller.check()
            controller.future.result(timeout=4)
            assert controller.poll() and controller.view()["phase"]=="current"
            assert controller.view()["canCheck"] and not controller.view()["canInstall"]
            assert controller.check()
            controller.future.result(timeout=4)
            assert controller.poll() and controller.view()["phase"]=="offered"
            assert check.call_count==2 and controller.view()["canInstall"]
            assert b"PRIVATE" not in encode(frame(None,None,age=None,updates={**controller.view(),"offer":offer}))
            # Download while healthy reporting is active, then drain
            # the Raven queue and stop the website on its existing worker.
            from threading import RLock
            app.reporting_owned=True
            app.reporting.capture=SimpleNamespace(active=True,send_blocked=False,
                transport=SimpleNamespace(_token="test-website-token"))
            app.reporting.telemetry=object()
            app.integration_scope=Mock(return_value={"commander":"Pilot","directory":"journal"})
            website_stop=Future()
            app.request_update_reporting_stop=Mock(return_value=website_stop)
            app.website_dialog=SimpleNamespace(closed=False,close=Mock())
            writer=SimpleNamespace(blocked=False,queue=[object()],future=None,key="test-raven-key")
            runtime=SimpleNamespace(writer=writer)
            runtime.stop_reporting=Mock(side_effect=lambda:setattr(runtime,"writer",None))
            app.hud_bridge=SimpleNamespace(lock=RLock(),raven=runtime)
            assert controller.install() and not controller.check() and not controller.install()
            controller.future.result(timeout=4)
            with patch("update_ui.matching_credential",return_value="matching"),patch("update_ui.write_resume") as receipt:
                assert controller.poll()
                assert controller.view()["phase"]=="draining" and not controller.view()["canInstall"]
                assert not controller.view()["canCheck"]
                app.close.assert_not_called()
                runtime.stop_reporting.assert_not_called()
                assert app.pending_update_setup is None and stage.exists()
                writer.queue.clear()
                assert not controller.poll()
                runtime.stop_reporting.assert_called_once()
                receipt.assert_not_called()
                app.website_dialog.close.assert_called_once()
                app.request_update_reporting_stop.assert_called_once_with(app.integration_scope())
                assert not controller.poll()
                website_stop.set_result(("website-digest",True))
                app.reporting_owned=False
                app.reporting.capture=None
                assert controller.poll()
                receipt.assert_called_once()
                assert receipt.call_args.args[3]=="website-digest" and receipt.call_args.args[4] and receipt.call_args.args[5] is True
            assert app.pending_update_setup==stage
            app.close.assert_called_once_with()
            controller.close()
            assert stage.exists()
        finally:
            controller.close()
    # A staged but unapplied update must be discarded on exit.
    with patch("update_ui.sys.frozen",True,create=True),patch("update_ui.updater.BUILD_SEQUENCE",199):
        controller=UpdateController(app)
        controller.staged=stage
        controller.close()
        assert not stage.parent.exists()

app=Mock()
app.closed=False
app.show_updates.return_value=True
app.install_update.return_value=True
with patch("release_policy.REPORTING_CAPABLE",True),patch("release_policy.COMMAND_DECK_CAPABLE",True):
    assert dispatch(app,"updates")
    assert dispatch(app,"update_install")
    app.show_updates.assert_called_once_with()
    app.install_update.assert_called_once_with()
    app.show_window.assert_not_called()
view=frame(None,None,age=None,updates={"phase":"offered","revision":2,"message":"Build 200 available",
    "canCheck":True,"canInstall":True,"installLabel":"Update and restart","url":"PRIVATE"})
assert view["updates"]["canInstall"] and view["updates"]["revision"]==2
assert b"PRIVATE" not in encode(view)
print("Qualified primary startup and shared inline updater checks passed")

from command_deck_dialogs import centered_rect
assert centered_rect((-1920,0,0,1040),(800,760))==(-1360,140,800,760)
assert centered_rect((0,-1080,1920,0),(2400,1500))==(0,-1080,1920,1080)
print("Signed-monitor dialog placement and work-area bounds passed")

# Pending transfer feedback must reach the shared owner state before the
# download Future finishes, without triggering installation or exposing URLs.
from concurrent.futures import Future
with TemporaryDirectory() as folder:
    progress_app=SimpleNamespace(preferences_root=Path(folder),pending_update_setup=None,close=Mock())
    with patch("update_ui.sys.frozen",True,create=True),patch("update_ui.updater.BUILD_SEQUENCE",199):
        controller=UpdateController(progress_app)
        try:
            controller.phase="downloading"
            controller.future=Future()
            previous=controller.revision
            controller._download_progress("Downloading update · 42% · 84.0 / 200.0 MiB",42)
            assert controller.poll() and controller.revision==previous+1
            view=controller.view()
            projected=frame(None,None,age=None,updates=view)["updates"]
            assert "42%" in projected["message"] and projected["downloadPercent"]==42 and not view["canInstall"] and not view["canCheck"]
            assert not controller.poll()
            controller._download_progress("Download complete · verifying and extracting package…")
            assert controller.poll() and "verifying" in controller.view()["message"]
            assert "downloadPercent" not in frame(None,None,age=None,updates=controller.view())["updates"]
            progress_app.close.assert_not_called()
        finally:
            controller.close()
print("Live owner-thread and Command Deck update progress passed")

# Explicit update phases must not conflate an already-current build and an error.
from urllib.error import URLError
with patch("update_ui.sys.frozen",True,create=True),patch("update_ui.updater.BUILD_SEQUENCE",199):
    controller=UpdateController(app)
    try:
        for phase,expected in (("checking","check_failed"),("downloading","download_failed")):
            controller.phase=phase
            controller.future=Future()
            controller.future.set_exception(URLError(TimeoutError("private")))
            assert controller.poll()
            assert controller.view()["phase"]==expected
            assert "timed out" in controller.view()["message"] and "private" not in controller.view()["message"]
            assert ("Update check failed" if phase=="checking" else "Update download failed") in controller.view()["message"]
    finally:
        controller.close()
print("Distinct inline check and download failure states passed")

# A previously blocked Raven writer must not prevent installing the very
# update that fixes the reporting issue. Preserve the ledger and review flag,
# wait for an in-flight request, and restore only the healthy website writer.
from raven_runtime import RavenRuntime,RavenWriter,update_review_required,UPDATE_REVIEW_MESSAGE
from update_ui import restore_reporting
from threading import RLock
with TemporaryDirectory() as folder:
    root=Path(folder)
    scope={"commander":"Pilot","directory":"journal"}
    offer={"sequence":200,"commit":"b"*40}
    stage=root/"stage"/"MongrelScoutSetup.exe"
    stage.parent.mkdir()
    stage.touch()
    old_ledger=root/"raven-reporting.sqlite3"
    old_ledger.write_bytes(b"synthetic preserved ledger")
    runtime=RavenRuntime(root,module=Mock(),fetcher=Mock())
    runtime.scope=("fixture","Pilot")
    runtime.state={"commander":"Pilot"}
    runtime.cursor=0
    writer=RavenWriter(runtime.module,runtime.scope,"test-raven-key")
    runtime.writer=writer
    writer.block("Synthetic uncertain Raven delivery")
    writer.future=Future()
    website_stop=Future()
    app=SimpleNamespace(preferences_root=root,reporting_owned=True,reporting_action=None,
        reporting=SimpleNamespace(capture=SimpleNamespace(active=True,send_blocked=False,
            transport=SimpleNamespace(_token="test-website-token")),telemetry=object()),
        hud_bridge=SimpleNamespace(lock=RLock(),raven=runtime,resume_raven_reporting=Mock()),
        website_dialog=None,raven_dialog=None,report_review_dialog=None,surveyor_action=None,
        pending_update_setup=None,close=Mock(),integration_scope=lambda:scope,
        request_update_reporting_stop=Mock(return_value=website_stop))
    with patch("update_ui.sys.frozen",True,create=True),patch("update_ui.updater.BUILD_SEQUENCE",199),patch(
            "update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.matching_credential",return_value="matching"),patch(
            "update_ui.write_resume") as receipt:
        controller=UpdateController(app)
        try:
            controller.offer=offer
            controller.staged=stage
            assert controller.install()
            assert controller.view()["phase"]=="draining"
            assert not update_review_required(root,"Pilot")
            app.close.assert_not_called()
            receipt.assert_not_called()
            # No marker or shutdown until the prior request has settled.
            writer.future.set_result("uncertain")
            assert writer.tick() and writer.blocked
            assert not controller.poll()
            assert runtime.writer is None
            assert update_review_required(root,"Pilot")
            assert not update_review_required(root,"Other")
            assert runtime.view()["reportError"]==UPDATE_REVIEW_MESSAGE
            receipt.assert_not_called()
            app.request_update_reporting_stop.assert_called_once_with(scope)
            assert not controller.poll()
            website_stop.set_result(("website-digest",True))
            app.reporting_owned=False
            app.reporting.capture=None
            assert controller.poll() and app.pending_update_setup==stage
            receipt.assert_called_once()
            assert receipt.call_args.args[3]=="website-digest" and receipt.call_args.args[4] is None
            app.close.assert_called_once()
            assert old_ledger.read_bytes()==b"synthetic preserved ledger"
            # Even an otherwise valid previous resume receipt may not re-arm
            # Raven while the durable scoped marker exists.
            app.last_snapshot={"hudCompatibilityReady":True}
            app.reader=object()
            app.settings_text=Mock()
            app.request_reporting_start=Mock()
            assert restore_reporting(app,{"created":__import__("time").time(),"scope":scope,
                "website":None,"raven":"test-digest","telemetry":False})
            app.hud_bridge.resume_raven_reporting.assert_not_called()
        finally:
            controller.close()
            runtime.close()
    reopened=RavenRuntime(root,module=Mock(),fetcher=Mock())
    try:
        reopened.scope=("fixture","Pilot")
        reopened.state={"commander":"Pilot"}
        reopened.cursor=0
        assert reopened.view()["reportError"]==UPDATE_REVIEW_MESSAGE
        with patch("raven_runtime.RAVEN_WRITE_RELEASE_ENABLED",True):
            try:
                reopened.activate_reporting("test-raven-key",confirmed=False)
            except PermissionError:
                pass
            else:
                raise AssertionError("Unconfirmed activation cleared the review marker")
            assert update_review_required(root,"Pilot")
            reopened.activate_reporting("test-raven-key",confirmed=True)
            assert not update_review_required(root,"Pilot")
            assert reopened.writer is not None and reopened.writer.future is None
        assert old_ledger.read_bytes()==b"synthetic preserved ledger"
    finally:
        reopened.close()
print("Blocked Raven update drains without replay, restores only healthy website reporting, and retains scoped review across restart")

from hud_application import schedule_startup
from lifecycle import save_hud_startup
with TemporaryDirectory() as directory:
    root=Path(directory)
    app=Mock();app.closed=False;app.preferences_root=root;app._hud_launch_status="idle"
    with patch("hud_application.startup_available",return_value=True),patch("hud_application.request_launch") as launch:
        assert not schedule_startup(app)
        app.root.after.assert_not_called()
        save_hud_startup(root,True)
        assert schedule_startup(app)
        callback=app.root.after.call_args.args[1]
        callback()
        launch.assert_called_once_with(app,automatic=True)
        app._hud_launch_status="requested"
        callback()
        launch.assert_called_once()
        app._hud_launch_status="idle"
        save_hud_startup(root,False)
        callback()
        launch.assert_called_once()
    with patch("release_policy.REPORTING_CAPABLE",False),patch("hud_application.available",return_value=True):
        save_hud_startup(root,True)
        assert not schedule_startup(app)
    with patch("hud_application.available",return_value=True),patch("hud_application.startup_available",return_value=False),patch("tkinter.filedialog.askopenfilename") as picker:
        assert not request_launch(app,automatic=True)
        picker.assert_not_called()
    app.toggle_hud_bridge.assert_not_called();app.start_reporting.assert_not_called()
# Exercise the full native startup request / poll / retry state machine
# with deterministic Tk callbacks, inert exe files and a synthetic clock.
previous_app=app
from collections import deque
from hud_application import observed_launch_status,STARTUP_RETRY_SECONDS,STARTUP_RETRY_DELAY_MS,MANAGEMENT_CONFIRM_SECONDS
class LaunchTimer:
    def __init__(self):
        self.clock=0.
        self.pending=deque()
    def after(self,delay,callback):
        self.pending.append((delay,callback))
    def next(self):
        delay,callback=self.pending.popleft()
        self.clock+=delay/1000.
        callback()

def launch_fixture(root,timer):
    return SimpleNamespace(closed=False,preferences_root=root,root=timer,settings_text=Mock(),
        _hud_launch_status="idle",show_window=Mock(),toggle_hud_bridge=Mock(),start_reporting=Mock())

def process_with(code):
    proc=Mock()
    proc.poll.return_value=code
    return proc

with TemporaryDirectory() as directory:
    root=Path(directory)
    launcher=root/"MongrelHUD-Advanced"/"MongrelHUDAdvanced.exe"
    launcher.parent.mkdir()
    launcher.write_bytes(b"inert")
    fixture=root/"Start-Mongrel.ps1";fixture.write_text("param()")
    with patch.dict(os.environ,{"LOCALAPPDATA":directory,"SystemRoot":"C:/Windows"}),patch(
            "release_policy.REPORTING_CAPABLE",True),patch("hud_application.available",return_value=True),patch(
            "hud_application.launcher_path",return_value=fixture),patch("tkinter.filedialog.askopenfilename") as picker,patch(
            "tkinter.messagebox.askyesno") as confirm,patch("hud_desktop.status_at",return_value=None) as status:
        save_hud_startup(root,True)
        timer=LaunchTimer();app=launch_fixture(root,timer)
        with patch("hud_application.time.monotonic",side_effect=lambda:timer.clock),patch(
                "hud_application.subprocess.Popen",side_effect=[process_with(6),process_with(0)]) as popen:
            assert schedule_startup(app) and not schedule_startup(app)
            timer.next()
            assert app._hud_launch_status=="launching" and popen.call_count==1
            assert not request_launch(app)
            timer.next()
            assert app._hud_launch_status=="waiting_busy" and timer.pending[0][0]==STARTUP_RETRY_DELAY_MS
            timer.next()
            assert app._hud_launch_status=="launching" and popen.call_count==2
            timer.next()
            assert app._hud_launch_status=="requested" and not timer.pending
            assert observed_launch_status(app)=="awaiting_confirmation"
            timer.clock+=MANAGEMENT_CONFIRM_SECONDS
            assert observed_launch_status(app)=="unconfirmed"
            status.return_value={"state":{"build":74}}
            assert observed_launch_status(app)=="responding"
            status.return_value=None
            assert observed_launch_status(app)=="unconfirmed" and popen.call_count==2
        # Hard conflicts and ambiguous outcomes never auto-retry.
        for code,expected in ((1,"blocked"),(2,"blocked_edmc"),(3,"blocked_port"),(4,"blocked_conflict"),(5,"blocked_scout")):
            timer=LaunchTimer();app=launch_fixture(root,timer)
            with patch("hud_application.time.monotonic",side_effect=lambda:timer.clock),patch(
                    "hud_application.subprocess.Popen",return_value=process_with(code)) as popen:
                assert request_launch(app,automatic=True)
                timer.next()
                assert app._hud_launch_status==expected and not timer.pending and popen.call_count==1
                status.return_value={"state":{"build":74}}
                assert observed_launch_status(app)==expected # don't mask ownership failure
                status.return_value=None
        timer=LaunchTimer();app=launch_fixture(root,timer)
        proc=process_with(None)
        with patch("hud_application.time.monotonic",side_effect=lambda:timer.clock),patch(
                "hud_application.subprocess.Popen",return_value=proc) as popen:
            assert request_launch(app,automatic=True)
            timer.clock=31
            timer.next()
            assert app._hud_launch_status=="uncertain" and popen.call_count==1 and not timer.pending
            proc.terminate.assert_called_once()
        # Opting out, closing Scout, or exhausting the deadline prevents a
        # scheduled second invocation; manual launch can supersede the timer.
        for reason in ("opt_out","close","deadline","manual"):
            save_hud_startup(root,True)
            timer=LaunchTimer();app=launch_fixture(root,timer)
            with patch("hud_application.time.monotonic",side_effect=lambda:timer.clock),patch(
                    "hud_application.subprocess.Popen",side_effect=[process_with(6),process_with(0)]) as popen:
                assert request_launch(app,automatic=True);timer.next()
                assert app._hud_launch_status=="waiting_busy"
                if reason=="opt_out":save_hud_startup(root,False)
                elif reason=="close":app.closed=True
                elif reason=="deadline":timer.clock=STARTUP_RETRY_SECONDS+1
                else:assert request_launch(app)
                timer.next()
                if reason=="manual":
                    assert popen.call_count==2;timer.next()
                    assert app._hud_launch_status=="requested" and not timer.pending
                else:
                    assert popen.call_count==1 and not timer.pending
                    if reason=="deadline":assert app._hud_launch_status=="blocked_busy"
                    if reason=="opt_out":assert app._hud_launch_status=="idle"
        save_hud_startup(root,True)
        timer=LaunchTimer();app=launch_fixture(root,timer)
        with patch("hud_application.time.monotonic",side_effect=lambda:timer.clock),patch(
                "hud_application.subprocess.Popen",return_value=process_with(6)) as popen:
            assert request_launch(app);timer.next()
            assert app._hud_launch_status=="blocked_busy" and not timer.pending and popen.call_count==1
        picker.assert_not_called();confirm.assert_not_called()
        app.toggle_hud_bridge.assert_not_called();app.start_reporting.assert_not_called()
print("Bounded Advanced HUD startup retries, cancellation, manual supersession, hard conflicts, timeout and live management status passed")
app=previous_app
settings=frame(None,None,age=None,preferences={"launchAdvancedHud":True,"hudStartupAvailable":False})["settings"]
assert settings["launchAdvancedHud"] is True and settings["hudStartupAvailable"] is False
with patch("release_policy.REPORTING_CAPABLE",True),patch("release_policy.COMMAND_DECK_CAPABLE",True):
    assert dispatch(app,"hud_start_on")
    app.apply_deck_preference.assert_called_with("launchAdvancedHud",True)
    assert dispatch(app,"hud_start_off")
    app.apply_deck_preference.assert_called_with("launchAdvancedHud",False)
def connection_row(model):
    return next(row for row in model["services"] if row["label"]=="HUD bridge")
snap={"status":"observed","unread":False,"hudCompatibilityReady":True}
state={"ship":{}}
assert connection_row(frame(snap,state,age=1,bridge_open=True))["state"]=="Serving"
assert connection_row(frame(snap,{**state,"hudReceiptConfirmed":True},age=1,bridge_open=True))["state"]=="Receiving"
assert connection_row(frame(snap,{**state,"hudReceiptConfirmed":True},age=8,bridge_open=True))["state"]=="Waiting"
print("Optional startup, local receipt status and stale evidence checks passed")

# Desktop-only management mailbox, independent of journal and reporting.
from hud_desktop import HudEndpoint,ScoutClient,ACTIONS as DESKTOP_ACTIONS,BOOLS,LEGACY_PROFILES,PROFILES,deck_view,public_state
import json
clock=[100.]
state={"build":68,"profile":"combat","renderer":"running","updateMessage":"Build 68 · up to date",
       **{key:False for key in BOOLS},"advanced":True,"legacyAvailable":True,"masterVisible":True}
assert public_state(state)["profileOptions"]==list(LEGACY_PROFILES)
assert public_state({**state,"profile":"ax"}) is None
for profile in ("ax","onfoot"):
    assert public_state({**state,"profile":profile,"profileOptions":list(PROFILES)})["profile"]==profile
for malformed in (["combat","ax"],["combat","navigation","surface","exploration","ax","bogus"],"all",None):
    assert public_state({**state,"profileOptions":malformed})["profileOptions"]==list(LEGACY_PROFILES)
    assert public_state({**state,"profile":"onfoot","profileOptions":malformed}) is None
assert "studioLaunching" not in public_state(state)
assert public_state({**state,"studioLaunching":True})["studioLaunching"] is True
assert "studioLaunching" not in public_state({**state,"studioLaunching":"invalid"})
assert "studioMessage" not in public_state(state)
progress=public_state({**state,"studioLaunching":True,"studioMessage":"Checking 42%","studioPercent":42})
assert progress["studioMessage"]=="Checking 42%" and progress["studioPercent"]==42
assert "studioPercent" not in public_state({**state,"studioLaunching":False,"studioPercent":42})
for malformed in (-1,101,True,"42"):
    assert "studioPercent" not in public_state({**state,"studioLaunching":True,"studioPercent":malformed})
for bad in ("bad\nmessage","x"*181):
    assert "studioMessage" not in public_state({**state,"studioMessage":bad})
assert public_state({**state,"updateBusy":True,"downloadPercent":42})["downloadPercent"]==42
assert "downloadPercent" not in public_state({**state,"updateBusy":True,"downloadPercent":101})
assert "downloadPercent" not in public_state({**state,"updateBusy":False,"downloadPercent":42})
with TemporaryDirectory() as directory:
    root=Path(directory)/"management"
    endpoint=HudEndpoint(root,clock=lambda:clock[0],monotonic=lambda:clock[0])
    client=ScoutClient(root,clock=lambda:clock[0])
    assert not client.view()["available"] and not client.request("studio")
    actions=[]
    def apply(action):
        actions.append(action)
        if action=="profile_navigation":state["profile"]="navigation"
        if action=="legacy_off":state["legacyDisabled"]=True
        return True
    endpoint.tick(lambda:state,apply)
    assert client.view()["available"] and client.view()["state"]["profile"]=="combat"
    assert not client.request("profile_ax") and not client.request("profile_onfoot")
    assert not client.request("run_shell") and client.request("profile_navigation")
    request=(root/"request.json").read_bytes()
    assert not client.request("legacy_off")
    clock[0]+=1
    endpoint.tick(lambda:state,apply)
    assert client.view()["state"]["profile"]=="navigation" and not client.view()["pending"]
    assert actions==["profile_navigation"]
    assert client.request("legacy_off")
    clock[0]+=1
    endpoint.tick(lambda:state,apply)
    assert client.view()["state"]["legacyDisabled"] and actions==["profile_navigation","legacy_off"]
    # Replay of an earlier, still-fresh request must not execute a second time.
    (root/"request.json").write_bytes(request)
    clock[0]+=1
    endpoint.tick(lambda:state,apply)
    assert len(actions)==2
    # The HUD independently blocks a queued request if an update begins.
    assert client.request("studio")
    state["updateBusy"]=True
    clock[0]+=1
    endpoint.tick(lambda:state,apply)
    assert not client.view()["pending"] and "busy" in client.view()["message"]
    assert len(actions)==2
    assert not client.request("retry")
    state["updateBusy"]=False
    clock[0]+=1
    endpoint.tick(lambda:state,apply)
    assert client.request("studio")
    endpoint.close()
    new_endpoint=HudEndpoint(root,clock=lambda:clock[0],monotonic=lambda:clock[0])
    new_endpoint.tick(lambda:state,apply)
    assert not client.view()["pending"] and len(actions)==2 # old session cannot act
    assert client.request("studio")
    clock[0]+=7
    new_endpoint.tick(lambda:state,apply)
    assert not client.view()["pending"] and len(actions)==2 # expired request cannot act
    clock[0]+=7
    assert not client.view()["available"] and not client.request("window")
    (root/"status.json").write_text('{"schema":1,"at":1e999}')
    assert not client.view()["available"]
    (root/"status.json").write_bytes(b"x"*4097)
    assert not client.view()["available"]
    new_endpoint.close()
# An endpoint must advertise the complete supported profile list; both client
# and owner revalidate it, including a queued request after capability loss.
with TemporaryDirectory() as directory:
    root=Path(directory)/"management"
    observed={**state,"profile":"combat","profileOptions":list(PROFILES),"updateBusy":False}
    endpoint=HudEndpoint(root,clock=lambda:clock[0],monotonic=lambda:clock[0])
    client=ScoutClient(root,clock=lambda:clock[0])
    applied=[]
    def switch_profile(action):
        applied.append(action)
        observed["profile"]=action.removeprefix("profile_")
        return True
    def tick():
        clock[0]+=1
        endpoint.tick(lambda:observed,switch_profile)
    tick()
    for profile in ("ax","onfoot","combat"):
        assert client.view()["available"] and client.request("profile_"+profile)
        tick()
        assert client.view()["available"] and client.view()["state"]["profile"]==profile and not client.view()["pending"]
    assert applied==["profile_ax","profile_onfoot","profile_combat"]
    assert client.request("profile_onfoot")
    observed.pop("profileOptions")
    tick()
    assert client.view()["available"] and "busy" in client.view()["message"]
    assert applied==["profile_ax","profile_onfoot","profile_combat"]
    assert not client.request("profile_ax") and not client.request("profile_onfoot")
    observed["profileOptions"]=list(PROFILES)
    observed["updateReady"]=True
    tick()
    assert not client.request("profile_ax")
    endpoint.close()
projected=frame(None,None,age=None,hud_desktop={"available":True,"pending":False,"state":{**state,"credential":"PRIVATE","path":"PRIVATE"},"session":"PRIVATE"})
assert projected["hudManagement"]["state"]["build"]==68 and b"PRIVATE" not in encode(projected)
assert not frame(None,None,age=None,hud_desktop={"available":True,"state":{}})["hudManagement"]["available"]
for action in DESKTOP_ACTIONS:
    app=Mock();app.closed=False;app.desktop_hud_request.return_value=True
    with patch("release_policy.REPORTING_CAPABLE",True),patch("release_policy.COMMAND_DECK_CAPABLE",True):
        assert dispatch(app,"hud_desktop_"+action)
    app.desktop_hud_request.assert_called_once_with(action)
    app.start_reporting.assert_not_called();app.toggle_hud_bridge.assert_not_called()
print("Desktop HUD allowlist, same-account handshake, replay expiry, busy state and redacted projection passed")

# New inline reporting actions remain fixed, with all credential/owner checks
# delegated to the engine. No arbitrary token or telemetry value is accepted.
app=Mock(closed=False)
with patch("release_policy.COMMAND_DECK_CAPABLE",True):
    for action in ("reporting_start","reporting_start_share","reporting_stop","scout_link_on","scout_link_off","raven_start","raven_stop"):
        assert dispatch(app,action)
        app.request_deck_reporting.assert_called_with(action)
for bad in ("reporting_start token","reporting_start_share=true","renderer_close"):
    try:
        encode_action(bad)
        raise AssertionError("Arbitrary reporting action accepted")
    except ValueError:
        pass
m=frame(None,None,age=None,controls={"websiteCapable":True,"websiteOwned":False,"websiteBusy":False,"surveyorRestoring":True,"credential":"secret"})
assert m["controls"]=={"websiteCapable":True,"websiteOwned":False,"websiteBusy":False,"surveyorRestoring":True}
print("Inline connection controls and secret-free action boundary passed")

from desktop import show_initial_presentation
for primary,minimized,legacy,preview in ((True,False,False,False),(True,True,False,False),
        (True,True,False,True),(True,False,True,False),(False,False,False,True),(False,True,False,False)):
    app=Mock(deck_primary=primary,pending_launch_hide=minimized,deck_hidden=False)
    show_initial_presentation(app,legacy=legacy,preview=preview)
    if legacy:
        app.show_window.assert_called_once_with()
        app.open_command_deck.assert_not_called()
    elif primary and (not minimized or preview):
        assert app.deck_hidden
        app.open_command_deck.assert_called_once_with(primary=True)
        app.show_window.assert_not_called()
    elif minimized and not preview:
        app.show_window.assert_not_called()
        app.open_command_deck.assert_not_called()
    else:
        app.show_window.assert_called_once_with()
        app.open_command_deck.assert_called_once_with(primary=False)
from command_deck_pipe import DeckPublisher
from io import BytesIO
publisher=DeckPublisher.__new__(DeckPublisher)
publisher.process=Mock(stdout=BytesIO(b"renderer_ready\nrenderer_close\n"))
publisher.stop=Event()
publisher.ready=Event()
publisher.close_requested=Event()
publisher.channel_closed=Event()
publisher._read_actions()
assert publisher.ready.is_set() and publisher.close_requested.is_set() and publisher.channel_closed.is_set()
print("Direct primary startup, tray/recovery modes and real native close signal passed")

# Suppress only repeated payloads; retain a bounded full-frame heartbeat and
# immediate delivery for all changed observations, even while backlogged.
from queue import Queue
from command_deck_pipe import UNCHANGED_HEARTBEAT_SECONDS
publisher=DeckPublisher.__new__(DeckPublisher)
publisher.process=Mock()
publisher.process.poll.return_value=None
publisher.stop=Event()
publisher.queue=Queue(maxsize=1)
publisher._last_queued_raw=publisher._last_queued_at=None
clock=[100.]
with patch("command_deck_pipe.time.monotonic",side_effect=lambda:clock[0]):
    first=frame(snapshot,bridge,age=1,bridge_open=True)
    assert publisher.publish(first)
    assert decode(publisher.queue.get_nowait())==first
    for index in range(1,20):
        clock[0]=100+index/10
        assert not publisher.publish(first)
        assert publisher.queue.empty()
    clock[0]=100+UNCHANGED_HEARTBEAT_SECONDS
    assert publisher.publish(first)  # heartbeat, not a new observation
    assert decode(publisher.queue.get_nowait())==first
    changed={**first,"commander":"Synthetic changed"}
    clock[0]+=.1
    assert publisher.publish(changed)  # changed data bypasses heartbeat delay
    assert publisher.publish(first)  # latest state replaces a backlogged frame
    assert decode(publisher.queue.get_nowait())==first
    assert publisher.queue.empty()
    publisher.stop.set()
    assert not publisher.publish(changed)
print("Command Deck duplicate suppression, freshness heartbeat, immediate changes and bounded latest-frame delivery passed")

# Native widgets also keep their existing text/colour across idle refreshes.
from command_ui import CommandShell,COLORS
shell=CommandShell.__new__(CommandShell)
variable,widget=Mock(),Mock()
shell.values={"health":[variable]}
shell.tones={"health":[widget]}
shell._display_values={}
shell._display_colors={}
for _ in range(20):
    shell.put("health","Serving","good")
variable.set.assert_called_once_with("Serving")
widget.configure.assert_called_once_with(fg=COLORS["good"])
shell.put("health","Waiting","warn")
assert variable.set.call_count==2 and widget.configure.call_count==2
shell.put("health","Waiting","good")
assert variable.set.call_count==2 and widget.configure.call_count==3
shell.put("health","Waiting")
assert widget.configure.call_count==3
print("Native recovery controls: unchanged display text and colour do not cross into Tk")

# The normal journal refresh and tray cadence share a single timestamp, but
# action receipts and changed updater progress are never throttled behind it.
from desktop import Desktop
app=SimpleNamespace(command_shell=Mock(),hud_bridge=None,last_snapshot=None,last_poll_at=None,
    command_deck_preview=None,advance_deck_focus=Mock())
with patch("desktop.time.monotonic",return_value=100.):
    Desktop.refresh_command_shell(app)
assert app._dashboard_refresh_at==100. and app.command_shell.refresh.call_count==1
app=SimpleNamespace(closed=False,update_controller=Mock(),refresh_update_controls=Mock(),tray=Mock(),
    pending_launch_hide=False,hidden=False,hide_button=Mock(),tray_checkbox=Mock(),tray_text=Mock(),
    command_deck_preview=Mock(),refresh_command_shell=Mock(),root=Mock(),_dashboard_refresh_at=100.)
app.tray_tick=lambda:Desktop.tray_tick(app)
app.tray.actions.return_value=None
app.tray.available.return_value=True
app.update_controller.poll.return_value=False
app.command_deck_preview.take_action.return_value=None
with patch("desktop.time.monotonic",return_value=100.2):
    Desktop.tray_tick(app)
    Desktop.tray_tick(app)
    app.refresh_command_shell.assert_not_called()
    app.hide_button.configure.assert_called_once_with(state="normal")
    app.tray_checkbox.configure.assert_called_once_with(state="normal")
    app.tray_text.set.assert_called_once_with("Tray available")
    app.command_deck_preview.take_action.return_value="updates"
    with patch("command_deck_actions.dispatch",return_value=True) as dispatch_action:
        Desktop.tray_tick(app)
        dispatch_action.assert_called_once_with(app,"updates")
    assert app.refresh_command_shell.call_count==1
    app.command_deck_preview.take_action.return_value=None
    app.update_controller.poll.return_value=True
    Desktop.tray_tick(app)
    assert app.refresh_command_shell.call_count==2 and app.refresh_update_controls.call_count==1
    app.tray.available.return_value=False
    Desktop.tray_tick(app)
    assert app.hide_button.configure.call_count==2
print("Scout shared refresh cadence, immediate action/update feedback and tray configuration changes passed")

# Updating after Elite exits normally is not an uncertain reporting failure.
# The final worker state, rather than a stale UI-side "active" flag, decides
# whether a one-shot resume receipt can be issued. Review rows remain intact.
from live_reporting import ReportingWorker
from update_ui import close_reporting_for_restart,credential_digest
from contextlib import closing
import sqlite3
with TemporaryDirectory() as folder:
    root=Path(folder)
    ledger=root/"capture-fixture.sqlite3"
    with closing(sqlite3.connect(ledger)) as db:
        with db:
            db.execute("CREATE TABLE receipts (id TEXT PRIMARY KEY,state TEXT)")
            db.executemany("INSERT INTO receipts VALUES(?,?)",[("a","acknowledged"),("b","review"),("c","deferred")])
    scope={"commander":"Pilot","directory":str(root.resolve())}
    for reason,active,blocked,settled,expected in (
        ("session_ended",False,False,True,True),
        ("capturing",True,False,True,True),
        ("journal_verification_lost",False,False,True,False),
        ("capturing",True,True,True,False),
        ("session_ended",False,True,True,False),
        ("session_ended",False,False,False,False),
    ):
        worker=ReportingWorker(root)
        reader=SimpleNamespace(directory=root,_caught_up=settled,partial_line=False,discarding=False,activity=None)
        capture=SimpleNamespace(active=active,reason=reason,send_blocked=blocked,commander="Pilot",
            transport=SimpleNamespace(_token="test-website-token",admin=True),
            _delivery_allowed=lambda:active or reason=="session_ended",close=Mock(),tick_delivery=Mock(),
            delivery_stop=Mock(),finish_delivery=Mock())
        reader.report_capture=capture
        worker.capture,worker.reader=capture,reader
        worker.begin_update_stop()
        assert worker.route_authority() is None and worker.mining_authority() is None
        if reason=="session_ended":
            worker.after_poll(reader,{"status":"observed","unread":False})
            capture.tick_delivery.assert_not_called()
        with patch("update_ui.matching_credential",return_value="test-website-token"):
            website,telemetry=close_reporting_for_restart(worker,root,scope)
        assert website==(credential_digest("test-website-token") if expected else None)
        assert telemetry is False and reader.report_capture is None and worker.capture is None
        capture.close.assert_called_once()
    # A final in-flight delivery may become uncertain before the stop worker
    # runs. Never carry website authority based on the earlier healthy state.
    worker=ReportingWorker(root)
    reader=SimpleNamespace(directory=root,_caught_up=True,partial_line=False,discarding=False,activity=None)
    capture=SimpleNamespace(active=True,reason="capturing",send_blocked=False,commander="Pilot",
        transport=SimpleNamespace(_token="test-website-token"),_delivery_allowed=lambda:True,close=Mock(),
        delivery_stop=Mock(),finish_delivery=Mock())
    worker.capture,worker.reader=capture,reader
    reader.report_capture=capture
    worker.begin_update_stop()
    def uncertain_receipt(*,wait=False):
        assert wait
        capture.send_blocked=True
    capture.finish_delivery.side_effect=uncertain_receipt
    with patch("update_ui.matching_credential",return_value="test-website-token"):
        assert close_reporting_for_restart(worker,root,scope)==(None,False)
    with closing(sqlite3.connect(ledger)) as db:
        assert db.execute("SELECT * FROM receipts ORDER BY id").fetchall()==[("a","acknowledged"),("b","review"),("c","deferred")]

# A paused website writer may install safely without a restore permission.
# An ordinary game shutdown carries only the qualified final worker result.
for result,scope_changed in ((("qualified-digest",True),False),((None,False),False),(("qualified-digest",True),True)):
    with TemporaryDirectory() as folder:
        root=Path(folder);stage=root/"stage"/"MongrelScoutSetup.exe";stage.parent.mkdir();stage.touch()
        owned_scope={"commander":"Pilot","directory":"journal"}
        scope=[owned_scope]
        stopped=Future()
        app=SimpleNamespace(preferences_root=root,reporting_owned=True,reporting_action=None,
            reporting=SimpleNamespace(capture=SimpleNamespace(active=False,send_blocked=result[0] is None,reason="session_ended")),
            hud_bridge=None,surveyor_action=None,pending_update_setup=None,close=Mock(),
            integration_scope=lambda:scope[0],request_update_reporting_stop=Mock(return_value=stopped),
            update_resume={"website":"old-build-digest"},website_dialog=None,raven_dialog=None,report_review_dialog=None)
        with patch("update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.write_resume") as receipt:
            controller=UpdateController(app)
            try:
                controller.offer={"sequence":999,"commit":"b"*40}
                controller.staged=stage
                assert controller.install() and controller.phase=="draining"
                receipt.assert_not_called();app.close.assert_not_called()
                assert not controller.poll()
                stopped.set_result(result)
                app.reporting_owned=False;app.reporting.capture=None
                if scope_changed:scope[0]={"commander":"Other","directory":"journal"}
                assert controller.poll() and controller.phase=="installing"
                receipt.assert_called_once()
                assert receipt.call_args.args[3]==(None if scope_changed else result[0])
                assert receipt.call_args.args[5] is (False if scope_changed else result[1])
                assert receipt.call_args.kwargs["wait_for_game"] is True
                assert app.update_resume is None
                app.close.assert_called_once()
            finally:controller.close()
print("Update while Elite is closed or website reporting needs review: final worker eligibility, paused writer installation, retained reports and scoped receipt passed")

# Do not open Setup if the final worker stop failed or protected receipt
# storage fails. A later retry can write the receipt without reviving capture.
with TemporaryDirectory() as folder:
    root=Path(folder);stage=root/"stage"/"MongrelScoutSetup.exe";stage.parent.mkdir();stage.touch()
    scope={"commander":"Pilot","directory":"journal"}
    future=Future()
    app=SimpleNamespace(preferences_root=root,reporting_owned=True,reporting_action=None,
        reporting=SimpleNamespace(capture=object()),hud_bridge=None,surveyor_action=None,
        pending_update_setup=None,close=Mock(),integration_scope=lambda:scope,
        request_update_reporting_stop=Mock(return_value=future),update_resume=None)
    with patch("update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.write_resume",side_effect=[OSError("disk"),None]) as receipt:
        controller=UpdateController(app)
        try:
            controller.offer={"sequence":999,"commit":"b"*40};controller.staged=stage
            assert controller.install()
            future.set_result(("qualified-digest",True))
            app.reporting_owned=False;app.reporting.capture=None
            assert controller.poll() and controller.phase=="ready" and controller.staged==stage
            app.close.assert_not_called()
            assert controller.install() and controller.phase=="installing"
            assert receipt.call_count==2 and app.request_update_reporting_stop.call_count==1
            app.close.assert_called_once()
        finally:controller.close()
print("Protected update receipt failure keeps the current installation and retries without reviving a writer")

# Updating while the game is closed can wait for fresh activity with the
# already-qualified normal restart policy, but only on the exact target build.
from update_ui import write_resume,take_resume,receipt_lifetime,RESTART_SECONDS,RESUME_NAME
with TemporaryDirectory() as folder:
    root=Path(folder);scope={"commander":"Pilot","directory":"journal"}
    offer={"sequence":999,"commit":"5"*40}
    codec=lambda raw,protect:raw # confined fixture, never production credentials
    with patch("update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.updater.BUILD_SEQUENCE",999),patch("update_ui.updater.BUILD_COMMIT","5"*40):
        write_resume(root,offer,scope,"scoped-digest",None,True,codec=codec,wait_for_game=True)
        receipt=take_resume(root,True,codec=codec,retain=True)
        assert receipt["kind"]=="restart" and receipt_lifetime(receipt)==RESTART_SECONDS
        assert receipt["scope"]==scope and receipt["website"]=="scoped-digest" and (root/RESUME_NAME).is_file()
        assert take_resume(root,True,codec=codec)["website"]=="scoped-digest"
        assert not (root/RESUME_NAME).exists()
print("Clean updater receipt can wait for later game activity under existing fresh-session restart rules")

# Local catalogue requests use a separate, strictly typed, rate-limited
# inherited pipe channel, not the protected desktop action dispatcher.
from map_browser import encode_request,decode_request,MapGate,MAX_WIRE
from threading import Event
request={"kind":"search","scope":"a"*32,"sequence":1,"query":"Test system"}
assert decode_request(encode_request(request))==request
for invalid in ({**request,"command":"updates"},{**request,"kind":"updates"},
    {**request,"scope":"private owner"},{**request,"query":"\n"},
    {**request,"query":"x"},{**request,"query":"x"*141},{**request,"sequence":True},
    {"kind":"set_home","scope":"a"*32,"sequence":1,"name":"Test","coordinates":[0,float("nan"),0]}):
    try:
        encode_request(invalid)
        raise AssertionError("Invalid map request accepted")
    except ValueError:pass
for raw in (b"map:{}",b"map:[]\n",b"map:"+b"x"*MAX_WIRE+b"\n",b"updates\n"):
    try:
        decode_request(raw)
        raise AssertionError("Invalid map frame accepted")
    except ValueError:pass
clock=[0.]
gate=MapGate(lambda:clock[0]);assert gate.accept(request) and not gate.accept(request)
clock[0]=.5;assert gate.accept(request)
publisher=DeckPublisher.__new__(DeckPublisher)
publisher.process=Mock(stdout=BytesIO(encode_request(request)+b"updates\n"))
publisher.stop=Event();publisher.ready=Event();publisher.close_requested=Event();publisher.channel_closed=Event()
publisher.map_requests=Queue(maxsize=1);publisher.map_gate=MapGate()
publisher.actions=Queue(maxsize=1);publisher.action_gate=ActionGate()
publisher._read_actions()
assert publisher.map_requests.get_nowait()==request and publisher.actions.get_nowait()=="updates"
assert publisher.channel_closed.is_set()
print("Private map request wire validation, bounded gate and independent desktop-action channel passed")

# Upgrade wishlists: factual costs, unique workspace scope, optimistic revision,
# qualified inventory, strict transport, and atomic local persistence.
from engineering_catalogue import DATA as ENG
from engineering_planner import (EngineeringWorkspace, EngineeringGate, requirements, coverage, validate_entry,
    encode_request as enc_eng, decode_request as dec_eng, owner_path, material_catalogue, PAGE_SIZE)
from tempfile import TemporaryDirectory
assert len(ENG["groups"])==48 and len(ENG["blueprints"])==85 and len(ENG["experimentals"])==86
assert len(ENG["equipment"])==14 and len(ENG["modifications"])==31
assert "Jixxed" in material_catalogue()["notice"]
for key,group in ENG["groups"].items():
    for bp in group["blueprints"]:
        grades=ENG["blueprints"][bp]["grades"]
        test_entry={"kind":"ship","equipment":key,"label":"","quantity":1,"from":0,"to":max(map(int,grades)),
            "blueprint":bp,"rolls":[1,2,3,4,5],"mods":[],"existingSlots":0}
        assert requirements([test_entry])[0]
    assert all(m in ENG["experimentals"] for m in group["experimentals"])
for key,item in ENG["equipment"].items():
    test_entry={"kind":item["kind"],"equipment":key,"label":"","quantity":1,"from":1,"to":5,
        "blueprint":"","rolls":[0]*5,"mods":[],"existingSlots":0}
    assert requirements([test_entry])[0] and all(m in ENG["modifications"] for m in item["mods"])
ship_entry={"kind":"ship","equipment":"powerPlants","label":"Albatross <test>","quantity":2,"from":0,"to":2,
    "blueprint":"PowerPlant_Armoured","rolls":[1,2,0,0,0],"mods":["special_powerplant_cooled"],"existingSlots":0}
suit_entry={"kind":"suit","equipment":"utilitysuit","label":"Maverick","quantity":1,"from":1,"to":2,
    "blueprint":"","rolls":[0]*5,"mods":["suit_increasedmeleedamage"],"existingSlots":0}
reqs,coins=requirements([ship_entry,suit_entry])
assert reqs["ship","wornshieldemitters"]==2 and reqs["ship","carbon"]==4 and reqs["ship","gridresistors"]==10
assert reqs["odyssey","suitschematic"]==1 and reqs["odyssey","microthrusters"]==8 and coins==0
assert requirements([ship_entry,ship_entry])[0]["ship","carbon"]==8
plasma={**ship_entry,"equipment":"pulseLasers","blueprint":"PulseLaser_ThermalPlasmaConversion","mods":[]}
assert requirements([plasma])[1]==80
stock={"status":"ready","rows":[{"key":"wornshieldemitters","count":1},{"key":"carbon","count":9}]}
ody={"locker":{"status":"ready"},"backpack":{"status":"ready"},"rows":[
    {"key":"microthrusters","locker":2,"backpack":1,"lockerMission":20,"backpackMission":20},
    {"key":"suitschematic","locker":0,"backpack":0}]}
rows,_=coverage([ship_entry,suit_entry],stock,ody)
bykey={r["key"]:r for r in rows}
assert (bykey["wornshieldemitters"]["owned"],bykey["wornshieldemitters"]["missing"])==(1,1)
assert bykey["carbon"]["missing"]==0 and bykey["microthrusters"]["missing"]==5 and bykey["suitschematic"]["missing"]==1
assert bykey["vanadium"]["owned"] is None
assert all(r["missing"] is None for r in coverage([ship_entry,suit_entry],{"status":"review"}, {**ody,"backpack":{"status":"review"}})[0])
for invalid_entry in ({**ship_entry,"quantity":True},{**ship_entry,"rolls":[1,0,0,0,0]},
    {**ship_entry,"blueprint":"Weapon_Efficient"},{**ship_entry,"mods":["special_powerplant_cooled","special_powerplant_toughened"]},
    {**suit_entry,"existingSlots":1},{**suit_entry,"mods":["weapon_backpackreloading"]},{**suit_entry,"to":1},
    {**suit_entry,"private":"secret"},{**ship_entry,"label":"x\n"}):
    try:validate_entry(invalid_entry);raise AssertionError("Invalid upgrade accepted")
    except ValueError:pass
with TemporaryDirectory() as d:
    a=(5,"Wolf <test>");b=(6,"Other");ws=EngineeringWorkspace(d)
    assert ws.view(a,{}) is None
    assert ws.request({"kind":"open","sequence":1},a)
    def call(kind,sequence,owner=a,**extra):
        view=ws.view(owner,{})
        return ws.request({"kind":kind,"sequence":sequence,"scope":view["scope"],"revision":view["revision"],**extra},owner)
    assert call("create",2,name="Albatross")
    plan=ws.view(a,{})["active"]
    stale_req={"kind":"add","sequence":3,"scope":ws.token,"revision":0,"plan":plan,"entry":ship_entry}
    assert not ws.request(stale_req,a) and ws.view(a,{})["result"]["ok"] is False
    assert call("add",4,plan=plan,entry=ship_entry)
    assert call("add",5,plan=plan,entry=suit_entry)
    v=ws.view(a,{"materialInventory":stock,"odysseyInventory":ody})
    assert v["short"]>=2 and v["unknown"]>0 and len(v["entries"])==2
    assert "engineering" not in frame(None,None,age=None)
    assert frame(snapshot,bridge,age=7,engineering=v)["engineering"]=={"status":"waiting"}
    assert len(encode(frame(snapshot,bridge,age=1,engineering=v)))<=MAX_FRAME+1
    assert "blueprints" not in v and "groups" not in v
    old_scope=ws.token;item=v["entries"][0]["id"]
    assert call("edit",6,plan=plan,item=item,entry={**ship_entry,"quantity":3})
    assert call("rename",7,plan=plan,name="Albatross refit")
    assert call("create",8,name="Triad")
    assert call("select",9,plan=plan)
    assert ws.view(b,{})["plans"]==[] and ws.token!=old_scope
    assert not ws.request({**stale_req,"scope":old_scope},b)
    assert ws.view(None,{})=={"status":"waiting"}
    assert ws.view(a,{})["plans"][0]["name"]=="Albatross refit"
    assert ws.request({"kind":"close","sequence":10},a) and ws.view(a,{}) is None
    assert not ws.request(stale_req,a)
    ws2=EngineeringWorkspace(d);ws2.request({"kind":"open","sequence":1},a)
    assert ws2.view(a,{})["entries"][0]["quantity"]==3
    assert ws2.view(a,{})["entries"][1]["label"]=="Maverick"
    path=owner_path(d,a[1]);path.write_text("invalid")
    ws3=EngineeringWorkspace(d);ws3.request({"kind":"open","sequence":1},a)
    assert ws3.view(a,{})=={"status":"storage_error"} and path.read_text()=="invalid"
request={"kind":"add","sequence":1,"scope":"a"*32,"revision":0,"plan":"b"*32,"entry":ship_entry}
assert dec_eng(enc_eng(request))==request
for value in ({**request,"scope":"../../secret"},{**request,"kind":"navigate"},{**request,"sequence":False},{**request,"raw":"private"}):
    try:enc_eng(value);raise AssertionError("Invalid planner request accepted")
    except ValueError:pass
clock=[0.];eg=EngineeringGate(lambda:clock[0]);assert eg.accept(request) and not eg.accept(request)
clock[0]=.25;assert eg.accept(request)
publisher=DeckPublisher.__new__(DeckPublisher)
publisher.process=Mock(stdout=BytesIO(enc_eng(request)+b"updates\n"));publisher.stop=Event();publisher.ready=Event();publisher.close_requested=Event();publisher.channel_closed=Event()
publisher.engineering_requests=Queue(maxsize=1);publisher.engineering_gate=EngineeringGate();publisher.actions=Queue(maxsize=1);publisher.action_gate=ActionGate()
publisher._read_actions()
assert publisher.engineering_requests.get_nowait()==request and publisher.actions.get_nowait()=="updates"
print("Engineering recipe coverage, live inventory unknown/mission handling, private wishlist storage, stale revisions and independent local request plane passed")

# Engineer task mapping, observed-access recommendations, local override
# persistence, and bounded active-only frame. No route side effects.
from engineer_catalogue import DATA as ED
from engineer_assignment import tasks,assignment_view,eligible,task_id,progress_view
from engineering_planner import validate_request as engineering_request
assert len(ED["engineers"])==38 and sum(e["kind"]=="ship" for e in ED["engineers"].values())==25
assert sum(e["kind"]=="odyssey" for e in ED["engineers"].values())==13
assert all(len(e["xyz"])==3 and e["station"] and e["system"] for e in ED["engineers"].values())
for group,menu in ENG["groups"].items():
    for bp in menu["blueprints"]:
        for grade in ENG["blueprints"][bp]["grades"]:
            choices=ED["shipGrades"][group][bp][grade]
            assert choices and all(str(e) in ED["engineers"] for e in choices),(group,bp,grade)
    for effect in menu["experimentals"]:
        assert effect in ED["experimentals"][group]
        if (group,effect)!=("multiCannons","special_phasing_sequence"):
            assert ED["experimentals"][group][effect]
assert ED["shipGrades"]["guardianPowerPlants"]["GuardianModule_Sturdy"]["1"]==[300110]
assert ED["shipGrades"]["fuelScoops"]["FuelScoop_Efficiency"]["5"]==[300150]
assert set(ED["shipGrades"]["pulseLasers"]["PulseLaser_ThermalPlasmaConversion"]["5"])=={300030,300280}
assert all(ED["ody"][mod] for mod in ENG["modifications"])
e1={"id":"1"*32,**ship_entry,"to":5,"rolls":[1,2,3,4,5]}
e2={"id":"2"*32,**suit_entry}
snapshot_eng={"engineerProgress":{"status":"observed","updatedAt":"2026-01-01T00:00:00Z","rows":{
    "300090":["unlocked",5,0],"300290":["unlocked",4,15],"300100":["unlocked",1,0],
    "400001":["unlocked",None,None],"400004":["invited",None,None]}},
    "navigationObservation":{"system":{"coordinates":[0,0,0]}}}
v=assignment_view([e1,e2],{},snapshot_eng)
grade,experimental,vendor,mod=v["work"]
assert set(grade["options"])=={300090,300290}
assert grade["suggested"]==300090 and experimental["suggested"]==300090
assert vendor["work"]=="vendor" and vendor.get("suggested") is None and vendor["options"]==[]
assert mod["suggested"]==400001 and set(mod["options"])=={400001,400004,400011}
assert eligible(v["progress"],300290,5)=="rank_up" and eligible(v["progress"],400004)=="invited"
assert eligible(v["progress"],300010,3)=="unknown"
assert assignment_view([e1],{task_id(grade):300290},snapshot_eng)["work"][0]["selected"]==300290
assert assignment_view([e1],{task_id(grade):300100},snapshot_eng)["work"][0].get("selected") is None
assert progress_view({"engineerProgress":{"status":"review","rows":{"300090":["unlocked",5,0]}}})==({},None)
with TemporaryDirectory() as d:
    owner=(5,"Engineer test");workspace=EngineeringWorkspace(d)
    workspace.request({"kind":"open","sequence":1},owner)
    def send(kind,seq,**extra):
        v=workspace.view(owner,snapshot_eng)
        return workspace.request({"kind":kind,"sequence":seq,"scope":v["scope"],"revision":v["revision"],**extra},owner)
    assert send("create",2,name="Assignment test")
    plan=workspace.store["active"]
    assert send("add",3,plan=plan,entry={k:v for k,v in e1.items() if k!="id"})
    view=workspace.view(owner,snapshot_eng)
    task=view["engineers"]["work"][0]
    key=task_id(task)
    assert not send("assign",4,plan=plan,task=key,engineer=300100)
    assert send("assign",5,plan=plan,task=key,engineer=300290)
    assert workspace.view(owner,snapshot_eng)["engineers"]["work"][0]["selected"]==300290
    restart=EngineeringWorkspace(d);restart.request({"kind":"open","sequence":1},owner)
    assert restart.view(owner,snapshot_eng)["engineers"]["work"][0]["selected"]==300290
    assert send("assign",6,plan=plan,task=key,engineer=None)
    assert workspace.view(owner,snapshot_eng)["engineers"]["work"][0].get("selected") is None
    assert send("assign",7,plan=plan,task=key,engineer=300290)
    assert send("edit",8,plan=plan,item=task["item"],entry={k:v for k,v in e1.items() if k!="id"})
    assert workspace.view(owner,snapshot_eng)["engineers"]["work"][0].get("selected") is None
    assert workspace.view((6,"Other"),snapshot_eng)["engineers"]["work"]==[]
    # Renderer frame carries only bounded work/provider IDs and observed rows.
    assert "engineers" in material_catalogue() and "shipGrades" not in material_catalogue()
for bad in (True,300999,"300090"):
    try:engineering_request({"kind":"assign","sequence":1,"scope":"a"*32,"revision":0,
         "plan":"b"*32,"task":"1"*32+":grade","engineer":bad});raise AssertionError("Invalid engineer identity")
    except ValueError:pass
print("Engineer directory, recipe-specific grades, access state, Odyssey vendor tasks and saved compatible overrides passed")
# A maximal Odyssey wishlist (five work units each) with worst-case
# Unicode labels remains inside the existing Deck frame budget.
fixture={**suit_entry,"label":"😀"*70,"quantity":20,"to":5,
    "mods":["suit_increasedmeleedamage","suit_adsmovementspeed","suit_improvedarmourrating","suit_improvedradar"]}
entries=[{"id":str(i).zfill(32),**fixture} for i in range(24)]
rows,coins=coverage(entries,{},{});view={"status":"ready","scope":"a"*32,"revision":1,"owner":"Wolf",
    "plans":[{"id":str(i).zfill(32),"name":"😀"*70,"count":24} for i in range(12)],"active":"0"*32,
    "entries":entries,"rows":rows[:40],"page":0,"total":len(rows),"more":False,"merc":coins,"covered":0,
    "short":0,"unknown":len(rows),"result":None,"engineers":assignment_view(entries,{},snapshot_eng)}
assert len(view["engineers"]["work"])==120
max_frame=frame(snapshot,bridge,age=1,engineering=view)
assert max_frame["engineering"]["status"]=="ready" and len(encode(max_frame))<=MAX_FRAME+1
print("Maximal 120-work-item planner remains within the local frame budget")

# Engineer itinerary: consolidation, explicit choices, actual start, exact
# bounded cover and open path, access review, dependencies, isolation and size.
from engineer_route import preview as engineer_preview,cover,order_workshops,route_length
from itertools import combinations,permutations
import random,math
position={i:(i%3*2,i//3*3,0) for i in range(1,8)}
start=(0,0,0)
rng=random.Random(258)
for _ in range(25):
    options=[sorted(rng.sample(list(position),rng.randint(1,4))) for i in range(8)]
    chosen,exact=cover(options,start,position)
    optimum=next(n for n in range(1,len(position)+1)
                 if any(all(set(c)&set(o) for o in options) for c in combinations(position,n)))
    assert exact and len(chosen)==optimum and all(chosen&set(o) for o in options)
    bounded,exact=cover(options,start,position,limit=0)
    assert not exact and all(bounded&set(o) for o in options)
pred={1:{4},2:{5}}
order,exact=order_workshops(position,start,position,pred)
best=min(route_length(x,start,position) for x in permutations(position)
         if all(x.index(p)<x.index(k) for k,ps in pred.items() for p in ps))
assert exact and math.isclose(route_length(order,start,position),best)
assert order_workshops([1,2],start,position,{1:{2},2:{1}})==(None,False)
large={i:(float(i%4),float(i//4),0) for i in range(15)}
order,exact=order_workshops(large,start,large,{0:{10}})
assert not exact and set(order)==set(large) and order.index(10)<order.index(0)
route_snap={**snapshot_eng,"navigationObservation":{"system":{"name":"Sol","coordinates":[0,0,0]}}}
def itinerary(entries,overrides=None,snap=route_snap,preference="local"):
    av=assignment_view(entries,overrides or {},snap)
    return engineer_preview(entries,av,snap,preference)
r=itinerary([e1,e2])
assert r["status"]=="preview" and r["origin"]=="Sol" and r["workshops"]==2
assert r["vendors"]==[2] and not r["deferred"]
assert sorted(i for s in r["stops"] for i,_ in s["jobs"])==[0,1,3]
assert all(not flags for s in r["stops"] for _,flags in s["jobs"])
assert r["coverExact"] and r["orderExact"]
assert itinerary([e1],snap=snapshot_eng)["status"]=="no_position"
# Pin the experimental to a different provider and place the starting point
# near it; grade zero must still visit the grade provider before the effect.
pin={e1["id"]+":grade":300090,e1["id"]+":experimental":300100}
r=itinerary([e1],pin)
assert [s["engineer"] for s in r["stops"]]==[300090,300100]
assert [j[0] for s in r["stops"] for j in s["jobs"]]==[0,1]
# Two opposite grade/effect dependencies force a revisit, never omit work.
e3={**e1,"id":"3"*32}
cyclic={e1["id"]+":grade":300090,e1["id"]+":experimental":300290,
        e3["id"]+":grade":300290,e3["id"]+":experimental":300090}
r=itinerary([e1,e3],cyclic)
flat=[i for stop in r["stops"] for i,_ in stop["jobs"]]
assert r["workshops"]==2 and len(r["stops"])==3 and not r["orderExact"]
assert any("remote_region" in flags for stop in r["stops"] for _,flags in stop["jobs"])
assert sorted(flat)==[0,1,2,3] and flat.index(0)<flat.index(1) and flat.index(2)<flat.index(3)
assert any("rank_up" in flags for stop in r["stops"] for _,flags in stop["jobs"])
assert any("blueprint_review" in flags for stop in r["stops"] for _,flags in stop["jobs"])
blocked={**route_snap,"engineerProgress":{"status":"observed","rows":{
    "300090":["barred",None,None],"300290":["invited",None,None],"300100":["unlocked",5,0]}}}
r=itinerary([e1],{e1["id"]+":grade":300090},blocked)
assert r["status"]=="no_visits" and r["deferred"]==[[0,"manual_barred"],[1,"blueprint_first"]]
r=itinerary([e1],snap={**route_snap,"engineerProgress":None})
assert r["workshops"]==1 and all("unknown" in flags for stop in r["stops"] for _,flags in stop["jobs"])
remote_ready={**route_snap,"engineerProgress":{"status":"observed","rows":{
    "300090":["unlocked",1,0],"300290":["unlocked",5,0]}}}
r=itinerary([e1],snap=remote_ready)
assert r["nearby"]=="Bubble / Witch Head" and r["stops"][0]["engineer"]==300090
r=itinerary([e1],snap=remote_ready,preference="all")
assert any(s["engineer"]==300290 for s in r["stops"]) and r["preference"]=="all"
# Explicit route request does not write the store or activate navigation;
# unchanged day-to-day frames preserve the preview, jumps mark it stale,
# revisions and commander changes erase it entirely.
with TemporaryDirectory() as d:
    a=(5,"Route owner");ws=EngineeringWorkspace(d);ws.request({"kind":"open","sequence":1},a)
    def route_send(kind,seq,**kw):
        v=ws.view(a,route_snap)
        return ws.request({"kind":kind,"sequence":seq,"scope":v["scope"],"revision":v["revision"],**kw},a)
    assert route_send("create",2,name="Itinerary")
    plan=ws.store["active"]
    assert route_send("add",3,plan=plan,entry={k:v for k,v in e1.items() if k!="id"})
    v=ws.view(a,route_snap);assert v["itinerary"] is None
    assert not route_send("route",4,plan="f"*32,preference="local")
    raw=owner_path(d,a[1]).read_bytes();rev=ws.store["revision"]
    req={"kind":"route","sequence":5,"scope":v["scope"],"revision":rev,"plan":plan,"preference":"local"}
    assert dec_eng(enc_eng(req))==req and ws.request(req,a)
    for bad in ("near",False,[],None):
        try:enc_eng({**req,"preference":bad});raise AssertionError("Invalid regional preference")
        except ValueError:pass
    v=ws.view(a,route_snap);r=v["itinerary"]
    assert not r["stale"] and r["status"]=="preview"
    assert owner_path(d,a[1]).read_bytes()==raw and ws.store["revision"]==rev
    jumped={**route_snap,"navigationObservation":{"system":{"name":"New","coordinates":[1,2,3]}}}
    assert ws.view(a,jumped)["itinerary"]=={**r,"stale":True}
    assert ws.view(a,blocked)["itinerary"]=={**r,"stale":True}
    assert ws.view(a,route_snap)["itinerary"]==r
    assert ws.request({**req,"sequence":6},a)
    v=ws.view(a,jumped);assert v["itinerary"]["origin"]=="New" and not v["itinerary"]["stale"]
    assert route_send("rename",7,plan=plan,name="Changed")
    assert ws.view(a,route_snap)["itinerary"] is None
    assert ws.view((6,"Different"),route_snap)["itinerary"] is None
    assert not ws.request(req,(6,"Different"))
    assert ws.request({"kind":"close","sequence":8},(6,"Different")) and ws.view(a,route_snap) is None
    assert set(Path(d).glob("*.json"))=={owner_path(d,a[1])}
# The maximal Odyssey wishlist carries all 120 indexed tasks/vendor rows
# with no duplicate whole entry objects or independent navigation writes.
view["itinerary"]=itinerary(entries)
max_frame=frame(snapshot,bridge,age=1,engineering=view)
assert max_frame["engineering"]["status"]=="ready" and len(encode(max_frame))<=MAX_FRAME+1
assert sum(len(s["jobs"]) for s in view["itinerary"]["stops"])+len(view["itinerary"]["vendors"])+len(view["itinerary"]["deferred"])==120
print("Engineer itinerary optimization, dependencies, explicit local preview, stale origin/access, scope, and maximal frame passed")

# Active engineering trip: explicit activation, frozen copy, separate progress,
# exact workshop dock, partial quantities, local navigation and privacy.
from engineering_trip import ActiveTrip,remaining_requirements,path_for,validate as validate_trip
from engineer_assignment import ENGINEERS
from copy import deepcopy
with TemporaryDirectory() as d:
    owner=(5,"Trip owner");w=EngineeringWorkspace(d)
    w.request({"kind":"open","sequence":1},owner)
    def send_trip(kind,seq,snap=route_snap,**extra):
        v=w.view(owner,snap)
        return w.request({"kind":kind,"sequence":seq,"scope":v["scope"],"revision":v["revision"],**extra},owner,snap,copied.append)
    copied=[]
    assert send_trip("create",2,name="Trip plan")
    plan=w.store["active"]
    assert send_trip("add",3,plan=plan,entry={k:v for k,v in e1.items() if k!="id"})
    assert send_trip("add",4,plan=plan,entry={k:v for k,v in e2.items() if k!="id"})
    assert send_trip("route",5,plan=plan,preference="local")
    v=w.view(owner,route_snap)
    preview=v["itinerary"];assert preview["previewId"]
    activate={"plan":plan,"preview":preview["previewId"],"trip":None,"tripRevision":0}
    assert not send_trip("trip_activate",6,**{**activate,"preview":"a"*32})
    assert not send_trip("trip_activate",7,snap=jumped,**activate)
    raw=owner_path(d,owner[1]).read_bytes()
    assert send_trip("trip_activate",8,**activate)
    trip=w.trip.trip;initial=deepcopy(trip)
    assert owner_path(d,owner[1]).read_bytes()==raw and not copied
    req,coins=requirements(initial["entries"])
    assert remaining_requirements(initial["entries"],tasks(initial["entries"]),initial["progress"])==(req,coins)
    assert path_for(d,owner[1]).exists()
    def trip_send(kind,seq,**extra):
        t=w.trip.trip
        return send_trip(kind,seq,trip=t["id"],tripRevision=t["revision"],**extra)
    v=w.trip_hud_view(owner,route_snap);assert v["status"]=="active" and v["unitsDone"]==0 and v["visitsDone"]==0
    assert "id" not in v and "entries" not in v and "task" not in v["next"]["jobs"][0]
    assert trip_send("trip_copy",9);assert copied==[v["next"]["system"]]
    assert w.trip.trip["revision"]==initial["revision"]
    i=next(i for i,s in enumerate(trip["stops"]) if s["engineer"] in ENGINEERS or str(s["engineer"]) in ENGINEERS)
    eng=ENGINEERS[str(trip["stops"][i]["engineer"])]
    actual={**route_snap,"navigationObservation":{"system":{"name":eng["system"],"address":eng["systemAddress"],"coordinates":eng["xyz"]}},
            "hudObservation":{"station":{"marketId":eng["marketId"],"name":eng["station"]}}}
    wrong={**actual,"hudObservation":{"station":{"marketId":"999"}}}
    assert w.trip_hud_view(owner,wrong)["visitsDone"]==0
    dock=w.trip_hud_view(owner,actual)
    assert dock["visitsDone"]==1 and dock["unitsDone"]==0 and dock["next"]["docked"]
    assert w.trip_hud_view(owner,actual)["visitsDone"]==1
    # Arrival in the system, targeting the port or a same-name station is not a dock.
    task=trip["stops"][i]["jobs"][0]
    oldrev=w.trip.trip["revision"]
    assert trip_send("trip_progress",10,task=task,completed=1)
    assert not send_trip("trip_progress",11,trip=trip["id"],tripRevision=oldrev,task=task,completed=0)
    assert w.trip_hud_view(owner,route_snap)["unitsDone"]==1
    assert not trip_send("trip_progress",12,task=task,completed=20)
    req_after,_=remaining_requirements(w.trip.trip["entries"],tasks(w.trip.trip["entries"]),w.trip.trip["progress"])
    assert sum(req_after.values())<sum(req.values())
    assert trip_send("trip_progress",13,task=task,completed=0)
    assert w.trip_hud_view(owner,route_snap)["unitsDone"]==0
    assert trip_send("trip_skip",14,stop=i)
    assert w.trip_hud_view(owner,route_snap)["next"]["engineer"]!=eng["name"]
    assert trip_send("trip_restore",15,stop=i)
    assert w.trip_hud_view(owner,route_snap)["next"]["engineer"]==eng["name"]
    # Editing/removing the wishlist doesn't mutate the frozen trip.
    assert send_trip("rename",16,plan=plan,name="Renamed")
    assert w.trip.trip["name"]=="Trip plan" and w.trip.trip["entries"]==initial["entries"]
    assert w.request({"kind":"close","sequence":17},owner)
    assert w.view(owner,route_snap) is None
    assert w.trip_hud_view(owner,route_snap)["visitsDone"]==1
    other=EngineeringWorkspace(d)
    assert other.trip_hud_view((6,"Other"),route_snap)=={"status":"none"}
    assert other.trip_hud_view(owner,route_snap)["unitsDone"]==0
    assert other.trip_hud_view(None,route_snap) is None
    w.request({"kind":"open","sequence":18},owner)
    assert w.view(owner,route_snap)["mode"]=="trip" and w.view(owner,route_snap)["trip"]["name"]=="Trip plan"
    assert send_trip("trip_mode",55,mode="planner")
    assert w.view(owner,route_snap)["mode"]=="planner" and "jobs" not in w.view(owner,route_snap)["trip"]
    assert send_trip("trip_mode",56,mode="trip")
    for j,t in enumerate(tasks(w.trip.trip["entries"])):
        q=next(e["quantity"] for e in w.trip.trip["entries"] if e["id"]==t["item"])
        assert trip_send("trip_progress",19+j,task=j,completed=q)
    done=w.trip_hud_view(owner,route_snap);assert done["status"]=="complete" and done["next"] is None and done["shortageCount"]==done["unknownCount"]==0
    assert trip_send("trip_end",50)
    assert w.trip_hud_view(owner,route_snap)=={"status":"none"}
    assert owner_path(d,owner[1]).exists()
# Maximal combined planner + frozen trip (long UTF-8 names and 120 jobs).
with TemporaryDirectory() as d:
    a=ActiveTrip(d);a.sync((1,"Stress"))
    a.activate({"id":"a"*32,"name":"😀"*70,"entries":entries},itinerary(entries),None,0)
    t=a.project(route_snap)
    plan_view={**view,"mode":"planner","trip":{k:t[k] for k in ("status","id","revision","name","unitsDone","unitsTotal")}}
    trip_view={"status":"ready","mode":"trip","scope":"a"*32,"revision":1,"owner":"Stress","active":"a"*32,"result":None,"trip":t}
    for v in (plan_view,trip_view):
        wire=frame(snapshot,bridge,age=1,engineering=v)
        assert wire["engineering"]["status"]=="ready" and len(encode(wire))<=MAX_FRAME+1
print("Active itinerary activation, frozen wishlist, exact docking, manual units, remaining costs, clipboard, skipped stops, restart and separate bounded frames passed")

# Check literal DOM lookups before the WebView2 qualification: a missing
# control used during script initialization disables the entire renderer.
from html.parser import HTMLParser
import re
class DeckIds(HTMLParser):
    def __init__(self):
        super().__init__(); self.ids=[]
    def handle_starttag(self, tag, attrs):
        value=dict(attrs).get("id")
        if value: self.ids.append(value)
deck=(Path(__file__).resolve().parents[1]/"standalone/scout/command_deck.html").read_text(encoding="utf-8")
parser=DeckIds(); parser.feed(deck)
assert len(parser.ids)==len(set(parser.ids)), "Duplicate static DOM IDs"
script=deck.split("<script>",1)[1]
missing=set(re.findall(r'\$\("([^"]+)"\)',script))-set(parser.ids)
assert not missing, f"Missing static DOM IDs: {sorted(missing)}"
assert {"eng-trip","eng-trip-title","eng-trip-status","eng-trip-summary","eng-trip-next","eng-trip-nav",
        "eng-trip-copy","eng-trip-skip","eng-trip-stop-list","eng-trip-jobs","eng-trip-page",
        "eng-trip-prev","eng-trip-nextpage","eng-trip-materials","eng-trip-end","eng-planbar"}<=set(parser.ids)
print("Command Deck static DOM bindings passed")

# Current ship engineering and explicit target-build import (no network,
# no arbitrary data over the renderer request pipe).
from ship_engineering import import_build, compare_build, CurrentShipEngineering
from copy import deepcopy
def fitted(slot,item,bp=None,level=0,quality=1,effect=None):
    mod={"Slot":slot,"Item":item}
    if bp:mod["Engineering"]={"BlueprintName":bp,"Level":level,"Quality":quality,"ExperimentalEffect":effect}
    return mod
stock_modules=[
    fitted("FrameShiftDrive","Int_Hyperdrive_Size5_Class5","FSD_LongRange",3,.5,"special_fsd_heavy"),
    fitted("PowerPlant","Int_Powerplant_Size5_Class5","PowerPlant_Armoured",5,1,"special_powerplant_cooled"),
    fitted("LargeHardpoint1","Hpt_MultiCannon_Gimbal_Large","MC_Overcharged",5,1,"special_auto_loader"),
    fitted("LargeHardpoint2","Hpt_MultiCannon_Gimbal_Large"),
    fitted("Slot01_Size3","Int_CargoRack_Size3_Class1"),
]
target_modules=[
    fitted("frameshiftdrive","int_hyperdrive_size5_class5","fsd_longrange",5,1,"special_fsd_heavy"),
    fitted("powerplant","int_powerplant_size5_class5","powerplant_armoured",5,1,"special_powerplant_cooled"),
    fitted("largehardpoint2","hpt_multicannon_gimbal_large","mc_overcharged",5,1,"special_auto_loader"),
    fitted("largehardpoint1","hpt_multicannon_gimbal_large","mc_overcharged",5,1,"special_corrosive_shell"),
    fitted("slot02_size2","int_future_module","FSD_LongRange",5),
    fitted("slot01_size3","int_cargorack_size3_class1"),
]
def export(app="EDSY",modules=target_modules,ship="Krait_MkII"):
    return json.dumps([{"header":{"appName":app,"appVersion":"test"},"data":{"Ship":ship,"ShipName":"Refit <safe>","Modules":modules}}])
tracker=CurrentShipEngineering()
t="2026-10-01T12:00:00Z"
tracker.observe({"event":"LoadGame","timestamp":t,"Commander":"Wolf","ShipID":7},"Wolf")
tracker.observe({"event":"Loadout","timestamp":t,"ShipID":7,"Ship":"krait_mkii","ShipName":"Triad","Modules":stock_modules},"Wolf")
current=tracker.snapshot()
assert current["status"]=="ready" and len(current["rows"])==5
def verify_ship_export():
    import base64, gzip
    from urllib.parse import unquote
    from types import SimpleNamespace
    from desktop import Desktop
    from engineering_planner import validate_request
    modules = deepcopy(stock_modules)
    modules.extend([fitted("Armour","krait_mkii_armour_grade1"), fitted("MainEngines","int_engine_size6_class5"),
                    fitted("LifeSupport","int_lifesupport_size4_class2"), fitted("Radar","int_sensors_size6_class2"),
                    fitted("FuelTank","int_fueltank_size5_class3"),fitted("PowerDistributor","int_powerdistributor_size7_class5")])
    for item in modules:
        item.update(On=True, Priority=2, PrivateNote="PRIVATE", Health=.98, Value=500000)
    modules[1]["On"]=False
    modules[0]["Engineering"].update(EngineerID=300100,BlueprintID=1234,Engineer="PRIVATE",
        Modifiers=[dict(Label="FSDOptimalMass",Value=1300.5,OriginalValue=1000.0,LessIsGood=False,Secret="PRIVATE")])
    event={"event":"Loadout","timestamp":t,"ShipID":7,"Ship":"krait_mkii","ShipName":"PRIVATE",
           "ShipIdent":"PRIVATE","FID":"PRIVATE","Balance":7000,"StarSystem":"PRIVATE",
           "Modules":modules+[dict(Slot="Decal1", Item="PRIVATE")]}
    ship=CurrentShipEngineering()
    ship.observe({"event":"LoadGame","timestamp":t,"Commander":"Pilot","ShipID":7},"Pilot")
    ship.observe(event,"Pilot")
    raw=ship.snapshot()
    assert "Modifiers" not in json.dumps(raw) and "Modules" not in json.dumps(raw)
    token=raw["exportToken"]
    exported=ship.export("Pilot",token,"json")
    expected=json.loads(exported)
    assert set(expected)=={"event","Ship","Modules"} and "PRIVATE" not in exported
    assert len(expected["Modules"])==len(modules) and expected["Modules"][1]["On"] is False
    assert expected["Modules"][0]["Priority"]==2 and "Health" not in exported
    detail=expected["Modules"][0]["Engineering"]
    assert detail["Quality"]==.5 and detail["Level"]==3 and detail["ExperimentalEffect"]=="special_fsd_heavy"
    assert detail["Modifiers"]==[dict(Label="FSDOptimalMass",Value=1300.5,OriginalValue=1000.0,LessIsGood=False)]
    for fmt,prefix in (("edsy","https://edsy.org/#/I="),("coriolis","https://coriolis.io/import?data=")):
        link=ship.export("Pilot",token,fmt)
        assert link.startswith(prefix)
        decoded=gzip.decompress(base64.urlsafe_b64decode(unquote(link[len(prefix):])))
        assert json.loads(decoded)==expected
        assert import_build(link)["rows"]==import_build(exported)["rows"]
    for who,key,target in (("Other",token,"json"),("Pilot","a"*32,"edsy"),("Pilot",token,"custom")):
        try:ship.export(who,key,target)
        except ValueError:pass
        else:raise AssertionError("Unverified planner request")
    with TemporaryDirectory() as folder:
        owner=(1,"Pilot")
        state={**snapshot,"shipEngineering":raw}
        workspace=EngineeringWorkspace(folder)
        workspace.request({"kind":"open","sequence":1},owner)
        copied=[]
        app=SimpleNamespace(root=None,closed=False,command_deck_preview=True,engineering_workspace=workspace,
            last_snapshot=state,engineering_scope=lambda:owner,copy_route_system=copied.append,
            reader=SimpleNamespace(inventory=SimpleNamespace(ship_engineering=ship)))
        def send_export(kind,seq,**params):
            v=workspace.view(owner,state)
            return Desktop.request_engineering(app,dict(kind=kind,sequence=seq,scope=v["scope"],
                revision=v["revision"],**params))
        assert send_export("trip_mode",2,mode="ship")
        view=workspace.view(owner,state)
        assert view["ship"]["exportToken"]==token and "Modifiers" not in json.dumps(view)
        for seq,fmt in enumerate(("json","edsy","coriolis"),3):
            assert send_export("ship_export",seq,format=fmt,token=token)
            assert copied[-1]==ship.export("Pilot",token,fmt) and workspace.result["ok"]
        assert not workspace.store["plans"]
        workspace.trip_hud_view(owner,state)
        assert send_export("ship_fleet_select",6,ship=7)
        assert "exportToken" not in workspace.view(owner,state)["ship"]
        assert not send_export("ship_export",7,format="json",token=token)
        assert send_export("ship_fleet_select",8,ship=None)
        app.root=SimpleNamespace(clipboard_get=lambda:export())
        assert send_export("ship_preview",9,compare=False)
        assert "exportToken" not in workspace.view(owner,state)["ship"]
        assert not send_export("ship_export",10,format="json",token=token)
        assert send_export("ship_clear",11)
        for wrong in ({"format":"https://example.invalid/"},{"token":0},{"build":"untrusted"}):
            request=dict(kind="ship_export",sequence=6,scope=view["scope"],revision=view["revision"],format="edsy",token=token)
            try:validate_request({**request,**wrong})
            except ValueError:pass
            else:raise AssertionError("Accepted arbitrary export request")
        ship.observe({"event":"ModuleSwap","timestamp":t},"Pilot")
        assert not send_export("ship_export",12,format="edsy",token=token) and len(copied)==3
        ship.observe(event,"Pilot")
        assert not send_export("ship_export",13,format="edsy",token=token) and len(copied)==3
        state["shipEngineering"]=ship.snapshot()
        assert send_export("ship_export",14,format="edsy",token=state["shipEngineering"]["exportToken"])
        assert len(copied)==4
        ship.observe({"event":"Shutdown","timestamp":t},"Pilot")
        assert "exportToken" not in ship.snapshot()
    for hull in ("mev_rhino","testbuggy","Empire_Fighter","combat_srv"):
        ship=CurrentShipEngineering()
        ship.observe({"event":"LoadGame","timestamp":t,"Commander":"Pilot","ShipID":7},"Pilot")
        ship.observe({**event,"Ship":hull},"Pilot")
        assert "exportToken" not in ship.snapshot()
    for incomplete in (modules[:-1], [{**modules[0],"Priority":False},*modules[1:]],
                       [{**modules[0],"On":None},*modules[1:]]):
        ship.observe({**event,"Modules":incomplete},"Pilot")
        assert "exportToken" not in ship.snapshot()
    print("Fitted ship exports: both planner formats, JSON, clipboard boundary, identity and stale state passed")
verify_ship_export()
for app in ("EDSY","Coriolis"):
    target=import_build(export(app))
    compared=compare_build(target,current,True)
    rows={r["slot"]:r for r in compared["rows"]}
    assert rows["frameshiftdrive"]["from"]==2 and rows["powerplant"]["state"]=="complete"
    assert rows["largehardpoint2"]["from"]==0 and rows["largehardpoint1"]["from"]==5
    assert rows["slot02_size2"]["state"]=="review" and compared["ignored"]==1
    entries={e["equipment"]:e for e in compared["entries"]}
    assert entries["frameShiftDrives"]["rolls"]==[0,0,3,4,5] and not entries["frameShiftDrives"]["mods"]
    assert all(validate_entry(e) for e in compared["entries"])
    blank=compare_build(target,current,False)
    assert len(blank["entries"])==4 and all(e["from"]==0 for e in blank["entries"])
try:compare_build(import_build(export(ship="Anaconda")),current,True);raise AssertionError("Compared different hulls")
except ValueError:pass
# Same slot but different variant or blueprint cannot receive credit.
other=import_build(export(modules=[fitted("FrameShiftDrive","Int_Hyperdrive_Overcharge_Size5_Class5","FSD_LongRange",5)]))
assert compare_build(other,current,True)["entries"][0]["from"]==0
other=import_build(export(modules=[fitted("FrameShiftDrive","Int_Hyperdrive_Size5_Class5","FSD_FastBoot",5)]))
assert compare_build(other,current,True)["entries"][0]["from"]==0
for bad in ("https://edsy.org/#/L=foo","["+" "*300000+"]","[{},{}]",'{"Ship":"x","Ship":"y","Modules":[]}',export(modules=[target_modules[0],target_modules[0]])):
    try:import_build(bad);raise AssertionError("Invalid import accepted")
    except ValueError:pass
native={"name":"Coriolis <refit>","ship":"Krait Mk II","components":{"standard":{"powerPlant":{"class":5,"rating":"A","blueprint":{"fdname":"PowerPlant_Armoured","grade":5,"special":{"id":3,"edname":"special_powerplant_cooled"}}}},"hardpoints":[{"group":"Multi-Cannon","modifications":{"damage":1}}],"utility":[],"internal":[]}}
n=import_build(json.dumps(native));assert not n["exact"]
assert compare_build(n,current,False)["entries"][0]["equipment"]=="powerPlants"
assert compare_build(n,current,False)["rows"][1]["state"]=="review"
try:compare_build(n,current,True);raise AssertionError("Inexact native match credited")
except ValueError:pass
# Offline direct-link imports: EDMC/Inara interchange payloads retain exact
# SLEF identity; native wire positions qualify only through pinned exact maps.
import gzip, struct, zlib
from urllib.parse import quote
from ship_engineering import validated_target

def packed(payload):
    return quote(base64.urlsafe_b64encode(payload).decode(),safe="")

slef_payload=export().encode()
for link in (
    "https://edsy.org/#/I="+packed(gzip.compress(slef_payload)),
    "https://edsy.org/beta/#/I="+packed(gzip.compress(slef_payload)),
    "https://edsy.org/import?import="+packed(zlib.compress(slef_payload)),
    "https://edsy.org/import?import="+quote(export(),safe=""),
    "https://coriolis.io/import?data="+packed(gzip.compress(slef_payload)),
    "https://coriolis.io/import?data="+quote(export(),safe=""),
    "https://coriolis.io/import?bn=Named+build&data="+packed(gzip.compress(slef_payload)),
):
    decoded=validated_target(import_build(link))
    assert decoded["exact"] and decoded["source"].endswith("import link")
    assert decoded["rows"]==import_build(export())["rows"]
    assert compare_build(decoded,current,True)["entries"]==compare_build(import_build(export()),current,True)["entries"]

# Real v20 public Panther Clipper hash (Dec 2026); name replaced for fixture.
# Verify a known ordinary SCO blueprint and that unsupported expanded cargo
# recipes do not become fabricated wishlist entries.
edsy_link="https://edsy.org/#/L=K-00000H4C0S00,,mpUEBG04EBG04EBG04EBG04,9p310ADJ14ASw04Ag-G45G_W0Au604BAE04BMk04Bfo14,,0D8140DI140Ba140Bk140AAH43G_W00AAH43G_W052g0408cH43G_W008cH43G_W0072142-u040nF04,Panther_0test"
edsy_target=validated_target(import_build(edsy_link))
assert edsy_target["name"]=="Panther test" and edsy_target["hull"]=="panthermkii"
assert edsy_target["source"]=="EDSY share link (mapped)" and edsy_target["exact"]
assert edsy_target["rows"][0]["slot"]=="frameshiftdrive" and edsy_target["rows"][0]["item"]=="int_hyperdrive_overcharge_size7_class5"
assert [r["slot"] for r in edsy_target["rows"][1:]]==["slot03_size6","slot04_size6","slot06_size5","slot07_size5"]
edsy_preview=compare_build(edsy_target,current,False)
assert len(edsy_preview["entries"])==1 and edsy_preview["entries"][0]["equipment"]=="frameShiftDrivesSCO"
assert edsy_preview["entries"][0]["blueprint"]=="FSD_LongRange" and edsy_preview["entries"][0]["to"]==5
assert sum(row["state"]=="review" for row in edsy_preview["rows"])==4

# Coriolis A-format binary records use explicit blueprint, grade and effect
# IDs. This independently constructed Krait fixture exercises real provider
# module IDs, including an auto-loader whose experimental ID is zero.
cor_code="A0"+"pptkFflfduspf5"+"7l"+"-"*8+"4f"+"-"*9+"..."
def cor_record(slot,fields):
    return struct.pack("b",slot)+b"".join(struct.pack("<bi",tag,val) for tag,val in fields)+b"\xff"
def cor_link(data,code=cor_code):
    return "https://coriolis.io/outfit/krait_mkii?code="+quote(code+base64.b64encode(gzip.compress(data)).decode(),safe="")+"&bn=Krait%20refit"
cor_body=(cor_record(1,[(-2,62),(-3,5),(-4,125)])+
          cor_record(3,[(-2,26),(-3,5),(-4,120)])+
          cor_record(8,[(-2,88),(-3,5),(-4,0)])+
          cor_record(17,[(1,24)])+b"\xff"+b"\x00"*4)
cor_target=validated_target(import_build(cor_link(cor_body)))
assert cor_target["name"]=="Krait refit" and cor_target["exact"] and cor_target["source"]=="Coriolis share link (mapped)"
assert cor_target["hull"]=="krait_mkii"
assert [r["slot"] for r in cor_target["rows"]]==["powerplant","frameshiftdrive","largehardpoint1","slot01_size6"]
cor_preview=compare_build(cor_target,current,False)
assert [(e["equipment"],e["blueprint"],e["mods"]) for e in cor_preview["entries"]]==[
    ("powerPlants","PowerPlant_Armoured",["special_powerplant_cooled"]),
    ("frameShiftDrives","FSD_LongRange",["special_fsd_heavy"]),
    ("multiCannons","MC_Overcharged",["special_auto_loader"])]
assert cor_preview["rows"][-1]["state"]=="review"
assert validated_target(import_build(cor_link(b"\xff",cor_code.replace("Ff","5O"))))["exact"]
pre=compare_build(import_build(cor_link(b"\xff",cor_code.replace("Ff","5O"))),current,False)
assert len(pre["rows"])==1 and pre["rows"][0]["state"]=="review" and not pre["entries"]
for token in ("7X","7Y"):
    cargo_target=validated_target(import_build(cor_link(b"\xff",cor_code.replace("4f",token))))
    cargo_preview=compare_build(cargo_target,current,False)
    assert len(cargo_preview["rows"])==1 and cargo_preview["rows"][0]["state"]=="review" and not cargo_preview["entries"]
    assert cargo_target["exact"]
# Matching exact live module identities can now subtract work and bind
# progress, but a different class, slot, experimental or hull cannot.
compared=compare_build(cor_target,current,True)
by_slot={r["slot"]:r for r in compared["rows"]}
assert by_slot["powerplant"]["from"]==0 # observed size5, target size7
assert by_slot["frameshiftdrive"]["from"]==2
assert by_slot["largehardpoint1"]["state"]=="complete"
assert by_slot["slot01_size6"]["state"]=="review"
assert compare_build(cor_target,{**current,"status":"historical"},True,historical=True)["historical"]
try:compare_build(edsy_target,current,True);raise AssertionError("Wrong hull credited")
except ValueError:pass
panther=CurrentShipEngineering()
panther.observe({"event":"LoadGame","timestamp":t,"Commander":"Wolf","ShipID":11},"Wolf")
panther.observe({"event":"Loadout","timestamp":t,"ShipID":11,"Ship":"PantherMkII",
                 "Modules":[fitted("FrameShiftDrive","int_hyperdrive_overcharge_size7_class5","FSD_LongRange",3,1)]},"Wolf")
pcomparison=compare_build(edsy_target,panther.snapshot(),True)
assert pcomparison["entries"][0]["from"]==3 and sum(r["state"]=="review" for r in pcomparison["rows"])==4
for target in (edsy_target,cor_target):
    assert validated_target(target)==target
    for bad_target in ({**target,"source":target["source"].replace(" (mapped)","")},
                       {**target,"rows":[{**target["rows"][0],"slot":"not_a_journal_slot"}]},
                       {**target,"rows":[{**target["rows"][0],"item":"not_a_provider_item"}]}):
        try:validated_target(bad_target);raise AssertionError("Unqualified saved native mapping accepted")
        except ValueError:pass
# Disagreement between Coriolis and EDSY's Type-8 hardpoint orders blocks
# current comparison rather than guessing an ordinal.
type8_code="A0"+"pptkFflfduspf5"+"24"+"-"*9+"-"*10+"..."
type8_link=cor_link(cor_record(8,[(-2,88),(-3,5),(-4,0)])+b"\xff",type8_code).replace("krait_mkii","type_8_transport")
unknown=validated_target(import_build(type8_link))
assert not unknown["exact"] and compare_build(unknown,current,False)["entries"][0]["from"]==0
try:compare_build(unknown,{**current,"hull":"type8"},True);raise AssertionError("Conflicting slot numbering granted credit")
except ValueError:pass
try:validated_target({**unknown,"exact":True});raise AssertionError("Legacy native record promoted to exact")
except ValueError:pass
# EDSY's explicit Type-8 slot-name override and sparse gap encoding preserve
# the fourth hardpoint's actual identity, not smallhardpoint3.
from ship_build_links import _ALPHABET
def digits(n,width):
    return "".join(_ALPHABET[(n>>(6*i))&63] for i in reversed(range(width)))
head=digits(37,1)+"0"+"000"+"000"+digits(49180,3)+"00"
weapon=digits(72171,3)+"G0"+digits((5<<7)|(5<<4)|1,2)+digits(4000,2)+"0"
type8_edsy="https://edsy.org/#/L=K"+",".join([head,digits(199903,3)+weapon,"","","",""])
ty8=validated_target(import_build(type8_edsy))
assert ty8["exact"] and ty8["rows"][0]["slot"]=="smallhardpoint4"
wrong_slot=CurrentShipEngineering()
wrong_slot.observe({"event":"LoadGame","timestamp":t,"Commander":"Wolf","ShipID":12},"Wolf")
wrong_slot.observe({"event":"Loadout","timestamp":t,"ShipID":12,"Ship":"Type8","Modules":[
    fitted("SmallHardpoint3","hpt_multicannon_gimbal_small","MC_Overcharged",5,1,"special_auto_loader")]}, "Wolf")
assert compare_build(ty8,wrong_slot.snapshot(),True)["entries"][0]["from"]==0
# A real older public Coriolis link omits the final PAS and appends
# ship-settings data after the four ship fields. No network request needed.
older_public="https://coriolis.io/outfit/krait_mkii?code=A0pstkFflidussf51515152g2g0c0204044f0504Ce03C02t6b6q.Iw18eQ%3D%3D.Aw18eQ%3D%3D.H4sIAAAAAAAAAz2OOwrCUBBFx8T4SQiPhBiClZ%2BnuAUrSxvdipWIRRrB0t7WBbgYC0sLF%2BAKJJnxTsA3xeHCPVymxSsiqn2gKoHeKyAy9iuSL0Ii8Th3%2FR4wZSWSpbXIQPtihGZ6MzB9Hjrz%2BDfTR5cou8cwz2gk4KWTTkD%2FySLhBUtjTRNNM01zTWJ47fQrEG3aGH5jONFU6LNWkyS8deYO8ApIHf0uij2i5AA0H9uP6kLN%2FQAmJ9DH%2FgAAAA%3D%3D.EweloBhBGaDoBsIAcoCmBDA5gGzSGCIkKUoA"
old_target=validated_target(import_build(older_public))
assert old_target["exact"] and [r["slot"] for r in old_target["rows"]]==[
    "powerplant","mainengines","frameshiftdrive","powerdistributor","tinyhardpoint3","slot01_size6"]
assert all(r["grade"]==3 for r in old_target["rows"])
assert validated_target(import_build(older_public.replace("coriolis.io","coriolis.edcd.io")))==old_target
# Caspian Explorer has six armour choices. The provider's A5 index is
# valid for this particular hull only, and resolves to its verified item.
caspian=cor_link(cor_record(0,[(-2,7),(-3,5)])+b"\xff","A5"+"-"*(7+13+15)+"...").replace("krait_mkii","explorer_nx")
caspian_target=validated_target(import_build(caspian))
assert caspian_target["exact"] and caspian_target["rows"][0]["item"]=="explorer_nx_armour_reactive"
assert caspian_target["rows"][0]["issue"] and not compare_build(caspian_target,current,False)["entries"]
try:import_build(caspian.replace("explorer_nx","krait_mkii"));raise AssertionError("Unsupported armour index accepted")
except ValueError:pass
legacy_target={"name":"Panther test","hull":"Panther Clipper Mk II","source":"EDSY share link","exact":False,
               "rows":[{**edsy_target["rows"][0],"slot":"core4","item":"EDSY module 43711"}]}
assert validated_target(legacy_target)==legacy_target
# Every pinned ship layout must correspond to the reader's slot counts;
# unknown/future ships and conflicting groups intentionally fall back.
from ship_build_exact_ids import EDSY_JOURNAL_SHIPS,CORIOLIS_JOURNAL_SHIPS
from ship_build_link_ids import EDSY_SHIPS,CORIOLIS_SHIPS
for layouts,declared in ((EDSY_JOURNAL_SHIPS,EDSY_SHIPS),(CORIOLIS_JOURNAL_SHIPS,CORIOLIS_SHIPS)):
    for ident,(hull,groups,armour) in layouts.items():
        assert [len(group) for group in groups]==declared[ident][1]
        slots=[slot for group in groups for slot in group if slot is not None]
        assert len(slots)==len(set(slots)),(ident,slots)

# No URL fetches, arbitrary hosts, shortener resolution, ambiguous query,
# unbounded decompression, truncated native records, or unknown format fallback.
for bad_link in (
    "https://s.orbis.zone/example", "https://edsy.org.evil.test/#/I="+packed(gzip.compress(slef_payload)),
    "https://edsy.org@evil.test/#/I=abc", "https://user@edsy.org/#/I=abc",
    "http://coriolis.io/import?data=abc", "file:///C:/build.json", "https://edsy.org:443/#/I=abc",
    "https://coriolis.io/import?data=foo&data=bar", "https://coriolis.io/import?data=%ZZ",
    "https://edsy.org/#/I="+packed(gzip.compress(b"x"*300000)),
    "https://edsy.org/#/I="+packed(gzip.compress(slef_payload)+gzip.compress(b"{}")),
    "https://edsy.org/#/I="+packed(gzip.compress(slef_payload)[:-4]),
    edsy_link.replace("L=K","L=J"), edsy_link.replace("Ag-G45G_W0","Ag-G45G_W"),
    cor_link(cor_body[:-6]), cor_link(cor_record(1,[(-2,62),(-2,62),(-3,5)])+b"\xff"),
    cor_link(cor_record(9,[(-2,62),(-3,5)])+b"\xff"),
    cor_link(cor_record(1,[(-2,62),(-3,5)])+b"\xffgarbage"),
    cor_link(cor_body,cor_code.replace("A0","B0")), cor_link(cor_body,cor_code+"."),
):
    try:import_build(bad_link);raise AssertionError("Invalid build link accepted")
    except ValueError:pass

with TemporaryDirectory() as root:
    owner=(1,"Wolf");ws=EngineeringWorkspace(root);snap={**snapshot,"shipEngineering":current}
    ws.request({"kind":"open","sequence":1},owner)
    def link_request(kind,seq,read=None,**extra):
        v=ws.view(owner,snap)
        return ws.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,snap,read_build=read)
    assert link_request("trip_mode",2,mode="ship")
    assert not link_request("ship_preview",3,read=lambda:edsy_link,compare=True)
    assert link_request("ship_preview",4,read=lambda:edsy_link,compare=False)
    preview=ws.view(owner,snap)["ship"]["preview"]
    assert preview["remaining"]==1 and preview["complete"]==0 and preview["exact"]
    assert link_request("ship_save",5,preview=preview["id"])
    assert ws.view(owner,snap)["ship"]["savedBuilds"][0]["source"]=="EDSY share link (mapped)"
    assert not ws.store["plans"]
    assert link_request("ship_import",6,preview=preview["id"])
    assert len(ws.store["plans"])==1 and not ws.store["plans"][0].get("tracking")
    assert link_request("trip_mode",7,mode="ship")
    assert link_request("ship_preview",8,read=lambda:cor_link(cor_body),compare=True)
    preview=ws.view(owner,snap)["ship"]["preview"]
    assert preview["exact"] and preview["tracks"] and preview["remaining"]==2 and preview["complete"]==1
    assert link_request("ship_save",9,preview=preview["id"])
    assert link_request("ship_import",10,preview=preview["id"])
    tracked=ws.store["plans"][-1]
    assert {b["slot"] for b in tracked["tracking"].values()}=={"powerplant","frameshiftdrive"}
    assert all(b["shipId"]==7 for b in tracked["tracking"].values())
    refreshed=deepcopy(current);refreshed["timestamp"]="2026-10-01T12:10:00Z"
    fsd=next(r for r in refreshed["rows"] if r["slot"]=="frameshiftdrive");fsd.update(grade=5,quality=1)
    ws.trip_hud_view(owner,{**snap,"shipEngineering":refreshed})
    assert next(b for b in ws.store["plans"][-1]["tracking"].values() if b["slot"]=="frameshiftdrive")["credit"]==5
print("Offline EDSY/Coriolis mapped link identities, actual legacy share link, conflicting layout fallback, tracking and hostile input tests passed")

with TemporaryDirectory() as root:
    owner=(1,"Wolf");ws=EngineeringWorkspace(root);snap={**snapshot,"shipEngineering":current}
    ws.request({"kind":"open","sequence":1},owner)
    def send(kind,seq,at=snap,read=None,**extra):
        v=ws.view(owner,at)
        return ws.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,at,read_build=read)
    assert send("trip_mode",2,mode="ship")
    assert ws.view(owner,snap)["ship"]["current"]["name"]=="Triad"
    assert send("ship_preview",3,read=export,compare=True)
    v=ws.view(owner,snap);token=v["ship"]["preview"]["id"]
    assert not ws.store["plans"] and v["ship"]["preview"]["complete"]==1 and v["ship"]["preview"]["review"]==1
    assert len(encode(frame(snapshot,bridge,age=1,engineering=v)))<=MAX_FRAME+1
    assert "shipEngineering" not in frame(snap,bridge,age=1)
    changed={**snap,"shipEngineering":{**current,"revision":999}}
    assert ws.view(owner,changed)["ship"]["preview"]["stale"]
    assert not send("ship_import",4,at=changed,preview=token)
    assert not ws.store["plans"]
    assert send("ship_preview",5,read=export,compare=True)
    token=ws.view(owner,snap)["ship"]["preview"]["id"]
    assert send("ship_import",6,preview=token)
    v=ws.view(owner,snap)
    assert v["mode"]=="planner" and len(v["entries"])==3 and sum(e["from"] for e in v["entries"])==7
    assert ws.view((2,"Other"),snap)["plans"]==[]
    assert ws.view(owner,snap)["plans"][0]["count"]==3
tracker.observe({"event":"ModuleSwap","timestamp":t},"Wolf")
assert tracker.snapshot()["status"]=="review" and "rows" not in tracker.snapshot()
tracker.observe({"event":"Loadout","timestamp":t,"ShipID":7,"Ship":"krait_mkii","Modules":stock_modules},"Wolf")
assert tracker.snapshot()["status"]=="ready"
tracker.observe({"event":"Shutdown","timestamp":t},"Wolf")
assert tracker.snapshot()["status"]!="ready"
print("Ship engineering: explicit SLEF/native imports, exact-slot baseline, partial grade, effects, private preview, stale loadout rejection and atomic wishlist import passed")
# Large ships import atomically in bounded independent wishlists; a preview
# cannot overflow either the request pipe or the display frame.
many=[fitted("slot"+str(i),"int_powerplant_size5_class5","PowerPlant_Armoured",5) for i in range(48)]
with TemporaryDirectory() as root:
    ws=EngineeringWorkspace(root);owner=(1,"Wolf");snap={**snapshot,"shipEngineering":None}
    ws.request({"kind":"open","sequence":1},owner)
    def request_ship(kind,seq,**extra):
        v=ws.view(owner,snap)
        return ws.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},
                          owner,snap,read_build=lambda:export(modules=many))
    assert request_ship("trip_mode",2,mode="ship")
    assert request_ship("ship_preview",3,compare=False)
    v=ws.view(owner,snap)
    assert v["ship"]["preview"]["wishlistCount"]==2 and len(v["ship"]["rows"])==16 and v["ship"]["more"]
    assert request_ship("ship_page",4,page=2)
    assert not ws.view(owner,snap)["ship"]["more"]
    assert request_ship("ship_import",5,preview=v["ship"]["preview"]["id"])
    assert [len(p["entries"]) for p in ws.store["plans"]]==[24,24]
    assert len(encode(frame(snapshot,bridge,age=1,engineering=ws.view(owner,snap))))<=MAX_FRAME+1
# No private payload traverses the child process API; only a typed preview request.
for invalid in ({"kind":"ship_preview","compare":"true"},{"kind":"ship_preview","compare":True,"json":"secret"},
                {"kind":"ship_import","preview":"../../../"}):
    try:enc_eng({"scope":"a"*32,"revision":1,"sequence":1,**invalid});raise AssertionError("Unexpected payload accepted")
    except ValueError:pass
print("Large ship build atomic split, 16-row preview paging and narrow clipboard request validation passed")

# Reusable targets are persisted separately from wishlists and observations.
# The same target can be rechecked after a fresh journal loadout, including
# after application restart. A target never carries completed-credit state.
from ship_engineering import library_path,read_library,write_library,validated_target,MAX_SAVED_BUILDS
with TemporaryDirectory() as root:
    owner=(1,"Wolf");snap={**snapshot,"shipEngineering":current}
    ws=EngineeringWorkspace(root);ws.request({"kind":"open","sequence":1},owner)
    def saved_request(kind,seq,at=snap,read=None,**extra):
        v=ws.view(owner,at)
        return ws.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,at,read_build=read)
    assert saved_request("trip_mode",2,mode="ship")
    assert saved_request("ship_preview",3,read=export,compare=True)
    assert not library_path(root,"Wolf").exists()
    p=ws.view(owner,snap)["ship"]["preview"];assert not p["savedId"]
    assert saved_request("ship_save",4,preview=p["id"])
    v=ws.view(owner,snap)["ship"];saved_id=v["preview"]["savedId"]
    assert v["savedBuilds"][0]["id"]==saved_id and len(v["savedBuilds"])==1
    stored=read_library(library_path(root,"Wolf"))
    assert stored["builds"][0]["target"]==validated_target(import_build(export()))
    raw=library_path(root,"Wolf").read_text()
    assert not any(key in raw for key in ('"comparison"','"basis"','"shipId"','"currentGrade"','"entries"'))
    assert not ws.store["plans"]
    # Saving the same target twice is idempotent (no duplicate library entries).
    assert saved_request("ship_save",5,preview=p["id"]) and len(ws.view(owner,snap)["ship"]["savedBuilds"])==1
    # No second clipboard read is necessary to recheck a new loadout.
    upgraded=deepcopy(current);upgraded["revision"]+=1
    for row in upgraded["rows"]:
        if row["slot"]==current["rows"][0]["slot"]:row["grade"]=5;row["quality"]=1
    new_snap={**snap,"shipEngineering":upgraded}
    assert ws.view(owner,new_snap)["ship"]["preview"]["stale"]
    assert not saved_request("ship_import",6,at=new_snap,preview=p["id"])
    assert saved_request("ship_refresh",7,at=new_snap,preview=p["id"],compare=True)
    q=ws.view(owner,new_snap)["ship"]["preview"]
    assert q["id"]!=p["id"] and not q["stale"] and q["savedId"]==saved_id
    assert q["complete"]==2 and q["remaining"]==2
    assert not saved_request("ship_save",8,at=new_snap,preview=p["id"])
    # Failed refresh keeps the last preview, but prevents using stale credit.
    lost={**snap,"shipEngineering":{"status":"review","revision":999}}
    assert not saved_request("ship_refresh",9,at=lost,preview=q["id"],compare=True)
    assert ws.view(owner,lost)["ship"]["preview"]["stale"]
    assert ws.view(owner,lost)["ship"]["preview"]["id"]==q["id"]
    assert not saved_request("ship_import",10,at=lost,preview=q["id"])
    assert saved_request("ship_refresh",11,at=lost,preview=q["id"],compare=False)
    assert not ws.view(owner,lost)["ship"]["preview"]["comparison"]
    assert not ws.store["plans"]
    # Fresh workspace and same commander can reopen; another commander cannot.
    ws=EngineeringWorkspace(root);ws.request({"kind":"open","sequence":12},owner)
    assert saved_request("trip_mode",13,mode="ship")
    assert ws.view(owner,snap)["ship"]["savedBuilds"][0]["id"]==saved_id
    assert saved_request("ship_saved_open",14,build=saved_id,compare=True)
    v=ws.view(owner,snap)["ship"];assert v["preview"]["savedId"]==saved_id and v["preview"]["complete"]==1
    assert "savedBuilds" not in frame(snap,bridge,age=1)
    assert len(encode(frame(snap,bridge,age=1,engineering=ws.view(owner,snap))))<=MAX_FRAME+1
    other=(2,"Other")
    assert ws.view(other,snap)["plans"]==[]
    v=ws.view(other,snap)
    assert ws.request({"kind":"trip_mode","scope":v["scope"],"revision":v["revision"],"sequence":15,"mode":"ship"},other,snap)
    v=ws.view(other,snap);assert v["ship"]["savedBuilds"]==[]
    assert not ws.request({"kind":"ship_saved_open","scope":v["scope"],"revision":v["revision"],"sequence":16,
                           "build":saved_id,"compare":False},other,snap)
    assert saved_request("trip_mode",17,mode="ship")
    assert saved_request("ship_saved_open",18,build=saved_id,compare=True)
    v=ws.view(owner,snap)
    assert saved_request("ship_import",19,preview=v["ship"]["preview"]["id"])
    assert len(ws.store["plans"])==1
    old_plans=deepcopy(ws.store)
    assert saved_request("trip_mode",20,mode="ship")
    assert saved_request("ship_saved_open",21,build=saved_id,compare=True)
    assert saved_request("ship_saved_delete",22,build=saved_id)
    assert ws.store==old_plans and read_library(library_path(root,"Wolf"))["builds"]==[]
    v=ws.view(owner,snap)["ship"];assert v["preview"]["savedId"] is None and not v["savedBuilds"]
    assert not saved_request("ship_saved_open",23,build=saved_id,compare=False)
    # Corrupt storage is preserved and doesn't block the standard planner.
    path=library_path(root,"Wolf");path.write_text('{"schema":1,"builds":[')
    ws=EngineeringWorkspace(root);ws.request({"kind":"open","sequence":24},owner)
    assert ws.view(owner,snap)["plans"]
    assert saved_request("trip_mode",25,mode="ship")
    assert ws.view(owner,snap)["ship"]["savedError"]
    assert saved_request("ship_preview",26,read=export,compare=True)
    assert not saved_request("ship_save",27,preview=ws.view(owner,snap)["ship"]["preview"]["id"])
    assert path.read_text()=='{"schema":1,"builds":['
print("Saved target library: explicit persistence, deduplication, refresh without clipboard, stale credit refusal, commander isolation, restart, non-destructive deletion and corrupt-file preservation passed")

# Native builds remain inexact across persistence, unknown recipes remain
# excluded, and disk rows are revalidated before previewing.
assert validated_target(n)==n
with TemporaryDirectory() as root:
    path=library_path(root,"Wolf");empty=read_library(path)
    native_saved={"schema":1,"builds":[{"id":"b"*32,"target":n}]}
    written=write_library(path,native_saved,empty)
    assert read_library(path)==written and not written["builds"][0]["target"]["exact"]
    try:compare_build(written["builds"][0]["target"],current,True);raise AssertionError("Native saved build gained credit")
    except ValueError:pass
    try:write_library(path,empty,empty);raise AssertionError("Overwrote external library change")
    except ValueError:pass
    assert read_library(path)==written
    broken=deepcopy(written);broken["builds"][0]["target"]["rows"][0]["grade"]=99
    try:write_library(path,broken,written);raise AssertionError("Invalid saved grade")
    except ValueError:pass
    assert read_library(path)==written
    # Maximum ordinary summary and preview remain bounded, including Unicode.
    target=validated_target(import_build(export(modules=many)))
    crowded={"schema":1,"builds":[{"id":f"{i:032x}","target":{**target,"name":("🚀"*67)+str(i)}} for i in range(MAX_SAVED_BUILDS)]}
    write_library(path,crowded,written)
    ws=EngineeringWorkspace(root);owner=(1,"Wolf");snap={**snapshot,"shipEngineering":None}
    ws.request({"kind":"open","sequence":1},owner);v=ws.view(owner,snap)
    assert ws.request({"kind":"trip_mode","scope":v["scope"],"revision":v["revision"],"sequence":2,"mode":"ship"},owner,snap)
    v=ws.view(owner,snap);assert len(v["ship"]["savedBuilds"])==MAX_SAVED_BUILDS
    assert ws.request({"kind":"ship_saved_open","scope":v["scope"],"revision":v["revision"],"sequence":3,"build":f"{1:032x}","compare":False},owner,snap)
    v=ws.view(owner,snap);assert v["ship"]["preview"]["wishlistCount"]==2
    wire=frame(snap,bridge,age=1,engineering=v)
    assert wire["engineering"]["status"]=="ready" and len(encode(wire))<=MAX_FRAME+1
    # New target cannot be saved when the named library is full.
    assert ws.request({"kind":"ship_preview","scope":v["scope"],"revision":v["revision"],"sequence":4,"compare":False},owner,snap,read_build=export)
    v=ws.view(owner,snap)
    assert not ws.request({"kind":"ship_save","scope":v["scope"],"revision":v["revision"],"sequence":5,"preview":v["ship"]["preview"]["id"]},owner,snap)
    assert len(read_library(path)["builds"])==MAX_SAVED_BUILDS
for invalid in ({"kind":"ship_save","preview":"../"},
                {"kind":"ship_saved_open","build":"b"*32,"compare":False,"target":{}},
                {"kind":"ship_refresh","preview":"b"*32,"compare":"yes"},
                {"kind":"ship_saved_delete","build":"../"}):
    try:enc_eng({"scope":"a"*32,"revision":1,"sequence":1,**invalid});raise AssertionError("Unexpected saved-build payload")
    except ValueError:pass
print("Native saved builds, revalidated disk data, concurrent-edit refusal, library bounds, maximum display frame and narrow typed requests passed")

# Fleet history: qualified polls can record loadouts without opening Engineering.
# Last observations stay private and cannot become current-ship comparison credit.
from ship_engineering import (FleetArchive,fleet_path,read_fleet,write_fleet,historical_fingerprint,
                              fingerprint,MAX_FLEET,FLEET_PAGE,validated_fleet_entry)
with TemporaryDirectory() as root:
    owner=(1,"Wolf");snap={**snapshot,"shipEngineering":current}
    ws=EngineeringWorkspace(root)
    assert not ws.visible
    ws.trip_hud_view(owner,snap)
    path=fleet_path(root,"Wolf")
    assert read_fleet(path)["ships"][0]["shipId"]==7
    before=path.stat().st_mtime_ns
    for _ in range(3):ws.trip_hud_view(owner,snap)
    assert path.stat().st_mtime_ns==before # repeated frames are not disk writes
    newer=deepcopy(current);newer["timestamp"]="2026-10-01T12:02:00Z";newer["revision"]+=1
    newer["rows"][0]["grade"]=5;newer["rows"][0]["quality"]=1
    ws.trip_hud_view(owner,{**snap,"shipEngineering":newer})
    ws.trip_hud_view(owner,snap) # an older replay cannot regress archive
    assert read_fleet(path)["ships"][0]["timestamp"]==newer["timestamp"]
    assert read_fleet(path)["ships"][0]["rows"][0]["grade"]==5
    other_ship=deepcopy(current);other_ship["shipId"]=8;other_ship["timestamp"]="2026-10-01T12:03:00Z"
    active={**snap,"shipEngineering":other_ship}
    ws.trip_hud_view(owner,active)
    entries=read_fleet(path)["ships"];assert len(entries)==2 and {s["shipId"] for s in entries}=={7,8}
    assert len({s["name"] for s in entries})==1 # same-name ships do not collapse
    ws.trip_hud_view(owner,{**snap,"shipEngineering":{"status":"review","revision":999}})
    ws.trip_hud_view(None,{**snap,"shipEngineering":{**current,"shipId":99}})
    assert len(read_fleet(path)["ships"])==2
    ws=EngineeringWorkspace(root) # persisted across restart
    ws.request({"kind":"open","sequence":1},owner)
    def fleet_req(kind,seq,at=active,read=None,**extra):
        v=ws.view(owner,at)
        return ws.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,at,read_build=read)
    assert fleet_req("trip_mode",2,mode="ship")
    v=ws.view(owner,active)["ship"];assert v["fleet"]["total"]==2 and v["current"]["shipId"]==8
    assert v["fleet"]["selectedShipId"] is None and v["rows"][0]["grade"]==3
    assert fleet_req("ship_fleet_select",3,ship=7)
    v=ws.view(owner,active)["ship"];assert v["fleet"]["selected"]["shipId"]==7 and v["rows"][0]["grade"]==5
    archived=ws.fleet.get(7);assert archived["status"]=="historical" and not fingerprint(archived)
    try:compare_build(import_build(export()),archived,True);raise AssertionError("Archive passed as fresh current evidence")
    except ValueError:pass
    assert fleet_req("ship_preview",4,read=export,compare=True)
    p=ws.view(owner,active)["ship"]["preview"];assert p["historical"] and not p["stale"] and p["complete"]==2
    assert not fleet_req("ship_import",5,preview=p["id"]) and not ws.store["plans"]
    # Target saving is permitted; historical comparisons are never persisted
    # with it, and the exact same target can be rechecked in the live ship.
    assert fleet_req("ship_save",6,preview=p["id"])
    assert "historical" not in library_path(root,"Wolf").read_text()
    assert fleet_req("ship_fleet_select",7,ship=None)
    assert ws.view(owner,active)["ship"]["preview"]["stale"]
    assert not fleet_req("ship_import",8,preview=p["id"])
    assert fleet_req("ship_refresh",9,preview=p["id"],compare=True)
    p=ws.view(owner,active)["ship"]["preview"];assert not p["historical"] and not p["stale"] and p["complete"]==1
    assert fleet_req("ship_fleet_select",10,ship=7)
    assert ws.view(owner,active)["ship"]["preview"]["stale"]
    assert fleet_req("ship_refresh",11,preview=p["id"],compare=True)
    p=ws.view(owner,active)["ship"]["preview"]
    # Without comparison, a full G0 wishlist remains legitimate.
    assert fleet_req("ship_refresh",12,preview=p["id"],compare=False)
    p=ws.view(owner,active)["ship"]["preview"];assert not p["historical"] and not p["comparison"]
    assert fleet_req("ship_import",13,preview=p["id"])
    old_plans=deepcopy(ws.store)
    assert fleet_req("trip_mode",14,mode="ship")
    # Prevent removal of an active observed ship and use an exact observation
    # fingerprint to avoid deleting an updated record on a stale button press.
    assert fleet_req("ship_fleet_select",15,ship=8)
    f=ws.view(owner,active)["ship"]["fleet"]["selected"]
    assert not fleet_req("ship_fleet_remove",16,ship=8,fingerprint=f["fingerprint"])
    assert fleet_req("ship_fleet_select",17,ship=7)
    f=ws.view(owner,active)["ship"]["fleet"]["selected"]
    assert not fleet_req("ship_fleet_remove",18,ship=7,fingerprint="0"*64)
    assert fleet_req("ship_fleet_remove",19,ship=7,fingerprint=f["fingerprint"])
    assert ws.store==old_plans and ws.view(owner,active)["ship"]["fleet"]["total"]==1
    assert not fleet_req("ship_fleet_select",20,ship=7)
    # No fleet data is included in the ordinary frame, only the requested
    # engineering projection, and other commanders never see these records.
    assert "fleet" not in frame(active,bridge,age=1)
    assert ws.view((2,"Other"),active)["plans"]==[]
    v=ws.view((2,"Other"),active)
    assert ws.request({"kind":"trip_mode","scope":v["scope"],"revision":v["revision"],"sequence":21,"mode":"ship"},(2,"Other"),active)
    assert ws.view((2,"Other"),active)["ship"]["fleet"]["total"]==0
    # Corrupt files remain untouched and do not prevent live preview.
    path.write_text('{"schema":1,"ships":[')
    ws=EngineeringWorkspace(root);ws.request({"kind":"open","sequence":22},owner)
    assert fleet_req("trip_mode",23,mode="ship")
    assert ws.view(owner,active)["ship"]["fleet"]["error"]
    ws.trip_hud_view(owner,active)
    assert path.read_text()=='{"schema":1,"ships":['
    assert fleet_req("ship_preview",24,read=export,compare=True)
    assert not ws.view(owner,active)["ship"]["preview"]["historical"]
print("Fleet: auto-capture while closed, same-name ship identities, monotonic timestamps, restart, historical review-only, selection staleness, guarded removal, private scope and corrupt-file preservation passed")

# Bounded fleet pages plus a full target library remain within the wire limit.
# A full archive does not silently evict another ship; current loadout still works.
with TemporaryDirectory() as root:
    path=fleet_path(root,"Wolf");base_entry=validated_fleet_entry({k:current[k] for k in ("shipId","hull","name","timestamp","rows")})
    entries=[{**base_entry,"shipId":i+1,"name":"🚀"*67+str(i)} for i in range(MAX_FLEET)]
    write_fleet(path,{"schema":1,"ships":entries},read_fleet(path))
    lib=library_path(root,"Wolf");target=validated_target(import_build(export(modules=many)))
    crowded={"schema":1,"builds":[{"id":f"{i:032x}","target":{**target,"name":("🚀"*67)+str(i)}} for i in range(MAX_SAVED_BUILDS)]}
    write_library(lib,crowded,read_library(lib))
    owner=(1,"Wolf");ws=EngineeringWorkspace(root);ws.request({"kind":"open","sequence":1},owner)
    active={**snapshot,"shipEngineering":{**current,"shipId":1000}}
    ws.trip_hud_view(owner,active)
    assert len(read_fleet(path)["ships"])==MAX_FLEET and 1000 not in {s["shipId"] for s in read_fleet(path)["ships"]}
    def bounded_req(kind,seq,**extra):
        v=ws.view(owner,active)
        return ws.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,active)
    assert bounded_req("trip_mode",2,mode="ship")
    v=ws.view(owner,active)["ship"];assert len(v["fleet"]["ships"])==FLEET_PAGE and v["fleet"]["more"]
    assert bounded_req("ship_fleet_page",3,page=3)
    v=ws.view(owner,active)["ship"];assert v["fleet"]["page"]==3 and not v["fleet"]["more"]
    assert bounded_req("ship_fleet_select",4,ship=1)
    assert bounded_req("ship_fleet_page",5,page=0)
    v=ws.view(owner,active)["ship"];assert v["fleet"]["selected"]["shipId"]==1
    assert bounded_req("ship_saved_open",6,build=f"{1:032x}",compare=False)
    wire=frame(active,bridge,age=1,engineering=ws.view(owner,active))
    assert wire["engineering"]["status"]=="ready" and len(encode(wire))<=MAX_FRAME+1
    # External archive changes are detected instead of overwritten.
    old=read_fleet(path);external=deepcopy(old);external["ships"].pop()
    write_fleet(path,external,old)
    f=ws.view(owner,active)["ship"]["fleet"]["selected"]
    assert not bounded_req("ship_fleet_remove",7,ship=1,fingerprint=f["fingerprint"])
    assert read_fleet(path)==external
for invalid in ({"kind":"ship_fleet_select","ship":"7"},{"kind":"ship_fleet_select","ship":True},
                {"kind":"ship_fleet_page","page":101},{"kind":"ship_fleet_remove","ship":7,"fingerprint":"../"}):
    try:enc_eng({"scope":"a"*32,"revision":1,"sequence":1,**invalid});raise AssertionError("Unexpected fleet payload")
    except ValueError:pass
print("Fleet archive: bounded pages, full-capacity preservation, off-page selection, maximum display frame, concurrent-edit guard and typed wire passed")

# Tracked exact comparisons: progress is absolute, commander-local, reversible
# and persisted. A partial grade budgets its full roll estimate; active routes
# are frozen and must be replanned if previously credited engineering is lost.
from ship_wishlist_progress import validate_bindings,effective_plan
from engineering_planner import read_store
from datetime import datetime,timezone,timedelta
with TemporaryDirectory() as root:
    owner=(1,"Wolf");ws=EngineeringWorkspace(root)
    base_ship=deepcopy(current)
    base_snap={**route_snap,"shipEngineering":base_ship}
    ws.request({"kind":"open","sequence":1},owner)
    def track_req(kind,seq,snap=base_snap,read=None,**extra):
        v=ws.view(owner,snap)
        return ws.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,snap,read_build=read)
    assert track_req("trip_mode",2,mode="ship")
    assert track_req("ship_preview",3,read=lambda:export(modules=[target_modules[0]]),compare=True)
    preview=ws.view(owner,base_snap)["ship"]["preview"]
    assert preview["tracks"] and preview["remaining"]==1
    assert track_req("ship_import",4,preview=preview["id"])
    plan=ws.store["plans"][0];pid=plan["id"];entry=plan["entries"][0];eid=entry["id"]
    initial=deepcopy(plan)
    assert entry["from"]==2 and entry["mods"]==[] and plan["tracking"][eid]["effectDone"]
    assert ws.view(owner,base_snap)["tracking"][eid]["status"]=="live"
    assert track_req("route",5,plan=pid,preference="local")
    route=ws.view(owner,base_snap)["itinerary"]
    assert route["previewId"] and route["status"] in ("preview","no_visits")
    assert track_req("trip_activate",6,plan=pid,preview=route["previewId"],trip=None,tripRevision=0)
    trip=ws.trip.trip;tid=trip["id"]
    assert eid in trip["tracking"] and trip["progress"]==[0]
    assert not track_req("trip_progress",7,trip=tid,tripRevision=trip["revision"],task=0,completed=1)
    def ship_at(sec,grade,quality,effect="special_fsd_heavy",ship_id=7,item=None):
        ship=deepcopy(base_ship)
        ship.update(shipId=ship_id,revision=100+sec,timestamp=(datetime.fromisoformat(base_ship["timestamp"].replace("Z","+00:00"))+timedelta(seconds=sec)).isoformat())
        r=next(row for row in ship["rows"] if row["slot"]=="frameshiftdrive")
        r.update(grade=grade,quality=quality,experimental=effect)
        if item:r["item"]=item
        return {**base_snap,"shipEngineering":ship}
    four=ship_at(1,4,1);hud=ws.trip_hud_view(owner,four)
    assert hud["unitsDone"]==0 and ws.store["plans"][0]["tracking"][eid]["credit"]==4
    assert ws.trip.trip["tracking"][eid]["credit"]==4
    assert effective_plan(ws.store["plans"][0])["entries"][0]["rolls"]==[0,0,0,0,5]
    assert remaining_requirements(ws.trip.trip["entries"],tasks(ws.trip.trip["entries"]),ws.trip.trip["progress"],ws.trip.trip["tracking"])==requirements(effective_plan(ws.store["plans"][0])["entries"])
    saved=owner_path(root,"Wolf").read_bytes();rev=ws.store["revision"];trev=ws.trip.trip["revision"]
    ws.trip_hud_view(owner,four);assert owner_path(root,"Wolf").read_bytes()==saved and ws.store["revision"]==rev and ws.trip.trip["revision"]==trev
    # Partial grade 5 and older observations do not reduce another grade or
    # reverse a newer observation. Current quality must reach exactly 1.
    partial=ship_at(2,5,.99);ws.trip_hud_view(owner,partial)
    assert ws.store["revision"]==rev and ws.trip.trip["revision"]==trev
    ws.trip_hud_view(owner,base_snap);assert ws.store["plans"][0]["tracking"][eid]["credit"]==4
    done=ship_at(3,5,1);hud=ws.trip_hud_view(owner,done)
    assert hud["status"]=="complete" and hud["unitsDone"]==1 and hud["shortageCount"]==hud["unknownCount"]==0
    assert ws.trip.trip["progress"]==[1] and not effective_plan(ws.store["plans"][0])["entries"]
    assert ws.store["plans"][0]["entries"]==initial["entries"]
    # The frozen trip remains visible while closed and across restart.
    ws.request({"kind":"close","sequence":8},owner)
    wrong_ship=ship_at(4,1,0,ship_id=8);assert ws.trip_hud_view(owner,wrong_ship)["unitsDone"]==1
    ws=EngineeringWorkspace(root);ws.request({"kind":"open","sequence":9},owner)
    v=ws.view(owner,wrong_ship);assert v["mode"]=="trip" and v["trip"]["jobs"][0]["tracking"]=="last_verified"
    assert track_req("trip_mode",10,snap=wrong_ship,mode="planner")
    v=ws.view(owner,wrong_ship);assert v["tracking"][eid]["complete"] and v["tracking"][eid]["status"]=="last_verified" and not v["rows"]
    assert len(v["entries"])==1 and not v["engineers"]["work"]
    # Losing the initially credited experimental reopens the wishlist and
    # pauses the frozen itinerary, even though its only scheduled grade is done.
    lost=ship_at(5,5,1,effect=None);hud=ws.trip_hud_view(owner,lost)
    v=ws.view(owner,lost);assert v["tracking"][eid]["effectDone"] is False
    assert v["entries"][0]["from"]==5 and v["entries"][0]["mods"]==["special_fsd_heavy"] and v["rows"]
    assert hud["status"]=="remaining" and hud["next"] is None
    assert track_req("trip_mode",11,snap=lost,mode="trip")
    v=ws.view(owner,lost);assert v["trip"]["trackingReview"]==1 and v["trip"]["next"] is None
    assert not track_req("trip_copy",12,snap=lost,trip=tid,tripRevision=v["trip"]["revision"])
    # Different fitted module on the bound ship restores the full G0 budget.
    changed=ship_at(6,5,1,item="int_hyperdrive_overcharge_size5_class5");ws.trip_hud_view(owner,changed)
    assert track_req("trip_mode",13,snap=changed,mode="planner")
    v=ws.view(owner,changed)
    assert not v["tracking"][eid]["matched"] and v["entries"][0]["from"]==0 and v["entries"][0]["rolls"]==[1,2,3,4,5]
    assert v["entries"][0]["mods"]==["special_fsd_heavy"]
    # An explicit edit detaches wishlist tracking but cannot alter the frozen trip.
    edited={k:v for k,v in v["entries"][0].items() if k!="id"}
    frozen=deepcopy(ws.trip.trip["tracking"])
    assert track_req("edit",14,snap=changed,plan=pid,item=eid,entry=edited)
    assert not ws.view(owner,changed)["tracking"] and ws.trip.trip["tracking"]==frozen
    # Account isolation; data-bearing same-hull snapshots cannot cross owners.
    assert ws.view((2,"Other"),done)["plans"]==[]
    assert read_store(owner_path(root,"Wolf"))["plans"][0]["entries"][0]["from"]==0
    for bad in ({**initial["tracking"][eid],"credit":6},{**initial["tracking"][eid],"item":"int_powerplant_size5_class5"},
                {**initial["tracking"][eid],"effect":"malicious"}):
        try:validate_bindings({eid:bad},[entry]);raise AssertionError("Invalid binding accepted")
        except ValueError:pass
print("Tracked wishlist and active trip: absolute progress, partial grades, replay, restart, wrong ship, lost credit, manual detach, route review and owner isolation passed")

# Maximal 24 tracked items remain within the compact local frame, and a
# multi-part imported target stores bindings for exactly its own entries.
with TemporaryDirectory() as root:
    owner=(1,"Wolf");ws=EngineeringWorkspace(root);snap={**route_snap,"shipEngineering":current}
    ws.request({"kind":"open","sequence":1},owner)
    def tracked_req(kind,seq,**extra):
        v=ws.view(owner,snap)
        return ws.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,snap,read_build=lambda:export(modules=many))
    assert tracked_req("trip_mode",2,mode="ship")
    assert tracked_req("ship_preview",3,compare=True)
    preview=ws.view(owner,snap)["ship"]["preview"]
    assert tracked_req("ship_import",4,preview=preview["id"])
    assert [len(p["tracking"]) for p in ws.store["plans"]]==[24,24]
    v=ws.view(owner,snap);assert len(v["tracking"])==24 and all(not t["matched"] for t in v["tracking"].values())
    wire=frame(snapshot,bridge,age=1,engineering=v);assert wire["engineering"]["status"]=="ready" and len(encode(wire))<=MAX_FRAME+1
    assert all("shipId" not in b and "slot" not in b for b in v["tracking"].values())
print("Tracking split import, private compact projection and maximal tracked wishlist frame passed")

# Retrospective ship evidence uses closed, stable, same-commander Live
# sessions, with no game/reporting side effects. Merge remains historical.
from ship_fleet_history import scan, FleetScan
from engineer_progress import instant
from threading import Event
from unittest.mock import patch

with TemporaryDirectory() as tmp:
    root=Path(tmp);journal=root/"journals";journal.mkdir()
    prefs=root/"prefs";prefs.mkdir()
    active_file=journal/"Journal.2026-10-20T120000.01.log"
    active_file.touch()
    cutoff=instant("2026-10-20T12:05:00Z")
    def session(day,ship,*,commander="Wolf",version="4.1.0",mode="Open",grade=3,
                part=1,closed=True,tail=None,load=True):
        date=f"2026-10-{day:02d}T12:"
        events=[{"event":"Fileheader","part":part,"gameversion":version,"timestamp":date+"00:00Z"},
                {"event":"Commander","Name":commander,"timestamp":date+"00:01Z"}]
        if load:
            events.append({"event":"LoadGame","Commander":commander,"ShipID":ship,"GameMode":mode,"timestamp":date+"00:02Z"})
        events.append({"event":"Loadout","ShipID":ship,"Ship":"anaconda","ShipName":"Archived Ship",
                       "Modules":[{"Slot":"PowerPlant","Item":"int_powerplant_size8_class5",
                                   "Engineering":{"BlueprintName":"PowerPlant_Armoured","Level":grade,"Quality":1}}],
                       "timestamp":date+"00:03Z"})
        if tail:events.append({**tail,"timestamp":date+"00:04Z"})
        if closed:events.append({"event":"Shutdown","timestamp":date+"00:05Z"})
        path=journal/f"Journal.2026-10-{day:02d}T120000.{part:02d}.log"
        path.write_text("".join(json.dumps(e)+"\n" for e in events),encoding="utf8")
        return path
    session(2,7,grade=1)
    session(3,7,grade=5)
    session(4,99,commander="Other")
    session(5,98,version="3.8.0")
    session(6,97,mode="Training")
    session(7,96,closed=False)
    session(8,95,part=2)
    session(9,94,load=False)
    session(10,9,tail={"event":"EngineerCraft","Slot":"PowerPlant","Module":"int_powerplant_size8_class5",
                        "BlueprintName":"PowerPlant_Armoured","Level":4,"Quality":1})
    session(11,10,tail={"event":"ModuleBuy"})
    session(20,101) # active session name excluded even when closed
    session(21,102) # future session excluded
    before={p.name:p.read_bytes() for p in journal.iterdir()}
    rows,stats=scan(journal,active_file,"Wolf",cutoff)
    by_id={v["shipId"]:v for v in rows}
    assert set(by_id)=={7,9,10},(by_id,stats)
    assert by_id[7]["rows"][0]["grade"]==5
    assert by_id[9]["rows"][0]["grade"]==4,by_id[9]
    assert by_id[10]["rows"][0]["grade"]==3 # retain last witnessed data, not inferred refit
    assert stats["qualified"]==4 and stats["skipped"]==6,stats
    assert before=={p.name:p.read_bytes() for p in journal.iterdir()}
    assert scan(journal,active_file,"Wolf",cutoff,cancelled=lambda:True)[0]==[]
    with patch("ship_fleet_history.MAX_FILES",1):
        limited,coverage=scan(journal,active_file,"Wolf",cutoff)
        assert coverage["limited"] and coverage["files"]==1 and len(limited)<=1
    # Explicit asynchronous workspace action; only matching scope consumes
    # the detached results. A newer primary observation cannot be regressed.
    owner=(1,"Wolf");ws=EngineeringWorkspace(prefs)
    live=deepcopy(current);live["timestamp"]="2026-10-20T12:04:00Z"
    snap={**snapshot,"observation":{"commander":"Wolf","timestamp":"2026-10-20T12:05:00Z"},
          "shipEngineering":live}
    ws.trip_hud_view(owner,snap)
    ws.request({"kind":"open","sequence":1},owner)
    def scan_request(kind,seq,**extra):
        v=ws.view(owner,snap)
        return ws.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},
                          owner,snap,history_source=(journal,active_file))
    assert scan_request("trip_mode",2,mode="ship")
    plans=deepcopy(ws.store)
    assert scan_request("ship_fleet_recover",3)
    worker=ws._fleet_scan;worker.thread.join(5)
    assert not worker.thread.is_alive()
    recovery=ws.view(owner,snap)["ship"]["fleet"]["recovery"]
    assert recovery["status"]=="complete" and recovery["added"]==2 and recovery["unchanged"]==1,recovery
    assert ws.fleet.get(7)["timestamp"]==live["timestamp"]
    assert ws.fleet.get(9)["status"]=="historical" and ws.store==plans
    archive=fleet_path(prefs,"Wolf");mtime=archive.stat().st_mtime_ns
    assert scan_request("ship_fleet_recover",4)
    ws._fleet_scan.thread.join(5)
    assert ws.view(owner,snap)["ship"]["fleet"]["recovery"]["added"]==0
    assert archive.stat().st_mtime_ns==mtime
    assert scan_request("ship_fleet_select",5,ship=9)
    assert ws.view(owner,snap)["ship"]["fleet"]["selected"]["shipId"]==9
    # A scope change discards even already-completed worker results before
    # applying them; the cancelled worker never writes anything itself.
    session(12,11)
    assert scan_request("ship_fleet_recover",6)
    ws._fleet_scan.thread.join(5)
    ws.view((2,"Other"),None)
    assert ws._fleet_scan is None and 11 not in {s["shipId"] for s in read_fleet(archive)["ships"]}
    assert not fleet_path(prefs,"Other").exists()
    # Cancel a still-running worker and forbid removal during the scan.
    ws.request({"kind":"open","sequence":7},owner)
    assert scan_request("trip_mode",8,mode="ship")
    started=Event();release=Event()
    def slow_scan(*args,**kwargs):
        started.set();release.wait(5)
        return rows,stats
    with patch("ship_fleet_history.scan",slow_scan):
        assert scan_request("ship_fleet_recover",9)
        assert started.wait(2)
        assert scan_request("ship_fleet_select",10,ship=9)
        selected=ws.view(owner,snap)["ship"]["fleet"]["selected"]
        assert not scan_request("ship_fleet_remove",11,ship=9,fingerprint=selected["fingerprint"])
        cancelled_worker=ws._fleet_scan
        assert scan_request("ship_fleet_cancel",12)
        release.set();cancelled_worker.thread.join(5)
        assert cancelled_worker.cancelled.is_set()
        assert ws.view(owner,snap)["ship"]["fleet"]["recovery"]["status"]=="cancelled"
        assert archive.stat().st_mtime_ns==mtime
    for kind in ("ship_fleet_recover","ship_fleet_cancel"):
        try:enc_eng({"kind":kind,"scope":"a"*32,"revision":1,"sequence":1,"directory":str(journal)})
        except ValueError:pass
        else:raise AssertionError("Accepted client-controlled journal path")
print("Historical fleet recovery: exact commander and Live mode, closed sessions, active exclusion, craft replay, limits, atomic merge, no regressions, cancellation and scope isolation passed")

# Two-part recovery, partial/torn sessions, ship caps and full existing
# archive protection. A newer archive revision wins during worker merge.
with TemporaryDirectory() as tmp:
    root=Path(tmp);active=root/"Journal.2026-10-20T120000.01.log";active.touch()
    def write_part(day,part,events):
        prefix=f"2026-10-{day:02d}T12:"
        path=root/f"Journal.2026-10-{day:02d}T120000.{part:02d}.log"
        raw=[{"event":"Fileheader","gameversion":"4.1.0","part":part,"timestamp":prefix+("00:00Z" if part==1 else "01:00Z")}]
        raw.extend({**event,"timestamp":prefix+when+"Z"} for when,event in events)
        path.write_text("".join(json.dumps(event)+"\n" for event in raw),encoding="utf8")
        return path
    load={"event":"LoadGame","Commander":"Wolf","ShipID":8,"GameMode":"Solo"}
    ship={"event":"Loadout","Ship":"anaconda","ShipID":8,"Modules":[{"Slot":"PowerPlant","Item":"int_powerplant_size8_class5"}]}
    write_part(1,1,[("00:01",load),("00:02",ship)])
    write_part(1,2,[("01:01",{"event":"ShipyardSwap"}),("01:02",{**ship,"ShipID":9}),("01:03",{"event":"Shutdown"})])
    torn=write_part(2,1,[("00:01",load),("00:02",{**ship,"ShipID":8}),("00:03",{"event":"Shutdown"})])
    torn.write_bytes(torn.read_bytes()[:-1])
    loaded,stats=scan(root,active,"Wolf",instant("2026-10-20T12:05:00Z"))
    assert {s["shipId"] for s in loaded}=={8,9} and stats["qualified"]==1 and stats["skipped"]==1,stats
    with patch("ship_fleet_history.MAX_FLEET",1):
        one,stats=scan(root,active,"Wolf",instant("2026-10-20T12:05:00Z"))
        assert [s["shipId"] for s in one]==[9] and stats["shipLimit"]
    from ship_engineering import FleetArchive
    archive=FleetArchive(root);archive.sync((1,"Wolf"))
    archive._write({"schema":1,"ships":[{**loaded[0],"shipId":n} for n in range(1,MAX_FLEET+1)]})
    counts=archive.recover([{**loaded[0],"shipId":1000}, {**loaded[1],"shipId":1}])
    assert counts["capacitySkipped"]==1 and len(archive.data["ships"])==MAX_FLEET
    assert archive.get(1000) is None and archive.get(1)["timestamp"]==max(loaded[0]["timestamp"],loaded[1]["timestamp"])
print("Historical fleet split sessions, torn logs, bounded distinct observations and full archive merge passed")

# Combined planning is a read-only, owner-scoped preview. The material bank is
# shared, not a separate allocation per wishlist; completed tracked targets
# disappear and reopened work returns. Known overlapping slots block totals.
from engineering_planner import coverage as combined_coverage,write_store,MAX_PLANS,MAX_ENTRIES
from ship_engineering import loadout as combined_loadout
with TemporaryDirectory() as root:
    owner=(1,"Combined owner");other=(2,"Other")
    def ident(n):return f"{n:032x}"
    module={**ship_entry,"id":ident(101),"quantity":1,"to":1,"rolls":[1,0,0,0,0],"mods":[]}
    bind_at="2026-10-10T12:00:00Z"
    binding={"shipId":42,"hull":"type8","slot":"powerplant","item":"int_powerplant_size5_class5","effect":None,
             "at":bind_at,"credit":0,"effectDone":False,"matched":True}
    plan1={"id":ident(1),"name":"Albatross","entries":[module],"tracking":{module["id"]:binding}}
    plan2={"id":ident(2),"name":"Triad","entries":[{**module,"id":ident(102)}]}
    plan3={"id":ident(3),"name":"Suit","entries":[{**suit_entry,"id":ident(103)}]}
    alternate={"id":ident(4),"name":"Alternative refit","entries":[{**module,"id":ident(104)}],"tracking":{ident(104):binding}}
    plan5={"id":ident(5),"name":"Merc plasma","entries":[{**plasma,"id":ident(105)}]}
    plans=[plan1,plan2,plan3,alternate,plan5]
    file=owner_path(root,owner[1]);write_store(file,{"schema":1,"revision":1,"active":plan2["id"],"plans":plans})
    original=file.read_bytes();w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner)
    inventory={"materialInventory":stock,"odysseyInventory":ody}
    def request_combined(kind,seq,snap=inventory,**extra):
        v=w.view(owner,snap)
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,snap)
    assert not request_combined("combined_select",2,plans=[plan1["id"]])
    assert request_combined("trip_mode",3,mode="combined")
    c=w.view(owner,inventory)["combined"]
    assert c["selected"]==[] and c["rows"]==[] and not c["conflictCount"]
    assert request_combined("combined_select",4,plans=[plan3["id"],plan2["id"],plan1["id"],plan5["id"]])
    c=w.view(owner,inventory)["combined"]
    assert c["selected"]==[plan1["id"],plan2["id"],plan3["id"],plan5["id"]] and c["remaining"]==4
    expected=combined_coverage([module,plan2["entries"][0],plan3["entries"][0],plan5["entries"][0]],stock,ody)
    assert c["rows"]==expected[0] and c["merc"]==expected[1] and c["lastVerified"]==1
    r=next(r for r in c["rows"] if r["key"]=="wornshieldemitters")
    assert r["required"]==2 and r["owned"]==1 and r["missing"]==1,r
    assert file.read_bytes()==original and w.store["active"]==plan2["id"] and w.trip.trip is None
    assert all(r["missing"] is None for r in w.view(owner,{})["combined"]["rows"])
    filled={**inventory,"materialInventory":{"status":"ready","rows":[{"key":"wornshieldemitters","count":4}]}}
    assert next(r for r in w.view(owner,filled)["combined"]["rows"] if r["key"]=="wornshieldemitters")["missing"]==0
    assert not request_combined("combined_select",5,plans=[ident(999)])
    assert w.view(owner,inventory)["combined"]["selected"]==c["selected"]
    assert request_combined("combined_select",6,plans=[plan1["id"],alternate["id"]])
    c=w.view(owner,inventory)["combined"]
    assert c["conflictCount"]==1 and c["conflicts"][0]["plans"]==[plan1["id"],alternate["id"]] and c["rows"]==[] and c["merc"] is None
    assert request_combined("combined_select",7,plans=[plan1["id"],plan2["id"]])
    before=w.view(owner,inventory);old_revision=before["revision"]
    fitted_power={"Slot":"PowerPlant","Item":"Int_Powerplant_Size5_Class5","Engineering":{"BlueprintName":"PowerPlant_Armoured","Level":1,"Quality":1}}
    ship={**combined_loadout({"Ship":"Type8","Modules":[fitted_power]}),"status":"ready","shipId":42,"timestamp":"2026-10-10T12:01:00Z"}
    now={**inventory,"shipEngineering":ship}
    result=w.view(owner,now);c=result["combined"]
    # Both alternative plans automatically reconcile, but only plan1 was selected.
    assert result["revision"]>old_revision and c["remaining"]==1 and c["complete"]==1 and c["lastVerified"]==0
    assert next(r for r in c["rows"] if r["key"]=="wornshieldemitters")["missing"]==0
    assert not w.request({"kind":"combined_select","scope":before["scope"],"revision":old_revision,"sequence":8,"plans":[]},owner,now)
    ship2={**ship,"timestamp":"2026-10-10T12:02:00Z","rows":[{**r,"quality":.9} for r in ship["rows"]]}
    later={**inventory,"shipEngineering":ship2};c=w.view(owner,later)["combined"]
    assert c["remaining"]==2 and c["complete"]==0 and next(r for r in c["rows"] if r["key"]=="wornshieldemitters")["missing"]==1
    # Remove one selected plan in the ordinary editor, then return. Selection
    # must not automatically include an unrelated replacement active plan.
    assert request_combined("trip_mode",9,snap=later,mode="planner")
    assert request_combined("select",10,snap=later,plan=plan2["id"])
    assert request_combined("delete",11,snap=later,plan=plan2["id"])
    assert request_combined("trip_mode",12,snap=later,mode="combined")
    assert w.view(owner,later)["combined"]["selected"]==[plan1["id"]]
    oldscope=w.token
    assert w.view(other,inventory)["mode"]=="planner" and w.view(other,inventory)["plans"]==[]
    assert not w.request({"kind":"combined_select","scope":oldscope,"revision":0,"sequence":13,"plans":[plan1["id"]]},other,inventory)
    assert request_combined("trip_mode",14,mode="combined") and w.view(owner,inventory)["combined"]["selected"]==[]
    assert request_combined("combined_select",15,plans=[]) and w.view(owner,inventory)["combined"]["rows"]==[]
    assert w.request({"kind":"close","sequence":16},owner)
    assert w.request({"kind":"open","sequence":17},owner)
    assert w.view(owner,inventory)["mode"]=="planner"

# Full planner capacity and bounded material pages. Diverse recipes exercise
# all domains, including stock-unknown rows and high roll / quantity totals.
with TemporaryDirectory() as root:
    owner=(1,"Max combined");plans=[];entries=[]
    recipes=[{"kind":"ship","equipment":g,"label":"","quantity":20,"from":0,
              "to":max(map(int,ENG["blueprints"][bp]["grades"])),"blueprint":bp,"rolls":[30]*5,
              "mods":[],"existingSlots":0} for g,group in ENG["groups"].items() for bp in group["blueprints"]]
    recipes.extend({"kind":i["kind"],"equipment":k,"label":"","quantity":20,"from":1,"to":5,
                    "blueprint":"","rolls":[0]*5,"mods":i["mods"][:4],"existingSlots":0} for k,i in ENG["equipment"].items())
    for n in range(MAX_PLANS):
        es=[{"id":ident(1000+n*MAX_ENTRIES+j),**validate_entry(recipes[(n*MAX_ENTRIES+j)%len(recipes)])} for j in range(MAX_ENTRIES)]
        entries.extend(es);plans.append({"id":ident(n+1),"name":"🚀"*70,"entries":es})
    write_store(owner_path(root,owner[1]),{"schema":1,"revision":5,"active":plans[0]["id"],"plans":plans})
    w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner)
    def maxcall(kind,seq,**extra):
        v=w.view(owner,{})
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,{})
    assert maxcall("trip_mode",2,mode="combined")
    assert maxcall("combined_select",3,plans=[p["id"] for p in plans])
    v=w.view(owner,{});c=v["combined"];expected,merc=combined_coverage(entries,None,None)
    assert c["remaining"]==MAX_PLANS*MAX_ENTRIES and c["total"]==len(expected)>PAGE_SIZE and c["unknown"]==c["total"] and c["merc"]==merc
    gathered=[]
    for i in range((len(expected)+PAGE_SIZE-1)//PAGE_SIZE):
        assert maxcall("combined_page",4+i,page=i)
        v=w.view(owner,{});gathered+=v["combined"]["rows"]
        wire=frame(snapshot,bridge,age=1,engineering=v)
        assert wire["engineering"]["status"]=="ready" and len(encode(wire))<=MAX_FRAME+1
    assert gathered==expected
    assert maxcall("combined_page",99,page=100) and not w.view(owner,{})["combined"]["more"]
    assert maxcall("combined_select",100,plans=[]) and w.view(owner,{})["combined"]["page"]==0
req={"kind":"combined_select","scope":"a"*32,"revision":1,"sequence":1,"plans":[ident(1),ident(2)]}
assert dec_eng(enc_eng(req))==req
for invalid in ({**req,"plans":[ident(1)]*2},{**req,"plans":[ident(n) for n in range(MAX_PLANS+1)]},
                {**req,"plans":[True]},{**req,"plans":ident(1)},{**req,"plans":["../../"]},{**req,"extra":1},
                {"kind":"combined_page","scope":"a"*32,"revision":1,"sequence":1,"page":-1}):
    try:enc_eng(invalid);raise AssertionError("Invalid combined request accepted")
    except ValueError:pass
print("Combined fleet planning: shared stock, Odyssey/Merc, overlap refusal, live completion and reopening, stale scope, non-destructive selection, max capacity and page bounds passed")

# Fleet itinerary: same entry IDs in separate plans must not merge work.
# Explicit per-plan engineer choices and grade-before-effect dependencies
# survive namespacing; the route is a preview until confirmed.
from engineering_planner import combined_plan,combined_route_view
from engineering_trip import MAX_TRIP_TASKS,MAX_TRIP_PAGE,MAX_TRIP_ENTRIES,combined_entry_id,read as read_active_trip
with TemporaryDirectory() as root:
    owner=(1,"Combined route");one=ident(1);two=ident(2);three=ident(3)
    shared=e1["id"]
    plans=[{"id":one,"name":"Albatross","entries":[e1],"assignments":{shared+":grade":300090,shared+":experimental":300290}},
           {"id":two,"name":"Triad","entries":[e1],"assignments":{shared+":grade":300290,shared+":experimental":300090}},
           {"id":three,"name":"Maverick","entries":[e2]}]
    file=owner_path(root,owner[1]);write_store(file,{"schema":1,"revision":1,"active":one,"plans":plans})
    original=file.read_bytes();w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner);copied=[]
    def multi(kind,seq,snap=route_snap,**extra):
        v=w.view(owner,snap)
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,snap,copied.append)
    assert not multi("combined_route",2,preference="local")
    assert multi("trip_mode",3,mode="combined") and multi("combined_select",4,plans=[one,two,three])
    assert multi("combined_route",5,snap=snapshot_eng,preference="local")
    no_pos=w.view(owner,snapshot_eng)["combined"]["itinerary"]
    assert no_pos["status"]=="no_position" and no_pos["total"]==6 and len(no_pos["jobs"])==6
    assert not multi("combined_activate",6,snap=snapshot_eng,preview=no_pos["previewId"],trip=None,tripRevision=0)
    assert multi("combined_route",7,preference="local")
    view=w.view(owner,route_snap);r=view["combined"]["itinerary"]
    assert r["status"]=="preview" and r["total"]==6 and r["vendors"]==1 and r["deferred"]==0
    assert r["workshops"]==3 and len(r["stops"])==4 and not r["orderExact"]
    jobs=r["jobs"];assert {j["source"] for j in jobs}=={"Albatross","Triad","Maverick"}
    for name,grade_provider,effect_provider in (("Albatross",300090,300290),("Triad",300290,300090)):
        matching=[j for j in jobs if j["source"]==name];assert len(matching)==2
        g,eff=matching;assert g["stop"]<eff["stop"]
        assert r["stops"][g["stop"]]["engineer"]==grade_provider and r["stops"][eff["stop"]]["engineer"]==effect_provider
    assert file.read_bytes()==original and not path_for(root,owner[1]).exists() and not copied
    assert w.view(owner,route_snap)["combined"]["itinerary"]==r
    assert w.view(owner,jumped)["combined"]["itinerary"]["stale"]
    act={"preview":r["previewId"],"trip":None,"tripRevision":0}
    assert not multi("combined_activate",8,snap=jumped,**act)
    assert not multi("combined_activate",9,**{**act,"preview":ident(999)})
    # A different source wishlist revision invalidates the frozen preview.
    assert multi("trip_mode",10,mode="planner") and multi("rename",11,plan=one,name="Albatross refit")
    assert multi("trip_mode",12,mode="combined") and w.view(owner,route_snap)["combined"]["itinerary"]["stale"]
    assert not multi("combined_activate",13,**act)
    assert multi("combined_route",14,preference="all");r=w.view(owner,route_snap)["combined"]["itinerary"]
    assert r["preference"]=="all";act["preview"]=r["previewId"]
    original=file.read_bytes()
    assert multi("combined_activate",15,**act)
    t=w.trip.trip;frozen=deepcopy(t);assert len(t["entries"])==3 and len(t["sourceEntries"])==3
    assert t["sourceEntries"][combined_entry_id(one,shared)]==[one,shared]
    assert t["sourceEntries"][combined_entry_id(two,shared)]==[two,shared]
    assert file.read_bytes()==original and not copied
    assert remaining_requirements(t["entries"],tasks(t["entries"]),t["progress"])==requirements([e1,e1,e2])
    v=w.view(owner,route_snap)["trip"];assert v["sourceCount"]==3 and {j["source"] for j in v["jobs"]}=={"Albatross refit","Triad","Maverick"}
    h=w.trip_hud_view(owner,route_snap);assert h["next"] and "sourceEntries" not in h and "sourcePlans" not in h
    assert all("task" not in j and "source" not in j and " · " in j["item"] for j in h["next"]["jobs"])
    assert multi("trip_copy",16,trip=t["id"],tripRevision=t["revision"]) and copied==[h["next"]["system"]]
    # Complete exactly one task in the second source. Neither the first
    # source nor any manual wishlist is modified.
    task_index=next(i for i,j in enumerate(tasks(t["entries"])) if j["item"]==combined_entry_id(two,shared))
    assert multi("trip_progress",17,trip=t["id"],tripRevision=t["revision"],task=task_index,completed=1)
    assert w.trip.trip["progress"][task_index]==1 and sum(w.trip.trip["progress"])==1 and file.read_bytes()==original
    t=w.trip.trip;assert multi("trip_mode",18,mode="combined")
    assert w.view(owner,route_snap)["combined"]["itinerary"] is None
    assert multi("combined_route",19,preference="local");r=w.view(owner,route_snap)["combined"]["itinerary"]
    assert not multi("combined_activate",20,preview=r["previewId"],trip=None,tripRevision=0)
    assert w.trip.trip["id"]==t["id"] and w.trip.trip["progress"]==t["progress"]
    assert multi("combined_select",21,plans=[one]);assert w.view(owner,route_snap)["combined"]["itinerary"] is None
    assert not multi("combined_activate",22,preview=r["previewId"],trip=t["id"],tripRevision=t["revision"])
    w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":23},owner)
    v=w.view(owner,route_snap);assert v["mode"]=="trip" and v["trip"]["unitsDone"]==1
    assert w.trip.trip["sourceEntries"]==frozen["sourceEntries"] and w.trip.trip["sourcePlans"]==frozen["sourcePlans"]
    assert w.trip_hud_view((2,"Different commander"),route_snap)=={"status":"none"}
    for change in ("missing","mismatch","unknown","badPlan"):
        bad=deepcopy(frozen);eid=next(iter(bad["sourceEntries"]))
        if change=="missing":bad["sourceEntries"].pop(eid)
        elif change=="mismatch":bad["sourceEntries"][eid]=[two,shared]
        elif change=="unknown":bad["sourceEntries"][eid]=[ident(999),shared]
        else:bad["plan"]=ident(999)
        try:validate_trip({"schema":1,"trip":bad});raise AssertionError("Invalid source mapping accepted")
        except ValueError:pass

# Verified progress belongs to a physical ship/slot, not the identical
# item/recipe in another source. Overlapping alternatives cannot route.
with TemporaryDirectory() as root:
    owner=(1,"Tracked fleet route");one=ident(1);two=ident(2);alt=ident(3)
    module={**ship_entry,"id":ident(101),"quantity":1,"to":1,"rolls":[1,0,0,0,0],"mods":[]}
    binding={"shipId":42,"hull":"type8","slot":"powerplant","item":"int_powerplant_size5_class5","effect":None,
             "at":"2026-10-10T12:00:00Z","credit":0,"effectDone":False,"matched":True}
    plans=[{"id":one,"name":"Ship 42","entries":[module],"tracking":{module["id"]:binding}},
           {"id":two,"name":"Ship 43","entries":[module],"tracking":{module["id"]:{**binding,"shipId":43}}},
           {"id":alt,"name":"Alternative 42","entries":[module],"tracking":{module["id"]:binding}}]
    write_store(owner_path(root,owner[1]),{"schema":1,"revision":1,"active":one,"plans":plans})
    w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner)
    def at(ship_id,when,quality):
        power={"Slot":"PowerPlant","Item":"Int_Powerplant_Size5_Class5","Engineering":{"BlueprintName":"PowerPlant_Armoured","Level":1,"Quality":quality}}
        return {**route_snap,"shipEngineering":{**combined_loadout({"Ship":"Type8","Modules":[power]}),
                "status":"ready","shipId":ship_id,"timestamp":when}}
    current_snap=at(42,"2026-10-10T12:01:00Z",0.8)
    def tracked_multi(kind,seq,snap=current_snap,**extra):
        v=w.view(owner,snap)
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,snap)
    assert tracked_multi("trip_mode",2,mode="combined") and tracked_multi("combined_select",3,plans=[one,alt])
    assert not tracked_multi("combined_route",4,preference="local")
    assert tracked_multi("combined_select",5,plans=[one,two])
    assert tracked_multi("combined_route",6,preference="local");r=w.view(owner,current_snap)["combined"]["itinerary"]
    assert r["workshops"]==1 and len(r["stops"])==1 and r["total"]==2
    bysource={j["source"]:j for j in r["jobs"]};assert bysource["Ship 42"]["shipState"]=="current" and bysource["Ship 43"]["shipState"]=="other"
    assert tracked_multi("combined_activate",7,preview=r["previewId"],trip=None,tripRevision=0)
    t=w.trip.trip;assert not tracked_multi("trip_progress",8,trip=t["id"],tripRevision=t["revision"],task=0,completed=1)
    a=at(42,"2026-10-10T12:02:00Z",1);v=w.view(owner,a)["trip"];assert v["unitsDone"]==1
    assert v["next"]["jobs"][0]["source"]=="Ship 43" and v["next"]["jobs"][0]["shipState"]=="other"
    assert "other ship" in w.trip_hud_view(owner,a)["next"]["jobs"][0]["item"]
    b=at(43,"2026-10-10T12:03:00Z",1);v=w.view(owner,b)["trip"];assert v["status"]=="complete" and v["unitsDone"]==2
    assert all(not effective_plan(p)["entries"] for p in w.store["plans"])
    again=at(42,"2026-10-10T12:04:00Z",.9);v=w.view(owner,again)["trip"];assert v["unitsDone"]==1
    assert v["next"]["jobs"][0]["source"]=="Ship 42"

# Full supported capacity: 12 x 24 items with 5 tasks each, including long
# names, page 119, source-colliding entry IDs, and the existing HUD wire cap.
with TemporaryDirectory() as root:
    owner=(1,"Max route");plans=[]
    sample={**suit_entry,"label":"🚀"*70,"quantity":20,"to":5,
        "mods":["suit_increasedmeleedamage","suit_adsmovementspeed","suit_improvedarmourrating","suit_improvedradar"]}
    for i in range(MAX_PLANS):
        es=[{"id":ident(100+j),**validate_entry(sample)} for j in range(MAX_ENTRIES)]
        plans.append({"id":ident(i+1),"name":"🚀"*69+str(i%10),"entries":es})
    write_store(owner_path(root,owner[1]),{"schema":1,"revision":1,"active":plans[0]["id"],"plans":plans})
    w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner)
    def maxroute(kind,seq,**extra):
        v=w.view(owner,route_snap)
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,route_snap)
    assert maxroute("trip_mode",2,mode="combined") and maxroute("combined_select",3,plans=[p["id"] for p in plans])
    assert maxroute("combined_route",4,preference="local")
    v=w.view(owner,route_snap);r=v["combined"]["itinerary"]
    assert r["total"]==MAX_TRIP_TASKS and v["combined"]["remaining"]==MAX_TRIP_ENTRIES and r["more"]
    for page in (0,60,MAX_TRIP_PAGE):
        assert maxroute("combined_route_page",5+page,page=page)
        v=w.view(owner,route_snap);r=v["combined"]["itinerary"];assert r["page"]==page
        wire=frame(snapshot,bridge,age=1,engineering=v)
        assert wire["engineering"]["status"]=="ready" and len(encode(wire))<=MAX_FRAME+1
    assert not r["more"] and len(r["jobs"])==12
    assert maxroute("combined_activate",200,preview=r["previewId"],trip=None,tripRevision=0)
    t=w.trip.trip;assert len(t["entries"])==MAX_TRIP_ENTRIES and len(t["progress"])==MAX_TRIP_TASKS
    assert len(set(e["id"] for e in t["entries"]))==MAX_TRIP_ENTRIES
    assert read_active_trip(path_for(root,owner[1]))==t
    for page in (0,60,MAX_TRIP_PAGE):
        assert maxroute("trip_page",201+page,trip=t["id"],tripRevision=t["revision"],page=page)
        v=w.view(owner,route_snap);assert v["trip"]["page"]==page
        wire=frame(snapshot,bridge,age=1,engineering=v)
        assert wire["engineering"]["status"]=="ready" and len(encode(wire))<=MAX_FRAME+1
    assert not v["trip"]["more"]
    h=w.trip_hud_view(owner,route_snap);assert len(json.dumps(h,ensure_ascii=True).encode("ascii"))<32*1024
    assert maxroute("trip_progress",400,trip=t["id"],tripRevision=t["revision"],task=MAX_TRIP_TASKS-1,completed=1)
    assert w.trip.trip["progress"][-1]==1 and w.view(owner,route_snap)["trip"]["unitsDone"]==1
base_req={"scope":"a"*32,"revision":1,"sequence":1}
for good in ({**base_req,"kind":"combined_route","preference":"all"},
             {**base_req,"kind":"combined_activate","preview":"b"*32,"trip":None,"tripRevision":0},
             {**base_req,"kind":"trip_page","trip":"b"*32,"tripRevision":1,"page":MAX_TRIP_PAGE},
             {**base_req,"kind":"trip_progress","trip":"b"*32,"tripRevision":1,"task":MAX_TRIP_TASKS-1,"completed":20}):
    assert dec_eng(enc_eng(good))==good
for bad in ({**base_req,"kind":"combined_route","preference":"remote"},{**base_req,"kind":"combined_route_page","page":MAX_TRIP_PAGE+1},
            {**base_req,"kind":"combined_activate","preview":"../","trip":None,"tripRevision":0},
            {**base_req,"kind":"trip_progress","trip":"b"*32,"tripRevision":1,"task":MAX_TRIP_TASKS,"completed":1}):
    try:enc_eng(bad);raise AssertionError("Invalid fleet route request accepted")
    except ValueError:pass
print("Combined itinerary: scoped source identities, preserved manual choices, dependencies, stale preview, explicit activation/replacement, independent tracked ships, persistence, 1440 tasks, bounded frames and HUD payload passed")

# Fleet overview distinguishes observed engineering from explicit target
# completion, and does not manufacture progress from historical loadouts.
from fleet_engineering_overview import overview as fleet_summary,SHIP_PAGE as OVERVIEW_SHIPS,TARGET_PAGE as OVERVIEW_TARGETS,MATERIAL_PAGE as OVERVIEW_MATERIALS
from ship_engineering import fleet_path,read_fleet,write_fleet
from ship_wishlist_progress import effective_entry
with TemporaryDirectory() as root:
    owner=(1,"Fleet overview");one,two,three,four,five=[ident(i) for i in range(1,6)]
    stamp0="2026-10-10T12:00:00Z";stamp1="2026-10-10T12:01:00Z"
    pwr={**ship_entry,"id":ident(101),"quantity":1,"to":2,"rolls":[1,2,0,0,0],"mods":[]}
    fsd={**pwr,"id":ident(102),"equipment":"frameShiftDrives","blueprint":"FSD_LongRange","to":5,"rolls":[1,2,3,4,5],"mods":["special_fsd_heavy"]}
    pb={"shipId":42,"hull":"type8","slot":"powerplant","item":"int_powerplant_size5_class5","effect":None,"at":stamp0,"credit":1,"effectDone":False,"matched":True}
    fb={**pb,"slot":"frameshiftdrive","item":"int_hyperdrive_size5_class5","effect":"special_fsd_heavy","credit":5,"effectDone":True}
    plans=[{"id":one,"name":"Albatross <refit>","entries":[pwr,fsd],"tracking":{pwr["id"]:pb,fsd["id"]:fb}},
           {"id":two,"name":"Alternative <refit>","entries":[{**pwr,"to":5,"rolls":[1,2,3,4,5]}],"tracking":{pwr["id"]:pb}},
           {"id":three,"name":"Historical ship","entries":[pwr],"tracking":{pwr["id"]:{**pb,"shipId":43,"credit":0}}},
           {"id":four,"name":"Forgotten archive","entries":[pwr],"tracking":{pwr["id"]:{**pb,"shipId":45,"credit":0}}},
           {"id":five,"name":"Manual <plan>","entries":[pwr,{**suit_entry,"id":ident(103)}]}]
    def load_ship(ship,stamp,grade,quality=1,item="int_powerplant_size5_class5"):
        modules=[fitted("powerplant",item,"PowerPlant_Armoured",grade,quality),
                 fitted("frameshiftdrive","int_hyperdrive_size5_class5","FSD_LongRange",5,1,"special_fsd_heavy"),
                 fitted("slot02_size2","int_future_module","FSD_LongRange",5),
                 fitted("slot01_size3","int_cargorack_size3_class1")]
        return {**combined_loadout({"Ship":"Type8","ShipName":"Same name <test>","Modules":modules}),
                "shipId":ship,"timestamp":stamp}
    live={**load_ship(42,stamp0,1),"status":"ready"}
    historical=load_ship(43,stamp1,5)
    free=load_ship(44,stamp0,5)
    path=owner_path(root,owner[1]);write_store(path,{"schema":1,"revision":1,"active":one,"plans":plans})
    arch=fleet_path(root,owner[1]);write_fleet(arch,{"schema":1,"ships":[historical,free]},read_fleet(arch))
    orig=path.read_bytes();arch_bytes=arch.read_bytes()
    w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner)
    snap={**route_snap,"shipEngineering":live,"materialInventory":stock}
    def overview_req(kind,seq,snapshot=snap,**extra):
        v=w.view(owner,snapshot)
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,snapshot)
    assert not overview_req("overview_select",2,ship=42)
    assert overview_req("trip_mode",3,mode="overview")
    v=w.view(owner,snap)["overview"];byid={s["shipId"]:s for s in v["fleet"]["rows"]}
    assert v["selected"]==42 and v["observedCount"]==3 and v["trackedCount"]==3 and len(byid)==4
    assert byid[42]["observed"]=={"fitted":4,"engineered":2,"g5":1,"effects":1,"review":1}
    assert byid[42]["targets"]["overlaps"]==1 and byid[42]["targets"]["percent"] is None
    assert v["detail"]["materials"]["rows"]==[] and v["detail"]["targets"]["short"] is None
    assert byid[43]["targets"]["percent"]==0 and byid[43]["targets"]["newerArchive"]==1
    assert byid[44]["targets"]["percent"] is None and byid[44]["observed"]["g5"]==2
    assert byid[45]["status"]=="unobserved" and byid[45]["observed"] is None and not byid[45]["canOpenBuild"]
    assert v["unbound"]==[{"id":five,"name":"Manual <plan>","ship":1,"personal":1}]
    assert v==w.view(owner,snap)["overview"] and path.read_bytes()==orig and arch.read_bytes()==arch_bytes
    assert overview_req("overview_plan",4,ship=42,plan=one)
    d=w.view(owner,snap)["overview"]["detail"]
    assert d["targets"]["percent"]==50 and d["targets"]["complete"]==1 and d["targets"]["remaining"]==1
    assert d["plan"]==one and not d["targets"]["overlaps"] and d["work"]["total"]==2
    assert d["materials"]["rows"]==combined_coverage([effective_entry(pwr,pb)],stock,None)[0]
    assert all(r["status"]=="live" for r in d["work"]["rows"])
    assert not overview_req("overview_plan",5,ship=42,plan=three)
    assert overview_req("overview_select",6,ship=43)
    d=w.view(owner,snap)["overview"]["detail"]
    assert d["ship"]["status"]=="historical" and d["targets"]["lastVerified"]==1 and d["targets"]["newerArchive"]==1
    assert d["work"]["rows"][0]["grade"]==0 and d["targets"]["percent"]==0
    assert not overview_req("overview_plan",7,ship=42,plan=one)
    assert overview_req("overview_build",8,ship=43) and w.view(owner,snap)["ship"]["fleet"]["selectedShipId"]==43
    assert overview_req("trip_mode",9,mode="overview")
    assert overview_req("overview_select",10,ship=45) and not overview_req("overview_build",11,ship=45)
    assert overview_req("overview_select",12,ship=42) and overview_req("overview_plan",13,ship=42,plan=one)
    assert overview_req("overview_build",14,ship=42) and w.view(owner,snap)["ship"]["fleet"]["selectedShipId"] is None
    assert overview_req("trip_mode",15,mode="overview")
    assert path.read_bytes()==orig and arch.read_bytes()==arch_bytes and w.trip.trip is None
    done={**snap,"shipEngineering":{**load_ship(42,stamp1,2),"status":"ready"}}
    d=w.view(owner,done)["overview"]["detail"]
    assert d["targets"]["percent"]==100 and d["targets"]["remaining"]==0 and not d["materials"]["rows"]
    partial={**snap,"shipEngineering":{**load_ship(42,"2026-10-10T12:02:00Z",2,.9),"status":"ready"}}
    d=w.view(owner,partial)["overview"]["detail"];assert d["targets"]["percent"]==50
    unavailable={**partial,"materialInventory":{"status":"review"}}
    d=w.view(owner,unavailable)["overview"]["detail"];assert d["targets"]["unknown"]>0 and d["targets"]["short"]==0
    lost={**snap,"shipEngineering":{**load_ship(42,"2026-10-10T12:03:00Z",2,1,"int_powerplant_size4_class5"),"status":"ready"}}
    d=w.view(owner,lost)["overview"]["detail"];assert d["targets"]["unmatched"]==1 and d["work"]["rows"][0]["grade"]==0
    before=deepcopy(w.store["plans"])
    assert overview_req("overview_open_plan",16,snapshot=lost,ship=42,plan=two)
    assert w.view(owner,lost)["mode"]=="planner" and w.store["active"]==two and w.store["plans"]==before
    oldscope=w.token
    assert w.view((2,"Other"),snap)["mode"]=="planner" and w.view((2,"Other"),{})["plans"]==[]
    assert not w.request({"kind":"overview_select","scope":oldscope,"revision":0,"sequence":17,"ship":42},(2,"Other"),{})
    # Archive corruption stays separate from wishlist evidence and is preserved.
    arch.write_text("corrupt")
    w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":18},owner)
    assert overview_req("trip_mode",19,mode="overview")
    v=w.view(owner,snap)["overview"];assert v["archiveError"] and v["observedCount"]==1 and v["trackedCount"]==3
    assert arch.read_text()=="corrupt"
    # Wrong-hull binding cannot produce a combined completion percentage.
    bad=deepcopy(plans);bad[0]["tracking"][pwr["id"]]["hull"]="anaconda"
    ov=fleet_summary(bad,[],live,stock,combined_coverage,0,42,one,0,0,False)
    assert ov["detail"]["targets"]["identityConflict"] and ov["detail"]["targets"]["percent"] is None
    # Newer archive must never be overwritten in the overview by replayed older current evidence.
    newer=load_ship(42,stamp1,5)
    ov=fleet_summary(plans,[newer],live,stock,combined_coverage,0,42,one,0,0,False)
    assert ov["detail"]["ship"]["status"]=="historical" and ov["detail"]["ship"]["timestamp"]==stamp1
    assert ov["detail"]["targets"]["lastVerified"]==2 and all(r["status"]=="last_verified" for r in ov["detail"]["work"]["rows"])

# Full archive plus tracked-only ship IDs: no eviction, off-page selection,
# and bounded projection even with the longest accepted ship/wishlist names.
with TemporaryDirectory() as root:
    owner=(1,"Fleet max");plans=[]
    archived=[{**free,"shipId":n,"name":"🚀"*68+str(n)} for n in range(1,MAX_FLEET+1)]
    archive_file=fleet_path(root,owner[1]);write_fleet(archive_file,{"schema":1,"ships":archived},read_fleet(archive_file))
    for i in range(MAX_PLANS):
        es=[{**pwr,"id":ident(100+j),"label":"🚀"*70} for j in range(MAX_ENTRIES)]
        bindings={e["id"]:{**pb,"shipId":10000+i*MAX_ENTRIES+j,"credit":0} for j,e in enumerate(es)}
        plans.append({"id":ident(i+1),"name":"🚀"*69+str(i%10),"entries":es,"tracking":bindings})
    write_store(owner_path(root,owner[1]),{"schema":1,"revision":1,"active":plans[0]["id"],"plans":plans})
    w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner)
    snap={**route_snap,"shipEngineering":{**live,"shipId":1000}}
    def max_overview(kind,seq,**extra):
        v=w.view(owner,snap)
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,snap)
    assert max_overview("trip_mode",2,mode="overview")
    v=w.view(owner,snap)["overview"];count=MAX_FLEET+1+MAX_PLANS*MAX_ENTRIES
    assert v["fleet"]["total"]==count and v["selected"]==1000 and len(v["fleet"]["rows"])==OVERVIEW_SHIPS
    assert len(read_fleet(archive_file)["ships"])==MAX_FLEET
    for page in (0,10,(count-1)//OVERVIEW_SHIPS):
        assert max_overview("overview_page",3+page,page=page)
        v=w.view(owner,snap);assert v["overview"]["fleet"]["page"]==page
        wire=frame(snapshot,bridge,age=1,engineering=v)
        assert wire["engineering"]["status"]=="ready" and len(encode(wire))<=MAX_FRAME+1
    assert max_overview("overview_select",100,ship=10000) and max_overview("overview_page",101,page=0)
    assert w.view(owner,snap)["overview"]["detail"]["ship"]["shipId"]==10000

# Dense full-capacity tracked targets for one ship and diverse recipes, with
# target/material pages independent. Synthetic slots stress the wire bounds.
from ship_engineering_symbols import ITEM_GROUP
with TemporaryDirectory() as root:
    owner=(1,"Dense fleet");plans=[];recipes=[]
    for group,info in ENG["groups"].items():
        item=next((k for k,g in ITEM_GROUP.items() if g==group),None)
        if not item:continue
        bpname=info["blueprints"][0];maxgrade=max(map(int,ENG["blueprints"][bpname]["grades"]))
        recipes.append((item,validate_entry({"kind":"ship","equipment":group,"label":"🚀"*70,"quantity":1,"from":0,
                                            "to":maxgrade,"blueprint":bpname,"rolls":[1,2,3,4,5],"mods":[],"existingSlots":0})))
    for i in range(MAX_PLANS):
        es=[];bindings={}
        for j in range(MAX_ENTRIES):
            n=i*MAX_ENTRIES+j;item,e=recipes[n%len(recipes)];entry={**e,"id":ident(100+j)};es.append(entry)
            bindings[entry["id"]]={**pb,"item":item,"slot":"synthetic_slot_"+str(n),"credit":0}
        plans.append({"id":ident(i+1),"name":"🚀"*69+str(i%10),"entries":es,"tracking":bindings})
    write_store(owner_path(root,owner[1]),{"schema":1,"revision":1,"active":plans[0]["id"],"plans":plans})
    w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner)
    def dense(kind,seq,**extra):
        v=w.view(owner,{})
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,{})
    assert dense("trip_mode",2,mode="overview")
    d=w.view(owner,{})["overview"]["detail"]
    assert d["work"]["total"]==MAX_PLANS*MAX_ENTRIES and d["materials"]["total"]>OVERVIEW_MATERIALS and d["targets"]["percent"]==0
    expected_work=d["work"]["total"];expected_mat=d["materials"]["total"]
    assert dense("overview_targets_page",3,page=100) and dense("overview_materials_page",4,page=100)
    v=w.view(owner,{});d=v["overview"]["detail"]
    assert d["work"]["page"]==(expected_work-1)//OVERVIEW_TARGETS and d["materials"]["page"]==(expected_mat-1)//OVERVIEW_MATERIALS
    assert not d["work"]["more"] and not d["materials"]["more"]
    wire=frame(snapshot,bridge,age=1,engineering=v)
    assert wire["engineering"]["status"]=="ready" and len(encode(wire))<=MAX_FRAME+1
    assert dense("overview_plan",5,ship=42,plan=plans[1]["id"]) and w.view(owner,{})["overview"]["detail"]["work"]["total"]==MAX_ENTRIES
for good in ({**base_req,"kind":"overview_plan","ship":42,"plan":None},{**base_req,"kind":"overview_select","ship":42},
             {**base_req,"kind":"overview_open_plan","ship":42,"plan":"b"*32},{**base_req,"kind":"overview_materials_page","page":100}):
    assert dec_eng(enc_eng(good))==good
for bad in ({**base_req,"kind":"overview_select","ship":True},{**base_req,"kind":"overview_plan","ship":42,"plan":"../"},
            {**base_req,"kind":"overview_open_plan","ship":42,"plan":None},{**base_req,"kind":"overview_page","page":101},
            {**base_req,"kind":"overview_build","ship":None},{**base_req,"kind":"overview_select","ship":42,"name":"Other"}):
    try:enc_eng(bad);raise AssertionError("Invalid fleet overview request accepted")
    except ValueError:pass
print("Fleet engineering overview: observed/target distinction, alternative filters, archive freshness, tracked-only and unbound items, progress reopen, typed navigation, commander isolation, capacity and display frames passed")

# Personal equipment uses exact 64-bit item identities, never ship slots or
# the model name alone. A current loadout is not a full owned inventory.
from personal_equipment import PersonalEquipment,find_row,MAX_ITEMS
from ship_wishlist_progress import bind_personal,effective_entry,task_done
from engineering_planner import combined_conflicts
gear=PersonalEquipment()
suit_id=2**53+19;weapon_id=2**53+21
g1="suit_increasedmeleedamage";g2="suit_improvedradar"
def gear_event(minute,event,**fields):
    gear.observe({"timestamp":f"2026-10-20T12:{minute:02d}:00Z","event":event,**fields},"Wolf")
def suit_load(minute,grade,mods,id_=suit_id):
    gear_event(minute,"SwitchSuitLoadout",SuitID=id_,SuitName=f"utilitysuit_class{grade}",SuitMods=mods,
        Modules=[{"SuitModuleID":weapon_id,"ModuleName":"wpn_s_pistol_kinetic_sauto","Class":2,"WeaponMods":["weapon_handling"]}])
gear_event(0,"LoadGame",Commander="Wolf");suit_load(1,2,[g1]);suit_load(2,2,[g1],suit_id+1)
snap_gear=gear.snapshot()
assert len(snap_gear["rows"])==3 and find_row(snap_gear,"suit",str(suit_id))["grade"]==2
assert find_row(snap_gear,"weapon",str(weapon_id))["mods"]==["weapon_handling"]
entry={"kind":"suit","equipment":"utilitysuit","label":"Mining Maverick","quantity":1,"from":2,"to":4,
       "blueprint":"","rolls":[0]*5,"mods":[g2],"existingSlots":1}
with TemporaryDirectory() as root:
    owner=(1,"Wolf");w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner)
    def gear_req(kind,seq,snap,**extra):
        v=w.view(owner,snap)
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,snap)
    snap={**route_snap,"personalEquipment":snap_gear}
    assert gear_req("create",2,snap,name="On foot")
    pid=w.store["active"];observed=find_row(snap_gear,"suit",str(suit_id))["at"]
    params={"plan":pid,"entry":entry,"gear":str(suit_id),"observed":observed}
    assert not gear_req("personal_add",3,snap,**{**params,"observed":"2026-10-20T12:00:00Z"})
    assert gear_req("personal_add",4,snap,**params)
    assert not gear_req("personal_add",5,snap,**params)
    eid=w.store["plans"][0]["entries"][0]["id"]
    v=w.view(owner,snap);assert v["tracking"][eid]["kind"]=="suit" and v["entries"][0]["from"]==2
    assert v["tracking"][eid]["status"]=="live" and len(v["rows"])>0
    assert gear_req("route",6,snap,plan=pid,preference="all")
    v=w.view(owner,snap);route=v["itinerary"]
    assert route and route["status"] in ("preview","no_visits")
    assert gear_req("trip_activate",7,snap,plan=pid,preview=route["previewId"],trip=None,tripRevision=0)
    # Upgrade another physical copy; no credit. Upgrade target; only grade credit.
    gear_event(3,"UpgradeSuit",SuitID=suit_id+1,Name="utilitysuit_class2",Class=4)
    snap={**snap,"personalEquipment":gear.snapshot()};w.trip_hud_view(owner,snap)
    assert w.store["plans"][0]["tracking"][eid]["credit"]==2
    gear_event(4,"UpgradeSuit",SuitID=suit_id,Name="utilitysuit_class2",Class=4)
    snap={**snap,"personalEquipment":gear.snapshot()};w.trip_hud_view(owner,snap)
    assert w.store["plans"][0]["tracking"][eid]["credit"]==4
    assert w.trip.trip["progress"]==[1,0]
    # Reload verifies exact installed modifications, even across restart.
    suit_load(5,4,[g1,g2]);snap={**snap,"personalEquipment":gear.snapshot()}
    w.trip_hud_view(owner,snap);assert w.trip.trip["progress"]==[1,1]
    assert gear_req("trip_mode",8,snap,mode="planner");v=w.view(owner,snap)
    assert v["tracking"][eid]["complete"] and v["total"]==0
    assert combined_conflicts([w.store["plans"][0],{**w.store["plans"][0],"id":"b"*32}],{pid,"b"*32})
    w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":9},owner)
    assert gear_req("trip_mode",10,{},mode="planner");v=w.view(owner,{});assert v["tracking"][eid]["status"]=="last_verified" and v["tracking"][eid]["complete"]
    # Sold item cannot be silently rebound to a replacement. Completed
    # targets and frozen trips show review instead of a false live match.
    gear_event(6,"SellSuit",SuitID=suit_id,Name="utilitysuit_class4")
    snap={**snap,"personalEquipment":gear.snapshot()};v=w.view(owner,snap)
    assert v["tracking"][eid]["status"]=="review" and not v["tracking"][eid]["complete"]
    assert w.trip.project(snap)["trackingReview"]==1
    # Private data and exact item identifiers never cross commander scopes.
    assert not w.view((2,"Other"),{})["plans"]
# Missing mod list, unsupported equipment, continuity and session boundaries.
suit_load(7,3,None,suit_id+2)
assert find_row(gear.snapshot(),"suit",str(suit_id+2))["state"]=="review"
gear.invalidate_continuity();assert not gear.snapshot()["rows"]
gear_event(8,"LoadGame",Commander="Wolf");assert not gear.snapshot()["rows"]
gear.observe({"event":"Commander","timestamp":"2026-10-20T12:09:00Z"},"Other")
assert gear.snapshot() is None
print("Personal equipment: exact IDs, duplicate-copy isolation, known slots, verified grade/modification progress, itinerary, stale requests, restart, sale and commander isolation passed")
# Full gear menu, dense wishlist/assignment projection, and hostile long
# unknown mod symbols must not exceed the local display frame.
with TemporaryDirectory() as root:
    owner=(1,"Wolf");w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner)
    assert w.request({"kind":"create","sequence":2,"scope":w.token,"revision":w.store["revision"],"name":"Dense gear"},owner,{})
    p=w.store["plans"][0]
    p["entries"]=[{"id":f"{n+1:032x}",**entry,"from":1,"to":5,"existingSlots":0,"mods":ENG["equipment"]["utilitysuit"]["mods"][:4]} for n in range(MAX_ENTRIES)]
    rows=[{"kind":"suit","equipment":"utilitysuit","grade":5,"id":str(2**53+n),"at":"2026-10-20T12:00:00Z",
           "mods":[str(k)+"x"*99 for k in range(4)],"state":"ready"} for n in range(MAX_ITEMS)]
    dense=w.view(owner,{**route_snap,"personalEquipment":{"status":"ready","rows":rows}})
    wire=frame(snapshot,bridge,age=1,engineering=dense)
    assert wire["engineering"]["status"]=="ready" and len(encode(wire))<=MAX_FRAME+1
print("Dense personal equipment menu and wishlist remain within the local frame budget")
# Exact personal equipment observations are local-only, including when the
# desktop simultaneously publishes the HUD and developer bridge snapshots.
from desktop import Desktop
from unittest.mock import Mock
local_app=Desktop.__new__(Desktop)
local_app.dev_bridge=Mock();local_app.hud_bridge=Mock()
local_app.directory=None;local_app.labels={};local_app.copy_route_system=Mock()
local_app.refresh_command_shell=Mock()
local_snapshot={**snapshot,"personalEquipment":{"status":"ready","rows":rows},"activeFootLoadout":{"name":"Private active fitting"}}
local_app.render(local_snapshot)
assert local_app.last_snapshot["personalEquipment"]==local_snapshot["personalEquipment"]
assert "personalEquipment" not in local_app.dev_bridge.publish.call_args.args[0]
assert "personalEquipment" not in local_app.hud_bridge.publish.call_args.args[0]
assert "activeFootLoadout" not in local_app.dev_bridge.publish.call_args.args[0]
assert local_app.hud_bridge.publish.call_args.args[0]["activeFootLoadout"]==local_snapshot["activeFootLoadout"]
print("Private owned gear remains in Scout; only selected loadout presentation reaches the HUD")

# Historical on-foot equipment recovery remains isolated from live progress.
from personal_equipment_history import scan as scan_gear, GearArchive, path_for as gear_path, LIMIT as GEAR_LIMIT
with TemporaryDirectory() as tmp:
    root=Path(tmp);journal=root/"journals";journal.mkdir();prefs=root/"prefs"
    active_file=journal/"Journal.2026-10-20T120000.01.log";active_file.touch()
    cutoff=instant("2026-10-20T12:05:00Z")
    def equipment_session(day,id_,grade,*,commander="Wolf",version="4.1.0",mode="Open",closed=True,tail=None,part=1):
        date=f"2026-10-{day:02d}T12:"
        events=[{"event":"Fileheader","part":part,"gameversion":version,"timestamp":date+"00:00Z"},
                {"event":"Commander","Name":commander,"timestamp":date+"00:01Z"},
                {"event":"LoadGame","Commander":commander,"GameMode":mode,"timestamp":date+"00:02Z"},
                {"event":"SuitLoadout","SuitID":id_,"SuitName":f"utilitysuit_class{grade}","SuitMods":[g1],"timestamp":date+"00:03Z"}]
        if tail:events.append({**tail,"timestamp":date+"00:04Z"})
        if closed:events.append({"event":"Shutdown","timestamp":date+"00:05Z"})
        (journal/f"Journal.2026-10-{day:02d}T120000.{part:02d}.log").write_text("".join(json.dumps(e)+"\n" for e in events),encoding="utf8")
    equipment_session(1,suit_id,2)
    equipment_session(2,suit_id,3)
    equipment_session(3,suit_id+1,2,tail={"event":"SellSuit","SuitID":suit_id+1,"Name":"utilitysuit_class2"})
    equipment_session(4,suit_id+2,3,tail={"event":"ApplySuitMod","SuitID":suit_id+2})
    equipment_session(5,suit_id+3,2,commander="Other")
    equipment_session(6,suit_id+4,2,version="3.8")
    equipment_session(7,suit_id+5,2,closed=False)
    equipment_session(8,suit_id+6,2,mode="Training")
    equipment_session(9,suit_id+7,2,part=2)
    equipment_session(10,suit_id+2,2,tail={"event":"SellSuit","SuitID":suit_id+8,"Name":"utilitysuit_class4"})
    before={p.name:p.read_bytes() for p in journal.iterdir()}
    recovered,stats=scan_gear(journal,active_file,"Wolf",cutoff)
    by_id={x["id"]:x for x in recovered}
    assert set(by_id)=={str(suit_id+n) for n in (0,1,2,8)},(by_id,stats)
    assert by_id[str(suit_id)]["grade"]==3 and by_id[str(suit_id+1)]["state"]=="sold"
    assert by_id[str(suit_id+8)]["state"]=="sold" and by_id[str(suit_id+8)]["mods"] is None
    assert stats["qualified"]==5 and stats["skipped"]==5 # training does not qualify
    assert before=={p.name:p.read_bytes() for p in journal.iterdir()}
    owner=(1,"Wolf");w=EngineeringWorkspace(prefs);w.request({"kind":"open","sequence":1},owner)
    historical=by_id[str(suit_id)];observed={**historical,"grade":5,"at":"2026-10-20T12:01:00Z"}
    snap={**route_snap,"observation":{"timestamp":"2026-10-20T12:05:00Z"},"personalEquipment":{"status":"ready","rows":[observed]}}
    w.trip_hud_view(owner,snap)
    def history_req(kind,seq,snapshot_=snap,**extra):
        v=w.view(owner,snapshot_)
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},owner,snapshot_,history_source=(journal,active_file))
    assert history_req("trip_mode",2,mode="gear")
    assert history_req("gear_recover",3)
    w._gear_scan.thread.join(5)
    g=w.view(owner,snap)["gear"]
    assert g["recovery"]["status"]=="complete" and g["recovery"]["added"]==3 and g["recovery"]["unchanged"]==1
    assert next(x for x in g["rows"] if x["id"]==str(suit_id))["grade"]==5
    assert len([x for x in g["rows"] if x["current"]])==1
    assert not any(x["current"] for x in w.gear.project(0,None)["rows"])
    inactive=next(x for x in g["rows"] if x["id"]==str(suit_id+1))
    assert history_req("gear_remove",4,itemKind=inactive["kind"],gear=inactive["id"],fingerprint=inactive["fingerprint"])
    assert not history_req("gear_remove",5,itemKind="suit",gear=str(suit_id),fingerprint="a"*64)
    assert history_req("trip_mode",6,mode="planner")
    assert history_req("create",7,name="Gear archive isolation")
    pid=w.store["active"]
    assert not history_req("personal_add",8,plan=pid,entry=entry,gear=str(suit_id+8),observed=by_id[str(suit_id+8)]["at"])
    assert not w.store["plans"][0]["entries"]
    assert not w.view((2,"Other"),{})["plans"]
    archive=GearArchive(prefs);archive.sync(owner)
    assert len(archive.rows)==3
    existing=gear_path(prefs,"Wolf");existing.write_text('{"schema":1,"rows":[null]}')
    archive.sync(None);archive.sync(owner)
    assert archive.error and existing.read_text()=='{"schema":1,"rows":[null]}'
with TemporaryDirectory() as root:
    a=GearArchive(root);a.sync((1,"Wolf"))
    base={**historical,"grade":5,"mods":[str(k)+"x"*99 for k in range(4)]}
    vals=[{**base,"id":str(2**53+n)} for n in range(GEAR_LIMIT)]
    assert a.recover(vals)["added"]==GEAR_LIMIT
    assert a.recover([{**base,"id":str(2**53+GEAR_LIMIT)}])["capacitySkipped"]==1
    p=a.project(100,None);assert p["page"]==7 and len(p["rows"])==16
    w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},(1,"Wolf"))
    w.mode="gear";v=w.view((1,"Wolf"),{})
    assert frame(snapshot,bridge,age=1,engineering=v)["engineering"]["status"]=="ready"
print("Historical gear: qualified closed sessions, exact 64-bit items, sale/review, bounded local recovery, current evidence precedence, scope and wishlist isolation, corruption and frame passed")
with TemporaryDirectory() as root:
    owner=(1,"Wolf");w=EngineeringWorkspace(root);w.request({"kind":"open","sequence":1},owner)
    current_snap={"observation":{"timestamp":"2026-10-20T12:05:00Z"}}
    def req(kind,seq,**extra):
        v=w.view(owner,current_snap)
        return w.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},
                         owner,current_snap,history_source=(Path(root),Path(root)/"Journal.2026-10-20T120000.01.log"))
    assert req("trip_mode",2,mode="gear")
    started=Event();finish=Event()
    def slow(*args,**kwargs):
        started.set();finish.wait(5);return [historical],{"found":1}
    with patch.object(__import__("personal_equipment_history").GearScan,"scan",staticmethod(slow)):
        assert req("gear_recover",3) and started.wait(2)
        worker=w._gear_scan
        assert req("trip_mode",4,mode="planner")
        finish.set();worker.thread.join(5)
        assert worker.cancelled.is_set() and w._gear_scan is None and not w.gear.rows
        assert not gear_path(root,"Wolf").exists()
print("Leaving historical gear view cancels detached recovery without writes")

# The only renderer operation is a fixed native confirmation request. The
# actual checkpoint is queued for the verified journal worker; no DB mutation
# occurs in the webview handler, or when native confirmation is rejected.
from desktop import Desktop
from types import SimpleNamespace
from unittest.mock import patch
scope=(5,"Pilot")
identity=("epoch","Pilot","Diaba","42")
dock={"name":"Test Port","marketId":"123","timestamp":"2026-10-02T12:00:00Z"}
context=(scope,identity,dock)
def checkpoint_app():
    return SimpleNamespace(closed=False,command_deck_preview=object(),surveyor_action=None,
                           reporting_action=None,root=object(),_carto_confirmation_context=lambda:context)
app=checkpoint_app()
with patch("command_deck_dialogs.deck_work_area",return_value=None),patch("command_deck_dialogs.prompt",return_value=False):
    assert not Desktop.request_carto_checkpoint(app)
    assert not hasattr(app,"carto_pending") and app.carto_notice==(scope,"cancelled")
app=checkpoint_app()
def move(*args):
    app._carto_confirmation_context=lambda:None
    return True
with patch("command_deck_dialogs.deck_work_area",return_value=None),patch("command_deck_dialogs.prompt",side_effect=move):
    assert not Desktop.request_carto_checkpoint(app) and not hasattr(app,"carto_pending")
app=checkpoint_app()
with patch("command_deck_dialogs.deck_work_area",return_value=None),patch("command_deck_dialogs.prompt",return_value=True):
    assert Desktop.request_carto_checkpoint(app)
    assert app.carto_pending[0]==scope and app.carto_pending[1][:3]==(identity,"carto_checkpoint",dock)
    assert not Desktop.request_carto_checkpoint(app)
from persistent_surveyor import ACTIONS as SURVEYOR_HTTP_ACTIONS
assert "carto_checkpoint" not in SURVEYOR_HTTP_ACTIONS and "carto_confirm_empty" not in SURVEYOR_HTTP_ACTIONS
print("Cartographics native confirmation: decline, changed scope, single queued worker action and no HUD HTTP exposure passed")

# Independent EDDN station receipts stay bounded and private to the local UI.
public={"available":True,"enabled":True,"status":"EDDN accepted observation",
        "marketStatus":"Waiting for Market.json","marketStation":"Market Test",
        "marketObserved":"2026-12-30T00:01:00Z","shipyardStatus":"Accepted by EDDN",
        "shipyardStation":"Ship Test","shipyardObserved":"2026-12-30T00:02:00Z",
        "outfittingStatus":"EDDN rejected observation (HTTP 400)",
        "outfittingStation":"Module Test","outfittingObserved":"2026-12-30T00:03:00Z",
        "uploaderID":"SECRET","outfittingPayload":"SECRET"}
projected=frame(None,None,age=None,connections={"eddn":public})["connections"]["eddn"]
assert projected["marketStatus"]=="Waiting for Market.json"
assert projected["shipyardStation"]=="Ship Test" and projected["shipyardStatus"]=="Accepted by EDDN"
assert projected["outfittingStation"]=="Module Test" and "400" in projected["outfittingStatus"]
assert "uploaderID" not in projected and "outfittingPayload" not in projected
public["enabled"]=False
projected=frame(None,None,age=None,connections={"eddn":public})["connections"]["eddn"]
assert not any(key in projected for key in ("marketStation","shipyardStation","outfittingStation"))
print("Bounded independent EDDN receipt projection and consent boundary passed")
