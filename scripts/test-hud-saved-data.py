"""Synthetic saved state and layout interruption tests; no real users or network."""
import json
import os
from pathlib import Path
import sys
import tempfile
import types
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.modules.setdefault("tkinter", types.ModuleType("tkinter"))
sys.path[:0]=[str(ROOT/"downloads/mongrel-hud"),str(ROOT/"experiments/overlay-renderer")]
import mongrel_hud as hud
import studio_layout as sl
import studio_opacity as so
import studio_activity as sa
import studio_library as library

def rejected(fn,reason=None):
    try:fn()
    except (OSError,ValueError,TypeError) as exc:
        if reason:assert reason in str(exc),exc
        return exc
    raise AssertionError("Unexpected operation succeeded")

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"state.json"
    first=hud.LocalStore(path)
    assert not path.exists() and not first.preferences_path.exists()
    first.data.update(profile="surface",notes="private local note",missionSystem="Example",
        controllerAuth={"tokenHashes":["a"*64]},personalMiningSync={"enabled":True,"pending":{"send":"DO-NOT-RESTORE"}},
        eventCursor={"sessionId":"old-session","seq":42},carrierPendingPlan={"route":"DO-NOT-RESTORE"},
        voiceSchedule=[{"pending":"DO-NOT-RESTORE"}])
    first.data["layout"]["panels"]["own"]["x"]=123
    first.data["voice"]["volume"]=42
    first.data["voiceProfiles"]={"carrier-test":{"volume":33,"pending":"DO-NOT-RESTORE"}}
    first.data["discoveryLogLimit"]="15"
    first.data["miningCompassMode"]="always"
    first.data["targetDirectorSettings"]={"mode":"biology","mappingCount":1,"bioCount":4,"bioSort":"distance","showCompleted":True}
    first.data["localMiningDeposits"]=[dict(id=1000000001,systemAddress="12345678901234567",
        systemName="Test",body="Test A 1",scopeKey="12345678901234567:test a 1",signal=1,
        latitude=12.3,longitude=-44.2,storage="local_only",updatedAt="2026-12-25T00:00:00Z",
        commodity="Gold",rigs=3,notes="Private mining site",archiveSyncState="queued")]
    first.save()
    ledger=first.mining_recovery.path.read_bytes()
    assert first.mining_recovery.status()["deposits"]==1
    backup=first.preferences_path.read_bytes()
    stamp=first.preferences_path.stat().st_mtime_ns
    assert b"DO-NOT-RESTORE" not in backup and b"controllerAuth" not in backup and b"old-session" not in backup
    assert b"private local note" in backup
    assert json.loads(backup)["preferences"]["voice"]["volume"]==42
    first.data["eventCursor"]["seq"]=43
    first.save()
    assert first.preferences_path.stat().st_mtime_ns==stamp
    valid=path.read_bytes()
    # Failure before activation preserves the previous exact state.
    with patch.object(hud.os,"replace",side_effect=OSError("interrupted")):
        first.data["notes"]="unsaved"
        rejected(first.save,"interrupted")
    assert path.read_bytes()==valid and first.preferences_path.read_bytes()==backup
    assert not list(path.parent.glob(".state.json-*.tmp"))
    # If the state has been changed/corrupted while running, don't overwrite
    # even with the old process's in-memory preferences or queues.
    damaged=b'{"private":"retained",'
    path.write_bytes(damaged)
    rejected(first.save,"changed")
    err=rejected(lambda:hud.LocalStore(path),"damaged")
    assert isinstance(err,hud.HudStateError)
    assert path.read_bytes()==damaged and first.preferences_path.read_bytes()==backup
    # Model the user explicitly confirming preference-only repair.
    recovered=hud.LocalStore.recover_preferences(err)
    assert recovered.data["profile"]=="surface"
    assert recovered.data["layout"]["panels"]["own"]["x"]==123
    assert recovered.data["voice"]["volume"]==42 and recovered.data["notes"]=="private local note"
    assert recovered.data["voiceProfiles"]["carrier-test"]["volume"]==33
    assert recovered.data["advancedVoiceImportV1"] is True
    assert recovered.data["discoveryLogLimit"]=="15" and recovered.data["miningCompassMode"]=="always"
    assert recovered.data["targetDirectorSettings"]["bioCount"]==4
    assert recovered.data["controllerAuth"]=={"tokenHashes":[]} and recovered.data["voiceSchedule"]==[]
    assert "personalMiningSync" not in recovered.data and "carrierPendingPlan" not in recovered.data
    assert recovered.data["eventCursor"]=={"sessionId":"","seq":0}
    assert recovered.mining_recovery.path.read_bytes()==ledger
    assert recovered.mining_recovery.status()["recoverableDeposits"]==1
    assert not recovered.data.get("localMiningDeposits")
    assert any(p.read_bytes()==damaged for p in path.parent.glob("state.json.damaged-*"))
    # Missing file with recovery evidence requires confirmation too.
    path.unlink()
    err=rejected(lambda:hud.LocalStore(path),"missing")
    assert not path.exists()
    recovered=hud.LocalStore.recover_preferences(err)
    assert recovered.data["profile"]=="surface" and not recovered.data["controllerAuth"]["tokenHashes"]
    # A backup write error cannot falsely undo the primary commit.
    real=hud._state_atomic_write
    def fail_backup(target,*args,**kwargs):
        if target==recovered.preferences_path:raise OSError("backup unavailable")
        return real(target,*args,**kwargs)
    with patch.object(hud,"_state_atomic_write",side_effect=fail_backup):
        recovered.data["notes"]="new committed preference"
        recovered.save()
        assert "backup unavailable" in recovered.storage_problem
        assert json.loads(path.read_bytes())["notes"]=="new committed preference"
    recovered.save()
    assert not recovered.storage_problem and b"new committed preference" in recovered.preferences_path.read_bytes()
    # Access denied is NOT corruption and may not trigger recovery/reset.
    with patch.object(Path,"read_bytes",side_effect=PermissionError("denied")):
        err=rejected(lambda:hud.LocalStore(path),"unreadable")
        rejected(lambda:hud.LocalStore.recover_preferences(err),"unreadable")
    # Changed since recovery prompt: do not replace a valid newly restored file.
    path.write_bytes(b"not json")
    err=rejected(lambda:hud.LocalStore(path),"damaged")
    path.write_bytes(valid)
    rejected(lambda:hud.LocalStore.recover_preferences(err),"changed")
    assert path.read_bytes()==valid

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"state.json"
    # No preexisting backup on first upgraded launch: preserve exact bytes
    # and refuse to start defaults even if preference-only repair is unavailable.
    for bad in (b"not json",b"[]",b'{"layout":[]}',b'{"notes":"a","notes":"b"}'):
        path.write_bytes(bad)
        err=rejected(lambda:hud.LocalStore(path),"damaged")
        rejected(lambda:hud.LocalStore.recover_preferences(err))
        assert path.read_bytes()==bad
        assert not list(path.parent.glob("*preferences-recovery.json"))
    path.unlink()
    path.with_suffix(".tmp").write_bytes(b"incomplete prior write")
    rejected(lambda:hud.LocalStore(path),"missing")
    assert not path.exists()
print("HUD saved state: first launch, backup allowlist, no event-only rewrite, interrupted activation, external corruption, explicit recovery without authority, missing/unreadable state and backup failure passed")

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"studio.json"
    base=sl.replace_panel(sl.defaults(),"surface","miningCompass",{"visible":True,"x":.27})
    base["enabled"]=True
    sl.save(path,base)
    before=library.current(path)
    original={p:p.read_bytes() for p in library.companion_paths(path) if p.exists()}
    library.protect_existing(path)
    assert not library.requires_recovery(path)
    assert all(p.read_bytes()==v for p,v in original.items()) and library.current(path)==before
    # Existing optional companion absence at migration is not treated as loss.
    assert not so.path_for(path).exists()
    after=library.bundle(sl.replace_panel(base,"surface","miningCompass",{"x":.57}),
                         so.defaults(),sa.defaults())
    after["opacity"]["surface"]["miningCompass"]=.55
    after["activity"]["surface"]["miningCompass"]="intelligent"
    def interrupted(*args,**kwargs):
        # Layout companion writes already occurred; readers must still get
        # the whole prior generation, not old opacity and new coordinates.
        assert sl.load(path)==after["layout"]
        assert library.current(path)==before
        raise OSError("simulated interrupted opacity")
    with patch.object(so,"save",side_effect=interrupted):
        rejected(lambda:library.commit(path,before,after),"interrupted opacity")
    assert library.requires_recovery(path) and library.current(path)==before
    rejected(lambda:library.commit(path,before,after),"Interrupted")
    partial=path.read_bytes()
    assert library.recover(path)==before and not library.requires_recovery(path)
    assert library.current(path)==before
    assert any(p.read_bytes()==partial for p in library.library_dir(path).glob("retained/*/studio.json"))
    # Full commit publishes a single generation; rollbacks still read the
    # original compatible companion formats with no transaction support.
    assert library.commit(path,before,after)==after
    assert library.current(path)==after and sl.load(path)==after["layout"]
    assert so.load(path)==after["opacity"] and sa.load(path)==after["activity"]
    # A valid older editor's later changes aren't overwritten by the snapshot.
    older=sl.replace_panel(after["layout"],"surface","miningCompass",{"x":.11})
    sl.save(path,older)
    assert library.current(path)["layout"]==older
    corrupt=so.path_for(path)
    corrupt.write_bytes(b"invalid opacity")
    assert library.requires_recovery(path)
    rejected(lambda:library.current(path))
    assert library.recover(path)==after and library.current(path)==after
    assert any(p.read_bytes()==b"invalid opacity" for p in library.library_dir(path).glob("retained/*/studio-opacity.json"))
    # Missing companion that was present in the previous complete save.
    sa.path_for(path).unlink()
    assert library.requires_recovery(path)
    library.recover(path)
    assert library.current(path)==after
    # Completed write racing a multi-file read is retried, not published mixed.
    next_value=library.bundle(sl.replace_panel(after["layout"],"surface","miningCompass",{"x":.32}),so.defaults(),sa.defaults())
    original_load=sl.load
    ran=[False]
    def race(p):
        old=original_load(p)
        if not ran[0]:
            ran[0]=True
            library.commit(path,after,next_value)
        return old
    with patch.object(sl,"load",side_effect=race):
        assert library.current(path)==next_value

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"studio.json"
    base=sl.defaults();sl.save(path,base)
    before=library.current(path);library.backup(path,before)
    path.unlink()
    rejected(lambda:library.current(path),"missing")
    assert library.requires_recovery(path)
    assert library.recover(path)==before
    assert library.current(path)==before
    # Damaged transaction metadata itself is retained and never auto-reset.
    library.transaction_path(path).write_bytes(b"bad transaction")
    assert library.requires_recovery(path)
    assert library.recover(path)==before
    assert any(p.read_bytes()==b"bad transaction" for p in library.library_dir(path).glob("retained/*/studio-layout-transaction.json"))
print("Studio saved layouts: migration checkpoint, interrupted companion save, previous-generation read, explicit retained recovery, rollback compatibility, older editor, missing/corrupt companion, racing read and history recovery passed")


# Six-profile upgrade/rollback: old readers must still see four profiles in
# every shared companion and in the original transaction marker. New profile
# data, including pending recovery, lives independently.
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"studio.json"
    old=sl.defaults()
    old["profiles"]["surface"]["miningCompass"].update(visible=True,x=.31)
    historical={**old,"profiles":{p:old["profiles"][p] for p in sl.LEGACY_PROFILES}}
    path.write_text(json.dumps(historical),encoding="utf-8")
    before=library.current(path)
    assert before["layout"]["profiles"]["surface"]["miningCompass"]["x"]==.31
    assert not any(row["visible"] for p in sl.NEW_PROFILES for row in before["layout"]["profiles"][p].values())
    after=library.copy_profile(before,"surface","ax")
    after["layout"]["profiles"]["onfoot"]["mission"].update(visible=True,x=.51)
    after["activity"]["ax"]["miningCompass"]="intelligent"
    after["opacity"]["onfoot"]["mission"]=.66
    library.commit(path,before,after)
    assert library.current(path)==after
    for file in library.legacy_companion_paths(path):
        if file.exists():
            document=json.loads(file.read_text())
            assert set(document["profiles"])<=set(sl.LEGACY_PROFILES),(file,document.keys())
    marker=json.loads(library.transaction_path(path).read_text())
    assert set(marker["bundle"]["layout"]["profiles"])==set(sl.LEGACY_PROFILES)
    assert set(marker["bundle"]["opacity"])==set(sl.LEGACY_PROFILES)
    assert set(marker["bundle"]["activity"])==set(sl.LEGACY_PROFILES)
    assert not set(marker["present"]) & {p.name for p in library.profile_companion_paths(path)}
    # Simulate a previous build changing the legacy file and marking its
    # independently committed transaction; keep AX/on-foot companion bytes.
    document=json.loads(path.read_text())
    document["profiles"]["surface"]["miningCompass"]["x"]=.42
    path.write_text(json.dumps(document))
    marker["id"]="d"*32
    library.transaction_path(path).write_text(json.dumps(marker))
    changed=library.current(path)
    assert changed["layout"]["profiles"]["surface"]["miningCompass"]["x"]==.42
    for p in sl.NEW_PROFILES:
        assert changed["layout"]["profiles"][p]==after["layout"]["profiles"][p]
    assert changed["activity"]["ax"]==after["activity"]["ax"]
    assert changed["opacity"]["onfoot"]==after["opacity"]["onfoot"]
    # Interruption after the new profile layout writes, before opacity save.
    next_value=library.copy_profile(changed,"ax","onfoot")
    with patch.object(so,"save",side_effect=OSError("profile companion interruption")):
        rejected(lambda:library.commit(path,changed,next_value),"profile companion interruption")
    assert library.current(path)==changed and library.requires_recovery(path)
    assert library.recover(path)==changed and library.current(path)==changed
    sl.new_profiles_path(path).unlink()
    assert library.requires_recovery(path)
    assert library.recover(path)==changed
print("AX/on-foot layout migration, unchanged legacy formats, downgrade edits, separate recovery and missing companion protection passed")
