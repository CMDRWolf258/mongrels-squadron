"""Real paired HUD HTTP + Chromium; local Scout library fixture, no external calls."""
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import json
import os
import shutil
import sys
import threading
import time

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
sys.path.insert(0,str(ROOT/"downloads/mongrel-hud"))
from bookmark_controller import BookmarkController
from squad_bookmark_controller import SquadBookmarkController
from test_standalone_scout_squad_bookmark_controller import WebFixture, Credentials
from personal_bookmarks import BookmarkStore
import mongrel_hud as hud

def fields(**overrides):
    return {"system":"Diaba","body":"Diaba A 1","name":"Private canyon","category":"Canyon",
            "notes":"<b>literal private notes</b>","favorite":True,**overrides}

with TemporaryDirectory() as temp:
    root=Path(temp)
    service=BookmarkController(root)
    calls=[]
    squad_calls=[];web_fixture=WebFixture();squad_service=SquadBookmarkController(root,transport=web_fixture,credential_factory=Credentials)
    state_lock=threading.RLock()
    def publish(owner,session):
        stamp=datetime.now(timezone.utc).isoformat()
        snap={"status":"observed","unread":False,"observation":{"commander":owner,"system":"Diaba",
             "system_timestamp":stamp,"system_source":"FSDJump","timestamp":stamp},
             "navigationObservation":{"system":{"name":"Diaba","address":"123","coordinates":[1,2,3],
                       "observedAt":stamp,"source":"FSDJump"}}}
        state={"commander":owner,"sessionId":session,"source":"standalone-scout-hud-compatibility",
               "system":{"name":"Diaba","address":"123"},"ship":{"name":"Fixture ship"},"status":{},
               "navigation":{"active":False},"updatedAt":stamp,"supportedCapabilities":["personalBookmarksV1","squadBookmarksV1"]}
        with state_lock:
            token=service.publish(snap,state,"epoch",root)
            state["personalBookmarkScope"]=token
        return state
    initial=publish("Pilot","s1")
    native=BookmarkStore(root,"Pilot")
    original=native.save(fields(),capture={"system":"Diaba","address":"123","coordinates":[1,2,3],"bodies":{}})
    for i in range(9):native.save(fields(system=f"System {i}",body="",name=f"Location {i}",category="General",notes="",favorite=False))
    delay_entered=threading.Event()
    delay_release=threading.Event()
    delay_next=threading.Event()
    class ScoutHandler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path=="/v1/squad-bookmarks":
                assert self.headers.get("X-Mongrel-HUD-Squad-Bookmarks")=="1"
                def current():
                    with state_lock:return service.token,service.context[-1]
                def local(expected,fn):
                    with state_lock:
                        if current()!=expected:raise ValueError("context changed")
                        return fn()
                squad_calls.append(body)
                result=squad_service.control(body,current,local)
            else:
                assert self.path=="/v1/personal-bookmarks"
                assert self.headers.get("X-Mongrel-HUD-Bookmarks")=="1"
                with state_lock:
                    calls.append(body)
                    result=service.control(body,fresh=True)
            if delay_next.is_set():
                delay_next.clear();delay_entered.set();delay_release.wait(3)
            raw=json.dumps(result).encode()
            self.send_response(200);self.send_header("Content-Length",str(len(raw)));self.end_headers()
            self.wfile.write(raw)
    scout_server=ThreadingHTTPServer(("127.0.0.1",0),ScoutHandler)
    scout_thread=threading.Thread(target=scout_server.serve_forever,daemon=True);scout_thread.start()
    with patch.object(threading.Thread,"start"),patch.multiple(hud.MongrelHudApp,
         _restore_scheduled_voice=lambda self:None,_refresh_voice_pack_status=lambda self:None,
         _ensure_voice_worker=lambda self:None):
        app=hud.MongrelHudApp(hud.LocalStore(root/"state.json"),
                              (ROOT/"downloads/mongrel-hud/controller.html").read_text(encoding="utf-8"))
    app.pin="012345"
    app.snapshot=hud.ScoutSnapshot(initial,True)
    app.last_scout_success_monotonic=time.monotonic()
    app.last_scout_success=time.time()
    destinations=app.coordinate_navigation.saved
    destinations.load("pilot")
    def destination(id,body,address):
        return {"id":id*32,"system":"Diaba","body":body,"systemAddress":address,
                "name":"Site "+id,"latitude":0,"longitude":0,"arrivalRadius":25,
                "category":"Canyon","notes":"","favorite":False}
    destinations.save("pilot",destinations.revision(),[destination("a","Diaba A 1","123"),
                      destination("b","Diaba A 2","123"),destination("c","Diaba A 1","456")])
    stop=threading.Event()
    def heartbeat():
        while not stop.wait(.1):
            with app.lock:
                app.last_scout_success_monotonic=time.monotonic()
                app.last_scout_success=time.time()
    heartbeat_thread=threading.Thread(target=heartbeat,daemon=True);heartbeat_thread.start()
    server=ThreadingHTTPServer(("127.0.0.1",0),hud.make_handler(app))
    server_thread=threading.Thread(target=server.serve_forever,daemon=True);server_thread.start()
    url=f"http://127.0.0.1:{server.server_port}"
    try:
        with patch.multiple(hud,SCOUT_BOOKMARK_URL=f"http://127.0.0.1:{scout_server.server_port}/v1/personal-bookmarks",
                            SCOUT_SQUAD_BOOKMARK_URL=f"http://127.0.0.1:{scout_server.server_port}/v1/squad-bookmarks"):
            request={"action":"list","scope":initial["personalBookmarkScope"],"query":"","page":0,"kind":"","favorites":False}
            # The request never reaches Scout without an authenticated paired cookie.
            try:urlopen(Request(url+"/api/personal-bookmarks",data=json.dumps(request).encode(),
                                headers={"Content-Type":"application/json"}),timeout=3)
            except HTTPError as exc:assert exc.code==401
            else:raise AssertionError("Unpaired bookmark disclosure")
            assert not calls
            try:urlopen(Request(url+"/api/squad-bookmarks",data=json.dumps({"action":"list","scope":initial["personalBookmarkScope"]}).encode(),
                                headers={"Content-Type":"application/json"}),timeout=3)
            except HTTPError as exc:assert exc.code==401
            else:raise AssertionError("Unpaired squad bookmark disclosure")
            assert not squad_calls
            with sync_playwright() as pw:
                executable=os.environ.get("HUD_CHROMIUM") or (None if Path(pw.chromium.executable_path).exists() else shutil.which("chromium"))
                browser=pw.chromium.launch(headless=True,executable_path=executable)
                page=browser.new_page(viewport={"width":768,"height":1024},is_mobile=True,has_touch=True)
                errors=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.route("https://**/*",lambda r:r.abort())
                page.goto(url)
                page.locator("#pin").fill("012345");page.locator("#pairButton").click()
                page.locator("#pair").wait_for(state="hidden")
                assert not calls
                # Same paired session and state cadence. No website feed or route.
                assert page.locator("#pickupOptions").is_hidden()
                plan={"version":1,"copiedAt":datetime.now(timezone.utc).isoformat(),"first":2,"last":4,
                      "operationLoads":5,"plannedHold":200,"total":150,"returnSystem":"Hub","ordered":True,
                      "status":"tracking","at":1,"acceptanceAmbiguous":False,"stops":[
                      {"station":"Alpha","system":"A","rows":[{"commodity":"Gold","tons":100,"bought":40}]},
                      {"station":"Beta","system":"B","rows":[{"commodity":"Platinum","tons":50,"bought":10}]}]}
                with app.lock:
                    initial["supportedCapabilities"].append("logisticsPickupV1")
                    initial["logisticsPickup"]=plan
                page.locator("#pickupOptions summary").tap()
                assert "Docked at Beta" in page.locator("#pickupSummary").inner_text()
                assert "50 / 150 t recorded" in page.locator("#pickupBody").inner_text()
                assert "40 t left" in page.locator(".pickup-stop.current").inner_text()
                assert page.locator("#pickupOptions").evaluate("n=>n.scrollWidth<=n.clientWidth+1")
                with app.lock:app.snapshot.connected=False
                page.wait_for_function("!document.getElementById('pickupBody').textContent.includes('Alpha')")
                with app.lock:
                    app.snapshot.connected=True
                    initial["logisticsPickup"]={**plan,"status":"review","at":None}
                page.wait_for_function("document.getElementById('pickupSummary').textContent.includes('Review in Scout')")
                assert "DOCKED HERE" not in page.locator("#pickupBody").inner_text()
                with app.lock:
                    initial["logisticsPickup"]={**plan,"copiedAt":"2000-01-01T00:00:00Z"}
                page.locator("#pickupOptions").wait_for(state="hidden")
                with app.lock:initial.pop("logisticsPickup")
                assert not calls
                page.locator("#personalBookmarksOptions summary").click()
                page.wait_for_function("document.getElementById('bookmarkPage').textContent.includes('10 matches')")
                assert page.locator("#bookmarkRows option").count()==9
                page.locator("#bookmarkNext").click()
                page.wait_for_function("document.getElementById('bookmarkPage').textContent.includes('Page 2')")
                page.locator("#bookmarkQuery").fill("canyon");page.locator("#bookmarkSearch").click()
                page.wait_for_function("document.getElementById('bookmarkPage').textContent.includes('1 matches')")
                page.locator("#bookmarkRows").select_option(original["id"])
                assert "<b>literal private notes</b>" in page.locator("#bookmarkDetails").text_content()
                assert page.locator("#bookmarkDetails b").count()==0
                page.locator("#bookmarkShip").click()
                page.wait_for_function("document.getElementById('routeDestination').value==='Diaba'")
                assert app.coordinate_navigation.target is None
                page.locator("#bookmarkSurface").click()
                page.wait_for_function("document.getElementById('coordinateSaved').options.length===2")
                assert page.locator("#coordinateSaved option").all_text_contents()[1].startswith("Site a")
                assert app.coordinate_navigation.target is None
                page.locator("#coordinateBookmarkClear").click()
                page.wait_for_function("document.getElementById('coordinateSaved').options.length===4")
                page.locator("#bookmarkCarrier").click()
                page.wait_for_function("document.getElementById('carrierRouteDestination').value==='Diaba'")
                page.locator("#hudTabButton").click()
                page.locator("#bookmarkEdit").click()
                page.locator("#bookmarkNotes").fill("Edited on tablet")
                page.locator("#bookmarkSave").click()
                page.wait_for_function("document.getElementById('bookmarkEditor').hidden")
                page.wait_for_function("document.getElementById('bookmarkDetails').textContent.includes('Edited on tablet')")
                assert next(r for r in native.list() if r["id"]==original["id"])["notes"]=="Edited on tablet"
                page.locator("#bookmarkNew").click()
                page.locator("#bookmarkSystem").fill("Remote Bookmarked System")
                page.locator("#bookmarkName").fill("Tablet test")
                page.locator("#bookmarkCategory").fill("Exploration")
                page.locator("#bookmarkSave").click()
                page.wait_for_function("document.getElementById('bookmarkEditor').hidden")
                assert any(r["name"]=="Tablet test" for r in native.list())
                page.locator("#bookmarkQuery").fill("Tablet test");page.locator("#bookmarkSearch").click()
                page.wait_for_function("Array.from(document.getElementById('bookmarkRows').options).some(o=>o.text.includes('Tablet test'))")
                page.locator("#bookmarkRows").select_option(index=1)
                page.once("dialog",lambda d:d.accept())
                page.locator("#bookmarkDelete").click()
                page.wait_for_function("document.getElementById('bookmarkPage').textContent.includes('No matching')")
                assert not any(r["name"]=="Tablet test" for r in native.list())
                # Squad panel does not contact the website until a deliberate action.
                assert not squad_calls
                page.locator("#squadBookmarksOptions summary").click()
                page.wait_for_timeout(1200);assert not squad_calls
                page.locator("#squadBookmarkSearch").click()
                page.wait_for_function("document.getElementById('squadBookmarkRows').options.length===2")
                assert "ownerId" not in str(squad_calls)
                page.locator("#squadBookmarkRows").select_option(index=1)
                assert page.locator("#squadBookmarkEdit").is_disabled() and page.locator("#squadBookmarkDelete").is_disabled()
                assert "Shared notes" in page.locator("#squadBookmarkDetails").text_content()
                page.once("dialog",lambda d:d.accept())
                page.locator("#squadBookmarkCopy").click()
                page.wait_for_function("document.getElementById('squadBookmarkStatus').textContent.includes('Personal copy saved')")
                peer=next(r for r in native.list() if r["system"]=="Remote")
                assert peer["address"] is None and peer["coordinates"] is None
                page.locator("#squadBookmarkShip").click()
                page.wait_for_function("document.getElementById('routeDestination').value==='Remote'")
                assert app.coordinate_navigation.target is None
                page.locator("#bookmarkQuery").fill("canyon");page.locator("#bookmarkSearch").click()
                page.wait_for_function("document.getElementById('bookmarkPage').textContent.includes('1 matches')")
                page.locator("#bookmarkRows").select_option(original["id"])
                page.locator("#bookmarkShare").click()
                page.locator("#squadBookmarkEditor").wait_for(state="visible")
                assert page.locator("#squadBookmarkNotes").input_value()==""
                assert all(c["action"]!="share" for c in squad_calls)
                page.locator("#squadBookmarkName").fill("Public canyon")
                page.locator("#squadBookmarkNotes").fill("Squad-only notes")
                page.locator("#squadBookmarkIdentity").uncheck()
                page.locator("#squadBookmarkSave").click()
                page.wait_for_function("document.getElementById('squadBookmarkStatus').textContent.includes('Shared bookmark confirmed')")
                assert page.locator("#squadBookmarkRows option").count()==3
                outgoing=next(c["row"] for c in web_fixture.calls if c["action"]=="share")
                assert outgoing["notes"]=="Squad-only notes" and outgoing["address"] is None and "favorite" not in outgoing
                assert "Edited on tablet" not in str(outgoing)
                own=next(r for r in web_fixture.rows.values() if r["canEdit"])
                page.locator("#squadBookmarkRows").select_option(own["key"])
                page.locator("#squadBookmarkEdit").click()
                page.locator("#squadBookmarkNotes").fill("Updated shared notes")
                page.locator("#squadBookmarkSave").click()
                page.wait_for_function("document.getElementById('squadBookmarkStatus').textContent.includes('Shared changes confirmed')")
                page.locator("#squadBookmarkRows").select_option(own["key"])
                page.once("dialog",lambda d:d.accept())
                page.locator("#squadBookmarkDelete").click()
                page.wait_for_function("document.getElementById('squadBookmarkStatus').textContent.includes('Shared bookmark deleted')")
                assert len(web_fixture.rows)==1 and any(r["id"]==original["id"] for r in native.list())
                # No additional requests on ordinary /api/state polling.
                count=len(calls);squad_count=len(squad_calls);page.wait_for_timeout(1300)
                assert len(calls)==count and len(squad_calls)==squad_count
                page.locator("#bookmarkQuery").fill("");delay_next.set();page.locator("#bookmarkSearch").click()
                assert delay_entered.wait(2)
                other=publish("Other","s2")
                with app.lock:app.snapshot=hud.ScoutSnapshot(other,True)
                page.wait_for_function("document.getElementById('routeDestination').value===''")
                delay_release.set()
                page.wait_for_function("document.getElementById('bookmarkStatus').textContent.includes('Other')")
                assert page.locator("#bookmarkRows option").count()==1
                assert "private" not in page.locator("#bookmarkDetails").text_content().lower()
                assert page.locator("#carrierRouteDestination").input_value()==""
                assert page.locator("#squadBookmarkRows option").count()==1
                assert not errors,errors
                browser.close()
    finally:
        delay_release.set();stop.set();server.shutdown();scout_server.shutdown()
        server.server_close();scout_server.server_close()
        server_thread.join(3);scout_thread.join(3);heartbeat_thread.join(3)
print("Paired tablet bookmarks: real HTTP, live Chromium, isolation, CRUD, route fields, surface filter and no background requests passed")
