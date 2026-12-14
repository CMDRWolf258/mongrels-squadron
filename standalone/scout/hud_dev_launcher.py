"""Explicit source-tree HUD launch with an optional development comparison menu.

Use INSTEAD OF normal HUD, never alongside it. Normal HUD retains its existing
EDMC data source, store, controller and background services. No production
download/package files are changed by this development entry point.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import socket
import threading
import tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os

from hud_dev_integration import HudDevelopmentComparison
from surveyor_controller import ControllerSurveyor, add_controller_link, development_handler
from surveyor_overlay import OverlaySource, SourceConflict, PANELS, ALERT_PANELS, render_overlay


class ExclusiveControllerServer(ThreadingHTTPServer):
    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self):
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def development_app_class(hud):
    class DevelopmentHudApp(hud.MongrelHudApp):
        development_panel = None

        def __init__(self,*args,**kwargs):
            self.development_overlay=OverlaySource()
            try:
                super().__init__(*args,**kwargs)
            except BaseException:
                self.development_overlay.close()
                raise

        def refresh_ui(self):
            if self.root is not None and self.development_panel is None:
                self.development_panel = HudDevelopmentComparison(self)
                menu = tk.Menu(self.root)
                menu.add_command(label="Development Scout comparison", command=self.development_panel.open)
                menu.add_command(label="Development Surveyor", command=self.development_panel.open_surveyor)
                menu.add_command(label="Use standalone exploration overlays", command=self.development_panel.connect_overlay)
                menu.add_command(label="Restore EDMC exploration overlays", command=self.development_panel.disconnect_overlay)
                menu.add_command(label="Standalone expedition commands", command=self.development_panel.open_commands)
                if getattr(self,"development_controller",None) is not None:
                    menu.add_command(label="Enable Development iPad Surveyor", command=self.development_panel.connect_controller)
                    menu.add_command(label="Disable Development iPad Surveyor", command=self.development_panel.disconnect_controller)
                self.root.configure(menu=menu)
                self.root.protocol("WM_DELETE_WINDOW", self.close_development)
            self.development_overlay.tick()
            super().refresh_ui()
            # Existing visibility logic is live-event based. Never expose
            # those alerts/logs in historical standalone mode.
            if self.development_overlay.active:
                for key in ALERT_PANELS:
                    info=getattr(self,"panel_windows",{}).get(key)
                    if info is not None:
                        info["window"].withdraw()

        def _render_panel_canvas(self,panel_id,canvas,scale,flash_on):
            if self.development_overlay.active and panel_id in PANELS:
                return render_overlay(self,canvas,panel_id,scale,self.development_overlay.view())
            return super()._render_panel_canvas(panel_id,canvas,scale,flash_on)

        def surveyor_control(self,action,value=None,system=""):
            try:
                return self.development_overlay.production_command(super().surveyor_control,action,value,system)
            except SourceConflict as exc:
                raise hud.HudRequestError({"errorCode":"development_source_read_only","detail":str(exc)},409) from exc

        def close_development(self):
            if self.development_panel is not None and self.development_panel.close() is False:
                return
            self.development_overlay.close()
            if self.root is not None:
                self.root.destroy()
                self.root = None

        def check_for_update(self, manual=True):
            self._set_update_status(checking=False, available=False, error="source_development_build")

        def install_available_update(self):
            self.check_for_update()

    return DevelopmentHudApp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enable-development-comparison", action="store_true", required=True)
    parser.parse_args()
    if getattr(sys, "frozen", False):
        raise SystemExit("Source development launcher only")
    hud_dir = Path(__file__).resolve().parents[2] / "downloads" / "mongrel-hud"
    sys.path.insert(0, str(hud_dir))
    import mongrel_hud as hud
    # Reserve the ordinary controller port BEFORE constructing the app:
    # its constructor starts normal HUD workers. Never start two HUDs.
    try:
        server = ExclusiveControllerServer((hud.CONTROLLER_HOST, hud.CONTROLLER_PORT), BaseHTTPRequestHandler)
    except OSError:
        raise SystemExit("HUD controller port unavailable; exit the normal HUD first")
    mdns_handle = None
    serving = False
    app = None
    try:
        controller = add_controller_link(hud.resource_path("controller.html").read_text(encoding="utf-8"))
        data_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MongrelHUD"
        app = development_app_class(hud)(hud.LocalStore(data_dir / "state.json"), controller)
        app.development_controller = ControllerSurveyor()
        server.RequestHandlerClass = development_handler(hud.make_handler(app),app.development_controller)
        threading.Thread(target=app.poll_scout, name="MongrelHudScoutPoll", daemon=True).start()
        threading.Thread(target=server.serve_forever, name="MongrelHudController", daemon=True).start()
        serving = True
        mdns_handle = hud._start_mdns_service()
        app.start_gui()
    finally:
        if app is not None:
            app.development_overlay.close()
            if getattr(app,"development_controller",None) is not None:
                app.development_controller.close()
        try:
            if mdns_handle is not None:
                hud._stop_mdns_service(mdns_handle)
        finally:
            if serving:
                server.shutdown()
            server.server_close()


if __name__ == "__main__":
    main()
