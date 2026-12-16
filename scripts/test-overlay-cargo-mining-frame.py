"""Read-only cargo and mining projection regression."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from cargo_mining_frame import cargo_mining_frame,MAX_ROWS
from frame_transport import encode,decode,MAX_BYTES
from host import fixtures
now=datetime(2026,12,15,tzinfo=timezone.utc)
def stamp(age): return (now-timedelta(seconds=age)).isoformat()
cargo={"vessel":"Ship","updatedAt":stamp(1),"used":284,"capacity":395,"free":111,"limpets":48,
       "items":[{"name":"Platinum","count":220,"missionCount":0},{"name":"Gold","count":16,"missionCount":4,"missionId":"private"}],
       "stolenItems":[],"missionNeeds":[{"name":"Gold","faction":"Example","inHold":4,"remaining":10,"stillNeeded":6,"nextRun":True}]}
session={"status":"active","startedAt":stamp(5400),"lastAt":stamp(2),"system":"Diaba",
         "elapsedSeconds":5400,"refinedTons":220,"refinedPerHour":146.7,
         "refined":[{"name":"Platinum","count":220}],"surfacePickups":[{"name":"Gold","count":5}],
         "outputValue":55000000,"holdValue":12345,"revenuePerHour":36666667,
         "priceSource":{"station":"Port","system":"Diaba","timestamp":stamp(100)}}
snapshot={"system":{"name":"Diaba"},"cargo":cargo,"miningSession":session}
def project(state=snapshot,**kwargs):
    return cargo_mining_frame(state,**{"connected":True,"age":0,"now":now,**kwargs})
f=project()
assert f["cargo"]["free"]==111 and f["cargo"]["items"][1]["missionCount"]==4
assert "missionId" not in f["cargo"]["items"][1]
assert f["miningSession"]["refinedTons"]==220 and f["miningSession"]["surfacePickups"][0]["count"]==5
assert "holdValue" not in f["miningSession"]
assert f["miningSession"]["outputValue"]==55000000
assert "cargo" not in project({**snapshot,"cargo":{**cargo,"vessel":"SRV"}})
assert "cargo" not in project({**snapshot,"cargo":{**cargo,"updatedAt":stamp(-1)}})
assert "miningSession" not in project({**snapshot,"system":{"name":"Other"}})
ended=project({**snapshot,"system":{"name":"Other"},"miningSession":{**session,"status":"ended"}})
assert ended["miningSession"]["status"]=="ended"
unknown=project({**snapshot,"cargo":{**cargo,"free":0,"items":[{"name":"Gold","count":4}]}})
assert unknown["cargo"]["free"] is None and unknown["cargo"]["items"][0]["missionCount"] is None
assert project({**snapshot,"cargo":{**cargo,"used":0,"capacity":0,"free":0,"limpets":0,"items":[]}})["cargo"]["used"]==0
expired=project({**snapshot,"miningSession":{**session,"priceSource":{**session["priceSource"],"timestamp":stamp(21601)}}})
assert expired["miningSession"]["outputValue"] is None and "priceSource" not in expired["miningSession"]
assert "miningSession" not in project({**snapshot,"miningSession":{**session,"refinedTons":221}})
assert project(age=6)=={"schema":1,"connected":False}
nav=fixtures()[0][0]
combined={**nav,"cargo":f["cargo"],"miningSession":f["miningSession"]}
assert decode(encode(combined))==combined
off=decode(encode({**combined,"connected":False}))
assert "cargo" not in off and "miningSession" not in off
long="𐐀"*180
rows=[{"name":long,"count":1,"missionCount":0} for _ in range(MAX_ROWS+1)]
needs=[{"name":long,"faction":long,"remaining":1,"inHold":0,"stillNeeded":1} for _ in range(MAX_ROWS+1)]
big=project({**snapshot,"cargo":{**cargo,"items":rows,"stolenItems":rows,"missionNeeds":needs},
             "miningSession":{**session,"refined":rows,"refinedTons":len(rows),"surfacePickups":rows}})
assert big["cargo"]["itemsOmitted"]==1 and big["miningSession"]["refinedOmitted"]==1
frame={**nav,"cargo":big["cargo"],"miningSession":big["miningSession"]}
wire=encode(frame)
assert len(wire)<=MAX_BYTES+1 and decode(wire)==frame
print("Cargo and mining: scope, known zero, unknown reservation, refined vs SRV, quote age and bounded transport passed")
