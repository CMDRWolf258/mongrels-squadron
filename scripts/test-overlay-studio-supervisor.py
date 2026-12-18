"""Deterministic supervisor lifecycle tests; no production app or process launch."""
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
import sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from studio_layout import defaults,replace_panel,save,load
from studio_supervisor import StudioSupervisor
from studio_opacity import defaults as default_opacity,load as load_opacity,save as save_opacity
from layout_fit import fit_or_reduce

live=[]
created=[]
class Child:
    def __init__(self,app,**kwargs):
        self.kwargs=kwargs;self.proc=None;self.running=False
        created.append(self)
    def poll(self): return None if self.running else 0
    def start(self):
        assert not live
        self.proc=self;self.running=True;live.append(self)
    def stop(self):
        if self.running: live.remove(self)
        self.running=False
    def exit(self): self.stop()

with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/"studio.json"
    config=defaults()
    config["enabled"]=True
    config=replace_panel(config,"combat","factionAlerts",{"visible":True})
    config=replace_panel(config,"navigation","navigation",{"visible":True})
    save(path,config)
    gates={"masterVisible":True}
    app=SimpleNamespace(store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),
                        layout_snapshot=lambda:gates)
    s=StudioSupervisor(app,path,mode="alerts",factory=Child)
    s.step();assert len(live)==1 and s.status=="running"
    first=s.child
    first_snapshot=Path(first.kwargs["studio_path"])
    assert first_snapshot!=path and load(first_snapshot)==config
    assert first.kwargs["studio_profile"]=="combat" and first.kwargs["alerts"] is True
    s.step();assert s.child is first and len(created)==1
    # An unrelated layout change should not restart this mode/profile.
    config=replace_panel(config,"exploration","cargo",{"visible":True,"scale":1.2})
    save(path,config);s.step();assert s.child is first
    # Active panel paint/geometry changes require a new child.
    config=replace_panel(config,"combat","factionAlerts",{"x":.5,"appearance":"glass"})
    save(path,config);s.step()
    assert s.child is not first and not first.running and len(live)==1
    assert not first_snapshot.exists()
    assert load(s.child.kwargs['studio_path'])==config
    # Opacity is profile-specific, saved independently of the old schema
    # and frozen alongside the layout for the same renderer generation.
    opacity=default_opacity();opacity["exploration"]["cargo"]=.6
    previous=s.child;save_opacity(path,opacity);s.step();assert s.child is previous
    opacity["combat"]["factionAlerts"]=.65
    original_layout=path.read_bytes()
    save_opacity(path,opacity);s.step()
    assert s.child is not previous and len(live)==1
    assert path.read_bytes()==original_layout
    assert load_opacity(s.child.kwargs["studio_path"])==opacity
    app.store.data["profile"]="navigation"
    s.step();assert s.child.kwargs["studio_profile"]=="navigation" and len(live)==1
    gates["masterVisible"]=False
    s.step();assert not live and s.status=="hidden"
    gates["masterVisible"]=True
    s.step();assert len(live)==1
    path.write_text("{bad json",encoding="utf-8")
    s.step();assert not live and s.status=="invalid_layout"
    save(path,config);s.step();assert len(live)==1
    # Unexpected exit never spawns an unbounded restart loop.
    s.child.exit()
    s.step();assert not live and s.status=="child_exited"
    n=len(created)
    for _ in range(5): s.step()
    assert len(created)==n
    config=replace_panel(config,"navigation","navigation",{"scale":1.1})
    save(path,config);s.step();assert len(live)==1
    final_snapshot=Path(s.child.kwargs['studio_path'])
    s.stop();assert not live and not final_snapshot.exists()
    s.step();assert not live
# An actual small-panel fit failure is distinct from invalid evidence.
class View:
    zoom=1.5
    def zoomFactor(self):return self.zoom
    def setZoomFactor(self,value):self.zoom=value
view=View()
events=[];hidden=[]
for _ in range(8):
    assert not fit_or_reduce({"fits":False},view,lambda:hidden.append(True),lambda **r:events.append(r),"fixture")
assert view.zoom==.5 and events[-1]["event"]=="studio_panel_too_small"
assert len(hidden)==8
assert fit_or_reduce({"fits":True},view,lambda:None,lambda **r:None,"fixture")
print("Studio supervisor: profile/layout transitions, invalid settings, master visibility, exit containment and shutdown passed")
