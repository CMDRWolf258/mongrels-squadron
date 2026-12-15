"""No-network acceptance for cross-PC Scout mission sync and local retry queue."""
from __future__ import annotations
import importlib.util,json,tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('local_mission_sync',ROOT/'downloads/mongrel-scout/mission_sync.py')
assert spec and spec.loader
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
MissionSync=module.MissionSync

def clock(minutes):
    return (datetime.now(timezone.utc)-timedelta(minutes=minutes)).isoformat().replace('+00:00','Z')
m1={"missionId":7582,"name":"Mission_Collect","localisedName":"Collect Gold",
    "commodity":"gold","commodityName":"Gold","faction":"The Consortium",
    "count":120,"delivered":0,"acceptedAt":clock(40),"updatedAt":clock(40)}
m2={**m1,"missionId":7583,"count":46}
local={"wolf258":[m1,m2]}
central={}
pending=[""]
hydrated=[]
def fake_request(method,commander,token,operations=None):
    assert token=="mscout-test"
    if method=="GET":
        return {"ok":True,"missions":[row["mission"] for row in central.values()
                                         if row.get("mission") and not row.get("closed")]}
    for op in operations or []:
        mid=str(op["missionId"])
        old=central.get(mid)
        if old and old.get("closed"):continue
        if op["kind"]=="closed":
            central[mid]={"closed":True}
        elif not old or op["occurredAt"]>=old.get("occurredAt",""):
            central[mid]=dict(op)
    return {"ok":True,"accepted":len(operations or [])}
client=MissionSync(lambda:"mscout-test",lambda:pending[0],
                   lambda data: pending.__setitem__(0,data),
                   lambda cmdr:local.get(cmdr,[]),
                   lambda cmdr,rows,ids:hydrated.append((cmdr,rows,ids)))
client._request=fake_request
event=lambda kind,when,**extras:{"event":kind,"timestamp":when,**extras}
# Laptop already has a mission cache; Frontier Active IDs prove which ones
# are still live before the upload bootstrap.
client.observe("Wolf258",event("Missions",clock(1),Active=[{"MissionID":7582},{"MissionID":7583}]),local["wolf258"])
assert len(client.pending)==2
assert client.sync_once()
assert set(central)=={"7582","7583"}
assert len(hydrated)==1 and len(hydrated[0][1])==2
assert all(str(m["missionId"]) in hydrated[0][2] for m in hydrated[0][1])
# Separate computer begins with no local journal records; receives only
# MissionIDs Elite currently marks active on this PC.
other=MissionSync(lambda:"mscout-test",lambda:"{}",lambda _:None,
                  lambda _:[],lambda cmdr,rows,ids:hydrated.append((cmdr,rows,ids)))
other._request=fake_request
other.observe("Wolf258",event("Missions",clock(0),Active=[{"MissionID":7582}]),[])
assert other.sync_once()
assert hydrated[-1][2]=={"7582"}
assert len(hydrated[-1][1])==2  # Receiver filters by its active IDs.
# Delivery and closure upload on original machine; no live cargo from cloud.
partial={**m1,"delivered":45,"updatedAt":clock(0)}
local["wolf258"]=[partial,m2]
client.observe("Wolf258",event("CargoDepot",clock(0),MissionID=7582),local["wolf258"])
assert client.sync_once()
assert central["7582"]["mission"]["delivered"]==45
client.observe("Wolf258",event("MissionCompleted",clock(0),MissionID=7582),[m2])
assert client.sync_once()
assert central["7582"]["closed"]
# Network interruption persists pending closure; restart retries the same
# event and never converts it back into an active mission.
client.observe("Wolf258",event("MissionAbandoned",clock(0),MissionID=7583),[])
assert json.loads(pending[0])
restarted=MissionSync(lambda:"mscout-test",lambda:pending[0],
                      lambda data:pending.__setitem__(0,data),
                      lambda _:[],lambda *_:None)
restarted._request=fake_request
assert restarted.sync_once()
assert central["7583"]["closed"] and restarted.pending=={}
# Incoming invalid missions remain outside transport and accounting models.
assert client.is_active("Wolf258",7582) is False
assert other.is_active("Wolf258",7582) is True
assert module.stamp("not-a-time")==""
assert module.mission_id(None) is None
print("Scout mission cross-PC client acceptance PASSED (bootstrap, active IDs, retry, tombstones)")

# Exercise production display-only journal ledger without importing EDMC.
import ast
from collections.abc import Mapping
source=ROOT/"downloads/mongrel-scout/load.py"
tree=ast.parse(source.read_text(encoding="utf-8"))
names={"MiningSession","MissionIntelligence","_cmdr_cache_key","_commodity_key","_commodity_display"}
nodes=[n for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in names]
import re
scope={"datetime":datetime,"Mapping":Mapping,"re":re,"Any":object}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),"exec"),scope)
ledger=scope["MissionIntelligence"]()
def obs(kind, minute=0, cmdr="Wolf258", **kw):
    ledger.observe(cmdr,{"event":kind,"timestamp":f"2026-12-13T01:{minute:02}:00Z",**kw},"Diaba","Port")
now=scope["MiningSession"].stamp("2026-12-13T01:05:00Z")
big=2**63+12
obs("MissionAccepted",MissionID=big,Name="Mission_Delivery",LocalisedName="Deliver Gold",Commodity="Gold",Count=100,Reward=500000,Expiry="2026-12-13T02:00:00Z",DestinationSystem="Old",DestinationStation="Old Port",Wing=False)
obs("MissionAccepted",MissionID=2,Name="Mission_Massacre",KillCount=5,Target="Pirates")
s=ledger.snapshot(now)
assert not s["fullBoard"] and len(s["active"])==2
assert s["active"][0]["id"]==str(big) and s["active"][0]["expirySeconds"]==3300
assert s["active"][0]["remaining"] is None
obs("Missions",1,Active=[{"MissionID":big},{"MissionID":2},{"MissionID":3,"Name":"Mission_Courier"}])
assert ledger.snapshot(now)["fullBoard"]
obs("CargoDepot",2,MissionID=big,TotalItemsToDeliver=100,ItemsDelivered=45,CargoType="Gold")
obs("MissionRedirected",3,MissionID=big,NewDestinationSystem="New")
row=ledger.snapshot(now)["active"][0]
assert row["remaining"]==55 and row["destinationSystem"]=="New" and "destinationStation" not in row
obs("CargoDepot",2,MissionID=big,ItemsDelivered=1)
assert ledger.snapshot(now)["active"][0]["delivered"]==45
obs("MissionCompleted",4,MissionID=big,Reward=500000)
s=ledger.snapshot(now)
assert len(s["active"])==2 and s["recentOutcomes"][0]["reportedReward"]==500000
obs("Missions",5,Active=[{"MissionID":2}])
assert len(ledger.snapshot(now)["active"])==1 and len(ledger.snapshot(now)["recentOutcomes"])==1
obs("Missions",6,Active=[{"MissionID":None}])
assert len(ledger.snapshot(now)["active"])==1
obs("MissionRedirected",7,MissionID=999,NewDestinationSystem="Unknown")
assert len(ledger.snapshot(now)["active"])==1
obs("Missions",8,cmdr="Other",Active=[])
assert ledger.snapshot(now)["fullBoard"] and not ledger.snapshot(now)["recentOutcomes"] and not ledger.snapshot(now)["active"]
obs("Shutdown",9,cmdr="Other")
assert ledger.snapshot(now)["status"]=="waiting"
print("Mission Intelligence: membership, full-width IDs, explicit progress, redirects, stale events, closure and commander isolation passed")


# QA-010: the standalone display restore prioritizes the most recent
# timestamp; compare this with the website's monotonic delivered quantity.
import sys
sys.path.insert(0,str(ROOT/"standalone"/"scout"))
from mission_observation import merged_requirements
old={**m1,"delivered":45,"updatedAt":"2026-12-13T01:04:00Z",
     "acceptedAt":"2026-12-13T01:00:00Z"}
remote={**old,"delivered":20,"updatedAt":"2026-12-13T01:05:00Z"}
merged=merged_requirements({"activeIds":[str(old["missionId"])],"rows":[old],"progress":{}},[remote])
assert len(merged)==1
print("QA-010 standalone mission restore diagnostic: "+json.dumps(
    {"previousDelivered":45,"observedDelivered":merged[0]["delivered"],
     "regressed":merged[0]["delivered"]<45}))

assert merged[0]["delivered"]==45
from mission_observation import merge_requirement,CargoMissions,cargo_needs
assert merge_requirement(old,{**remote,"count":40,"delivered":30})["count"]==120
assert merge_requirement(old,{**remote,"commodity":"silver"})["commodity"]=="gold"
assert merge_requirement(old,{**remote,"delivered":60})["delivered"]==60
assert merge_requirement(old,{**remote,"updatedAt":"2026-12-13T01:03:00Z","delivered":60})["delivered"]==45
view={"activeIds":[str(old["missionId"])],"rows":[old],
      "progress":{str(old["missionId"]):{"count":120,"delivered":20,"updatedAt":"2026-12-13T01:06:00Z"}}}
assert merged_requirements(view,[remote])[0]["delivered"]==45
assert merged_requirements({**view,"activeIds":[]},[remote])==[]
assert cargo_needs(merged_requirements(view,[remote]),[])[0]["stillNeeded"]==75
# Exercise the actual EDMC merge helper with the same fixtures.
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="_merge_synced_cargo_requirement"]
assert len(nodes)==1
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),"exec"),scope)
merge=scope["_merge_synced_cargo_requirement"]
assert merge(old,remote)["delivered"]==45
assert merge(old,{**remote,"count":40,"delivered":30})==old
assert merge(old,{**remote,"commodity":"silver"})==old
assert merge(old,{**remote,"delivered":60})["delivered"]==60
assert merge(old,{**remote,"updatedAt":"2026-12-13T01:03:00Z","delivered":60})==old
assert merge(old,{**remote,"updatedAt":"2026-12-13T01:04:00.000+00:00"})==old
assert merge(None,{**remote,"delivered":121}) is None
print("QA-010 mandatory regression: standalone and EDMC restore agree, incompatible progress rejected and local cargo needs preserved")
