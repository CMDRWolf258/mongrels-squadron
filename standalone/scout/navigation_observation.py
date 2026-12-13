"""Historical location and navigation event projection. No route execution."""
from dataclasses import dataclass, asdict
from datetime import datetime
import math
import re

ARRIVALS = ("Location", "FSDJump", "CarrierJump")


def address(value):
    # System addresses are unsigned 64-bit values, not floating-point numbers.
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value):
        value = int(value)
    return str(value) if type(value) is int and 0 < value < 2**64 else None


def coordinates(value):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    if any(type(n) not in (int, float) or not -1e6 <= n <= 1e6 or not math.isfinite(n) for n in value):
        return None
    return list(value)


def label(value):
    return value.strip() if isinstance(value, str) and 0 < len(value) <= 256 else ""


def timestamp(value):
    if not isinstance(value, str) or len(value) > 64:
        return ""
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return value if t.tzinfo is not None else ""
    except ValueError:
        return ""


@dataclass
class NavigationObservation:
    system: dict | None = None
    target: dict | None = None
    route_signal: dict | None = None

    def reset(self):
        self.system = self.target = self.route_signal = None

    def observe(self, event, commander):
        kind = event.get("event")
        if kind in ("LoadGame", "Shutdown", "Died"):
            self.reset()
            return
        if not commander:
            return
        stamp = timestamp(event.get("timestamp"))
        if kind in ARRIVALS:
            self.system = None
            # Never infer the next game target or remaining route after travel.
            self.target = self.route_signal = None
            name = label(event.get("StarSystem"))
            if stamp and name:
                self.system = {"name":name, "address":address(event.get("SystemAddress")),
                               "coordinates":coordinates(event.get("StarPos")),
                               "source":kind, "observedAt":stamp}
        elif kind == "FSDTarget":
            self.target = None
            name = label(event.get("Name"))
            if stamp and name:
                jumps = event.get("RemainingJumpsInRoute")
                self.target = {"name":name, "address":address(event.get("SystemAddress")),
                               "starClass":label(event.get("StarClass")),
                               "remainingJumps":jumps if type(jumps) is int and 0 <= jumps <= 100000 else None,
                               "observedAt":stamp, "source":"FSDTarget"}
        elif kind in ("NavRoute", "NavRouteClear"):
            self.target = None
            self.route_signal = {"event":kind,"observedAt":stamp} if stamp else None

    def snapshot(self):
        return asdict(self)


def project_navigation(value):
    """Positive field list; no raw journal, route list or unverified sidecar."""
    value = value if isinstance(value, dict) else {}
    system = value.get("system")
    target = value.get("target")
    signal = value.get("route_signal")
    result = {"system":None,"target":None,"routeSignal":None}
    if isinstance(system, dict) and system.get("source") in ARRIVALS and timestamp(system.get("observedAt")) and label(system.get("name")):
        result["system"] = {"name":label(system["name"]),"address":address(system.get("address")),
                            "coordinates":coordinates(system.get("coordinates")),
                            "source":system["source"],"observedAt":system["observedAt"]}
    if isinstance(target, dict) and target.get("source") == "FSDTarget" and timestamp(target.get("observedAt")) and label(target.get("name")):
        jumps = target.get("remainingJumps")
        result["target"] = {"name":label(target["name"]),"address":address(target.get("address")),
                            "starClass":label(target.get("starClass")),
                            "remainingJumps":jumps if type(jumps) is int and 0 <= jumps <= 100000 else None,
                            "source":"FSDTarget","observedAt":target["observedAt"]}
    if isinstance(signal, dict) and signal.get("event") in ("NavRoute","NavRouteClear") and timestamp(signal.get("observedAt")):
        result["routeSignal"] = {"event":signal["event"],"observedAt":signal["observedAt"]}
    return result
