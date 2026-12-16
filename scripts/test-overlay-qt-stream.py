"""Send synthetic frames through a real inherited pipe to the Qt lab host."""
from pathlib import Path
import json
import subprocess
import sys
from threading import Event,Thread
import time
ROOT=Path(__file__).resolve().parents[1]
LAB=ROOT/"experiments/overlay-renderer"
sys.path.insert(0,str(LAB))
from host import fixtures
from frame_transport import encode
from resource_profile import ResourceProfile

report=Path(sys.argv[1]).resolve()
panels=int(sys.argv[2]) if len(sys.argv)>2 else 1
assert panels in (1,3)
proc=subprocess.Popen([sys.executable,str(LAB/"qt_host.py"),"--self-test",str(report),"--stream-test","--panels",str(panels)],
    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=None)
profile=ResourceProfile(proc.pid)
profile.start()
ready=Event()
def read():
    for line in proc.stdout:
        if line.strip()==b"OVERLAY_STREAM_READY": ready.set()
        print(line.decode("utf-8",errors="replace").rstrip(),flush=True)
Thread(target=read,daemon=True).start()
try:
    if not ready.wait(35): raise RuntimeError("stream readiness timeout")
    profile.set_phase("active")
    base=fixtures()[0][0]
    for i in range(60):
        frame={**base,"navigation":{**base["navigation"],"nextSystem":f"Synthetic waypoint {i}"}}
        proc.stdin.write(encode(frame))
        proc.stdin.flush()
        time.sleep(.1)
    # Intentionally exceed the five-second freshness limit, without EOF.
    profile.set_phase("idle_timeout")
    time.sleep(6.2)
    profile.set_phase("recovery")
    for i in range(12):
        frame={**base,"navigation":{**base["navigation"],"nextSystem":f"Recovered waypoint {i}"}}
        proc.stdin.write(encode(frame))
        proc.stdin.flush()
        time.sleep(.1)
    profile.set_phase("shutdown")
    proc.stdin.close()
    if proc.wait(timeout=15)!=0: raise RuntimeError("stream host failed")
    result=json.loads(report.read_text(encoding="utf-8"))
    assert result["ok"] is True
    evidence=result["stream"]
    assert evidence["updates"]>=20
    assert evidence["panelCount"]==panels
    assert evidence["verifiedPanelUpdates"]==panels*evidence["updates"]
    if panels==3:
        assert all(result["multiPanel"][k] for k in ("sharedProfile","distinctPositions","allVisible"))
    assert all(evidence[k] for k in ("expiredWhileOpen","recoveredAfterTimeout","offlineAfterEOF"))
    profile.stop()
    resources=profile.summary()
    assert resources["samples"]>=10
    assert all(resources["phases"].get(k,{}).get("samples",0)>=2 for k in ("active","idle_timeout","recovery"))
    assert resources["phases"]["active"]["maxChildProcesses"]>=1
    assert resources["phases"]["active"]["maxSummedRssMiB"]>0
    assert resources["phases"]["active"]["meanSampledCpuCores"] is not None
    result["resources"]=resources
    report.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(evidence,indent=2))
    print(json.dumps(resources,indent=2))
finally:
    profile.stop()
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if proc.stdin and not proc.stdin.closed: proc.stdin.close()
