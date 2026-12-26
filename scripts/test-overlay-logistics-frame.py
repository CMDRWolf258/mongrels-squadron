"""Display-only Raven logistics contract, including worst-case bounded labels."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from logistics_frame import project_logistics,sanitize_logistics,MAX_ROWS,MAX_PROJECTS
from frame_transport import encode,decode,MAX_BYTES
from host import fixtures

data={"enabled":True,"projects":[{"name":"Facility","system":"Diaba","buildType":"Outpost","id":"private"}],
      "showShip":True,"showCarrier":True,"remaining":1000,"collectionTrips":1,"deliveryTrips":2,
      "rows":[{"name":"Steel","key":"steel","category":"Metals","need":600,"ship":700,"carrier":0,
               "fulfilled":True,"available":True},
              {"name":"Computer Components","key":"computer","category":"Technology","need":400,
               "ship":0,"carrier":None,"fulfilled":False,"available":False}]}
result=project_logistics(data,True)
assert result["state"]=="CURRENT" and result["remaining"]==1000
assert result["collectionTrips"]==1 and result["deliveryTrips"]==2
assert result["rows"][0]["fulfilled"] is True and result["rows"][0]["carrier"]==0
assert result["rows"][1]["carrier"] is None and result["rows"][1]["available"] is False
assert "id" not in result["projects"][0] and "key" not in result["rows"][0]
assert project_logistics({**data,"enabled":False},True) is None
assert project_logistics(data,False) is None
assert project_logistics({**data,"projects":[]},True) is None
assert project_logistics({**data,"showCarrier":False},True)["rows"][0].get("carrier") is None
assert project_logistics({**data,"remaining":999},True)["remaining"] is None
assert project_logistics({**data,"remaining":999},True)["deliveryTrips"] is None
pending=project_logistics({**data,"deliveryPending":True,"pendingCommodityKeys":["computer"]},True)
assert pending["state"]=="CONFIRMING" and pending["rows"][1]["pending"] is True
for flag,state in (("reportError","REPORT UNCERTAIN"),("stale","STALE"),("offlineSnapshot","SAVED / UNVERIFIED")):
    item=project_logistics({**data,flag:True},True)
    assert item["state"]==state and item["remaining"]==1000
    assert item["collectionTrips"] is None and item["deliveryTrips"] is None
    assert all(not r["fulfilled"] and r["available"] is None for r in item["rows"])
saved=project_logistics({**data,"offlineSnapshot":True},False)
assert sanitize_logistics(saved,False)==saved
assert sanitize_logistics(result,False) is None
empty=project_logistics({**data,"rows":[],"remaining":0,"collectionTrips":0,"deliveryTrips":0},True)
assert empty["remaining"]==0 and empty["deliveryTrips"]==0
nav=fixtures()[0][0]
combined={**nav,"logistics":result}
assert decode(encode(combined))==combined
mining={"verifiedBody":True,"body":nav["currentSystem"]+" 3 A","localOnly":False,
        "signal":2,"center":{"nav":{"distance":0,"bearing":0,"relative":0}}}
mixed={**combined,"mining":mining}
assert decode(encode(mixed))==mixed
assert decode(encode({**nav,"mining":mining}))=={**nav,"mining":mining}
assert "logistics" not in decode(encode({**combined,"connected":False}))
assert decode(encode({"schema":1,"connected":False,"logistics":saved}))["logistics"]==saved
assert decode(encode({**combined,"logistics":{**result,"private":"not sent"}}))==combined
long="𐐀"*180
worst={**data,"projects":[{"name":long,"system":long,"buildType":long} for _ in range(MAX_PROJECTS+2)],
       "rows":[{"name":long,"category":long,"need":1,"ship":0,"carrier":0} for _ in range(MAX_ROWS+3)],
       "remaining":MAX_ROWS+3}
bounded=project_logistics(worst,True)
assert len(bounded["rows"])==MAX_ROWS and bounded["rowsOmitted"]==3
assert len(bounded["projects"])==MAX_PROJECTS and bounded["projectsOmitted"]==2
assert bounded["remaining"]==MAX_ROWS+3
raw=encode({**nav,"logistics":bounded})
assert len(raw)<=MAX_BYTES+1
assert decode(raw)["logistics"]==bounded
print("Raven logistics: exact quantities, unknowns, saved/stale states, pending flags, omission and transport budget passed")

progress={**data,"projects":[{**data["projects"][0],"completionPct":62}]}
assert project_logistics(progress,True)["projects"][0]["completionPct"]==62
for flag in ("reportError","stale","offlineSnapshot","deliveryPending"):
    assert "completionPct" not in project_logistics({**progress,flag:True},True)["projects"][0]
for bad in (True,-1,101,62.5,"62"):
    invalid={**data,"projects":[{**data["projects"][0],"completionPct":bad}]}
    assert "completionPct" not in project_logistics(invalid,True)["projects"][0]

expired=project_logistics({**data,"reportError":"Raven unverified","deliveryConfirmationExpired":True},True)
assert expired["state"]=="CONFIRM WITH RAVEN" and expired["deliveryTrips"] is None
assert decode(encode({**nav,"logistics":pending}))["logistics"]==pending
assert decode(encode({**nav,"logistics":expired}))["logistics"]==expired

# The cart's explicit load basis is optional and never reconstructed from ratios.
capacity_data={**data,"capacity":600}
with_capacity=project_logistics(capacity_data,True)
assert with_capacity["capacity"]==600
assert with_capacity["collectionTrips"]==1 and with_capacity["deliveryTrips"]==2
assert decode(encode({**nav,"logistics":with_capacity}))["logistics"]==with_capacity
assert "capacity" not in result
for bad in (True,False,0,-1,1.5,"600",10**9+1,None):
    assert "capacity" not in project_logistics({**data,"capacity":bad},True)
for flag in ("reportError","stale","offlineSnapshot"):
    assert "capacity" not in project_logistics({**capacity_data,flag:True},True)
assert "capacity" not in project_logistics({**capacity_data,"remaining":999},True)
assert "capacity" not in project_logistics({**capacity_data,"collectionTrips":None,"deliveryTrips":None},True)
assert project_logistics({**capacity_data,"collectionTrips":None},True)["capacity"]==600
assert project_logistics({**capacity_data,"deliveryPending":True},True)["capacity"]==600
assert "capacity" not in sanitize_logistics({**with_capacity,"state":"STALE"},True)
assert "capacity" not in sanitize_logistics({**with_capacity,"capacity":True},True)
print("Raven load basis: source-exact, optional, bounded, state-qualified and transport-safe")
