"""Isolated Qt WebEngine candidate; synthetic navigation only, no game or HUD access."""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
from threading import Event, Thread
import time
from host import TITLE, fixtures, script_for, native_observation

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test",required=True,type=Path)
    args=parser.parse_args()
    if os.name!="nt":
        parser.error("Windows qualification only")
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    app=QApplication([])
    root=Path(__file__).resolve().parents[2]
    html=(root/"experiments/overlay-renderer/navigation.html").read_text(encoding="utf-8")
    sprite=(root/"shared/icons/mongrel.svg").read_text(encoding="utf-8")
    marker="<!-- MONGREL_SHARED_ICON_SPRITE -->"
    assert html.count(marker)==1 and sprite.startswith('<svg xmlns="http://www.w3.org/2000/svg">')
    html=html.replace(marker,sprite.replace('<svg xmlns="http://www.w3.org/2000/svg">',
        '<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" aria-hidden="true" style="position:absolute;overflow:hidden">',1),1)
    # An expendable owned witness, never another application's window.
    witness=QWidget()
    witness.setWindowTitle("Mongrel Overlay Lab | Test witness")
    witness.setGeometry(40,40,640,540)
    witness.setStyleSheet("background:#bc286b")
    witness.show()
    witness.activateWindow()
    overlay=QWidget(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|
        Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowTransparentForInput|
        Qt.WindowType.WindowDoesNotAcceptFocus)
    overlay.setWindowTitle(TITLE)
    overlay.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    overlay.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    overlay.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    overlay.setGeometry(70,100,460,420)
    layout=QVBoxLayout(overlay)
    layout.setContentsMargins(0,0,0,0)
    view=QWebEngineView(overlay)
    view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    profile=QWebEngineProfile(overlay)  # off-the-record
    page=QWebEnginePage(profile,view)
    page.setBackgroundColor(QColor(0,0,0,0))
    view.setPage(page)
    layout.addWidget(view)
    user=ctypes.WinDLL("user32",use_last_error=True)
    user.GetForegroundWindow.restype=wintypes.HWND
    user.WindowFromPoint.argtypes=[wintypes.POINT]
    user.WindowFromPoint.restype=wintypes.HWND
    user.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT]
    user.GetAncestor.restype=wintypes.HWND
    user.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    user.GetWindowRect.restype=wintypes.BOOL
    report={"ok":False,"syntheticOnly":True,"renderer":"qt-webengine","states":[],
            "desktopTransparencyVerified":False,"clickThroughVerified":False,
            "gameCompatibilityVerified":False}
    finished=Event()
    started=time.monotonic()
    def finish(error=None):
        if finished.is_set(): return
        if error: report["error"]=str(error)
        report["elapsedSeconds"]=round(time.monotonic()-started,2)
        args.self_test.write_text(json.dumps(report,indent=2),encoding="utf-8")
        finished.set()
        overlay.close()
        witness.close()
        app.quit()
    def watchdog():
        if not finished.wait(50):
            report["ok"]=False
            report["error"]="host_timeout"
            args.self_test.write_text(json.dumps(report,indent=2),encoding="utf-8")
            os._exit(2)
    Thread(target=watchdog,daemon=True).start()
    witness_id=int(witness.winId())
    observation={}
    def sample():
        try:
            r=wintypes.RECT()
            if not user.GetWindowRect(int(overlay.winId()),ctypes.byref(r)):
                raise RuntimeError("window_rect_unavailable")
            points=[wintypes.POINT(r.left+30,r.top+30),
                    wintypes.POINT((r.left+r.right)//2,(r.top+r.bottom)//2)]
            roots=[]
            for p in points:
                hit=user.WindowFromPoint(p)
                roots.append((user.GetAncestor(hit,2) or hit)==witness_id if hit else False)
            report["native"]=native_observation()
            report["witnessForegroundBefore"]=observation["foreground"]==witness_id
            report["witnessForegroundAfter"]=user.GetForegroundWindow()==witness_id
            report["hitTestWitness"]=roots
            # Desktop pixels sampled only inside the owned witness region.
            # Compare a transparent margin and a painted panel point. DPI and
            # compositor differences may make these observations inconclusive.
            screen=witness.screen()
            def pixel(x,y):
                image=screen.grabWindow(0,x,y,1,1).toImage()
                return image.pixelColor(0,0).name() if not image.isNull() else None
            margin=(overlay.x()+2,overlay.y()+2)
            panel=(overlay.x()+20,overlay.y()+20)
            observed=[pixel(*margin),pixel(*panel)]
            report["pixelProbe"]={"before":observation["pixels"],"after":observed,
                 "marginMatchesWitness":bool(observed[0] and observed[0]==observation["pixels"][0]),
                 "panelDiffersFromWitness":bool(observed[1] and observation["pixels"][1] and observed[1]!=observation["pixels"][1])}
            report["desktopTransparencyVerified"]=False
            report["clickThroughVerified"]=False
            report["ok"]=len(report["states"])==len(fixtures()) and all(s["matches"] for s in report["states"])
            finish()
        except Exception as exc: finish(type(exc).__name__)
    queue=iter(fixtures())
    def advance():
        try:
            frame,expected_state,expected_percent=next(queue)
        except StopIteration:
            QTimer.singleShot(500,sample)
            return
        try:
            before=time.monotonic()
            js=script_for(frame)+"""; JSON.stringify({
                state:document.getElementById('state').textContent,
                percent:document.getElementById('percent').textContent,
                fits:document.documentElement.scrollWidth<=innerWidth+1 &&
                    document.querySelector('.shell').getBoundingClientRect().bottom<=innerHeight+1,
                sharedIcon:getComputedStyle(document.getElementById('icon-shared')).display!=='none',
                transparentBody:getComputedStyle(document.body).backgroundColor==='rgba(0, 0, 0, 0)'
            })"""
            def received(raw):
                try:
                    row=json.loads(raw)
                    row["matches"]=row["state"]==expected_state and row["percent"]==expected_percent and all(
                        row[k] is True for k in ("fits","sharedIcon","transparentBody"))
                    row["elapsedMs"]=round((time.monotonic()-before)*1000,1)
                    report["states"].append(row)
                    QTimer.singleShot(80,advance)
                except Exception as exc: finish(type(exc).__name__)
            page.runJavaScript(js,0,received)
        except Exception as exc: finish(type(exc).__name__)
    def start():
        try:
            observation["foreground"]=user.GetForegroundWindow()
            screen=witness.screen()
            def pixel(x,y):
                image=screen.grabWindow(0,x,y,1,1).toImage()
                return image.pixelColor(0,0).name() if not image.isNull() else None
            observation["pixels"]=[pixel(overlay.x()+2,overlay.y()+2),pixel(overlay.x()+20,overlay.y()+20)]
            overlay.show()
            view.loadFinished.connect(lambda ok: QTimer.singleShot(100,advance) if ok else finish("page_load_failed"))
            view.setHtml(html)
        except Exception as exc: finish(type(exc).__name__)
    QTimer.singleShot(500,start)
    app.exec()
    return 0 if report["ok"] else 1

if __name__=="__main__":
    raise SystemExit(main())
