"""Native output-only Scout Intelligence window qualification."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from queue import Queue,Empty
from threading import Thread,RLock
from types import SimpleNamespace
import json,subprocess,sys,time
root=Path(__file__).resolve().parents[1]
lab=root/"experiments/overlay-renderer"
sys.path.insert(0,str(lab))
from frame_transport import encode
from host import fixtures
from live_navigation_bridge import capture_panels
from scout_intel_frame import scout_intel_frame
from qt_live_scout_intel import intel_html
nav=fixtures()[0][0]
name=nav["currentSystem"]
now=datetime.now(timezone.utc)
stamp=(now-timedelta(seconds=1)).isoformat()
state={"system":{"name":name,"address":"123","starPos":[0,0,0]},
       "siteFeedStatus":{"ok":True},"siteFeed":{"generatedAt":stamp,"scout":{
       "summary":{"available":2,"claimed":1,"priority":1},"jobs":[
       {"system":"Near","coords":[3,4,0],"rewardMillions":4,"status":"open"},
       {"system":"Far","coords":[10,0,0],"rewardMillions":8,"status":"priority","claimMine":True}]}},
       "journalSystem":{"system":name,"address":"123","timestamp":stamp,"securityLocalized":"High",
       "governmentLocalized":"Democracy","population":0,"factions":[{"name":"Faction","influence":42.5}]}}
data=scout_intel_frame(state,connected=True,age=0,now=now)
for k in ("scoutBoard","scoutNearby","localIntel"): assert "scoutIntelFixture" not in intel_html(root,k)
layout={"masterVisible":True,"panels":{k:{"visible":True,"profiles":["combat"]} for k in ("scoutboard","scoutnearby")}}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),
    layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
    last_scout_success_monotonic=time.monotonic(),target_scan_status={})
f=capture_panels(app,None,intel=True)
assert f["scoutBoard"]==data["scoutBoard"] and f["scoutNearby"]==data["scoutNearby"]
assert "localIntel" not in f
f=capture_panels(app,None,local_intel=True)
assert f["localIntel"]==data["localIntel"] and "scoutBoard" not in f
layout["panels"]["scoutboard"]["visible"]=False
assert "scoutBoard" not in capture_panels(app,None,intel=True)
assert "scoutNearby" in capture_panels(app,None,intel=True)
layout["panels"]["scoutboard"]["visible"]=True
layout["masterVisible"]=False
assert "localIntel" not in capture_panels(app,None,local_intel=True)
assert "scoutNearby" not in capture_panels(app,None,intel=True)
layout["masterVisible"]=True
app.target_scan_status={"phase":"capturing"}
assert "localIntel" not in capture_panels(app,None,local_intel=True)
assert "scoutBoard" not in capture_panels(app,None,intel=True)
app.target_scan_status={}
app.snapshot.connected=False
stale=capture_panels(app,None,intel=True)
assert stale["scoutBoard"]["state"]=="STALE / UNVERIFIED" and "scoutNearby" not in stale
assert "localIntel" not in capture_panels(app,None,local_intel=True)
if "--offline" in sys.argv: raise SystemExit(0)
def qualify(mode,keys,exercise):
    proc=subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic",mode],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    events=Queue()
    def read():
        for raw in proc.stdout:
            try: events.put(json.loads(raw))
            except (ValueError,UnicodeError): pass
    Thread(target=read,daemon=True).start()
    backlog=[]
    def wait(event,timeout=15,**fields):
        def match(row):
            return row.get("event")==event and all(row.get(k)==v for k,v in fields.items())
        for i,row in enumerate(backlog):
            if match(row): return backlog.pop(i)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            try: row=events.get(timeout=max(.01,deadline-time.monotonic()))
            except Empty: break
            print(json.dumps(row),flush=True)
            if match(row): return row
            if row.get("event")=="exit": raise AssertionError("unexpected exit: "+str(row))
            backlog.append(row)
        raise AssertionError("missing event: "+str((event,fields)))
    def send(frame):
        proc.stdin.write(encode(frame))
        proc.stdin.flush()
    try:
        wait("ready",visible=False)
        for k in keys:
            wait(k+"_ready",visible=False)
            wait(k+"_frame",state="OFFLINE",visible=False)
        wait("frame",state="OFFLINE",visible=False)
        exercise(send,wait)
        proc.stdin.close()
        wait("exit",reason="stream_closed",visible=False)
        assert proc.wait(timeout=10)==0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)
        if not proc.stdin.closed: proc.stdin.close()
def network(send,wait):
    both={**nav,"scoutBoard":data["scoutBoard"],"scoutNearby":data["scoutNearby"]}
    send(both)
    wait("scoutBoard_frame",state="CURRENT",available="2",visible=True)
    wait("scoutNearby_frame",state="CURRENT",origin="FROM "+name+" · LOCAL SYSTEM",visible=True)
    send(stale)
    wait("scoutBoard_frame",state="STALE / UNVERIFIED",available="—",visible=True)
    wait("scoutNearby_frame",state="OFFLINE",visible=False)
    send(both)
    wait("scoutBoard_frame",state="CURRENT",visible=True)
    wait("scoutNearby_frame",state="CURRENT",visible=True)
    wait("scoutBoard_frame",timeout=8,state="OFFLINE",visible=False)
    wait("scoutNearby_frame",state="OFFLINE",visible=False)
def local(send,wait):
    live={**nav,"localIntel":data["localIntel"]}
    send(live)
    wait("localIntel_frame",state="JOURNAL OBSERVED",system=name,visible=True)
    send({**live,"currentSystem":"Different"})
    wait("localIntel_frame",state="OFFLINE",visible=False)
    send(live)
    wait("localIntel_frame",state="JOURNAL OBSERVED",visible=True)
    wait("localIntel_frame",timeout=8,state="OFFLINE",visible=False)
qualify("--intel",("scoutBoard","scoutNearby"),network)
qualify("--local-intel",("localIntel",),local)
print("Scout Intelligence native modes: visibility, stale evidence, system change, expiry and EOF passed")
