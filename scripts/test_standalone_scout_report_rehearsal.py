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


# Offline production response validation, durable defer and attempt fencing.
from report_delivery import classify,simulate_next,Decision,prepare
def raw(**kw):
    return json.dumps(kw).encode()
good=raw(ok=True,accepted=True,received=1,normalized=1,excluded=0,rejected=0,changed=False)
limited=raw(ok=False,error="scout_rate_limit_reached",retryAfterSeconds=30)
assert classify("activity",{},200,good).outcome=="simulated"
assert classify("activity",{},200,raw(ok=True,accepted=True,received=1,normalized=0,rejected=1)).reason=="activity_rejected"
excluded=classify("activity",{},200,raw(ok=True,accepted=True,received=1,normalized=0,excluded=1,rejected=0))
assert excluded.reason=="activity_excluded_no_reward" and excluded.outcome=="simulated"
assert classify("activity",{},200,raw(ok=True,accepted=True,received=2,normalized=1,rejected=1)).outcome=="review"
assert classify("activity",{},200,b'{"ok":true,"ok":true}').outcome=="review"
assert classify("activity",{},503,raw(ok=False)).outcome=="review"
assert classify("activity",{},429,limited).retry_after==30
assert classify("activity",{},429,limited,5).outcome=="review"
# Only the durable live sender opts into repeated documented pre-mutation
# deferrals. An invalid delay, unknown response or unsupported route never
# gets the extended budget; offline rehearsal stays bounded.
assert classify("activity",{},429,limited,8,retry_known_unsent=True)==Decision("deferred","rate_limited",30)
assert classify("activity",{},429,raw(ok=False,error="scout_rate_limit_reached",retryAfterSeconds=3601),8,retry_known_unsent=True).outcome=="review"
assert classify("activity",{},429,raw(ok=False,error="other_error",retryAfterSeconds=30),8,retry_known_unsent=True).outcome=="review"
assert classify("mission_sync",{},429,limited,8,retry_known_unsent=True).outcome=="review"
assert classify("market",{},503,raw(ok=False),8,retry_known_unsent=True).outcome=="review"
assert classify("activity",{},401,raw(ok=False),8,retry_known_unsent=True).reason=="authorization_rejected"
market={"kind":"market","system":"Diaba","stationName":"Port","marketId":42,"timestamp":"2026-12-13T10:00:00Z","commodities":[{}]}
ack=dict(ok=True,accepted=True,kind="market",stored=True,system="Diaba",station="Port",marketId=42,
         updatedAt="2026-12-13T10:00:00.000Z",commodityCount=1)
assert classify("market",market,200,raw(**ack)).outcome=="simulated"
assert classify("market",market,200,raw(**{**ack,"marketId":43})).outcome=="review"
assert classify("market",market,200,raw(**{**ack,"commodityCount":0})).outcome=="review"
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    queue=RehearsalQueue(root)
    scope=scope_key("Pilot",root)
    example={"status":"observed","unread":False,"historicalOnly":True,
             "observation":{"commander":"Pilot","timestamp":"2026-12-13T10:00:00Z"},
             "activityPreview":{"historicalOnly":True,"reportingEnabled":False,"status":"historical_preview",
             "rows":[{"contractStatus":"shape_ready_historical_only","sourceIdentity":{
               "file":"Journal.2026-12-13T100000.01.log","offset":100,"sha256":"a"*64},
               "offlineContractRow":{"event":"MarketSell","timestamp":"2026-12-13T10:00:00Z","saleOrdinal":1}}]}}
    assert queue.stage(example,root)["inserted"]==1
    calls=[]
    def throttle(route,body):
        calls.append((route,json.loads(body)))
        return 429,limited
    assert simulate_next(queue,scope,throttle,100)["status"]=="deferred"
    queue=RehearsalQueue(root)
    assert simulate_next(queue,scope,throttle,129)["status"]=="idle"
    assert len(calls)==1 and calls[0][1]["events"][0]["saleOrdinal"]==1
    claim=queue.claim_delivery(scope,130)
    assert claim["attempt"]==2
    assert queue.recover(scope)==1
    assert not queue.complete_delivery(scope,claim,Decision("simulated","late"),130)
    assert queue.summary(scope)["states"]["review"]==1
    example["activityPreview"]["rows"][0]["sourceIdentity"]["offset"]=200
    assert queue.stage(example,root)["inserted"]==1
    def broken(route,body):
        raise TimeoutError()
    assert simulate_next(queue,scope,broken,131)["status"]=="review"
    assert queue.summary(scope)["states"]["review"]==2
    example["activityPreview"]["rows"][0]["sourceIdentity"]["offset"]=300
    assert queue.stage(example,root)["inserted"]==1
    assert simulate_next(queue,scope,lambda route,body:(200,good),132)["status"]=="simulated"
    assert queue.summary(scope)["states"]["simulated"]==1
    assert not queue.summary(scope)["uploadEligible"]
print("Single-report acknowledgement, durable deferral and ambiguous outcome fixtures passed")
