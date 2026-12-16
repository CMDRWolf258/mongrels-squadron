"""Time-limited, synthetic Windows overlay host experiment. Not a production HUD."""
from pathlib import Path
import argparse
import ctypes
from ctypes import wintypes
import json
import os
import time
from threading import Event, Thread

TITLE = "Mongrel Overlay Lab | Navigation"
MAX_FRAME = 16384

def script_for(frame):
    raw = json.dumps(frame, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    if len(raw.encode("ascii")) > MAX_FRAME:
        raise ValueError("overlay_frame_too_large")
    return "window.renderOverlay(JSON.parse(" + json.dumps(raw, ensure_ascii=True) + "))"

def fixtures():
    nav = {"active": True, "completed": False, "nextSystem": "Synuefe EN-H d11-96",
           "destination": "Diaba", "navigationTargetCount": 8, "completedTargets": 3,
           "remainingTargets": 5, "estimatedRemainingJumps": 9,
           "routeType": "neutron_replot_waypoints"}
    base = {"schema": 1, "connected": True, "currentSystem": "NGC 2546 Sector UZ-G d10-16",
            "navigation": nav}
    return [
        (base, "ROUTE ACTIVE", "38%"),
        ({**base, "navigation": {**nav, "refuelPending": True}}, "REFUEL REQUIRED", "38%"),
        ({**base, "connected": False, "savedNavigation": {"nextSystem": nav["nextSystem"],
            "destination": nav["destination"]}}, "SAVED · UNVERIFIED", "—"),
        ({"schema": 1, "connected": False}, "OFFLINE", "—"),
        ({"schema": 1, "connected": True, "navigation": {**nav, "active": False,
            "completed": True, "completedTargets": 8, "remainingTargets": 0}}, "ARRIVED", "100%"),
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

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", type=Path, help="Write synthetic renderer report and exit.")
    parser.add_argument("--seconds", type=int, default=25, choices=range(5, 61), metavar="5..60")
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
    win = webview.create_window(TITLE, html=html, width=460, height=420,
        x=40, y=80, min_size=(280, 240), frameless=True, easy_drag=False,
        transparent=True, on_top=True, focus=False, resizable=False, shadow=False)
    finished = Event()
    report = {"ok": False, "syntheticOnly": True, "renderer": None,
              "native": {}, "states": [], "desktopTransparencyVerified": False,
              "clickThroughVerified": False, "gameCompatibilityVerified": False}
    def worker():
        started = time.monotonic()
        try:
            if not win.events.loaded.wait(20):
                raise RuntimeError("window_load_timeout")
            report["renderer"] = getattr(win.gui, "renderer", "unknown")
            report["native"] = native_observation()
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
        if not finished.wait(limit):
            report["ok"] = False
            report["error"] = "host_timeout"
            if args.self_test:
                args.self_test.write_text(json.dumps(report, indent=2), encoding="utf-8")
            os._exit(2)
    Thread(target=watchdog, daemon=True).start()
    webview.start(worker, gui="edgechromium", debug=False, http_server=False, private_mode=True)
    if args.self_test:
        args.self_test.write_text(json.dumps(report, indent=2), encoding="utf-8")
    else:
        print(json.dumps(report, indent=2))
    return 0 if finished.is_set() and report["ok"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
