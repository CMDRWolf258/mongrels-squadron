"""Versioned, display-only contract for the local Command Deck preview."""
import json
import math
from operations_view import project
from app_support import APP_VERSION,build_label

MAX_FRAME=65536
SCHEMA=1

def label(value):
    return value[:180] if isinstance(value,str) else "—"

def numeric(value):
    return value if type(value) in (int,float) and math.isfinite(value) and 0<=value<=1e9 else None

def mapping(value):
    return value if isinstance(value,dict) else {}

def ledger_number(value):
    return value if type(value) is int and abs(value)<=10**15 else None

def activity_view(snapshot,fresh):
    history=mapping(mapping(snapshot).get("commanderActivity")) if fresh else {}
    sessions=history.get("sessions")
    if not isinstance(sessions,list):
        return []
    result=[]
    # Bounded display data; never pass raw journal records or ledger objects.
    for session in sessions[:3]:
        if not isinstance(session,dict):
            continue
        rows=session.get("rows")
        if not isinstance(rows,list):
            continue
        totals=mapping(session.get("totals"))
        categories=("Missions","Trade","Combat","Exploration","Colonization","Mining","Exobiology")
        items=[]
        for row in reversed(rows[-15:]):
            if not isinstance(row,dict) or row.get("category") not in categories:
                continue
            value=row.get("value")
            items.append({**{k:label(row.get(k))[:48] for k in ("time","category","event","system","station","status","unit")},
                          "value":value if type(value) is int and abs(value)<=10**15 else None})
        result.append({"session":label(session.get("session")),"closed":session.get("closed") is True,
                       "retained":len(rows),"omitted":numeric(session.get("omitted")) or 0,
                       "totals":{k:{name:ledger_number(mapping(totals.get(k)).get(name)) for name in ("count","qualifiedValue")} for k in categories},
                       "rows":items})
    # Keep worst-case escaped Unicode within the frame budget as well.
    while len(json.dumps(result,ensure_ascii=True).encode("ascii"))>24000:
        session=next((s for s in reversed(result) if s["rows"]),None)
        if session is None:
            break
        session["rows"].pop()
    return result

def local_ship_projection(snapshot):
    """Pure display projection, not an active HUD bridge or a route authority."""
    from hud_observation import ship_display
    inv=mapping(mapping(snapshot).get("inventory"))
    raw=mapping(inv.get("ship"))
    capacity=mapping(raw.get("FuelCapacity"))
    ship={"shipId":raw.get("shipId"),"cargoCapacity":raw.get("CargoCapacity"),
          "unladenMass":raw.get("UnladenMass"),"maxJumpRange":raw.get("MaxJumpRange"),
          "fuelCapacity":capacity.get("Main"),"fuelReserveCapacity":capacity.get("Reserve")}
    cargo=mapping(inv.get("cargo"))
    manifest={"used":cargo.get("count"),"updatedAt":cargo.get("timestamp")} if cargo and not inv.get("cargoAwaitingSidecar") else None
    return ship,ship_display(snapshot,ship,manifest)

def frame(snapshot,bridge,*,age,bridge_open=False,reporting_capable=False,reporting_action=None,restore_pending=False,preferences=None,connections=None,controls=None,updates=None,hud_desktop=None,expedition_journal=None,engineering=None,logistics=None):
    view=project(snapshot,bridge,age=age,bridge_open=bridge_open,reporting_capable=reporting_capable,
                 reporting_action=reporting_action,restore_pending=restore_pending)
    current=(type(age) in (int,float) and 0<=age<=5 and mapping(snapshot).get("status")=="observed"
             and mapping(snapshot).get("unread") is False and mapping(snapshot).get("hudCompatibilityReady") is True)
    display=mapping(mapping(bridge).get("shipDisplay")) if current else {}
    ship=mapping(mapping(bridge).get("ship")) if display else {}
    # The Command Deck labels its instruments with the active vehicle.
    # Durable mothership readings belong only in the explicitly labeled HUD.
    if current and (display.get("retainedShip") is not None or display.get("assumedMothership") is True or
                    display.get("lastObserved") is True or not bridge_open and not display):
        ship,display=local_ship_projection(snapshot)
        display=mapping(display)
    fields={key:numeric(display.get(key)) for key in ("fuelMain","fuelReserve","cargo","currentMass","currentJumpRange")}
    fields["fuelCapacity"]=numeric(ship.get("fuelCapacity"))
    fields["fuelReserveCapacity"]=numeric(ship.get("fuelReserveCapacity"))
    fields["cargoCapacity"]=numeric(ship.get("cargoCapacity"))
    fields["cargoPartial"]=display.get("cargoPartial") is True if fields["cargo"] is not None else None
    fields["maxJumpRange"]=numeric(ship.get("maxJumpRange"))
    pips=display.get("pips")
    fields["pips"]=[numeric(x) for x in pips] if isinstance(pips,list) and len(pips)==3 and all(numeric(x) is not None and x<=4 and (2*x)%1==0 for x in pips) else None
    fields["shieldsUp"]=display.get("shieldsUp") if type(display.get("shieldsUp")) is bool else None
    prefs=mapping(preferences)
    settings={k:prefs[k] for k in ("closeToTray","launchMinimized","startWithWindows","startupAvailable","trayAvailable","animations","compact","primaryDeck","launchAdvancedHud","hudStartupAvailable") if type(prefs.get(k)) is bool}
    if prefs.get("theme") in ("imperial","arctic"):
        settings["theme"]=prefs["theme"]
    result=mapping(prefs.get("result"))
    if type(result.get("sequence")) is int and result["sequence"]>=0 and type(result.get("ok")) is bool:
        settings["result"]={"sequence":result["sequence"],"key":label(result.get("key")),"ok":result["ok"],"message":label(result.get("message"))}
    setup=mapping(connections)
    connection_state={k:setup[k] for k in ("hudConnected","hudRestoring","websiteSaved","ravenSaved") if type(setup.get(k)) is bool}
    inara=mapping(setup.get("inara"))
    if type(inara.get("available")) is bool and type(inara.get("enabled")) is bool:
        connection_state["inara"]={k:inara[k] for k in ("available","enabled")}
        connection_state["inara"].update(status=label(inara.get("status")),lastSuccess=label(inara.get("lastSuccess")),
            **{k:inara[k] for k in ("sent","pending","preview","dropped","warnings") if type(inara.get(k)) is int and 0<=inara[k]<=10**9})
    public=mapping(setup.get("eddn"))
    if type(public.get("available")) is bool and type(public.get("enabled")) is bool:
        connection_state["eddn"]={k:public[k] for k in ("available","enabled")}
        connection_state["eddn"]["extra"]=public["enabled"] and public.get("extra") is True
        connection_state["eddn"]["codex"]=public["enabled"] and public.get("codex") is True
        if connection_state["eddn"]["codex"]:
            connection_state["eddn"].update({k:label(public.get(k)) for k in ("codexStatus","codexObserved")})
        if public["enabled"]:
            for panel in ("market","shipyard","outfitting"):
                if public.get(panel+"Status"):
                    connection_state["eddn"].update({k:label(public.get(k)) for k in
                        (panel+"Status",panel+"Station",panel+"Observed")})
        connection_state["eddn"].update(status=label(public.get("status")),lastSuccess=label(public.get("lastSuccess")),
            **{k:public[k] for k in ("sent","pending","dropped") if type(public.get(k)) is int and 0<=public[k]<=10**9})
    from hud_application import STATUS_MESSAGES
    hud_application=setup.get("hudApplication")
    if isinstance(hud_application,str) and hud_application in STATUS_MESSAGES:
        connection_state["hudApplication"]=hud_application
        connection_state["hudApplicationMessage"]=STATUS_MESSAGES[hud_application]
    if setup.get("hudApplicationChannel") in ("advanced","stable"):
        connection_state["hudApplicationChannel"]=setup["hudApplicationChannel"]
    from command_deck_credentials import MESSAGES,FEED_MESSAGES,bounded_feed
    status=setup.get("websiteStatus")
    if isinstance(status,str) and status in MESSAGES:
        connection_state.update(websiteStatus=status,websiteMessage=MESSAGES[status],
            websiteVerified=status=="commander_matched" and setup.get("websiteVerified") is True,
            busy=setup.get("busy") is True)
        seq=setup.get("sequence")
        if type(seq) is int and 0<=seq<=10**9:
            connection_state["sequence"]=seq
    feed_status=setup.get("feedStatus")
    if isinstance(feed_status,str) and feed_status in FEED_MESSAGES:
        connection_state.update(feedStatus=feed_status,feedMessage=FEED_MESSAGES[feed_status])
        source=mapping(setup.get("feed"))
        sections=source.get("sections")
        if feed_status=="feed_ready" and connection_state.get("websiteVerified") is True and isinstance(sections,list) and len(sections)==5:
            rows={s["name"]:s for s in sections if isinstance(s,dict) and isinstance(s.get("name"),str)}
            # Apply the same explicit bounded field projection at the renderer boundary.
            feed=bounded_feed({"status":"feed_ready","scope":"website_snapshot_not_live_game",
                "generatedAt":source.get("generatedAt"),"missionCoverage":{"contextSystem":rows.get("Mission Control",{}).get("contextSystem")},"tabs":{k:v.get("rows") for k,v in rows.items()},
                "counts":{k:v.get("count") for k,v in rows.items()},"omitted":{k:v.get("omitted") for k,v in rows.items()}})
            if feed is not None:
                connection_state["feed"]=feed
            else:
                connection_state.update(feedStatus="expired",feedMessage=FEED_MESSAGES["expired"])
    fresh=type(age) in (int,float) and 0<=age<=5 and mapping(snapshot).get("status")=="observed" and mapping(snapshot).get("unread") is False
    from navigation_observation import project_navigation
    from community_links import project as project_community_links
    observed=project_navigation(mapping(snapshot).get("navigationObservation")) if current else {}
    system=mapping(observed.get("system"))
    target=mapping(observed.get("target"))
    location={"name":label(system.get("name")),"coordinates":system.get("coordinates"),
              "target":label(target.get("name")),"starClass":label(target.get("starClass")),
              "remainingJumps":target.get("remainingJumps")}
    control_state={key:controls[key] for key in ("surveyorActive","surveyorBusy","surveyorAvailable","surveyorRestoring","surveyorImportRequired","websiteOwned","websiteBusy","websiteCapable","websiteRestoring","scoutLinkEnabled","scoutLinkAvailable","ravenOwned","ravenCapable") if type(mapping(controls).get(key)) is bool}
    update=mapping(updates)
    update_state={}
    if update.get("phase") in ("idle","unavailable","checking","current","offered","downloading","ready","draining",
                               "installing","check_failed","download_failed"):
        update_state={"phase":update["phase"],"message":label(update.get("message")),
                      "revision":update["revision"] if type(update.get("revision")) is int and 0<=update["revision"]<=10**9 else 0,
                      "canCheck":update.get("canCheck") is True,"canInstall":update.get("canInstall") is True,
                      "installLabel":"Install and restart" if update.get("installLabel")=="Install and restart" else "Update and restart"}
        percent=update.get("downloadPercent")
        if update["phase"]=="downloading" and type(percent) is int and 0<=percent<=100:
            update_state["downloadPercent"]=percent
    from hud_desktop import deck_view
    # Explicit field allowlist. Never forward raw events, credentials, writer
    # authority, arbitrary URLs, local paths, or serialized backend objects.
    from expedition_journal import project as project_journal,scoped_commander
    from mining_history import project as project_mining_history,project_live as project_mining_live,empty as empty_mining_history
    mining_scope=fresh and scoped_commander(snapshot,0,age) is not None
    from route_recovery import briefing_projection,tactical_projection
    nav_scope=current and mining_scope and mapping(mapping(snapshot).get("observation")).get("shutdown_observed") is not True
    briefing=briefing_projection(mapping(snapshot).get("flightBriefing") if nav_scope else None,
        system,mapping(mapping(snapshot).get("observation")).get("timestamp"))
    tactical=tactical_projection(mapping(snapshot).get("navigationMap") if nav_scope else None,
        system,briefing,mapping(mapping(snapshot).get("observation")).get("timestamp"))
    if nav_scope and tactical["status"]!="unavailable":
        from map_browser import project as project_map_browser
        tactical["browser"]=project_map_browser(mapping(mapping(snapshot).get("navigationMap")).get("browser"),
            mapping(mapping(snapshot).get("observation")).get("timestamp"))
        from map_intelligence import project as project_map_intelligence
        tactical["intelligence"]=project_map_intelligence(mapping(snapshot).get("navigationMap"),
            tactical,system,mapping(snapshot).get("hudObservation"),mapping(mapping(snapshot).get("observation")).get("timestamp"))
    result={"schema":SCHEMA,"mode":"read-only-preview","build":label(APP_VERSION+" · "+build_label()),
            "commander":label(view["commander"]),"ship":label(view["ship"]),"system":label(view["system"]),
            "health":label(view["health"][0]),"tone":label(view["health"][1]),
            "event":label(view["event"]),"eventTime":label(view["eventTime"]),
            "services":[{k:label(s[k]) for k in ("label","state","tone","detail","recovery","evidence")} for s in view["services"]],
            "queue":{key:label(view[key]) for key in ("pending","review","acknowledged")},"reportDetail":label(view["reportDetail"]),
            "telemetry":fields,"settings":settings,"connections":connection_state,"updates":update_state,"hudManagement":deck_view(hud_desktop),
            "activity":activity_view(snapshot,fresh),"location":location,"communityLinks":project_community_links(snapshot,age),"controls":control_state,
            "navigation":[label(x) for x in view["navigation"]],
            "flightBriefing":briefing,"navigationMap":tactical,
            "mining":[label(x) for x in view["mining"]],
            "miningHistory":project_mining_history(mapping(snapshot).get("miningHistory") if mining_scope else None),
            "miningLive":project_mining_live(mapping(snapshot).get("miningSession") if mining_scope else None),
            "exploration":[label(x) for x in view["exploration"]],
            "expeditionJournal":project_journal(expedition_journal if fresh else None)}
    if isinstance(engineering,dict):
        result["engineering"]=engineering if fresh else {"status":"waiting"}
    # Preserve the qualified journal page and frame budget. Trim only display
    # activity rows if the two independent views would exceed the wire cap.
    if "engineering" in result or result["expeditionJournal"]["status"]=="ready" or result["miningHistory"]["status"] in ("ready","storage_warning") or result["flightBriefing"]["plan"] is not None or result["navigationMap"]["status"]!="unavailable":
        while len(json.dumps(result,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii"))>MAX_FRAME:
            # The map is optional. Shed its geometry before displacing any
            # existing qualified records or briefing.
            if result["navigationMap"].get("intelligence"):
                result["navigationMap"]["intelligence"].pop()
                continue
            browser=result["navigationMap"].get("browser")
            if isinstance(browser,dict) and isinstance(browser.get("squad"),dict) and browser["squad"].get("status")=="ready":
                from squad_bookmark_map import empty as squad_empty
                browser["squad"]=squad_empty("frame_limit")
                continue
            if isinstance(browser,dict) and isinstance(browser.get("personal"),dict) and browser["personal"].get("status")=="ready":
                from personal_bookmark_map import unavailable as personal_unavailable
                browser["personal"]=personal_unavailable("frame_limit")
                continue
            if isinstance(browser,dict) and browser["rows"]:
                browser["rows"].pop()
                browser["more"]=True
                continue
            if result["navigationMap"].get("overview") is not None:
                result["navigationMap"]["overview"]=None
                continue
            if result["navigationMap"]["status"]!="unavailable":
                result["navigationMap"]=tactical_projection(None,{},None,None)
                continue
            # Comparisons are optional; never displace the recorded history
            # page or other qualified activity to carry a ranking.
            if result["miningHistory"].get("insights") is not None:
                result["miningHistory"]["insights"]=None
                continue
            session=next((s for s in reversed(result["activity"]) if s["rows"]),None)
            if session is not None:
                session["rows"].pop()
                session["omitted"]+=1
            elif result["expeditionJournal"]["status"]=="ready":
                result["expeditionJournal"]={"status":"unavailable","revision":result["expeditionJournal"]["revision"]}
            elif result["flightBriefing"]["plan"] is not None:
                result["flightBriefing"]={"status":"unavailable","plan":None}
            elif result["miningHistory"]["status"] in ("ready","storage_warning"):
                result["miningHistory"]=empty_mining_history()
            elif "engineering" in result and result["engineering"].get("status")=="ready":
                result["engineering"]={"status":"frame_limit"}
            else:break
    if isinstance(logistics,dict):
        # Logistics is a local session-only workspace with a strictly bounded
        # parser. If independent views exhaust the existing frame budget, do
        # not discard or change unrelated activity, navigation or journal data.
        projection=logistics if fresh else {k:logistics.get(k) for k in ("revision","message","hasActive","hasPreview")}
        if not fresh:projection.update(status="waiting",canImport=False)
        result["logistics"]=projection
        if len(json.dumps(result,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii"))>MAX_FRAME:
            result["logistics"]={**{k:projection.get(k) for k in ("revision","hasActive","hasPreview")},
                                 "status":"frame_limit","canImport":False}
            if len(json.dumps(result,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii"))>MAX_FRAME:
                result.pop("logistics")
    return result

def encode(value):
    raw=json.dumps(value,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    if len(raw)>MAX_FRAME:
        raise ValueError("frame too large")
    return raw+b"\n"

def decode(raw):
    if len(raw)>MAX_FRAME+1 or not raw.endswith(b"\n"):
        raise ValueError("invalid frame")
    value=json.loads(raw)
    if not isinstance(value,dict) or value.get("schema")!=SCHEMA or value.get("mode")!="read-only-preview":
        raise ValueError("invalid frame schema")
    return value
