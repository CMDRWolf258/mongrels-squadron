"""Opt-in local observation store. Only the worker opens SQLite or journal files."""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import queue
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

MIB = 1024 * 1024
MAX_LINE = 2 * MIB
LIMITS = (90, 64)
CATEGORIES = {
    "system": "Location FSDJump CarrierJump",
    "services": "Docked",
    "crime": "CommitCrime CrimeVictim CrimeConfirm CrimeBountyPayoff PayFines PayBounties",
    "target": "ShipTargeted",
    "equipment": "Loadout ModuleBuy ModuleSell ModuleSwap ModuleStore ModuleRetrieve Outfitting EngineerCraft",
    "redemption": "Bounty RedeemVoucher",
    "market": "Market MarketBuy MarketSell",
    "body": "Scan",
    "mission": "MissionAccepted MissionCompleted MissionFailed MissionAbandoned MissionRedirected CargoDepot",
    "mining": "MiningRefined CollectCargo MaterialCollected",
    "exploration": "FSSDiscoveryScan FSSAllBodiesFound SAAScanComplete ScanOrganic SellExplorationData MultiSellExplorationData SellOrganicData",
}
EVENTS = {event: group for group, events in CATEGORIES.items() for event in events.split()}
# Names outside the supported vocabulary are leads only. Never copy unknown values.
IGNORE = set(("Music ReceiveText SendText Friends SquadronStartup LoadoutEquipModule "
              "Progress Rank Reputation Statistics Materials Cargo Missions ShipLocker Backpack "
              "FuelScoop FSSSignalDiscovered FSSDiscoveryScan NavRoute NavRouteClear "
              "DockingRequested DockingGranted DockingCancelled ApproachBody LeaveBody "
              "StartJump FSDTarget SupercruiseExit ApproachSettlement StoredShips StoredModules "
              "Shipyard MissionAccepted MissionCompleted MissionFailed MissionAbandoned "
              "CollectCargo MiningRefined MaterialCollected HullDamage ShieldState UnderAttack "
              "Resurrect Died LoadGame Commander Fileheader Shutdown Undocked SupercruiseEntry").split())
IGNORE.difference_update(EVENTS)
COMMON = "StarSystem SystemAddress MarketID StationType StationName"
FIELDS = {
    "system": "SystemSecurity SystemGovernment SystemAllegiance SystemEconomy SystemSecondEconomy Population Docked",
    "services": "StationServices StationGovernment StationAllegiance StationEconomy StationType",
    "crime": "CrimeType Faction Fine Bounty WasGlobalPayoff Amount",
    "target": "TargetLocked Ship ScanStage LegalStatus Faction Power Bounty GlobalFine GlobalBounty "
              "LocalUnconfirmedFactionBounty LocalUnconfirmedFactionFine LocalUnconfirmedPowerBounty LocalUnconfirmedPowerFine",
    "equipment": "Ship Slot BuyItem SellItem BuyPrice SellPrice SwapOutItem SwapInItem StoredItem RetrievedItem "
                 "Module BlueprintID BlueprintName Level Quality ExperimentalEffect",
    "redemption": "Type Faction Amount TotalReward Reward",
    "market": "Type Count BuyPrice SellPrice TotalSale TotalCost AvgPricePaid BlackMarket IllegalGoods StolenGoods",
    "body": "BodyID BodyName PlanetClass StarType Landable Atmosphere TerraformState Volcanism SurfaceGravity SurfaceTemperature",
    "mission": "Reward ItemsDelivered TotalItemsToDeliver Count Commodity DestinationSystem",
    "mining": "Type Count Category",
    "exploration": "BodyID BodyName BodyCount Count TotalEarnings ScanType Species Genus",
}
NESTED = {
    "StationEconomies": ("services", "Name Proportion"),
    "Factions": ("system", "Name Government Influence FactionState"),
    "Jurisdictions": ("crime", "Type Name FactionID PowerID CrimeTier Confirmed Hostile Fine Bounty ConfirmedBounty ConfirmedFine"),
    "Rewards": ("redemption", "Faction Reward"),
    "Modules": ("equipment", "Slot Item On Priority"),
    "Materials": ("body", "Name Percent"),
    "Items": ("market equipment", "id Name BuyPrice SellPrice Stock Demand Price BuyMercCoinsPrice"),
}
PRIVATE = re.compile(r"cmdr|commander|fid$|pilot|victim|offender|shipname|shipident|squadron|token|secret|password|account|user|email|message|killer|engineerid|multicrew", re.I)
IDENT = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,79}\Z")
RESEARCH = ["Administrative Contact", "Provider service flags", "Crime and target sequences",
            "MERC upgrades", "Fitted MERC identification", "Equipment performance and pricing",
            "BGS attribution", "Hardware validation"]


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def valid_time(value):
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z", value):
        try:
            return datetime.fromisoformat(value[:-1] + "+00:00").timestamp()
        except ValueError:
            pass
    return None


def clean_fields(row, names):
    result = {}
    for key in names.split():
        for field in (key, key + "_Localised"):
            if field not in row:
                continue
            value = row[field]
            if (value is None or isinstance(value, int) or
                    isinstance(value, float) and math.isfinite(value) or
                    isinstance(value, str) and len(value) <= 256):
                result[field] = value
    return result


def project(entry, category):
    """Positive field lists, including for child records. Never traverse arbitrary JSON."""
    fields = clean_fields(entry, COMMON + " " + FIELDS.get(category, ""))
    if category == "system":
        fields.update(clean_fields(entry, FIELDS["services"]))
        faction=entry.get("SystemFaction")
        if isinstance(faction,dict) and isinstance(faction.get("Name"),str) and 0<len(faction["Name"])<=256:
            fields["SystemFactionName"]=faction["Name"]
    if fields.get("StationType") == "FleetCarrier":
        fields.pop("StationName", None)
        fields.pop("StationName_Localised", None)
    if category in ("system", "services") and isinstance(entry.get("StationServices"), list):
        fields["StationServices"] = [s for s in entry["StationServices"][:192] if isinstance(s, str) and len(s) <= 100]
    for key, (groups, names) in NESTED.items():
        if category not in groups.split() and not (key == "StationEconomies" and category == "system"):
            continue
        if key not in entry:
            continue
        rows = entry[key]
        if rows is None:
            fields[key] = None
        elif isinstance(rows, list):
            values = []
            for row in rows[:4096]:
                if not isinstance(row, dict):
                    continue
                item = clean_fields(row, names)
                if key == "Modules" and isinstance(row.get("Engineering"), dict):
                    item["Engineering"] = clean_fields(row["Engineering"], "BlueprintID BlueprintName Level Quality ExperimentalEffect")
                values.append(item)
            fields[key] = values
    if category == "body" and isinstance(entry.get("Composition"), dict):
        fields["Composition"] = clean_fields(entry["Composition"], "Ice Rock Metal")
    extra = sorted(k for k in entry if isinstance(k, str) and IDENT.fullmatch(k)
                   and k not in fields and k not in ("timestamp", "event", "ShipID", "gameversion")
                   and not PRIVATE.search(k))
    return fields, extra[:96]



ACTIVITY_GROUPS = {"travel":("system","services"),"trade":("market",),"mining":("mining",),
                   "combat":("redemption","crime"),"missions":("mission",),"exploration":("body","exploration")}
ACTIVITY_EVENTS = {
    "travel":{"Location","FSDJump","CarrierJump","Docked"},
    "trade":{"MarketBuy","MarketSell"},
    "mining":{"MiningRefined","CollectCargo","MaterialCollected"},
    "combat":{"Bounty","RedeemVoucher","CommitCrime","CrimeVictim","CrimeConfirm","CrimeBountyPayoff","PayFines","PayBounties"},
    "missions":{"MissionAccepted","MissionCompleted","MissionFailed","MissionAbandoned","MissionRedirected","CargoDepot"},
    "exploration":{"Scan","FSSDiscoveryScan","FSSAllBodiesFound","SAAScanComplete","ScanOrganic","SellExplorationData","MultiSellExplorationData","SellOrganicData"},
}
ACTIVITY_LABELS = {"CollectCargo":"Cargo pickup (origin unknown)","MaterialCollected":"Material collected (origin unknown)",
    "MiningRefined":"Commodity refined","Bounty":"Bounty reported","RedeemVoucher":"Voucher redemption reported",
    "MarketBuy":"Market purchase","MarketSell":"Market sale","Scan":"Body scan report","ScanOrganic":"Organic scan report"}
ACTIVITY_FIELDS = {"trade":("Type","Count","TotalSale","TotalCost"),"mining":("Type","Count","Category"),
    "combat":("Type","TotalReward","Amount","Fine","Bounty"),"missions":("Commodity","Count","ItemsDelivered","TotalItemsToDeliver","Reward","DestinationSystem"),
    "exploration":("BodyName","PlanetClass","StarType","BodyCount","Count","TotalEarnings","ScanType","Species"),"travel":()}

def activity_summary(payload, live, history):
    row = json.loads(payload)
    event = row.get("event")
    group = next((g for g, events in ACTIVITY_EVENTS.items() if event in events), None)
    if not group:
        return None
    fields, scope = row.get("fields") or {}, row.get("scope") or {}
    def safe(v):
        if isinstance(v,str):
            return v[:160]
        if type(v) is int and abs(v)<=10**15:
            return v
        return None
    details = {}
    for k in ACTIVITY_FIELDS[group]:
        v=safe(fields.get(k+"_Localised",fields.get(k)))
        if v is not None:
            details[k]=v
    return {"event":event,"category":group,"label":ACTIVITY_LABELS.get(event,event),
            "timestamp":row.get("timestamp"),"system":safe(scope.get("StarSystem")) or "",
            "sources":[k for k,v in (("live",live),("history",history)) if v],"details":details}

def activity_filter(value):
    if not isinstance(value,dict) or set(value)-{"category","query"}:
        raise ValueError("invalid_activity_filter")
    category,query=value.get("category","all"),value.get("query","")
    if not isinstance(category,str) or category not in ("all",*ACTIVITY_GROUPS) or not isinstance(query,str) or len(query)>80:
        raise ValueError("invalid_activity_filter")
    return category,query.strip().casefold()

def open_database(root):
    path = root / "intelligence.sqlite3"
    recovered = False
    for attempt in range(2):
        db = sqlite3.connect(path, timeout=1)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            if db.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("integrity check failed")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 2:
                raise RuntimeError("newer_schema")
            if version == 0:
                db.execute("PRAGMA auto_vacuum=FULL")
            with db:
                db.execute("BEGIN IMMEDIATE")
                if version < 1:
                    db.execute("""CREATE TABLE observations(
                        fingerprint TEXT PRIMARY KEY, category TEXT, observed REAL, received REAL,
                        system TEXT, market TEXT, body TEXT, live INTEGER, history INTEGER, payload TEXT)""")
                    db.execute("CREATE INDEX age ON observations(received)")
                    db.execute("CREATE TABLE checkpoints(file TEXT PRIMARY KEY, pos INTEGER, marker TEXT, context TEXT)")
                if version < 2:
                    db.execute("""CREATE TABLE reports(system TEXT, name TEXT, fetched REAL, reported REAL,
                                data TEXT, PRIMARY KEY(system,name,fetched))""")
                db.execute("PRAGMA user_version=2")
            return db, recovered
        except Exception as exc:
            db.close()
            corrupt = getattr(exc, "sqlite_errorcode", 0) & 255 in (11, 26)
            if attempt or not (corrupt or str(exc) == "integrity check failed"):
                raise
            # Never replace a locked, read-only or newer database. Quarantine only our own files.
            suffix = ".damaged-" + secrets.token_hex(5)
            for part in ("", "-journal", "-wal", "-shm"):
                src = Path(str(path) + part)
                if src.exists():
                    src.rename(str(src) + suffix)
            recovered = True


class Store:
    """Single writer. Transactions pair each complete journal chunk with its offset."""
    def __init__(self, root, secret, days, size):
        self.root, self.secret = root, secret
        self.db, self.recovered = open_database(root)
        self.configure(days, size)

    def configure(self, days, size):
        self.days = max(1, min(int(days), 3650))
        self.limit = max(8, min(int(size), 512)) * MIB
        self.trim()
        self.db.execute("PRAGMA max_page_count=" + str(self.limit // self.page_size()))

    def page_size(self):
        return self.db.execute("PRAGMA page_size").fetchone()[0]

    def used(self):
        return self.db.execute("PRAGMA page_count").fetchone()[0] * self.page_size()

    def trim(self):
        cutoff = time.time() - self.days * 86400
        with self.db:
            self.db.execute("DELETE FROM observations WHERE received < ?", (cutoff,))
            self.db.execute("DELETE FROM reports WHERE fetched < ?", (cutoff,))
            self.db.execute("DELETE FROM checkpoints WHERE rowid IN (SELECT rowid FROM checkpoints ORDER BY rowid DESC LIMIT -1 OFFSET 4096)")
        # Reserve space for the next bounded batch. Evict oldest receipts first.
        while self.used() > self.limit - 3 * MIB:
            with self.db:
                a = self.db.execute("SELECT min(received) FROM observations").fetchone()[0]
                b = self.db.execute("SELECT min(fetched) FROM reports").fetchone()[0]
                if b is not None and (a is None or b < a):
                    self.db.execute("DELETE FROM reports WHERE fetched=?", (b,))
                elif a is not None:
                    self.db.execute("DELETE FROM observations WHERE rowid IN (SELECT rowid FROM observations ORDER BY received LIMIT 128)")
                else:
                    if not self.db.execute("DELETE FROM checkpoints WHERE rowid IN (SELECT rowid FROM checkpoints LIMIT 128)").rowcount:
                        break

    def tag(self, value):
        return hmac.digest(self.secret, str(value).encode(), "sha256").hex()[:20]

    def record(self, row, context, live, supplemental_file=None):
        if not isinstance(row, dict):
            return False
        event = row.get("event")
        stamp = row.get("timestamp")
        when = valid_time(stamp)
        if not isinstance(event, str) or not IDENT.fullmatch(event) or when is None:
            return False
        if event in ("Fileheader", "Shutdown"):
            context.clear()
        version = row.get("gameversion")
        if isinstance(version, str) and re.fullmatch(r"[0-9]+(?:[.][0-9]+){1,5}(?: [A-Za-z0-9.]+)?", version):
            context["gameVersion"] = version
        if event in ("Fileheader", "LoadGame"):
            version = context.get("gameVersion")
            context.clear()
            context.update(gameVersion=version, session=self.tag((stamp, row.get("Commander", ""), version)))
        if event in ("FSDJump", "Location", "CarrierJump") or (
                event == "Docked" and row.get("SystemAddress") != context.get("SystemAddress")):
            for k in ("SystemAddress", "StarSystem", "MarketID"):
                context.pop(k, None)
        if event in ("Undocked", "SupercruiseEntry", "StartJump", "Docked"):
            context.pop("MarketID", None)
        if event in ("FSDJump", "Location", "CarrierJump", "Docked"):
            context.update(clean_fields(row, "SystemAddress StarSystem"))
            if event == "Docked" or row.get("Docked") is True:
                context.update(clean_fields(row, "MarketID"))
        if event in ("LoadGame", "Loadout", "ShipyardSwap", "ShipyardNew"):
            context.pop("shipRef", None)
            if isinstance(row.get("ShipID"), int):
                context["shipRef"] = self.tag((context.get("session"), row["ShipID"]))
        if "session" not in context and event not in IGNORE:
            # EDMC may attach mid-session. Keep this partial session distinct.
            context["session"] = self.tag(("partial", stamp, context.get("gameVersion")))
        if event in IGNORE or (event not in EVENTS and PRIVATE.search(event)):
            return True
        category = EVENTS.get(event, "unclassified")
        if category == "system" and "StationServices" in row:
            categories = ["system", "services"]
        else:
            categories = [category]
        fields, extra = project(row, category)
        if category == "unclassified":
            fields = {}
        info = {"event": event, "timestamp": stamp, "categories": categories,
                "gameVersion": context.get("gameVersion"), "session": context.get("session"),
                "fields": fields, "unmappedFields": extra}
        if supplemental_file:
            info["sidecar"] = supplemental_file
        if isinstance(fields.get("StationServices"), list):
            # Only recognize the specific services we display. Others remain raw leads.
            known = {"underworldcontact", "blackmarket", "contacts", "voucherredemption",
                     "market", "commodities", "dock", "autodock", "repair", "refuel", "rearm",
                     "outfitting", "shipyard", "stationoperations", "stationmenu", "flightcontroller"}
            info["unmappedServices"] = [x for x in fields["StationServices"] if x.casefold() not in known]
        scope = {k: context[k] for k in ("StarSystem", "SystemAddress", "MarketID", "shipRef") if k in context}
        if "SystemAddress" in fields and fields["SystemAddress"] != scope.get("SystemAddress"):
            scope = {k: v for k, v in scope.items() if k == "shipRef"}
        for k in ("StarSystem", "SystemAddress", "MarketID"):
            if k in fields:
                scope[k] = fields[k]
        info["scope"] = scope
        system = str(scope.get("SystemAddress") or "") or None
        market = str(scope.get("MarketID") or "") or None
        body = f"{system}/{fields['BodyID']}" if system and fields.get("BodyID") is not None else None
        payload = encoded(info)
        if len(payload) > MIB:
            return False
        key = self.tag(payload)
        self.db.execute("""INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(fingerprint) DO UPDATE SET live=max(live,excluded.live),history=max(history,excluded.history)""",
            (key, category, when, time.time(), system, market, body, int(live), int(not live), payload))
        return True

    def remember(self, item):
        """Only a paired HUD's already-normalized, read-only community directory."""
        address, name, fetched = item["address"], item["name"], item["fetchedAt"]
        data = item["data"]
        if (not isinstance(data, dict) or not isinstance(name, str) or not name or
                not re.fullmatch(r"[0-9]{1,20}", address) or not isinstance(fetched, (float, int))
                or not 0 < fetched <= time.time() + 60 or len(name) > 128):
            raise ValueError("invalid_report")
        reported = valid_time(data.get("updatedAt")) or fetched
        raw = encoded(data)
        if len(raw) > MAX_LINE:
            raise ValueError("large_report")
        self.db.execute("INSERT OR IGNORE INTO reports VALUES(?,?,?,?,?)",
                        (address, name.casefold(), fetched, reported, raw))

    def recall(self, address, name):
        row = self.db.execute("""SELECT fetched,data FROM reports WHERE system=? AND name=?
                AND fetched>=? ORDER BY reported DESC,fetched DESC LIMIT 1""",
                (address, name.casefold(), time.time() - self.days * 86400)).fetchone()
        return {"fetchedAt": row[0], "data": json.loads(row[1])} if row else None

    def summary(self):
        db = self.db
        counts = dict(db.execute("SELECT category,count(*) FROM observations GROUP BY category"))
        counts["services"] = counts.get("services", 0) + db.execute(
            """SELECT count(*) FROM observations WHERE category='system' AND instr(payload,'"StationServices":')>0""").fetchone()[0]
        count, systems, stations, bodies, last = db.execute(
            """SELECT count(*),count(DISTINCT system),count(DISTINCT market),count(DISTINCT body),max(observed)
               FROM observations""").fetchone()
        recent = db.execute("SELECT payload FROM observations ORDER BY rowid DESC LIMIT 1").fetchone()
        recent = json.loads(recent[0]) if recent else {}
        reports, fetched = db.execute("SELECT count(*),max(fetched) FROM reports").fetchone()
        sources = {label: db.execute("SELECT max(observed) FROM observations WHERE "+column+"=1").fetchone()[0]
                   for label, column in (("live", "live"), ("history", "history"))}
        return dict(count=count, counts=counts, systems=systems, stations=stations, bodies=bodies,
                    latest=last, lastEvent=recent.get("event"), lastStamp=recent.get("timestamp"),
                    sources=sources, reports=reports, fetchedAt=fetched, bytes=self.used(), limit=self.limit,
                    days=self.days, recovered=self.recovered, research=RESEARCH)

    def activity(self,value):
        category,query=activity_filter(value)
        groups=tuple(ACTIVITY_GROUPS) if category=="all" else (category,)
        categories=tuple(k for g in groups for k in ACTIVITY_GROUPS[g])
        placeholders=",".join("?" for _ in categories)
        rows,examined=[],0
        for payload,live,history in self.db.execute(
                "SELECT payload,live,history FROM observations WHERE category IN ("+placeholders+") ORDER BY received DESC,rowid DESC LIMIT 500",categories):
            examined+=1
            row=activity_summary(payload,live,history)
            if not row or row["category"] not in groups:
                continue
            searchable=" ".join(str(v) for v in (row["event"],row["label"],row["system"],*row["details"].values())).casefold()
            if not query or query in searchable:
                rows.append(row)
        rows.sort(key=lambda v:v["timestamp"],reverse=True)
        return {"rows":rows[:50],"examined":examined,"matched":len(rows),"windowLimit":500,"resultLimit":50,
                "scope":"retained_local_all_profiles","deduplicated":True}

    def export(self, scout, hud):
        """One bounded, manually requested JSON file, atomically replaced on this PC."""
        total = self.db.execute("SELECT count(*) FROM observations").fetchone()[0]
        entries, length = [], 0
        for payload, live, history in self.db.execute(
                "SELECT payload,live,history FROM observations ORDER BY observed DESC,rowid DESC LIMIT 5000"):
            entry = json.loads(payload)
            # Bulk market catalogues remain local. Keep only relevant outfitting offers.
            fields = entry["fields"]
            if entry["event"] == "Market":
                fields.pop("Items", None)
            if entry["event"] == "Outfitting" and isinstance(fields.get("Items"), list):
                fields["Items"] = [m for m in fields["Items"] if m.get("BuyMercCoinsPrice") or
                                   m.get("id") in (129055876, 129055873, 129055874)]
            entry["sources"] = [k for k, v in (("live", live), ("history", history)) if v]
            length += len(encoded(entry))
            if length > 5 * MIB:
                break
            entries.append(entry)
        result = dict(schemaVersion=1, scoutVersion=scout, hudVersion=hud,
                      createdAt=datetime.now(timezone.utc).isoformat(), observations=entries[::-1],
                      observationsOmitted=total-len(entries), unverified=RESEARCH,
                      limitations=["Reports only. No gameplay, credit or station availability inferred.",
                                   "Newest 5000 observations up to 5 MiB. Unmapped field names only.",
                                   "Market catalogues omitted. Outfitting limited to MERC offers.",
                                   "Missing data and earlier sessions may be incomplete. Review locations before sharing."])
        tmp = self.root / "evidence.tmp"
        tmp.write_text(encoded(result), encoding="utf-8")
        tmp.replace(self.root / "evidence.json")


def marker(stream, pos):
    stream.seek(max(0, pos - 256))
    return hashlib.sha256(stream.read(min(pos, 256))).hexdigest()


def replay(store, directory, full, progress, cancelled):
    """Yield between bounded transactions. Keep incomplete tails for the next pass."""
    if not directory or not Path(directory).is_dir():
        progress["state"] = "folder unavailable"
        return
    paths = sorted(p for p in Path(directory).glob("Journal*.log") if p.is_file() and not p.is_symlink())
    progress.update(total=len(paths), files=0, lines=0, skipped=0, errors=0, state="scanning")
    db = store.db
    for path in paths:
        if cancelled():
            progress["state"] = "cancelled"
            return
        try:
            ident = store.tag(str(path.resolve()))
            with path.open("rb") as stream:
                size = os.fstat(stream.fileno()).st_size
                pos, context = 0, {}
                saved = None if full else db.execute(
                    "SELECT pos,marker,context FROM checkpoints WHERE file=?", (ident,)).fetchone()
                if saved and 0 <= saved[0] <= size and marker(stream, saved[0]) == saved[1]:
                    pos, context = saved[0], json.loads(saved[2])
                stream.seek(pos)
                partial = False
                while pos < size and not partial:
                    if cancelled():
                        progress["state"] = "cancelled"
                        return
                    start = pos
                    with db:
                        for _ in range(64):
                            if pos >= size or pos - start >= 256 * 1024 or cancelled():
                                break
                            line = stream.readline(min(MAX_LINE + 1, size - pos))
                            if not line.endswith(b"\n"):
                                if len(line) <= MAX_LINE:
                                    partial = True
                                    break
                                # Skip giant records in bounded pieces, never parse a suffix.
                                while line and not line.endswith(b"\n") and not cancelled():
                                    line = stream.readline(65536)
                                if not line.endswith(b"\n"):
                                    partial = True
                                    break
                                line = b""
                            pos = stream.tell()
                            progress["lines"] += 1
                            try:
                                valid = store.record(json.loads(line), context, False)
                            except (ValueError, TypeError, RecursionError, OverflowError):
                                valid = False
                            if not valid:
                                progress["skipped"] += 1
                        if start != pos:
                            db.execute("INSERT OR REPLACE INTO checkpoints VALUES(?,?,?,?)",
                                       (ident, pos, marker(stream, pos), encoded(context)))
                    if store.used() > store.limit - 3 * MIB:
                        store.trim()
                    yield
            progress["files"] += 1
        except OSError:
            progress["errors"] += 1
        yield
    progress["state"] = "cancelled" if cancelled() else "complete" if paths else "no journals"


def supplemental(directory, entry):
    """EDMC sometimes supplies only the Market/Outfitting journal pointer."""
    event = entry.get("event")
    if (not directory or event not in ("Market", "Outfitting") or "Items" in entry or
            not entry.get("MarketID") or not entry.get("timestamp")):
        return None
    try:
        with (Path(directory) / (event + ".json")).open("rb") as stream:
            data = json.loads(stream.read(MAX_LINE + 1))
        if (isinstance(data, dict) and data.get("event") == event and
                data.get("timestamp") == entry["timestamp"] and data.get("MarketID") == entry["MarketID"]
                and isinstance(data.get("Items"), list)):
            return data
    except (OSError, ValueError, RecursionError):
        pass
    return None


class Collector:
    """A single daemon for commands, journal observations and cooperative replay."""
    def __init__(self, version, directory, enabled, days=90, size=64, root=None):
        self.root = root or Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "MongrelScout"
        self.version = version
        self.directory = directory
        self.enabled = enabled
        self.jobs = queue.Queue(maxsize=192)
        self.cancel = threading.Event()
        self.stop = threading.Event()
        self.secret = b""
        self.progress = {"state": "idle"}
        self.stats = {}
        self.error = ""
        self.dropped = 0
        self.exported = None
        self.last_live = None
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self.run, args=(days, size), name="ScoutIntelligence", daemon=True)
        self.thread.start()

    def observe(self, commander, entry, version=None):
        if not self.enabled or self.stop.is_set() or not self.thread.is_alive():
            return
        try:
            self.jobs.put_nowait(("live", (commander, dict(entry), version), None))
        except queue.Full:
            self.dropped += 1

    def status(self):
        return dict(self.stats, enabled=self.enabled, ready=self.ready.is_set() and self.thread.is_alive(),
                    scan=self.progress.copy(), dropped=self.dropped, error=self.error, exported=self.exported,
                    lastLive=self.last_live)

    def request(self, action, value=None, wait=False):
        if action == "status":
            return self.status()
        if action == "clear" or (action == "configure" and not value[0]):
            self.enabled = False
        if action in ("cancel", "clear", "configure"):
            self.cancel.set()
        if action == "cancel":
            return {}
        if self.stop.is_set() or not self.thread.is_alive():
            raise RuntimeError("storage_unavailable")
        reply = queue.Queue(1) if wait else None
        self.jobs.put_nowait((action, value, reply))
        if wait:
            return reply.get(timeout=1.5)
        return {}

    def close(self):
        self.stop.set()
        self.cancel.set()
        self.thread.join(timeout=1.5)

    def run(self, days, size):
        store = None
        try:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
            key = self.root / "intelligence.key"
            if not key.exists():
                with os.fdopen(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
                    stream.write(secrets.token_hex(32).encode())
            secret = key.read_bytes()
            if not re.fullmatch(b"[0-9a-f]{64}", secret):
                raise RuntimeError("local_key")
            self.secret = secret
            store = Store(self.root, secret, days, size)
            self.stats = store.summary()
            self.ready.set()
            self.loop(store)
        except Exception as exc:
            self.error = "Update Scout to read this newer store" if str(exc) == "newer_schema" else "Storage unavailable. Check disk space and restart EDMC."
        finally:
            self.ready.clear()
            if store:
                store.db.close()

    def loop(self, store):
        active, context, owner = None, {}, None
        dirty = False
        next_summary = next_trim = time.monotonic()
        if self.enabled:
            active = replay(store, self.directory, False, self.progress, self.cancel.is_set)
        while not self.stop.is_set() or not self.jobs.empty():
            try:
                action, value, reply = self.jobs.get(timeout=0.001 if active else 0.15)
            except queue.Empty:
                action, value, reply = "", None, None
            try:
                result = None
                if action and action not in ("live","_map_read"):
                    self.error = ""
                if action == "live" and self.enabled:
                    cmdr, row, version = value
                    if cmdr and owner and owner != cmdr:
                        context.clear()
                    if cmdr:
                        owner = cmdr
                    if version and not context.get("gameVersion"):
                        row.setdefault("gameversion", version)
                    with store.db:
                        if not store.record(row, context, True):
                            self.dropped += 1
                        else:
                            self.last_live = row["timestamp"]
                            more = supplemental(self.directory, row)
                            if more:
                                store.record(more, context, True, row["event"] + ".json")
                    dirty = True
                elif action in ("incremental", "full", "configure", "clear"):
                    if active:
                        active.close()
                        active = None
                    self.progress = {"state": "idle"}
                    if action == "configure":
                        self.enabled, days, size, self.directory = value
                        store.configure(days, size)
                        if not self.enabled:
                            context.clear()
                    if action == "clear":
                        self.enabled = False
                        context.clear()
                        self.last_live = self.exported = None
                        with store.db:
                            for table in ("observations", "reports", "checkpoints"):
                                store.db.execute("DELETE FROM " + table)
                        for filename in ("evidence.tmp", "evidence.json"):
                            (self.root / filename).unlink(missing_ok=True)
                    elif self.enabled and not self.stop.is_set():
                        self.cancel.clear()
                        active = replay(store, self.directory, action == "full", self.progress, self.cancel.is_set)
                    dirty = True
                    next_summary = 0
                elif action == "export":
                    store.export(self.version, value)
                    self.exported = time.time()
                elif action == "remember" and self.enabled:
                    with store.db:
                        store.remember(value)
                    dirty = True
                elif action == "recall" and self.enabled:
                    result = store.recall(value["address"], value["name"])
                elif action == "_map_read" and self.enabled and callable(getattr(self,"read_map_cache",None)):
                    # Internal Standalone-only display work; not a public
                    # HTTP action. SQL remains owned by this collector.
                    result = self.read_map_cache(store,value)
                elif action == "activity":
                    result = store.activity(value) if self.enabled else {"disabled": True}
                if reply:
                    reply.put_nowait(result)
                if active and not self.stop.is_set():
                    try:
                        next(active)
                    except StopIteration:
                        active = None
                        next_summary = 0
                    dirty = True
                now = time.monotonic()
                if now >= next_trim or dirty and store.used() > store.limit - 3 * MIB:
                    store.trim()
                    next_trim = now + 3600
                    dirty = True
                if dirty and now >= next_summary:
                    self.stats = store.summary()
                    dirty = False
                    next_summary = now + 4
            except Exception:
                self.error = "Local operation failed. Check disk space and retry."
                self.dropped += 1
                if active:
                    active.close()
                    self.progress["state"] = "interrupted"
                    active = None
        if active:
            active.close()
