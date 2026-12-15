"""Pure, detached dashboard projection. No I/O, credentials, or authority.

A connected bridge is not proof that HUD/iPad is receiving it. A local
outbox count is not a remote receipt. Unknown evidence stays unknown.
"""
from datetime import datetime,timezone
import math

def mapping(v):
    return v if isinstance(v,dict) else {}

def name(v,default="—"):
    return v[:180] if isinstance(v,str) and v else default

def human(v,default="Unavailable"):
    return name(v,default).replace("_"," ").capitalize()

def count(v):
    return v if type(v) is int and v>=0 else None

def metric(v,suffix=""):
    if type(v) in (int,float) and math.isfinite(v) and v>=0:
        return f"{v:,.1f}".removesuffix(".0")+suffix
    return "—"

def service(label,state,tone,detail):
    return {"label":label,"state":state,"tone":tone,"detail":detail}

def project(snapshot,bridge,*,bridge_open=False,reporting_capable=False,age=None,reporting_action=None):
    snap=mapping(snapshot)
    state=mapping(bridge)
    observed=snap.get("status")=="observed" and snap.get("unread") is False
    fresh=type(age) in (int,float) and 0<=age<=5
    current=observed and fresh and snap.get("hudCompatibilityReady") is True
    obs=mapping(snap.get("observation")) if observed and fresh else {}
    inv=mapping(snap.get("inventory")) if observed and fresh else {}
    ship=mapping(inv.get("ship"))
    cargo=mapping(inv.get("cargo"))
    if not current:
        state={}
    runtime=mapping(snap.get("reportingRuntime")) if fresh else {}
    outbox=mapping(snap.get("dashboardOutbox")) if fresh else {}
    states=runtime.get("outboxStates") if runtime else outbox.get("states") if outbox.get("status") in ("clear","review_required","not_created") else None
    counts=states if isinstance(states,dict) and all(count(v) is not None for v in states.values()) else None
    if not fresh or not isinstance(counts,dict):
        pending=review=ack=None
    else:
        pending=sum(counts.get(k,0) for k in ("pending","retry"))
        review=sum(v for k,v in counts.items() if k not in ("pending","retry","acknowledged","operator_confirmed_received","operator_abandoned"))
        ack=counts.get("acknowledged",0)
    if not fresh:
        journal=service("Journal","Waiting","muted","No recent reader result")
    elif snap.get("unread"):
        journal=service("Journal","Catching up","warn","Historical journal recovery")
    elif current:
        journal=service("Journal","Live observed","good","Current session qualified")
    elif observed:
        journal=service("Journal","Historical","muted","Waiting for fresh game activity")
    else:
        journal=service("Journal","Unavailable","warn",human(snap.get("status"),"Waiting for journal"))
    if bridge_open:
        hud=service("HUD bridge","Serving" if state else "Waiting","good" if state else "warn",
                    "Local state available; client receipt unverified" if state else "Waiting for qualified state")
    else:
        hud=service("HUD bridge","Disconnected","muted","Connect from Operations")
    if not reporting_capable:
        website=service("Website reporting","Read-only build","muted","Development channel cannot submit")
    elif reporting_action in ("start","stop"):
        website=service("Website reporting","Starting" if reporting_action=="start" else "Stopping","warn","Ownership transition in progress")
    elif runtime.get("reportingEnabled") is True and current:
        website=service("Website reporting","Active","good","Qualified local writer; see receipts")
    elif runtime:
        website=service("Website reporting","Paused","warn",human(runtime.get("status"),"Review reporting"))
    else:
        website=service("Website reporting","Not started","muted","Explicit handoff required")
    raven=mapping(state.get("colonization"))
    if raven.get("reportError"):
        rs=service("Raven Colonial","Review","warn",name(raven["reportError"]))
    elif raven.get("reportingEnabled") is True:
        rs=service("Raven Colonial","Armed","good","Local writer armed; server receipts separate")
    elif raven.get("offlineSnapshot") or raven.get("stale"):
        rs=service("Raven Colonial","Cached","warn","Offline or stale project data")
    elif raven.get("connected"):
        rs=service("Raven Colonial","Read-only","good","Project requirements available")
    elif raven.get("refreshing"):
        rs=service("Raven Colonial","Refreshing","muted","Retrieving project requirements")
    else:
        rs=service("Raven Colonial","Waiting","muted","No current Raven project connection")
    feed=mapping(state.get("siteFeedStatus"))
    fs=service("Squadron feed","Available","good","Verified read-only snapshot") if feed.get("ok") is True else service("Squadron feed","Unavailable","muted",human(feed.get("error"),"No current feed"))
    survey=mapping(snap.get("persistentSurveyor")) if fresh else {}
    sv=survey.get("status")
    ss=service("Surveyor","Active","good","Persistent local exploration ledger") if sv=="active" and current else service("Surveyor",human(sv,"Not enabled"),"warn" if sv in ("ledger_unavailable","journal_scope_changed","journal_coverage_unverified") else "muted","No qualified live ledger" if sv!="active" or not current else "Persistent ledger")
    telemetry=mapping(runtime.get("shipTelemetry"))
    ts=service("Scout Link",human(telemetry.get("status"),"Disabled"),"good" if telemetry.get("status")=="stored" and current else "muted","Owner ship telemetry; status is last observed")
    nav=mapping(state.get("navigation"))
    ns=service("Navigation","Active" if nav.get("active") else "Complete" if nav.get("completed") else "Idle","good" if nav.get("active") else "muted",name(nav.get("nextSystem"),"No verified next waypoint"))
    services=[journal,hud,website,rs,fs,ss,ts,ns]
    if not fresh:
        health=("WAITING FOR JOURNAL","muted")
    elif (review is not None and review>0) or any(s["tone"]=="warn" for s in (website,rs)):
        health=("ATTENTION REQUIRED","warn")
    elif current:
        health=("SESSION OBSERVED","good")
    else:
        health=("STANDBY","muted")
    mining=mapping(snap.get("miningSession")) if current else {}
    exploration=mapping(survey.get("data")) if current and sv=="active" else {}
    return {"commander":name(obs.get("commander"),"Commander not observed"),"ship":name(ship.get("ShipName") or ship.get("type") or obs.get("ship")),
        "system":name(obs.get("system")),"health":health,"services":services,
        "pending":metric(pending),"review":metric(review),"acknowledged":metric(ack),
        "age":metric(int(age)," s") if fresh else "—",
        "cargo":metric(cargo.get("count")," t"),"capacity":metric(ship.get("CargoCapacity")," t"),
        "event":name(obs.get("last_event"),"No recent observation"),"eventTime":name(obs.get("timestamp")),
        "mining":[human(mining.get("status"),"Waiting"),metric(mining.get("refinedTons")," t"),metric(mining.get("refinedPerHour")," t/h"),metric(mining.get("outputValue")," Cr")],
        "exploration":[human(sv,"Not enabled"),metric(exploration.get("knownBodies")),metric(exploration.get("personallyMappedBodies")),metric(exploration.get("confirmedSalesLifetime")," Cr")],
        "navigation":[name(nav.get("destination")),name(nav.get("nextSystem")),metric(nav.get("remainingTargets")),human(nav.get("completionStatus"),"No completion receipt")],
        "reportDetail":("Local outbox totals, not current session rewards" if counts is not None else "Local outbox not yet available")}
