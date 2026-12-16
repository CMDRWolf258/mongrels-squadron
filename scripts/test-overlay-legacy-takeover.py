"""Inert policy and actual window-method contract; no network or production GUI."""
from pathlib import Path
from types import SimpleNamespace
from threading import RLock,Event
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from legacy_takeover import route_eligible,gate_window,install_route_gate
from takeover_evidence import proof_for
from renderer_health import HealthLease,encode_health
from host import fixtures
from frame_transport import OFFLINE

class Window:
    def __init__(self): self.visible=False
    def deiconify(self): self.visible=True
    def withdraw(self): self.visible=False

frame=fixtures()[0][0]
clock=[0.]
lease=HealthLease(["navigation"],clock=lambda:clock[0])
row={"loaded":True,"pending":False,"visible":True,"verified":True,"proof":proof_for(frame)}
assert lease.push(encode_health(1,{"navigation":row}))
layout={"masterVisible":True,"locked":True,"panels":{"navcourse":{"visible":True,"profiles":["navigation"]}}}
app=SimpleNamespace(store=SimpleNamespace(lock=RLock(),data={"profile":"navigation"}),
                    layout_snapshot=lambda:layout,scan_status_snapshot=lambda:{"phase":"idle"},panel_windows={})
def create(key): app.panel_windows[key]={"window":Window()}
app._create_panel_window=create
child=SimpleNamespace(proc=SimpleNamespace(poll=lambda:None),watchdog=SimpleNamespace(lease=lease),
                      selected=["navigation"],studio_profile="navigation")
generation=("navigation",(("navigation",()),))
s=SimpleNamespace(child=child,generation=generation,status="running",stop_event=Event(),desired=lambda:(generation,{}))
install_route_gate(app,s)
app._create_panel_window("navcourse")
app._create_panel_window("navsteps")
nav=app.panel_windows["navcourse"]["window"]
steps=app.panel_windows["navsteps"]["window"]
with patch("legacy_takeover.capture_navigation",return_value=frame) as capture:
    assert route_eligible(app,s)
    nav.deiconify();steps.deiconify()
    assert not nav.visible and steps.visible
    layout["locked"]=False;nav.deiconify();assert nav.visible
    layout["locked"]=True;nav.deiconify();assert not nav.visible
    app.store.data["profile"]="combat";nav.deiconify();assert nav.visible
    app.store.data["profile"]="navigation"
    app.scan_status_snapshot=lambda:{"phase":"capturing"}
    nav.deiconify();assert nav.visible
    app.scan_status_snapshot=lambda:{"phase":"idle"}
    capture.return_value=OFFLINE;nav.deiconify();assert nav.visible
    capture.return_value=frame;nav.deiconify();assert not nav.visible
    clock[0]=2.1;nav.deiconify();assert nav.visible
    assert lease.push(encode_health(2,{"navigation":row}))
    nav.deiconify();assert not nav.visible
    capture.side_effect=RuntimeError("simulated fault")
    nav.deiconify();assert nav.visible
    capture.side_effect=None
    lease.close();nav.deiconify();assert nav.visible
    assert steps.visible
w=Window()
def broken(): raise ValueError("decision error")
gate_window(w,broken)
w.deiconify();assert w.visible
print("Legacy gate: Route Director only; lock, profile, scan, frame, timeout and error recovery passed")
