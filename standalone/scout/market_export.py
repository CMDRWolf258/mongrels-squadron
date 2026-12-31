"""On-demand, local station prices for a verified current dock. No network."""
import csv
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from eddn_reporting import MAX_SIDE
from inventory import stamp


HEAD = ("System", "Station", "Commodity", "Sell", "Buy", "Demand",
        "demandBracket", "Supply", "stockBracket", "Average", "FDevID", "Date")
BRACKETS = {0: "", 1: "Low", 2: "Med", 3: "High", "": "", None: ""}


@dataclass(frozen=True)
class Quote:
    symbol: str
    label: str
    sell: int
    buy: int
    demand: int
    supply: int
    demand_level: str
    stock_level: str
    average: int
    item_id: int | None

    def demand_note(self, tons):
        if not self.sell:
            return "No sale price"
        if not self.demand:
            return "No listed demand"
        if not tons:
            return "—"
        return "Below 4×" if self.demand < 4 * tons else "Meets 4×"


def _int(value):
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError("Incomplete price or quantity")
    return value


def _bracket(value):
    if (value is not None and value != "" and type(value) is not int) or value not in BRACKETS:
        raise ValueError("Invalid bracket")
    return BRACKETS[value]


def _label(value):
    if (not isinstance(value, str) or not value.strip() or not value.isprintable()
            or len(value) > 256):
        raise ValueError("Invalid market label")
    return value.strip()


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate market field")
    return row


def read_panel(directory, reference, kind):
    if kind not in ("Market", "Shipyard", "Outfitting"):
        raise ValueError("Unsupported station panel")
    observed, system, address, station, market = reference
    with (Path(directory) / (kind + ".json")).open("rb") as stream:
        before = os.fstat(stream.fileno())
        raw = stream.read(MAX_SIDE + 1)
        after = os.fstat(stream.fileno())
    if (len(raw) > MAX_SIDE or len(raw) != after.st_size or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns):
        raise ValueError("Changing or oversized station panel")
    data = json.loads(raw, object_pairs_hook=_unique)
    if (not isinstance(data, dict) or data.get("event") != kind
            or not stamp(observed) or data.get("timestamp") != observed
            or data.get("StarSystem") != system or data.get("StationName") != station
            or _int(data.get("MarketID")) != market
            or type(data.get("SystemAddress", address)) is not int or data.get("SystemAddress", address) != address):
        raise ValueError("Station panel does not match the current visit")
    _label(system)
    _label(station)
    return data


def read_market(directory, reference):
    data = read_panel(directory, reference, "Market")
    items = data.get("Items")
    if not isinstance(items, list) or not 1 <= len(items) <= 2048:
        raise ValueError("Missing commodity rows")
    rows, symbols, ids = [], set(), set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Invalid commodity row")
        symbol = re.sub(r"^\$(.+)_name;$", r"\1", _label(item.get("Name")), flags=re.I)
        item_id = item.get("id", item.get("ID"))
        if item_id is not None:
            _int(item_id)
        if symbol.casefold() in symbols or item_id is not None and item_id in ids:
            raise ValueError("Duplicate commodity")
        symbols.add(symbol.casefold())
        ids.add(item_id)
        label = _label(item.get("Name_Localised") or symbol)
        rows.append(Quote(symbol, label, _int(item.get("SellPrice")), _int(item.get("BuyPrice")),
                          _int(item.get("Demand")), _int(item.get("Stock")),
                          _bracket(item.get("DemandBracket")), _bracket(item.get("StockBracket")),
                          _int(item.get("MeanPrice")), item_id))
    return tuple(sorted(rows, key=lambda q: q.label.casefold()))


def _csv_text(value):
    # CSV readers may evaluate cells beginning with formula characters.
    text = _label(value)
    return "'" + text if text.lstrip("\ufeff ").startswith(("=", "+", "-", "@")) else text


def export_csv(reference, rows, classic=False):
    observed, system, _, station, _ = reference
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow((*HEAD[:9], "Date") if classic else HEAD)
    for q in rows:
        fields = [_csv_text(system), _csv_text(station), _csv_text(q.symbol),
                  q.sell, q.buy, q.demand, q.demand_level, q.supply, q.stock_level]
        if not classic:
            fields.extend((q.average, q.item_id))
        writer.writerow([*fields, observed])
    return buffer.getvalue()


def save_csv(path, contents):
    path = Path(path)
    if path.suffix.casefold() != ".csv":
        raise ValueError("Choose a CSV file")
    temp = None
    try:
        with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", newline="", delete=False) as f:
            temp = Path(f.name)
            f.write(contents)
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
