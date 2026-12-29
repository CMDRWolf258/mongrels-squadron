"""Actual shared combat preview and source-side visibility regressions."""
from pathlib import Path
from queue import Queue, Empty
from threading import Thread,RLock
from types import SimpleNamespace
from datetime import datetime,timezone
import json,subprocess,sys,time
root=Path(__file__).resolve().parents[1]
lab=root/"experiments/overlay-renderer"
sys.path.insert(0,str(lab))
from frame_transport import encode,decode,OFFLINE
from host import fixtures
from qt_live_combat import combat_html
from live_navigation_bridge import capture_panels

nav=fixtures()[0][0]
own={"verifiedShip":True,"telemetryMode":"OBSERVED",
     "ship":{"name":"Triad","type":"Corsair","hullHealth":87,"shieldsUp":True,"fuelCapacity":16},
     "status":{"pips":[2.5,1.5,2],"cargo":0,"fuelMain":10}}
target={"verifiedTarget":True,"pilotName":"Contact","ship":"Chieftain",
        "legalStatus":"Wanted","bounty":186000}
both={**nav,"own":own,"target":target}
for kind,other in (("own","Target preview"),("target","Own ship preview")):
    html=combat_html(root,kind)
    assert "shipCombatFixture" not in html and 'aria-label="'+other+'"' not in html
state={"system":{"name":nav["currentSystem"]},"target":{**target,"locked":True,
       "timestamp":datetime.now(timezone.utc).isoformat()}}
layout={"masterVisible":True,"panels":{key:{"visible":True,"profiles":["combat"]} for key in ("own","target")}}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),
                    layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
                    last_scout_success_monotonic=time.monotonic(),target_scan_status={},
                    own_ship_display=lambda s:(own["ship"],own["status"],""))
frame=capture_panels(app,None,combat=True)
assert frame["own"]==own and frame["target"]==target
app.target_scan_status={"phase":"capturing"}
assert "own" not in capture_panels(app,None,combat=True)
app.target_scan_status={}
layout["panels"]["target"]["visible"]=False
assert "target" not in capture_panels(app,None,combat=True)
# Loadout projection is available without selecting the existing target overlay.
from combat_frame import sanitize_loadout
from qt_live_combat import loadout_html
loadout={"state":"OBSERVED","pilotName":"Contact","ship":"Chieftain","groups":{"offense":[{"name":"Rail Gun","count":2}],"defense":[],"special":[]}}
app.target_loadout_observation=lambda:loadout
packet=capture_panels(app,None,selected=("targetLoadout",))
assert packet["targetLoadout"]==loadout and "target" not in packet
assert decode(encode(packet),16384)["targetLoadout"]==loadout
assert sanitize_loadout({**loadout,"groups":{"offense":[{"name":"Rail Gun","count":False}]}},True) is None
app.snapshot.data["target"]["locked"]=False
assert "targetLoadout" not in capture_panels(app,None,selected=("targetLoadout",))
app.snapshot.data["target"]["locked"]=True
app.target_scan_status={"phase":"capturing"}
assert capture_panels(app,None,selected=("targetLoadout","navigation"))==OFFLINE
assert "SYNTHETIC PREVIEW" not in loadout_html(root)
app.target_scan_status={}
if "--offline" in sys.argv:
    raise SystemExit(0)
proc=subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic","--combat"],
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
    for event in ("ready","own_ready","target_ready"):
        wait(event,visible=False)
    for event in ("frame","own_frame","target_frame"):
        wait(event,state="OFFLINE",visible=False)
    send(both)
    wait("frame",state="ROUTE ACTIVE",visible=True)
    wait("own_frame",state="OBSERVED",visible=True,fuelPercent="63%")
    wait("target_frame",state="OBSERVED",visible=True)
    send({**both,"own":{**own,"status":{**own["status"],"massLocked":True,"silentRunning":False}}})
    wait("own_frame",state="OBSERVED",visible=True,silentRunning=False,massLocked=True)
    send({**both,"own":{**own,"status":{**own["status"],"massLocked":True,"silentRunning":True}}})
    wait("own_frame",state="OBSERVED",visible=True,silentRunning=True,massLocked=True)
    send({**both,"own":{**own,"status":{**own["status"],"massLocked":True,"silentRunning":False}}})
    wait("own_frame",state="OBSERVED",visible=True,silentRunning=False,massLocked=True)
    send({**nav,"own":{**own,"telemetryMode":"LAST OBSERVED"}})
    wait("own_frame",state="LAST OBSERVED",visible=True)
    wait("target_frame",state="OFFLINE",visible=False)
    send({**nav,"own":{**own,"telemetryMode":"TELEMETRY UNAVAILABLE"},"target":target})
    wait("own_frame",state="TELEMETRY UNAVAILABLE",visible=True)
    wait("target_frame",state="OBSERVED",visible=True)
    wait("own_frame",timeout=8,state="OFFLINE",visible=False)
    wait("target_frame",state="OFFLINE",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    send(both)
    wait("own_frame",state="OBSERVED",visible=True)
    wait("target_frame",state="OBSERVED",visible=True)
    proc.stdin.close()
    wait("exit",reason="stream_closed",visible=False)
    assert proc.wait(timeout=10)==0
    print("Combat preview: ship/target, retained/unavailable, independent hide, expiry, recovery and EOF passed")
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if not proc.stdin.closed: proc.stdin.close()
