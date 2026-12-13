"""Bounded historical inventory comparison; no I/O or mission identifiers."""
import math
import re

MAX_ROWS = 1000
MAX_COMMODITIES = 128
MAX_COUNT = 2**31-1


def quantity(value):
    return value if type(value) is int and 0 <= value <= MAX_COUNT else None


def amount(value):
    return value if type(value) in (int, float) and 0 <= value <= 1e9 and math.isfinite(value) else None


def boolean(value):
    return value if type(value) is bool else None


def commodity_key(value):
    if not isinstance(value, str) or not 0 < len(value) <= 128:
        return None
    value = value.strip()
    if value.startswith("$") and value.endswith(";"):
        value = value[1:-1]
    key = re.sub(r"[^a-z0-9]+", "", re.sub(r"_name$", "", value, flags=re.I).casefold())
    if key in {"drones", "limpet", "limpets"}:
        key = "drones"
    return key if 0 < len(key) <= 64 else None


def _aggregate(groups, expected):
    if quantity(expected) is None:
        return None
    totals = {}
    for rows, key_field in groups:
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            return None
        for row in rows:
            if not isinstance(row, dict):
                return None
            key, value = commodity_key(row.get(key_field)), quantity(row.get("count"))
            if key is None or value is None:
                return None
            if value:
                totals[key] = totals.get(key, 0) + value
            if len(totals) > MAX_COMMODITIES:
                return None
    if sum(totals.values()) != expected:
        return None
    return dict(sorted(totals.items()))


def standalone_totals(cargo):
    if not isinstance(cargo, dict):
        return None
    return _aggregate([(cargo.get("items"), "name")], cargo.get("count"))


def production_totals(cargo):
    if not isinstance(cargo, dict) or cargo.get("vessel") != "Ship":
        return None
    limpets = quantity(cargo.get("limpets"))
    if limpets is None:
        return None
    return _aggregate([(cargo.get("items"), "key"), (cargo.get("stolenItems"), "key"),
                       ([{"key":"drones","count":limpets}], "key")], cargo.get("used"))


def validated_totals(totals, expected):
    if not isinstance(totals, dict) or len(totals) > MAX_COMMODITIES:
        return None
    if any(not key or commodity_key(key) != key or quantity(n) is None or n == 0
           for key, n in totals.items()):
        return None
    if quantity(expected) is None or sum(totals.values()) != expected:
        return None
    return dict(sorted(totals.items()))


def free_space(capacity, used):
    cap, used = quantity(capacity), quantity(used)
    return cap-used if cap is not None and used is not None and used <= cap else None
