"""Pure, detached dashboard projection. No I/O, credentials, or authority.

A connected bridge is not proof that HUD/iPad is receiving it. A local
outbox count is not a remote receipt. Unknown evidence stays unknown.
"""
from datetime import datetime,timezone
import math

# MONGREL_GAME_CATALOG_START
DISPLAY_GAME_CATALOG = {'ship': {'adder': 'Adder',
          'alliancechallenger': 'Alliance Challenger',
          'alliancechieftain': 'Alliance Chieftain',
          'alliancecrusader': 'Alliance Crusader',
          'anaconda': 'Anaconda',
          'anacondamkii': 'Anaconda Mk II',
          'asp': 'Asp Explorer',
          'aspexplorer': 'Asp Explorer',
          'aspscout': 'Asp Scout',
          'belugaliner': 'Beluga Liner',
          'caspianexplorer': 'Caspian Explorer',
          'cobramkiii': 'Cobra Mk III',
          'cobramkiv': 'Cobra Mk IV',
          'cobramkv': 'Cobra Mk V',
          'copperhead': 'Copperhead',
          'corsair': 'Corsair',
          'cutter': 'Imperial Cutter',
          'diamondback': 'Diamondback Scout',
          'diamondbackexplorer': 'Diamondback Explorer',
          'diamondbackscout': 'Diamondback Scout',
          'diamondbackxl': 'Diamondback Explorer',
          'dolphin': 'Dolphin',
          'eagle': 'Eagle',
          'empirecourier': 'Imperial Courier',
          'empireeagle': 'Imperial Eagle',
          'empiretrader': 'Imperial Clipper',
          'federalassaultship': 'Federal Assault Ship',
          'federalcorvette': 'Federal Corvette',
          'federaldropship': 'Federal Dropship',
          'federalgunship': 'Federal Gunship',
          'federationcorvette': 'Federal Corvette',
          'federationdropship': 'Federal Dropship',
          'federationdropshipmkii': 'Federal Assault Ship',
          'federationgunship': 'Federal Gunship',
          'hauler': 'Hauler',
          'imperialclipper': 'Imperial Clipper',
          'imperialcourier': 'Imperial Courier',
          'imperialcutter': 'Imperial Cutter',
          'imperialeagle': 'Imperial Eagle',
          'independanttrader': 'Keelback',
          'keelback': 'Keelback',
          'kraitlight': 'Krait Phantom',
          'kraitmkii': 'Krait Mk II',
          'kraitphantom': 'Krait Phantom',
          'mamba': 'Mamba',
          'mandalay': 'Mandalay',
          'mediumsmuggler01': 'Copperhead',
          'orca': 'Orca',
          'pantherclippermkii': 'Panther Clipper Mk II',
          'panthermkii': 'Panther Clipper Mk II',
          'python': 'Python',
          'pythonmkii': 'Python Mk II',
          'pythonnx': 'Python Mk II',
          'sidewinder': 'Sidewinder',
          'type10defender': 'Type-10 Defender',
          'type6': 'Type-6 Transporter',
          'type6transporter': 'Type-6 Transporter',
          'type7': 'Type-7 Transporter',
          'type7transporter': 'Type-7 Transporter',
          'type8': 'Type-8 Transporter',
          'type8transporter': 'Type-8 Transporter',
          'type9': 'Type-9 Heavy',
          'type9heavy': 'Type-9 Heavy',
          'type9military': 'Type-10 Defender',
          'typex': 'Alliance Chieftain',
          'typex2': 'Alliance Crusader',
          'typex3': 'Alliance Challenger',
          'viper': 'Viper Mk III',
          'vipermkiii': 'Viper Mk III',
          'vipermkiv': 'Viper Mk IV',
          'vulture': 'Vulture'}}
def display_game_label(kind,value):
    # Only type/name fields at presentation boundaries; preserve custom text.
    import re
    if not isinstance(value,str) or not re.fullmatch(r"[ -~]+",value) or "<" in value or ">" in value:
        return value
    raw=value.strip().strip("$;")
    primary=kind=="design" and raw.lower().endswith(" (primary)")
    if primary:
        raw=raw[:-10]
    if kind in ("ship","commodity"):
        raw=re.sub(r"_name$","",raw,flags=re.I)
    result=DISPLAY_GAME_CATALOG.get(kind,{}).get(re.sub(r"[^a-z0-9]","",raw.lower()))
    return result+(" (Primary)" if primary else "") if result else value
# MONGREL_GAME_CATALOG_END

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

def timestamp(v):
    """Render only an explicit, timezone-qualified source timestamp."""
    if not isinstance(v,str) or len(v)>64:
        return None
    try:
        dt=datetime.fromisoformat(v.replace("Z","+00:00"))
        if dt.tzinfo is None or dt.utcoffset() is None:
            return None
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    except (ValueError,OverflowError):
        return None

FEED_RECOVERY={
    "not_started":"Wait for the initial squadron refresh.",
    "credential_missing":"Open Website identity & credentials to save a standalone token.",
    "credential_invalid":"Check or explicitly replace the unreadable saved standalone token.",
    "credential_unavailable":"Check access to the protected standalone credential; do not bypass credential protection.",
    "feed_identity_mismatch":"Verify the saved standalone token and matching commander.",
    "feed_timestamp_unverified":"Check Windows date/time and allow a new website refresh.",
    "feed_expired":"Wait for the next refresh; if it remains expired, check website identity.",
    "invalid_or_revoked":"Open Website identity & credentials and verify your standalone token.",
    "commander_mismatch":"Check that your website identity matches the current journal commander.",
    "owner_not_bound":"Use an owner-bound standalone Scout token.",
    "rate_limited":"Allow the existing paced refresh to retry; avoid repeated manual requests.",
    "tls_failed":"Check Windows date/time and network trust; do not bypass TLS.",
    "connection_unavailable":"Check network access; the next paced refresh can recover.",
    "website_unavailable":"Website unavailable; check connectivity and allow the paced refresh.",
}

def recovery_rows(services,*,fresh,current,bridge_open,feed,raven,review,observed,restore_pending):
    """Read-only recommendations; never re-arm, resend or change ownership."""
    rows={s["label"]:s for s in services}
    hints={}
    journal=rows["Journal"]["state"]
    hints["Journal"]=(
        "No action if Elite is closed; open the game in Live and allow Scout to read the journal." if journal in ("Waiting","Historical") else
        "Allow journal catch-up to finish; do not start reporting while recovering." if journal=="Catching up" else
        "Check the journal folder in Settings and whether Elite is running in Live." if journal=="Unavailable" else
        "Current session qualified; no action needed.")
    hud=rows["HUD bridge"]["state"]
    hints["HUD bridge"]=(
        "Saved connection is waiting for a qualified game session." if restore_pending and not bridge_open else
        "If HUD is wanted, close EDMC before choosing Connect HUD on this page." if hud=="Disconnected" else
        "Wait for qualified journal data; check Journal above if this persists." if hud=="Waiting" else
        "The Advanced HUD has confirmed receipt; check the HUD itself if overlays are missing." if hud=="Receiving" else
        "Start or reuse Advanced HUD and allow a few seconds for receipt confirmation. Older HUD versions may remain Serving.")
    website=rows["Website reporting"]["state"]
    hints["Website reporting"]=(
        "Stop and drain reporting before reviewing uncertain reports; verify receipts on the website. Do not resend them." if review is not None and review>0 else
        "This build cannot report; use a trusted reporting candidate only after the explicit handoff." if website=="Read-only build" else
        "Allow the ownership transition to finish." if website in ("Starting","Stopping") else
        "Allow the scheduled retry; check network access if delivery remains deferred. No manual resend." if website=="Retry scheduled" else
        "Wait for qualified journal and identity verification; no uploads until restored." if website=="Restoring" else
        "Check the Reporting page and the current journal; review any unresolved reports before a manual handoff." if website in ("Paused","Review") else
        "Optional: verify the standalone website identity and complete the explicit reporting handoff." if website=="Not started" else
        "Local writer is active; use website receipts to confirm delivery.")
    hints["Squadron feed"]=(
        "No action needed for this verified read-only snapshot." if feed.get("ok") is True else
        "Connect HUD and wait for a qualified journal session first." if not current or not bridge_open else
        FEED_RECOVERY.get(feed.get("error") if isinstance(feed.get("error"),str) else None,
                          "Check the saved standalone website identity and allow the next paced refresh."))
    rs=rows["Raven Colonial"]["state"]
    hints["Raven Colonial"]=(
        "If a local delivery is pending, allow Raven to verify it; review uncertain deliveries before changing writers." if rs=="Review" else
        "Check network access and request a Raven refresh in HUD if needed; cached progress is unverified." if rs=="Cached" else
        "Wait for the same current journal and HUD connection; no manual re-arm is needed while restoring." if rs=="Restoring" else
        "Allow the current Raven refresh to finish." if rs=="Refreshing" else
        "Allow Raven to confirm the displayed quantities. Reporting remains armed." if rs=="Armed" and (raven.get("reportError") or raven.get("deliveryPending")) else
        "Delivery reporting is off; review prior deliveries and start reporting to submit new ones." if rs=="Read-only" else
        "No action needed for local requirements; a writer being armed is not a server receipt." if rs=="Armed" else
        "Connect HUD, qualify the current journal and wait for project data.")
    sv=rows["Surveyor"]["state"]
    hints["Surveyor"]=(
        "Select Import and enable Surveyor to copy the existing EDMC ledger after closing EDMC." if sv=="Import required" else
        "Check the journal commander and folder; inspect the existing ledger before manually enabling Surveyor." if rows["Surveyor"]["tone"]=="warn" else
        "Persistent local ledger is active; no action needed." if sv=="Active" and current else
        "Waiting for the current journal; no action needed." if sv=="Restoring" else
        "Enable the local ledger from Exploration if you previously paused it.")
    hints["Scout Link"]=(
        "No reconnection needed; ship sharing resumes automatically when fresh main-ship telemetry is available." if rows["Scout Link"]["state"] in ("SRV standby","On-foot standby","Vehicle standby","Awaiting ship update") else
        "Owner ship snapshot was stored; freshness and route authority are checked separately." if rows["Scout Link"]["tone"]=="good" else
        "Optional owner feature: check the reporting handoff, ship-sharing opt-in and current loadout, fuel and cargo.")
    hints["Navigation"]="Use Route Director in HUD for explicit route actions; never assume an idle route is a connection failure."
    for s in services:
        s["recovery"]=hints[s["label"]]
        s["evidence"]="—"
    if feed.get("ok") is True:
        rows["Squadron feed"]["evidence"]=timestamp(feed.get("updatedAt")) or "—"
    if raven.get("connected") is True and not raven.get("offlineSnapshot") and not raven.get("stale"):
        rows["Raven Colonial"]["evidence"]=timestamp(raven.get("requirementsObservedAt")) or "—"
    if fresh and observed:
        rows["Journal"]["evidence"]=timestamp(observed.get("timestamp")) or "—"

def dashboard_bridge_view(state,receipt_confirmed):
    """Detach only evidence needed by both native and Command Deck dashboards."""
    from copy import deepcopy
    from hud_navigation import active_route
    state=mapping(state)
    out={k:deepcopy(state.get(k)) for k in ("colonization","siteFeedStatus","navigation","updatedAt")}
    route=active_route(mapping(state.get("siteFeed")).get("navigationRoute"))
    out["siteFeed"]={"navigationRoute":route} if route is not None else None
    out["hudReceiptConfirmed"]=receipt_confirmed is True
    return out


def project(snapshot,bridge,*,bridge_open=False,reporting_capable=False,age=None,reporting_action=None,restore_pending=False):
    snap=mapping(snapshot)
    state=mapping(bridge)
    observed=snap.get("status")=="observed" and snap.get("unread") is False
    fresh=type(age) in (int,float) and 0<=age<=5
    current=observed and fresh and snap.get("hudCompatibilityReady") is True
    catching_up=bool(fresh and bridge_open and state.get("journalCatchup") is True and snap.get("liveAppendCatchup") is True)
    gaps=mapping(state.get("connectionGaps"))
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
        # A durable deferred receipt is queued, not an uncertain write.
        # A sending receipt belongs to an in-flight task only while the
        # live capture owns the outbox; after an interruption it needs review.
        queued=("pending","retry","deferred")
        owned_sending=min(counts.get("sending",0),1) if runtime.get("deliveryInFlight") is True else 0
        pending=sum(counts.get(k,0) for k in queued)+owned_sending
        review=sum(v for k,v in counts.items() if k not in queued+("acknowledged","operator_confirmed_received","operator_abandoned"))-owned_sending
        ack=counts.get("acknowledged",0)
    if not fresh:
        journal=service("Journal","Waiting","muted","No recent reader result")
    elif catching_up:
        reason="Waiting for game timestamp" if snap.get("journalClock")=="waiting" else "Waiting for complete journal append"
        journal=service("Journal","Live catch-up","muted",reason+"; same session retained")
    elif snap.get("unread"):
        journal=service("Journal","Catching up","warn","Historical journal recovery")
    elif current:
        journal=service("Journal","Live observed","good","Current session qualified")
    elif observed:
        journal=service("Journal","Historical","muted","Waiting for fresh game activity")
    else:
        journal=service("Journal","Unavailable","warn",human(snap.get("status"),"Waiting for journal"))
    if bridge_open:
        received=state.get("hudReceiptConfirmed") is True
        hud=service("HUD bridge","Receiving" if received else "Serving" if state else "Waiting","good" if state else "warn",
                    "Advanced HUD recently confirmed state receipt; overlay rendering not verified" if received else
                    "Local state available; client receipt unverified" if state else "Waiting for qualified state")
    elif restore_pending:
        hud=service("HUD bridge","Restore pending","muted","Waiting for a qualified journal session")
    else:
        hud=service("HUD bridge","Disconnected","muted","Connect from Connections")
    if not reporting_capable:
        website=service("Website reporting","Read-only build","muted","Development channel cannot submit")
    elif reporting_action in ("start","stop"):
        website=service("Website reporting","Starting" if reporting_action=="start" else "Stopping","warn","Ownership transition in progress")
    elif runtime.get("reportingEnabled") is True and current:
        deferred=count(mapping(runtime.get("receipts")).get("deferred"))
        website=(service("Website reporting","Retry scheduled","muted",
                        "Reports retained locally; delivery retries automatically")
                 if deferred else service("Website reporting","Active","good","Qualified local writer; see receipts"))
    elif runtime:
        website=service("Website reporting","Activity paused" if runtime.get("marketReportingEnabled") else "Paused","warn",
            "Direct markets active; activity needs review" if runtime.get("marketReportingEnabled") else human(runtime.get("status"),"Review reporting"))
    elif snap.get("websiteRestorePending") is True:
        restore=snap.get("websiteRestoreStatus")
        if restore=="retry_scheduled":
            website=service("Website reporting","Retry scheduled","muted",
                            "Remembered connection waiting for website; no uploads started")
        elif restore=="checking":
            website=service("Website reporting","Restoring","muted","Verifying remembered website identity")
        elif restore=="review":
            website=service("Website reporting","Review","warn","Remembered connection could not be verified or safely claimed")
        else:
            website=service("Website reporting","Restoring","muted","Waiting for the same qualified journal.")
    elif snap.get("websiteRestoreStatus")=="review":
        website=service("Website reporting","Review","warn","Remembered reporting restore could not be completed safely")
    else:
        website=service("Website reporting","Not started","muted","Explicit handoff required")
    raven=mapping(state.get("colonization"))
    if raven.get("reportingEnabled") is True:
        detail=("Local writer armed; "+name(raven["reportError"]) if raven.get("reportError") else
                "Local writer armed; delivery syncing with Raven" if raven.get("deliveryPending") or raven.get("reportQueue") else
                "Local writer armed; server receipts separate")
        rs=service("Raven Colonial","Armed","warn" if raven.get("reportError") else "good",detail)
    elif raven.get("reportError"):
        rs=service("Raven Colonial","Review","warn",name(raven["reportError"]))
    elif snap.get("ravenGameRestore")=="waiting":
        rs=service("Raven Colonial","Restoring","muted","Previously armed; waiting for the same commander’s verified game restart.")
    elif snap.get("ravenGameRestore")=="review":
        rs=service("Raven Colonial","Review","warn","Game session changed without a verified safe reporting restart; review deliveries.")
    elif snap.get("ravenUpdateRestore")=="waiting":
        rs=service("Raven Colonial","Restoring","muted","Previously armed; waiting for the same qualified journal and bridge.")
    elif snap.get("ravenUpdateRestore") in ("expired","scope_changed","credential_changed","review","unavailable","storage_failed"):
        messages={"expired":"Reporting restoration expired before the journal qualified.",
            "scope_changed":"Restore skipped: commander or journal folder changed.",
            "credential_changed":"Restore skipped: saved delivery key changed or is unavailable.",
            "review":"Restoration needs delivery review; no reports replayed.",
            "unavailable":"Restore skipped: HUD bridge unavailable.",
            "storage_failed":"Could not protect the restore receipt; no automatic activation."}
        rs=service("Raven Colonial","Review","warn",messages[snap["ravenUpdateRestore"]])
    elif raven.get("offlineSnapshot") or raven.get("stale"):
        rs=service("Raven Colonial","Cached","warn","Offline or stale project data")
    elif raven.get("connected"):
        rs=service("Raven Colonial","Read-only","muted",
                   "Local delivery estimate; reporting disabled" if raven.get("deliveryPending") else
                   "No armed writer carried over by this update; project requirements available" if snap.get("ravenUpdateRestore")=="not_carried" else "Project requirements available; delivery reporting off")
    elif raven.get("refreshing"):
        rs=service("Raven Colonial","Refreshing","muted","Retrieving project requirements")
    else:
        rs=service("Raven Colonial","Waiting","muted","No current Raven project connection")
    feed=mapping(state.get("siteFeedStatus"))
    feed_error=feed.get("error")
    if feed.get("ok") is True:
        fs=service("Squadron feed","Available","good","Verified read-only snapshot")
    elif feed.get("refreshing") is True and feed_error in (None,"","not_started","feed_expired"):
        fs=service("Squadron feed","Refreshing","muted","Checking website identity and retrieving snapshot")
    elif feed_error=="credential_missing":
        fs=service("Squadron feed","Not configured","muted","No saved standalone website token")
    elif feed_error in ("credential_invalid","credential_unavailable","invalid_or_revoked","owner_not_bound","commander_mismatch","feed_identity_mismatch"):
        fs=service("Squadron feed","Review","warn",human(feed_error))
    else:
        fs=service("Squadron feed","Unavailable","muted",human(feed_error,"No current feed"))
    survey=mapping(snap.get("persistentSurveyor")) if fresh else {}
    sv=survey.get("status")
    ss=service("Surveyor","Active","good","Persistent local exploration ledger") if sv=="active" and current else service("Surveyor","Waiting" if sv=="active" else human(sv,"Not enabled"),"warn" if sv in ("ledger_unavailable","journal_scope_changed","journal_coverage_unverified") else "muted","No qualified live ledger" if sv!="active" or not current else "Persistent ledger")
    if sv=="current_system_unavailable" and current:
        ss=service("Surveyor","Active","good","Recording live exploration; current system data will populate as observed.")
    if snap.get("surveyorRestorePending") is True and sv!="active":
        ss=service("Surveyor","Restoring","muted","Starting automatically when the current journal is qualified.")
    elif sv!="active" and snap.get("surveyorStartupIssue")=="import_required":
        ss=service("Surveyor","Import required","warn","Existing EDMC ledger found. Confirm import in Exploration.")
    elif sv!="active" and snap.get("surveyorStartupIssue") in ("handoff_unavailable","scope_changed"):
        ss=service("Surveyor","Review","warn","Check the original ledger and current journal before enabling.")
    telemetry=mapping(runtime.get("shipTelemetry"))
    from ship_link import WAIT_REASONS
    reason=telemetry.get("waitingReason")
    status=telemetry.get("status")
    detail=(WAIT_REASONS.get(reason) if isinstance(reason,str) and status=="waiting_for_current_ship" else None)
    ts=service("Scout Link",human(status,"Disabled"),"good" if status=="stored" and current else "muted",detail or "Owner ship telemetry; status is last observed")
    # Sharing permission, vehicle mode and the outcome of the last actual
    # website transmission are separate facts. Standby does not assert a
    # fresh remote ship snapshot or an available navigation solution.
    context=telemetry.get("vehicleContext")
    context_labels={"srv":"SRV standby","on_foot":"On-foot standby","other_vehicle":"Vehicle standby"}
    if telemetry.get("enabled") is True and telemetry.get("active") is False:
        ts=service("Scout Link","Paused","muted","Ship sharing is enabled but the current reporting owner is not active.")
    elif current and telemetry.get("enabled") is True and telemetry.get("active") is True:
        suffix=" Last ship upload needs review." if status in ("telemetry_unavailable","invalid_receipt","invalid_snapshot") else ""
        if isinstance(context,str) and context in context_labels:
            ts=service("Scout Link",context_labels[context],"muted",WAIT_REASONS[context]+" Resumes automatically."+suffix)
        elif telemetry.get("resumePending") is True or status=="waiting_for_current_ship":
            ts=service("Scout Link","Awaiting ship update","muted",
                       (detail or "Sharing enabled; waiting for fresh main-ship readings.")+suffix)
    if snap.get("scoutLinkRestorePending") is True and not telemetry:
        ts=service("Scout Link","Restoring","muted","Remembered owner ship sharing; waiting for reporting.")
    from hud_navigation import route_navigation_verified
    raw_nav=mapping(state.get("navigation"))
    route=mapping(mapping(state.get("siteFeed")).get("navigationRoute"))
    verified=route_navigation_verified(state)
    nav=raw_nav if verified else {}
    unverified=bool(not verified and (route or raw_nav.get("routeId") or raw_nav.get("active") or raw_nav.get("completed")))
    ns=service("Navigation","Active" if nav.get("active") else "Complete" if nav.get("completed") else "Unverified" if unverified else "Idle","good" if nav.get("active") else "muted",name(nav.get("nextSystem"),"Saved plan; no verified next waypoint" if unverified else "No verified next waypoint"))
    if catching_up:
        # Status is transport/ownership continuity, not live data. Do not
        # imply verification or permission to send during an unread journal.
        hud=service("HUD bridge","Connected · data paused","muted","Local bridge remains open; waiting for complete state")
        fs=service("Squadron feed","Refresh paused","muted","Read cache retained; no live feed published until catch-up")
        if runtime.get("reportingEnabled") is True:
            website=service("Website reporting","Journal catch-up","muted","Reporting ownership retained; new journal reports paused")
        if sv in ("active","catching_up","current_system_unavailable"):
            ss=service("Surveyor","Journal catch-up","muted","Local ledger retained; live observations paused")
        if telemetry.get("enabled") is True:
            ts=service("Scout Link","Journal catch-up","muted","Ship sharing remains enabled; live update paused")
    if all(type(gaps.get(k)) is int for k in ("qualified","unavailable","recovered")) and any(gaps.values()):
        hud["detail"]+=f' · This session: {gaps["qualified"]} short gaps, {gaps["recovered"]} recovered, {gaps["unavailable"]} hard losses'
    services=[journal,hud,website,rs,fs,ss,ts,ns]
    recovery_rows(services,fresh=fresh,current=current,bridge_open=bridge_open,feed=feed,raven=raven,review=review,observed=obs,restore_pending=restore_pending)
    if catching_up:
        journal["recovery"]="Wait for the remaining append; no reconnection required."
        hud["recovery"]="The local HUD bridge is still open; live data resumes automatically."
        fs["recovery"]="Existing read cache is retained; no manual refresh required."
    if telemetry.get("enabled") is True:
        ts["evidence"]=timestamp(telemetry.get("lastStoredAt")) or "—"
    if not fresh:
        health=("WAITING FOR JOURNAL","muted")
    elif (review is not None and review>0) or any(s["tone"]=="warn" for s in (website,rs,ss)):
        health=("ATTENTION REQUIRED","warn")
    elif current:
        health=("SESSION OBSERVED","good")
    else:
        health=("STANDBY","muted")
    mining=mapping(snap.get("miningSession")) if current else {}
    exploration=mapping(survey.get("data")) if current and sv=="active" else {}
    return {"commander":name(obs.get("commander"),"Commander not observed"),"ship":name(ship.get("ShipName") or display_game_label("ship",ship.get("type") or obs.get("ship"))),
        "system":name(obs.get("system")),"health":health,"services":services,
        "pending":metric(pending),"review":metric(review),"acknowledged":metric(ack),
        "age":metric(int(age)," s") if fresh else "—",
        "cargo":metric(cargo.get("count")," t"),"capacity":metric(ship.get("CargoCapacity")," t"),
        "event":name(obs.get("last_event"),"No recent observation"),"eventTime":name(obs.get("timestamp")),
        "mining":[human(mining.get("status"),"Waiting"),metric(mining.get("refinedTons")," t"),metric(mining.get("refinedPerHour")," t/h"),metric(mining.get("outputValue")," Cr")],
        "exploration":[human(sv,"Not enabled"),metric(exploration.get("knownBodies")),metric(exploration.get("personallyMappedBodies")),metric(exploration.get("confirmedSalesLifetime")," Cr")],
        "navigation":[name(nav.get("destination")),name(nav.get("nextSystem")),metric(nav.get("remainingTargets")),human(nav.get("completionStatus"),"No completion receipt")],
        "reportDetail":name(runtime.get("marketMessage"),"Local outbox totals, not current session rewards" if counts is not None else "Local outbox not yet available")}
