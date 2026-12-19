"""Conservative historical ship/inventory projections from journal observations."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import json
import math
import os
from pathlib import Path
from ship_model import _extract_jump_model, _fuel_scoop_installed

MAX_SIDECAR = 256 * 1024
MAX_ROWS = 1000


def stamp(value):
    if not isinstance(value, str) or len(value) > 64:
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return result if result.tzinfo is not None else None
    except ValueError:
        return None


def count(value):
    return value if type(value) is int and 0 <= value <= 2**63-1 else None


def amount(value):
    return value if type(value) in (int, float) and 0 <= value <= 1e9 and math.isfinite(value) else None


def name(value):
    return value if isinstance(value, str) and 0 < len(value) <= 256 else None


def rows(value, *, cargo=False):
    if not isinstance(value, list) or len(value) > MAX_ROWS:
        return None
    result = []
    for row in value:
        if not isinstance(row, dict):
            return None
        item, quantity = name(row.get("Name")), count(row.get("Count"))
        if item is None or quantity is None:
            return None
        normalized = {"name": item, "count": quantity}
        if cargo:
            for source, dest in (("MissionID", "missionId"), ("Stolen", "stolen")):
                if source in row:
                    val = count(row[source])
                    if val is None or (source == "Stolen" and val > quantity):
                        return None
                    normalized[dest] = val
        result.append(normalized)
    return result


def cargo_projection(event, *, source):
    inventory = rows(event.get("Inventory"), cargo=True)
    total = count(event.get("Count"))
    if inventory is None or total is None or sum(r["count"] for r in inventory) != total:
        return None
    return {"source": source, "timestamp": event["timestamp"], "count": total, "items": inventory}


def read_cargo(directory: Path, reference: dict):
    """Match a Cargo event, or a fresh manifest after a known cargo mutation."""
    try:
        with (directory / "Cargo.json").open("rb") as stream:
            before = os.fstat(stream.fileno())
            raw = stream.read(MAX_SIDECAR + 1)
            after = os.fstat(stream.fileno())
        if len(raw) > MAX_SIDECAR or len(raw) != after.st_size:
            return None
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            return None
        event = json.loads(raw)
        if not isinstance(event, dict) or event.get("event") != "Cargo" or event.get("Vessel") != "Ship":
            return None
        observed, expected=stamp(event.get("timestamp")),stamp(reference["timestamp"])
        if observed is None or expected is None:
            return None
        projection=cargo_projection(event, source="matchedCargoSidecar")
        if projection is None:
            return None
        if reference.get("mutation"):
            prior=reference.get("prior")
            # Same-second observations are common. Require changed manifest
            # content when timestamps cannot establish ordering.
            if observed<expected or (observed==expected and (
                    prior is None or projection["items"]==prior["items"])):
                return None
            if prior and observed<stamp(prior["timestamp"]):
                return None
        elif observed!=expected or count(event.get("Count"))!=reference["count"]:
            return None
        return projection
    except (OSError, ValueError, UnicodeError, RecursionError):
        return None


@dataclass
class ShipInventory:
    ship_id: int | None = None
    ship_type: str | None = None
    ship: dict | None = None
    cargo: dict | None = None
    materials: dict | None = None
    cargo_reference: dict | None = field(default=None, repr=False)

    def clear_cargo(self):
        self.cargo = None
        self.cargo_reference = None

    def observe(self, event: dict, commander: str):
        kind = event.get("event")
        if kind == "LoadGame":
            self.ship_id = None
            self.ship_type = None
            self.ship = None
            self.materials = None
            self.clear_cargo()
        if not commander or stamp(event.get("timestamp")) is None:
            return
        timestamp = event["timestamp"]
        if kind in {"LoadGame", "Loadout"}:
            ship_id = count(event.get("ShipID"))
            ship_type = name(event.get("Ship"))
            if ship_id is None or ship_type is None:
                self.ship_id = None
                self.ship_type = None
                self.ship = None
                self.clear_cargo()
                return
            if (ship_id, ship_type.casefold()) != (self.ship_id, (self.ship_type or "").casefold()):
                self.clear_cargo()
            self.ship_id, self.ship_type = ship_id, ship_type
            observed = {"source": kind, "timestamp": timestamp, "shipId": ship_id, "type": ship_type}
            for key in ("ShipName", "ShipIdent"):
                value = name(event.get(key))
                if value is not None:
                    observed[key] = value
            for key in ("CargoCapacity",):
                value = count(event.get(key))
                if value is not None:
                    observed[key] = value
            for key in ("MaxJumpRange", "UnladenMass", "FuelLevel"):
                value = amount(event.get(key))
                if value is not None:
                    observed[key] = value
            capacity = event.get("FuelCapacity")
            if isinstance(capacity, dict):
                observed["FuelCapacity"] = {key: val for key in ("Main", "Reserve")
                                            if (val := amount(capacity.get(key))) is not None}
            elif (value := amount(capacity)) is not None:
                observed["FuelCapacity"] = {"Main": value}
            if kind == "Loadout" and isinstance(event.get("Modules"), list):
                try:
                    model = _extract_jump_model(event)
                    if model is not None:
                        observed["jumpModel"] = model
                    observed["fuelScoopInstalled"] = _fuel_scoop_installed(event)
                except (ValueError, TypeError, OverflowError, ArithmeticError):
                    pass  # A malformed loadout must not prevent journal recovery.
            self.ship = observed
        elif kind in {"ShipyardSwap", "ShipyardBuy", "ShipyardNew", "Died"}:
            self.ship_id = None
            self.ship_type = None
            self.ship = None
            self.clear_cargo()
        elif kind == "Cargo" and event.get("Vessel") == "Ship":
            prior=self.cargo or (self.cargo_reference or {}).get("prior")
            self.clear_cargo()
            if self.ship_id is None:
                return
            total = count(event.get("Count"))
            if total is None:
                return
            if "Inventory" in event:
                self.cargo = cargo_projection(event, source="journal")
            else:
                self.cargo_reference = {"timestamp": timestamp, "count": total, "prior": prior}
        elif kind in {"MarketBuy", "MarketSell", "CollectCargo", "EjectCargo", "CargoTransfer",
                      "MiningRefined", "CargoDepot", "ColonisationContribution", "MissionCompleted",
                      "MissionAbandoned", "MissionFailed", "SearchAndRescue", "PowerplayCollect",
                      "PowerplayDeliver", "LaunchSRV", "DockSRV", "Disembark", "Embark",
                      "DatalinkVoucher", "EngineerContribution"}:
            # Never infer a quantity delta. A later verified Ship Cargo.json
            # can recover even if the game doesn't append another Cargo event.
            prior=self.cargo or (self.cargo_reference or {}).get("prior")
            self.clear_cargo()
            if self.ship_id is not None and kind not in {
                    "LaunchSRV","DockSRV","Disembark","Embark"}:
                self.cargo_reference={"timestamp":timestamp,"mutation":True,"prior":prior}
        elif kind == "Materials":
            categories = {key: rows(event.get(key)) for key in ("Raw", "Manufactured", "Encoded")}
            self.materials = ({"source": "journal", "timestamp": timestamp, **categories}
                              if all(value is not None for value in categories.values()) else None)
        if kind in {"MaterialCollected", "MaterialDiscarded", "MaterialTrade", "Synthesis",
                    "EngineerCraft", "EngineerContribution", "TechnologyBroker", "MissionCompleted",
                    "ScientificResearch", "Died"}:
            self.materials = None
        if kind == "Shutdown":
            self.clear_cargo()

    def resolve(self, directory: Path):
        if self.cargo_reference is not None:
            self.cargo = read_cargo(directory, self.cargo_reference)
            if self.cargo is not None:
                self.cargo_reference = None

    def snapshot(self):
        return {"historicalOnly": True, "ship": self.ship, "cargo": self.cargo,
                "materials": self.materials, "cargoAwaitingSidecar": self.cargo_reference is not None}
