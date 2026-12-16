"""Local output-only preview of existing Raven logistics observations."""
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
from logistics_frame import project_logistics
from qt_live_logistics import logistics_html

nav=fixtures()[0][0]
cart={"enabled":True,"mode":"automatic","autoVisible":True,
      "projects":[{"name":"Facility","system":"Diaba","buildType":"Outpost"}],
      "showShip":True,"showCarrier":True,"remaining":1000,"collectionTrips":1,"deliveryTrips":2,
      "rows":[{"name":"Steel","key":"steel","category":"Metals","need":600,"ship":700,"carrier":0,
               "fulfilled":True,"available":True},
              {"name":"Computer Components","key":"computer","category":"Technology","need":400,
               "ship":0,"carrier":None,"fulfilled":False,"available":False}]}
current=project_logistics(cart,True)
saved=project_logistics({**cart,"offlineSnapshot":True},False)
layout={"masterVisible":True,"panels":{"colonization":{"visible":True,"profiles":["navigation"]}}}
state={"system":{"name":nav["currentSystem"]},"colonization":cart}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"navigation"}),
                    layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
                    last_scout_success_monotonic=time.monotonic(),target_scan_status={})
assert "logisticsFixture" not in logistics_html(root)
assert capture_panels(app,None,logistics=True)["logistics"]==current
cart["autoVisible"]=False
assert "logistics" not in capture_panels(app,None,logistics=True)
cart["mode"]="continuous"
assert capture_panels(app,None,logistics=True)["logistics"]==current
layout["masterVisible"]=False
assert "logistics" not in capture_panels(app,None,logistics=True)
layout["masterVisible"]=True
app.target_scan_status={"phase":"capturing"}
assert "logistics" not in capture_panels(app,None,logistics=True)
app.target_scan_status={}
app.snapshot.connected=False
assert "logistics" not in capture_panels(app,None,logistics=True)
cart["offlineSnapshot"]=True
assert capture_panels(app,None,logistics=True)["logistics"]==saved
if "--offline" in sys.argv: raise SystemExit(0)

proc=subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic","--logistics"],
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
    wait("logistics_ready",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    wait("logistics_frame",state="OFFLINE",visible=False)
    send({**nav,"logistics":current})
    wait("frame",state="ROUTE ACTIVE",visible=True)
    wait("logistics_frame",state="CURRENT",remaining="1,000 t",rows=2,visible=True)
    large=project_logistics({**cart,"offlineSnapshot":False,
          "remaining":24,"rows":[{"name":"Material "+str(i),"category":"Metals","need":1,
                 "ship":0,"carrier":0} for i in range(24)]},True)
    send({**nav,"logistics":large})
    event=wait("logistics_frame",state="CURRENT",remaining="24 t",visible=True)
    assert 0<event["rows"]<24
    send({"schema":1,"connected":False,"logistics":saved})
    wait("logistics_frame",state="SAVED / UNVERIFIED",remaining="1,000 t",collectionTrips="—",visible=True)
    wait("frame",state="OFFLINE",visible=False)
    wait("logistics_frame",timeout=8,state="OFFLINE",visible=False)
    send({**nav,"logistics":current})
    wait("logistics_frame",state="CURRENT",remaining="1,000 t",visible=True)
    send(nav)
    wait("logistics_frame",state="OFFLINE",visible=False)
    send({**nav,"logistics":current})
    wait("logistics_frame",state="CURRENT",remaining="1,000 t",visible=True)
    proc.stdin.close()
    wait("exit",reason="stream_closed",visible=False)
    assert proc.wait(timeout=10)==0
    print("Logistics preview: adaptive manifest, source totals, saved/offline, visibility, expiry and EOF passed")
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if not proc.stdin.closed: proc.stdin.close()
