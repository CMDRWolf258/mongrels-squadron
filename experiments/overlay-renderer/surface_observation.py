"""Source-only observer of the existing legacy surface render pass.

Does not invoke selection helpers, poll Scout, write settings, or launch a
renderer. No private snapshot is stored in the mailbox.
"""
import time
from threading import Lock
from mining_frame import mining_frame

OFFLINE = {"schema": 1, "connected": False}

class SurfaceObservation:
    def __init__(self, app, clock=time.monotonic):
        self.app = app
        self.clock = clock
        self.lock = Lock()
        self.latest = None

    def __call__(self, source=None, state=None, signal=None, location_nav=None, deposit_nav=None):
        # Publish only a render that completed within a single Scout snapshot.
        # Lock order: HUD snapshot, then this mailbox; never acquire in reverse.
        with self.app.lock:
            now = self.clock()
            stamp = getattr(self.app, "last_scout_success_monotonic", None)
            connected = (source is not None and source is self.app.snapshot
                         and self.app.snapshot.connected is True)
            age = now - stamp if type(stamp) in (int, float) else None
            frame = mining_frame(state, connected=connected, age=age, signal=signal,
                                 location_nav=location_nav, deposit_nav=deposit_nav)
            with self.lock:
                self.latest = (stamp, now, frame) if frame.get("mining") else None

    def current(self):
        with self.app.lock:
            now = self.clock()
            stamp = getattr(self.app, "last_scout_success_monotonic", None)
            with self.lock:
                latest = self.latest
                if (not self.app.snapshot.connected or latest is None
                        or stamp != latest[0] or not 0 <= now - latest[1] <= 1
                        or type(stamp) not in (int, float) or not 0 <= now - stamp <= 5):
                    return dict(OFFLINE)
                # Tiny allowlisted frame only; never expose mutable mailbox data.
                import copy
                return copy.deepcopy(latest[2])
