"""Pure contract regression using the existing Scout mapping advisor shape."""
from datetime import datetime, timezone
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from survey_frame import survey_frame,BASIS
from frame_transport import encode,decode
from host import fixtures

NOW=datetime(2026,12,15,tzinfo=timezone.utc)
nav=fixtures()[0][0]
name=nav["currentSystem"]
system={"name":name,"address":"560820275507","lastObservedAt":"2026-12-14T00:00:00Z"}
rows=[{"rank":i,"name":name+" "+str(i),"planetClass":"Water world",
       "distanceLs":0 if i==1 else 400*i,
       "distanceStatus":"journal_confirmed_from_arrival" if i!=2 else "unknown",
       "dssGainMin":100000*i,"dssGainMax":120000*i,
       "bodyId":i,"reasons":["private fixture"]} for i in range(1,5)]
advisor={"rankingBasis":BASIS,"eligibleCount":4,"targets":rows}
exploration={"system":system,"persistentLedger":True,"historicalOnly":False,"mappingAdvisor":advisor}
snapshot={"system":system,"exploration":exploration}
def project(data=snapshot,**kw):
    return survey_frame(data,**{"connected":True,"age":0,"now":NOW,**kw})
def change(**kw):
    return {**snapshot,"exploration":{**exploration,**kw}}
frame=project()
survey=frame["survey"]
assert not survey["historicalOnly"]
assert survey["eligibleCount"]==4 and [r["rank"] for r in survey["targets"]]==[1,2,3]
assert survey["targets"][0]["dssGainMin"]==100000
assert survey["targets"][0]["distanceLs"]==0 and survey["targets"][1]["distanceLs"] is None
assert "bodyId" not in survey["targets"][0] and "reasons" not in survey["targets"][0]
assert project(change(historicalOnly=True))["survey"]["historicalOnly"] is True
assert not project(change(historicalOnly=None,source="frontier_journal_local"))["survey"]["historicalOnly"]
assert "survey" not in project(change(persistentLedger=False))
assert "survey" not in project(change(system={**system,"address":"123"}))
assert "survey" not in project(change(system={**system,"name":"Other"}))
assert "survey" not in project(change(system={**system,"lastObservedAt":"2027-01-01T00:00:00Z"}))
assert "survey" not in project(change(system={**system,"lastObservedAt":None}))
assert "survey" not in project(age=5.01)
assert "survey" not in project(connected=False)
assert "survey" not in project(change(mappingAdvisor={**advisor,"rankingBasis":"community"}))
assert "survey" not in project(change(mappingAdvisor={**advisor,"targets":rows[::-1]}))
unknown=project(change(mappingAdvisor={**advisor,"targets":[{**rows[0],"dssGainMin":True},*rows[1:]]}))
assert unknown["survey"]["targets"][0]["dssGainMin"] is None
empty=project(change(mappingAdvisor={**advisor,"targets":[],"eligibleCount":0}))
assert empty["survey"]["targets"]==[]
both={**nav,"survey":survey}
assert decode(encode(both))==both
assert decode(encode({**nav,"survey":{**survey,"system":"Other"}}))==nav
assert "survey" not in decode(encode({**both,"connected":False}))
dirty={**survey,"commander":"PRIVATE","targets":[{**r,"bodyId":"PRIVATE"} for r in survey["targets"]]}
assert decode(encode({**nav,"survey":dirty}))==both
print("DSS display: scope, source, historical distinction, ordering, missing observations and transport passed")
