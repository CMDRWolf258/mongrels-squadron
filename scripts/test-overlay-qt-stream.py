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

report=Path(sys.argv[1]).resolve()
proc=subprocess.Popen([sys.executable,str(LAB/"qt_host.py"),"--self-test",str(report),"--stream-test"],
    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=None)
ready=Event()
def read():
    for line in proc.stdout:
        if line.strip()==b"OVERLAY_STREAM_READY": ready.set()
        print(line.decode("utf-8",errors="replace").rstrip(),flush=True)
Thread(target=read,daemon=True).start()
try:
    if not ready.wait(35): raise RuntimeError("stream readiness timeout")
    base=fixtures()[0][0]
    for i in range(60):
        frame={**base,"navigation":{**base["navigation"],"nextSystem":f"Synthetic waypoint {i}"}}
        proc.stdin.write(encode(frame))
        proc.stdin.flush()
        time.sleep(.1)
    # Intentionally exceed the five-second freshness limit, without EOF.
    time.sleep(6.2)
    for i in range(12):
        frame={**base,"navigation":{**base["navigation"],"nextSystem":f"Recovered waypoint {i}"}}
        proc.stdin.write(encode(frame))
        proc.stdin.flush()
        time.sleep(.1)
    proc.stdin.close()
    if proc.wait(timeout=15)!=0: raise RuntimeError("stream host failed")
    result=json.loads(report.read_text(encoding="utf-8"))
    assert result["ok"] is True
    evidence=result["stream"]
    assert evidence["updates"]>=20
    assert all(evidence[k] for k in ("expiredWhileOpen","recoveredAfterTimeout","offlineAfterEOF"))
    print(json.dumps(evidence,indent=2))
finally:
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
    if proc.stdin and not proc.stdin.closed: proc.stdin.close()
