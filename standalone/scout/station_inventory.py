"""Local station ship and module listings. The journal is the only stock source."""
import csv
from dataclasses import dataclass
from functools import lru_cache
import io
import json
from pathlib import Path
import re
import sys

from eddn_reporting import symbol
from market_export import _csv_text, _int, _label, _unique, read_panel


SERVICES = {
    "Shipyard": ("PriceList", "ShipType", "ShipPrice", "ships"),
    "Outfitting": ("Items", "Name", "BuyPrice", "modules"),
}
MAX_CATALOGUE = 128 * 1024
MAX_ITEMS = 4096


@lru_cache(maxsize=1)
def catalogue():
    """Read the same static identity catalogue used by the website.

    Only the JSON literal objects are parsed. Missing names never prevent
    inspection of a verified listing, and catalogue entries cannot add stock.
    """
    root = (Path(sys._MEIPASS) if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[2] / "js")
    try:
        with (root / "station-stock-catalogue.js").open("rb") as source:
            raw = source.read(MAX_CATALOGUE + 1)
        if len(raw) > MAX_CATALOGUE:
            raise ValueError("Catalogue too large")
        text = raw.decode("utf-8")
        result = {}
        for group in ("ships", "modules"):
            match = re.search(r"^export const " + group + r"=Object\.freeze\((\{.*?^\})\);",
                              text, re.M | re.S)
            if match is None:
                raise ValueError("Catalogue unavailable")
            names = json.loads(match.group(1), object_pairs_hook=_unique)
            if not isinstance(names, dict):
                raise ValueError("Invalid catalogue")
            result[group] = {key: _label(value) for key, value in names.items() if symbol(key) == key}
        return result
    except (OSError, ValueError, RecursionError, OverflowError):
        return {group: {} for group in ("ships", "modules")}


@dataclass(frozen=True)
class Listing:
    symbol: str
    label: str
    price: int | None
    item_id: int | None


def read_inventory(directory, reference, kind):
    if kind not in SERVICES:
        raise ValueError("Unsupported station inventory")
    data = read_panel(directory, reference, kind)
    list_key, symbol_key, price_key, group = SERVICES[kind]
    items = data.get(list_key)
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise ValueError("Missing or oversized inventory")
    names = catalogue()[group]
    result, identities, ids = [], set(), set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid inventory row")
        key = symbol(item.get(symbol_key))
        if not key:
            raise ValueError("Invalid item identity")
        item_id = item.get("id", item.get("ID"))
        if item_id is not None:
            _int(item_id)
        identity = key, item_id
        if identity in identities or item_id is not None and item_id in ids:
            raise ValueError("Duplicate inventory row")
        identities.add(identity)
        ids.add(item_id)
        price = item.get(price_key)
        if price is not None:
            _int(price)
        localized = item.get(symbol_key + "_Localised")
        label = _label(localized) if localized else names.get(key, key)
        result.append(Listing(key, label, price, item_id))
    return tuple(sorted(result, key=lambda row: (row.label.casefold(), row.symbol, row.item_id or 0)))


def export_inventory_csv(reference, kind, rows):
    if kind not in SERVICES:
        raise ValueError("Unsupported station inventory")
    observed, system, _, station, market = reference
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(("System", "Station", "MarketID", "Service", "Symbol", "Name",
                     "BuyPrice", "FDevID", "Date"))
    for row in rows:
        writer.writerow((_csv_text(system), _csv_text(station), market, kind,
                         _csv_text(row.symbol), _csv_text(row.label), row.price,
                         row.item_id, observed))
    return buffer.getvalue()
