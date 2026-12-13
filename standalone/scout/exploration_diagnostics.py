"""Allowlisted historical exploration diagnostics, not expedition accounting."""
from navigation_observation import address, label, timestamp
from inventory_comparison import amount, boolean
import json
import re

MAX_BODY_ROWS = 16
MAX_DETAIL_BYTES = 6500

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
              "totals":None,"systemContext":None,"systemDetail":None}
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
    if status == "observed":
        result["systemDetail"] = system_detail(value.get("systemDetail"),result["systemContext"])
    return result


def body_id(value):
    if type(value) is int and 0 <= value < 2**32:
        return str(value)
    if isinstance(value,str) and re.fullmatch(r"[0-9]{1,10}",value) and int(value) < 2**32:
        return str(int(value))
    return None


def body_detail(row, system_address):
    if not isinstance(row,dict) or address(row.get("systemAddress")) != system_address:
        return None
    ident = body_id(row.get("bodyId"))
    if ident is None:
        return None
    return {"bodyId":ident,"systemAddress":system_address,
            **{k:label(row.get(k)) for k in ("name","planetClass","starType","terraformState")},
            **{k:boolean(row.get(k)) for k in ("personallyScanned","personallyMapped","wasDiscovered","wasMapped","landable")},
            "distanceLs":amount(row.get("distanceLs")),
            "currentValue":bounded_integer(row.get("currentValue"))}


def system_detail(value, context):
    """Idempotent bounded projection, with explicit omission count."""
    if not isinstance(value,dict) or not isinstance(context,dict):
        return None
    sid = address(value.get("address"))
    if (sid is None or sid != address(context.get("address")) or
            not label(value.get("name")) or label(value["name"]).casefold() != label(context.get("name")).casefold()
            or not timestamp(value.get("lastObservedAt"))):
        return None
    rows, omitted = value.get("bodies"), bounded_integer(value.get("bodyCountTruncated"))
    if not isinstance(rows,list) or len(rows) > 40 or omitted is None:
        return None
    normalized = [body_detail(row,sid) for row in rows]
    if any(row is None for row in normalized) or len({row["bodyId"] for row in normalized}) != len(normalized):
        return None
    result = {"address":sid,"name":label(value["name"]),"lastObservedAt":value["lastObservedAt"],
              **{k:bounded_integer(value.get(k)) for k in ("reportedBodyCount","knownBodies","personallyScannedBodies",
                  "personallyMappedBodies","potentialFirstBodies","currentSystemEstimate","currentSystemValueCoverage")},
              "honked":boolean(value.get("honked")),"fssComplete":boolean(value.get("fssComplete")),
              "bodies":normalized[:MAX_BODY_ROWS],"bodyCountTruncated":omitted+max(0,len(normalized)-MAX_BODY_ROWS)}
    while result["bodies"] and len(json.dumps(result,ensure_ascii=True).encode("ascii")) > MAX_DETAIL_BYTES:
        result["bodies"].pop()
        result["bodyCountTruncated"] += 1
    return result


def from_ledger_snapshot(result, context):
    system = result.get("system")
    if not isinstance(system,dict):
        return None
    return system_detail({**system, **{k:result.get(k) for k in (
        "knownBodies","personallyScannedBodies","personallyMappedBodies","potentialFirstBodies",
        "currentSystemEstimate","currentSystemValueCoverage","bodies","bodyCountTruncated")},
        "reportedBodyCount":system.get("bodyCount")},context)
