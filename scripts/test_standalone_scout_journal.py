"""Standalone journal foundation fixtures; no game, EDMC or network required."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from journal_reader import JournalReader, MAX_LINE, MAX_READ


def event(kind, **fields):
    return (json.dumps({"timestamp": "2026-12-13T00:00:00Z", "event": kind, **fields})
            + "\n").encode()


with TemporaryDirectory() as directory:
    root = Path(directory)
    reader = JournalReader(root)
    assert reader.poll()["status"] == "no_journal"
    assert JournalReader(root / "absent").poll()["status"] == "unavailable"
    path = root / "Journal.2026-12-13T000000.01.log"
    path.write_bytes(event("Fileheader", gameversion="4.0.0") +
                     event("Commander", Name="First") +
                     event("LoadGame", Commander="First", Ship="SideWinder") +
                     event("Location", StarSystem="Diaba"))
    result = reader.poll()
    assert result["historicalOnly"] and not result["liveGalaxyVerified"]
    assert result["observation"]["commander"] == "First"
    assert result["observation"]["system"] == "Diaba"
    assert result["observation"]["ship"] == "SideWinder"
    assert result["observation"]["system_source"] == "Location"
    assert result["observation"]["system_timestamp"] == "2026-12-13T00:00:00Z"
    offset = reader.offset
    assert reader.poll() == result and reader.offset == offset
    jump = event("FSDJump", StarSystem="Sol")
    with path.open("ab") as stream:
        stream.write(jump[:-4])
    assert reader.poll()["observation"]["system"] == "Diaba"
    assert reader.offset == offset
    with path.open("ab") as stream:
        stream.write(jump[-4:])
        stream.write(b"malformed\n")
    assert reader.poll()["observation"]["system"] == "Sol"
    with path.open("ab") as stream:
        stream.write(b"x" * (MAX_READ * 2) + b"\n")
        stream.write(event("FSDJump", StarSystem="Achenar"))
    previous = reader.offset
    assert reader.poll()["unread"]
    assert 0 < reader.offset - previous <= MAX_READ
    for _ in range(10):
        if not reader.poll()["unread"]:
            break
    assert reader.observation.system == "Achenar"
    # New commander and newest journal both clear old identity-dependent context.
    with path.open("ab") as stream:
        stream.write(event("Commander", Name="Second"))
    obs = reader.poll()["observation"]
    assert obs["commander"] == "Second" and not obs["system"] and not obs["ship"]
    assert not obs["system_timestamp"] and not obs["system_source"]
    part99 = root / "Journal.2026-12-13T000000.99.log"
    part100 = root / "Journal.2026-12-13T000000.100.log"
    part99.write_bytes(event("Commander", Name="WrongPart"))
    part100.write_bytes(event("Fileheader", gameversion="4.1"))
    obs = reader.poll()["observation"]
    assert not obs["commander"] and not obs["system"] and obs["game_version"] == "4.1"
    newer = root / "Journal.2026-12-13T010000.01.log"
    newer.write_bytes(event("Commander", Name="Third") + event("Location", StarSystem="New"))
    assert reader.poll()["observation"]["system"] == "New"
    newer.write_bytes(event("Commander", Name="Fourth"))
    obs = reader.poll()["observation"]
    assert obs["commander"] == "Fourth" and not obs["system"]
    for journal in root.glob("Journal.*.log"):
        journal.unlink()
    assert reader.poll()["observation"] is None
print("Standalone Scout bounded journal, partial writes, rotation and identity fixtures passed")


# A large historical directory must not reopen/re-stat all its journal files
# or build a replay suffix on every steady-state poll. Count operations, not
# wall-clock thresholds (the CI filesystem and runner load are variable).
import os
from unittest.mock import patch
with TemporaryDirectory() as directory:
    root = Path(directory)
    for i in range(256):
        (root / f"Journal.2025-01-01T000000.{i+1:03d}.log").touch()
    (root / "Journal.2026-12-13T230000.01.log").mkdir()  # not a file
    (root / "unrelated.log").touch()
    path = root / "Journal.2026-12-13T000000.01.log"
    path.write_bytes(event("Fileheader", gameversion="4.0.0", part=1) +
                     event("LoadGame", Commander="Pilot", Ship="Python", GameMode="Solo") +
                     event("Location", StarSystem="Diaba"))
    reader = JournalReader(root)
    original = reader.poll()
    assert original["observation"]["commander"] == "Pilot" and reader.path == path
    with patch("journal_reader.os.scandir", wraps=os.scandir) as scans, \
            patch.object(Path, "is_file", autospec=True, side_effect=Path.is_file) as is_file, \
            patch.object(reader, "_replay_parts", wraps=reader._replay_parts) as replay:
        for _ in range(3):
            assert reader.poll() == original
        assert scans.call_count == 3, scans.call_count
        assert replay.call_count == 0, replay.call_count
        assert not any(call.args[0].name.startswith("Journal.") for call in is_file.call_args_list)
    with path.open("ab") as stream:
        stream.write(event("FSDJump", StarSystem="Sol"))
    assert reader.poll()["observation"]["system"] == "Sol"
    # No cached directory: a new adjacent part is seen on the next poll, and
    # the verified continuation still retains the commander.
    part2 = root / "Journal.2026-12-13T000000.02.log"
    part2.write_bytes(event("Fileheader", gameversion="4.0.0", part=2) +
                      event("FSDJump", StarSystem="Achenar"))
    result = reader.poll()
    assert reader.path == part2 and result["observation"]["system"] == "Achenar"
    assert result["observation"]["commander"] == "Pilot"
    # Replacing the current path must still clear the prior identity.
    replacement = root / "replacement.tmp"
    replacement.write_bytes(event("Fileheader", gameversion="4.0.0", part=2) +
                            event("Commander", Name="Different"))
    replacement.replace(part2)
    obs = reader.poll()["observation"]
    assert obs["commander"] == "Different" and not obs["system"]
    # A matching-name directory isn't a skipped session or a newer journal;
    # if the active file vanishes, do not retain its commander.
    part2.unlink()
    assert reader.poll()["observation"]["commander"] == "Pilot"
print("Journal directory enumeration budget, live append, immediate rollover and replacement passed")


with TemporaryDirectory() as directory:
    root = Path(directory)
    reader = JournalReader(root)
    path = root / "Journal.2026-12-13T020000.01.log"
    path.write_bytes(event("Fileheader", gameversion="4.0.0", part=1) +
                     event("LoadGame", Commander="First", Ship="Python", GameMode="Solo", Odyssey=True) +
                     event("Location", StarSystem="Diaba"))
    result = reader.poll()
    assert result["observation"]["game_mode"] == "Solo"
    assert result["observation"]["expansion"] == "Odyssey"
    assert result["dashboard"]["status"] == "missing"
    status = root / "Status.json"
    status.write_bytes(event("Status", Flags=42, Flags2=3))
    dashboard = reader.poll()["dashboard"]
    assert dashboard["Flags"] == 42 and dashboard["Flags2"] == 3
    assert not dashboard["commanderVerified"] and dashboard["historicalOnly"]
    status.write_bytes(b'{"event": "Status"')
    assert reader.poll()["dashboard"]["status"] == "invalid"
    status.write_bytes(event("Status", Flags=True))
    assert reader.poll()["dashboard"]["status"] == "invalid"
    status.write_bytes(b"x" * (64 * 1024 + 1))
    assert reader.poll()["dashboard"]["status"] == "oversized"
    part2 = root / "Journal.2026-12-13T020000.02.log"
    part2.write_bytes(event("Fileheader", gameversion="4.0.0", part=2) +
                      event("FSDJump", StarSystem="Sol"))
    obs = reader.poll()["observation"]
    assert obs["commander"] == "First" and obs["ship"] == "Python" and obs["system"] == "Sol"
    # A gap, a different version, or unconsumed prior bytes must clear context.
    part4 = root / "Journal.2026-12-13T020000.04.log"
    part4.write_bytes(event("Fileheader", gameversion="4.0.0", part=4))
    assert not reader.poll()["observation"]["commander"]
    with part4.open("ab") as stream:
        stream.write(event("LoadGame", Commander="Second", Ship="Cobra"))
    assert reader.poll()["observation"]["commander"] == "Second"
    part5 = root / "Journal.2026-12-13T020000.05.log"
    part5.write_bytes(event("Fileheader", gameversion="4.1.0", part=5))
    assert not reader.poll()["observation"]["commander"]
    with part5.open("ab") as stream:
        stream.write(event("LoadGame", Commander="Third", Ship="Python"))
    assert reader.poll()["observation"]["commander"] == "Third"
    with part5.open("ab") as stream:
        stream.write(event("FSDJump", StarSystem="Unconsumed"))
    part6 = root / "Journal.2026-12-13T020000.06.log"
    part6.write_bytes(event("Fileheader", gameversion="4.1.0", part=6))
    draining = reader.poll()
    assert draining["replayingPriorPart"] and draining["observation"]["system"] == "Unconsumed"
    continued = reader.poll()
    assert not continued["replayingPriorPart"] and continued["observation"]["commander"] == "Third"
    with part6.open("ab") as stream:
        stream.write(event("LoadGame", Commander="Fourth", Ship="Python") + event("Shutdown"))
    assert reader.poll()["observation"]["shutdown_observed"]
    part7 = root / "Journal.2026-12-13T020000.07.log"
    part7.write_bytes(event("Fileheader", gameversion="4.1.0", part=7))
    assert not reader.poll()["observation"]["commander"]
print("Standalone Scout continuity and unassociated dashboard fixtures passed")


with TemporaryDirectory() as directory:
    root = Path(directory)
    reader = JournalReader(root)
    journal = root / "Journal.2026-12-13T030000.01.log"
    journal.write_bytes(event("Fileheader", gameversion="4.0.0", part=1) +
                        event("LoadGame", Commander="Pilot", Ship="Type8", ShipID=8, FuelLevel=12.5) +
                        event("Loadout", Ship="Type8", ShipID=8, ShipName="Moscow Mule",
                              CargoCapacity=395, MaxJumpRange=32.1, UnladenMass=500.0,
                              FuelCapacity={"Main": 32, "Reserve": 1.0}) +
                        event("Materials", Raw=[{"Name":"iron","Count":30}], Manufactured=[], Encoded=[]))
    def append(kind, **fields):
        with journal.open("ab") as stream:
            stream.write(event(kind, **fields))
        return reader.poll()["inventory"]
    result = reader.poll()["inventory"]
    assert result["historicalOnly"]
    assert result["ship"]["shipId"] == 8 and result["ship"]["CargoCapacity"] == 395
    assert result["ship"]["FuelCapacity"]["Main"] == 32
    assert result["materials"]["Raw"] == [{"name":"iron","count":30}]
    cargo = [{"Name":"steel","Count":20,"MissionID":123,"Stolen":2},
             {"Name":"steel","Count":10,"MissionID":124,"Stolen":0}]
    assert append("Cargo", Vessel="Ship", Count=30, Inventory=cargo)["cargo"]["items"][0]["missionId"] == 123
    assert append("Cargo", Vessel="SRV", Count=1, Inventory=[{"Name":"gold","Count":1}])["cargo"]["count"] == 30
    assert append("MarketSell", Count=10)["cargo"] is None
    assert append("MaterialCollected", Name="iron", Count=1)["materials"] is None
    sidecar = root / "Cargo.json"
    sidecar.write_bytes(event("Cargo", Vessel="Ship", Count=30, Inventory=cargo,
                              timestamp="2026-12-12T00:00:00Z"))
    pending = append("Cargo", Vessel="Ship", Count=30)
    assert pending["cargoAwaitingSidecar"] and pending["cargo"] is None
    sidecar.write_bytes(event("Cargo", Vessel="SRV", Count=30, Inventory=cargo))
    assert reader.poll()["inventory"]["cargo"] is None
    sidecar.write_bytes(event("Cargo", Vessel="Ship", Count=29, Inventory=cargo))
    assert reader.poll()["inventory"]["cargo"] is None
    sidecar.write_bytes(event("Cargo", Vessel="Ship", Count=30, Inventory=cargo))
    resolved = reader.poll()["inventory"]
    assert resolved["cargo"]["source"] == "matchedCargoSidecar" and not resolved["cargoAwaitingSidecar"]
    assert append("MarketBuy", Count=5)["cargoAwaitingSidecar"]
    # The unchanged same-second manifest is not evidence of the purchase.
    assert reader.poll()["inventory"]["cargo"] is None
    updated=[{"Name":"steel","Count":35}]
    sidecar.write_bytes(event("Cargo", Vessel="Ship", Count=35, Inventory=updated))
    recovered=reader.poll()["inventory"]
    assert recovered["cargo"]["count"]==35 and not recovered["cargoAwaitingSidecar"]
    assert append("Cargo", Vessel="Ship", Count=31, Inventory=cargo)["cargo"] is None
    assert append("Cargo", Vessel="Ship", Count=0, Inventory=[])["cargo"]["items"] == []
    assert append("Cargo", Vessel="Ship", Count=30, Inventory=cargo)["cargo"]["count"] == 30
    switched = append("Loadout", Ship="Type8", ShipID=9, CargoCapacity=200)
    assert switched["ship"]["shipId"] == 9 and switched["cargo"] is None
    append("Cargo", Vessel="Ship", Count=30)
    assert append("LaunchSRV")["cargoAwaitingSidecar"] is False
    assert append("Commander", Name="Other")["ship"] is None
    assert append("Cargo", Vessel="Ship", Count=30, Inventory=cargo)["cargo"] is None
    (root / "Status.json").write_bytes(event("Status", Flags=1, Fuel={"FuelMain": 10.5, "FuelReservoir": 0.3}))
    dash = reader.poll()["dashboard"]
    assert dash["fuel"]["FuelMain"] == 10.5 and not dash["commanderVerified"]
print("Standalone Scout ship, cargo, material and fuel observation fixtures passed")


# Cold startup reconstructs a contiguous session, not an earlier session.
with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "Journal.2026-12-12T230000.01.log").write_bytes(
        event("LoadGame", Commander="Previous", Ship="Cobra", ShipID=1))
    first = root / "Journal.2026-12-13T040000.01.log"
    first.write_bytes(event("Fileheader", gameversion="4.0.0", part=1) +
                      event("LoadGame", Commander="Pilot", Ship="Type8", ShipID=8) +
                      event("Location", StarSystem="Diaba") +
                      event("Cargo", Vessel="Ship", Count=2, Inventory=[{"Name":"steel","Count":2}]))
    second = root / "Journal.2026-12-13T040000.02.log"
    second.write_bytes(event("Fileheader", gameversion="4.0.0", part=2) +
                       event("FSDJump", StarSystem="Sol"))
    reader = JournalReader(root)
    first_result = reader.poll()
    assert first_result["unread"] and first_result["replayingPriorPart"]
    assert first_result["observation"]["commander"] == "Pilot"
    result = reader.poll()
    assert not result["unread"] and not result["replayingPriorPart"]
    assert result["observation"]["commander"] == "Pilot"
    assert result["observation"]["system"] == "Sol"
    assert result["inventory"]["cargo"]["count"] == 2
    # A later mutation in the recovered journal must invalidate previous cargo.
    with second.open("ab") as stream:
        stream.write(event("MarketSell", Count=1))
    restarted = JournalReader(root)
    assert restarted.poll()["replayingPriorPart"]
    assert restarted.poll()["inventory"]["cargo"] is None
    # A missing part prevents recovery from crossing the gap.
    second.unlink()
    third = root / "Journal.2026-12-13T040000.03.log"
    third.write_bytes(event("Fileheader", gameversion="4.0.0", part=3))
    result = JournalReader(root).poll()
    assert not result["unread"] and not result["observation"]["commander"]
    assert result["inventory"]["ship"] is None

# Prior-file replay is bounded in count and bytes.
from unittest.mock import patch
import journal_reader as jr
with TemporaryDirectory() as directory:
    root = Path(directory)
    for number in range(1, 5):
        (root / f"Journal.2026-12-13T050000.{number:02}.log").write_bytes(
            event("Fileheader", gameversion="4.0.0", part=number) +
            event("LoadGame", Commander=f"Pilot{number}", Ship="Cobra", ShipID=number))
    with patch.object(jr, "MAX_REPLAY_PARTS", 2):
        reader = JournalReader(root)
        assert reader.poll()["observation"]["commander"] == "Pilot3"
        assert reader.poll()["observation"]["commander"] == "Pilot4"
    with patch.object(jr, "MAX_PRIOR_BYTES", 1):
        result = JournalReader(root).poll()
        assert not result["replayingPriorPart"] and result["observation"]["commander"] == "Pilot4"

# A partial line in an old part must not retain identity across the rotation.
with TemporaryDirectory() as directory:
    root = Path(directory)
    first = root / "Journal.2026-12-13T060000.01.log"
    first.write_bytes(event("Fileheader", gameversion="4.0.0", part=1) +
                      event("LoadGame", Commander="Pilot", Ship="Cobra", ShipID=1) + b'{"event":')
    second = root / "Journal.2026-12-13T060000.02.log"
    second.write_bytes(event("Fileheader", gameversion="4.0.0", part=2))
    reader = JournalReader(root)
    assert reader.poll()["replayingPriorPart"]
    result = reader.poll()
    assert not result["unread"] and not result["observation"]["commander"]
print("Standalone Scout bounded cold session recovery fixtures passed")


# Navigation observations retain exact unsigned IDs and coordinates, never
# substitute a combat target, and clear on arrivals and session boundaries.
with TemporaryDirectory() as directory:
    root = Path(directory)
    path = root / "Journal.2026-12-13T040000.01.log"
    path.write_bytes(event("LoadGame", Commander="Pilot", Ship="Type8", ShipID=8) +
                     event("Location", StarSystem="Diaba", SystemAddress=18446744073709551614,
                           StarPos=[-12.5,0,42]) +
                     event("NavRoute") +
                     event("FSDTarget", Name="Sol", SystemAddress=10477373803,
                           StarClass="G", RemainingJumpsInRoute=2))
    reader = JournalReader(root)
    nav = reader.poll()["navigationObservation"]
    assert nav["system"]["address"] == "18446744073709551614"
    assert nav["system"]["coordinates"] == [-12.5,0,42]
    assert nav["target"]["remainingJumps"] == 2
    assert nav["route_signal"]["event"] == "NavRoute"
    with path.open("ab") as stream:
        stream.write(event("ShipTargeted", Ship="Other"))
    assert reader.poll()["navigationObservation"] == nav
    with path.open("ab") as stream:
        stream.write(event("FSDJump", StarSystem="Sol", SystemAddress=10477373803, StarPos=[0,0,0]))
    nav = reader.poll()["navigationObservation"]
    assert nav["system"]["name"] == "Sol" and nav["target"] is None and nav["route_signal"] is None
    with path.open("ab") as stream:
        stream.write(event("FSDTarget", Name="Other") + event("NavRouteClear"))
    nav = reader.poll()["navigationObservation"]
    assert nav["target"] is None and nav["route_signal"]["event"] == "NavRouteClear"
    with path.open("ab") as stream:
        stream.write(event("LoadGame", Commander="Pilot", Ship="Type8", ShipID=8))
    assert reader.poll()["navigationObservation"] == {"system":None,"target":None,"route_signal":None}
    with path.open("ab") as stream:
        stream.write(event("Location", StarSystem="New", SystemAddress=True, StarPos=[0,0,1e9]) +
                     event("Shutdown"))
    assert reader.poll()["navigationObservation"] == {"system":None,"target":None,"route_signal":None}
print("Standalone historical system and navigation observation fixtures passed")


# NavRoute sidecars associate only after complete journal reads, exact event
# time and origin identity. Never restore a cleared route from a lingering file.
from route_recovery import MAX_ROUTE_BYTES, MAX_WAYPOINTS
with TemporaryDirectory() as directory:
    root = Path(directory)
    path = root / "Journal.2026-12-13T070000.01.log"
    path.write_bytes(event("LoadGame",Commander="Pilot",Ship="Type8",ShipID=8) +
                     event("Location",StarSystem="Diaba",SystemAddress=123,StarPos=[0,0,0]) +
                     event("NavRoute",timestamp="2026-12-13T00:00:10Z"))
    sidecar = root / "NavRoute.json"
    reader = JournalReader(root)
    assert reader.poll()["routeRecovery"]["status"] == "missing"
    route = {"event":"NavRoute","timestamp":"2026-12-13T00:00:09Z","Route":[
        {"StarSystem":"Diaba","SystemAddress":123,"StarPos":[0,0,0],"StarClass":"K"},
        {"StarSystem":"Intermediate","SystemAddress":124,"StarPos":[3,4,0],"StarClass":"F"},
        {"StarSystem":"Sol","SystemAddress":10477373803,"StarPos":[3,4,12],"StarClass":"G"}]}
    sidecar.write_text(json.dumps(route),encoding="utf-8")
    assert reader.poll()["routeRecovery"]["status"] == "timestamp_mismatch"
    route["timestamp"] = "2026-12-13T00:00:10Z"
    route["Route"][0]["SystemAddress"] = 999
    sidecar.write_text(json.dumps(route),encoding="utf-8")
    assert reader.poll()["routeRecovery"]["status"] == "origin_mismatch"
    route["Route"][0]["SystemAddress"] = 123
    sidecar.write_text(json.dumps(route),encoding="utf-8")
    recovered = reader.poll()["routeRecovery"]
    assert recovered["status"] == "matched_historical"
    assert recovered["route"]["jumpCount"] == 2 and recovered["route"]["distanceLy"] == 17
    assert recovered["route"]["waypoints"][-1]["name"] == "Sol"
    recovered["route"]["waypoints"][0]["name"] = "tampered"
    assert reader.poll()["routeRecovery"]["route"]["waypoints"][0]["name"] == "Diaba"
    with path.open("ab") as stream:
        stream.write(event("NavRouteClear",timestamp="2026-12-13T00:00:11Z"))
    assert reader.poll()["routeRecovery"]["route"] is None
    with path.open("ab") as stream:
        stream.write(event("NavRoute",timestamp="2026-12-13T00:00:12Z") + b'{"event":')
    assert reader.poll()["routeRecovery"]["status"] == "recovering"
    with path.open("ab") as stream:
        stream.write(b'"FSDJump","StarSystem":"Sol","timestamp":"2026-12-13T00:00:13Z"}\n')
    assert reader.poll()["routeRecovery"]["route"] is None
    with path.open("ab") as stream:
        stream.write(event("NavRoute",timestamp="2026-12-13T00:00:14Z"))
    assert reader.poll()["routeRecovery"]["status"] == "origin_unverified"

with TemporaryDirectory() as directory:
    root = Path(directory)
    path = root / "Journal.2026-12-13T080000.01.log"
    path.write_bytes(event("LoadGame",Commander="Pilot") +
                     event("Location",StarSystem="Diaba",SystemAddress=123,StarPos=[0,0,0]) +
                     event("NavRoute"))
    sidecar = root / "NavRoute.json"
    sidecar.write_bytes(b" " * (MAX_ROUTE_BYTES+1))
    reader = JournalReader(root)
    assert reader.poll()["routeRecovery"]["status"] == "oversized"
    route["timestamp"] = "2026-12-13T00:00:00Z"
    route["Route"][1]["StarPos"] = [True,4,0]
    sidecar.write_text(json.dumps(route),encoding="utf-8")
    assert reader.poll()["routeRecovery"]["status"] == "invalid_waypoint"
    route["Route"][1]["StarPos"] = [3,4,0]
    sidecar.write_text(json.dumps({**route,"Route":route["Route"][:1]*(MAX_WAYPOINTS+1)}),encoding="utf-8")
    assert reader.poll()["routeRecovery"]["status"] == "invalid_waypoint_count"
    sidecar.write_text(json.dumps(route),encoding="utf-8")
    assert reader.poll()["routeRecovery"]["status"] == "matched_historical"
    with path.open("ab") as stream:
        stream.write(event("Commander",Name="Other"))
    assert reader.poll()["routeRecovery"]["route"] is None
print("Standalone bounded historical NavRoute sidecar recovery fixtures passed")


# Real local reader pipeline: a matching dashboard and journal loadout/cargo.
with TemporaryDirectory() as directory:
    from datetime import datetime, timezone
    root = Path(directory)
    t = datetime.now(timezone.utc).isoformat()
    path = root / "Journal.2026-12-13T090000.01.log"
    path.write_bytes(event("LoadGame",timestamp=t,Commander="Pilot",Ship="Type8",ShipID=8) +
                     event("Loadout",timestamp=t,Ship="Type8",ShipID=8,CargoCapacity=395,
                           UnladenMass=500,FuelCapacity={"Main":32,"Reserve":1},
                           Modules=[{"Slot":"FrameShiftDrive","Item":"int_hyperdrive_size5_class5"}]) +
                     event("Cargo",timestamp=t,Vessel="Ship",Count=30,Inventory=[{"Name":"steel","Count":30}]))
    (root/"Status.json").write_text(json.dumps({"timestamp":t,"event":"Status","Flags":1<<24,
        "Flags2":0,"Cargo":30,"Fuel":{"FuelMain":12,"FuelReservoir":1}}),encoding="utf-8")
    reader = JournalReader(root)
    result = reader.poll()
    assert result["fuelEstimate"]["estimate"]["currentMass"] == 543
    with path.open("ab") as stream:
        stream.write(event("MarketSell",timestamp=t,Count=1))
    assert reader.poll()["fuelEstimate"]["estimate"] is None
print("Standalone reader fuel estimate pipeline fixtures passed")

# Cargo journal reference followed by a mutation in the same read batch.
from inventory import ShipInventory
with TemporaryDirectory() as folder:
    root=Path(folder)
    inventory=ShipInventory()
    def observe(kind,**fields):
        inventory.observe(json.loads(event(kind,**fields)),"Pilot")
    observe("Loadout",Ship="Type8",ShipID=8)
    observe("Cargo",Vessel="Ship",Count=30,Inventory=[{"Name":"steel","Count":30}])
    observe("Cargo",Vessel="Ship",Count=35)
    observe("MarketBuy",Count=5)
    (root/"Cargo.json").write_bytes(event("Cargo",Vessel="Ship",Count=30,Inventory=[{"Name":"steel","Count":30}]))
    inventory.resolve(root)
    assert inventory.cargo is None
    (root/"Cargo.json").write_bytes(event("Cargo",Vessel="Ship",Count=35,Inventory=[{"Name":"steel","Count":35}]))
    inventory.resolve(root)
    assert inventory.cargo["count"]==35
print("Same-batch cargo sidecar recovery passed")

# A split current append is live, but only after the complete record arrives.
# Persistent Surveyor must commit it once; malformed records still stop it.
from datetime import datetime,timezone
from unittest.mock import Mock
from persistent_surveyor import PersistentSurveyor
class ContinuityShadow:
    def reset(self,*args): pass
    def observe(self,*args): pass
    def snapshot(self): return {}

with TemporaryDirectory() as directory:
    root=Path(directory)
    path=root/"Journal.2026-12-13T120000.01.log"
    def current(kind,**fields):
        return (json.dumps({"timestamp":datetime.now(timezone.utc).isoformat(),"event":kind,**fields})+"\n").encode()
    def append(raw):
        with path.open("ab") as stream: stream.write(raw)
    append(current("Fileheader",gameversion="4.0",part=1)+
        current("LoadGame",Commander="Synthetic",GameMode="Solo",Ship="sidewinder",ShipID=42)+
        current("Location",StarSystem="Diaba",SystemAddress=123))
    reader=JournalReader(root,shadow_surveyor=ContinuityShadow())
    assert not reader.reporting_evidence(reader.poll())
    append(current("Cargo",Vessel="Ship",Count=0,Inventory=[]))
    assert reader.reporting_evidence(reader.poll())
    surveyor=PersistentSurveyor(root)
    surveyor.status="active"
    surveyor.scope=surveyor.context(reader)
    surveyor.current=("Diaba","123")
    surveyor.ledger=Mock()
    surveyor.ledger.SURVEY_EVENTS={"FSSDiscoveryScan"}
    surveyor.ledger.snapshot.return_value={"system":{"address":"123"}}
    reader.persistent_surveyor=surveyor
    raw=current("FSSDiscoveryScan",SystemAddress=123,BodyCount=5,NonBodyCount=0)
    append(raw[:-3])
    for _ in range(2):
        partial=reader.poll()
        assert partial["liveAppendCatchup"] and partial["unread"]
        assert not reader.reporting_evidence(partial)
        assert partial["persistentSurveyor"]["status"]=="catching_up"
        surveyor.ledger.apply.assert_not_called()
    append(raw[-3:])
    complete=reader.poll()
    assert reader.reporting_evidence(complete)
    assert surveyor.status=="active"
    surveyor.ledger.apply.assert_called_once()
    reader.poll()
    surveyor.ledger.apply.assert_called_once()
    append(b"bad record\n")
    assert not reader.reporting_evidence(reader.poll())
    assert surveyor.status!="active"
print("Persistent Surveyor split append continuity and actual gap rejection passed")

# A future-stamped record is held at its exact live cursor until Windows UTC
# catches up; neither cached identity, Surveyor nor reporting is advanced.
from datetime import timedelta
from unittest.mock import patch
from report_cutover import CutoverCapture
with TemporaryDirectory() as directory:
    root=Path(directory)
    path=root/"Journal.2026-12-13T120000.01.log"
    wall=[datetime.now(timezone.utc)]
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):
            return wall[0] if tz else wall[0].replace(tzinfo=None)
    def row(kind,when=None,**fields):
        return (json.dumps({"event":kind,"timestamp":(when or wall[0]).isoformat(),**fields})+"\n").encode()
    def append(raw):
        with path.open("ab") as f:f.write(raw)
    append(row("Fileheader",gameversion="4.5.0.2",part=1)+row("LoadGame",Commander="Synthetic",
        GameMode="Open",Ship="sidewinder",ShipID=42)+row("Location",StarSystem="Diaba",SystemAddress=123))
    reader=JournalReader(root,shadow_surveyor=ContinuityShadow())
    with patch("journal_reader.datetime",Clock),patch("hud_observation.datetime",Clock),patch("persistent_surveyor.datetime",Clock):
        reader.poll()
        append(row("Cargo",Vessel="Ship",Count=0,Inventory=[]))
        initial=reader.poll()
        assert reader.reporting_evidence(initial)
        cap=CutoverCapture(root/"prefs",clock=lambda:wall[0])
        cap.arm(reader,initial)
        surveyor=PersistentSurveyor(root)
        surveyor.status="active";surveyor.scope=surveyor.context(reader);surveyor.current=("Diaba","123")
        surveyor.ledger=Mock();surveyor.ledger.SURVEY_EVENTS={"FSSDiscoveryScan"}
        surveyor.ledger.snapshot.return_value={"system":{"address":"123"}}
        reader.persistent_surveyor=surveyor
        cursor=reader.offset
        award=row("Bounty",when=wall[0]+timedelta(seconds=2),TotalReward=150)
        append(award+row("FSSDiscoveryScan",when=wall[0]+timedelta(seconds=2),SystemAddress=123,BodyCount=2))
        for _ in range(2):
            result=reader.poll()
            assert result["journalClock"]=="waiting" and result["liveAppendCatchup"]
            assert not reader.reporting_evidence(result) and cap.active and cap.offset==cursor==reader.offset
            assert not [e for e in result["hudObservation"]["events"] if e["type"]=="bounty.awarded"]
            surveyor.ledger.apply.assert_not_called()
        wall[0]+=timedelta(seconds=3)
        result=reader.poll()
        assert cap.active and result["journalClock"] is None and reader.reporting_evidence(result,now=wall[0])
        rewards=[e["totalReward"] for e in result["hudObservation"]["events"] if e["type"]=="bounty.awarded"]
        assert rewards==[150]
        surveyor.ledger.apply.assert_called_once()
        assert cap.offset==reader.offset
        reader.poll();surveyor.ledger.apply.assert_called_once()
        # Desktop settling may wait briefly for a future-dated tail; the
        # capture consumes it only after the original timestamp qualifies.
        ahead=row("Cargo",when=wall[0]+timedelta(milliseconds=80),Vessel="Ship",Count=0,Inventory=[])
        append(ahead)
        prior=reader.offset
        def clock_settle(delay):
            assert reader.offset==prior==cap.offset
            assert reader._clock_wait is not None
            wall[0]+=timedelta(milliseconds=120)
        with patch("journal_reader.sleep",side_effect=clock_settle) as slept:
            result=reader.poll(settle_live_append=True)
        slept.assert_called_once()
        assert result["journalClock"] is None and reader.reporting_evidence(result,now=wall[0])
        assert cap.active and cap.offset==reader.offset==prior+len(ahead)
        # Target selections and other display-only observations may briefly
        # lead the wall clock. Preserve the renderer's HOLD notice, never the
        # command/telemetry snapshot, while the exact record remains unread.
        from hud_bridge import HudBridge
        bridge=HudBridge(port=0)
        bridge.reader_epoch=result["hudObservation"]["epoch"]
        bridge.reader_cursor=result["hudObservation"]["latest"]
        nav=result["navigationObservation"]["system"]
        bridge.state={"sessionId":bridge.session,"commander":"Synthetic","system":{"name":nav["name"],"address":nav["address"]}}
        bridge.published=bridge.clock()
        selection=row("ShipTargeted",when=wall[0]+timedelta(milliseconds=500),TargetLocked=True,Ship="SideWinder")
        prior=reader.offset
        append(selection)
        waiting=reader.poll()
        assert waiting["journalClock"]=="waiting" and waiting["journalClockPresentationSafe"]
        assert reader.offset==prior and not reader.reporting_evidence(waiting)
        bridge.publish(waiting)
        assert bridge.state is None and bridge.state_unavailable_notice()["error"]=="standalone_journal_catchup"
        wall[0]+=timedelta(seconds=1)
        result=reader.poll()
        assert not result["journalClockPresentationSafe"] and reader.reporting_evidence(result)
        # Unknown/authority-affecting records still fail closed.
        # Large clock violations remain a blocker; no future bounty is sent,
        # and no legitimate writer learns authority from the clock adjustment.
        append(row("Bounty",when=wall[0]+timedelta(seconds=90),TotalReward=999))
        result=reader.poll()
        assert result["journalClock"]=="ahead" and not result["liveAppendCatchup"]
        assert cap.reason=="journal_clock_ahead" and not cap.active
        assert surveyor.status=="journal_clock_ahead"
        cap.close()
print("Bounded journal clock wait preserves live capture and Surveyor without accepting future rewards")

# Separate presentation-only engineering inventory. A complete baseline plus
# exact journal mutations; uncertainty never becomes manufactured zero stock.
from material_inventory import MaterialInventory
from material_catalogue import CATALOGUE
from datetime import datetime,timezone,timedelta
base=datetime.now(timezone.utc).replace(microsecond=0)-timedelta(minutes=3)
def mat_event(kind,n,**data):
    return {"event":kind,"timestamp":(base+timedelta(seconds=n)).isoformat(),**data}
def raw_counts(view):return {r["key"]:r for r in view["rows"]}
baseline=mat_event("Materials",2,Raw=[{"Name":"iron","Count":30},{"Name":"$Nickel_Name;","Count":20}],
    Manufactured=[{"Name":"GridResistors","Count":300},{"Name":"new_future_part","Name_Localised":"New Future Part","Count":7}],
    Encoded=[{"Name":"DisruptedWakeEchoes","Count":4}])
t=MaterialInventory()
def obs(kind,n,**data):t.observe(mat_event(kind,n,**data),"Synthetic");return t.snapshot()
assert t.snapshot()["status"]=="waiting" and t.snapshot()["rows"]==[]
obs("LoadGame",1);t.observe(baseline,"Synthetic")
view=t.snapshot();rows=raw_counts(view)
assert view["status"]=="ready" and len(rows)==len(CATALOGUE)+1
assert rows["iron"]["count"]==30 and rows["iron"]["capacity"]==300
assert rows["polonium"]["count"]==0 and rows["polonium"]["grade"]==4
assert rows["gridresistors"]["count"]==300 and rows["new_future_part"]["grade"] is None
assert rows["new_future_part"]["name"]=="New Future Part" and rows["new_future_part"]["capacity"] is None
assert t.snapshot() is view
obs("MaterialCollected",3,Name="IRON",Category="Raw",Count=5)
obs("MaterialDiscarded",4,Name="nickel",Category="$MICRORESOURCE_CATEGORY_Raw;",Count=3)
obs("MaterialTrade",5,Paid={"Material":"iron","Category":"Raw","Quantity":6},
    Received={"Material":"zinc","Category":"$MICRORESOURCE_CATEGORY_Raw;","Quantity":1})
obs("MissionCompleted",6,MaterialsReward=[{"Name":"DisruptedWakeEchoes","Category":"$MICRORESOURCE_CATEGORY_Encoded;","Count":4}])
obs("MissionCompleted",7,Reward=500)
obs("Synthesis",8,Materials=[{"Name":"iron","Count":2},{"Name":"nickel","Count":1}])
obs("EngineerCraft",9,Ingredients=[{"Name":"GridResistors","Count":2}])
obs("EngineerContribution",10,Type="Materials",Material="nickel",Quantity=3)
obs("EngineerContribution",11,Type="Commodity",Commodity="steel",Quantity=3)
obs("TechnologyBroker",12,Materials=[{"Name":"iron","Category":"Raw","Count":3}])
obs("ScientificResearch",13,Name="zinc",Category="Raw",Count=1)
obs("ShipyardSwap",14,ShipID=8);obs("Died",15)
rows=raw_counts(t.snapshot());assert {k:rows[k]["count"] for k in ("iron","nickel","zinc","gridresistors","disruptedwakeechoes")}=={
    "iron":24,"nickel":13,"zinc":0,"gridresistors":298,"disruptedwakeechoes":8}
before=t.snapshot()
obs("MaterialTrade",16,Paid={"Material":"iron","Category":"Raw","Quantity":3},
    Received={"Material":"nickel","Category":"Manufactured","Quantity":1})
assert t.snapshot()["status"]=="review" and t.snapshot()["rows"]==before["rows"]
obs("MaterialCollected",17,Name="iron",Category="Raw",Count=10)
assert t.snapshot()["rows"]==before["rows"]
obs("Materials",18,Raw=[],Manufactured=[],Encoded=[])
assert t.snapshot()["status"]=="ready" and all(r["count"]==0 for r in t.snapshot()["rows"])
obs("MaterialDiscarded",19,Name="iron",Category="Raw",Count=1)
assert t.snapshot()["status"]=="review"
obs("Materials",20,Raw=[{"Name":"iron","Count":300}],Manufactured=[],Encoded=[])
obs("MaterialCollected",21,Name="iron",Category="Raw",Count=1)
assert t.snapshot()["status"]=="review" and raw_counts(t.snapshot())["iron"]["count"]==300
obs("Materials",22,Raw=[],Manufactured=[],Encoded=[])
obs("Materials",23,Raw=[{"Name":"iron","Count":4},{"Name":"IRON","Count":5}],Manufactured=[],Encoded=[])
assert t.snapshot()["status"]=="review"
t.observe(mat_event("LoadGame",24),"Other")
assert t.snapshot()["rows"]==[] and t.snapshot()["status"]=="waiting"

# Actual reader replay reconstructs without double applying; session change
# and legacy mode leave the new display out of the qualified snapshot.
with TemporaryDirectory() as tmp:
    root=Path(tmp);path=root/("Journal."+base.strftime("%Y-%m-%dT%H%M%S")+".01.log")
    def add(*rows):
        with path.open("a",encoding="utf-8") as f:
            for row in rows:f.write(json.dumps(row)+"\n")
    add(mat_event("Fileheader",0,gameversion="4.5.0.2",part=1),
        mat_event("LoadGame",1,Commander="Synthetic",GameMode="Solo",Ship="Type8",ShipID=42),
        baseline,mat_event("Location",3,StarSystem="Diaba",SystemAddress=12,StarPos=[0,0,0]),
        mat_event("MaterialCollected",4,Category="Raw",Name="iron",Count=2))
    reader=JournalReader(root);snap=reader.poll()
    assert snap["materialInventory"]["status"]=="ready"
    assert raw_counts(snap["materialInventory"])["iron"]["count"]==32
    assert reader.poll()["materialInventory"]==snap["materialInventory"]
    assert JournalReader(root).poll()["materialInventory"]==snap["materialInventory"]
    assert snap["inventory"]["materials"] is None # existing conservative field unchanged
    add(mat_event("Shutdown",5));assert reader.poll()["materialInventory"] is None
print("Read-only materials: normalized identities, grades, complete/empty baseline, deltas, atomic trade, uncertainty, restart replay and commander isolation passed")

# Odyssey inventory: exact sidecar qualification, independent locations,
# mission segregation, no guessed locker movements or duplicate consumption.
from odyssey_inventory import OdysseyInventory
from odyssey_catalogue import CATALOGUE as ODYSSEY_CATALOGUE
assert len(ODYSSEY_CATALOGUE)==196
def ody(k,sec,**values):return mat_event(k,sec,**values)
def full(k,sec,components=None,items=None,data=None,consumables=None):
    return ody(k,sec,Components=components or [],Items=items or [],Data=data or [],Consumables=consumables or [])
def graphene(q,**extra):return {"Name":"$Graphene_Name;","Category":"$MICRORESOURCE_CATEGORY_Component;","Count":q,**extra}
def graph(t):return next(r for r in t.snapshot()["rows"] if r["key"]=="graphene")
def observe(t,event,cmd="Synthetic"):t.observe(event,cmd)
with TemporaryDirectory() as tmp:
    root=Path(tmp);t=OdysseyInventory()
    def side(name,event):(root/name).write_text(json.dumps(event))
    observe(t,ody("LoadGame",1))
    observe(t,ody("ShipLocker",2))
    side("ShipLocker.json",full("ShipLocker",3,[graphene(20)]))
    t.resolve(root);assert t.snapshot()["rows"]==[]
    side("ShipLocker.json",full("ShipLocker",2,[graphene(20),graphene(3,MissionID=7)]))
    t.resolve(root);assert graph(t)["locker"]==20 and graph(t)["lockerMission"]==3 and graph(t)["backpack"] is None
    observe(t,ody("Backpack",3))
    observe(t,ody("BackpackChange",4,Added=[graphene(2)]))
    side("Backpack.json",full("Backpack",3,[graphene(4)]))
    t.resolve(root);assert graph(t)["backpack"]==6
    # Transfer changes backpack exactly once; locker awaits authoritative event.
    observe(t,ody("TransferMicroResources",5,Transfers=[graphene(2,Direction="ToShipLocker")]))
    assert graph(t)["backpack"]==4 and t.snapshot()["locker"]["status"]=="review"
    observe(t,ody("ShipLocker",5))
    side("ShipLocker.json",full("ShipLocker",5,[graphene(22),graphene(3,MissionID=7)]))
    t.resolve(root);assert graph(t)["locker"]==22
    observe(t,ody("UpgradeSuit",6,Resources=[graphene(4)]))
    assert t.snapshot()["locker"]["status"]=="review" and graph(t)["locker"]==22
    observe(t,ody("ShipLocker",6))
    side("ShipLocker.json",full("ShipLocker",6,[graphene(18)]))
    t.resolve(root);assert graph(t)["locker"]==18
    t.resolve(root);assert graph(t)["locker"]==18
    observe(t,ody("CollectItems",7,Name="graphene",Count=3))
    observe(t,ody("BackpackChange",7,Added=[graphene(3)]))
    assert graph(t)["backpack"]==7
    observe(t,ody("BackpackChange",8,Removed=[graphene(100)]))
    assert t.snapshot()["backpack"]["status"]=="review" and graph(t)["backpack"]==7
    observe(t,full("Backpack",9,[graphene(7)]))
    observe(t,ody("TransferMicroResources",10,Transfers=[graphene(1,Direction="ToShipLocker")]))
    observe(t,ody("BackpackChange",10,Removed=[graphene(1)]))
    assert t.snapshot()["backpack"]["status"]=="review" and graph(t)["backpack"]==6
    observe(t,full("Backpack",11,[graphene(6)]))
    observe(t,ody("Embark",12,SRV=False,Taxi=False,Multicrew=False))
    assert graph(t)["backpack"]==0
    observe(t,ody("Disembark",12));assert t.snapshot()["backpack"]["status"]=="review"
    observe(t,ody("ShipLocker",13,Components=[]));assert t.snapshot()["locker"]["status"]=="review"
    observe(t,ody("LoadGame",14),"Other");assert not t.snapshot()["rows"]
    observe(t,full("ShipLocker",15,[graphene(10)]),"Other")
    observe(t,ody("Shutdown",16),"Other");assert not t.snapshot()["rows"]

# Replay of markers and queued deltas from actual reader (only latest matching sidecar).
with TemporaryDirectory() as tmp:
    root=Path(tmp);path=root/("Journal."+base.strftime("%Y-%m-%dT%H%M%S")+".01.log")
    def add(*rows):
        with path.open("a",encoding="utf-8") as f:
            for row in rows:f.write(json.dumps(row)+"\n")
    add(ody("Fileheader",0,gameversion="4.5.0.2",part=1),ody("LoadGame",1,Commander="Synthetic",GameMode="Solo",Ship="Type8",ShipID=42),
        ody("Location",2,StarSystem="Diaba",SystemAddress=12,StarPos=[0,0,0]),ody("ShipLocker",3),ody("Backpack",4),
        ody("BackpackChange",5,Added=[graphene(2)]))
    (root/"ShipLocker.json").write_text(json.dumps(full("ShipLocker",3,[graphene(12)])))
    (root/"Backpack.json").write_text(json.dumps(full("Backpack",4,[graphene(3)])))
    reader=JournalReader(root);snap=reader.poll()["odysseyInventory"]
    assert snap["locker"]["status"]==snap["backpack"]["status"]=="ready"
    g=next(r for r in snap["rows"] if r["key"]=="graphene")
    assert (g["locker"],g["backpack"])==(12,5)
    assert reader.poll()["odysseyInventory"]==JournalReader(root).poll()["odysseyInventory"]==snap
    add(ody("Shutdown",6));assert reader.poll()["odysseyInventory"] is None
print("Odyssey inventory: sidecar timing, transfer/reward guards, mission stock, deltas, mixed event review and replay passed")

# Real Live startup ordering discovered in a previously supplied journal:
# Commander, Materials, then LoadGame. Synthetic quantities/identity here.
def startup_commander(sec, name="Synthetic", fid="F1000000"):
    return mat_event("Commander",sec,Name=name,FID=fid)
def startup_load(sec, name="Synthetic", fid="F1000000"):
    return mat_event("LoadGame",sec,Commander=name,FID=fid,GameMode="Solo",Ship="Type8",ShipID=42)
def startup_stock(sec,qty=11):
    return mat_event("Materials",sec,Raw=[{"Name":"iron","Count":qty}],Manufactured=[],Encoded=[])
t=MaterialInventory()
t.observe(startup_commander(1),"Synthetic")
t.observe(startup_stock(1),"Synthetic")
t.observe(startup_load(2),"Synthetic")
assert t.snapshot()["status"]=="ready" and raw_counts(t.snapshot())["iron"]["count"]==11
t.observe(mat_event("MaterialCollected",3,Name="iron",Category="Raw",Count=1),"Synthetic")
assert raw_counts(t.snapshot())["iron"]["count"]==12
# No second load can carry old stock by reusing consumed startup evidence.
t.observe(startup_load(4),"Synthetic")
assert t.snapshot()["status"]=="waiting" and not t.snapshot()["rows"]
# Re-login same owner with a newly observed inventory replaces, never adds.
t.observe(startup_commander(5),"Synthetic");t.observe(startup_stock(5,4),"Synthetic")
t.observe(startup_load(6),"Synthetic");assert raw_counts(t.snapshot())["iron"]["count"]==4
# Invalid/missing identity, reversed timestamps, expired startup, and
# a missing journal record cannot authorize a stale baseline.
for cmd,load,break_gap in [(startup_commander(10),startup_load(12,fid="F2000000"),False),
                           (startup_commander(10),startup_load(9),False),
                           (startup_commander(10),startup_load(311),False),
                           (startup_commander(10),startup_load(12),True),
                           (startup_commander(10),startup_load(12,name="Other"),False)]:
    t=MaterialInventory();t.observe(cmd,"Synthetic");t.observe(startup_stock(11),"Synthetic")
    if break_gap:t.invalidate_continuity()
    t.observe(load,load["Commander"])
    assert t.snapshot()["status"]=="waiting" and not t.snapshot()["rows"]
t=MaterialInventory();t.observe(startup_commander(1),"Synthetic");t.observe(startup_stock(1),"Synthetic")
t.observe(mat_event("Shutdown",2),"Synthetic");t.observe(startup_load(3),"Synthetic")
assert t.snapshot()["status"]=="waiting"
# Partial startup snapshot cannot qualify.
t=MaterialInventory();t.observe(startup_commander(1),"Synthetic")
t.observe(mat_event("Materials",1,Raw=[]),"Synthetic");t.observe(startup_load(2),"Synthetic")
assert t.snapshot()["status"]=="waiting"

# Actual reader and cold reconstruction with the same event order, replay
# across verified split parts, incremental mutation, and a journal gap.
with TemporaryDirectory() as tmp:
    root=Path(tmp);prefix="Journal."+base.strftime("%Y-%m-%dT%H%M%S")
    first=root/(prefix+".01.log");second=root/(prefix+".02.log")
    def add(path,*rows):
        with path.open("a",encoding="utf-8") as f:
            for row in rows:f.write(json.dumps(row)+"\n")
    add(first,mat_event("Fileheader",0,gameversion="4.5.0.2",part=1),
        startup_commander(1),startup_stock(1),startup_load(2),
        mat_event("Location",3,StarSystem="Diaba",SystemAddress=12,StarPos=[0,0,0]))
    reader=JournalReader(root);report=reader.poll()["materialInventory"]
    assert report["status"]=="ready" and raw_counts(report)["iron"]["count"]==11
    add(second,mat_event("Fileheader",4,gameversion="4.5.0.2",part=2),
        mat_event("MaterialCollected",5,Name="iron",Category="Raw",Count=2))
    report=reader.poll()["materialInventory"]
    assert report["status"]=="ready" and raw_counts(report)["iron"]["count"]==13
    cold=JournalReader(root)
    for _ in range(3):replayed=cold.poll()
    assert replayed["materialInventory"]==report
    with second.open("a",encoding="utf-8") as f:f.write("invalid journal record\n")
    assert reader.poll()["materialInventory"]["status"]=="review"
    add(second,startup_stock(7,9));assert raw_counts(reader.poll()["materialInventory"])["iron"]["count"]==9
    add(second,mat_event("Shutdown",8));assert reader.poll()["materialInventory"] is None
print("Real-order startup materials: login baseline, one-use owner/FID window, re-login, gap and split replay passed")

# Real-order EngineerProgress startup arrays, rank-only deltas, continuity
# loss, actual journal replay and commander identity isolation.
from engineer_progress import EngineerProgress
summary=mat_event("EngineerProgress",1,Engineers=[
    {"Engineer":"Felicity Farseer","EngineerID":300100,"Progress":"Unlocked","Rank":4,"RankProgress":20},
    {"Engineer":"Domino Green","EngineerID":400002,"Progress":"Unlocked"},
    {"Engineer":"Professor Palin","EngineerID":300220,"Progress":"Invited"},
    {"Engineer":"Ram Tah","Rank":3},
    {"Engineer":"Tod \"The Blaster\" McQuinn","EngineerID":300260,"Progress":"Known"}])
t=EngineerProgress();t.observe(startup_commander(1),"Synthetic");t.observe(summary,"Synthetic")
t.observe(startup_load(2),"Synthetic")
v=t.snapshot();assert v["status"]=="observed" and v["rows"]["300100"]==["unlocked",4,20]
assert v["rows"]["400002"]==["unlocked",None,None] and v["rows"]["300220"]==["invited",None,None]
assert v["rows"]["300110"]==["unlocked",3,None] and v["rows"]["300260"][0]=="known"
assert "300090" not in v["rows"]
t.observe(mat_event("EngineerProgress",3,Engineer="Felicity Farseer",EngineerID=300100,Rank=5,RankProgress=0),"Synthetic")
assert t.snapshot()["rows"]["300100"]==["unlocked",5,0]
t.observe(mat_event("EngineerProgress",4,Engineer="Felicity Farseer",EngineerID=300220,Rank=5),"Synthetic")
assert t.snapshot()["status"]=="review" and not t.snapshot()["rows"]
t.observe(mat_event("EngineerProgress",5,Engineer="Domino Green",EngineerID=400002,Progress="Unlocked"),"Synthetic")
assert t.snapshot()["status"]=="partial" and len(t.snapshot()["rows"])==1
t.observe(startup_load(6),"Synthetic");assert not t.snapshot()["rows"]
t=EngineerProgress();t.observe(startup_commander(1),"Synthetic");t.observe(summary,"Synthetic")
t.observe(startup_load(2,fid="OtherFID"),"Synthetic");assert not t.snapshot()["rows"]
with TemporaryDirectory() as tmp:
    root=Path(tmp);prefix="Journal."+base.strftime("%Y-%m-%dT%H%M%S")
    first=root/(prefix+".01.log");second=root/(prefix+".02.log")
    def append(path,*events):
        with path.open("a",encoding="utf-8") as f:
            for event in events:f.write(json.dumps(event)+"\n")
    append(first,mat_event("Fileheader",0,gameversion="4.5.0.2",part=1),
        startup_commander(1),summary,startup_load(2),mat_event("Location",3,StarSystem="Diaba",SystemAddress=12,StarPos=[0,0,0]))
    reader=JournalReader(root);v=reader.poll()["engineerProgress"]
    assert v["status"]=="observed" and v["rows"]["300100"][1]==4
    append(second,mat_event("Fileheader",4,gameversion="4.5.0.2",part=2),
        mat_event("EngineerProgress",5,EngineerID=300100,Rank=5))
    v=reader.poll()["engineerProgress"];assert v["rows"]["300100"][1]==5 and len(v["rows"])==5
    cold=JournalReader(root)
    for _ in range(3):replayed=cold.poll()
    assert replayed["engineerProgress"]==v
    with second.open("a",encoding="utf-8") as f:f.write("invalid journal record\n")
    v=reader.poll()["engineerProgress"];assert v["status"]=="review" and not v["rows"]
    append(second,mat_event("Shutdown",7));assert reader.poll()["engineerProgress"] is None
print("EngineerProgress startup qualification, rank-only updates, partial data, identity and split continuity passed")

# Current ship engineering is journal-qualified, not inherited across gaps,
# module changes, ship changes, relogs or from imported target builds.
with TemporaryDirectory() as tmp:
    root=Path(tmp);prefix="Journal."+base.strftime("%Y-%m-%dT%H%M%S")
    file=root/(prefix+".01.log")
    def add_ship(*events):
        with file.open("a",encoding="utf-8") as f:
            for e in events:f.write(json.dumps(e)+"\n")
    modules=[{"Slot":"FrameShiftDrive","Item":"Int_Hyperdrive_Size5_Class5",
        "Engineering":{"BlueprintName":"FSD_LongRange","Level":4,"Quality":0.6,"ExperimentalEffect":"special_fsd_heavy"}}]
    add_ship(mat_event("Fileheader",0,gameversion="4.5.0.2",part=1),startup_commander(1),startup_load(2),
             mat_event("Loadout",3,Ship="Type8",ShipID=42,ShipName="Synthetic Ship",Modules=modules))
    reader=JournalReader(root);v=reader.poll()["shipEngineering"]
    assert v["status"]=="ready" and v["rows"][0]["grade"]==4
    assert JournalReader(root).poll()["shipEngineering"]==v
    add_ship(mat_event("EngineerCraft",4,Slot="FrameShiftDrive"))
    assert reader.poll()["shipEngineering"]["status"]=="review"
    add_ship(mat_event("Loadout",5,Ship="Type8",ShipID=42,Modules=modules))
    assert reader.poll()["shipEngineering"]["status"]=="ready"
    with file.open("a",encoding="utf-8") as f:f.write("invalid journal record\n")
    assert reader.poll()["shipEngineering"]["status"]=="review"
    add_ship(mat_event("ShipyardSwap",6),mat_event("Loadout",7,Ship="Krait_MkII",ShipID=43,Modules=modules))
    assert reader.poll()["shipEngineering"]["shipId"]==43
    add_ship(mat_event("Shutdown",8));assert reader.poll()["shipEngineering"] is None
print("Current ship engineering journal loadout, mutation, continuity, swap and shutdown checks passed")

# Qualified craft events update absolute fitted state without needing a new
# full Loadout after every roll. No slot guessing, inferred effect or roll count.
with TemporaryDirectory() as tmp:
    root=Path(tmp);file=root/("Journal."+base.strftime("%Y-%m-%dT%H%M%S")+".01.log")
    def append_craft(*events):
        with file.open("a",encoding="utf-8") as f:
            for event in events:f.write(json.dumps(event)+"\n")
    modules=[{"Slot":"FrameShiftDrive","Item":"Int_Hyperdrive_Size5_Class5",
              "Engineering":{"BlueprintName":"FSD_LongRange","Level":3,"Quality":0.5,"ExperimentalEffect":"special_fsd_heavy"}},
             {"Slot":"PowerPlant","Item":"Int_PowerPlant_Size5_Class5"}]
    append_craft(mat_event("Fileheader",0,gameversion="4.5.0.2",part=1),startup_commander(1),startup_load(2),
                 mat_event("Loadout",3,Ship="Krait_MkII",ShipID=42,Modules=modules))
    reader=JournalReader(root);before=reader.poll()["shipEngineering"]
    def craft(sec,grade,quality,**details):
        fields={"Slot":"FrameShiftDrive","Module":"int_hyperdrive_size5_class5","BlueprintName":"FSD_LongRange","Level":grade,"Quality":quality,"Ingredients":[{"Name":"phosphorus","Count":1}]}
        return mat_event("EngineerCraft",sec,**{**fields,**details})
    e=craft(4,3,0.9);append_craft(e);v=reader.poll()["shipEngineering"]
    assert v["status"]=="ready" and v["rows"][0]["quality"]==0.9 and v["rows"][0]["experimental"]=="special_fsd_heavy"
    assert v["rows"][1]==before["rows"][1] and v["shipId"]==42
    append_craft(e);assert reader.poll()["shipEngineering"]==v
    append_craft(craft(5,3,1),craft(6,4,0.25));v=reader.poll()["shipEngineering"]
    assert v["rows"][0]["grade"]==4 and v["rows"][0]["quality"]==0.25
    append_craft(craft(7,4,1,ApplyExperimentalEffect="special_fsd_cooled"));v=reader.poll()["shipEngineering"]
    assert v["rows"][0]["experimental"]=="special_fsd_cooled"
    cold=JournalReader(root);assert cold.poll()["shipEngineering"]==v
    # Changing blueprint does not carry the old experimental.
    append_craft(craft(8,1,0.2,BlueprintName="FSD_FastBoot"));v=reader.poll()["shipEngineering"]
    assert v["rows"][0]["blueprint"]=="FSD_FastBoot" and v["rows"][0]["experimental"] is None
    # A mismatched ship/module, unknown effect or partial fields cannot
    # revive a broken observation, even if more crafts follow.
    append_craft(craft(9,2,0.2,ShipID=99),craft(10,5,1));assert reader.poll()["shipEngineering"]["status"]=="review"
    append_craft(mat_event("Loadout",11,Ship="Krait_MkII",ShipID=42,Modules=modules));assert reader.poll()["shipEngineering"]["status"]=="ready"
    append_craft(craft(12,3,0.8,ApplyExperimentalEffect="unknown_special"));assert reader.poll()["shipEngineering"]["status"]=="review"
    append_craft(mat_event("Loadout",13,Ship="Krait_MkII",ShipID=42,Modules=modules),craft(14,3,0.4));assert reader.poll()["shipEngineering"]["status"]=="review"
    append_craft(mat_event("Loadout",15,Ship="Krait_MkII",ShipID=42,Modules=modules),mat_event("ModuleSwap",16),craft(17,5,1));assert reader.poll()["shipEngineering"]["status"]=="review"
print("Qualified exact-slot EngineerCraft, cumulative quality, explicit effect, duplicate/replay and invalidation checks passed")

# Direct login into a Rhino supplies the SRV's ID, not the mothership's.
# Only a matching observed dock and immediate real Loadout can establish
# the mothership before an exact tracked engineering comparison.
from ship_engineering import CurrentShipEngineering,loadout
from copy import deepcopy
from engineering_planner import EngineeringWorkspace
from engineering_catalogue import DATA
from material_catalogue import CATALOGUE as MATERIALS
def rhino_event(sec,event,**fields):
    return mat_event(event,sec,**fields)
def rhino_login():
    return rhino_event(1,"LoadGame",Commander="Synthetic",GameMode="Solo",Ship="MEV_Rhino",ShipID=700)
def rhino_dock(sec=2,id_=700,typ="mev_rhino"):
    return rhino_event(sec,"DockSRV",ID=id_,SRVType=typ)
def mother(sec=2,sid=701):
    return rhino_event(sec,"Loadout",Ship="anacondamkii",ShipID=sid,ShipName="Example",
        Modules=[{"Slot":"Armour","Item":"anacondamkii_armour_grade3","Engineering":{"BlueprintName":"Armour_HeavyDuty","Level":5,"Quality":1.0}},
                 {"Slot":"FrameShiftDrive","Item":"int_hyperdrive_size5_class5","Engineering":{"BlueprintName":"FSD_LongRange","Level":3,"Quality":.6}}])
def tracker(*events):
    t=CurrentShipEngineering()
    for event in events:t.observe(event,"Synthetic")
    return t
for evs in ((rhino_login(),mother()),(rhino_login(),rhino_dock(id_=999),mother()),
            (rhino_login(),rhino_dock(typ="combat_srv"),mother()),(rhino_login(),rhino_dock(),mother(sec=8)),
            (rhino_login(),rhino_dock(),mother(sid=700)),(rhino_login(),rhino_dock(),rhino_event(2,"LaunchSRV",ID=700),mother())):
    assert tracker(*evs).snapshot()["status"]!="ready",evs
t=tracker(rhino_login(),rhino_dock())
t.invalidate_continuity();t.observe(mother(),"Synthetic");assert t.snapshot()["status"]=="review"
t=tracker(rhino_login(),rhino_dock(),mother())
assert t.snapshot()["status"]=="ready" and t.snapshot()["shipId"]==701
assert t.snapshot()["rows"][0]["group"]=="bulkheads" and not t.snapshot()["rows"][0]["issue"]
# A mismatched later Loadout still cannot replace this known ship.
t.observe(mother(sec=3,sid=702),"Synthetic");assert t.snapshot()["status"]=="review"
t.observe(rhino_event(4,"ShipyardSwap"),"Synthetic")
t.observe(mother(sec=5,sid=702),"Synthetic");assert t.snapshot()["shipId"]==702
# Full reader + planner: actual material stock and the exact slot's
# completed engineering lower the remaining budget together.
with TemporaryDirectory() as tmp:
    root=Path(tmp);journal=root/"logs";journal.mkdir()
    p=journal/("Journal."+base.strftime("%Y-%m-%dT%H%M%S")+".01.log")
    def push(*events):
        with p.open("a",encoding="utf-8") as f:
            for e in events:f.write(json.dumps(e)+"\n")
    cost=DATA["blueprints"]["FSD_LongRange"]["grades"]["3"]["materials"]
    rows={"Raw":[],"Manufactured":[],"Encoded":[]}
    for key,qty in cost.items():
        rows[MATERIALS[key][0].title()].append({"Name":key,"Count":qty*10})
    # Login materials baseline follows the observed pre-LoadGame startup shape.
    push(mat_event("Fileheader",0,gameversion="4.5.0.2",part=1),
         mat_event("Commander",0,Name="Synthetic",FID="F12345"),mat_event("Materials",0,**rows),
         {**rhino_login(),"FID":"F12345"},mat_event("Location",1,StarSystem="Example",SystemAddress=123),
         rhino_dock(),mother())
    reader=JournalReader(journal);s=reader.poll()
    assert s["shipEngineering"]["status"]=="ready" and s["materialInventory"]["status"]=="ready"
    assert JournalReader(journal).poll()["shipEngineering"]==s["shipEngineering"]
    owner=(1,"Synthetic");work=EngineeringWorkspace(root/"prefs");work.request({"kind":"open","sequence":1},owner)
    target=deepcopy(mother());target["Modules"][1]["Engineering"]["Quality"]=1
    def action(kind,seq,**extra):
        v=work.view(owner,s)
        return work.request({"kind":kind,"scope":v["scope"],"revision":v["revision"],"sequence":seq,**extra},
                            owner,s,read_build=lambda:json.dumps(target))
    assert action("trip_mode",2,mode="ship")
    assert action("ship_preview",3,compare=True)
    pre=work.view(owner,s)["ship"]["preview"]
    assert pre["complete"]==1 and pre["remaining"]==1 and pre["review"]==0
    assert action("ship_import",4,preview=pre["id"])
    v=work.view(owner,s);assert sum(x["required"] for x in v["rows"])==3*sum(cost.values())
    push(mat_event("EngineerCraft",3,ShipID=701,Slot="FrameShiftDrive",Module="int_hyperdrive_size5_class5",
          BlueprintName="FSD_LongRange",Level=3,Quality=1,
          Ingredients=[{"Name":k,"Count":qty} for k,qty in cost.items()]))
    s=reader.poll();assert s["shipEngineering"]["status"]=="ready" and s["materialInventory"]["status"]=="ready"
    stock={x["key"]:x["count"] for x in s["materialInventory"]["rows"]}
    assert all(stock[key]==qty*9 for key,qty in cost.items())
    v=work.view(owner,s);assert v["total"]==0 and all(x["complete"] for x in v["tracking"].values())
    assert work.view(owner,reader.poll())["total"]==0
print("Direct Rhino login: exact dock fence, real mothership loadout, Anaconda Mk II armour and tracked material reduction passed")
