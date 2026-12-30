"""Single-source cross-mode preview: selected panels, bounded transport and actual windows."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from queue import Queue,Empty
from threading import Thread,RLock
from types import SimpleNamespace
from copy import deepcopy
import json,subprocess,sys,time,tempfile,io,os,shutil
root=Path(__file__).resolve().parents[1]
lab=root/"experiments/overlay-renderer"
sys.path.insert(0,str(lab))
from frame_transport import encode,decode,OFFLINE,LatestFrame,RendererFrameReader,read_stream,UNIFIED_MAX_BYTES,MAX_BYTES,PAUSED
from host import fixtures
from live_navigation_bridge import capture_panels
from studio_layout import defaults,replace_panel,save,PANELS,UNIFIED_LIMIT,bounty_layout_path
from studio_runtime import selected_keys
from studio_supervisor import StudioSupervisor

nav=fixtures()[0][0]
name=nav["currentSystem"]
now=datetime.now(timezone.utc)
stamp=(now-timedelta(seconds=1)).isoformat()
state={"system":{"name":name,"address":"123","starPos":[0,0,0]},
       "siteFeedStatus":{"ok":True},"siteFeed":{"generatedAt":stamp,"scout":{
       "summary":{"available":2,"claimed":1,"priority":1},"jobs":[
       {"system":"Near","coords":[3,4,0],"rewardMillions":4,"status":"open"},
       {"system":"Far","coords":[10,0,0],"rewardMillions":8,"status":"priority","claimMine":True}]},
       "alerts":[{"type":"faction","title":"Critical warning","severity":"critical","acknowledged":False},
                 {"type":"orders","title":"Order revised","severity":"info","acknowledged":False}]},
       "journalSystem":{"system":name,"address":"123","timestamp":stamp,"securityLocalized":"High",
       "governmentLocalized":"Democracy","population":0,"factions":[{"name":"Faction","influence":42.5}]}}
own={"name":"Triad","type":"Corsair","shieldsUp":True,"fuelCapacity":16}
status={"pips":[2.5,1.5,2],"cargo":20,"fuelMain":10}
state["target"]={"locked":True,"timestamp":stamp,"pilotName":"Synthetic contact","ship":"Chieftain",
                 "scanStage":3,"legalStatus":"Wanted","bounty":186000}
state["cargo"]={"vessel":"Ship","updatedAt":stamp,"used":20,"capacity":100,"free":80,"limpets":0,
                "items":[{"name":"Platinum","count":20,"missionCount":0}],"stolenItems":[],"missionNeeds":[]}
bounties={"unclaimed":5321000,"runEarned":3210000,"runKills":12,"last":186000,
          "controllingFaction":{"name":"Example faction","unclaimed":2810000,"runEarned":1320000,"partial":False}}
# Ten representative instruments spanning live own ship, combat, cargo,
# bounties, navigation and squadron intelligence, from the same stream.
keys=("navigation","own","target","cargo","scoutBoard","scoutNearby","localIntel","factionAlerts","orderAlerts","bounties")
assert len(keys)==UNIFIED_LIMIT
layout={"masterVisible":True,"panels":{k:{"visible":True,"profiles":["combat"]} for k in ("own","target","cargo","scoutboard","scoutnearby","alerts","orderalerts","bounties")}}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),
    layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
    last_scout_success_monotonic=time.monotonic(),target_scan_status={},
    own_ship_display=lambda s:(own,status,""),bounty_ledger=lambda s:dict(bounties))
frame=capture_panels(app,None,selected=keys)
assert all(k in frame for k in keys[1:])
assert not any(k in frame for k in ("carrier","mining","survey","miningSession","mission","trade"))
assert decode(encode(frame,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==frame
# AX window adapts only in the AX profile, independent of a target lock.
ax_source={**state,"source":"standalone-scout-hud-compatibility","supportedCapabilities":["axEquipment","combatTarget"],
    "ship":{"shipId":88,"name":"AX test ship","type":"Chieftain"},"target":None,
    "axEquipment":{"shipId":88,"shipName":"AX test ship","shipType":"Chieftain","observedAt":stamp,
        "groups":{"offense":[{"name":"Guardian Gauss Cannon","count":2}],"defense":[],"special":[]}}}
original_state=app.snapshot.data;app.snapshot.data=ax_source
ax_frame=capture_panels(app,None,selected=("targetLoadout",),profile="ax")
assert ax_frame["targetLoadout"]["mode"]=="AX" and ax_frame["targetLoadout"]["state"]=="FITTED"
assert ax_frame["targetLoadout"]["groups"]["offense"]==[{"name":"Guardian Gauss Cannon","count":2}]
assert decode(encode(ax_frame,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==ax_frame
assert "targetLoadout" not in capture_panels(app,None,selected=("targetLoadout",),profile="combat")
app.snapshot.data={**ax_source,"axEquipment":None}
waiting=capture_panels(app,None,selected=("targetLoadout",),profile="ax")
assert waiting["targetLoadout"]["state"]=="WAITING" and waiting["targetLoadout"]["mode"]=="AX"
assert decode(encode(waiting,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==waiting
app.snapshot.data=original_state


# Switch the actual HUD capture to the standalone on-foot observation.
# The same selected own window and transport carry personal vitals without
# touching the other selected instruments or the saved profile.
foot_status={"association":"current_journal_session","timestamp":datetime.now(timezone.utc).isoformat(),
    "systemAddress":"123","flags":0,"flags2":1|(1<<4)|(1<<6),"onFoot":True,
    "onFootStatus":{"health":.84,"oxygen":.42,"selectedWeapon":"TK Aphelion"}}
app.snapshot.data={**state,"source":"standalone-scout-hud-compatibility","status":foot_status}
captured_foot=capture_panels(app,None,selected=("own",))
assert captured_foot["own"]["foot"]["health"]==.84 and captured_foot["own"]["foot"]["oxygen"]==.42
assert captured_foot["presentationPanels"]==["own"] and captured_foot["own"]["ship"]=={}
assert decode(encode(captured_foot,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==captured_foot
foot_loadout={"name":"Settlement operations","observedAt":stamp,
    "suit":{"slot":"Suit","name":"Dominator Suit","grade":3,"mods":["Improved radar"]},
    "weapons":[{"slot":"Primary 1","name":"TK Aphelion","grade":3,"mods":None},
               {"slot":"Secondary","name":"Karma P-15","grade":1,"mods":[]}]}
foot_source={**app.snapshot.data,"supportedCapabilities":["footEquipment"],"footEquipment":foot_loadout,"target":None}
app.snapshot.data=foot_source
foot_packet=capture_panels(app,None,selected=("targetLoadout",),profile="onfoot")
foot_equipment=foot_packet["targetLoadout"]
assert foot_equipment["mode"]=="FOOT" and foot_equipment["state"]=="FITTED"
assert foot_equipment["suit"]==foot_loadout["suit"] and foot_equipment["weapons"]==foot_loadout["weapons"]
assert decode(encode(foot_packet,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==foot_packet
for changed in ({"onFoot":False},{"flags":1<<26},{"timestamp":(now-timedelta(seconds=31)).isoformat()},{"systemAddress":"456"}):
    app.snapshot.data={**foot_source,"status":{**foot_status,**changed}}
    assert capture_panels(app,None,selected=("targetLoadout",),profile="onfoot")["targetLoadout"]["state"]=="WAITING"
app.snapshot.data={**foot_source,"supportedCapabilities":[]}
assert capture_panels(app,None,selected=("targetLoadout",),profile="onfoot")["targetLoadout"]["state"]=="WAITING"
from combat_frame import sanitize_loadout
for invalid in ({**foot_equipment,"suit":{**foot_equipment["suit"],"grade":True}},
                {**foot_equipment,"weapons":[foot_equipment["weapons"][0]]*2},
                {**foot_equipment,"suit":{**foot_equipment["suit"],"mods":["a","b","c"]}}):
    assert sanitize_loadout(invalid,True) is None
assert sanitize_loadout(foot_equipment,False) is None
# The same cargo placement becomes independent on-foot backpack data only
# in the On-foot profile. None of the retained ship hold crosses that frame.
from backpack_frame import sanitize_backpack
from qt_live_backpack import projection as backpack_projection
backpack_source={"observedAt":stamp,"totals":[
    {"category":"asset","count":5,"missionCount":0},{"category":"good","count":2,"missionCount":1},
    {"category":"data","count":0,"missionCount":0},{"category":"consumable","count":3,"missionCount":0}],
    "items":[{"category":"good","name":"Building Schematic","count":2,"missionCount":1},
             {"category":"asset","name":"Graphene","count":5,"missionCount":0},
             {"category":"consumable","name":"Energy Cell","count":3,"missionCount":0}],"itemsOmitted":0}
backpack_live={**foot_source,"supportedCapabilities":["footEquipment","footBackpack"],"footBackpack":backpack_source}
app.snapshot.data=backpack_live
backpack_packet=capture_panels(app,None,selected=("cargo","targetLoadout"),profile="onfoot")
backpack=backpack_packet["cargo"]
assert backpack=={"mode":"FOOT","state":"OBSERVED",**backpack_source},backpack
assert "used" not in backpack and "capacity" not in backpack
assert decode(encode(backpack_packet,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==backpack_packet
assert capture_panels(app,None,selected=("cargo",),profile="surface")["cargo"]==frame["cargo"]
assert "cargo" not in capture_panels(app,None,selected=("targetLoadout",),profile="onfoot")
for changed in ({"onFoot":False},{"flags":1<<26},{"timestamp":(now-timedelta(seconds=31)).isoformat()},{"systemAddress":"456"}):
    app.snapshot.data={**backpack_live,"status":{**foot_status,**changed}}
    assert capture_panels(app,None,selected=("cargo",),profile="onfoot")["cargo"]=={"mode":"FOOT","state":"WAITING"}
for bad in ({"supportedCapabilities":[]},{"footBackpack":None},{"footBackpack":{**backpack_source,"observedAt":(now+timedelta(seconds=10)).isoformat()}}):
    app.snapshot.data={**backpack_live,**bad}
    assert capture_panels(app,None,selected=("cargo",),profile="onfoot")["cargo"]["state"]=="WAITING"
for bad in ({**backpack,"totals":backpack["totals"][:-1]},
            {**backpack,"itemsOmitted":1},
            {**backpack,"items":[{**backpack["items"][0],"missionCount":True},*backpack["items"][1:]]},
            {**backpack,"items":[{**backpack["items"][0],"missionCount":0},*backpack["items"][1:]]},
            {**backpack,"items":backpack["items"][:-1]}):
    assert sanitize_backpack(bad,True) is None
assert sanitize_backpack(backpack,False) is None
assert not backpack_projection(OFFLINE)["connected"]
assert not backpack_projection({"connected":True,"cargo":frame["cargo"]})["connected"]
empty_backpack={**backpack,"totals":[{**r,"count":0,"missionCount":0} for r in backpack["totals"]],"items":[]}
assert sanitize_backpack(empty_backpack,True)==empty_backpack
from foot_mission_frame import sanitize_foot_missions
from qt_live_foot_missions import display_rows
mission_source={"state":"OBSERVED","currentSystem":name,"observedAt":stamp,"fullBoard":True,"activeCount":2,"otherCount":1,"rowsOmitted":0,"backpackObservedAt":stamp,
    "rows":[{"name":"Recover specimen","destinationSystem":name,"destinationSettlement":"Research Settlement","target":"Encoded records","expiry":(now+timedelta(minutes=90)).isoformat(),"taggedCarried":1},
            {"name":"Restore power","destinationSystem":"Other","expiry":(now-timedelta(minutes=1)).isoformat(),"taggedCarried":0}]}
mission_live={**backpack_live,"supportedCapabilities":[*backpack_live["supportedCapabilities"],"footMissions"],"footMissions":mission_source}
app.snapshot.data=mission_live
mission_packet=capture_panels(app,None,selected=("mission",),profile="onfoot")
foot_missions=mission_packet["mission"]
assert foot_missions["rows"][0]["local"] and foot_missions["rows"][0]["taggedCarried"]==1
assert foot_missions["rows"][1]["deadlinePassed"] and not foot_missions["rows"][1]["local"]
assert decode(encode(mission_packet,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==mission_packet
app.mission_system_filter=lambda:"all"
assert capture_panels(app,None,selected=("mission",),profile="combat").get("mission",{}).get("mode")!="FOOT"
app.snapshot.data={**mission_live,"status":{**foot_status,"onFoot":False}}
assert "taggedCarried" not in capture_panels(app,None,selected=("mission",),profile="onfoot")["mission"]["rows"][0]
for bad in ({"currentSystem":"Other"},{"activeCount":9},{"observedAt":(now+timedelta(minutes=2)).isoformat()}):
    app.snapshot.data={**mission_live,"footMissions":{**mission_source,**bad}}
    assert capture_panels(app,None,selected=("mission",),profile="onfoot")["mission"]["state"]=="WAITING"
assert sanitize_foot_missions(foot_missions,False) is None
app.snapshot.data=state
assert capture_panels(app,None,selected=("own",))["own"]==frame["own"]

# Real SRV transfer shape: the main ship manifest is absent, while the
# independently qualified display records a lower bound or complete hold.
# Keep both flags through the producer, sanitizer and receiver, and verify
# the renderer's own DOM acknowledgement contract before launching Qt.
from cargo_mining_frame import cargo_mining_frame
from qt_live_cargo_mining import expected as cargo_expected
transfer_variants=[]
for partial in (True,False):
    known={"vessel":"Ship","updatedAt":stamp,"used":135,
           "capacity":None if partial else 200,"free":None if partial else 65,
           "limpets":None if partial else 0,
           "items":[{"key":"monazite","name":"monazite","count":135}],
           "partial":partial,"transferTracked":True}
    cargo=cargo_mining_frame({**state,"cargo":None,"cargoDisplay":known},connected=True,age=0,now=now)["cargo"]
    transfer={**frame,"cargo":cargo}
    assert decode(encode(transfer,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==transfer
    expected={"cargoState":"KNOWN SHIP CARGO" if partial else "TRANSFER TRACKED",
              "hold":"≥ 135 t" if partial else "135 / 200 t",
              "free":"—" if partial else "65 t","limpets":"—" if partial else "0 t"}
    assert cargo_expected(transfer,"cargo")==expected, (cargo_expected(transfer,"cargo"),expected)
    transfer_variants.append((cargo,expected))
# Cross-session retained hold deliberately carries no mission readiness.
retained={**known,"lastObserved":True,"missionNeeds":[{"name":"Platinum","remaining":20,"inHold":20}]}
retained.pop("transferTracked",None)
cargo=cargo_mining_frame({**state,"cargo":None,"cargoDisplay":retained},connected=True,age=0,now=now)["cargo"]
assert cargo["lastObserved"] and not cargo["partial"] and "missionNeeds" not in cargo
assert decode(encode({**frame,"cargo":cargo},UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)["cargo"]==cargo
expected={"cargoState":"LAST KNOWN HOLD","hold":"135 / 200 t","free":"65 t","limpets":"0 t"}
assert cargo_expected({"cargo":cargo},"cargo")==expected
transfer_variants.append((cargo,expected))
layout["panels"]["alerts"]["visible"]=False
assert "factionAlerts" in capture_panels(app,None,selected=keys)
assert "factionAlerts" not in capture_panels(app,None,alerts=True)
assert "factionAlerts" not in capture_panels(app,None,selected=tuple(k for k in keys if k!="factionAlerts"))
layout["panels"]["alerts"]["visible"]=True
app.target_scan_status={"phase":"capturing"}
assert capture_panels(app,None,selected=keys)==OFFLINE
app.target_scan_status={}
# Wider transport must be explicit and still fail closed.
box=LatestFrame(limit=UNIFIED_MAX_BYTES)
wire=encode(frame,UNIFIED_MAX_BYTES)
from unittest.mock import patch
with patch("frame_transport.decode",wraps=decode) as validate:
    for _ in range(32):
        assert box.push(wire) and box.current()==frame
    assert validate.call_count==1
# The actual ten-panel renderer uses one read-only snapshot for all
# instrument projections, callbacks and heartbeats.
reader=RendererFrameReader(box)
with patch("frame_transport.json.loads",wraps=json.loads) as loads:
    snapshot=reader.current()
    for _ in range(32):
        assert reader.current() is snapshot
    assert loads.call_count==1
assert snapshot==frame and json.dumps(snapshot)==json.dumps(frame)
from takeover_evidence import proof_for,nav_projection
payload={**nav,**{k:frame[k] for k in keys[1:]}}
assert box.push(encode(payload,UNIFIED_MAX_BYTES))
snapshot=reader.current()
assert proof_for(nav_projection(snapshot))==proof_for(payload)
assert not box.push(b"x"*(UNIFIED_MAX_BYTES+2)) and box.current()==OFFLINE
assert reader.current()==OFFLINE
read_stream(io.BytesIO(encode(frame,UNIFIED_MAX_BYTES)),box)
assert box.closed

# Compare exactly the ten loaded panels against the old all-panel 10Hz
# dispatch count using real sanitized immutable receiver snapshots. Only a
# faction-alert title changes; unrelated panels must not be reprojected.
from render_dispatch import RenderDispatch,PANEL_INPUTS,inputs,settled
from frame_transport import MAX_AGE
assert set(PANEL_INPUTS)==set(PANELS)
clock=[100.]
mailbox=LatestFrame(limit=UNIFIED_MAX_BYTES,clock=lambda:clock[0])
view=RendererFrameReader(mailbox)
dispatch=RenderDispatch(diagnostic=True)
panels={key:SimpleNamespace(loaded=True,pending=False,last=True,alert_pending=False) for key in keys}
def visit(key,current):
    return dispatch.visit(key,current,lambda f:None,lambda:settled(panels[key]))
for tick in range(100):
    clock[0]=100.+tick/10
    if tick%8==0:
        changed={**payload["factionAlerts"],"alerts":[{**payload["factionAlerts"]["alerts"][0],"title":f"Synthetic change {tick}"}]}
        assert mailbox.push(encode({**payload,"factionAlerts":changed},UNIFIED_MAX_BYTES))
    current=view.current()
    for key in keys: visit(key,current)
counts=dispatch.summary()
assert counts["factionAlerts"]=={"dispatched":13,"skipped":87},counts
assert all(counts[key]=={"dispatched":1,"skipped":99} for key in keys if key!="factionAlerts"),counts
assert sum(row["dispatched"] for row in counts.values())==22
print("Ten-panel dispatch fixture: 22/1000 projection opportunities executed, 978 skipped",flush=True)

# Wide replay: unrelated window membership changes and rapid target cycling
# cannot invalidate unchanged instruments. Measure production dispatch tokens,
# not synthetic copies of the selection algorithm.
scope_frame=decode(encode({**payload,"presentationPanels":list(keys)},UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)
scope_dispatch=RenderDispatch(diagnostic=True)
for i in range(101):
    replay=deepcopy(scope_frame)
    if i:
        replay["target"]["pilotName"]="Contact "+str(i)
        if i%2:
            replay["presentationPanels"].remove("target")
    current=decode(encode(replay,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)
    for key in keys:
        scope_dispatch.visit(key,current,lambda frame:None,lambda:True)
scope_counts=scope_dispatch.summary()
assert scope_counts["target"]["dispatched"]==101,scope_counts
assert all(scope_counts[key]["dispatched"]==1 for key in keys if key!="target"),scope_counts
# Reordering the list has no meaning. Real own selection and switching
# between legacy/no-allowlist and explicit unified presentation do.
reordered={**scope_frame,"presentationPanels":list(reversed(scope_frame["presentationPanels"]))}
assert all(inputs(key,reordered)==inputs(key,scope_frame) for key in keys)
legacy={k:v for k,v in scope_frame.items() if k!="presentationPanels"}
assert all(inputs(key,legacy)!=inputs(key,scope_frame) for key in keys)
print("100 target/visibility transitions: 100 target redraws, zero unrelated redraws",flush=True)

# Expiration and return to an identical live payload must reach every panel.
clock[0]+=MAX_AGE+1
stale=view.current()
assert stale==OFFLINE
for key in keys:
    assert visit(key,stale) and not visit(key,stale)
assert mailbox.push(encode(payload,UNIFIED_MAX_BYTES))
current=view.current()
for key in keys:assert visit(key,current)
assert not visit("target",current)
panels["target"].pending=True
assert visit("target",current) and visit("target",current)
panels["target"].pending=False
panels["target"].last=None
assert visit("target",current) and visit("target",current)
panels["target"].last=True
panels["target"].alert_pending=True
assert visit("target",current) and visit("target",current)
panels["target"].alert_pending=False
assert visit("target",current) and not visit("target",current)
dss_inputs={"schema":1,"connected":True,"survey":{"system":"Example","overview":{"estimate":1000}},"presentationPanels":["survey"]}
assert inputs("dss",dss_inputs)!=inputs("dss",{**dss_inputs,"presentationPanels":["survey","explorationSummary"]})
assert inputs("dss",dss_inputs)==inputs("dss",{**dss_inputs,"presentationPanels":["survey","target"]})
assert inputs("future",current) is None and inputs("own",{**current,"future":2}) is None
# No-qualification or future data falls open to the existing tick path.
assert dispatch.visit("future",current,lambda f:None,lambda:True)
assert dispatch.visit("future",current,lambda f:None,lambda:True)
print("Dispatch preserves timeout/fit/alert retries, stale clearing, recovery and presentation dependencies",flush=True)

with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"layout.json"
    config=defaults();config["enabled"]=True
    for i,key in enumerate(keys):
        config=replace_panel(config,"combat",key,{"visible":True,"x":(i%3)/3,"y":(i//3)*.16,
            "width":.32,"height":.49,"scale":.75})
    config=replace_panel(config,"combat","target",{"motion":"on"})
    assert selected_keys(config,"combat")==keys
    too_many=replace_panel(config,"combat","carrier",{"visible":True})
    try: selected_keys(too_many,"combat")
    except ValueError: pass
    else: raise AssertionError("window budget ignored")
    save(path,config)
    supervisor=StudioSupervisor(app,path,mode="unified")
    assert supervisor.desired()[0][0]=="combat"
    try: save(path,too_many)
    except ValueError: pass
    else: raise AssertionError("editor save accepted over-budget profile")
    # Simulate an already-saved legacy invalid file without the corrected API.
    path.write_text(json.dumps(too_many),encoding="utf-8")
    bounty_layout_path(path).write_text(json.dumps({"schema":1,"profiles":{p:rows["bounties"] for p,rows in too_many["profiles"].items() if p in ("combat","surface","navigation","exploration")}}),encoding="utf-8")
    try: supervisor.desired()
    except ValueError: pass
    else: raise AssertionError("supervisor budget ignored")
    save(path,config)
    # The saved position for another profile must not replace the current
    # render generation; a position change to its active profile must.
    original=supervisor.desired()[0]
    from studio_activity import defaults as activity_defaults,save as save_activity
    activity=activity_defaults()
    activity["navigation"]["bounties"]="intelligent"
    save_activity(path,activity)
    assert supervisor.desired()[0]==original
    activity["combat"]["bounties"]="intelligent"
    save_activity(path,activity)
    assert supervisor.desired()[0]!=original
    save_activity(path,activity_defaults())
    assert supervisor.desired()[0]==original
    save(path,replace_panel(config,"navigation","navigation",{"visible":True,"x":.14}))
    assert supervisor.desired()[0]==original
    shifted=replace_panel(config,"combat","navigation",{"x":.11})
    save(path,shifted)
    assert supervisor.desired()[0]!=original
    save(path,config)
    from installed_preview import open_studio
    from unittest.mock import patch
    with patch("installed_preview.sidecar_command",return_value=(["fixture.exe","--studio"],{})),patch("installed_preview.subprocess.Popen") as popen:
        open_studio(path.parent,path,profile="combat")
        args=popen.call_args.args[0]
        assert args[args.index("--profile")+1]=="combat"
        assert args[args.index("--save-close-request")+1]==str(popen.return_value.studio_save_request)
        assert popen.return_value.studio_save_request.parent==path.resolve().parent
        try: open_studio(path.parent,path,profile="nonsense")
        except ValueError: pass
        else: raise AssertionError("Unsupported profile accepted")
    from hud_candidate_controls import CandidateControls
    ctrl=CandidateControls.__new__(CandidateControls)
    ctrl.supervisor=supervisor
    assert ctrl.active_profile()=="combat"
    app.store.data["profile"]="navigation"
    assert ctrl.active_profile()=="navigation"
    app.store.data["profile"]="combat"
    # Explicit disable persists independently of health, profile, retries,
    # renderer enabled state and master/layout visibility. Never suppress
    # from an unverified user-managed runtime; never change legacy settings.
    from hud_candidate_controls import CandidateSupervisor,load_legacy_disabled
    gate=CandidateSupervisor(app,path,path.parent)
    assert not gate.legacy_hidden()
    assert gate.set_legacy_disabled(True)
    assert gate.legacy_hidden() and load_legacy_disabled(gate.legacy_preference)
    for status in ("starting","running","hidden","child_exited","invalid_layout"):
        gate.status=status
        assert gate.legacy_hidden()
    gate.retry_requested.set()
    gate.enabled.clear()
    app.store.data["profile"]="navigation"
    assert gate.legacy_hidden()
    assert CandidateSupervisor(app,path,path.parent).legacy_hidden()
    unmanaged=CandidateSupervisor(app,path,path.parent,user_runtime=path.parent/"custom")
    assert not unmanaged.legacy_hidden() and not unmanaged.set_legacy_disabled(False)
    assert load_legacy_disabled(gate.legacy_preference)
    with patch("hud_candidate_controls.save_legacy_disabled",side_effect=OSError("synthetic disk error")):
        try: gate.set_legacy_disabled(False)
        except OSError: pass
        else: raise AssertionError("failed write was ignored")
    assert gate.legacy_hidden()
    assert gate.set_legacy_disabled(False)
    assert not gate.legacy_hidden() and not CandidateSupervisor(app,path,path.parent).legacy_hidden()
    gate.legacy_preference.write_text('{"schema":1,"disabled":"true"}',encoding="utf-8")
    assert not load_legacy_disabled(gate.legacy_preference)
    gate.legacy_preference.unlink()
    assert app.layout_snapshot()==layout
    app.store.data["profile"]="combat"
    from survey_frame import BASIS
    from qt_live_survey_instruments import projection as survey_projection
    from qt_live_survey import projection as dss_projection
    system={**state["system"],"bodyCount":21,"fssComplete":False,"lastObservedAt":stamp}
    body=name+" 4"
    sample={"species":"Stratum Tectonicas","speciesId":"stratum","samples":1,"completed":False,"lastScanAt":stamp,
            "estimatedBaseValue":19010800,"geneticDistanceMeters":500,
            "samplePositions":[{"latitude":0,"longitude":0,"radius":1000000,"observedAt":stamp}]}
    state["exploration"]={"system":system,"persistentLedger":True,"historicalOnly":False,
        "knownBodies":14,"personallyScannedBodies":12,"personallyMappedBodies":3,"currentSystemEstimate":4650000,"currentSystemValueCoverage":12,
        "mappingAdvisor":{"rankingBasis":BASIS,"eligibleCount":0,"targets":[]},
        "exobiology":{"biologicalBodies":[{"bodyName":body,"signals":3,"activeSpeciesId":"stratum","sampledSpecies":[sample]}],"biologicalBodiesTruncated":0},
        "expedition":{"active":True,"startedAt":stamp,"valueMeaning":"estimated_new_scan_and_mapping_gains_not_guaranteed_unsold",
            "estimate":12500000,"countedScans":42,"countedMaps":9,"exobiology":{"basis":"completed_since_start_not_proof_of_unsold",
            "completedSpecies":4,"estimatedBase":25000000,"bonusBasis":"possible_first_logged_if_eligible","potentialFirstLoggedBonus":100000000,
            "salesBasis":"sold_during_expedition_not_origin_reconciled","confirmedVistaSales":1200000}}}
    state["status"]={"bodyName":body,"systemAddress":"123","timestamp":stamp,"hasLatLong":True,"onFootOnPlanet":True,"latitude":0,"longitude":.01,"planetRadius":1000000}
    state["exploration"]["bodies"]=[{"bodyId":"4","systemAddress":system["address"],"name":body,"planetClass":"High metal content body",
        "lastDataAcquiredAt":stamp,"personallyScanned":True,"personallyMapped":False,"landable":True,"surfaceGravity":4.118793,
        "surfaceTemperature":189,"distanceLs":420,"signals":[{"type":"Biological","count":3}],"currentValue":91000}]
    state["exploration"]["explorationAlerts"]=[{"kind":"hmc_bio","name":body,"timestamp":stamp,"biologicalSignals":3}]
    state["exploration"]["exobiology"]["biologicalBodies"][0].update(confirmedGenuses=[{"name":"Bacterium"}],
        genusOverview=[{"genus":"Stratum","species":"Stratum Tectonicas","exact":True,"sampleStatus":"sampling","rangeCoverage":"identified_species","minBase":19010800,"maxBase":19010800},
                       {"genus":"Bacterium","exact":False,"rangeCoverage":"partial_habitat_catalog","minBase":1000000,"maxBase":4000000}])
    survey_keys=("explorationSummary","exobiology","bodyIntelligence","discoveryAlerts","discoveryLog")
    # Studio assignments are profile-local, even if legacy own ship was Combat-only.
    app.store.data["profile"]="exploration"
    assert "own" in capture_panels(app,None,selected=("own",))["presentationPanels"]
    app.store.data["profile"]="combat"
    survey_payload=capture_panels(app,None,selected=survey_keys)
    assert survey_payload["presentationPanels"]==list(survey_keys)
    assert survey_payload["survey"]["discoveries"]["banner"]["kind"]=="hmc_bio"
    assert survey_payload["survey"]["overview"]["estimate"]==4650000 and survey_payload["survey"]["biology"]["nearestBearing"]==270
    assert decode(encode(survey_payload,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==survey_payload
    layout["panels"]["surveyor_dss"]={"visible":True,"profiles":["combat"]}
    combined=capture_panels(app,None,selected=("dss",*survey_keys))
    assert not {"biology","overview","bodyIntel","discoveries"}.intersection(dss_projection(combined)["survey"])
    # Full current-system source projected into two independent display queues.
    director_maps=[{"rank":i,"name":system["name"]+" "+str(i),"planetClass":"Rocky body",
        "distanceLs":120*i,"distanceStatus":"journal_confirmed_from_arrival","dssGainMin":100000*i,
        "dssGainMax":120000*i,"firstMappingCandidate":False,"bioSignals":4 if i==2 else None,"bioComplete":False} for i in range(1,5)]
    def bio_row(i,signals,base,coverage,complete=0):
        return {"name":system["name"]+" "+str(i),"planetClass":"Rocky body","distanceLs":120*i,
            "signals":signals,"completed":complete,"remainingSignals":signals-complete,
            "collectionComplete":coverage=="complete","bioBaseMin":base,"bioBaseMax":base,
            "coverage":coverage,"hmc":False,
            "dssGainMin":100000*i if i<=4 else None,"dssGainMax":120000*i if i<=4 else None}
    director_bios=[bio_row(2,4,19010800,"partial"),bio_row(5,2,1700000,"modeled"),bio_row(6,5,None,"unknown"),bio_row(7,1,None,"complete",1)]
    e=state["exploration"]
    e["mappingAdvisor"]={"rankingBasis":BASIS,"eligibleCount":4,"targets":director_maps}
    e["targetDirector"]={"schema":1,"mappingTotal":4,"bioTotal":4,"bioIncompleteTotal":3,"mappingTargets":director_maps,"bioTargets":director_bios}
    director_payload=capture_panels(app,None,selected=("dss",*survey_keys))
    from qt_live_survey import expected_director
    d=director_payload["survey"]["director"]
    assert len(d["mappingTargets"])==len(d["bioTargets"])==3 and d["mappingTargets"][1]["bioSignals"]==4
    assert decode(encode(director_payload,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==director_payload
    assert not {"biology","overview"}.intersection(dss_projection(director_payload)["survey"])

    # Compare the old full-survey dispatch token against precisely the
    # same canonical receiver frames and panel selection. Only a panel's
    # actual display payload, scope, presentation or emphasis can invalidate it.
    exploration_keys=("dss",*survey_keys)
    survey_base=decode(encode(director_payload,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)
    def changed_survey(change,base=survey_base):
        variant=deepcopy(base)
        change(variant["survey"])
        return decode(encode(variant,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)
    def affected(variant,base=survey_base):
        return {key for key in exploration_keys if inputs(key,variant)!=inputs(key,base)}
    assert affected(changed_survey(lambda s:s["biology"].update(nearestMeters=321.4)))=={"exobiology"}
    assert affected(changed_survey(lambda s:s["overview"].update(estimate=4700000)))=={"explorationSummary"}
    assert affected(changed_survey(lambda s:s["expedition"]["exobiology"].update(completedSpecies=5)))=={"exobiology"}
    assert affected(changed_survey(lambda s:s["expedition"].update(estimate=13000000)))=={"explorationSummary"}
    assert affected(changed_survey(lambda s:s["expedition"].update(startedAt=(now-timedelta(minutes=2)).isoformat())))=={"explorationSummary","exobiology"}
    assert affected(changed_survey(lambda s:s["bodyIntel"].update(currentValue=95000)))=={"bodyIntelligence"}
    assert affected(changed_survey(lambda s:s["director"]["mappingTargets"][0].update(distanceLs=125)))=={"dss"}
    assert affected(changed_survey(lambda s:s["discoveries"]["banner"].update(phase="dim")))=={"discoveryAlerts"}
    assert affected(changed_survey(lambda s:s["discoveries"]["banner"].update(timestamp=(now-timedelta(seconds=2)).isoformat())))=={"discoveryAlerts"}
    assert affected(changed_survey(lambda s:s["discoveries"].pop("banner")))=={"discoveryAlerts"}
    assert affected(changed_survey(lambda s:s["discoveries"].update(count=s["discoveries"]["count"]+1)))=={"discoveryLog"}
    # An empty explicit log must never fall back to the short recent list.
    empty_log=changed_survey(lambda s:s["discoveries"].update(log=[]))
    short_list=changed_survey(lambda s:s["discoveries"].pop("log"),empty_log)
    assert affected(empty_log)=={"discoveryLog"}
    assert affected(short_list,empty_log)=={"discoveryLog"}
    assert survey_projection(empty_log,"discoveryLog")["survey"]["discoveries"]["log"]==[]
    assert "events" in survey_projection(short_list,"discoveryLog")["survey"]["discoveries"]
    previous=changed_survey(lambda s:s["discoveries"]["banner"].update(phase="dim"))
    assert affected(survey_base,previous)=={"discoveryAlerts"}
    reconfigured={**survey_base,"presentationPanels":[k for k in survey_base["presentationPanels"] if k!="exobiology"]}
    assert affected(reconfigured)=={"exobiology"}
    emphasis={**survey_base,"activityFocus":["exobiology"]}
    assert affected(emphasis)=={"exobiology"}
    assert affected(OFFLINE)==set(exploration_keys)
    assert not {"estimate","countedScans","countedMaps"}.intersection(survey_projection(survey_base,"exobiology")["survey"]["expedition"])
    assert "exobiology" not in survey_projection(survey_base,"explorationSummary")["survey"]["expedition"]
    assert set(survey_projection(survey_base,"discoveryAlerts")["survey"]["discoveries"])=={"banner"}
    assert "banner" not in survey_projection(survey_base,"discoveryLog")["survey"]["discoveries"]

    # Deterministic 100-frame active survey workload, with real immutable
    # wire frames and multiple independently evolving sections. This is a
    # dispatch/tick measurement, not a claimed CPU, memory or gameplay FPS gain.
    from render_dispatch import COMMON
    scope_clock=[300.]
    survey_mailbox=LatestFrame(limit=UNIFIED_MAX_BYTES,clock=lambda:scope_clock[0])
    survey_reader=RendererFrameReader(survey_mailbox)
    survey_dispatch=RenderDispatch(diagnostic=True)
    old_tokens={};old_count=0
    working=deepcopy(survey_base)
    for i in range(100):
        scope_clock[0]=300.+i/10
        s=working["survey"]
        s["biology"]["nearestMeters"]=100.+i
        if i and i%10==0:s["expedition"]["estimate"]+=1000
        if i and i%20==0:s["bodyIntel"]["currentValue"]+=1000
        if i and i%25==0:s["director"]["mappingTargets"][0]["distanceLs"]+=1
        if i and i%40==0:s["discoveries"]["count"]+=1
        if i==50:s["discoveries"]["banner"]["phase"]="dim"
        assert survey_mailbox.push(encode(working,UNIFIED_MAX_BYTES))
        immutable=survey_reader.current()
        for key in exploration_keys:
            focus_key="survey" if key=="dss" else key
            old_token=tuple((k in immutable,immutable.get(k)) for k in COMMON+("survey",))+(focus_key in immutable.get("activityFocus",()),)
            if old_tokens.get(key)!=old_token:old_count+=1
            old_tokens[key]=old_token
            survey_dispatch.visit(key,immutable,lambda f:None,lambda:True)
    summary=survey_dispatch.summary()
    expected_counts={"dss":4,"explorationSummary":10,"exobiology":100,"bodyIntelligence":5,"discoveryAlerts":2,"discoveryLog":3}
    new_count=sum(v["dispatched"] for v in summary.values())
    assert {k:v["dispatched"] for k,v in summary.items()}==expected_counts,summary
    assert old_count==600 and new_count==124,(old_count,new_count)
    print(json.dumps({"event":"survey_dispatch_benchmark","windows":6,"frames":100,"oldDispatched":old_count,
                      "newDispatched":new_count,"avoidableDispatches":old_count-new_count,"panels":summary}),flush=True)
    scope_clock[0]+=MAX_AGE+1
    assert survey_reader.current()==OFFLINE
    for key in exploration_keys:
        assert survey_dispatch.visit(key,survey_reader.current(),lambda f:None,lambda:True)
        assert not survey_dispatch.visit(key,survey_reader.current(),lambda f:None,lambda:True)
    assert survey_mailbox.push(encode(working,UNIFIED_MAX_BYTES))
    for key in exploration_keys:assert survey_dispatch.visit(key,survey_reader.current(),lambda f:None,lambda:True)

    # An unchanged display must not suppress geometry-aware fitting.
    geometry=[360,338]
    fake_view=SimpleNamespace(width=lambda:geometry[0],height=lambda:geometry[1])
    bio_panel=SimpleNamespace(kind="exobiology",loaded=True,pending=False,last=survey_projection(survey_base,"exobiology"),
                              view=fake_view,bio_fit_geometry=tuple(geometry))
    director_panel=SimpleNamespace(loaded=True,pending=False,last=dss_projection(survey_base),
                                    view=fake_view,director_fit=(tuple(geometry),"combined",3,3))
    assert settled(bio_panel) and settled(director_panel)
    geometry[0]=320
    assert not settled(bio_panel) and not settled(director_panel)
    bio_panel.bio_fit_geometry=tuple(geometry);director_panel.director_fit=(tuple(geometry),"combined",3,3)
    assert settled(bio_panel) and settled(director_panel)
    bio_panel.pending=True
    assert not settled(bio_panel)
    print("Survey panel scope, log/banner independence, expiry, emphasis, and geometry retry tests passed",flush=True)

    layout["masterVisible"]=False
    assert "survey" not in capture_panels(app,None,selected=survey_keys)
    layout["masterVisible"]=True
    del state["exploration"];del state["status"]
    from activity_focus import FocusLatch
    old_source=state.get("source")
    fields=("sessionId","commander","supportedCapabilities","target")
    absent=object()
    saved_fields={k:state.get(k,absent) for k in fields}
    state["source"]="standalone-scout-hud-compatibility"
    state.update(sessionId="focus-session",commander="Focus Fixture",supportedCapabilities=["combatTarget"],target=None)
    state["status"]={"association":"current_journal_session","timestamp":datetime.now(timezone.utc).isoformat(),
                     "systemAddress":state["system"]["address"],"onFootOnPlanet":True,"inDanger":False}
    app.last_scout_success_monotonic=time.monotonic()
    latch=FocusLatch()
    args={"selected":("bounties",),"activity_modes":{"bounties":"intelligent"},"focus_latch":latch}
    assert "activityFocus" not in capture_panels(app,None,**args)
    latch.since["bounties"]-=3
    emphasized=capture_panels(app,None,**args)
    assert decode(encode(emphasized,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)["activityFocus"]==["bounties"]
    state["sessionId"]="focus-new-session"
    assert "activityFocus" not in capture_panels(app,None,**args)
    latch.since["bounties"]-=3
    assert capture_panels(app,None,**args)["activityFocus"]==["bounties"]
    app.target_scan_status={"phase":"capturing"}
    assert "activityFocus" not in capture_panels(app,None,**args)
    app.target_scan_status={}
    assert "activityFocus" not in capture_panels(app,None,**args)
    state["status"]["inDanger"]=True
    assert "activityFocus" not in capture_panels(app,None,**args)
    del state["status"]
    for k,v in saved_fields.items():
        if v is absent: state.pop(k,None)
        else: state[k]=v
    if old_source is None: del state["source"]
    else: state["source"]=old_source
    # Exercise the real backend with synthetic images; no Elite process,
    # screenshot access, OCR model, or Windows display is needed for this regression.
    sys.path.insert(0,str(root/"downloads/mongrel-hud"))
    import mongrel_hud as hud
    from unittest.mock import patch
    import threading
    class FakeFrame:
        size=(10,10);mode="RGB"
        def tobytes(self):return b"same-frame"
    scanner=hud.MongrelHudApp.__new__(hud.MongrelHudApp)
    scanner.lock=RLock();scanner.ocr_lock=RLock()
    scanner.ocr_status={"ready":True};scanner.target_scan_finish=threading.Event()
    scanner.last_scout_success_monotonic=time.monotonic()
    scanner.snapshot=SimpleNamespace(connected=True,data={
        "source":"standalone-scout-hud-compatibility","sessionId":"fixture-session",
        "supportedCapabilities":["combatTarget"],"system":{"name":"Fixture","address":1},
        "target":{"source":"standalone_live_ship_targeted","locked":True,"pilotName":"Contact","ship":"Chieftain",
                  "systemName":"Fixture","systemAddress":1,"timestamp":datetime.now(timezone.utc).isoformat()}})
    scanner.recent_targets=[]
    scanner._ocr_engine_ready=lambda:object()
    calls=[]
    scanner._ocr_modules_from_image=lambda frame,engine:(calls.append(frame) or ["Rail Gun","Rail Gun"])
    scope=scanner._scan_target_scope()
    assert scope
    def reset_scan():
        scanner.target_scan_finish.clear()
        scanner.target_scan_status={"active":True,"phase":"capturing","targetKey":scope[-1],"scope":scope,"framesCaptured":0}
    def run_scan():
        scanner._run_target_scan(scope[-1],dict(scanner.snapshot.data["target"]),scope)
    reset_scan();scanner._foreground_capture=lambda:FakeFrame()
    with patch.object(hud,"deck_active_window",return_value=1),patch.object(hud,"TARGET_SCAN_DURATION",.02),patch.object(hud,"TARGET_SCAN_FRAMES",3):
        run_scan()
        assert len(calls)==1 and scanner.target_scan_status["framesCaptured"]==3
        assert scanner.target_loadout_observation()["state"]=="OBSERVED"
        reset_scan()
        def finish_capture():
            scanner.finish_target_scan()
            return FakeFrame()
        scanner._foreground_capture=finish_capture
        run_scan()
        assert scanner.target_scan_status["framesCaptured"]==1
        reset_scan()
        def changed_capture():
            scanner.snapshot.data["target"]["pilotName"]="Different"
            return FakeFrame()
        scanner._foreground_capture=changed_capture
        run_scan()
        assert scanner.target_scan_status["phase"]=="error"
        assert scanner.target_loadout_observation()["state"]=="READY"
        assert scanner.target_intel() is None
        scanner.snapshot.data["target"]["pilotName"]="Contact"
        scanner.snapshot.data["target"]["locked"]=False
        assert scanner.target_loadout_observation() is None
    print("Target scan: duplicate OCR reuse, early finish, changed-target rejection and locked-target scope passed")

    # New parity instruments: same verified site geometry, selection,
    # route progress and local-only notes used by the production bridge.
    from utility_frame import mining_intel,route_itinerary,sanitize_notes
    from live_navigation_bridge import capture_navigation
    from qt_live_utility import display_model
    current="Fixture"
    site_body=current+" A 1"
    mining_state={"system":{"name":current,"address":"123"},
        "surfaceDisplay":{"bodyName":site_body,"systemAddress":"123","latitude":0,"longitude":0,
                          "planetRadius":1000000,"heading":90,"hasLatLong":True}}
    sites=[{"id":i,"body":site_body,"signal":3,"latitude":0,"longitude":i*.01,"commodity":f"Deposit {i}","rigs":2} for i in range(1,8)]
    selection={"systemName":current,"systemAddress":"123","body":site_body,"signal":3,"deposit":sites[-1]}
    extra=[{**sites[0],"id":99,"systemAddress":"456"},{**sites[0],"id":98,"body":"Fixture B 2"}]
    rank=mining_intel(mining_state,selection,sites+extra,connected=True,age=0)
    assert rank["total"]==7 and len(rank["rows"])==6 and rank["rows"][-1]["selected"]
    assert [r["commodity"] for r in rank["rows"]]==[f"Deposit {i}" for i in (1,2,3,4,5,7)]
    assert "latitude" not in json.dumps(rank) and rank["rows"][0]["distance"]<rank["rows"][1]["distance"]
    assert "OUTSIDE NEAREST FIVE" in display_model("miningIntel",rank)["rows"][0][2]
    no_fix=deepcopy(mining_state);no_fix["surfaceDisplay"]["hasLatLong"]=False
    rank_no_fix=mining_intel(no_fix,selection,sites,connected=True,age=0)
    assert all("distance" not in r for r in rank_no_fix["rows"])
    assert display_model("miningIntel",rank_no_fix)["status"]=="POSITION UNAVAILABLE"
    assert mining_intel(mining_state,{**selection,"systemAddress":"999"},sites,connected=True,age=0) is None
    assert mining_intel(mining_state,selection,sites,connected=False,age=0) is None
    route={"id":"fixture-route","destination":"Destination","routeType":"galaxy_exact_jumps",
           "waypoints":[{"system":current}]+[{"system":f"Step {i}","neutron":i==2,"fuelStop":i==7} for i in range(1,8)]+[{"system":"Destination"}]}
    route_nav={"active":True,"completed":False,"currentSystem":current,"nextSystem":"Step 1","destination":"Destination",
          "routeType":route["routeType"],"routeId":route["id"],"waypointIndex":0,
          "navigationTargetCount":8,"completedTargets":0,"remainingTargets":8,"refuelPending":False}
    utility_state={**mining_state,"updatedAt":datetime.now(timezone.utc).isoformat(),
                   "siteFeed":{"navigationRoute":route},"siteFeedStatus":{"ok":True},"navigation":route_nav}
    utility_app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"surface","miningBrowserNavigation":selection}),
        layout_snapshot=lambda:{"masterVisible":True},snapshot=SimpleNamespace(data=utility_state,connected=True),
        last_scout_success_monotonic=time.monotonic(),target_scan_status={},notes_text=lambda:"Return to deposit.\n<literal> note.",
        sites_for_current_body=lambda state:sites+extra,navigation_arrival={"routeId":route["id"],"index":0,"system":current,"kind":"waypoint","atMonotonic":time.monotonic()})
    projected=capture_panels(utility_app,None,selected=("miningIntel","notes","routeItinerary"))
    assert projected["miningIntel"]==rank and projected["notes"]=="Return to deposit.\n<literal> note."
    itinerary=projected["routeItinerary"]
    assert len(itinerary["rows"])==6 and itinerary["nextFuel"]=={"system":"Step 7","ahead":7} and itinerary["arrival"]=="waypoint"
    assert "NEXT" in display_model("routeItinerary",itinerary)["rows"][0][1]
    assert decode(encode(projected,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==projected
    utility_state["navigation"]["routeId"]="other"
    assert "routeItinerary" not in capture_navigation(utility_app,itinerary=True)
    utility_state["navigation"]["routeId"]=route["id"]
    utility_app.navigation_arrival["atMonotonic"]-=10
    assert "arrival" not in capture_navigation(utility_app,itinerary=True)["routeItinerary"]
    utility_app.snapshot.connected=False
    offline_notes=capture_panels(utility_app,None,selected=("miningIntel","notes","routeItinerary"))
    assert offline_notes=={**OFFLINE,"presentationPanels":["notes"],"notes":"Return to deposit.\n<literal> note."}
    assert decode(encode(offline_notes,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==offline_notes
    assert "notes" not in decode(encode({**OFFLINE,"notes":"private"},UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)
    assert capture_panels(utility_app,None,selected=())==OFFLINE
    assert sanitize_notes("x"*4001) is None and sanitize_notes("a\x00b")=="ab"
    print("Utility projections: verified mining rank and unknown position, route/fuel/arrival matching, notes opt-in and offline passed")
    import runpy
    runpy.run_path(str(root/"scripts/test-advanced-controller-layout.py"),run_name="__main__")
    if "--offline" in sys.argv: raise SystemExit(0)
    # Exercise the actual Qt editor without requiring gameplay.
    from PySide6.QtWidgets import QApplication
    from overlay_studio import Studio
    qt=QApplication.instance() or QApplication([])
    editor=Studio(path,profile="combat")
    assert editor.selection()==("combat","navigation")
    assert "active when Studio opened" in editor.application_note.text()
    editor.numbers["x"].setValue(12)
    assert editor.commit()
    from studio_layout import load
    assert load(path)["profiles"]["combat"]["navigation"]["x"]==.12
    editor.profile.setCurrentIndex(editor.profile.findData("navigation"))
    assert "different profile" in editor.application_note.text()
    editor.close()
    save(path,config)
    import psutil
    command=[sys.executable,str(lab/"qt_live_navigation.py")]
    cwd=root
    env=os.environ.copy()
    if "--package" in sys.argv or "--installed-package" in sys.argv:
        installed="--installed-package" in sys.argv
        flag="--installed-package" if installed else "--package"
        package=Path(sys.argv[sys.argv.index(flag)+1]).resolve()
        # Copy the entire self-contained bundle outside checkout; no source assets
        # or inherited Python module paths are allowed to satisfy this test.
        if installed:
            # Do not write into or copy the verified version directory.
            cwd=Path(directory)/"installed-run"
            cwd.mkdir()
            exe=package
        else:
            cwd=Path(directory)/"standalone"
            shutil.copytree(package.parent,cwd)
            exe=cwd/package.name
        command=[str(exe),"--renderer"]
        env.pop("PYTHONPATH",None)
        env.pop("PYTHONHOME",None)
        env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
        report=cwd/"qualification.json"
        check=subprocess.run([str(exe),"--qualify-package",str(report)],cwd=cwd,env=env,timeout=90)
        result=json.loads(report.read_text(encoding="utf-8"))
        assert check.returncode==0 and result["ok"] and result["packaged"],result
        assert set(result["templates"])==set(PANELS)
        assert result["rendered"]==["navigation","surfaceNavigation","factionAlerts","bounties","miningCompass","logistics","own","carrier","dss","explorationSummary","exobiology","bodyIntelligence","discoveryAlerts","discoveryLog","targetLoadout","miningIntel","notes","routeItinerary","cargo","miningSession","mission","trade","scoutBoard","scoutNearby","localIntel","orderAlerts","target"]
        assert set(result["statusChrome"])==set(PANELS) and all(row["ok"] and row["within"] for row in result["statusChrome"].values())
        assert result["issuerBountyPreview"] and result["targetAlertPreview"] and result["targetAlertLive"]
        assert all(result[key] and all(result[key].values()) for key in ("bountiesMotion","logisticsMotion","miningCompassMotion","logisticsMotionLive","ownMotion","navigationMotion","carrierMotion","dssMotion","explorationSummaryMotion","exobiologyMotion","bodyIntelligenceMotion","discoveryAlertsMotion","discoveryLogMotion"))
        print(json.dumps(result),flush=True)
    proc=subprocess.Popen(command+["--diagnostic","--unified","--studio-layout",str(path),
        "--studio-profile","combat"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=cwd,env=env)
    events=Queue()
    def read():
        for raw in proc.stdout:
            try: events.put(json.loads(raw))
            except (ValueError,UnicodeError): pass
    Thread(target=read,daemon=True).start()
    backlog=[]
    def wait(event,timeout=25,**fields):
        def match(row): return row.get("event")==event and all(row.get(k)==v for k,v in fields.items())
        for i,row in enumerate(backlog):
            if match(row): return backlog.pop(i)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            try: row=events.get(timeout=max(.01,deadline-time.monotonic()))
            except Empty: break
            print(json.dumps(row),flush=True)
            if match(row): return row
            if row.get("event")=="exit": raise AssertionError("unexpected exit "+str(row))
            backlog.append(row)
        raise AssertionError("missing "+str((event,fields)))
    def send(f):
        proc.stdin.write(encode(f,UNIFIED_MAX_BYTES));proc.stdin.flush()
    def observed_fields(k,live):
        if k=="cargo": return {"cargoState":"OBSERVED HOLD" if live else "OFFLINE"}
        if k=="bounties": return {"values":["5,321,000 Cr","3,210,000 Cr","12","186,000 Cr"] if live else ["—"]*4}
        state="OBSERVED" if k in ("own","target") else "JOURNAL OBSERVED" if k=="localIntel" else "CURRENT"
        return {"state":state if live else "OFFLINE"}
    payload={**nav,**{k:frame[k] for k in keys[1:]}}
    try:
        applied=wait("studio_layout",profile="combat")["placements"]
        assert set(applied)==set(keys)
        assert len({tuple(v["rect"]) for v in applied.values()})==UNIFIED_LIMIT
        for k in keys[1:]: wait(k+"_ready",visible=False)
        wait("frame",state="OFFLINE",visible=False)
        for k in keys[1:]: wait(k+"_frame",visible=False,**observed_fields(k,False))
        send(payload)
        wait("frame",visible=True)
        for k in keys[1:]:
            wait(k+"_frame",visible=True,**observed_fields(k,True))
        # Native ack exercises the three different fuel quantities, exact
        # full vs rounded near-full and missing capacity/reserve observations.
        for patch_ship,patch_status,expected_fuel in (
            ({"fuelCapacity":16},{"fuelMain":10,"fuelReserve":.5},
             {"fuelPercent":"63%","fuelTank":"10.0/16.0 t","fuelTotal":"10.5 t","fuelReserve":"0.5 t"}),
            ({"fuelCapacity":16},{"fuelMain":15.99,"fuelReserve":0},
             {"fuelPercent":"99%","fuelTank":"≈16.0/16.0 t","fuelTotal":"16.0 t","fuelReserve":"0.0 t"}),
            ({"fuelCapacity":16},{"fuelMain":16,"fuelReserve":None},
             {"fuelPercent":"100%","fuelTank":"16.0/16.0 t","fuelTotal":"—","fuelReserve":"—"}),
            ({"fuelCapacity":None},{"fuelMain":10,"fuelReserve":0},
             {"fuelPercent":"—","fuelTank":"10.0 t","fuelTotal":"10.0 t","fuelReserve":"0.0 t"}),
            ({"fuelCapacity":16},{"fuelMain":None,"fuelReserve":.5},
             {"fuelPercent":"—","fuelTank":"—/16.0 t","fuelTotal":"—","fuelReserve":"0.5 t"}),
        ):
            case_own=payload["own"]
            case_ship={k:v for k,v in {**case_own["ship"],**patch_ship}.items() if v is not None}
            case_status={k:v for k,v in {**case_own["status"],**patch_status}.items() if v is not None}
            send({**payload,"own":{**case_own,"ship":case_ship,"status":case_status}})
            wait("own_frame",visible=True,state="OBSERVED",ghost=False,**expected_fuel)
        # Same native Own Status instrument renders the parked, assumed
        # mothership after a direct Rhino login, including last-known fuel.
        saved_ship={**payload,"own":{"verifiedShip":True,"telemetryMode":"MOTHERSHIP","assumedMothership":True,
             "ship":{"name":"Test mothership","type":"Anaconda Mk II","fuelCapacity":64,"shieldsUp":True},
             "status":{"fuelMain":61,"fuelReserve":.4,"cargo":151,"pips":[2,4,0]}}}
        send(saved_ship)
        wait("own_frame",visible=True,state="MOTHERSHIP",ghost=False,fuelPercent="95%",fuelTank="61.0/64.0 t",fuelTotal="61.4 t",fuelReserve="0.4 t",assumedMothership=True)
        send(payload)
        wait("own_frame",visible=True,state="OBSERVED",ghost=False)
        # The own-status window changes visual domains in the actual native
        # renderer, validates measured bars/unknown values through DOM ack,
        # and returns to ship status without restarting the child.
        foot_payload={**payload,"own":{"verifiedOnFoot":True,"telemetryMode":"ON FOOT","ship":{},"status":{},
            "foot":{"location":"Planet surface","health":.84,"oxygen":.42,"gravityG":.24,
                    "temperatureKelvin":218.5,"lowOxygen":True,"cold":True,"breathableAtmosphere":False}}}
        foot_payload["own"]["foot"]["selectedWeapon"]="HumanoidUnarmed"
        send(foot_payload)
        wait("own_frame",visible=True,state="ON FOOT",ghost=False,healthPercent="84%",oxygenPercent="42%",footWeapon="Unarmed")
        for code,shown in (("wpn_m_assaultrifle_laser_fauto","TK Aphelion"),("wpn_s_pistol_kinetic_sauto_class3","Karma P-15")):
            foot_payload["own"]["foot"]["selectedWeapon"]=code
            send(foot_payload)
            wait("own_frame",visible=True,state="ON FOOT",ghost=False,footWeapon=shown)
        send({**foot_payload,"own":{**foot_payload["own"],"foot":{"location":"Planet surface","oxygen":0,"lowOxygen":True}}})
        wait("own_frame",visible=True,state="ON FOOT",ghost=False,healthPercent="—",oxygenPercent="0%")
        send(payload)
        wait("own_frame",visible=True,state="OBSERVED",ghost=False)
        assert proc.poll() is None
        # The existing target instrument adapts to an observed AX contact,
        # distinguishes known static references from generic contacts, and
        # returns to normal legal status without restarting the child.
        ax_packet={**payload,"target":{"verifiedTarget":True,"ship":"Thargoid Basilisk",
            "scanStage":3,"subsystem":{"name":"Heart"},"legalStatus":"Wanted","bounty":186000}}
        send(ax_packet)
        wait("target_frame",visible=True,state="OBSERVED",ghost=False,axTarget=True,
             targetTitle="AX TARGET INTEL",axShip="Thargoid Basilisk",axValues=["3 / 3","5","530 m/s","64"])
        send({**ax_packet,"target":{"verifiedTarget":True,"ship":"Thargoid Orthrus"}})
        wait("target_frame",visible=True,state="OBSERVED",ghost=False,axTarget=True,
             axShip="Thargoid Orthrus",axValues=["—","0","—","—"])
        send({**ax_packet,"target":{"verifiedTarget":True,"ship":"Thargoid Interceptor","scanStage":1}})
        wait("target_frame",visible=True,state="OBSERVED",ghost=False,axTarget=True,
             axShip="Thargoid Interceptor",axValues=["1 / 3","—","—","—"])
        send({k:v for k,v in ax_packet.items() if k!="target"})
        wait("target_frame",visible=False,state="OFFLINE",axTarget=False,axValues=["—"]*4)
        send(payload)
        wait("target_frame",visible=True,state="OBSERVED",ghost=False,axTarget=False,
             targetTitle="TARGET INTELLIGENCE",axValues=["—"]*4)
        assert proc.poll() is None
        # These live transfer records must receive the exact DOM acknowledgement
        # without terminating the shared ten-window renderer. Return to a fully
        # observed manifest to exercise all three transitions.
        for cargo,expected in transfer_variants:
            send({**payload,"cargo":cargo})
            wait("cargo_frame",visible=True,ghost=False,**expected)
            assert proc.poll() is None
        send(payload)
        wait("cargo_frame",visible=True,cargoState="OBSERVED HOLD",hold="20 / 100 t")
        # Sample actual child tree during active frames, not an estimate of game FPS.
        rootproc=psutil.Process(proc.pid)
        samples=[]
        prior={}
        started=time.monotonic()
        for i in range(12):
            changing={**frame['factionAlerts'],'alerts':[ {**frame['factionAlerts']['alerts'][0], 'title':'Critical warning '+str(i)} ]}
            send({**payload,'factionAlerts':changing})
            processes=[rootproc]+rootproc.children(recursive=True)
            rss=0;cpu=0;current={}
            for p in processes:
                try:
                    with p.oneshot():
                        rss+=p.memory_info().rss
                        t=p.cpu_times()
                        current[(p.pid,p.create_time())]=t.user+t.system
                except (psutil.NoSuchProcess,psutil.AccessDenied): continue
            for pid,value in current.items():
                if pid in prior: cpu+=max(0,value-prior[pid])
            prior=current
            samples.append((rss,cpu,len(current)))
            time.sleep(.25)
        elapsed=time.monotonic()-started
        assert max(s[2] for s in samples)>1 and max(s[0] for s in samples)>0
        print(json.dumps({"event":"unified_resource_sample","windows":UNIFIED_LIMIT,"samples":len(samples),
            "peak_summed_rss_mib":round(max(s[0] for s in samples)/1048576,1),
            "observed_cpu_core_equivalents":round(sum(s[1] for s in samples)/elapsed,3),
            "peak_processes":max(s[2] for s in samples)}),flush=True)
        # A focus-only frame changes native opacity without removing data.
        emphasis={**payload,"presentationPanels":list(keys)}
        send(emphasis)
        send({**emphasis,"activityFocus":["bounties"]})
        focus_event=wait("activity_opacity",title="Mongrel HUD | Advanced Bounties",dimmed=True)
        assert abs(focus_event["opacity"]-.42)<.01
        send(emphasis)
        assert wait("activity_opacity",title="Mongrel HUD | Advanced Bounties",dimmed=False)["opacity"]==1
        # Explicit motion on exercises the native animation even on CI
        # desktops whose system motion preference is reduced.
        send({**emphasis,"activityFocus":["target"]})
        animated=wait("activity_opacity",title="Mongrel HUD | Advanced Target Preview",dimmed=True)
        assert animated["animated"] is True and abs(animated["opacity"]-.42)<.01
        send(emphasis)
        restored=wait("activity_opacity",title="Mongrel HUD | Advanced Target Preview",dimmed=False)
        assert restored["animated"] is False and restored["opacity"]==1
        send(payload)
        # No replacement frame: the real receiver must expire the last
        # immutable snapshot and hide all ten panels, then recover on data.
        wait("frame",state="OFFLINE",visible=False)
        for k in keys[1:]: wait(k+"_frame",visible=False,**observed_fields(k,False))
        send(payload)
        wait("frame",visible=True)
        for k in keys[1:]: wait(k+"_frame",visible=True,**observed_fields(k,True))
        send(OFFLINE)
        wait("frame",state="OFFLINE",visible=False)
        for k in keys[1:]: wait(k+"_frame",visible=False,**observed_fields(k,False))
        proc.stdin.close()
        rows=wait("render_dispatch")["panels"]
        assert set(rows)==set(keys) and all(rows[k]["dispatched"]>0 for k in keys),rows
        assert all(rows[k]["skipped"]>=12 for k in keys if k!="factionAlerts"),rows
        print(json.dumps({"event":"unified_dispatch_sample","windows":len(rows),
            "dispatched":sum(r["dispatched"] for r in rows.values()),
            "skipped":sum(r["skipped"] for r in rows.values()),"panels":rows}),flush=True)
        wait("exit",reason="stream_closed",visible=False)
        assert proc.wait(timeout=10)==0
    finally:
        if proc.poll() is None: proc.kill();proc.wait(timeout=10)
        if not proc.stdin.closed: proc.stdin.close()
    # Exercise the actual production wire mode as well: the ten configured
    # windows must all be represented in a fresh verified heartbeat.
    # Repeat with Navigation excluded: no navigation page or health row is
    # needed for the remaining nine instruments to qualify.
    from renderer_health import HealthLease,read_health
    from takeover_evidence import proof_for
    sustained_report = (Path(sys.argv[sys.argv.index("--sustained-resource-report")+1]).resolve()
                        if "--sustained-resource-report" in sys.argv else None)
    if sustained_report is not None:
        from overlay_sustained_probe import RecordingLease,run_sustained_probe
    for active_keys in (keys,keys[1:]):
        if "navigation" not in active_keys:
            save(path,replace_panel(config,"combat","navigation",{"visible":False}))
        sustained = sustained_report is not None and active_keys == keys
        lease=RecordingLease(active_keys) if sustained else HealthLease(active_keys)
        proc=subprocess.Popen(command+["--health","--unified","--studio-layout",str(path),
            "--studio-profile","combat"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=cwd,env=env)
        Thread(target=read_health,args=(proc.stdout,lease),daemon=True).start()
        try:
            deadline=time.monotonic()+35
            while time.monotonic()<deadline:
                if proc.poll() is not None or lease.closed:
                    raise AssertionError("configured-window health child exited")
                send(payload)
                rows=lease.snapshot()
                if (set(rows)==set(active_keys) and all(r["loaded"] and r["visible"] and r["verified"] and not r["pending"] for r in rows.values())
                        and ("navigation" not in active_keys or rows["navigation"].get("proof")==proof_for(payload))):
                    break
                time.sleep(.2)
            else: raise AssertionError(("configured-window health incomplete",lease.snapshot()))
            print(json.dumps({"event":"unified_verified_health","windows":len(rows),"navigation":("navigation" in active_keys)}),flush=True)
            # Qualify the actual Windows child, not just the simulated
            # mailbox. The presentation pause must retain passive windows,
            # revoke target/navigation and never report verified data.
            if active_keys==keys:
                explicit={**payload,"presentationPanels":list(active_keys)}
                send(explicit)
                time.sleep(.35)
                send(PAUSED)
                passive={"own","cargo","bounties","scoutBoard","scoutNearby","localIntel"}
                active=set(active_keys)-passive
                deadline=time.monotonic()+1.9
                while time.monotonic()<deadline:
                    if proc.poll() is not None or lease.closed:raise AssertionError("pause killed renderer")
                    rows=lease.snapshot()
                    if (all(rows.get(k,{}).get("visible") and not rows[k]["verified"] for k in passive)
                            and all(k in rows and not rows[k]["visible"] and not rows[k]["verified"] for k in active)):
                        break
                    send(PAUSED)
                    time.sleep(.1)
                else:raise AssertionError(("presentation pause did not isolate active windows",lease.snapshot()))
                # Resume before the bounded lease expires; ordinary live
                # windows regain proof, without a process replacement.
                deadline=time.monotonic()+15
                while time.monotonic()<deadline:
                    send(explicit)
                    rows=lease.snapshot()
                    if all(rows.get(k,{}).get("verified") for k in active_keys):break
                    time.sleep(.2)
                else:raise AssertionError(("presentation pause did not recover",lease.snapshot()))
                print(json.dumps({"event":"unified_presentation_pause","passiveRetained":len(passive),"activeRevoked":len(active)}),flush=True)
            if sustained:
                run_sustained_probe(proc,send,payload,active_keys,lease,sustained_report)
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
        finally:
            if proc.poll() is None: proc.kill();proc.wait(timeout=10)
            if not proc.stdin.closed:proc.stdin.close()
    # The new independent loadout window receives only categorized readings,
    # stays idle before a scan, and must discard the previous target on loss.
    loadcfg=defaults();loadcfg["enabled"]=True
    save(path,replace_panel(loadcfg,"combat","targetLoadout",{"visible":True,"width":.35,"height":.60,"scale":1.0}))
    proc=subprocess.Popen(command+["--diagnostic","--unified","--studio-layout",str(path),"--studio-profile","combat"],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=cwd,env=env)
    events=Queue();backlog=[]
    Thread(target=read,daemon=True).start()
    try:
        load={"state":"READING","pilotName":"Synthetic contact","ship":"Chieftain","groups":{
            "offense":[{"name":"Rail Gun","count":2}],"defense":[],"special":[]}}
        packet={"schema":1,"connected":True,"currentSystem":name,"presentationPanels":["targetLoadout"],"targetLoadout":load}
        send(packet)
        wait("targetLoadout_frame",visible=True,state="READING",rows=[["offense","Rail Gun",2]],omitted=0)
        load={**load,"state":"OBSERVED","groups":{**load["groups"],"defense":[{"name":"Shield Booster","count":3}]}}
        send({**packet,"targetLoadout":load})
        wait("targetLoadout_frame",visible=True,state="OBSERVED",rows=[["offense","Rail Gun",2],["defense","Shield Booster",3]],omitted=0)
        send({**packet,"targetLoadout":{**load,"pilotName":"New contact","state":"READY","groups":{}}})
        wait("targetLoadout_frame",visible=True,state="READY",rows=[],omitted=0)
        send(OFFLINE)
        wait("targetLoadout_frame",visible=False,state="STANDBY",rows=[])
        proc.stdin.close();wait("exit",reason="stream_closed",visible=False)
        assert proc.wait(timeout=10)==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=10)
        if not proc.stdin.closed:proc.stdin.close()

    # AX profile uses the same placement/permission key with own equipment.
    axcfg=defaults();axcfg["enabled"]=True
    save(path,replace_panel(axcfg,"ax","targetLoadout",{"visible":True,"width":.36,"height":.65,"scale":1.0}))
    proc=subprocess.Popen(command+["--diagnostic","--unified","--studio-layout",str(path),"--studio-profile","ax"],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=cwd,env=env)
    events=Queue();backlog=[]
    Thread(target=read,daemon=True).start()
    try:
        load={"mode":"AX","state":"FITTED","pilotName":"AX test ship","ship":"Chieftain","observedAt":stamp,
            "hardpointsDeployed":True,"groups":{"offense":[{"name":"Guardian Gauss Cannon","count":2}],
                "defense":[{"name":"Caustic Sink Launcher","count":1}],"special":[]}}
        packet={"schema":1,"connected":True,"currentSystem":name,"presentationPanels":["targetLoadout"],"targetLoadout":load}
        send(packet)
        wait("targetLoadout_frame",visible=True,mode="AX",title="AX EQUIPMENT",state="FITTED",
            rows=[["offense","Guardian Gauss Cannon",2],["defense","Caustic Sink Launcher",1]],
            hardpoints="SHIP HARDPOINTS · DEPLOYED",omitted=0)
        send({**packet,"targetLoadout":{**load,"hardpointsDeployed":False}})
        wait("targetLoadout_frame",visible=True,mode="AX",hardpoints="SHIP HARDPOINTS · RETRACTED")
        send({**packet,"targetLoadout":{k:v for k,v in load.items() if k!="hardpointsDeployed"}})
        wait("targetLoadout_frame",visible=True,mode="AX",hardpoints="")
        send({**packet,"targetLoadout":{"mode":"AX","state":"WAITING"}})
        wait("targetLoadout_frame",visible=True,mode="AX",state="WAITING",rows=[],hardpoints="")
        send(OFFLINE)
        wait("targetLoadout_frame",visible=False,state="STANDBY",rows=[])
        proc.stdin.close();wait("exit",reason="stream_closed",visible=False)
        assert proc.wait(timeout=10)==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=10)
        if not proc.stdin.closed:proc.stdin.close()

    # Actual on-foot Equipment window: observed rows, unknown mods, clearing.
    footcfg=defaults();footcfg["enabled"]=True
    footcfg=replace_panel(footcfg,"onfoot","targetLoadout",{"visible":True,"width":.43,"height":.8,"scale":1.0})
    footcfg=replace_panel(footcfg,"onfoot","cargo",{"visible":True,"x":.05,"y":.08,"width":.43,"height":.8,"scale":1.0})
    footcfg=replace_panel(footcfg,"onfoot","mission",{"visible":True,"x":.5,"y":.08,"width":.43,"height":.8,"scale":1.0})
    save(path,footcfg)
    proc=subprocess.Popen(command+["--diagnostic","--unified","--studio-layout",str(path),"--studio-profile","onfoot"],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=cwd,env=env)
    events=Queue();backlog=[]
    Thread(target=read,daemon=True).start()
    try:
        packet={"schema":1,"connected":True,"currentSystem":name,"presentationPanels":["targetLoadout","cargo","mission"],"targetLoadout":foot_equipment,"cargo":backpack,"mission":foot_missions}
        send(packet)
        wait("targetLoadout_frame",visible=True,mode="FOOT",title="ON-FOOT EQUIPMENT",state="FITTED",
            footRows=[["Suit","Dominator Suit",3,["Improved radar"]],["Primary 1","TK Aphelion",3,None],["Secondary","Karma P-15",1,[]]],omitted=0)
        wait("cargo_frame",visible=True,mode="FOOT",state="OBSERVED",total=10,missionTotal=1,
            totals=[["Assets",5,0],["Goods",2,1],["Data",0,0],["Consumables",3,0]],
            rows=[["Goods","Building Schematic",2,1],["Assets","Graphene",5,0],["Consumables","Energy Cell",3,0]],omitted=0)
        wait("mission_frame",visible=True,mode="FOOT",state="OBSERVED",total=2,rows=display_rows(foot_missions["rows"]),omitted=0)
        send({**packet,"cargo":empty_backpack})
        wait("cargo_frame",visible=True,mode="FOOT",state="OBSERVED",total=0,missionTotal=0,rows=[],omitted=0)
        send({**packet,"targetLoadout":{**foot_equipment,"weapons":[]},"cargo":empty_backpack})
        wait("targetLoadout_frame",visible=True,mode="FOOT",state="FITTED",footRows=[["Suit","Dominator Suit",3,["Improved radar"]]],omitted=0)
        send({**packet,"targetLoadout":{"mode":"FOOT","state":"WAITING"},"cargo":{"mode":"FOOT","state":"WAITING"},"mission":{"mode":"FOOT","state":"WAITING"}})
        wait("targetLoadout_frame",visible=True,mode="FOOT",state="WAITING",footRows=[])
        wait("cargo_frame",visible=True,mode="FOOT",state="WAITING",total=None,rows=[],omitted=0)
        wait("mission_frame",visible=True,mode="FOOT",state="WAITING",rows=[])
        send(OFFLINE)
        wait("targetLoadout_frame",visible=False,state="STANDBY",rows=[])
        wait("cargo_frame",visible=False,mode="FOOT",state="OFFLINE",total=None,rows=[])
        wait("mission_frame",visible=False,mode="FOOT",state="OFFLINE",rows=[])
        proc.stdin.close();wait("exit",reason="stream_closed",visible=False)
        assert proc.wait(timeout=10)==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=10)
        if not proc.stdin.closed:proc.stdin.close()

    # All three additions run in the installed renderer, independently of
    # the old overlays. The local note survives a Scout disconnect; a lost
    # frame or capture gate still hides every window.
    cfg=defaults();cfg["enabled"]=True
    for i,key in enumerate(("miningIntel","notes","routeItinerary")):
        cfg=replace_panel(cfg,"surface",key,{"visible":True,"x":i*.30,"y":.10,"width":.38,"height":.78,"scale":.75})
    save(path,cfg)
    proc=subprocess.Popen(command+["--diagnostic","--unified","--studio-layout",str(path),"--studio-profile","surface"],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=cwd,env=env)
    events=Queue();backlog=[]
    Thread(target=read,daemon=True).start()
    try:
        wait("studio_layout",profile="surface")
        for key in ("miningIntel","notes","routeItinerary"):wait(key+"_ready",visible=False)
        # Keep the deterministic fixture short enough to verify the complete
        # actual DOM on a small Windows runner.
        utility_packet=deepcopy(projected)
        utility_packet["miningIntel"]={"body":site_body,"signal":3,"total":2,"rows":rank["rows"][:2]}
        utility_packet["navigation"]={**projected["navigation"],"navigationTargetCount":3,"remainingTargets":3}
        utility_packet["routeItinerary"]={k:v for k,v in itinerary.items() if k!="nextFuel"}
        utility_packet["routeItinerary"].update(remaining=3,rows=itinerary["rows"][:3])
        send(utility_packet)
        wait("miningIntel_frame",visible=True,state="NEAREST FIRST",rowCount=2,omitted=0)
        wait("notes_frame",visible=True,state="LOCAL",rowCount=2,omitted=0)
        wait("routeItinerary_frame",visible=True,state="GALAXY ROUTE",rowCount=3,omitted=0)
        send({**offline_notes,"notes":"Changed offline"})
        wait("notes_frame",visible=True,state="LOCAL",rowCount=1,omitted=0)
        wait("miningIntel_frame",visible=False,state="STANDBY",rowCount=0)
        wait("routeItinerary_frame",visible=False,state="STANDBY",rowCount=0)
        send(OFFLINE)
        wait("notes_frame",visible=False,state="LOCAL",rowCount=0)
        proc.stdin.close();wait("exit",reason="stream_closed",visible=False)
        assert proc.wait(timeout=10)==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=10)
        if not proc.stdin.closed:proc.stdin.close()
    # Independent surface and galaxy navigation can be active together. A
    # position gap/arrival must not change the route or leave a stale arrow.
    cfg=defaults();cfg["enabled"]=True
    for i,key in enumerate(("navigation","surfaceNavigation")):
        cfg=replace_panel(cfg,"surface",key,{"visible":True,"x":.03+i*.48,"y":.07,"width":.43,"height":.46,"scale":.75})
    save(path,cfg)
    proc=subprocess.Popen(command+["--diagnostic","--unified","--studio-layout",str(path),"--studio-profile","surface"],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=cwd,env=env)
    events=Queue();backlog=[]
    Thread(target=read,daemon=True).start()
    try:
        placements_seen=wait("studio_layout",profile="surface")["placements"]
        assert set(placements_seen)=={"navigation","surfaceNavigation"}
        assert placements_seen["navigation"]["rect"]!=placements_seen["surfaceNavigation"]["rect"]
        wait("surfaceNavigation_ready",visible=False)
        wait("frame",state="OFFLINE",visible=False)
        wait("surfaceNavigation_frame",state="OFFLINE",visible=False,pointer=False,check=False)
        coord={"id":"a"*32,"name":"Test canyon","system":name,"body":name+" A 1",
               "state":"active","distance":3490,"bearing":90,"relative":42}
        packet={**nav,"presentationPanels":["navigation","surfaceNavigation"],"coordinateNavigation":coord}
        send(packet)
        wait("frame",state="ROUTE ACTIVE",visible=True)
        wait("surfaceNavigation_frame",state="ACTIVE",visible=True,pointer=True,check=False)
        send({**packet,"coordinateNavigation":{**coord,"state":"held"}})
        wait("surfaceNavigation_frame",state="POSITION HELD",visible=True,pointer=True,check=False)
        send({**packet,"coordinateNavigation":{**coord,"state":"arrived","distance":0,"bearing":None,"relative":None}})
        wait("surfaceNavigation_frame",state="ARRIVED",visible=True,pointer=False,check=True)
        send({**packet,"coordinateNavigation":{**coord,"state":"active","system":"Wrong system"}})
        wait("surfaceNavigation_frame",state="STANDBY",visible=True,pointer=False,check=False)
        send({**packet,"navigation":{**packet["navigation"],"refuelPending":True}})
        wait("frame",state="REFUEL REQUIRED",visible=True)
        wait("surfaceNavigation_frame",state="ACTIVE",visible=True,pointer=True,check=False)
        # Race mode reuses this one window and cannot mutate the saved
        # coordinate target or galaxy route. Same gate targets animate;
        # sequential gates snap instead of flying across the viewport.
        race={"runId":"b"*32,"phase":"armed","state":"live","lap":1,"laps":2,"index":1,"count":5,
              "vehicle":"Ship","system":name,"body":name+" A 1","datum":"radius","gateRadius":70,"elapsed":None,
              "distance":680,"bearing":90,"relative":22,"heightError":35}
        def send_race(**kw):
            send({**packet,"raceGuidance":{**race,"observedAt":time.time(),**kw}})
        send_race()
        first=wait("surfaceNavigation_frame",state="ARMED",visible=True,race=True,ring=True,heading="R 22°",height="UP 35 m")
        send_race(relative=-19,heightError=-12)
        second=wait("surfaceNavigation_frame",state="ARMED",visible=True,race=True,ring=True,heading="L 19°",height="DOWN 12 m",snap=False)
        assert first["transform"]!=second["transform"]
        send_race(phase="running",index=2,elapsed=1.5,datum="terrain")
        wait("surfaceNavigation_frame",state="RACING",visible=True,race=True,ring=True)
        send_race(phase="running",index=2,state="height",datum="terrain",heightError=None)
        wait("surfaceNavigation_frame",state="HEIGHT REF WAIT",visible=True,race=True,ring=False)
        send_race(phase="running",index=2,relative=140)
        wait("surfaceNavigation_frame",state="RACING",visible=True,race=True,ring=False)
        send_race(phase="running",index=2,observedAt=time.time()-3)
        wait("surfaceNavigation_frame",state="POSITION WAIT",visible=True,race=True,ring=False)
        send_race(phase="finished",state="finished",index=5,elapsed=12.)
        wait("surfaceNavigation_frame",state="COMPLETE",visible=True,race=True,ring=False)
        send(packet)
        wait("surfaceNavigation_frame",state="ACTIVE",visible=True,pointer=True,check=False,race=False)
        send(OFFLINE)
        wait("surfaceNavigation_frame",state="OFFLINE",visible=False,pointer=False,check=False)
        wait("frame",state="OFFLINE",visible=False)
        proc.stdin.close();wait("exit",reason="stream_closed",visible=False)
        assert proc.wait(timeout=10)==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=10)
        if not proc.stdin.closed:proc.stdin.close()
    # Four dedicated instruments alone (no DSS or Navigation) must render,
    # verify health and clear on disconnect using the actual native child.
    cfg=defaults();cfg["enabled"]=True
    for i,key in enumerate(survey_keys):
        cfg=replace_panel(cfg,"exploration",key,{"visible":True,"x":.03+(i%2)*.48,"y":.03+(i//2)*.48,"width":.46,"height":.46,"scale":.75})
    screen=qt.primaryScreen().availableGeometry()
    cfg=replace_panel(cfg,"exploration","dss",{"visible":True,"x":.53,"y":.50,"width":min(.46,365/screen.width()),"height":min(.46,338/screen.height()),"scale":1.25})
    cfg=replace_panel(cfg,"exploration","exobiology",{"width":min(.46,365/screen.width()),"height":min(.46,338/screen.height()),"scale":1.25})
    save(path,cfg)
    proc=subprocess.Popen(command+["--diagnostic","--unified","--studio-layout",str(path),"--studio-profile","exploration"],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=cwd,env=env)
    events=Queue();backlog=[]
    Thread(target=read,daemon=True).start()
    try:
        wait("studio_layout",profile="exploration")
        for key in survey_keys:wait(key+"_ready",visible=False)
        wait("survey_ready",visible=False)
        send(director_payload)
        director=director_payload["survey"]["director"]
        expected=expected_director(director,director_payload["survey"]["system"])
        first=wait("survey_frame",state="LOCAL SCAN",visible=True,director=expected,fits=True)
        smaller=deepcopy(director_payload);sd=smaller["survey"]["director"];sd["bioTargets"]=sd["bioTargets"][:1];sd["bioTotal"]=1
        send(smaller)
        row=wait("survey_frame",state="LOCAL SCAN",visible=True,director=expected_director(sd,smaller["survey"]["system"]),fits=True)
        assert row["zoom"]==first["zoom"],(first,row)
        for mode in ("biology","cartography"):
            variant=deepcopy(director_payload);vd=variant["survey"]["director"];vd["mode"]=mode
            vd["mappingTargets"]=[] if mode=="biology" else vd["mappingTargets"]
            vd["bioTargets"]=[] if mode=="cartography" else vd["bioTargets"]
            send(variant)
            wait("survey_frame",state="LOCAL SCAN",visible=True,director=expected_director(vd,variant["survey"]["system"]),fits=True)
        print(json.dumps({"event":"combined_director_regression","mapping":3,"biology":3,"zoom":first["zoom"],"full_modes":True}),flush=True)
        send(survey_payload)
        wait("explorationSummary_frame",visible=True,expTotal="~12,500,000 Cr",expKnown="14 / 21",expBioWorlds="1")
        # Explicit FSS completion, rather than the body-count ratio, triggers
        # one native cue after successful fitting and visibility.
        fss=deepcopy(survey_payload);fss["survey"]["overview"].update(known=21,fssComplete=True)
        send(fss)
        wait("explorationSummary_frame",visible=True,expFss="FSS COMPLETE",scanCompletionPending=True)
        # Exploration uses the existing System/Off layout enum. A CI desktop
        # with reduced system motion still consumes the verified milestone;
        # the packaged WebEngine preview explicitly exercises the animation.
        cue=wait("scan_completion",visible=True,ghost=False)
        assert cue["status"] in ("animated","reduced-motion"),cue
        fss["survey"]["overview"]["estimate"]+=1
        send(fss)
        wait("explorationSummary_frame",visible=True,expFss="FSS COMPLETE",scanCompletionPending=False)
        send(survey_payload)
        wait("explorationSummary_frame",visible=True,expFss="")

        initial=wait("exobiology_frame",visible=True,bioSold="1,200,000 Cr",bioSamples="1 / 3",bioBearing="BEARING 270° · NORTH REF",bioRosterCount=2,bioScrollbars=False,fits=True)
        stable_zoom=initial["bioZoom"]
        wait("bodyIntelligence_frame",visible=True,bodyGravity="0.42 g",bodySignals="3",bodyClass="High Metal Content Body")
        wait("discoveryAlerts_frame",visible=True,discoveryRows="HMC · BIO SIGNALS",discoveryTarget=body,discoveryGain="3 BIO SIGNALS")
        wait("discoveryLog_frame",visible=True,logCount="1 EVENTS")
        burst=deepcopy(survey_payload)
        for i,atmosphere,shown in ((1,"thinCarbonDioxide","Thin Carbon Dioxide Atmosphere"),(2,"hot sulfur dioxide atmosphere","Hot Sulphur Dioxide Atmosphere"),(3,"none","No Atmosphere")):
            burst["survey"]["bodyIntel"].update(name=burst["survey"]["system"]+" Scan "+str(i),focus="last_observed",atmosphere=atmosphere)
            send(burst)
            wait("bodyIntelligence_frame",visible=True,bodyName=burst["survey"]["system"]+" Scan "+str(i),bodyFocus="LAST AVAILABLE SCAN",bodyAtmosphere=shown)
        dense=deepcopy(survey_payload)
        b=dense["survey"]["biology"]
        b.update(signals=6,species="Bacterium Alcyoneum",samples=2,baseEstimate=1658500,requiredMeters=500,nearestMeters=321.4,nearestBearing=270,rosterMore=2,roster=[
            {"genus":"Bacterium","species":"Bacterium Alcyoneum","status":"sampling","coverage":"identified_species","minBase":1658500,"maxBase":1658500},
            {"genus":"Frutexa","status":"genus_confirmed","coverage":"unfiltered_published_genus","minBase":1632500,"maxBase":10326000},
            {"genus":"Fungoida","status":"genus_confirmed","coverage":"partial_habitat_catalog","minBase":1670100,"maxBase":1670100},
            {"genus":"Tussock","species":"Tussock Cultro","status":"completed","coverage":"identified_species","minBase":1766600,"maxBase":1766600}])
        dense["survey"]["expedition"]["exobiology"]["uncertainValues"]=2
        complete=deepcopy(dense)
        cb=complete["survey"]["biology"];cb["samples"]=3;cb["roster"][0]["status"]="completed"
        for k in ("requiredMeters","nearestMeters","nearestBearing"):cb.pop(k,None)
        moving=deepcopy(dense);moving["survey"]["biology"]["nearestMeters"]=335.7
        for variant,expected_fields in ((dense,{"bioSamples":"2 / 3","bioRosterCount":4,"bioSpacing":"NEAREST SAMPLE 321.4 / 500 m"}),
            (moving,{"bioSamples":"2 / 3","bioRosterCount":4,"bioSpacing":"NEAREST SAMPLE 335.7 / 500 m"}),
            (complete,{"bioSamples":"3 / 3","bioRosterCount":4,"bioSpacing":"—"}),
            (survey_payload,{"bioSamples":"1 / 3","bioRosterCount":2}),
            (dense,{"bioSamples":"2 / 3","bioRosterCount":4,"bioSpacing":"NEAREST SAMPLE 321.4 / 500 m"})):
            send(variant)
            row=wait("exobiology_frame",visible=True,fits=True,bioScrollbars=False,**expected_fields)
            assert row["bioZoom"]==stable_zoom,(stable_zoom,row)
        print(json.dumps({"event":"bio_stable_layout_regression","zoom":stable_zoom,"rosters":[2,4,4,4,2,4],"scrollbars":False}),flush=True)
        updated_log=deepcopy(dense)
        discovery=updated_log["survey"]["discoveries"]
        discovery["count"]+=1
        send(updated_log)
        wait("discoveryLog_frame",visible=True,logCount="2 EVENTS")
        dimmed=deepcopy(updated_log)
        dimmed["survey"]["discoveries"]["banner"]["phase"]="dim"
        send(dimmed)
        wait("discoveryAlerts_frame",visible=True,discoveryRows="HMC · BIO SIGNALS",discoveryPhase="dim")
        expired=deepcopy(dimmed)
        del expired["survey"]["discoveries"]["banner"]
        send(expired)
        wait("discoveryAlerts_frame",visible=False,discoveryRows="—")
        send(OFFLINE)
        wait("bodyIntelligence_frame",visible=False,bodyGravity="—",bodyState="OFFLINE")
        wait("discoveryLog_frame",visible=False,logRows="—",logState="OFFLINE")
        wait("explorationSummary_frame",visible=False,expTotal="—",expState="OFFLINE")
        wait("exobiology_frame",visible=False,bioSold="—",bioBearing="—",bioState="OFFLINE")
        proc.stdin.close()
        native_counts=wait("render_dispatch")["panels"]
        assert set(native_counts)==set(exploration_keys) and all(v["dispatched"]>0 for v in native_counts.values())
        print(json.dumps({"event":"survey_native_dispatch_sample","panels":native_counts}),flush=True)
        wait("exit",reason="stream_closed",visible=False)
        assert proc.wait(timeout=10)==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=10)
        if not proc.stdin.closed:proc.stdin.close()
print("Unified preview: ten cross-mode windows, shared frame, profile budget, resource sample, verified health with and without Navigation, and EOF passed")
