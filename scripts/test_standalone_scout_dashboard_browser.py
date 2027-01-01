"""Actual Chromium layout and interaction qualification with synthetic local data.

The native WebView2 host/packaged qualification is independent. Optional
baseline is the unchanged previous Dashboard retrieved from the PR base.
"""
import argparse
import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from datetime import datetime, timedelta, timezone

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standalone" / "scout"))
from command_deck_model import frame
from hud_desktop import BOOLS,PROFILES,LEGACY_PROFILES,deck_view
from engineering_planner import EngineeringWorkspace, material_catalogue
from mining_history import record, display_row, summarize, project as project_mining, project_live
from route_recovery import briefing_projection
from expedition_journal import project as project_expedition

HTML = ROOT / "standalone" / "scout" / "command_deck.html"
SIZES = [(880, 560), (1024, 720), (1250, 800), (1600, 900)]


def fixture():
    data = frame(None, None, age=None)
    origin = {"name": "Synthetic origin", "coordinates": [-20.5, 40, 0], "starClass": "G", "arrival": "FSDJump"}
    prior = {"name": "Prior system", "coordinates": [-26.5, 32, -4], "starClass": "A", "arrival": "Location"}
    next_point = {"name": "Synthetic waypoint", "coordinates": [-12.5, 46, 8], "starClass": "K", "arrival": "FSDJump", "jump": 2, "legLy": 12.806}
    end_point = {"name": "Synthetic destination", "coordinates": [-2.5, 46, 8], "starClass": "M", "arrival": "FSDJump", "jump": 3, "legLy": 10}
    data.update(commander="Synthetic Commander", ship="Synthetic vessel · Corsair", system=origin["name"],
                health="SESSION OBSERVED", tone="good", event="FSDJump", eventTime="2026-10-01 12:02:00 UTC",
                navigation=[end_point["name"], next_point["name"], "2", "1 / 3"],
                queue={"pending": "0", "review": "0", "acknowledged": "42"},
                telemetry={"fuelMain": 10, "fuelCapacity": 16, "fuelReserve": .5, "fuelReserveCapacity": 1,
                           "cargo": 40, "cargoCapacity": 160, "currentMass": 1040.3, "currentJumpRange": 25,
                           "maxJumpRange": 29.5, "shieldsUp": True, "pips": [2.5, 1.5, 2]},
                location={"name": origin["name"], "coordinates": origin["coordinates"], "target": next_point["name"],
                          "starClass": "K", "remainingJumps": 2},
                settings={"theme": "imperial", "animations": False, "compact": False},
                navigationMap={"status": "route", "current": origin, "trail": [prior, origin], "nearby": [prior],
                               "route": [{**origin, "jump": 1, "legLy": None}, next_point, end_point],
                               "routeOmitted": 0, "historyStatus": "ready",
                               "overview": {"points": [p["coordinates"] for p in (prior, origin, next_point, end_point)],
                                            "origin": prior, "destination": end_point}},
                flightBriefing={"status": "tracked", "plan": {"observedAt": "2026-10-01T12:00:00Z",
                                "locationAt": "2026-10-01T12:02:00Z", "current": origin["name"],
                                "destination": end_point["name"], "completed": 1, "total": 3, "remaining": 2,
                                "totalLy": 32.806, "remainingLy": 22.806, "targetStatus": "matched",
                                "upcoming": [], "nextScoopClass": None}})
    states = {
        "Journal": ("Live observed", "good", "Current session qualified"),
        "HUD bridge": ("Receiving", "good", "Advanced HUD recently confirmed state receipt; overlay rendering not verified"),
        "Website reporting": ("Active", "good", "Qualified local writer; see receipts"),
        "Raven Colonial": ("Armed", "good", "Local writer armed; server receipts separate"),
        "Squadron feed": ("Available", "good", "Verified read-only snapshot"),
        "Surveyor": ("Active", "good", "Persistent local exploration ledger"),
        "Scout Link": ("Stored", "good", "Owner ship telemetry; status is last observed"),
        "Navigation": ("Active", "good", next_point["name"]),
    }
    for s in data["services"]:
        s["state"], s["tone"], s["detail"] = states[s["label"]]
    return data


def load(browser, path, size, data, clock=False):
    page = browser.new_page(viewport={"width": size[0], "height": size[1]}, reduced_motion="reduce")
    if clock:
        page.clock.install()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(path.resolve().as_uri())
    page.evaluate("""() => {
      window.testRequests=[];
      window.pywebview={api:{ready:async()=>true,request:async x=>{window.testRequests.push(x);return true}}};
      window.dispatchEvent(new Event("pywebviewready"));
    }""")
    page.evaluate("m=>window.renderScout(m)", data)
    return page, errors


def dimensions(page):
    return page.evaluate("""() => {
      const metrics=id=>{const r=document.querySelector(id).getBoundingClientRect();return {y:r.y,h:r.height,w:r.width}};
      return {viewport:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
        dashboardHeight:document.getElementById('dashboard').getBoundingClientRect().height,
        services:metrics('#services'),flight:metrics('.instrument-panel'),map:metrics('.tactical')};
    }""")


def capture(page, out, label):
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(out / (label + ".png")), full_page=True, animations="disabled")
    return dimensions(page)


def render(page, value):
    page.evaluate("m=>window.renderScout(m)", value)


def verify_states(page, data):
    fuel = page.locator('#telemetry [data-row-name="Fuel"]')
    assert fuel.locator(".metric").inner_text() == "10.5 t"
    assert fuel.locator(".dial strong").inner_text() == "63%"
    assert "Main tank: 10.0 / 16.0 t" in fuel.inner_text()
    assert "Reserve fuel: 0.5 t" in fuel.inner_text()
    assert "MAIN TANK" in fuel.inner_text() and "TOTAL FUEL" in fuel.inner_text()
    assert page.locator("#services .service-cell").count() == 8
    assert not page.locator("#service-alerts").inner_text()
    # Routine details are available on demand; unchanged heartbeats don't
    # rebuild cards or lose focus or disclosure state.
    page.locator("#service-details summary").click()
    expect(page.locator("#service-details-grid .card")).to_have_count(8)
    assert "overlay rendering not verified" in page.locator("#service-details-grid").inner_text()
    page.evaluate("""() => {
      window.oldFuel=document.querySelector('#telemetry .dial');
      window.oldService=document.querySelector('#services .service-cell');
      window.oldMass=document.querySelector('#telemetry [data-row-name="Current mass"]');
      window.oldDetail=document.querySelector('#service-details-grid .card');
    }""")
    page.locator("#services .service-cell").first.focus()
    render(page, data)
    assert page.evaluate("""() => oldFuel===document.querySelector('#telemetry .dial') &&
      oldMass===document.querySelector('#telemetry [data-row-name="Current mass"]') &&
      oldService===document.querySelector('#services .service-cell') &&
      oldDetail===document.querySelector('#service-details-grid .card') &&
      document.activeElement===oldService && document.getElementById('service-details').open""")

    # Exact-full vs near-full, unknown reserve, unknown capacity, known zero,
    # capacity mismatch, and reserve-only remain explicitly distinguished.
    for main, reserve, cap, total, pct, main_text, reserve_text in [
        (15.99, .5, 16, "16.5 t", "99%", "Main tank: ≈ 16.0 / 16.0 t", "Reserve fuel: 0.5 t"),
        (16, .5, 16, "16.5 t", "100%", "Main tank: 16.0 / 16.0 t", "Reserve fuel: 0.5 t"),
        (10, None, 16, "—", "63%", "Main tank: 10.0 / 16.0 t", "Reserve fuel: —"),
        (0, 0, 16, "0.0 t", "0%", "Main tank: 0.0 / 16.0 t", "Reserve fuel: 0.0 t"),
        (10, 0, None, "10.0 t", "—", "Main tank: 10.0 t · capacity unknown", "Reserve fuel: 0.0 t"),
        (17, .5, 16, "17.5 t", "—", "Main tank: 17.0 t · capacity conflict", "Reserve fuel: 0.5 t"),
        (None, .5, 16, "—", "—", "Main tank: — / 16.0 t", "Reserve fuel: 0.5 t"),
    ]:
        value = copy.deepcopy(data)
        value["telemetry"].update(fuelMain=main, fuelReserve=reserve, fuelCapacity=cap, cargo=135, cargoPartial=True)
        render(page, value)
        assert fuel.locator(".metric").inner_text() == total
        assert fuel.locator(".dial strong").inner_text() == pct
        assert main_text in fuel.inner_text() and reserve_text in fuel.inner_text()
        cargo = page.locator('#telemetry [data-row-name="Cargo"]')
        assert cargo.locator(".metric").inner_text() == "≥ 135 t" and cargo.locator(".dial strong").inner_text() == "—"
        assert "Full hold unverified" in cargo.inner_text()
        assert page.evaluate("oldFuel===document.querySelector('#telemetry .dial')")

    # Warnings stay visible, cleared and reclassified immediately; navigation
    # shortcuts are just the existing tabs, never back-end commands.
    warn = copy.deepcopy(data)
    for s in warn["services"]:
        if s["label"] == "Raven Colonial":
            s.update(state="Review", tone="warn", detail="Delivery needs review; no reports replayed")
        if s["label"] == "HUD bridge":
            s.update(state="Serving", tone="good", detail="Local state available; client receipt unverified")
        if s["label"] == "Website reporting":
            s.update(state="Read-only build", tone="muted", detail="Development channel cannot submit")
        if s["label"] == "Surveyor":
            s.update(state="Restoring", tone="muted", detail="Starting automatically when the current journal is qualified.")
    render(page, warn)
    assert page.locator('#services [data-service-state="HUD bridge"] .status').inner_text() == "Serving"
    assert page.locator('#services [data-service-state="Website reporting"] .status').inner_text() == "Read-only build"
    assert page.locator('#services [data-service-state="Surveyor"] .status').inner_text() == "Restoring"
    assert page.locator("#service-alerts").inner_text() == "Raven Colonial: Review · Delivery needs review; no reports replayed"
    assert "client receipt unverified" in page.locator("#service-details-grid").inner_text()
    page.locator("#service-details summary").click()
    assert not page.locator("#service-details").evaluate("(el)=>el.open")
    assert "Delivery needs review" in page.locator("#service-alerts").inner_text()
    for service, target in [("HUD bridge","Connections"),("Website reporting","Reporting"),("Surveyor","Exploration"),("Navigation","Navigation"),
                            ("Raven Colonial","Connections"),("Journal","Connections"),("Scout Link","Reporting"),("Squadron feed","Connections")]:
        page.locator(f'#services [data-service-state="{service}"]').press("Enter")
        assert page.locator("#page-title").inner_text() == target
        render(page, warn)
        page.locator('#nav [aria-label="Dashboard"]').click()
    assert page.evaluate("window.testRequests.length") == 0
    assert page.evaluate("oldService===document.querySelector('#services .service-cell')")
    render(page, data)
    assert not page.locator("#service-alerts").inner_text()
    # Model expiration: actual existing timer, including open detail + other
    # tab focus; native qualification independently covers stale state.
    page.locator("#service-details summary").click()
    page.locator('#nav [aria-label="Reporting"]').click()
    expect(page.locator("#services .status")).to_have_text(["—"] * 8, timeout=8500)
    page.locator('#nav [aria-label="Dashboard"]').click()
    assert page.locator("#services .status").all_inner_texts() == ["—"] * 8
    assert "client receipt unverified" not in page.locator("#service-details-grid").inner_text()
    assert fuel.locator(".metric").inner_text() == "—" and fuel.locator(".dial strong").inner_text() == "—"


def comms_fixture():
    data = fixture()
    data["connections"] = {
        "websiteSaved": True, "websiteVerified": True, "ravenSaved": True,
        "hudConnected": True, "hudApplicationChannel": "advanced",
        "hudApplicationMessage": "Ready for explicit launch / reuse",
        "feedMessage": "Squadron data refreshed.", "feed": {
            "generatedAt": "2026-12-27T19:20:00Z", "sections": [
                {"name": "Mission Control", "count": 1, "omitted": 0, "rows": [
                    {"title": "Construction supply run", "system": "Synthetic system",
                     "current": 125, "target": 250, "priority": "normal"}]}]},
    }
    data["controls"] = {
        "websiteOwned": True, "websiteBusy": False, "websiteCapable": True,
        "scoutLinkEnabled": True, "scoutLinkAvailable": True,
        "ravenOwned": True, "ravenCapable": True,
        "surveyorActive": True, "surveyorAvailable": True, "surveyorBusy": False,
    }
    data["reportDetail"] = "Local outbox totals, not current session rewards"
    for row in data["services"]:
        row["evidence"] = "2026-12-27 19:23:05 UTC"
        if row["label"] == "Scout Link":
            row.update(state="SRV standby", tone="muted",
                       detail="In SRV; waiting for fresh main-ship telemetry. Resumes automatically.")
        if row["label"] == "Raven Colonial":
            row.update(detail="Local writer armed; delivery syncing with Raven")
    return data


def service(data, label, **changes):
    next(row for row in data["services"] if row["label"] == label).update(changes)


def comms_capture(page, data, output, name, width):
    result = {}
    for tab in ("Connections", "Reporting"):
        page.locator(f'#nav [aria-label="{tab}"]').click()
        render(page, data)
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=str(output / f"comms-{name}-{tab.lower()}-{width}.png"),
                        full_page=True, animations="disabled")
        result[tab] = page.evaluate("""() => {
          const y = s => { const n=document.querySelector(s);return n?.getClientRects().length?Math.round(n.getBoundingClientRect().top):null };
          return {viewport:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
              height:document.documentElement.scrollHeight,controlsY:y('#reporting-controls'),feedY:y('#squadron-feed'),
              queueY:y('#report-queue')??y('#page-cards')};
        }""")
    return result


def verify_comms(page, data):
    page.locator('#nav [aria-label="Logistics"]').click()
    expect(page.locator("#station-market")).to_be_enabled()
    page.locator("#station-market").click()
    assert page.evaluate("window.testRequests.at(-1)")=="station_market"
    expect(page.locator("#station-inventory")).to_be_enabled()
    page.locator("#station-inventory").click()
    assert page.evaluate("window.testRequests.at(-1)")=="station_inventory"
    page.evaluate("window.testRequests=[]")
    tabs = page.locator("#nav")
    tabs.locator('[aria-label="Connections"]').click()
    render(page, data)
    for name in ("Journal", "HUD bridge", "Squadron feed", "Website reporting", "Scout Link", "Raven Colonial", "Surveyor"):
        assert page.locator(f'#other [data-service="{name}"]').count() == 1
        assert page.locator(f'#other [data-service="{name}"]').is_visible()
    link = page.locator('#reporting-controls [data-service="Scout Link"]')
    website = page.locator('#reporting-controls [data-service="Website reporting"]')
    raven = page.locator('#reporting-controls [data-service="Raven Colonial"]')
    assert link.locator(".status").inner_text() == "SRV standby"
    assert link.locator(".status").get_attribute("data-tone") == "muted"
    assert "Resumes automatically" in link.inner_text()
    assert "Delivery syncing" in raven.inner_text()
    assert website.locator('[data-action="reporting_stop"]').is_enabled()
    assert link.locator('[data-action="scout_link_off"]').is_enabled()
    assert raven.locator('[data-action="raven_stop"]').is_enabled()
    assert page.locator("#squadron-feed").is_visible()
    assert "Construction supply run" in page.locator("#feed-records").inner_text()
    assert not page.locator("#report-queue").is_visible()
    assert page.locator("#recovery-list .card").count() == 0
    assert not page.locator("#service-recovery").evaluate("(e)=>e.open")
    # Public community consent should not displace website controls or
    # appear on the unrelated Reporting page. Renderer actions only request
    # the native consent dialog; they cannot directly enable sharing.
    assert not page.locator("#eddn-connection").is_visible()
    controls_y=page.locator("#reporting-controls").evaluate("(e)=>e.getBoundingClientRect().top")
    eddn=copy.deepcopy(data)
    eddn["connections"]["eddn"]={"available":True,"enabled":False,"status":"Sharing disabled","lastSuccess":"","sent":0,"pending":0,"dropped":0}
    render(page,eddn)
    assert page.locator("#eddn-connection").is_visible()
    assert page.locator("#reporting-controls").evaluate("(e)=>e.getBoundingClientRect().top")<=controls_y+1
    expect(page.locator("#eddn-toggle")).to_have_text("Enable sharing")
    assert not page.locator("#eddn-extra").count() and not page.locator("#eddn-market").count()
    assert not page.locator("#eddn-shipyard").count() and not page.locator("#eddn-outfitting").count()
    assert not page.locator("#eddn-codex").count()
    page.locator("#eddn-toggle").click()
    assert page.evaluate("window.testRequests.at(-1)")=="eddn_toggle"
    page.evaluate("window.testRequests=[]")
    eddn["connections"]["eddn"].update(enabled=True,status="EDDN accepted observation",sent=1,lastSuccess="2026-12-27T19:23:06Z")
    render(page,eddn)
    assert "Accepted: 1" in page.locator("#eddn-connection").inner_text()
    expect(page.locator("#eddn-extra")).to_have_text("Enable extra observations")
    expect(page.locator("#eddn-codex")).to_have_text("Enable Codex sharing")
    assert not page.locator("#eddn-codex-receipt").count()
    page.locator("#eddn-codex").click()
    assert page.evaluate("window.testRequests.at(-1)")=="eddn_codex"
    page.evaluate("window.testRequests=[]")
    expect(page.locator("#eddn-market")).to_contain_text("Open a station")
    expect(page.locator("#eddn-shipyard")).to_contain_text("Shipyard")
    expect(page.locator("#eddn-outfitting")).to_contain_text("Outfitting")
    page.locator("#eddn-extra").click()
    assert page.evaluate("window.testRequests.at(-1)")=="eddn_extra"
    page.evaluate("window.testRequests=[]")
    eddn["connections"]["eddn"].update(extra=True,marketStation="Fixture Port",marketStatus="Waiting for Market.json",
                                       marketObserved="2026-12-27T19:23:01Z",
                                       shipyardStatus="Accepted by EDDN",shipyardStation="Fixture Port",
                                       shipyardObserved="2026-12-27T19:23:02Z",
                                       outfittingStatus="Retry in at least 60 seconds",outfittingStation="Second Port",
                                       outfittingObserved="2026-12-27T19:23:03Z")
    render(page,eddn)
    expect(page.locator("#eddn-extra")).to_have_text("Disable extra observations")
    expect(page.locator("#eddn-codex")).to_have_text("Enable Codex sharing")
    eddn["connections"]["eddn"].update(codex=True)
    render(page,eddn)
    expect(page.locator("#eddn-codex-receipt")).to_contain_text("Waiting for a new Codex entry")
    eddn["connections"]["eddn"].update(codexStatus="Accepted by EDDN · body name only",
                                       codexObserved="2026-12-27T19:23:05Z")
    render(page,eddn)
    expect(page.locator("#eddn-codex")).to_have_text("Disable Codex sharing")
    expect(page.locator("#eddn-codex-receipt")).to_contain_text("Accepted by EDDN · body name only")
    eddn["connections"]["eddn"].update(codex=False)
    render(page,eddn)
    assert not page.locator("#eddn-codex-receipt").count()
    expect(page.locator("#eddn-market")).to_contain_text("Fixture Port")
    expect(page.locator("#eddn-market")).to_contain_text("Waiting for Market.json")
    assert "accepted" not in page.locator("#eddn-market").inner_text().lower()
    expect(page.locator("#eddn-shipyard")).to_contain_text("Fixture Port")
    expect(page.locator("#eddn-shipyard")).to_contain_text("Accepted by EDDN")
    expect(page.locator("#eddn-outfitting")).to_contain_text("Second Port")
    expect(page.locator("#eddn-outfitting")).to_contain_text("Retry in at least 60 seconds")
    expect(page.locator("#eddn-toggle")).to_have_text("Disable sharing")
    assert not page.locator("#inara-connection").is_visible()
    eddn["connections"]["inara"]={"available":False,"enabled":False,"preview":2,"status":"Local preview only"}
    render(page,eddn)
    expect(page.locator("#inara-dialog")).to_have_text("Open local preview")
    assert not page.locator("#inara-connection input").count()
    assert "2 events" in page.locator("#inara-connection").inner_text()
    page.locator("#inara-dialog").click()
    assert page.evaluate("window.testRequests.at(-1)")=="inara_dialog"
    page.evaluate("window.testRequests=[]")
    expect(page.locator("#eddn-toggle")).to_have_text("Disable sharing")
    render(page,data)
    assert not page.locator("#inara-connection").is_visible()
    assert not page.locator("#eddn-connection").is_visible()
    page.evaluate("""() => {
      window.originalComms = {
        journal:document.querySelector('#setup-grid [data-service="Journal"]'),
        verify:document.querySelector('#verify-website'),
        stop:document.querySelector('[data-action="reporting_stop"]'),
        link:document.querySelector('#reporting-controls [data-service="Scout Link"]'),
        raven:document.querySelector('#reporting-controls [data-service="Raven Colonial"]')
      }
    }""")
    page.locator("#verify-website").focus()
    heartbeat = copy.deepcopy(data)
    for row in heartbeat["services"]:
        row["evidence"] = "2026-12-27 19:23:06 UTC"
    heartbeat["connections"]["sequence"] = 2
    render(page, heartbeat)
    assert page.evaluate("""() => originalComms.journal===document.querySelector('#setup-grid [data-service="Journal"]') &&
      originalComms.verify===document.querySelector('#verify-website') &&
      originalComms.stop===document.querySelector('[data-action="reporting_stop"]') &&
      document.activeElement===originalComms.verify""")
    assert page.locator("#recovery-list .card").count() == 0
    page.locator("#service-recovery summary").click()
    expect(page.locator("#recovery-list .card")).to_have_count(7)
    assert "2026-12-27 19:23:06 UTC" in page.locator("#recovery-list").inner_text()
    warn = copy.deepcopy(heartbeat)
    service(warn, "Raven Colonial", state="Review", tone="warn", detail="Delivery needs review; no replay.")
    render(page, warn)
    assert raven.locator(".status").inner_text() == "Review"
    assert "Delivery needs review" in raven.inner_text()
    assert page.evaluate("""() => originalComms.link===document.querySelector('#reporting-controls [data-service="Scout Link"]') &&
      originalComms.stop===document.querySelector('[data-action="reporting_stop"]') &&
      originalComms.raven!==document.querySelector('#reporting-controls [data-service="Raven Colonial"]')""")
    # Reporting has independent website, optional ship-link and Raven controls;
    # mission intelligence stays reachable once, under Connections.
    tabs.locator('[aria-label="Reporting"]').click()
    render(page, warn)
    assert not page.locator("#setup-grid").is_visible()
    assert not page.locator("#squadron-feed").is_visible()
    assert not page.locator("#service-recovery").evaluate("(e)=>e.open")
    assert page.locator("#report-queue").is_visible()
    assert page.locator("#report-queue-cards .metric").all_inner_texts() == ["0", "0", "42"]
    warn["queue"].update(pending="2", review="1")
    service(warn, "Scout Link", state="On-foot standby", tone="muted",
            detail="On foot. Resumes automatically. Last ship upload needs review.")
    render(page, warn)
    assert "On-foot standby" in link.inner_text() and "Last ship upload needs review." in link.inner_text()
    assert page.locator("#report-queue-cards .metric").all_inner_texts() == ["2", "1", "42"]
    assert page.locator('#report-queue-cards [data-row-name="Needs review"]').evaluate("(e)=>e.classList.contains('queue-attention')")
    page.locator("#service-recovery summary").click()
    expect(page.locator("#recovery-list .card")).to_have_count(3)
    # Updates lock all reporting buttons and no click sends a request.
    blocked = copy.deepcopy(warn)
    blocked["updates"] = {"phase": "draining"}
    render(page, blocked)
    assert all(page.locator("#reporting-controls button").evaluate_all("(els)=>els.map(e=>e.disabled)"))
    assert page.evaluate("window.testRequests.length") == 0
    render(page, warn)
    link.locator('[data-action="scout_link_off"]').click()
    expect(page.locator("#reporting-feedback")).to_have_text("Request sent to Scout.")
    assert page.evaluate("window.testRequests") == ["scout_link_off"]
    assert all(page.locator("#reporting-controls button").evaluate_all("(els)=>els.map(e=>e.disabled)"))
    # Expire the UI's local debounce using a synthetic clock, not server calls.
    page.evaluate("connectionRequestUntil=0")
    render(page, warn)
    inactive = copy.deepcopy(data)
    inactive["controls"].update(websiteOwned=False, scoutLinkEnabled=False, ravenOwned=False)
    service(inactive, "Website reporting", state="Not started", tone="muted", detail="Explicit handoff required")
    service(inactive, "Scout Link", state="Disabled", tone="muted", detail="Optional ship sharing")
    service(inactive, "Raven Colonial", state="Read-only", tone="muted", detail="Delivery reporting off")
    render(page, inactive)
    assert website.locator('[data-action="reporting_start_share"]').is_enabled()
    assert website.locator('[data-action="reporting_start"]').is_enabled()
    assert link.locator("button").count() == 0
    assert raven.locator('[data-action="raven_start"]').is_enabled()
    inactive["connections"].update(websiteSaved=False, ravenSaved=False)
    render(page, inactive)
    assert not website.locator('[data-action="reporting_start_share"]').is_enabled()
    assert not raven.locator('[data-action="raven_start"]').is_enabled()
    assert "Delivery key not saved" in raven.inner_text()
    # No data never keeps a green status or active authority control.
    empty = frame(None, None, age=None)
    render(page, empty)
    assert page.locator('#reporting-controls .status[data-tone="good"]').count() == 0
    assert all(page.locator("#reporting-controls button").evaluate_all("(els)=>els.map(e=>e.disabled)"))
    assert page.locator("#report-queue-cards .metric").all_inner_texts() == ["—", "—", "—"]
    tabs.locator('[aria-label="Connections"]').click()
    render(page, data)
    assert page.locator("#service-recovery").evaluate("(e)=>e.open")
    assert page.locator("#verify-website").is_enabled()
    assert "Construction supply run" in page.locator("#feed-records").inner_text()


def hud_fixture():
    data = comms_fixture()
    data["hudManagement"] = deck_view({"available": True, "pending": False, "state": {
        **{key: False for key in BOOLS}, "build": 276, "profile": "combat",
        "profileOptions": list(PROFILES), "renderer": "running", "advanced": True,
        "legacyAvailable": True, "legacyDisabled": True, "masterVisible": True,
        "scoutConnected": True, "updateMessage": "Build 276 · up to date"
    }})
    return data


def hud_capture(page, data, output, name, width):
    page.locator('#nav [aria-label="HUD"]').click()
    render(page, data)
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(output / f"hud-{name}-{width}.png"),
                    full_page=True, animations="disabled")
    return page.evaluate("""() => {
      const y=s=>{const e=document.querySelector(s);return e?.getClientRects().length?Math.round(e.getBoundingClientRect().top):null};
      return {viewport:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
          height:document.documentElement.scrollHeight,profileY:y('[data-action=hud_desktop_profile_combat]'),
          updateY:y('[data-action=hud_desktop_check_update]'),launchY:y('#page-actions [data-action=hud_application]')};
    }""")


def verify_hud(page, data):
    render(page, data)
    host = page.locator("#hud-management")
    button = lambda name: host.locator(f'[data-action="hud_desktop_{name}"]')
    assert host.locator("#hud-profiles .action").count() == 6
    assert button("profile_combat").get_attribute("aria-pressed") == "true"
    assert button("profile_ax").is_enabled() and button("profile_onfoot").is_enabled()
    assert not page.locator('#page-actions [data-action="hud_application"]').is_visible()
    assert button("window").is_enabled()
    assert button("retry").is_enabled()
    assert "Legacy overlays disabled" in host.inner_text()
    assert "Advanced renderer: running" in host.inner_text()
    button("profile_ax").focus()
    page.evaluate("""() => {window.hudOriginal={ax:document.querySelector('[data-action=hud_desktop_profile_ax]'),
        studio:document.querySelector('[data-action=hud_desktop_studio]'),
        retry:document.querySelector('[data-action=hud_desktop_retry]')};}""")
    changed = copy.deepcopy(data)
    changed["hudManagement"]["state"].update(updateMessage="Checked just now", studioMessage="Studio not running")
    render(page, changed)
    assert page.evaluate("""() => hudOriginal.ax===document.activeElement &&
      hudOriginal.ax===document.querySelector('[data-action=hud_desktop_profile_ax]') &&
      hudOriginal.studio===document.querySelector('[data-action=hud_desktop_studio]') &&
      hudOriginal.retry===document.querySelector('[data-action=hud_desktop_retry]')""")
    assert "Checked just now" in host.inner_text()
    # Two independent progress indicators can change without rebuilding cards.
    changed["hudManagement"]["state"].update(updateBusy=True, downloadPercent=25,
        studioLaunching=True, studioPercent=40, studioMessage="Checking Studio")
    render(page, changed)
    assert host.locator("#hud-update-progress").evaluate("(e)=>e.value") == 25
    assert host.locator("#studio-verify-progress").evaluate("(e)=>e.value") == 40
    assert button("profile_ax").is_disabled() and button("retry").is_disabled() and button("install_update").is_disabled()
    assert button("window").is_enabled()
    changed["hudManagement"]["state"].update(downloadPercent=75, studioPercent=65)
    render(page, changed)
    assert host.locator("#hud-update-progress").evaluate("(e)=>e.value") == 75
    assert host.locator("#studio-verify-progress").evaluate("(e)=>e.value") == 65
    assert page.evaluate("hudOriginal.ax===document.querySelector('[data-action=hud_desktop_profile_ax]')")
    ready = copy.deepcopy(data)
    ready["hudManagement"]["state"].update(updateReady=True, updateOffered=True)
    render(page, ready)
    assert button("check_update").is_disabled() and button("profile_onfoot").is_disabled()
    assert button("install_update").is_enabled() and button("install_update").inner_text()=="Restart to apply update"
    previous = copy.deepcopy(data)
    previous["hudManagement"]["message"] = "Request accepted by Advanced HUD."
    render(page, previous)
    n = page.evaluate("window.testRequests.length")
    button("profile_ax").click()
    assert page.evaluate("window.testRequests.slice(-1)") == ["hud_desktop_profile_ax"]
    assert button("profile_onfoot").is_disabled()
    assert "Waiting for Advanced HUD confirmation" in host.locator(".hud-feedback").inner_text()
    # UI must not mark a requested profile active before observed confirmation.
    assert button("profile_combat").get_attribute("aria-pressed") == "true"
    observed = copy.deepcopy(data)
    observed["hudManagement"]["pending"] = True
    render(page, observed)
    observed["hudManagement"]["pending"] = False
    observed["hudManagement"]["state"]["profile"] = "ax"
    render(page, observed)
    assert button("profile_ax").get_attribute("aria-pressed") == "true" and button("profile_onfoot").is_enabled()
    button("profile_onfoot").click()
    assert page.evaluate("window.testRequests.slice(-2)") == ["hud_desktop_profile_ax", "hud_desktop_profile_onfoot"]
    observed["hudManagement"]["pending"] = True
    render(page, observed)
    observed["hudManagement"]["pending"] = False
    observed["hudManagement"]["state"]["profile"] = "onfoot"
    observed["hudManagement"]["state"]["renderer"] = "child_exited"
    render(page, observed)
    assert button("profile_onfoot").get_attribute("aria-pressed") == "true"
    assert "child exited" in host.inner_text()
    assert host.locator("#hud-overlays .status").get_attribute("data-tone") == "warn"
    assert button("retry").is_enabled()
    legacy = copy.deepcopy(data)
    legacy["hudManagement"]["state"]["profileOptions"] = list(LEGACY_PROFILES)
    render(page, legacy)
    assert button("profile_ax").is_disabled() and button("profile_onfoot").is_disabled()
    assert "require a compatible HUD update" in host.inner_text()
    assert button("profile_exploration").is_enabled()
    empty = frame(None, None, age=None)
    render(page, empty)
    assert host.locator("button").count() == 0
    assert page.locator('#page-actions [data-action="hud_application"]').is_visible()
    assert page.evaluate("window.testRequests.length") == n+2
    render(page, data)
    assert button("profile_ax").is_enabled()
    # Expired model removes the controls, even after a healthy six-profile frame.
    expect(host.locator("button")).to_have_count(0, timeout=8500)
    assert page.locator('#page-actions [data-action="hud_application"]').is_visible()
    render(page, data)



def activity_fixture():
    data = fixture()
    names = ["Missions", "Trade", "Combat", "Exploration", "Colonization", "Mining", "Exobiology"]
    totals = {key: {"count": 0, "qualifiedValue": 0} for key in names}
    totals["Missions"]["count"] = 13
    totals["Trade"].update(count=28, qualifiedValue=1234567890)
    totals["Combat"]["qualifiedValue"] = None
    totals["Exploration"]["qualifiedValue"] = 123450000
    totals["Mining"]["qualifiedValue"] = 38
    def row(category, event, time, value, unit, status="qualified"):
        return {"time": time, "category": category, "event": event,
                "system": "Synthetic origin", "station": "Synthetic port",
                "status": status, "value": value, "unit": unit}
    data["activity"] = [
        {"session": "2026-12-26T22:00:00Z", "closed": False, "retained": 80,
         "omitted": 6, "totals": totals, "rows": [
             row("Trade", "MarketSell", "2026-12-27T00:02:01Z", -12500, "Cr"),
             row("Mining", "MiningRefined", "2026-12-27T00:01:00+02:00", 1, "t"),
             row("Trade", "MarketBuy", "2026-12-26T23:58:00Z", 0, "Cr"),
             row("Combat", "Bounty", "2026-12-26T23:56:00Z", None, "Cr", "needs_review"),
             row("Missions", "MissionAccepted", "Time unavailable", None, "—", "observed"),
             row("Exploration", "Scan", "2026-12-26T23:35:00Z", 1234500, "Cr"),
         ]},
        {"session": "2026-12-25T17:00:00Z", "closed": True, "retained": 1,
         "omitted": 0, "totals": totals, "rows": [
             row("Trade", "MarketSell", "2026-12-25T17:05:00Z", 75, "Cr")
         ]},
    ]
    return data


def activity_capture(page, data, output, name, width):
    page.locator('#nav [aria-label="Activity"]').click()
    render(page, data)
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(output / f"activity-{name}-{width}.png"),
                    full_page=True, animations="disabled")
    metrics = page.evaluate("""() => {
      const box=s=>document.querySelector(s).getBoundingClientRect();
      return {viewport:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
        height:document.documentElement.scrollHeight,totalsH:Math.round(box('#activity-totals').height),
        rowY:Math.round(box('#timeline-list .timeline-row').top)};
    }""")
    # Record the actual baseline lifecycle behaviour as well as geometry.
    # Future baselines can already contain the fix.
    closed = copy.deepcopy(data)
    closed["activity"][0]["closed"] = True
    render(page, closed)
    metrics["closedLabelUpdated"] = page.locator("#activity-session option").first.inner_text().endswith("Closed")
    render(page, data)
    return metrics


def verify_activity(page, data):
    host = page.locator("#timeline")
    session = host.locator("#activity-session")
    category = host.locator("#activity-category")
    rows = host.locator(".timeline-row")
    request_count = page.evaluate("window.testRequests.length")
    assert session.locator("option").all_inner_texts() == [
        "2026-12-26T22:00:00Z · Current", "2026-12-25T17:00:00Z · Closed"]
    assert rows.count() == 6
    assert rows.locator(".timeline-time").all_inner_texts() == [
        "2026-12-27 00:02:01 UTC", "2026-12-26 22:01:00 UTC",
        "2026-12-26 23:58:00 UTC", "2026-12-26 23:56:00 UTC",
        "Time unavailable", "2026-12-26 23:35:00 UTC"]
    assert rows.locator(".amount").all_inner_texts() == [
        "-12,500 Cr", "1 t", "0 Cr", "—", "—", "1,234,500 Cr"]
    assert "needs review" in rows.nth(3).inner_text()
    assert host.locator("#activity-totals .metric").all_inner_texts() == [
        "13", "1,234,567,890 Cr", "—", "123,450,000 Cr", "0 t", "38 t", "0 Cr"]
    assert host.locator("#timeline-summary").inner_text() == "Showing 6 of 6 recent observations · 80 retained journal records · 6 older rows omitted"
    category.select_option("Trade")
    assert rows.count() == 2
    assert host.locator("#timeline-summary").inner_text().startswith("Showing 2 of 6 recent observations")
    assert host.locator('#activity-totals [data-row-name="Trade"] .metric').inner_text() == "1,234,567,890 Cr"
    category.select_option("Exobiology")
    assert rows.count() == 0 and "No matching observations" in host.locator("#timeline-list").inner_text()
    assert host.locator("#timeline-summary").inner_text().startswith("Showing 0 of 6 recent observations")
    category.select_option("All categories")
    # The same identity can close in place, including while selected/focused.
    session.focus()
    page.evaluate("""() => {window.activityOriginal={option:document.querySelector('#activity-session option'),
      card:document.querySelector('#activity-totals .card'),row:document.querySelector('#timeline-list .timeline-row')};}""")
    closed = copy.deepcopy(data)
    closed["activity"][0]["closed"] = True
    render(page, closed)
    assert session.locator("option").first.inner_text().endswith("Closed")
    assert session.input_value() == data["activity"][0]["session"]
    assert page.evaluate("""() => activityOriginal.option===document.querySelector('#activity-session option')&&
       activityOriginal.card===document.querySelector('#activity-totals .card')&&
       activityOriginal.row===document.querySelector('#timeline-list .timeline-row')&&
       document.activeElement===document.querySelector('#activity-session')""")
    # Switching sessions and filtering changes only the displayed observations.
    session.select_option(data["activity"][1]["session"])
    assert rows.count() == 1 and "75 Cr" in rows.first.inner_text()
    category.select_option("Mining")
    assert rows.count() == 0
    render(page, closed)
    assert session.input_value() == data["activity"][1]["session"] and category.input_value() == "Mining"
    # Expiry/staleness clears previous private activity and disables empty filters.
    render(page, frame(None, None, age=None))
    assert session.locator("option").count() == 0 and session.is_disabled() and category.is_disabled()
    assert not host.locator("#activity-summary-section").is_visible()
    assert rows.count() == 0 and "No complete local journal session available" in host.locator("#timeline-summary").inner_text()
    render(page, data)
    assert session.is_enabled() and category.is_enabled()
    assert session.input_value() == data["activity"][0]["session"] and category.input_value() == "Mining"
    assert rows.count() == 1 and "MiningRefined" in rows.first.inner_text()
    assert page.evaluate("window.testRequests.length") == request_count
    # Native full history and statistics remain existing, explicit actions.
    page.locator('#page-actions [data-action="activity"]').click()
    expect(page.locator('#page-actions [data-action="statistics"]')).to_be_enabled()
    page.locator('#page-actions [data-action="statistics"]').click()
    assert page.evaluate("window.testRequests.slice(-2)") == ["activity", "statistics"]


def settings_fixture():
    data = fixture()
    data["settings"] = {
        "primaryDeck": True, "theme": "imperial", "animations": True, "compact": False,
        "closeToTray": True, "trayAvailable": True, "launchMinimized": False,
        "startWithWindows": False, "startupAvailable": False,
        "launchAdvancedHud": True, "hudStartupAvailable": False,
        "result": {"sequence": 12, "key": "theme", "ok": True, "message": "Preference updated"},
    }
    data["updates"] = {"phase": "current", "message": "Scout Build 376 · Up to date",
                       "revision": 20, "canCheck": True, "canInstall": False}
    return data


def settings_capture(page, data, output, name, width):
    page.locator('#nav [aria-label="Settings"]').click()
    render(page, data)
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=str(output / f"settings-{name}-{width}.png"),
                    full_page=True, animations="disabled")
    return page.evaluate("""() => {
      const y=s=>Math.round(document.querySelector(s).getBoundingClientRect().top);
      return {viewport:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
        height:document.documentElement.scrollHeight,updateY:y('#update-check'),preferencesY:y('#pref-primaryDeck')};
    }""")


def settings_request_setup(page, data):
    page.locator('#nav [aria-label="Settings"]').click()
    render(page, data)
    # Promise acceptance is deliberately held; it is not the observed
    # owner result. Both deadlines must expire after frames cease.
    page.evaluate("""() => {window.settingsRequests=[];
      window.pywebview.api.request=action=>new Promise((resolve,reject)=>{
        window.testRequests.push(action);window.settingsRequests.push({action,resolve,reject});
      });}""")
    page.clock.run_for(2500)
    page.locator("#update-check").click()
    page.locator("#pref-theme").select_option("arctic")
    assert page.evaluate("window.testRequests") == ["updates", "theme_arctic"]
    assert "waiting for Scout" in page.locator("#update-feedback").inner_text()
    assert "Saving preference" in page.locator("#preference-status").inner_text()
    # The engine model expires before either request deadline.
    page.clock.run_for(4600)
    assert "Waiting for Scout update status" in page.locator("#update-message").inner_text()
    assert page.locator("#update-check").is_disabled() and page.locator("#pref-theme").is_disabled()
    assert "waiting for Scout" in page.locator("#update-feedback").inner_text()
    assert "Saving preference" in page.locator("#preference-status").inner_text()
    page.clock.run_for(6000)
    return {
        "updateTimeout": "No confirmation received" in page.locator("#update-feedback").inner_text(),
        "preferenceTimeout": "No confirmation received" in page.locator("#preference-status").inner_text(),
    }


def verify_settings(page, data):
    page.locator('#nav [aria-label="Settings"]').click()
    render(page, data)
    assert page.locator("#pref-animations").get_attribute("aria-checked") == "true"
    assert page.locator("#pref-state-animations").inner_text() == "On"
    assert page.locator("#pref-state-compact").inner_text() == "Off"
    assert page.locator("#pref-state-startWithWindows").inner_text() == "Off · unavailable"
    assert page.locator("#pref-startWithWindows").is_disabled()
    # Preserve the existing permission to disable a stored HUD launch
    # preference if the HUD is no longer available.
    assert page.locator("#pref-launchAdvancedHud").is_enabled()
    result = settings_request_setup(page, data)
    assert result == {"updateTimeout": True, "preferenceTimeout": True}, result
    assert page.locator("#pref-state-animations").inner_text() == "Unknown"
    assert page.locator("#pref-animations").get_attribute("data-known") == "false"
    assert page.locator("#pref-animations").is_disabled()
    assert page.locator("#pref-theme").input_value() == ""
    assert "Waiting for current Scout preferences" in page.locator("#preferences-observation").inner_text()
    assert page.locator("html").get_attribute("data-theme") == "imperial"
    # Reconnection permits a retry. Old rejected promises must not clear
    # the newer local request or overwrite its feedback.
    render(page, data)
    assert page.locator("#pref-state-animations").inner_text() == "On"
    assert page.locator("#update-check").is_enabled() and page.locator("#pref-theme").is_enabled()
    page.locator("#update-check").click()
    page.locator("#pref-theme").select_option("arctic")
    assert page.evaluate("window.testRequests") == ["updates","theme_arctic","updates","theme_arctic"]
    page.evaluate("""async () => {settingsRequests[0].resolve(false);settingsRequests[1].reject(Error("late"));await Promise.resolve();}""")
    assert page.locator("#update-check").is_disabled() and page.locator("#pref-theme").is_disabled()
    assert "waiting for Scout" in page.locator("#update-feedback").inner_text()
    assert "Saving preference" in page.locator("#preference-status").inner_text()
    # Only observed owner status completes the requests.
    observed = copy.deepcopy(data)
    observed["updates"].update(revision=21, message="Scout Build 376 · Checked")
    observed["settings"].update(theme="arctic",result={"sequence":13,"key":"theme","ok":True,"message":"Theme updated"})
    render(page, observed)
    assert page.locator("#update-check").is_enabled() and page.locator("#pref-theme").is_enabled()
    assert page.locator("#update-feedback").inner_text() == ""
    assert page.locator("#preference-status").inner_text() == "Theme updated"
    assert page.locator("#pref-theme").input_value() == "arctic"
    page.evaluate("() => {settingsRequests[2].resolve(true);settingsRequests[3].resolve(true)}")
    # Continue using the existing observed progress and update permissions.
    observed["updates"].update(phase="downloading",revision=22,downloadPercent=62,canCheck=False)
    render(page, observed)
    assert page.locator("#scout-update-progress").is_visible()
    assert page.locator("#scout-update-progress").evaluate("(e)=>e.value") == 62
    assert page.locator("#update-check").is_disabled()
    observed["updates"].update(phase="ready",canInstall=True,installLabel="Install and restart")
    render(page, observed)
    assert not page.locator("#scout-update-progress").is_visible()
    assert page.locator("#update-install").is_enabled()
    assert page.locator("#update-install").inner_text() == "Install and restart"
    assert page.evaluate("window.testRequests.length") == 4
    return result


def engineering_fixture():
    """Create real, temporary native planner views, not hand-built UI fields."""
    identity = ("fixture", "Synthetic Commander")
    snapshot = {
        "navigationObservation": {"system": {"name": "Synthetic origin", "coordinates": [-20.5, 40, 0]}},
        "materialInventory": {"status": "ready", "rows": [{"key": "chemicalprocessors", "count": 2},
                                                         {"key": "phosphorus", "count": 10}]},
    }
    with TemporaryDirectory() as folder:
        w = EngineeringWorkspace(folder)
        assert w.request({"kind": "open", "sequence": 1}, identity, snapshot)
        v = w.view(identity, snapshot)
        sequence = 1

        def request(kind, **extra):
            nonlocal v, sequence
            sequence += 1
            assert w.request({"kind": kind, "scope": v["scope"], "revision": v["revision"],
                              "sequence": sequence, **extra}, identity, snapshot)
            v = w.view(identity, snapshot)
            assert v["result"]["ok"], v["result"]
            return copy.deepcopy(v)

        empty = copy.deepcopy(v)
        request("create", name="Synthetic travel ship")
        request("add", plan=v["active"], entry={
            "kind": "ship", "equipment": "frameShiftDrives", "label": "Synthetic FSD",
            "quantity": 1, "from": 0, "to": 3, "blueprint": "FSD_LongRange",
            "rolls": [1, 2, 3, 0, 0], "mods": [], "existingSlots": 0,
        })
        planned = request("route", plan=v["active"], preference="local")
        assert planned["short"] == 1 and planned["unknown"] == 2 and planned["covered"] == 1
        assert planned["itinerary"]["status"] == "preview"
        all_regions = request("route", plan=v["active"], preference="all")
        gear = request("trip_mode", mode="gear")
        snapshot["shipEngineering"] = {"status":"ready", "revision":1, "hull":"sidewinder",
                                       "shipId":47, "name":"Test ship", "rows":[],
                                       "timestamp":"2026-12-27T02:02:02Z", "exportToken":"c"*32}
        ship = request("trip_mode", mode="ship")
        w.request({"kind": "close", "sequence": sequence+1}, identity, snapshot)
    def data(view):
        return {**fixture(), "engineering": view}
    return {"catalogue": material_catalogue(), "empty": data(empty), "planned": data(planned),
            "all": data(all_regions), "gear": data(gear), "ship":data(ship), "waiting": data({"status": "waiting"})}


def engineering_capture(page, eng, output, name, width):
    page.locator('#nav [aria-label="Engineering"]').click()
    page.evaluate("c=>window.setEngineeringCatalogue(c)", eng["catalogue"])
    render(page, eng["planned"])
    def capture_pane(pane):
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=str(output / f"engineering-{name}-{pane}-{width}.png"),
                        full_page=True, animations="disabled")
        return page.evaluate("""() => {
          const y = s => {const n=document.querySelector(s);return n?.getClientRects().length?Math.round(n.getBoundingClientRect().top):null};
          return {viewport:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
            height:document.documentElement.scrollHeight, editorY:y('#eng-editor-title'),
            materialsY:y('#eng-summary'), itineraryY:y('#eng-route-preview'), workspaceY:y('.eng-workspace-nav'),
            workspaceBottom:document.querySelector(".eng-workspace-nav")?.getBoundingClientRect().bottom??null};
        }""")
    if not page.locator("#eng-upgrades-tab").count():
        return {"upgrades": capture_pane("stacked")}
    result = {}
    for pane in ("upgrades", "materials", "workshops"):
        page.locator("#eng-"+pane+"-tab").click()
        result[pane] = capture_pane(pane)
    return result


def verify_engineering(page, eng):
    page.evaluate("""() => {
      window.engRequests=[];
      window.pywebview.api.engineering_request=async r=>{window.engRequests.push(r);return true};
    }""")
    render(page, eng["planned"])
    page.locator("#eng-upgrades-tab").click()
    expect(page.locator("#eng-plan-mode")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#eng-upgrades-summary")).to_have_text("1 planned")
    expect(page.locator("#eng-materials-summary")).to_have_text("1 short · 2 stock unknown")
    expect(page.locator("#eng-workshops-summary")).to_have_text("1 visit · Review needed")
    page.locator("#eng-label").fill("Unsaved local draft")
    page.evaluate("""() => {
      window.oldEditor=document.getElementById("eng-label");
      window.oldMaterial=document.querySelector("#eng-materials tr");
      window.oldAssignment=document.querySelector(".eng-assignment-choice");
    }""")
    page.locator("#eng-materials-tab").click()
    expect(page.locator("#eng-upgrades-pane")).not_to_be_visible()
    expect(page.locator("#eng-materials-pane")).to_be_visible()
    expect(page.locator("#eng-materials tr")).to_have_count(4)
    assert "—" in page.locator("#eng-materials").inner_text()
    render(page, eng["planned"])
    page.locator("#eng-workshops-tab").click()
    expect(page.locator("#eng-materials-pane")).not_to_be_visible()
    expect(page.locator("#eng-route-activate")).to_be_enabled()
    expect(page.locator("#eng-directory-card")).to_be_visible()
    assert page.evaluate("engRequests.length") == 0
    # Changing the preference invalidates the preview locally, immediately.
    page.locator("#eng-route-preference").select_option("all")
    expect(page.locator("#eng-route-activate")).to_be_disabled()
    expect(page.locator("#eng-route-status")).to_contain_text("Travel preference changed")
    expect(page.locator("#eng-workshops-summary")).to_have_text("Preview needs recalculation")
    render(page, eng["planned"])
    expect(page.locator("#eng-route-activate")).to_be_disabled()
    page.evaluate("()=>document.getElementById('eng-route-activate').dispatchEvent(new Event('click'))")
    assert page.evaluate("engRequests.length") == 0
    # Restoring the preference restores eligibility for the same preview.
    page.locator("#eng-route-preference").select_option("local")
    expect(page.locator("#eng-route-activate")).to_be_enabled()
    page.locator("#eng-upgrades-tab").click()
    expect(page.locator("#eng-label")).to_have_value("Unsaved local draft")
    assert page.evaluate("""() => oldEditor===document.getElementById("eng-label") &&
        oldMaterial===document.querySelector("#eng-materials tr") &&
        oldAssignment===document.querySelector(".eng-assignment-choice")""")
    page.locator("#eng-workshops-tab").click()
    render(page, eng["all"])
    expect(page.locator("#eng-route-preference")).to_have_value("all")
    expect(page.locator("#eng-route-activate")).to_be_enabled()
    stale = copy.deepcopy(eng["all"])
    stale["engineering"]["itinerary"]["stale"] = True
    render(page, stale)
    expect(page.locator("#eng-route-activate")).to_be_disabled()
    expect(page.locator("#eng-workshops-summary")).to_have_text("Preview needs recalculation")
    # Request a native mode, but highlight the *observed* view, not the click.
    page.locator("#eng-gear-mode").click()
    expect(page.locator("#eng-plan-mode")).to_have_attribute("aria-pressed", "true")
    requests = page.evaluate("engRequests")
    assert len(requests) == 1 and requests[0]["kind"] == "trip_mode" and requests[0]["mode"] == "gear"
    gear = copy.deepcopy(eng["gear"])
    gear["engineering"]["result"]["sequence"] = requests[0]["sequence"]
    render(page, gear)
    expect(page.locator("#eng-gear-mode")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#eng-active")).not_to_be_visible()
    expect(page.locator("#eng-directory-card")).not_to_be_visible()
    render(page, eng["all"])
    expect(page.locator("#eng-workshops-pane")).to_be_visible()
    render(page, eng["waiting"])
    expect(page.locator("#eng-content")).not_to_be_visible()
    assert page.locator("#eng-items").count() == 1 and page.locator("#eng-items").inner_text() == ""
    assert page.locator("#eng-materials").inner_text() == ""
    render(page, eng["empty"])
    expect(page.locator("#eng-active")).not_to_be_visible()
    expect(page.locator("#eng-directory-card")).to_be_visible()
    page.locator("#eng-directory summary").click()
    expect(page.locator("#eng-dir-count")).to_contain_text("engineers")
    render(page, eng["planned"])
    expect(page.locator("#eng-upgrades-pane")).to_be_visible()
    expect(page.locator("#eng-label")).to_have_value("")
    expect(page.locator("#eng-directory-card")).not_to_be_visible()
    ship = copy.deepcopy(eng["ship"])
    render(page,ship)
    for target in ("edsy","coriolis","json"):
        button=page.locator("#eng-copy-"+target)
        expect(button).to_be_enabled()
        button.click()
        request=page.evaluate("engRequests.at(-1)")
        assert request["kind"]=="ship_export" and request["format"]==target
        assert request["token"]=="c"*32 and set(request)=={"sequence","kind","format","scope","revision","token"}
        ship["engineering"]["result"]={"ok":True,"sequence":request["sequence"],"message":"Copied build"}
        render(page,ship)
        expect(page.locator("#eng-feedback")).to_contain_text("Copied build")
    ship["engineering"]["ship"].pop("exportToken")
    render(page,ship)
    expect(page.locator("#eng-copy-edsy")).to_be_disabled()
    expect(page.locator("#eng-copy-coriolis")).to_be_disabled()
    expect(page.locator("#eng-copy-json")).to_be_disabled()
    expect(page.locator("#eng-export-note")).to_contain_text("complete ship loadout")
    render(page,eng["planned"])


def cockpit_fixture():
    """Real native display projections with synthetic qualified observations."""
    now = "2026-10-01T12:02:00Z"
    base = fixture()
    base["navigation"] = ["Synthetic Mongrel destination", "Synthetic Mongrel waypoint", "6", "In progress"]
    nav = next(s for s in base["services"] if s["label"] == "Navigation")
    nav.update(state="Active", tone="good", detail=base["navigation"][1],
               recovery="Use Route Director in HUD for explicit route actions.")
    system = {"name": "Synthetic origin", "address": "1234", "observedAt": now}
    plan = {
        "observedAt": "2026-10-01T12:00:00Z", "locationAt": now, "current": system["name"],
        "currentAddress": system["address"], "destination": "Synthetic actual game destination",
        "completed": 1, "total": 4, "remaining": 3, "totalLy": 44.5, "remainingLy": 34.5,
        "targetStatus": "different",
        "upcoming": [
            {"jump": 2, "name": "Synthetic next game waypoint", "starClass": "T", "legLy": 10.5},
            {"jump": 3, "name": "Synthetic scoop-class system", "starClass": "K", "legLy": 12},
            {"jump": 4, "name": "Synthetic actual game destination", "starClass": "G", "legLy": 12},
        ],
        "nextScoopClass": {"name": "Synthetic scoop-class system", "starClass": "K", "jumpsAhead": 2},
    }
    base["flightBriefing"] = briefing_projection({"status": "tracked", "plan": plan}, system, now)
    assert base["flightBriefing"]["status"] == "tracked"
    # Separate stored tracker and observed game plot. A cleared plot does not
    # clear the Mongrel tracker; neither view offers a route activation.
    cleared = copy.deepcopy(base)
    cleared["flightBriefing"] = briefing_projection({"status": "cleared"}, system, now)
    unverified = copy.deepcopy(cleared)
    unverified["navigation"] = ["—", "—", "—", "No completion receipt"]
    next(s for s in unverified["services"] if s["label"] == "Navigation").update(
        state="Unverified", tone="muted", detail="Saved plan; no verified next waypoint")
    arrived = copy.deepcopy(base)
    final_system = {"name": plan["destination"], "address": "9876", "observedAt": now}
    finish = {**plan, "current": final_system["name"], "currentAddress": final_system["address"],
              "completed": 4, "remaining": 0, "remainingLy": 0, "upcoming": [], "nextScoopClass": None}
    arrived["flightBriefing"] = briefing_projection({"status": "arrived", "plan": finish}, final_system, now)
    assert arrived["flightBriefing"]["status"] == "arrived"

    # Eight visible sessions and a ninth on a subsequent page. Use actual
    # record validation, comparison calculation and bounded wire projection.
    records = []
    for i in range(9):
        start = datetime(2026, 10, 1, tzinfo=timezone.utc)-timedelta(days=i)
        stamp = start.isoformat()
        end = (start+timedelta(minutes=30+i*5)).isoformat()
        tons = 20+i*3
        surface = tons if i%3 != 2 else 0
        row = record({"id": f"{i+1:032x}", "status": "active" if not i else "ended",
                      "startedAt": stamp, "lastAt": end, "endedAt": end if i else None,
                      "endReason": "Session complete" if i else "", "system": "Synthetic Rhino site" if surface else "Synthetic ring system",
                      "refinedTons": tons, "shipRefinedTons": tons-surface, "surfaceRefinedTons": surface,
                      "rhinoRefinedTons": surface, "refined": [{"name": "Platinum" if surface else "Palladium", "count": tons}],
                      "surfacePickups": [{"name": "Iron", "count": 3}] if surface else [], "productionSeconds": 120,
                      "outputValue": None, "priceSource": None})
        assert row is not None
        records.append(row)
    insights = summarize(records)
    def history(page):
        return project_mining({"status": "ready", "page": page, "more": page==0, "total": len(records),
                               "rows": [display_row(r, records[0]["id"]) for r in records[page*8:page*8+8]],
                               "insights": insights})
    mining = copy.deepcopy(base)
    mining["mining"] = ["Active", "20 t", "40 t/h", "—"]
    mining["miningHistory"] = history(0)
    mining["miningLive"] = project_live({"status": "active", "refinedTons": 20, "shipRefinedTons": 0,
                  "surfaceRefinedTons": 20, "fillSeconds": 60, "hold": {"used": 20, "capacity": 100, "free": 80},
                  "recoveredFromJournal": True})
    assert mining["miningHistory"]["status"] == "ready" and len(mining["miningHistory"]["rows"])==8
    assert mining["miningLive"]["fillSeconds"] is None and mining["miningHistory"]["insights"]["groups"]["rhino"]["sessions"]>1
    older = copy.deepcopy(mining)
    older["miningHistory"] = history(1)
    warning = copy.deepcopy(mining)
    warning["miningHistory"]["status"] = "storage_warning"
    return {"flight": base, "cleared": cleared, "unverified": unverified, "arrived": arrived,
            "mining": mining, "older": older, "warning": warning, "waiting": frame(None, None, age=None)}


def cockpit_capture(page, cockpit, output, name, width):
    result = {}
    def capture_pane(key):
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=str(output / f"cockpit-{name}-{key}-{width}.png"),
                       full_page=True, animations="disabled")
        return page.evaluate("""() => {
          const pos = s => {const n=document.querySelector(s);return n?.getClientRects().length?Math.round(n.getBoundingClientRect().top):null};
          const list=document.getElementById("mining-history-list");
          return {viewport:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
            height:document.documentElement.scrollHeight, nextY:pos("#flight-next"), recoveryY:pos("#service-recovery"),
            liveY:pos("#mining-live-grid"), workspaceY:pos(".mining-workspace-nav"), historyY:pos("#mining-history-list"),
            compareY:pos("#mining-comparison"), detailY:pos("#mining-detail"),
            listH:list.getClientRects().length?list.clientHeight:null, listScroll:list.getClientRects().length?list.scrollHeight:null};
        }""")
    page.locator('#nav [aria-label="Navigation"]').click()
    render(page, cockpit["flight"])
    result["flight"] = capture_pane("flight")
    page.locator('#nav [aria-label="Mining"]').click()
    render(page, cockpit["mining"])
    if not page.locator("#mining-history-tab").count():
        result["history"] = capture_pane("stacked")
    else:
        page.locator("#mining-history-tab").click()
        result["history"] = capture_pane("history")
        page.locator("#mining-comparison-tab").click()
        result["comparison"] = capture_pane("comparison")
    return result


def verify_cockpit(page, cockpit):
    page.evaluate("()=>{window.testRequests=[]}")
    page.locator('#nav [aria-label="Navigation"]').click()
    render(page, cockpit["flight"])
    expect(page.locator("#nav-mongrel-grid")).to_contain_text("Synthetic Mongrel destination")
    expect(page.locator("#flight-destination")).to_have_text("Synthetic actual game destination")
    expect(page.locator("#flight-next")).to_contain_text("Synthetic next game waypoint")
    expect(page.locator("#flight-next")).to_contain_text("Synthetic scoop-class system")
    expect(page.locator("#flight-target")).to_contain_text("target differs")
    expect(page.locator("#flight-legs .flight-leg")).to_have_count(3)
    expect(page.locator("#flight-progress")).to_have_attribute("aria-valuenow","25")
    assert not page.locator("#service-recovery").evaluate("n=>n.open")
    page.locator("#service-recovery summary").click()
    expect(page.locator("#recovery-list")).to_contain_text("Route Director in HUD")
    page.evaluate("()=>{window.oldLeg=document.querySelector('.flight-leg');window.oldNav=document.querySelector('#nav-mongrel-grid .card')}")
    render(page, cockpit["flight"])
    assert page.evaluate("()=>oldLeg===document.querySelector('.flight-leg') && oldNav===document.querySelector('#nav-mongrel-grid .card')")
    render(page, cockpit["arrived"])
    expect(page.locator("#flight-status")).to_have_text("Destination reached")
    expect(page.locator("#flight-target")).to_have_text("All consecutive plotted arrivals observed.")
    expect(page.locator("#flight-progress")).to_have_attribute("aria-valuenow","100")
    expect(page.locator("#flight-next")).not_to_be_visible()
    render(page, cockpit["cleared"])
    expect(page.locator("#flight-content")).not_to_be_visible()
    expect(page.locator("#nav-mongrel-grid")).to_contain_text("Synthetic Mongrel destination")
    render(page, cockpit["unverified"])
    expect(page.locator("#nav-mongrel-status")).to_have_text("Unverified")
    expect(page.locator("#nav-route-detail")).to_contain_text("no verified next waypoint")
    assert page.evaluate("testRequests.length")==0
    page.locator('#nav [aria-label="Mining"]').click()
    render(page, cockpit["mining"])
    page.locator("#mining-history-tab").click()
    expect(page.locator("#mining-live-source")).to_contain_text("recovered")
    expect(page.locator("#mining-live-grid")).to_contain_text("Surface refined")
    expect(page.locator("#mining-live-grid [data-row-name='Estimated time to fill'] .metric")).to_have_text("—")
    expect(page.locator("#mining-history-list .mining-history-row")).to_have_count(8)
    expect(page.locator("#mining-comparison")).not_to_be_visible()
    row=page.locator("#mining-history-list .mining-history-row").nth(2)
    row.click()
    expect(row).to_have_attribute("aria-pressed","true")
    expect(page.locator("#mining-detail")).to_contain_text("Synthetic ring system")
    page.evaluate("()=>{window.oldMining=document.querySelector('#mining-history-list .mining-history-row:nth-child(3)');window.oldDetail=document.querySelector('#mining-detail h3')}")
    page.locator("#mining-comparison-tab").click()
    expect(page.locator("#mining-history-workspace")).not_to_be_visible()
    expect(page.locator("#mining-live-extra")).to_be_visible()
    page.locator("#mining-compare-method").select_option("rhino")
    page.locator("#mining-compare-order").select_option("rate")
    expect(page.locator("#mining-system-heading")).to_have_text("Systems by repeated session rate")
    expect(page.locator("#mining-compare-systems")).to_contain_text("Synthetic Rhino site")
    # Inline spans previously let the bar expand over neighboring rows.
    assert page.evaluate("""() => {
      const tracks=[...document.querySelectorAll('#mining-comparison .mining-rate-track')];
      return tracks.length>0&&tracks.every(track=>{
        const r=track.getBoundingClientRect(),bar=track.firstElementChild.getBoundingClientRect(),
          row=track.closest('.mining-compare-line').getBoundingClientRect();
        return r.height===5&&bar.height<=r.height&&bar.width<=r.width+.5&&r.bottom<=row.bottom+.5;
      });
    }""")
    render(page, cockpit["mining"])
    expect(page.locator("#mining-compare-method")).to_have_value("rhino")
    expect(page.locator("#mining-compare-order")).to_have_value("rate")
    page.locator("#mining-history-tab").click()
    expect(row).to_have_attribute("aria-pressed","true")
    assert page.evaluate("()=>oldMining===document.querySelector('#mining-history-list .mining-history-row:nth-child(3)') && oldDetail===document.querySelector('#mining-detail h3')")
    assert page.evaluate("testRequests.length")==0
    # Existing typed native pagination action and observed page acknowledgement.
    page.locator("#mining-older").click()
    assert page.evaluate("testRequests")==["mining_history_older"]
    render(page, cockpit["older"])
    expect(page.locator("#mining-history-list .mining-history-row")).to_have_count(1)
    expect(page.locator("#mining-newer")).to_be_enabled()
    expect(page.locator("#mining-older")).to_be_disabled()
    page.locator("#mining-comparison-tab").click()
    render(page, cockpit["warning"])
    expect(page.locator("#mining-compare-status")).to_contain_text("storage needs attention")
    expect(page.locator("#mining-compare-body")).not_to_be_visible()
    expect(page.locator("#mining-current-grid")).to_contain_text("20 t")
    render(page, cockpit["waiting"])
    expect(page.locator("#mining-history-tab")).to_have_attribute("aria-pressed","true")
    expect(page.locator("#mining-live-extra")).not_to_be_visible()
    assert page.locator("#mining-live-grid .card").count()==0
    expect(page.locator("#mining-history-list .mining-history-row")).to_have_count(0)
    expect(page.locator("#mining-detail")).not_to_be_visible()
    assert "Synthetic" not in page.locator("#mining-intelligence").inner_text()
    page.locator("#mining-review-tab").click()
    expect(page.locator("#mining-deposit-review")).to_be_visible()
    expect(page.locator("#mining-history-workspace")).not_to_be_visible()
    expect(page.locator("#mining-comparison")).not_to_be_visible()
    expect(page.locator("#mining-deposit-review")).to_contain_text("approve both as distinct")
    page.locator("#mining-open-review").click()
    assert page.evaluate("testRequests.at(-1)")=="open_mining_review"




def expedition_fixture():
    base = fixture()
    base["exploration"] = ["Active", "147", "28", "95,454,000 Cr"]
    base["controls"].update(surveyorActive=True, surveyorAvailable=True)
    def row(kind, time, body="", detail="", amount=None, excluded=False):
        return dict(kind=kind, time=time, system="Synthetic System" if body else "", body=body,
                    detail=detail, amount=amount, excluded=excluded)
    base["expeditionJournal"] = project_expedition({
        "status": "ready", "revision": 11, "index": 0, "expeditionCount": 2,
        "startedAt": "2026-10-01T00:30:00+02:00", "endedAt": None, "category": "all",
        "page": 0, "total": 12, "detailCount": 6,
        "summary": {"systems": 4, "scans": 22, "maps": 6, "specimens": 2, "cartoEstimate": 1234567,
                    "bioBase": 19010800, "unpricedBio": 1, "cartoPaid": 400000, "bioPaid": 95054000},
        "rows": [
            row("bio_sale","2026-10-02T12:05:00Z",amount=95054000),
            row("carto_sale","2026-10-02T12:04:00Z",amount=400000),
            row("bio_collection","2026-10-01T12:03:00Z","Synthetic System A 2","Stratum Tectonicas",19010800),
            row("bio_collection","2026-10-01T12:02:00Z","Synthetic System B 1","Unpriced specimen"),
            row("scan","2026-10-01T12:01:00Z","Synthetic System B 2",amount=300000,excluded=True),
            row("high_value","2026-10-01T12:00:00Z","Synthetic System B 4","High-value candidate"),
            row("codex","2026-10-01T00:31:00+02:00","Synthetic System A 1","Notable stellar phenomena"),
            row("first_system","2026-10-01T00:30:00+02:00","Synthetic System A"),
        ]})
    assert base["expeditionJournal"]["status"] == "ready"
    return base


def expedition_capture(page, data, out, name, width):
    def measure():
        page.evaluate("window.scrollTo(0,0)")
        return page.evaluate("""() => {
          const box=id=>{const el=document.getElementById(id);return el&&el.getClientRects().length?el.getBoundingClientRect():null};
          return {viewport:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
            surveyorY:box('surveyor-control')?.y??null,statsY:box('page-cards')?.y??null,
            recoveryY:box('service-recovery')?.y??null,summaryY:box('journal-summary')?.y??null,
            filtersY:box('journal-filters')?.y??null,filtersBottom:box('journal-filters')?.bottom??null,
            rowsY:box('journal-rows')?.y??null,valuesY:box('journal-estimates')?.y??null};
        }""")
    result = {}
    render(page, data)
    for nav, key in [("Exploration","exploration"),("Expedition Journal","timeline")]:
        page.locator(f'#nav [aria-label="{nav}"]').click()
        result[key] = measure()
        page.screenshot(path=str(out/f"expedition-{key}-{name}-{width}.png"),full_page=True,animations="disabled")
    if page.locator("#journal-values-tab").count():
        page.locator("#journal-values-tab").click()
        result["values"] = measure()
        page.screenshot(path=str(out/f"expedition-values-{name}-{width}.png"),full_page=True,animations="disabled")
        page.locator("#journal-timeline-tab").click()
    if page.locator("#journal-carto-expedition-amount").count():
        # Anonymous portfolio receipt with a broader estimate, an active
        # expedition, and a freshly confirmed baseline; all amounts synthetic.
        sample=copy.deepcopy(data)
        sample["expeditionJournal"]=project_expedition({
            **sample["expeditionJournal"],
            "cartoAudit":{"time":"2026-10-02T12:04:00Z","scope":"portfolio","pages":1,
                         "knownSystems":23,"reportedSystems":0,"priorUnattributed":True,"grouped":True,
                         "estimate":57000000,"base":14000000,"bonus":250000,"paid":14250000},
            "cartoLearning":{"model":"example-model","samples":0,"state":"collecting",
                             "history":[{"at":"2026-10-02T12:10:00Z","qualification":"baseline","receipts":0}]},
            "cartoControls":{"canConfirm":True,"status":"confirmed","rawForecast":0,"forecastModel":"example-model"}})
        render(page,sample)
        page.locator("#journal-carto-tab").click()
        result["cartographics"]=measure()
        assert page.locator("#journal-carto-audit-values").get_by_text("14,250,000 Cr",exact=True).is_visible()
        assert page.locator("#journal-carto-diagnostics").get_attribute("open") is None
        expect(page.locator("#journal-carto-learning-status")).to_contain_text("0 / 5 qualified periods")
        expect(page.locator("#journal-carto-learning-note")).to_contain_text("baseline only")
        expect(page.locator("#journal-carto-forecast")).to_contain_text("0 Cr")
        assert not page.locator("#journal-carto-qualified-period").is_visible()
        assert page.locator("#journal-carto-audit").get_attribute("data-review")=="false"
        page.screenshot(path=str(out/f"expedition-cartographics-{name}-{width}.png"),full_page=True,animations="disabled")
        page.locator("#journal-timeline-tab").click()
        render(page,data)
    return result


def verify_expedition(page, data):
    render(page,data)
    page.locator('#nav [aria-label="Exploration"]').click()
    assert page.locator("#surveyor-service-state").inner_text() == "Active"
    assert page.locator('#page-cards [data-row-name="Lifetime confirmed sales"]').count() == 1
    assert not page.locator("#service-recovery").evaluate("e=>e.open")
    page.locator("#service-recovery summary").click()
    expect(page.locator("#recovery-list")).to_contain_text("Surveyor · Active")
    page.locator("#service-recovery summary").click()
    expect(page.locator("#recovery-list .card")).to_have_count(0)
    paused = copy.deepcopy(data)
    paused["controls"].update(surveyorActive=False,surveyorAvailable=True)
    next(s for s in paused["services"] if s["label"]=="Surveyor").update(state="Paused",tone="muted")
    render(page,paused)
    assert page.locator("#surveyor-toggle").inner_text() == "Enable Surveyor"
    render(page,data)
    page.locator('#nav [aria-label="Expedition Journal"]').click()
    page.evaluate("window.testRequests=[]")
    assert page.locator("#journal-timeline-pane").is_visible() and not page.locator("#journal-values-pane").is_visible()
    assert "2026-09-30" in page.locator("#journal-dates").inner_text()
    assert "22:31:00 UTC" in page.locator("#journal-rows").inner_text()
    assert "Excluded from estimate" in page.locator("#journal-rows").inner_text()
    assert "Base unknown" in page.locator("#journal-rows").inner_text()
    assert page.locator("#journal-rows .journal-entry").count()==8
    page.evaluate("window.originalJournalRow=document.querySelector('#journal-rows .journal-entry')")
    page.locator("#journal-values-tab").click()
    assert page.locator("#journal-summary").is_visible() and page.locator("#journal-values-pane").is_visible()
    assert not page.locator("#journal-timeline-pane").is_visible()
    assert "19,010,800" in page.locator("#journal-estimates").inner_text()
    assert "95,054,000" in page.locator("#journal-payouts").inner_text()
    assert "1 completed specimens without known base values" in page.locator("#journal-unpriced").inner_text()
    render(page,data)
    assert page.locator("#journal-values-pane").is_visible()
    page.locator("#journal-timeline-tab").click()
    assert page.evaluate("originalJournalRow===document.querySelector('#journal-rows .journal-entry')")
    assert page.evaluate("window.testRequests")==[]
    page.locator('#journal-filters [data-filter="biology"]').click()
    assert page.evaluate("window.testRequests")==["journal_filter_biology"]
    page.locator("#journal-values-tab").click()
    loading=copy.deepcopy(data)
    loading["expeditionJournal"]=project_expedition({"status":"loading","revision":12})
    render(page,loading)
    assert page.locator("#journal-refresh").is_disabled()
    assert not page.locator("#journal-content").is_visible()
    observed=copy.deepcopy(data)
    journal=observed["expeditionJournal"]
    journal.update(revision=12,category="biology",total=9,rows=[r for r in journal["rows"] if r["kind"]=="bio_collection"])
    render(page,observed)
    assert page.locator("#journal-values-pane").is_visible()
    page.locator("#journal-timeline-tab").click()
    assert page.locator('#journal-filters [data-filter="biology"]').get_attribute("aria-pressed")=="true"
    assert page.locator("#journal-next").is_enabled()
    page.locator("#journal-next").click()
    assert page.evaluate("window.testRequests")==["journal_filter_biology","journal_next"]
    # New owner must not inherit the previous pane, rows or values.
    other=copy.deepcopy(observed)
    other["commander"]="Other Synthetic Commander"
    other["expeditionJournal"]=project_expedition({"status":"idle","revision":12})
    render(page,other)
    assert not page.locator("#journal-content").is_visible()
    assert page.locator("#journal-rows").evaluate("e=>e.childElementCount")==0
    assert page.locator("#journal-payouts").evaluate("e=>e.childElementCount")==0
    assert page.locator("#journal-refresh").is_enabled()
    assert page.locator("#journal-title").inner_text()=="Expedition journal"
    # Accuracy is visible without an active expedition, never presented as
    # a proven model error for anonymous/paginated or previously unresolved sales.
    audit={"time":"2026-10-02T12:04:00Z","scope":"named","pages":1,
           "knownSystems":2,"reportedSystems":2,"priorUnattributed":False,"grouped":False,
           "estimate":2500000,"base":1000000,"bonus":500000,"paid":1700000}
    checked=copy.deepcopy(data)
    checked["expeditionJournal"]=project_expedition({**checked["expeditionJournal"],"cartoAudit":audit})
    render(page,checked)
    assert not page.locator("#journal-carto-audit").is_visible()
    page.locator("#journal-carto-tab").click()
    expect(page.locator("#journal-carto-audit")).to_be_visible()
    expect(page.locator("#journal-carto-audit-result")).to_contain_text("Review recommended")
    expect(page.locator("#journal-carto-audit-values")).to_contain_text("1,700,000 Cr")
    expect(page.locator("#journal-carto-expedition-title")).to_contain_text("Active expedition")
    expect(page.locator("#journal-carto-expedition-amount")).to_have_text("1,234,567 Cr")
    expect(page.locator("#journal-carto-portfolio-amount")).to_have_text("2,500,000 Cr")
    expect(page.locator("#journal-carto-scope-status")).to_contain_text("Matching scope")
    assert not page.locator("#journal-carto-diagnostics").is_visible()
    assert page.locator("#journal-carto-audit").get_attribute("data-review")=="true"
    assert not page.locator("#journal-timeline-pane").is_visible()
    assert not page.locator("#journal-values-pane").is_visible()
    # A selected archived expedition is labelled independently of the most
    # recent live receipt; the value is never used to calculate sale accuracy.
    archived=copy.deepcopy(checked)
    archived["expeditionJournal"].update(index=1,endedAt="2026-10-01T14:00:00Z")
    archived["expeditionJournal"]["summary"]["cartoEstimate"]=7654321
    render(page,archived)
    expect(page.locator("#journal-carto-expedition-title")).to_contain_text("Archived expedition")
    expect(page.locator("#journal-carto-expedition-amount")).to_have_text("7,654,321 Cr")
    expect(page.locator("#journal-carto-audit-values")).to_contain_text("1,700,000 Cr")
    page.locator("#journal-timeline-tab").click()
    assert not page.locator("#journal-carto-audit").is_visible()
    # Another observed sale is a different diagnostic scope; existing expedition
    # records are not required to display it.
    checked["expeditionJournal"]=project_expedition({"status":"no_expeditions","revision":13,
        "cartoAudit":{**audit,"scope":"portfolio","reportedSystems":0,"pages":3,"grouped":True,"priorUnattributed":True}})
    render(page,checked)
    expect(page.locator("#journal-carto-audit")).to_be_visible()
    expect(page.locator("#journal-carto-scope-status")).to_contain_text("Unverified scope")
    expect(page.locator("#journal-carto-audit-result")).to_contain_text("not a measurement of estimation error")
    expect(page.locator("#journal-carto-audit-coverage")).to_contain_text("Earlier sales")
    expect(page.locator("#journal-carto-audit-date")).to_contain_text("3 receipts")
    expect(page.locator("#journal-carto-expedition-amount")).to_have_text("—")
    assert page.locator("#journal-carto-diagnostics").get_attribute("open") is None
    assert "800,000 Cr" not in page.locator("#journal-carto-audit-values").inner_text()
    page.locator("#journal-carto-diagnostics summary").click()
    expect(page.locator("#journal-carto-diagnostic-values")).to_contain_text("800,000 Cr")
    render(page,checked)
    assert page.locator("#journal-carto-diagnostics").get_attribute("open") is not None
    # A new receipt lacking complete earnings is not treated as zero, and
    # must clear the diagnostic amount and prior disclosure state.
    missing=copy.deepcopy(checked)
    missing["expeditionJournal"]["cartoAudit"].update(time="2026-10-03T12:04:00Z",paid=None)
    render(page,missing)
    assert not page.locator("#journal-carto-diagnostics").is_visible()
    assert page.locator("#journal-carto-diagnostic-values").evaluate("e=>e.childElementCount")==0
    expect(page.locator("#journal-carto-audit-values").get_by_text("—",exact=True)).to_be_visible()
    render(page,checked)
    assert page.locator("#journal-carto-diagnostics").get_attribute("open") is None
    assert page.locator("#journal-carto-audit").get_attribute("data-review")=="false"
    assert not page.locator("#journal-content").is_visible()
    learning={"model":"example-model","samples":5,"state":"adjusted_preview","medianRatio":.75,"factor":.875,
              "history":[{"at":"2026-10-02T12:10:00Z","qualification":"qualified","estimate":2000000,
                          "base":1500000,"bonus":0,"paid":1500000,"receipts":3,"unpriced":0}]}
    checked["expeditionJournal"]=project_expedition({**checked["expeditionJournal"],"cartoLearning":learning,
        "cartoControls":{"canConfirm":True,"status":"idle","rawForecast":10000000,"forecastModel":"example-model"}})
    render(page,checked)
    expect(page.locator("#journal-carto-forecast")).to_contain_text("8,750,000 Cr")
    expect(page.locator("#journal-carto-learning-status")).to_contain_text("5 qualified periods")
    expect(page.locator("#journal-carto-qualified-period")).to_be_visible()
    expect(page.locator("#journal-carto-qualified-values")).to_contain_text("2,000,000 Cr")
    expect(page.locator("#journal-carto-qualified-values")).to_contain_text("1,500,000 Cr")
    expect(page.locator("#journal-carto-qualified-result")).to_contain_text("500,000 Cr (33.3%)")
    expect(page.locator("#journal-carto-scope-status")).to_contain_text("Unverified scope")
    page.evaluate("window.testRequests=[]")
    page.locator("#journal-carto-confirm").click()
    assert page.evaluate("window.testRequests")==["carto_confirm_empty"]
    checked["expeditionJournal"]["cartoControls"].update(canConfirm=False,status="pending",forecastModel="different-model")
    render(page,checked)
    expect(page.locator("#journal-carto-feedback")).to_contain_text("Recording confirmed")
    assert page.locator("#journal-carto-confirm").is_disabled()
    assert page.locator("#journal-carto-forecast").evaluate("e=>e.childElementCount")==0
    render(page,other)
    assert not page.locator("#journal-carto-audit").is_visible()
    assert page.locator("#journal-carto-audit-values").evaluate("e=>e.childElementCount")==0
    assert page.locator("#journal-carto-diagnostic-values").evaluate("e=>e.childElementCount")==0
    assert not page.locator("#journal-carto-qualified-period").is_visible()
    assert page.locator("#journal-carto-qualified-values").evaluate("e=>e.childElementCount")==0
    expect(page.locator("#journal-carto-expedition-amount")).to_have_text("—")
    expect(page.locator("#journal-carto-portfolio-amount")).to_have_text("—")


def journal_timeout_setup(page,data):
    render(page,data)
    page.locator('#nav [aria-label="Expedition Journal"]').click()
    page.evaluate("""() => {
      window.journalRequests=[];window.testRequests=[];
      window.pywebview.api.request=action=>{testRequests.push(action);return new Promise((resolve,reject)=>journalRequests.push({resolve,reject}))}
    }""")
    # Expire the owner frame BEFORE requesting a refresh.
    page.clock.run_for(7000)
    assert page.locator("#journal-refresh").is_enabled()
    page.locator("#journal-refresh").click()
    assert page.locator("#journal-refresh").is_disabled()
    page.clock.run_for(6000)
    return {"timeout": "No journal response yet" in page.locator("#journal-status").inner_text(),
            "retryEnabled":page.locator("#journal-refresh").is_enabled()}


def verify_journal_timeout(page,data):
    result=journal_timeout_setup(page,data)
    assert result=={"timeout":True,"retryEnabled":True},result
    page.locator("#journal-refresh").click()
    assert page.evaluate("window.testRequests")==["journal_refresh","journal_refresh"]
    page.evaluate("""async () => {journalRequests[0].resolve(false);await Promise.resolve()}""")
    assert page.locator("#journal-refresh").is_disabled()
    assert "Reading local" in page.locator("#journal-status").inner_text()
    # A heartbeat with the same previously observed revision doesn't acknowledge.
    render(page,data)
    assert page.locator("#journal-refresh").is_disabled()
    loading=copy.deepcopy(data)
    loading["expeditionJournal"]=project_expedition({"status":"loading","revision":12})
    render(page,loading)
    assert page.locator("#journal-refresh").is_disabled()
    observed=copy.deepcopy(data)
    observed["expeditionJournal"]["revision"]=12
    render(page,observed)
    assert page.locator("#journal-refresh").is_enabled()
    assert page.locator("#journal-status").inner_text()==""
    page.evaluate("journalRequests[1].resolve(true)")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("scout-dashboard-screenshots"))
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = fixture()
    comms = comms_fixture()
    hud = hud_fixture()
    activity = activity_fixture()
    settings = settings_fixture()
    engineering = engineering_fixture()
    cockpit = cockpit_fixture()
    expedition = expedition_fixture()
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for size in SIZES:
            width = size[0]
            item = {"width": width, "height": size[1]}
            if args.baseline:
                old, errors = load(browser, args.baseline, size, data)
                item["before"] = capture(old, args.output, f"dashboard-before-{width}")
                item["commsBefore"] = comms_capture(old, comms, args.output, "before", width)
                item["hudBefore"] = hud_capture(old, hud, args.output, "before", width)
                item["activityBefore"] = activity_capture(old, activity, args.output, "before", width)
                item["settingsBefore"] = settings_capture(old, settings, args.output, "before", width)
                item["engineeringBefore"] = engineering_capture(old, engineering, args.output, "before", width)
                item["cockpitBefore"] = cockpit_capture(old, cockpit, args.output, "before", width)
                item["expeditionBefore"] = expedition_capture(old, expedition, args.output, "before", width)
                assert not errors, errors
                old.close()
                if width == 1250:
                    clock_page, clock_errors = load(browser, args.baseline, size, data, clock=True)
                    item["settingsTimeoutBefore"] = settings_request_setup(clock_page, settings)
                    assert not clock_errors, clock_errors
                    clock_page.close()
                    journal_page, journal_errors = load(browser, args.baseline, size, data, clock=True)
                    item["journalTimeoutBefore"] = journal_timeout_setup(journal_page, expedition)
                    assert not journal_errors, journal_errors
                    journal_page.close()
            page, errors = load(browser, HTML, size, data)
            item["after"] = capture(page, args.output, f"dashboard-after-{width}")
            assert item["after"]["scrollWidth"] <= item["after"]["viewport"] + 2, item
            assert page.locator("#services .service-cell").count() == 8
            assert page.locator(".instrument-panel").bounding_box()["y"] < size[1], item
            assert item["after"]["flight"]["y"] < item["after"]["services"]["y"], item
            if args.baseline and item["before"]["services"]["y"] > item["before"]["flight"]["y"]:
                # Subsequent passes may leave the already compact Dashboard unchanged.
                assert item["after"]["services"]["h"] <= item["before"]["services"]["h"] + 1, item
            # Long real service states plus long identities and an active
            # warning must remain contained at the minimum native size.
            stress = copy.deepcopy(data)
            stress.update(ship="Synthetic very long vessel designation " + "X"*55,
                          health="ATTENTION REQUIRED", tone="warn")
            stress["services"][5].update(state="Journal coverage unverified",tone="warn",detail="Current journal continuity needs review; existing observations remain, no automatic retry.")
            stress["telemetry"].update(fuelMain=15.99, cargo=135, cargoPartial=True)
            render(page, stress)
            assert dimensions(page)["scrollWidth"] <= dimensions(page)["viewport"]+2
            assert "continuity needs review" in page.locator("#service-alerts").inner_text()
            if width in (880,1250):
                item["warning"] = capture(page, args.output, f"dashboard-warning-{width}")
            render(page, data)
            linked=copy.deepcopy(data)
            linked["communityLinks"]={"system":data["system"],"station":"Synthetic dock & <literal>"}
            render(page,linked)
            expect(page.locator("#current-station")).to_have_text("Synthetic dock & <literal>")
            assert dimensions(page)["scrollWidth"] <= dimensions(page)["viewport"]+2
            for button in ("#inara-system","#edsm-system","#inara-station"):
                expect(page.locator(button)).to_be_enabled()
            if width==1250:
                assert page.evaluate("window.testRequests")==[]
                for button in ("#inara-system","#edsm-system","#inara-station"):
                    page.locator(button).click()
                assert page.evaluate("window.testRequests")==["community_inara_system","community_edsm_system","community_inara_station"]
                page.evaluate("window.testRequests=[]")
            linked["communityLinks"]["station"]=""
            render(page,linked)
            expect(page.locator("#docked-station")).to_be_hidden()
            expect(page.locator("#inara-system")).to_be_enabled()
            render(page,data)
            expect(page.locator("#system-links")).to_be_hidden()
            expect(page.locator("#inara-station")).to_be_disabled()
            if width == 1250:
                verify_states(page, data)
            assert not errors, errors
            item["commsAfter"] = comms_capture(page, comms, args.output, "after", width)
            for tab, geometry in item["commsAfter"].items():
                assert geometry["scrollWidth"] <= geometry["viewport"]+2, geometry
                if args.baseline:
                    assert geometry["controlsY"] <= item["commsBefore"][tab]["controlsY"] + 1, item
            assert item["commsAfter"]["Reporting"]["feedY"] is None
            if width == 1250:
                verify_comms(page, comms)
            item["hudAfter"] = hud_capture(page, hud, args.output, "after", width)
            assert item["hudAfter"]["scrollWidth"] <= item["hudAfter"]["viewport"]+2, item
            assert item["hudAfter"]["launchY"] is None, item
            if args.baseline:
                # Later passes preserve the already-qualified compact HUD page.
                assert item["hudAfter"]["profileY"] <= item["hudBefore"]["profileY"] + 1, item
            if width == 1250:
                verify_hud(page, hud)
            item["activityAfter"] = activity_capture(page, activity, args.output, "after", width)
            assert item["activityAfter"]["scrollWidth"] <= item["activityAfter"]["viewport"]+2, item
            assert item["activityAfter"]["closedLabelUpdated"], item
            if args.baseline:
                assert item["activityAfter"]["rowY"] <= item["activityBefore"]["rowY"] + 1, item
                assert item["activityAfter"]["totalsH"] <= item["activityBefore"]["totalsH"] + 1, item
            if width == 1250:
                verify_activity(page, activity)
            item["settingsAfter"] = settings_capture(page, settings, args.output, "after", width)
            assert item["settingsAfter"]["scrollWidth"] <= item["settingsAfter"]["viewport"]+2, item
            if args.baseline:
                assert item["settingsAfter"]["updateY"] <= item["settingsBefore"]["updateY"]+1, item
            if width == 1250:
                clock_page, clock_errors = load(browser, HTML, size, data, clock=True)
                item["settingsTimeoutAfter"] = verify_settings(clock_page, settings)
                assert not clock_errors, clock_errors
                clock_page.close()
            item["engineeringAfter"] = engineering_capture(page, engineering, args.output, "after", width)
            for pane, geometry in item["engineeringAfter"].items():
                assert geometry["scrollWidth"] <= geometry["viewport"]+2, geometry
                assert geometry["workspaceBottom"] <= size[1], geometry
                assert (geometry["editorY"] is not None) == (pane == "upgrades"), geometry
                assert (geometry["materialsY"] is not None) == (pane == "materials"), geometry
                assert (geometry["itineraryY"] is not None) == (pane == "workshops"), geometry
            if args.baseline and "materials" not in item["engineeringBefore"]:
                assert item["engineeringAfter"]["materials"]["materialsY"] < item["engineeringBefore"]["upgrades"]["materialsY"], item
                assert item["engineeringAfter"]["workshops"]["itineraryY"] < item["engineeringBefore"]["upgrades"]["itineraryY"], item
            if width == 1250:
                verify_engineering(page, engineering)
            item["cockpitAfter"] = cockpit_capture(page, cockpit, args.output, "after", width)
            for pane, geometry in item["cockpitAfter"].items():
                assert geometry["scrollWidth"] <= geometry["viewport"]+2, geometry
            flight = item["cockpitAfter"]["flight"]
            hist = item["cockpitAfter"]["history"]
            compare = item["cockpitAfter"]["comparison"]
            assert flight["nextY"] < size[1] and flight["recoveryY"] > flight["nextY"], flight
            assert hist["workspaceY"] < size[1] and hist["compareY"] is None, hist
            assert hist["listH"] <= 282 and hist["listScroll"] > hist["listH"], hist
            assert compare["historyY"] is None and compare["detailY"] is None, compare
            assert page.evaluate("""() => {
              const tracks=[...document.querySelectorAll('#mining-comparison .mining-rate-track')];
              return tracks.length>0&&tracks.every(track=>{
                const r=track.getBoundingClientRect(),bar=track.firstElementChild.getBoundingClientRect(),
                  row=track.closest('.mining-compare-line').getBoundingClientRect();
                return r.height===5&&bar.height<=r.height&&bar.width<=r.width+.5&&r.bottom<=row.bottom+.5;
              });
            }"""), compare
            if args.baseline and "comparison" not in item["cockpitBefore"]:
                assert flight["nextY"] < item["cockpitBefore"]["flight"]["nextY"], item
                assert hist["detailY"] < item["cockpitBefore"]["history"]["detailY"], item
            if width == 1250:
                verify_cockpit(page, cockpit)
            item["expeditionAfter"] = expedition_capture(page, expedition, args.output, "after", width)
            for pane, geometry in item["expeditionAfter"].items():
                assert geometry["scrollWidth"] <= geometry["viewport"]+2, geometry
            exp = item["expeditionAfter"]["exploration"]
            journal = item["expeditionAfter"]["timeline"]
            values = item["expeditionAfter"]["values"]
            assert exp["statsY"] is not None and exp["statsY"] < exp["recoveryY"], exp
            assert journal["filtersBottom"] <= size[1] and journal["valuesY"] is None, journal
            assert values["filtersY"] is None and values["rowsY"] is None and values["valuesY"] < size[1], values
            if args.baseline:
                assert journal["filtersY"] <= item["expeditionBefore"]["timeline"]["filtersY"]+1, item
            if width == 1250:
                verify_expedition(page, expedition)
                journal_page, journal_errors = load(browser, HTML, size, data, clock=True)
                item["journalTimeoutAfter"] = verify_journal_timeout(journal_page, expedition)
                assert not journal_errors, journal_errors
                journal_page.close()
            assert not errors, errors
            page.close()
            results.append(item)
        browser.close()
    (args.output/"geometry.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print(json.dumps(results,indent=2))


if __name__ == "__main__":
    main()
