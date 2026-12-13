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
    assert not reader.poll()["observation"]["commander"]
    with part6.open("ab") as stream:
        stream.write(event("LoadGame", Commander="Fourth", Ship="Python") + event("Shutdown"))
    assert reader.poll()["observation"]["shutdown_observed"]
    part7 = root / "Journal.2026-12-13T020000.07.log"
    part7.write_bytes(event("Fileheader", gameversion="4.1.0", part=7))
    assert not reader.poll()["observation"]["commander"]
print("Standalone Scout continuity and unassociated dashboard fixtures passed")
