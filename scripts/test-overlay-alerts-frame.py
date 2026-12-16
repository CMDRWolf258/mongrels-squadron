"""Read-only alert contract qualification."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from alerts_frame import alerts_frame,LIMIT,sanitize_alerts
from frame_transport import encode,decode,MAX_BYTES
from host import fixtures

now=datetime(2026,12,15,tzinfo=timezone.utc)
def stamp(age): return (now-timedelta(seconds=age)).isoformat()
rows=[
    {"type":"faction","title":"Routine","severity":"info","acknowledged":False,"id":"private"},
    {"type":"faction","title":"Critical","severity":"critical","acknowledged":False,"detail":"Review system","createdAt":stamp(30)},
    {"type":"faction","title":"Acknowledged","severity":"high","acknowledged":True},
    {"type":"faction","title":"Unknown","severity":"unexpected","acknowledged":"false"},
    {"type":"orders","title":"Order revised","severity":"info","acknowledged":False},
    {"type":"other","title":"Not part of either group","severity":"critical","acknowledged":False}]
snapshot={"siteFeed":{"generatedAt":stamp(60),"alerts":rows},"siteFeedStatus":{"ok":True}}
def project(state=snapshot,**kwargs):
    return alerts_frame(state,**{"connected":True,"age":0,"now":now,**kwargs})
f=project()
a=f["factionAlerts"]
assert a["total"]==4 and a["new"]==2 and a["acknowledged"]==1 and a["unknown"]==1
assert [r["title"] for r in a["alerts"]]==["Critical","Routine","Unknown","Acknowledged"]
assert a["alerts"][0]["severity"]=="CRITICAL"
assert a["alerts"][2]["acknowledged"] is None and a["alerts"][2]["severity"]=="UNKNOWN"
assert "id" not in a["alerts"][1]
assert f["orderAlerts"]["new"]==1 and f["orderAlerts"]["total"]==1
assert sanitize_alerts({**a,"new":0},True,"faction") is None
assert sanitize_alerts(a,True,"orders") is None
for stale in (project(age=6),project(connected=False),project({**snapshot,"siteFeedStatus":{"ok":False}}),
              project({**snapshot,"siteFeed":{**snapshot["siteFeed"],"generatedAt":stamp(301)}})):
    for key in ("factionAlerts","orderAlerts"):
        group=stale[key]
        assert group["state"]=="STALE / UNVERIFIED" and "new" not in group
        assert all("acknowledged" not in r and "severity" not in r for r in group["alerts"])
saved=project({"savedSquadron":{"readOnly":True,"alerts":rows,"generatedAt":stamp(1000)}},connected=False)
assert saved["orderAlerts"]["state"]=="SAVED / UNVERIFIED"
assert "new" not in saved["orderAlerts"]
empty=project({**snapshot,"siteFeed":{**snapshot["siteFeed"],"alerts":[]}})
assert empty["orderAlerts"]["total"]==0 and empty["orderAlerts"]["new"]==0
missing=project({"siteFeedStatus":{"ok":True}})
assert "factionAlerts" not in missing and "orderAlerts" not in missing
nav=fixtures()[0][0]
combined={**nav,**{k:f[k] for k in ("factionAlerts","orderAlerts")}}
assert decode(encode(combined))==combined
off=decode(encode({**combined,"connected":False}))
assert all(k not in off for k in ("factionAlerts","orderAlerts"))
assert decode(encode(saved))["factionAlerts"]==saved["factionAlerts"]
long="𐐀"*180
big=project({**snapshot,"siteFeed":{**snapshot["siteFeed"],"alerts":[
    {"type":kind,"title":long,"detail":long,"source":long,"severity":"critical" if i==LIMIT+1 else "info","acknowledged":False}
    for kind in ("faction","orders") for i in range(LIMIT+2)]}})
for k in ("factionAlerts","orderAlerts"):
    assert big[k]["total"]==LIMIT+2 and big[k]["omitted"]==2 and big[k]["new"]==LIMIT+2
    assert big[k]["alerts"][0]["severity"]=="CRITICAL"
wire=encode({**nav,**{k:big[k] for k in ("factionAlerts","orderAlerts")}})
assert len(wire)<=MAX_BYTES+1 and decode(wire)["factionAlerts"]==big["factionAlerts"]
print("Alerts: priorities, acknowledgment uncertainty, historical restrictions, omission and transport passed")
