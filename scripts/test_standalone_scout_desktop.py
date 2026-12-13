"""Headless presentation and worker lifecycle tests for standalone Scout."""
import json
import sys
import types
from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory

tk = types.ModuleType("tkinter")
tk.filedialog = types.SimpleNamespace()
tk.ttk = types.SimpleNamespace()
tk.messagebox = types.SimpleNamespace()
sys.modules.setdefault("tkinter", tk)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from desktop import Desktop, display_snapshot

assert display_snapshot(None)["commander"] == "Unknown"
assert display_snapshot({"status":"unavailable","observation":{"commander":"Old"}})["commander"] == "Unknown"
assert display_snapshot({"status":"failed"})["status"] == "Reader error — retrying"

with TemporaryDirectory() as directory:
    root = Path(directory)
    journal = root / "Journal.2026-12-13T080000.01.log"
    def event(kind, **fields):
        return json.dumps({"event":kind,"timestamp":"2026-12-13T08:00:00Z",**fields})+"\n"
    journal.write_text(event("Fileheader",gameversion="4.0",part=1)+
                       event("LoadGame",Commander="Pilot",Ship="Type8",ShipID=8,GameMode="Solo")+
                       event("Loadout",Ship="Type8",ShipID=8,ShipName="Test Ship",CargoCapacity=395)+
                       event("Location",StarSystem="Diaba")+
                       event("Cargo",Vessel="Ship",Count=5,Inventory=[{"Name":"steel","Count":5}]),
                       encoding="utf-8")
    reader, snap = Desktop.read(None,root)
    view = display_snapshot(snap)
    assert view["commander"] == "Pilot" and view["ship"] == "Test Ship"
    assert view["system"] == "Diaba" and view["cargo"] == "5 / 395 t"
    assert "unverified" in view["status"]
    assert display_snapshot({**snap,"unread":True})["status"].startswith("Recovering")
    with journal.open("a",encoding="utf-8") as stream:
        stream.write(event("Shutdown"))
    same, snap = Desktop.read(reader,root)
    assert same is reader and "Shutdown" in display_snapshot(snap)["status"]

# Exercise stale result suppression without constructing widgets or threads.
app = Desktop.__new__(Desktop)
app.closed = False
app.generation = 2
app.future_generation = 1
app.future = Future()
app.future.set_result(("old-reader", {"status":"observed"}))
app.reader = None
app.directory = Path("new-directory")
seen = []
app.render = seen.append
submitted = []
app.executor = types.SimpleNamespace(submit=lambda *args: submitted.append(args) or Future())
app.root = types.SimpleNamespace(after=lambda *args: None)
app.tick()
assert not seen and app.reader is None
assert submitted[0][1:] == (None, Path("new-directory"))
# Pending work is never duplicated.
app.tick()
assert len(submitted) == 1
app.future.set_exception(RuntimeError("synthetic"))
app.tick()
assert seen == [{"status":"failed"}] and app.reader is None
print("Standalone Scout desktop historical display and worker fixtures passed")


from shadow_surveyor import ShadowSurveyor
with TemporaryDirectory() as directory:
    root = Path(directory)
    journal = root / "Journal.2026-12-13T090000.01.log"
    journal.write_text(event("Commander",Name="Pilot")+
                       event("Location",StarSystem="Diaba",SystemAddress=123)+
                       event("Scan",SystemAddress=123,BodyID=2,BodyName="Diaba 2",
                             PlanetClass="Water world",MassEM=0.9,WasDiscovered=False,
                             WasMapped=False,ScanType="Detailed"),encoding="utf-8")
    shadow = ShadowSurveyor()
    try:
        reader, snap = Desktop.read(None,root,shadow)
        assert snap["shadowSurveyor"]["status"] == "observed"
        assert snap["shadowSurveyor"]["eventCounts"]["bodyScans"] == 1
        old_path = shadow.ledger.path
        _, snap = Desktop.read(None,root/"absent",shadow)
        assert snap["status"] == "unavailable" and not old_path.exists()
        assert shadow.snapshot()["totals"] is None
    finally:
        shadow.close()
print("Desktop opt-in disposable Surveyor lifecycle fixtures passed")
