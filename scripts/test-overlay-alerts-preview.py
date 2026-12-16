"""Qualify shared native alert preview with independent visibility and evidence."""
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
from alerts_frame import alerts_frame
from qt_live_alerts import alerts_html

nav=fixtures()[0][0]
now=datetime.now(timezone.utc)
stamp=(now-timedelta(seconds=1)).isoformat()
rows=[{"type":"faction","title":"Routine report","severity":"info","acknowledged":False},
      {"type":"faction","title":"Critical warning","severity":"critical","acknowledged":False},
      {"type":"faction","title":"Reviewed","severity":"warning","acknowledged":True},
      {"type":"orders","title":"Order revised","severity":"info","acknowledged":False}]
state={"system":{"name":nav["currentSystem"]},"siteFeedStatus":{"ok":True},
       "siteFeed":{"generatedAt":stamp,"alerts":rows}}
def project(snapshot=state,connected=True):
    return alerts_frame(snapshot,connected=connected,age=0,now=now)
data=project()
both={**nav,"factionAlerts":data["factionAlerts"],"orderAlerts":data["orderAlerts"]}
for k in ("factionAlerts","orderAlerts"):
    assert "alertsFixture" not in alerts_html(root,k)
layout={"masterVisible":True,"panels":{k:{"visible":True,"profiles":["combat"]} for k in ("alerts","orderalerts")}}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),
    layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
    last_scout_success_monotonic=time.monotonic(),target_scan_status={})
observed=capture_panels(app,None,alerts=True)
assert observed["factionAlerts"]==data["factionAlerts"] and observed["orderAlerts"]==data["orderAlerts"]
layout["panels"]["alerts"]["visible"]=False
assert "factionAlerts" not in capture_panels(app,None,alerts=True)
assert "orderAlerts" in capture_panels(app,None,alerts=True)
layout["panels"]["alerts"]["visible"]=True
layout["masterVisible"]=False
assert not any(k in capture_panels(app,None,alerts=True) for k in ("factionAlerts","orderAlerts"))
layout["masterVisible"]=True
app.target_scan_status={"phase":"capturing"}
assert "factionAlerts" not in capture_panels(app,None,alerts=True)
app.target_scan_status={}
app.snapshot.connected=False
stale=capture_panels(app,None,alerts=True)
assert stale["factionAlerts"]["state"]=="STALE / UNVERIFIED" and "new" not in stale["factionAlerts"]
if "--offline" in sys.argv: raise SystemExit(0)
proc=subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic","--alerts"],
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
    for k in ("factionAlerts","orderAlerts"):
        wait(k+"_ready",visible=False)
        wait(k+"_frame",state="OFFLINE",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    send(both)
    wait("factionAlerts_frame",state="CURRENT",total="2 NEW",critical=1,lamp="true",visible=True)
    wait("orderAlerts_frame",state="CURRENT",total="1 NEW",visible=True)
    # Acknowledgment is supplied by the existing website feed, not by this renderer.
    ack=project({**state,"siteFeed":{**state["siteFeed"],"alerts":[{**r,"acknowledged":True} for r in rows]}})
    send({**nav,"factionAlerts":ack["factionAlerts"],"orderAlerts":ack["orderAlerts"]})
    wait("factionAlerts_frame",total="0 NEW",critical=0,lamp="false",visible=True)
    wait("orderAlerts_frame",total="0 NEW",lamp="false",visible=True)
    many=project({**state,"siteFeed":{**state["siteFeed"],"alerts":[
        {"type":"faction","title":"Notice "+str(i),"detail":"Review current operational conditions. "*3,
         "severity":"critical" if i==11 else "info","acknowledged":False} for i in range(12)]}})
    send({**nav,"factionAlerts":many["factionAlerts"]})
    result=wait("factionAlerts_frame",state="CURRENT",total="12 NEW",critical=1,visible=True)
    assert 0<result["count"]<10
    wait("orderAlerts_frame",state="OFFLINE",visible=False)
    send(stale)
    wait("factionAlerts_frame",state="STALE / UNVERIFIED",total="3 HISTORICAL",critical=0,lamp="false",visible=True)
    wait("orderAlerts_frame",state="STALE / UNVERIFIED",total="1 HISTORICAL",visible=True)
    saved=project({"savedSquadron":{"readOnly":True,"alerts":rows,"generatedAt":stamp}},connected=False)
    send(saved)
    wait("factionAlerts_frame",state="SAVED / UNVERIFIED",critical=0,lamp="false",visible=True)
    wait("orderAlerts_frame",state="SAVED / UNVERIFIED",visible=True)
    send(both)
    wait("factionAlerts_frame",state="CURRENT",critical=1,visible=True)
    wait("orderAlerts_frame",state="CURRENT",visible=True)
    wait("factionAlerts_frame",timeout=8,state="OFFLINE",visible=False)
    wait("orderAlerts_frame",state="OFFLINE",visible=False)
    send(both)
    wait("factionAlerts_frame",state="CURRENT",critical=1,visible=True)
    wait("orderAlerts_frame",state="CURRENT",visible=True)
    proc.stdin.close()
    wait("exit",reason="stream_closed",visible=False)
    assert proc.wait(timeout=10)==0
    print("Alerts preview: independent visibility, critical priority, acknowledgment, historical state, expiry and EOF passed")
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if not proc.stdin.closed: proc.stdin.close()
