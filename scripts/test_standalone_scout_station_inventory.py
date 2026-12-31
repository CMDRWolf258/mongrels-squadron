"""Local station listings, dock fences, CSV and native window qualification."""
import csv
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from command_deck_actions import dispatch
from journal_reader import JournalReader
from market_export_ui import current_visit
from station_inventory import catalogue, export_inventory_csv, read_inventory
from station_inventory_ui import show


def rejects(action):
    try:
        action()
    except (OSError, ValueError):
        return
    raise AssertionError("Expected a rejected inventory")


def check_window(app, directory, depart):
    import tkinter as tk
    from tkinter import ttk
    root = app.root = tk.Tk()
    root.withdraw()
    try:
        ships = directory / "Shipyard.json"
        complete = ships.read_bytes()
        ships.write_bytes(b"{")
        window = show(app)
        assert show(app) is window
        root.update_idletasks()

        def walk(parent):
            for child in parent.winfo_children():
                yield child
                yield from walk(child)

        children = list(walk(window))
        tree = next(w for w in children if isinstance(w, ttk.Treeview))
        entry = next(w for w in children if isinstance(w, ttk.Entry))
        buttons = [w for w in children if isinstance(w, ttk.Radiobutton)]
        save = next(w for w in children if isinstance(w, ttk.Button) and w.cget("text").startswith("Save"))
        assert not tree.get_children() and save.instate(["disabled"])
        ships.write_bytes(complete)
        root.after(1400, root.quit)
        root.mainloop()
        assert len(tree.get_children()) == 2 and not save.instate(["disabled"])
        entry.insert(0, "panther")
        assert len(tree.get_children()) == 1
        assert tree.item(tree.get_children()[0], "values")[0] == "Panther Clipper Mk II"
        dest = directory / "ships.csv"
        with patch("station_inventory_ui.filedialog.asksaveasfilename", return_value=str(dest)):
            save.invoke()
        assert len(list(csv.reader(io.StringIO(dest.read_text(encoding="utf-8"))))) == 3
        buttons[1].invoke()
        assert len(tree.get_children()) == 2 and not save.instate(["disabled"])
        dest = directory / "wrong-dock.csv"
        def change(**_):
            depart()
            return str(dest)
        with patch("station_inventory_ui.filedialog.asksaveasfilename", side_effect=change):
            save.invoke()
        assert not tree.get_children() and save.instate(["disabled"]) and not dest.exists()
    finally:
        root.destroy()


def main():
    base = datetime.now(timezone.utc) - timedelta(seconds=45)
    def event(kind, n=0, **fields):
        return {"event": kind, "timestamp": (base+timedelta(seconds=n)).isoformat().replace("+00:00", "Z"), **fields}
    with TemporaryDirectory() as folder:
        root = Path(folder)
        journal = root / ("Journal."+base.strftime("%Y-%m-%dT%H%M%S")+".01.log")
        def append(*events):
            with journal.open("a", encoding="utf-8") as stream:
                for record in events:
                    stream.write(json.dumps(record)+"\n")
        system = dict(StarSystem="Fixture", StarPos=[1, 2, 3], SystemAddress=481)
        dock = dict(StationName="Alpha, Station", MarketID=257, StationType="Coriolis")
        ship = event("Shipyard", 4, **system, **dock)
        modules = event("Outfitting", 5, **system, **dock)
        append(event("Fileheader", gameversion="4.1.0.3", part=1, build="r1"),
               event("LoadGame", 1, Commander="Private Pilot", GameMode="Solo", ShipID=29, Ship="SideWinder"),
               event("Location", 3, **system, Docked=True, **dock))
        reader = JournalReader(root)
        app = SimpleNamespace(directory=root, reader=reader, closed=False, last_snapshot=reader.poll(),
                              deck_journal_scope=lambda: (1, "Private Pilot"))
        assert reader.eddn_reporter is None and current_visit(app, "Shipyard") is None
        # Two separate panel events can occur during one poll. Both remain
        # available at this visit, independently of public sharing.
        append(ship, modules)
        app.last_snapshot = reader.poll()
        ref_ship = current_visit(app, "Shipyard")[1]
        ref_modules = current_visit(app, "Outfitting")[1]
        assert ref_ship == (ship["timestamp"], "Fixture", 481, "Alpha, Station", 257)
        assert ref_modules[0] == modules["timestamp"]
        assert current_visit(app, "Market") is None
        ship_rows = [{"ShipType": "panthermkii", "ShipPrice": 125000000, "id": 123},
                     {"ShipType": "$empire_eagle_name;", "ShipType_Localised": "Imperial Eagle", "id": 124}]
        module_rows = [{"Name": "int_hyperdrive_size5_class5", "BuyPrice": 5100000, "id": 456},
                       {"Name": "int_futurefixture_size1", "BuyPrice": 0, "id": 789, "Private": "Private Pilot"}]
        ship_path, module_path = root/"Shipyard.json", root/"Outfitting.json"
        ship_data = {**ship, "PriceList": ship_rows, "Private": "Private Pilot"}
        module_data = {**modules, "Items": module_rows}
        def write(path, data):
            path.write_text(json.dumps(data), encoding="utf-8")
        for change in ({"MarketID": 258}, {"StarSystem": "Other"}, {"SystemAddress": 482},
                       {"StationName": "Beta"}, {"timestamp": modules["timestamp"]}, {"event": "Outfitting"},
                       {"PriceList": [ship_rows[0], ship_rows[0]]}, {"PriceList": [{**ship_rows[0], "ShipPrice": True}]},
                       {"PriceList": [{**ship_rows[0], "ShipPrice": -1}]}, {"PriceList": None}):
            write(ship_path, {**ship_data, **change})
            rejects(lambda: read_inventory(root, ref_ship, "Shipyard"))
        write(ship_path, {**ship_data, "PriceList": []})
        assert read_inventory(root, ref_ship, "Shipyard") == ()
        write(ship_path, ship_data)
        write(module_path, module_data)
        ships = read_inventory(root, ref_ship, "Shipyard")
        outfits = read_inventory(root, ref_modules, "Outfitting")
        assert [row.label for row in ships] == ["Imperial Eagle", "Panther Clipper Mk II"]
        assert ships[0].price is None and ships[1].price == 125000000
        assert outfits[0].label == "5A Frame Shift Drive" and outfits[1].label == "int_futurefixture_size1"
        assert outfits[1].price == 0
        assert len(catalogue()["modules"]) > 800
        exported = export_inventory_csv(ref_modules, "Outfitting", outfits)
        assert "Private Pilot" not in exported
        parsed = list(csv.reader(io.StringIO(exported)))
        assert parsed[1] == ["Fixture", "Alpha, Station", "257", "Outfitting", "int_hyperdrive_size5_class5",
                             "5A Frame Shift Drive", "5100000", "456", modules["timestamp"]]
        formula = export_inventory_csv((ref_ship[0], "=Test()", 481, "@port", 257), "Shipyard", ships)
        assert list(csv.reader(io.StringIO(formula)))[1][:2] == ["'=Test()", "'@port"]
        assert dispatch(SimpleNamespace(closed=False, open_deck_dialog=lambda action: action=="station_inventory"),
                        "station_inventory")
        # A contradictory panel invalidates only that service.
        append(event("Outfitting", 6, MarketID=258))
        app.last_snapshot = reader.poll()
        assert current_visit(app, "Outfitting") is None and current_visit(app, "Shipyard") is not None
        newer = event("Outfitting", 7, **system, **dock)
        append(newer)
        write(module_path, {**newer, "Items": module_rows})
        app.last_snapshot = reader.poll()
        app.deck_journal_scope=lambda: (1, "Another")
        assert current_visit(app, "Shipyard") is None
        app.deck_journal_scope=lambda: (1, "Private Pilot")
        def depart():
            append(event("Undocked", 8, MarketID=257),
                   event("Docked", 9, **system, StationName="Beta", MarketID=258, StationType="Coriolis"))
            app.last_snapshot = reader.poll()
        if sys.platform == "win32":
            check_window(app, root, depart)
        else:
            depart()
        assert current_visit(app, "Shipyard") is None and current_visit(app, "Outfitting") is None
        append(event("Shipyard", 10, MarketID=257))
        app.last_snapshot = reader.poll()
        assert current_visit(app, "Shipyard") is None
        # New dock, old disk file must not be re-used.
        append(event("Shipyard", 11, MarketID=258))
        app.last_snapshot = reader.poll()
        rejects(lambda: read_inventory(root, current_visit(app, "Shipyard")[1], "Shipyard"))
        append(event("Shutdown", 12))
        app.last_snapshot = reader.poll()
        assert current_visit(app, "Shipyard") is None
    print("Station shipyard/outfitting identities, observed names and prices, CSV, consent independence and dock scope passed")


if __name__ == "__main__":
    main()
