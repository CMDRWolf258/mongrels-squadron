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
              "bodies":normalized[:MAX_BODY_ROWS],"bodyCountTruncated":omitted+max(0,len(normalized)-MAX_BODY_ROWS),
              "mappingAdvisor":mapping_detail(value.get("mappingAdvisor")),
              "exobiology":biological_detail(value.get("exobiology"))}
    # Keep aggregate counts and top recommendations within the same bridge budget.
    while len(json.dumps(result,ensure_ascii=True).encode("ascii")) > MAX_DETAIL_BYTES:
        bio, advisor = result["exobiology"],result["mappingAdvisor"]
        if result["bodies"]:
            result["bodies"].pop()
            result["bodyCountTruncated"] += 1
        elif bio and bio["biologicalBodies"]:
            bio["biologicalBodies"].pop()
            bio["biologicalBodiesTruncated"] += 1
        elif advisor and advisor["targets"]:
            advisor["targets"].pop()
            advisor["targetsTruncated"] += 1
        else:
            return None
    return result


def from_ledger_snapshot(result, context):
    system = result.get("system")
    if not isinstance(system,dict):
        return None
    return system_detail({**system, **{k:result.get(k) for k in (
        "knownBodies","personallyScannedBodies","personallyMappedBodies","potentialFirstBodies",
        "currentSystemEstimate","currentSystemValueCoverage","bodies","bodyCountTruncated","mappingAdvisor","exobiology")},
        "reportedBodyCount":system.get("bodyCount")},context)


def mapping_detail(value):
    """Preserve the shared advisor's order; never invent a travel time."""
    if not isinstance(value,dict) or value.get("rankingBasis") != "provisional_dss_gain_and_arrival_distance_heuristic_not_eta":
        return None
    rows = value.get("targets")
    total, omitted = bounded_integer(value.get("eligibleCount")), bounded_integer(value.get("targetsTruncated"))
    lo, hi = (bounded_integer(value.get(k)) for k in ("potentialGainMin","potentialGainMax"))
    if (not isinstance(rows,list) or len(rows)>8 or total is None or omitted is None
            or total != len(rows)+omitted or lo is None or hi is None or hi<lo):
        return None
    targets = []
    for i,row in enumerate(rows,1):
        if not isinstance(row,dict):
            return None
        ident = body_id(row.get("bodyId"))
        low, high = bounded_integer(row.get("dssGainMin")), bounded_integer(row.get("dssGainMax"))
        if ident is None or low is None or high is None or not 0<low<=high or type(row.get("rank")) is not int or row["rank"]!=i:
            return None
        distance=amount(row.get("distanceLs"))
        # Retain only the shared advisor's known reason vocabulary. Do not
        # manufacture reasons or turn missing distance into a measured value.
        reasons=row.get("reasons")
        allowed={"Potential first mapping","Terraformable","High-value body class",
                 "Near arrival star","Distance unconfirmed","Estimated DSS gain"}
        reasons=list(dict.fromkeys(x for x in reasons[:3] if isinstance(x,str) and x in allowed)) if isinstance(reasons,list) else []
        targets.append({"bodyId":ident,"name":label(row.get("name")),"planetClass":label(row.get("planetClass")),
                        "rank":i,"distanceLs":distance,
                        "distanceStatus":"journal_confirmed_from_arrival" if distance is not None and row.get("distanceStatus")=="journal_confirmed_from_arrival" else "unknown",
                        "dssGainMin":low,"dssGainMax":high,
                        "firstMappingCandidate":boolean(row.get("firstMappingCandidate")),
                        "reasons":reasons})
    if len({x["bodyId"] for x in targets})!=len(targets):
        return None
    shown_lo=sum(x["dssGainMin"] for x in targets)
    shown_hi=sum(x["dssGainMax"] for x in targets)
    # Complete lists must reconcile exactly. Truncated lists retain aggregate
    # estimates only when the unseen range could account for the remainder.
    if (lo<shown_lo or hi<shown_hi or hi-shown_hi<lo-shown_lo
            or not omitted and (lo!=shown_lo or hi!=shown_hi)
            or omitted and lo-shown_lo<omitted):
        return None
    unknown=bounded_integer(value.get("distanceUnknownCount"))
    if unknown is not None and unknown>total:
        return None
    return {"rankingBasis":value["rankingBasis"],"eligibleCount":total,
            "potentialGainMin":lo,"potentialGainMax":hi,
            "distanceUnknownCount":unknown,
            "unvaluedScans":bounded_integer(value.get("unvaluedScans")),
            "targets":targets,"targetsTruncated":omitted}


def biological_detail(value):
    """Only observed genus/species and sample progress, not habitat guesses."""
    if not isinstance(value,dict):
        return None
    rows = value.get("biologicalBodies")
    omitted = bounded_integer(value.get("biologicalBodiesTruncated"))
    if not isinstance(rows,list) or len(rows)>60 or omitted is None:
        return None
    result = {"biologicalBodies":[],"biologicalBodiesTruncated":omitted,
              "currentSystemCompletedEstimate":bounded_integer(value.get("currentSystemCompletedEstimate")),
              "currentSystemValuedCompletedCount":bounded_integer(value.get("currentSystemValuedCompletedCount")),
              "outstandingStatus":"not_reconciled_by_origin"}
    for row in rows:
        if not isinstance(row,dict) or body_id(row.get("bodyId")) is None:
            return None
        genera, species = row.get("confirmedGenuses"),row.get("sampledSpecies")
        if not isinstance(genera,list) or not isinstance(species,list) or len(genera)>64 or len(species)>2000:
            return None
        genus_rows = []
        for genus in genera[:8]:
            if isinstance(genus,dict) and label(genus.get("id")):
                genus_rows.append({"id":label(genus["id"]),"name":label(genus.get("name"))})
        samples = []
        for sample in species[:8]:
            if not isinstance(sample,dict) or not label(sample.get("speciesId")):
                continue
            n, complete = bounded_integer(sample.get("samples")),boolean(sample.get("completed"))
            if n is None or n>3 or complete is None or complete!=(n==3):
                continue
            base = bounded_integer(sample.get("estimatedBaseValue"))
            footfall = row.get("footfallStatus")
            bonus = bounded_integer(sample.get("firstLoggedBonusEstimate"))
            # First footfall can indicate a possible bonus, never guarantee it.
            if footfall!="first_footfall_indicated" or base is None or bonus!=4*base:
                bonus = None
            samples.append({"speciesId":label(sample["speciesId"]),"genus":label(sample.get("genus")),
                            "species":label(sample.get("species")),"samples":n,"completed":complete,
                            "estimatedBaseValue":base,"firstLoggedBonusEstimate":bonus})
        # Support repeated projection without losing the original truncation count.
        prior_g = bounded_integer(row.get("genusesTruncated",0))
        prior_s = bounded_integer(row.get("speciesTruncated",0))
        if prior_g is None or prior_s is None:
            return None
        result["biologicalBodies"].append({"bodyId":body_id(row["bodyId"]),"bodyName":label(row.get("bodyName")),
            "signals":bounded_integer(row.get("signals")),
            "footfallStatus":row.get("footfallStatus") if row.get("footfallStatus") in
                ("first_footfall_indicated","previous_footfall_recorded","unverified") else "unverified",
            "confirmedGenuses":genus_rows,"sampledSpecies":samples,
            "genusesTruncated":prior_g+len(genera)-len(genus_rows),
            "speciesTruncated":prior_s+len(species)-len(samples)})
    if len({x["bodyId"] for x in result["biologicalBodies"]})!=len(result["biologicalBodies"]):
        return None
    result["biologicalBodiesTruncated"]+=max(0,len(result["biologicalBodies"])-6)
    result["biologicalBodies"]=result["biologicalBodies"][:6]
    return result
