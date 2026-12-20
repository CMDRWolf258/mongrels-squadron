"""Exercise the shared native carrier preview, without game or network I/O."""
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
from qt_live_carrier import carrier_html

nav=fixtures()[0][0]
owner="123456"
route={"status":"active","paused":False,"completedJumps":7,"totalJumps":18,
       "remainingJumps":11,"destination":"Diaba","nextSystem":"Next",
       "remainingDistance":4280,"estimatedTritiumRemaining":1036}
timing={"status":"plotted","estimated":True,"source":"owner","remainingSeconds":547,
        "padStatus":"upcoming","padRemainingSeconds":347,"destinationSystem":"Next"}
carrier={"verifiedOwner":True,"route":route,"timing":timing}
frame={**nav,"carrier":carrier}
assert "carrierFixture" not in carrier_html(root)
layout={"masterVisible":True,"panels":{"navcarrier":{"visible":True,"profiles":["navigation"]}}}
state={"system":{"name":nav["currentSystem"]},"ownerCarrier":{"carrierId":owner}}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"navigation"}),
                    layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
                    last_scout_success_monotonic=time.monotonic(),target_scan_status={})
app.carrier_preview_observation=lambda ident:{"live_id":owner,"journey_id":owner,"live":timing,"journey":route}
assert capture_panels(app,None,carrier=True)["carrier"]==carrier
layout["masterVisible"]=False
assert "carrier" not in capture_panels(app,None,carrier=True)
layout["masterVisible"]=True
app.target_scan_status={"phase":"capturing"}
assert "carrier" not in capture_panels(app,None,carrier=True)
app.target_scan_status={}
state["ownerCarrier"]={"carrierId":"654321"}
assert "carrier" not in capture_panels(app,None,carrier=True)
state["ownerCarrier"]={"carrierId":owner}
def replace_snapshot(ident):
    app.snapshot=SimpleNamespace(data=state,connected=True)
    return {"live_id":owner,"journey_id":owner,"live":timing,"journey":route}
app.carrier_preview_observation=replace_snapshot
assert capture_panels(app,None,carrier=True)["carrier"]==carrier
def replace_owner(ident):
    app.snapshot=SimpleNamespace(data={**state,"ownerCarrier":{"carrierId":"654321"}},connected=True)
    return {"live_id":owner,"journey_id":owner,"live":timing,"journey":route}
app.carrier_preview_observation=replace_owner
assert "carrier" not in capture_panels(app,None,carrier=True)
from qt_live_carrier import carrier_scope
assert carrier_scope(frame)==carrier_scope({**frame,"carrier":{**carrier,"timing":{**timing,"remainingSeconds":546}}})
assert carrier_scope(frame)==carrier_scope({**frame,"carrier":{**carrier,"timing":{**timing,"status":"lockdown","estimated":True}}})
assert carrier_scope(frame)==carrier_scope({**frame,"carrier":{**carrier,"route":{**route,"completedJumps":route["completedJumps"]+1}}})
assert carrier_scope(frame)!=carrier_scope({**frame,"carrier":{**carrier,"route":{**route,"destination":"Different"}}})
if "--offline" in sys.argv: raise SystemExit(0)
proc=subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic","--carrier"],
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
def send(value):
    proc.stdin.write(encode(value))
    proc.stdin.flush()
try:
    wait("ready",visible=False)
    wait("carrier_ready",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    wait("carrier_frame",state="OFFLINE",visible=False)
    send(frame)
    wait("frame",state="ROUTE ACTIVE",visible=True)
    wait("carrier_frame",state="OWNER SCOPED",clock="09:07",progress="7 / 18",visible=True)
    send({**frame,"carrier":{**carrier,"timing":{**timing,"remainingSeconds":546,"padRemainingSeconds":346}}})
    wait("carrier_frame",clock="09:06",progress="7 / 18",visible=True)
    send({**frame,"carrier":{**carrier,"timing":{"status":"transit","estimated":True,
         "source":"owner","remainingSeconds":75,"padStatus":"locked"}}})
    wait("carrier_frame",phaseName="IN TRANSIT (EST.)",progress="7 / 18",visible=True)
    send({**frame,"carrier":{**carrier,"timing":{"status":"ready","estimated":False,"source":"owner","remainingSeconds":0}}})
    wait("carrier_frame",phaseName="READY TO JUMP",evidence="JOURNAL OBSERVED",visible=True)
    send(nav)
    wait("carrier_frame",state="OFFLINE",visible=False)
    send(frame)
    wait("carrier_frame",clock="09:07",visible=True)
    wait("carrier_frame",timeout=8,state="OFFLINE",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    send(frame)
    wait("carrier_frame",clock="09:07",visible=True)
    proc.stdin.close()
    wait("exit",reason="stream_closed",visible=False)
    assert proc.wait(timeout=10)==0
    print("Carrier preview: countdown, progress independence, visibility, expiry and EOF passed")
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if not proc.stdin.closed: proc.stdin.close()
