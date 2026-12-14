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

        def refresh_ui(self):
            if self.root is not None and self.development_panel is None:
                self.development_panel = HudDevelopmentComparison(self)
                menu = tk.Menu(self.root)
                menu.add_command(label="Development Scout comparison", command=self.development_panel.open)
                menu.add_command(label="Development Surveyor", command=self.development_panel.open_surveyor)
                if getattr(self,"development_controller",None) is not None:
                    menu.add_command(label="Enable Development iPad Surveyor", command=self.development_panel.connect_controller)
                    menu.add_command(label="Disable Development iPad Surveyor", command=self.development_panel.disconnect_controller)
                self.root.configure(menu=menu)
                self.root.protocol("WM_DELETE_WINDOW", self.close_development)
            super().refresh_ui()

        def close_development(self):
            if self.development_panel is not None:
                self.development_panel.close()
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
        if app is not None and getattr(app,"development_controller",None) is not None:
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
