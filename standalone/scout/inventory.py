"""Conservative historical ship/inventory projections from journal observations."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import json
import math
import os
from pathlib import Path
from ship_model import _extract_jump_model, _fuel_scoop_installed
from engineer_progress import EngineerProgress
from ship_engineering import CurrentShipEngineering
from personal_equipment import PersonalEquipment
from material_inventory import MaterialInventory
from odyssey_inventory import OdysseyInventory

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
    material_tracker: MaterialInventory = field(default_factory=MaterialInventory, repr=False)
    odyssey_tracker: OdysseyInventory = field(default_factory=OdysseyInventory, repr=False)
    engineer_tracker: EngineerProgress = field(default_factory=EngineerProgress, repr=False)
    personal_equipment: PersonalEquipment = field(default_factory=PersonalEquipment, repr=False)
    ship_engineering: CurrentShipEngineering = field(default_factory=CurrentShipEngineering, repr=False)
    # Presentation-only mothership hold; never substitutes for self.cargo.
    display_cargo: dict | None = field(default=None, repr=False)
    display_main: dict | None = field(default=None, repr=False)
    display_ship_id: int | None = None
    in_srv: bool = False
    # Separate, replayable presentation evidence for direct Rhino logins.
    # Do not use the SRV ID as the mothership or seed authoritative inventory.
    rhino_display: dict | None = field(default=None, repr=False)
    display_invalidated_at: str | None = None

    def clear_cargo(self):
        self.cargo = None
        self.cargo_reference = None

    def observe(self, event: dict, commander: str):
        self.material_tracker.observe(event,commander)
        self.odyssey_tracker.observe(event,commander)
        self.engineer_tracker.observe(event,commander)
        self.ship_engineering.observe(event,commander)
        self.personal_equipment.observe(event,commander)
        self._observe_authoritative(event,commander)
        self._observe_display(event,commander)
        self._observe_rhino_display(event,commander)

    def _observe_rhino_display(self,event,commander):
        from inventory_comparison import commodity_key,quantity,MAX_COMMODITIES
        kind=event.get("event");at=event.get("timestamp");when=stamp(at)
        if not commander or when is None:
            return
        if kind in ("ShipyardSwap","ShipyardBuy","ShipyardNew","Died","SRVDestroyed",
                    "ModuleBuy","ModuleSell","ModuleSwap","ModuleStore","ModuleRetrieve","MassModuleStore"):
            self.display_invalidated_at=at
            self.rhino_display=None
            return
        if kind=="LoadGame":
            self.rhino_display=None
            ident=quantity(event.get("ShipID"))
            if ident and str(event.get("Ship","")).casefold()=="mev_rhino":
                self.rhino_display={"loadedAt":at,"vehicleId":ident,"lastAt":at,
                                    "valid":True,"base":None,"delta":{}}
            return
        if kind=="Loadout" and self.ship_id is not None and self.ship_type and self.ship_type.casefold()!="mev_rhino":
            # A newly observed actual ship supersedes an earlier switch fence,
            # including a same-second loadout following a module change.
            self.display_invalidated_at=None
        view=self.rhino_display
        if view is None:return
        if kind=="Loadout" and (str(event.get("Ship","")).casefold()!="mev_rhino"
                or event.get("ShipID")!=view["vehicleId"]):
            self.rhino_display=None
            return
        if when<stamp(view["lastAt"]):
            view["valid"]=False
            return
        if kind=="Cargo" and event.get("Vessel")=="Ship":
            # Count alone supersedes the old total; a matched manifest can
            # subsequently restore its commodity breakdown.
            used=quantity(event.get("Count"))
            if used is None:
                view["valid"]=False
            elif self.cargo is not None:
                self._rhino_manifest(self.cargo)
            else:
                view.update(base={"timestamp":at,"used":used,"items":{} if used==0 else None,
                                  "partial":False},delta={},valid=True,lastAt=at)
        elif kind=="CargoTransfer":
            transfers=event.get("Transfers")
            if not view["valid"]:return
            if not isinstance(transfers,list) or not 0<len(transfers)<=MAX_ROWS:
                view["valid"]=False;return
            delta=dict(view["delta"])
            for move in transfers:
                if not isinstance(move,dict):
                    view["valid"]=False;return
                key=commodity_key(move.get("Type"));n=quantity(move.get("Count"))
                direction=str(move.get("Direction","")).casefold()
                if not key or n is None or not 0<n<=25000 or direction not in ("toship","tosrv"):
                    view["valid"]=False;return
                total=delta.get(key,0)+(n if direction=="toship" else -n)
                if abs(total)>2**31-1:
                    view["valid"]=False;return
                if total:delta[key]=total
                else:delta.pop(key,None)
                if len(delta)>MAX_COMMODITIES:
                    view["valid"]=False;return
            view.update(delta=delta,lastAt=at)
        elif kind in ("MarketBuy","MarketSell","CargoDepot","ColonisationContribution","MissionCompleted",
                      "MissionAbandoned","MissionFailed","SearchAndRescue","PowerplayCollect",
                      "PowerplayDeliver","EngineerContribution"):
            # An unclassified hold mutation is not a quantity observation.
            view.update(valid=False,lastAt=at)

    def _rhino_manifest(self,cargo):
        from inventory_comparison import standalone_totals
        view=self.rhino_display
        if view is None:return
        when=stamp(cargo.get("timestamp"))
        if when is None or when<stamp(view["lastAt"]):return
        totals=standalone_totals(cargo)
        if totals is not None:
            view.update(base={"timestamp":cargo["timestamp"],"used":cargo["count"],
                              "items":totals,"partial":False},delta={},valid=True,lastAt=cargo["timestamp"])

    def _observe_display(self,event,commander):
        from inventory_comparison import commodity_key
        kind=event.get("event")
        timestamp=event.get("timestamp")
        if (kind in ("LoadGame","ShipyardSwap","ShipyardBuy","ShipyardNew","Died","Shutdown")
                or self.ship_id!=self.display_ship_id or not commander):
            self.display_cargo=self.display_main=None
            self.display_ship_id=self.ship_id
            self.in_srv=False
        if not commander or self.ship_id is None or stamp(timestamp) is None:
            return
        if kind=="LaunchSRV":
            self.in_srv=event.get("PlayerControlled") is not False
        elif kind=="DockSRV":
            self.in_srv=False
        elif kind=="Embark" and event.get("SRV") is not None:
            self.in_srv=event.get("SRV") is True
        elif kind=="Cargo" and event.get("Vessel")=="Ship":
            if self.cargo is not None:
                self.remember_manifest(self.cargo)
            elif count(event.get("Count"))==0:
                self.display_cargo={"timestamp":timestamp,"items":{},"partial":False}
            else:
                self.display_cargo=None
        elif kind=="CargoTransfer" and self.in_srv:
            movements=event.get("Transfers")
            if not isinstance(movements,list) or not movements or len(movements)>MAX_ROWS:
                self.display_cargo=None
                return
            prior=self.display_cargo or {"items":{},"partial":True}
            totals=dict(prior["items"])
            partial=prior["partial"]
            for move in movements:
                if not isinstance(move,dict):
                    self.display_cargo=None
                    return
                key=commodity_key(move.get("Type"))
                number=count(move.get("Count"))
                direction=str(move.get("Direction","")).casefold()
                if not key or number is None or not 0<number<=25000 or direction not in ("toship","tosrv"):
                    self.display_cargo=None
                    return
                total=totals.get(key,0)+(number if direction=="toship" else -number)
                if total<0:
                    partial=True
                if total>0: totals[key]=total
                else: totals.pop(key,None)
            capacity=count((self.ship or {}).get("CargoCapacity"))
            if capacity is not None and sum(totals.values())>capacity:
                self.display_cargo=None
                return
            self.display_cargo={"timestamp":timestamp,"items":totals,"partial":partial}
        elif kind in {"MarketBuy","MarketSell","CollectCargo","EjectCargo","CargoTransfer",
                     "MiningRefined","CargoDepot","ColonisationContribution","MissionCompleted",
                     "MissionAbandoned","MissionFailed","SearchAndRescue","PowerplayCollect",
                     "PowerplayDeliver","DatalinkVoucher","EngineerContribution"}:
            if not (self.in_srv and kind in ("MiningRefined","CollectCargo","EjectCargo")):
                self.display_cargo=None

    def remember_manifest(self,cargo):
        from inventory_comparison import commodity_key
        totals={}
        for row in cargo["items"]:
            key=commodity_key(row["name"])
            if not key:
                self.display_cargo=None
                return
            totals[key]=totals.get(key,0)+row["count"]
        self.display_cargo={"timestamp":cargo["timestamp"],"items":totals,"partial":False}

    def observe_dashboard(self,dashboard,hud):
        from fuel_estimate import main_ship
        from datetime import timezone
        when=stamp(dashboard.get("timestamp"))
        ship_time=stamp((self.ship or {}).get("timestamp"))
        loaded=stamp(hud.get("loadAt"))
        invalidated=stamp(hud.get("dashboardInvalidatedAt"))
        if (dashboard.get("status")!="observed" or self.in_srv or self.ship_id is None
                or None in (when,ship_time,loaded,invalidated)
                or not max(ship_time,loaded,invalidated)<=when<=datetime.now(timezone.utc)
                or not main_ship(dashboard.get("Flags"),dashboard.get("Flags2",0))):
            return
        self.display_main=dict(dashboard)
        # An observed empty ship is a complete baseline even without Cargo.json.
        if dashboard.get("cargo")==0 and (self.display_cargo is None
                or stamp(self.display_cargo["timestamp"])<=when):
            self.display_cargo={"timestamp":dashboard["timestamp"],"items":{},"partial":False}

    def _observe_authoritative(self, event: dict, commander: str):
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
            # Loadout reveals the equipment family, not the actual stowed SRV.
            # Only the observed large vehicle hangar supports Rhino standby.
            if kind == "Loadout":
                modules = event.get("Modules")
                if (isinstance(modules,list) and modules and all(
                        isinstance(m,dict) and isinstance(m.get("Item"),str) and m["Item"].strip()
                        for m in modules)):
                    items = [m["Item"].casefold().strip("$;") for m in modules]
                    observed["surfaceMiningEquipment"] = (
                        "large_hangar" if any(i.startswith("int_mkiilargebuggybay_") for i in items)
                        else "other_hangar" if any("buggybay" in i for i in items)
                        else "no_hangar")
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
        if self.ship is not None:
            if kind == "LaunchSRV" and event.get("PlayerControlled") is True and str(event.get("SRVType") or "").casefold() == "mev_rhino":
                self.ship["surfaceMiningEquipment"] = "rhino_observed"
            elif kind in {"ModuleBuy","ModuleSell","ModuleSwap","ModuleStore","ModuleRetrieve","MassModuleStore",
                          "SellSRV","BuySRV","SRVDestroyed","Shutdown"}:
                self.ship.pop("surfaceMiningEquipment",None)
        if kind in {"MaterialCollected", "MaterialDiscarded", "MaterialTrade", "Synthesis",
                    "EngineerCraft", "EngineerContribution", "TechnologyBroker", "MissionCompleted",
                    "ScientificResearch", "Died"}:
            self.materials = None
        if kind == "Shutdown":
            self.clear_cargo()

    def resolve(self, directory: Path):
        self.odyssey_tracker.resolve(directory)
        if self.cargo_reference is not None:
            self.cargo = read_cargo(directory, self.cargo_reference)
            if self.cargo is not None:
                self.cargo_reference = None
                self.remember_manifest(self.cargo)
                self._rhino_manifest(self.cargo)

    def snapshot(self):
        return {"historicalOnly": True, "ship": self.ship, "cargo": self.cargo,
                "materials": self.materials, "cargoAwaitingSidecar": self.cargo_reference is not None,
                "mothershipCargo": self.display_cargo if self.in_srv else None,
                "mothershipDashboard":self.display_main if self.in_srv else None,
                "mainShipDashboard":self.display_main if not self.in_srv else None,
                "inSrv":self.in_srv,
                "rhinoDisplay":self.rhino_display,
                "displayInvalidatedAt":self.display_invalidated_at}
