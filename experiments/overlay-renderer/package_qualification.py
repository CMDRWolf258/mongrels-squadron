"""Synthetic package-only diagnostic. No network or installed configuration."""
import json
from pathlib import Path
import sys
import tempfile
import time
import traceback
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from PySide6.QtCore import QEventLoop,QTimer,QEvent,QPointF,Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from overlay_studio import Studio,handle_save_close
from studio_preview import TEMPLATES,preview_html
from studio_layout import default_panel,rectangle,load
from studio_opacity import load as load_opacity
from asset_root import asset_root
from offline_web import runtime_versions,allowed_url
from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEngineSettings

def main():
    if len(sys.argv)!=2 or not getattr(sys,"frozen",False): return 2
    report=Path(sys.argv[1])
    result={"ok":False,"packaged":True,"templates":[],"rendered":[]}
    try:
        result["runtime"]=runtime_versions()
        assert result["runtime"]["pyside"] and result["runtime"]["qt"]
        assert allowed_url(QUrl("data:text/html,hello")) and allowed_url(QUrl("about:blank"))
        assert not any(allowed_url(QUrl(u)) for u in ("https://example.invalid/","file:///C:/test","http://127.0.0.1:1/","blob:https://example.invalid/id"))
        root=asset_root()
        for key in TEMPLATES:
            html=preview_html(root,key,default_panel())
            assert "SYNTHETIC" in html
            result["templates"].append(key)
        from qt_live_mining import mining_html
        from qt_live_survey import survey_html
        from qt_live_combat import combat_html,bounty_html
        from qt_live_carrier import carrier_html
        from qt_live_logistics import logistics_html
        from qt_live_cargo_mining import instrument_html
        from qt_live_operations import operations_html
        from qt_live_scout_intel import intel_html
        from qt_live_alerts import alerts_html
        for html in (mining_html(root),survey_html(root),carrier_html(root),logistics_html(root),
                     *(combat_html(root,k) for k in ("own","target")),bounty_html(root),
                     *(instrument_html(root,k) for k in ("cargo","miningSession")),
                     *(operations_html(root,k) for k in ("mission","trade")),
                     *(intel_html(root,k) for k in ("scoutBoard","scoutNearby","localIntel")),
                     *(alerts_html(root,k) for k in ("factionAlerts","orderAlerts"))):
            assert 'class="preview"' not in html and "ADVANCED PREVIEW · READ-ONLY" not in html
        result["liveFooterRemoved"]=True
        app=QApplication([])
        app.setQuitOnLastWindowClosed(False)
        with tempfile.TemporaryDirectory(prefix="mongrel-studio-package-test-") as tmp:
            layout=Path(tmp)/"studio.json"
            studio=Studio(layout)
            studio.screen_timer.stop()
            studio.preview_timer.stop()
            studio.show()
            assert studio.web_profile.isOffTheRecord()
            attr=QWebEngineSettings.WebAttribute
            for flag in (attr.LocalContentCanAccessRemoteUrls,attr.LocalContentCanAccessFileUrls,
                         attr.JavascriptCanOpenWindows,attr.JavascriptCanAccessClipboard,attr.JavascriptCanPaste,
                         attr.LocalStorageEnabled,attr.DnsPrefetchEnabled):
                assert not studio.page.settings().testAttribute(flag)
            result["offlinePolicy"]=True
            for key in ("navigation","factionAlerts","bounties","miningCompass","logistics","target"):
                studio.instrument.setCurrentIndex(studio.instrument.findData(key))
                studio.preview_timer.stop()
                loop=QEventLoop()
                loaded=[]
                def finished(ok):
                    loaded.append(ok)
                    loop.quit()
                studio.view.loadFinished.connect(finished)
                timer=QTimer()
                timer.setSingleShot(True)
                timer.timeout.connect(loop.quit)
                timer.start(15000)
                studio.render_preview()
                if not loaded: loop.exec()
                timer.stop()
                studio.view.loadFinished.disconnect(finished)
                assert loaded and loaded[-1]
                values=[]
                def done(value):
                    values.append(value)
                    loop.quit()
                timer.start(5000)
                studio.page.runJavaScript("""JSON.stringify({
                    appearance:document.documentElement.dataset.appearance,
                    sections:[...document.querySelectorAll('section[aria-label]')].filter(e=>!e.hidden).map(e=>e.getAttribute('aria-label')),
                    synthetic:document.body.textContent.includes('SYNTHETIC')
                })""",0,done)
                if not values: loop.exec()
                timer.stop()
                assert values and json.loads(values[0])=={"appearance":"standard","sections":[TEMPLATES[key][1]],"synthetic":True}
                if key in ("bounties","target"):
                    values.clear()
                    test_script = """JSON.stringify({
                        name:document.getElementById('voucherFaction').textContent,
                        unclaimed:document.getElementById('factionUnclaimed').textContent,
                        earned:document.getElementById('factionEarned').textContent
                    })""" if key=="bounties" else """(() => {
                        const f={schema:1,connected:true,target:{verifiedTarget:true,pilotName:'Qualification contact',ship:'Chieftain',scanStage:3,legalStatus:'Warrant',bounty:1000}};
                        // Simulate Windows Animation effects OFF on every runner.
                        const originalMatchMedia=window.matchMedia;
                        window.matchMedia=()=>({matches:true});
                        document.documentElement.dataset.motion='system';
                        renderShipCombat(f);
                        const suppressed=!activeAlert&&document.getElementById('targetAlert').hidden;
                        document.documentElement.dataset.motion='on';
                        f.target.scanStage=1;delete f.target.pilotName;
                        renderShipCombat(f,true);
                        const deferred=targetAlertPending()&&!activeAlert&&document.getElementById('targetAlert').hidden;
                        const started=presentTargetAlert()==='animated';
                        const first=activeAlert?.[0];
                        const duration=first?.effect.getTiming().duration??null;
                        f.target.scanStage=2;f.target.bounty=1100;renderShipCombat(f,true);presentTargetAlert();
                        const same=activeAlert?.[0]===first;
                        f.target.scanStage=3;f.target.pilotName='Override contact';f.target.legalStatus='Wanted';
                        renderShipCombat(f);
                        const enriched=activeAlert?.[0]===first&&document.querySelector('.target-alert-word').textContent==='WANTED';
                        stopTargetAlert();renderShipCombat(f);
                        const quiet=document.getElementById('targetAlert').hidden;
                        // A freshly selected anonymous ship of the same hull
                        // begins a new scan cycle and warrants its own cue.
                        f.target.scanStage=2;delete f.target.pilotName;renderShipCombat(f);
                        const next=!!activeAlert;
                        document.documentElement.dataset.motion='off';renderShipCombat(f);
                        const off=document.getElementById('targetAlert').hidden;
                        window.matchMedia=originalMatchMedia;
                        return JSON.stringify({suppressed,deferred,started,duration,same,enriched,quiet,next,off,status:document.getElementById('legalStatus').textContent});
                    })()"""
                    timer.start(5000)
                    studio.page.runJavaScript(test_script,0,done)
                    if not values: loop.exec()
                    timer.stop()
                    assert values
                    checked=json.loads(values[0])
                    if key=="bounties":
                        assert checked=={"name":"Example faction","unclaimed":"2,810,000 Cr","earned":"1,320,000 Cr"},checked
                        result["issuerBountyPreview"]=True
                    else:
                        assert checked["duration"]==2300,checked
                        assert all(checked[k] for k in ("suppressed","deferred","started","same","enriched","quiet","next","off")),checked
                        assert checked["status"]=="WANTED",checked
                        result["targetAlertPreview"]=True
                motion_scripts={
                    "bounties": """(() => {
                        const f={schema:1,connected:true,bounties:{unclaimed:200000,runEarned:100000,runKills:1}};
                        const off={schema:1,connected:false},root=document.documentElement;
                        window.matchMedia=()=>({matches:true});
                        root.dataset.motion='on';renderBounties(off);renderBounties(f);renderBounties(f);
                        const baseline=!bountyCue;
                        f.bounties.unclaimed=250000;f.bounties.runEarned=150000;f.bounties.runKills=2;renderBounties(f);
                        const first=bountyCue,award=!!first&&$('voucherGain').textContent==='+50,000 Cr'&&
                            $('voucherTotal').textContent==='250,000 Cr'&&!$('voucherCountup').hidden;
                        renderBounties(f);const repeat=bountyCue===first;
                        f.bounties.unclaimed=0;renderBounties(f);const redemption=bountyCue===first&&$('voucherCountup').hidden;
                        renderBounties(off);renderBounties(f);const reconnect=!bountyCue;
                        root.dataset.motion='system';f.bounties.runEarned+=100;renderBounties(f);const system=!bountyCue;
                        root.dataset.motion='off';f.bounties.runEarned+=100;renderBounties(f);const disabled=!bountyCue;
                        root.dataset.motion='on';f.bounties.runEarned+=100;renderBounties(f);const override=!!bountyCue;
                        f.bounties.runEarned=0;f.bounties.runKills=0;renderBounties(f);const reset=!bountyCue;
                        return JSON.stringify({baseline,award,repeat,redemption,reconnect,system,disabled,override,reset});
                    })()""",
                    "logistics": """(() => {
                        const f=JSON.parse(JSON.stringify(window.logisticsFixture)),d=f.logistics,root=document.documentElement;
                        const off={schema:1,connected:false},fill=()=>document.querySelector('.project-progress-track i');
                        window.matchMedia=()=>({matches:true});root.dataset.motion='on';
                        renderLogistics(off);renderLogistics(f);const baseline=!fill().getAnimations().length;
                        d.projects[0].completionPct=65;d.rows[1].need-=200;d.remaining-=200;renderLogistics(f);
                        const first=fill().getAnimations()[0],material=document.querySelectorAll('[data-material-key]')[2];
                        const progress=!!first&&fill().style.width==='65%'&&$('remaining').textContent==='3,480 t';
                        const delivery=!!material.getAnimations().length;
                        d.updatedAt='2026-12-19T00:00:00Z';renderLogistics(f);const repeat=fill().getAnimations()[0]===first;
                        d.state='REPORT UNCERTAIN';renderLogistics(f);
                        const uncertain=!document.querySelector('.project-progress')&&!$('remaining').getAnimations().length;
                        d.state='CURRENT';renderLogistics(f);const reconnect=!fill().getAnimations().length;
                        d.projects[0].completionPct=100;renderLogistics(f);
                        const completed=document.querySelector('.project-progress').dataset.complete==='true'&&
                            document.querySelector('.project-progress').getAnimations().length===1;
                        d.projects[0].name='Another project';d.projects[0].completionPct=30;renderLogistics(f);
                        const switched=!fill().getAnimations().length;
                        root.dataset.motion='system';d.projects[0].completionPct=40;renderLogistics(f);const system=!fill().getAnimations().length;
                        root.dataset.motion='off';d.projects[0].completionPct=50;renderLogistics(f);const disabled=!fill().getAnimations().length;
                        return JSON.stringify({baseline,progress,delivery,repeat,uncertain,reconnect,completed,switched,system,disabled});
                    })()""",
                    "miningCompass": """(() => {
                        const f=JSON.parse(JSON.stringify(window.showcaseFixture)),m=f.mining,root=document.documentElement;
                        const off={schema:1,connected:false},arrow=()=>document.querySelector('#center .arrow');
                        const ring=()=>document.querySelector('#deposit .fix-ring'),range=()=>document.querySelector('#deposit .range');
                        window.matchMedia=()=>({matches:true});root.dataset.motion='on';
                        renderShowcase(off);delete m.center.nav.relative;m.center.nav.bearing=359; renderShowcase(f);
                        m.center.nav.bearing=1;renderShowcase(f);const wrap=arrow().style.transform==='rotate(361deg)'&&
                            document.querySelector('#center .bearing').textContent==='001°';
                        const intent={body:m.body,signal:m.signal,commodity:m.deposit.commodity};
                        renderShowcase({schema:1,connected:true,miningNavigation:intent});renderShowcase(f);
                        const first=ring().getAnimations()[0],acquire=!!first;
                        renderShowcase(f);const repeat=ring().getAnimations()[0]===first;
                        m.deposit.nav.distance=240;renderShowcase(f);
                        const approach=range().dataset.near==='true'&&ring().getAnimations()[0]!==first&&range().textContent==='240 m';
                        const second=ring().getAnimations()[0];m.deposit.nav.distance=260;renderShowcase(f);
                        const hysteresis=range().dataset.near==='true'&&ring().getAnimations()[0]===second;
                        m.deposit.nav.distance=360;renderShowcase(f);const exit=range().dataset.near==='false';
                        m.center.nav.relative=-12;renderShowcase(f);const mode=arrow().style.transform==='rotate(-12deg)'&&getComputedStyle(arrow()).transitionProperty==='none'&&getComputedStyle(arrow()).transitionDuration==='0s';
                        root.dataset.motion='off';m.deposit.nav.distance=200;renderShowcase(f);const disabled=!ring().getAnimations().length;
                        root.dataset.motion='system';m.center.nav.relative=12;renderShowcase(f);const system=getComputedStyle(arrow()).transitionProperty==='none'&&getComputedStyle(arrow()).transitionDuration==='0s';
                        renderShowcase(off);const lost=range().dataset.near==='false'&&arrow().style.display==='none';
                        return JSON.stringify({wrap,acquire,repeat,approach,hysteresis,exit,mode,disabled,system,lost});
                    })()"""
                }
                if key in motion_scripts:
                    values.clear()
                    timer.start(5000)
                    studio.page.runJavaScript(motion_scripts[key],0,done)
                    if not values: loop.exec()
                    timer.stop()
                    assert values and values[0],key
                    motion_checks=json.loads(values[0])
                    assert motion_checks and all(motion_checks.values()),(key,motion_checks)
                    result[key+"Motion"]=motion_checks
                if key=="logistics":
                    # Qualify the actual fitting renderer too. Repeated fit
                    # passes must not consume or restart the progress cue.
                    from appearance import appearance_html
                    loaded.clear();studio.view.loadFinished.connect(finished)
                    timer.start(15000)
                    studio.view.setZoomFactor(.65)
                    studio.view.setHtml(appearance_html(logistics_html(root),"standard","on"))
                    if not loaded: loop.exec()
                    timer.stop();studio.view.loadFinished.disconnect(finished)
                    assert loaded and loaded[-1]
                    values.clear();timer.start(5000)
                    studio.page.runJavaScript("""(() => {
                        const f={schema:1,connected:true,logistics:{state:'CURRENT',projects:[{name:'Facility',completionPct:62}],
                          projectsOmitted:0,rowsOmitted:0,remaining:3680,showShip:false,showCarrier:false,construction:true,
                          rows:[{name:'Steel',need:3680}]}};
                        renderFittedLogistics(f);
                        f.logistics.projects[0].completionPct=65;f.logistics.rows[0].need=3480;f.logistics.remaining=3480;
                        const observed=JSON.parse(renderFittedLogistics(f)),fill=document.querySelector('.project-progress-track i');
                        const first=fill?.getAnimations()[0];f.logistics.updatedAt='2026-12-19T00:00:00Z';
                        renderFittedLogistics(f);
                        return JSON.stringify({fits:observed.fits,exact:observed.remaining==='3,480 t',
                          progress:!!first,repeat:!!first&&document.querySelector('.project-progress-track i')?.getAnimations()[0]===first});
                    })()""",0,done)
                    if not values: loop.exec()
                    timer.stop()
                    assert values and values[0]
                    live_checks=json.loads(values[0])
                    assert live_checks and all(live_checks.values()),live_checks
                    result["logisticsMotionLive"]=live_checks
                result["rendered"].append(key)
            # Exercise the live renderer, not just the already-visible Studio
            # preview. A compact, initially oversized window must fit before
            # a real alert is consumed, even with OS reduced motion enabled.
            from types import SimpleNamespace
            from qt_live_combat import TargetPanel
            from studio_layout import defaults,replace_panel,save as save_layout
            from studio_runtime import placements
            assert studio.selection()[1]=="target" and studio.motion.findData("on")>=0
            studio.motion.setCurrentIndex(studio.motion.findData("on"))
            assert studio.panel()["motion"]=="on"
            studio.revert();studio.preview_timer.stop()
            target_layout=Path(tmp)/"target-test.json"
            cfg=defaults();cfg["enabled"]=True
            cfg=replace_panel(cfg,"combat","target",{"visible":True,"width":.10,"height":.10,
                                                     "scale":1.5,"motion":"on"})
            save_layout(target_layout,cfg)
            area=app.primaryScreen().availableGeometry()
            screen_rect=(area.x(),area.y(),area.width(),area.height())
            placement=placements(target_layout,"combat",["target"],{"wide":screen_rect},"wide")["target"]
            assert placement["motion"]=="on"
            # Be deterministic even on runners with unusually large displays.
            placement["rect"]=(area.x(),area.y(),min(300,area.width()),min(240,area.height()))
            payload={"schema":1,"connected":True,"currentSystem":"Synthetic system","presentationPanels":["target"],
                     "target":{"verifiedTarget":True,"ship":"Chieftain","scanStage":2,
                               "legalStatus":"Warrant","bounty":1000}}
            box=SimpleNamespace(closed=False,current=lambda:payload)
            native_events=[];errors=[]
            panel=TargetPanel(root,studio.web_profile,area,box,lambda **row:native_events.append(row),
                              lambda *args:errors.append(args),placement=placement)
            def pump(predicate,tick=False):
                deadline=time.monotonic()+12
                while time.monotonic()<deadline and not errors:
                    app.processEvents()
                    if tick: panel.tick(payload)
                    if predicate(): return
                    time.sleep(.015)
                raise AssertionError({"nativeTargetErrors":errors,"events":native_events[-12:]})
            try:
                pump(lambda:panel.loaded)
                assert not panel.widget.isVisible()
                # Override the browser preference inside this isolated test page.
                replies=[]
                panel.page.runJavaScript("window.matchMedia=()=>({matches:true});document.documentElement.dataset.motion",
                                        0,replies.append)
                pump(lambda:bool(replies))
                assert replies==["on"],replies
                def alerts(): return [e for e in native_events if e.get("event")=="target_alert"]
                pump(lambda:len(alerts())==1,tick=True)
                assert alerts()[0]["status"]=="animated" and alerts()[0]["visible"] and not alerts()[0]["ghost"],native_events
                first_index=native_events.index(alerts()[0])
                assert any(e.get("event")=="studio_auto_fit" for e in native_events[:first_index]),native_events
                assert any(e.get("event")=="target_frame" and e.get("visible") and not e.get("ghost")
                           for e in native_events[:first_index]),native_events
                payload["target"]={**payload["target"],"bounty":1200,"scanStage":3,
                                   "pilotName":"Synthetic live contact","legalStatus":"Wanted"}
                pump(lambda:panel.last is not None and panel.last[0].get("target",{}).get("bounty")==1200
                     and not panel.pending,tick=True)
                assert len(alerts())==1
                payload["target"]={k:v for k,v in payload["target"].items() if k!="pilotName"}
                payload["target"]={**payload["target"],"scanStage":2,"legalStatus":"Warrant"}
                pump(lambda:len(alerts())==2,tick=True)
                assert all(e["status"]=="animated" and e["visible"] and not e["ghost"] for e in alerts()),alerts()
                result["targetAlertLive"]=True
            finally:
                panel.hide();panel.widget.deleteLater();app.processEvents()
            # Exercise the packaged on-desktop guide with actual QWidget
            # geometry and native mouse-event handlers, then revert the draft.
            studio.instrument.setCurrentIndex(studio.instrument.findData("navigation"))
            studio.preview_timer.stop()
            studio.arrange_button.click()
            app.processEvents()
            guide=studio.guide
            assert guide.isVisible()
            screens,primary=studio.screen_provider()
            initial=rectangle(studio.panel(),screens,primary)["rect"]
            assert guide.geometry().getRect()==initial
            def drag(local,delta):
                local=QPointF(*local)
                start=QPointF(guide.geometry().topLeft())+local
                finish=start+QPointF(*delta)
                left=Qt.MouseButton.LeftButton
                none=Qt.MouseButton.NoButton
                mods=Qt.KeyboardModifier.NoModifier
                QApplication.sendEvent(guide,QMouseEvent(QEvent.Type.MouseButtonPress,local,start,left,left,mods))
                QApplication.sendEvent(guide,QMouseEvent(QEvent.Type.MouseMove,local+QPointF(*delta),finish,none,left,mods))
                endlocal=finish-QPointF(guide.geometry().topLeft())
                QApplication.sendEvent(guide,QMouseEvent(QEvent.Type.MouseButtonRelease,endlocal,finish,left,none,mods))
                app.processEvents()
            drag((24,24),(40,20))
            moved=rectangle(studio.panel(),screens,primary)["rect"]
            assert moved[:2]==(initial[0]+40,initial[1]+20) and moved[2:]==initial[2:]
            assert guide.geometry().getRect()==moved and not layout.exists()
            drag((guide.width()-8,guide.height()-8),(48,20))
            resized=rectangle(studio.panel(),screens,primary)["rect"]
            assert resized[:2]==moved[:2] and resized[2]>moved[2]
            assert guide.geometry().getRect()==resized and not layout.exists()
            studio.arrange_button.click()
            assert not guide.isVisible() and studio.arrange_button.text()=="Arrange on desktop"
            studio.revert()
            studio.preview_timer.stop()
            assert studio.draft==studio.baseline and not layout.exists()
            result["desktopGuide"]=True
            # Actual browser resource request against an isolated loopback witness.
            # Never contact an external website or production service.
            hits=[]
            class Witness(BaseHTTPRequestHandler):
                def do_GET(self):
                    hits.append(self.path)
                    self.send_response(204)
                    self.end_headers()
                def log_message(self,*args): pass
            server=ThreadingHTTPServer(("127.0.0.1",0),Witness)
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                probe="http://127.0.0.1:"+str(server.server_port)+"/offline-probe"
                studio.page.runJavaScript("""window.offlineProbe='pending';
                    const probeImage=new Image();
                    probeImage.onload=()=>window.offlineProbe='loaded';
                    probeImage.onerror=()=>window.offlineProbe='blocked';
                    probeImage.src="""+json.dumps(probe)+""";
                    document.body.appendChild(probeImage);""")
                deadline=time.monotonic()+5
                status=None
                while time.monotonic()<deadline:
                    values=[]
                    loop=QEventLoop()
                    def observed(value):
                        values.append(value)
                        loop.quit()
                    studio.page.runJavaScript("window.offlineProbe",0,observed)
                    QTimer.singleShot(200,loop.quit)
                    if not values: loop.exec()
                    if values and values[-1] in ("blocked","loaded"):
                        status=values[-1]
                        break
                assert status=="blocked" and not hits
                result["loopbackResourceBlocked"]=True
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)
            studio.preview_timer.stop()
            assert not layout.exists()
            studio.visible.setChecked(True)
            studio.numbers["width"].setValue(38)
            studio.opacity.setValue(63)
            profile,key=studio.selection()
            request=layout.parent/(".studio-close-"+"a"*32)
            request.write_bytes(b"save-close")
            # The real packaged Qt editor must save the unsaved draft and
            # transparency before closing for an update, without a prompt.
            assert handle_save_close(studio,request)
            app.processEvents()
            assert not request.exists() and not studio.isVisible()
            assert load(layout)==studio.draft==studio.baseline
            assert load_opacity(layout)[profile][key]==.63
        result["ok"]=True
    except Exception as exc:
        result["error"]=type(exc).__name__+": "+str(exc)
        result["traceback"]=traceback.format_exc(limit=4)
    report.write_text(json.dumps(result,indent=2),encoding="utf-8")
    return 0 if result["ok"] else 1
