"""Exercise the actual output-only preview child with synthetic pipe frames."""
from pathlib import Path
from queue import Queue,Empty
from threading import Thread
import json
import subprocess
import sys
import time
root=Path(__file__).resolve().parents[1]
lab=root/"experiments/overlay-renderer"
sys.path.insert(0,str(lab))
from frame_transport import encode
from host import fixtures

proc=subprocess.Popen([sys.executable,str(lab/"qt_live_navigation.py"),"--diagnostic"],
                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=None)
events=Queue()
def read():
    for raw in proc.stdout:
        try: events.put(json.loads(raw))
        except (ValueError,UnicodeError): continue
Thread(target=read,daemon=True).start()
def wait_event(event,timeout=15,**fields):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try: row=events.get(timeout=max(.01,deadline-time.monotonic()))
        except Empty: break
        print(json.dumps(row),flush=True)
        if row.get("event")==event and all(row.get(k)==v for k,v in fields.items()):
            return
        if row.get("event")=="exit": raise AssertionError("unexpected exit: "+str(row))
    raise AssertionError("missing event: "+str((event,fields)))
def send(frame):
    proc.stdin.write(encode(frame))
    proc.stdin.flush()
try:
    wait_event("ready",visible=False)
    wait_event("frame",state="OFFLINE",visible=False)
    active=fixtures()[0][0]
    send(active)
    wait_event("frame",state="ROUTE ACTIVE",visible=True)
    send(fixtures()[1][0])
    wait_event("frame",state="REFUEL REQUIRED",visible=True)
    # Independent expiry while pipe remains open.
    wait_event("frame",timeout=8,state="OFFLINE",visible=False)
    send(active)
    wait_event("frame",state="ROUTE ACTIVE",visible=True)
    send({"schema":1,"connected":False,"currentSystem":None})
    wait_event("frame",state="OFFLINE",visible=False)
    send(active)
    wait_event("frame",state="ROUTE ACTIVE",visible=True)
    proc.stdin.close()
    wait_event("exit",reason="stream_closed",visible=False)
    assert proc.wait(timeout=10)==0
    print("Live preview child: hidden startup, active/refuel, stale hide, recovery, disconnect and EOF passed")
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if not proc.stdin.closed: proc.stdin.close()
