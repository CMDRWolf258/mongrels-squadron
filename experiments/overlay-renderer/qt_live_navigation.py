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
    from PySide6.QtCore import Qt,QTimer
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout
    from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEnginePage
    from PySide6.QtWebEngineWidgets import QWebEngineView
    app=QApplication([])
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
    widget.setGeometry(area.x()+20,area.y()+60,min(460,area.width()),min(600,area.height()-60))
    layout=QVBoxLayout(widget); layout.setContentsMargins(0,0,0,0)
    view=QWebEngineView(widget)
    view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    profile=QWebEngineProfile(widget)
    page=QWebEnginePage(profile,view); page.setBackgroundColor(QColor(0,0,0,0))
    view.setPage(page);layout.addWidget(view)
    box=LatestFrame()
    Thread(target=read_stream,args=(sys.stdin.buffer,box),daemon=True).start()
    timer=QTimer(widget);timer.setInterval(100)
    state={"pending":False,"last":None,"started":0,"loaded":False}
    import time
    def tick():
        if box.closed:
            widget.hide()
            app.quit()
            return
        if not state["loaded"]: return
        if state["pending"]:
            # A stuck browser must never leave active stale guidance visible.
            if time.monotonic()-state["started"]>2:
                widget.hide()
                app.quit()
            return
        frame=box.current()
        signature=json.dumps(frame,sort_keys=True)
        if signature==state["last"]: return
        widget.hide() if not frame["connected"] else None
        state.update(pending=True,started=time.monotonic())
        def done(raw):
            state["pending"]=False
            state["last"]=signature
            # A callback from an old frame cannot re-show stale guidance.
            if box.closed: app.quit();return
            latest=box.current()
            if latest["connected"] and json.dumps(latest,sort_keys=True)==signature:
                widget.show()
            else:
                widget.hide()
        page.runJavaScript(script_for(frame),0,done)
    def loaded(ok):
        if not ok: app.quit();return
        state["loaded"]=True
    view.loadFinished.connect(loaded)
    timer.start()
    QTimer.singleShot(15000,lambda:app.quit() if not state["loaded"] else None)
    view.setHtml(html)
    app.exec()
    return 0

if __name__=="__main__":
    raise SystemExit(main())
