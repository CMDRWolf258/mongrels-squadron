"""Experimental output-only navigation window. Receives projected frames only."""
from pathlib import Path
import json
import os
import sys
from threading import Thread
from host import script_for
from frame_transport import LatestFrame,read_stream,OFFLINE

def main():
    if os.name!="nt": return 2
    diagnostic=sys.argv[1:]==["--diagnostic"]
    if sys.argv[1:] and not diagnostic: return 2
    def report(**values):
        if diagnostic: print(json.dumps(values),flush=True)
    from PySide6.QtCore import Qt,QTimer
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout
    from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEnginePage
    from PySide6.QtWebEngineWidgets import QWebEngineView
    app=QApplication([])
    # The preview can remain hidden indefinitely; closing/hiding its only
    # window must not stop the application event loop.
    app.setQuitOnLastWindowClosed(False)
    root=Path(__file__).resolve().parents[2]
    html=(root/"experiments/overlay-renderer/navigation.html").read_text(encoding="utf-8")
    sprite=(root/"shared/icons/mongrel.svg").read_text(encoding="utf-8")
    marker="<!-- MONGREL_SHARED_ICON_SPRITE -->"
    original='<svg xmlns="http://www.w3.org/2000/svg">'
    if html.count(marker)!=1 or not sprite.startswith(original): return 2
    html=html.replace(marker,sprite.replace(original,original[:-1]+' width="0" height="0" aria-hidden="true" style="position:absolute;overflow:hidden">',1),1)
    # Never expose the synthetic route fixture in a live window.
    html=html.replace("OVERLAY LAB · SYNTHETIC PREVIEW · NO LIVE CONTROLS","ADVANCED PREVIEW · READ-ONLY")
    start=html.rfind("renderOverlay({schema:1,connected:true,")
    end=html.find(";",start)
    if start<0 or end<0: return 2
    html=html[:start]+"renderOverlay({schema:1,connected:false});"+html[end+1:]
    widget=QWidget(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|
        Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowTransparentForInput|
        Qt.WindowType.WindowDoesNotAcceptFocus)
    widget.setWindowTitle("Mongrel HUD | Advanced Navigation Preview")
    widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    area=app.primaryScreen().availableGeometry()
    if area.width()<300 or area.height()<480: return 2
    widget.setGeometry(area.x()+20,area.y()+60,min(460,area.width()-20),min(600,area.height()-60))
    layout=QVBoxLayout(widget); layout.setContentsMargins(0,0,0,0)
    view=QWebEngineView(widget)
    view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    profile=QWebEngineProfile(widget)
    page=QWebEnginePage(profile,view); page.setBackgroundColor(QColor(0,0,0,0))
    view.setPage(page);layout.addWidget(view)
    layout.activate()
    view.resize(widget.size())
    # Keep the document active while its native window is hidden. Qt
    # otherwise marks the WebEngine page invisible and may defer rendering.
    page.setVisible(True)
    box=LatestFrame()
    Thread(target=read_stream,args=(sys.stdin.buffer,box),daemon=True).start()
    timer=QTimer(widget);timer.setInterval(100)
    state={"pending":False,"last":None,"started":0,"loaded":False,"exit":0}
    import time
    def shutdown(reason,error=False):
        widget.hide()
        state["exit"]=int(error)
        report(event="exit",reason=reason,visible=widget.isVisible())
        app.quit()
    def tick():
        if box.closed:
            shutdown("stream_closed")
            return
        if not state["loaded"]: return
        frame=box.current()
        signature=json.dumps(frame,sort_keys=True)
        if not frame["connected"] and widget.isVisible():
            widget.hide()
            page.setVisible(True)
        if state["pending"]:
            if time.monotonic()-state["started"]>2:
                shutdown("render_timeout",True)
            return
        if signature==state["last"]: return
        page.setVisible(True)
        state.update(pending=True,started=time.monotonic())
        def done(raw):
            state["pending"]=False
            if box.closed:
                shutdown("stream_closed")
                return
            try:
                observed=json.loads(raw)
                nav=frame.get("navigation",{})
                saved=frame.get("savedNavigation")
                expected=("REFUEL REQUIRED" if nav.get("refuelPending") else "ROUTE ACTIVE") if nav.get("active") else "ARRIVED" if nav.get("completed") else "SAVED · UNVERIFIED" if saved else "STANDBY" if frame["connected"] else "OFFLINE"
                if observed.get("state")!=expected or observed.get("fits") is not True:
                    raise ValueError("invalid_render")
            except (ValueError,TypeError,AttributeError):
                shutdown("invalid_render",True)
                return
            latest=box.current()
            same=json.dumps(latest,sort_keys=True)==signature
            state["last"]=signature if same else None
            if latest["connected"] and same:
                widget.show()
            else:
                widget.hide()
                page.setVisible(True)
            report(event="frame",state=observed["state"],visible=widget.isVisible())
        page.runJavaScript(script_for(frame)+"""; JSON.stringify({
            state:document.getElementById('state').textContent,
            fits:document.documentElement.scrollWidth<=innerWidth+1 &&
                document.querySelector('.shell').getBoundingClientRect().bottom<=innerHeight+1
        })""",0,done)
    def loaded(ok):
        if not ok:
            shutdown("page_load_failed",True)
            return
        state["loaded"]=True
        page.setVisible(True)
        report(event="ready",visible=widget.isVisible())
        QTimer.singleShot(0,tick)
    view.loadFinished.connect(loaded)
    timer.timeout.connect(tick)
    timer.start()
    QTimer.singleShot(15000,lambda:shutdown("load_timeout",True) if not state["loaded"] else None)
    view.setHtml(html)
    app.exec()
    return state["exit"]

if __name__=="__main__":
    raise SystemExit(main())
