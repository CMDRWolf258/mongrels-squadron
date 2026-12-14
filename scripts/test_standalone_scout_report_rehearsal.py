"""Transactional dry-run queue fixtures. No network or real game data."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import json
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from report_rehearsal import RehearsalQueue,scope_key
from journal_reader import JournalReader

class Shadow:
    def reset(self,*args): pass
    def observe(self,*args): pass
    def snapshot(self): return {}

with TemporaryDirectory() as tmp:
    root=Path(tmp)
    journal=root/"Journal.2026-12-13T100000.01.log"
    def e(kind,**fields):
        return {"event":kind,"timestamp":"2026-12-13T10:00:00Z",**fields}
    sale=e("MarketSell",Type="gold",Count=2,TotalSale=200,AvgPricePaid=50,SellPrice=100)
    entries=[e("Fileheader",part=1,gameversion="4.0"),e("LoadGame",Commander="Pilot"),
             e("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
               StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42,
               StarPos=[1,2,3],Population=100,Factions=[{"Name":"Regiment of Imperial Mongrels","Influence":1}]),
             e("Cargo",Count=0),e("MarketBuy",Type="gold",Count=4),sale,sale]
    journal.write_text("".join(json.dumps(x)+"\n" for x in entries),encoding="utf-8")
    snap=JournalReader(root,shadow_surveyor=Shadow()).poll()
    rows=snap["activityPreview"]["rows"]
    assert len(rows)==2 and rows[0]["sourceIdentity"]["offset"]!=rows[1]["sourceIdentity"]["offset"]
    queue=RehearsalQueue(root/"prefs")
    scope=scope_key("Pilot",root)
    assert queue.stage(snap,root)["inserted"]==3
    # New application and journal reader: deterministic, no duplicate rows.
    queue=RehearsalQueue(root/"prefs")
    again=JournalReader(root,shadow_surveyor=Shadow()).poll()
    assert queue.stage(again,root)["duplicates"]==3
    assert queue.summary(scope)["states"]["pending"]==3
    assert queue.summary(scope_key("Other",root))["states"]["pending"]==0
    key=queue.begin_simulation(scope)
    assert key
    assert queue.finish_simulation(scope,key,"not_attempted")
    key=queue.begin_simulation(scope)
    assert queue.finish_simulation(scope,key,"simulated")
    key=queue.begin_simulation(scope)
    assert key
    queue=RehearsalQueue(root/"prefs")
    assert queue.recover(scope)==1
    assert queue.summary(scope)["states"]=={"pending":1,"simulating":0,"review":1,"simulated":1}
    # Same source position but changed bytes or derived payload -> quarantine.
    changed=deepcopy(snap)
    changed["activityPreview"]["rows"][0]["offlineContractRow"]["total"]=999
    assert queue.stage(changed,root)["conflicts"]==1
    assert queue.summary(scope)["conflicts"]==1
    assert not queue.summary(scope)["uploadEligible"]
    assert not queue.finish_simulation(scope,key,"simulated")
    try:
        queue.stage({**snap,"unread":True},root)
        raise AssertionError("Incomplete journal staged")
    except ValueError:
        pass
    assert queue.recover(scope)==0
print("Durable historical rehearsal, replay deduplication, conflict and interrupted-attempt fixtures passed")
