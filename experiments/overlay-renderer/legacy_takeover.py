"""Internal Route Director-only visibility gate; no persisted HUD changes.

Installed HUD is deliberately untouched. The explicit source launcher wraps
only its own legacy navcourse window's show method, not the render loop,
store, or shared observation paths. Every exception fails open to legacy.
"""
from live_navigation_bridge import capture_navigation
from takeover_evidence import eligible_navigation

def route_eligible(app,supervisor):
    try:
        child=supervisor.child
        generation=supervisor.generation
        if (child is None or generation is None or supervisor.stop_event.is_set()
                or supervisor.status!="running" or child.proc is None
                or child.proc.poll() is not None or child.watchdog is None):
            return False
        with app.store.lock:
            profile=app.store.data.get("profile","combat")
            layout=app.layout_snapshot()
        panel=layout.get("panels",{}).get("navcourse",{})
        desired=supervisor.desired()
        if desired is None or desired[0]!=generation or "navigation" not in child.selected:
            return False
        capture=app.scan_status_snapshot().get("phase")=="capturing"
        frame=capture_navigation(app)
        row=child.watchdog.lease.snapshot().get("navigation")
        visible=(layout.get("masterVisible") is True and panel.get("visible",True) is True
                 and profile in panel.get("profiles",[]))
        eligible=eligible_navigation(opt_in=True,locked=layout.get("locked"),
            legacy_visible=visible,profile_matches=profile==child.studio_profile,
            capturing=capture,healthy=True,row=row,frame=frame)
        # Recheck generation, profile and lease immediately before making the decision.
        with app.store.lock:
            if app.store.data.get("profile","combat")!=profile or app.layout_snapshot()!=layout:
                return False
        return ("navcourse" in eligible and supervisor.child is child
                and supervisor.generation==generation and not supervisor.stop_event.is_set()
                and child.proc.poll() is None
                and child.watchdog.lease.snapshot().get("navigation")==row
                and app.scan_status_snapshot().get("phase")!="capturing")
    except Exception:
        return False

def gate_window(window,decision):
    original=window.deiconify
    def show():
        try: suppress=decision() is True
        except Exception: suppress=False
        if suppress:
            try:
                window.withdraw()
                return
            except Exception: pass
        return original()
    window.deiconify=show

def install_route_gate(app,supervisor):
    """Called before the developer source HUD creates its own Tk windows."""
    if getattr(app,"_route_takeover_installed",False):
        raise RuntimeError("route takeover already attached")
    original=app._create_panel_window
    def create(panel_id):
        original(panel_id)
        if panel_id=="navcourse":
            gate_window(app.panel_windows[panel_id]["window"],lambda:route_eligible(app,supervisor))
    app._create_panel_window=create
    app._route_takeover_installed=True
