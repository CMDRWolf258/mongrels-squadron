"""Qualify the Controller PA read projection without a live Scout or network."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "downloads/mongrel-hud"))
import mongrel_hud as hud


def reference(app):
    # Exact pre-projection Controller assembly, using the ordinary live helpers.
    return {
        "voice": app.voice_settings_snapshot(),
        "voiceProfileOptions": app._voice_profile_options(),
        "voiceProfiles": {
            row["key"]: app.voice_settings_snapshot(row["key"])
            for row in app._voice_profile_options()
        },
        "carrierVoiceContext": {
            **app.carrier_voice_context(),
            "key": app._carrier_voice_profile_key(app.carrier_voice_context()),
        },
        "localVoiceProfileKeys": list((app.store.data.get("voiceProfiles") or {}).keys()),
        "carrierProfiles": app._carrier_profiles_for_voice(),
    }


def set_observation(app, state):
    with app.lock:
        app.snapshot = hud.ScoutSnapshot(deepcopy(state), True, "")


def verify(app, state, key, volume):
    set_observation(app, state)
    captured = app.scout_state()
    with patch.object(app, "scout_state", wraps=app.scout_state) as reads:
        expected = reference(app)
        legacy_reads = reads.call_count
        reads.reset_mock()
        actual = app._controller_voice_fields(captured)
        assert reads.call_count == 0, "PA projection copied the full Scout snapshot"
    assert actual == expected, (key, "PA projection changed the Controller payload")
    assert actual["carrierVoiceContext"]["key"] == key
    assert actual["voice"]["volume"] == volume
    # Check the actual state endpoint assembly, not only the helper.
    with patch.object(app, "scout_state", wraps=app.scout_state) as reads:
        response = app.controller_state()
        controller_reads = reads.call_count
    assert {field: response[field] for field in expected} == expected
    assert captured == state
    return actual, legacy_reads, controller_reads


with TemporaryDirectory() as tmp:
    store = hud.LocalStore(Path(tmp) / "state.json")
    with patch.object(threading.Thread, "start"), patch.multiple(
        hud.MongrelHudApp, _restore_scheduled_voice=lambda self: None,
        _refresh_voice_pack_status=lambda self: None, _ensure_voice_worker=lambda self: None,
    ):
        app = hud.MongrelHudApp(store, "<html></html>")
    store.data["voice"] = hud.normalized_voice_settings({"volume": 33})
    store.data["voiceProfiles"] = {
        "registry:local": hud.normalized_voice_settings({"volume": 51}),
    }
    base = {"sessionId": "fixture", "commander": "Fixture",
            "system": {"name": "Sol", "address": 42}, "status": {}}
    generic, generic_old, generic_total = verify(app, base, "generic", 33)
    owner = {"carrierId": "3700000001", "callsign": "AAA-111", "name": "Owner"}
    unregistered = {**base, "ownerCarrier": owner}
    actual, _, _ = verify(app, unregistered, "market:3700000001", 33)
    assert actual["carrierVoiceContext"]["commanderName"] == "Fixture"
    registry_owner = {"id": "owner", "marketId": owner["carrierId"],
                      "callsign": owner["callsign"], "name": "Owner", "ownershipType": "personal"}
    visitor = {"id": "visitor", "marketId": "3700000002", "name": "Visitor",
               "callsign": "BBB-222", "ownershipType": "squad",
               "metadata": {"test": ["detached"]}}
    local = {"id": "local", "marketId": "3700000003", "callsign": "CCC-333", "name": "Local"}
    registry = [registry_owner, visitor, local, deepcopy(visitor)]
    feed = {"carriers": registry, "carrierDialogue": {"visitor": {"voicePreferences": {
        "roles": {hud.VOICE_ROLE_ANNOUNCEMENT: {"voiceProvider": "system",
                  "voiceId": "fixture-visitor", "voiceName": "Visitor voice"}},
    }}}}
    owned = {**unregistered, "siteFeed": feed}
    actual, _, _ = verify(app, owned, "registry:owner", 33)
    assert actual["voiceProfiles"]["registry:local"]["volume"] == 51
    assert len(actual["voiceProfileOptions"]) == 3
    active = {**owned, "station": {"stationType": "FleetCarrier",
                                   "marketId": visitor["marketId"], "stationName": visitor["callsign"]}}
    actual, _, _ = verify(app, active, "registry:visitor", 75)
    assert actual["carrierVoiceContext"]["active"]
    assert actual["voice"]["roles"][hud.VOICE_ROLE_ANNOUNCEMENT]["voiceName"] == "Visitor voice"
    assert actual["voiceProfiles"]["registry:owner"]["volume"] == 33
    assert actual["voiceProfiles"]["registry:visitor"]["volume"] == 75
    assert actual["voiceProfiles"]["registry:local"]["volume"] == 51

    # An observation replacement mid-response cannot mix owners or registries.
    captured_a = app.scout_state()
    other = {**base, "ownerCarrier": {"carrierId": "3700000099", "callsign": "ZZZ-999", "name": "Other"}}
    set_observation(app, other)
    projection = app._controller_voice_fields(captured_a)
    assert projection == actual
    projection["carrierVoiceContext"]["metadata"]["test"].append("changed")
    assert projection["carrierProfiles"][1]["metadata"]["test"] == ["detached"]
    assert captured_a == active
    assert app.carrier_voice_context()["marketId"] == "3700000099"
    try:
        app.set_voice_settings({"carrierKey": "registry:visitor", "volume": 12})
    except ValueError as exc:
        assert str(exc) == "unknown_voice_carrier"
    else:
        raise AssertionError("A stale Controller observation authorized a PA change")
    assert app.scout_state() == other

    # Registry load bounded at existing 100 choices, with no extra full-state
    # copies from the PA projection, even with many profiles and dialogue rows.
    large = deepcopy(owned)
    large["siteFeed"]["carriers"] += [
        {"id": f"fixture-{i}", "marketId": str(3700010000+i), "name": f"Carrier {i}"}
        for i in range(105)
    ]
    result, large_old, large_total = verify(app, large, "registry:owner", 33)
    assert len(result["voiceProfileOptions"]) == 99  # one duplicate in first 100
    assert large_total <= generic_total + 5, (generic_total, large_total)
    print(f"Controller PA projection passed: generic previous PA reads={generic_old}; "
          f"large registry previous PA reads={large_old}; new PA reads=0; "
          f"whole Controller generic/large reads={generic_total}/{large_total}.")

# The remaining Controller display-only lookups may read only the fields they
# use, at the original lookup points. Selection, pending navigation and other
# command-capable helpers must still sample the ordinary complete observation.
import json
import time
from statistics import median

with TemporaryDirectory() as tmp:
    store = hud.LocalStore(Path(tmp) / "state.json")
    with patch.object(threading.Thread, "start"), patch.multiple(
        hud.MongrelHudApp, _restore_scheduled_voice=lambda self: None,
        _refresh_voice_pack_status=lambda self: None, _ensure_voice_worker=lambda self: None,
    ):
        app = hud.MongrelHudApp(store, "<html></html>")
    body = {"bodyName": "Sol 3 a", "latitude": 0, "longitude": 0,
            "planetRadius": 1000000, "heading": 0}
    observation = {"sessionId": "fixture", "commander": "Fixture",
                   "system": {"name": "Sol", "address": 42}, "status": body,
                   "ownerCarrier": {"carrierId": "3700000001"},
                   "journalSystem": {"system": "Sol", "address": 42,
                                     "timestamp": "2026-01-01T00:00:00Z",
                                     "controllingFaction": "Fixture faction"}}
    scope = hud.local_mining_scope(observation)
    deposit = {"id": 71, "scopeKey": scope["key"], "systemAddress": "42",
               "systemName": "Sol", "body": "Sol 3 a", "signal": 1,
               "latitude": 0.02, "longitude": 0.02, "commodity": "Gold",
               "rigs": 2, "storage": "local_only"}
    center = {**deposit, "id": 72, "latitude": 0.01, "longitude": 0.01}
    store.data["localMiningDeposits"] = [deposit]
    store.data["localMiningCenters"] = [center]
    store.data["bounty"] = {"unclaimed": 500,
                            "factions": {"commander": "fixture", "balances": {"fixture faction": 500}}}
    store.data["carrierLive"] = {"carrierId": "3700000001", "destinationSystem": "Fixture destination"}
    initial = deepcopy(store.data)

    def response(state, data, *, full=False):
        set_observation(app, state)
        store.data = deepcopy(data)
        # Fixed state and clock for exact response and store parity. Save is
        # intercepted only on this temporary fixture; mutations are compared.
        with patch.object(hud.time, "monotonic", return_value=10000), \
             patch.object(app, "scout_state", wraps=app.scout_state) as reads, \
             patch.object(store, "save") as saves, \
             patch.object(app, "_scout_display_fields", **(
                 {"side_effect": lambda *keys: app.scout_state()} if full
                 else {"wraps": app._scout_display_fields})) as projected:
            out = app.controller_state()
            count, narrow, writes = reads.call_count, projected.call_count, saves.call_count
        out.pop("controllerRevision")
        assert app.scout_state() == state
        return out, deepcopy(store.data), count, narrow, writes

    center_only = {**initial, "miningBrowserPendingNavigation": {
        "systemAddress": "42", "systemName": "Sol", "body": "Sol 3 a",
        "signal": 1, "center": center, "status": "queued"}}
    fixtures = [
        ("absent surfaceDisplay", observation, initial),
        ("explicit no surfaceDisplay", {**observation, "surfaceDisplay": None}, initial),
        ("retained ship and current Rhino", {
            **observation, "status": {"bodyName": "Sol 5"},
            "surfaceDisplay": body}, initial),
        ("mismatched system/body", {**observation, "system": {"name": "Other", "address": 43}}, initial),
        ("missing system and status", {"sessionId": "fixture"}, initial),
        ("queued center-only", observation, center_only),
        ("queued center awaiting arrival", {**observation, "status": {"bodyName": "Sol 5"}}, center_only),
        ("other owner", {**observation, "ownerCarrier": {"carrierId": "3700000002"}}, initial),
    ]
    for label, state, data in fixtures:
        old, old_store, old_reads, old_narrow, old_writes = response(state, data, full=True)
        new, new_store, new_reads, new_narrow, new_writes = response(state, data)
        assert new == old, (label, "display response changed")
        assert new_store == old_store and new_writes == old_writes, (label, "selection/write changed")
        assert old_narrow == new_narrow == 7 and old_reads - new_reads == 7, (label, old_reads, new_reads)
        if label == "queued center-only":
            assert new["activeCenter"]["id"] == 72 and new["activeSite"] is None
            assert new["miningBrowserNavigation"]["status"] == "active"
        if label == "queued center awaiting arrival":
            assert new["miningBrowserNavigation"]["status"] == "queued"
        if label == "explicit no surfaceDisplay":
            assert new["sites"] == [] and new["miningLocations"] == []
        if label == "retained ship and current Rhino":
            assert new["sites"][0]["id"] == 71 and new["activeSite"]["id"] == 71
        if label == "other owner":
            assert new["carrierLive"]["destinationSystem"] == ""
        if label == "absent surfaceDisplay":
            assert new["bounty"]["controllingFaction"]["unclaimed"] == 500

    # Fresh per-call sampling, with no cache or borrowed references.
    set_observation(app, observation)
    first = app._controller_mining_display_state()
    assert "surfaceDisplay" not in first
    first["status"]["bodyName"] = "Changed"
    assert app.scout_state()["status"]["bodyName"] == "Sol 3 a"
    set_observation(app, {**observation, "surfaceDisplay": None})
    assert app._controller_mining_display_state()["surfaceDisplay"] is None
    print("Controller display projection passed (7 full copies eliminated; 8 state scenarios, exact response/store/save parity).")

    # Optional repeatable timing exercise, deliberately synthetic. Not a CI
    # timing gate. The full-copy control uses the same code and same fresh
    # lookup points, but restores the old whole-snapshot copy cost.
    if "--benchmark-display" in sys.argv:
        def measure(state, full):
            set_observation(app, state)
            store.data = deepcopy(initial)
            with patch.object(store, "save"), patch.object(
                app, "_scout_display_fields", **(
                    {"side_effect": lambda *keys: app.scout_state()} if full
                    else {"wraps": app._scout_display_fields})):
                for _ in range(8):
                    app.controller_state()
                samples = []
                for _ in range(100):
                    start = time.perf_counter_ns()
                    app.controller_state()
                    samples.append((time.perf_counter_ns()-start)/1000000)
            return median(samples), sorted(samples)[94]
        for label, state in [
            ("small", observation),
            ("larger synthetic site/exploration feed", {
                **observation,
                "siteFeed": {"carriers": [{"id": str(i), "marketId": str(3700001000+i),
                                          "name": f"Fixture carrier {i}"} for i in range(100)]},
                "exploration": {"bodies": [{"bodyName": f"Fixture {i}", "bioSignals": 3,
                                             "materials": {"iron": 20, "nickel": 10}} for i in range(100)]},
            }),
        ]:
            old = measure(state, True)
            new = measure(state, False)
            print(f"{label}: {len(json.dumps(state))} byte snapshot; "
                  f"full median/p95={old[0]:.3f}/{old[1]:.3f} ms, "
                  f"projected median/p95={new[0]:.3f}/{new[1]:.3f} ms")
