"""Standalone-only historical exploration view and bounded presentation."""
from datetime import datetime, timezone
import http.client

from hud_comparison import fetch_development, timestamp, mapping, label, MAX_AGE
from navigation_observation import address, ARRIVALS
from exploration_diagnostics import project_exploration
from expedition_session import project_session
from expedition_credits import project_credits


def unavailable(status):
    return {"status":status,"historicalOnly":True,"reportingEnabled":False,
            "commander":"","observedAt":None,"survey":None,"expedition":None,"credits":None}


def surveyor_view(value,now=None):
    now=now or datetime.now(timezone.utc)
    dev=mapping(value)
    if (type(dev.get("schemaVersion")) is not int or dev["schemaVersion"]!=1
            or dev.get("source")!="standalone-scout-development"
            or dev.get("historicalOnly") is not True or dev.get("liveGalaxyVerified") is not False
            or dev.get("reportingEnabled") is not False):
        return unavailable("invalid_contract")
    published=timestamp(dev.get("lastPublishedAt"))
    if published is None:
        return unavailable("no_publication")
    if not -2 <= (now-published).total_seconds() <= MAX_AGE:
        return unavailable("stale_publication")
    observed=timestamp(dev.get("observedAt"))
    if (dev.get("readerStatus")!="observed" or dev.get("recovering") is not False
            or dev.get("shutdownObserved") is not False or not label(dev.get("commander"))
            or observed is None or observed>now):
        return unavailable("reader_not_ready")
    survey=project_exploration(dev.get("explorationDiagnostics"))
    nav=mapping(mapping(dev.get("navigationObservation")).get("system"))
    detail=survey.get("systemDetail")
    arrival=timestamp(nav.get("observedAt"))
    if detail is not None and (address(nav.get("address"))!=detail["address"]
            or label(nav.get("name")).casefold()!=detail["name"].casefold()
            or label(dev.get("system")).casefold()!=detail["name"].casefold()
            or nav.get("source") not in ARRIVALS or nav.get("source")!=dev.get("systemSource")
            or arrival is None or arrival!=timestamp(dev.get("systemObservedAt"))
            or arrival>observed or timestamp(detail["lastObservedAt"])>observed):
        survey["systemDetail"]=None
    marker=project_session(dev.get("expeditionDevelopment"))
    credits=project_credits(dev.get("expeditionCredits")) if marker["status"] in ("active","ended") else project_credits(None)
    if marker["status"] in ("active","ended") and (timestamp(marker["startedAt"])>now or
            marker["endedAt"] is not None and timestamp(marker["endedAt"])>now):
        marker=project_session(None)
        credits=project_credits(None)
    return {**unavailable("historical_ready"),"commander":label(dev["commander"]),
            "observedAt":dev["observedAt"],"survey":survey,"expedition":marker,"credits":credits}


def fetch_surveyor(endpoint,token):
    try:
        return surveyor_view(fetch_development(endpoint,token))
    except (OSError,ValueError,http.client.HTTPException,RecursionError):
        return unavailable("connection_unavailable")


TABS = ("System","Mapping","Exobiology","Expedition")


def display(value):
    if value is None or value=="":
        return "Unknown"
    if type(value) is bool:
        return "Yes" if value else "No"
    if type(value) is int:
        return f"{value:,}"
    return str(value)


def presentation(view):
    """Independent, read-only rows for desktop or a future controller adapter."""
    data=mapping(view)
    tabs={key:[] for key in TABS}
    if data.get("status")!="historical_ready":
        return tabs
    survey=mapping(data.get("survey"))
    detail=mapping(survey.get("systemDetail"))
    totals=mapping(survey.get("totals"))
    def add(tab,name,value,note=""):
        tabs[tab].append((name,display(value),note))
    add("System","Commander",data.get("commander"),"Historical journal")
    add("System","Replay status",survey.get("status"),"Bounded recovery")
    add("System","Estimated unsold cartographics (Cr)",totals.get("estimatedUnsold"),"Not a sale quote")
    add("System","Bodies valued in replay",totals.get("estimateCoverage"))
    add("System","System",detail.get("name"),"Latest qualified historical system")
    if detail:
        for name,k in (("Reported bodies","reportedBodyCount"),("Known bodies","knownBodies"),
                       ("Scanned by you","personallyScannedBodies"),("Mapped by you","personallyMappedBodies"),
                       ("Potential first discoveries","potentialFirstBodies"),("FSS complete","fssComplete"),
                       ("System estimate (Cr)","currentSystemEstimate"),("Body rows omitted","bodyCountTruncated")):
            add("System",name,detail.get(k))
        for b in detail["bodies"]:
            status="Mapped" if b["personallyMapped"] else "Scanned" if b["personallyScanned"] else "Unconfirmed"
            add("System",b["name"] or "Body "+b["bodyId"],b["currentValue"],
                (b["planetClass"] or b["starType"] or "Unknown class")+" · "+status+" · Cr estimate")
    advisor=mapping(detail.get("mappingAdvisor"))
    add("Mapping","Eligible mapping targets",advisor.get("eligibleCount"))
    add("Mapping","Targets omitted",advisor.get("targetsTruncated"))
    for target in advisor.get("targets",[]):
        add("Mapping",f'#{target["rank"]} {target["name"]}',
            f'{target["dssGainMin"]:,}–{target["dssGainMax"]:,} Cr',
            (display(target["distanceLs"])+" ls from arrival" if target["distanceLs"] is not None else "Distance unknown")
            +(" · Potential first mapping" if target["firstMappingCandidate"] else ""))
    bio=mapping(detail.get("exobiology"))
    add("Exobiology","Completed base estimate (Cr)",bio.get("currentSystemCompletedEstimate"),"Not reconciled to sales")
    add("Exobiology","Bio bodies omitted",bio.get("biologicalBodiesTruncated"))
    for b in bio.get("biologicalBodies",[]):
        add("Exobiology",b["bodyName"] or "Body "+b["bodyId"],b["signals"],"Signals · "+b["footfallStatus"])
        for g in b["confirmedGenuses"]:
            add("Exobiology","Confirmed genus",g["name"] or g["id"])
        for sample in b["sampledSpecies"]:
            note=f'{sample["samples"]}/3 samples · Base estimate (Cr)'
            if sample["firstLoggedBonusEstimate"] is not None:
                note+=f' · Possible extra {sample["firstLoggedBonusEstimate"]:,} Cr'
            add("Exobiology",sample["species"] or sample["speciesId"],sample["estimatedBaseValue"],note)
        add("Exobiology","Genus / species rows omitted",f'{b["genusesTruncated"]} / {b["speciesTruncated"]}')
    marker,credits=mapping(data.get("expedition")),mapping(data.get("credits"))
    for name,k in (("Development session","status"),("Started","startedAt"),("Ended","endedAt")):
        add("Expedition",name,marker.get(k),"Local marker")
    add("Expedition","Candidate coverage",credits.get("status"),"Incomplete replay · EDMC remains authoritative")
    for name,k in (("Cartographic estimate (Cr)","estimate"),("Excluded estimates (Cr)","excludedEstimate"),
                   ("Counted scans","scanCount"),("Included previous scans","priorScanCount"),("Counted maps","mapCount"),
                   ("Current system estimate (Cr)","currentSystemEstimate"),("System excluded","currentSystemExcluded"),
                   ("Completed species","bioCompleted"),("Biological base (Cr)","bioBaseEstimate"),
                   ("Possible biological bonus (Cr)","bioPossibleBonus"),("Unvalued species","bioUnknownValues")):
        add("Expedition",name,credits.get(k))
    return tabs
