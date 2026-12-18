"""Test opt-in saved layout application, profile gates and native geometry."""
from pathlib import Path
from queue import Queue,Empty
from threading import Thread,RLock
from types import SimpleNamespace
import json,subprocess,sys,tempfile,time
root=Path(__file__).resolve().parents[1]
lab=root/"experiments/overlay-renderer"
sys.path.insert(0,str(lab))
from studio_layout import defaults,replace_panel,save
from studio_runtime import placements,studio_args
from studio_opacity import defaults as default_opacity,save as save_opacity
from live_navigation_bridge import NavigationPreview
from frame_transport import encode,OFFLINE
from alerts_frame import alerts_frame
from host import fixtures
from datetime import datetime,timezone

assert studio_args(["--alerts","--studio-layout","x","--studio-profile","combat"])==(["--alerts"],"x","combat")
for invalid in (["--studio-layout"],["--studio-profile","combat"],["--studio-layout","x","--studio-profile","bad"],["--studio-layout","","--studio-profile","combat"]):
    try: studio_args(invalid)
    except ValueError: pass
    else: raise AssertionError("invalid arguments accepted")
layout={"masterVisible":True}
app=SimpleNamespace(store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),layout_snapshot=lambda:layout)
preview=NavigationPreview(app,alerts=True,studio_path="unused",studio_profile="combat")
assert preview.studio_visible()
app.store.data["profile"]="navigation"
assert not preview.studio_visible()
app.store.data["profile"]="combat"
layout["masterVisible"]=False
assert not preview.studio_visible()

with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio.json"
    config=defaults()
    save(path,config)
    try: placements(path,"combat",["navigation"],{"wide":(0,0,1920,1080)},"wide")
    except ValueError: pass
    else: raise AssertionError("disabled layout accepted")
    config["enabled"]=True
    config=replace_panel(config,"combat","navigation",{"visible":True,"width":.10,"height":.10,"scale":1.5,"appearance":"glass","motion":"off"})
    config=replace_panel(config,"combat","factionAlerts",{"visible":True,"screen":"missing-monitor","x":.5,"width":.45,"height":.95,"scale":.75,"appearance":"contrast"})
    save(path,config)
    opacity=default_opacity();opacity["combat"]["navigation"]=.6
    save_opacity(path,opacity)
    resolved=placements(path,"combat",["navigation","factionAlerts","orderAlerts"],{"wide":(0,0,1920,1080)},"wide")
    assert set(resolved)=={"navigation","factionAlerts"}
    assert resolved["factionAlerts"]["fallback"]
    proc=subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic","--alerts","--studio-layout",str(path),"--studio-profile","combat"],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    events=Queue()
    def read():
        for raw in proc.stdout:
            try: events.put(json.loads(raw))
            except (ValueError,UnicodeError): pass
    Thread(target=read,daemon=True).start()
    backlog=[]
    seen=[]
    def wait(event,timeout=15,**fields):
        def match(row): return row.get("event")==event and all(row.get(k)==v for k,v in fields.items())
        for i,row in enumerate(backlog):
            if match(row): return backlog.pop(i)
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            try: row=events.get(timeout=max(.01,end-time.monotonic()))
            except Empty: break
            seen.append(row)
            print(json.dumps(row),flush=True)
            if match(row): return row
            if row.get("event")=="exit": raise AssertionError(str(row))
            backlog.append(row)
        raise AssertionError("missing event "+str((event,fields)))
    def send(frame):
        proc.stdin.write(encode(frame));proc.stdin.flush()
    try:
        applied=wait("studio_layout",profile="combat")["placements"]
        assert set(applied)=={"navigation","factionAlerts"}
        assert applied["factionAlerts"]["fallback"] is True
        for title,key in (("Mongrel HUD | Advanced Navigation Preview","navigation"),("Mongrel HUD | Advanced Faction Alerts","factionAlerts")):
            row=wait("studio_window",title=title,visible=False)
            assert row["rect"]==applied[key]["rect"]
            assert abs(row["scale"]-(1.5 if key=="navigation" else .75))<.01
            assert abs(row["opacity"]-(.6 if key=="navigation" else 1.0))<.01
        wait("factionAlerts_ready",visible=False)
        wait("frame",state="OFFLINE",visible=False)
        nav=fixtures()[0][0]
        now=datetime.now(timezone.utc)
        data=alerts_frame({"siteFeedStatus":{"ok":True},"siteFeed":{"generatedAt":now.isoformat(),"alerts":[
            {"type":"faction","title":"Warning","severity":"critical","acknowledged":False},
            {"type":"orders","title":"Order","severity":"info","acknowledged":False}]}},connected=True,age=0,now=now)
        send({**nav,"factionAlerts":data["factionAlerts"],"orderAlerts":data["orderAlerts"]})
        wait("studio_auto_fit",title="Mongrel HUD | Advanced Navigation Preview")
        wait("frame",visible=True)
        wait("factionAlerts_frame",state="CURRENT",critical=1,visible=True)
        send(OFFLINE)
        wait("frame",state="OFFLINE",visible=False)
        wait("factionAlerts_frame",state="OFFLINE",visible=False)
        proc.stdin.close()
        wait("exit",reason="stream_closed",visible=False)
        assert proc.wait(timeout=10)==0
        assert not any(row["event"].startswith("orderAlerts") for row in seen)
    finally:
        if proc.poll() is None:
            proc.kill();proc.wait(timeout=10)
        if not proc.stdin.closed: proc.stdin.close()
print("Studio runtime: explicit layout opt-in, native geometry, scale, independent visibility, profile gate and shutdown passed")
