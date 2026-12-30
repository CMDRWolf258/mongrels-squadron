"""Parent-only watchdog, independent of telemetry availability."""
import time
from renderer_health import HealthLease

class HealthWatchdog:
    def __init__(self,keys,clock=time.monotonic,startup_timeout=30):
        self.clock=clock
        self.started=clock()
        self.startup_timeout=startup_timeout
        self.lease=HealthLease(keys,clock=clock)
        self.received=False
        self.ready=False
        self.failure=None
        self.degraded=()

    def status(self):
        if self.failure: return self.failure
        age=self.clock()-self.started
        rows=self.lease.snapshot()
        if self.lease.closed:
            self.failure="health_closed"
        elif not self.ready and not 0<=age<=self.startup_timeout:
            self.failure="health_startup_timeout"
        elif rows:
            self.received=True
            self.degraded=tuple(sorted(key for key,row in rows.items() if row.get("fault") is True))
            loaded=all(row["loaded"] or row.get("fault") is True for row in rows.values())
            if self.ready and not loaded:
                self.failure="health_readiness_lost"
            elif loaded:
                self.ready=True
        elif self.received:
            self.failure="health_timeout"
        return self.failure or (("degraded" if self.degraded else "running") if self.ready else "starting")
