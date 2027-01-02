"""Qualify the paired HUD profile workspaces in a real browser, offline."""
from copy import deepcopy
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import io
import json
import os
import shutil
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "downloads/mongrel-hud"))
import mongrel_hud as hud

COMBAT = [
    "combatLoadoutCard", "combatLoadoutIntelCard", "combatCurrentTargetCard",
    "combatBountyCard", "combatOwnShipCard", "combatCargoCard",
    "ravenCartPanel", "commoditySourcingPanel", "combatTradeCard",
    "combatFactionCard", "combatOrdersCard",
]
EXPLORATION = [
    "surveyorExpeditionCard", "surveyorDirectorCard", "surveyorBioCard",
    "surveyorLogSettings", "surveyorSourcesCard",
]
WIDTHS = (390, 768, 1024)
SCREENSHOTS = Path(os.environ["HUD_PROFILE_SCREENSHOTS"]) if os.environ.get("HUD_PROFILE_SCREENSHOTS") else None

with TemporaryDirectory() as tmp:
    store = hud.LocalStore(Path(tmp) / "state.json")
    with patch.object(threading.Thread, "start"), patch.multiple(
        hud.MongrelHudApp, _restore_scheduled_voice=lambda self: None,
        _refresh_voice_pack_status=lambda self: None, _ensure_voice_worker=lambda self: None,
    ):
        app = hud.MongrelHudApp(store, (ROOT / "downloads/mongrel-hud/controller.html").read_text(encoding="utf-8"))
    app.pin = "012345"
    # Synthetic qualified observation. No real game session, external provider
    # request, overlay mutation or target scan is needed to test the controller.
    system = "NGC 2546 Sector EW-U c16-0"
    scout = {
        "sessionId": "profile-layout-fixture", "commander": "Fixture",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "system": {"name": system, "address": 12345},
        "ship": {"name": "Fixture Exploration Ship", "type": "Caspian Explorer"},
        "status": {}, "navigation": {"active": False},
        "target": {"pilotName": "Combat target fixture", "ship": "Krait Mk II",
                   "legalStatus": "Wanted", "bounty": 12345678,
                   "subsystem": {"name": "Power Plant"}, "shieldHealth": 48, "hullHealth": 76},
        "siteFeed": {"alerts": [
            {"id": "a", "type": "faction", "title": "Faction influence update", "detail": "Example alert", "indicator": "amber"},
            {"id": "b", "type": "orders", "title": "Daily Order update", "detail": "Example order", "indicator": "cyan"},
        ]},
        "siteFeedStatus": {"ok": True},
        "exploration": {"system": {"name": system, "address": 12345},
                        "currentSystemEstimate": 234567890, "expedition": {
                            "active": True, "estimate": 1234567890,
                            "countedScans": 113, "countedMaps": 25,
                        },
                        "targetDirector": {"schema": 1, "mappingTotal": 1, "bioIncompleteTotal": 1,
                            "bioTotal": 1, "mappingUnvalued": 0,
                            "mappingTargets": [{"name": system+" A 4", "rank": 1,
                                "dssGainMin": 1243000, "dssGainMax": 1587000,
                                "planetClass": "High metal content body", "distanceLs": 1047, "bioSignals": 4}],
                            "bioTargets": [{"name": system+" A 4", "signals": 4, "completed": 1,
                                "remainingSignals": 3, "distanceLs": 1047, "coverage": "partial",
                                "bioBaseMin": 2345000, "bioBaseMax": 12345000}]},
                        "exobiology": {"biologicalBodies": [{"bodyId": 4, "bodyName": system+" A 4",
                            "signals": 4, "confirmedGenuses": ["Bacterium", "Stratum"],
                            "sampledSpecies": [{"species": "Stratum Tectonicas", "speciesId": "stratum",
                                "samples": 2, "completed": False, "estimatedBaseValue": 19010800}],
                            "genusOverview": [
                                {"species": "Bacterium Cerbrus", "exact": True, "sampleComplete": True,
                                 "minBase": 1689800, "maxBase": 1689800},
                                {"species": "Stratum Tectonicas", "exact": True,
                                 "minBase": 19010800, "maxBase": 19010800},
                                {"genus": "Frutexa", "minBase": 1632500, "maxBase": 10326000},
                            ]}]}
                        },
    }
    with patch.object(hud.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(scout).encode())),             patch.object(app, "poll_scout_events"), patch.object(hud.time, "sleep", side_effect=InterruptedError):
        try:
            app.poll_scout()
        except InterruptedError:
            pass
    assert app.snapshot.connected
    layout = deepcopy(app.layout_snapshot())
    server = ThreadingHTTPServer(("127.0.0.1", 0), hud.make_handler(app))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as pw:
            # Use job-installed Chromium in CI; support distro Chromium locally.
            executable = os.environ.get("HUD_CHROMIUM") or (None if Path(pw.chromium.executable_path).exists() else shutil.which("chromium"))
            browser = pw.chromium.launch(headless=True, executable_path=executable)
            page = browser.new_page(viewport={"width": 768, "height": 1024}, is_mobile=True, has_touch=True)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("**/api/mining-browser/**", lambda r: r.fulfill(json={"ok": False, "error": "offline_fixture"}))
            # Block every external provider at the browser boundary as well.
            page.route("https://**/*", lambda r: r.abort())
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.locator("#pin").fill("012345")
            page.locator("#pairButton").click()
            page.locator("#pair").wait_for(state="hidden")
            page.wait_for_function("document.getElementById('combatButton').classList.contains('active')")
            assert page.locator("#overlayOptions").evaluate("(e)=>!e.open")
            assert page.locator("#hudNotes").count() == 1
            assert page.locator(".controller-tabs button").all_text_contents()==[
                "FLIGHT DECK","SHIP CONTROLS","DATA DISPLAY","CARRIER COMMS","LOGS & HEALTH"]
            assert page.locator(".controller-tabs button[aria-pressed=true]").get_attribute("id")=="hudTabButton"
            assert page.locator("[data-profile][aria-pressed=true]").get_attribute("id")=="combatButton"
            # A failure must be visible in the flight deck, not inside the
            # closed overlay drawer, and must not claim a new active profile.
            page.route("**/api/profile",lambda r:r.fulfill(status=409,json={"ok":False,"error":"fixture_profile_failure"}))
            page.locator("#surfaceButton").click()
            page.wait_for_function("document.getElementById('profileNotice').textContent.includes('Profile switch failed')")
            assert page.locator("#profileNotice").is_visible()
            assert page.locator("#profileNotice").get_attribute("data-tone")=="attention"
            assert page.locator("#overlayOptions").evaluate("(e)=>!e.open")
            assert store.data["profile"]=="combat"
            assert page.locator("[data-profile][aria-pressed=true]").get_attribute("id")=="combatButton"
            assert page.locator("#flightJumpsCombat").is_visible() and page.locator("#flightJumpsSurface").is_hidden()
            page.unroute("**/api/profile")
            # Preserve explicit incompleteness on the pilot's status control,
            # while moving the full explanation into one-tap diagnostics.
            # The next ordinary paired state poll surfaces this observation.
            app.scout_event_status="Event history incomplete; missing events not reconstructed"
            page.wait_for_function("document.getElementById('connection').textContent==='Scout connected · Activity history incomplete'")
            assert "missing events not reconstructed" in page.locator("#flightLinkDetail").text_content()
            page.locator("#connectionControl").click()
            assert page.locator("#intelTab").is_visible()
            assert page.locator("#intelHealth").evaluate("(e)=>e.open")
            assert page.locator("#flightLinkDetail").is_visible()
            assert page.locator(".controller-tabs button[aria-pressed=true]").get_attribute("id")=="intelTabButton"
            assert page.evaluate("document.activeElement===document.querySelector('#intelHealth>summary')")
            page.locator("#hudTabButton").click()
            assert page.locator("#hudTab").is_visible()
            app.scout_event_status="Event queue synchronized"
            page.wait_for_function("document.getElementById('connection').textContent==='Scout connected'")
            assert page.locator("#connectionControl").get_attribute("data-tone")=="live"
            assert page.locator("#combatPanel .profile-group-grid > .card").evaluate_all("(els)=>els.map(e=>e.id)") == ["axEquipmentCard", *COMBAT]
            assert page.locator("#axEquipmentCard").is_hidden()
            assert page.locator("#explorationPanel .profile-group-grid > .card").evaluate_all("(els)=>els.map(e=>e.id)") == EXPLORATION

            def shortcuts(name):
                group="combat" if name=="ax" else name
                root=page.locator("#flightTaskNav .flight-task-jumps:visible")
                assert root.count()==1 and root.get_attribute("id")=="flightJumps"+group.title()
                assert page.locator("#flightTaskNav").bounding_box()["y"] < page.locator("#overlayOptions").bounding_box()["y"]
                for button in root.locator("button").all():
                    assert button.evaluate("n=>n.getBoundingClientRect().height>=44 && n.scrollWidth<=n.clientWidth+1")
                    dest=button.get_attribute("aria-controls")
                    assert dest==button.get_attribute("data-profile-jump") and page.locator("#"+dest).is_visible()
                assert page.locator("#flightSharedNav button").count()==3
                assert page.locator("#flightSharedNav button").evaluate_all("(els)=>els.every(n=>n.getBoundingClientRect().height>=44&&n.scrollWidth<=n.clientWidth+1)")

            def jump(target,shared=False):
                area="#flightSharedNav" if shared else "#flightTaskNav"
                url=page.url
                before=store.data["profile"];before_layout=app.layout_snapshot()
                page.locator(area+' [data-profile-jump="'+target+'"]:visible').tap()
                assert page.url==url and store.data["profile"]==before and app.layout_snapshot()==before_layout
                if shared:
                    assert page.locator("#"+target).evaluate("n=>n.open && document.activeElement===n.querySelector('summary')")
                else:
                    assert page.evaluate("document.activeElement.id")==target

            def profile(name):
                page.locator(f"#{name}Button").click()
                page.wait_for_function("(p)=>document.getElementById(p+'Button').classList.contains('active')", arg=name)
                assert store.data["profile"] == name
                assert page.locator("[data-profile][aria-pressed=true]").get_attribute("id")==name+"Button"
                page.wait_for_function("document.getElementById('profileNotice').getAttribute('data-tone')==='confirmed'")
                assert page.locator("#profileNotice").get_attribute("data-tone")=="confirmed"
                assert page.locator("#profileNotice").evaluate("(e)=>getComputedStyle(e).clipPath==='inset(50%)'")
                for p in ("combat", "exploration", "surface", "navigation"):
                    assert page.locator(f"#{p}Panel").is_visible() == (p == name)
                assert page.locator("#ravenCartPanel").is_visible() == (name == "combat")
                assert page.locator("#commoditySourcingPanel").is_visible() == (name == "combat")
                assert page.locator("#hudNotesCard").is_visible()
                shortcuts(name)

            def responsive(ids, width):
                dimensions=page.evaluate("({scroll:document.documentElement.scrollWidth, viewport:document.documentElement.clientWidth})")
                assert dimensions["scroll"]<=width+1 and dimensions["viewport"]<=width+1, (width, dimensions)
                for id in ids:
                    card = page.locator("#" + id)
                    assert card.is_visible()
                    assert card.evaluate("(e)=>e.scrollWidth<=e.clientWidth+1"), f"{id} overflow at {width}"
                notes = page.locator("#hudNotesCard").bounding_box()
                last = page.locator("#" + ids[-1]).bounding_box()
                assert notes["y"] >= last["y"] + last["height"] - 1
                assert page.locator(".profile-jumps:visible button").evaluate_all("(els)=>els.every(e=>e.getBoundingClientRect().height>=44)")
                assert page.locator("#hudTab>.profiles button").evaluate_all("(els)=>els.every(e=>e.getBoundingClientRect().height>=44)")
                assert page.locator(".controller-tabs button,#connectionControl").evaluate_all(
                    "(els)=>els.every(e=>e.getBoundingClientRect().height>=44&&e.scrollWidth<=e.clientWidth+1)")
                assert page.locator(".controller-tabs button[aria-pressed=true]").get_attribute("id")=="hudTabButton"

            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 1024})
                profile("combat")
                responsive(COMBAT, width)
                current = page.locator("#combatCurrentTargetCard").bounding_box()
                bounty = page.locator("#combatBountyCard").bounding_box()
                if width > 740:
                    assert abs(current["y"] - bounty["y"]) < 2 and bounty["x"] > current["x"]
                else:
                    assert bounty["y"] >= current["y"] + current["height"] - 1
                # Navigation shortcut scrolls to the existing card, never changes
                # the paired URL or overlay settings, and supports keyboard focus.
                before_url = page.url
                jump("combatLogistics")
                assert page.url == before_url
                assert page.evaluate("document.activeElement.id") == "combatLogistics"
                page.locator("#hudNotes").fill("Unsaved layout test note")
                if SCREENSHOTS:
                    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
                    page.evaluate("scrollTo(0,0)")
                    page.screenshot(path=str(SCREENSHOTS / f"combat-{width}.png"), full_page=True)
                profile("exploration")
                responsive(EXPLORATION, width)
                assert page.locator("#hudNotes").input_value() == "Unsaved layout test note"
                assert page.locator("#surveyorExpeditionStatus").inner_text().startswith("ACTIVE")
                assert "1,234,567,890" in page.locator("#surveyorExpeditionEstimate").inner_text()
                # Setup foldouts start collapsed: active work stays above settings.
                assert not page.locator("#surveyorSourcesCard details[open]").count()
                if SCREENSHOTS:
                    page.evaluate("scrollTo(0,0)")
                    page.screenshot(path=str(SCREENSHOTS / f"exploration-{width}.png"), full_page=True)
                for detail in page.locator("#explorationPanel details").all():
                    if not detail.evaluate("(e)=>e.open"):
                        detail.locator("summary").first.click()
                    assert detail.evaluate("(e)=>e.open")
                assert page.locator("#directorListRows .director-list-row").count() == 2
                assert page.locator("#surveyorBioCandidates").inner_text().find("Stratum Tectonicas") >= 0
                # Long genus ranges must not crush species names into a narrow
                # column even when the entire card has no horizontal overflow.
                genus = page.locator("#surveyorBioCandidates .bio-roster-range").first
                label = genus.locator(":scope > div").bounding_box()
                value = genus.locator(":scope > strong").bounding_box()
                if width <= 600:
                    assert value["y"] >= label["y"] + label["height"] - 1
                    assert label["width"] >= genus.bounding_box()["width"] - 2
                else:
                    assert label["width"] >= 120

                if SCREENSHOTS:
                    page.evaluate("scrollTo(0,0)")
                    page.screenshot(path=str(SCREENSHOTS / f"exploration-open-{width}.png"), full_page=True)
                for field in ("surveyorMark", "surveyorUndo", "surveyorIncludePrevious", "directorMode",
                              "directorSearch", "surveyorCommunityToggle", "surveyorEDDPort",
                              "surveyorQuoteSystem", "surveyorLogLimit"):
                    assert page.locator("#" + field).is_visible(), field
                responsive(EXPLORATION, width)
                # The periodic state refresh must leave open details and draft
                # Notes intact. This also exercises the actual paired data route.
                page.wait_for_timeout(1250)
                assert page.locator("#surveyorSourcesCard details[open]").count() == 3
                assert page.locator("#hudNotes").input_value() == "Unsaved layout test note"
                # Close the open tools before testing the next viewport.
                for detail in reversed(page.locator("#explorationPanel details[open]").all()):
                    detail.locator("summary").first.click()
                profile("navigation")
                assert page.locator("#routeDirectorCard").is_visible()
                jump("routeDirectorCard")
                if width==768:
                    for target in ("personalBookmarksOptions","squadBookmarksOptions","coordinateNavigationOptions"):
                        jump(target,True)
                        page.locator("#"+target+" summary").first.click()
                    assert page.locator("#hudNotes").input_value()=="Unsaved layout test note"
                profile("surface")
                assert page.locator("#miningBrowserCard").is_visible()
                jump("reportDepositCard")
                assert app.layout_snapshot() == layout, "Profile controller changed overlay preferences"
            # Exercise the actual AX card on all tablet/phone widths using the
            # same projection as the Advanced candidate. Preserve the above
            # Combat and Exploration checks rather than loosening card order.
            sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
            from advanced_controller import attach_profile_dashboard
            base_state=app.controller_state
            app.controller_state=lambda:attach_profile_dashboard(base_state())
            stamp=datetime.now(timezone.utc).isoformat()
            with app.lock:
                app.snapshot.data={**scout,"source":"standalone-scout-hud-compatibility",
                    "supportedCapabilities":["axEquipment"],
                    "ship":{"shipId":99,"type":"Chieftain","name":"Fixture Long Range AX Challenger"},
                    "axEquipment":{"shipId":99,"shipType":"Chieftain","shipName":"Fixture Long Range AX Challenger","observedAt":stamp,
                        "groups":{"offense":[{"name":"Guardian Gauss Cannon","count":4}],
                                  "defense":[{"name":"Caustic Sink Launcher","count":2},{"name":"Shutdown Field Neutraliser","count":1}],
                                  "special":[{"name":"Enhanced Xeno Scanner","count":1}]}}}
            page.locator("#axButton").click()
            page.wait_for_function("document.getElementById('axEquipmentGroups').textContent.includes('Guardian Gauss Cannon')")
            assert page.locator("[data-profile][aria-pressed=true]").get_attribute("id")=="axButton"
            assert page.locator("#combatLoadoutCard").is_hidden()
            assert page.locator("#combatLoadoutIntelCard").is_hidden()
            assert page.locator("#combatBountyCard").is_hidden()
            assert page.locator("#axHardpoints").inner_text()=="Not observed"
            for width in WIDTHS:
                page.set_viewport_size({"width":width,"height":1024})
                shortcuts("ax")
                assert "AX equipment" in page.locator("#combatEngagementJump").inner_text()
                jump("combatEngagement")
                card=page.locator("#axEquipmentCard")
                assert card.is_visible() and card.evaluate("(e)=>e.scrollWidth<=e.clientWidth+1")
                assert page.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1")
                if SCREENSHOTS:
                    page.evaluate("scrollTo(0,0)")
                    card.screenshot(path=str(SCREENSHOTS/f"ax-{width}.png"))
            assert app.layout_snapshot()==layout
            profile("combat")
            assert page.locator("#axEquipmentCard").is_hidden()
            assert page.locator("#combatLoadoutCard").is_visible()
            # Real phone/tablet layout, with long names and full-width counts.
            stamp=datetime.now(timezone.utc).isoformat()
            with app.lock:
                app.snapshot.data={**scout,"source":"standalone-scout-hud-compatibility",
                    "supportedCapabilities":["footEquipment","footBackpack","footMissions"],
                    "status":{"timestamp":stamp,"association":"current_journal_session","systemAddress":12345,
                        "flags":(1<<21)|(1<<22),"flags2":1|(1<<4)|(1<<6),"onFoot":True,"bodyName":"Fixture A 1",
                        "latitude":-20.12345,"longitude":50.12345,"onFootStatus":{"health":.9,"oxygen":.25,"temperatureKelvin":280.5,"gravityG":.5}},
                    "footEquipment":{"name":"Fixture Long Range Settlement Expedition Loadout","observedAt":stamp,
                        "suit":{"slot":"Suit","name":"Maverick","grade":3,"mods":["Extra Backpack Capacity","Improved Sprint Duration"]},
                        "weapons":[{"slot":"Primary 1","name":"TK Aphelion","grade":2,"mods":None}]},
                    "footBackpack":{"observedAt":stamp,"totals":[{"category":k,"count":n,"missionCount":m}
                        for k,n,m in (("asset",14,0),("good",12345,2),("data",4,1),("consumable",4,0))],
                        "items":[{"category":"asset","name":"Graphene","count":14,"missionCount":0},
                                 {"category":"good","name":"Long settlement mission specimen with extended identifying label","count":12345,"missionCount":2},
                                 {"category":"data","name":"Settlement Defence Plans","count":4,"missionCount":1},
                                 {"category":"consumable","name":"Energy cell","count":4,"missionCount":0}],"itemsOmitted":0},
                    "footMissions":{"state":"OBSERVED","currentSystem":system,"observedAt":stamp,"fullBoard":True,"activeCount":1,"otherCount":1,"rowsOmitted":0,"backpackObservedAt":stamp,
                       "rows":[{"name":"Recover specimen from research settlement","destinationSystem":system,"destinationSettlement":"Extended Research and Development Settlement","taggedCarried":1}],"latestOutcome":{"name":"Previous assignment","observedAt":stamp,"outcome":"MissionCompleted"}}}
            page.locator("#onfootButton").click()
            page.wait_for_function("document.getElementById('footBackpackRows').textContent.includes('Long settlement mission specimen')")
            page.wait_for_function("document.getElementById('footMissionsRows').textContent.includes('1 mission-tagged carried')")
            assert page.locator("[data-profile][aria-pressed=true]").get_attribute("id")=="onfootButton"
            assert page.locator("#footHealth").inner_text()=="90%"
            assert page.locator("#footOxygen").inner_text()=="25%"
            assert page.locator("#footBackpackTotal").inner_text()=="12,367 carried"
            assert page.locator("#onfootPanel .profile-group-grid > .card").evaluate_all("(els)=>els.map(e=>e.id)")==["footStatusCard","footEquipmentCard","footBackpackCard","footMissionsCard"]
            for width in WIDTHS:
                page.set_viewport_size({"width":width,"height":1024})
                shortcuts("onfoot")
                jump("footMissionsCard")
                assert page.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1")
                for id in ("footStatusCard","footEquipmentCard","footBackpackCard","footMissionsCard"):
                    card=page.locator("#"+id)
                    assert card.is_visible() and card.evaluate("(e)=>e.scrollWidth<=e.clientWidth+1")
                    if SCREENSHOTS:card.screenshot(path=str(SCREENSHOTS/f"onfoot-{id}-{width}.png"))
            assert app.layout_snapshot()==layout
            profile("combat")
            assert page.locator("#onfootPanel").is_hidden()
            page.locator("#saveHudNotes").click()
            page.wait_for_function("document.getElementById('notesNotice').textContent==='Saved'")
            assert app.notes_text() == "Unsaved layout test note"
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
print("Paired HUD profile workspaces: exact card order, iPad/phone widths, foldouts, jump navigation, profile scope, notes and overlay preferences passed")
