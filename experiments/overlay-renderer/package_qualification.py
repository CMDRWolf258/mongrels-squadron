"""Synthetic package-only diagnostic. No network or installed configuration."""
import json
from pathlib import Path
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from PySide6.QtCore import QEventLoop,QTimer
from PySide6.QtWidgets import QApplication
from overlay_studio import Studio
from studio_preview import TEMPLATES,preview_html
from studio_layout import default_panel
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
            for key in ("navigation","factionAlerts"):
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
                result["rendered"].append(key)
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
            studio.close()
            app.processEvents()
            assert not layout.exists()
        result["ok"]=True
    except Exception as exc:
        result["error"]=type(exc).__name__+": "+str(exc)
    report.write_text(json.dumps(result,indent=2),encoding="utf-8")
    return 0 if result["ok"] else 1
