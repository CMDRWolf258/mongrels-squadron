"""Qualify read-only mission and trade windows under shared Qt host."""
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
from operations_frame import operations_frame
from qt_live_operations import operations_html,expected
nav=fixtures()[0][0]
now=datetime.now(timezone.utc)
stamp=(now-timedelta(seconds=1)).isoformat()
orders=[{"system":"Diaba","task":"Build influence","priority":"HIGH",
         "progress":{"coverageState":"complete","observedAt":stamp,"current":18,"target":30,"percent":60,"unit":"INF","met":False}},
        {"system":"Other","task":"Trade profit"}]
routes=[{"id":"one","title":"Supply loop","loopProfit":16500000,"profitPerTon":13371,
         "legs":[{"commodity":"Steel","sourceSystem":"Diaba","sourceStation":"Port",
                  "destinationSystem":"Other","destinationStation":"Refinery","tripProfit":8250000}]},
        {"id":"two","title":"Other route","profitPerTon":0}]
state={"system":{"name":nav["currentSystem"]},"siteFeedStatus":{"ok":True},
       "siteFeed":{"generatedAt":stamp,"mission":{"orderCount":2,"orders":orders,"systems":["Diaba","Other"]},
                   "trade":{"activeCount":2,"routes":routes}}}
data=operations_frame(state,connected=True,age=0,now=now)
both={**nav,"mission":data["mission"],"trade":data["trade"]}
for kind in ("mission","trade"):
    assert "operationsFixture" not in operations_html(root,kind)
    noun="ORDER" if kind=="mission" else "ROUTE"
    assert expected({},kind)=={"state":"OFFLINE","total":"—"}
    for total,label in ((0,"0 "+noun+"S"),(1,"1 "+noun),(2,"2 "+noun+"S"),(None,"— "+noun+"S")):
        assert expected({kind:{"total":total,"state":"STALE / UNVERIFIED"}},kind)=={"state":"STALE / UNVERIFIED","total":label}
layout={"masterVisible":True,"panels":{k:{"visible":True,"profiles":["navigation"]} for k in ("mission","trade")}}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"navigation"}),
    layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
    last_scout_success_monotonic=time.monotonic(),target_scan_status={},
    mission_system_filter=lambda:"Diaba",trade_route_selection=lambda:{"mode":"custom","selectedIds":["one"]})
f=capture_panels(app,None,operations=True)
assert f["mission"]["total"]==1 and f["mission"]["filter"]=="Diaba"
assert f["trade"]["total"]==1 and f["trade"]["routes"][0]["title"]=="Supply loop"
layout["panels"]["mission"]["visible"]=False
assert "mission" not in capture_panels(app,None,operations=True)
assert "trade" in capture_panels(app,None,operations=True)
layout["panels"]["mission"]["visible"]=True
app.target_scan_status={"phase":"capturing"}
assert not any(k in capture_panels(app,None,operations=True) for k in ("mission","trade"))
app.target_scan_status={}
app.snapshot.connected=False
stale=capture_panels(app,None,operations=True)
assert stale["mission"]["state"]=="STALE / UNVERIFIED" and "progress" not in stale["mission"]["orders"][0]
assert "loopProfit" not in stale["trade"]["routes"][0]
if "--offline" in sys.argv: raise SystemExit(0)
proc=subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic","--operations"],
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
    wait("mission_ready",visible=False)
    wait("trade_ready",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    wait("mission_frame",state="OFFLINE",visible=False)
    wait("trade_frame",state="OFFLINE",visible=False)
    send(both)
    wait("frame",state="ROUTE ACTIVE",visible=True)
    wait("mission_frame",state="CURRENT",total="2 ORDERS",progress=1,visible=True)
    wait("trade_frame",state="CURRENT",total="2 ROUTES",visible=True)
    # The filtered one-order/one-route frame is real qualified Scout input,
    # not a special renderer fixture. Exact singular totals must not cause shutdown.
    send({**both,"mission":f["mission"],"trade":f["trade"]})
    wait("mission_frame",state="CURRENT",total="1 ORDER",visible=True)
    wait("trade_frame",state="CURRENT",total="1 ROUTE",visible=True)
    send(stale)
    wait("mission_frame",state="STALE / UNVERIFIED",progress=0,visible=True)
    wait("trade_frame",state="STALE / UNVERIFIED",profits=0,visible=True)
    wait("frame",state="OFFLINE",visible=False)
    saved=operations_frame({"savedSquadron":{"readOnly":True,"orders":orders,"generatedAt":stamp}},connected=False,age=0,now=now)
    send(saved)
    wait("mission_frame",state="SAVED / UNVERIFIED",total="— ORDERS",progress=0,visible=True)
    wait("trade_frame",state="OFFLINE",visible=False)
    send(both)
    wait("mission_frame",state="CURRENT",visible=True)
    wait("trade_frame",state="CURRENT",visible=True)
    wait("mission_frame",timeout=8,state="OFFLINE",visible=False)
    wait("trade_frame",state="OFFLINE",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    send(both)
    wait("mission_frame",state="CURRENT",visible=True)
    wait("trade_frame",state="CURRENT",visible=True)
    proc.stdin.close()
    wait("exit",reason="stream_closed",visible=False)
    assert proc.wait(timeout=10)==0
    print("Operations preview: independent panels, existing filters, historical metrics suppressed, expiry and EOF passed")
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if not proc.stdin.closed: proc.stdin.close()
