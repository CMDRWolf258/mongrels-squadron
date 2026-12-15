"""Project already validated bounded Surveyor estimates into the HUD schema."""
from exploration_diagnostics import project_exploration
from expedition_session import project_session
from expedition_credits import project_credits
from inventory import stamp
from datetime import datetime,timezone

def exploration_state(snapshot,system):
    persistent=snapshot.get("persistentSurveyor") or {}
    if persistent.get("status")=="active" and isinstance(persistent.get("data"),dict):
        data=persistent["data"]
        current=data.get("system") or {}
        if (str(current.get("address"))==str(system.get("address"))
                and isinstance(current.get("name"),str) and current["name"].casefold()==system["name"].casefold()):
            return data
    survey=project_exploration(snapshot.get("shadowSurveyor"))
    detail=survey.get("systemDetail")
    if survey["status"]!="observed" or not detail:
        return None
    if (detail["address"]!=system["address"] or detail["name"].casefold()!=system["name"].casefold()):
        return None
    when=stamp(detail["lastObservedAt"])
    if when is None or when>datetime.now(timezone.utc):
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
            "historicalOnly":True,"coverage":credits["coverage"]}
    return result
