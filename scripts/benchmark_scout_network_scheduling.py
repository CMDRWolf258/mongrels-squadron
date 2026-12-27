"""Virtual-hour schedule probe; no real requests, authorization or credentials.

Extract actual worker scheduling classes and constants; inject a virtual
clock, qualification/payload boundary, and single-flight fake executor.
Worker launches are not HTTP request counts.
"""
import ast, time, json
from datetime import datetime,timezone
from pathlib import Path
from threading import Event
from types import SimpleNamespace

root=Path(__file__).resolve().parents[1]
clock=[0]; launches=[]; current=[]
latency=1; result="stored"
class Future:
    def __init__(self,delay,value):
        self.at=clock[0]+delay; self.value=value
    def done(self):return clock[0]>=self.at
    def result(self):
        assert self.done()
        return self.value
    def cancel(self):return False
class Executor:
    def __init__(self,max_workers,**kw):assert max_workers==1
    def submit(self,fn,*args,**kwargs):
        assert not current or current[-1].done(), "overlapping request"
        launches.append(clock[0])
        f=Future(latency,result);current.append(f);return f
    def shutdown(self,**kw):pass
globals_={"ThreadPoolExecutor":Executor,"Event":Event,"time":time,"datetime":datetime,
          "timezone":timezone,"json":json,
          "qualified":lambda s,c:True,"vehicle_context":lambda s,wall:s.get("vehicle"),
          "evaluate":lambda s,c,w:({"observedAt":s["observedAt"]},"ship"),
          "fetch_hud_feed":lambda *a:None}
def extract(path,cls,constants):
    tree=ast.parse((root/path).read_text())
    nodes=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in constants for t in n.targets)]
    assert len(nodes)==len(constants), (path,constants)
    nodes += [n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),path,"exec"),globals_)
extract("standalone/scout/ship_link.py","TelemetryPublisher",("INTERVAL","FAILURE_INTERVAL"))
extract("standalone/scout/hud_website_feed.py","HudFeedWorker",("REFRESH_SECONDS","FAILURE_SECONDS","EXPIRY_SECONDS"))
def run(which, delay, answer, rhino=False):
    global latency,result
    latency,result=delay,answer;launches.clear();current.clear();clock[0]=0
    if which=="ship":
        obj=globals_["TelemetryPublisher"](SimpleNamespace(commander="fixture"),clock=lambda:clock[0])
        for i in range(3600):
            clock[0]=i
            obj.tick({"observedAt":str(i),"vehicle":"Rhino" if rhino and 600<=i<2400 else None})
        if rhino:assert not any(600<=i<2400 for i in launches)
    else:
        obj=globals_["HudFeedWorker"]("fixture",clock=lambda:clock[0])
        for i in range(3600):
            clock[0]=i;obj.tick(("epoch","fixture"))
    delta=min(b-a for a,b in zip(launches,launches[1:]))
    print(which, "virtual_delay",delay,"answer",str(answer)[:30],"rhino",rhino,"launches",len(launches),"min_gap",delta)
    assert delta>=delay+(60 if answer in ("stored",("ok",{})) else 120)
    obj.close()
for which,ok,bad in [("ship","stored","telemetry_unavailable"),("feed",("ok",{}),("connection_unavailable",None))]:
    for delay,answer in [(1,ok),(90,ok),(1,bad)]:
        run(which,delay,answer)
run("ship",1,"stored",True)
# A switch during an outstanding read cannot launch another request or keep
# the old scope's response. Fake transport does not evaluate live identity.
launches.clear();current.clear();latency=90;result=("ok",{"fixture":"old"})
clock[0]=0;obj=globals_["HudFeedWorker"]("fixture",clock=lambda:clock[0]);obj.tick(("epoch","one"))
clock[0]=1;obj.tick(("epoch","two"));assert launches==[0] and obj.feed is None
clock[0]=89;obj.tick(("epoch","two"));assert launches==[0]
clock[0]=90;result=("ok",{"fixture":"new"});obj.tick(("epoch","two"));assert obj.feed is None and launches==[0,90]
clock[0]=180;obj.tick(("epoch","two"));assert obj.feed=={"fixture":"new"}
print("Slow scope switch: single in-flight, old result discarded, new result accepted")

obj.close()
