"""Read-only Scout Intelligence display contract."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from scout_intel_frame import scout_intel_frame
from frame_transport import encode,decode,MAX_BYTES
from host import fixtures
now=datetime(2026,12,15,tzinfo=timezone.utc)
def stamp(age): return (now-timedelta(seconds=age)).isoformat()
nav=fixtures()[0][0]
name=nav["currentSystem"]
system={"name":name,"address":"123","starPos":[0,0,0]}
jobs=[{"system":"Far","coords":[10,0,0],"rewardMillions":8,"status":"priority","claimMine":True,
       "claimCommander":"private","latestScoutAt":stamp(100),"coordinateSource":"journal"},
      {"system":"Near","coords":[3,4,0],"rewardMillions":4,"status":"open"},
      {"system":"Tie","coords":[0,0,5],"rewardMillions":6,"status":"open"},
      {"system":name,"coords":[0,0,0],"rewardMillions":1},
      {"system":"Unknown","rewardMillions":0,"coords":[True,0,0]}]
feed={"generatedAt":stamp(60),"scout":{"summary":{"available":5,"claimed":1,"priority":1},"jobs":jobs,
      "origin":{"system":"Website origin","coords":[1,0,0]}}}
obs={"system":name,"address":"123","timestamp":stamp(600),"securityLocalized":"High",
     "governmentLocalized":"Democracy","population":0,"controllingFaction":"Faction",
     "factions":[{"name":"Faction","influence":42.5,"state":"Boom"},{"name":"Other","influence":0}]}
snapshot={"system":system,"siteFeed":feed,"siteFeedStatus":{"ok":True},"journalSystem":obs}
def project(state=snapshot,**kwargs):
    return scout_intel_frame(state,**{"connected":True,"age":0,"now":now,**kwargs})
f=project()
assert f["scoutBoard"]["summary"]["available"]==5
assert f["scoutBoard"]["jobs"][0]["claimMine"] is True
assert "claimCommander" not in f["scoutBoard"]["jobs"][0]
assert f["scoutBoard"]["jobs"][-1]["rewardMillions"]==0
assert [r["system"] for r in f["scoutNearby"]["jobs"]]==["Tie","Near","Far"]
assert f["scoutNearby"]["jobs"][0]["distanceLy"]==5
assert f["scoutNearby"]["originSource"]=="LOCAL SYSTEM"
fallback=project({**snapshot,"system":{**system,"starPos":None}})
assert fallback["scoutNearby"]["originSource"]=="WEBSITE ORIGIN"
assert fallback["scoutNearby"]["origin"]=="Website origin"
assert f["localIntel"]["population"]==0 and f["localIntel"]["security"]=="High"
assert f["localIntel"]["factions"][1]["influence"]==0
assert "localIntel" not in project({**snapshot,"journalSystem":{**obs,"address":"124"}})
assert "factions" not in project({**snapshot,"journalSystem":{k:v for k,v in obs.items() if k!="factions"}})["localIntel"]
long_name="𐐀"*179+"A"
long_other="𐐀"*179+"B"
assert "localIntel" not in project({**snapshot,"system":{**system,"name":long_name},"journalSystem":{**obs,"system":long_other}})
assert "localIntel" not in project({**snapshot,"journalSystem":{**obs,"timestamp":stamp(-1)}})
for stale in (project(age=6),project(connected=False),project({**snapshot,"siteFeedStatus":{"ok":False}}),
              project({**snapshot,"siteFeed":{**feed,"generatedAt":stamp(301)}})):
    assert stale["scoutBoard"]["state"]=="STALE / UNVERIFIED"
    assert "summary" not in stale["scoutBoard"] and "rewardMillions" not in stale["scoutBoard"]["jobs"][0]
    assert "claimMine" not in stale["scoutBoard"]["jobs"][0]
    assert "scoutNearby" not in stale
assert "localIntel" in project({**snapshot,"siteFeedStatus":{"ok":False}})
combined={**nav,**{k:f[k] for k in ("scoutBoard","scoutNearby","localIntel")}}
assert decode(encode(combined))==combined
off=decode(encode({**combined,"connected":False}))
assert all(k not in off for k in ("scoutBoard","scoutNearby","localIntel"))
assert "localIntel" not in decode(encode({**combined,"currentSystem":"Different"}))
stale=project(connected=False)
assert decode(encode(stale))["scoutBoard"]==stale["scoutBoard"]
long="𐐀"*180
big=project({**snapshot,"siteFeed":{**feed,"scout":{**feed["scout"],"jobs":[
    {"system":long[:179]+str(i),"coords":[i+1,0,0],"status":long,"bonusReason":long,
     "coordinateSource":long,"observedAt":long,"latestScoutAt":long,"claimExpiresAt":long} for i in range(10)]}},
    "journalSystem":{**obs,"factions":[{"name":long,"state":long,"government":long,"allegiance":long} for _ in range(10)]}})
assert big["scoutBoard"]["omitted"]==2 and big["scoutNearby"]["omitted"]==2 and big["localIntel"]["omitted"]==2
wire=encode({**nav,**{k:big[k] for k in ("scoutBoard","scoutNearby","localIntel")}})
assert len(wire)<=MAX_BYTES+1
assert decode(wire)["localIntel"]==big["localIntel"]
print("Scout intelligence: scope, ranking, coordinate source, historical restrictions and bounded transport passed")
