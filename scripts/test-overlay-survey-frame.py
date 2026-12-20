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

# The newest persistent projection supplies actual scoped sample coordinates.
# Distance is to the nearest of *all* prior sample positions; raw coords and
# IDs never cross the renderer trust boundary.
bio_body=name+" 3 A"
sample={"speciesId":"test-species","species":"Stratum Tectonicas","samples":2,"completed":False,
        "estimatedBaseValue":19010800,"geneticDistanceMeters":500,"lastScanAt":"2026-12-14T23:59:40Z",
        "samplePositions":[{"latitude":0,"longitude":0,"radius":1e6,"observedAt":"2026-12-14T23:59:10Z"},
                           {"latitude":0,"longitude":.1,"radius":1e6,"observedAt":"2026-12-14T23:59:40Z"}]}
def bio_state(**kw):
    row={"bodyId":"3","bodyName":bio_body,"signals":3,"activeSpeciesId":"test-species","sampledSpecies":[sample]}
    exp={**exploration,"system":{**system,"bodyCount":21,"fssComplete":False},"knownBodies":14,
         "personallyScannedBodies":12,"personallyMappedBodies":3,"currentSystemEstimate":4650000,
         "currentSystemValueCoverage":12,"exobiology":{"biologicalBodies":[row],"biologicalBodiesTruncated":1}}
    status={"systemAddress":system["address"],"bodyName":bio_body,"timestamp":"2026-12-14T23:59:55Z",
            "hasLatLong":True,"onFootOnPlanet":True,"latitude":0,"longitude":.01,"planetRadius":1e6}
    return {"system":system,"exploration":exp,"status":status,**kw}
data=bio_state()
projected=project(data)["survey"]
assert projected["overview"]=={"known":14,"reported":21,"scanned":12,"mapped":3,"estimate":4650000,"fssComplete":False,"bioWorlds":2}
b=projected["biology"]
assert b["focus"]=="surface" and b["samples"]==2 and b["nearestMeters"]==174.5 and b["requiredMeters"]==500
assert not any(k in str(b) for k in ("latitude","longitude","samplePositions","speciesId","bodyId"))
assert decode(encode({**nav,"survey":projected}))["survey"]==projected
assert project({**data,"status":{**data["status"],"longitude":.05}})["survey"]["biology"]["nearestMeters"]>=500
for overrides in ({"timestamp":"2026-12-14T23:59:00Z"},{"bodyName":"Elsewhere"},{"systemAddress":"123"},
                  {"onFootOnPlanet":False},{"planetRadius":2e6},{"latitude":True},{"longitude":float("nan")}):
    assert "nearestMeters" not in project({**data,"status":{**data["status"],**overrides}})["survey"]["biology"]
for positions in (sample["samplePositions"][:1],[sample["samplePositions"][0]]*2):
    bad={**sample,"samplePositions":positions}
    exp=data["exploration"]; bio=exp["exobiology"]; row=bio["biologicalBodies"][0]
    assert "nearestMeters" not in project({**data,"exploration":{**exp,"exobiology":{**bio,"biologicalBodies":[{**row,"sampledSpecies":[bad]}]}}})["survey"]["biology"]
history=project({**data,"exploration":{**data["exploration"],"historicalOnly":True}})["survey"]
assert history["historicalOnly"] and "biology" not in history and "overview" in history
noadvisor=project({**data,"exploration":{**data["exploration"],"mappingAdvisor":None}})["survey"]
assert noadvisor["advisorAvailable"] is False and not noadvisor["targets"] and noadvisor["overview"]
assert "estimate" not in project({**data,"exploration":{**data["exploration"],"currentSystemValueCoverage":0}})["survey"]["overview"]
print("Exploration figures, biological sample/nearest-distance scope, missing fixes, historical and advisory guards passed")

from qt_live_survey_instruments import projection as instrument_projection,expected
from qt_live_survey import projection as dss_projection
assert b["nearestBearing"]==270
assert "nearestBearing" not in project({**data,"status":{**data["status"],"timestamp":"2026-12-14T23:59:00Z"}})["survey"]["biology"]
expedition={"active":True,"startedAt":"2026-12-14T20:00:00Z","estimate":12500000,"countedScans":42,"countedMaps":9,
    "valueMeaning":"estimated_new_scan_and_mapping_gains_not_guaranteed_unsold",
    "exobiology":{"completedSpecies":4,"estimatedBase":25000000,"potentialFirstLoggedBonus":100000000,"confirmedVistaSales":1200000,"uncertainValues":1,
        "basis":"completed_since_start_not_proof_of_unsold","bonusBasis":"possible_first_logged_if_eligible","salesBasis":"sold_during_expedition_not_origin_reconciled"}}
d={**data,"exploration":{**data["exploration"],"expedition":expedition}}
s=project(d)["survey"]
assert s["expedition"]["estimate"]==12500000 and s["expedition"]["exobiology"]["confirmedVistaSales"]==1200000
packet={**nav,"survey":s,"presentationPanels":["survey","explorationSummary","exobiology"]}
assert decode(encode(packet))==packet
assert "overview" not in dss_projection(packet)["survey"] and "biology" not in dss_projection(packet)["survey"]
assert "overview" in dss_projection({**packet,"presentationPanels":["survey"]})["survey"]
ex=expected(instrument_projection(packet,"explorationSummary"),"explorationSummary")
bio_values=expected(instrument_projection(packet,"exobiology"),"exobiology")
assert ex["expTotal"]=="~12,500,000 Cr" and ex["expKnown"]=="14 / 21"
assert bio_values["bioSamples"]=="2 / 3" and bio_values["bioBearing"]=="NEAREST SAMPLE BEARING 270° · NORTH REFERENCE"
assert bio_values["bioSold"]=="1,200,000 Cr" and bio_values["bioBonus"]=="~100,000,000 Cr"
for bad in ({"startedAt":"2027-01-01T00:00:00Z"},{"active":True,"startedAt":None}):
    assert "expedition" not in project({**d,"exploration":{**d["exploration"],"expedition":{**expedition,**bad}}})["survey"]
no_basis={**expedition,"valueMeaning":"unknown","exobiology":{**expedition["exobiology"],"bonusBasis":"unknown","salesBasis":"unknown"}}
safe=project({**d,"exploration":{**d["exploration"],"expedition":no_basis}})["survey"]["expedition"]
assert "estimate" not in safe and "potentialFirstLoggedBonus" not in safe["exobiology"] and "confirmedVistaSales" not in safe["exobiology"]
assert "expedition" not in project({**d,"exploration":{**d["exploration"],"historicalOnly":True}})["survey"]
# Receiver rejects bogus raw values/coordinates even if the frame is otherwise valid.
forged={**s,"biology":{**s["biology"],"nearestBearing":360,"samplePositions":[{"latitude":0}]},
    "expedition":{**s["expedition"],"estimate":True,"exobiology":{"confirmedVistaSales":-1,"estimatedBase":9007199254740992}}}
sanitized=decode(encode({**packet,"survey":forged}))["survey"]
assert "nearestBearing" not in sanitized["biology"] and "samplePositions" not in sanitized["biology"]
assert "estimate" not in sanitized["expedition"] and "exobiology" not in sanitized["expedition"]
print("Dedicated survey projections, nearest return bearing, separate expedition gains/sales, history and receiver validation passed")
