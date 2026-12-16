"""Project already validated bounded Surveyor estimates into the HUD schema."""
from exploration_diagnostics import project_exploration
from expedition_session import project_session
from expedition_credits import project_credits
from inventory import stamp
from navigation_observation import address,label
from datetime import datetime,timezone

def matches_system(observation,system,now):
    if not isinstance(observation,dict):
        return False
    observed_address=address(observation.get("address"))
    expected_address=address(system.get("address"))
    observed_name=label(observation.get("name"))
    expected_name=label(system.get("name"))
    when=stamp(observation.get("lastObservedAt"))
    return bool(expected_address and observed_address==expected_address
                and expected_name and observed_name.casefold()==expected_name.casefold()
                and when is not None and when<=now)

def exploration_state(snapshot,system):
    if not isinstance(snapshot,dict) or not isinstance(system,dict):
        return None
    if not address(system.get("address")) or not label(system.get("name")):
        return None
    now=datetime.now(timezone.utc)
    persistent=snapshot.get("persistentSurveyor")
    if isinstance(persistent,dict) and persistent.get("status")=="active" and isinstance(persistent.get("data"),dict):
        data=persistent["data"]
        if (data.get("persistentLedger") is True and data.get("historicalOnly") is False
                and matches_system(data.get("system"),system,now)):
            return data
    survey=project_exploration(snapshot.get("shadowSurveyor"))
    detail=survey.get("systemDetail")
    if survey["status"]!="observed" or not detail:
        return None
    if not matches_system(detail,system,now):
        return None
    total=survey.get("totals") or {}
    advisor=detail.get("mappingAdvisor")
    result={"system":{"name":detail["name"],"address":detail["address"],"bodyCount":detail["reportedBodyCount"],
                     "lastObservedAt":detail["lastObservedAt"],"fssComplete":detail["fssComplete"],"honked":detail["honked"]},
            "historicalOnly":True,"estimateCoverage":"bounded_journal_replay",
            "unsoldEstimateStatus":"incomplete_sale_reconciliation","discoveryStatus":"unknown",
            "unsoldEstimate":total.get("estimatedUnsold"),"unsoldValueCoverage":total.get("estimateCoverage"),
            "confirmedSalesLifetime":total.get("observedCartographicSales"),
            "bodies":detail["bodies"],"bodyCountTruncated":detail["bodyCountTruncated"],
            "mappingAdvisor":advisor,"exobiology":detail.get("exobiology")}
    if isinstance(result["exobiology"],dict):
        result["exobiology"]={**result["exobiology"],"confirmedSalesLifetime":total.get("observedBiologicalSales")}
    for key in ("knownBodies","personallyScannedBodies","personallyMappedBodies",
                "potentialFirstBodies","currentSystemEstimate","currentSystemValueCoverage"):
        result[key]=detail[key]
    if advisor:
        result.update(additionalMappingPotentialMin=advisor["potentialGainMin"],additionalMappingPotentialMax=advisor["potentialGainMax"])
    marker=project_session(snapshot.get("expeditionDevelopment"))
    credits=project_credits(snapshot.get("expeditionCredits"))
    if marker["status"] in ("active","ended") and credits["status"]=="candidate_estimates":
        result["expedition"]={"active":marker["status"]=="active","startedAt":marker["startedAt"],"endedAt":marker["endedAt"],
            "estimate":credits["estimate"],"excludedEstimate":credits["excludedEstimate"],
            "currentSystemExcluded":credits["currentSystemExcluded"],"currentSystemEstimate":credits["currentSystemEstimate"],
            "bioBaseEstimate":credits["bioBaseEstimate"],"bioPossibleBonus":credits["bioPossibleBonus"],
            "currentSystemGain":credits["currentSystemEstimate"],
            "existingDataExcluded":credits["currentSystemExcluded"],
            "countedScans":credits["scanCount"],"countedMaps":credits["mapCount"],
            "historicalOnly":True,"coverage":credits["coverage"]}
    return result
