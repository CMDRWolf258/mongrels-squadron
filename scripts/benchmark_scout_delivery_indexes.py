"""Measure exact Scout delivery queries on disposable, synthetic old outboxes.

No website transport, player data, or live database. Run the same script
against two source trees with --source-root to compare the additive indexes.
VM counts are lower bounds at a 100-instruction sampling quantum.
"""
import argparse
import ast
from pathlib import Path
import sqlite3
from statistics import median
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--source-root",type=Path,default=Path(__file__).resolve().parents[1]/"standalone/scout")
parser.add_argument("--rows",type=int,default=50000)
parser.add_argument("--repeats",type=int,default=25)
args=parser.parse_args()
assert 0<args.rows<=250000 and args.repeats>=5
sys.path.insert(0,str(args.source_root.resolve()))
from live_reporting import LiveDeliveryCapture

tree=ast.parse((args.source_root/"report_cutover.py").read_text(encoding="utf-8"))
schema=next(n.value for n in ast.walk(tree) if isinstance(n,ast.Constant)
            and isinstance(n.value,str) and "CREATE TABLE runs" in n.value)
INDEXES=("delivery_reports_run","delivery_market_run","delivery_deferred_due")

def measure(db,fn):
    for _ in range(3):assert fn() is None
    samples=[]
    for _ in range(args.repeats):
        at=time.perf_counter_ns()
        assert fn() is None
        samples.append((time.perf_counter_ns()-at)/1e6)
    ticks=[0]
    def vm():
        ticks[0]+=1
    db.set_progress_handler(vm,100)
    try:assert fn() is None
    finally:db.set_progress_handler(None,0)
    return (round(median(samples),3),round(sorted(samples)[int(.95*len(samples))-1],3),ticks[0]*100)

with TemporaryDirectory() as temp:
    db=sqlite3.connect(Path(temp)/"old.sqlite3",isolation_level=None)
    db.executescript(schema)
    cap=LiveDeliveryCapture(temp,transport=SimpleNamespace(owner_key="owner"),resume_pending=True)
    cap.connection=db;cap.scope="scope";cap.run="current"
    cap._before_new_run(db)
    # Simulate a pre-upgrade database, even when running the candidate source.
    for name in INDEXES:db.execute("DROP INDEX IF EXISTS "+name)
    db.executemany("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?)",
        [("old","scope","","",0,"",0,"closed"),("current","scope","","",0,"",0,"capturing")])
    db.executemany("INSERT INTO report_owners VALUES(?,?)",[("old","owner"),("current","owner")])
    db.execute("BEGIN")
    db.executemany("INSERT INTO reports VALUES(?,?,?,?,?,?,?,?)",
        [(str(i),"old","activity","fixture",i,"source","hash","") for i in range(args.rows)])
    db.executemany("INSERT INTO receipts VALUES(?,?,?,?,?,?)",
        [(str(i),"old",1,"acknowledged",0,"fixture") for i in range(args.rows)])
    db.executemany("INSERT INTO archived_report_payloads VALUES(?,?,?)",
        [(str(i),"hash",'{"synthetic":1}') for i in range(args.rows)])
    db.execute("COMMIT")
    page_size=db.execute("PRAGMA page_size").fetchone()[0]
    pages_before=db.execute("PRAGMA page_count").fetchone()[0]
    started=time.perf_counter()
    cap._before_new_run(db)
    upgrade_ms=(time.perf_counter()-started)*1000
    pages_after=db.execute("PRAGMA page_count").fetchone()[0]
    indexes=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'delivery_%' ORDER BY name")]
    print("rows",args.rows,"indexes",indexes,"open/migration ms",round(upgrade_ms,2),
          "additional allocated bytes",(pages_after-pages_before)*page_size,flush=True)
    for resume in (False,True):
        cap.resume_pending=resume
        for market_only in (False,True):
            cap.market_only=market_only
            results=measure(db,lambda:cap._claim(0))
            print("resume",resume,"market_only",market_only,"median/p95 ms, VM lower bound",results,flush=True)
    db.close()
    cap.connection=None
