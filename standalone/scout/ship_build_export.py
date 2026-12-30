"""Make a local planner import from the fitted modules of one verified ship.

No browser, network, persistent copy, commander metadata or clipboard access.
Only the native UI copies the selected format in response to an explicit click.
"""
import base64
import gzip
import json
import math
import re
from urllib.parse import quote


DESTINATIONS = {"edsy": "https://edsy.org/#/I=", "coriolis": "https://coriolis.io/import?data="}
FORMATS = (*DESTINATIONS, "json")
MAX_JSON = 256 * 1024
MAX_LINK = 16 * 1024
CORE_SLOTS = {"armour", "powerplant", "mainengines", "frameshiftdrive",
              "lifesupport", "powerdistributor", "radar", "fueltank"}
SYMBOL = re.compile(r"[a-zA-Z0-9_$;.-]{1,128}")


def _symbol(value):
    if not isinstance(value, str) or not SYMBOL.fullmatch(value):
        raise ValueError("Invalid loadout identifier")
    return value


def _integer(value):
    if type(value) is not int or not 0 <= value < 2**53:
        raise ValueError("Invalid loadout integer")
    return value


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Invalid loadout value")
    return value


def _engineering(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid engineering data")
    out = {"BlueprintName": _symbol(data.get("BlueprintName")), "Level": _integer(data.get("Level"))}
    for field in ("EngineerID", "BlueprintID"):
        if field in data:
            out[field] = _integer(data[field])
    if "Quality" in data:
        out["Quality"] = _number(data["Quality"])
    if data.get("ExperimentalEffect"):
        out["ExperimentalEffect"] = _symbol(data["ExperimentalEffect"])
    if "Modifiers" in data:
        modifiers = data["Modifiers"]
        if not isinstance(modifiers, list) or len(modifiers) > 128:
            raise ValueError("Invalid module modifiers")
        out["Modifiers"] = []
        for source in modifiers:
            if not isinstance(source, dict):
                raise ValueError("Invalid modifier")
            mod = {"Label": _symbol(source.get("Label"))}
            for field in ("Value", "OriginalValue"):
                if field in source:
                    mod[field] = _number(source[field])
            if type(source.get("LessIsGood")) is bool:
                mod["LessIsGood"] = source["LessIsGood"]
            if source.get("ValueStr"):
                mod["ValueStr"] = _symbol(source["ValueStr"])
            out["Modifiers"].append(mod)
    return out


def fitted_json(event):
    """Called only after ship identity, time and slot uniqueness are verified."""
    hull = _symbol(event["Ship"])
    if hull.casefold() in ("mev_rhino", "testbuggy", "combat_multicrew_srv_01",
                           "combat_srv", "srv") or "fighter" in hull.casefold():
        raise ValueError("Mothership required")
    modules = []
    for source in event["Modules"]:
        slot = _symbol(source["Slot"])
        if slot.casefold().startswith(("decal", "paintjob", "shipkit", "bobble", "stringlights",
                                      "weaponcustomisation", "enginecustomisation", "shipname", "shipid")):
            continue
        row = {"Slot": slot, "Item": _symbol(source["Item"])}
        if type(source.get("On")) is not bool or _integer(source.get("Priority")) > 4:
            raise ValueError("Incomplete power settings")
        row.update(On=source["On"], Priority=source["Priority"])
        if source.get("Engineering") is not None:
            row["Engineering"] = _engineering(source["Engineering"])
        modules.append(row)
    if len(modules) > 96 or not CORE_SLOTS.issubset({m["Slot"].casefold() for m in modules}):
        raise ValueError("Incomplete ship loadout")
    text = json.dumps({"event": "Loadout", "Ship": hull, "Modules": modules},
                      separators=(",", ":"), allow_nan=False)
    if len(text) > MAX_JSON:
        raise ValueError("Oversized ship loadout")
    return text


def planner_text(data, target):
    if target == "json":
        return data
    if target not in DESTINATIONS:
        raise ValueError("Unknown planner")
    encoded = base64.urlsafe_b64encode(gzip.compress(data.encode("ascii"), mtime=0))
    url = DESTINATIONS[target] + quote(encoded)
    if len(url) > MAX_LINK:
        raise ValueError("Link too long")
    return url
