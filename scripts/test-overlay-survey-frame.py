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
assert ex["expTotal"]=="~12,500,000 Cr" and ex["expKnown"]=="14 / 21" and ex["expBioWorlds"]=="2"
assert bio_values["bioSamples"]=="2 / 3" and bio_values["bioBearing"]=="BEARING 270° · NORTH REF"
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

# New body and discovery projections are bounded and scope-checked. Reuse the
# actual persistent ledger body/alert/genus field names, not community hints.
from copy import deepcopy
world={"bodyId":"3","systemAddress":system["address"],"name":bio_body,"planetClass":"High metal content body",
       "lastDataAcquiredAt":"2026-12-14T23:59:30Z","personallyScanned":True,"personallyMapped":False,
       "landable":True,"terraformState":"Terraformable","surfaceGravity":9.80665*.42,"surfaceTemperature":189,
       "distanceLs":420,"signals":[{"type":"Biological","count":3}],"atmosphere":"Thin carbon dioxide atmosphere",
       "currentValue":91000,"mappingGainMin":250000,"mappingGainMax":320000}
alert={"kind":"hmc_bio","name":bio_body,"timestamp":"2026-12-14T23:59:30Z","biologicalSignals":3,"bodyId":"3"}
x=deepcopy(d);x["exploration"].update(bodies=[world],explorationAlerts=[alert,alert],
    explorationAlertCounts={"first_discovery_system":0,"first_discovery_body":0,"hmc_bio":1})
x["exploration"]["mappingAdvisor"]["targets"][2]["tier"]="high"
br=x["exploration"]["exobiology"]["biologicalBodies"][0]
br["confirmedGenuses"]=[{"name":"Bacterium"}]
br["genusOverview"]=[
    {"genus":"Stratum","species":"Stratum Tectonicas","exact":True,"sampleStatus":"sampling","rangeCoverage":"identified_species","minBase":19010800,"maxBase":19010800},
    {"genus":"Bacterium","exact":False,"rangeCoverage":"partial_habitat_catalog","minBase":1000000,"maxBase":4000000},
    {"genus":"Tussock","exact":False,"rangeCoverage":"unfiltered_published_genus","minBase":1000000,"maxBase":9000000},
    {"genus":"Falsely claimed","exact":True,"sampleStatus":"completed","rangeCoverage":"identified_species"}]
p=project(x)["survey"]
assert p["bodyIntel"]["focus"]=="surface" and p["bodyIntel"]["gravityG"]==.42 and p["bodyIntel"]["bioSignals"]==3
assert p["discoveries"]["count"]==1 and len(p["discoveries"]["events"])==1 and p["discoveries"]["valuable"]["dssGainMin"]==300000
assert [r["status"] for r in p["biology"]["roster"]]==["sampling","genus_confirmed","possible_genus"]
assert "species" not in p["biology"]["roster"][1] and "bodyId" not in str(p["bodyIntel"])
packet={**nav,"survey":p,"presentationPanels":["bodyIntelligence","discoveryAlerts"]}
assert decode(encode(packet))==packet
assert expected(instrument_projection(packet,"bodyIntelligence"),"bodyIntelligence")["bodyGravity"]=="0.42 g"
assert instrument_projection(packet,"discoveryAlerts")=={"schema":1,"connected":False}
assert "HMC · BIO SIGNALS" in expected(instrument_projection(packet,"discoveryLog"),"discoveryLog")["logRows"]
assert "GENUS CONFIRMED" in expected(instrument_projection(packet,"exobiology"),"exobiology")["bioRoster"]
dest={"name":bio_body,"bodyId":3,"systemAddress":system["address"]}
transit={**x,"status":{**x["status"],"hasLatLong":False,"onFootOnPlanet":False,"destination":dest}}
assert project(transit)["survey"]["bodyIntel"]["focus"]=="destination"
assert project(transit)["survey"]["biology"]["focus"]=="destination"
assert "nearestMeters" not in project(transit)["survey"]["biology"]
# Reproduce orbital-cruise coordinate updates while a different body is
# selected. Both instruments must use one focus, not race each other.
other_name=name+" 4 B"
other={**world,"bodyId":"4","name":other_name,"signals":[{"type":"Biological","count":1}]}
orbital=deepcopy(x)
orbital["exploration"]["bodies"].append(other)
orbital["exploration"]["exobiology"]["biologicalBodies"].append(
    {"bodyId":"4","bodyName":other_name,"signals":1,"sampledSpecies":[]})
target={"name":other_name,"bodyId":4,"systemAddress":system["address"]}
orbital["status"].update(destination=target,onFootOnPlanet=False,supercruise=True)
def assert_focus(state,body,focus):
    p=project(state)["survey"]
    assert p["bodyIntel"]["name"]==p["biology"]["body"]==body, p
    assert p["bodyIntel"]["focus"]==p["biology"]["focus"]==focus, p
    assert "nearestMeters" not in p["biology"], p
    return p
for i in range(40):
    orbital["status"]["hasLatLong"]=bool(i%2)
    p=assert_focus(orbital,other_name,"destination")
    assert p["biology"]["signals"]==1 and "species" not in p["biology"]
# FSS mode must show the latest actual scan, not alternate between the
# approach destination and scan targets. The informational panel's scope
# stays stable across a stream of names, but not across real body guidance.
from qt_live_survey_instruments import survey_display_scope
fss=deepcopy(orbital)
fss["status"].update(association="current_journal_session",guiFocus=9,supercruise=True)
fss["exploration"]["bodies"][1]["lastDataAcquiredAt"]="2026-12-14T23:59:10Z"
fss["exploration"]["bodies"][0].pop("atmosphere")
fss["exploration"]["bodies"][0]["atmosphereType"]="thinCarbonDioxide"
a=assert_focus(fss,bio_body,"last_observed")
assert expected(instrument_projection({**nav,"survey":a},"bodyIntelligence"),"bodyIntelligence")["bodyAtmosphere"]=="Thin Carbon Dioxide Atmosphere"
sa=survey_display_scope(instrument_projection({**nav,"survey":a},"bodyIntelligence"),"bodyIntelligence")
fss["exploration"]["bodies"][1]["lastDataAcquiredAt"]="2026-12-14T23:59:45Z"
b=assert_focus(fss,other_name,"last_observed")
sb=survey_display_scope(instrument_projection({**nav,"survey":b},"bodyIntelligence"),"bodyIntelligence")
assert sa==sb and a["bodyIntel"]["name"]!=b["bodyIntel"]["name"]
fss["status"]["guiFocus"]=0
c=assert_focus(fss,other_name,"destination")
assert survey_display_scope(instrument_projection({**nav,"survey":c},"bodyIntelligence"),"bodyIntelligence")!=sb
assert survey_display_scope({"schema":1,"connected":False},"bodyIntelligence") is None
fss["status"].update(guiFocus=9,association="unverified")
assert_focus(fss,other_name,"destination")
# Passive FSS biology keeps its frame while informational bodies change;
# a specimen with sample guidance, a destination, or a new system does not.
def passive_scope(body,**extra):
    return survey_display_scope({"survey":{"system":name,"historicalOnly":False,
        "biology":{"body":body,"focus":"last_observed",**extra}}},"exobiology")
assert passive_scope(bio_body)==passive_scope(other_name)
assert passive_scope(bio_body,species="Stratum",samples=1)!=passive_scope(other_name,species="Stratum",samples=1)
# Exercise the actual shared native presentation gate without a Qt window.
from types import SimpleNamespace
from qt_live_mining import MiningPanel
actions=[]
panel=SimpleNamespace(widget=SimpleNamespace(isVisible=lambda:True),presentation_allowed=True,
    last=a,body=sa,ghost=False,_focus_opacity=1.,base_opacity=1.,
    allowed=MiningPanel.allowed,dim=lambda:actions.append("dim"),hide=lambda:actions.append("hide"))
ready={"connected":True,"presentationPanels":["bodyIntelligence"]}
MiningPanel.begin_presentation(panel,ready,"bodyIntelligence",sb!=panel.body)
assert not actions
MiningPanel.begin_presentation(panel,ready,"bodyIntelligence",True)
assert actions==["dim"]
MiningPanel.begin_presentation(panel,{"connected":False},"bodyIntelligence",True)
assert actions==["dim","hide"]
# Explicit FSS operation keeps exploration emphasis when a route is active.
from activity_focus import candidates
focus_frame={**nav,"presentationPanels":["explorationSummary","bodyIntelligence","exobiology","discoveryLog"],
             "connected":True,"navigation":{"active":True},"survey":{"historicalOnly":False}}
focus_snapshot={"source":"standalone-scout-hud-compatibility","system":system,
    "supportedCapabilities":["combatTarget"],"target":None,
    "status":{"association":"current_journal_session","systemAddress":system["address"],
        "timestamp":NOW.isoformat(),"inDanger":False,"supercruise":True,"guiFocus":0}}
modes={k:"intelligent" for k in focus_frame["presentationPanels"]}
assert "bodyIntelligence" in candidates(focus_frame,focus_snapshot,modes,0,now=NOW)
focus_snapshot["status"]["guiFocus"]=9
assert not set(candidates(focus_frame,focus_snapshot,modes,0,now=NOW)).intersection(modes)
print("FSS: verified scan focus, compact atmosphere, stable informational scope and strict guidance transitions passed")
# Normal powered flight must also respect an explicit target.
orbital["status"].update(supercruise=False,hasLatLong=True)
assert_focus(orbital,other_name,"destination")
# Actual surface work wins over a conflicting target even if coordinates
# briefly vanish. Sample positions still require qualified live coordinates.
for ground in ("landed","inSrv","onFootOnPlanet"):
    grounded=deepcopy(orbital)
    grounded["status"].update({ground:True,"hasLatLong":False})
    assert_focus(grounded,bio_body,"surface")
    grounded["status"]["hasLatLong"]=True
    p=project(grounded)["survey"]
    assert p["bodyIntel"]["name"]==p["biology"]["body"]==bio_body
    assert ("nearestMeters" in p["biology"])==(ground=="onFootOnPlanet")
# Older surface observations may omit the bio row's ID. A unique exact
# current-body name stays usable; a selected destination still requires ID.
legacy=deepcopy(orbital)
legacy["status"].update(onFootOnPlanet=True,hasLatLong=True)
legacy["exploration"]["exobiology"]["biologicalBodies"][0].pop("bodyId")
p=project(legacy)["survey"]
assert p["bodyIntel"]["name"]==p["biology"]["body"]==bio_body
assert p["biology"]["nearestBearing"]==270
legacy["status"].update(onFootOnPlanet=False,destination=dest)
p=assert_focus(legacy,bio_body,"destination")
assert "species" not in p["biology"]
# A selected world without bio data must not display specimens from orbit.
nonbio=deepcopy(orbital)
nonbio["exploration"]["exobiology"]["biologicalBodies"].pop()
nonbio["exploration"]["bodies"][1]["signals"]=[]
p=assert_focus(nonbio,other_name,"destination")
assert p["biology"]["signals"]==0 and "species" not in p["biology"]
# No same-system selected destination: retain a consistent local focus.
local=deepcopy(orbital)
local["status"].update(supercruise=True,destination={**target,"systemAddress":"123"})
for fix in (True,False):
    local["status"]["hasLatLong"]=fix
    assert_focus(local,bio_body,"last_observed")
# Stale status cannot override the last observed active specimen or provide
# distance guidance even if it still carries a selected destination.
stale=deepcopy(orbital);stale["status"]["timestamp"]="2026-12-14T23:00:00Z"
assert_focus(stale,bio_body,"last_observed")
print("Shared survey focus: orbital coordinate changes, surface activity, targets without bio, foreign targets and stale status passed")

unknown={**transit,"status":{**transit["status"],"destination":{**dest,"name":"Unscanned station"}}}
assert project(unknown)["survey"]["bodyIntel"]=={"name":"Unscanned station","focus":"destination"}
assert project({**transit,"status":{**transit["status"],"timestamp":"2026-12-14T23:00:00Z"}})["survey"]["bodyIntel"]["focus"]=="last_observed"
foreign=deepcopy(x);foreign["exploration"]["bodies"][0]["systemAddress"]="123"
assert project(foreign)["survey"]["bodyIntel"]=={"name":bio_body,"focus":"surface"}
historic=deepcopy(x);historic["exploration"]["historicalOnly"]=True
assert not {"bodyIntel","discoveries","biology"}.intersection(project(historic)["survey"])
bad=deepcopy(x);bad["exploration"]["explorationAlerts"]=[{**alert,"timestamp":"2027-01-01T00:00:00Z"},{**alert,"biologicalSignals":False}]
bad["exploration"]["explorationAlertCounts"]={}
assert not project(bad)["survey"]["discoveries"]["events"]
unsafe=deepcopy(packet);unsafe["survey"]["bodyIntel"]["personallyScanned"]=False
unsafe["survey"]["bodyIntel"]["gravityG"]=float("nan")
# Receiver strips unjustified credit / scan estimates and raw data.
from survey_frame import sanitize_survey
clean=sanitize_survey(unsafe["survey"],unsafe)["bodyIntel"]
assert not {"gravityG","currentValue","mappingGainMin"}.intersection(clean)
assert not {"bodyIntel","discoveries"}.intersection(dss_projection({**packet,"presentationPanels":["survey","bodyIntelligence","discoveryAlerts"]})["survey"])
# A fresh, previously undiscovered routine body stays in the log. A system
# candidate takes priority over a valuable recently scanned world.
recent="2026-12-14T23:59:55Z"
fresh=deepcopy(x)
fresh["exploration"]["bodies"][0].update(lastDataAcquiredAt=recent,planetClass="Water world",mappingGainMin=1100000,mappingGainMax=1400000)
fresh["exploration"]["explorationAlerts"]=[{"kind":"first_discovery_body","name":name+" "+str(i),"timestamp":recent} for i in range(25)]
fresh["exploration"]["explorationAlertCounts"]={"first_discovery_system":0,"first_discovery_body":25,"hmc_bio":0}
disc=project(fresh)["survey"]["discoveries"]
assert len(disc["log"])==10 and disc["count"]==25 and disc["banner"]["kind"]=="high_value_body"
fresh["exploration"]["explorationAlerts"].append({"kind":"first_discovery_system","name":name,"timestamp":recent})
fresh["exploration"]["explorationAlertCounts"]["first_discovery_system"]=1
disc=project(fresh)["survey"]["discoveries"]
assert disc["banner"]["kind"]=="first_discovery_system" and disc["log"][0]["kind"]=="first_discovery_system"
fresh["exploration"]["explorationAlerts"].pop()
fresh["exploration"]["bodies"]=[]
disc=project(fresh)["survey"]["discoveries"]
assert "banner" not in disc and len(disc["log"])==10
print("Discovery alerts, bounded priority log, scoped body intelligence, biological genus certainty, native display strings, and receiver validation passed")

# New Scout persists all noteworthy finds. The queue is clock-driven and
# independent of the log's visible row limit and repeated snapshot delivery.
from survey_frame import DiscoveryAlertQueue, MAX_DISCOVERY_LOG
from datetime import timedelta
visit=deepcopy(x)
recent="2026-12-14T23:59:55Z"
visit["exploration"]["system"]["explorationVisitStartedAt"]="2026-12-14T23:59:00Z"
visit["exploration"]["explorationAlertSchema"]=2
visit_events=[
    {"kind":"first_discovery_system","name":name+" A","timestamp":recent},
    {"kind":"high_value_body","name":name+" 1","timestamp":recent,"planetClass":"Water world","dssGainMin":1100000,"dssGainMax":1400000},
    {"kind":"bio_signals","name":name+" 2","timestamp":recent,"biologicalSignals":2},
    {"kind":"first_discovery_body","name":name+" 3","timestamp":recent},
]
visit["exploration"]["explorationAlerts"]=visit_events
visit["exploration"]["explorationAlertCounts"]={k:1 for k in ("first_discovery_system","first_discovery_body","high_value_body","bio_signals")}
queue=DiscoveryAlertQueue()
def read_queue(clock,data=visit,**kw):
    return project(data,now=NOW+timedelta(seconds=clock),discovery_queue=queue,discovery_clock=clock,**kw)["survey"]["discoveries"]
def check_banner(clock,kind,phase,**kw):
    report=read_queue(clock,**kw)
    assert report["banner"]["kind"]==kind and report["banner"]["phase"]==phase,report
    assert decode(encode({**nav,"survey":{**project(visit)["survey"],"discoveries":report}}))["survey"]["discoveries"]==report
    return report
check_banner(0,"first_discovery_system","active")
check_banner(11.99,"first_discovery_system","active")
check_banner(12,"high_value_body","active")
check_banner(23.99,"high_value_body","active")
check_banner(24,"bio_signals","active")
# Same bio cue refined to HMC retains the original time allocation.
visit_events[2]["kind"]="hmc_bio"
visit["exploration"]["explorationAlertCounts"].pop("bio_signals")
visit["exploration"]["explorationAlertCounts"]["hmc_bio"]=1
check_banner(25,"hmc_bio","active")
check_banner(35.99,"hmc_bio","active")
check_banner(36,"hmc_bio","dim")
check_banner(60,"hmc_bio","dim")
# A new event immediately wakes the resting banner, without replaying others.
visit_events.append({"kind":"bio_signals","name":name+" 6","timestamp":(NOW+timedelta(seconds=61)).isoformat(),"biologicalSignals":1})
visit["exploration"]["explorationAlertCounts"]["bio_signals"]=1
check_banner(61,"bio_signals","active")
check_banner(73,"bio_signals","dim")
# Ordinary first-body discoveries are log-only. Priority entries are pinned,
# the old 5/10/15/all ordinary limits work with a bounded transport.
for i in range(60):
    visit_events.append({"kind":"first_discovery_body","name":name+" B "+str(i),"timestamp":recent})
visit["exploration"]["explorationAlertCounts"]["first_discovery_body"]=61
for limit,ordinary in (("5",5),("10",10),("15",15),("all",MAX_DISCOVERY_LOG-4)):
    p=read_queue(74,discovery_log_limit=limit)
    assert p["count"]==65 and len(p["log"])==ordinary+4
    assert p["banner"]["phase"]=="dim"
    assert sum(r["kind"]=="first_discovery_body" for r in p["log"])==ordinary
# A new visit to the same system (Location or return jump) clears the dimmed
# cue and all old queued entries immediately, even if details linger briefly.
revisit=deepcopy(visit)
revisit["exploration"]["system"]["explorationVisitStartedAt"]=(NOW+timedelta(seconds=75)).isoformat()
revisit["exploration"]["explorationAlerts"]=[]
revisit["exploration"]["explorationAlertCounts"]={}
assert "banner" not in read_queue(75,data=revisit)
assert read_queue(75,data=revisit)["log"]==[]
new_system=deepcopy(revisit)
new_system["system"]={"name":"Another synthetic star","address":"7654321","lastObservedAt":(NOW+timedelta(seconds=76)).isoformat()}
new_system["exploration"]["system"]={**new_system["system"],"explorationVisitStartedAt":(NOW+timedelta(seconds=76)).isoformat()}
new_system["exploration"]["mappingAdvisor"]={"rankingBasis":BASIS,"eligibleCount":0,"targets":[]}
assert "banner" not in read_queue(76,data=new_system)
assert read_queue(76,data=new_system)["log"]==[]
# On restart, prior current-visit entries remain in the log and are not
# replayed as new alerts. A genuinely new cue after startup still activates.
restart=DiscoveryAlertQueue()
assert "banner" not in project(visit,now=NOW+timedelta(seconds=90),discovery_queue=restart,discovery_clock=90)["survey"]["discoveries"]
print("Discovery queue: sequential full twelve seconds, no repeats, HMC refinement, dim retention, new discoveries, log limits and visit reset passed")

# Exercise the actual Scout-produced payload. In particular, an unmapped
# Scan does not set personallyMapped=False; the derived mappingStatus is
# the source of that distinction. Do not require a made-up explicit flag.
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"downloads/mongrel-scout"))
from surveyor import Surveyor
with tempfile.TemporaryDirectory() as tmp:
    ledger=Surveyor(Path(tmp)/"fixture.sqlite3")
    addr=1234567;sysname="Synthetic test system";worldname=sysname+" 1"
    def apply(event,second,**fields):
        return ledger.apply("Synthetic commander",{"event":event,"timestamp":f"2026-12-14T23:59:{second:02}Z",
            "StarSystem":sysname,"SystemAddress":addr,**fields})
    apply("FSDJump",30)
    apply("Scan",31,BodyID=1,BodyName=worldname,ScanType="Detailed",PlanetClass="High metal content body",
          Landable=True,SurfaceGravity=4.118793,SurfaceTemperature=189,Atmosphere="thin carbon dioxide atmosphere",
          MassEM=1.2,TerraformState="Terraformable",DistanceFromArrivalLS=420,WasDiscovered=False,WasMapped=False)
    apply("FSSBodySignals",32,BodyID=1,BodyName=worldname,Signals=[{"Type":"$SAA_SignalType_Biological;","Count":3}])
    observed=apply("SAASignalsFound",33,BodyID=1,BodyName=worldname,
        Signals=[{"Type":"$SAA_SignalType_Biological;","Count":3}],
        Genuses=[{"Genus":"$Codex_Ent_Bacterial_Genus_Name;","Genus_Localised":"Bacterium"}])
    status={"timestamp":"2026-12-14T23:59:55Z","systemAddress":str(addr),
        "destination":{"bodyId":1,"systemAddress":str(addr),"name":worldname}}
    def display(payload):return project({"system":payload["system"],"exploration":payload,"status":status})["survey"]
    assert "personallyMapped" not in observed["bodies"][0]
    projected=display(observed)
    assert projected["bodyIntel"]["mappingGainMin"]==observed["bodies"][0]["mappingGainMin"]>0
    assert projected["bodyIntel"]["personallyMapped"] is False and projected["bodyIntel"]["focus"]=="destination"
    assert {"first_discovery_body","hmc_bio"}.issubset({r["kind"] for r in projected["discoveries"]["log"]})
    assert ("high_value_body" in {r["kind"] for r in projected["discoveries"]["log"]})==(observed["bodies"][0]["mappingGainMin"]>=1000000)
    assert projected["biology"]["roster"][0]["status"]=="genus_confirmed"
    mapped=display(apply("SAAScanComplete",34,BodyID=1,BodyName=worldname,ProbesUsed=2,EfficiencyTarget=3))
    assert mapped["bodyIntel"]["personallyMapped"] is True and "mappingGainMin" not in mapped["bodyIntel"]
    # A personally scanned known water world is still a noteworthy find.
    water=sysname+" 2"
    valued=apply("Scan",35,BodyID=2,BodyName=water,ScanType="Detailed",PlanetClass="Water world",
                 MassEM=1.1,WasDiscovered=True,WasMapped=False)
    assert any(r["kind"]=="high_value_body" and r["name"]==water for r in valued["explorationAlerts"])
    # Signal arrives long after the original scan; persisted independently
    # of that scan's age and of the HMC category.
    ice=sysname+" 3"
    apply("Scan",36,BodyID=3,BodyName=ice,ScanType="Detailed",PlanetClass="Icy body",WasDiscovered=True,WasMapped=False)
    delayed=ledger.apply("Synthetic commander",{"event":"FSSBodySignals","timestamp":"2026-12-15T00:05:00Z",
        "StarSystem":sysname,"SystemAddress":addr,"BodyID":3,"BodyName":ice,
        "Signals":[{"Type":"$SAA_SignalType_Biological;","Count":2}]})
    assert delayed["explorationAlertSchema"]==2
    assert delayed["system"]["explorationVisitStartedAt"]=="2026-12-14T23:59:30Z"
    assert any(r["kind"]=="bio_signals" and r["name"]==ice and r["timestamp"]=="2026-12-15T00:05:00Z" for r in delayed["explorationAlerts"])
    repeat=ledger.apply("Synthetic commander",{"event":"SAASignalsFound","timestamp":"2026-12-15T00:05:01Z",
        "StarSystem":sysname,"SystemAddress":addr,"BodyID":3,"BodyName":ice,
        "Signals":[{"Type":"$SAA_SignalType_Biological;","Count":2}]})
    assert repeat["explorationAlertCounts"]==delayed["explorationAlertCounts"]
    assert {r["kind"] for r in project({"system":repeat["system"],"exploration":repeat},
        now=datetime(2026,12,15,0,5,2,tzinfo=timezone.utc))["survey"]["discoveries"]["log"]}=={
        "first_discovery_body","high_value_body","hmc_bio","bio_signals"}

print("Actual Scout journal-to-ledger-to-HUD replay: scan, first-discovery, HMC, DSS genus, mapped transition passed")

# A dense roster and completed sample share the same geometry-based zoom.
from layout_fit import exobiology_geometry_zoom,exobiology_overflow_zoom
from qt_live_survey_instruments import roster_text
fixed=exobiology_geometry_zoom(1.25,365,338)
assert .75<fixed<.8 and exobiology_geometry_zoom(.75,365,338)==.75
assert exobiology_geometry_zoom(1.25,800,650)==1.25
assert .5<=exobiology_overflow_zoom(fixed,420,390,420,460)<fixed
assert roster_text({"roster":[{"genus":"Frutexa","status":"genus_confirmed","coverage":"unfiltered_published_genus","minBase":1632500,"maxBase":10326000},{"genus":"Bacterium","species":"Bacterium Alcyoneum","status":"completed","coverage":"identified_species","minBase":1658500,"maxBase":1658500}],"rosterMore":2})=="Frutexa\nGENUS CONFIRMED\n1,632,500 – 10,326,000 Cr\nGENUS RANGE\nBacterium Alcyoneum\nCOMPLETE\n~1,658,500 Cr\n\n+2 more genera"
print("Stable exobiology geometry fit and structured roster passed")


# The optional successor director cannot consume or invalidate legacy mapping
# slots; independent user display counts and biological priorities are bounded.
from qt_live_survey import expected_director
director_maps=[{"rank":i,"name":name+" "+str(i),"planetClass":"Water world",
    "distanceLs":i*100,"dssGainMin":100000*i,"dssGainMax":120000*i,
    "firstMappingCandidate":False,"bioSignals":i if i in (2,4) else None,"bioComplete":False}
    for i in range(1,5)]
def director_bio(i,n,v,coverage="identified",done=0):
    return {"name":name+" "+str(i),"planetClass":"Rocky body","distanceLs":i*100,
            "signals":n,"completed":done,"remainingSignals":n-done,"collectionComplete":coverage=="complete",
            "coverage":coverage,"hmc":False,"bioBaseMin":v,"bioBaseMax":v,
            "dssGainMin":100000*i if i<=4 else None,"dssGainMax":120000*i if i<=4 else None}
source={"schema":1,"mappingTotal":4,"bioTotal":4,"bioIncompleteTotal":3,"mappingTargets":director_maps,
        "bioTargets":[director_bio(4,2,19010800,"partial"),director_bio(2,4,2000000,"partial"),
                      director_bio(5,5,None,"unknown"),director_bio(6,1,None,"complete",1)]}
full=project(change(targetDirector=source))["survey"]
assert len(full["targets"])==3 and len(full["director"]["mappingTargets"])==3 and len(full["director"]["bioTargets"])==3
assert full["director"]["bioTargets"][0]["name"]==name+" 4"
assert full["director"]["mappingTargets"][1]["bioSignals"]==2
assert decode(encode({**nav,"survey":full}))["survey"]==full
expanded=project(change(targetDirector=source),target_director_settings={"mode":"combined","mappingCount":5,"bioCount":5,"bioSort":"signals","showCompleted":True})["survey"]["director"]
assert len(expanded["mappingTargets"])==4 and len(expanded["bioTargets"])==4 and expanded["bioTargets"][0]["name"]==name+" 5"
assert expanded["bioTargets"][-1]["collectionComplete"]
nearest=project(change(targetDirector=source),target_director_settings={"mode":"biology","bioSort":"distance","bioCount":1})["survey"]["director"]
assert not nearest["mappingTargets"] and nearest["bioTargets"][0]["name"]==name+" 2"
assert expected_director(nearest,name)["mappingHidden"] and expected_director(nearest,name)["biology"][0][1]=="2"
maps_only=project(change(targetDirector=source),target_director_settings={"mode":"cartography","mappingCount":1})["survey"]["director"]
assert not maps_only["bioTargets"] and len(maps_only["mappingTargets"])==1
assert "director" not in project(change(targetDirector={**source,"mappingTotal":7}))["survey"]
assert "director" not in project(change(targetDirector={**source,"bioTargets":[{**source["bioTargets"][0],"bioBaseMax":False},*source["bioTargets"][1:]]}))["survey"]
assert "director" not in project(change(targetDirector=source,historicalOnly=True))["survey"]
dirty={**full,"director":{**full["director"],"mappingCount":99}}
assert "director" not in decode(encode({**nav,"survey":dirty}))["survey"]
assert decode(encode({**nav,"survey":dirty}))["survey"]["targets"]==full["targets"]
print("Director modes, independent counts, ranking, cross-marks, data scope and backward-compatible receiver PASSED")

# Nomad/main-ship sampling flight: the high-rate surface display is scoped by
# Scout's current journal/session fence. General Status can briefly be missing
# its body name and coordinates even while the same body's display lease holds.
nomad=deepcopy(orbital)
nomad["status"].update(supercruise=False,onFootOnPlanet=False,inSrv=False,landed=False,hasLatLong=True)
nomad["status"].pop("destination",None)
nomad_bio=nomad["exploration"]["exobiology"]["biologicalBodies"][0]
nomad_bio["activeSpeciesId"]=None
nomad_bio["sampledSpecies"]=[{**sample,"samples":3,"completed":True}]
nomad["surfaceDisplay"]={"bodyName":bio_body,"systemAddress":system["address"],
                         "hasLatLong":True,"surfaceObservedAt":"2026-12-14T23:59:59Z",
                         "latitude":0,"longitude":.01,"planetRadius":1e6}
stable=deepcopy(nomad)
stable["surfaceRead"]={"state":"live"}
expected_bio=project(stable)["survey"]["biology"]
assert expected_bio["focus"]=="surface" and expected_bio["samples"]==3
for i in range(80):
    moving=deepcopy(nomad)
    moving["surfaceRead"]={"state":"brief_surface_gap" if i%2 else "live"}
    if i%2:
        moving["status"].pop("bodyName",None)
        moving["status"].update(hasLatLong=False)
        moving["status"].pop("latitude",None)
        moving["status"].pop("longitude",None)
    view=project(moving)["survey"]
    assert view["bodyIntel"]["name"]==view["biology"]["body"]==bio_body
    assert view["bodyIntel"]["focus"]==view["biology"]["focus"]=="surface",view
    assert view["biology"]["samples"]==3,view
print("Nomad surface focus and completed samples remain stable across 80 alternating Status gaps")

# Real acquisition and movement: distance is measured against only a direct
# qualified local fix, not a held coordinate, a raw split poll, or a future
# display-only reading. The segmented count is independent of coordinate truth.
moving=deepcopy(stable)
active=moving["exploration"]["exobiology"]["biologicalBodies"][0]
active["activeSpeciesId"]=sample["speciesId"];active["sampledSpecies"]=[sample]
moving["status"].update(destination=target)
moving["status"].pop("bodyName",None)
moving["status"].update(hasLatLong=False)
for i in range(100):
    moving["surfaceRead"]={"state":"live" if i%2==0 else "brief_surface_gap"}
    moving["surfaceDisplay"]["longitude"]=.01+i*.0001
    q=project(moving)["survey"]
    assert q["bodyIntel"]["focus"]==q["biology"]["focus"]=="surface"
    assert q["bodyIntel"]["name"]==q["biology"]["body"]==bio_body
    assert q["biology"]["samples"]==2 and q["biology"]["requiredMeters"]==500
    assert ("nearestMeters" in q["biology"])==(i%2==0),q
    assert ("nearestBearing" in q["biology"])==(i%2==0),q
    clean=decode(encode({**nav,"survey":q}))["survey"]
    assert clean["biology"]["samples"]==2 and "latitude" not in str(clean["biology"])
# Fast verified surface data supports body identity even if general status was
# briefly entirely unavailable, but a held fix never supplies distance.
no_status={**moving,"status":None,"surfaceRead":{"state":"brief_surface_gap","reason":"status_read_gap"}}
p=project(no_status)["survey"]
assert p["bodyIntel"]["name"]==p["biology"]["body"]==bio_body and p["biology"]["samples"]==2 and "nearestMeters" not in p["biology"]
# Normal flight target changes on leaving the atmosphere; don't keep the old
# world or sample when there is an explicit transition or loss of scope.
for override in (
    {"surfaceDisplay":None,"surfaceRead":{"state":"surface_unavailable","reason":"surface_mode_changed"}},
    {"surfaceDisplay":{**moving["surfaceDisplay"],"systemAddress":"123"}},
    {"surfaceDisplay":{**moving["surfaceDisplay"],"surfaceObservedAt":"2026-12-14T23:58:00Z"}},
    {"surfaceDisplay":{**moving["surfaceDisplay"],"bodyName":"Foreign 3"}},
    {"status":{**moving["status"],"supercruise":True}},
    {"status":{**moving["status"],"flags":1<<30}},
    {"status":{**moving["status"],"docked":True}},
    {"status":{**moving["status"],"systemAddress":"123"}},
    {"status":{**moving["status"],"timestamp":"2026-12-15T00:00:00Z","bodyName":other_name}},
):
    p=project({**moving,**override})["survey"]
    assert p["bodyIntel"]["name"]==p["biology"]["body"]==other_name and p["biology"]["focus"]=="destination"
    assert "samples" not in p["biology"] and "nearestMeters" not in p["biology"],p
# A bounded clock lead permits surface identity only.
lead={**moving,"surfaceRead":{"state":"clock_lead_display_only"},
      "surfaceDisplay":{**moving["surfaceDisplay"],"surfaceObservedAt":"2026-12-15T00:00:01Z"}}
p=project(lead)["survey"]
assert p["biology"]["focus"]=="surface" and p["biology"]["samples"]==2 and "nearestMeters" not in p["biology"]
# Completed specimens can be retained with the honest last-observed label
# after the surface lease expires, but not substituted for a new destination.
lost=deepcopy(stable)
lost["surfaceDisplay"]=None;lost["surfaceRead"]={"state":"surface_unavailable"}
lost["status"].pop("bodyName",None);lost["status"]["hasLatLong"]=False
p=project(lost)["survey"]
assert p["biology"]["body"]==bio_body and p["biology"]["focus"]=="last_observed" and p["biology"]["samples"]==3
lost["status"]["destination"]=target
p=project(lost)["survey"]
assert p["biology"]["body"]==other_name and "samples" not in p["biology"]
print("Nomad active/completed samples, scoped fix loss, target/vehicle transitions, foreign scopes, direct distance, and wire isolation passed")
