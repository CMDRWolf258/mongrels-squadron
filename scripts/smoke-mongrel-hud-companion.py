from __future__ import annotations
import sys
import tempfile
import types
from pathlib import Path

# GitHub's Linux runner does not ship Tk. The smoke test exercises the
# non-GUI companion core, so provide an import-only stub.
sys.modules.setdefault("tkinter", types.ModuleType("tkinter"))

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"downloads"/"mongrel-hud"))
import mongrel_hud as hud

# Release notes and runtime must agree, without a duplicated version literal.
import re
release_heading = (ROOT/"downloads"/"mongrel-hud"/"README.md").read_text(encoding="utf-8").splitlines()[0]
release_match = re.fullmatch(r"## Mongrel HUD (\d+\.\d+\.\d+) — .+", release_heading)
assert release_match and hud.APP_VERSION == release_match.group(1), "HUD runtime and release notes disagree"

from test_hud_updater import test as test_update_recovery
test_update_recovery()


# Exercise the post-deployment reader offline using inert data, including
# mismatched builds even when the published ZIP digest itself is valid.
def test_hud_release():
    import hashlib
    import io
    import struct
    import zipfile
    import zlib
    from verify_mongrel_downloads import verify_hud

    root = ROOT / "downloads" / "mongrel-hud"
    version = hud.APP_VERSION
    controller = (root / "controller.html").read_bytes()

    def check(runtime=version, page=controller, bad_digest=False):
        payload = bytearray()
        directory = bytearray()
        for name, raw, kind in [(b"mongrel_hud\0", runtime.encode(), b"s"), (b"controller.html\0", page, b"x")]:
            compressed = zlib.compress(raw)
            directory += struct.pack("!iIIIBc", 18 + len(name), len(payload), len(compressed), len(raw), 1, kind)
            directory += name
            payload += compressed
        cookie = struct.pack("!8sIIII64s", b"MEI\014\013\012\013\016", len(payload) + len(directory) + 88,
                             len(payload), len(directory), 312, b"python312.dll")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("MongrelHUD.exe", b"MZ" + payload + directory + cookie)
            archive.writestr("README.md", (root / "README.md").read_bytes())
        data = stream.getvalue()
        release = {
            "name": "Mongrel HUD Windows v" + version,
            "body": f"Current version: {version}.",
            "assets": [{"name": "MongrelHUD-Windows.zip", "size": len(data),
                        "digest": "sha256:" + hashlib.sha256(b"" if bad_digest else data).hexdigest()}],
        }
        return verify_hud(data, release)

    assert check() == version
    for changes, expected in [({"runtime": version + "1"}, "Runtime version"),
                              ({"page": b"old"}, "iPad controller"), ({"bad_digest": True}, "digest")]:
        try:
            check(**changes)
        except ValueError as exc:
            assert expected in str(exc), exc
        else:
            raise AssertionError(f"Accepted mismatched {expected}")


test_hud_release()

assert "exploration" in hud.VALID_PROFILES
assert "surveyor_dss" in hud.PANEL_IDS and "surveyor_body" in hud.PANEL_IDS
legacy = hud.normalized_layout({"panels":{"surveyor":{"visible":True,"profiles":["surface","navigation"]}}})
assert legacy["panels"]["surveyor"]["profiles"] == ["exploration"]
assert legacy["panels"]["surveyor"]["visible"] is True
custom = hud.normalized_layout({"panels":{"surveyor":{"visible":True,"profiles":["combat","navigation"]}}})
assert custom["panels"]["surveyor"]["profiles"] == ["combat","navigation"]
assert hud.SCOUT_STATE_URL=="http://127.0.0.1:43857/v1/state"
assert hud.CONTROLLER_PORT==43858
assert hud.CONTROLLER_HOSTNAME=="mongrel-hud.local"
assert hud.CONTROLLER_STABLE_URL=="http://mongrel-hud.local:43858"

# Only a single short Elite-style system name may be returned from the Windows clipboard.
assert hud._validate_clipboard_system_name("NGC 2546 Sector UZ-G d10-16")=="NGC 2546 Sector UZ-G d10-16"
assert hud._validate_clipboard_system_name("  Diaba  ")=="Diaba"
for unsafe in ("", "password\nsecond line", "https://example.com", "a"*141, "a;b", "a@example.com"):
    try:
        hud._validate_clipboard_system_name(unsafe)
        raise AssertionError("Unexpected clipboard text accepted")
    except ValueError as exc:
        assert str(exc)=="clipboard_not_system_name"


# Clipboard writes go ONLY to the paired Windows HUD, never an upstream
# Cloudflare endpoint. Reject arbitrary/multiline text before invoking tools.
from unittest import mock
with mock.patch.object(hud.sys,"platform","win32"), mock.patch.object(
    hud.subprocess,"run",return_value=types.SimpleNamespace(returncode=0)
) as run:
    assert hud._copy_system_to_windows_clipboard(" NGC 2546 Sector UZ-G d10-16 ")=="NGC 2546 Sector UZ-G d10-16"
    assert run.call_count==1
    args,kwargs=run.call_args
    assert args[0][0]=="powershell.exe"
    assert kwargs["input"]=="NGC 2546 Sector UZ-G d10-16"
    assert "NGC 2546" not in " ".join(args[0]),"System name must not enter shell command arguments"
    try:
        hud._copy_system_to_windows_clipboard("http://wrong-site.example")
        raise AssertionError("Invalid clipboard input reached shell")
    except ValueError as exc:
        assert str(exc)=="clipboard_not_system_name"
    assert run.call_count==1
with mock.patch.object(hud.sys,"platform","win32"), mock.patch.object(
    hud.subprocess,"run",return_value=types.SimpleNamespace(returncode=1)
):
    try:
        hud._copy_system_to_windows_clipboard("Diaba")
        raise AssertionError("Failed clipboard write accepted")
    except ValueError as exc:
        assert str(exc)=="clipboard_write_failed"

assert hud.PAIRING_COOKIE_MAX_AGE>=60*60*24*180
assert hud.version_tuple("0.16.0")==(0,16,0)
assert hud.version_tuple("v1.2.3")==(1,2,3)
# Cover older releases and both sides of the current boundary without
# maintaining a list of every past patch.
current=hud.version_tuple(hud.APP_VERSION)
for older in ["0.15.0", "0.16.10", "0.17.22"]:
    assert not hud.MongrelHudApp._update_snapshot_is_newer({"version":older})
if current[-1]:
    previous=".".join(map(str, (*current[:-1],current[-1]-1)))
    assert not hud.MongrelHudApp._update_snapshot_is_newer({"version":previous})
assert hud.MongrelHudApp._update_snapshot_is_newer({"version":hud.APP_VERSION}) is False
future_version=".".join(map(str, (*current[:-1],current[-1]+1)))
assert hud.MongrelHudApp._update_snapshot_is_newer({"version":future_version}) is True
release=hud.update_from_release_payload({
    "name":"Mongrel HUD Windows v"+future_version,
    "assets":[{"name":"MongrelHUD-Windows.zip","browser_download_url":"https://github.com/CMDRWolf258/mongrels-squadron/releases/download/mongrel-hud-latest/MongrelHUD-Windows.zip","digest":"sha256:"+"a"*64,"size":123456789}],
})
assert release["version"]==future_version and release["digest"]=="sha256:"+"a"*64
assert hud.version_tuple(release["version"])>hud.version_tuple(hud.APP_VERSION)
try:
    hud.update_from_release_payload({"name":"Mongrel HUD Windows v0.16.1","assets":[{"name":"MongrelHUD-Windows.zip","browser_download_url":"https://evil.invalid/MongrelHUD-Windows.zip","digest":"sha256:"+"a"*64}]})
    raise AssertionError("Untrusted update download URL was accepted")
except ValueError as exc:
    assert str(exc)=="release_download_url_rejected"
try:
    hud.update_from_release_payload({"name":"Mongrel HUD Windows v0.16.1","assets":[{"name":"MongrelHUD-Windows.zip","browser_download_url":"https://github.com/CMDRWolf258/mongrels-squadron/releases/download/mongrel-hud-latest/MongrelHUD-Windows.zip","digest":""}]})
    raise AssertionError("Release without SHA-256 digest was accepted")
except ValueError as exc:
    assert str(exc)=="release_digest_missing"


# Minute-aligned carrier cooldown: 10:34:15 completes at exactly 10:38:00.
from datetime import datetime, timezone
import threading
cooldown=hud._carrier_cooldown("2026-10-27T10:34:15Z",
    now=datetime(2026,10,27,10,34,15,tzinfo=timezone.utc))
assert cooldown["readyAt"]=="2026-10-27T10:38:00Z"
assert cooldown["remainingSeconds"]==225
assert cooldown["status"]=="cooldown"
assert hud._carrier_cooldown("2026-10-27T10:34:15Z",
    now=datetime(2026,10,27,10,38,4,tzinfo=timezone.utc))["flashReady"] is True
assert hud._carrier_cooldown("2026-10-27T10:34:15Z",
    now=datetime(2026,10,27,10,38,15,tzinfo=timezone.utc))["flashReady"] is False
assert hud._carrier_cooldown("")["status"]=="unknown"

# Scheduled departure already incorporates server queue time, e.g. 90 minutes.
from datetime import timedelta
at=lambda h,m,s:datetime(2026,10,27,h,m,s,tzinfo=timezone.utc)
schedule=hud._carrier_scheduled_timing("2026-10-27T10:34:00Z",now=at(9,4,0))
assert schedule["status"]=="scheduled" and schedule["remainingSeconds"]==5400
assert schedule["readyAt"]=="2026-10-27T10:39:00Z"
assert schedule["estimatedArrivalAt"]=="2026-10-27T10:35:15Z"
# Seconds in a revised departure timestamp still align readiness to :00.
assert hud._carrier_scheduled_timing("2026-10-27T10:34:50Z",now=at(9,4,0))["readyAt"]=="2026-10-27T10:40:00Z"
assert hud._carrier_scheduled_timing("2026-10-27T10:34:00Z",now=at(10,34,30))["status"]=="jump_expected"
assert hud._carrier_scheduled_timing("2026-10-27T10:34:00Z",now=at(10,36,0))["status"]=="estimated_cooldown"
assert hud._carrier_scheduled_timing("2026-10-27T10:34:00Z",now=at(10,39,1))["status"]=="estimated_ready"
assert hud._carrier_scheduled_timing("2026-10-27T10:34:00Z",now=at(10,39,1))["estimated"] is True

route={
    "id":"12345678-1234-1234-1234-123456789012","routeType":"fleet_carrier",
    "status":"ready","source":"Diaba","destination":"Colonia",
    "waypoints":[
        {"system":"Diaba","distance":0,"fuelUsed":0,"fuelInTank":1000},
        {"system":"Test Carrier Stop","distance":400,"fuelUsed":94,"fuelInTank":906},
        {"system":"Colonia","distance":400,"fuelUsed":90,"fuelInTank":816},
    ],
}

# Downloaded Spansh job IDs expire after 24h, so a ready carrier plan must be
# stored as full local waypoint data and survive even an executable replacement.
with tempfile.TemporaryDirectory() as carrier_td:
    persisted=hud.LocalStore(Path(carrier_td)/"state.json")
    archive_app=object.__new__(hud.MongrelHudApp)
    archive_app.store=persisted
    job_id=route["id"]
    pending={"ok":True,"id":job_id,"status":"pending","source":"Diaba","destination":"Colonia"}
    archive_app._remember_carrier_route("plot","carrier",pending)
    assert archive_app.saved_carrier_plan()["pending"]["id"]==job_id
    assert archive_app.saved_carrier_plan()["route"] is None
    archive_app._remember_carrier_route("check","neutron",{**route,"ok":True,"tankFuel":1000,
        "storedTritium":350,"usedCapacity":13000,"determineTritium":True})
    saved_snapshot=archive_app.saved_carrier_plan()
    assert saved_snapshot["pending"] is None
    assert saved_snapshot["route"]["waypoints"][1]["system"]=="Test Carrier Stop"
    assert saved_snapshot["route"]["totalTritiumUsed"]==184
    assert saved_snapshot["route"]["tankFuel"]==1000
    assert saved_snapshot["route"]["storedTritium"]==350
    assert saved_snapshot["route"]["usedCapacity"]==13000
    assert saved_snapshot["route"]["status"]=="ready"

    # A stale carrier route ID must NOT overwrite the locally archived plan
    # when the iPad now shows 10-16 → Sol.
    wrong_request_source="NGC 2546 Sector UZ-G d10-16"
    with mock.patch.object(hud,"request_scout_json",return_value={**route,"ok":True}):
        old_result=archive_app.route_control("check",job_id,
            source=wrong_request_source,destination="Sol")
    assert old_result["ok"] is False
    assert old_result["error"]=="carrier_route_system_mismatch"
    assert old_result["routeSource"]=="Diaba"
    assert old_result["routeDestination"]=="Colonia"
    assert archive_app.saved_carrier_plan()["route"]["id"]==job_id
    with mock.patch.object(hud,"request_scout_json",return_value={**route,"ok":True}):
        legitimate=archive_app.route_control("check",job_id,
            source="Diaba",destination="Colonia")
    assert legitimate["ok"] is True
    assert archive_app.saved_carrier_plan()["route"]["waypoints"][1]["system"]=="Test Carrier Stop"

    # A second pending route NEVER discards the last successfully loaded plan.
    archive_app._remember_carrier_route("plot","carrier",{"ok":True,"status":"pending",
        "id":"abcdef01-1234-1234-1234-123456789012","source":"Sol","destination":"Beagle Point"})
    assert archive_app.saved_carrier_plan()["route"]["id"]==job_id
    # Simulate the same %LOCALAPPDATA%/MongrelHUD/state.json file after the HUD
    # executable is updated, not just an in-memory app restart.
    restored=hud.LocalStore(Path(carrier_td)/"state.json")
    restored_app=object.__new__(hud.MongrelHudApp)
    restored_app.store=restored
    assert restored_app.saved_carrier_plan()["route"]["id"]==job_id
    assert len(restored_app.saved_carrier_plan()["route"]["waypoints"])==3
    assert restored_app.saved_carrier_plan()["pending"]["source"]=="Sol"
    for invalid in ({**route,"status":"pending"}, {**route,"waypoints":[]},
                    {**route,"waypoints":[{**route["waypoints"][0],"system":"wrong"}]+route["waypoints"][1:]}):
        try:
            hud._normalize_saved_carrier_plan(invalid)
            raise AssertionError("An invalid carrier plan was saved")
        except ValueError:
            pass

# Required leg evidence must never turn into invented zero fuel/distance.
for key,value in (("distance",None),("distance",501),("fuelUsed",None),
                  ("fuelUsed",True),("fuelUsed",-1),("fuelInTank",None),
                  ("fuelInTank",1001),("fuelInTank",float("nan"))):
    invalid={**route,"waypoints":[route["waypoints"][0],{**route["waypoints"][1],key:value},route["waypoints"][2]]}
    for validate in (hud._normalize_saved_carrier_plan,lambda r:hud._carrier_journey_create(r,"",datetime.now(timezone.utc))):
        try:
            validate(invalid)
            raise AssertionError("Invalid carrier leg accepted")
        except ValueError:
            pass
for key in ("distance","fuelUsed"):
    invalid={**route,"waypoints":[{**route["waypoints"][0],key:1},*route["waypoints"][1:]]}
    try:
        hud._normalize_saved_carrier_plan(invalid)
        raise AssertionError("Nonzero departure leg accepted")
    except ValueError:
        pass
assert hud._normalize_saved_carrier_plan(route)["totalTritiumUsed"]==184

saved=types.SimpleNamespace(lock=threading.RLock(),data={},save=lambda:None)
tracker=object.__new__(hud.MongrelHudApp)
tracker.store=saved
tracker.lock=threading.RLock()
tracker.snapshot=hud.ScoutSnapshot({"ownerCarrier":{"carrierId":"3700005632"}},True,"")
started=tracker.carrier_journey_control("start",route=route)["carrierJourney"]
assert started["completedIndex"]==0 and started["completedJumps"]==0
assert started["waypoints"][0]["system"]=="Diaba"
assert started["remainingJumps"]==2 and started["nextSystem"]=="Test Carrier Stop"
assert saved.data["carrierJourney"]["completedIndex"]==0
assert hud.default_layout()["panels"]["navcarrier"]["profiles"]==["navigation"]
assert "navcarrier" in hud.PANEL_IDS

# Ordinary Caspian travel, wrong carriers, requests/cancellations and out-of-order
# hops must not manufacture carrier arrivals.
for sample in [
    {"type":"travel.fsd_jump","system":"Test Carrier Stop"},
    {"type":"carrier.jump_request","system":"Test Carrier Stop","marketId":"3700005632"},
    {"type":"carrier.jump","system":"Test Carrier Stop","marketId":"3700001111"},
    {"type":"carrier.jump","system":"Colonia","marketId":"3700005632"},
]:
    sample["timestamp"]=datetime.now(timezone.utc).isoformat()
    tracker._observe_carrier_journey_event(sample)
    assert tracker.carrier_journey_snapshot()["completedIndex"]==0


# Journal schedule never counts as arrival. Wrong carrier/system ignored;
# cancel clears estimate, actual matching CarrierJump supersedes estimate.
clock=datetime.now(timezone.utc)
future=clock+timedelta(minutes=90)
iso=lambda x:x.isoformat().replace("+00:00","Z")
request={
    "type":"carrier.jump_request","carrierId":"3700005632","relationship":"owner",
    "destinationSystem":"Test Carrier Stop","departureTime":iso(future),
    "timestamp":iso(clock),
}

# First request can establish owner-carrier identity when CarrierStats was not
# seen before START ROUTE (common when already exploring in the Caspian).
new_store=types.SimpleNamespace(lock=threading.RLock(),data={
    "carrierJourney":hud._carrier_journey_create(route,"",clock-timedelta(seconds=3)),
},save=lambda:None)
new_tracker=object.__new__(hud.MongrelHudApp)
new_tracker.store=new_store
for invalid in ({**request,"relationship":"visitor"},
                {**request,"departureTime":"invalid"},
                {**request,"timestamp":iso(clock-timedelta(minutes=5))}):
    new_tracker._observe_carrier_journey_event(invalid)
    assert new_store.data["carrierJourney"]["carrierId"]==""
new_tracker._observe_carrier_journey_event(request)
assert new_store.data["carrierJourney"]["carrierId"]=="3700005632"
assert new_tracker.carrier_journey_snapshot()["cooldown"]["status"]=="scheduled"
assert new_tracker.carrier_journey_snapshot()["completedIndex"]==0

tracker._observe_carrier_journey_event({**request,"carrierId":"3700001111"})
assert not tracker.carrier_journey_snapshot().get("scheduledDepartureAt")
tracker._observe_carrier_journey_event({**request,"destinationSystem":"Wrong Stop"})
assert not tracker.carrier_journey_snapshot().get("scheduledDepartureAt")
tracker._observe_carrier_journey_event(request)
pending=tracker.carrier_journey_snapshot()
assert pending["cooldown"]["status"]=="scheduled"
assert 5395<=pending["cooldown"]["remainingSeconds"]<=5401
assert pending["completedIndex"]==0
tracker._observe_carrier_journey_event({
    "type":"travel.fsd_jump","system":"Test Carrier Stop","timestamp":iso(clock),
})
assert tracker.carrier_journey_snapshot()["completedIndex"]==0
tracker._observe_carrier_journey_event({
    "type":"carrier.jump_cancelled","carrierId":"3700001111","timestamp":iso(clock),
})
assert tracker.carrier_journey_snapshot()["cooldown"]["status"]=="scheduled"
tracker._observe_carrier_journey_event({
    "type":"carrier.jump_cancelled","carrierId":"3700005632","timestamp":iso(clock),
})
assert tracker.carrier_journey_snapshot()["cooldown"]["status"]=="unknown"
tracker._observe_carrier_journey_event(request)
assert tracker.carrier_journey_snapshot()["cooldown"]["status"]=="scheduled"

verified={"type":"carrier.jump","system":"Test Carrier Stop","marketId":"3700005632",
          "timestamp":datetime.now(timezone.utc).isoformat()}
tracker._observe_carrier_journey_event(verified)
observed=tracker.carrier_journey_snapshot()
assert observed["completedIndex"]==1 and observed["completedVia"]=="journal"
assert not observed["scheduledDepartureAt"]
assert observed["cooldown"]["status"]=="cooldown"
assert observed["cooldown"]["estimated"] is False
assert observed["estimatedTritiumRemaining"]==90
tracker._observe_carrier_journey_event(verified)
assert tracker.carrier_journey_snapshot()["completedIndex"]==1
try:
    tracker.carrier_journey_control("start",route=route)
    raise AssertionError("Starting same route must not erase progress")
except ValueError as exc:
    assert str(exc)=="carrier_journey_already_active"
tracker.carrier_journey_control("pause")
tracker._observe_carrier_journey_event({"type":"carrier.jump","system":"Colonia",
    "marketId":"3700005632","timestamp":datetime.now(timezone.utc).isoformat()})
assert tracker.carrier_journey_snapshot()["completedIndex"]==1
tracker.carrier_journey_control("resume")
# Reopen HUD and finish manually while flying elsewhere/offline:
reopened=object.__new__(hud.MongrelHudApp)
reopened.store=saved
reopened.lock=threading.RLock()
reopened.snapshot=tracker.snapshot
assert reopened.carrier_journey_snapshot()["completedIndex"]==1
try:
    reopened.carrier_journey_control("confirm",index=1)
    raise AssertionError("A completed arrival was confirmed twice")
except ValueError as exc:
    assert str(exc)=="carrier_journey_confirm_next_only"
arrived=reopened.carrier_journey_control("confirm",index=2)["carrierJourney"]
assert arrived["status"]=="completed" and arrived["completedIndex"]==2
assert arrived["completedVia"]=="manual" and arrived["remainingJumps"]==0



# Planned / confirmed voice uses exactly the same computed ready timestamp.
from unittest import mock
captured=[]
with mock.patch.object(hud.MongrelHudApp,"_carrier_profile_for_event",
        return_value={"marketId":"3700005632"}),mock.patch.object(
        hud.MongrelHudApp,"voice_settings_snapshot",
        return_value={"enabled":True,"carrierPa":True,
                      "cues":{"carrier.cooldown_ready":{"enabled":True}}}),mock.patch.object(
        hud.MongrelHudApp,"_carrier_voice_name",return_value="Pneuma"),mock.patch.object(
        hud.MongrelHudApp,"_queue_scheduled_voice",
        side_effect=lambda cue,event,fire_at:captured.append((cue,event,fire_at))):
    tracker._schedule_cooldown_ready(request,predicted=True)
assert len(captured)==1 and captured[0][0]=="carrier.cooldown_ready"
assert captured[0][1]["predicted"] is True
assert captured[0][2]==tracker._parse_voice_time(hud._carrier_scheduled_timing(iso(future))["readyAt"])
assert hud.MongrelHudApp._voice_text_for_event(
    tracker,"carrier.cooldown_ready",{"predicted":True}).startswith("Estimated")


# Live carrier status is independent of route progress. An already-completed
# 2/2 journey must not leave the overlay on "COOLDOWN COMPLETE" if a new jump
# was just plotted. Journal time, not the ship's position, drives status.
at=lambda h,m,s:datetime(2026,10,27,h,m,s,tzinfo=timezone.utc)
live={"carrierId":"3700005632","destinationSystem":"Next Carrier System",
      "departureAt":"2026-10-27T10:34:00Z","requestedAt":"2026-10-27T10:18:00Z",
      "eventAt":"2026-10-27T10:18:00Z","arrivedAt":None,"cancelledAt":None}
before_lock=hud._carrier_live_status(live,now=at(10,30,39))
assert before_lock["status"]=="plotted" and before_lock["padStatus"]=="upcoming"
assert before_lock["padRemainingSeconds"]==1 and before_lock["label"]=="JUMP PLOTTED"
at_lock=hud._carrier_live_status(live,now=at(10,30,40))
assert at_lock["status"]=="lockdown" and at_lock["padStatus"]=="locked"
assert at_lock["remainingSeconds"]==200
assert hud._carrier_live_status(live,now=at(10,34,10))["status"]=="transit"
assert hud._carrier_live_status(live,now=at(10,35,40))["status"]=="estimated_cooldown"
assert hud._carrier_live_status(live,now=at(10,39,1))["status"]=="estimated_ready"
assert hud._carrier_live_status(live,now=at(10,39,1))["estimated"] is True
assert hud._carrier_live_status(live,now=at(12,39,1))["status"]=="unverified"
assert hud.CARRIER_PAD_LOCKDOWN_LEAD_SECONDS==200
cancelled={**live,"departureAt":None,"cancelledAt":"2026-10-27T10:21:00Z"}
assert hud._carrier_live_status(cancelled,now=at(10,21,1))["status"]=="cancelled"
assert hud._carrier_live_status(cancelled,now=at(10,40,1))["status"]=="unknown"
arrived={**live,"departureAt":None,"arrivedAt":"2026-10-27T10:35:15Z"}
assert hud._carrier_live_status(arrived,now=at(10,36,0))["status"]=="cooldown"
assert hud._carrier_live_status(arrived,now=at(10,39,0))["status"]=="ready"
assert hud._carrier_live_status(arrived,now=at(10,39,0))["estimated"] is False
assert hud._carrier_live_status(None,now=at(10,40,0))["status"]=="unknown"

live_storage=types.SimpleNamespace(lock=threading.RLock(),data={
    "carrierJourney":{**saved.data["carrierJourney"],"status":"completed"}
},save=lambda:None)
live_app=object.__new__(hud.MongrelHudApp)
live_app.store=live_storage
live_app.lock=threading.RLock()
live_app.snapshot=hud.ScoutSnapshot({"ownerCarrier":{"carrierId":"3700005632"}},True,"")
now_for_live=datetime.now(timezone.utc)
live_iso=lambda v:v.isoformat().replace("+00:00","Z")
future=now_for_live+timedelta(minutes=18)
new_request={"type":"carrier.jump_request","relationship":"owner",
  "carrierId":"3700005632","destinationSystem":"Next Carrier System",
  "departureTime":live_iso(future),"timestamp":live_iso(now_for_live)}
live_app._observe_carrier_live_event({"type":"travel.fsd_jump","timestamp":live_iso(now_for_live)})
assert live_app.carrier_live_snapshot()["status"]=="unknown"
live_app._observe_carrier_live_event({**new_request,"carrierId":"3700001111"})
assert live_app.carrier_live_snapshot()["status"]=="unknown"
live_app._observe_carrier_live_event(new_request)
assert live_app.carrier_live_snapshot()["status"]=="plotted"
assert live_app.carrier_journey_snapshot()["status"]=="completed"
assert live_app.carrier_journey_snapshot()["completedIndex"]==2
live_app._observe_carrier_live_event({
    "type":"carrier.jump_cancelled","carrierId":"3700001111","timestamp":live_iso(now_for_live),
})
assert live_app.carrier_live_snapshot()["status"]=="plotted"
live_app._observe_carrier_live_event({
    "type":"carrier.jump_cancelled","carrierId":"3700005632","timestamp":live_iso(now_for_live),
})
assert live_app.carrier_live_snapshot()["status"]=="cancelled"
live_app._observe_carrier_live_event({**new_request,"timestamp":live_iso(now_for_live+timedelta(seconds=1))})
assert live_app.carrier_live_snapshot()["status"]=="plotted"
live_app._observe_carrier_live_event({
    "type":"carrier.jump","marketId":"3700005632","system":"Next Carrier System",
    "timestamp":live_iso(now_for_live+timedelta(seconds=2)),
})
assert live_app.carrier_live_snapshot()["status"]=="cooldown"
assert live_app.carrier_live_snapshot()["estimated"] is False
assert live_app.carrier_journey_snapshot()["completedIndex"]==2

# Changing owner carrier hides the old countdown and never transfers its
# departure or cancellation to the newly identified carrier.
live_app._observe_carrier_live_event({**new_request,"timestamp":live_iso(now_for_live+timedelta(seconds=3))})
assert live_app.carrier_live_snapshot()["status"]=="plotted"
previous=dict(live_storage.data["carrierLive"])
live_app.snapshot=hud.ScoutSnapshot({"ownerCarrier":{"carrierId":"3700001111"}},True,"")
assert live_app.carrier_live_snapshot()["status"]=="unknown"
live_app._observe_carrier_live_event({"type":"carrier.jump_cancelled","carrierId":"3700001111","timestamp":live_iso(now_for_live+timedelta(seconds=4))})
assert live_storage.data["carrierLive"]==previous
live_app._observe_carrier_live_event({"type":"carrier.jump","marketId":"3700001111","system":"Diaba","timestamp":live_iso(now_for_live+timedelta(seconds=4))})
assert live_storage.data["carrierLive"]["carrierId"]=="3700001111"
assert not live_storage.data["carrierLive"].get("requestedAt")
assert live_app.carrier_live_snapshot()["status"]=="cooldown"


# Overlay typography: STATUS is its own muted heading, followed by the
# actual dynamic carrier state on a separate line, even on completed routes.
def captured_carrier_overlay(journey, live):
    calls=[]
    renderer=types.SimpleNamespace(
        carrier_journey_snapshot=lambda:journey,
        carrier_live_snapshot=lambda:live,
        _draw_title=lambda *args: 24.0,
        _draw_text=lambda canvas,x,y,value,scale,size,color,bold=False:
            calls.append((str(value),float(y),int(size),color)),
        clip_line=lambda value,max_chars:str(value)[:max_chars],
    )
    hud.MongrelHudApp._render_carrier_journey_canvas(renderer,None,1.0,False)
    return calls

finished={
    "completedJumps":2,"totalJumps":2,"paused":False,"status":"completed",
    "remainingJumps":0,"remainingDistance":0,"estimatedTritiumRemaining":0,
    "nextSystem":"","completedVia":"journal","cooldown":{"status":"ready"},
}
ready_status={
    "status":"estimated_ready","label":"ESTIMATED READY · VERIFY CARRIER",
    "remainingSeconds":0,"estimated":True,"padStatus":"open",
}
seen=captured_carrier_overlay(finished,ready_status)
heading=next(i for i,row in enumerate(seen) if row[0]=="STATUS")
assert seen[heading][2]==9 and seen[heading][3]==hud.HUD_MUTED
assert seen[heading+1][0]=="ESTIMATED READY · VERIFY CARRIER"
assert seen[heading+1][1]>seen[heading][1]
assert not any(row[0].startswith("STATUS  ") for row in seen)
# Standalone carrier status, when no route is started, gets the same spacing.
without_route=captured_carrier_overlay(None,{"status":"cancelled","label":"JUMP CANCELLED"})
heading=next(i for i,row in enumerate(without_route) if row[0]=="STATUS")
assert without_route[heading+1][0]=="JUMP CANCELLED"
assert without_route[heading+1][1]>without_route[heading][1]

assert hud.HUD_RENDER_SCALE>=1.15
assert hud.HUD_MUTED=="#a9c8d3"
nav=hud.great_circle_nav(0,0,0,1,6371000,0)
assert 111000<nav["distance"]<111400
assert 89<nav["bearing"]<91
assert hud.format_distance(5910)=="5.91 km"
assert "RIGHT" in hud.relative_text(20)

assert hud.match_module_name("FR4ME SHIFT DRlVE")=="Frame Shift Drive"
assert hud.match_module_name("HEATSINK LAUNCHER")=="Heatsink Launcher"
stitched=hud.stitch_module_frames([
    ["Cargo Hatch","Drive","Mine Launcher","Mine Launcher","Mine Launcher","Heatsink Launcher","Chaff Launcher"],
    ["Mine Launcher","Heatsink Launcher","Chaff Launcher","Power Plant","Frame Shift Drive","Shield Cell Bank"],
])
assert stitched.count("Mine Launcher")==3
upward=hud.stitch_module_frames([
    ["Power Plant","Frame Shift Drive","Shield Cell Bank"],
    ["Drive","Mine Launcher","Power Plant","Frame Shift Drive"],
    ["Cargo Hatch","Drive","Mine Launcher"],
])
assert upward==["Cargo Hatch","Drive","Mine Launcher","Power Plant","Frame Shift Drive","Shield Cell Bank"]
groups=hud.tactical_module_groups(stitched)
assert groups["offense"][0]=={"name":"Mine Launcher","count":3}
assert groups["defense"][-1]=={"name":"Shield Cell Bank","count":1}

# Non-overlapping pauses and repeated passes must not discard tactical modules
# or inflate counts when the same section is shown again.
evidence_frames=[
    ["Cargo Hatch","Beam Laser","Beam Laser","Chaff Launcher"],
    ["Power Plant","Frame Shift Drive","Shield Cell Bank","FSD Interdictor"],
    ["Cargo Hatch","Beam Laser","Beam Laser","Chaff Launcher"],
]
evidence_stitched=hud.stitch_module_frames(evidence_frames)
assert "Shield Cell Bank" not in evidence_stitched
evidence_groups=hud.tactical_module_groups(evidence_stitched,evidence_frames)
assert {"name":"Beam Laser","count":2} in evidence_groups["offense"]
assert {"name":"Chaff Launcher","count":1} in evidence_groups["defense"]
assert {"name":"Shield Cell Bank","count":1} in evidence_groups["defense"]
assert {"name":"FSD Interdictor","count":1} in evidence_groups["special"]

with tempfile.TemporaryDirectory() as td:
    # Keep the smoke deterministic/offline; production starts the 60-second mining sync thread.
    hud.MongrelHudApp._mining_sync_loop=lambda self: None
    hud.MongrelHudApp._voice_loop=lambda self: None
    hud.MongrelHudApp._ambient_voice_loop=lambda self: None
    hud.MongrelHudApp._voice_catalog_worker=lambda self: None
    store=hud.LocalStore(Path(td)/"state.json")
    app=hud.MongrelHudApp(store,"<html></html>")
    # Pairing tokens are high-entropy client secrets; only their hashes persist.
    from unittest.mock import patch
    with patch.object(app, '_refresh_pairing_label', side_effect=AssertionError('HTTP worker touched Tk')):
        trusted=app.register_controller_device()
    with patch.object(store, 'save', side_effect=OSError('fixture disk failure')):
        before=list(store.data['controllerAuth']['tokenHashes'])
        try:
            app.register_controller_device()
            raise AssertionError('Failed persistence was accepted')
        except OSError:
            pass
        assert store.data['controllerAuth']['tokenHashes']==before
    assert app.authorized_controller_token(trusted) is True
    with store.lock:
        saved_hashes=list(store.data["controllerAuth"]["tokenHashes"])
    assert trusted not in str(saved_hashes)
    old_pin=app.pin
    app.regenerate_pin()
    assert app.pin!=old_pin and app.authorized_controller_token(trusted) is True
    restarted_auth_store=hud.LocalStore(Path(td)/"state.json")
    restarted_auth_app=hud.MongrelHudApp(restarted_auth_store,"<html></html>")
    assert restarted_auth_app.authorized_controller_token(trusted) is True
    app.forget_paired_devices()
    assert app.authorized_controller_token(trusted) is False
    reloaded_after_revoke=hud.LocalStore(Path(td)/"state.json")
    revoked_app=hud.MongrelHudApp(reloaded_after_revoke,"<html></html>")
    assert revoked_app.authorized_controller_token(trusted) is False

    # Carrier PA settings are local, persistent and owner-carrier scoped.
    voice=app.voice_settings_snapshot()
    assert voice["enabled"] is True and voice["carrierPa"] is True and voice["volume"]==75
    assert hud.VOICE_PROVIDER_KOKORO=="kokoro"
    assert hud.VOICE_PROVIDER_KOKORO in hud.VOICE_PROVIDER_IDS
    assert len(hud.KOKORO_ENGLISH_VOICES)==28 and hud.KOKORO_VOICE_SIDS["af_heart"]==3
    assert voice["voiceProvider"]=="system" and voice["voiceId"]=="" and voice["voiceName"]==""
    assert len(voice["concourseVoices"])==4 and voice["concourseVoices"][0]["enabled"] is True
    assert all(slot["enabled"] is False for slot in voice["concourseVoices"][1:])
    migrated=hud.normalized_voice_settings({"voiceName":"Microsoft David Desktop"})
    assert migrated["voiceProvider"]=="system" and migrated["voiceId"]=="Microsoft David Desktop"
    assert voice["cues"]["docking.requested"]["enabled"] is False
    assert voice["cues"]["docking.granted"]["enabled"] is True
    assert voice["cues"]["carrier.countdown_10"]["leadSeconds"]==600.0
    assert voice["cues"]["carrier.countdown_5"]["leadSeconds"]==300.0
    assert voice["cues"]["carrier.cooldown_ready"]["offsetSeconds"]==180.0
    # Carrier dialogue uses a member-selected spoken name while preserving the
    # actual Elite CMDR identity, and Canine Catalyst can match its squad-only ID/name.
    app.snapshot=hud.ScoutSnapshot({
        "commander":"Wolf258",
        "siteFeed":{
            "viewer":{"commander":"Wolf258","spokenName":"Wolf"},
            "carriers":[{
                "id":"squad-carrier-r1mm","marketId":"","callsign":"R1MM","name":"Canine Catalyst",
                "ownershipType":"squad","official":True,"relationship":"owner","personality":"mongrels",
            }],
        },
    },True,"")
    canine=app._carrier_profile_for_ref({"stationName":"Canine Catalyst","stationType":"SquadronCarrier"})
    assert canine is not None and canine["id"]=="squad-carrier-r1mm" and canine["registered"] is True
    canine_by_tag=app._carrier_profile_for_ref({"stationName":"Canine Catalyst R1MM","stationType":"SquadronCarrier"})
    assert canine_by_tag is not None and canine_by_tag["id"]=="squad-carrier-r1mm"
    spoken=app._render_voice_tokens("Welcome back, Commander {commander}.",{"relationship":"owner"},canine)
    assert "Commander Wolf" in spoken and "Wolf258" not in spoken
    app.snapshot=hud.ScoutSnapshot({"commander":"Wolf258"},True,"")
    fallback=app._render_voice_tokens("Welcome back, Commander {commander}.",{"relationship":"owner"})
    assert "Wolf258" in fallback
    voice=app.set_voice_settings({"volume":65,"voiceProvider":"winrt","voiceId":"HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Speech_OneCore\\Voices\\Tokens\\MSTTS_V110_enUS_AvaM","voiceName":"Microsoft Ava","cues":{
        "docking.granted":{"minDelay":5,"maxDelay":5,"cooldown":20,"phrase":"Clearance confirmed for {carrier}. Proceed to {pad}."},
        "docking.docked":{"minDelay":3,"maxDelay":3,"cooldown":20},
        "carrier.cooldown_ready":{"offsetSeconds":165,"phrase":"{carrier} is ready for the next jump."},
    }})
    assert voice["volume"]==65 and voice["voiceProvider"]=="winrt" and voice["voiceName"]=="Microsoft Ava"
    assert voice["voiceId"].endswith("MSTTS_V110_enUS_AvaM")
    assert voice["cues"]["docking.granted"]["minDelay"]==5.0
    assert voice["cues"]["carrier.cooldown_ready"]["offsetSeconds"]==165.0
    assert "pad 12" in app._voice_text_for_event("docking.granted",{"relationship":"owner","carrierName":"Pneuma","landingPad":12})
    app.handle_voice_event({"type":"docking.granted","relationship":"unknown","marketId":"999","landingPad":12})
    assert app.voice_status_snapshot()["queued"]==0
    app.handle_voice_event({"type":"docking.granted","relationship":"owner","marketId":"123","stationName":"Pneuma","landingPad":12})
    with app.voice_condition:
        assert len(app.voice_pending)==1
        assert app.voice_pending[0]["cue"]=="docking.granted"
        assert "pad 12" in app._voice_text_for_event("docking.granted",app.voice_pending[0]["event"])
    # Docked supersedes a still-delayed clearance line so stale PA never plays.
    app.handle_voice_event({"type":"docking.docked","relationship":"owner","marketId":"123","stationName":"Pneuma"})
    with app.voice_condition:
        assert len(app.voice_pending)==1 and app.voice_pending[0]["cue"]=="docking.docked"
        docked_text=app._voice_text_for_event("docking.docked",app.voice_pending[0]["event"])
        assert docked_text and ("Welcome" in docked_text or "home" in docked_text.lower())

    departure=hud.datetime.fromtimestamp(hud.datetime.now(hud.timezone.utc).timestamp()+700,tz=hud.timezone.utc).isoformat().replace("+00:00","Z")
    app.handle_voice_event({"type":"carrier.jump_request","relationship":"owner","carrierId":"123","carrierName":"Pneuma","destinationSystem":"Sol","departureTime":departure})
    with app.voice_condition:
        pending={row["cue"] for row in app.voice_pending}
        assert {"carrier.jump_request","carrier.countdown_10","carrier.countdown_5"}.issubset(pending)
    with store.lock:
        scheduled={row["cue"] for row in store.data.get("voiceSchedule",[])}
    assert scheduled=={"carrier.countdown_10","carrier.countdown_5"}
    assert "10 minutes" in app._voice_text_for_event("carrier.countdown_10",{"carrierName":"Pneuma","destinationSystem":"Sol","minutes":10})
    app.handle_voice_event({"type":"carrier.jump_cancelled","relationship":"owner","carrierId":"123","carrierName":"Pneuma"})
    with app.voice_condition:
        assert not any(row["cue"] in {"carrier.jump_request","carrier.countdown_10","carrier.countdown_5"} for row in app.voice_pending)
        assert any(row["cue"]=="carrier.jump_cancelled" for row in app.voice_pending)
    with store.lock:
        assert not store.data.get("voiceSchedule")

    actual_voice_arrival=hud.datetime.now(hud.timezone.utc).isoformat().replace("+00:00","Z")
    app.handle_voice_event({"type":"carrier.jump","relationship":"owner","carrierId":"123","carrierName":"Pneuma","system":"Sol","timestamp":actual_voice_arrival})
    with app.voice_condition:
        assert any(row["cue"]=="carrier.jump" for row in app.voice_pending)
        assert any(row["cue"]=="carrier.cooldown_ready" for row in app.voice_pending)
    with store.lock:
        cooldown_rows=[row for row in store.data.get("voiceSchedule",[]) if row.get("cue")=="carrier.cooldown_ready"]
    assert len(cooldown_rows)==1
    cooldown_at=app._parse_voice_time(cooldown_rows[0]["fireAt"])
    remaining=(cooldown_at-hud.datetime.now(hud.timezone.utc)).total_seconds()
    assert 0 < remaining <= 240
    assert cooldown_at==app._parse_voice_time(hud._carrier_cooldown(actual_voice_arrival)["readyAt"])
    assert app._voice_text_for_event("carrier.cooldown_ready",{"relationship":"owner","marketId":"123","stationName":"Pneuma","stationType":"Fleet Carrier","carrierName":"Pneuma"})=="Pneuma is ready for the next jump."
    # Optional Kokoro pack is discovered from the local MongrelHUD voices folder.
    pack_root=app._kokoro_install_root()
    (pack_root/"runtime"/"bundle"/"bin").mkdir(parents=True)
    (pack_root/"runtime"/"bundle"/"bin"/"sherpa-onnx-offline-tts.exe").write_bytes(b"MZ")
    model_root=pack_root/"model"/"kokoro-multi-lang-v1_0"
    (model_root/"espeak-ng-data").mkdir(parents=True)
    for filename in ("model.onnx","voices.bin","tokens.txt","lexicon-us-en.txt"):
        (model_root/filename).write_bytes(b"x")
    assert app._kokoro_paths() is not None
    app._refresh_voice_pack_status()
    assert app.voice_pack_status_snapshot()["installed"] is True
    neural=app._kokoro_voice_catalog()
    assert len(neural)==28
    assert any(row["id"]=="af_heart" and row["provider"]=="kokoro" for row in neural)
    app.set_voice_settings({"voiceProvider":"kokoro","voiceId":"af_heart","voiceName":"Heart"})
    removed=app.remove_voice_pack()
    assert removed["installed"] is False
    reset_voice=app.voice_settings_snapshot()
    assert reset_voice["voiceProvider"]=="system" and reset_voice["voiceId"]==""
    persisted_voice_store=hud.LocalStore(Path(td)/"state.json")
    assert persisted_voice_store.data["voice"]["volume"]==65
    assert persisted_voice_store.data["voice"]["voiceProvider"]=="system"
    assert persisted_voice_store.data["voice"]["voiceName"]==""
    assert any(row.get("cue")=="carrier.cooldown_ready" for row in persisted_voice_store.data["voiceSchedule"])
    app.snapshot=hud.ScoutSnapshot({
        "system":{"name":"NGC 2546 Sector UZ-G d10-16","address":"560820275507"},
        "status":{"bodyName":"NGC 2546 Sector UZ-G d10-16 7 b","latitude":-22.7738,"longitude":-98.8161,"heading":42.0,"planetRadius":1234567.0,"shieldsUp":True,"fuelMain":27.5,"fuelReserve":0.8,"cargo":12,"pips":[2.0,1.0,3.0]},
        "ship":{"name":"Honey Badger","maxJumpRange":31.127644,"currentJumpRange":31.597581,"currentMass":1040.3,"hullHealth":87.3,"shieldsUp":True},
        "siteFeed":{"ok":True,"generatedAt":"2026-10-03T21:00:00Z","mission":{"orderCount":1,"attentionCount":1,"orders":[{"system":"Diaba","priority":"HIGH","task":"Win CZs","progress":{"current":10,"target":20,"percent":50,"unit":"CZ pts","met":False,"coverageState":"complete","observedAt":"2026-10-03T21:00:00Z"}}],"attention":[{"system":"Diaba","influence":51.2,"alerts":["Conflict active"]}]},"trade":{"activeCount":1,"routes":[{"title":"Platinum Loop","loopProfit":16500000,"state":"healthy","originSystem":"Diaba","originStation":"Niijima Station","destinationSystem":"Miwae","destinationStation":"Test Exchange","legs":[{"commodity":"Platinum","sourceSystem":"Diaba","sourceStation":"Niijima Station","destinationSystem":"Miwae","destinationStation":"Test Exchange"}]}]},"scout":{"summary":{"available":1,"claimed":0,"priority":1},"jobs":[{"system":"Miwae","status":"available","rewardMillions":10}]},"alerts":[{"id":"a1","type":"payout","severity":"high","title":"PAYOUT REQUEST · Test","detail":"100,000,000 Cr","acknowledged":False}],"unacknowledgedCount":1},"siteFeedStatus":{"ok":True,"updatedAt":"2026-10-03T21:00:00Z","error":""},
        "target":{"pilotName":"Test Target","ship":"Fer-de-Lance","shieldHealth":73.5,"hullHealth":88.0,"legalStatus":"Wanted","bounty":3842610,"subsystem":{"name":"Power Plant","health":62.0,"observedAt":"2026-10-03T06:00:00Z"},"modules":{"power plant":{"name":"Power Plant","health":62.0,"observedAt":"2026-10-03T06:00:00Z"},"beam laser":{"name":"Beam Laser","health":81.0,"observedAt":"2026-10-03T06:00:01Z"},"cargo hatch":{"name":"Cargo Hatch","health":99.0,"observedAt":"2026-10-03T06:00:02Z"}}},
    },True,"")
    with app.mining_lock:
        app.mining_sites=[
            {"id":42,"systemName":"NGC 2546 Sector UZ-G d10-16","systemAddress":"560820275507","commodity":"Periclase","body":"7b","bodyType":"moon","signal":10,"latitude":-22.7738,"longitude":-98.8161,"rigs":2,"preferred":True,"notes":"Primary test site"},
            {"id":43,"systemName":"NGC 2546 Sector UZ-G d10-16","systemAddress":"560820275507","commodity":"Periclase","body":"7b","bodyType":"moon","signal":8,"latitude":-22.9000,"longitude":-98.9000,"rigs":1,"preferred":False,"notes":""},
        ]
        app.mining_centers=[
            {"id":501,"systemName":"NGC 2546 Sector UZ-G d10-16","systemAddress":"560820275507","body":"7b","bodyType":"moon","signal":10,"latitude":-22.7738,"longitude":-98.8161,"updatedAt":"2026-10-04T05:00:00Z"},
            {"id":502,"systemName":"NGC 2546 Sector UZ-G d10-16","systemAddress":"560820275507","body":"7b","bodyType":"moon","signal":8,"latitude":-22.8800,"longitude":-98.8800,"updatedAt":"2026-10-04T05:00:00Z"},
        ]
        app.mining_status={"ok":True,"updatedAt":"2026-10-04T05:00:00Z","error":""}
    assert hud.short_body_name(app.scout_state())=="7b"
    assert len(app.sites_for_current_body())==2
    site=app.select_site("42")
    assert site["signal"]==10 and site["commodity"]=="Periclase"
    assert app.active_location_signal()==10
    nav_center=app.location_nav()
    nav_deposit=app.deposit_nav()
    assert nav_center and nav_center["targetType"]=="center" and nav_center["distance"]<0.01
    assert nav_deposit and nav_deposit["targetType"]=="deposit" and nav_deposit["distance"]<0.01
    state=app.controller_state()
    assert state["connected"] is True and state["activeSite"]["id"]==42
    assert state["activeCenter"]["signal"]==10 and state["activeLocationSignal"]==10
    assert state["miningStatus"]["ok"] is True
    # Saved centers must survive a HUD restart even if the remote center feed is temporarily unavailable.
    app.set_site_center = app.set_site_center
    assert "Periclase" in state["miningCommodities"]
    assert "Platinum" in state["miningCommodities"]
    assert state["miningCommoditiesCurrentBody"]==["Periclase"]
    app.process_scout_event({"type":"bounty.awarded","totalReward":842615})
    app.process_scout_event({"type":"bounty.awarded","totalReward":100000})
    app.process_scout_event({"type":"bounty.redeemed","amount":2000000})
    assert app.bounty_ledger()["unclaimed"]==0
    app.process_scout_event({"type":"bounty.awarded","totalReward":500000})
    assert app.bounty_ledger()["unclaimed"]==500000
    app.snapshot.data["target"]["legalAmounts"]={"GlobalBounty":10000,"LocalUnconfirmedPowerFine":500}
    combat="\n".join(app.combat_lines())
    assert "GLOBAL BOUNTY  10,000 CR" in combat and "UNCONF. POWER FINE  500 CR" in combat
    assert app.bounty_ledger()["unclaimed"]==500000
    assert "HONEY BADGER" in combat and "CURRENT 31.60 LY" in combat and "UNLADEN 31.13 LY" in combat and "MASS 1,040.3 t" in combat and "SYS 2.0" in combat
    assert "TARGET LOADOUT" in combat
    assert "CRITICAL SYSTEMS" not in combat
    assert hud.MongrelHudApp.module_category("Power Plant")=="core"
    assert hud.MongrelHudApp.module_category("Beam Laser")=="offense"
    assert hud.MongrelHudApp.module_category("Shield Cell Bank")=="defense"
    layout=app.layout_snapshot()
    assert layout["locked"] is True and set(layout["panels"])==set(hud.PANEL_IDS)
    app.set_layout_locked(False)
    assert app.layout_snapshot()["locked"] is False
    app.set_panel_settings("subsystems",visible=False,scale=1.25,profiles=["combat","surface"])
    assert app.layout_snapshot()["panels"]["subsystems"]["visible"] is False
    assert app.layout_snapshot()["panels"]["subsystems"]["scale"]==1.25
    assert app.layout_snapshot()["panels"]["subsystems"]["profiles"]==["combat","surface"]
    assert "scoutnearby" in app.layout_snapshot()["panels"] and "orderalerts" in app.layout_snapshot()["panels"] and "miningintel" in app.layout_snapshot()["panels"] and "cargo" in app.layout_snapshot()["panels"]
    assert app.layout_snapshot()["panels"]["cargo"]["visible"] is False
    assert app.layout_snapshot()["panels"]["cargo"]["profiles"]==["combat","surface"]
    app.set_mission_system_filter("Diaba")
    assert app.mission_system_filter()=="Diaba"
    app.set_notes("Check tick after dinner")
    assert app.notes_text()=="Check tick after dinner"
    # Qualify progress against a fixed, fresh observation, then explicitly test stale data.
    mission_now=hud.datetime.fromisoformat("2026-10-03T21:00:01+00:00")
    site_panels=app.site_panel_texts(now=mission_now)
    assert "MISSION CONTROL" in site_panels["mission"]
    assert "Platinum Loop" in site_panels["trade"]
    assert "16.5M CR/LOOP" in site_panels["trade"]
    assert app.trade_profit_text({"loopProfit":0,"profitPerTon":4000})=="0 CR/LOOP"
    assert app.trade_profit_text({"loopProfit":None,"profitPerTon":-40})=="-40 CR/T"
    assert app.trade_profit_text({"loopProfit":False})==""
    assert app._system_distance_ly([0,0,0],[-3,4,0])==5
    assert app._system_distance_ly([0,0,0],[False,4,0]) is None

    assert "Miwae" in site_panels["scoutboard"]
    assert "PAYOUT REQUEST" in site_panels["alerts"]
    assert "10 / 20 CZ pts" in site_panels["mission"]
    stale_mission=app.site_panel_texts(now=hud.datetime.fromisoformat("2026-10-03T21:06:00+00:00"))["mission"]
    assert "STALE / UNVERIFIED" in stale_mission and "10 / 20 CZ pts" not in stale_mission
    assert "PROGRESS UNVERIFIED" in stale_mission
    app.save_panel_position("target",-120,333)
    assert app.layout_snapshot()["panels"]["target"]["x"]==-120
    app.set_panel_settings("colonization",visible=False,scale=1.25,profiles=["navigation"])
    app.save_panel_position("colonization",4700,300,right_edge=5000)
    before=app.layout_snapshot()
    result=app.recover_overlay_positions("colonization")
    assert result["recovered"]==["colonization"]
    recovered=result["layout"]
    assert recovered["panels"]["colonization"]=={"x":40,"y":80,"visible":False,"scale":1.25,"profiles":["navigation"]}
    assert recovered["locked"]==before["locked"] and recovered["masterVisible"]==before["masterVisible"]
    assert all(recovered["panels"][k]==v for k,v in before["panels"].items() if k!="colonization")
    assert hud.overlay_position_reachable("target",{"x":-120,"y":333},320,[(-1920,0,0,1080),(0,0,1920,1080)])
    assert not hud.overlay_position_reachable("colonization",{"x":4700,"y":300,"rightEdge":5000},300,[(0,0,1920,1080)])
    app.save_panel_position("colonization",4700,300,right_edge=5000)
    app.save_panel_position("target",40,333)
    before=app.layout_snapshot()
    recovered=app.recover_overlay_positions(rects=[(0,0,1920,1080)])
    assert "colonization" in recovered["recovered"] and "target" not in recovered["recovered"]
    assert recovered["layout"]["panels"]["target"]==before["panels"]["target"]
    assert "rightEdge" not in recovered["layout"]["panels"]["colonization"]
    assert recovered["layout"]["panels"]["colonization"]["scale"]==1.25
    try:
        app.recover_overlay_positions("invalid")
        raise AssertionError("invalid overlay accepted")
    except ValueError:
        pass
    try:
        app.recover_overlay_positions(rects=[])
        raise AssertionError("missing display bounds accepted")
    except ValueError:
        pass
    app.reset_layout()
    assert app.layout_snapshot()["panels"]["target"]["x"]==40
    # Existing layouts preserve old Combat/Surface memberships. Navigation
    # instruments appear independently with safe visible defaults.
    navigation_panels=("navcourse","navsteps","navsignal","navfuel","navscout")
    assert set(navigation_panels).issubset(hud.PANEL_IDS)
    assert all(app.layout_snapshot()["panels"][name]["profiles"]==["navigation"] for name in navigation_panels)
    assert app.layout_snapshot()["panels"]["own"]["profiles"]==["combat"]
    assert app.layout_snapshot()["panels"]["cargo"]["profiles"]==["combat","surface"]
    assert "navigation" in hud.VALID_PROFILES
    nav_start={"active":True,"routeId":"test-route","waypointIndex":0}
    plan=[
        {"system":"Starting Point","neutron":False},
        {"system":"Neutron Arrival","neutron":True},
        {"system":"Final Destination","neutron":False},
    ]
    # Merely refreshing or making an intermediate ordinary jump must not
    # create a flashy waypoint arrival.
    app._observe_navigation_arrival(nav_start,{
        "navigation":dict(nav_start),
        "siteFeed":{"navigationRoute":{"waypoints":plan}},
    })
    assert app._arrival_for_controller() is None
    # Only a confirmed one-index advance produces a signal.
    app._observe_navigation_arrival(nav_start,{
        "navigation":{"active":True,"routeId":"test-route","waypointIndex":1},
        "siteFeed":{"navigationRoute":{"waypoints":plan}},
    })
    assert app._arrival_for_controller()["kind"]=="neutron"
    assert app._arrival_for_controller()["system"]=="Neutron Arrival"
    # Defensive compatibility: an absent cue must never crash a state read.
    app.navigation_arrival=None
    assert app._arrival_for_controller() is None
    assert app.controller_state()["navigationArrival"] is None
    app.navigation_arrival={}
    assert app.set_profile("navigation")=="navigation"
    assert app.controller_state()["profile"]=="navigation"
    # Unrelated overlay assignments remain unchanged on profile switches.
    assert app.layout_snapshot()["panels"]["cargo"]["profiles"]==["combat","surface"]
    app.set_profile("combat")
    # Profile switching must never rewrite user panel assignments.
    before_profiles={panel:list(cfg["profiles"]) for panel,cfg in app.layout_snapshot()["panels"].items()}
    app.set_panel_settings("surface",profiles=["combat","surface"])
    app.set_panel_settings("own",profiles=["surface"])
    custom_profiles={panel:list(cfg["profiles"]) for panel,cfg in app.layout_snapshot()["panels"].items()}
    assert custom_profiles!=before_profiles
    assert app.set_profile("surface")=="surface"
    assert store.data["profile"]=="surface"
    assert {panel:list(cfg["profiles"]) for panel,cfg in app.layout_snapshot()["panels"].items()}==custom_profiles
    assert app.set_profile("combat")=="combat"
    assert {panel:list(cfg["profiles"]) for panel,cfg in app.layout_snapshot()["panels"].items()}==custom_profiles

    cached_center={"id":901,"systemName":"NGC 2546 Sector UZ-G d10-16","systemAddress":"560820275507","body":"7b","bodyType":"moon","signal":10,"latitude":-22.77,"longitude":-98.81,"updatedAt":"2026-10-04T08:00:00Z"}
    with app.mining_lock:
        app.mining_centers=[cached_center]
        cached=[dict(row) for row in app.mining_centers]
    with app.store.lock:
        app.store.data["miningCenters"]=cached
        app.store.save()
    restarted_store=hud.LocalStore(Path(td)/"state.json")
    restarted_app=hud.MongrelHudApp(restarted_store,"<html></html>")
    assert restarted_app.mining_centers and restarted_app.mining_centers[0]["signal"]==10

    class FakeRoot:
        def __init__(self): self.after_calls=0
        def after(self,ms,fn): self.after_calls+=1
    class FakeWindow:
        def __init__(self): self.withdrawn=0; self.shown=0; self.geometries=[]
        def withdraw(self): self.withdrawn+=1
        def deiconify(self): self.shown+=1
        def geometry(self,value): self.geometries.append(value)
    fake_root=FakeRoot()
    fake_window=FakeWindow()
    app.root=fake_root
    app.panel_windows={"mission":{"window":fake_window,"body":object(),"appliedLocked":None,"appliedRevision":-1}}
    app._render_panel_canvas=lambda *args,**kwargs: (_ for _ in ()).throw(RuntimeError("synthetic renderer failure"))
    applied=[]
    app._apply_panel_edit_mode=lambda panel_id,locked: applied.append((panel_id,locked))
    app.refresh_ui()
    assert fake_root.after_calls==1
    assert fake_window.shown==1
    assert app.panel_windows["mission"]["renderError"]=="synthetic renderer failure"
    assert applied==[("mission",app.layout_snapshot()["locked"])]
    app.set_master_overlay(False)
    app.refresh_ui()
    assert fake_root.after_calls==2 and fake_window.withdrawn>=1

html=(ROOT/"downloads"/"mongrel-hud"/"controller.html").read_text(encoding="utf-8")
for token in ["COMBAT","SURFACE MINING","FLIGHT DECK","SHIP CONTROLS","DATA DISPLAY","CARRIER COMMS","LOGS &amp; HEALTH","CARRIER PA","FLEET CARRIER · COMMS","TEST ANNOUNCEMENT","voiceSelect","Windows Modern (WinRT)","LOCAL NEURAL · KOKORO","INSTALL VOICE PACK","REPAIR","REMOVE","voicePackProgress","/api/voice-pack-install","/api/voice-pack-repair","/api/voice-pack-remove","voiceProvider","providerLabel","data-voice-phrase","data-voice-cue=\"carrier.countdown_10\"","data-voice-cue=\"carrier.countdown_5\"","data-voice-cue=\"carrier.cooldown_ready\"","data-voice-offset","/api/voice","/api/voice-test","/api/voice-test-cue","/api/voice-test-concourse","voiceSelectConcourse1","voiceSelectConcourse4","CONCOURSE VOICE ENSEMBLE","TARGET LOADOUT SCANNER","SHIP CARGO","MISSION NEEDS","STOLEN CARGO","Next Run","cargoPriority","/api/cargo-priority","data-panel-visible=\"cargo\"","SCAN LOADOUT","recentTargetIntel","/api/target-scan","Current jump","Unladen (Frontier)","ownCurrentJump","ownMass","Mission Control","Trader's Outpost","Scout Board","Nearest Scout Jobs","Mining Intel","Faction Alerts","Daily Order Changes","HUD NOTES","UNLOCK LAYOUT","RESET LAYOUT","data-panel-scale","data-panel-profile","value=\"0.8\"","80%","value=\"0.85\"","85%","/api/layout","/api/panel","/api/layout-reset","/api/notes","/api/alert-ack","MINING LOCATIONS ON THIS BODY","SET / UPDATE CENTER","DEPOSITS IN SELECTED LOCATION","REPORT DEPOSIT","depositCommodity","depositCommodityOther","Other / not listed","depositSignal","centerSignal","/api/location-select","/api/site-center","/api/site-select","/api/deposit"]:
    assert token in html
source=(ROOT/"downloads"/"mongrel-hud"/"mongrel_hud.py").read_text(encoding="utf-8")
assert "Access-Control-Allow-Origin" not in source
assert 'CONTROLLER_HOST = "0.0.0.0"' in source
workflow=(ROOT/".github"/"workflows"/"build-mongrel-hud-windows.yml").read_text(encoding="utf-8")
assert "zeroconf" in workflow and "--collect-all zeroconf" in workflow
assert workflow.index("gh release upload") < workflow.index("gh release edit"), "Release version must be advertised only after the new asset upload completes"
api=(ROOT/"functions"/"api"/"downloads"/"mongrel-hud.js").read_text(encoding="utf-8")
for token in ["mongrel-hud-latest","MongrelHUD-Windows.zip","Response.redirect"]:
    assert token in api
assert "resource_path" in source and "_MEIPASS" in source
assert "Mongrel HUD Windows v" not in source  # release title is build metadata, not hard-coded runtime state
assert "CONTROLLER_HOSTNAME = \"mongrel-hud.local\"" in source
assert "_start_mdns_service" in source and "ServiceInfo" in source
assert "register_controller_device" in source and "authorized_controller_token" in source and "Forget Paired Devices" in source
assert "PAIRING_COOKIE_MAX_AGE" in source and "Max-Age={PAIRING_COOKIE_MAX_AGE}" in source
assert "Check for Update" in source and "_powershell_release_json" in source and "_file_sha256" in source
assert "update_digest_mismatch" in source and "MongrelHUD.new.exe" in source
assert "PYINSTALLER_RESET_ENVIRONMENT" in source
assert "Copy-WithRetry" in source and "copy_retry_exhausted" in source
assert "Get-UpdateHash $Target" in source and "target_hash_mismatch" in source
assert "[System.Security.Cryptography.SHA256]::Create()" in source
assert "apply-update.log" in source and "replacement verified" in source and "rollback restored previous executable" in source
assert "_update_snapshot_is_newer" in source
assert "CARRIER_VOICE_CUES" in source and "handle_voice_event" in source and "_voice_loop" in source
assert "_system_speech_voice_catalog" in source and "_winrt_voice_catalog" in source
assert "VOICE_PROVIDER_SYSTEM" in source and "VOICE_PROVIDER_WINRT" in source and "_speak_voice_provider" in source
assert "VOICE_PROVIDER_KOKORO" in source and "KOKORO_PACK_ID" in source and "_kokoro_voice_catalog" in source
assert "_download_voice_asset" in source and "_safe_extract_tar" in source and "voice_pack_model_hash_mismatch" in source
assert "KOKORO_ENGINE_SHA256" in source and "KOKORO_MODEL_SHA256" in source and "KOKORO_PACK_DOWNLOAD_BYTES" in source
assert "_speak_kokoro" in source and "sherpa-onnx-offline-tts.exe" in source and "--kokoro-model=" in source and "--sid=" in source
assert "_process_pcm16_wav" in source and "winsound.PlaySound" in source
assert "_ensure_voice_worker" in source and "workerAlive" in source and "lastRequestId" in source
assert hasattr(hud.MongrelHudApp,"_voice_role_for_cue")
assert hud.MongrelHudApp._voice_role_for_cue("docking.granted")=="atc"
assert hud.MongrelHudApp._voice_role_for_cue("carrier.countdown_10")=="announcement"
assert hasattr(hud.MongrelHudApp,"_voice_identity_for_role")
identity=hud.MongrelHudApp._voice_identity_for_role({"roles":{"announcement":{"voiceProvider":"kokoro","voiceId":"af_heart","voiceName":"Heart"}}},"announcement")
assert identity["voiceProvider"]=="kokoro" and identity["voiceId"]=="af_heart"
assert "SelectVoice" in source and '"voiceProvider"' in source and '"voiceId"' in source and '"voiceName"' in source
assert "SpeechSynthesizer]::AllVoices" in source and "SynthesizeTextToStreamAsync" in source
assert "AudioVolume" in source and "SpeakingRate" in source and "WindowsRuntimeStreamExtensions" in source
assert "_schedule_departure_countdowns" in source and "_schedule_cooldown_ready" in source and '"voiceSchedule"' in source
assert '"carrier.countdown_10"' in source and '"carrier.countdown_5"' in source and '"carrier.cooldown_ready"' in source
assert '"{carrier}"' in source and '"{destination}"' in source and '"{pad}"' in source and '"{minutes}"' in source
assert "System.Speech.Synthesis.SpeechSynthesizer" in source and "system_speech_failed" in source
assert "winrt_speech_failed" in source and "winrt_voice_not_found" in source
assert '"carrier.jump_request"' in source and '"carrier.jump_cancelled"' in source

assert "panel_windows" in source and "_create_panel_window" in source and "_set_clickthrough" in source
assert "tk.Canvas" in source and "_render_mission_canvas" in source and "_render_trade_canvas" in source and "_render_alerts_canvas" in source and "_render_loadout_canvas" in source
assert '("CURRENT JUMP", current_text)' in source
assert "HUD_SHADOW" in source and "shadow_kwargs" in source
assert "_render_scoutboard_canvas" in source and "_render_scoutnearby_canvas" in source
assert 'status_x = 398 * scale' in source and 'width = round(490 * scale)' in source
assert '"TOP 5 · ALL SYSTEMS"' in source and 'groups: list[tuple[str, list[dict[str, Any]]]]' in source
assert 'self._draw_text(canvas, arrow_x, y, "→"' in source
assert "_render_orderalerts_canvas" in source and 'kind="faction"' in source and 'kind="orders"' in source
assert 'lamp_color = color if (unacked and flash_on) else HUD_DIM' in source
assert 'profit_text = self.trade_profit_text(route)' in source
assert 'leg_profit = self.compact_credits(leg.get("tripProfit"))' in source
assert "visible_alerts = alerts[:10]" in source
assert "SCOUT_ALERT_ACK_URL" in source and "site_panel_texts" in source and "set_notes" in source and "/api/mission-filter" in source
assert "SCOUT_MINING_REPORT_URL" in source and "SCOUT_MINING_CENTER_URL" in source and "MINING_DATA_URL" in source and "MINING_CENTERS_URL" in source
assert 'MINING_DATA_URL = "http://127.0.0.1:43857/v1/mining/data"' in source
assert 'MINING_CENTERS_URL = "http://127.0.0.1:43857/v1/mining/centers"' in source
assert "_load_mining_bridge_payload" in source
assert "activeMiningSiteId" in source and "activeMiningLocationSignal" in source
assert "_render_surface_canvas" in source and "_draw_nav_compass" in source and "relative = nav.get(\"relative\")" in source
assert "task_box = canvas.bbox(task_id)" in source
assert '"depositsOk": deposit_ok' in source and '"centersOk": center_ok' in source
assert 'str(row.get("systemName") or TEN16_SYSTEM)' in source
assert "SURFACE_MINING_COMMODITIES" in source and '"Platinum"' in source and '"Monazite"' in source
assert "_render_miningintel_canvas" in source and '"miningintel": "MINING INTEL"' in source
assert "_render_cargo_canvas" in source and '"cargo": "CARGO"' in source
assert "SCOUT_CARGO_PRIORITY_URL" in source and "set_cargo_priority" in source
assert "width = round(410 * scale)" in source
assert "invalid_mining_share_response" in source and "localMiningCenters" in source and "signal_required" in source and '"/api/location-select"' in source
assert "LOCATION CENTER · SIGNAL #" in source and "SELECTED DEPOSIT" in source
assert 'class="mining-select"' in html and "min-height:58px" in html
assert "Known on this body" in html and "All surface mining commodities" in html
assert '<select id="rigs" class="mining-select">' in html and "7+ rigs" in html
assert 'el("rigs").value="1"' in html
assert 'SAVED ✓' in html and 'POSSIBLE DUPLICATE — QUEUED FOR REVIEW ·' in html
assert 'POSSIBLE DUPLICATE — QUEUED FOR REVIEW ✓' not in html
assert 'ARCHIVE ACCEPTED · AWAITING REVIEW' in html and 'SAVED LOCALLY · ARCHIVE QUEUED' in html
assert 'el("depositCommodity").value=""' in html and 'el("notes").value=""' in html
assert 'type="button" id="overlayMaster"' in html and 'type="button" id="layoutLock"' in html
assert 'function holdRefresh' in html and 'interactionUntil' in html and 'applyLayoutResult' in html
assert 'Display control failed' in html and 'Layout lock failed' in html and 'Panel toggle failed' in html
assert "RapidOCR" in source and "TARGET_SCAN_DURATION" in source and "recent_targets" in source and "stitch_module_frames" in source
assert hud.TARGET_SCAN_DURATION==3.0 and hud.TARGET_SCAN_FRAMES==10
assert 'capture_interval = TARGET_SCAN_DURATION / max(1, TARGET_SCAN_FRAMES - 1)' in source
assert "ThreadPoolExecutor" in source and 'executor.submit(analyze_frame, index, frame)' in source
assert 'scan.get("active")' in source and 'scan.get("groups")' in source
assert "mission_quantity_right = width - 112 * scale" in source and "mission_status_right = width - 8 * scale" in source
assert "for attempt in range(6)" in source
assert "release_metadata_incomplete" in source and "release_digest_missing" in source
assert "time.sleep(1.5)" in source
assert 'if(r.scan)state.targetScan=r.scan;render();await load(true)' in html
assert 'FRAMES '+'' in html and 'SCANNING — SCROLL / PAUSE' in html
print("✓ Mongrel HUD companion profiles, surface navigation, local report flow and paired LAN boundary are wired")

assert 'mutationEpoch' in html and 'mutationPending' in html and 'async function mutate' in html
assert 'Profile switch failed' in html and 'profile active' in html
assert 'result = {"ok": True, "profile": profile, "layout": app.layout_snapshot()}' in source

assert '"miningCenters": []' in source
assert 'nav.get("target") if isinstance(nav.get("target"), dict) else nav.get("site")' in source
assert 'info["renderError"] = str(exc)[:160]' in source
assert 'finally:' in source and 'self.root.after(200, self.refresh_ui)' in source

# The cart retains its right edge regardless of live ship/carrier columns,
# scale, hide/show, edit-mode width, or normalization after restarting.
cart = hud.normalized_layout({"panels":{"colonization":{"x":4700,"y":100,"scale":1.0}}})["panels"]["colonization"]
assert hud.colonization_panel_geometry(cart,300)==(4700,5000)
cart["rightEdge"]=5000
for width in (300,368,436,368,300,654,302):
    x,edge=hud.colonization_panel_geometry(cart,width)
    assert edge==5000 and x+width==5000
saved=hud.normalized_layout({"panels":{"colonization":cart}})["panels"]["colonization"]
assert saved["rightEdge"]==5000 and hud.colonization_panel_geometry(saved,436)==(4564,5000)
assert "rightEdge" not in hud.normalized_layout({"panels":{"target":{"rightEdge":5000}}})["panels"]["target"]
assert "rightEdge" not in hud.default_layout()["panels"]["colonization"]
print("✓ Colonization cart right-edge anchoring, legacy migration and restart persistence")

# Actual renderer: identical text positions and canvas dimensions with any
# combination of sync/report warnings; both warnings must be below the totals.
def render_cart_warnings(extra, connected=True, rows=True, capture_color=False):
    items=[{"name":"Steel","category":"Metals","need":100,"ship":10,"carrier":20} ] if rows else []
    data={"projects":[{"name":"Build A"}],"rows":items,"showShip":True,"showCarrier":True,"remaining":100,"collectionTrips":1,"deliveryTrips":1,**extra}
    drawn=[]
    app=types.SimpleNamespace(snapshot=types.SimpleNamespace(data={"colonization":data},connected=connected),
        _draw_title=lambda *args: 25,
        _panel_font=hud.MongrelHudApp._panel_font,
        _draw_text=lambda canvas,x,y,text,*args,**kwargs: drawn.append((x,y,text,args[2]) if capture_color else (x,y,text)),
        clip_line=lambda text,n:str(text)[:n])
    canvas=types.SimpleNamespace(create_text=lambda *args,**kwargs: len(kwargs["text"]),bbox=lambda item:(0,0,item*9,15),delete=lambda item:None)
    size=hud.MongrelHudApp._render_colonization_canvas(app,canvas,1.0)
    return size,drawn
for have_rows in (True,False):
    size,base=render_cart_warnings({},rows=have_rows)
    for flags,connected in [({"stale":True},True),({"error":"Network failed"},True),({"reportError":"Uncertain"},True),({"stale":True,"reportError":"Uncertain"},True),({},False)]:
        actual_size,drawn=render_cart_warnings(flags,connected,have_rows)
        assert actual_size==size
        assert drawn[:len(base)]==base
        assert len(drawn)>len(base)
        assert all(y>base[-1][1] for _,y,_ in drawn[len(base):])
size,baseline=render_cart_warnings({})
actual,drawn=render_cart_warnings({"deliveryPending":True})
assert size==actual and drawn[:len(baseline)]==baseline
assert any("CONFIRMING" in text for _,_,text in drawn)
_,pending_colors=render_cart_warnings({"deliveryPending":True},capture_color=True)
assert any(text=="CONFIRMING" and color==hud.HUD_MUTED for _,_,text,color in pending_colors)
_,expired_colors=render_cart_warnings({"deliveryConfirmationExpired":True,"reportError":"Unverified"},capture_color=True)
assert any(text=="CONFIRM WITH RAVEN" and color==hud.HUD_AMBER for _,_,text,color in expired_colors)
print("✓ Colonization warning footer preserves every commodity coordinate and canvas size")
# Dim only explicitly unavailable rows; labels and quantities share the same color.
color_rows=[
    {"name":"Unavailable goods","category":"Metals","need":111,"ship":11,"carrier":21,"available":False},
    {"name":"Available goods","category":"Metals","need":222,"ship":12,"carrier":22,"available":True},
    {"name":"Unknown goods","category":"Metals","need":333,"ship":13,"carrier":23},
    {"name":"Fulfilled goods","category":"Metals","need":444,"ship":14,"carrier":24,"available":False,"fulfilled":True},
]
_, colored=render_cart_warnings({"rows":color_rows},capture_color=True)
colors={label:color for _,_,label,color in colored}
assert hud.HUD_COLONIZATION_UNAVAILABLE=="#606a72"
assert all(colors[label]==hud.HUD_COLONIZATION_UNAVAILABLE for label in ("Unavailable goods","111","11","21"))
assert all(colors[label]==hud.HUD_WHITE for label in ("Available goods","222","12","22","Unknown goods","333"))
assert colors["✓ Fulfilled goods"]==hud.HUD_GREEN and colors["444"]==hud.HUD_GREEN
assert colors["METALS"]==hud.HUD_CYAN and colors["NEED"]==hud.HUD_CYAN
print("✓ Colonization unavailable commodity labels and quantities use a dedicated dim gray")

size,drawn=render_cart_warnings({"projects":[{"name":"Hayden Vision","buildType":"eupraxia"}]})
assert any(text=="Hayden Vision (Eupraxia)" for _,_,text in drawn)
assert any(text=="Build A" for _,_,text in render_cart_warnings({})[1])
long_label="A long construction facility name that still fits (Coriolis)"
size,drawn=render_cart_warnings({"projects":[{"name":"A long construction facility name that still fits","buildType":"Coriolis"}]})
assert any(text==long_label for _,_,text in drawn)
assert size[0]>=len(long_label)*9+24+136
assert hud.PANEL_TITLES["colonization"]=="COLONIZATION LOGISTICS"

# On-demand sourcing: known inventory reduces needs; unknown inventory is flagged.
sourcing_state={"system":{"name":"Sol"},"colonization":{"enabled":True,"projects":[{"system":"Diaba"}],"holdKnown":True,"rows":[{"key":"steel","name":"Steel","need":100,"toCollect":80},{"key":"water","name":"Water","need":20,"toCollect":10},{"key":"gold","name":"Gold","need":20,"toCollect":0}]}}
req=hud.sourcing_request(sourcing_state,{"reference":"project","system":"Diaba","radius":50,"pad":3,"days":7})
assert req["system"]=="Diaba" and req["needs"]=={"steel":{"name":"Steel","quantity":80},"water":{"name":"Water","quantity":10}}
assert hud.sourcing_request(sourcing_state,{"reference":"current","commodity":"gold"})["needs"]["gold"]["quantity"]==20
assert hud.sourcing_request(sourcing_state,{"reference":"current"})["system"]=="Sol"
stamp=hud.datetime.now(hud.timezone.utc).isoformat()
base={"marketId":123,"stationName":"Example Port","systemName":"Diaba","stationType":"Coriolis","maxLandingPadSize":3,"distanceToArrival":150,"stock":100,"buyPrice":3000,"updatedAt":stamp,"commodityName":"steel"}
rows=hud.aggregate_sourcing(req,[([base,{**base,"commodityName":"water","stock":5,"buyPrice":100}],True),([dict(base,marketId=124,systemName="Sol",distance=10,maxLandingPadSize=2),dict(base,marketId=125,stationType="FleetCarrier",distance=5),dict(base,marketId=126,distance=60)],False)])
assert len(rows)==1 and rows[0]["matched"]==2 and rows[0]["covered"]==85 and rows[0]["distance"]==0
assert rows[0]["cost"]==240500
assert len(rows[0]["materials"])==2
assert hud.aggregate_sourcing(req,[([dict(base,updatedAt="2000-01-01T00:00:00Z")],True)])==[]
assert hud.aggregate_sourcing(req,[([dict(base,maxLandingPadSize=None)],True)])==[]
# A rare commodity must appear in the recommended prefix even when many
# nearby markets repeat common goods. Quantities may span multiple stops.
plan_req={**req,"needs":{"steel":{"name":"Steel","quantity":80},"water":{"name":"Water","quantity":10},"cmm":{"name":"CMM Composites","quantity":12}}}
common=[dict(base,marketId=200+i,stationName="Common "+str(i),distance=i+1) for i in range(45)]
common += [dict(row,commodityName="water",stock=10) for row in common[:]]
rare=[dict(base,marketId=400,stationName="Rare A",commodityName="cmm",stock=7,distance=45),dict(base,marketId=401,stationName="Rare B",commodityName="cmm",stock=5,distance=46)]
ranked=hud.aggregate_sourcing(plan_req,[(common+rare,False)])
recommended=[r for r in ranked if r.get("planOrder")]
assert len(recommended)==3 and all(r["planOptimal"] for r in recommended)
assert {r["station"] for r in recommended[:2]}=={"Rare A","Rare B"}
assert sum(r["planCollect"].get("cmm",0) for r in recommended)==12
assert sum(r["planCollect"].get("steel",0) for r in recommended)==80
assert len(ranked)>3 and all(not r.get("planOrder") for r in ranked[3:])
# Greedy trap: largest first covers four, but the two other stations cover all six.
trap_needs={k:{"name":k,"quantity":1} for k in "abcdef"}
trap_rows=[dict(base,marketId=500+i,stationName="Trap "+str(i),commodityName=k,stock=1,distance=i+1) for i,group in enumerate(["abcd","abe","cdf"]) for k in group]
trap=hud.aggregate_sourcing({**req,"needs":trap_needs},[(trap_rows,False)])
assert len([r for r in trap if r.get("planOrder")])==2
assert all(r["planOptimal"] for r in trap if r.get("planOrder"))
print("✓ Commodity sourcing filters, minimum-stop plan, split quantities and alternatives")

# All available Raven systems, independent custom reference, and Any age.
sourcing_state["colonization"]["availableProjects"]=[{"system":"Diaba"},{"system":"Achenar"}]
assert hud.sourcing_request(sourcing_state,{"reference":"project","system":"Achenar"})["system"]=="Achenar"
custom=hud.sourcing_request(sourcing_state,{"reference":"custom","system":"Shinrarta Dezhra","days":0,"radius":0})
assert custom["system"]=="Shinrarta Dezhra" and custom["days"]==0
assert custom["needs"]==req["needs"]
assert hud.aggregate_sourcing(custom,[([dict(base,updatedAt="2020-01-01T00:00:00Z")],True)])
# Spansh uses a JSON station search POST, including the reference system.
payload=hud.spansh_sourcing_payload(req,"steel")
assert payload["reference_system"]=="Diaba"
assert payload["filters"]["market"][0]["name"]=="Steel"
assert payload["filters"]["market"][0]["supply"]["value"][0]=="1"
assert payload["filters"]["has_large_pad"]["value"] is True
assert payload["filters"]["market_updated_at"]["value"]==["now-7d","now"]
assert "market_updated_at" not in hud.spansh_sourcing_payload(custom,"steel")["filters"]
assert hud.spansh_sourcing_payload(custom,"steel")["filters"]["system_name"]["value"]=="Shinrarta Dezhra"
station={"market_id":"123","name":"Example Port","system_name":"Diaba","type":"Coriolis Starport","distance":0,"distance_to_arrival":150,"has_large_pad":True,"market_updated_at":stamp,"market":[{"commodity":"Steel","buy_price":3000,"sell_price":900,"supply":100},{"commodity":"Water","buy_price":100,"supply":5}]}
parsed=hud.normalize_spansh_sourcing({"results":[station]},req,"steel")
assert len(parsed)==2 and parsed[0]["buyPrice"]==3000
assert parsed[0]["_sourcingProvider"]=="Spansh"
assert hud.aggregate_sourcing(req,[(parsed,False)])[0]["covered"]==85
assert hud.normalize_spansh_sourcing({"results":[dict(station,type="Drake-Class Carrier")]},req,"steel")==[]
assert hud.normalize_spansh_sourcing({"results":[dict(station,has_large_pad=False,medium_pads=2)]},req,"steel")[0]["maxLandingPadSize"]==2
# Exercise the actual HTTP request with a mocked response and normal TLS defaults.
response=mock.MagicMock()
response.__enter__.return_value.read.return_value=hud.json.dumps({"results":[station]}).encode()
with mock.patch.object(hud.urllib.request,"urlopen",return_value=response) as fetch:
    assert hud.spansh_sourcing_rows(req,"steel")==parsed
    call=fetch.call_args
    assert call.args[0].full_url=="https://spansh.co.uk/api/stations/search"
    assert call.args[0].get_method()=="POST"
    assert hud.json.loads(call.args[0].data)==payload
    assert call.kwargs["context"].verify_mode == hud.ssl.CERT_REQUIRED
    assert call.kwargs["context"].check_hostname is True
def fake_thread(target,**kwargs):
    return types.SimpleNamespace(start=target)
app=object.__new__(hud.MongrelHudApp)
app.lock=hud.threading.RLock()
app.sourcing_lock=hud.threading.RLock()
app.sourcing_cache={}
app.sourcing_job={}
app.snapshot=types.SimpleNamespace(connected=True,data=sourcing_state)
with mock.patch.object(hud,"spansh_sourcing_rows",return_value=parsed) as fetch,mock.patch.object(hud.threading,"Thread",side_effect=fake_thread):
    result=app.commodity_sourcing({"action":"search","reference":"custom","system":"Diaba","radius":0,"days":0})
    assert fetch.call_count==2
assert result["status"]=="complete" and result["providers"]==["Spansh"]
assert result["results"][0]["materials"][0]["provider"]=="Spansh"
app.sourcing_cache={}
with mock.patch.object(hud,"spansh_sourcing_rows",side_effect=hud.urllib.error.URLError(hud.socket.gaierror("test"))),mock.patch.object(hud.threading,"Thread",side_effect=fake_thread):
    result=app.commodity_sourcing({"action":"search","reference":"custom","system":"Diaba","radius":0})
assert result["status"]=="failed" and not result["results"] and result["diagnostics"]==["Spansh: DNS lookup failed"]
print("✓ Spansh station query, market normalization, price direction, verified TLS defaults and sourcing worker")

# Only missing-issuer errors may retry through Windows native trust.
def cert_error(code,message):
    e=hud.ssl.SSLCertVerificationError(1,message)
    e.verify_code=code
    e.verify_message=message
    return hud.urllib.error.URLError(e)
native_context=mock.MagicMock()
fake_truststore=types.SimpleNamespace(SSLContext=mock.Mock(return_value=native_context))
with mock.patch.dict(hud.sys.modules,{"truststore":fake_truststore}),mock.patch.object(hud.sys,"platform","win32"),mock.patch.object(hud,"sourcing_tls_context",return_value=mock.MagicMock()),mock.patch.object(hud.urllib.request,"urlopen",side_effect=[cert_error(20,"unable to get local issuer certificate"),response]) as fetch:
    assert hud.spansh_sourcing_rows(req,"steel")==parsed
    assert fetch.call_count==2
    assert fetch.call_args.kwargs["context"] is native_context
    assert native_context.check_hostname is True
    assert native_context.verify_mode==hud.ssl.CERT_REQUIRED
for code in (10,62,28):
    with mock.patch.object(hud.sys,"platform","win32"),mock.patch.object(hud,"sourcing_tls_context",return_value=mock.MagicMock()),mock.patch.object(hud.urllib.request,"urlopen",side_effect=cert_error(code,"invalid certificate")) as fetch:
        try:
            hud.spansh_sourcing_rows(req,"steel")
            raise AssertionError("invalid certificate accepted")
        except hud.urllib.error.URLError:
            pass
        assert fetch.call_count==1
print("✓ Verified TLS with narrow native Windows issuer recovery; expiry, mismatch and revocation are not bypassed")

# Ship deck uses selected preset names (not newest arbitrary file), accepts
# keyboard chords only, and does not deliver input for an unmapped action.
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    (folder/"StartPreset.4.start").write_text("General\nFlight\nBuggy\nFoot\n")
    (folder/"Flight.4.1.binds").write_text('<Root PresetName="Flight" MajorVersion="4" MinorVersion="1"><SetSpeedZero><Primary Device="Joystick" Key="Joy_1"/><Secondary Device="Keyboard" Key="Key_0"/></SetSpeedZero><SetSpeed75><Primary Device="Keyboard" Key="Key_K"><Modifier Device="Keyboard" Key="Key_LeftShift"/></Primary></SetSpeed75><Supercruise><Primary Device="Keyboard" Key="Key_J"><Modifier Device="Joystick" Key="Joy_1"/></Primary></Supercruise></Root>')
    (folder/"General.4.1.binds").write_text('<Root PresetName="General" MajorVersion="4" MinorVersion="1"><UI_Select><Primary Device="Keyboard" Key="Key_Space"/></UI_Select></Root>')
    (folder/"Other.4.1.binds").write_text('<Root PresetName="Other" MajorVersion="4" MinorVersion="1"><Hyperspace><Primary Device="Keyboard" Key="Key_X"/></Hyperspace></Root>')
    bindings,source=hud.deck_bindings(folder)
    assert bindings=={"SetSpeedZero":"0","SetSpeed75":"LSHIFT+K","UI_Select":"SPACE"}
    assert "Ship: Flight" in source
# Actual camera binding names from the game XML.
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    (folder/"StartPreset.4.start").write_text("General\nFlight\nBuggy\nFoot\n")
    camera_keys={"PhotoCameraToggle":"F11","ToggleFreeCam":"K","QuitCamera":"U","FixCameraRelativeToggle":"Y","ToggleAdvanceMode":"T","FreeCamToggleHUD":"J","FreeCamSpeedDec":"Numpad_Subtract","FreeCamSpeedInc":"Numpad_Add"}
    xml='<Root PresetName="General" MajorVersion="4" MinorVersion="1">'+''.join(
        f'<{action}><Primary Device="Keyboard" Key="Key_{key}"/></{action}>' for action,key in camera_keys.items())+"</Root>"
    (folder/"General.4.1.binds").write_text(xml)
    (folder/"Flight.4.1.binds").write_text('<Root PresetName="Flight" MajorVersion="4" MinorVersion="1"/>')
    imported,_=hud.deck_bindings(folder)
    assert imported["CameraSuiteToggle"]=="F11" and imported["ToggleFreeCam"]=="K"
    assert imported["QuitCamera"]=="U" and imported["FixCameraRelativeToggle"]=="Y"
    assert imported["ToggleAdvanceMode"]=="T" and imported["FreeCamToggleHUD"]=="J"
    assert imported["FreeCamSpeedDec"]=="NUMPADSUBTRACT" and imported["FreeCamSpeedInc"]=="NUMPADADD"
# AX uses the same explicit keyboard-only import path. A missing or
# joystick-only mapping must remain unavailable rather than assign a key.
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    (folder/"StartPreset.4.start").write_text("General\nFlight\nBuggy\nFoot\n")
    (folder/"Flight.4.1.binds").write_text('<Root PresetName="Flight" MajorVersion="4" MinorVersion="1"><DeployHeatSink><Primary Device="Keyboard" Key="Key_K"/></DeployHeatSink><ToggleSilentRunning><Primary Device="Joystick" Key="Joy_1"/></ToggleSilentRunning></Root>')
    imported,_=hud.deck_bindings(folder)
    assert imported=={"DeployHeatSink":"K"}
    assert {row[0] for row in hud.DECK_ACTIONS if row[2]=="AX"}=={"DeployHeatSink","ToggleSilentRunning","UseShieldCell"}
assert hud.deck_chord("RALT+NUMPAD2")=="RALT+NUMPAD2"
photo={"CameraSuiteToggle":"F11","ToggleFreeCam":"K","FreeCamToggleHUD":"J","ToggleAdvanceMode":"T","FreeCamSpeedInc":"NUMPADADD"}
expected=["F11","J","T","NUMPADADD","NUMPADADD","NUMPADADD"]
requested={k:v for k,v in photo.items() if k!="ToggleFreeCam"}
with mock.patch.object(hud,"deck_active_window",return_value=1),mock.patch.object(hud,"deck_send") as send,mock.patch.object(hud.time,"sleep"):
    assert hud.deck_photo_setup(photo,requested,3,False)["steps"]==6
    assert [c.args[0] for c in send.call_args_list]==expected
    send.reset_mock()
    assert hud.deck_photo_setup(photo,photo,3,True)["steps"]==7
    assert [c.args[0] for c in send.call_args_list]==[expected[0],"K",*expected[1:]]
    send.reset_mock()
    for invalid,steps,free in [(requested,9,False),(requested,True,False),({**requested,"FreeCamToggleHUD":"X"},3,False),({"CameraSuiteToggle":"F11"},3,False)]:
        try:
            hud.deck_photo_setup(photo,invalid,steps,free)
            raise AssertionError("invalid photo setup")
        except ValueError:
            pass
    send.assert_not_called()
with mock.patch.object(hud,"deck_active_window",side_effect=[1,1,2]),mock.patch.object(hud,"deck_send") as send,mock.patch.object(hud.time,"sleep"):
    try:
        hud.deck_photo_setup(photo,requested,3,False)
        raise AssertionError("focus loss ignored")
    except ValueError:
        pass
    send.assert_called_once_with("F11")
for invalid in ("A+B","ALT+TAB","ALT+F4","CTRL+ESC","CTRL+ALT+DELETE","not-a-key"):
    try:
        hud.deck_chord(invalid)
        raise AssertionError("invalid chord accepted")
    except ValueError:
        pass
deck_app=types.SimpleNamespace(deck_lock=hud.threading.Lock(),store=types.SimpleNamespace(lock=hud.threading.RLock(),data={},save=lambda:None))
with mock.patch.object(hud,"deck_bindings",return_value=({"SetSpeedZero":"0"},"Test preset")) as importer,mock.patch.object(hud,"deck_send") as send:
    for invalid in ({"action":"send","id":"not-a-command","binding":"0"},{"action":"send","id":"SetSpeedZero","binding":"1"},{"action":"send","id":"SetSpeed25","binding":"1"}):
        try:
            hud.MongrelHudApp.ship_deck(deck_app,invalid)
            raise AssertionError("unmapped or stale command accepted")
        except ValueError:
            pass
    send.assert_not_called()
    assert hud.MongrelHudApp.ship_deck(deck_app,{"action":"send","id":"SetSpeedZero","binding":"0"})["sent"]=="SetSpeedZero"
    send.assert_called_once_with("0")
    hud.MongrelHudApp.ship_deck(deck_app,{"action":"map","id":"SetSpeedZero","binding":"LCTRL+K"})
    assert deck_app.store.data["shipDeckOverrides"]["SetSpeedZero"]=="LCTRL+K"
    hud.MongrelHudApp.ship_deck(deck_app,{"action":"reset","id":"SetSpeedZero"})
    assert "SetSpeedZero" not in deck_app.store.data["shipDeckOverrides"]
    assert importer.call_count==1  # All sends and mapping edits reuse the cache.
    hud.MongrelHudApp.ship_deck(deck_app,{"action":"read"})
    assert importer.call_count==2
    with deck_app.deck_lock:
        try:
            hud.MongrelHudApp.ship_deck(deck_app,{"action":"send","id":"SetSpeedZero","binding":"0"})
            raise AssertionError("busy controller accepted another queued input")
        except ValueError as exc:
            assert str(exc)=="ship_deck_busy"
# Elite's actual XML arrow names, plus dedicated navigation vs numpad keys.
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    (folder/"StartPreset.4.start").write_text("General\nFlight\nBuggy\nFoot\n")
    (folder/"Flight.4.1.binds").write_text('<Root PresetName="Flight" MajorVersion="4" MinorVersion="1"/>')
    xml='<Root PresetName="General" MajorVersion="4" MinorVersion="1">'+''.join(
        f'<{action}><Primary Device="Keyboard" Key="Key_{key}"/></{action}>' for action,key in
        (("UI_Up","UpArrow"),("UI_Down","DownArrow"),("UI_Left","LeftArrow"),("UI_Right","RightArrow"),
         ("CyclePreviousPanel","Delete"),("CycleNextPanel","End")))+"</Root>"
    (folder/"General.4.1.binds").write_text(xml)
    imported,_=hud.deck_bindings(folder)
    assert imported=={"UI_Up":"UP","UI_Down":"DOWN","UI_Left":"LEFT","UI_Right":"RIGHT","CyclePreviousPanel":"DELETE","CycleNextPanel":"END"}
    assert hud.deck_chord("DEL")=="DELETE"
# Even if Windows reports a non-extended scan code, force the correct
# physical navigation key. Numpad keys remain distinct.
def unexpected_mapping(*args):
    raise AssertionError("dedicated key should not use virtual-key mapping")
for key,scan in {"DELETE":0x53,"END":0x4F,"UP":0x48,"DOWN":0x50,"LEFT":0x4B,"RIGHT":0x4D,
                 "HOME":0x47,"INSERT":0x52,"PAGEUP":0x49,"PAGEDOWN":0x51}.items():
    assert hud.deck_scan_code(key,unexpected_mapping)==(scan,9)
for key,scan in {"NUMPADDECIMAL":0x53,"NUMPAD1":0x4F,"NUMPAD8":0x48,"NUMPAD2":0x50,"NUMPAD4":0x4B,"NUMPAD6":0x4D}.items():
    assert hud.deck_scan_code(key,unexpected_mapping)==(scan,8)
assert hud.deck_scan_code("K",lambda vk,mode:0x25)==(0x25,8)
assert hud.deck_scan_code("RALT",lambda vk,mode:0xE038)==(0x38,9)
print("✓ Ship control deck preset selection, mapping validation, extended navigation keys and deliberate dispatch")

# EDGalaxyData EDDN 4.5.0.0 FSDJump and Location, 11 December 2026.
scope={"name":"LP 45-128","address":"5067927332257"}
obs={"system":scope["name"],"address":scope["address"],"timestamp":"2026-12-11T00:19:18Z"}
def journal_label(raw, **fields):
    return hud.hud_journal_system({"system":scope,"journalSystem":dict(obs,security=raw,**fields)})
for level in ["low","medium","high"]:
    raw=f"$GALAXY_MAP_SECURITY_{level}_criminal;"
    reading=journal_label(raw)
    assert reading["security"]==raw and reading["securityLabel"]==level.title()+" Criminal"
assert journal_label("$GAlAXY_MAP_INFO_state_anarchy;",population=0)["securityLabel"]=="Un-policed"
assert journal_label("$GAlAXY_MAP_INFO_state_anarchy;")["securityLabel"]=="$GAlAXY_MAP_INFO_state_anarchy;"
assert journal_label("unknown",securityLocalized="Translated")["securityLabel"]=="Translated"
assert journal_label("unknown",address="9")=={} and journal_label("unknown",system="Other")=={}
assert hud.hud_journal_system({})=={}
assert hud.display_system_dump({"id64":123,"name":"Test","date":obs["timestamp"]},"Test","123")["updatedAt"]==obs["timestamp"]

# Data display must preserve identity and reported proportions; nested stations
# are deduplicated and associated with the host body.
sample={"system":{"id64":123,"name":"Test","population":4500000000,"controllingFaction":{"name":"Faction"},
 "factions":[{"name":"Faction","influence":0.42,"state":"Boom"}],
 "stations":[{"marketId":77,"name":"Port","type":"Orbis","economies":{"Industrial":65,"Extraction":35},"services":["Market","Repair"]}],
 "bodies":[{"name":"Test A 1","bodyId":1,"isLandable":True,"stations":[{"marketId":77,"name":"Port","type":"Orbis"}]}]}}
sample["system"]["stations"] += [
    {"marketId":78,"name":"Old build","type":"Orbital Construction Site"},
    {"marketId":79,"name":"Construction Site: old port","type":"Fleet Carrier"},
    {"marketId":80,"name":"System Colonisation Ship","type":"Megaship"}]
sample["system"]["bodies"][0]["stations"].append({"marketId":81,"name":"Surface project","type":"Planetary Construction Site"})
d=hud.display_system_dump(sample,"Test","123")
assert not hud.display_construction_site({"name":"Construction Engineering","type":"Orbis"})
assert not hud.display_construction_site({"name":"Real Carrier","type":"Fleet Carrier"})
assert d["factions"][0]["influence"]==42
assert len(d["stations"])==1 and d["stations"][0]["body"]=="Test A 1"
assert len(d["constructionSites"])==4
assert next(site for site in d["constructionSites"] if site["marketId"]=="81")["body"]=="Test A 1"
assert d["stations"][0]["economies"]==[{"name":"Industrial","percent":65.0},{"name":"Extraction","percent":35.0}]
assert d["stations"][0]["services"]==["Market","Repair"]
service_sample={"system":{"id64":123,"name":"Test","stations":[{"id":77,"name":"Port","type":"Orbis","updateTime":"2026-11-20T12:00:00Z","services":["Market","Repair"]}],
    "bodies":[{"name":"Test A 1","stations":[{"id":77,"name":"Port","type":"Orbis","updateTime":"2026-11-20T12:00:00Z","services":[{"name":"Black Market"},"Refuel"]}]}]}}
sr=hud.display_system_dump(service_sample,"Test","123")
assert set(sr["stations"][0]["services"])=={"Market","Repair","Black Market","Refuel"}
service_sample["system"]["bodies"][0]["stations"][0]["updateTime"]="2026-11-19T12:00:00Z"
sr=hud.display_system_dump(service_sample,"Test","123")
assert "Black Market" not in sr["stations"][0]["services"]
extra={"marketId":77,"stationName":"Port","systemName":"Test","systemAddress":123,"updatedAt":"2026-11-21T12:00:00Z","blackMarket":1,"repair":0,"shipyard":True}
assert hud.enrich_display_eddata_services(sr,[dict(extra,systemAddress=456),dict(extra,marketId=99),dict(extra,updatedAt="2026-11-18T12:00:00Z")],"Test","123")==0
assert hud.enrich_display_eddata_services(sr,[extra],"Test","123")==1
assert set(sr["stations"][0]["services"])=={"Market","Black Market","Shipyard"}
assert sr["stations"][0]["servicesSource"]=="Spansh + EDData"
assert sr["stations"][0]["servicesSupplementAt"]==extra["updatedAt"]
assert hud.display_service_labels(["blackMarket","Black Market","Market"])==["Black Market","Market"]
assert hud.display_economies({"Industrial":0.4})==[{"name":"Industrial","percent":0.4}]
assert hud.display_economies({"Military":240,"Extraction":200,"Industrial":150})[0]["percent"]==240
assert hud.display_economies([{"Name_Localised":"Military","Proportion":2.4}])[0]["percent"]==240
assert hud.display_materials({"Iron":21.4,"Selenium":3.2})==[{"name":"Iron","percent":21.4},{"name":"Selenium","percent":3.2}]
assert hud.display_parents([{"Planet":2},{"Star":0}])==[{"kind":"Planet","id":2},{"kind":"Star","id":0}]
assert hud.display_economies({"Industrial":65,"Extraction":35})[0]["percent"]==65
try:
    hud.display_system_dump(sample,"Other","123")
    raise AssertionError("wrong system accepted")
except ValueError as exc:
    assert str(exc)=="system_identity_mismatch"
app_display=types.SimpleNamespace(lock=hud.threading.Lock(),snapshot=types.SimpleNamespace(connected=True),
    scout_state=lambda:{"system":{"name":"Test","address":"123"}},data_display_lock=hud.threading.Lock(),data_display_cache={})
with mock.patch.object(hud,"fetch_display_system",return_value=d) as fetch, mock.patch.object(hud,"cached_display_vault",return_value=(None,"waiting")):
    assert hud.MongrelHudApp.data_display(app_display)["data"]==d
    assert hud.MongrelHudApp.data_display(app_display)["data"]==d
    assert fetch.call_count==1
    app_display.scout_state=lambda:{"system":{"name":"Test","address":"123"},"status":{"destination":{"name":"Other","systemAddress":"456"}}}
    other=dict(d,name="Other",address="456")
    fetch.return_value=other
    assert hud.MongrelHudApp.data_display(app_display,target=True)["data"]==other
    assert fetch.call_args.args==("Other","456")
    assert hud.MongrelHudApp.data_display(app_display,target=True)["data"]==other
    assert hud.MongrelHudApp.data_display(app_display)["data"]==d
    assert fetch.call_count==2
    app_display.scout_state=lambda:{"system":{"name":"Test","address":"123"},"status":{"destination":{"name":"Port","systemAddress":"123"}}}
    assert hud.MongrelHudApp.data_display(app_display,target=True)["status"]=="waiting"
    assert fetch.call_count==2
print("✓ Data display identity, economy composition, nested stations, construction filtering and destination caching")

assert hud.RAVEN_FACILITY_IMAGES["dodec"] == "dodec.jpg"
assert "no_truss" in hud.RAVEN_FACILITY_IMAGES and "apollo" in hud.RAVEN_FACILITY_IMAGES
try:
    hud.raven_facility_image("https://example.com/test.jpg")
    raise AssertionError("unexpected proxy acceptance")
except ValueError as exc:
    assert str(exc) == "unknown_facility_image"
old_read = hud.sourcing_verified_read
try:
    requests = []
    jpeg = b"\xff\xd8\xff\x00\xff\xd9"
    hud.sourcing_verified_read = lambda req: (requests.append(req.full_url) or jpeg)
    hud._raven_photo_cache.clear()
    assert hud.raven_facility_image("dodec") == jpeg
    assert hud.raven_facility_image("dodec") == jpeg
    assert requests == ["https://njthomson.github.io/SrvSurvey/colony/dodec.jpg"]
finally:
    hud.sourcing_verified_read = old_read
    hud._raven_photo_cache.clear()
print("✓ Raven screenshot allowlist, fixed source and cache")

raven_sys = {"name":"Test","id64":123,"bodies":[{"num":1,"name":"Test 1"}],"sites":[
    {"name":"Iron Mine","marketId":1001,"bodyNum":1,"buildType":"ourea","status":"complete"},
    {"name":"Botanical Farm","marketId":1002,"bodyNum":1,"buildType":"annona","status":"complete"},
    {"name":"Research Base","marketId":0,"bodyNum":1,"buildType":"chronos","status":"complete"},
    {"name":"Future","marketId":1004,"buildType":"ares","status":"plan"},
    {"name":"Unconfirmed","marketId":1005,"buildType":"annona?","status":"complete"},
    {"name":"Wrong ID","marketId":9999,"buildType":"minerva","status":"complete"}]}
designs = hud.raven_completed_designs(raven_sys,"Test","123")
assert len(designs)==4
report = {"stations":[
    {"name":"Renamed Mine","marketId":"1001","type":"Settlement","body":"Test 1"},
    {"name":"Botanical Farm","marketId":"1002","type":"Settlement","body":"Test 1"},
    {"name":"Research Base","marketId":"1003","type":"Settlement","body":"Test 1"},
    {"name":"Future","marketId":"1004","type":"Settlement"},
    {"name":"Unconfirmed","marketId":"1005","type":"Settlement"},
    {"name":"Wrong ID","marketId":"1006","type":"Settlement"}]}
assert hud.apply_raven_designs(report,designs)==3
assert [s.get("buildType") for s in report["stations"]]==["ourea","annona","chronos",None,None,None]
try:
    hud.raven_completed_designs(raven_sys,"Other","123")
    raise AssertionError("wrong system accepted")
except ValueError:
    pass
assert hud.raven_completed_designs([{"buildName":"Mine","buildType":"ourea","complete":True,"systemName":"Test","marketId":1001}],"Test","123",legacy=True)[0]["buildType"]=="ourea"
with mock.patch.object(hud,"sourcing_verified_read",return_value=hud.json.dumps(raven_sys).encode()) as lookup:
    out=hud.enrich_display_raven(report,"Test","123")
    assert out["ravenDesigns"]["matched"]==3
    assert lookup.call_args.args[0].full_url=="https://ravencolonial.net/api/v2/system/123"
print("✓ Completed Raven system facility identities, market ID matching, name fallback and uncertain design rejection")

scan={"legalAmounts":{"GlobalFine":0,"GlobalBounty":20000,"LocalUnconfirmedFactionFine":250,
                      "LocalUnconfirmedPowerBounty":750}}
assert hud.target_legal_lines(scan)==["GLOBAL BOUNTY  20,000 CR","UNCONF. FACTION FINE  250 CR","UNCONF. POWER BOUNTY  750 CR"]
assert hud.target_legal_lines({"bounty":75})==[]
assert hud.target_legal_lines({"legalAmounts":{"GlobalFine":"bad","GlobalBounty":False}})==[]

# Mining Session is independently configurable, disabled by default, and preserves surface deposits.
assert hud.default_layout()["panels"]["miningsession"]["visible"] is False
assert "miningintel" in hud.default_layout()["panels"]
assert "UPDATE REQUIRED" in hud.MongrelHudApp.mining_session_lines({},True)[0]
assert "DISCONNECTED" in hud.MongrelHudApp.mining_session_lines({},False)[0]
mining_lines=hud.MongrelHudApp.mining_session_lines({"miningSession":{"status":"active","elapsedSeconds":120,"refinedTons":2,"refinedPerHour":60,"refined":[{"name":"Platinum","count":2}],"hold":{"used":5,"capacity":10,"limpets":3}}},True)
assert any("Platinum" in line for line in mining_lines)
assert any("Unknown" in line for line in mining_lines)

# Cross-display flight instrument presentation: fixed decimals, grouping and unknown reserve.
assert hud._instrument_value(1040.3,"t",1)=="1,040.3 t"
assert hud._instrument_value(25,"LY",2)=="25.00 LY"
assert hud._instrument_value(0,"t",0)=="0 t"
assert hud._instrument_value(1234,"t",0)=="1,234 t"
assert hud._instrument_fuel(10,None)=="10.0 t (main only)"
assert hud._instrument_fuel(10,.5)=="10.5 t"
assert hud._instrument_fuel(0,0)=="0.0 t"
for invalid in (None,True,float("nan"),float("inf"),-1):
    assert hud._instrument_value(invalid,"t",1)=="—"
assert hud._instrument_value(1.5,"t",0)=="—"

# Capability is negotiated, not a fabricated plugin version. Preserve the
# legacy key path for EDMC and the separate standalone store for standalone.
from unittest.mock import patch
assert hud.intelligence_compatible({"pluginVersion":"1.14.31"},(1,14,21))
source={"source":"standalone-scout-hud-compatibility","pluginVersion":"","supportedCapabilities":["localIntelligence"]}
assert hud.intelligence_compatible(source,(1,14,21))
assert not hud.intelligence_compatible({**source,"supportedCapabilities":[]},(1,14,21))
with patch.object(hud,"local_intelligence",return_value={"ok":True}) as call:
    hud.intelligence_for(source,"status")
    call.assert_called_once_with("status",None,standalone=True)
    call.reset_mock()
    hud.intelligence_for({"pluginVersion":"1.14.31"},"status")
    call.assert_called_once_with("status",None)
print("HUD source-aware local intelligence compatibility passed")
