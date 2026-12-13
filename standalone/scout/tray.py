"""Optional Windows notification-area integration; callbacks never touch Tk."""
from __future__ import annotations

import os
import threading


class Tray:
    def __init__(self, factory=None):
        self.factory = factory or windows_icon
        self.ready = threading.Event()
        self.finished = threading.Event()
        self.closing = threading.Event()
        self.open_requested = threading.Event()
        self.exit_requested = threading.Event()
        self.stop_lock = threading.Lock()
        self.stop_started = False
        self.icon = None
        self.thread = None

    def start(self):
        if self.thread is not None:
            return
        self.thread = threading.Thread(target=self._run, name="ScoutTray", daemon=True)
        self.thread.start()

    def _run(self):
        try:
            self.icon = self.factory(self.open_requested.set, self.exit_requested.set)
            self.icon.run(setup=self._setup)
        except Exception:
            pass  # The desktop stays visible or is restored on the next UI tick.
        finally:
            self.ready.clear()
            self.finished.set()

    def _setup(self, icon):
        try:
            if not self.closing.is_set():
                icon.visible = True
                if icon.visible:
                    self.ready.set()
        except Exception:
            self.closing.set()
        if self.closing.is_set() or not self.ready.is_set():
            self._stop_once()

    def _stop_once(self):
        with self.stop_lock:
            if self.stop_started or self.icon is None:
                return
            self.stop_started = True
        try:
            self.icon.stop()
        except Exception:
            pass

    def available(self):
        return self.ready.is_set() and not self.finished.is_set() and not self.closing.is_set()

    def actions(self):
        # Event flags coalesce repeated clicks instead of building a queue.
        if self.exit_requested.is_set():
            self.exit_requested.clear()
            return "exit"
        if self.open_requested.is_set():
            self.open_requested.clear()
            return "open"
        return None

    def close(self):
        self.closing.set()
        if self.ready.is_set():
            threading.Thread(target=self._stop_once, name="ScoutTrayStop", daemon=True).start()

    def join(self, timeout=3):
        if self.thread is not None:
            self.thread.join(timeout)


def windows_icon(open_window, exit_app):
    if os.name != "nt":
        raise RuntimeError("Windows tray only")
    import pystray
    from PIL import Image, ImageDraw

    # Temporary geometric mark; replace with approved squadron artwork later.
    image = Image.new("RGBA", (64, 64), "#091017")
    draw = ImageDraw.Draw(image)
    draw.polygon([(8, 50), (8, 14), (19, 14), (32, 35), (45, 14),
                  (56, 14), (56, 50), (44, 50), (44, 33), (32, 49),
                  (20, 33), (20, 50)], fill="#56d7ef")
    menu = pystray.Menu(
        pystray.MenuItem("Open Mongrel Scout", lambda icon, item: open_window(), default=True),
        pystray.MenuItem("Development mode - reporting disabled", None, enabled=False),
        pystray.MenuItem("Exit Scout", lambda icon, item: exit_app()),
    )
    return pystray.Icon("MongrelScoutStandaloneDev", image, "Mongrel Scout (Development)", menu)
