"""Offline release selection and strict extraction fixtures."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from development_updater import choose,unpack,hash_file,ARCHIVE,REPO
commit="a"*40
tag="mongrel-scout-dev-"+commit[:12]
url="https://github.com/"+REPO+"/releases/download/"+tag+"/"+ARCHIVE
release={"draft":False,"prerelease":True,"tag_name":tag,
         "body":"Scout build sequence: 42\nScout commit: "+commit,
         "assets":[{"name":ARCHIVE,"browser_download_url":url,"digest":"sha256:"+"b"*64,"size":100}]}
assert choose([release],41)["sequence"]==42
assert choose([release],42) is None
assert choose([{**release,"prerelease":False}],41) is None
assert choose([release,release],41) is None
assert choose([{**release,"assets":[{**release["assets"][0],"digest":None}]}],41) is None
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    archive=root/ARCHIVE
    exe=root/"test.exe"
    exe.write_bytes(b"fixture")
    manifest={"schema":1,"channel":"standalone-scout-development","commit":commit,
              "buildSequence":42,"reportingEnabled":False,"filename":"MongrelScout.exe",
              "sha256":hash_file(exe)}
    def create(extra=None):
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("MongrelScout.exe",b"fixture")
            z.writestr("MongrelScoutSetup.exe",b"setup fixture")
            z.writestr("Scout-build.json",json.dumps(manifest))
            z.writestr("SHA256.txt","fixture")
            z.writestr("COMMAND-DECK-NOTICES.txt","required package notices")
            if extra: z.writestr(extra,b"bad")
        return {"commit":commit,"sequence":42,"size":archive.stat().st_size,"sha256":hash_file(archive)}
    offer=create()
    dest=root/"out"
    dest.mkdir()
    assert unpack(archive,dest,offer).read_bytes()==b"setup fixture"
    assert (dest/"COMMAND-DECK-NOTICES.txt").read_text()=="required package notices"
    # Simulate network chunks and prove the current update can report intermediate
    # progress before verification, without weakening digest/cleanup checks.
    from unittest.mock import patch
    from io import BytesIO
    from development_updater import download
    class SlowChunks(BytesIO):
        def read(self,size=-1):return super().read(min(size,67))
    progress=[];percentages=[]
    def capture(message,percent=None):
        progress.append(message);percentages.append(percent)
    with patch("development_updater.BUILD_SEQUENCE",41),patch("development_updater.open_url",return_value=SlowChunks(archive.read_bytes())):
        staged=download({**offer,"url":url},root/"updates",progress=capture)
        assert staged.read_bytes()==b"setup fixture"
        assert "0%" in progress[0] and any("100%" not in m and "0%" not in m for m in progress[1:-1])
        assert "100%" in progress[-2] and "verifying and extracting" in progress[-1]
    assert percentages[0]==0 and percentages[-2:]==[100,None] and percentages[:-1]==sorted(percentages[:-1])
    progress.clear()
    with patch("development_updater.BUILD_SEQUENCE",41),patch("development_updater.open_url",return_value=SlowChunks(b"short")):
        try:download({**offer,"url":url},root/"failed",progress=lambda message,percent=None:progress.append(message))
        except ValueError:pass
        else:raise AssertionError("Short download accepted")
    assert not list((root/"failed").iterdir()) and not any("100%" in p or "verifying" in p for p in progress)
    for bad in ("../escape.exe","MongrelHUD.exe"):
        offer=create(bad)
        try:
            unpack(archive,dest,offer)
            raise AssertionError("Unsafe package accepted")
        except ValueError: pass
print("Development updater channel, sequence, digest and archive validation fixtures passed")

# Approved in-app update must hand off directly, wait, install, and relaunch.
from unittest.mock import patch
from development_updater import launch_setup
from setup_desktop import apply_approved_update
import os
with patch("development_updater.subprocess.Popen") as popen:
    setup=Path("staged")/"MongrelScoutSetup.exe"
    launch_setup(setup)
    args,kwargs=popen.call_args
    assert args[0]==[str(setup),"--apply-update","--previous-pid",str(os.getpid())]
    assert kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"]=="1"
calls=[]
def wait(pid):
    calls.append(("wait",pid))
def install(folder):
    calls.append(("install",folder))
    return {"executable":"installed/MongrelScout.exe"}
def launch(exe):
    calls.append(("launch",exe))
folder=Path("staged")
apply_approved_update(folder,123,wait=wait,installer=install,launcher=launch)
assert calls==[("wait",123),("install",folder),("launch",Path("installed/MongrelScout.exe"))]
def fail(folder):
    raise ValueError("qualification failed")
calls.clear()
try:
    apply_approved_update(folder,123,wait=wait,installer=fail,launcher=launch)
    raise AssertionError("Invalid package accepted")
except ValueError:
    assert calls==[("wait",123)]
print("One-click approved updater handoff and fail-closed relaunch fixtures passed")

if os.name == "nt":
    import subprocess
    from setup_desktop import wait_for_previous
    with subprocess.Popen([sys.executable,"-c","import time; time.sleep(0.3)"]) as child:
        wait_for_previous(child.pid)
        assert child.poll() == 0
print("Windows process exit handoff fixture passed (on Windows)")


# The default updater must not select the reporting-capable channel.
from release_policy import CHANNEL,REPORTING_CAPABLE,VERSION
assert CHANNEL=="standalone-scout-development" and REPORTING_CAPABLE is False and VERSION=="0.1.0-dev.1"
candidate={**release,"tag_name":"mongrel-scout-rc-"+commit[:12]}
assert choose([candidate],41) is None
from setup_desktop import package,launch
with TemporaryDirectory() as tmp:
    folder=Path(tmp)
    exe=folder/"MongrelScout.exe"
    exe.write_bytes(b"fixture")
    manifest={"schema":1,"channel":"standalone-scout-candidate","version":VERSION,
              "commit":commit,"reportingEnabled":True,"filename":"MongrelScout.exe","sha256":hash_file(exe)}
    (folder/"Scout-build.json").write_text(json.dumps(manifest))
    try:
        package(folder)
        raise AssertionError("Development installer accepted reporting-capable package")
    except ValueError:
        pass
    with patch("setup_desktop.CHANNEL","standalone-scout-candidate"),patch("setup_desktop.REPORTING_CAPABLE",True):
        assert package(folder)[0]==exe
        with patch("setup_desktop.subprocess.Popen") as popen:
            launch(exe)
            assert popen.call_args.args[0]==[str(exe),"--show-window"]
print("Separate reporting candidate and development channel isolation passed")

# Candidate builds accept only a newer candidate sequence and qualified package.
import development_updater as updater
from update_ui import update_blocker
from types import SimpleNamespace
candidate_archive="MongrelScout-Candidate-Windows.zip"
candidate_tag="mongrel-scout-rc-"+commit[:12]
candidate_url="https://github.com/"+REPO+"/releases/download/"+candidate_tag+"/"+candidate_archive
candidate_release={**release,"tag_name":candidate_tag,"assets":[{**release["assets"][0],
    "name":candidate_archive,"browser_download_url":candidate_url}]}
assert choose([candidate_release],41) is None
with patch.multiple(updater,REPORTING_CAPABLE=True,CHANNEL="standalone-scout-candidate",
                    VERSION="0.1.0-rc.1",ARCHIVE=candidate_archive,TAG_PREFIX="mongrel-scout-rc-"):
    assert choose([release,candidate_release],41)["url"]==candidate_url
    assert choose([release],41) is None
    assert choose([candidate_release],42) is None
    assert choose([candidate_release,candidate_release],41) is None
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        archive=root/candidate_archive
        exe=root/"test.exe"
        exe.write_bytes(b"fixture")
        manifest={"schema":1,"channel":"standalone-scout-candidate","commit":commit,
                  "version":"0.1.0-rc.2","buildSequence":42,"reportingEnabled":True,
                  "filename":"MongrelScout.exe","sha256":hash_file(exe)}
        proof={"ok":True,"packaged":True,"reportingCapable":True,"version":"0.1.0-rc.2"}
        def candidate_package(changes=None,report=proof):
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr("MongrelScout.exe",b"fixture")
                z.writestr("MongrelScoutSetup.exe",b"setup")
                z.writestr("Scout-build.json",json.dumps({**manifest,**(changes or {})}))
                z.writestr("SHA256.txt","fixture")
                z.writestr("COMMAND-DECK-NOTICES.txt","required package notices")
                if report is not None:
                    z.writestr("qualification.json",json.dumps(report))
            return {"commit":commit,"sequence":42,"size":archive.stat().st_size,"sha256":hash_file(archive)}
        def attempt(offer):
            with TemporaryDirectory(dir=root) as dest:
                return unpack(archive,Path(dest),offer).read_bytes()
        assert attempt(candidate_package())==b"setup"
        for changes,report in (({"reportingEnabled":False},proof),
                ({"channel":"standalone-scout-development"},proof),({"version":"0.0.9-rc.9"},proof),
                ({"version":"0.1.0-dev.1"},proof),({},None),({},dict(proof,reportingCapable=False)),
                ({},dict(proof,version="0.1.0-rc.1"))):
            try:
                attempt(candidate_package(changes,report))
                raise AssertionError("Incompatible candidate accepted")
            except ValueError:
                pass
    assert update_blocker(SimpleNamespace()) is None
    assert "website reporting" in update_blocker(SimpleNamespace(reporting_owned=True))
    assert "website reporting" in update_blocker(SimpleNamespace(reporting_action=("stop",None)))
    assert "website reporting" in update_blocker(SimpleNamespace(reporting=SimpleNamespace(capture=object())))
    assert "Raven reporting" in update_blocker(SimpleNamespace(hud_bridge=SimpleNamespace(raven=SimpleNamespace(writer=object()))))
    assert "review windows" in update_blocker(SimpleNamespace(website_dialog=SimpleNamespace(closed=False)))
    assert "Surveyor" in update_blocker(SimpleNamespace(surveyor_action=object()))
assert update_blocker(SimpleNamespace(reporting_owned=True)) is None
print("Candidate-only selection, downgrade rejection, packaged evidence and writer guards passed")

# A valid index with no newer build differs from incomplete release metadata
# or a network/TLS failure. Never leak raw exception messages to the UI.
import ssl
from urllib.error import URLError,HTTPError
from unittest.mock import Mock
assert updater.choose([release],42,strict=True) is None
assert updater.choose([release],41,strict=True)["sequence"]==42
for rows in ([release,release],[{**release,"assets":[]}],
             [release,{**release,"body":release["body"].replace("42","43"),"assets":[]}]):
    try:
        updater.choose(rows,41,strict=True)
        raise AssertionError("Unverified newer release treated as current")
    except updater.UpdateError as exc:
        assert exc.code=="release_metadata"
assert "certificate" in updater.failure_reason(URLError(ssl.SSLError("private diagnostic")))
assert "private diagnostic" not in updater.failure_reason(URLError(ssl.SSLError("private diagnostic")))
assert "timed out" in updater.failure_reason(URLError(TimeoutError()))
assert "rate limit" in updater.failure_reason(HTTPError(updater.API,429,"rate limit",{},None))
assert "integrity" in updater.failure_reason(ValueError("private"),downloading=True)
ctx=ssl.create_default_context()
with patch("development_updater.website_tls_context",return_value=ctx) as trust,patch("development_updater.build_opener") as build:
    updater.open_url(updater.API)
    trust.assert_called_once_with()
    assert any(isinstance(handler, __import__("urllib.request",fromlist=["HTTPSHandler"]).HTTPSHandler) and handler._context is ctx for handler in build.call_args.args)
with patch("development_updater.BUILD_SEQUENCE",41),patch("development_updater.open_url") as opened:
    response=opened.return_value.__enter__.return_value
    response.read.return_value=b'{"message":"not a release list"}'
    try: updater.check()
    except updater.UpdateError as exc: assert exc.code=="index_invalid"
    else: raise AssertionError("Invalid index treated as current")
print("Updater verified TLS, release validation and redacted failure diagnostics passed")

# One-shot update receipt is bound to the installed build and scope; ordinary
# launches cannot accidentally enable production reporting.
from update_ui import write_resume,take_resume,credential_digest,restore_reporting,RESUME_NAME
from unittest.mock import Mock

def ready_restore_probe():
    probe=Mock()
    probe.transport=Mock()
    probe.advance.return_value=("ready",probe.transport)
    return probe

with TemporaryDirectory() as folder:
    root=Path(folder)
    scope={"commander":"Synthetic","directory":"journal"}
    offer={"sequence":55,"commit":"b"*40}
    def codec(data,protect):
        return b"TEST"+data if protect else data[4:]
    with patch("update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.updater.BUILD_SEQUENCE",55),patch("update_ui.updater.BUILD_COMMIT","b"*40):
        write_resume(root,offer,scope,credential_digest("website"),credential_digest("raven"),True,codec=codec)
        assert take_resume(root,False,codec=codec) is None
        assert not (root/RESUME_NAME).exists()
        write_resume(root,offer,scope,credential_digest("website"),credential_digest("raven"),True,codec=codec)
        receipt=take_resume(root,True,codec=codec)
        assert receipt["scope"]==scope and receipt["telemetry"] is True
        assert take_resume(root,True,codec=codec) is None
        app=SimpleNamespace(last_snapshot={"hudCompatibilityReady":True},reader=object(),
            reporting_action=None,surveyor_action=None,preferences_root=root,
            integration_scope=lambda:scope,request_reporting_start=Mock(return_value=True),website_restore_probe=ready_restore_probe(),
            hud_bridge=SimpleNamespace(resume_raven_reporting=Mock(side_effect=["waiting","restored"])),settings_text=Mock())
        with patch("update_ui.matching_credential",side_effect=["website","raven","raven"]):
            # Website can resume once while the Raven cursor is not ready.
            # Delayed bridge qualification must not consume Raven authority.
            assert not restore_reporting(app,receipt) and receipt["raven"]
            assert receipt["website"] is None
            assert restore_reporting(app,receipt) and receipt["raven"] is None
            assert restore_reporting(app,receipt)
        app.request_reporting_start.assert_called_once_with("website",confirmed=True,resume_pending=True,share_telemetry=True,verified_transport=app.website_restore_probe.transport)
        assert app.hud_bridge.resume_raven_reporting.call_count==2
        app.hud_bridge.resume_raven_reporting.assert_called_with("raven","Synthetic")
        app.integration_scope=lambda:{"commander":"Other","directory":"journal"}
        app.request_reporting_start.reset_mock()
        assert restore_reporting(app,receipt)
        app.request_reporting_start.assert_not_called()
        write_resume(root,offer,scope,credential_digest("website"),None,False,codec=codec)
        with patch("update_ui.updater.BUILD_SEQUENCE",56):
            assert take_resume(root,True,codec=codec) is None
print("Update-only scoped, one-shot credential restore passed")

# The new installed build retains unclaimed authorization through interrupted
# startup; website and Raven claim independently, once, before arming.
from update_ui import cancel_resume, UpdateController
with TemporaryDirectory() as folder:
    root=Path(folder)
    scope={"commander":"Synthetic","directory":"journal"}
    offer={"sequence":55,"commit":"b"*40}
    def codec(data,protect): return b"TEST"+data if protect else data[4:]
    with patch("update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.updater.BUILD_SEQUENCE",55),patch("update_ui.updater.BUILD_COMMIT","b"*40):
        write_resume(root,offer,scope,credential_digest("website"),credential_digest("raven"),True,codec=codec)
        first=take_resume(root,True,codec=codec,retain=True)
        assert first and (root/RESUME_NAME).exists()
        app=SimpleNamespace(last_snapshot={},reader=None,reporting_action=None,surveyor_action=None,
            preferences_root=root,integration_scope=lambda:scope,request_reporting_start=Mock(return_value=True),website_restore_probe=ready_restore_probe(),
            hud_bridge=None,restore_pending=True,settings_text=Mock(),update_resume=first,pending_update_setup=None)
        assert not restore_reporting(app,first,persist=True,codec=codec)
        controller=UpdateController(app)
        controller.close()
        assert (root/RESUME_NAME).exists()
        receipt=take_resume(root,True,codec=codec,retain=True)
        assert receipt==first and receipt["created"]==first["created"]
        app.update_resume=receipt
        app.reader=object()
        app.last_snapshot={"hudCompatibilityReady":True}
        def start_website(*a,**kw):
            # Website claims before arming, preserving only Raven with the original expiry.
            pending=take_resume(root,True,codec=codec,retain=True)
            assert pending["website"] is None and pending["raven"]==first["raven"]
            assert pending["created"]==first["created"]
            app.reporting_action=("start",object())
            return True
        app.request_reporting_start.side_effect=start_website
        with patch("update_ui.matching_credential",return_value="matching"):
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            assert receipt["website"] is None and receipt["raven"]
            assert app.raven_restore_status=="waiting"
            app.reporting_action=None
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            assert (root/RESUME_NAME).exists()
            # The renderer/bridge qualifies later. At that instant, consume
            # the durable Raven portion BEFORE any writer is created.
            def restore_raven(key,commander,*,claim):
                assert key=="matching" and commander=="Synthetic"
                assert claim()
                assert not (root/RESUME_NAME).exists()
                return "restored"
            app.hud_bridge=SimpleNamespace(resume_raven_reporting=Mock(side_effect=restore_raven))
            assert restore_reporting(app,receipt,persist=True,codec=codec)
            assert app.raven_restore_status=="restored"
            assert take_resume(root,True,codec=codec,retain=True) is None
            app.request_reporting_start.assert_called_once()
            app.hud_bridge.resume_raven_reporting.assert_called_once()
        # Manual stop cancels remaining update-only authority durably.
        write_resume(root,offer,scope,None,credential_digest("raven"),False,codec=codec)
        app.update_resume=take_resume(root,True,codec=codec,retain=True)
        assert cancel_resume(app,"raven",codec=codec)
        assert take_resume(root,True,codec=codec,retain=True) is None
        # Expiry/scope mismatch is final, never arm a changed identity.
        write_resume(root,offer,scope,None,credential_digest("raven"),False,codec=codec)
        receipt=take_resume(root,True,codec=codec,retain=True)
        app.integration_scope=lambda:{"commander":"Other","directory":"journal"}
        app.hud_bridge.resume_raven_reporting.reset_mock()
        assert restore_reporting(app,receipt,persist=True,codec=codec)
        assert app.raven_restore_status=="scope_changed" and not (root/RESUME_NAME).exists()
        app.hud_bridge.resume_raven_reporting.assert_not_called()
print("Interrupted startup, per-writer durable update claims, cancellation and scope checks passed")

# Healthy normal-exit ownership is saved only after both old writers close.
from update_ui import close_reporting_for_restart,stop_raven_for_restart,save_clean_restart,RESTART_SECONDS
from threading import Event,Lock
with TemporaryDirectory() as folder:
    root=Path(folder)
    scope={"commander":"Synthetic","directory":str(root.resolve())}
    token="inert-token"
    key="inert-key"
    def codec(data,protect): return b"TEST"+data if protect else data[4:]
    from update_ui import credential_digest,claim_resume
    def reporting_fixture():
        return SimpleNamespace(capture=SimpleNamespace(commander="Synthetic",_delivery_allowed=lambda:True,send_blocked=False,transport=SimpleNamespace(_token=token),delivery_stop=Event(),finish_delivery=Mock()),
            reader=SimpleNamespace(directory=root),stopping=Event(),telemetry=object(),request_stop=Mock(),close=Mock())
    with patch("update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.updater.BUILD_SEQUENCE",55),patch("update_ui.updater.BUILD_COMMIT","b"*40),patch("update_ui.matching_credential",return_value=token):
        reporting=reporting_fixture()
        site,share=close_reporting_for_restart(reporting,root,scope)
        assert site==credential_digest(token) and share is True
        reporting.capture.finish_delivery.assert_called_once_with(wait=True)
        assert reporting.capture.delivery_stop.is_set()
        reporting.request_stop.assert_called_once()
        reporting.close.assert_called_once()
        restricted=reporting_fixture()
        restricted.capture.send_blocked=True
        restricted.capture.market_only=True
        assert close_reporting_for_restart(restricted,root,scope)==(credential_digest(token),False)
        # A last in-flight auth failure must revoke even the restricted lease.
        restricted=reporting_fixture()
        restricted.capture.send_blocked=True
        restricted.capture.market_only=True
        restricted.capture.finish_delivery.side_effect=lambda **kw:setattr(restricted.capture,"market_only",False)
        assert close_reporting_for_restart(restricted,root,scope)==(None,False)
        for mode in ("blocked","stopping","wrong_scope","no_credential"):
            r=reporting_fixture()
            if mode=="blocked": r.capture.send_blocked=True
            if mode=="stopping": r.stopping.set()
            if mode=="wrong_scope": r.capture.commander="Other"
            with patch("update_ui.matching_credential",return_value=None if mode=="no_credential" else token):
                assert close_reporting_for_restart(r,root,scope)==(None,False)
            r.close.assert_called_once()
        runtime=SimpleNamespace(scope=("session","Synthetic"),writer=SimpleNamespace(blocked=False,queue=[],future=None,key=key),stop_reporting=Mock())
        bridge=SimpleNamespace(lock=Lock(),raven=runtime)
        raven=stop_raven_for_restart(bridge,root,scope)
        assert raven==credential_digest(key)
        runtime.stop_reporting.assert_called_once()
        for field,value in (("blocked",True),("queue",[object()]),("future",object())):
            old=getattr(runtime.writer,field)
            setattr(runtime.writer,field,value)
            assert stop_raven_for_restart(bridge,root,scope) is None
            setattr(runtime.writer,field,old)
        assert not (root/RESUME_NAME).exists()
        save_clean_restart(root,scope,site,raven,share,codec=codec)
        receipt=take_resume(root,True,codec=codec,retain=True)
        assert receipt["kind"]=="restart" and receipt["scope"]==scope and receipt["telemetry"] is True
        assert token.encode() not in (root/RESUME_NAME).read_bytes() and key.encode() not in (root/RESUME_NAME).read_bytes()
        # Wait for a genuinely recent append and then consume each permission
        # before granting it. Stop/credential change still cancel restoration.
        reader=Mock()
        reader.reporting_evidence.return_value=False
        app=SimpleNamespace(last_snapshot={"hudCompatibilityReady":True},reader=reader,
            reporting_action=None,surveyor_action=None,preferences_root=root,
            integration_scope=lambda:scope,request_reporting_start=Mock(return_value=True),website_restore_probe=ready_restore_probe(),
            hud_bridge=SimpleNamespace(resume_raven_reporting=Mock(return_value="restored")),settings_text=Mock())
        assert not restore_reporting(app,receipt,persist=True,codec=codec)
        app.request_reporting_start.assert_not_called()
        reader.reporting_evidence.return_value=True
        with patch("update_ui.matching_credential",side_effect=[token,key]):
            assert restore_reporting(app,receipt,persist=True,codec=codec)
        app.request_reporting_start.assert_called_once_with(token,confirmed=True,resume_pending=True,share_telemetry=True,verified_transport=app.website_restore_probe.transport)
        assert not (root/RESUME_NAME).exists()
        save_clean_restart(root,scope,site,None,True,codec=codec)
        receipt=take_resume(root,True,codec=codec,retain=True)
        with patch("update_ui.time.time",return_value=receipt["created"]+86400):
            assert take_resume(root,True,codec=codec,retain=True)["kind"]=="restart"
        with patch("update_ui.time.time",return_value=receipt["created"]+RESTART_SECONDS+1):
            assert take_resume(root,True,codec=codec,retain=True) is None
print("Clean normal-exit receipt, healthy-only website/Raven restore, Scout Link consent, expiry and actual one-shot claim passed")

# Startup identity verification must not spend the durable one-shot consent
# while the website is temporarily unavailable. No actual network request.
with TemporaryDirectory() as folder:
    root=Path(folder)
    scope={"commander":"Synthetic","directory":"journal"}
    token="mscout_"+"x"*43
    codec=lambda raw,protect:b"TEST"+raw if protect else raw[4:]
    with patch("update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.updater.BUILD_SEQUENCE",55),patch("update_ui.updater.BUILD_COMMIT","b"*40):
        write_resume(root,{"sequence":55,"commit":"b"*40},scope,credential_digest(token),None,True,codec=codec)
        receipt=take_resume(root,True,codec=codec,retain=True)
        probe=Mock()
        probe.advance.return_value=("retry_scheduled",None)
        app=SimpleNamespace(last_snapshot={"hudCompatibilityReady":True},reader=object(),
            reporting_action=None,surveyor_action=None,preferences_root=root,integration_scope=lambda:scope,
            request_reporting_start=Mock(return_value=False),website_restore_probe=probe,
            update_resume=receipt,hud_bridge=None,settings_text=Mock())
        with patch("update_ui.matching_credential",return_value=token):
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
        assert take_resume(root,True,codec=codec,retain=True)==receipt and receipt["website"]==credential_digest(token)
        app.request_reporting_start.assert_not_called()
print("Temporary startup identity outage keeps the original protected receipt")

# Actual async probe and protected receipt lifecycle with a simulated clock.
# The real fixed-host HTTPS adapter is mocked; only GET is allowed.
from update_ui import WebsiteRestoreProbe
from live_reporting import WebsiteTransport
from threading import Event
from datetime import datetime,timezone
from functools import partial
from website_identity import PATH,retry_after_seconds
import ssl

assert retry_after_seconds("600")==600
assert retry_after_seconds("Thu, 01 Jan 2026 00:02:00 GMT",datetime(2026,1,1,tzinfo=timezone.utc))==120
assert retry_after_seconds("invalid") is None
with TemporaryDirectory() as folder:
    root=Path(folder)
    scope={"commander":"Synthetic","directory":"journal"}
    token="mscout_"+"x"*43
    codec=lambda raw,protect:b"TEST"+raw if protect else raw[4:]
    clock=[1000.]
    wall=[__import__("time").time()]
    factory=Mock()
    connection=factory.return_value
    response=connection.getresponse.return_value
    header=[None]
    response.getheader.side_effect=lambda name,*args: "application/json" if name=="Content-Type" else header[0] if name=="Retry-After" else None
    response.status=200
    response.read.return_value=b'{"ok":true,"commander":"Synthetic","ownerId":"fixture-owner","access":"site_admin"}'
    entered,release=Event(),Event()
    def offline(*args,**kwargs):
        assert args==("GET",PATH)
        entered.set()
        assert release.wait(3)
        raise TimeoutError("fixture offline")
    connection.request.side_effect=offline
    def new_probe():
        return WebsiteRestoreProbe(clock=lambda:clock[0],wall=lambda:wall[0],
            verify=partial(WebsiteTransport,connection_factory=factory))
    def advance_clock(seconds):
        clock[0]+=seconds
        wall[0]+=seconds
    def settled(probe):
        try:probe.future.result(timeout=3)
        except PermissionError:pass
    with patch("update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.updater.BUILD_SEQUENCE",55),patch("update_ui.updater.BUILD_COMMIT","b"*40),patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("update_ui.matching_credential",return_value=token):
        write_resume(root,{"sequence":55,"commit":"b"*40},scope,credential_digest(token),None,True,codec=codec)
        receipt=take_resume(root,True,codec=codec,retain=True)
        original_created=receipt["created"]
        probe=new_probe()
        app=SimpleNamespace(last_snapshot={"hudCompatibilityReady":True},reader=object(),generation=1,
            reporting_action=None,surveyor_action=None,preferences_root=root,integration_scope=lambda:scope,
            request_reporting_start=Mock(),website_restore_probe=probe,update_resume=receipt,hud_bridge=None,settings_text=Mock())
        try:
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            assert entered.wait(2) and not probe.future.done()
            # Main-thread ticks return while the independent GET is blocked.
            for _ in range(5):assert not restore_reporting(app,receipt,persist=True,codec=codec)
            assert connection.request.call_count==1 and receipt["website"]
            app.request_reporting_start.assert_not_called()
            release.set()
            settled(probe)
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            assert probe.state=="retry_scheduled" and receipt["websiteRetryAt"]==wall[0]+60
            assert receipt["created"]==original_created
            saved=take_resume(root,True,codec=codec,retain=True)
            assert saved==receipt
            probe.close()
            probe=new_probe()
            app.website_restore_probe=probe
            app.update_resume=receipt=saved
            # A restart cannot bypass the persisted delay.
            advance_clock(59)
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            assert connection.request.call_count==1 and probe.state=="retry_scheduled"
            advance_clock(1)
            connection.request.side_effect=None
            response.status=503
            header[0]="120"
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            settled(probe)
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            assert receipt["websiteRetryAt"]==wall[0]+120
            advance_clock(119)
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            assert connection.request.call_count==2
            advance_clock(1)
            response.status=429
            header[0]="225"
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            settled(probe)
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            assert receipt["websiteRetryAt"]==wall[0]+225
            advance_clock(224)
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            assert connection.request.call_count==3
            advance_clock(1)
            response.status=200
            header[0]=None
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            proof=probe.future.result(timeout=3)
            def start(value,*,confirmed,resume_pending,share_telemetry,verified_transport):
                assert value==token and confirmed and resume_pending and share_telemetry
                assert verified_transport is proof and proof.fresh_for(token,"Synthetic")
                assert not (root/RESUME_NAME).exists() # claim precedes any owner
                return True
            app.request_reporting_start.side_effect=start
            assert restore_reporting(app,receipt,persist=True,codec=codec)
            assert receipt["website"] is None and receipt["created"]==original_created
            app.request_reporting_start.assert_called_once()
            assert connection.request.call_count==4
            assert all(c.args==("GET",PATH) for c in connection.request.call_args_list)
            proof.close()
        finally:
            release.set()
            probe.close()

        # Authentication, TLS, redirect, malformed identity and mismatched
        # commander are terminal, never automatically retried.
        for mode in ("auth","tls","redirect","malformed","mismatch"):
            write_resume(root,{"sequence":55,"commit":"b"*40},scope,credential_digest(token),None,True,codec=codec)
            app.update_resume=receipt=take_resume(root,True,codec=codec,retain=True)
            app.website_restore_probe=probe=new_probe()
            app.request_reporting_start.reset_mock()
            response.status={"auth":401,"redirect":302}.get(mode,200)
            response.read.return_value=(b'{"ok":true,"commander":"Other","ownerId":"fixture-owner"}' if mode=="mismatch" else
                b'invalid json' if mode=="malformed" else b'{"ok":true,"commander":"Synthetic","ownerId":"fixture-owner"}')
            connection.request.side_effect=ssl.SSLCertVerificationError("fixture TLS refusal") if mode=="tls" else None
            assert not restore_reporting(app,receipt,persist=True,codec=codec)
            settled(probe)
            assert restore_reporting(app,receipt,persist=True,codec=codec)
            assert receipt["website"] is None and not (root/RESUME_NAME).exists()
            app.request_reporting_start.assert_not_called()
            probe.close()
        # A stop during an unfinished GET removes consent, and its late
        # success is closed rather than starting reporting.
        response.status=200
        response.read.return_value=b'{"ok":true,"commander":"Synthetic","ownerId":"fixture-owner"}'
        entered.clear();release.clear()
        def delayed(*args,**kwargs):
            entered.set()
            assert release.wait(3)
        connection.request.side_effect=delayed
        write_resume(root,{"sequence":55,"commit":"b"*40},scope,credential_digest(token),None,False,codec=codec)
        app.update_resume=receipt=take_resume(root,True,codec=codec,retain=True)
        app.website_restore_probe=probe=new_probe()
        assert not restore_reporting(app,receipt,persist=True,codec=codec)
        assert entered.wait(2)
        future=probe.future
        assert cancel_resume(app,"website",codec=codec)
        assert not (root/RESUME_NAME).exists()
        release.set()
        discarded=future.result(timeout=3)
        probe.executor.shutdown(wait=True)
        assert discarded.closed
        assert restore_reporting(app,receipt,persist=True,codec=codec)
        app.request_reporting_start.assert_not_called()
        probe.close()
print("Async startup GET, persisted offline/503/429 cooldown, exact one-shot transfer, terminal checks and late cancellation passed")

# A completed preflight is not itself permission. Re-check scope, credential,
# expiry and durable claim before using it, even if the GET succeeded.
with TemporaryDirectory() as folder:
    root=Path(folder)
    scope={"commander":"Synthetic","directory":"journal"}
    token="mscout_"+"x"*43
    codec=lambda raw,protect:b"TEST"+raw if protect else raw[4:]
    factory=Mock()
    conn=factory.return_value
    reply=conn.getresponse.return_value
    reply.status=200
    reply.getheader.return_value="application/json"
    reply.read.return_value=b'{"ok":true,"commander":"Synthetic","ownerId":"fixture-owner"}'
    with patch("update_ui.updater.REPORTING_CAPABLE",True),patch("update_ui.updater.BUILD_SEQUENCE",55),patch("update_ui.updater.BUILD_COMMIT","b"*40),patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("update_ui.matching_credential",return_value=token):
        for mode in ("scope","credential","expired","storage"):
            write_resume(root,{"sequence":55,"commit":"b"*40},scope,credential_digest(token),None,False,codec=codec)
            receipt=take_resume(root,True,codec=codec,retain=True)
            probe=WebsiteRestoreProbe(verify=partial(WebsiteTransport,connection_factory=factory))
            app=SimpleNamespace(last_snapshot={"hudCompatibilityReady":True},reader=object(),
                reporting_action=None,surveyor_action=None,preferences_root=root,integration_scope=lambda:scope,
                request_reporting_start=Mock(),website_restore_probe=probe,update_resume=receipt,hud_bridge=None,settings_text=Mock())
            try:
                assert not restore_reporting(app,receipt,persist=True,codec=codec)
                proof=probe.future.result(timeout=3)
                if mode=="scope":
                    app.integration_scope=lambda:{"commander":"Other","directory":"journal"}
                    assert restore_reporting(app,receipt,persist=True,codec=codec)
                elif mode=="credential":
                    with patch("update_ui.matching_credential",return_value=None):
                        assert restore_reporting(app,receipt,persist=True,codec=codec)
                elif mode=="expired":
                    with patch("update_ui.time.time",return_value=receipt["created"]+901):
                        assert restore_reporting(app,receipt,persist=True,codec=codec)
                else:
                    with patch("update_ui.save_resume",side_effect=OSError("fixture storage unavailable")):
                        assert not restore_reporting(app,receipt,persist=True,codec=codec)
                        assert receipt["website"] and (root/RESUME_NAME).exists()
                    calls=conn.request.call_count
                    assert restore_reporting(app,receipt,persist=True,codec=codec)
                    assert conn.request.call_count==calls
                assert proof.closed and receipt["website"] is None and not (root/RESUME_NAME).exists()
                app.request_reporting_start.assert_not_called()
            finally:probe.close()
print("Completed identity result cannot bypass scope, credential, lifetime or durable-claim guards")
