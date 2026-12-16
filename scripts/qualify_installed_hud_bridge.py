"""Windows internal integration test, not a running game or production HUD."""
from pathlib import Path
from types import SimpleNamespace
from threading import RLock
import ctypes
from ctypes import wintypes
import sys,time,tempfile
from datetime import datetime, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from installed_preview import installed_supervisor
from studio_layout import defaults,replace_panel,save
from legacy_takeover import gate_window,route_eligible
from live_navigation_bridge import capture_navigation
from takeover_evidence import proof_for
import tkinter as tk

def visible_window(pid):
    user=ctypes.WinDLL("user32",use_last_error=True)
    callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    user.EnumWindows.argtypes=[callback_type,wintypes.LPARAM]
    user.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    user.IsWindowVisible.argtypes=[wintypes.HWND]
    user.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    found=[]
    @callback_type
    def visit(hwnd,_):
        owner=wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
        if owner.value==pid and user.IsWindowVisible(hwnd):
            title=ctypes.create_unicode_buffer(256)
            user.GetWindowTextW(hwnd,title,len(title))
            if title.value=="Mongrel HUD | Advanced Navigation Preview": found.append(hwnd)
        return True
    user.EnumWindows(visit,0)
    return bool(found)

def main():
    sidecar=Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="mongrel-hud-bridge-") as tmp:
        path=Path(tmp)/"layout.json"
        config=defaults();config["enabled"]=True
        for profile in ("combat","navigation"):
            config=replace_panel(config,profile,"navigation",{"visible":True,
                "width":.6,"height":.9,"scale":.75,"appearance":"glass" if profile=="navigation" else "standard"})
        save(path,config)
        layout={"masterVisible":True,"locked":True,"panels":{"navcourse":{"visible":True,"profiles":["combat","navigation"]}}}
        kind="neutron_replot_waypoints"
        state={"system":{"name":"Synthetic system"},"updatedAt":datetime.now(timezone.utc).isoformat(),
            "navigation":{"routeId":"fixture","waypointIndex":0,"routeType":kind,"active":True,"completed":False,
                "currentSystem":"Synthetic system","nextSystem":"Synthetic waypoint","destination":"Synthetic destination",
                "navigationTargetCount":2,"completedTargets":0,"remainingTargets":2,"estimatedRemainingJumps":3},
            "siteFeed":{"navigationRoute":{"id":"fixture","destination":"Synthetic destination","routeType":kind,
                "waypoints":[{"system":"Synthetic system"},{"system":"Synthetic waypoint"},{"system":"Synthetic destination"}]}}}
        app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),
            layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
            last_scout_success_monotonic=time.monotonic(),target_scan_status={})
        app.scan_status_snapshot=lambda:app.target_scan_status
        root=tk.Tk()
        root.withdraw()
        legacy=tk.Toplevel(root)
        legacy.title("Synthetic legacy Route Director")
        legacy.geometry("240x80+5+5")
        gate_window(legacy,lambda:route_eligible(app,supervisor))
        def verify_legacy(visible):
            legacy.deiconify()
            root.update()
            assert (legacy.state()!="withdrawn")==visible
        supervisor=installed_supervisor(app,path,sidecar)
        def wait_visible(child):
            deadline=time.monotonic()+35
            while time.monotonic()<deadline:
                with app.lock: app.last_scout_success_monotonic=time.monotonic()
                if child.proc.poll() is not None: raise AssertionError("renderer exited before visibility")
                supervisor.step()
                if supervisor.child is not child: raise AssertionError("supervisor retired renderer: "+supervisor.status)
                row=child.watchdog.lease.snapshot().get("navigation",{})
                if supervisor.status=="running" and row.get("verified") is True and row.get("proof")==proof_for(capture_navigation(app)) and visible_window(child.proc.pid): return
                time.sleep(.1)
            raise AssertionError("installed preview did not become visible")
        try:
            verify_legacy(True)
            supervisor.step()
            assert supervisor.status in ("starting","running")
            first=supervisor.child
            wait_visible(first)
            assert route_eligible(app,supervisor)
            verify_legacy(False)
            layout["locked"]=False
            verify_legacy(True)
            layout["locked"]=True
            verify_legacy(False)
            with app.store.lock: app.store.data["profile"]="navigation"
            verify_legacy(True)
            supervisor.step()
            assert first.proc.poll() is not None and supervisor.child is not first
            second=supervisor.child
            wait_visible(second)
            verify_legacy(False)
            with app.store.lock: layout["masterVisible"]=False
            supervisor.step()
            assert supervisor.child is None and second.proc.poll() is not None
            assert supervisor.status=="hidden"
            with app.store.lock: layout["masterVisible"]=True
            supervisor.step()
            third=supervisor.child
            wait_visible(third)
            # Simulate loss of the health channel; actual child must be retired.
            verify_legacy(False)
            third.watchdog.lease.close()
            verify_legacy(True)
            supervisor.step()
            assert supervisor.child is None and third.proc.poll() is not None
            assert supervisor.status=="health_closed"
            supervisor.step()
            assert supervisor.child is None
        finally:
            try: supervisor.stop()
            finally: root.destroy()
        print("Verified installed renderer: actual native route proof, Tk legacy handoff, unlock/profile/health recovery and shutdown passed",flush=True)
if __name__=="__main__": main()
