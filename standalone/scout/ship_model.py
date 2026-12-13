"""Host-neutral FSD model candidate, copied verbatim from the current Scout adapter.

Parity is checked by AST against load.py until the production adapter is migrated.
No EDMC lifecycle, network, or state dependencies.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, MutableMapping, Optional

FSD_GRADE_BY_CLASS = {1: "E", 2: "D", 3: "C", 4: "B", 5: "A"}
FSD_POWER_CONSTANT = {2: 2.00, 3: 2.15, 4: 2.30, 5: 2.45, 6: 2.60, 7: 2.75, 8: 2.90}
FSD_RATING_CONSTANT = {
    "standard": {"E": 11.0, "D": 10.0, "C": 8.0, "B": 10.0, "A": 12.0},
    "sco": {"E": 8.0, "D": 12.0, "C": 12.0, "B": 12.0, "A": 13.0},
    "mkii": {"A": 11.0},
}
FSD_MAX_FUEL = {
    "standard": {
        "2E": 0.60, "2D": 0.60, "2C": 0.60, "2B": 0.80, "2A": 0.90,
        "3E": 1.20, "3D": 1.20, "3C": 1.20, "3B": 1.50, "3A": 1.80,
        "4E": 2.00, "4D": 2.00, "4C": 2.00, "4B": 2.50, "4A": 3.00,
        "5E": 3.30, "5D": 3.30, "5C": 3.30, "5B": 4.10, "5A": 5.00,
        "6E": 5.30, "6D": 5.30, "6C": 5.30, "6B": 6.60, "6A": 8.00,
        "7E": 8.50, "7D": 8.50, "7C": 8.50, "7B": 10.60, "7A": 12.80,
        "8E": 13.60, "8D": 13.60, "8C": 13.60, "8B": 17.00, "8A": 20.40,
    },
    "sco": {
        "2E": 0.60, "2D": 0.90, "2C": 0.90, "2B": 0.90, "2A": 1.00,
        "3E": 1.20, "3D": 1.80, "3C": 1.80, "3B": 1.80, "3A": 1.90,
        "4E": 2.00, "4D": 3.00, "4C": 3.00, "4B": 3.00, "4A": 3.20,
        "5E": 3.30, "5D": 5.00, "5C": 5.00, "5B": 5.00, "5A": 5.20,
        "6E": 5.30, "6D": 8.00, "6C": 8.00, "6B": 8.00, "6A": 8.30,
        "7E": 8.50, "7D": 12.80, "7C": 12.80, "7B": 12.80, "7A": 13.10,
        "8E": 13.80, "8D": 20.40, "8C": 20.40, "8B": 20.40, "8A": 20.70,
    },
    "mkii": {"8A": 6.80},
}
FSD_OPTIMAL_MASS = {
    "standard": {
        "2E": 48.0, "2D": 54.0, "2C": 60.0, "2B": 75.0, "2A": 90.0,
        "3E": 80.0, "3D": 90.0, "3C": 100.0, "3B": 125.0, "3A": 150.0,
        "4E": 280.0, "4D": 315.0, "4C": 350.0, "4B": 438.0, "4A": 525.0,
        "5E": 560.0, "5D": 630.0, "5C": 700.0, "5B": 875.0, "5A": 1050.0,
        "6E": 960.0, "6D": 1080.0, "6C": 1200.0, "6B": 1500.0, "6A": 1800.0,
        "7E": 1440.0, "7D": 1620.0, "7C": 1800.0, "7B": 2250.0, "7A": 2700.0,
        "8E": 2800.0, "8D": 4200.0, "8C": 4200.0, "8B": 4200.0, "8A": 4670.0,
    },
    "sco": {
        "2E": 60.0, "2D": 90.0, "2C": 90.0, "2B": 90.0, "2A": 100.0,
        "3E": 100.0, "3D": 150.0, "3C": 150.0, "3B": 150.0, "3A": 167.0,
        "4E": 350.0, "4D": 525.0, "4C": 525.0, "4B": 525.0, "4A": 585.0,
        "5E": 700.0, "5D": 1050.0, "5C": 1050.0, "5B": 1050.0, "5A": 1175.0,
        "6E": 1200.0, "6D": 1800.0, "6C": 1800.0, "6B": 1800.0, "6A": 2000.0,
        "7E": 1800.0, "7D": 2700.0, "7C": 2700.0, "7B": 2700.0, "7A": 3000.0,
        "8E": 1800.0, "8D": 2700.0, "8C": 2700.0, "8B": 2700.0, "8A": 3000.0,
    },
    "mkii": {"8A": 4670.0},
}
GUARDIAN_FSD_BOOST = {1: 4.00, 2: 6.00, 3: 7.75, 4: 9.25, 5: 10.50}


def _optional_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if result == result and result not in (float("inf"), float("-inf")) else None


def _fsd_module_key(item: str) -> tuple[str, int, str] | None:
    text = str(item or "").strip().casefold()
    match = re.search(r"size(\d+)_class(\d+)", text)
    if not match:
        return None
    size = int(match.group(1))
    grade = FSD_GRADE_BY_CLASS.get(int(match.group(2)))
    if not grade:
        return None
    if "overchargebooster_mkii" in text:
        kind = "mkii"
    elif "hyperdrive_overcharge" in text:
        kind = "sco"
    elif "hyperdrive" in text:
        kind = "standard"
    else:
        return None
    return kind, size, grade


def _engineering_value(module: Mapping[str, Any], label: str) -> Optional[float]:
    engineering = module.get("Engineering")
    modifiers = engineering.get("Modifiers") if isinstance(engineering, Mapping) else None
    if not isinstance(modifiers, list):
        return None
    wanted = label.casefold()
    for modifier in modifiers:
        if not isinstance(modifier, Mapping):
            continue
        if str(modifier.get("Label") or "").strip().casefold() != wanted:
            continue
        return _optional_float(modifier.get("Value"))
    return None


def _fuel_scoop_installed(entry: Mapping[str, Any]) -> Optional[bool]:
    modules = entry.get("Modules")
    if isinstance(modules, Mapping):
        modules = list(modules.values())
    if not isinstance(modules, list):
        return None
    return any(isinstance(m, Mapping) and "fuelscoop" in str(m.get("Item") or "").casefold()
               for m in modules)


def _extract_jump_model(entry: Mapping[str, Any]) -> Optional[dict[str, Any]]:
    modules_raw = entry.get("Modules")
    if isinstance(modules_raw, Mapping):
        modules = list(modules_raw.values())
    elif isinstance(modules_raw, list):
        modules = modules_raw
    else:
        return None
    fsd_module: Optional[Mapping[str, Any]] = None
    guardian_boost = 0.0
    for module in modules:
        if not isinstance(module, Mapping):
            continue
        item = str(module.get("Item") or "").strip()
        slot = str(module.get("Slot") or "").strip().casefold()
        if fsd_module is None and (slot == "frameshiftdrive" or "hyperdrive" in item.casefold()):
            fsd_module = module
        if "guardianfsdbooster" in item.casefold():
            size_match = re.search(r"size(\d+)", item.casefold())
            if size_match:
                guardian_boost = max(guardian_boost, GUARDIAN_FSD_BOOST.get(int(size_match.group(1)), 0.0))
    if fsd_module is None:
        return None
    item = str(fsd_module.get("Item") or "").strip()
    parsed = _fsd_module_key(item)
    if not parsed:
        return None
    kind, size, grade = parsed
    key = f"{size}{grade}"
    optimal_mass = _engineering_value(fsd_module, "FSDOptimalMass")
    if optimal_mass is None:
        optimal_mass = FSD_OPTIMAL_MASS.get(kind, {}).get(key)
    max_fuel = _engineering_value(fsd_module, "MaxFuelPerJump")
    if max_fuel is None:
        max_fuel = FSD_MAX_FUEL.get(kind, {}).get(key)
    rating_constant = FSD_RATING_CONSTANT.get(kind, {}).get(grade)
    power_constant = 2.5025 if kind == "mkii" and size == 8 else FSD_POWER_CONSTANT.get(size)
    values = (optimal_mass, max_fuel, rating_constant, power_constant)
    if any(value is None or float(value) <= 0 for value in values):
        return None
    return {
        "item": item,
        "kind": kind,
        "class": size,
        "rating": grade,
        "optimalMass": float(optimal_mass),
        "maxFuelPerJump": float(max_fuel),
        "ratingConstant": float(rating_constant),
        "powerConstant": float(power_constant),
        "guardianBoost": float(guardian_boost),
    }


def _update_current_jump_range_locked(ship: MutableMapping[str, Any], status: Mapping[str, Any]) -> None:
    ship["currentJumpRange"] = None
    ship["currentMass"] = None
    ship["jumpFuelUsed"] = None
    model = ship.get("jumpModel")
    if not isinstance(model, Mapping):
        return
    unladen = _optional_float(ship.get("unladenMass"))
    fuel_main = _optional_float(status.get("fuelMain"))
    fuel_reserve = _optional_float(status.get("fuelReserve"))
    cargo = _optional_float(status.get("cargo"))
    optimal_mass = _optional_float(model.get("optimalMass"))
    max_fuel = _optional_float(model.get("maxFuelPerJump"))
    rating_constant = _optional_float(model.get("ratingConstant"))
    power_constant = _optional_float(model.get("powerConstant"))
    guardian_boost = _optional_float(model.get("guardianBoost")) or 0.0
    if None in (unladen, fuel_main, cargo, optimal_mass, max_fuel, rating_constant, power_constant):
        return
    current_fuel = max(0.0, float(fuel_main)) + max(0.0, float(fuel_reserve or 0.0))
    current_mass = float(unladen) + max(0.0, float(cargo)) + current_fuel
    if current_mass <= 0:
        return
    fuel_used = min(current_fuel, max(0.0, float(max_fuel)))
    ship["currentMass"] = round(current_mass, 6)
    ship["jumpFuelUsed"] = round(fuel_used, 6)
    ship["currentFuel"] = round(current_fuel, 6)
    ship["jumpRangeMethod"] = "elite_fsd_formula"
    if fuel_used <= 0:
        ship["currentJumpRange"] = 0.0
        return
    try:
        base_range = float(optimal_mass) / current_mass * ((fuel_used * 1000.0 / float(rating_constant)) ** (1.0 / float(power_constant)))
        ship["currentJumpRange"] = round(max(0.0, base_range + guardian_boost), 6)
    except (ArithmeticError, OverflowError, ValueError):
        ship["currentJumpRange"] = None


