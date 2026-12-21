"""Live-only durable mining history, local scope, comparisons and frame safety."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import sqlite3
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone/scout"))
from journal_reader import JournalReader
from mining_history import MiningHistory,project,project_live,PAGE_SIZE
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
    assert first["miningSession"]["status"]=="waiting"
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
    assert out["miningSession"]["refinedTons"]==12 and reader.poll()["miningHistory"]==h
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
    # Restart does not reconstruct output or add another copy. Prior active
    # checkpoint recedes to interrupted without claiming an observed end.
    reopened=JournalReader(journal,mining_history_root=prefs)
    snap=reopened.poll()
    assert snap["miningSession"]["status"]=="waiting"
    assert snap["miningHistory"]["total"]==2
    interrupted=snap["miningHistory"]["rows"][0]
    assert interrupted["id"]==ship["id"] and interrupted["status"]=="interrupted" and interrupted["endedAt"] is None
    assert project(snap["miningHistory"])["rows"][0]["status"]=="interrupted"
    # Fresh current frame only, no user identifiers from the local database.
    snap["hudCompatibilityReady"]=True
    deck=frame(snap,None,age=1)
    assert deck["miningHistory"]["total"]==2 and deck["miningLive"] is None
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
