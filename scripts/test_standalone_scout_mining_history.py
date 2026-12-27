"""Live-only durable mining history, local scope, comparisons and frame safety."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from unittest.mock import patch
import json
import sqlite3
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone/scout"))
from journal_reader import JournalReader
from mining_history import MiningHistory,project,project_live,PAGE_SIZE,INSIGHT_WINDOW,summarize,project_insights,record
from mining_session import MiningSession
from command_deck_model import frame,encode
from desktop import Desktop
from types import SimpleNamespace

with TemporaryDirectory() as directory:
    root=Path(directory)
    journal=root/"logs";journal.mkdir()
    prefs=root/"local"
    start=datetime.now(timezone.utc).replace(microsecond=0)-timedelta(seconds=110)
    path=journal/("Journal."+start.strftime("%Y-%m-%dT%H%M%S")+".01.log")
    def event(kind,t,**fields):
        return {"event":kind,"timestamp":(start+timedelta(seconds=t)).isoformat(),**fields}
    def raw(*events):
        return "".join(json.dumps(r)+"\n" for r in events).encode()
    path.write_bytes(raw(event("Fileheader",0,gameversion="4.5.0.2",part=1),
        event("LoadGame",0,Commander="Synthetic",GameMode="Solo",Ship="type8",ShipID=42),
        event("Location",0,StarSystem="Example",SystemAddress=123),
        event("Loadout",0,Ship="type8",ShipID=42,CargoCapacity=200),
        event("LaunchSRV",0,SRVType="mev_rhino",PlayerControlled=True),
        event("MiningRefined",1,Type="monazite",Count=50)))
    reader,first=Desktop.read(None,journal,mining_history_root=prefs)
    assert first["miningSession"]["refinedTons"]==50 and first["miningSession"]["recoveredFromJournal"]
    assert first["miningHistory"]["total"]==0
    assert not (prefs/"mining-history-v1.sqlite3").exists()
    def append(*events,page=0):
        with path.open("ab") as stream:stream.write(raw(*events))
        return Desktop.read(reader,journal,mining_history_root=prefs,mining_page=page)[1]
    # Same-second genuine refinery events, cargo transfers, pickups, purchases
    # and an unverified material event: only the refinery produces tonnage.
    out=append(event("MiningRefined",2,Type="monazite",Count=2),
               event("MiningRefined",2,Type="monazite",Count=2),
               event("MiningRefined",22,Type="monazite",Count=3),
               event("CargoTransfer",24,Transfers=[{"Type":"monazite","Count":7,"Direction":"toship"}]),
               event("CollectCargo",25,Type="gold",Count=4),
               event("MaterialCollected",26,Name="iron",Count=10),
               event("MiningRefined",32,Type="monazite",Count=5))
    h=out["miningHistory"];a=h["rows"][0]
    assert h["total"]==1 and a["status"]=="active" and a["refinedTons"]==12
    assert a["surfaceRefinedTons"]==a["rhinoRefinedTons"]==12 and a["shipRefinedTons"]==0
    assert a["surfacePickupCount"]==4 and a["productionSeconds"]==20 and a["elapsedSeconds"]==30
    assert a["refinedPerHour"] is None
    assert out["miningSession"]["refinedTons"]==62 and reader.poll()["miningHistory"]==h
    # Closing and starting another session within the same journal poll must
    # preserve BOTH checkpoints. A market quote qualifies only at the endpoint.
    out=append(event("Market",40,StationName="Port",MarketID=1,Items=[{"Name":"monazite","SellPrice":4000,"Demand":100}]),
        event("DockSRV",45),event("SupercruiseEntry",65),
        event("MiningRefined",67,Type="platinum",Count=3),
        event("MarketBuy",69,Type="platinum",Count=60),
        event("MiningRefined",71,Type="platinum",Count=2))
    h=out["miningHistory"];assert h["total"]==2
    ship,rhino=h["rows"]
    assert rhino["id"]==a["id"] and rhino["status"]=="ended" and rhino["outputValue"]==48000
    assert rhino["elapsedSeconds"]==63 and rhino["refinedPerHour"]==round(12*3600/63,1)
    assert ship["shipRefinedTons"]==5 and ship["surfaceRefinedTons"]==0 and ship["productionSeconds"]==0
    assert ship["outputValue"] is None and ship["status"]=="active"
    # Restart reconstructs the read-only display without adding another
    # archive copy. The prior durable checkpoint still becomes interrupted.
    reopened=JournalReader(journal,mining_history_root=prefs)
    snap=reopened.poll()
    assert snap["miningSession"]["refinedTons"]==5 and snap["miningSession"]["recoveredFromJournal"]
    assert snap["miningHistory"]["total"]==2
    interrupted=snap["miningHistory"]["rows"][0]
    assert interrupted["id"]==ship["id"] and interrupted["status"]=="interrupted" and interrupted["endedAt"] is None
    assert project(snap["miningHistory"])["rows"][0]["status"]=="interrupted"
    # Fresh current frame only, no user identifiers from the local database.
    snap["hudCompatibilityReady"]=True
    deck=frame(snap,None,age=1)
    assert deck["miningHistory"]["total"]==2 and deck["miningLive"]["shipRefinedTons"]==5
    assert deck["miningHistory"]["insights"]["groups"]["rhino"]["tons"]==12
    assert deck["miningHistory"]["insights"]["groups"]["ship"]["sessions"]==0
    assert b"mining-history-v1.sqlite3" not in encode(deck)
    assert frame(snap,None,age=6)["miningHistory"]["status"]=="unavailable"
    assert frame({**snap,"unread":True},None,age=1)["miningHistory"]["status"]=="unavailable"
    assert reopened.poll()["miningHistory"]["total"]==2
    # No exposure across commander or exact folder.
    store=MiningHistory(prefs,journal)
    assert store.view("Other",None)["total"]==0
    assert MiningHistory(prefs,root/"other-logs").view("Synthetic",None)["total"]==0
    # Every new genuine output after restart creates its own observed session.
    reader=reopened
    out=append(event("MiningRefined",75,Type="platinum",Count=3))
    assert out["miningHistory"]["total"]==3
    assert out["miningHistory"]["rows"][0]["refinedTons"]==3
    assert out["miningSession"]["refinedTons"]==8
    assert out["miningHistory"]["rows"][1]["status"]=="interrupted"
    # Gap retirement must checkpoint even though the resulting frame is not
    # eligible for live mining or a complete journal identity.
    with path.open("ab") as stream:stream.write(b"{broken}\n")
    reader.poll()
    saved=MiningHistory(prefs,journal).view("Synthetic",None)
    assert saved["total"]==3 and saved["rows"][0]["status"]=="interrupted"
    assert saved["rows"][0]["endReason"]=="Journal gap"
    # A corrupt/forged display record is not passed into the Deck.
    bad={**saved,"rows":[{**saved["rows"][0],"shipRefinedTons":999}]}
    assert project(bad)["status"]=="storage_warning"
    assert project_live({"status":"active","refinedTons":1,"shipRefinedTons":1,"surfaceRefinedTons":0,
                         "hold":{"used":3,"capacity":5,"free":9},"fillSeconds":10})["fillSeconds"] is None

with TemporaryDirectory() as directory:
    root=Path(directory);store=MiningHistory(root,root/"logs")
    s=MiningSession(store.stage)
    start=datetime(2026,12,1,tzinfo=timezone.utc)
    for i in range(PAGE_SIZE+2):
        t=start+timedelta(minutes=i*3)
        s.observe("Pilot",{"event":"MiningRefined","timestamp":t.isoformat(),"Type":"platinum","Count":2},"System",123,42)
        s.observe("Pilot",{"event":"Docked","timestamp":(t+timedelta(minutes=2)).isoformat()},"System",123,42)
    s.retire()
    # Temporary disk failure must not block an observation or discard pending
    # verified checkpoints. Repeated retries replace by identity, not addition.
    with patch("mining_history.sqlite3.connect",side_effect=sqlite3.OperationalError("disk unavailable")):
        assert store.view("Pilot",None)["status"]=="storage_warning"
    first=store.view("Pilot",None)
    assert first["total"]==PAGE_SIZE+2 and first["more"] and len(first["rows"])==PAGE_SIZE
    second=store.view("Pilot",None,1)
    assert second["page"]==1 and not second["more"] and len(second["rows"])==2
    assert len({r["id"] for r in first["rows"]+second["rows"]})==PAGE_SIZE+2
    assert store.view("Pilot",None,100)["page"]==1
    assert store.view("pilot",None)["total"]==PAGE_SIZE+2
    assert sum(r["refinedTons"] for r in first["rows"]+second["rows"])==2*(PAGE_SIZE+2)
    assert project(first)["total"]==PAGE_SIZE+2
    app=SimpleNamespace(closed=False,command_deck_preview=object(),deck_journal_scope=lambda:(1,"Pilot"),
        last_snapshot={"miningHistory":first},mining_history_page=0)
    assert Desktop.request_mining_history(app,"mining_history_older") and app.mining_history_page==1
    app.last_snapshot={"miningHistory":second}
    assert Desktop.request_mining_history(app,"mining_history_newer") and app.mining_history_page==0
    app.deck_journal_scope=lambda:None
    assert not Desktop.request_mining_history(app,"mining_history_older")
print("Persistent mining: live-only journal events, verified Rhino vs ship, transfers excluded, checkpoint restart, interruption, quote scope, pagination, storage retry and Deck validation passed")


# The comparisons consume full stored commodities, not truncated display rows,
# and are independent of which session page is open.
def checkpoint(i,system,ship,surface,rhino,seconds,items,state="ended"):
    t=datetime(2026,11,1,tzinfo=timezone.utc)+timedelta(hours=i)
    end=t+timedelta(seconds=seconds)
    return {"id":format(i+1,"032x"),"status":state,"startedAt":t.isoformat(),"lastAt":end.isoformat(),
        "endedAt":None if state=="active" else end.isoformat(),"endReason":"Docked" if state=="ended" else "",
        "system":system,"refinedTons":ship+surface,"shipRefinedTons":ship,"surfaceRefinedTons":surface,
        "rhinoRefinedTons":rhino,"refined":[{"name":name,"count":count} for name,count in items],
        "surfacePickups":[],"productionSeconds":0}

with TemporaryDirectory() as directory:
    root=Path(directory);store=MiningHistory(root,root/"logs")
    rows=[
        checkpoint(0,"Ring A",30,0,0,600,[("Platinum",30)]),
        checkpoint(1,"ring a",60,0,0,1800,[("Platinum",55),("Gold",5)]),
        checkpoint(2,"Ring A",25,0,0,30,[("Platinum",25)]),
        checkpoint(3,"Moon B",0,100,100,3600,[("Monazite",100)]),
        checkpoint(4,"Moon B",0,30,30,600,[("Monazite",29),("Gold",1)]),
        checkpoint(5,"Moon B",0,20,0,600,[("Gold",20)]),
        checkpoint(6,"Mixed C",15,15,15,1200,[("Platinum",15),("Gold",15)]),
        checkpoint(7,"Outlier D",200,0,0,60,[("Platinum",200)]),
        checkpoint(8,"Interrupted E",999,0,0,100,[("Platinum",999)],"interrupted"),
        checkpoint(9,"Current F",800,0,0,100,[("Platinum",800)],"active"),
        checkpoint(10,"Lots of commodities",18,0,0,900,[(f"Commodity {i}",2) for i in range(9)])
    ]
    for row in rows:store.stage("Pilot",row)
    first=store.view("Pilot",rows[9]["id"])
    second=store.view("Pilot",rows[9]["id"],1)
    assert first["insights"]==second["insights"]
    all_views=project(first)["insights"];assert all_views["sampled"]==len(rows)
    g=all_views["groups"]
    assert g["all"]["sessions"]==9 and g["all"]["tons"]==513
    # No averaging rates by session; 90 t in 2400 s -> 135 t/h.
    ring=next(x for x in g["ship"]["fastest"] if x["name"].casefold()=="ring a")
    assert ring["tons"]==115 and ring["rateTons"]==90 and ring["rateSessions"]==2 and ring["rate"]==135
    assert all(x["name"]!="Outlier D" for x in g["ship"]["fastest"])
    assert g["rhino"]["sessions"]==2 and g["rhino"]["tons"]==130 and g["rhino"]["rate"]==round(130*3600/4200,1)
    assert g["surface"]["sessions"]==3 and g["surface"]["tons"]==150
    assert g["mixed"]["tons"]==30 and g["mixed"]["sessions"]==1
    assert g["all"]["commodityCount"]==12
    assert g["all"]["commodities"][0]["name"]=="Platinum" and g["all"]["commodities"][0]["tons"]==325
    assert g["all"]["commodities"][0]["sessions"]==5
    assert g["all"]["systems"][0]["name"]=="Outlier D" # output is distinct from rate
    assert not MiningHistory(root,root/"other").view("Pilot",None)["insights"]["groups"]["all"]["sessions"]
    assert not store.view("Other",None)["insights"]["groups"]["all"]["sessions"]
    # An active checkpoint closing immediately invalidates the comparison cache.
    complete={**rows[9],"status":"ended","endedAt":rows[9]["lastAt"]}
    store.stage("Pilot",complete)
    assert project(store.view("Pilot",None))["insights"]["groups"]["all"]["tons"]==1313
    # Projection rejects malformed summaries without dropping usable history.
    corrupt=json.loads(json.dumps(first))
    corrupt["insights"]["groups"]["ship"]["fastest"][0]["rateSessions"]=1
    projected=project(corrupt)
    assert projected["insights"] is None and projected["rows"]
    # Stale/stopped identity cannot display comparisons.
    fresh={"miningHistory":first,"commander":"Pilot","journalCoverage":{"status":"complete"}}
    assert frame(fresh,None,age=6)["miningHistory"]["status"]=="unavailable"

with TemporaryDirectory() as directory:
    root=Path(directory);store=MiningHistory(root,root/"logs")
    for i in range(INSIGHT_WINDOW+3):
        store.stage("Pilot",checkpoint(i,"Bounded",i+1,0,0,60,[("Platinum",i+1)]))
    first=store.view("Pilot",None)
    assert first["total"]==INSIGHT_WINDOW+3
    view=project(first)["insights"]
    assert view["sampled"]==INSIGHT_WINDOW and view["groups"]["all"]["sessions"]==INSIGHT_WINDOW
    assert view["groups"]["all"]["tons"]==sum(range(4,INSIGHT_WINDOW+4))
    # The aggregation cache survives pagination; no repeat 100-row query.
    again=store.view("Pilot",None,2)
    assert again["insights"] is first["insights"]
    # Bad older row is outside page 0, but still within the sample. Keep
    # usable session rows while declining to display partial rankings.
    with closing(sqlite3.connect(store.path)) as db:
        with db:
            db.execute("UPDATE mining_session SET payload=? WHERE id=?",("{}",format(50,"032x")))
    damaged=MiningHistory(root,root/"logs").view("Pilot",None)
    assert damaged["status"]=="ready" and damaged["rows"] and damaged["insights"] is None

print("Mining comparisons: weighted rates, minimum sample, short/interrupted/active exclusion, exact method breakdown, full commodity records, page-independent bounded sample and scoped projection passed")
