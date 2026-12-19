"""Bounded health protocol and real Qt child tests; no live HUD or Scout."""
from pathlib import Path
from threading import Thread
import io,json,subprocess,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[1]
LAB=ROOT/"experiments/overlay-renderer"
sys.path.insert(0,str(LAB))
from renderer_health import HealthLease,encode_health,read_health,MAX_HEALTH_BYTES
from frame_transport import encode,OFFLINE
from host import fixtures
from studio_layout import defaults,replace_panel,save,PANELS,UNIFIED_LIMIT
from takeover_evidence import proof_for

ready={"loaded":True,"pending":False,"visible":True,"verified":True}
hidden={**ready,"visible":False,"verified":False}
clock=[0.]
lease=HealthLease(["navigation"],clock=lambda:clock[0])
raw=encode_health(1,{"navigation":ready})
assert lease.push(raw)
assert lease.snapshot()=={"navigation":ready}
lease.snapshot()["navigation"]["visible"]=False
assert lease.snapshot()["navigation"]["visible"]
clock[0]=2.001
assert lease.snapshot()=={}
clock[0]=0
assert lease.snapshot()=={}
assert lease.push(encode_health(2,{"navigation":hidden}))
assert lease.snapshot()=={"navigation":hidden}
assert not lease.push(raw) and lease.closed and lease.snapshot()=={}
for bad in (b"x"*(MAX_HEALTH_BYTES+2),raw[:-1],b'{"schema":1,"sequence":1,"panels":{} }\n',
            b'{"schema":1,"sequence":1,"panels":{"navigation":{"loaded":true,"pending":true,"visible":true,"verified":true}}}\n'):
    l=HealthLease(["navigation"])
    assert not l.push(bad) and l.closed
l=HealthLease(["navigation"])
read_health(io.BytesIO(raw),l)
assert l.closed and l.snapshot()=={}
# Ten real instrument identifiers fit the existing bounded wire schema;
# the eleventh is rejected by both sender and consumer.
keys=tuple(PANELS)[:UNIFIED_LIMIT]
all_ready={key:ready for key in keys}
wide=HealthLease(keys)
packet=encode_health(1,all_ready)
assert len(packet)<=MAX_HEALTH_BYTES and wide.push(packet) and wide.snapshot()==all_ready
for fn in (lambda:HealthLease(tuple(PANELS)[:UNIFIED_LIMIT+1]),
           lambda:encode_health(1,{key:ready for key in tuple(PANELS)[:UNIFIED_LIMIT+1]})):
    try: fn()
    except ValueError: pass
    else: raise AssertionError("eleven-panel health inventory accepted")
print("Ten-panel bounded health protocol passed")
if "--offline" in sys.argv: raise SystemExit(0)

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"layout.json"
    config=defaults();config["enabled"]=True
    config=replace_panel(config,"combat","navigation",{"visible":True,"width":.6,"height":.9,"scale":.75})
    save(path,config)
    proc=subprocess.Popen([sys.executable,str(LAB/"qt_live_navigation.py"),"--unified","--health",
        "--studio-layout",str(path),"--studio-profile","combat"],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    lease=HealthLease(["navigation"])
    reader=Thread(target=read_health,args=(proc.stdout,lease),daemon=True)
    reader.start()
    def wait_state(expected,timeout=30,proof=None):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if proc.poll() is not None or lease.closed: raise AssertionError("health stream closed early")
            row=lease.snapshot().get("navigation",{})
            if row==({**expected,"proof":proof} if proof is not None else expected): return
            time.sleep(.05)
        raise AssertionError("health state not observed: "+str(expected))
    try:
        wait_state(hidden)
        nav=fixtures()[0][0]
        proc.stdin.write(encode(nav));proc.stdin.flush()
        wait_state(ready,timeout=5,proof=proof_for(nav))
        # No further telemetry: the child must stop reporting visible verification.
        wait_state(hidden,timeout=8)
        proc.stdin.write(encode(nav));proc.stdin.flush()
        wait_state(ready,timeout=5,proof=proof_for(nav))
        proc.stdin.write(encode(OFFLINE));proc.stdin.flush()
        wait_state(hidden,timeout=5)
        proc.stdin.close()
        assert proc.wait(timeout=10)==0
        reader.join(timeout=3)
        assert lease.closed and lease.snapshot()=={}
    finally:
        if proc.poll() is None: proc.kill();proc.wait(timeout=10)
        if not proc.stdin.closed: proc.stdin.close()
        reader.join(timeout=3)
print("Renderer health: privacy-minimal schema, sequence, expiry, native readiness, offline and EOF passed")
