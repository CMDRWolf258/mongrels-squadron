"""Synthetic outbox query benchmark; no live store, report delivery or network.

Run from any directory. Extract only the named methods and original schema
from the checked-out source to measure query scaling without activation.
VM counts are lower bounds at a 1000-instruction sampling quantum.
"""
import argparse, ast, sqlite3, json, time, tempfile
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from statistics import median, mean
from unittest.mock import patch
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source-root',type=Path,default=Path(__file__).resolve().parents[1]/'standalone/scout',
                    help='Directory containing exact baseline or candidate source files (not a live store)')
root=parser.parse_args().source_root
cut=ast.parse((root/'report_cutover.py').read_text())
live=ast.parse((root/'live_reporting.py').read_text())
scope={"json":json,"sqlite3":sqlite3,"time":time,"deepcopy":deepcopy}
def extract(tree,cls,names):
    node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls)
    node.body=[n for n in node.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in node.body}==set(names)
    exec(compile(ast.Module(body=[node],type_ignores=[]),"<exact class methods>","exec"),scope)
optimized=any(isinstance(n,ast.FunctionDef) and n.name=="_summary_revision" for n in live.body)
extract(cut,"CutoverCapture",["summary"])
common=["_claim_scope","_claim","_capture_usage","summary"]
live_methods=["_claim_scope","summary"]
if optimized:
    common+=["_read_summary_counts","_summary_counts"]
    live_methods+=["_read_summary_counts","_summary_context","_summary_counts"]
    constant=next(n for n in live.body if isinstance(n,ast.Assign) and
                  any(isinstance(t,ast.Name) and t.id=="SUMMARY_RECHECK_SECONDS" for t in n.targets))
    exec(compile(ast.Module(body=[constant],type_ignores=[]),"<recheck interval>","exec"),scope)
extract(live,"DeliveryCapture",common)
extract(live,"LiveDeliveryCapture",live_methods)
for name in (("outbox_counts","_summary_revision") if optimized else ("outbox_counts",)):
    fn=next(n for n in live.body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),"<exact "+name+">","exec"),scope)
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
    sql=[]
    db.set_trace_callback(sql.append)
    try: fn()
    finally: db.set_trace_callback(None)
    return (round(median(times),3),round(sorted(times)[int(.95*repeats)-1],3),n[0]*1000,
            sum("COUNT(*)" in q.upper() for q in sql),sum(q.upper().startswith("PRAGMA") for q in sql))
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
            print("archived",n,"resume",resume,"summary median/p95/minVM/countSQL/pragmaSQL",s,
                  "idle claim",claim,"capacity usage",usage,flush=True)
            if optimized:
                def cold_summary():
                    cap._summary_cache=None
                    return cap.summary()
                cold=stats(cold_summary)
                assert s[3]==0 and s[4]==2 and cold[3]==3, (s,cold)
                print("archived",n,"resume",resume,"forced aggregate refresh median/p95/minVM/countSQL/pragmaSQL",
                      cold,flush=True)
    # Virtual 1s desktop polls at the largest synthetic resume scope.
    # The clock is virtual but measured SQL/Python time is real. Timing includes
    # statement tracing in both variants for deterministic aggregate counts.
    cap.resume_pending=True
    for write_every in (None,5,1):
        virtual=[0.]
        samples=[];queries=[]
        cap._summary_cache=None
        with patch("time.monotonic",new=lambda:virtual[0]):
            for i in range(40):
                virtual[0]=float(i)
                if write_every is not None and i%write_every==0:
                    db.execute("UPDATE runs SET cursor_offset=cursor_offset+1 WHERE id='current'")
                db.set_trace_callback(queries.append)
                try:
                    start=time.perf_counter_ns()
                    cap.summary()
                    samples.append((time.perf_counter_ns()-start)/1e6)
                finally:
                    db.set_trace_callback(None)
        aggregates=sum("COUNT(*)" in q.upper() for q in queries)
        expected=(4*40 if not optimized else 3*(4 if write_every is None else 40//write_every))
        assert aggregates==expected,(aggregates,expected)
        print("virtual_40_polls", "cursor_write_every",write_every,
              "mean_ms",round(mean(samples),3),"total_aggregate_queries",aggregates,flush=True)
    db.close()
