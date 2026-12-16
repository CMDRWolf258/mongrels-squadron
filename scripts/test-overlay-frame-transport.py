"""Exercise bounded inherited-pipe transport without starting a renderer."""
from pathlib import Path
import io
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from frame_transport import LatestFrame,encode,decode,read_stream,MAX_BYTES,OFFLINE
from host import fixtures
frame=fixtures()[0][0]
raw=encode(frame)
assert decode(raw)==frame
private={**frame,"token":"PRIVATE","navigation":{**frame["navigation"],"routeId":"PRIVATE"}}
assert "PRIVATE" not in encode(private).decode()
clock=[0.]
box=LatestFrame(lambda:clock[0])
assert box.current()==OFFLINE and box.push(raw)
assert box.current()==frame
box.current()["navigation"]["nextSystem"]="changed"
assert box.current()==frame
clock[0]=5
assert box.current()==frame
clock[0]=5.001
assert box.current()==OFFLINE
clock[0]=0
assert box.current()==OFFLINE
assert box.push(raw)
clock[0]=-1
assert box.current()==OFFLINE
clock[0]=1
assert box.push(raw)
assert not box.push(b'{"schema":2}\n') and box.current()==OFFLINE
assert box.push(raw)
assert not box.push(b"x"*(MAX_BYTES+2)) and box.current()==OFFLINE
assert box.push(raw)
assert not box.push(raw[:-1]) and box.current()==OFFLINE
assert box.push(raw)
box.close()
assert box.current()==OFFLINE and not box.push(raw)
for data in (raw,raw+b"{bad}\n",raw+b"x"*(MAX_BYTES+2),raw[:-1]):
    b=LatestFrame(lambda:0)
    read_stream(io.BytesIO(data),b)
    assert b.closed and b.current()==OFFLINE and not b.push(raw)
# Cache the sanitized canonical text once per received frame, rather than
# repeatedly serializing it for each window and callback.
from unittest.mock import patch
from frame_transport import UNIFIED_MAX_BYTES
clock=[0.]
b=LatestFrame(lambda:clock[0],limit=UNIFIED_MAX_BYTES)
with patch("frame_transport.json.dumps",wraps=json.dumps) as dumps:
    assert b.push(raw)
    assert dumps.call_count==1
    for _ in range(100):
        current=b.current()
        assert current==frame
        current["navigation"]["nextSystem"]="changed"
    assert dumps.call_count==1
    clock[0]=5.001
    assert b.current()==OFFLINE
    assert b.push(raw)
    assert dumps.call_count==2
    b.close()
    assert b.current()==OFFLINE
print("Overlay transport: bounded frames, revalidation, newest-only state, timeout, EOF, malformed input and one serialization per accepted frame passed")
