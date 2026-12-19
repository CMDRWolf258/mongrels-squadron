"""Synthetic package-only diagnostic. No network or installed configuration."""
import json
from pathlib import Path
import sys
import tempfile
import time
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
            for key in ("navigation","factionAlerts","bounties","miningCompass","target"):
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
                        const f={schema:1,connected:true,target:{verifiedTarget:true,pilotName:'Qualification contact',ship:'Chieftain',legalStatus:'Warrant',bounty:1000}};
                        renderShipCombat(f);
                        const first=activeAlert?.[0], reduced=matchMedia('(prefers-reduced-motion: reduce)').matches||document.documentElement.dataset.motion==='off';
                        const started=reduced?!first:!!first&&!document.getElementById('targetAlert').hidden;
                        const duration=first?.effect.getTiming().duration??null;
                        f.target.bounty=1100;renderShipCombat(f);
                        const same=activeAlert?.[0]===first;
                        stopTargetAlert();renderShipCombat(f);
                        const quiet=document.getElementById('targetAlert').hidden;
                        f.target.legalStatus='Wanted';renderShipCombat(f);
                        const next=reduced?!activeAlert:!!activeAlert;
                        document.documentElement.dataset.motion='off';renderShipCombat(f);
                        const off=document.getElementById('targetAlert').hidden;
                        return JSON.stringify({reduced,started,duration,same,quiet,next,off,status:document.getElementById('legalStatus').textContent});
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
                        assert checked["duration"]==(None if checked["reduced"] else 2300),checked
                        assert all(checked[k] for k in ("started","same","quiet","next","off")),checked
                        assert checked["status"]=="WANTED",checked
                        result["targetAlertPreview"]=True
                result["rendered"].append(key)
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
    report.write_text(json.dumps(result,indent=2),encoding="utf-8")
    return 0 if result["ok"] else 1
