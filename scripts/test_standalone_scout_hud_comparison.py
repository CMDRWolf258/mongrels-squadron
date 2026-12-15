"""Offline comparison and actual development bridge client fixtures."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from hud_comparison import compare, fetch_comparison, endpoint_port, read_json
from dev_bridge import Bridge

now = datetime.now(timezone.utc)
stamp = now.isoformat()
dev = {"schemaVersion":1,"source":"standalone-scout-development","historicalOnly":True,
       "liveGalaxyVerified":False,"reportingEnabled":False,"readerStatus":"observed",
       "recovering":False,"shutdownObserved":False,"lastPublishedAt":stamp,
       "observedAt":stamp,"commander":"Pilot","system":"Diaba",
       "systemObservedAt":stamp,"systemSource":"Location",
       "ship":{"name":"Albatross","type":"Type8","cargoCapacity":395,"shipId":8,
               "observedAt":stamp,"source":"Loadout"},"cargoCount":30,
       "cargoObservedAt":stamp,"cargoSource":"journal"}
prod = {"sessionId":"production","commander":"Pilot","updatedAt":stamp,
        "system":{"name":"Diaba"},"ship":{"name":"Albatross","type":"Type8","cargoCapacity":395,"shipId":8},
        "cargo":{"used":31,"updatedAt":stamp,"vessel":"Ship"}}
result = compare(dev,prod,now)
assert result["status"] == "compared_historical"
assert result["fields"]["system"]["status"] == "match"
assert result["fields"]["cargoCount"]["status"] == "difference"
assert result["historicalOnly"] and not result["reportingEnabled"]
assert compare({**dev,"lastPublishedAt":(now-timedelta(seconds=6)).isoformat()},prod,now)["status"] == "stale_development"
assert compare({**dev,"recovering":True},prod,now)["status"] == "development_not_ready"
assert compare({**dev,"shutdownObserved":True},prod,now)["status"] == "development_not_ready"
assert compare({**dev,"commander":"Other"},prod,now)["status"] == "commander_not_matched"
assert compare({**dev,"reportingEnabled":True},prod,now)["status"] == "invalid_development_contract"
# A fresh dashboard can differ from a perfectly valid last journal event.
unaligned = compare(dev,{**prod,"updatedAt":(now-timedelta(seconds=10)).isoformat()},now)
assert unaligned["status"] == "observation_times_not_aligned"
assert unaligned["observationTiming"]["skewSeconds"] == 10
assert unaligned["fields"]["system"]["standalone"] == "Diaba"
assert unaligned["fields"]["system"]["production"] == "Diaba"
assert unaligned["fields"]["system"]["status"] == "unknown"
assert unaligned["fields"]["system"]["reason"] == "snapshot_times_not_aligned"
assert unaligned["fields"]["shipName"]["standalone"] == "Albatross"
assert unaligned["fields"]["shipName"]["status"] == "unknown"
assert unaligned["fields"]["cargoCount"]["status"] == "difference"
assert unaligned["fields"]["cargoCount"]["reason"] == "cargo_timestamps_aligned"
later = now + timedelta(seconds=30)
journal_prod = {**prod,"updatedAt":later.isoformat(),
    "system":{"name":"Diaba","address":"123"},
    "journalSystem":{"system":"Diaba","address":"123","timestamp":stamp}}
journal_dev = {**dev,"lastPublishedAt":later.isoformat(),
    "navigationObservation":{"system":{"name":"Diaba","address":"123","source":"Location","observedAt":stamp}}}
journal_result = compare(journal_dev,journal_prod,later)
assert journal_result["status"] == "observation_times_not_aligned"
assert journal_result["fields"]["system"]["status"] == "match"
assert journal_result["fields"]["systemAddress"]["status"] == "match"
assert journal_result["fields"]["system"]["reason"] == "system_journal_times_aligned"
assert journal_result["fields"]["shipId"]["status"] == "unknown"
stale_scope = {**journal_prod,"journalSystem":{**journal_prod["journalSystem"],"address":"999"}}
assert compare(journal_dev,stale_scope,later)["fields"]["systemAddress"]["status"] == "unknown"
assert compare(journal_dev,{**journal_prod,"journalSystem":{}},later)["fields"]["system"]["status"] == "unknown"
assert not compare({**dev,"observedAt":""},prod,now)["fields"]
assert not compare({**dev,"commander":"Other"},journal_prod,now)["fields"]
assert compare(dev,{**prod,"cargo":{"used":0}},now)["fields"]["cargoCount"]["status"] == "unknown"
assert result["fields"]["system"]["reason"] == "snapshot_values_only"
assert result["fields"]["shipName"]["productionObservedAt"] is None
assert result["fields"]["cargoCount"]["reason"] == "cargo_timestamps_aligned"
old = (now-timedelta(minutes=2)).isoformat()
assert compare({**dev,"cargoObservedAt":old},prod,now)["fields"]["cargoCount"]["reason"] == "cargo_times_not_aligned"
aligned = compare({**dev,"cargoObservedAt":old},{**prod,"cargo":{**prod["cargo"],"updatedAt":old}},now)
assert aligned["fields"]["cargoCount"]["status"] == "difference"
assert aligned["fields"]["cargoCount"]["standaloneObservedAt"] == old
assert compare({**dev,"cargoSource":""},prod,now)["fields"]["cargoCount"]["status"] == "unknown"
assert compare(dev,{**prod,"cargo":{**prod["cargo"],"vessel":"SRV"}},now)["fields"]["cargoCount"]["reason"] == "production_ship_hold_unverified"
assert compare({**dev,"systemObservedAt":""},prod,now)["fields"]["system"]["status"] == "unknown"
wrong_ship = compare(dev,{**prod,"ship":{**prod["ship"],"shipId":9}},now)
assert wrong_ship["fields"]["shipName"]["status"] == "unknown"
assert wrong_ship["fields"]["cargoCount"]["reason"] == "ship_identity_mismatch"
assert wrong_ship["fields"]["system"]["status"] == "match"
for bad in ("http://127.0.0.1:43857","http://127.0.0.1:43858","http://localhost:1234","http://example.com:1234","https://127.0.0.1:1234","http://127.0.0.1:1234/path"):
    try:
        endpoint_port(bad)
        raise AssertionError("Accepted invalid endpoint")
    except ValueError:
        pass

bridge = Bridge()
url = bridge.start()
try:
    bridge.publish({"status":"observed","observation":{"commander":"Pilot","system":"Diaba","timestamp":stamp,"system_timestamp":stamp,"system_source":"Location"},
                    "inventory":{"ship":{"ShipName":"Albatross","type":"Type8","CargoCapacity":395,"shipId":8,
                                         "timestamp":stamp,"source":"Loadout"},
                                 "cargo":{"count":30,"timestamp":stamp,"source":"journal"}}})
    def read(port,path,limit,token=None):
        if port == 43857:
            assert path == "/v1/state" and token is None
            return prod
        return read_json(port,path,limit,token)
    with patch("hud_comparison.read_json",side_effect=read):
        result = fetch_comparison(url,bridge.token)
        assert result["status"] == "compared_historical"
        assert result["fields"]["system"]["status"] == "match"
        assert fetch_comparison(url,"x"*43)["status"] == "connection_or_contract_error"
finally:
    bridge.close()
print("Standalone HUD comparison freshness, isolation and loopback fixtures passed")

# Expanded comparison: false/zero are actual observations, not missing data.
from inventory_comparison import standalone_totals, production_totals
rich_dev = {**dev, "ship":{**dev["ship"],"ident":"W-258","maxJumpRange":25.001,
                         "unladenMass":200,"fuelCapacity":32,"fuelReserveCapacity":0.5,
                         "fuelScoopInstalled":False},
            "cargoTotals":{"steel":20,"drones":10}}
rich_prod = {**prod, "ship":{**prod["ship"],"ident":"w-258","maxJumpRange":25.0,
                            "unladenMass":200,"fuelCapacity":32,"fuelReserveCapacity":0.5,
                            "fuelScoopInstalled":False},
             "cargo":{"used":30,"capacity":395,"free":365,"limpets":10,"vessel":"Ship",
                      "updatedAt":stamp,"items":[{"key":"steel","count":17}],
                      "stolenItems":[{"key":"steel","count":3}]}}
result = compare(rich_dev,rich_prod,now)
for key in ("shipId","shipIdent","maxJumpRange","unladenMass","fuelCapacity","fuelReserveCapacity",
            "fuelScoopInstalled","cargoFree","cargoManifest"):
    assert result["fields"][key]["status"] == "match", key
assert result["fields"]["fuelScoopInstalled"]["standalone"] is False
assert result["fields"]["cargoFree"]["standalone"] == 365
assert all(row["status"] == "match" for row in result["cargoCommodities"])
different = compare({**rich_dev,"cargoTotals":{"steel":19,"drones":11}},rich_prod,now)
assert different["fields"]["cargoManifest"]["status"] == "difference"
assert all(row["status"] == "difference" for row in different["cargoCommodities"])
# Existing dev total is 30; a production total of 30 proves equal hold size.
assert different["fields"]["cargoCount"]["status"] == "match"
assert compare({**rich_dev,"cargoTotals":{"steel":2}},rich_prod,now)["fields"]["cargoManifest"]["status"] == "unknown"
assert compare(rich_dev,{**rich_prod,"cargo":{**rich_prod["cargo"],"free":400}},now)["fields"]["cargoFree"]["status"] == "unknown"
missing_id = compare(rich_dev,{**rich_prod,"ship":{**rich_prod["ship"],"shipId":None}},now)
assert missing_id["fields"]["cargoManifest"]["reason"] == "ship_identity_unverified"
assert not missing_id["cargoCommodities"]
assert standalone_totals({"count":30,"items":[{"name":"$Steel_Name;","count":20,"missionId":123},
                        {"name":"Limpets","count":10}]}) == {"drones":10,"steel":20}
assert production_totals(rich_prod["cargo"]) == {"drones":10,"steel":20}
assert standalone_totals({"count":0,"items":[]}) == {}
assert production_totals({"vessel":"Ship","used":0,"limpets":0,"items":[],"stolenItems":[]}) == {}
assert standalone_totals({"count":129,"items":[{"name":"item"+str(i),"count":1} for i in range(129)]}) is None
assert standalone_totals({"count":1,"items":[{"name":"steel","count":True}]}) is None
assert production_totals({**rich_prod["cargo"],"used":29}) is None
print("Expanded historical ship and reconciled cargo manifest fixtures passed")


# System addresses survive above JS's exact integer range. Game FSD target
# never compares with the production combat target or activated squadron route.
from navigation_observation import project_navigation
from dev_bridge import project
nav = {"system":{"name":"Diaba","address":"18446744073709551614","coordinates":[1,-2,3],
                 "observedAt":stamp,"source":"Location"},
       "target":{"name":"Sol","address":"10477373803","starClass":"G","remainingJumps":0,
                 "observedAt":stamp,"source":"FSDTarget","secret":"private"},
       "route_signal":{"event":"NavRoute","observedAt":stamp}}
nav_dev = {**dev,"navigationObservation":project_navigation(nav)}
nav_prod = {**prod,"system":{"name":"Diaba","address":18446744073709551614},
            "target":{"name":"Enemy"},"navigation":{"active":True}}
result = compare(nav_dev,nav_prod,now)
assert result["fields"]["systemAddress"]["status"] == "match"
assert result["navigationObservation"]["target"]["name"] == "Sol"
assert result["navigationObservation"]["target"]["remainingJumps"] == 0
assert "secret" not in result["navigationObservation"]["target"]
assert result["navigationHistoricalOnly"] and not result["reportingEnabled"]
assert compare(nav_dev,{**nav_prod,"system":{"name":"Diaba","address":123}},now)["fields"]["systemAddress"]["status"] == "difference"
assert compare(nav_dev,prod,now)["fields"]["systemAddress"]["status"] == "unknown"
invalid = project_navigation({**nav,"system":{**nav["system"],"address":True,"coordinates":[0,0,float("nan")]}})
assert invalid["system"]["address"] is None and invalid["system"]["coordinates"] is None
assert compare({**nav_dev,"navigationObservation":{**nav_dev["navigationObservation"],
    "system":{**nav_dev["navigationObservation"]["system"],"name":"Other"}}},nav_prod,now)["fields"]["systemAddress"]["status"] == "unknown"
assert project({"status":"unavailable","navigationObservation":nav})["navigationObservation"]["target"] is None
print("System identity and standalone navigation-only comparison fixtures passed")


# Full waypoint lists remain local; bridge comparison accepts only a
# timestamp- and origin-associated, historical route summary.
from route_recovery import route_summary
route = {"historicalOnly":True,"status":"matched_historical","route":{
    "source":"matchedNavRouteSidecar","observedAt":stamp,"waypoints":[
        {"name":"Diaba","address":"18446744073709551614","coordinates":[1,-2,3],"starClass":"K"},
        {"name":"Sol","address":"10477373803","coordinates":[4,2,3],"starClass":"G"}]}}
summary = route_summary(route)
assert summary["route"]["distanceLy"] == 5 and summary["route"]["jumpCount"] == 1
assert "waypoints" not in summary["route"]
with_route = {**nav_dev,"routeRecovery":summary}
result = compare(with_route,nav_prod,now)
assert result["routeRecovery"]["status"] == "matched_historical"
assert result["routeRecovery"]["route"]["destination"] == "Sol"
assert compare({**with_route,"navigationObservation":{**nav_dev["navigationObservation"],
               "routeSignal":{"event":"NavRouteClear","observedAt":stamp}}},nav_prod,now)["routeRecovery"]["route"] is None
assert compare({**with_route,"routeRecovery":{**summary,"route":{**summary["route"],"originAddress":"123"}}},
               nav_prod,now)["routeRecovery"]["status"] == "invalid"
assert project({"status":"observed","unread":True,"routeRecovery":route})["routeRecovery"]["route"] is None
print("Historical route summary isolation and association fixtures passed")


# Both sides must use consistent main-ship dashboard times and cargo.
from fuel_estimate import estimate
from ship_model import _extract_jump_model
model = _extract_jump_model({"Modules":[{"Slot":"FrameShiftDrive","Item":"int_hyperdrive_size5_class5"}]})
sample = {"status":"observed","observation":{"commander":"Pilot","timestamp":stamp},
          "inventory":{"ship":{"source":"Loadout","timestamp":stamp,"shipId":8,"UnladenMass":500,
                       "CargoCapacity":395,"FuelCapacity":{"Main":32,"Reserve":1},"jumpModel":model},
                       "cargo":{"source":"journal","timestamp":stamp,"count":30}},
          "dashboard":{"status":"observed","timestamp":stamp,"Flags":1<<24,"Flags2":0,"cargo":30,
                       "fuel":{"FuelMain":12,"FuelReservoir":1}}}
f = estimate(sample,now)
e = f["estimate"]
fuel_dev = {**dev,"fuelEstimate":f}
fuel_prod = {**prod,"ship":{**prod["ship"],"timestamp":stamp,
                             **{k:e[k] for k in ("currentMass","jumpFuelUsed","currentJumpRange")}},
              "status":{"timestamp":stamp,"flags":1<<24,"flags2":0,"cargo":30,"fuelMain":12,"fuelReserve":1}}
result = compare(fuel_dev,fuel_prod,now)
assert result["fields"]["currentJumpRange"]["status"] == "match"
assert result["fields"]["fuelMain"]["reason"] == "fuel_historical_only"
assert not result["fuelEstimate"]["commanderVerified"]
assert compare(fuel_dev,{**fuel_prod,"status":{**fuel_prod["status"],"flags":1<<26}},now)["fields"]["currentJumpRange"]["status"] == "unknown"
assert compare(fuel_dev,{**fuel_prod,"ship":{**fuel_prod["ship"],"timestamp":""}},now)["fields"]["currentJumpRange"]["status"] == "unknown"
assert compare(fuel_dev,{**fuel_prod,"status":{**fuel_prod["status"],"cargo":31}},now)["fields"]["fuelMain"]["status"] == "unknown"
print("Historical fuel and FSD comparison qualification fixtures passed")


from exploration_diagnostics import COUNTS, project_exploration
survey = {"status":"observed","accepted":3,"eventCounts":{**dict.fromkeys(COUNTS,0),"arrivals":1,"bodyScans":2},
          "totals":{"estimatedUnsold":3000000,"estimateCoverage":2,"observedCartographicSales":0,
                    "observedBiologicalSales":0,"private":"not copied"},
          "systemContext":{"name":"Diaba","address":"123"}}
projected = project_exploration(survey)
assert projected["totals"]["estimatedUnsold"] == 3000000
assert "private" not in projected["totals"]
result = compare({**dev,"explorationDiagnostics":projected},{**prod,"exploration":{"unsoldEstimate":9000000}},now)
assert result["explorationDiagnostics"] == projected
assert "estimatedUnsold" not in result["fields"]
assert project_exploration({**survey,"status":"limited"})["totals"] is None
assert project_exploration({**survey,"accepted":1})["status"] == "failed"
assert project({"status":"observed","unread":True,"shadowSurveyor":survey})["explorationDiagnostics"]["totals"] is None
assert project({"status":"observed","observation":{"shutdown_observed":True},"shadowSurveyor":survey})["explorationDiagnostics"]["totals"] is None
print("Exploration replay projection and scope isolation fixtures passed")


from exploration_diagnostics import system_detail, MAX_BODY_ROWS
context = {"name":"Diaba","address":"123"}
body = {"name":"Diaba 2","bodyId":"2","systemAddress":"123","planetClass":"Water world",
        "personallyScanned":True,"personallyMapped":False,"currentValue":1000,"private":"omit"}
detail = {"name":"Diaba","address":"123","lastObservedAt":stamp,"knownBodies":1,
          "bodies":[body],"bodyCountTruncated":0}
d = system_detail(detail,context)
assert d["bodies"][0]["currentValue"] == 1000 and "private" not in d["bodies"][0]
assert system_detail(d,context) == d
assert system_detail(detail,{"name":"Other","address":"123"}) is None
assert system_detail({**detail,"bodies":[body,body]},context) is None
large = system_detail({**detail,"bodies":[{**body,"bodyId":str(i)} for i in range(20)]},context)
assert len(large["bodies"]) <= MAX_BODY_ROWS and len(large["bodies"])+large["bodyCountTruncated"] == 20
rich_survey = {**survey,"systemContext":context,"systemDetail":detail}
assert project_exploration(rich_survey)["systemDetail"] == d
assert project_exploration({**rich_survey,"status":"limited"})["systemDetail"] is None
assert compare({**dev,"explorationDiagnostics":project_exploration(rich_survey)},prod,now)["explorationDiagnostics"]["systemDetail"] is None
print("Bounded historical system/body diagnostic projection fixtures passed")


from exploration_diagnostics import mapping_detail, biological_detail
advisor = {"rankingBasis":"provisional_dss_gain_and_arrival_distance_heuristic_not_eta",
           "eligibleCount":1,"targetsTruncated":0,"potentialGainMin":1000,"potentialGainMax":1200,
           "targets":[{"bodyId":"2","rank":1,"name":"Diaba 2","distanceLs":500,
                       "dssGainMin":1000,"dssGainMax":1200,"firstMappingCandidate":True}]}
m = mapping_detail(advisor)
assert m["targets"][0]["dssGainMin"] == 1000 and mapping_detail(m) == m
assert mapping_detail({**advisor,"eligibleCount":2}) is None
bio = {"biologicalBodiesTruncated":0,"currentSystemCompletedEstimate":1000,"currentSystemValuedCompletedCount":1,
       "biologicalBodies":[{"bodyId":"2","bodyName":"Diaba 2","signals":2,
          "footfallStatus":"first_footfall_indicated","confirmedGenuses":[{"id":"g","name":"Stratum"}],
          "sampledSpecies":[{"speciesId":"s","species":"Stratum example","genus":"Stratum",
                 "samples":3,"completed":True,"estimatedBaseValue":1000,"firstLoggedBonusEstimate":4000,
                 "samplePositions":[{"latitude":20}]}]}]}
b = biological_detail(bio)
assert b["biologicalBodies"][0]["sampledSpecies"][0]["firstLoggedBonusEstimate"] == 4000
assert "samplePositions" not in b["biologicalBodies"][0]["sampledSpecies"][0]
assert biological_detail(b) == b
bio["biologicalBodies"][0]["footfallStatus"] = "unverified"
assert biological_detail(bio)["biologicalBodies"][0]["sampledSpecies"][0]["firstLoggedBonusEstimate"] is None
d2 = system_detail({**detail,"mappingAdvisor":advisor,"exobiology":bio},context)
assert d2["mappingAdvisor"]["eligibleCount"] == 1 and d2["exobiology"]["biologicalBodies"][0]["signals"] == 2
assert system_detail(d2,context) == d2
assert project_exploration({**rich_survey,"status":"limited","systemDetail":d2})["systemDetail"] is None
print("Historical DSS and biological opportunity projection fixtures passed")


from expedition_credits import project_credits
from expedition_session import project_session
credits={"status":"candidate_estimates","historicalOnly":True,"coverage":"bounded_replay_not_complete",
         "estimate":500,"excludedEstimate":100,"scanCount":1,"mapCount":1,
         "currentSystemEstimate":500,"currentSystemExcluded":True,"priorScanCount":0,
         "bioCompleted":1,"bioBaseEstimate":1000,"bioPossibleBonus":4000,"bioUnknownValues":0}
assert project_credits(credits)==credits
assert project_credits({**credits,"historicalOnly":False})["estimate"] is None
assert compare({**dev,"expeditionCredits":credits},prod,now)["expeditionCredits"]["estimate"] is None
marker={"status":"active","historicalOnly":True,"accountingEnabled":False,"startedAt":stamp,"endedAt":None}
assert compare({**dev,"expeditionDevelopment":marker,"expeditionCredits":credits},prod,now)["expeditionCredits"]==credits
assert project({"status":"observed","shadowSurveyor":{"creditCandidates":[{"private":"not copied"}]}})["explorationDiagnostics"].get("creditCandidates") is None
print("Candidate estimate bridge projection fixtures passed")
