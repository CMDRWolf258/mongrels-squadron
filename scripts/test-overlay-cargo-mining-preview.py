"""Exercise shared native inventory preview with qualified synthetic observations."""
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
from cargo_mining_frame import cargo_mining_frame
from qt_live_cargo_mining import instrument_html

nav=fixtures()[0][0]
now=datetime.now(timezone.utc)
def stamp(age): return (now-timedelta(seconds=age)).isoformat()
cargo={"vessel":"Ship","updatedAt":stamp(1),"used":284,"capacity":395,"free":111,"limpets":48,
       "items":[{"name":"Platinum","count":220,"missionCount":0},{"name":"Gold","count":16,"missionCount":4}],
       "stolenItems":[],"missionNeeds":[]}
session={"status":"active","startedAt":stamp(5400),"lastAt":stamp(2),"system":nav["currentSystem"],
         "elapsedSeconds":5400,"refinedTons":220,"refinedPerHour":146.7,
         "refined":[{"name":"Platinum","count":220}],"surfacePickups":[],
         "outputValue":55000000,"revenuePerHour":36666667,
         "priceSource":{"station":"Port","system":nav["currentSystem"],"timestamp":stamp(100)}}
state={"system":{"name":nav["currentSystem"]},"cargo":cargo,"miningSession":session}
projected=cargo_mining_frame(state,connected=True,age=0,now=now)
both={**nav,"cargo":projected["cargo"],"miningSession":projected["miningSession"]}
for kind in ("cargo","miningSession"):
    assert "cargoMiningFixture" not in instrument_html(root,kind)
layout={"masterVisible":True,"panels":{key:{"visible":True,"profiles":["mining"]} for key in ("cargo","miningsession")}}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"mining"}),
    layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
    last_scout_success_monotonic=time.monotonic(),target_scan_status={})
observed=capture_panels(app,None,inventory=True)
assert observed["cargo"]==projected["cargo"] and observed["miningSession"]==projected["miningSession"]
layout["panels"]["cargo"]["visible"]=False
assert "cargo" not in capture_panels(app,None,inventory=True)
assert "miningSession" in capture_panels(app,None,inventory=True)
layout["panels"]["cargo"]["visible"]=True
app.target_scan_status={"phase":"capturing"}
assert not any(k in capture_panels(app,None,inventory=True) for k in ("cargo","miningSession"))
app.target_scan_status={}
app.snapshot.connected=False
assert "cargo" not in capture_panels(app,None,inventory=True)
assert "miningSession" not in capture_panels(app,None,inventory=True)
if "--offline" in sys.argv: raise SystemExit(0)
proc=subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic","--inventory"],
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
    wait("cargo_ready",visible=False)
    wait("miningSession_ready",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    wait("cargo_frame",cargoState="OFFLINE",visible=False)
    wait("miningSession_frame",miningState="OFFLINE",visible=False)
    send(both)
    wait("frame",state="ROUTE ACTIVE",visible=True)
    wait("cargo_frame",cargoState="OBSERVED HOLD",hold="284 / 395 t",free="111 t",visible=True)
    wait("miningSession_frame",miningState="ACTIVE",refined="220 t",rate="146.7 t/h",output="55,000,000 Cr",visible=True)
    # Accepted advisory arrives on the same pipe, never changes actual hold.
    flight={"version":1,"copiedAt":datetime.now(timezone.utc).isoformat(),"stage":"acquisition","title":"Supply run","origin":"Diaba / market",
            "destination":"Construction depot","carrier":"","stageTotal":350,"firstLoadTotal":150,
            "rows":[{"commodity":"Platinum","tons":150,"aboard":220}],
            "observation":{"used":284,"capacity":395,"free":111,"statusAt":datetime.now(timezone.utc).isoformat()}}
    send({**both,"logisticsFlight":flight})
    wait("cargo_frame",cargoState="OBSERVED HOLD",hold="284 / 395 t",free="111 t",visible=True,flightVisible=True,flightWarning=True)
    send({**both,"logisticsFlight":{**flight,"observation":None,"rows":[{"commodity":"Platinum","tons":150}]}})
    wait("cargo_frame",visible=True,flightVisible=True,flightWarning=False)
    send(both)
    wait("cargo_frame",visible=True,flightVisible=False)
    # New additive split is optional on the wire but must render accurately.
    send({**both,"miningSession":{**projected["miningSession"],"shipRefinedTons":85,"surfaceRefinedTons":135}})
    wait("miningSession_frame",miningState="ACTIVE",refined="220 t",refinedSource="SHIP 85 t · SURFACE 135 t",visible=True)
    # Simulate the real Scout sidecar transition: a selected instrument
    # remains visible with neutral placeholders until the next manifest.
    send({**nav,"presentationPanels":["cargo"]})
    wait("cargo_frame",cargoState="OFFLINE",visible=True,ghost=True)
    send({**both,"presentationPanels":["cargo"]})
    wait("cargo_frame",cargoState="OBSERVED HOLD",hold="284 / 395 t",visible=True,ghost=False)
    large=cargo_mining_frame({**state,"cargo":{**cargo,"items":[{"name":"Material "+str(i),"count":1,"missionCount":0} for i in range(12)],
            "missionNeeds":[{"name":"Material "+str(i),"faction":"Example","inHold":0,"remaining":1,"stillNeeded":1} for i in range(12)]}},connected=True,age=0,now=now)
    send({**both,"cargo":large["cargo"]})
    row=wait("cargo_frame",cargoState="OBSERVED HOLD",hold="284 / 395 t",visible=True)
    assert 0<sum(row["counts"].values())<24
    send({**nav,"miningSession":{**projected["miningSession"],"status":"ended","priceSource":None}})
    wait("cargo_frame",cargoState="OFFLINE",visible=False)
    wait("miningSession_frame",miningState="LAST SESSION",output="—",visible=True)
    send(both)
    wait("cargo_frame",cargoState="OBSERVED HOLD",visible=True)
    wait("miningSession_frame",miningState="ACTIVE",visible=True)
    wait("cargo_frame",timeout=8,cargoState="OFFLINE",visible=False)
    wait("miningSession_frame",miningState="OFFLINE",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    send(both)
    wait("cargo_frame",cargoState="OBSERVED HOLD",visible=True)
    wait("miningSession_frame",miningState="ACTIVE",visible=True)
    proc.stdin.close()
    wait("exit",reason="stream_closed",visible=False)
    assert proc.wait(timeout=10)==0
    print("Inventory preview: cargo and mining independent, bounded manifest, pricing, expiry and EOF passed")
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if not proc.stdin.closed: proc.stdin.close()
