"""Independent, opt-in, live-journal-only EDDN publisher.

Protocol: EDCD/EDDN live station, journal and exploration schemas.
No credentials, raw journals, history replay or blocking network on the reader.
"""
from collections import deque
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import http.client
import json
import math
from pathlib import Path
import re
import ssl
import threading
import time
import uuid

from inventory import stamp
from lifecycle import _read_preferences, _save
from release_policy import REPORTING_CAPABLE, VERSION
from app_support import build_identity
from website_identity import website_tls_context
SOFTWARE_VERSION = VERSION + "+build." + str(build_identity()["buildSequence"] or 0)

MAX_AGE = 300
MAX_SIDE = 4 * 1024 * 1024
MAX_QUEUE = 128
RETRY_DELAY = 60
MAX_SIGNALS = 512
CODEX_SCHEMA = "codexentry/1"
EXTRA_SCHEMAS = {
    "ApproachSettlement": "approachsettlement/1", "DockingGranted": "dockinggranted/1",
    "DockingDenied": "dockingdenied/1", "FSSSignalDiscovered": "fsssignaldiscovered/1",
    "FCMaterials": "fcmaterials_journal/1",
}
SCHEMAS = {"Market": "commodity/3", "Outfitting": "outfitting/2", "Shipyard": "shipyard/2"}
STATION_SCHEMA_KINDS = {schema: kind for kind, schema in SCHEMAS.items()}
SURVEY_SCHEMAS = {
    "FSSDiscoveryScan": "fssdiscoveryscan/1", "FSSAllBodiesFound": "fssallbodiesfound/1",
    "FSSBodySignals": "fssbodysignals/1", "NavBeaconScan": "navbeaconscan/1",
    "ScanBaryCentre": "scanbarycentre/1",
}
SYSTEM_EVENTS = {"Location", "FSDJump", "CarrierJump"}
DOCK_BOUNDARIES = SYSTEM_EVENTS | {"Docked", "LoadGame", "Shutdown", "Commander", "Died",
                                   "Undocked", "SupercruiseEntry", "StartJump"}
# These events can close or relocate a verified visit. Preserve already-written
# matching panels before the transition, never across a new identity or replay.
PANEL_DEPARTURES = SYSTEM_EVENTS | {"Docked", "Undocked", "SupercruiseEntry", "StartJump"}
# Deliberately project public fields, including nested objects, rather than pass
# through arbitrary fields introduced in later Elite patches.
SYSTEM_FIELDS = ("SystemAllegiance", "SystemEconomy", "SystemSecondEconomy",
                 "SystemGovernment", "SystemSecurity", "Population", "Body",
                 "BodyID", "BodyType", "PowerplayState", "ControllingPower", "Powers",
                 "PowerplayStateControlProgress", "PowerplayStateReinforcement",
                 "PowerplayStateUndermining")
STATION_FIELDS = ("StationName", "StationType", "MarketID", "StationGovernment",
                  "StationAllegiance", "StationEconomy", "StationEconomy_Localised",
                  "StationServices", "DistFromStarLS", "LandingPads")
FACTION_FIELDS = ("Name", "FactionState", "Government", "Influence", "Allegiance",
                  "Happiness", "ActiveStates", "PendingStates", "RecoveringStates")


def utc():
    return datetime.now(timezone.utc)


def fresh(timestamp, now, max_age=MAX_AGE):
    when = stamp(timestamp)
    return when is not None and 0 <= (now - when).total_seconds() <= max_age


def integer(value):
    return type(value) is int and value >= 0


def name(value):
    return value if isinstance(value, str) and value.strip() and len(value) <= 256 else None


def symbol(value):
    if not name(value):
        return None
    value = re.sub(r"^\$(.+)_name;$", r"\1", value, flags=re.I).lower()
    return value if re.fullmatch(r"[a-z0-9_]+", value) else None


def coords(value):
    return isinstance(value, list) and len(value) == 3 and all(
        type(x) in (int, float) and math.isfinite(x) for x in value)


def matches_system(event, system):
    title, address, pos = system
    return (integer(event.get("SystemAddress")) and event["SystemAddress"] == address
            and all(event.get(k, title) == title for k in ("StarSystem", "SystemName"))
            and ("StarPos" not in event or coords(event["StarPos"]) and event["StarPos"] == pos))


def codex_token(value):
    # Game identifiers only. Never substitute localized labels or arbitrary text.
    return bool(name(value) and re.fullmatch(r"\$?Codex_[a-z0-9_]+;?", value, re.I))


def codex_matches(event, system):
    if not system:
        return False
    title, address, _ = system
    if not any(k in event for k in ("System", "StarSystem", "SystemName", "SystemAddress")):
        return False
    return (event.get("System", title) == title and
            matches_system({"SystemAddress": address, **event}, system))


class CodexContext:
    """Cross-check the journal and the dashboard. Never use a selected target."""
    def __init__(self):
        self.system_at = self.body_at = self.body = None

    def observe(self, event, system):
        kind = event.get("event")
        if kind in ("Commander", "LoadGame", "Shutdown", "Died") or (
                kind == "StartJump" and event.get("JumpType") != "Supercruise"):
            self.system_at = self.body_at = self.body = None
        if kind in SYSTEM_EVENTS:
            self.system_at = stamp(event.get("timestamp")) if codex_matches(event, system) else None
            self.body_at = self.body = None
        if kind == "LeaveBody":
            self.body_at = self.body = None
        # SupercruiseEntry alone is not a departure from orbital cruise.
        if kind not in ("Location", "ApproachBody"):
            return
        self.body_at = self.body = None
        when = stamp(event.get("timestamp"))
        if (not self.system_at or not when or when < self.system_at or not codex_matches(event, system)
                or event.get("BodyType") in ("Station", "Star", "Barycentre", "StellarRing")):
            return
        self.body_at = when
        body = name(event.get("BodyName", event.get("Body")))
        if body and event.get("Body", body) == body and integer(event.get("BodyID")):
            self.body = body, event["BodyID"]

    def project(self, event, system, flags, directory, now):
        when = stamp(event.get("timestamp"))
        if (not self.system_at or not when or when < self.system_at or not codex_matches(event, system)
                or not integer(event.get("EntryID")) or event["EntryID"] == 0):
            return None
        title, address, pos = system
        public = {"timestamp": event["timestamp"], "event": "CodexEntry", "System": title,
                  "SystemAddress": address, "StarPos": list(pos), "EntryID": event["EntryID"], **flags}
        for key in ("Name", "Category", "SubCategory", "Region"):
            if codex_token(event.get(key)):
                public[key] = event[key]
        traits = event.get("Traits")
        if isinstance(traits, list) and 0 < len(traits) <= 64 and all(codex_token(v) for v in traits):
            public["Traits"] = traits[:]
        if not directory or not self.body_at or when < self.body_at:
            return public
        # One bounded read per opted-in discovery. Never cache a Status body
        # across journal events or copy coordinates from the player's HUD.
        from journal_reader import status_snapshot
        status = status_snapshot(directory)
        seen = stamp(status.get("timestamp"))
        body = name(status.get("bodyName"))
        if (status.get("status") != "observed" or not seen or not body or not body.isprintable()
                or not self.body_at <= seen <= now or not -2 <= (when-seen).total_seconds() <= 15):
            return public
        # A nearby binary companion may change Status without a new ApproachBody.
        # Suppress unrelated names, and never carry a journal ID to another moon.
        if not (self.body and self.body[0] == body) and not body.startswith(title + " "):
            return public
        public["BodyName"] = body
        if (self.body and self.body[0] == body and event.get("BodyName", body) == body
                and integer(event.get("BodyID", self.body[1])) and event.get("BodyID", self.body[1]) == self.body[1]):
            public["BodyID"] = self.body[1]
            lat, lon = event.get("Latitude"), event.get("Longitude")
            if (type(lat) in (int, float) and type(lon) in (int, float)
                    and -90 <= lat <= 90 and -180 <= lon <= 180):
                public.update(Latitude=lat, Longitude=lon)
        return public


def survey_message(event, system, flags):
    """Project only public observations from the current, confirmed system."""
    kind = event["event"]
    title, address, pos = system
    if not matches_system(event, system):
        return None
    system_key = "SystemName" if kind in ("FSSDiscoveryScan", "FSSAllBodiesFound") else "StarSystem"
    public = {"timestamp": event["timestamp"], "event": kind, "SystemAddress": address,
              system_key: title, "StarPos": list(pos), **flags}
    # In particular, Progress is personal to this commander and forbidden.
    fields = {"FSSDiscoveryScan": ("BodyCount", "NonBodyCount"), "FSSAllBodiesFound": ("Count",),
              "NavBeaconScan": ("NumBodies",)}.get(kind, ("BodyID",))
    for field in fields:
        if not integer(event.get(field)):
            return None
        public[field] = event[field]
    if kind == "FSSBodySignals":
        signals = event.get("Signals")
        if not isinstance(signals, list) or not 0 < len(signals) <= 128:
            return None
        public["Signals"] = []
        for signal in signals:
            if (not isinstance(signal, dict) or not name(signal.get("Type"))
                    or not integer(signal.get("Count"))):
                return None
            public["Signals"].append({"Type": signal["Type"], "Count": signal["Count"]})
        if name(event.get("BodyName")):
            public["BodyName"] = event["BodyName"]
    elif kind == "ScanBaryCentre":
        for field in ("SemiMajorAxis", "Eccentricity", "OrbitalInclination", "Periapsis",
                      "OrbitalPeriod", "AscendingNode", "MeanAnomaly"):
            if field in event:
                value = event[field]
                if type(value) not in (int, float) or not math.isfinite(value):
                    return None
                public[field] = value
    return public


def pick_scalar(data, keys):
    return {k: data[k] for k in keys if k in data and
            (isinstance(data[k], str) or type(data[k]) in (bool, int)
             or type(data[k]) is float and math.isfinite(data[k])) and not k.endswith("_Localised")}


def project_faction(row):
    out = pick_scalar(row, FACTION_FIELDS)
    for key in ("ActiveStates", "PendingStates", "RecoveringStates"):
        if isinstance(row.get(key), list):
            out[key] = [pick_scalar(x, ("State", "Trend")) for x in row[key] if isinstance(x, dict)]
    return out


def project_conflicts(rows):
    """Complete public conflict array, or omit it when any row is incomplete."""
    if not isinstance(rows, list) or len(rows) > 64:
        return None
    result = []
    for row in rows:
        if not isinstance(row, dict) or not name(row.get("WarType")) or not name(row.get("Status")):
            return None
        conflict = {"WarType": row["WarType"], "Status": row["Status"]}
        for key in ("Faction1", "Faction2"):
            side = row.get(key)
            if (not isinstance(side, dict) or not name(side.get("Name"))
                    or not isinstance(side.get("Stake"), str) or len(side["Stake"]) > 256
                    or not integer(side.get("WonDays")) or side["WonDays"] > 2**31-1):
                return None
            conflict[key] = {field: side[field] for field in ("Name", "Stake", "WonDays")}
        if conflict["Faction1"]["Name"] == conflict["Faction2"]["Name"]:
            return None
        result.append(conflict)
    return result


def station_type_key(value):
    key = re.sub(r"[^a-z0-9]", "", value.casefold())
    return "odysseysettlement" if key in ("onfootsettlement", "odysseysettlement", "settlement") else key


def market_metadata(data, dock_type=None):
    """Use only this exact sidecar and dock, never the owner's carrier stats."""
    observed = name(data.get("StationType"))
    known = name(dock_type)
    if observed and known and station_type_key(observed) != station_type_key(known):
        # Prices have an exact station/system/market identity; contradictory
        # optional classification must not be published or discard the prices.
        return {}
    station_type = observed or known
    if not station_type:
        return {}
    result = {"stationType": station_type}
    if station_type_key(station_type) == "fleetcarrier":
        access = name(data.get("CarrierDockingAccess"))
        if access:
            result["carrierDockingAccess"] = access
    return result


def market_rows(items):
    if not isinstance(items, list):
        return None
    result = []
    keys = ("MeanPrice", "BuyPrice", "Stock", "StockBracket", "SellPrice", "Demand", "DemandBracket")
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            return None
        key = symbol(item.get("Name"))
        category = str(item.get("Category", "")).casefold()
        if "nonmarketable" in category or str(item.get("categoryname", "")).casefold() == "nonmarketable" or item.get("legality") or item.get("Legality") or key in ("drones", "limpets"):
            continue
        # Reject a malformed partial snapshot, never turn missing values into zero.
        if not key or key in seen or not all(integer(item.get(k)) or k in ("StockBracket", "DemandBracket") and item.get(k)=="" for k in keys):
            return None
        if any(item[k] not in (0,1,2,3,"") for k in ("StockBracket", "DemandBracket")):
            return None
        row = {"name": key, **{k[0].lower()+k[1:]:item[k] for k in keys}}
        flags = item.get("StatusFlags", item.get("statusFlags"))
        if isinstance(flags, list) and flags and all(name(x) for x in flags):
            row["statusFlags"] = list(dict.fromkeys(flags))
        seen.add(key)
        result.append(row)
    return result


def station_items(kind, data, dock_type=None):
    if kind == "Market":
        rows = market_rows(data.get("Items"))
        return {"commodities": rows, **market_metadata(data, dock_type)} if rows is not None else None
    rows = data.get("Items" if kind == "Outfitting" else "PriceList")
    if not isinstance(rows, list):
        return None
    result = []
    for row in rows:
        if not isinstance(row, dict):
            return None
        key = symbol(row.get("Name" if kind == "Outfitting" else "ShipType", row.get("name")))
        if not key:
            return None
        if kind == "Outfitting":
            sku = row.get("sku", row.get("SKU"))
            if sku not in (None, "", "ELITE_HORIZONS_V_PLANETARY_LANDINGS") or key == "int_planetapproachsuite" or not re.search(r"(^hpt_|^int_|_armour_)", key):
                continue
        result.append(key)
    return {"modules" if kind == "Outfitting" else "ships": sorted(set(result))} if result else None


def station_observation(event, system, flags):
    kind = event["event"]
    message = {"event": kind, "timestamp": event["timestamp"], **flags}
    if kind != "ApproachSettlement":
        # Docking decisions normally have no system address. Never infer a dock
        # or touch an existing dock from a pad assignment or a denial.
        if (not matches_system({"SystemAddress": system[1], **event}, system)
                or not name(event.get("StationName"))
                or not integer(event.get("MarketID")) or not event["MarketID"]):
            return None
        message.update(StationName=event["StationName"], MarketID=event["MarketID"])
        if name(event.get("StationType")):
            message["StationType"] = event["StationType"]
        if kind == "DockingDenied":
            if not name(event.get("Reason")):
                return None
            message["Reason"] = event["Reason"]
        elif integer(event.get("LandingPad")):
            message["LandingPad"] = event["LandingPad"]
        return message
    if (not matches_system(event, system) or not name(event.get("Name"))
            or not integer(event.get("BodyID")) or not name(event.get("BodyName"))):
        return None
    for key, limit in (("Latitude", 90), ("Longitude", 180)):
        value = event.get(key)
        if type(value) not in (float, int) or not -limit <= value <= limit:
            return None
        message[key] = value
    if "MarketID" in event:
        if not integer(event["MarketID"]):
            return None
        message["MarketID"] = event["MarketID"]
    message.update(StarSystem=system[0], SystemAddress=system[1], StarPos=list(system[2]),
                   BodyID=event["BodyID"], BodyName=event["BodyName"], Name=event["Name"])
    for field in ("StationGovernment", "StationAllegiance", "StationEconomy"):
        if name(event.get(field)):
            message[field] = event[field]
    faction = event.get("StationFaction")
    if isinstance(faction, dict) and name(faction.get("Name")):
        message["StationFaction"] = {k: faction[k] for k in ("Name", "FactionState") if name(faction.get(k))}
    services = event.get("StationServices")
    if isinstance(services, list) and all(name(s) for s in services):
        message["StationServices"] = list(services)
    economies = event.get("StationEconomies")
    if isinstance(economies, list) and all(isinstance(e, dict) and name(e.get("Name"))
            and type(e.get("Proportion")) in (int, float) and 0 <= e["Proportion"] <= 1 for e in economies):
        message["StationEconomies"] = [{"Name": e["Name"], "Proportion": e["Proportion"]} for e in economies]
    return message


def signal_row(event):
    # Keep only public fields during batching, even before we know the system.
    if (not integer(event.get("SystemAddress")) or not event["SystemAddress"]
            or not name(event.get("SignalName")) or "MissionID" in event
            or any("missiontarget" in str(event.get(k, "")).casefold()
                   for k in ("SignalName", "USSType", "SignalType"))):
        return None
    row = {"timestamp": event["timestamp"], "SignalName": event["SignalName"]}
    for field in ("SignalType", "USSType", "SpawningState", "SpawningFaction", "SpawningPower", "OpposingPower"):
        if field in event:
            if not name(event[field]):
                return None
            row[field] = event[field]
    if type(event.get("IsStation")) is bool:
        row["IsStation"] = event["IsStation"]
    if integer(event.get("ThreatLevel")):
        row["ThreatLevel"] = event["ThreatLevel"]
    context = {k: event[k] for k in ("SystemAddress", "StarSystem", "SystemName", "StarPos") if k in event}
    return context, row


def carrier_materials(data, flags):
    items = data.get("Items")
    if not isinstance(items, list) or not name(data.get("CarrierName")) or not name(data.get("CarrierID")):
        return None
    fields = ("id", "Stock", "Price", "Demand")
    rows, seen = [], set()
    for item in items:
        if (not isinstance(item, dict) or not name(item.get("Name"))
                or not all(integer(item.get(k)) for k in fields) or item["id"] in seen):
            return None
        seen.add(item["id"])
        rows.append({"Name": item["Name"], **{k: item[k] for k in fields}})
    return {"timestamp": data["timestamp"], "event": "FCMaterials", "MarketID": data["MarketID"],
            "CarrierName": data["CarrierName"], "CarrierID": data["CarrierID"], "Items": rows, **flags}


class EddnConnectionNotSent(OSError):
    """The gateway connection failed before any upload was attempted."""


def send_message(payload):
    """Fixed TLS/HTTP1.1 endpoint. Never forward credentials or follow redirects."""
    conn = http.client.HTTPSConnection("eddn.edcd.io", 4430, timeout=8, context=website_tls_context())
    try:
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        if len(body) > MAX_SIDE:
            return 413
        try:
            conn.connect()
        except ssl.SSLError:
            # Certificate and TLS errors are not ordinary connectivity loss.
            raise
        except OSError as exc:
            raise EddnConnectionNotSent("EDDN connection unavailable before upload") from exc
        conn.request("POST", "/upload/", body, {"Content-Type": "application/json", "User-Agent": "MongrelScout/"+VERSION})
        response = conn.getresponse()
        return response.status, response.getheader("Retry-After") if response.status == 429 else None
    finally:
        conn.close()


def rate_limit_delay(value, now):
    """Honor a usable HTTP Retry-After value, with the existing 60s minimum."""
    if isinstance(value, str) and len(value) <= 128:
        value = value.strip()
        if re.fullmatch(r"[0-9]{1,12}", value):
            return max(RETRY_DELAY, int(value))
        try:
            when = parsedate_to_datetime(value)
            if when.tzinfo is not None:
                return max(RETRY_DELAY, math.ceil((when-now).total_seconds()))
        except (ValueError, TypeError, OverflowError):
            pass
    return RETRY_DELAY


def priority(payload):
    schema = payload["$schemaRef"].split("/schemas/")[-1]
    if schema == "commodity/3":
        return 2
    return int(schema in ("shipyard/2", "outfitting/2", "fcmaterials_journal/1"))


class EddnReporter:
    """One in-memory, bounded sender. Revocation clears unsent messages."""
    def __init__(self, root, *, capable=REPORTING_CAPABLE, transport=send_message, clock=time.monotonic):
        self.root = Path(root)
        self.capable = capable is True
        self.transport = transport
        self.clock = clock
        # One gateway-wide rate limit, independent of an observation or
        # consent category. A consent toggle does not reset the gateway limit.
        self.rate_limited_until = 0
        self.connection_retry_at = 0
        self.inflight_fingerprint = None
        self.lock = threading.Condition()
        self.pending = deque()
        self.seen = deque(maxlen=512)
        self.thread = None
        self.closed = False
        self.generation = 0
        prefs, _ = _read_preferences(self.root)
        ident = prefs.get("eddnUploaderId")
        self.ident = ident if isinstance(ident, str) and re.fullmatch(r"[0-9a-f]{32}", ident) else ""
        self.enabled = bool(self.capable and self.ident and prefs.get("eddnSharing") is True)
        self.extra = self.enabled and prefs.get("eddnExtraObservations") is True
        self.extra_epoch = 0
        self.codex = self.enabled and prefs.get("eddnCodex") is True
        self.codex_epoch = 0
        self.codex_key = None
        self.codex_status = ""
        self.station_receipts = {}
        self.last_success = ""
        self.status_scope = None
        self.status = "Waiting for fresh Elite observations" if self.enabled else "Sharing disabled"
        self.sent = self.dropped = 0

    def set_enabled(self, enabled):
        if not self.capable or self.closed or type(enabled) is not bool:
            return False
        # Revoke in memory first even if the disk write cannot be completed.
        if not enabled:
            with self.lock:
                self.enabled = False
                self.extra = False
                self.codex = False
                self.codex_key = None
                self.codex_status = ""
                self.station_receipts.clear()
                self.pending.clear()
                self.generation += 1
                self.status_scope = None
                self.status = "Sharing disabled"
                self.lock.notify_all()
        prefs, state = _read_preferences(self.root)
        if state not in ("loaded", "missing"):
            raise OSError("Local preferences unavailable")
        ident = self.ident or uuid.uuid4().hex
        _save(self.root, {**prefs, "schema": 1, "eddnSharing": enabled, "eddnUploaderId": ident,
                          "eddnExtraObservations": enabled and self.extra,
                          "eddnCodex": enabled and self.codex})
        with self.lock:
            self.ident = ident
            if enabled:
                self.generation += 1
                self.enabled = True
                self.status = "Waiting for fresh Elite observations"
                self.lock.notify_all()
        return True

    def set_extra(self, enabled):
        return self._set_optional("extra", enabled)

    def set_codex(self, enabled):
        return self._set_optional("codex", enabled)

    def _set_optional(self, group, enabled):
        preference = {"extra": "eddnExtraObservations", "codex": "eddnCodex"}[group]
        with self.lock:
            if not self.enabled or self.closed or type(enabled) is not bool:
                return False
            generation = self.generation
            if not enabled:
                if group == "extra":
                    self.extra = False
                    self.extra_epoch += 1
                else:
                    self.codex = False
                    self.codex_epoch += 1
                    self.codex_key = None
                    self.codex_status = ""
                self.pending = deque(job for job in self.pending if self._active(job[0]))
                if self.status_scope is not None and not self._active(self.status_scope):
                    self.status_scope = None
                    self.status = "Waiting for fresh Elite observations"
                self.lock.notify_all()
        prefs, state = _read_preferences(self.root)
        if state != "loaded" or prefs.get("eddnSharing") is not True or prefs.get("eddnUploaderId") != self.ident:
            raise OSError("EDDN preferences unavailable")
        _save(self.root, {**prefs, preference: enabled})
        with self.lock:
            if enabled and self.enabled and not self.closed and generation == self.generation:
                if group == "extra" and not self.extra:
                    self.extra = True
                    self.extra_epoch += 1
                if group == "codex" and not self.codex:
                    self.codex = True
                    self.codex_epoch += 1
        return True

    def extra_scope(self):
        with self.lock:
            return (self.generation, "extra", self.extra_epoch) if self.enabled and self.extra and not self.closed else None

    def codex_scope(self):
        with self.lock:
            return (self.generation, "codex", self.codex_epoch) if self.enabled and self.codex and not self.closed else None

    def scope(self):
        with self.lock:
            return self.generation if self.enabled and not self.closed else None

    def _active(self, scope):
        return self.enabled and not self.closed and (scope == self.generation or
            self.extra and scope == (self.generation, "extra", self.extra_epoch) or
            self.codex and scope == (self.generation, "codex", self.codex_epoch))

    def begin_station(self, kind, scope, timestamp, dock):
        with self.lock:
            if kind not in SCHEMAS or not self._active(scope):
                return
            key = (timestamp, *dock) if dock else (timestamp, "", None)
            if key != self.station_receipts.get(kind, (None, ""))[0]:
                self.station_receipts[kind] = (key, f"Waiting for {kind}.json" if dock else
                                               "Not sent — could not verify the dock")

    def station_observed(self, kind, scope, timestamp, dock, status):
        with self.lock:
            key = (timestamp, *dock)
            if self._active(scope) and self.station_receipts.get(kind, (None, ""))[0] == key:
                self.station_receipts[kind] = (key, status)

    # Retain the existing commodity receipt interface.
    def begin_market(self, scope, timestamp, dock):
        self.begin_station("Market", scope, timestamp, dock)

    def market_observed(self, scope, timestamp, dock, status):
        self.station_observed("Market", scope, timestamp, dock, status)

    def codex_skipped(self, scope, timestamp):
        with self.lock:
            if self._active(scope):
                self.codex_key = (timestamp, None)
                self.codex_status = "Skipped · could not verify system or entry ID"

    def _receipt(self, payload, status):
        if payload["$schemaRef"].endswith("/schemas/"+CODEX_SCHEMA):
            msg = payload["message"]
            if self.codex_key == (msg["timestamp"], id(msg)):
                detail = ("coordinates included" if "Latitude" in msg else
                          "body verified" if "BodyID" in msg else
                          "body name only" if "BodyName" in msg else "system only")
                self.codex_status = status + " · " + detail
        kind = STATION_SCHEMA_KINDS.get(payload["$schemaRef"].split("/schemas/")[-1])
        if kind:
            msg = payload["message"]
            key = (msg["timestamp"], msg.get("stationName"), msg.get("marketId"))
            if self.station_receipts.get(kind, (None, ""))[0] == key:
                self.station_receipts[kind] = (key, status)

    def _schedule(self, scope, payload, attempt, due, fingerprint, *, retry=False):
        if payload["$schemaRef"].split("/schemas/")[-1] in STATION_SCHEMA_KINDS:
            # Replace older queued snapshots of the same station service.
            # A market, shipyard and outfitting list are independent even
            # when all three refer to the same market ID.
            msg = payload["message"]
            for index in range(len(self.pending)-1, -1, -1):
                previous = self.pending[index][1]
                if (previous["$schemaRef"] != payload["$schemaRef"]
                        or previous["message"].get("marketId") != msg.get("marketId")):
                    continue
                previous_time = stamp(previous["message"]["timestamp"])
                observed = stamp(msg["timestamp"])
                if previous_time > observed or (retry and previous_time == observed):
                    self._receipt(payload, "Skipped — newer station observation queued")
                    self.dropped += 1
                    return False
                del self.pending[index]
                self.dropped += 1
        if len(self.pending) >= MAX_QUEUE:
            victim = min(range(len(self.pending)), key=lambda i: priority(self.pending[i][1]))
            self.dropped += 1
            if priority(self.pending[victim][1]) > priority(payload) or (
                    retry and priority(self.pending[victim][1]) == priority(payload)):
                self._receipt(payload, "Queue full — dropped")
                return False
            self._receipt(self.pending[victim][1], "Queue full — dropped")
            del self.pending[victim]
        self.pending.append((scope, payload, attempt, due, fingerprint))
        return True

    def enqueue(self, schema, message, version, build, scope):
        if not fresh(message.get("timestamp"), utc()):
            return
        with self.lock:
            group = "codex" if schema == CODEX_SCHEMA else "extra" if schema in EXTRA_SCHEMAS.values() else None
            if (not self._active(scope) or group != (scope[1] if isinstance(scope, tuple) else None)
                    or (message.get("event") == "CodexEntry") != (schema == CODEX_SCHEMA)):
                return
            payload = {"$schemaRef": "https://eddn.edcd.io/schemas/"+schema,
                       "header": {"uploaderID": self.ident, "softwareName": "Mongrel Scout",
                                  "softwareVersion": SOFTWARE_VERSION, "gameversion": version, "gamebuild": build},
                       "message": message}
            try:
                fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
            except (TypeError, ValueError, OverflowError):
                return
            # The rolling dedup window can churn under heavy scanning, but
            # a queued/in-flight observation must never acquire a second job.
            if (fingerprint in self.seen or fingerprint == self.inflight_fingerprint
                    or any(job[4] == fingerprint for job in self.pending)):
                return
            if schema == CODEX_SCHEMA:
                # Retries keep the original message. Retain only its identity
                # and time for the UI, never a copy of the discovery or position.
                self.codex_key = (message["timestamp"], id(message))
            if not self._schedule(scope, payload, 0, self.clock(), fingerprint):
                return
            self.seen.append(fingerprint)
            self._receipt(payload, "Queued")
            if self.thread is None:
                self.thread = threading.Thread(target=self._run, daemon=True, name="ScoutEDDN")
                self.thread.start()
            self.lock.notify_all()

    def _run(self):
        while True:
            with self.lock:
                if self.closed:
                    return
                now = self.clock()
                # Remove expired observations even while a gateway cooldown
                # or an individual retry is waiting; never refresh timestamps.
                wall = utc()
                for i in range(len(self.pending)-1, -1, -1):
                    scope, payload, _, _, _ = self.pending[i]
                    if not self._active(scope) or not fresh(payload["message"]["timestamp"], wall):
                        del self.pending[i]
                        self.dropped += 1
                        if self._active(scope):
                            self._receipt(payload, "Expired before delivery")
                            self.status_scope = scope
                            self.status = "EDDN observation expired before delivery"
                cooldown = max(self.rate_limited_until, self.connection_retry_at)
                if now < cooldown:
                    self.lock.wait(timeout=min(1, cooldown-now) if self.pending else None)
                    continue
                index = max((i for i, x in enumerate(self.pending) if x[3] <= now),
                            key=lambda i: priority(self.pending[i][1]), default=None)
                if index is None:
                    self.lock.wait(timeout=1 if self.pending else None)
                    continue
                scope, payload, attempt, _, fingerprint = self.pending[index]
                del self.pending[index]
                if not self._active(scope) or not fresh(payload["message"]["timestamp"], utc()):
                    self.dropped += 1
                    self._receipt(payload, "Expired before delivery")
                    continue
                self.inflight_fingerprint = fingerprint
                self.status_scope = scope
                self.status = "Sending community observation"
                self._receipt(payload, "Sending")
            known_unsent = security_failure = False
            try:
                reply = self.transport(payload)
                status, retry_after = reply if isinstance(reply, tuple) else (reply, None)
            except EddnConnectionNotSent:
                known_unsent = True
                status, retry_after = 0, None
            except ssl.SSLError:
                security_failure = True
                status, retry_after = 0, None
            except Exception:
                status, retry_after = 0, None
            with self.lock:
                self.inflight_fingerprint = None
                # Preserve dedup after a long in-flight request evicted the
                # fingerprint from the rolling history.
                if fingerprint not in self.seen:
                    self.seen.append(fingerprint)
                # Even if the particular observation was revoked while the
                # request was in flight, the gateway limit applies to the
                # remaining (still consented) reports, not just this message.
                if status == 429:
                    self.rate_limited_until = self.clock()+rate_limit_delay(retry_after, utc())
                if known_unsent:
                    # Do not try all queued observations against the same
                    # unreachable gateway. Keep the pause across consent toggles.
                    self.connection_retry_at = self.clock()+RETRY_DELAY
                if not self._active(scope):
                    continue
                if status == 200:
                    self.status = "EDDN accepted observation"
                    self._receipt(payload, "Accepted by EDDN")
                    self.last_success = utc().isoformat().replace("+00:00", "Z")
                    self.sent += 1
                elif security_failure:
                    self.dropped += 1
                    self.status = "EDDN TLS verification failed — observation not retried"
                    self._receipt(payload, self.status)
                elif known_unsent or (status in (0, 408, 429, 500, 502, 503, 504) and attempt < 1):
                    # Proven pre-request failures do not consume the one
                    # existing ambiguous retry. The original 300s freshness
                    # bound still limits every observation's lifetime.
                    due = max(self.clock()+RETRY_DELAY, self.rate_limited_until, self.connection_retry_at)
                    if self._schedule(scope, payload, attempt if known_unsent else attempt+1, due,
                                      fingerprint, retry=True):
                        self.status = ("EDDN unavailable — rate limit received" if status == 429 else
                                       "EDDN unavailable — retry in at least 60 seconds")
                        self._receipt(payload, "Retry after rate limit" if status == 429 else "Retry in at least 60 seconds")
                    else:
                        self.status = ("EDDN unavailable — rate limit received" if status == 429 else
                                       "Community observation dropped — superseded or queue full")
                else:
                    self.dropped += 1
                    self.status = "EDDN rejected observation (HTTP %s)" % status if status else "EDDN unreachable — observation dropped"
                    self._receipt(payload, self.status)

    def view(self):
        with self.lock:
            receipts = {}
            for kind in SCHEMAS:
                key, status = self.station_receipts.get(kind, (None, ""))
                prefix = kind.lower()
                receipts.update({prefix+"Status": status, prefix+"Station": key[1] if key else "",
                                 prefix+"Observed": key[0] if key else ""})
            # The limit applies even if a revoked in-flight report triggered it.
            status = ("EDDN rate limited — uploads paused" if self.enabled and self.pending
                      and self.clock() < self.rate_limited_until else
                      "EDDN connection unavailable — uploads paused" if self.enabled and self.pending
                      and self.clock() < self.connection_retry_at else self.status)
            return {"available": self.capable, "enabled": self.enabled, "status": status,
                    "codex": self.codex, "codexStatus": self.codex_status,
                    "codexObserved": self.codex_key[0] if self.codex_key else "",
                    "extra": self.extra, **receipts,
                    "lastSuccess": self.last_success, "sent": self.sent, "pending": len(self.pending), "dropped": self.dropped}

    def close(self):
        with self.lock:
            self.closed = True
            self.enabled = False
            self.extra = False
            self.codex = False
            self.codex_key = None
            self.codex_status = ""
            self.station_receipts.clear()
            self.pending.clear()
            self.lock.notify_all()


class EddnCollector:
    """Journal-owned scope; historical entries establish context only."""
    def __init__(self):
        self.reset()

    def reset(self, reporter=None):
        if reporter is not None:
            for kind, (timestamp, _, dock, original) in self.pending.items():
                if kind in SCHEMAS:
                    reporter.station_observed(kind, original, timestamp, dock, "Not sent — journal continuity lost")
        self.version = self.build = ""
        self.live = False
        self.system = self.dock = None
        self.dock_type = ""
        self.flags = {}
        self.pending = {}
        self.carrier = None
        self.signals = []
        self.signal_scope = None
        self.codex_context = CodexContext()
        # Local panel identities are independent of public consent. Retain
        # only matching journal references, never sidecar contents.
        self.local_panels = {}
        self.local_panel_sequence = 0
        self.local_panel_revisions = {}
        self.local_visit = getattr(self, "local_visit", 0) + 1
        self.docked_at = None

    @property
    def local_market(self):
        return self.local_panels.get("Market")

    def _signals(self, event, reporter, extra, now):
        # Odyssey often lists signals BEFORE the jump that supplies their
        # coordinates. Never break a contiguous run at a journal poll boundary.
        if extra != self.signal_scope or extra is None:
            self.signals.clear()
            self.signal_scope = extra
        if extra is None:
            return
        if event["event"] == "FSSSignalDiscovered":
            row = signal_row(event)
            if row and len(self.signals) < MAX_SIGNALS:
                self.signals.append(row)
            return
        batch, self.signals = self.signals, []
        if not self.system or not batch:
            return
        rows = [row for context, row in batch if matches_system(context, self.system)
                and fresh(row["timestamp"], now, 120)]
        if rows:
            system, address, pos = self.system
            reporter.enqueue(EXTRA_SCHEMAS["FSSSignalDiscovered"], {
                "timestamp": rows[0]["timestamp"], "event": "FSSSignalDiscovered",
                "StarSystem": system, "StarPos": pos, "SystemAddress": address,
                "signals": rows, **self.flags}, self.version, self.build, extra)

    def observe(self, event, reporter, live_append, now, directory=None):
        kind = event.get("event")
        scope = reporter.scope() if reporter is not None and live_append else None
        if (scope is not None and self.live and directory is not None and self.pending
                and kind in PANEL_DEPARTURES and fresh(event.get("timestamp"), now, 120)):
            # A single poll can contain panel events and a departure/arrival.
            # Resolve the old exact visit before it is cleared, including
            # carrier jumps, rather than attach the files to the new system.
            self.resolve(directory, reporter, now)
        if kind in DOCK_BOUNDARIES:
            self.local_panels.clear()
            self.local_panel_revisions.clear()
            self.local_visit += 1
            self.docked_at = None
            self.dock_type = ""
        if kind in DOCK_BOUNDARIES and reporter is not None:
            for panel, (timestamp, _, dock, original) in self.pending.items():
                if panel in SCHEMAS:
                    reporter.station_observed(panel, original, timestamp, dock,
                                              f"No matching {panel}.json before dock changed")
        if kind == "Fileheader":
            version = event.get("gameversion")
            if version != self.version or event.get("part") == 1:
                self.reset(reporter)
            self.version = version if isinstance(version, str) else ""
            self.build = event.get("build") if isinstance(event.get("build"), str) else ""
            if event.get("beta") is True:
                self.live = False
                self.version = ""
        elif kind == "LoadGame":
            from journal_reader import live_version
            self.live = bool(live_version(self.version) and event.get("GameMode") in ("Open", "Solo", "Group")
                             and name(event.get("Commander")))
            self.system = self.dock = None
            self.pending.clear()
            self.flags = {k: event[original] for k, original in (("horizons","Horizons"),("odyssey","Odyssey"))
                          if type(event.get(original)) is bool}
        elif kind in ("Shutdown", "Commander", "Died", "SupercruiseEntry", "Undocked", "StartJump"):
            self.dock = None
            self.pending.clear()
            if kind in ("Shutdown", "Commander"):
                self.live = False
                self.system = None
        if kind in SYSTEM_EVENTS:
            self.system = None
            self.dock = None
            self.pending.clear()
            if name(event.get("StarSystem")) and integer(event.get("SystemAddress")) and event["SystemAddress"] > 0 and coords(event.get("StarPos")):
                self.system = (event["StarSystem"], event["SystemAddress"], list(event["StarPos"]))
        if kind == "Docked" or kind in SYSTEM_EVENTS and event.get("Docked") is True:
            self.dock = None
            self.pending.clear()
            if self.system and event.get("StarSystem") == self.system[0] and event.get("SystemAddress") == self.system[1] and name(event.get("StationName")) and integer(event.get("MarketID")) and event["MarketID"] > 0:
                self.dock = (event["StationName"], event["MarketID"])
                self.dock_type = name(event.get("StationType")) or ""
                self.docked_at = stamp(event.get("timestamp"))
        self.codex_context.observe(event, self.system)
        live = scope is not None and self.live and fresh(event.get("timestamp"), now, 120)
        # Users can inspect a verified current visit without enabling public
        # sharing. Only the original live-append gate below can publish.
        if kind in SCHEMAS:
            matched = (self.system and self.dock and integer(event.get("MarketID"))
                       and event["MarketID"] == self.dock[1]
                       and event.get("StarSystem", self.system[0]) == self.system[0]
                       and event.get("SystemAddress", self.system[1]) == self.system[1]
                       and event.get("StationName", self.dock[0]) == self.dock[0])
            self.local_panels.pop(kind, None)
            self.local_panel_sequence += 1
            self.local_panel_revisions[kind] = self.local_panel_sequence
            when = stamp(event.get("timestamp"))
            valid_visit = bool(self.live and matched and self.docked_at and when and self.docked_at <= when <= now)
            if valid_visit:
                self.local_panels[kind] = (event["timestamp"], self.system[0], self.system[1], *self.dock)
            if live:
                self.pending.pop(kind, None)
                reporter.begin_station(kind, scope, event["timestamp"], self.dock if valid_visit else None)
                if valid_visit:
                    self.pending[kind] = (event["timestamp"], self.system[0], self.dock, scope)
        extra = None
        if live and kind not in ("Fileheader", "LoadGame", "Died") and (self.signals or kind in EXTRA_SCHEMAS):
            extra = reporter.extra_scope()
        if self.signals or kind == "FSSSignalDiscovered":
            self._signals(event, reporter, extra, now)
        if not live:
            return
        if kind == "CodexEntry":
            consent = reporter.codex_scope()
            if consent is not None:
                public = self.codex_context.project(event, self.system, self.flags, directory, now)
                if public is not None:
                    reporter.enqueue(CODEX_SCHEMA, public, self.version, self.build, consent)
                else:
                    reporter.codex_skipped(consent, event["timestamp"])
            return
        if not self.system:
            return
        if kind in ("ApproachSettlement", "DockingGranted", "DockingDenied") and extra is not None:
            public = station_observation(event, self.system, self.flags)
            if public is not None:
                reporter.enqueue(EXTRA_SCHEMAS[kind], public, self.version, self.build, extra)
        elif kind == "FCMaterials" and extra is not None and self.dock:
            when = stamp(event.get("timestamp"))
            if (self.docked_at and when and self.docked_at <= when <= now
                    and integer(event.get("MarketID")) and event["MarketID"] == self.dock[1]
                    and event.get("StarSystem", self.system[0]) == self.system[0]
                    and event.get("SystemAddress", self.system[1]) == self.system[1]
                    and event.get("CarrierID", self.dock[0]) == self.dock[0]):
                self.carrier = event.get("CarrierName")
                self.pending[kind] = (event["timestamp"], self.system[0], self.dock, extra)
        elif kind in SYSTEM_EVENTS or kind == "Docked":
            if kind == "Docked" and not self.dock:
                return
            system, address, pos = self.system
            public = {"timestamp": event["timestamp"], "event": kind, "StarSystem": system,
                      "SystemAddress": address, "StarPos": pos, **self.flags}
            public.update(pick_scalar(event, SYSTEM_FIELDS + STATION_FIELDS))
            for k in ("Powers", "StationServices"):
                if isinstance(event.get(k), list) and all(name(x) for x in event[k]):
                    public[k] = event[k]
            for k in ("SystemFaction", "StationFaction"):
                if isinstance(event.get(k), dict):
                    public[k] = pick_scalar(event[k], ("Name","FactionState"))
            if isinstance(event.get("Factions"), list):
                public["Factions"] = [project_faction(row) for row in event["Factions"] if isinstance(row, dict)]
            if kind in SYSTEM_EVENTS and "Conflicts" in event:
                conflicts = project_conflicts(event["Conflicts"])
                if conflicts is not None:
                    public["Conflicts"] = conflicts
            if isinstance(event.get("StationEconomies"), list):
                public["StationEconomies"] = [pick_scalar(row, ("Name","Proportion")) for row in event["StationEconomies"] if isinstance(row, dict)]
            if isinstance(event.get("LandingPads"), dict):
                public["LandingPads"] = pick_scalar(event["LandingPads"], ("Small","Medium","Large"))
            reporter.enqueue("journal/1", public, self.version, self.build, scope)
        elif kind in SURVEY_SCHEMAS:
            public = survey_message(event, self.system, self.flags)
            if public is not None:
                reporter.enqueue(SURVEY_SCHEMAS[kind], public, self.version, self.build, scope)
        elif kind in ("Scan", "SAASignalsFound"):
            # An address from the actual record must agree with the current
            # system before adding name/position (no guessed cross-system scans).
            system,address,pos=self.system
            if not matches_system(event, self.system) or not name(event.get("BodyName")):
                return
            public={"timestamp":event["timestamp"],"event":kind,"StarSystem":system,
                    "SystemAddress":address,"StarPos":pos,**self.flags}
            public.update(pick_scalar(event,("BodyName","BodyID","ScanType","DistanceFromArrivalLS",
                "StarType","Subclass","StellarMass","AbsoluteMagnitude","Age_MY","SurfaceTemperature",
                "Luminosity","Radius","RotationPeriod","AxialTilt","SemiMajorAxis","Eccentricity",
                "OrbitalInclination","Periapsis","OrbitalPeriod","AscendingNode","MeanAnomaly",
                "TidalLock","TerraformState","PlanetClass","Atmosphere","AtmosphereType",
                "Volcanism","MassEM","SurfaceGravity","SurfacePressure","Landable",
                "WasDiscovered","WasMapped","WasFootfalled","ReserveLevel")))
            for key,fields in (("Rings",("Name","RingClass","MassMT","InnerRad","OuterRad")),
                ("Materials",("Name","Percent")),("AtmosphereComposition",("Name","Percent")),
                ("Signals",("Type","Count")),("Parents",("Null","Star","Planet","Ring","BeltCluster"))):
                if isinstance(event.get(key),list):
                    public[key]=[pick_scalar(row,fields) for row in event[key] if isinstance(row,dict)]
            if isinstance(event.get("Composition"),dict):
                public["Composition"]=pick_scalar(event["Composition"],("Ice","Rock","Metal"))
            genera = event.get("Genuses")
            if (kind == "SAASignalsFound" and isinstance(genera, list) and 0 < len(genera) <= 128
                    and all(isinstance(row, dict) and codex_token(row.get("Genus")) for row in genera)):
                public["Genuses"] = [{"Genus": row["Genus"]} for row in genera]
            reporter.enqueue("journal/1",public,self.version,self.build,scope)

    def resolve(self, directory, reporter, now):
        if reporter is None:
            self.pending.clear()
            return
        for kind, (timestamp, system, dock, scope) in list(self.pending.items()):
            current = reporter.extra_scope() if kind == "FCMaterials" else reporter.scope()
            if not self.live or not self.system or self.system[0] != system or self.dock != dock or current != scope or not fresh(timestamp, now, 120):
                del self.pending[kind]
                if kind in SCHEMAS:
                    reporter.station_observed(kind, scope, timestamp, dock, f"No matching {kind}.json in time")
                continue
            try:
                with (Path(directory)/(kind+".json")).open("rb") as stream:
                    raw = stream.read(MAX_SIDE+1)
                if len(raw) > MAX_SIDE:
                    del self.pending[kind]
                    if kind in SCHEMAS:
                        reporter.station_observed(kind, scope, timestamp, dock, f"{kind}.json too large")
                    continue
                data = json.loads(raw)
            except (OSError, ValueError, UnicodeError, RecursionError):
                continue
            if (not isinstance(data, dict) or data.get("event") != kind or data.get("timestamp") != timestamp
                    or not integer(data.get("MarketID")) or data["MarketID"] != dock[1]
                    or data.get("SystemAddress", self.system[1]) != self.system[1]):
                continue
            if kind == "FCMaterials":
                if (data.get("CarrierID") != dock[0] or data.get("StarSystem", system) != system
                        or self.carrier is not None and data.get("CarrierName") != self.carrier):
                    continue
                public = carrier_materials(data, self.flags)
                if public is not None:
                    del self.pending[kind]
                    reporter.enqueue(EXTRA_SCHEMAS[kind], public, self.version, self.build, scope)
                continue
            if data.get("StarSystem") != system or data.get("StationName") != dock[0]:
                continue
            items = station_items(kind, data, self.dock_type)
            if items is None:
                detail = "commodity data" if kind == "Market" else kind.lower()+" data"
                reporter.station_observed(kind, scope, timestamp, dock, "Waiting for complete "+detail)
            if items is not None:
                del self.pending[kind]
                reporter.enqueue(SCHEMAS[kind], {"timestamp": timestamp, "systemName": system,
                    "stationName": dock[0], "marketId": dock[1], **self.flags, **items},
                    self.version, self.build, scope)
