"""Verify mixed frame allowlist and the actual two-window Qt child."""
from pathlib import Path
from queue import Queue, Empty
from threading import Thread
import json
import subprocess
import sys
import time
root = Path(__file__).resolve().parents[1]
lab = root/"experiments/overlay-renderer"
sys.path.insert(0,str(lab))
from frame_transport import encode,decode
from host import fixtures
from qt_live_mining import mining_html
nav = fixtures()[0][0]
mining = {"verifiedBody":True,"body":nav["currentSystem"]+" 3 A","localOnly":False,"signal":2,
          "center":{"nav":{"distance":0,"bearing":0,"relative":0}},
          "deposit":{"commodity":"Platinum","nav":{"distance":380,"bearing":118}}}
both = {**nav,"mining":mining}
assert decode(encode(both)) == both
assert decode(encode({**nav,"mining":{**mining,"body":"Other 3 A"}})) == nav
assert "mining" not in decode(encode({**both,"connected":False}))
dirty = {**mining,"notes":"PRIVATE","deposit":{**mining["deposit"],"targetId":"PRIVATE"}}
assert decode(encode({**nav,"mining":dirty})) == both
assert decode(encode({**nav,"mining":{**mining,"localOnly":True}})) == nav
assert "showcaseFixture" not in mining_html(root)
assert 'aria-label="Exploration target director preview"' not in mining_html(root)
if "--offline" in sys.argv:
    print("Mixed display frame allowlist and offline template extraction passed")
    raise SystemExit(0)
proc = subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic","--mining"],
                        stdin=subprocess.PIPE,stdout=subprocess.PIPE)
events = Queue()
def read():
    for raw in proc.stdout:
        try: events.put(json.loads(raw))
        except (ValueError,UnicodeError): pass
Thread(target=read,daemon=True).start()
backlog = []
def wait(event,timeout=15,**fields):
    def match(row):
        return row.get("event")==event and all(row.get(k)==v for k,v in fields.items())
    for i,row in enumerate(backlog):
        if match(row):
            return backlog.pop(i)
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
    wait("mining_ready",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    wait("mining_frame",state="OFFLINE",visible=False)
    send(both)
    wait("frame",state="ROUTE ACTIVE",visible=True)
    wait("mining_frame",state="BODY VERIFIED",visible=True,centerMode="RELATIVE",depositMode="NORTH-UP",sideBySide=True)
    send(nav)
    wait("mining_frame",state="OFFLINE",visible=False)
    # Reuse unchanged navigation, independently recover surface guidance.
    send(both)
    wait("mining_frame",state="BODY VERIFIED",visible=True)
    refuel = fixtures()[1][0]
    send({**refuel,"mining":mining})
    wait("frame",state="REFUEL REQUIRED",visible=True)
    wait("mining_frame",timeout=8,state="OFFLINE",visible=False)
    wait("frame",state="OFFLINE",visible=False)
    send(both)
    wait("frame",state="ROUTE ACTIVE",visible=True)
    wait("mining_frame",state="BODY VERIFIED",visible=True)
    # Real native window: transitions preserve geometry and intentionally
    # ghost standby/waiting, then honor manual hide even after active render.
    permit={"presentationPanels":["navigation","mining"]}
    send({**nav,**permit,"miningPresentation":"standby"})
    wait("mining_frame",state="SELECT MINING SITE",visible=True,ghost=True,centerMode="NO FIX",depositMode="NO FIX")
    intent={"status":"queued","body":mining["body"],"systemName":nav["currentSystem"],"signal":mining["signal"]}
    send({**nav,**permit,"miningPresentation":"waiting","miningNavigation":intent})
    wait("mining_frame",state="NAVIGATE TO SITE",visible=True,ghost=True)
    send({**both,**permit,"miningPresentation":"active"})
    wait("mining_frame",state="BODY VERIFIED",visible=True,ghost=False,centerMode="RELATIVE")
    send({**nav,**permit,"miningPresentation":"waiting","miningNavigation":{**intent,"status":"active"}})
    wait("mining_frame",state="ACQUIRING FIX",visible=True,ghost=True,centerMode="NO FIX")
    send({**both,**permit,"miningPresentation":"active"})
    wait("mining_frame",state="BODY VERIFIED",visible=True,ghost=False)
    send({**nav,"presentationPanels":["navigation"]})
    wait("mining_frame",state="OFFLINE",visible=False)
    proc.stdin.close()
    wait("exit",reason="stream_closed",visible=False)
    assert proc.wait(timeout=10)==0
    print("Mixed preview: both panels, independent hide/recovery, refuel, timeout and EOF passed")
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if not proc.stdin.closed: proc.stdin.close()
