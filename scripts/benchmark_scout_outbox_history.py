"""Synthetic outbox query benchmark; no live store, report delivery or network.

Run from any directory. Extract only the named methods and original schema
from the checked-out source to measure query scaling without activation.
VM counts are lower bounds at a 1000-instruction sampling quantum.
"""
import ast, sqlite3, json, time, tempfile
from pathlib import Path
from types import SimpleNamespace
from statistics import median
root=Path(__file__).resolve().parents[1]/'standalone/scout'
cut=ast.parse((root/'report_cutover.py').read_text())
live=ast.parse((root/'live_reporting.py').read_text())
scope={"json":json}
def extract(tree,cls,names):
    node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls)
    node.body=[n for n in node.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in node.body}==set(names)
    exec(compile(ast.Module(body=[node],type_ignores=[]),"<exact class methods>","exec"),scope)
extract(cut,"CutoverCapture",["summary"])
extract(live,"DeliveryCapture",["_claim_scope","_claim","_capture_usage","summary"])
extract(live,"LiveDeliveryCapture",["_claim_scope","summary"])
fn=next(n for n in live.body if isinstance(n,ast.FunctionDef) and n.name=="outbox_counts")
exec(compile(ast.Module(body=[fn],type_ignores=[]),"<exact outbox counts>","exec"),scope)
# Pull schema literals from the actual source, rather than approximating indexes.
cut=ast.parse((root/"report_cutover.py").read_text());live=ast.parse((root/"live_reporting.py").read_text())
base_sql=next(n.value for n in ast.walk(cut) if isinstance(n,ast.Constant) and isinstance(n.value,str) and "CREATE TABLE runs" in n.value)
tables=[next(n.value for n in ast.walk(live) if isinstance(n,ast.Constant) and isinstance(n.value,str) and f"CREATE TABLE IF NOT EXISTS {name} (" in n.value)
        for name in ("receipts","archived_report_payloads","report_owners","resolutions")]
def stats(fn,repeats=40):
    for _ in range(5): fn()
    times=[]
    for _ in range(repeats):
        t=time.perf_counter_ns();fn();times.append((time.perf_counter_ns()-t)/1e6)
    n=[0]
    def tick():n[0]+=1
    db.set_progress_handler(tick,1000)
    fn()
    db.set_progress_handler(None,0)
    return round(median(times),3),round(sorted(times)[int(.95*repeats)-1],3),n[0]*1000
with tempfile.TemporaryDirectory() as tmp:
    db=sqlite3.connect(Path(tmp)/'synthetic.sqlite3',isolation_level=None)
    db.execute("PRAGMA synchronous=FULL")
    db.executescript(base_sql)
    for q in tables:db.execute(q)
    db.executemany("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?)",
        [("historical","scope","","",0,"",0,"closed"),("current","scope","","",0,"",0,"capturing")])
    db.executemany("INSERT INTO report_owners VALUES(?,?)",[("historical","owner"),("current","owner")])
    cap=object.__new__(scope["LiveDeliveryCapture"])
    cap.connection=db;cap.run="current";cap.scope="scope";cap.transport=SimpleNamespace(owner_key="owner")
    cap.send_blocked=False;cap.reason="capturing";cap._delivery_allowed=lambda:True
    done=0
    for n in (100,1000,10000,50000):
        count=n-done
        db.execute("BEGIN")
        db.executemany("INSERT INTO reports VALUES(?,?,?,?,?,?,?,?)",
            [(str(i),"historical","activity","fixture",i,"source","hash","") for i in range(done,n)])
        db.executemany("INSERT INTO receipts VALUES(?,?,?,?,?,?)",
            [(str(i),"historical",1,"acknowledged",0,"fixture") for i in range(done,n)])
        db.executemany("INSERT INTO archived_report_payloads VALUES(?,?,?)",
            [(str(i),"hash",'{"synthetic":1}') for i in range(done,n)])
        db.execute("COMMIT");done=n
        for resume in (False,True):
            cap.resume_pending=resume
            result=cap.summary();assert result["outboxStates"]=={"acknowledged":n}
            assert cap._claim(0) is None and cap._capture_usage()==(0,0)
            s=stats(cap.summary);claim=stats(lambda:cap._claim(0));usage=stats(cap._capture_usage)
            print("archived",n,"resume",resume,"summary median/p95/minVM",s,"idle claim",claim,"capacity usage",usage,flush=True)
    db.close()
