"""Three actual preview windows with one local stream and Qt profile."""
from pathlib import Path
from queue import Queue, Empty
from threading import Thread,RLock
from types import SimpleNamespace
import json
import subprocess
import sys
import time
root=Path(__file__).resolve().parents[1]
lab=root/"experiments/overlay-renderer"
sys.path.insert(0,str(lab))
from frame_transport import encode,decode
from host import fixtures
from qt_live_survey import survey_html
from live_navigation_bridge import capture_panels,dss_enabled
from survey_frame import BASIS

nav=fixtures()[0][0]
system=nav["currentSystem"]
mining={"verifiedBody":True,"body":system+" 3 A","localOnly":False,"signal":2,
        "center":{"nav":{"distance":0,"bearing":0,"relative":0}},
        "deposit":{"commodity":"Platinum","nav":{"distance":380,"bearing":118}}}
rows=[{"rank":i,"name":system+" "+str(i),"planetClass":"Water world",
       "dssGainMin":100000*i,"dssGainMax":120000*i,"distanceLs":0 if i==1 else None}
      for i in range(1,4)]
survey={"verifiedSystem":True,"system":system,"historicalOnly":False,"eligibleCount":3,"targets":rows}
all_panels={**nav,"mining":mining,"survey":survey}
assert decode(encode(all_panels))==all_panels
assert "showcaseFixture" not in survey_html(root)
assert 'aria-label="Surface navigation preview"' not in survey_html(root)

identity={"name":system,"address":"560820275507","lastObservedAt":"2026-01-01T00:00:00Z"}
state={"system":identity,"exploration":{"system":identity,"historicalOnly":True,
       "mappingAdvisor":{"rankingBasis":BASIS,"eligibleCount":3,"targets":rows}}}
layout={"masterVisible":True,"panels":{"surveyor_dss":{"visible":True,"profiles":["exploration"]}}}
app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"exploration"}),
                    layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
                    last_scout_success_monotonic=time.monotonic(),target_scan_status={})
surface=SimpleNamespace(current=lambda:{"connected":False})
assert dss_enabled(app)
assert capture_panels(app,surface)["survey"]["historicalOnly"] is True
app.target_scan_status={"phase":"capturing"}
assert "survey" not in capture_panels(app,surface)
app.target_scan_status={}
app.store.data["profile"]="combat"
assert "survey" not in capture_panels(app,surface)
app.store.data["profile"]="exploration"
layout["masterVisible"]=False
assert "survey" not in capture_panels(app,surface)
layout["masterVisible"]=True
layout["panels"]["surveyor_dss"]["visible"]=False
assert "survey" not in capture_panels(app,surface)
if "--offline" in sys.argv:
    print("Three-panel projection and DSS visibility gates passed")
    raise SystemExit(0)

proc=subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic","--mining","--survey"],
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
    for event in ("ready","mining_ready","survey_ready"):
        wait(event,visible=False)
    for event in ("frame","mining_frame","survey_frame"):
        wait(event,state="OFFLINE",visible=False)
    send(all_panels)
    wait("frame",state="ROUTE ACTIVE",visible=True)
    wait("mining_frame",state="BODY VERIFIED",visible=True)
    wait("survey_frame",state="LOCAL SCAN",visible=True,count=3)
    enriched={**survey,"overview":{"known":14,"reported":21,"scanned":12,"mapped":3,"estimate":4650000,"fssComplete":False},
              "biology":{"body":system+" 4","focus":"surface","signals":3,"species":"Stratum Tectonicas","samples":2,
                          "requiredMeters":500,"nearestMeters":320,"baseEstimate":19010800}}
    send({**all_panels,"survey":enriched})
    wait("survey_frame",state="LOCAL SCAN",visible=True,count=3,
         overview={"known":"14 / 21","scanned":"12","mapped":"3","estimate":"~4,650,000 Cr"},
         biology={"body":system+" 4","species":"Stratum Tectonicas","samples":"2 / 3","met":"false"})
    send({**all_panels,"survey":{**survey,"historicalOnly":True}})
    wait("survey_frame",state="HISTORICAL",visible=True,count=3)
    send({**nav,"mining":mining})
    wait("survey_frame",state="OFFLINE",visible=False,count=0)
    send({**nav,"survey":{**survey,"eligibleCount":0,"targets":[]}})
    wait("mining_frame",state="OFFLINE",visible=False)
    wait("survey_frame",state="LOCAL SCAN",visible=True,count=0)
    wait("survey_frame",timeout=8,state="OFFLINE",visible=False,count=0)
    wait("frame",state="OFFLINE",visible=False)
    send(all_panels)
    wait("frame",state="ROUTE ACTIVE",visible=True)
    wait("mining_frame",state="BODY VERIFIED",visible=True)
    wait("survey_frame",state="LOCAL SCAN",visible=True,count=3)
    proc.stdin.close()
    wait("exit",reason="stream_closed",visible=False)
    assert proc.wait(timeout=10)==0
    print("Three preview windows: independent visibility, historical, empty, expiry, recovery and EOF passed")
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if not proc.stdin.closed: proc.stdin.close()
