"""Isolated Qt WebEngine candidate; synthetic navigation only, no game or HUD access."""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
from threading import Event, Thread
import time
import sys
from host import TITLE, fixtures, script_for, native_observation
from frame_transport import LatestFrame, read_stream

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test",required=True,type=Path)
    parser.add_argument("--stream-test",action="store_true",help="Synthetic inherited pipe qualification only.")
    parser.add_argument("--panels",type=int,choices=(1,3),default=1)
    args=parser.parse_args()
    if args.panels!=1 and not args.stream_test:
        parser.error("Multiple panels are available only in synthetic stream qualification.")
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
    panels=[(overlay,view,page)]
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
    exited=Event()
    started=time.monotonic()
    def finish(error=None):
        if finished.is_set(): return
        if error: report["error"]=str(error)
        report["elapsedSeconds"]=round(time.monotonic()-started,2)
        args.self_test.write_text(json.dumps(report,indent=2),encoding="utf-8")
        finished.set()
        for widget,_,_ in reversed(panels):
            widget.close()
        witness.close()
        app.quit()
    def watchdog():
        if not exited.wait(70 if args.stream_test else 50):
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
            if args.stream_test and report["ok"]:
                prepare_stream_panels()
            else:
                finish()
        except Exception as exc: finish(type(exc).__name__)
    def prepare_stream_panels():
        if args.panels==1:
            begin_stream()
            return
        # Three independently positioned native windows, one Qt application
        # and one off-the-record WebEngine profile. The identical templates
        # make the single/three-panel workload comparison reproducible.
        geometry=witness.screen().availableGeometry()
        width=min(460,geometry.width()//3)
        if width<280 or geometry.height()<440:
            report["ok"]=False
            finish("insufficient_test_desktop")
            return
        height=420
        overlay.setGeometry(geometry.x(),geometry.y()+40,width,height)
        remaining=set(range(1,args.panels))
        def loaded(index,ok):
            if finished.is_set(): return
            if not ok:
                report["ok"]=False
                finish("multi_panel_load_failed")
                return
            remaining.discard(index)
            if not remaining:
                QTimer.singleShot(150,verify_panels)
        def verify_panels():
            report["multiPanel"]={"panelCount":len(panels),"sharedProfile":all(p.profile()==profile for _,_,p in panels),
                "distinctPositions":len({(w.x(),w.y()) for w,_,_ in panels})==len(panels),
                "allVisible":all(w.isVisible() for w,_,_ in panels),
                "witnessForegroundAfterShow":user.GetForegroundWindow()==witness_id}
            report["ok"]=report["ok"] and all(report["multiPanel"][k] for k in ("sharedProfile","distinctPositions","allVisible"))
            if report["ok"]:
                begin_stream()
            else:
                finish("multi_panel_geometry_failed")
        for index in range(1,args.panels):
            widget=QWidget(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|
                Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowTransparentForInput|
                Qt.WindowType.WindowDoesNotAcceptFocus)
            widget.setWindowTitle(TITLE+" | "+str(index+1))
            widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            widget.setGeometry(geometry.x()+width*index,geometry.y()+40,width,height)
            stack=QVBoxLayout(widget)
            stack.setContentsMargins(0,0,0,0)
            browser=QWebEngineView(widget)
            browser.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            browser.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            panel_page=QWebEnginePage(profile,browser)
            panel_page.setBackgroundColor(QColor(0,0,0,0))
            browser.setPage(panel_page)
            stack.addWidget(browser)
            panels.append((widget,browser,panel_page))
            browser.loadFinished.connect(lambda ok,index=index:loaded(index,ok))
            widget.show()
            browser.setHtml(html)
    def begin_stream():
        # Independent receiver thread. Only the latest frame can wait for Qt.
        box=LatestFrame()
        Thread(target=read_stream,args=(sys.stdin.buffer,box),daemon=True).start()
        timer=QTimer(overlay)
        timer.setInterval(100)
        stream_start=time.monotonic()
        cpu_start=time.process_time()
        state={"pending":False,"last":None,"connectedSeen":False,"expiredSeen":False,
               "recovered":False,"offlineAfterEOF":False,"updates":0,"latencies":[]}
        def conclude():
            timer.stop()
            latencies=sorted(state["latencies"])
            elapsed=max(.001,time.monotonic()-stream_start)
            report["stream"]={"updates":state["updates"],"panelCount":len(panels),
                "verifiedPanelUpdates":state["updates"]*len(panels),"expiredWhileOpen":state["expiredSeen"],
                "recoveredAfterTimeout":state["recovered"],"offlineAfterEOF":state["offlineAfterEOF"],
                "elapsedSeconds":round(elapsed,2),
                "callbackP95Ms":round(latencies[min(len(latencies)-1,int(.95*len(latencies)))],1) if latencies else None,
                "parentCpuSeconds":round(time.process_time()-cpu_start,3)}
            report["ok"]=report["ok"] and state["updates"]>=20 and all(
                state[k] for k in ("expiredSeen","recovered","offlineAfterEOF"))
            finish(None if report["ok"] else "stream_qualification_failed")
        def tick():
            if finished.is_set() or state["pending"]: return
            frame=box.current()
            signature=json.dumps(frame,sort_keys=True)
            if signature==state["last"]:
                if box.closed and frame["connected"] is False:
                    # EOF must be confirmed by the renderer, even if already offline.
                    state["offlineAfterEOF"]=True
                    conclude()
                return
            state["pending"]=True
            before=time.monotonic()
            connected=frame["connected"]
            expected="ROUTE ACTIVE" if connected else "OFFLINE"
            expected_next=frame.get("navigation",{}).get("nextSystem","—")
            outstanding=set(range(len(panels)))
            def received(index,raw):
                if finished.is_set(): return
                try:
                    observed=json.loads(raw)
                    if observed!={"state":expected,"next":expected_next,"fits":True} or index not in outstanding:
                        raise ValueError("stream_render_mismatch")
                    outstanding.remove(index)
                    if outstanding:
                        return
                    state["pending"]=False
                    state["last"]=signature
                    state["updates"]+=1
                    state["latencies"].append((time.monotonic()-before)*1000)
                    if connected:
                        if state["expiredSeen"]: state["recovered"]=True
                        state["connectedSeen"]=True
                    elif box.closed:
                        state["offlineAfterEOF"]=True
                        conclude()
                    elif state["connectedSeen"]:
                        state["expiredSeen"]=True
                except Exception:
                    report["ok"]=False
                    finish("stream_render_mismatch")
            js=script_for(frame)+"""; JSON.stringify({
                state:document.getElementById('state').textContent,
                next:document.getElementById('next').textContent,
                fits:document.documentElement.scrollWidth<=innerWidth+1 &&
                    document.querySelector('.shell').getBoundingClientRect().bottom<=innerHeight+1
            })"""
            for index,(_,_,panel_page) in enumerate(panels):
                panel_page.runJavaScript(js,0,lambda raw,index=index:received(index,raw))
        timer.timeout.connect(tick)
        timer.start()
        print("OVERLAY_STREAM_READY",flush=True)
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
    exited.set()
    return 0 if report["ok"] else 1

if __name__=="__main__":
    raise SystemExit(main())
