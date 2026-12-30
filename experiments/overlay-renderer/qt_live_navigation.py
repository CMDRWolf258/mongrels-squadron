"""Experimental output-only navigation window. Receives projected frames only."""
from pathlib import Path
from asset_root import asset_root
import json
import os
import sys
from threading import Thread
from host import script_for
from frame_transport import LatestFrame,RendererFrameReader,read_stream,OFFLINE,UNIFIED_MAX_BYTES
from render_dispatch import RenderDispatch,settled

def main():
    if os.name!="nt": return 2
    from studio_runtime import studio_args,placements,screen_snapshot
    try: args,studio_path,studio_profile=studio_args(sys.argv[1:])
    except ValueError: return 2
    if len(set(args))!=len(args) or any(arg not in ("--diagnostic","--mining","--survey","--combat","--carrier","--logistics","--inventory","--operations","--intel","--local-intel","--alerts","--unified","--health") for arg in args): return 2
    unified="--unified" in args
    health="--health" in args
    if health and (not unified or "--diagnostic" in args): return 2
    if unified and (not studio_path or any(a not in ("--diagnostic","--unified","--health") for a in args)): return 2
    diagnostic="--diagnostic" in args
    mixed="--mining" in args
    survey_enabled="--survey" in args
    combat_enabled="--combat" in args
    if survey_enabled and not mixed or combat_enabled and (mixed or survey_enabled): return 2
    carrier_enabled="--carrier" in args
    if carrier_enabled and (mixed or survey_enabled or combat_enabled): return 2
    logistics_enabled="--logistics" in args
    if logistics_enabled and (mixed or survey_enabled or combat_enabled or carrier_enabled): return 2
    inventory_enabled="--inventory" in args
    if inventory_enabled and (mixed or survey_enabled or combat_enabled or carrier_enabled or logistics_enabled): return 2
    operations_enabled="--operations" in args
    if operations_enabled and (mixed or survey_enabled or combat_enabled or carrier_enabled or logistics_enabled or inventory_enabled): return 2
    intel_enabled="--intel" in args
    local_intel_enabled="--local-intel" in args
    if (intel_enabled or local_intel_enabled) and (mixed or survey_enabled or combat_enabled or carrier_enabled or logistics_enabled or inventory_enabled or operations_enabled or intel_enabled and local_intel_enabled): return 2
    alerts_enabled="--alerts" in args
    if alerts_enabled and (mixed or survey_enabled or combat_enabled or carrier_enabled or logistics_enabled or inventory_enabled or operations_enabled or intel_enabled or local_intel_enabled): return 2
    if unified:
        mixed=survey_enabled=combat_enabled=carrier_enabled=logistics_enabled=inventory_enabled=operations_enabled=intel_enabled=local_intel_enabled=alerts_enabled=True
    slots=3 if survey_enabled or combat_enabled or inventory_enabled or operations_enabled or intel_enabled or alerts_enabled else 2 if mixed or carrier_enabled or logistics_enabled or local_intel_enabled else 1
    def report(**values):
        if diagnostic: print(json.dumps(values),flush=True)
    from PySide6.QtCore import Qt,QTimer
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QLabel
    from PySide6.QtWebEngineCore import QWebEngineProfile,QWebEnginePage
    from PySide6.QtWebEngineWidgets import QWebEngineView
    app=QApplication([])
    # The preview can remain hidden indefinitely; closing/hiding its only
    # window must not stop the application event loop.
    app.setQuitOnLastWindowClosed(False)
    root=asset_root()
    area=app.primaryScreen().availableGeometry()
    configured=None
    initial_screens=None
    if studio_path:
        keys=["navigation"]
        if mixed: keys.append("miningCompass")
        if survey_enabled: keys.append("dss")
        if combat_enabled: keys.extend(("own","target"))
        if unified: keys.extend(("miningIntel","notes","routeItinerary","surfaceNavigation","targetLoadout","bounties","explorationSummary","exobiology","bodyIntelligence","discoveryAlerts","discoveryLog"))
        if carrier_enabled: keys.append("carrier")
        if logistics_enabled: keys.append("logistics")
        if inventory_enabled: keys.extend(("cargo","miningSession"))
        if operations_enabled: keys.extend(("mission","trade"))
        if intel_enabled: keys.extend(("scoutBoard","scoutNearby"))
        if local_intel_enabled: keys.append("localIntel")
        if alerts_enabled: keys.extend(("factionAlerts","orderAlerts"))
        try:
            initial_screens=screen_snapshot(app)
            if unified:
                from studio_layout import load
                from studio_runtime import selected_keys
                keys=selected_keys(load(studio_path),studio_profile)
            configured=placements(studio_path,studio_profile,keys,*initial_screens)
        except (OSError,ValueError,TypeError,KeyError):
            report(event="exit",reason="invalid_studio_layout",visible=False)
            return 2
    def enabled(key):
        return configured is None or key in configured
    def placement(key):
        return configured.get(key) if configured is not None else None
    if configured is None and (area.width()<(980 if slots==3 or logistics_enabled else 620 if slots==2 else 300) or area.height()<(650 if combat_enabled or carrier_enabled or logistics_enabled or inventory_enabled or operations_enabled or intel_enabled or local_intel_enabled or alerts_enabled else 480)): return 2
    width=min(460,(area.width()-20*(slots+1))//slots) if slots>1 else min(460,area.width()-20)
    from offline_web import offline_profile
    profile=offline_profile(app)
    widget=view=page=None
    if enabled("navigation"):
        html=(root/"experiments/overlay-renderer/navigation.html").read_text(encoding="utf-8")
        sprite=(root/"shared/icons/mongrel.svg").read_text(encoding="utf-8")
        marker="<!-- MONGREL_SHARED_ICON_SPRITE -->"
        original='<svg xmlns="http://www.w3.org/2000/svg">'
        if html.count(marker)!=1 or not sprite.startswith(original): return 2
        html=html.replace(marker,sprite.replace(original,original[:-1]+' width="0" height="0" aria-hidden="true" style="position:absolute;overflow:hidden">',1),1)
        # Never expose the synthetic route fixture in a live window.
        html=html.replace('<div class="preview">OVERLAY LAB · SYNTHETIC PREVIEW · NO LIVE CONTROLS</div>', "")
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
        nav_place=placement("navigation")
        widget.setGeometry(*(nav_place["rect"] if nav_place else (area.x()+20,area.y()+60,width,min(600,area.height()-60))))
        if nav_place:
            from appearance import appearance_html
            html=appearance_html(html,nav_place["appearance"],nav_place["motion"])
        layout=QVBoxLayout(widget); layout.setContentsMargins(0,0,0,0)
        view=QWebEngineView(widget)
        view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        page=QWebEnginePage(profile,view); page.setBackgroundColor(QColor(0,0,0,0))
        view.setPage(page);layout.addWidget(view)
        if nav_place:
            widget.setWindowOpacity(nav_place.get("opacity",1.0))
            view.setZoomFactor(nav_place["scale"])
            report(event="studio_window",title=widget.windowTitle(),rect=widget.geometry().getRect(),scale=view.zoomFactor(),opacity=widget.windowOpacity(),visible=widget.isVisible())
        layout.activate()
        view.resize(widget.size())
        # Keep the document active while its native window is hidden. Qt
        # otherwise marks the WebEngine page invisible and may defer rendering.
        page.setVisible(True)
    mailbox=LatestFrame(limit=UNIFIED_MAX_BYTES) if unified else LatestFrame()
    Thread(target=read_stream,args=(sys.stdin.buffer,mailbox),daemon=True).start()
    # All native ticks and JavaScript completion callbacks run on the GUI
    # thread. Reuse the validated read-only display snapshot for that thread.
    box=RendererFrameReader(mailbox)
    timer=QTimer(app);timer.setInterval(100)
    nav_opacity=widget.windowOpacity() if widget is not None else 1.0
    state={"ghost":False,"pending":False,"last":None,"started":0,"loaded":not enabled("navigation"),"exit":0}
    import time
    mining=None
    survey=None
    survey_instruments=[]
    combat=[]
    carrier=None
    logistics=None
    inventory=[]
    operations=[]
    intel=[]
    alerts=[]
    utility=[]
    dispatch=RenderDispatch(diagnostic=diagnostic)
    def shutdown(reason,error=False):
        if widget is not None: widget.hide()
        if mining is not None: mining.hide()
        if survey is not None: survey.hide()
        for panel in survey_instruments: panel.hide()
        for panel in combat: panel.hide()
        if carrier is not None: carrier.hide()
        if logistics is not None: logistics.hide()
        for panel in inventory: panel.hide()
        for panel in operations: panel.hide()
        for panel in intel: panel.hide()
        for panel in alerts+utility: panel.hide()
        state["exit"]=int(error)
        if diagnostic:report(event="render_dispatch",panels=dispatch.summary())
        report(event="exit",reason=reason,visible=bool(widget is not None and widget.isVisible()))
        app.quit()
    if mixed and enabled('miningCompass'):
        from qt_live_mining import MiningPanel
        mining=MiningPanel(root,profile,area,box,report,shutdown,slots=slots,slot=1,placement=placement('miningCompass'))
    if survey_enabled and enabled('dss'):
        from qt_live_survey import SurveyPanel
        survey=SurveyPanel(root,profile,area,box,report,shutdown,slots=slots,slot=2,placement=placement('dss'))
    if unified:
        from qt_live_survey_instruments import ExplorationPanel,ExobiologyPanel,BodyIntelligencePanel,DiscoveryAlertsPanel,DiscoveryLogPanel
        survey_instruments=[cls(root,profile,area,box,report,shutdown,slots=3,slot=i,placement=placement(key))
                for i,(key,cls) in enumerate((("explorationSummary",ExplorationPanel),("exobiology",ExobiologyPanel),("bodyIntelligence",BodyIntelligencePanel),("discoveryAlerts",DiscoveryAlertsPanel),("discoveryLog",DiscoveryLogPanel)),1) if enabled(key)]
    if combat_enabled:
        from qt_live_combat import OwnShipPanel,TargetPanel,BountyPanel,TargetLoadoutPanel
        combat=[cls(root,profile,area,box,report,shutdown,slots=3,slot=i,placement=placement(key))
                for i,(key,cls) in enumerate((('own',OwnShipPanel),('target',TargetPanel)),1) if enabled(key)]
        if unified and enabled("targetLoadout"):
            combat.append(TargetLoadoutPanel(root,profile,area,box,report,shutdown,slots=3,slot=1,placement=placement("targetLoadout")))
        if unified and enabled("bounties"):
            combat.append(BountyPanel(root,profile,area,box,report,shutdown,slots=3,slot=1,placement=placement("bounties")))
    if carrier_enabled and enabled("carrier"):
        from qt_live_carrier import CarrierPanel
        carrier=CarrierPanel(root,profile,area,box,report,shutdown,slots=2,slot=1,placement=placement("carrier"))
    if logistics_enabled and enabled("logistics"):
        from qt_live_logistics import LogisticsPanel
        logistics=LogisticsPanel(root,profile,area,box,report,shutdown,slots=2,slot=1,placement=placement("logistics"))
    if inventory_enabled:
        from qt_live_cargo_mining import CargoPanel,MiningSessionPanel
        if unified and studio_profile=="onfoot":
            from qt_live_backpack import BackpackPanel
            CargoPanel=BackpackPanel
        inventory=[cls(root,profile,area,box,report,shutdown,slots=3,slot=i,placement=placement(key))
                   for i,(key,cls) in enumerate((("cargo",CargoPanel),("miningSession",MiningSessionPanel)),1) if enabled(key)]
    if operations_enabled:
        from qt_live_operations import MissionPanel,TradePanel
        if unified and studio_profile=="onfoot":
            from qt_live_foot_missions import FootMissionPanel
            MissionPanel=FootMissionPanel
        operations=[cls(root,profile,area,box,report,shutdown,slots=3,slot=i,placement=placement(key))
                    for i,(key,cls) in enumerate((("mission",MissionPanel),("trade",TradePanel)),1) if enabled(key)]
    if intel_enabled:
        from qt_live_scout_intel import ScoutBoardPanel,ScoutNearbyPanel
        intel=[cls(root,profile,area,box,report,shutdown,slots=3,slot=i,placement=placement(key))
               for i,(key,cls) in enumerate((("scoutBoard",ScoutBoardPanel),("scoutNearby",ScoutNearbyPanel)),1) if enabled(key)]
    if local_intel_enabled and enabled('localIntel'):
        from qt_live_scout_intel import LocalIntelPanel
        intel.append(LocalIntelPanel(root,profile,area,box,report,shutdown,slots=2,slot=1,placement=placement('localIntel')))
    if alerts_enabled:
        from qt_live_alerts import FactionAlertsPanel,OrderAlertsPanel
        alerts=[cls(root,profile,area,box,report,shutdown,slots=3,slot=i,placement=placement(key))
                for i,(key,cls) in enumerate((("factionAlerts",FactionAlertsPanel),("orderAlerts",OrderAlertsPanel)),1) if enabled(key)]
    if unified:
        from qt_live_utility import MiningIntelPanel,NotesPanel,RouteItineraryPanel
        from qt_live_surface_navigation import SurfaceNavigationPanel
        utility=[cls(root,profile,area,box,report,shutdown,slots=3,slot=1,placement=placement(key))
                 for key,cls in (("miningIntel",MiningIntelPanel),("notes",NotesPanel),("routeItinerary",RouteItineraryPanel),("surfaceNavigation",SurfaceNavigationPanel)) if enabled(key)]
    # Preserve the existing dispatch order and instrument instances. Do not
    # create more WebEngine pages, alter their geometry, or change motion.
    instruments={}
    for key,panel in (("miningCompass",mining),("dss",survey)):
        if panel is not None:instruments[key]=panel
    for panel in survey_instruments+combat:instruments[panel.kind]=panel
    for key,panel in (("carrier",carrier),("logistics",logistics)):
        if panel is not None:instruments[key]=panel
    for panel in inventory+operations+intel+alerts+utility:instruments[panel.kind]=panel
    # A single instrument failure is a degraded renderer, not a dead child.
    # A closed reader fences off outstanding JS callbacks for that instrument.
    class QuarantinedReader:
        closed=True
        def current(self):return OFFLINE
    faults={}
    def quarantine(key,reason,error=True):
        if not unified or not error:
            shutdown(reason,error)
            return
        if key in faults:return
        faults[key]=True
        if key=="navigation":
            state.update(loaded=False,pending=False,last=None)
            widget.hide()
        else:
            panel=instruments[key]
            panel.fault=True
            panel.box=QuarantinedReader()
            panel.loaded=panel.pending=False
            panel.last=None
            panel.hide()
        report(event="panel_quarantined",panel=key,reason=reason)
    if unified:
        for key,panel in instruments.items():
            panel.shutdown=lambda reason,error=False,key=key:quarantine(key,reason,error)
    pause_labels={}
    def pause_badge(key,window,paused):
        badge=pause_labels.get(key)
        visible=bool(paused and window.isVisible())
        if not visible:
            if badge is not None and badge.isVisible():badge.hide()
            return
        if badge is None:
            badge=QLabel("TELEMETRY PAUSED · LAST OBSERVED",window)
            badge.setStyleSheet("QLabel { color: #ffdf9a; background: #172432; border: 1px solid #a78350; padding: 3px 7px; font-size: 10px; font-weight: bold; }")
            badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            badge.adjustSize()
            pause_labels[key]=badge
        badge.move(max(0,(window.width()-badge.width())//2),0)
        if not badge.isVisible():badge.show()
        badge.raise_()
    checks={key:(lambda panel=panel: settled(panel)) for key,panel in instruments.items()}
    health_timer=None
    if health:
        from renderer_health import encode_health
        from takeover_evidence import proof_for,signature,nav_projection
        health_sequence=0
        def pulse():
            nonlocal health_sequence
            if box.closed: return
            rows={}
            current=box.current()
            for key in configured:
                if key=="navigation":
                    loaded,pending,last,visible=state["loaded"],state["pending"],state["last"],widget.isVisible()
                else:
                    panel=instruments[key]
                    loaded,pending,last,visible=panel.loaded,panel.pending,panel.last,panel.widget.isVisible()
                rows[key]={"loaded":bool(loaded),"pending":bool(pending),"visible":bool(visible),
                    "verified":bool(loaded and visible and not pending and last is not None and not current.get("presentationPaused") and not (state["ghost"] if key=="navigation" else panel.ghost))}
                if key in faults:
                    rows[key]={"loaded":False,"pending":False,"visible":False,"verified":False,"fault":True}
                if key=="navigation" and rows[key]["verified"] and last==signature(current):
                    proof=proof_for(nav_projection(current))
                    if proof is not None: rows[key]["proof"]=proof
            health_sequence+=1
            try:
                sys.stdout.buffer.write(encode_health(health_sequence,rows))
                sys.stdout.buffer.flush()
            except (OSError,ValueError):
                health_timer.stop()
                shutdown("health_pipe_closed",True)
        health_timer=QTimer(app)
        health_timer.setInterval(500)
        health_timer.timeout.connect(pulse)
        health_timer.start()
    from takeover_evidence import nav_projection
    def nav_only(frame):
        return nav_projection(OFFLINE if frame.get("presentationPaused") else frame)
    def tick():
        if initial_screens is not None:
            try: same_screens=screen_snapshot(app)==initial_screens
            except ValueError: same_screens=False
            if not same_screens:
                shutdown("studio_monitor_changed")
                state["exit"]=3
                return
        if box.closed:
            shutdown("stream_closed")
            return
        # Check freshness and EOF every 100ms even when no DOM work is needed.
        full=box.current()
        paused=full.get("presentationPaused") is True
        for key,panel in instruments.items():
            if key in faults:continue
            if panel.loaded:
                try:dispatch.visit(key,full,panel.tick,checks[key])
                except (ValueError,TypeError,AttributeError,KeyError,RuntimeError,ArithmeticError,RecursionError):
                    quarantine(key,"panel_tick_failed")
            if unified:pause_badge(key,panel.widget,paused and {"dss":"survey","miningCompass":"mining"}.get(key,key) in full.get("presentationPanels",()))
        if state["loaded"] and enabled("navigation") and "navigation" not in faults:
            try:dispatch.visit("navigation",full,render_navigation,nav_settled)
            except (ValueError,TypeError,AttributeError,KeyError,RuntimeError,ArithmeticError,RecursionError):
                quarantine("navigation","panel_tick_failed")
    def nav_settled():
        return state["loaded"] and not state["pending"] and state["last"] is not None
    def render_navigation(full):
        frame=nav_only(full)
        nav_idle="navigation" in full.get("presentationPanels",()) and frame["connected"] and not (frame.get("navigation",{}).get("active") or frame.get("navigation",{}).get("completed") or frame.get("savedNavigation"))
        signature=json.dumps(frame,sort_keys=True)
        if state["ghost"]!=nav_idle and widget.isVisible():
            widget.setWindowOpacity(nav_opacity*(.20 if nav_idle else 1))
            state["ghost"]=nav_idle
        if not frame["connected"] and widget.isVisible():
            widget.hide()
            page.setVisible(True)
        if state["pending"]:
            if time.monotonic()-state["started"]>2:
                quarantine("navigation","render_timeout")
            return
        if signature==state["last"]: return
        page.setVisible(True)
        state.update(pending=True,started=time.monotonic())
        def done(raw):
            state["pending"]=False
            if "navigation" in faults:return
            if box.closed:
                shutdown("stream_closed")
                return
            try:
                observed=json.loads(raw)
                nav=frame.get("navigation",{})
                saved=frame.get("savedNavigation")
                expected=("REFUEL REQUIRED" if nav.get("refuelPending") else "ROUTE ACTIVE") if nav.get("active") else "ARRIVED" if nav.get("completed") else "SAVED · UNVERIFIED" if saved else "STANDBY" if frame["connected"] else "OFFLINE"
                if observed.get("surfaceVisible") is not False:
                    raise ValueError("unexpected_surface_navigation")
                if observed.get("state")!=expected or type(observed.get("fits")) is not bool:
                    raise ValueError("invalid_render")
                if expected=="ROUTE ACTIVE":
                    jumps=nav.get("estimatedRemainingJumps")
                    wanted={"next":nav["nextSystem"],"destination":nav["destination"],
                            "current":frame["currentSystem"],
                            "remaining":str(nav["remainingTargets"]) if "remainingTargets" in nav else "—",
                            "jumps":("~" if nav["routeType"]!="galaxy_exact_jumps" else "")+str(jumps) if jumps is not None else "—"}
                    if any(observed.get(k)!=v for k,v in wanted.items()):
                        raise ValueError("navigation_content_mismatch")
            except (ValueError,TypeError,AttributeError):
                quarantine("navigation","invalid_render")
                return
            from layout_fit import fit_or_reduce
            before=view.zoomFactor()
            def hide_nav():
                widget.hide()
                page.setVisible(True)
            if not fit_or_reduce(observed,view,hide_nav,report,widget.windowTitle()):
                state["last"]=signature if before<=.5 else None
                return
            latest=nav_only(box.current())
            same=json.dumps(latest,sort_keys=True)==signature
            state["last"]=signature if same else None
            if latest["connected"] and same:
                state["ghost"]=nav_idle
                desired=nav_opacity*(.20 if nav_idle else 1)
                if abs(widget.windowOpacity()-desired)>.001:widget.setWindowOpacity(desired)
                if not widget.isVisible():widget.show()
            else:
                widget.hide()
                page.setVisible(True)
            report(event="frame",state=observed["state"],visible=widget.isVisible())
        page.runJavaScript(script_for(frame)+"""; JSON.stringify({
            state:document.getElementById('state').textContent,
            next:document.getElementById('next').textContent,
            destination:document.getElementById('destination').textContent,
            current:document.getElementById('current').textContent,
            remaining:document.getElementById('remaining').textContent,
            jumps:document.getElementById('jumps').textContent,
            surfaceName:document.getElementById('surfaceName').textContent,
            surfaceBody:document.getElementById('surfaceBody').textContent,
            surfaceVisible:!document.getElementById('surfaceFace').hidden,
            fits:document.documentElement.scrollWidth<=innerWidth+1 &&
                document.querySelector('.shell').getBoundingClientRect().bottom<=innerHeight+1
        })""",0,done)
    def loaded(ok):
        if not ok:
            quarantine("navigation","page_load_failed")
            return
        if "navigation" in faults:return
        state["loaded"]=True
        page.setVisible(True)
        report(event="ready",visible=widget.isVisible())
        if configured is not None: report(event="studio_layout",profile=studio_profile,placements=configured)
        QTimer.singleShot(0,tick)
    if view is not None:
        view.loadFinished.connect(loaded)
    else:
        report(event="navigation_skipped",visible=False)
        if configured is not None: report(event="studio_layout",profile=studio_profile,placements=configured)
    timer.timeout.connect(tick)
    timer.start()
    def check_loads():
        if enabled("navigation") and not state["loaded"] and "navigation" not in faults:
            quarantine("navigation","load_timeout")
        for key,panel in instruments.items():
            if not panel.loaded and key not in faults:
                quarantine(key,"load_timeout")
    QTimer.singleShot(25000 if unified else 15000,check_loads)
    if view is not None: view.setHtml(html)
    app.exec()
    return state["exit"]

if __name__=="__main__":
    raise SystemExit(main())
