"""Allowlisted historical exploration diagnostics, not expedition accounting."""
from navigation_observation import address, label

COUNTS = ("arrivals","discoveryScans","bodyScans","mappingEvents","organicEvents","cartographicSaleEvents","biologicalSaleEvents")
EVENT_GROUP = {"Location":"arrivals","FSDJump":"arrivals","CarrierJump":"arrivals",
               "FSSDiscoveryScan":"discoveryScans","Scan":"bodyScans",
               "SAAScanComplete":"mappingEvents","ScanOrganic":"organicEvents",
               "SellExplorationData":"cartographicSaleEvents","MultiSellExplorationData":"cartographicSaleEvents",
               "SellOrganicData":"biologicalSaleEvents"}
TOTALS = ("estimatedUnsold","estimateCoverage","observedCartographicSales","observedBiologicalSales")


def bounded_integer(value):
    return value if type(value) is int and 0 <= value < 2**63 else None


def project_exploration(value):
    value = value if isinstance(value,dict) else {}
    status = value.get("status")
    if status not in ("observed","limited","failed","no_observations"):
        status = "disabled"
    result = {"historicalOnly":True,"liveGalaxyVerified":False,"status":status,
              "scope":"bounded_journal_replay","accepted":None,"eventCounts":None,
              "totals":None,"systemContext":None}
    if status not in ("observed","limited"):
        return result
    accepted = bounded_integer(value.get("accepted"))
    counts = value.get("eventCounts")
    if (accepted is None or not isinstance(counts,dict)
            or any(bounded_integer(counts.get(k)) is None for k in COUNTS)
            or sum(counts[k] for k in COUNTS) > accepted):
        return {**result,"status":"failed"}
    result["accepted"] = accepted
    result["eventCounts"] = {k:counts[k] for k in COUNTS}
    totals = value.get("totals")
    if status == "observed" and isinstance(totals,dict):
        result["totals"] = {k:bounded_integer(totals.get(k)) for k in TOTALS}
    context = value.get("systemContext")
    if isinstance(context,dict) and address(context.get("address")) and label(context.get("name")):
        result["systemContext"] = {"name":label(context["name"]),"address":address(context["address"])}
    return result
