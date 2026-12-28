"""Isolated WebView2 renderer with a narrow local UI-request API."""
import argparse
import json
from pathlib import Path
import sys
import os
import time
from threading import Event,Thread,Lock
from tempfile import TemporaryDirectory
from command_deck_actions import encode_action,ActionGate
from map_browser import encode_request,MapGate
from engineering_planner import encode_request as encode_engineering,EngineeringGate,material_catalogue
from command_deck_model import decode,MAX_FRAME

def script_for(model):
    # JSON string literal passed to JSON.parse, never interpolated executable
    # user data, HTML, selectors or arbitrary method names.
    literal=json.dumps(json.dumps(model,ensure_ascii=True,allow_nan=False),ensure_ascii=True)
    return "window.renderScout(JSON.parse("+literal+"))"

def pipe_stream(output=False):
    """PyInstaller windowed mode omits standard streams despite redirection."""
    standard=sys.stdout if output else sys.stdin
    if standard is not None:
        return standard.buffer
    if os.name!="nt":
        raise RuntimeError("No inherited input stream")
    import ctypes
    import msvcrt
    from ctypes import wintypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.GetStdHandle.argtypes=[wintypes.DWORD]
    kernel.GetStdHandle.restype=wintypes.HANDLE
    kernel.GetFileType.argtypes=[wintypes.HANDLE]
    kernel.GetFileType.restype=wintypes.DWORD
    handle=kernel.GetStdHandle(wintypes.DWORD(-11 if output else -10))
    if not handle or kernel.GetFileType(handle)!=3:
        raise RuntimeError("No inherited input pipe")
    return os.fdopen(msvcrt.open_osfhandle(handle,(os.O_WRONLY if output else os.O_RDONLY)|os.O_BINARY),"wb" if output else "rb")

def input_stream():
    return pipe_stream()

def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",type=Path)
    parser.add_argument("--pipe-test",type=Path)
    args=parser.parse_args(argv)
    test=args.self_test or args.pipe_test
    # Test-only checkpoints survive a failure before WebView2 creates a window.
    def checkpoint(stage):
        if test:
            test.write_text(json.dumps({"ok":False,"stage":stage}),encoding="utf-8")
    checkpoint("import_webview")
    import webview
    checkpoint("read_html")
    html=Path(__file__).with_name("command_deck.html").read_text(encoding="utf-8")
    # No generic engine access: only fixed UI-opening requests over a pipe.
    # The synthetic test uses the same API but records the action locally.
    verified=Event()
    stable_cards_verified=Event()
    scout_progress_verified=Event()
    hud_progress_verified=Event()
    action_verified=Event()
    hud_requested=Event()
    hud_studio_requested=Event()
    preference_verified=Event()
    identity_requested=Event()
    feed_requested=Event()
    surveyor_requested=Event()
    update_checked=Event()
    update_requested=Event()
    layout_verified=Event()
    journal_verified=Event()
    mining_verified=Event()
    flight_verified=Event()
    map_verified=Event()
    engineering_verified=Event()
    stale_verified=Event()
    renderer_ready=Event()
    engine_shutdown=Event()
    reporting_requested=Event()
    checkpoint("output_pipe")
    output=pipe_stream(True) if not test or args.pipe_test else None
    gate=ActionGate()
    map_gate=MapGate()
    engineering_gate=EngineeringGate()
    lock=Lock()
    class RequestAPI:
        def ready(self):
            try:
                with lock:
                    if renderer_ready.is_set():
                        return True
                    if output is not None:
                        output.write(b"renderer_ready\n")
                        output.flush()
                    renderer_ready.set()
                    return True
            except (OSError,ValueError):
                return False

        def request(self,action):
            try:
                raw=encode_action(action)
                with lock:
                    if not gate.accept(action):
                        return False
                    if output is not None:
                        from command_deck_dialogs import grant_engine_foreground
                        grant_engine_foreground()
                        output.write(raw)
                        output.flush()
                    if test and action=="website_dialog":
                        action_verified.set()
                    if test and action=="hud_application":
                        hud_requested.set()
                    if test and action=="hud_desktop_studio":
                        hud_studio_requested.set()
                    if test and action=="theme_arctic":
                        preference_verified.set()
                    if test and action=="verify_saved_website":
                        identity_requested.set()
                    if test and action=="refresh_squadron":
                        feed_requested.set()
                    if test and action=="reporting_start_share":
                        reporting_requested.set()
                    if test and action=="surveyor_enable":
                        surveyor_requested.set()
                    if test and action=="updates":
                        update_checked.set()
                    if test and action=="update_install":
                        update_requested.set()
                    return True
            except (ValueError,OSError,TypeError):
                return False
        def map_request(self,value):
            # Narrow private catalogue query/bookmark channel. It cannot
            # invoke a desktop service, game command or provider request.
            try:
                raw=encode_request(value)
                with lock:
                    if not map_gate.accept(value):return False
                    if output is not None and not test:
                        output.write(raw)
                        output.flush()
                    return True
            except (ValueError,TypeError,OSError,RecursionError):return False
        def engineering_request(self,value):
            try:
                raw=encode_engineering(value)
                with lock:
                    if not engineering_gate.accept(value):return False
                    if output is not None and not test:
                        output.write(raw)
                        output.flush()
                    return True
            except (ValueError,TypeError,OSError,RecursionError):return False
    class TestAck(RequestAPI):
        def ack(self,value):
            if value=="Synthetic <test>":
                verified.set()
            elif value=="stable_cards_verified":stable_cards_verified.set()
            elif value=="scout_progress_verified":scout_progress_verified.set()
            elif value=="hud_progress_verified":hud_progress_verified.set()
            elif value=="layout_verified":
                layout_verified.set()
            elif value=="journal_verified":
                journal_verified.set()
            elif value=="mining_verified":mining_verified.set()
            elif value=="flight_verified":flight_verified.set()
            elif value=="map_verified":map_verified.set()
            elif value=="engineering_verified":engineering_verified.set()
            elif value=="stale_verified":
                stale_verified.set()
    checkpoint("create_window")
    outcome={"failed":False}
    observed={name:Event() for name in ("shown","before_load","loaded")}
    window=webview.create_window("Mongrel Scout | Command Deck",html=html,width=1250,height=800,
                                 min_size=(880,560),background_color="#070c14",text_select=True,
                                 js_api=TestAck() if test else RequestAPI())
    def closing():
        # Real native window close, not a renderer-supplied arbitrary command.
        # Keep the window until the engine applies its normal exit/tray policy.
        if test or engine_shutdown.is_set():
            return
        try:
            with lock:
                output.write(b"renderer_close\n")
                output.flush()
            return False
        except (OSError,ValueError):
            return
    window.events.closing += closing
    for name,event in observed.items():
        getattr(window.events,name).__iadd__(lambda *args, event=event: event.set())
    def worker():
        try:
            checkpoint("wait_loaded")
            if not window.events.loaded.wait(25):
                if test:
                    test.write_text(json.dumps({"ok":False,"stage":"wait_loaded",
                        "events":{name:event.is_set() for name,event in observed.items()},
                        "renderer":getattr(window.gui,"renderer","unknown")}),encoding="utf-8")
                raise RuntimeError("Deck did not load")
            literal=json.dumps(json.dumps(material_catalogue(),ensure_ascii=True,allow_nan=False),ensure_ascii=True)
            window.run_js("window.setEngineeringCatalogue(JSON.parse("+literal+"))")
            if test:
                checkpoint("read_model")
                if args.pipe_test:
                    with input_stream() as stream:
                        data=decode(stream.readline(MAX_FRAME+2))
                else:
                    from command_deck_model import frame
                    data=frame(None,None,age=None)
                    data["commander"]="Synthetic <test>"
                data["settings"]={"theme":"imperial","animations":True,"compact":False}
                data["connections"]={"websiteSaved":True,"ravenSaved":False,"hudConnected":False,"hudApplication":"idle","hudApplicationMessage":"Ready for explicit launch / reuse","hudApplicationChannel":"advanced"}
                for service in data["services"]:
                    if service["label"]=="HUD bridge":
                        service.update(state="Serving",tone="good",detail="Local state available; client receipt unverified")
                    if service["label"]=="Raven Colonial":
                        service.update(state="Read-only",tone="muted",detail="Project requirements available; delivery reporting off")
                    if service["label"]=="Squadron feed":
                        service.update(state="Review",tone="warn",detail="Synthetic warning")
                    if service["label"]=="Scout Link":
                        service.update(state="Disabled",tone="muted",detail="Synthetic disabled service")
                data["location"]={"name":"Synthetic System","coordinates":[-20.5,40,0],"target":"Synthetic Target","starClass":"K","remainingJumps":4}
                data["telemetry"]={"pips":[1,4,1],"shieldsUp":True,"fuelMain":10,"cargo":0,"currentMass":1040.3,"currentJumpRange":25}
                checkpoint("initial_render")
                window.run_js(script_for(data))
                window.run_js("window.pywebview.api.ack(document.getElementById('tactical-target').textContent==='Synthetic Target' && document.querySelectorAll('.power-segments .on').length===12 && document.querySelector('.shield-indicator').dataset.state==='up' && document.querySelector('#telemetry [data-row-name=Fuel] .metric').textContent==='—' && document.getElementById('telemetry').textContent.includes('Main tank: 10.0 t · capacity unknown') && document.getElementById('telemetry').textContent.includes('Reserve fuel: —') && document.querySelector('#telemetry [data-row-name=Fuel] .dial strong').textContent==='—' && document.querySelectorAll('#services .service-cell').length===8 && document.getElementById('service-alerts').textContent.includes('Synthetic warning') && document.getElementById('telemetry').textContent.includes('1,040.3 t') && document.getElementById('telemetry').textContent.includes('25.00 LY') && document.getElementById('telemetry').textContent.includes('0 t') ? document.getElementById('commander').textContent : 'Instrument render failed')")
                window.run_js("document.querySelector('#nav button[aria-label=Connections]').click(); document.querySelector('#page-actions [data-action=website_dialog]').click()")
                first=verified.wait(10) and action_verified.wait(10) and renderer_ready.wait(10)
                if first:
                    window.run_js("window.qaFuelDial=document.querySelector('#telemetry .dial');window.qaMass=document.querySelectorAll('#telemetry .card')[2];window.qaHiddenFuel=document.getElementById('telemetry').textContent")
                    data["telemetry"].update(fuelReserve=2,fuelCapacity=20,fuelReserveCapacity=10,cargo=135,cargoCapacity=200,cargoPartial=True,pips=[2.5,1.5,2])
                    window.run_js(script_for(data))
                    window.run_js("""(()=>{const deferred=document.getElementById('telemetry').textContent===window.qaHiddenFuel;
                    document.querySelector('#nav button[aria-label=Dashboard]').click();
                    const cargo=document.querySelector('#telemetry [data-row-name="Cargo"]');
                    const updated=window.qaFuelDial===document.querySelector('#telemetry .dial')&&window.qaMass===document.querySelectorAll('#telemetry .card')[2]&&window.qaFuelDial.querySelector('strong').textContent==='50%'&&document.getElementById('telemetry').textContent.includes('12.0 t')&&document.getElementById('telemetry').textContent.includes('Main tank: 10.0 / 20.0 t')&&document.getElementById('telemetry').textContent.includes('Reserve fuel: 2.0 t')&&document.getElementById('telemetry').textContent.includes('TOTAL FUEL')&&cargo.querySelector('.metric').textContent==='≥ 135 t'&&cargo.querySelector('.dial').textContent==='—'&&cargo.textContent.includes('Full hold unverified')&&document.querySelectorAll('.power-segments .on').length===12;
                    document.querySelector('#nav button[aria-label=Connections]').click();
                    if(deferred&&updated)window.pywebview.api.ack('stable_cards_verified')})()""")
                    first=stable_cards_verified.wait(5)
                checkpoint("initial_actions")
                if first:
                    time.sleep(1.1)
                    window.run_js("""(()=>{const state=l=>[...document.querySelectorAll('[data-service]')].find(x=>x.dataset.service===l)?.querySelector('.status');
                    const sample=document.createElement('span');document.body.append(sample);
                    const color=(el,tone)=>{sample.style.color='var(--'+tone+')';return el?.dataset.tone===tone && getComputedStyle(el).color===getComputedStyle(sample).color;};
                    const good=state('HUD bridge'),raven=state('Raven Colonial'),warn=state('Squadron feed'),muted=state('Scout Link');
                    const theme=document.documentElement.dataset.theme;let valid=true;
                    for(const t of ['imperial','arctic']){document.documentElement.dataset.theme=t;valid=valid&&color(good,'good')&&color(raven,'muted')&&color(warn,'warn')&&color(muted,'muted');}
                    if(theme===undefined)delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=theme;
                    sample.remove();
                    if(valid && document.getElementById('setup-grid').textContent.includes('Ready for explicit launch / reuse') && good.textContent==='Serving' && raven.textContent==='Read-only' && document.querySelector('#page-actions [data-action=hud_application]').textContent==='Launch Advanced HUD') document.querySelector('#page-actions [data-action=hud_application]').click();
                    })()""")
                hud_ok=first and hud_requested.wait(10)
                if hud_ok:
                    time.sleep(1.1)
                    from hud_desktop import BOOLS,PROFILES,deck_view
                    data["hudManagement"]=deck_view({"available":True,"state":{
                        **{key:False for key in BOOLS},"build":68,"profile":"ax","profileOptions":list(PROFILES),"renderer":"running",
                        "advanced":True,"masterVisible":True,"legacyAvailable":True,"scoutConnected":True,
                        "updateMessage":"Build 68 · up to date"}})
                    window.run_js(script_for(data))
                    window.run_js("""document.querySelector('#nav button[aria-label=HUD]').click();const studio=document.querySelector('#hud-management [data-action=hud_desktop_studio]');if(studio&&!studio.disabled&&document.querySelector('#hud-management [data-action=hud_desktop_profile_ax]')?.getAttribute('aria-pressed')==='true'&&!document.querySelector('#hud-management [data-action=hud_desktop_profile_onfoot]')?.disabled&&document.getElementById('hud-management').textContent.includes('Advanced HUD · Build 68')&&document.getElementById('hud-management').textContent.includes('Advanced renderer: running'))studio.click()""")
                hud_desktop_ok=hud_ok and hud_studio_requested.wait(10)
                if hud_desktop_ok:
                    data["hudManagement"]["state"].update(updateBusy=True,downloadPercent=52,updateMessage="Downloading · 52%")
                    window.run_js(script_for(data))
                    window.run_js("if(document.getElementById('hud-update-progress')?.value===52)window.pywebview.api.ack('hud_progress_verified')")
                    hud_desktop_ok=hud_progress_verified.wait(5)
                    data["hudManagement"]["state"].update(updateBusy=False,downloadPercent=None)
                    window.run_js(script_for(data))
                    time.sleep(1.1)
                    window.run_js("document.querySelector('#nav button[aria-label=Settings]').click(); const select=document.getElementById('pref-theme'); select.value='arctic'; select.dispatchEvent(new Event('change'))")
                second=hud_desktop_ok and preference_verified.wait(10)
                if second:
                    time.sleep(1.1)
                    window.run_js("document.querySelector('#nav button[aria-label=Connections]').click(); document.getElementById('verify-website').click()")
                third=second and identity_requested.wait(10)
                if third:
                    time.sleep(1.1)
                    data["connections"].update(websiteVerified=True,feedStatus="feed_ready",feedMessage="Synthetic snapshot",feed={"generatedAt":"Synthetic","sections":[{"name":"Mission Control","count":1,"omitted":0,"rows":[{"system":"Synthetic System","task":"Trade","current":5,"target":10}]}]})
                    window.run_js(script_for(data))
                    window.run_js("if(document.getElementById('feed-records').textContent.includes('Synthetic System')) document.getElementById('refresh-squadron').click()")
                fourth=third and feed_requested.wait(10)
                if fourth:
                    time.sleep(1.1)
                    data["controls"]={"surveyorActive":False,"surveyorBusy":False,"surveyorAvailable":True,
                        "websiteOwned":False,"websiteBusy":False,"websiteCapable":True,"ravenCapable":True}
                    window.run_js(script_for(data))
                    window.run_js("""document.querySelector('#nav button[aria-label=Connections]').click();const start=document.querySelector('#reporting-controls [data-action=reporting_start_share]');const raven=document.querySelector('#reporting-controls [data-action=raven_start]');if(start&&!start.disabled&&raven&&raven.disabled&&!document.getElementById('surveyor-control').classList.contains('hidden'))start.click()""")
                inline_reporting=fourth and reporting_requested.wait(10)
                if inline_reporting:
                    time.sleep(1.1)
                    window.run_js("document.getElementById('surveyor-toggle').click()")
                fifth=inline_reporting and surveyor_requested.wait(10)
                if fifth:
                    time.sleep(1.1)
                    data["updates"]={"phase":"current","revision":1,"message":"No newer verified build found",
                        "canCheck":True,"canInstall":False,"installLabel":"Update and restart"}
                    window.run_js(script_for(data))
                    window.run_js("""document.querySelector('#nav button[aria-label=Settings]').click();if(!document.getElementById('update-check').disabled && document.getElementById('update-install').classList.contains('hidden'))document.getElementById('update-check').click()""")
                sixth=fifth and update_checked.wait(10)
                if sixth:
                    data["updates"]={"phase":"downloading","revision":2,"message":"Downloading · 42%","downloadPercent":42,
                        "canCheck":False,"canInstall":False,"installLabel":"Update and restart"}
                    window.run_js(script_for(data))
                    window.run_js("if(document.getElementById('scout-update-progress').value===42&&!document.getElementById('scout-update-progress').classList.contains('hidden'))window.pywebview.api.ack('scout_progress_verified')")
                    sixth=scout_progress_verified.wait(5)
                    time.sleep(1.1)
                    data["updates"]={"phase":"offered","revision":3,"message":"Build 200 available",
                        "canCheck":True,"canInstall":True,"installLabel":"Update and restart"}
                    window.run_js(script_for(data))
                    window.run_js("""if(!document.getElementById('update-install').disabled && !document.getElementById('update-install').classList.contains('hidden') && document.getElementById('update-message').textContent.includes('Build 200'))document.getElementById('update-install').click()""")
                seventh=sixth and update_requested.wait(10)
                if seventh:
                    data["expeditionJournal"]={
                        "status":"ready","revision":1,"index":0,"expeditionCount":2,"startedAt":"2026-10-01T12:00:00Z","endedAt":None,
                        "category":"highlights","page":0,"total":10,"detailCount":3,
                        "summary":{"systems":4,"scans":22,"maps":6,"specimens":2,"cartoEstimate":1234567,"bioBase":19010800,
                                   "unpricedBio":0,"cartoPaid":400000,"bioPaid":95054000},
                        "rows":[{"kind":"first_system","time":"2026-10-01T12:03:00Z","system":"Synthetic System","body":"Synthetic System A","detail":"","amount":None,"excluded":False},
                                {"kind":"bio_collection","time":"2026-10-01T12:04:00Z","system":"Synthetic System","body":"Synthetic System A 2","detail":"Stratum Tectonicas","amount":19010800,"excluded":False},
                                {"kind":"bio_sale","time":"2026-10-01T12:05:00Z","system":"","body":"","detail":"","amount":95054000,"excluded":False},
                                {"kind":"codex","time":"2026-10-01T12:06:00Z","system":"A very long system name "+"X"*85,"body":"","detail":"Notable stellar phenomena","amount":None,"excluded":False}]}
                    window.run_js(script_for(data))
                    window.run_js("""(()=>{
                      document.querySelector('#nav button[aria-label="Expedition Journal"]').click();
                      const list=document.getElementById('journal-rows'),payout=document.getElementById('journal-payouts'),
                      entry=list.querySelector('[data-tone=biology]');
                      const timeline=document.getElementById('journal-timeline-pane'),values=document.getElementById('journal-values-pane'),
                      fits=()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth+2;
                      const initial=entry&&entry.textContent.includes('Stratum Tectonicas')&&list.querySelector('[data-tone=codex]')&&
                        list.textContent.includes('Potential first system')&&
                        !timeline.classList.contains('hidden')&&values.classList.contains('hidden')&&
                        !document.getElementById('journal-older').disabled&&!document.getElementById('journal-next').disabled&&
                        document.getElementById('journal-newer').disabled&&fits();
                      document.getElementById('journal-values-tab').click();
                      const paid=timeline.classList.contains('hidden')&&!values.classList.contains('hidden')&&
                        payout.textContent.includes('95,054,000')&&document.getElementById('journal-estimates').textContent.includes('19,010,800')&&fits();
                      document.getElementById('journal-timeline-tab').click();
                      if(initial&&paid&&!timeline.classList.contains('hidden')&&values.classList.contains('hidden')&&
                        entry===list.querySelector('[data-tone=biology]')&&fits())window.pywebview.api.ack('journal_verified')})()""")
                    if not journal_verified.wait(5):
                        seventh=False
                if seventh:
                    data["miningHistory"]={"status":"ready","page":0,"total":10,"more":True,"rows":[
                        {"id":"a"*32,"status":"ended","system":"Synthetic mining system","startedAt":"2026-10-01T12:00:00Z",
                         "lastAt":"2026-10-01T12:02:00Z","endReason":"SupercruiseEntry","elapsedSeconds":120,
                         "productionSeconds":65,"refinedTons":12,"shipRefinedTons":0,"surfaceRefinedTons":12,"rhinoRefinedTons":12,
                         "refinedPerHour":360,"surfacePickupCount":3,"refined":[{"name":"Monazite","count":12}],
                         "refinedOmitted":0,"outputValue":48000,"priceSource":{"station":"Synthetic Port","timestamp":"2026-10-01T11:58:00Z"}},
                        {"id":"b"*32,"status":"interrupted","system":"Synthetic ring system","startedAt":"2026-10-01T11:00:00Z",
                         "lastAt":"2026-10-01T11:02:00Z","elapsedSeconds":120,"productionSeconds":70,"refinedTons":5,
                         "shipRefinedTons":5,"surfaceRefinedTons":0,"rhinoRefinedTons":0,"refinedPerHour":150,"surfacePickupCount":0,
                         "refined":[{"name":"Platinum","count":5}],"refinedOmitted":0,"outputValue":None,"priceSource":None}]}
                    from mining_history import summarize,project_insights
                    first=data["miningHistory"]["rows"][0]
                    second=data["miningHistory"]["rows"][1]
                    data["miningHistory"]["insights"]=project_insights(summarize([
                        first,{**first,"refinedTons":24,"surfaceRefinedTons":24,"rhinoRefinedTons":24,
                               "elapsedSeconds":240,"refined":[{"name":"Monazite","count":24}]},
                        {**second,"status":"ended","system":"Long synthetic ring system "+"X"*90}
                    ]))
                    data["miningLive"]={"shipRefinedTons":5,"surfaceRefinedTons":0,"hold":{"used":20,"capacity":100,"free":80},"fillSeconds":1200}
                    window.run_js(script_for(data))
                    window.run_js("""(() => {
                        document.querySelector('#nav button[aria-label=Mining]').click();
                        const rows=document.querySelectorAll('.mining-history-row'),detail=document.getElementById('mining-detail');
                        let ok=rows.length===2&&detail.textContent.includes('Monazite')&&detail.textContent.includes('Rhino refinery')&&detail.textContent.includes('48,000 Cr')&&!document.getElementById('mining-older').disabled&&document.getElementById('mining-newer').disabled&&document.getElementById('mining-live-grid').textContent.includes('20m');
                        rows[1]?.click();ok=ok&&detail.textContent.includes('Platinum')&&rows[1].getAttribute('aria-pressed')==='true';
                        const id=x=>document.getElementById(x);
                        ok=ok&&id('mining-history-workspace').getClientRects().length>0&&id('mining-comparison').getClientRects().length===0;
                        const select=id('mining-method');select.value='surface';select.dispatchEvent(new Event('change'));ok=ok&&document.querySelectorAll('.mining-history-row').length===1&&detail.textContent.includes('Monazite')&&document.documentElement.scrollWidth<=document.documentElement.clientWidth+2;
                        select.value='all';select.dispatchEvent(new Event('change'));
                        const chosen=document.querySelector('.mining-history-row[aria-pressed=true]');
                        id('mining-comparison-tab').click();
                        ok=ok&&id('mining-history-workspace').getClientRects().length===0&&id('mining-comparison').getClientRects().length>0&&id('mining-live-extra').getClientRects().length>0;
                        const comp=id('mining-compare-method'),order=id('mining-compare-order'),systems=id('mining-compare-systems'),commodities=id('mining-compare-commodities');
                        ok=ok&&systems.textContent.includes('Synthetic mining system')&&systems.textContent.includes('Long synthetic ring system')&&commodities.textContent.includes('Monazite')&&commodities.textContent.includes('Platinum');
                        comp.value='rhino';comp.dispatchEvent(new Event('change'));ok=ok&&systems.textContent.includes('36 t')&&!commodities.textContent.includes('Platinum')&&document.querySelectorAll('.mining-history-row').length===2;
                        order.value='rate';order.dispatchEvent(new Event('change'));ok=ok&&systems.textContent.includes('360 t/h')&&systems.textContent.includes('2 rate samples');
                        comp.value='ship';comp.dispatchEvent(new Event('change'));ok=ok&&systems.textContent.includes('More qualifying sessions')&&commodities.textContent.includes('Platinum');
                        comp.value='all';comp.dispatchEvent(new Event('change'));order.value='output';order.dispatchEvent(new Event('change'));
                        const bars=[...id('mining-comparison').querySelectorAll('.mining-rate-track')];
                        ok=ok&&bars.length>0&&bars.every(track=>{const r=track.getBoundingClientRect(),bar=track.firstElementChild.getBoundingClientRect(),row=track.closest('.mining-compare-line').getBoundingClientRect();return r.height===5&&bar.height<=r.height&&bar.width<=r.width+.5&&r.bottom<=row.bottom+.5;})&&document.documentElement.scrollWidth<=document.documentElement.clientWidth+2;
                        id('mining-history-tab').click();
                        ok=ok&&chosen===document.querySelector('.mining-history-row[aria-pressed=true]')&&id('mining-history-workspace').getClientRects().length>0&&id('mining-comparison').getClientRects().length===0;
                        if(ok)window.pywebview.api.ack('mining_verified')
                    })()""")
                    if not mining_verified.wait(5):seventh=False
                if seventh:
                    # Actual packaged WebView2: route geometry, keyboard-safe
                    # markers, selection, local mode, projection and zoom.
                    origin={"name":"Synthetic origin","coordinates":[-20.5,40,0],"starClass":"G","arrival":"FSDJump"}
                    prior={"name":"Prior system","coordinates":[-26.5,32,-4],"starClass":"A","arrival":"Location"}
                    next_point={"name":"Synthetic waypoint","coordinates":[-12.5,46,8],"starClass":"K","arrival":"FSDJump","jump":2,"legLy":12.806}
                    end_point={"name":"Synthetic destination","coordinates":[-2.5,46,8],"starClass":"M","arrival":"FSDJump","jump":3,"legLy":10}
                    saved={"name":"Previously charted system","coordinates":[-17.5,44,-10],"starClass":"F","arrival":"Location",
                           "historical":True,"lastVisited":"2026-09-30T12:00:00Z"}
                    remote={"name":"Remote visited system","coordinates":[1500,0,2500],"starClass":"K","arrival":"Location","historical":True,"lastVisited":"2026-09-30T12:00:00Z"}
                    data["navigationMap"]={"browser":{"scope":"a"*32,"sequence":1,"query":"Remote","rows":[remote],"more":False,"bookmarks":{"home":origin,"hq":remote}},"status":"route","current":origin,"trail":[prior,origin],"nearby":[prior,saved],"historyStatus":"ready",
                        "route":[{**origin,"jump":1,"legLy":None},next_point,end_point],"routeOmitted":0,
                        "overview":{"points":[p["coordinates"] for p in (prior,origin,next_point,end_point)],
                                    "origin":prior,"destination":end_point},
                        "intelligence":[
                            {"name":origin["name"],"coordinates":origin["coordinates"],"fields":{"population":0,"security":"Low Security"},
                             "stations":[],"knownStations":0},
                            {"name":next_point["name"],"coordinates":next_point["coordinates"],
                             "fields":{"population":9876543,"controllingFaction":"Synthetic faction","government":"Democracy","economy":"Refinery"},
                             "stations":[{"name":"Synthetic Starport","type":"Coriolis Starport"}],"knownStations":5},
                            {"name":saved["name"],"coordinates":saved["coordinates"],"fields":{"population":42,"government":"Corporate"},"stations":[],"knownStations":0}
                        ]}
                    data["flightBriefing"]={"status":"tracked","plan":{
                        "observedAt":"2026-10-01T12:00:00Z","locationAt":"2026-10-01T12:02:00Z","current":origin["name"],
                        "destination":end_point["name"],"completed":1,"total":3,"remaining":2,"totalLy":32.806,
                        "remainingLy":22.806,"targetStatus":"matched","upcoming":[],"nextScoopClass":None}}
                    window.run_js(script_for(data))
                    window.run_js("""(() => {
                        document.querySelector('#nav button[aria-label=Dashboard]').click();
                        const id=x=>document.getElementById(x),chart=id('navmap-chart');
                        const marker=()=>chart.querySelector('[aria-label="Synthetic waypoint · Next waypoint"]');
                        const old=marker()?.getAttribute('transform');
                        let ok=chart.querySelectorAll('.map-point').length===4&&id('navmap-progress').textContent==='1 / 3'&&
                          id('navmap-caption').textContent.includes('Matched route')&&marker()?.getAttribute('tabindex')==='0'&&
                          id('navmap-intel-facts').textContent.includes('Population0')&&id('navmap-intel-facilities').hidden;
                        marker()?.dispatchEvent(new MouseEvent('click',{bubbles:true}));
                        ok=ok&&id('navmap-selected').textContent==='Synthetic waypoint'&&id('navmap-selected-meta').textContent.includes('Standard scoop class')&&
                          id('navmap-intel-facts').textContent.includes('9,876,543')&&id('navmap-intel-facts').textContent.includes('Synthetic faction')&&
                          id('navmap-intel-stations').textContent.includes('Synthetic Starport')&&id('navmap-intel-more').textContent.includes('+4');
                        // A later local-cache reply updates only the details,
                        // never reconstructing the selected marker/plot.
                        const stable=marker(),beforeIntel=model;
                        const refreshed=beforeIntel.navigationMap.intelligence.map(r=>r.name==='Synthetic waypoint'?{...r,fields:{...r.fields,population:12345678}}:r);
                        window.renderScout({...beforeIntel,navigationMap:{...beforeIntel.navigationMap,intelligence:refreshed}});
                        ok=ok&&stable===marker()&&id('navmap-intel-facts').textContent.includes('12,345,678');
                        id('navmap-xy').click();ok=ok&&marker()?.getAttribute('transform')!==old;
                        id('navmap-xz').click();id('navmap-plus').click();id('navmap-fit').click();
                        id('navmap-local').click();ok=ok&&chart.querySelectorAll('.map-point').length===3&&id('navmap-caption').textContent.includes('nearby visited');
                        const historical=chart.querySelector('[aria-label="Previously charted system · Previously visited"]');
                        historical?.dispatchEvent(new MouseEvent('click',{bubbles:true}));
                        ok=ok&&id('navmap-selected').textContent==='Previously charted system'&&id('navmap-selected-meta').textContent.includes('Last visit')&&id('navmap-saved-legend').hidden===false&&
                          id('navmap-intel-facts').textContent.includes('Corporate')&&!id('navmap-intel-facts').textContent.includes('Synthetic faction')&&id('navmap-intel-facilities').hidden;
                        const filter=id('navmap-filter');
                        filter.value='inhabited';filter.dispatchEvent(new Event('change'));
                        ok=ok&&chart.querySelectorAll('.map-point').length===2&&!chart.querySelector('[aria-label="Prior system · Visited"]');
                        filter.value='scoopable';filter.dispatchEvent(new Event('change'));
                        ok=ok&&chart.querySelectorAll('.map-point').length===3;
                        filter.value='all';filter.dispatchEvent(new Event('change'));
                        ok=ok&&id('navmap-bookmark-names').textContent.includes('HQ: Remote visited system')&&
                          id('navmap-search-results').querySelectorAll('button').length===1;
                        id('navmap-search-results').querySelector('button').click();
                        ok=ok&&id('navmap-caption').textContent==='Centered on Remote visited system'&&
                          id('navmap-selected').textContent==='Remote visited system'&&
                          chart.querySelector('[data-bookmark="hq"]')&&chart.querySelectorAll('.map-point').length===1;
                        id('navmap-ship').click();ok=ok&&chart.querySelectorAll('.map-point').length===3;
                        id('navmap-hq').click();ok=ok&&id('navmap-selected').textContent==='Remote visited system';
                        id('navmap-auto').click();ok=ok&&chart.querySelectorAll('.map-point').length===4&&document.documentElement.scrollWidth<=document.documentElement.clientWidth+2;
                        // A full plot is distinct from the old tactical window.
                        id('navmap-overview').click();
                        const part=name=>chart.querySelector('[data-route-part="'+name+'"]');
                        const count=name=>part(name)?.getAttribute('points').trim().split(/ +/).length||0;
                        ok=ok&&count('completed')===2&&count('remaining')===3&&
                          id('navmap-destination').textContent==='Synthetic destination'&&id('navmap-overview-left').textContent==='2 jumps left'&&
                          chart.querySelector('[aria-label="Prior system · Route origin"]')&&id('navmap-trail-legend').hidden&&
                          !id('navmap-completed-legend').hidden;
                        const savedModel=model,oldMap=savedModel.navigationMap,oldPlan=savedModel.flightBriefing.plan;
                        // Exercise a maximum-length plot without creating 512
                        // clickable DOM elements or shortening the actual geometry.
                        const points=Array.from({length:512},(_,i)=>[i*10,Math.sin(i/10)*30,i*4]);
                        const point=(i,name)=>({name,coordinates:points[i],starClass:'G',arrival:'FSDJump',jump:i,legLy:i?10.77:null});
                        const start=point(0,'Long route origin'),finish=point(511,'Long route destination');
                        const longModel=(done)=>({
                          ...savedModel,flightBriefing:{status:done===511?'arrived':'tracked',plan:{...oldPlan,
                            completed:done,total:511,remaining:511-done,remainingLy:(511-done)*10.77,totalLy:511*10.77,destination:finish.name}},
                          navigationMap:{...oldMap,status:done===511?'arrived':'route',current:point(done,'Long system '+done),
                            trail:[],nearby:[],route:Array.from({length:Math.min(25,512-done)},(_,i)=>point(done+i,'Long system '+(done+i))),
                            routeOmitted:Math.max(0,511-done-24),overview:{points,origin:start,destination:finish}}
                        });
                        const long=longModel(200);window.renderScout(long);
                        ok=ok&&count('completed')===201&&count('remaining')===312&&chart.querySelectorAll('.map-point').length<=4&&
                          id('navmap-progress').textContent==='200 / 511'&&id('navmap-destination').textContent===finish.name&&
                          id('navmap-intel-facts').hidden&&id('navmap-intel-facilities').hidden;
                        const line=part('remaining');window.renderScout(long);
                        ok=ok&&line===part('remaining');
                        id('navmap-plus').click();const zoom=navMap.zoom;
                        window.renderScout(longModel(201));
                        ok=ok&&count('completed')===202&&count('remaining')===311&&navMap.zoom===zoom;
                        window.renderScout(longModel(511));
                        ok=ok&&count('completed')===512&&!part('remaining')&&id('navmap-overview-left').textContent==='Arrived'&&
                          id('navmap-progress-bar').getAttribute('aria-valuenow')==='100';
                        window.renderScout({...long,navigationMap:{...long.navigationMap,status:'local',route:[],overview:null}});
                        ok=ok&&id('navmap-overview').disabled&&id('navmap-overview-summary').hidden&&!part('completed')&&!part('remaining');
                        window.renderScout(savedModel);id('navmap-auto').click();
                        if(ok)window.pywebview.api.ack('map_verified');
                    })()""")
                    if not map_verified.wait(5):seventh=False
                    data["navigationMap"]={"status":"local","current":origin,"trail":[prior,origin],"nearby":[prior,saved],"route":[],"routeOmitted":0,"historyStatus":"ready"}
                if seventh:
                    data["navigation"]=["Synthetic Mongrel destination","Synthetic Mongrel waypoint","6","In progress"]
                    data["flightBriefing"]={"status":"tracked","plan":{
                        "observedAt":"2026-10-01T12:00:00Z","locationAt":"2026-10-01T12:02:00Z",
                        "current":"Synthetic origin","destination":"A very long destination "+"Z"*85,
                        "completed":1,"total":4,"remaining":3,"totalLy":40,"remainingLy":30,"targetStatus":"different",
                        "upcoming":[{"jump":2,"name":"Synthetic waypoint","starClass":"L","legLy":10,"scoopClass":False},
                            {"jump":3,"name":"Synthetic fuel star","starClass":"K","legLy":10,"scoopClass":True},
                            {"jump":4,"name":"A very long destination "+"Z"*85,"starClass":"N","legLy":10,"scoopClass":False}],
                        "nextScoopClass":{"name":"Synthetic fuel star","starClass":"K","jumpsAhead":2}}}
                    window.run_js(script_for(data))
                    window.run_js("""(() => {
                        document.querySelector('#nav button[aria-label=Navigation]').click();
                        const legs=document.getElementById('flight-legs'),progress=document.getElementById('flight-progress');
                        const row=legs.querySelector('[data-scoop=true]');
                        const ok=legs.querySelectorAll('.flight-leg').length===3&&row?.textContent.includes('Synthetic fuel star')&&
                        legs.querySelector('[data-next=true]')?.textContent.includes('Synthetic waypoint')&&
                        progress.getAttribute('aria-valuenow')==='25'&&document.getElementById('flight-metrics').textContent.includes('30 ly')&&
                        document.getElementById('flight-next').textContent.includes('2 jumps')&&document.getElementById('flight-target').textContent.includes('differs')&&
                        document.getElementById('nav-mongrel-grid').textContent.includes('Synthetic Mongrel destination')&&
                        document.getElementById('nav-mongrel-grid').textContent.includes('Synthetic Mongrel waypoint')&&
                        document.getElementById('flight-destination').textContent.includes('A very long destination')&&
                        document.getElementById('flight-next').getBoundingClientRect().top<document.getElementById('service-recovery').getBoundingClientRect().top&&
                        document.documentElement.scrollWidth<=document.documentElement.clientWidth+2;
                        if(ok)window.pywebview.api.ack('flight_verified')
                    })()""")
                    if not flight_verified.wait(5):seventh=False
                if seventh:
                    from engineering_planner import coverage,combined_requirements,combined_plan,combined_route_view
                    from engineer_assignment import assignment_view
                    from engineer_route import preview as engineer_preview
                    from engineering_trip import ActiveTrip
                    from tempfile import TemporaryDirectory
                    entry={"id":"b"*32,"kind":"ship","equipment":"powerPlants","label":"6A <test>","quantity":1,
                           "from":0,"to":1,"blueprint":"PowerPlant_Armoured","rolls":[1,0,0,0,0],"mods":[],"existingSlots":0}
                    rows,_=coverage([entry],{"status":"ready","rows":[{"key":"wornshieldemitters","count":4}]},None)
                    engineer_snap={"engineerProgress":{"status":"observed","updatedAt":"2026-10-01T12:00:00Z",
                        "rows":{"300100":["unlocked",5,0]}},"navigationObservation":{"system":{"name":"Deciat","coordinates":[122.625,-0.8125,-47.28125]}}}
                    assigned=assignment_view([entry],{},engineer_snap)
                    route=engineer_preview([entry],assigned,engineer_snap)
                    with TemporaryDirectory() as trip_folder:
                        trip=ActiveTrip(trip_folder);trip.sync((1,"Synthetic <test>"))
                        trip.activate({"id":"a"*32,"name":"Test itinerary","entries":[entry]},route,None,0)
                        trip_display=trip.project(engineer_snap)
                    window.run_js("window.__testEngineeringTrip="+json.dumps(trip_display,ensure_ascii=True))
                    from ship_engineering import loadout,compare_build
                    power={"Slot":"PowerPlant","Item":"Int_Powerplant_Size5_Class5","Engineering":{
                        "BlueprintName":"PowerPlant_Armoured","Level":3,"Quality":1}}
                    ship_fixture={**loadout({"Ship":"Type8","ShipName":"Synthetic <ship>","Modules":[power]}),
                                  "status":"ready","shipId":42,"timestamp":"2026-10-01T12:00:00Z","revision":1}
                    target={**loadout({"Ship":"Type8","ShipName":"Test refit","Modules":[{**power,"Engineering":{
                        "BlueprintName":"PowerPlant_Armoured","Level":5,"Quality":1}}]}),"source":"EDSY SLEF","exact":True}
                    review=compare_build(target,ship_fixture,True)
                    ship_view={"status":"ready","current":{k:ship_fixture[k] for k in ("hull","name","timestamp","shipId")},
                               "rows":review["rows"],"page":0,"total":1,"more":False,"slotsAvailable":11,
                               "fleet":{"ships":[{"shipId":42,"hull":"type8","name":"Synthetic <ship>","timestamp":"2026-10-01T12:00:00Z"},
                                                 {"shipId":43,"hull":"type8","name":"Archive <ship>","timestamp":"2026-09-30T12:00:00Z"}],
                                        "page":0,"total":2,"more":False,"limit":64,"error":False,"selected":None,"selectedShipId":None},
                               "savedBuilds":[{"id":"b"*32,"name":"Saved <refit>","hull":"type8","source":"EDSY SLEF","exact":True},
                                              {"id":"d"*32,"name":"Native target","hull":"Type-8","source":"Coriolis JSON","exact":False}],
                               "savedLimit":16,"savedError":False,
                               "preview":{"id":"a"*32,"source":"EDSY SLEF","name":"Test refit","hull":"type8","comparison":True,
                                          "remaining":1,"complete":0,"review":0,"ignored":0,"wishlistCount":1,"stale":False,"savedId":None,"exact":True}}
                    window.run_js("window.__testShipBuild="+json.dumps(ship_view,ensure_ascii=True))
                    combined_plans=[{"id":"a"*32,"name":"Albatross <test>","entries":[entry]},
                                    {"id":"b"*32,"name":"Triad <test>","entries":[{**entry,"id":"d"*32}],
                                     "tracking":{"d"*32:{"shipId":43,"hull":"type8","slot":"powerplant","item":"int_powerplant_size5_class5",
                                         "effect":None,"at":"2026-10-01T12:00:00Z","credit":0,"matched":True,"effectDone":False}}}]
                    from fleet_engineering_overview import overview as project_overview
                    archive=[{**{k:ship_fixture[k] for k in ("hull","rows")},"shipId":43,
                              "name":"Archive <ship>","timestamp":"2026-10-01T12:01:00Z"}]
                    ov_stock={"status":"ready","rows":[{"key":"wornshieldemitters","count":0}]}
                    alt={**combined_plans[1],"id":"f"*32,"name":"Alternative <test>"}
                    for key,plans,filter_id in (("FleetOverview",combined_plans,None),
                        ("FleetConflict",combined_plans+[alt],None),("FleetFiltered",combined_plans+[alt],"b"*32)):
                        ov=project_overview(plans,archive,ship_fixture,ov_stock,coverage,0,43,filter_id,0,0,False)
                        window.run_js("window.__test"+key+"="+json.dumps(ov,ensure_ascii=True))
                    selected=[p["id"] for p in combined_plans]
                    cplans,crows,ccoin,cn,cconflicts=combined_requirements(combined_plans,selected,
                        {"status":"ready","rows":[{"key":"wornshieldemitters","count":1}]},None)
                    combined_view={"plans":cplans,"selected":selected,"remaining":2,"complete":0,"lastVerified":0,
                                   "conflictCount":cn,"conflicts":cconflicts,"rows":crows,"total":len(crows),"page":0,"more":False,
                                   "merc":ccoin,"covered":0,"short":1,"unknown":0}
                    route_plan=combined_plan(combined_plans,selected)
                    combined_snap={**engineer_snap,"shipEngineering":ship_fixture}
                    combined_route=engineer_preview(route_plan["entries"],assignment_view(route_plan["entries"],route_plan["assignments"],combined_snap),combined_snap)
                    combined_view["itinerary"]=combined_route_view(route_plan,combined_route,"e"*32,False,0,combined_snap)
                    with TemporaryDirectory() as trip_folder:
                        trip=ActiveTrip(trip_folder);trip.sync((1,"Synthetic <test>"))
                        trip.activate(route_plan,combined_route,None,0)
                        combined_trip=trip.project(combined_snap)
                    window.run_js("window.__testCombinedTrip="+json.dumps(combined_trip,ensure_ascii=True))
                    window.run_js("window.__testCombinedPlan="+json.dumps(combined_view,ensure_ascii=True))
                    data["engineering"]={"status":"ready","scope":"c"*32,"revision":1,"owner":"Synthetic <test>",
                        "plans":[{"id":"a"*32,"name":"Test wishlist","count":1}],"active":"a"*32,"entries":[entry],
                        "rows":rows,"page":0,"total":1,"more":False,"merc":0,"covered":1,"short":0,"unknown":0,"result":None,
                        "engineers":assigned,"itinerary":{**engineer_preview([entry],assigned,engineer_snap),"stale":False}}
                    window.run_js(script_for(data))
                    window.run_js("""(() => {
                      const id=x=>document.getElementById(x);
                      document.querySelector('#nav button[aria-label=Engineering]').click();
                      const initial=!id('eng-content').classList.contains('hidden')&&id('eng-items').textContent.includes('6A <test>')&&
                        id('eng-materials').textContent.includes('Worn Shield Emitters')&&id('eng-summary').textContent.includes('Covered')&&
                        id('eng-equipment').options.length===48&&id('eng-assignment-rows').textContent.includes('Farseer Inc')&&
                        id('eng-assignment-rows').textContent.includes('Unlocked · G5');
                      id('eng-directory').open=true;drawEngineerDirectory(model.engineering);
                      const directory=id('eng-directory-rows').querySelectorAll('.eng-dir-row').length===38;
                      id('eng-dir-query').value='Deciat';id('eng-dir-query').dispatchEvent(new Event('input'));
                      const searched=id('eng-directory-rows').querySelectorAll('.eng-dir-row').length===1&&id('eng-directory-rows').textContent.includes('Felicity Farseer');
                      const choice=id('eng-assignment-rows').querySelector('select'),routeStop=id('eng-route-stops').querySelector('.eng-route-stop');
                      const itinerary=routeStop&&routeStop.textContent.includes('Farseer Inc')&&routeStop.textContent.includes('6A <test>')&&
                        id('eng-route-summary').textContent.includes('Estimated distance')&&id('eng-route-preview').textContent==='Recalculate itinerary';
                      id('eng-kind').value='suit';id('eng-kind').dispatchEvent(new Event('change'));
                      const suit=id('eng-equipment').options.length===3&&id('eng-mods').querySelectorAll('input').length>0;
                      id('eng-label').value='Draft item';const editor=id('eng-equipment');
                      window.renderScout({...model,engineering:{...model.engineering}});
                      const stable=id('eng-label').value==='Draft item'&&id('eng-equipment')===editor&&id('eng-assignment-rows').querySelector('select')===choice&&id('eng-route-stops').querySelector('.eng-route-stop')===routeStop;
                      window.renderScout({...model,engineering:{...model.engineering,itinerary:{...model.engineering.itinerary,stale:true}}});
                      const stale=id('eng-route-status').textContent.includes('Preview out of date');
                      const beforeGear=model;
                      const gearRow={kind:'suit',id:'9007199254741003',equipment:'utilitysuit',grade:2,mods:['suit_improvedradar'],at:'2026-10-01T12:00:00Z',state:'ready'};
                      const gearModel={...beforeGear,engineering:{...beforeGear.engineering,personalEquipment:{status:'ready',rows:[gearRow,{...gearRow,id:'9007199254741004'}]}}};
                      window.renderScout(gearModel);
                      const gearSelect=id('eng-personal');
                      gearSelect.value='suit:9007199254741003';gearSelect.dispatchEvent(new Event('change'));
                      const installed=id('eng-mods').querySelector('input[value=suit_improvedradar]');
                      const gearSelected=gearSelect.options.length===3&&id('eng-equipment').value==='utilitysuit'&&
                        id('eng-from').value==='2'&&id('eng-from').disabled&&id('eng-slots').value==='1'&&id('eng-slots').disabled&&
                        id('eng-quantity').value==='1'&&id('eng-quantity').disabled&&installed?.disabled&&!installed.checked;
                      const option=gearSelect.options[1];window.renderScout(gearModel);
                      const gearStable=gearSelect.options[1]===option&&gearSelect.value==='suit:9007199254741003';
                      window.renderScout({...gearModel,engineering:{...gearModel.engineering,personalEquipment:{status:'ready',rows:[{...gearRow,grade:3,at:'2026-10-01T12:01:00Z'}]}}});
                      const gearStale=gearSelect.value==='stale'&&id('eng-add').disabled&&id('eng-personal-note').textContent.includes('Observation changed');
                      gearSelect.value='suit:9007199254741003';gearSelect.dispatchEvent(new Event('change'));
                      const gearReselect=id('eng-from').value==='3'&&!id('eng-add').disabled;
                      gearSelect.value='';gearSelect.dispatchEvent(new Event('change'));
                      const gearClear=!id('eng-kind').disabled&&!id('eng-from').disabled&&!id('eng-quantity').disabled;
                      const gearArchiveModel={...beforeGear,engineering:{status:'ready',mode:'gear',scope:beforeGear.engineering.scope,revision:1,owner:beforeGear.engineering.owner,active:beforeGear.engineering.active,result:null,trip:{status:'none'},
                        gear:{rows:[{...gearRow,current:true,fingerprint:null},{...gearRow,id:'9007199254741005',grade:4,current:false,fingerprint:'a'.repeat(64)}],page:0,total:2,saved:2,limit:128,more:false,error:false,recovery:{status:'scanning',scanned:7,found:2}}}};
                      window.renderScout(gearArchiveModel);
                      const gearArchiveVisible=!id('eng-gear').classList.contains('hidden')&&id('eng-active').classList.contains('hidden')&&
                        id('eng-planbar').classList.contains('hidden')&&id('eng-gear-rows').textContent.includes('Last recorded')&&
                        id('eng-gear-rows').textContent.includes('Observed this session')&&id('eng-gear-recover').disabled&&
                        !id('eng-gear-cancel').disabled&&id('eng-gear-rows').querySelector('button')?.disabled&&
                        id('eng-gear-recovery').textContent.includes('7 sessions checked');
                      window.renderScout({...gearArchiveModel,engineering:{...gearArchiveModel.engineering,gear:{...gearArchiveModel.engineering.gear,recovery:{status:'complete',added:2,updated:0,unchanged:0,qualified:2,scanned:7}}}});
                      const gearArchiveComplete=!id('eng-gear-recover').disabled&&!id('eng-gear-rows').querySelector('button')?.disabled&&
                        id('eng-gear-cancel').classList.contains('hidden')&&id('eng-gear-recovery').textContent.includes('2 added');
                      window.renderScout(beforeGear);
                      const gearArchiveCleared=!id('eng-gear-rows').textContent&&id('eng-gear').classList.contains('hidden')&&!Array.from(gearSelect.options).some(o=>o.value.includes('9007199254741005'));
                      const saved=model;
                      const tripModel={...model,engineering:{status:'ready',mode:'trip',scope:model.engineering.scope,revision:1,owner:model.engineering.owner,
                        active:model.engineering.active,result:null,trip:window.__testEngineeringTrip}};
                      window.renderScout(tripModel);
                      const tripVisible=!id('eng-trip').classList.contains('hidden')&&id('eng-active').classList.contains('hidden')&&
                        id('eng-trip-next').textContent.includes('Farseer Inc')&&id('eng-trip-jobs').textContent.includes('6A <test>')&&
                        id('eng-trip-materials').textContent.includes('Remaining material shortages')&&!id('eng-trip-copy').disabled;
                      const tripJob=id('eng-trip-jobs').firstElementChild;window.renderScout(tripModel);
                      const tripStable=id('eng-trip-jobs').firstElementChild===tripJob;
                      const trackedTrip={...window.__testEngineeringTrip,status:'remaining',next:null,trackingCount:1,trackingReview:1,trackingLastVerified:1,
                        jobs:window.__testEngineeringTrip.jobs.map(j=>({...j,tracking:'last_verified',verifiedGrade:1,completed:j.quantity}))};
                      window.renderScout({...tripModel,engineering:{...tripModel.engineering,trip:trackedTrip}});
                      const trackingTrip=id('eng-trip-status').textContent.includes('re-preview')&&id('eng-trip-status').textContent.includes('last verified')&&
                        id('eng-trip-jobs').textContent.includes('Last verified equipment observation')&&id('eng-trip-jobs').textContent.includes('Completed G1')&&
                        !id('eng-trip-jobs').querySelector('button')&&id('eng-trip-copy').disabled;
                      const trackedEntry=saved.engineering.entries[0];
                      const trackedPlan={...saved,engineering:{...saved.engineering,mode:'planner',tracking:{[trackedEntry.id]:{grade:1,effect:null,effectDone:false,matched:true,status:'last_verified',at:'2026-10-01T12:00:00Z',complete:true}},
                        engineers:{...saved.engineering.engineers,work:[]},itinerary:null,rows:[],total:0,covered:0,short:0,unknown:0}};
                      window.renderScout(trackedPlan);
                      const trackingPlan=id('eng-list-count').textContent.includes('verified complete')&&id('eng-items').textContent.includes('Target satisfied')&&
                        id('eng-items').textContent.includes('Last verified')&&id('eng-route-preview').disabled;
                      window.renderScout(saved);
                      const shipModel={...model,engineering:{status:'ready',mode:'ship',scope:model.engineering.scope,revision:1,owner:model.engineering.owner,
                        active:model.engineering.active,result:null,trip:{status:'none'},ship:window.__testShipBuild}};
                      window.renderScout(shipModel);
                      const shipVisible=!id('eng-ship').classList.contains('hidden')&&id('eng-active').classList.contains('hidden')&&id('eng-trip').classList.contains('hidden')&&
                        id('eng-ship-title').textContent.includes('EDSY SLEF')&&id('eng-ship-rows').textContent.includes('G3 → G5')&&
                        id('eng-ship-current').textContent.includes('Synthetic <ship>')&&!id('eng-ship-import').disabled;
                      window.renderScout({...shipModel,engineering:{...shipModel.engineering,ship:{...shipModel.engineering.ship,
                        preview:{...shipModel.engineering.ship.preview,source:'Coriolis share link (mapped)',exact:true,comparison:true,tracks:true}}}});
                      const mappedLink=id('eng-ship-title').textContent.includes('Coriolis share link (mapped)')&&
                        id('eng-ship-note').textContent.includes('identities verified by the pinned crosswalk')&&
                        id('eng-ship-note').textContent.includes('automatically track')&&!id('eng-ship-import').disabled;
                      window.renderScout(shipModel);
                      const select=id('eng-ship-saved'),savedOption=select.options[1];
                      const fleetSelect=id('eng-ship-fleet'),fleetOption=fleetSelect.options[2];
                      const fleetVisible=fleetSelect.options.length===3&&fleetOption.textContent.includes('Archive <ship>')&&
                        id('eng-ship-fleet-count').textContent.includes('2 / 64')&&id('eng-ship-fleet-remove').disabled;
                      const libraryVisible=select.options.length===3&&savedOption.textContent.includes('Saved <refit>')&&
                        select.options[2].textContent.includes('no slot comparison')&&!id('eng-ship-save').disabled&&!id('eng-ship-refresh').disabled&&id('eng-ship-open-saved').disabled;
                      select.value='b'.repeat(32);select.dispatchEvent(new Event('change'));
                      const selectable=!id('eng-ship-open-saved').disabled&&!id('eng-ship-delete-saved').disabled;
                      const shipRow=id('eng-ship-rows').firstElementChild;window.renderScout(shipModel);
                      const shipStable=id('eng-ship-rows').firstElementChild===shipRow&&select.options[1]===savedOption&&select.value==='b'.repeat(32)&&fleetSelect.options[2]===fleetOption;
                      window.renderScout({...shipModel,engineering:{...shipModel.engineering,ship:{...shipModel.engineering.ship,preview:{...shipModel.engineering.ship.preview,stale:true,savedId:'b'.repeat(32)}}}});
                      const shipStale=id('eng-ship-import').disabled&&id('eng-ship-note').textContent.includes('changed')&&
                        !id('eng-ship-refresh').disabled&&id('eng-ship-save').disabled&&id('eng-ship-save').textContent.includes('saved');
                      window.renderScout({...shipModel,engineering:{...shipModel.engineering,ship:{...shipModel.engineering.ship,savedError:true}}});
                      const libraryError=id('eng-ship-open-saved').disabled&&id('eng-ship-delete-saved').disabled&&
                        id('eng-ship-library-error').textContent.includes('preserved');
                      const historical={...shipModel.engineering.ship.fleet,selectedShipId:43,
                        selected:{...shipModel.engineering.ship.fleet.ships[1],fingerprint:'f'.repeat(64)}};
                      const historicModel={...shipModel,engineering:{...shipModel.engineering,ship:{...shipModel.engineering.ship,
                        fleet:historical,preview:{...shipModel.engineering.ship.preview,historical:true,stale:false}}}};
                      window.renderScout(historicModel);
                      const historicalReview=fleetSelect.value==='43'&&id('eng-ship-fleet-status').textContent.includes('historical review only')&&
                        id('eng-ship-note').textContent.includes('Wishlist creation is disabled')&&id('eng-ship-rows').textContent.includes('Last observed G')&&
                        id('eng-ship-import').disabled&&!id('eng-ship-refresh').disabled&&!id('eng-ship-fleet-remove').disabled;
                      window.renderScout({...historicModel,engineering:{...historicModel.engineering,ship:{...historicModel.engineering.ship,
                        fleet:{...historical,selected:{...historical.ships[0],fingerprint:'a'.repeat(64)},selectedShipId:42},preview:null,rows:[]}}});
                      const activeProtected=id('eng-ship-fleet-remove').disabled&&fleetSelect.value==='42';
                      const scanModel={...historicModel,engineering:{...historicModel.engineering,ship:{...historicModel.engineering.ship,
                        fleet:{...historical,recovery:{status:'scanning',scanned:4,found:3}}}}};
                      window.renderScout(scanModel);
                      const scanRow=id('eng-ship-rows').firstElementChild;
                      const scanRunning=id('eng-ship-fleet-recover').disabled&&id('eng-ship-fleet-remove').disabled&&
                        !id('eng-ship-fleet-cancel').disabled&&!id('eng-ship-fleet-cancel').classList.contains('hidden')&&
                        id('eng-ship-fleet-recovery').textContent.includes('4 sessions checked');
                      window.renderScout({...scanModel,engineering:{...scanModel.engineering,ship:{...scanModel.engineering.ship,
                        fleet:{...scanModel.engineering.ship.fleet,recovery:{status:'scanning',scanned:5,found:4}}}}});
                      const scanStable=id('eng-ship-rows').firstElementChild===scanRow;
                      window.renderScout({...historicModel,engineering:{...historicModel.engineering,ship:{...historicModel.engineering.ship,
                        fleet:{...historical,recovery:{status:'complete',added:2,updated:1,unchanged:1,qualified:4,scanned:5,skipped:1,limited:true}}}}});
                      const scanComplete=!id('eng-ship-fleet-recover').disabled&&!id('eng-ship-fleet-remove').disabled&&
                        id('eng-ship-fleet-cancel').classList.contains('hidden')&&id('eng-ship-fleet-recovery').textContent.includes('2 added')&&
                        id('eng-ship-fleet-recovery').textContent.includes('Scan limit reached');
                      const combinedModel={...saved,engineering:{status:'ready',mode:'combined',scope:saved.engineering.scope,revision:1,
                        owner:saved.engineering.owner,active:saved.engineering.active,result:null,trip:{status:'none'},combined:window.__testCombinedPlan}};
                      window.renderScout(combinedModel);
                      const combinedCheck=id('eng-combined-choices').querySelector('input'),combinedRow=id('eng-combined-materials').firstElementChild;
                      const combinedVisible=!id('eng-combined').classList.contains('hidden')&&id('eng-active').classList.contains('hidden')&&
                        id('eng-planbar').classList.contains('hidden')&&id('eng-directory-card').classList.contains('hidden')&&
                        !id('eng-combined-results').classList.contains('hidden')&&id('eng-combined-choices').textContent.includes('Albatross <test>')&&
                        combinedCheck.checked&&Array.from(combinedRow.cells).slice(1).map(x=>x.textContent).join(',')==='2,1,1'&&
                        id('eng-combined-apply').disabled&&!id('eng-combined-none').disabled;
                      combinedCheck.click();window.renderScout(combinedModel);
                      const combinedDraft=combinedCheck===id('eng-combined-choices').querySelector('input')&&!combinedCheck.checked&&
                        id('eng-combined-results').classList.contains('hidden')&&!id('eng-combined-apply').disabled;
                      id('eng-combined-all').click();const combinedRow2=id('eng-combined-materials').firstElementChild;
                      window.renderScout(combinedModel);
                      const combinedStable=combinedCheck.checked&&combinedCheck===id('eng-combined-choices').querySelector('input')&&
                        combinedRow2===id('eng-combined-materials').firstElementChild&&!id('eng-combined-results').classList.contains('hidden');
                      const combinedRouteVisible=!id('eng-combined-route-detail').classList.contains('hidden')&&!id('eng-combined-route-activate').disabled&&
                        id('eng-combined-route-stops').textContent.includes('Farseer Inc')&&id('eng-combined-route-jobs').textContent.includes('Triad <test>')&&
                        id('eng-combined-route-jobs').textContent.includes('switch ship / transfer module')&&id('eng-combined-route-jobs').textContent.includes('Albatross <test>');
                      const routeJob=id('eng-combined-route-jobs').firstElementChild;window.renderScout(combinedModel);
                      const combinedRouteStable=routeJob===id('eng-combined-route-jobs').firstElementChild;
                      id('eng-combined-route-preference').value='all';id('eng-combined-route-preference').dispatchEvent(new Event('change'));
                      const combinedPreference=id('eng-combined-route-activate').disabled&&id('eng-combined-route-status').textContent.includes('Preview out of date');
                      id('eng-combined-route-preference').value='local';id('eng-combined-route-preference').dispatchEvent(new Event('change'));
                      window.renderScout({...combinedModel,engineering:{...combinedModel.engineering,combined:{...window.__testCombinedPlan,
                        itinerary:{...window.__testCombinedPlan.itinerary,stale:true}}}});
                      const combinedRouteStale=id('eng-combined-route-activate').disabled&&id('eng-combined-route-status').textContent.includes('Preview out of date');
                      window.renderScout({...combinedModel,engineering:{...combinedModel.engineering,mode:'trip',trip:window.__testCombinedTrip}});
                      const combinedTripVisible=!id('eng-trip').classList.contains('hidden')&&id('eng-trip-status').textContent.includes('2 selected wishlists')&&
                        id('eng-trip-next').textContent.includes('Triad <test>')&&id('eng-trip-next').textContent.includes('switch ship / transfer module')&&
                        id('eng-trip-jobs').textContent.includes('Albatross <test>');
                      window.renderScout(combinedModel);
                      window.renderScout({...combinedModel,engineering:{...combinedModel.engineering,combined:{...window.__testCombinedPlan,
                        conflictCount:1,conflicts:[{ship:42,slot:'powerplant',plans:window.__testCombinedPlan.selected}],rows:[],total:0,merc:null}}});
                      const combinedConflict=id('eng-combined-results').classList.contains('hidden')&&id('eng-combined-conflicts').textContent.includes('overlapping tracked equipment')&&
                        id('eng-combined-conflicts').textContent.includes('Triad <test>')&&!id('eng-combined-materials').textContent;
                      const overviewModel={...combinedModel,engineering:{...combinedModel.engineering,mode:'overview',overview:window.__testFleetOverview}};
                      window.renderScout(overviewModel);
                      const ovRow=id('eng-overview-ships').firstElementChild,ovTarget=id('eng-overview-targets').firstElementChild;
                      const overviewVisible=!id('eng-overview').classList.contains('hidden')&&id('eng-combined').classList.contains('hidden')&&
                        id('eng-planbar').classList.contains('hidden')&&id('eng-overview-ships').children.length===2&&
                        id('eng-overview-ships').textContent.includes('No tracked targets')&&id('eng-overview-title').textContent==='Archive <ship>'&&
                        id('eng-overview-progress').querySelector('progress')?.value===0&&id('eng-overview-targets').textContent.includes('Last verified')&&
                        id('eng-overview-note').textContent.includes('newer archived')&&id('eng-overview-materials').textContent.includes('Worn Shield Emitters')&&
                        !id('eng-overview-build').disabled&&!id('eng-overview-open-plan').disabled&&id('eng-overview-unbound-rows').textContent.includes('Albatross <test>');
                      window.renderScout(overviewModel);
                      const overviewStable=ovRow===id('eng-overview-ships').firstElementChild&&ovTarget===id('eng-overview-targets').firstElementChild;
                      window.renderScout({...overviewModel,engineering:{...overviewModel.engineering,overview:window.__testFleetConflict}});
                      const overviewConflict=!id('eng-overview-progress').querySelector('progress')&&id('eng-overview-note').textContent.includes('overlapping physical slots')&&
                        !id('eng-overview-materials').textContent&&id('eng-overview-open-plan').disabled;
                      window.renderScout({...overviewModel,engineering:{...overviewModel.engineering,overview:window.__testFleetFiltered}});
                      const overviewFiltered=id('eng-overview-progress').querySelector('progress')?.value===0&&id('eng-overview-plan').value==='b'.repeat(32)&&
                        !id('eng-overview-open-plan').disabled&&id('eng-overview-materials').textContent.includes('Worn Shield Emitters');
                      window.renderScout({...model,engineering:{status:'waiting'}});
                      const cleared=id('eng-content').classList.contains('hidden')&&!id('eng-personal').options.length&&!id('eng-personal-note').textContent&&!id('eng-items').textContent&&!id('eng-label').value&&!id('eng-assignment-rows').textContent&&!id('eng-directory-rows').textContent&&!id('eng-route-stops').textContent&&!id('eng-route-summary').textContent&&!id('eng-trip-jobs').textContent&&!id('eng-trip-next').textContent&&!id('eng-ship-rows').textContent&&!id('eng-ship-current').textContent&&!id('eng-ship-saved').options.length&&!id('eng-ship-library-count').textContent&&!id('eng-ship-fleet').options.length&&!id('eng-ship-fleet-count').textContent&&!id('eng-ship-fleet-status').textContent&&!id('eng-ship-fleet-recovery').textContent&&!id('eng-combined-choices').textContent&&!id('eng-combined-conflicts').textContent&&!id('eng-combined-materials').textContent&&!id('eng-combined-state').textContent&&!id('eng-combined-route-stops').textContent&&!id('eng-combined-route-jobs').textContent&&!id('eng-combined-route-status').textContent&&!id('eng-overview-ships').textContent&&!id('eng-overview-targets').textContent&&!id('eng-overview-materials').textContent&&!id('eng-overview-title').textContent;
                      window.renderScout(saved);
                      window.__engineeringGearChecks={gearSelected,gearStable,gearStale,gearReselect,gearClear,gearArchiveVisible,gearArchiveComplete,gearArchiveCleared,trackingTrip,combinedConflict,cleared,initial,stable};
                      if(initial&&directory&&searched&&suit&&stable&&itinerary&&stale&&gearSelected&&gearStable&&gearStale&&gearReselect&&gearClear&&gearArchiveVisible&&gearArchiveComplete&&gearArchiveCleared&&tripVisible&&tripStable&&trackingTrip&&trackingPlan&&shipVisible&&mappedLink&&libraryVisible&&fleetVisible&&selectable&&shipStable&&shipStale&&libraryError&&historicalReview&&activeProtected&&scanRunning&&scanStable&&scanComplete&&combinedVisible&&combinedDraft&&combinedStable&&combinedRouteVisible&&combinedRouteStable&&combinedPreference&&combinedRouteStale&&combinedTripVisible&&combinedConflict&&overviewVisible&&overviewStable&&overviewConflict&&overviewFiltered&&cleared&&document.documentElement.scrollWidth<=document.documentElement.clientWidth+2)window.pywebview.api.ack('engineering_verified');
                    })()""")
                    if not engineering_verified.wait(5):
                        seventh=False
                        try:print("Engineering renderer checks:",window.evaluate_js("JSON.stringify(window.__engineeringGearChecks || {})"),flush=True)
                        except Exception:pass
                    data.pop("engineering",None)
                    window.run_js(script_for(data))
                if seventh:
                    window.run_js("""(() => {const rail=document.getElementById(\'rail-toggle\');rail.click();const collapsed=document.body.dataset.rail===\'compact\' && rail.getAttribute(\'aria-expanded\')===\'false\';const buttons=[...document.querySelectorAll(\'#nav button\')];const labels=buttons.every(b=>b.getAttribute(\'aria-label\'));const pages=buttons.every(b=>{b.click();return document.getElementById(\'page-title\').textContent===b.getAttribute(\'aria-label\') && document.documentElement.scrollWidth<=document.documentElement.clientWidth+2});rail.click();if(collapsed && labels && pages && rail.getAttribute(\'aria-expanded\')===\'true\')window.pywebview.api.ack(\'layout_verified\')})()""")
                    if layout_verified.wait(5):
                        time.sleep(7.2)
                        window.run_js("""(() => {document.querySelector('#nav button[aria-label=Mining]').click();const cleared=document.querySelectorAll('.mining-history-row').length===0&&document.getElementById('mining-live-grid').childElementCount===0&&document.getElementById('mining-older').disabled&&document.getElementById('mining-compare-method').disabled&&document.getElementById('mining-compare-body').classList.contains('hidden')&&!document.querySelector('.mining-compare-line');document.querySelector('#nav button[aria-label=Navigation]').click();const flightCleared=document.getElementById('flight-content').classList.contains('hidden')&&!document.querySelector('.flight-leg')&&!document.getElementById('flight-progress').hasAttribute('aria-valuenow')&&!document.getElementById('nav-mongrel-grid').textContent.includes('Synthetic Mongrel');document.querySelector('#nav button[aria-label=Dashboard]').click();const mapCleared=!document.querySelector('#navmap-chart .map-point')&&document.getElementById('navmap-route').disabled&&document.getElementById('navmap-overview').disabled&&document.getElementById('navmap-overview-summary').hidden&&document.getElementById('navmap-intel').hidden;document.querySelector('#nav button[aria-label=Exploration]').click();if(cleared&&flightCleared&&mapCleared&&document.getElementById('commander').textContent==='—'&&document.getElementById('surveyor-toggle').disabled&&document.querySelectorAll('#services .service-cell').length===8&&[...document.querySelectorAll('#services .status')].every(x=>x.textContent==='—')&&!document.getElementById('service-alerts').textContent)window.pywebview.api.ack('stale_verified')})()""")
                renderer=getattr(window.gui,"renderer","unknown")
                test.write_text(json.dumps({"ok":seventh and layout_verified.is_set() and map_verified.is_set() and engineering_verified.is_set() and stale_verified.wait(5) and renderer=="edgechromium",
                    "stage":"completed","renderer":renderer,"layout":layout_verified.is_set(),"expeditionJournal":journal_verified.is_set(),"miningHistory":mining_verified.is_set(),"flightBriefing":flight_verified.is_set(),"navigationMap":map_verified.is_set(),"engineeringPlanner":engineering_verified.is_set(),"staleControls":stale_verified.is_set(),
                    "initialInstrument":verified.is_set(),"stableCards":stable_cards_verified.is_set(),
                    "scoutProgress":scout_progress_verified.is_set(),"hudProgress":hud_progress_verified.is_set(),"websiteDialog":action_verified.is_set(),
                    "ready":renderer_ready.is_set(),"hudApplication":hud_requested.is_set(),"hudDesktopStudio":hud_studio_requested.is_set(),
                    "theme":preference_verified.is_set(),"identity":identity_requested.is_set(),
                    "feed":feed_requested.is_set(),"surveyor":surveyor_requested.is_set(),"inlineReporting":reporting_requested.is_set(),
                    "inlineUpdateCheck":update_checked.is_set(),"inlineUpdateInstall":update_requested.is_set()}),encoding="utf-8")
                return
            with input_stream() as stream:
                while True:
                    raw=stream.readline(MAX_FRAME+2)
                    if not raw:
                        break
                    try:
                        model=decode(raw)
                    except (ValueError,UnicodeError):
                        break
                    window.run_js(script_for(model))
        except Exception:
            outcome["failed"]=True
            # A diagnostic stage is enough for qualification. Never print
            # arbitrary renderer or frame data from the production pipe.
        finally:
            engine_shutdown.set()
            try:
                window.destroy()
            except Exception:
                pass
    # Force WebView2. Do not silently substitute the legacy IE renderer.
    # A user may close the preview while input is blocked. Only the renderer
    # thread is disposable; never keep the engine or its lock alive for it.
    checkpoint("start_webview")
    # Use a distinct writable WebView2 user-data folder per child. Avoid
    # sharing Chromium state with other Scout/pywebview processes or a stale
    # profile from a prior abnormal exit. Never persist browser credentials.
    try:
        with TemporaryDirectory(prefix="mongrel-deck-",ignore_cleanup_errors=True) as profile:
            webview.start(lambda:Thread(target=worker,daemon=True,name="DeckInput").start(),
                          gui="edgechromium",debug=False,private_mode=True,
                          storage_path=profile,http_server=False)
    finally:
        if output is not None:
            output.close()
    return 1 if outcome["failed"] else 0

if __name__=="__main__":
    raise SystemExit(main())
