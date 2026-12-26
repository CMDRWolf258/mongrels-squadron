"""Persistent expedition journal: live evidence, archive, bounded private display."""
from concurrent.futures import Future
from contextlib import closing
from datetime import datetime,timezone
import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock,patch
import sqlite3

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"standalone/scout"))
from expedition_journal import read_journal,project,JournalBrowser,scoped_commander,PAGE_SIZE,MAX_PROJECT_BYTES
from surveyor_migration import destination
from command_deck_model import frame,encode
from command_deck_actions import dispatch,encode_action
spec=importlib.util.spec_from_file_location("journal_surveyor",root/"downloads/mongrel-scout/surveyor.py")
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
cmdr="Wolf258"
address=123
def event(kind,t,**kwargs):
    return {"event":kind,"timestamp":f"2026-10-01T12:{t:02d}:00Z",**kwargs}
def scan(t,body,**kw):
    return event("Scan",t,SystemAddress=address,BodyID=body,BodyName=f"Survey A {body}",ScanType="Detailed",
                 PlanetClass="Water world",MassEM=1.0,WasDiscovered=False,WasMapped=False,**kw)
def organic(kind,t):
    return event("ScanOrganic",t,SystemAddress=address,Body=2,ScanType=kind,
                 Genus="$Codex_Ent_Stratum_Genus_Name;",Genus_Localised="Stratum",
                 Species="$Codex_Ent_Stratum_07_Name;",Species_Localised="Stratum Tectonicas")
def read(folder,**kw):
    v=read_journal(folder,cmdr,**kw)
    assert v["status"]=="ready",v
    return v
def allrows(folder,category="all",index=0):
    first=read(folder,category=category,index=index)
    result=list(first["rows"])
    for page in range(1,(first["total"]+PAGE_SIZE-1)//PAGE_SIZE):
        result.extend(read(folder,index=index,page=page,category=category)["rows"])
    assert len(result)==first["total"]
    return result
with TemporaryDirectory() as tmp:
    folder=Path(tmp)
    assert read_journal(folder,cmdr)["status"]=="no_ledger"
    ledger=module.Surveyor(destination(folder))
    # The transaction context must close the handle even when a caller keeps
    # its reference. Windows otherwise cannot remove a temporary ledger.
    with ledger._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]==0
    try:
        conn.execute("SELECT 1")
        raise AssertionError("SQLite handle remained open")
    except sqlite3.ProgrammingError:
        pass
    try:
        with ledger._connect() as failed_conn:
            failed_conn.execute("INSERT INTO events VALUES (?,?)",(cmdr,"rollback-probe"))
            raise RuntimeError("rollback-probe")
    except RuntimeError as exc:
        assert str(exc)=="rollback-probe"
    try:
        failed_conn.execute("SELECT 1")
        raise AssertionError("Failed SQLite transaction retained handle")
    except sqlite3.ProgrammingError:
        pass
    with ledger._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]==0
    assert read_journal(folder,cmdr)["status"]=="no_expeditions"
    ledger.apply(cmdr,event("FSDJump",0,SystemAddress=address,StarSystem="Survey A"))
    ledger.apply(cmdr,scan(1,1))
    ledger._utc_now=lambda:"2026-10-01T12:02:00Z"
    ledger.control(cmdr,"start")
    ledger.apply(cmdr,event("FSDJump",3,SystemAddress=address,StarSystem="Survey A"))
    ledger.apply(cmdr,event("Scan",4,SystemAddress=address,BodyID=0,BodyName="Survey A",StarType="K",StellarMass=.8,WasDiscovered=False,ScanType="Detailed"))
    high=scan(5,2,WasFootfalled=False)
    ledger.apply(cmdr,high)
    assert ledger.apply(cmdr,high) is None
    ledger.apply(cmdr,scan(6,3),historic=True) # older replay: no milestone
    ledger.apply(cmdr,event("FSSBodySignals",7,SystemAddress=address,BodyID=2,BodyName="Survey A 2",
                           Signals=[{"Type_Localised":"Biological","Count":3}]))
    ledger.apply(cmdr,event("SAASignalsFound",8,SystemAddress=address,BodyID=2,BodyName="Survey A 2",
                           Signals=[{"Type_Localised":"Biological","Count":3}]))
    ledger.apply(cmdr,event("FSSAllBodiesFound",9,SystemAddress=address,Count=4))
    ledger.apply(cmdr,event("SAAScanComplete",10,SystemAddress=address,BodyID=2,BodyName="Survey A 2",ProbesUsed=3,EfficiencyTarget=5))
    ledger.apply(cmdr,event("Disembark",11,SystemAddress=address,BodyID=2,OnPlanet=True,FirstFootfall=True))
    ledger.apply(cmdr,organic("Log",12))
    ledger.apply(cmdr,organic("Sample",13))
    ledger.apply(cmdr,organic("Analyse",14))
    ledger.apply(cmdr,organic("Analyse",15)) # no duplicate specimen
    ledger.apply(cmdr,event("CodexEntry",16,SystemAddress=address,Name_Localised="Lagrange Cloud",SubCategory_Localised="Notable stellar phenomena"))
    ledger.apply(cmdr,event("CodexEntry",17,SystemAddress=address,Name_Localised="Lagrange Cloud",SubCategory_Localised="Notable stellar phenomena"))
    ledger.apply(cmdr,event("SellExplorationData",18,TotalEarnings=1500000,Systems=["Survey A"]))
    ledger.apply(cmdr,event("SellOrganicData",19,BioData=[{"Genus":"$Codex_Ent_Stratum_Genus_Name;","Species":"$Codex_Ent_Stratum_07_Name;",
                         "Species_Localised":"Stratum Tectonicas","Value":19010800,"Bonus":76043200}]))
    ledger.apply(cmdr,event("FSDJump",20,SystemAddress=456,StarSystem="Next system"))
    ledger.apply(cmdr,event("FSDJump",21,SystemAddress=address,StarSystem="Survey A"))
    current=read(folder)
    rows=allrows(folder)
    kinds=[r["kind"] for r in rows]
    assert kinds.count("first_system")==1 and kinds.count("high_value")==1 and kinds.count("bio_signals")==1
    assert kinds.count("first_footfall")==1 and kinds.count("codex")==1 and kinds.count("bio_collection")==1
    assert kinds.count("system")==2 and kinds.count("survey_complete")==1
    assert len(rows)>PAGE_SIZE and current["summary"]["systems"]==2
    bio=next(r for r in rows if r["kind"]=="bio_collection")
    assert bio["detail"]=="Stratum Tectonicas" and bio["amount"]==19010800,bio
    assert current["summary"]["cartoPaid"]==1500000 and current["summary"]["bioPaid"]==95054000
    assert all(not r["system"] for r in allrows(folder,"payouts"))
    assert {r["kind"] for r in allrows(folder,"codex")}=={"codex"}
    assert not any(r["kind"]=="scan" for r in allrows(folder,"highlights"))
    assert {r["kind"] for r in allrows(folder,"biology")}=={"bio_collection","bio_signals","first_footfall"}
    assert not any(r["body"]=="Survey A 1" for r in rows)
    assert not any(r["kind"]=="high_value" and r["body"]=="Survey A 3" for r in rows)
    assert current["summary"]["cartoEstimate"]==ledger.snapshot(cmdr)["expedition"]["estimate"]
    ledger._utc_now=lambda:"2026-10-01T12:22:00Z"
    ledger.control(cmdr,"mark_existing")
    marked=read(folder)
    assert marked["summary"]["cartoEstimate"]==0 and marked["summary"]["bioBase"]==0
    assert any(r["excluded"] for r in allrows(folder))
    ledger.control(cmdr,"undo_existing")
    assert read(folder)["summary"]["cartoEstimate"]==current["summary"]["cartoEstimate"]
    ledger._utc_now=lambda:"2026-10-01T12:23:00Z"
    ledger.control(cmdr,"end")
    ledger._utc_now=lambda:"2026-10-01T12:24:00Z"
    ledger.control(cmdr,"start")
    ledger.apply(cmdr,event("FSDJump",25,SystemAddress=789,StarSystem="Another system"))
    ledger.apply(cmdr,event("SellExplorationData",26,TotalEarnings=66))
    assert read(folder)["expeditionCount"]==2 and read(folder)["summary"]["cartoPaid"]==66
    archived=read(folder,index=1)
    assert archived["endedAt"]=="2026-10-01T12:23:00Z" and archived["summary"]["cartoPaid"]==1500000
    assert read_journal(folder,"Another commander")["status"]=="no_expeditions"
    # Read-only query leaves the database byte-for-byte intact.
    raw=destination(folder).read_bytes()
    assert read(folder,index=1)["status"]=="ready" and destination(folder).read_bytes()==raw
    # Simulate an older ledger before the milestone table existed. Known
    # credits and actual payments survive; no reconstructed discoveries.
    with closing(sqlite3.connect(destination(folder))) as db, db:
        db.execute("DROP TABLE expedition_log")
    old=read(folder,index=1)
    assert old["detailCount"]==0 and old["summary"]["cartoPaid"]==1500000
    assert not any(r["kind"]=="first_system" for r in allrows(folder,index=1))
    assert read(folder,index=500,page=500,category="payouts")["page"]==0

    # No disk access on the UI thread: exercise request, pending, result, and
    # commander/generation change while an async response is still outstanding.
    class Worker:
        def __init__(self): self.calls=[]
        def submit(self,fn,*args):
            f=Future();self.calls.append((fn,args,f));return f
        def shutdown(self,**kw): pass
        def complete(self):
            fn,args,f=self.calls[-1];f.set_result(fn(*args))
    worker=Worker();browser=JournalBrowser(folder,worker)
    scope=(1,cmdr)
    assert browser.request("journal_open",scope)
    assert browser.view(scope)["status"]=="loading"
    assert not browser.request("journal_next",scope)
    worker.complete()
    assert browser.view(scope)["status"]=="ready"
    assert browser.request("journal_older",scope)
    worker.complete()
    assert browser.view(scope)["index"]==1
    assert browser.request("journal_filter_payouts",scope)
    worker.complete()
    data=browser.view(scope)
    assert data["category"]=="payouts"
    assert browser.request("journal_next",scope)
    assert browser.view((2,"Other"))["status"]=="idle"
    assert worker.calls[-1][2].cancelled()
    assert browser.view(None)["status"]=="identity_unverified"
    browser.close()
    assert not browser.request("journal_open",scope)
    snap={"status":"observed","unread":False,"observation":{"commander":cmdr,"timestamp":"2026-10-01T12:26:00Z","shutdown_observed":True}}
    assert scoped_commander(snap,1,1)==scope and scoped_commander(snap,1,6) is None
    assert scoped_commander({**snap,"unread":True},1,1) is None
    private={**data,"path":"PRIVATE","rows":[{**r,"credential":"PRIVATE"} for r in data["rows"]]}
    wire=encode(frame(snap,None,age=1,expedition_journal=private))
    assert b"PRIVATE" not in wire and b"carto_sale" in wire and b"1500000" in wire
    assert frame(snap,None,age=8,expedition_journal=private)["expeditionJournal"]["status"]=="idle"
    big={**data,"rows":[{"kind":"codex","time":"2026-10-01T12:00:00Z","system":"🚀"*500,"body":"🚀"*500,"detail":"🚀"*500}]*8}
    import json
    projected=project(big)
    assert len(projected["rows"])==8 and len(json.dumps(projected,ensure_ascii=True).encode())<=MAX_PROJECT_BYTES
    app=Mock();app.closed=False;app.request_expedition_journal.return_value=True
    with patch("release_policy.command_deck_available",return_value=True):
        assert dispatch(app,"journal_open")
    app.request_expedition_journal.assert_called_once_with("journal_open")
    try:
        encode_action("journal_filter_"+"arbitrary")
        raise AssertionError("arbitrary filters accepted")
    except ValueError:
        pass
print("Expedition journal persistence, old-ledger reconstruction, exclusions, commander isolation, pagination, payout separation, and bounded async display passed")
