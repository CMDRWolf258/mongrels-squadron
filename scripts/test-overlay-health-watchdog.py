from pathlib import Path
from types import SimpleNamespace
from threading import RLock
import sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from health_watchdog import HealthWatchdog
from renderer_health import encode_health
from studio_supervisor import StudioSupervisor
from studio_layout import defaults,replace_panel,save

clock=[0.]
def make(): return HealthWatchdog(["navigation"],clock=lambda:clock[0])
loading={"loaded":False,"pending":False,"visible":False,"verified":False}
hidden={**loading,"loaded":True}
def beat(w,seq,row): assert w.lease.push(encode_health(seq,{"navigation":row}))
w=make()
assert w.status()=="starting"
clock[0]=30.001
assert w.status()=="health_startup_timeout"
clock[0]=0
w=make();beat(w,1,loading)
assert w.status()=="starting"
clock[0]=1
beat(w,2,hidden)
assert w.status()=="running"
clock[0]=3.001
assert w.status()=="health_timeout"
beat(w,3,hidden)
assert w.status()=="health_timeout"
clock[0]=0
w=make();clock[0]=31;beat(w,1,hidden);assert w.status()=="health_startup_timeout"
clock[0]=0
w=make();beat(w,1,hidden);assert w.status()=="running"
beat(w,2,loading);assert w.status()=="health_readiness_lost"
clock[0]=0
w=make();beat(w,1,hidden);assert w.status()=="running"
w.lease.close();assert w.status()=="health_closed"
clock[0]=0
w=make()
for i in range(1,32):
    clock[0]=i
    beat(w,i,loading)
    result=w.status()
assert result=="health_startup_timeout"

class Child:
    created=[]
    def __init__(self,app,**kwargs):
        self.proc=self
        self.running=False
        self.watch=make()
        self.created.append(self)
    def start(self): self.running=True
    def stop(self): self.running=False
    def poll(self): return None if self.running else 0
    def health_status(self): return self.watch.status()
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"layout.json"
    config=defaults();config["enabled"]=True
    config=replace_panel(config,"combat","navigation",{"visible":True})
    save(path,config)
    gates={"masterVisible":True}
    app=SimpleNamespace(store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),layout_snapshot=lambda:gates)
    s=StudioSupervisor(app,path,mode="unified",factory=Child)
    clock[0]=0
    s.step();assert s.status=="starting"
    first=s.child
    beat(first.watch,1,hidden)
    s.step();assert s.status=="running"
    clock[0]=2.1
    s.step();assert s.child is None and not first.running and s.status=="health_timeout"
    for _ in range(4): s.step()
    assert len(Child.created)==1 and s.status=="health_timeout"
    gates["masterVisible"]=False;s.step()
    gates["masterVisible"]=True;s.step()
    assert len(Child.created)==2 and s.status=="starting"
    s.child.watch.lease.close()
    s.step();assert s.child is None and s.status=="health_closed"
    s.stop()
print("Health supervision: startup bounds, hidden readiness, expiry, EOF and failed-generation containment passed")
