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
    with patch("frame_transport.decode",wraps=decode) as validate:
        for i in range(100):
            clock[0]=i*.25
            assert b.push(raw)
            assert b.current()==frame
        assert validate.call_count==0
    assert dumps.call_count==1
    clock[0]+=5.001
    assert b.current()==OFFLINE
    assert b.push(raw)
    assert dumps.call_count==2
    # A change, noncanonical bytes, or invalidation must revalidate.
    changed=encode({**frame,"connected":False})
    noncanonical=json.dumps({**frame,"token":"PRIVATE"}).encode()+b"\n"
    with patch("frame_transport.decode",wraps=decode) as validate:
        assert b.push(changed) and b.current()==decode(changed)
        assert b.push(changed)
        assert b.push(noncanonical) and b.current()==frame and b.wire is None
        assert b.push(noncanonical) and validate.call_count==3
        assert b.push(raw) and validate.call_count==4
        b.invalidate()
        assert b.current()==OFFLINE and b.wire is None
        assert b.push(raw) and validate.call_count==5
        assert not b.push(raw[:-1])
        assert b.current()==OFFLINE and b.wire is None
        assert b.push(raw) and validate.call_count==7
    b.close()
    assert b.current()==OFFLINE and b.wire is None and not b.push(raw)
print("Overlay transport: bounded frames, revalidation, newest-only state, timeout, EOF, malformed input and exact repeat fast path, canonical-only cache, unchanged live receipts and fresh revalidation passed")

allowed={**frame,"presentationPanels":["cargo","target","cargo","private",{},1]}
assert decode(encode(allowed))["presentationPanels"]==["target","cargo"]
assert "presentationPanels" not in decode(encode({**allowed,"connected":False}))
# Renderer snapshots share one immutable decode, but never a mutable copy.
from frame_transport import RendererFrameReader
clock=[0.]
mailbox=LatestFrame(lambda:clock[0],limit=UNIFIED_MAX_BYTES)
reader=RendererFrameReader(mailbox)
assert reader.current()==OFFLINE
canonical=encode(allowed)
assert mailbox.push(canonical)
with patch("frame_transport.json.loads",wraps=json.loads) as loads:
    view=reader.current()
    for i in range(100):
        clock[0]=i*.25
        assert mailbox.push(canonical) and reader.current() is view
    assert loads.call_count==1
    assert json.dumps(view)==json.dumps(decode(canonical))
    assert view==decode(canonical)
    # Including nested list/dict mutation, in-place updates and public copies.
    for attempt in (lambda:view.update(connected=False),
                    lambda:view.__init__({"connected":False}),
                    lambda:view["presentationPanels"].__init__(["private"]),
                    lambda:view["navigation"].__setitem__("nextSystem","bad"),
                    lambda:view["presentationPanels"].append("private"),
                    lambda:view["presentationPanels"].__setitem__(0,"bad"),
                    lambda:view["presentationPanels"].__iadd__(["private"]),
                    lambda:view["navigation"].__ior__({"nextSystem":"bad"})):
        try: attempt()
        except TypeError: pass
        else: raise AssertionError("renderer view unexpectedly mutable")
    public=mailbox.current()
    public["navigation"]["nextSystem"]="changed"
    assert view["navigation"]["nextSystem"]==frame["navigation"]["nextSystem"]
    clock[0]+=5.001
    assert reader.current()==OFFLINE and reader.current() is not view
    assert mailbox.push(canonical)
    fresh=reader.current()
    assert fresh==view and fresh is not view
    assert mailbox.push(encode({**allowed,"connected":False}))
    assert reader.current()==OFFLINE and fresh["connected"] is True
    assert mailbox.push(canonical) and reader.current()==view
    mailbox.invalidate()
    assert reader.current()==OFFLINE
    assert mailbox.push(canonical) and reader.current()==view
    assert not mailbox.push(b"bad\n") and reader.current()==OFFLINE
    assert mailbox.push(canonical) and reader.current()==view
    clock[0]=-1.
    assert reader.current()==OFFLINE
    clock[0]=0.
    assert mailbox.push(canonical) and reader.current()==view
    mailbox.close()
    assert reader.closed and reader.current()==OFFLINE
print("GUI-thread read-only snapshots: one decode per distinct fresh frame, invalidation, expiry, replacement and EOF passed")

# Exercise native visibility policy without importing Qt.
from qt_live_mining import MiningPanel
from types import SimpleNamespace
class FakeWidget:
    def __init__(self): self.visible=False;self.opacity=1;self.hide_count=0
    def isVisible(self): return self.visible
    def show(self): self.visible=True
    def hide(self): self.visible=False;self.hide_count+=1
    def setWindowOpacity(self,v): self.opacity=v
panel=MiningPanel.__new__(MiningPanel)
panel.widget=FakeWidget();panel.base_opacity=.8;panel.body=None;panel.last=None
panel.presentation_allowed=False;panel.ghost=False
panel.page=SimpleNamespace(setVisible=lambda v:None,runJavaScript=lambda *args:None)
current=[allowed];panel.box=SimpleNamespace(current=lambda:current[0])
panel.begin_presentation(allowed,"cargo",False)
panel.finish_presentation("cargo",True,("ship","hold"))
assert panel.widget.visible and not panel.ghost and panel.widget.opacity==.8
panel.begin_presentation(allowed,"cargo",True)
assert panel.widget.visible and panel.ghost
panel.finish_presentation("cargo",True,None)
assert panel.widget.visible and panel.ghost and abs(panel.widget.opacity-.16)<1e-9
panel.finish_presentation("cargo",True,("ship","hold"))
assert panel.widget.visible and not panel.ghost and panel.widget.hide_count==0
current[0]={**frame,"presentationPanels":[]}
panel.begin_presentation(current[0],"cargo",True)
assert not panel.widget.visible
panel.finish_presentation("cargo",True,None)
assert not panel.widget.visible
print("Enabled idle/cargo wait stays visible and dim, explicit disable remains hidden")

intent={"status":"queued","systemName":"NGC 2546 Sector UZ-G d10-16","body":"3a","signal":2,"commodity":"Platinum","private":"secret"}
bounty={"unclaimed":0,"runEarned":100000,"runKills":2,"last":50000,"private":"secret"}
queued={**frame,"miningNavigation":intent,"bounties":bounty,"presentationPanels":["mining","bounties"]}
decoded=decode(encode(queued))
assert decoded["miningNavigation"]["body"]=="NGC 2546 Sector UZ-G d10-16 3a"
assert "private" not in decoded["miningNavigation"] and decoded["bounties"]=={k:v for k,v in bounty.items() if k!="private"}
assert "miningNavigation" not in decode(encode({**queued,"miningNavigation":{**intent,"body":"Fake"}}))
assert "bounties" not in decode(encode({**queued,"bounties":{**bounty,"runKills":-1}}))
assert "miningNavigation" not in decode(encode({**queued,"connected":False}))
assert "bounties" not in decode(encode({**queued,"connected":False}))
from qt_live_mining import projection
assert projection(decoded)["miningNavigation"]["status"]=="queued"
current[0]=decoded
panel.begin_presentation(decoded,"mining",True)
panel.finish_presentation("mining",True,("body",2,"Platinum"))
assert panel.widget.visible and panel.widget.opacity==.8 and not panel.ghost
print("Queued mining destination and bounty ledger are allowlisted; selected mining stays opaque")

faction={"name":"Regiment of Imperial Mongrels","unclaimed":0,"runEarned":60000,"partial":True}
assert decode(encode({**queued,"bounties":{**bounty,"controllingFaction":{**faction,"private":"secret"}}}))["bounties"]["controllingFaction"]==faction
assert "controllingFaction" not in decode(encode({**queued,"bounties":{**bounty,"controllingFaction":{**faction,"runEarned":100001}}}))["bounties"]
