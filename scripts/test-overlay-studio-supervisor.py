"""Deterministic supervisor lifecycle tests; no production app or process launch."""
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
import sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from studio_layout import defaults,replace_panel,save,load
from studio_supervisor import StudioSupervisor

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
print("Studio supervisor: profile/layout transitions, invalid settings, master visibility, exit containment and shutdown passed")
