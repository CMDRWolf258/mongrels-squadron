"""Time-limited, synthetic Windows overlay host experiment. Not a production HUD."""
from pathlib import Path
import argparse
import ctypes
from ctypes import wintypes
import json
import os
import time
from threading import Event, Thread
from frame_contract import navigation_frame

TITLE = "Mongrel Overlay Lab | Navigation"
MAX_FRAME = 16384

def script_for(frame):
    raw = json.dumps(frame, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    if len(raw.encode("ascii")) > MAX_FRAME:
        raise ValueError("overlay_frame_too_large")
    return "window.renderOverlay(JSON.parse(" + json.dumps(raw, ensure_ascii=True) + "))"

def fixtures():
    system = "NGC 2546 Sector UZ-G d10-16"
    nav = {"active": True, "completed": False, "currentSystem": system,
           "nextSystem": "Synuefe EN-H d11-96", "destination": "Diaba",
           "navigationTargetCount": 8, "completedTargets": 3,
           "remainingTargets": 5, "estimatedRemainingJumps": 9,
           "routeType": "neutron_replot_waypoints"}
    snapshot = {"system": {"name": system}, "navigation": nav}
    def project(value, connected=True):
        return navigation_frame(value, connected=connected, age=0)
    return [
        (project(snapshot), "ROUTE ACTIVE", "38%"),
        (project({**snapshot, "navigation": {**nav, "refuelPending": True}}), "REFUEL REQUIRED", "38%"),
        (project({**snapshot, "savedNavigation": {"nextSystem": nav["nextSystem"],
            "destination": nav["destination"]}}, False), "SAVED · UNVERIFIED", "—"),
        (project({}, False), "OFFLINE", "—"),
        (project({"system": {"name": "Diaba"}, "navigation": {**nav, "active": False,
            "currentSystem": "Diaba", "completed": True, "completedTargets": 8, "remainingTargets": 0}}), "ARRIVED", "100%"),
    ]

def native_observation():
    """Observe only this process's lab window. Never modify other windows."""
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user.FindWindowW.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowThreadProcessId.restype = wintypes.DWORD
    user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user.GetWindowLongW.restype = ctypes.c_long
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.IsWindowVisible.restype = wintypes.BOOL
    user.GetForegroundWindow.restype = wintypes.HWND
    hwnd = user.FindWindowW(None, TITLE)
    pid = wintypes.DWORD()
    if not hwnd or not user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or pid.value != os.getpid():
        return {"found": False}
    style = user.GetWindowLongW(hwnd, -20)
    return {"found": True, "visible": bool(user.IsWindowVisible(hwnd)),
            "topmostStyle": bool(style & 0x8), "noActivateStyle": bool(style & 0x08000000),
            "transparentStyle": bool(style & 0x20), "layeredStyle": bool(style & 0x80000),
            "isForeground": hwnd == user.GetForegroundWindow()}

def native_probe(foreground_before):
    """Experimental owned-window styles; no input injection or foreign window changes."""
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user.FindWindowW.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowThreadProcessId.restype = wintypes.DWORD
    user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user.GetWindowLongW.restype = ctypes.c_long
    user.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    user.SetWindowLongW.restype = ctypes.c_long
    user.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, wintypes.BYTE, wintypes.DWORD]
    user.SetLayeredWindowAttributes.restype = wintypes.BOOL
    user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user.SetWindowPos.restype = wintypes.BOOL
    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.GetWindowRect.restype = wintypes.BOOL
    user.WindowFromPoint.argtypes = [wintypes.POINT]
    user.WindowFromPoint.restype = wintypes.HWND
    user.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetAncestor.restype = wintypes.HWND
    hwnd = user.FindWindowW(None, TITLE)
    pid = wintypes.DWORD()
    if not hwnd or not user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or pid.value != os.getpid():
        raise RuntimeError("owned_window_not_found")
    style = user.GetWindowLongW(hwnd, -20)
    rect = wintypes.RECT()
    if not user.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise ctypes.WinError(ctypes.get_last_error())
    # Use two observation points, inside the panel and near its margin.
    # WindowFromPoint is hit-test evidence only; never move the pointer or click.
    points = [wintypes.POINT(rect.left+40, rect.top+40),
              wintypes.POINT((rect.left+rect.right)//2, (rect.top+rect.bottom)//2)]
    def target(point):
        hit = user.WindowFromPoint(point)
        return user.GetAncestor(hit, 2) or hit if hit else None
    underneath = [target(p) for p in points]
    foreground_after_load = user.GetForegroundWindow()
    ctypes.set_last_error(0)
    previous = user.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x08000000)
    if previous == 0 and ctypes.get_last_error():
        raise ctypes.WinError(ctypes.get_last_error())
    # Constant full opacity is only an experiment for input routing.
    # It does NOT prove per-pixel alpha or correct WebView2 composition.
    if not user.SetLayeredWindowAttributes(hwnd, 0, 255, 2):
        raise ctypes.WinError(ctypes.get_last_error())
    # TOPMOST, NOMOVE | NOSIZE | NOACTIVATE | SHOWWINDOW | FRAMECHANGED.
    if not user.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x40 | 0x20):
        raise ctypes.WinError(ctypes.get_last_error())
    time.sleep(.25)
    after = [target(p) for p in points]
    foreground_after_show = user.GetForegroundWindow()
    native = native_observation()
    same_underlying = [bool(a and b and a == b and b != hwnd) for a,b in zip(underneath,after)]
    return {"native": native,
            "preexistingForeground": bool(foreground_before),
            "foregroundUnchangedAfterLoad": bool(foreground_before and foreground_before == foreground_after_load),
            "foregroundUnchangedAfterShow": bool(foreground_before and foreground_before == foreground_after_show),
            "hitTestUnderlyingUnchanged": same_underlying,
            "hitTestSkippedOverlay": [bool(b and b != hwnd) for b in after],
            "constantAlphaExperiment": True,
            "stylesApplied": all(native.get(k) is True for k in ("layeredStyle","transparentStyle","noActivateStyle","topmostStyle"))}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", type=Path, help="Write synthetic renderer report and exit.")
    parser.add_argument("--seconds", type=int, default=25, choices=range(5, 61), metavar="5..60")
    parser.add_argument("--native-probe", action="store_true",
                        help="Test hidden startup and native window styles; synthetic only.")
    args = parser.parse_args(argv)
    if os.name != "nt":
        parser.error("This Windows-only overlay experiment requires WebView2.")
    import webview
    html = Path(__file__).with_name("navigation.html").read_text(encoding="utf-8")
    # Trusted checked-in static symbol definitions, no runtime downloads.
    sprite = (Path(__file__).resolve().parents[2] / "shared/icons/mongrel.svg").read_text(encoding="utf-8")
    if html.count("<!-- MONGREL_SHARED_ICON_SPRITE -->") != 1 or not sprite.startswith('<svg xmlns="http://www.w3.org/2000/svg">'):
        raise ValueError("shared_icon_asset_invalid")
    sprite = sprite.replace('<svg xmlns="http://www.w3.org/2000/svg">','<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" aria-hidden="true" style="position:absolute;overflow:hidden">',1)
    html = html.replace("<!-- MONGREL_SHARED_ICON_SPRITE -->",sprite,1)
    # No external URL, exposed application API, command pipe, or live source.
    # Nonfocusable and transparent are requested host options, not evidence
    # of native click-through or correct desktop compositing.
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetForegroundWindow.restype = wintypes.HWND
    foreground_before = user.GetForegroundWindow()
    win = webview.create_window(TITLE, html=html, width=460, height=420,
        x=40, y=80, min_size=(280, 240), frameless=True, easy_drag=False,
        transparent=True, on_top=True, focus=False, resizable=False, shadow=False,
        hidden=args.native_probe)
    finished = Event()
    exited = Event()
    report = {"ok": False, "syntheticOnly": True, "renderer": None,
              "native": {}, "states": [], "nativeProbeRequested": args.native_probe,
              "desktopTransparencyVerified": False,
              "clickThroughVerified": False, "gameCompatibilityVerified": False}
    def worker():
        started = time.monotonic()
        try:
            if not win.events.loaded.wait(20):
                raise RuntimeError("window_load_timeout")
            report["renderer"] = getattr(win.gui, "renderer", "unknown")
            report["native"] = native_observation()
            if args.native_probe:
                report["nativeProbe"] = native_probe(foreground_before)
            for frame, expected_state, expected_percent in fixtures():
                before = time.monotonic()
                win.evaluate_js(script_for(frame))
                observed = win.evaluate_js("""JSON.stringify({
                    state:document.getElementById('state').textContent,
                    percent:document.getElementById('percent').textContent,
                    fits:document.documentElement.scrollWidth<=innerWidth+1 &&
                         document.querySelector('.shell').getBoundingClientRect().bottom<=innerHeight+1,
                    transparentBody:getComputedStyle(document.body).backgroundColor==='rgba(0, 0, 0, 0)',
                    sharedIcon:!!document.getElementById('mongrel-route-director') &&
                        getComputedStyle(document.getElementById('icon-shared')).display!=='none'
                })""")
                if isinstance(observed, str):
                    observed = json.loads(observed)
                if not isinstance(observed, dict):
                    raise RuntimeError("invalid_renderer_observation")
                report["states"].append({**observed, "elapsedMs": round((time.monotonic()-before)*1000, 1)})
                if (observed.get("state") != expected_state or observed.get("percent") != expected_percent
                        or observed.get("fits") is not True or observed.get("transparentBody") is not True
                        or observed.get("sharedIcon") is not True):
                    raise RuntimeError("synthetic_state_mismatch")
                if not args.self_test:
                    time.sleep(args.seconds / len(fixtures()))
            report["ok"] = report["renderer"] == "edgechromium" and report["native"].get("found") is True
            if args.native_probe:
                report["ok"] = report["ok"] and report["nativeProbe"]["stylesApplied"]
        except Exception as exc:
            report["error"] = type(exc).__name__
        finally:
            report["elapsedSeconds"] = round(time.monotonic()-started, 2)
            finished.set()
            try:
                win.destroy()
            except Exception:
                pass
    def watchdog():
        # Independent bounded escape if the WebView2 worker stops responding.
        limit = 45 if args.self_test else args.seconds + 45
        if not exited.wait(limit):
            report["ok"] = False
            report["error"] = "host_timeout"
            if args.self_test:
                args.self_test.write_text(json.dumps(report, indent=2), encoding="utf-8")
            os._exit(2)
    Thread(target=watchdog, daemon=True).start()
    webview.start(worker, gui="edgechromium", debug=False, http_server=False, private_mode=True)
    exited.set()
    if args.self_test:
        args.self_test.write_text(json.dumps(report, indent=2), encoding="utf-8")
    else:
        print(json.dumps(report, indent=2))
    return 0 if finished.is_set() and report["ok"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
