"""Pure-data checks for the owner's source-only builder."""
from pathlib import Path
import sys
import tempfile

from build_local_overlay_candidate import LAB, starter_layout
sys.path.insert(0, str(LAB))
from studio_layout import load, save, validate_runtime_profiles, visible_keys

layout = starter_layout()
assert layout["enabled"] is True
assert validate_runtime_profiles(layout) == layout
for profile, instrument in (
    ("combat", "own"), ("navigation", "navigation"),
    ("surface", "miningCompass"), ("exploration", "dss"),
):
    assert set(visible_keys(layout, profile)) == {"logistics", instrument}
    left = layout["profiles"][profile][instrument]
    right = layout["profiles"][profile]["logistics"]
    assert left["x"] + left["width"] <= right["x"]
    assert right["x"] + right["width"] <= 1
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)/"studio-layout.json"
    save(path, layout)
    assert load(path) == layout
print("Owner starter layout validated and round-tripped")


# Advanced reuses the installed Stable voice runtime without copying it, and
# imports missing voice preferences without modifying Stable or replaying cues.
sys.path.insert(0,str(LAB.parents[1]/"downloads"/"mongrel-hud"))
import json
import mongrel_hud as hud
from hud_candidate import CandidateHud,import_stable_voice_settings
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    stable=root/"MongrelHUD"
    pack=stable/"voices"/"kokoro"
    pack.mkdir(parents=True)
    (pack/"espeak-ng-data").mkdir()
    for name in ("sherpa-onnx-offline-tts.exe","model.onnx","voices.bin","tokens.txt","lexicon-us-en.txt"):
        (pack/name).write_bytes(b"fixture")
    configured=hud.default_voice_settings()
    configured["volume"]=40
    old={"voice":configured,"voiceProfiles":{"registry:pneuma":configured,
        "registry:canine":configured},"voiceSchedule":["do not replay"],"notes":"do not import"}
    (stable/"state.json").write_text(json.dumps(old))
    original=(stable/"state.json").read_bytes()
    store=hud.LocalStore(root/"MongrelHUD-Candidate"/"state.json")
    custom=hud.default_voice_settings()
    custom["volume"]=90
    store.data["voiceProfiles"]={"registry:canine":custom}
    import_stable_voice_settings(store)
    assert store.data["voice"]["volume"]==40
    assert store.data["voiceProfiles"]["registry:pneuma"]["volume"]==40
    assert store.data["voiceProfiles"]["registry:canine"]["volume"]==90
    assert store.data["voiceSchedule"]==[] and store.data["notes"]==""
    store.data["voice"]["volume"]=60
    import_stable_voice_settings(store)
    assert store.data["voice"]["volume"]==60
    app=CandidateHud.__new__(CandidateHud)
    app.store=store
    assert app._kokoro_paths()["exe"].parent==pack
    assert app._kokoro_voice_catalog()
    store.data["advancedKokoroReuseDisabled"]=True
    assert app._kokoro_paths() is None
    assert (stable/"state.json").read_bytes()==original
    assert (pack/"model.onnx").is_file()
print("Advanced stable voice pack reuse, profile isolation and migration passed")

# Verify issuer accounting against production methods.
import runpy
runpy.run_path(str(LAB.parents[1]/"scripts/test-hud-bounty-factions.py"))

from unittest.mock import patch
import http.client
receipt_app=CandidateHud.__new__(CandidateHud)
state={"sessionId":"a"*32,"supportedCapabilities":["hudStateReceipt"]}
with patch("hud_candidate.http.client.HTTPConnection") as conn,patch("hud_candidate.time.monotonic",return_value=10) as clock:
    receipt_app.confirm_scout_receipt({"sessionId":"a"*32})
    receipt_app.confirm_scout_receipt({**state,"sessionId":"invalid"})
    conn.assert_not_called()
    receipt_app.confirm_scout_receipt(state)
    conn.assert_called_once_with("127.0.0.1",43857,timeout=0.25)
    conn.return_value.request.assert_called_once_with("GET","/v1/state-receipt",headers={"X-Mongrel-HUD-Session":"a"*32})
    conn.return_value.close.assert_called_once()
    receipt_app.confirm_scout_receipt(state)
    conn.assert_called_once()
    clock.return_value=14
    conn.return_value.getresponse.side_effect=http.client.HTTPException("unavailable")
    receipt_app.confirm_scout_receipt(state)
    assert conn.call_count==2 and conn.return_value.close.call_count==2
    clock.return_value=14.1
    receipt_app.confirm_scout_receipt({**state,"sessionId":"b"*32})
    assert conn.call_count==3
with patch.object(receipt_app,"confirm_scout_receipt") as receipt,patch.object(hud.MongrelHudApp,"poll_scout_events") as events:
    receipt_app.poll_scout_events(state)
    receipt.assert_called_once_with(state)
    events.assert_called_once_with(state)
print("Advanced HUD receipt is capability-gated, rate-bounded and independent of event recovery")
