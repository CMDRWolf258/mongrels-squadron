"""Single-source cross-mode preview: selected panels, bounded transport and actual windows."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from queue import Queue,Empty
from threading import Thread,RLock
from types import SimpleNamespace
import json,subprocess,sys,time,tempfile,io,os,shutil
root=Path(__file__).resolve().parents[1]
lab=root/"experiments/overlay-renderer"
sys.path.insert(0,str(lab))
from frame_transport import encode,decode,OFFLINE,LatestFrame,read_stream,UNIFIED_MAX_BYTES,MAX_BYTES
from host import fixtures
from live_navigation_bridge import capture_panels
from studio_layout import defaults,replace_panel,save,PANELS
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
keys=("navigation","scoutBoard","scoutNearby","localIntel","factionAlerts","orderAlerts")
layout={"masterVisible":True,"panels":{k:{"visible":True,"profiles":["combat"]} for k in ("scoutboard","scoutnearby","alerts","orderalerts")}}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),
    layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
    last_scout_success_monotonic=time.monotonic(),target_scan_status={})
frame=capture_panels(app,None,selected=keys)
assert all(k in frame for k in keys[1:])
assert not any(k in frame for k in ("own","carrier","mining","survey","cargo","mission","trade"))
assert decode(encode(frame,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==frame
layout["panels"]["alerts"]["visible"]=False
assert "factionAlerts" not in capture_panels(app,None,selected=keys)
layout["panels"]["alerts"]["visible"]=True
app.target_scan_status={"phase":"capturing"}
assert not any(k in capture_panels(app,None,selected=keys) for k in keys[1:])
app.target_scan_status={}
# Wider transport must be explicit and still fail closed.
box=LatestFrame(limit=UNIFIED_MAX_BYTES)
assert box.push(encode(frame,UNIFIED_MAX_BYTES))
assert not box.push(b"x"*(UNIFIED_MAX_BYTES+2)) and box.current()==OFFLINE
read_stream(io.BytesIO(encode(frame,UNIFIED_MAX_BYTES)),box)
assert box.closed
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"layout.json"
    config=defaults();config["enabled"]=True
    for i,key in enumerate(keys):
        config=replace_panel(config,"combat",key,{"visible":True,"x":(i%3)/3,"y":(i//3)*.5,
            "width":.32,"height":.49,"scale":.75})
    assert selected_keys(config,"combat")==keys
    too_many=replace_panel(config,"combat","own",{"visible":True})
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
    try: supervisor.desired()
    except ValueError: pass
    else: raise AssertionError("supervisor budget ignored")
    save(path,config)
    # The saved position for another profile must not replace the current
    # render generation; a position change to its active profile must.
    original=supervisor.desired()[0]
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
        assert check.returncode==0 and result["ok"] and result["packaged"]
        assert set(result["templates"])==set(PANELS)
        assert result["rendered"]==["navigation","factionAlerts","bounties","miningCompass","target"]
        assert result["issuerBountyPreview"] and result["targetAlertPreview"] and result["targetAlertLive"]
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
    try:
        applied=wait("studio_layout",profile="combat")["placements"]
        assert set(applied)==set(keys)
        assert len({tuple(v["rect"]) for v in applied.values()})==6
        for k in keys[1:]: wait(k+"_ready",visible=False)
        wait("frame",state="OFFLINE",visible=False)
        for k in keys[1:]: wait(k+"_frame",state="OFFLINE",visible=False)
        send({**nav,**{k:frame[k] for k in keys[1:]}})
        wait("frame",visible=True)
        for k in keys[1:]:
            wait(k+"_frame",state="JOURNAL OBSERVED" if k=="localIntel" else "CURRENT",visible=True)
        # Sample actual child tree during active frames, not an estimate of game FPS.
        rootproc=psutil.Process(proc.pid)
        samples=[]
        prior={}
        started=time.monotonic()
        for i in range(12):
            changing={**frame['factionAlerts'],'alerts':[ {**frame['factionAlerts']['alerts'][0], 'title':'Critical warning '+str(i)} ]}
            send({**nav,**{k:frame[k] for k in keys[1:]},'factionAlerts':changing})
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
        print(json.dumps({"event":"unified_resource_sample","windows":6,"samples":len(samples),
            "peak_summed_rss_mib":round(max(s[0] for s in samples)/1048576,1),
            "observed_cpu_core_equivalents":round(sum(s[1] for s in samples)/elapsed,3),
            "peak_processes":max(s[2] for s in samples)}),flush=True)
        send(OFFLINE)
        wait("frame",state="OFFLINE",visible=False)
        for k in keys[1:]: wait(k+"_frame",state="OFFLINE",visible=False)
        proc.stdin.close()
        wait("exit",reason="stream_closed",visible=False)
        assert proc.wait(timeout=10)==0
    finally:
        if proc.poll() is None: proc.kill();proc.wait(timeout=10)
        if not proc.stdin.closed: proc.stdin.close()
print("Unified preview: six cross-mode windows, shared frame, profile budget, resource sample and EOF passed")
