"""Real Chromium/ChromeDriver pairing test with actual local HUD HTTP handler."""
from pathlib import Path
import json
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import URLError,HTTPError
from http.server import ThreadingHTTPServer
import socket
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.modules.setdefault("tkinter",types.ModuleType("tkinter"))
sys.path.insert(0,str(ROOT/"downloads/mongrel-hud"))
import mongrel_hud as hud
opener=build_opener(ProxyHandler({}))
driver=shutil.which("chromedriver")
if not driver:
    candidate=Path(os.environ.get("CHROMEWEBDRIVER",""))/"chromedriver"
    if candidate.is_file():driver=str(candidate)
assert driver,"ChromeDriver is required on the existing Ubuntu runner"
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port=s.getsockname()[1]
url=f"http://127.0.0.1:{port}"
def call(path,body=None,method=None):
    req=Request(url+path,data=None if body is None else json.dumps(body).encode(),
                headers={"Content-Type":"application/json"},method=method)
    with opener.open(req,timeout=30) as response:
        return json.load(response)["value"]

with tempfile.TemporaryDirectory() as tmp:
    store=hud.LocalStore(Path(tmp)/"state.json")
    # Instantiate the real HUD and run a real poll iteration. Suppress only
    # unrelated worker startup and external I/O; never replace controller_state.
    with patch.object(threading.Thread,"start"), patch.multiple(hud.MongrelHudApp,
        _restore_scheduled_voice=lambda self:None,
        _refresh_voice_pack_status=lambda self:None,
        _ensure_voice_worker=lambda self:None):
        app=hud.MongrelHudApp(store,(ROOT/"downloads/mongrel-hud/controller.html").read_text(encoding="utf-8"))
    app.pin="012345"
    snapshot={"sessionId":"fixture-session-1","commander":"Fixture",
              "system":{"name":"Sol","address":10477373803},
              "ship":{"name":"Fixture Ship"},"status":{},
              "navigation":{"active":False},"siteFeed":{}}
    def poll_once(data):
        with patch.object(hud.urllib.request,"urlopen",return_value=io.BytesIO(json.dumps(data).encode())), patch.object(app,"poll_scout_events"), patch.object(hud.time,"sleep",side_effect=InterruptedError):
            try:app.poll_scout()
            except InterruptedError:pass
        assert app.snapshot.connected and app.snapshot.data["sessionId"]==data["sessionId"]
    poll_once(snapshot)
    assert app.navigation_arrival=={}
    assert app.controller_state()["navigationArrival"] is None
    # Delay the *sampling* order independently of browser request order.
    # Only these test gates vary real handler timing; no response fields or
    # browser logic are modified.
    base_handler=hud.make_handler(app)
    invert_enabled=threading.Event()
    first_entered=threading.Event()
    second_sampled=threading.Event()
    first_go=threading.Event()
    second_go=threading.Event()
    others_go=threading.Event()
    invert_lock=threading.Lock()
    entered=[]
    captures={}
    class InvertedHandler(base_handler):
        def do_GET(self):
            if self.path=="/api/state" and invert_enabled.is_set():
                with invert_lock:
                    entered.append(time.monotonic())
                    self.inverted_number=len(entered)
                if self.inverted_number==1:
                    first_entered.set()
                    first_go.wait(4)
                elif self.inverted_number>2:
                    others_go.wait(4)
            return super().do_GET()
        def send_json(self,value,*args,**kwargs):
            n=getattr(self,"inverted_number",None)
            if n in (1,2):
                captures[n]=value
                if n==2:
                    second_sampled.set()
                    second_go.wait(4)
            return super().send_json(value,*args,**kwargs)
    server=ThreadingHTTPServer(("127.0.0.1",0),InvertedHandler)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    proc=subprocess.Popen([driver,f"--port={port}"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    session=None
    try:
        for _ in range(60):
            try:call("/status");break
            except (OSError,URLError):time.sleep(.1)
        caps={"browserName":"chrome","goog:chromeOptions":{"args":["--headless=new","--no-sandbox","--disable-dev-shm-usage","--window-size=1280,900"]}}
        session=call("/session",{"capabilities":{"alwaysMatch":caps}})["sessionId"]
        prefix="/session/"+session
        def execute(script):
            return call(prefix+"/execute/sync",{"script":script,"args":[]})
        def wait(script):
            for _ in range(80):
                if execute(script):return
                time.sleep(.1)
            raise AssertionError("Browser condition failed: "+script+"; notice: "+str(execute("return document.getElementById('pairNotice')?.textContent")))
        def element(selector):
            return next(iter(call(prefix+"/element",{"using":"css selector","value":selector}).values()))
        def click(selector):
            call(prefix+"/element/"+element(selector)+"/click",{})
        def type_pin(value):
            key=element("#pin")
            call(prefix+"/element/"+key+"/clear",{})
            call(prefix+"/element/"+key+"/value",{"text":value})
        call(prefix+"/url",{"url":f"http://127.0.0.1:{server.server_port}/"})
        wait("return !document.getElementById('pairButton').disabled && document.getElementById('pairNotice').textContent === ''")
        type_pin("123456")
        click("#pairButton")
        wait("return document.getElementById('pairNotice').textContent.includes('Incorrect PIN')")
        assert not store.data["controllerAuth"]["tokenHashes"]
        type_pin("012345")
        with patch.object(store,"save",side_effect=OSError("fixture")):
            click("#pairButton")
            wait("return document.getElementById('pairNotice').textContent.includes('could not save')")
        assert not store.data["controllerAuth"]["tokenHashes"]
        click("#pairButton")
        wait("return document.getElementById('pair').classList.contains('hidden')")
        assert len(store.data["controllerAuth"]["tokenHashes"])==1
        call(prefix+"/refresh",{})
        wait("return document.getElementById('pair').classList.contains('hidden')")
        assert len(store.data["controllerAuth"]["tokenHashes"])==1
        # A fresh Scout process must not break an already authenticated browser.
        app.navigation_arrival={"routeId":"old","index":2,"atMonotonic":time.monotonic()}
        poll_once({**snapshot,"sessionId":"fixture-session-2"})
        assert app.navigation_arrival=={}
        assert execute("return document.getElementById('pair').classList.contains('hidden')")
        # Use the browser cookie and actual state endpoint after reconnect.
        execute("window.stateCheck=null;fetch('/api/state').then(async r=>{window.stateCheck={status:r.status,state:await r.json()}})")
        wait("return window.stateCheck !== null")
        assert execute("return window.stateCheck.status")==200
        assert execute("return window.stateCheck.state.scout.sessionId")=="fixture-session-2"
        assert execute("return window.stateCheck.state.navigationArrival")==None
        with patch.object(app,"controller_state",side_effect=RuntimeError("private fixture")):
            execute("window.stateCheck=null;fetch('/api/state').then(async r=>{window.stateCheck={status:r.status,state:await r.json()}})")
            wait("return window.stateCheck !== null")
            assert execute("return window.stateCheck.status")==500
            assert execute("return window.stateCheck.state.error")=="controller_state_failed"
            assert "private fixture" not in json.dumps(execute("return window.stateCheck.state"))
        # R5: actual paired state and actual controller DOM, at portrait iPad size.
        from datetime import datetime, timezone, timedelta
        call(prefix+"/window/rect",{"width":768,"height":1024})
        route={"id":"12345678-1234-1234-1234-123456789012","ship":"Fixture Ship","autoCopy":True,
               "activatedAt":datetime.now(timezone.utc).isoformat(),
               "destination":"Destination","waypoints":[{"system":"Sol"},{"system":"Destination"}]}
        nav={"active":True,"routeId":route["id"],"waypointIndex":0,"waypointCount":2,
             "nextSystem":"Destination","destination":"Destination","autoCopyEnabled":True}
        current={**snapshot,"sessionId":"fixture-session-2","updatedAt":datetime.now(timezone.utc).isoformat(),
                 "siteFeedStatus":{"ok":True},"siteFeed":{"navigationRoute":route},"navigation":nav}
        poll_once(current)
        wait("return document.getElementById('routeCurrent').textContent.startsWith('ACTIVE') && !document.getElementById('routeCopyNext').disabled")
        old={**current,"updatedAt":(datetime.now(timezone.utc)-timedelta(seconds=360)).isoformat()}
        poll_once(old)
        wait("return document.getElementById('routeCurrent').textContent.includes('UNVERIFIED') && document.getElementById('routeCopyNext').disabled")
        assert app.route_control("copy")["error"]=="route_observation_unverified"
        poll_once(current)
        wait("return document.getElementById('routeCurrent').textContent.startsWith('ACTIVE') && !document.getElementById('routeCopyNext').disabled")
        with app.lock: app.last_scout_success_monotonic=time.monotonic()-6
        wait("return document.getElementById('routeCurrent').textContent.includes('UNVERIFIED') && document.getElementById('routeCopyNext').disabled")
        poll_once(current)
        with app.lock: app.snapshot.connected=False
        wait("return document.getElementById('routeCurrent').textContent.includes('UNVERIFIED') && document.getElementById('routeCopyNext').disabled")
        poll_once({**snapshot,"sessionId":"fixture-session-2"})
        print("R5: actual paired controller fresh, 360s observation, 6s poll lag and disconnect")

        # Independent R5 timing probes. Use the real legacy Scout, actual
        # paired HTTP handler, browser DOM and a fake Tk clipboard. Only
        # response delivery is delayed; no external route or clipboard I/O.
        from copy import deepcopy
        fixture=(ROOT/"scripts/test-scout-route-clipboard.py").resolve()
        ns={"__file__":str(fixture)}
        exec(compile(fixture.read_text().split("scout._refresh_route_navigation()",1)[0],str(fixture),"exec"),ns)
        scout,widget=ns["scout"],ns["widget"]
        scout.config.set(scout.KEY_NAV_AUTO_COPY,-1)
        flight=ns["route"]
        flight.update(id="12345678-1234-1234-1234-123456789012",
                      activatedAt=(datetime.now(timezone.utc)-timedelta(seconds=600)).isoformat(),
                      source=flight["waypoints"][0]["system"])
        scout._hud_state["commander"]="Fixture"
        scout._hud_state["ship"]["shipId"]="42"
        scout._hud_state["siteFeed"]["viewer"]={"access":"site_admin"}
        def observe(index,age=0):
            scout._hud_state["updatedAt"]=(datetime.now(timezone.utc)-timedelta(seconds=age)).isoformat()
            scout._hud_state["system"]["name"]=flight["waypoints"][index]["system"]
            scout._refresh_route_navigation()
            poll_once(deepcopy(scout._hud_state))
        def local_copy(request,*args,**kwargs):
            body=json.loads(request.data)
            assert body["action"]=="copy"
            return scout._hud_route_control("copy",body.get("routeId",""),copy_context=body.get("copyContext"))
        def next_is(name):
            return "return document.getElementById('routeCurrent').textContent.includes("+json.dumps("NEXT "+name)+") && !document.getElementById('routeCopyNext').disabled"
        def no_live():
            return "return document.getElementById('routeCurrent').textContent.toUpperCase().includes('UNVERIFIED') && document.getElementById('routeCopyNext').disabled"
        observe(0,296)
        wait(next_is("TEST NEUTRON A"))
        # Hold responses at the browser boundary (including already
        # successful response objects); simulate a hung fetch ignoring abort.
        execute("""window.r5Fetch=window.fetch;window.r5Held=[];window.r5Mode='all';window.r5Copies=[];
            window.fetch=async function(path,opt){
              if(path==='/api/route'&&opt?.method==='POST')window.r5Copies.push(JSON.parse(opt.body));
              const response=await window.r5Fetch(path,opt);
              if(path==='/api/state'&&(window.r5Mode==='all'||(window.r5Mode==='one'&&!window.r5Held.length)))
                return new Promise(resolve=>window.r5Held.push({resolve,response}));
              return response;
            }""")
        with patch.object(hud,"request_scout_json",side_effect=local_copy):
            # Probe A: expiry without any response/error reaching load().
            wait("return window.r5Held.length>0")
            time.sleep(6.55)
            assert execute(no_live())
            observe(1)
            execute("document.getElementById('routeCopyNext').onclick()")
            assert not widget.copies
            assert execute("return window.r5Copies.length")==0
            # Release expired responses only after a fresh state is visible.
            execute("window.r5Mode='off'")
            wait(next_is("Diaba"))
            execute("window.r5Held.splice(0).forEach(x=>x.resolve(x.response))")
            time.sleep(.2)
            assert execute(next_is("Diaba"))
            # Reset the fixture's observed route by a new activation, not by
            # mutating its checkpoint behind the actual navigation runtime.
            flight["activatedAt"]=(datetime.now(timezone.utc)-timedelta(seconds=300)).isoformat()
            observe(0,1)
            wait(next_is("TEST NEUTRON A"))
            # Probe B: hold exactly one successful response; accept a newer
            # waypoint then release the old response. Never roll backward.
            execute("window.r5Held=[];window.r5Mode='one'")
            wait("return window.r5Held.length===1")
            observe(1)
            # Ordinary timer ticks no longer overlap a held request. Exercise
            # the still-supported immediate refresh when the visible page resumes.
            execute("document.dispatchEvent(new Event('visibilitychange'))")
            wait(next_is("Diaba"))
            execute("window.r5Mode='off';window.r5Held[0].resolve(window.r5Held[0].response)")
            time.sleep(.1)
            assert execute(next_is("Diaba"))
            assert not widget.copies
            # Additional A/B control: the old display is still inside its
            # lease but Scout has advanced. Real HTTP request must reject.
            flight["activatedAt"]=(datetime.now(timezone.utc)-timedelta(seconds=200)).isoformat()
            observe(0,1)
            wait(next_is("TEST NEUTRON A"))
            execute("window.r5Mode='all';window.r5Held=[]")
            observe(1)
            assert execute(next_is("TEST NEUTRON A"))
            execute("document.getElementById('routeCopyNext').onclick()")
            wait("return document.getElementById('routeNotice').textContent.includes('Copy failed')")
            assert not widget.copies
            assert execute("return window.r5Copies.at(-1).copyContext.nextSystem")== "TEST NEUTRON A"
            execute("window.r5Mode='off';window.r5Held.splice(0).forEach(x=>x.resolve(x.response))")
            wait(next_is("Diaba"))
            execute("document.getElementById('routeCopyNext').onclick()")
            wait("return document.getElementById('routeNotice').textContent.includes('Scout queued Diaba')")
            assert widget.copies==["Diaba"]
            assert execute("return window.r5Copies.at(-1).copyContext.nextSystem")=="Diaba"
        execute("window.fetch=window.r5Fetch;window.r5Mode='off'")

        # Codex's remaining R5 reproduction: the earlier request samples
        # B after a later request has already captured A. The two responses
        # have valid leases and must be ordered by their server revisions.
        # Disable Chromium's request-cache coalescing to exercise the same
        # overlapping handler schedule seen in WebKit on the iPad path.
        call(prefix+"/goog/cdp/execute",{"cmd":"Network.enable","params":{}})
        call(prefix+"/goog/cdp/execute",{"cmd":"Network.setCacheDisabled","params":{"cacheDisabled":True}})
        flight["activatedAt"]=(datetime.now(timezone.utc)-timedelta(seconds=100)).isoformat()
        observe(0,1)
        wait(next_is("TEST NEUTRON A"))
        before_copies=list(widget.copies)
        invert_enabled.set()
        try:
            assert first_entered.wait(2.5),"First ordinary poll did not enter"
            # The timer must not start a second ordinary read; simulate the
            # legitimate visible-page resume that can still overlap it.
            execute("document.dispatchEvent(new Event('visibilitychange'))")
            assert second_sampled.wait(2.5),"Explicit refresh did not overlap the first poll"
            assert captures[2]["routeCopyContext"]["nextSystem"]=="TEST NEUTRON A"
            observe(1)
            first_go.set()
            wait(next_is("Diaba"))
            assert captures[1]["routeCopyContext"]["nextSystem"]=="Diaba"
            assert captures[1]["controllerGeneration"]==captures[2]["controllerGeneration"]
            assert captures[1]["controllerRevision"]>captures[2]["controllerRevision"]
            assert captures[1]["routeFreshnessMs"]>0 and captures[2]["routeFreshnessMs"]>0
            second_go.set()
            time.sleep(.2)
            assert execute(next_is("Diaba")),"Older sampled response rolled back current guidance"
            assert widget.copies==before_copies
        finally:
            invert_enabled.clear()
            first_go.set()
            second_go.set()
            others_go.set()
            call(prefix+"/goog/cdp/execute",{"cmd":"Network.setCacheDisabled","params":{"cacheDisabled":False}})
        wait(next_is("Diaba"))
        with patch.object(hud,"request_scout_json",side_effect=local_copy):
            execute("document.getElementById('routeCopyNext').onclick()")
            wait("return document.getElementById('routeNotice').textContent.includes('Scout queued Diaba')")
            assert widget.copies==before_copies+["Diaba"]
        print("R5 inverted HTTP sampling: later request captured older revision; current waypoint retained and copied exactly once")
        poll_once({**snapshot,"sessionId":"fixture-session-2"})
        print("R5 timing: hung polls expire, late successes ignored, obsolete tap rejected, exact displayed copy succeeds once")

        # Real browser layout checks at representative narrow and tablet widths.
        # Only local synthetic labels are injected; no gameplay or provider requests.
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("""return [...document.querySelectorAll('.controller-tabs button')].every(b=>{
                const r=b.getBoundingClientRect();return r.width>0 && r.height>=44 && r.left>=0 && r.right<=innerWidth+1;
            })""")
            if width==390:
                assert execute("return getComputedStyle(document.querySelector('.controller-tabs')).gridTemplateColumns.split(' ').length===3")
        call(prefix+"/window/rect",{"width":1280,"height":900})
        print("Real Chromium pairing, actual state builder, Scout reconnect, structured HTTP errors and responsive tab geometry passed")
        # The Advanced candidate exposes the real layout facade through the
        # same authenticated handler. Switch capabilities without changing the
        # stable controller or injecting fake front-end settings.
        sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
        import studio_layout as sl
        import studio_library as library
        from advanced_controller import view,apply,attach_profile_dashboard
        from threading import Lock,RLock,Event
        config=Path(tmp)/"studio.json"
        selected=sl.replace_panel(sl.defaults(),"combat","targetLoadout",{"visible":True})
        selected["enabled"]=True;sl.save(config,selected)
        app.candidate_supervisor=types.SimpleNamespace(path=config,config_lock=RLock(),enabled=Event(),
            retry_requested=Event(),status="running",legacy_hidden=lambda:True)
        app.candidate_supervisor.enabled.set()
        app.candidate_controls=types.SimpleNamespace(lock=Lock(),editor_worker=None,studio=None,editor_status="")
        pending=Event()
        stable_state=app.controller_state
        app.controller_state=lambda:attach_profile_dashboard({**stable_state(),"advancedLayout":view(app,pending=pending)})
        app.advanced_overlay_action=lambda body:apply(app,body,pending=pending)
        app.set_profile("combat")
        legacy_before=app.layout_snapshot()
        # Let the ordinary paired poll discover the newly available capability.
        # The controller intentionally keeps load() private in its closure.
        wait("return !document.getElementById('advancedOverlayCard').hidden && document.getElementById('advancedCount').textContent==='1 / 10'")
        execute("document.getElementById('overlayOptions').open=true")
        assert execute("return !document.getElementById('legacyOverlayOptions').open")
        click("#advancedAll")
        wait("return document.querySelectorAll('[data-advanced-visible]').length===26")
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
            assert execute("return [...document.querySelectorAll('#advancedPanelRows button,#advancedPanelRows select')].every(b=>b.getBoundingClientRect().height>=44)")
        execute("document.querySelector('[data-advanced-visible=own]').click()")
        wait("return document.getElementById('advancedCount').textContent==='2 / 10'")
        assert sl.load(config)["profiles"]["combat"]["own"]["visible"]
        execute("const s=document.querySelector('[data-advanced-scale=own]');s.value='0.85';s.dispatchEvent(new Event('change',{bubbles:true}))")
        wait("return document.querySelector('[data-advanced-scale=own]').value==='0.85' && !document.querySelector('[data-advanced-scale=own]').disabled")
        assert sl.load(config)["profiles"]["combat"]["own"]["scale"]==.85
        assert app.layout_snapshot()==legacy_before
        assert library.history(config)
        # No cookie, even with a valid-shaped command, cannot mutate the layout.
        try:
            opener.open(Request(f"http://127.0.0.1:{server.server_port}/api/advanced-overlays",data=b'{"action":"studio"}',
                headers={"Content-Type":"application/json"}),timeout=5)
        except HTTPError as e:assert e.code==401
        else:raise AssertionError("unpaired Advanced mutation accepted")
        assert not pending.is_set()
        execute("document.getElementById('advancedOpenStudio').click()")
        wait("return document.getElementById('advancedOpenStudio').disabled && document.getElementById('advancedRendererState').textContent.includes('close Studio')")
        assert pending.is_set()
        assert execute("return document.querySelector('[data-advanced-visible=own]').disabled")
        pending.clear()
        wait("return !document.getElementById('advancedOpenStudio').disabled")
        execute("document.getElementById('navigationButton').click()")
        wait("return document.getElementById('advancedCount').textContent==='0 / 10' && document.getElementById('advancedProfileName').textContent==='Navigation'")
        assert sl.load(config)["profiles"]["combat"]["own"]["visible"]
        print("Paired Advanced controller: all 26 instruments, actual save/scale, separate legacy, Studio guard, profile switch, unpaired rejection and responsive layout passed")
        # AX reuses the saved targetLoadout window but replaces PvP controls.
        from datetime import datetime, timezone
        stamp=datetime.now(timezone.utc).isoformat()
        ax_snapshot={**snapshot,"source":"standalone-scout-hud-compatibility","supportedCapabilities":["axEquipment"],
            "ship":{"shipId":7,"name":"AX Fixture","type":"Chieftain"},
            "axEquipment":{"shipId":7,"shipName":"AX Fixture","shipType":"Chieftain","observedAt":stamp,
                "groups":{"offense":[{"name":"Guardian Gauss Cannon","count":2}],"defense":[],"special":[]}},
            "status":{"association":"current_journal_session","timestamp":stamp,"systemAddress":10477373803,
                      "flags":(1<<24)|(1<<6),"flags2":0,"hardpointsDeployed":True}}
        poll_once(ax_snapshot)
        execute("document.getElementById('axButton').click()")
        wait("return !document.getElementById('axEquipmentCard').classList.contains('hidden') && document.getElementById('axEquipmentGroups').textContent.includes('Guardian Gauss Cannon')")
        assert execute("return document.getElementById('combatLoadoutCard').classList.contains('hidden') && document.getElementById('combatLoadoutIntelCard').classList.contains('hidden')")
        assert execute("return document.getElementById('axHardpoints').textContent")=="Deployed"
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        execute("document.getElementById('overlayOptions').open=false")
        execute("document.getElementById('axOverlayOptions').click()")
        wait("return document.getElementById('overlayOptions').open && document.querySelector('[data-advanced-visible=targetLoadout]').getAttribute('aria-label').includes('AX Equipment')")
        execute("document.querySelector('[data-advanced-visible=targetLoadout]').click()")
        wait("return document.querySelector('[data-advanced-visible=targetLoadout]').getAttribute('aria-pressed')==='true'")
        assert sl.load(config)["profiles"]["ax"]["targetLoadout"]["visible"]
        assert sl.load(config)["profiles"]["combat"]["targetLoadout"]["visible"]
        poll_once({**ax_snapshot,"ship":{"shipId":8,"type":"Chieftain"}})
        wait("return document.getElementById('axEquipmentShip').textContent==='Waiting for ship fittings' && document.getElementById('axEquipmentGroups').textContent===''")
        with app.lock:app.snapshot.connected=False
        wait("return document.getElementById('axEquipmentShip').textContent==='Scout disconnected'")
        assert execute("return document.getElementById('footMissionsRows').textContent===''")
        poll_once(snapshot)
        execute("document.getElementById('combatButton').click()")
        wait("return document.getElementById('axEquipmentCard').classList.contains('hidden') && !document.getElementById('combatLoadoutCard').classList.contains('hidden')")
        print("Paired AX dashboard: fittings, hardpoints, responsive geometry, actual AX layout edit, identity change, disconnect and Combat scanner restoration passed")
        # On-foot cards use the same qualified projection, not a parallel
        # inventory request or a second saved layout.
        stamp=datetime.now(timezone.utc).isoformat()
        foot_status={"association":"current_journal_session","timestamp":stamp,"systemAddress":10477373803,
            "flags":(1<<21)|(1<<22),"flags2":1|(1<<4)|(1<<6),"onFoot":True,
            "bodyName":"Fixture body with long surface designation","latitude":-12.34,"longitude":56.78,
            "onFootStatus":{"oxygen":0.25,"health":0.9,"temperatureKelvin":280.5,"gravityG":0.45,"selectedWeapon":"Karma fixture"}}
        foot_snapshot={**snapshot,"source":"standalone-scout-hud-compatibility",
            "supportedCapabilities":["footEquipment","footBackpack","footMissions"],"status":foot_status,
            "footEquipment":{"name":"Fixture long loadout name","observedAt":stamp,
                "suit":{"slot":"Suit","name":"Maverick","grade":3,"mods":["Extra Backpack Capacity"]},
                "weapons":[{"slot":"Primary 1","name":"Karma fixture","grade":2,"mods":None}]},
            "footBackpack":{"observedAt":stamp,"totals":[{"category":k,"count":n,"missionCount":m}
                for k,n,m in (("asset",4,0),("good",2,1),("data",0,0),("consumable",1,0))],
                "items":[{"category":"asset","name":"Graphene","count":4,"missionCount":0},
                         {"category":"good","name":"Long settlement mission specimen with an extended identifying label","count":2,"missionCount":1},
                         {"category":"consumable","name":"Energy cell","count":1,"missionCount":0}],"itemsOmitted":0},
                    "footMissions":{"state":"OBSERVED","currentSystem":"Sol","observedAt":stamp,"fullBoard":True,"activeCount":1,"otherCount":1,"rowsOmitted":0,"backpackObservedAt":stamp,
                       "rows":[{"name":"Recover specimen from research settlement","destinationSystem":"Sol","destinationSettlement":"Extended Research and Development Settlement","taggedCarried":1}],"latestOutcome":{"name":"Previous assignment","observedAt":stamp,"outcome":"MissionCompleted"}}}
        poll_once(foot_snapshot)
        execute("document.getElementById('onfootButton').click()")
        wait("return !document.getElementById('onfootPanel').classList.contains('hidden') && document.getElementById('footBackpackTotal').textContent==='7 carried'")
        wait("return document.getElementById('footMissionsRows').textContent.includes('1 mission-tagged carried (not completion)')")
        assert execute("return document.getElementById('footOxygen').textContent")=="25%"
        assert execute("return document.getElementById('footHealth').textContent")=="90%"
        assert execute("return document.getElementById('footEquipmentRows').textContent.includes('Extra Backpack Capacity') && document.getElementById('footEquipmentRows').textContent.includes('Modifications unverified')")
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1 && [...document.querySelectorAll('#onfootPanel .card')].every(e=>e.scrollWidth<=e.clientWidth+1)")
            assert execute("return [...document.querySelectorAll('#onfootPanel button')].every(b=>b.getBoundingClientRect().height>=44)")
        for button,key in (("footStatusOptions","own"),("footEquipmentOptions","targetLoadout"),("footMissionsOptions","mission"),("footBackpackOptions","cargo")):
            execute("document.getElementById('overlayOptions').open=false")
            execute("document.getElementById("+json.dumps(button)+").click()")
            wait("return document.getElementById('overlayOptions').open && document.activeElement.getAttribute('data-advanced-visible')==="+json.dumps(key))
        previous=sl.load(config)["profiles"]["onfoot"]["cargo"]["visible"]
        execute("document.querySelector('[data-advanced-visible=cargo]').click()")
        wait("return document.querySelector('[data-advanced-visible=cargo]').getAttribute('aria-pressed')==="+json.dumps(str(not previous).lower()))
        assert sl.load(config)["profiles"]["onfoot"]["cargo"]["visible"] is not previous
        assert sl.load(config)["profiles"]["ax"]["targetLoadout"]["visible"]
        assert app.layout_snapshot()==legacy_before
        # Confirmed empty inventory vs no current inventory, vehicle switch and loss of the link.
        empty={**foot_snapshot["footBackpack"],"totals":[{**r,"count":0,"missionCount":0} for r in foot_snapshot["footBackpack"]["totals"]],"items":[]}
        poll_once({**foot_snapshot,"footBackpack":empty})
        wait("return document.getElementById('footBackpackTotal').textContent==='0 carried' && document.getElementById('footBackpackRows').textContent.includes('confirmed empty')")
        poll_once({**foot_snapshot,"status":{**foot_status,"onFoot":False,"flags2":0}})
        wait("return document.getElementById('footVitalsDetails').classList.contains('hidden') && document.getElementById('footBackpackRows').textContent==='' && document.getElementById('footEquipmentRows').textContent===''")
        wait("return document.getElementById('footMissionsTotal').textContent==='1 identified active' && !document.getElementById('footMissionsRows').textContent.includes('mission-tagged carried')")
        with app.lock:app.snapshot.connected=False
        wait("return document.getElementById('footBackpackTotal').textContent==='Scout disconnected'")
        assert execute("return document.getElementById('footMissionsRows').textContent===''")
        poll_once(snapshot)
        execute("document.getElementById('combatButton').click()")
        wait("return document.getElementById('onfootPanel').classList.contains('hidden') && !document.getElementById('combatLoadoutCard').classList.contains('hidden')")
        print("Paired On-foot dashboard: responsive cards, exact overlay shortcuts, independent saved layout, verified empty, return-to-ship and disconnect clearing passed")
        # Recovery uses production storage, paired state, and real browser controls.
        # Seed a personal deposit, then simulate a replaced live state.
        with store.lock:
            store.data["localMiningDeposits"]=[{"id":1000000000,"systemAddress":"12345678901234567",
                "systemName":"Recovery Test","body":"Recovery Test A 2 a","scopeKey":"12345678901234567:recovery test a 2 a",
                "signal":4,"latitude":12.3,"longitude":44.2,"commodity":"Gold","rigs":3,
                "storage":"local_only","archiveSyncState":"queued"}]
            store.save()
            store.data["localMiningDeposits"]=[]
            store.save()
        execute("document.getElementById('surfaceButton').click()")
        wait("return !document.getElementById('surfacePanel').classList.contains('hidden') && !document.getElementById('miningRecoveryRestore').hidden && document.getElementById('miningRecoveryMissing').textContent.includes('1 missing deposits')")
        assert execute("return document.getElementById('miningRecoveryDeposits').textContent")=="1"
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
            assert execute("return document.getElementById('miningRecoveryRestore').getBoundingClientRect().height>=44")
        # Record confirmation through the browser's confirmation function, then
        # accept it. All mutations use the actual paired HTTP handler.
        execute("window.confirm=(message)=>{window.recoveryConfirmation=message;return true};document.getElementById('miningRecoveryRestore').click()")
        wait("return document.getElementById('miningRecoveryRestore').hidden && document.getElementById('miningRecoveryNotice').textContent.includes('Restored 1 deposits')")
        assert execute("return window.recoveryConfirmation.includes('will not be automatically submitted')")
        assert store.data["localMiningDeposits"][0]["archiveSyncState"]=="uncertain"
        assert execute("return document.getElementById('miningSyncReview').textContent")=="1"
        assert execute("return document.getElementById('miningRecoveryExport').getAttribute('href')")=="/api/mining-recovery/download"
        print("Paired mining recovery: real local merge, archive review, backup export and responsive controls passed")
        # Import a real exported backup from a second store. The paired controller
        # must show a preview without mutation, then merge only on confirmation.
        portable=hud.LocalStore(Path(tmp)/"portable"/"state.json")
        portable.data["localMiningDeposits"]=[dict(store.data["localMiningDeposits"][0]),
            {"id":1000000090,"systemAddress":"12345678901234568","systemName":"Travel Test",
             "body":"Travel Test B 3","scopeKey":"12345678901234568:travel test b 3",
             "signal":6,"latitude":22.1,"longitude":33.2,"commodity":"Silver","rigs":2,
             "storage":"local_only","archiveSyncState":"acknowledged","sharedStatus":"approved","sharedId":881}]
        portable.save()
        portable_file=Path(tmp)/"travel-backup.json";portable_file.write_bytes(portable.mining_recovery_export())
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.getElementById('miningImportChoose').getBoundingClientRect().height>=44")
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        def select_backup():
            file_input=element("#miningImportInput")
            call(prefix+"/element/"+file_input+"/value",{"text":str(portable_file)})
            wait("return !document.getElementById('miningImportPreview').hidden && document.getElementById('miningImportSummary').textContent.includes('Add 1 deposit and 0 centers') && !document.getElementById('miningImportApply').disabled")
        select_backup()
        assert len(store.data["localMiningDeposits"])==1
        assert execute("return document.getElementById('miningImportSummary').textContent.includes('Keep 1 existing')")
        execute("document.getElementById('miningImportCancel').click()")
        wait("return document.getElementById('miningImportPreview').hidden")
        assert len(store.data["localMiningDeposits"])==1
        select_backup()
        execute("document.getElementById('miningImportApply').click()")
        wait("return document.getElementById('miningImportPreview').hidden && document.getElementById('miningRecoveryNotice').textContent.includes('Imported 1 deposit and 0 centers locally')")
        assert len(store.data["localMiningDeposits"])==2
        imported=next(row for row in store.data["localMiningDeposits"] if row["systemName"]=="Travel Test")
        assert imported["archiveSyncState"]=="uncertain" and "sharedStatus" not in imported
        wait("return document.getElementById('miningSyncReview').textContent==='2'")
        print("Paired portable import: real file input, read-only preview, cancel, local-only merge and responsive controls passed")
        # Independent read-only overlay lab; no local server or credentials needed.
        call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer/navigation.html").as_uri()})
        wait("return typeof window.renderOverlay==='function'")
        assert execute("return document.getElementById('state').textContent")=="ROUTE ACTIVE"
        assert execute("return document.getElementById('percent').textContent")=="38%"
        assert execute("return document.getElementById('jumps').textContent")=="~9"
        execute("""window.overlayFixture={schema:1,connected:true,currentSystem:"Current",navigation:{
          active:true,nextSystem:"A".repeat(140),destination:"B".repeat(140),
          navigationTargetCount:8,completedTargets:3,remainingTargets:5,
          estimatedRemainingJumps:5,routeType:"galaxy_exact_jumps",refuelPending:true}};
          window.renderOverlay(window.overlayFixture);""")
        assert execute("return document.getElementById('state').textContent")=="REFUEL REQUIRED"
        assert execute("return document.getElementById('next').textContent")=="A"*140
        assert execute("return document.getElementById('jumps').textContent")=="5"
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        execute("window.renderOverlay({...window.overlayFixture,navigation:{...window.overlayFixture.navigation,remainingTargets:99}})")
        assert execute("return document.getElementById('percent').textContent")=="—"
        assert execute("return document.getElementById('remaining').textContent")=="—"
        execute("window.renderOverlay({...window.overlayFixture,connected:false})")
        assert execute("return document.getElementById('state').textContent")=="OFFLINE"
        assert execute("return document.getElementById('next').textContent")=="—"
        execute("window.renderOverlay({...window.overlayFixture,connected:false,savedNavigation:{nextSystem:'Saved',destination:'Destination'}})")
        assert execute("return document.getElementById('state').textContent")=="SAVED · UNVERIFIED"
        assert execute("return document.getElementById('percent').textContent")=="—"
        execute("window.renderOverlay({schema:1,connected:true,navigation:{completed:true,destination:'Diaba',navigationTargetCount:8,completedTargets:8,remainingTargets:0}})")
        assert execute("return document.getElementById('state').textContent")=="ARRIVED"
        assert execute("return document.getElementById('percent').textContent")=="100%"
        execute("window.renderOverlay(null)")
        assert execute("return document.getElementById('state').textContent")=="OFFLINE"
        print("Overlay Lab: browser geometry, long names, progress, refueling, unknown, saved, arrival and disconnect states passed")
        call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer/flagship-showcase.html").as_uri()})
        wait("return typeof window.renderShowcase==='function'")
        assert execute("return document.querySelector('#center .range').textContent")=="1.24 km"
        assert execute("return document.querySelector('#center .turn').textContent")=="24° LEFT"
        assert execute("return document.querySelector('#deposit .turn').textContent")=="22° RIGHT"
        assert execute("return document.querySelector('#center .arrow').style.transform")=="rotate(-24deg)"
        assert execute("return document.querySelectorAll('#targets .priority').length")==3
        assert execute("return document.querySelector('#targets .gain').textContent")=="+610,000–920,000 Cr"
        assert execute("return document.getElementById('more').textContent")=="+ 1 FURTHER CANDIDATES"
        execute("""window.renderShowcase({...showcaseFixture,mining:{...showcaseFixture.mining,
          center:{nav:{distance:0,bearing:90,relative:null}},
          deposit:{nav:{distance:null,bearing:null,relative:null}}},survey:{...showcaseFixture.survey,historicalOnly:true}})""")
        assert execute("return document.querySelector('#center .range').textContent")=="0 m"
        assert execute("return document.querySelector('#center .mode').textContent")=="NORTH-UP"
        assert execute("return document.querySelector('#center .top').textContent")=="N"
        assert execute("return document.querySelector('#center .arrow').style.transform")=="rotate(90deg)"
        assert execute("return document.querySelector('#center .turn').textContent")=="—"
        assert execute("return document.querySelector('#deposit .arrow').style.display")=="none"
        assert execute("return document.getElementById('surveyStatus').textContent")=="HISTORICAL"
        execute("window.renderShowcase({schema:1,connected:true,miningNavigation:{status:'queued',systemName:'Sol',body:'Sol 3 A',signal:2,commodity:'Platinum'}})")
        assert execute("return document.getElementById('miningStatus').textContent")=="NAVIGATE TO SITE"
        assert execute("return document.getElementById('miningSelection').textContent")=="SITE #2 · PLATINUM"
        assert execute("return document.getElementById('miningNotice')===null")
        assert execute("return document.querySelector('#deposit .name').textContent")=="DEPOSIT"
        assert execute("return document.querySelector('#deposit .mode').textContent")=="NO FIX"
        execute("window.renderShowcase({schema:1,connected:true,miningNavigation:{status:'active',systemName:'Sol',body:'Sol 3 A',signal:2,commodity:'Platinum'}})")
        assert execute("return document.getElementById('miningStatus').textContent")=="ACQUIRING FIX"
        execute("window.renderShowcase({...showcaseFixture,connected:false})")
        assert execute("return document.querySelector('#center .arrow').style.display")=="none"
        assert execute("return document.querySelectorAll('#targets .priority').length")==0
        assert execute("return document.getElementById('surveyStatus').textContent")=="OFFLINE"
        execute("window.renderShowcase({...showcaseFixture,mining:{...showcaseFixture.mining,verifiedBody:false},survey:{...showcaseFixture.survey,verifiedSystem:false}})")
        assert execute("return document.querySelector('#deposit .arrow').style.display")=="none"
        assert execute("return document.querySelectorAll('#targets .priority').length")==0
        execute("window.renderShowcase({...showcaseFixture,mining:{...showcaseFixture.mining,body:'X'.repeat(180)},survey:{...showcaseFixture.survey,system:'Y'.repeat(180)}})")
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        print("Flagship showcase: compass direction, missing heading/target, scope, estimated gains, historical, offline and narrow layout passed")
        call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer/ship-combat-showcase.html").as_uri()})
        wait("return typeof window.renderShipCombat==='function'")
        assert execute("return document.getElementById('fuelPercent').textContent")=="63%"
        assert execute("return document.getElementById('fuelTank').textContent")=="10.0/16.0 t"
        assert execute("return document.getElementById('fuelArc').getAttribute('stroke-dashoffset')")=="37.5"
        assert execute("return document.getElementById('shieldValue').textContent")=="UP"
        assert execute("return document.getElementById('fuel').textContent")=="10.5 t"
        assert execute("return document.getElementById('fuelReserve').textContent")=="0.5 t"
        assert execute("return document.getElementById('mass').textContent")=="1,040.3 t"
        assert execute("return document.getElementById('cargo').textContent")=="0 t"
        assert execute("return document.getElementById('jump').textContent")=="25.00 LY"
        assert execute("return document.querySelector('#pip0 strong').textContent")=="2.5"
        assert execute("return document.querySelectorAll('#pip0 .pip-bar b')[2].style.width")=="50%"
        assert execute("return document.getElementById('legalStatus').textContent")=="WANTED"
        assert execute("return document.getElementById('legalStatus').classList.contains('danger')")
        execute("window.renderShipCombat({...shipCombatFixture,target:{...shipCombatFixture.target,legalStatus:'Warrant'}})")
        assert execute("return document.getElementById('legalStatus').textContent")=="WARRANT"
        assert execute("return document.getElementById('legalStatus').classList.contains('caution')")
        assert not execute("return document.getElementById('legalStatus').classList.contains('danger')")
        execute("window.renderShipCombat({...shipCombatFixture,target:{...shipCombatFixture.target,legalStatus:'Clean'}})")
        assert execute("return document.getElementById('legalStatus').textContent")=="CLEAN"
        assert execute("return document.getElementById('legalStatus').style.color")=="var(--green)"
        execute("window.renderShipCombat(shipCombatFixture)")
        assert execute("return document.getElementById('bounty').textContent")=="186,000 Cr"
        assert execute("return document.getElementById('voucherTotal').textContent")=="5,321,000 Cr"
        execute("renderBounties({schema:1,connected:true,bounties:{unclaimed:0,runEarned:500,runKills:1,last:500}})")
        assert execute("return document.getElementById('voucherTotal').textContent")=="0 Cr"
        execute("renderBounties({schema:1,connected:false})")
        assert execute("return document.getElementById('voucherTotal').textContent")=="—"
        assert execute("return [...document.querySelectorAll('#legalAmounts .row strong')].map(x=>x.textContent)")==["180,000 Cr","6,000 Cr"]
        execute("""window.renderShipCombat({...shipCombatFixture,own:{...shipCombatFixture.own,
          ship:{...shipCombatFixture.own.ship,shieldsUp:false},
          status:{fuelMain:10,fuelReserve:null,cargo:0,pips:[0,0,0],lowFuel:true}}})""")
        assert execute("return document.getElementById('shieldValue').textContent")=="DOWN"
        assert execute("return document.getElementById('fuelPercent').textContent")=="63%"
        # The explicitly labelled TOTAL FUEL is unknown without reserve.
        # The known main amount remains available on the main-tank gauge.
        assert execute("return document.getElementById('fuel').textContent")=="—"
        assert execute("return document.getElementById('fuelReserve').textContent")=="—"
        assert execute("return document.getElementById('fuelTank').textContent")=="10.0/16.0 t"
        # Routine notice is now separate from the shared active warning bar.
        assert execute("return document.getElementById('ownNotice').textContent")==""
        assert execute("return !document.getElementById('ownWarningBar').hidden")
        assert execute("return [...document.querySelectorAll('#ownWarningBar .ship-warning:not([hidden])')].map(x=>x.textContent)")==["LOW FUEL"]
        assert execute("return document.querySelector('#pip0 strong').textContent")=="0.0"
        execute("""window.renderShipCombat({...shipCombatFixture,own:{...shipCombatFixture.own,
          ship:{fuelCapacity:0,shieldsUp:1,currentJumpRange:-1},
          status:{fuelMain:null,fuelReserve:1,cargo:2.5,pips:[2,1,9]}}})""")
        assert execute("return document.getElementById('fuelReserve').textContent")=="1.0 t"
        for key in ("fuelPercent","fuelTank","shieldValue","jump","fuel","cargo"):
            assert execute("return document.getElementById("+json.dumps(key)+").textContent")=="—"
        assert execute("return document.querySelector('#pip0 strong').textContent")=="—"
        execute("window.renderShipCombat({...shipCombatFixture,target:{...shipCombatFixture.target,verifiedTarget:false}})")
        assert execute("return document.getElementById('targetState').textContent")=="NO TARGET"
        assert execute("return document.querySelectorAll('#legalAmounts .row').length")==0
        execute("window.renderShipCombat({...shipCombatFixture,connected:false})")
        assert execute("return document.getElementById('ownState').textContent")=="OFFLINE"
        assert execute("return document.getElementById('targetState').textContent")=="OFFLINE"
        assert execute("return document.getElementById('fuelArc').getAttribute('stroke-dashoffset')")=="100"
        assert execute("return document.getElementById('fuelPercent').textContent")=="—"
        execute("window.renderShipCombat({...shipCombatFixture,own:{...shipCombatFixture.own,ship:{...shipCombatFixture.own.ship,name:'X'.repeat(180)}},target:{...shipCombatFixture.target,pilotName:'Y'.repeat(180)}})")
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        print("Ship combat showcase: shields, main-tank fuel gauge, compact pip bars, separate legal observations, offline and responsive layout passed")
        call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer/carrier-showcase.html").as_uri()})
        wait("return typeof window.renderCarrier==='function'")
        assert execute("return document.getElementById('clock').textContent")=="09:07"
        assert execute("return document.getElementById('progress').textContent")=="7 / 18"
        assert execute("return document.getElementById('pad').textContent")=="PAD LOCKDOWN IN 05:47 · EST."
        assert execute("return document.getElementById('evidence').textContent")=="ESTIMATED / UNVERIFIED"
        execute("window.renderCarrier({...carrierFixture,carrier:{...carrierFixture.carrier,timing:{status:'transit',estimated:true,source:'owner',remainingSeconds:75,padStatus:'locked'}}})")
        assert execute("return document.getElementById('phaseName').textContent")=="IN TRANSIT (EST.)"
        assert execute("return document.getElementById('progress').textContent")=="7 / 18"
        assert execute("return document.getElementById('pad').textContent")=="PADS LOCKED · ESTIMATED"
        execute("window.renderCarrier({...carrierFixture,carrier:{...carrierFixture.carrier,timing:{status:'ready',source:'route',estimated:true,remainingSeconds:0}}})")
        assert execute("return document.getElementById('evidence').textContent")=="ESTIMATED / UNVERIFIED"
        execute("window.renderCarrier({...carrierFixture,carrier:{...carrierFixture.carrier,route:{...carrierFixture.carrier.route,status:'completed',completedJumps:18,remainingJumps:0,remainingDistance:0,estimatedTritiumRemaining:0}}})")
        assert execute("return document.getElementById('progress').textContent")=="18 / 18"
        assert execute("return document.getElementById('phaseName').textContent")=="JUMP PLOTTED"
        assert execute("return document.getElementById('tritium').textContent")=="~0 t"
        execute("window.renderCarrier({...carrierFixture,carrier:{verifiedOwner:true,timing:{status:'cancelled',source:'owner',estimated:false}}})")
        assert execute("return document.getElementById('phaseName').textContent")=="JUMP CANCELLED"
        assert execute("return document.getElementById('clock').textContent")=="—"
        assert execute("return document.getElementById('progress').textContent")=="—"
        execute("window.renderCarrier({...carrierFixture,connected:false})")
        assert execute("return document.getElementById('state').textContent")=="OFFLINE"
        assert execute("return document.getElementById('bar').style.width")=="0%"
        assert execute("return document.getElementById('pad').hidden")
        execute("window.renderCarrier({...carrierFixture,carrier:{...carrierFixture.carrier,route:{...carrierFixture.carrier.route,nextSystem:'X'.repeat(180)}}})")
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        print("Carrier showcase: countdown, evidence, progress separation, cancellation and responsive layout passed")
        call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer/logistics-showcase.html").as_uri()})
        wait("return typeof window.renderLogistics==='function'")
        assert execute("return document.getElementById('remaining').textContent")=="3,680 t"
        assert execute("return document.querySelector('#projects .project-progress').textContent")=="BUILD COMPLETION 62%"
        assert execute("return document.querySelector('#projects .project-progress-track i').style.width")=="62%"
        execute("window.renderLogistics({...logisticsFixture,logistics:{...logisticsFixture.logistics,projects:[{name:'Old Scout',completionEstimatePct:53}]}})")
        assert execute("return document.querySelectorAll('#projects .project-progress').length")==0
        execute("window.renderLogistics(logisticsFixture)")
        assert execute("return document.getElementById('collectionTrips').textContent")=="2"
        assert execute("return document.getElementById('deliveryTrips').textContent")=="3"
        assert execute("return document.querySelectorAll('#manifest .category-icon').length")==2
        assert execute("return document.querySelector('#manifest .fulfilled').textContent")=="✓ Steel"
        assert execute("return document.querySelector('#manifest .unavailable').textContent")=="Insulating Membrane"
        assert execute("return [...document.querySelectorAll('#manifest .num')].some(e=>e.textContent==='—')")
        execute("window.renderLogistics({...logisticsFixture,logistics:{...logisticsFixture.logistics,showCarrier:false,state:'CONFIRMING',rows:logisticsFixture.logistics.rows.map(r=>({...r,pending:true}))}})")
        assert execute("return document.getElementById('state').textContent")=="CONFIRMING"
        assert execute("return document.getElementById('state').dataset.warning")=="false"
        assert execute("return document.querySelectorAll('#manifest .head').length")==3
        assert execute("return document.querySelectorAll('#manifest .pending').length")==4
        execute("window.renderLogistics({...logisticsFixture,connected:false,logistics:{...logisticsFixture.logistics,state:'SAVED / UNVERIFIED',rows:[],remaining:0,collectionTrips:null,deliveryTrips:null}})")
        assert execute("return document.getElementById('state').textContent")=="SAVED / UNVERIFIED"
        assert execute("return !document.getElementById('notice').textContent.includes('All materials delivered')")
        execute("window.renderLogistics({...logisticsFixture,connected:false})")
        assert execute("return document.getElementById('state').textContent")=="OFFLINE"
        assert execute("return document.getElementById('remaining').textContent")=="—"
        execute("window.renderLogistics({...logisticsFixture,logistics:{...logisticsFixture.logistics,projects:[{name:'X'.repeat(180)}],rows:logisticsFixture.logistics.rows.map(r=>({...r,name:'Y'.repeat(180)})),rowsOmitted:3}})")
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        assert execute("return document.getElementById('notice').textContent.includes('3 additional material rows not shown')")
        print("Logistics showcase: conditional columns, unknowns, pending, saved, omissions and narrow layout passed")
        call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer/cargo-mining-showcase.html").as_uri()})
        wait("return typeof window.renderCargoMining==='function'")
        assert execute("return document.getElementById('hold').textContent")=="284 / 395 t"
        assert execute("return document.getElementById('free').textContent")=="111 t"
        assert execute("return document.getElementById('limpets').textContent")=="48 t"
        assert execute("return document.getElementById('elapsed').textContent")=="01:30:00"
        assert execute("return document.getElementById('refined').textContent")=="220 t"
        assert execute("return document.getElementById('rate').textContent")=="146.7 t/h"
        assert execute("return document.getElementById('output').textContent")=="55,000,000 Cr"
        assert execute("return document.getElementById('cargoRows').textContent.includes('4 t mission-reserved')")
        execute("window.renderCargoMining({...cargoMiningFixture,cargo:{...cargoMiningFixture.cargo,free:null,items:[{name:'Gold',count:0,missionCount:null}]},miningSession:{...cargoMiningFixture.miningSession,status:'ended',surfacePickups:[{name:'Gold',count:5}],priceSource:null}})")
        assert execute("return document.getElementById('free').textContent")=="—"
        assert execute("return document.getElementById('cargoRows').textContent.includes('Mission reservation unknown')")
        assert execute("return document.getElementById('miningState').textContent")=="LAST SESSION"
        assert execute("return document.getElementById('miningRows').textContent.includes('SRV PICKUPS · ORIGIN UNKNOWN')")
        assert execute("return document.getElementById('refined').textContent")=="220 t"
        assert execute("return document.getElementById('output').textContent")=="—"
        execute("window.renderCargoMining({...cargoMiningFixture,connected:false})")
        assert execute("return document.getElementById('cargoState').textContent")=="OFFLINE"
        assert execute("return document.getElementById('miningState').textContent")=="OFFLINE"
        assert execute("return document.querySelectorAll('#cargoRows .row,#miningRows .row').length")==0
        execute("window.renderCargoMining({...cargoMiningFixture,cargo:{...cargoMiningFixture.cargo,items:[{name:'X'.repeat(180),count:1,missionCount:0}]},miningSession:{...cargoMiningFixture.miningSession,system:'Y'.repeat(180)}})")
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        print("Cargo/mining showcase: observed hold, mission reservation, productivity, quote expiry, SRV separation and narrow layout passed")
        call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer/operations-showcase.html").as_uri()})
        wait("return typeof window.renderOperations==='function'")
        assert execute("return document.getElementById('orderCount').textContent")=="2 ORDERS"
        assert execute("return document.querySelector('#orders .track i').style.width")=="60%"
        assert execute("return [...document.querySelectorAll('#routes .profit-row')].map(r=>[r.querySelector('.profit-label').textContent,r.querySelector('.profit-value').textContent])")[:2]==[["Loop profit · est.","16,500,000 Cr"],["Profit / t · est.","13,371 Cr"]]
        assert execute("return document.getElementById('routeCount').textContent")=="1 ROUTE"
        assert execute("return [...document.querySelectorAll('#routes .place-label')].map(e=>e.textContent)")==["FROM","TO","FROM","TO"]
        assert execute("return document.querySelectorAll('#routes .leg').length")==2
        execute("window.renderOperations({...operationsFixture,mission:{...operationsFixture.mission,state:'STALE / UNVERIFIED'},trade:{...operationsFixture.trade,state:'STALE / UNVERIFIED'}})")
        assert execute("return document.querySelectorAll('#orders .track,#routes .profit').length")==0
        assert execute("return document.getElementById('missionNote').textContent.includes('current state unverified')")
        execute("window.renderOperations({schema:1,connected:false,mission:{state:'SAVED / UNVERIFIED',orders:[{task:'Saved task',system:'Diaba'}],omitted:0}})")
        assert execute("return document.getElementById('missionState').textContent")=="SAVED / UNVERIFIED"
        assert execute("return document.getElementById('tradeState').textContent")=="OFFLINE"
        execute("window.renderOperations({schema:1,connected:false})")
        assert execute("return document.querySelectorAll('#orders .entry,#routes .entry').length")==0
        execute("window.renderOperations({...operationsFixture,mission:{...operationsFixture.mission,orders:[{system:'X'.repeat(180),task:'Y'.repeat(180)}]},trade:{...operationsFixture.trade,routes:[{title:'Z'.repeat(180),legs:[{sourceSystem:'X'.repeat(180),destinationSystem:'Y'.repeat(180)}]}]}})")
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        print("Operations showcase: order progress, separate profit units, route legs, historical and narrow layout passed")
        call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer/scout-intel-showcase.html").as_uri()})
        wait("return typeof window.renderScoutIntel==='function'")
        assert execute("return document.getElementById('available').textContent")=="12"
        assert execute("return document.querySelector('#jobs .job-claim').textContent==='Your claim'")
        assert execute("return document.querySelector('#nearby .distance').textContent")=="4.27 LY"
        assert execute("return document.getElementById('origin').textContent")=="FROM Diaba · LOCAL SYSTEM"
        assert execute("return document.getElementById('security').textContent")=="High"
        assert execute("return document.querySelector('#factions .track i').style.width")=="42.5%"
        execute("window.renderScoutIntel({...scoutIntelFixture,scoutBoard:{...scoutIntelFixture.scoutBoard,state:'STALE / UNVERIFIED'},scoutNearby:null})")
        assert execute("return document.getElementById('available').textContent")=="—"
        assert execute("return !document.querySelector('#jobs .job-claim')")
        assert execute("return document.getElementById('boardNote').textContent.includes('availability and rewards unverified')")
        assert execute("return document.getElementById('nearState').textContent")=="OFFLINE"
        assert execute("return document.getElementById('localState').textContent")=="JOURNAL OBSERVED"
        execute("window.renderScoutIntel({schema:1,connected:false})")
        assert execute("return document.querySelectorAll('#jobs .entry,#nearby .entry,#factions .entry').length")==0
        execute("window.renderScoutIntel({...scoutIntelFixture,localIntel:{...scoutIntelFixture.localIntel,factions:[{name:'X'.repeat(180),influence:0}]}})")
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        print("Scout Intelligence showcase: job status, distance provenance, local journal, historical restrictions and responsive layout passed")
        call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer/alerts-showcase.html").as_uri()})
        wait("return typeof window.renderAlerts==='function'")
        assert execute("return document.getElementById('factionCount').textContent")=="2 NEW"
        assert execute("return document.getElementById('factionLamp').dataset.new")=="true"
        assert execute("return document.querySelector('#factionRows .entry').dataset.severity")=="CRITICAL"
        assert execute("return document.querySelector('#factionRows [data-ack=true] .meta').textContent.includes('ACKNOWLEDGED')")
        assert execute("return document.getElementById('orderCount').textContent")=="1 NEW"
        execute("window.renderAlerts({...alertsFixture,factionAlerts:{...alertsFixture.factionAlerts,state:'STALE / UNVERIFIED'}})")
        assert execute("return document.getElementById('factionCount').textContent")=="3 HISTORICAL"
        assert execute("return document.getElementById('factionLamp').dataset.new")=="false"
        assert execute("return document.querySelectorAll('#factionRows [data-severity=CRITICAL],#factionRows [data-ack=true]').length")==0
        execute("window.renderAlerts({...alertsFixture,orderAlerts:{...alertsFixture.orderAlerts,alerts:[],total:0,new:0,acknowledged:0,unknown:0}})")
        assert execute("return document.getElementById('orderNote').textContent.includes('No alerts listed in the current feed')")
        execute("window.renderAlerts({schema:1,connected:false})")
        assert execute("return document.querySelectorAll('#factionRows .entry,#orderRows .entry').length")==0
        execute("window.renderAlerts({...alertsFixture,factionAlerts:{...alertsFixture.factionAlerts,alerts:[{title:'X'.repeat(180),detail:'Y'.repeat(180),severity:'UNKNOWN',acknowledged:null}],unknown:1,new:0,acknowledged:0,total:1}})")
        assert execute("return document.querySelector('#factionRows .meta').textContent.includes('ACK UNKNOWN')")
        for width in (390,768,1024):
            call(prefix+"/window/rect",{"width":width,"height":850})
            wait("return window.innerWidth <= "+str(width+2))
            assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
        print("Alerts showcase: severity, acknowledgment, historical status, empty feed and responsive layout passed")
        # Every shared mark must resolve to local nonempty SVG geometry.
        for filename in ("flagship-showcase.html","ship-combat-showcase.html","carrier-showcase.html",
                         "logistics-showcase.html","cargo-mining-showcase.html","operations-showcase.html",
                         "scout-intel-showcase.html","alerts-showcase.html"):
            call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer"/filename).as_uri()})
            wait("return document.readyState==='complete' && document.querySelectorAll('svg.mark use').length>0")
            assert execute("return [...document.querySelectorAll('svg.mark use,svg.category-icon use,svg.signal use')].every(u=>{const href=u.getAttribute('href'); const b=u.getBBox();return href.startsWith('#mongrel-')&&document.getElementById(href.slice(1))?.tagName.toLowerCase()==='symbol'&&b.width>0&&b.height>0})")
        print("Eight showcase templates: shared local vector symbols resolve to nonempty geometry")
        # Paint-only presets must not obscure content or change panel geometry.
        for filename in ("flagship-showcase.html","ship-combat-showcase.html","carrier-showcase.html",
                         "logistics-showcase.html","cargo-mining-showcase.html","operations-showcase.html",
                         "scout-intel-showcase.html","alerts-showcase.html"):
            call(prefix+"/url",{"url":(ROOT/"experiments/overlay-renderer"/filename).as_uri()})
            wait("return document.readyState==='complete' && !!document.querySelector('.panel')")
            base=execute("const p=document.querySelector('.panel');const s=getComputedStyle(p);return {bg:s.backgroundImage,rect:[p.offsetWidth,p.offsetHeight],ink:s.color}")
            for appearance in ("glass","contrast"):
                execute("document.documentElement.dataset.appearance="+repr(appearance))
                observed=execute("const p=document.querySelector('.panel');const s=getComputedStyle(p);return {bg:s.backgroundImage,rect:[p.offsetWidth,p.offsetHeight],ink:s.color}")
                assert observed["bg"]!=base["bg"] and observed["rect"]==base["rect"] and observed["ink"]==base["ink"]
                assert execute("return document.documentElement.scrollWidth<=innerWidth+1")
            execute("document.documentElement.dataset.motion='off'")
            assert execute("return getComputedStyle(document.querySelector('.panel')).transitionDuration==='0s'")
        print("Shared cockpit styles: paint-only appearance presets and reduced-motion controls passed")
    finally:
        if session:
            try:call("/session/"+session,method="DELETE")
            except Exception:pass
        proc.terminate()
        proc.wait(timeout=10)
        server.shutdown()
        server.server_close()
