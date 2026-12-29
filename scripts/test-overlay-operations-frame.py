"""Read-only squadron operations display contract."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from operations_frame import operations_frame
from frame_transport import encode,decode,MAX_BYTES
from host import fixtures

now=datetime(2026,12,15,tzinfo=timezone.utc)
def stamp(age): return (now-timedelta(seconds=age)).isoformat()
orders=[{"id":"private-order","system":"Diaba","task":"Build faction influence","priority":"HIGH",
         "progress":{"coverageState":"complete","observedAt":stamp(60),"current":18,"target":30,"percent":60,"unit":"INF","met":False}},
        {"system":"Other","task":"Trade profit","progress":{"coverageState":"complete","observedAt":stamp(60),"current":0,"target":100,"percent":0,"unit":"Cr","met":False}}]
routes=[{"id":"private-route","title":"Supply loop","state":"active","loopProfit":16500000,"profitPerTon":13371,
         "legs":[{"commodity":"Steel","sourceSystem":"Diaba","sourceStation":"Port",
                  "destinationSystem":"Other","destinationStation":"Refinery","tripProfit":8250000}]},
        {"id":"second","title":"Loss test","profitPerTon":-25,"commodity":"Gold","originSystem":"Other","destinationSystem":"Diaba"}]
feed={"generatedAt":stamp(60),"mission":{"orderCount":2,"orders":orders,"systems":["Diaba","Other"]},
      "trade":{"activeCount":2,"routes":routes}}
snapshot={"siteFeed":feed,"siteFeedStatus":{"ok":True}}
def project(state=snapshot,**kwargs):
    return operations_frame(state,**{"connected":True,"age":0,"now":now,**kwargs})
f=project()
assert f["mission"]["state"]=="CURRENT" and f["mission"]["orders"][0]["progress"]["percent"]==60
assert f["mission"]["orders"][1]["progress"]["current"]==0
assert f["trade"]["routes"][0]["loopProfit"]==16500000
assert f["trade"]["routes"][1]["profitPerTon"]==-25
assert "id" not in f["mission"]["orders"][0] and "id" not in f["trade"]["routes"][0]
filtered=project(mission_filter="Diaba",trade_selection={"mode":"custom","selectedIds":["second"]})
assert filtered["mission"]["total"]==1 and filtered["mission"]["filter"]=="Diaba"
assert filtered["trade"]["total"]==1 and filtered["trade"]["routes"][0]["title"]=="Loss test"
assert project(mission_filter="invalid")["mission"]["filter"]=="all"
for stale in (project(age=6),project(connected=False),project({**snapshot,"siteFeedStatus":{"ok":False}}),
              project({**snapshot,"siteFeed":{**feed,"generatedAt":stamp(301)}})):
    assert stale["mission"]["state"]=="STALE / UNVERIFIED"
    assert "progress" not in stale["mission"]["orders"][0]
    assert "loopProfit" not in stale["trade"]["routes"][0]
    assert "tripProfit" not in stale["trade"]["routes"][0]["legs"][0]
saved=project({"savedSquadron":{"readOnly":True,"orders":orders,"generatedAt":stamp(1000)}},connected=False)
assert saved["mission"]["state"]=="SAVED / UNVERIFIED" and "trade" not in saved
assert "progress" not in saved["mission"]["orders"][0]
nav=fixtures()[0][0]
combined={**nav,"mission":f["mission"],"trade":f["trade"]}
assert decode(encode(combined))==combined
assert "mission" not in decode(encode({**combined,"connected":False}))
assert "trade" not in decode(encode({**combined,"connected":False}))
assert decode(encode(saved))["mission"]==saved["mission"]
long="𐐀"*180
big=project({"siteFeedStatus":{"ok":True},"siteFeed":{"generatedAt":stamp(1),
    "mission":{"orderCount":8,"orders":[{"system":long,"task":long,"faction":long,"priority":long} for _ in range(8)]},
    "trade":{"activeCount":6,"routes":[{"title":long,"state":long,"priority":long,
      "legs":[{k:long for k in ("commodity","sourceSystem","sourceStation","destinationSystem","destinationStation")} for _ in range(4)]} for _ in range(6)]}}})
assert big["mission"]["omitted"]==3 and big["trade"]["omitted"]==2
assert big["trade"]["routes"][0]["legsOmitted"]==1
wire=encode({**nav,"mission":big["mission"],"trade":big["trade"]})
assert len(wire)<=MAX_BYTES+1
assert decode(wire)["trade"]==big["trade"]
print("Operations: filters, stale/saved provenance, estimates, omission counts and bounded transport passed")
