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
