"""Pure Overlay Studio configuration regression tests."""
import copy
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from studio_layout import *

def rejects(fn):
    try: fn()
    except (ValueError,TypeError): return
    raise AssertionError("invalid layout accepted")

base=defaults()
assert validate(base)==base and base["enabled"] is False
assert len(PANELS)==27 and PANELS["localIntel"] is None
assert all(not p["visible"] for rows in base["profiles"].values() for p in rows.values())
changed=replace_panel(base,"navigation","navigation",{"visible":True,"screen":"vertical",
    "x":.90,"y":.95,"width":.4,"height":.6,"scale":1.2,"appearance":"glass","motion":"off"})
assert not base["profiles"]["navigation"]["navigation"]["visible"]
assert not changed["profiles"]["combat"]["navigation"]["visible"]
assert changed["profiles"]["navigation"]["navigation"]["visible"]
screens={"wide":(0,0,5120,1400),"vertical":(-1080,-400,1080,1880)}
panel=changed["profiles"]["navigation"]["navigation"]
result=rectangle(panel,screens,"wide")
assert result=={"screen":"vertical","fallback":False,"rect":(-432,352,432,1128)}
fallback=rectangle(panel,{"wide":screens["wide"]},"wide")
assert fallback["fallback"] and fallback["screen"]=="wide"
x,y,w,h=fallback["rect"]
assert x>=0 and y>=0 and x+w<=5120 and y+h<=1400
small=rectangle(panel,{"tiny":(0,0,200,150)},"tiny")
assert small["rect"]==(0,0,200,150)
for changes in ({"scale":True},{"x":float("nan")},{"y":float("inf")},{"width":0},
    {"scale":2},{"appearance":"<script>"},{"motion":"fast"},{"screen":""},{"extra":1},
    {"visible":1}):
    rejects(lambda:replace_panel(base,"navigation","navigation",changes))
rejects(lambda:replace_panel(base,"unknown","navigation",{}))
rejects(lambda:validate({**base,"schema":True}))
rejects(lambda:validate({**base,"schema":2}))
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio"/"layout.json"
    assert load(path)==base
    assert save(path,changed)==changed and load(path)==changed
    before=path.read_bytes()
    rejects(lambda:save(path,{**changed,"enabled":1}))
    assert path.read_bytes()==before
    with patch("studio_layout.os.replace",side_effect=OSError("simulated failure")):
        try: save(path,base)
        except OSError: pass
        else: raise AssertionError("expected save failure")
    assert path.read_bytes()==before
    assert not list(path.parent.glob("*.tmp"))
    path.write_text('{"schema":2}',encoding="utf-8")
    before=path.read_bytes()
    rejects(lambda:load(path))
    assert path.read_bytes()==before
    path.write_bytes(b"x"*(MAX_BYTES+1))
    rejects(lambda:load(path))
print("Studio layout: 27 instruments, six isolated profiles, monitor fallback, validation and atomic save passed")

# QA-I: reject over-budget save without destroying the previous valid file.
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio.json"
    valid=defaults()
    for key in tuple(PANELS)[:UNIFIED_LIMIT]:
        valid=replace_panel(valid,"combat",key,{"visible":True})
    save(path,valid)
    invalid=replace_panel(valid,"combat",tuple(PANELS)[UNIFIED_LIMIT],{"visible":True})
    rejects(lambda:save(path,invalid))
    assert load(path)==valid
    assert len(visible_keys(valid,"combat"))==10
    # Verify the on-disk selection that a previous six-window build reads,
    # including Bounties when it resides outside the original budget.
    valid=replace_panel(valid,"combat",tuple(PANELS)[UNIFIED_LIMIT-1],{"visible":False})
    valid=replace_panel(valid,"combat","bounties",{"visible":True,"x":.35,"scale":1.2})
    valid=replace_panel(valid,"exploration","target",{"visible":True})
    save(path,valid)
    import json
    raw=json.loads(path.read_text())
    extension=json.loads(bounty_layout_path(path).read_text())
    original=tuple(k for k in LEGACY_KEYS if (extension["profiles"]["combat"] if k=="bounties" else raw["profiles"]["combat"][k])["visible"])
    assert len(original)==ROLLBACK_LIMIT
    assert load(path)==valid and len(visible_keys(load(path),"combat"))==UNIFIED_LIMIT
    assert load(path)["profiles"]["combat"]["bounties"]["x"]==.35
    # An older editor may move a window with the same visibility selection.
    raw["profiles"]["combat"]["navigation"]["x"]=.23
    path.write_text(json.dumps(raw),encoding="utf-8")
    assert len(visible_keys(load(path),"combat"))==UNIFIED_LIMIT
    # A changed old selection supersedes stale additional visibility.
    raw["profiles"]["combat"]["navigation"]["visible"]=False
    path.write_text(json.dumps(raw),encoding="utf-8")
    restored=load(path)
    assert len(visible_keys(restored,"combat"))==ROLLBACK_LIMIT-1
    assert restored["profiles"]["combat"]["bounties"]["x"]==.35
    assert restored["profiles"]["exploration"]["target"]["visible"]
    save(path,valid)
    extra=json.loads(extra_visibility_path(path).read_text())
    extra["profiles"]["combat"]["extra"].append("unknown")
    extra_visibility_path(path).write_text(json.dumps(extra),encoding="utf-8")
    rejects(lambda:load(path))
print("Ten-window layout and six-window rollback compatibility passed")

from studio_opacity import defaults as opacity_defaults,save as save_opacity,load as load_opacity,path_for
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio.json"
    old=defaults()
    for rows in old["profiles"].values():
        for k in ("bounties",*SURVEY_KEYS,*DISCOVERY_KEYS,*DISCOVERY_LOG_KEYS,*LOADOUT_KEYS,*PARITY_KEYS,*SURFACE_NAV_KEYS): rows.pop(k)
    path.write_text(json.dumps(old),encoding="utf-8")
    migrated=load(path)
    assert all(not rows["bounties"]["visible"] for rows in migrated["profiles"].values())
    next_layout=replace_panel(migrated,"combat","bounties",{"visible":True,"x":.38})
    save(path,next_layout)
    assert load(path)==next_layout
    assert all(set(rows)==set(LEGACY_KEYS)-{"bounties"} for rows in json.loads(path.read_text())["profiles"].values())
    opacity=opacity_defaults();opacity["combat"]["bounties"]=.45
    save_opacity(path,opacity)
    assert load_opacity(path)==opacity
    assert all(set(rows)==set(LEGACY_KEYS)-{"bounties"} for rows in json.loads(path_for(path).read_text())["profiles"].values())
    # A prior version may change an existing panel without disturbing bounties.
    raw=json.loads(path.read_text());raw["profiles"]["combat"]["own"]["x"]=.41
    path.write_text(json.dumps(raw),encoding="utf-8")
    assert load(path)["profiles"]["combat"]["own"]["x"]==.41 and load(path)["profiles"]["combat"]["bounties"]["x"]==.38
print("Bounty extension preserves rollback-compatible layout and opacity files")

# Explicit supported Windows overrides preserve the readable earlier disk format.
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio.json"
    target=replace_panel(base,"combat","target",{"motion":"on","visible":True})
    assert save(path,target)==target and load(path)==target
    disk=json.loads(path.read_text())
    assert disk["profiles"]["combat"]["target"]["motion"]=="system"
    assert set(disk["profiles"])=={"combat","surface","navigation","exploration"}
    assert all(rows["target"]["motion"]!="on" for rows in disk["profiles"].values())
    assert target_motion_path(path).is_file()
    from studio_runtime import placements
    target["enabled"]=True
    save(path,target)
    assert placements(path,"combat",["target"],{"wide":(0,0,1920,1080)},"wide")["target"]["motion"]=="on"
    # A rollback build may explicitly disable motion; that wins on upgrade.
    disk=json.loads(path.read_text())
    disk["profiles"]["combat"]["target"]["motion"]="off"
    path.write_text(json.dumps(disk))
    assert load(path)["profiles"]["combat"]["target"]["motion"]=="off"
    # Ship Status and Exploration Summary have explicit milestone previews;
    # they now support the same opt-in override. Other panels remain restricted.
    for key in ("own","explorationSummary"):
        configured=replace_panel(load(path),"combat",key,{"motion":"on","visible":True})
        assert save(path,configured)==configured and load(path)==configured
        assert placements(path,"combat",[key],{"wide":(0,0,1920,1080)},"wide")[key]["motion"]=="on"
    rejects(lambda:replace_panel(base,"combat","navigation",{"motion":"on"}))
    rejects(lambda:replace_panel(base,"combat","exobiology",{"motion":"on"}))
    saved=replace_panel(load(path),"combat","target",{"motion":"system"})
    save(path,saved)
    assert load(path)==saved
print("Target alert and milestone overrides are opt-in, profile-local, and rollback compatible")

# Both new instruments are independent, opt-in settings. Their sidecars
# must never make Build 80's base, bounty, transparency or six-window
# compatibility files unreadable.
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio.json"
    config=defaults();config["enabled"]=True
    for key in LEGACY_KEYS[:8]:
        config=replace_panel(config,"exploration",key,{"visible":True})
    for key in SURVEY_KEYS:
        config=replace_panel(config,"exploration",key,{"visible":True,"x":.73,"motion":"off"})
    save(path,config)
    assert load(path)==config and len(visible_keys(load(path),"exploration"))==10
    disk=json.loads(path.read_text())
    assert all(set(rows)==set(LEGACY_KEYS)-{"bounties"} for rows in disk["profiles"].values())
    ext=json.loads(extra_visibility_path(path).read_text())
    assert all(k in LEGACY_KEYS for row in ext["profiles"].values() for k in row["base"]+row["extra"])
    op=opacity_defaults();op["exploration"]["exobiology"]=.36;op["exploration"]["explorationSummary"]=.65
    save_opacity(path,op);assert load_opacity(path)==op
    assert all(set(rows)==set(LEGACY_KEYS)-{"bounties"} for rows in json.loads(path_for(path).read_text())["profiles"].values())
    # A rollback editor can move an existing window without losing either new panel.
    disk["profiles"]["exploration"]["navigation"]["x"]=.25
    path.write_text(json.dumps(disk))
    assert load(path)["profiles"]["exploration"]["exobiology"]["visible"]
    # Changing an old visibility selection supersedes stale new selections.
    disk["profiles"]["exploration"]["navigation"]["visible"]=False
    path.write_text(json.dumps(disk))
    restored=load(path)
    assert all(not restored["profiles"]["exploration"][k]["visible"] and restored["profiles"]["exploration"][k]["x"]==.73 for k in SURVEY_KEYS)
    assert load_opacity(path)==op
    save(path,config)
    bad=json.loads(survey_layout_path(path).read_text());bad["profiles"]["exploration"]["panels"]["exobiology"]["visible"]=1
    survey_layout_path(path).write_text(json.dumps(bad))
    rejects(lambda:load(path))
print("Survey instruments preserve Build 80 format, ten-window limit, profile-local placement, opacity and rollback edits")

# Build 82 can read every file it already understood and ignore the two
# new sidecars. Editing its visibility intentionally invalidates stale new
# selection on re-upgrade, but preserves geometry and opacity.
from studio_opacity import survey_opacity_path,discovery_opacity_path
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio.json"
    cfg=defaults()
    for key in BUILD82_KEYS[:6]+SURVEY_KEYS+DISCOVERY_KEYS:
        cfg=replace_panel(cfg,"exploration",key,{"visible":True,"x":.67})
    save(path,cfg)
    assert load(path)==cfg and len(visible_keys(cfg,"exploration"))==10
    assert all(set(r["panels"])==set(SURVEY_KEYS) for r in json.loads(survey_layout_path(path).read_text())["profiles"].values())
    assert all(set(r["panels"])==set(DISCOVERY_KEYS) for r in json.loads(discovery_layout_path(path).read_text())["profiles"].values())
    op=opacity_defaults();op["exploration"]["bodyIntelligence"]=.35;op["exploration"]["discoveryAlerts"]=.42
    save_opacity(path,op)
    assert load_opacity(path)==op
    assert set(json.loads(survey_opacity_path(path).read_text())["profiles"]["exploration"])==set(SURVEY_KEYS)
    old=json.loads(survey_layout_path(path).read_text())
    old["profiles"]["exploration"]["panels"]["exobiology"]["visible"]=False
    survey_layout_path(path).write_text(json.dumps(old))
    restored=load(path)
    assert all(not restored["profiles"]["exploration"][k]["visible"] and restored["profiles"]["exploration"][k]["x"]==.67 for k in DISCOVERY_KEYS)
    assert load_opacity(path)==op
    save(path,cfg)
    # Simulate deleting only the new files (Build 82 had none).
    discovery_layout_path(path).unlink();discovery_opacity_path(path).unlink()
    assert all(not load(path)["profiles"]["exploration"][k]["visible"] for k in DISCOVERY_KEYS)
    assert all(load_opacity(path)["exploration"][k]==1.0 for k in DISCOVERY_KEYS)
print("Build 82 rollback: added instruments remain opt-in; positions, opacity and ten-window cap preserved")

# Build 100 can read every existing file while the new log has an isolated sidecar.
from studio_opacity import discovery_log_opacity_path
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio.json"
    cfg=replace_panel(defaults(),"exploration","discoveryLog",{"visible":True,"x":.65})
    save(path,cfg)
    assert load(path)==cfg
    op=opacity_defaults();op["exploration"]["discoveryLog"]=.42
    save_opacity(path,op)
    assert load_opacity(path)==op
    assert "discoveryLog" not in json.loads(discovery_layout_path(path).read_text())["profiles"]["exploration"]["panels"]
    discovery_log_layout_path(path).unlink();discovery_log_opacity_path(path).unlink()
    assert not load(path)["profiles"]["exploration"]["discoveryLog"]["visible"]
    assert load_opacity(path)["exploration"]["discoveryLog"]==1
    assert defaults()["profiles"]["exploration"]["discoveryAlerts"]["width"]>defaults()["profiles"]["exploration"]["discoveryAlerts"]["height"]
print("Independent discovery log layout and opacity preserve Build 100 rollback settings")

with tempfile.TemporaryDirectory() as tmp:
    from studio_opacity import defaults as opacity_defaults, save as save_opacity, load as load_opacity
    from studio_activity import defaults as activity_defaults,save as save_activity,load as load_activity,path_for
    path=Path(tmp)/"studio.json"
    cfg=replace_panel(defaults(),"combat","targetLoadout",{"visible":True,"x":.61})
    save(path,cfg); assert load(path)==cfg
    assert "targetLoadout" not in path.read_text()
    op=opacity_defaults();op["combat"]["targetLoadout"]=.55
    save_opacity(path,op);assert load_opacity(path)==op
    activity=activity_defaults();activity["combat"]["targetLoadout"]="intelligent"
    save_activity(path,activity);assert load_activity(path)==activity
    assert "targetLoadout" not in path_for(path).read_text()
    loadout_layout_path(path).unlink();assert not load(path)["profiles"]["combat"]["targetLoadout"]["visible"]
print("Target Loadout layout, opacity, activity and rollback-safe opt-in passed")

# Build 147 continues to read the existing sidecars. All new selections
# are opt-in and independently retain configuration across a rollback.
from studio_opacity import parity_opacity_path
from studio_activity import parity_path
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"studio.json"
    cfg=defaults()
    for k in PARITY_KEYS:cfg=replace_panel(cfg,"surface",k,{"visible":True,"x":.32})
    save(path,cfg);assert load(path)==cfg
    op=opacity_defaults();activity=activity_defaults()
    for k in PARITY_KEYS:
        op["surface"][k]=.48;activity["surface"][k]="intelligent"
        assert k not in path.read_text()
    save_opacity(path,op);save_activity(path,activity)
    assert load_opacity(path)==op and load_activity(path)==activity
    assert all(not load(path)["profiles"]["combat"][k]["visible"] for k in PARITY_KEYS)
    for f in (parity_layout_path(path),parity_opacity_path(path),parity_path(path)):f.unlink()
    assert all(not load(path)["profiles"]["surface"][k]["visible"] and load_opacity(path)["surface"][k]==1 for k in PARITY_KEYS)
print("Utility windows: independent opt-in placement, activity/opacity and Build 147 rollback format passed")


# Independent all-profile surface instrument settings, previous-build
# exact layout keys, and interrupted multi-file transaction recovery.
import studio_library as library
import studio_opacity as opacity_module
import studio_activity as activity_module
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio.json"
    before=library.current(path)
    assert all(not v["surfaceNavigation"]["visible"] for v in before["layout"]["profiles"].values())
    after=library.bundle(before["layout"],before["opacity"],before["activity"])
    for profile in PROFILES:
        after["layout"]=replace_panel(after["layout"],profile,"surfaceNavigation",{"visible":True,"x":.56,"width":.21,"height":.27,"appearance":"glass","motion":"off"})
        after["opacity"][profile]["surfaceNavigation"]=.65
    after["layout"]=replace_panel(after["layout"],"surface","navigation",{"visible":True})
    after["layout"]=replace_panel(after["layout"],"surface","miningCompass",{"visible":True})
    library.commit(path,before,after)
    assert library.current(path)==after and library.transaction(path)["bundle"]==after
    assert set(visible_keys(after["layout"],"surface"))=={"surfaceNavigation","navigation","miningCompass"}
    for p in NEW_PROFILES:
        assert set(json.loads(new_profiles_path(path).read_text())["profiles"][p])==set(PRE_SURFACE_KEYS)
        assert set(json.loads(opacity_module.additional_path(path).read_text())["profiles"][p])==set(PRE_SURFACE_KEYS)
        assert set(json.loads(activity_module.additional_path(path).read_text())["profiles"][p])==set(PRE_SURFACE_KEYS)
    transaction=json.loads(library.transaction_path(path).read_text())
    assert all(set(rows)==set(PRE_SURFACE_KEYS) for rows in transaction["bundle"]["layout"]["profiles"].values())
    assert "surfaceNavigation" not in json.dumps(transaction)
    generation=transaction["id"]
    extra=json.loads(library.profile_transaction_path(path).read_text())["records"][generation]
    assert all(set(rows)==set(PRE_SURFACE_KEYS) for rows in extra["layout"].values())
    assert "surfaceNavigation" not in json.dumps(extra)
    # Simulate rollback edit to the preceding build's surface profile.
    previous=json.loads(path.read_text())
    previous["profiles"]["surface"]["navigation"]["visible"]=False
    path.write_text(json.dumps(previous))
    assert not load(path)["profiles"]["surface"]["surfaceNavigation"]["visible"]
    # Interrupted save keeps the last complete bundle, including this panel.
    library._write_transaction(path,after,pending=True)
    surface_navigation_path(path).unlink()
    assert library.current_with_status(path)==(after,True)
    assert library.recover(path)==after
    assert library.current(path)==after
    assert opacity_module.load(path)["onfoot"]["surfaceNavigation"]==.65
    assert not library.requires_recovery(path)
print("Surface Navigation: six-profile placement/opacity, three simultaneous selections, previous-build files and interrupted save recovery passed.")
