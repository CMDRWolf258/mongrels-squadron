"""Local-only, bounded journal purchase evidence and selected-load progress.

No navigation, custody allocation, or reporting. The journal reader
owns the stream; the desktop owns the accepted load and its evidence cursor.
"""
from collections import deque
from datetime import datetime, timezone
from uuid import uuid4
import unicodedata

from inventory import stamp
from inventory_comparison import commodity_key

MAX_EVENTS = 128
MAX_TONS = 100000
DOCK_END = {"Undocked", "SupercruiseEntry", "FSDJump", "StartJump", "Died",
            "Shutdown", "LoadGame", "Commander"}
IDENTITY_BREAK = {"LoadGame", "Shutdown", "Died", "ShipyardSwap", "ShipyardBuy", "ShipyardNew"}


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def place(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 240:
        return None
    if any(unicodedata.category(c).startswith("C") for c in value):
        return None
    return " ".join(value.lower().split()) or None


def positive_id(value):
    return integer(value, 1, 2**64-1)


class PickupJournal:
    """A small volatile cursor over qualified appended MarketBuy records."""
    def __init__(self):
        self.owner = None
        self.ship = None
        self.reset()

    def reset(self):
        self.epoch = uuid4().hex
        self.sequence = 0
        self.events = deque(maxlen=MAX_EVENTS)
        self.dock = None
        self.ready = False

    def observe(self, event, owner, ship, main_ship, append, now):
        kind = event.get("event")
        if not isinstance(kind,str):
            self.reset()
            return
        if (self.owner != owner or self.ship != ship or kind in IDENTITY_BREAK
                or self.ready and not append):
            self.reset()
        self.owner, self.ship = owner, ship
        if not owner:
            return
        when = stamp(event.get("timestamp"))
        if kind in DOCK_END or kind in ("Location", "CarrierJump", "Docked"):
            self.dock = None
        if kind == "Docked" or kind in ("Location", "CarrierJump") and event.get("Docked") is True:
            station, system = place(event.get("StationName")), place(event.get("StarSystem"))
            market, address = event.get("MarketID"), event.get("SystemAddress")
            if station and system and positive_id(market) and positive_id(address) and when is not None and when <= now:
                self.dock = {"station": station, "system": system, "market": market, "address": address, "at": when}
        if kind != "MarketBuy" or not append or not self.ready:
            return
        dock = self.dock
        commodity, tons = commodity_key(event.get("Type")), event.get("Count")
        # MarketID is authoritative for the transaction; names alone cannot
        # associate a purchase with an earlier dock (including carrier moves).
        if (not main_ship or not positive_id(ship) or dock is None
                or when is None or not dock["at"] <= when <= now
                or not positive_id(event.get("MarketID")) or event["MarketID"] != dock["market"]
                or ("SystemAddress" in event and (not positive_id(event["SystemAddress"]) or event["SystemAddress"] != dock["address"]))
                or ("StarSystem" in event and place(event["StarSystem"]) != dock["system"])
                or ("StationName" in event and place(event["StationName"]) != dock["station"])
                or not commodity or not integer(tons, 1, MAX_TONS)):
            self.reset()
            return
        self.sequence += 1
        self.events.append({"seq": self.sequence, "system": dock["system"], "station": dock["station"],
                            "commodity": commodity, "tons": tons, "at": when.isoformat()})

    def view(self, qualified):
        if not qualified or not positive_id(self.ship):
            return None
        self.ready = True
        return {"epoch": self.epoch, "seq": self.sequence, "ship": self.ship,
                "dock": {k: self.dock[k] for k in ("system", "station")} if self.dock else None,
                "events": [dict(e) for e in self.events]}


def stream(snapshot):
    value = snapshot.get("pickupJournal") if isinstance(snapshot, dict) else None
    if (not isinstance(value, dict) or not isinstance(value.get("epoch"), str)
            or not integer(value.get("seq"), 0, 2**63-1) or not positive_id(value.get("ship"))
            or not isinstance(value.get("events"), list) or len(value["events"]) > MAX_EVENTS):
        return None
    return value


class PickupProgress:
    """Tracks gross qualifying purchases against exactly one selected load."""
    def __init__(self, brief, snapshot, now):
        self.stops = brief["pickup"]["stops"]
        self.counts = [[0 for _ in s["rows"]] for s in self.stops]
        self.index = {(place(s["system"]), place(s["station"])): i for i, s in enumerate(self.stops)}
        self.state = "awaiting"
        self.acceptance_ambiguous = False
        self.epoch = self.seq = self.ship = self.after = None
        self.resume(snapshot, now)

    @classmethod
    def restore(cls, brief, counts, ambiguous):
        """Restore only bounded confirmed quantities, never an old live cursor."""
        progress = cls(brief, None, None)
        if (type(ambiguous) is not bool or not isinstance(counts, list)
                or len(counts) != len(progress.stops)):
            raise ValueError("invalid saved pickup progress")
        for stop, values in zip(progress.stops, counts):
            if (not isinstance(values, list) or len(values) != len(stop["rows"])
                    or any(not integer(n, 0, row["tons"]) for n, row in zip(values, stop["rows"]))):
                raise ValueError("invalid saved pickup counts")
        progress.counts = [list(row) for row in counts]
        progress.acceptance_ambiguous = ambiguous
        progress.state = "review"
        return progress

    def checkpoint(self):
        return {"counts": [list(row) for row in self.counts],
                "ambiguous": self.acceptance_ambiguous}

    def resume(self, snapshot, now):
        evidence = stream(snapshot)
        if evidence is None:
            return False
        self.epoch, self.seq, self.ship = evidence["epoch"], evidence["seq"], evidence["ship"]
        # Journal timestamps have one-second precision. A transaction in the
        # acceptance second is not provably after the explicit acceptance.
        self.after = now
        self.state = "tracking"
        return True

    def remaining(self, i):
        return sum(row["tons"]-n for row, n in zip(self.stops[i]["rows"], self.counts[i]))

    def update(self, snapshot):
        if self.state != "tracking" or not any(self.remaining(i) for i in range(len(self.stops))):
            return
        evidence = stream(snapshot)
        if evidence is None:
            return  # no caught-up observation; do not infer a gap or a purchase
        if evidence["epoch"] != self.epoch or evidence["ship"] != self.ship or evidence["seq"] < self.seq:
            self.state = "review"
            return
        if evidence["seq"] == self.seq:
            return
        events = [v for v in evidence["events"] if isinstance(v, dict) and type(v.get("seq")) is int and v["seq"] > self.seq]
        # A dropped or malformed record invalidates the whole unconsumed batch.
        if (len(events) != evidence["seq"]-self.seq or
                any(v["seq"] != self.seq+i+1 or stamp(v.get("at")) is None
                    or not integer(v.get("tons"), 1, MAX_TONS)
                    or not isinstance(v.get("commodity"), str) for i, v in enumerate(events))):
            self.state = "review"
            return
        changed = False
        for v in events:
            i = self.index.get((place(v.get("system")), place(v.get("station"))))
            if i is None:
                continue
            at = stamp(v["at"])
            for j, row in enumerate(self.stops[i]["rows"]):
                if commodity_key(row["commodity"]) == v["commodity"]:
                    if at <= self.after:
                        # A same-second matching transaction may predate or
                        # follow the click. Surface the uncertainty, never credit it.
                        if at >= self.after.replace(microsecond=0) and self.counts[i][j]<row["tons"]:
                            changed = changed or not self.acceptance_ambiguous
                            self.acceptance_ambiguous = True
                    else:
                        count = min(row["tons"], self.counts[i][j]+v["tons"])
                        changed = changed or count != self.counts[i][j]
                        self.counts[i][j] = count
                    break
        self.seq = evidence["seq"]
        return changed

    def view(self, snapshot):
        unresolved = [i for i in range(len(self.stops)) if self.remaining(i)]
        evidence = stream(snapshot)
        dock = evidence.get("dock") if evidence is not None else None
        here = self.index.get((dock.get("system"), dock.get("station"))) if isinstance(dock, dict) else None
        status = ("complete" if not unresolved else self.state if self.state != "tracking"
                  else "tracking" if evidence is not None else "waiting")
        return {"status": status, "counts": [list(row) for row in self.counts],
                "purchased": sum(sum(row) for row in self.counts),
                "acceptanceAmbiguous": self.acceptance_ambiguous,
                "remaining": sum(self.remaining(i) for i in unresolved),
                "next": unresolved[0] if unresolved else None,
                "at": here if status in ("tracking", "complete") else None,
                "canResume": self.state in ("review", "awaiting") and evidence is not None and bool(unresolved)}
