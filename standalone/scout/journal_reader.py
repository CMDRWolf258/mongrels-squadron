"""Read-only standalone Scout journal foundation. No EDMC or network dependency."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, asdict
import json
import os
from pathlib import Path
import re
from datetime import datetime
from inventory import ShipInventory


MAX_LINE = 256 * 1024
MAX_READ = 1024 * 1024
MAX_STATUS = 64 * 1024
JOURNAL_NAME = re.compile(r"Journal\.\d{4}-\d{2}-\d{2}T\d{6}\.\d+\.log\Z", re.I)


@dataclass
class Observation:
    commander: str = ""
    system: str = ""
    ship: str = ""
    timestamp: str = ""
    game_version: str = ""
    last_event: str = ""
    game_mode: str = ""
    expansion: str = ""
    shutdown_observed: bool = False

    def accept(self, event: dict) -> None:
        kind = event.get("event")
        if not isinstance(kind, str) or not kind:
            return
        stamp = event.get("timestamp")
        if kind == "Fileheader":
            self.game_version = text(event.get("gameversion"))
        elif kind in {"Commander", "LoadGame"}:
            commander = text(event.get("Name" if kind == "Commander" else "Commander"))
            if commander and commander != self.commander:
                self.commander = commander
                self.system = ""
                self.ship = ""
                self.game_mode = ""
                self.expansion = ""
            if kind == "LoadGame" and commander:
                self.ship = text(event.get("Ship"))
                self.game_mode = text(event.get("GameMode"))
                self.expansion = ("Odyssey" if event.get("Odyssey") is True else
                                  "Horizons" if event.get("Horizons") is True else "")
                self.shutdown_observed = False
        elif kind in {"Location", "FSDJump", "CarrierJump"} and self.commander:
            self.system = text(event.get("StarSystem"))
        elif kind == "Shutdown":
            self.shutdown_observed = True
        self.last_event = kind[:100]
        self.timestamp = text(stamp)


def text(value) -> str:
    return value[:256] if isinstance(value, str) else ""


def status_snapshot(directory: Path) -> dict:
    """Read a bounded, stable dashboard file without asserting commander identity."""
    try:
        with (directory / "Status.json").open("rb") as stream:
            before = os.fstat(stream.fileno())
            raw = stream.read(MAX_STATUS + 1)
            after = os.fstat(stream.fileno())
        if len(raw) > MAX_STATUS:
            return {"status": "oversized"}
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or len(raw) != after.st_size:
            return {"status": "changing"}
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("event") != "Status":
            return {"status": "invalid"}
        timestamp = data.get("timestamp")
        if not isinstance(timestamp, str):
            return {"status": "invalid"}
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return {"status": "invalid"}
        flags = {}
        for key in ("Flags", "Flags2"):
            value = data.get(key)
            if type(value) is int and 0 <= value < 2**64:
                flags[key] = value
        if "Flags" not in flags:
            return {"status": "invalid"}
        from inventory import amount
        fuel = data.get("Fuel")
        levels = ({key: value for key in ("FuelMain", "FuelReservoir")
                   if (value := amount(fuel.get(key))) is not None}
                  if isinstance(fuel, dict) else {})
        return {"status": "observed", "timestamp": timestamp,
                "commanderVerified": False, "historicalOnly": True, **flags,
                "fuel": levels}
    except FileNotFoundError:
        return {"status": "missing"}
    except OSError:
        return {"status": "unavailable"}
    except (ValueError, UnicodeError, RecursionError):
        return {"status": "invalid"}


def default_directory() -> Path:
    # Windows default only. Redirected Saved Games and custom paths use --journal-dir.
    return Path.home() / "Saved Games" / "Frontier Developments" / "Elite Dangerous"


class JournalReader:
    """Bounded incremental read of the newest modern journal, with volatile cursor.

    This is an observation, not proof of a running game or live-galaxy eligibility.
    Continuity is retained only for a verified adjacent part of the same session.
    """
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.path: Path | None = None
        self.identity: tuple[int, int] | None = None
        self.offset = 0
        self.discarding = False
        self.observation = Observation()
        self.inventory = ShipInventory()

    def _reset(self, path=None, identity=None):
        self.path = path
        self.identity = identity
        self.offset = 0
        self.discarding = False
        self.observation = Observation()
        self.inventory = ShipInventory()

    def _continuous(self, newest: Path, stream) -> bool:
        if self.path is None or self.discarding or self.observation.shutdown_observed:
            return False
        old_session, old_part, _ = self.path.name.rsplit(".", 2)
        session, part, _ = newest.name.rsplit(".", 2)
        if old_session != session or int(part) != int(old_part) + 1:
            return False
        try:
            old = self.path.stat()
            if (old.st_dev, old.st_ino) != self.identity or old.st_size != self.offset:
                return False
            line = stream.readline(MAX_LINE + 1)
            if len(line) > MAX_LINE or not line.endswith(b"\n"):
                return False
            header = json.loads(line)
            return (isinstance(header, dict) and header.get("event") == "Fileheader"
                    and type(header.get("part")) is int and header["part"] == int(part)
                    and bool(self.observation.game_version)
                    and header.get("gameversion") == self.observation.game_version)
        except (OSError, ValueError, UnicodeError, RecursionError):
            return False
        finally:
            stream.seek(0)

    def poll(self) -> dict:
        try:
            candidates = (p for p in self.directory.iterdir()
                          if JOURNAL_NAME.fullmatch(p.name) and p.is_file())
            # Numeric part ordering avoids part 100 sorting before part 99.
            newest = max(candidates, key=lambda p: (p.name.rsplit(".", 2)[0],
                         int(p.name.rsplit(".", 2)[1])), default=None)
            if newest is None:
                self._reset()
                return self.snapshot("no_journal")
            with newest.open("rb") as stream:
                stat = os.fstat(stream.fileno())
                identity = (stat.st_dev, stat.st_ino)
                if newest != self.path:
                    retained = (self.observation, self.inventory) if self._continuous(newest, stream) else None
                    self._reset(newest, identity)
                    if retained is not None:
                        self.observation, self.inventory = retained
                elif identity != self.identity or stat.st_size < self.offset:
                    self._reset(newest, identity)
                stream.seek(self.offset)
                remaining = MAX_READ
                while remaining >= MAX_LINE + 1:
                    start = stream.tell()
                    line = stream.readline(MAX_LINE + 1)
                    remaining -= len(line)
                    if not line:
                        break
                    complete = line.endswith(b"\n")
                    if self.discarding or len(line) > MAX_LINE:
                        self.discarding = not complete
                        self.offset = stream.tell()
                        continue
                    if not complete:
                        # A game write may be in progress. Retry from its beginning.
                        self.offset = start
                        break
                    self.offset = stream.tell()
                    try:
                        event = json.loads(line)
                    except (ValueError, UnicodeError, RecursionError):
                        continue
                    if isinstance(event, dict):
                        previous_commander = self.observation.commander
                        self.observation.accept(event)
                        if previous_commander != self.observation.commander:
                            self.inventory = ShipInventory()
                        if not self.observation.shutdown_observed or event.get("event") == "Shutdown":
                            self.inventory.observe(event, self.observation.commander)
                # Resolve only after all available journal entries have been read.
                # A still-unread mutation might otherwise invalidate the reference.
                if stream.tell() == self.offset and os.fstat(stream.fileno()).st_size == self.offset:
                    self.inventory.resolve(self.directory)
                return self.snapshot("observed", unread=stat.st_size > self.offset)
        except OSError:
            # Do not serve previously observed identity as a fresh successful read.
            return self.snapshot("unavailable")

    def snapshot(self, status: str, unread: bool = False) -> dict:
        return {"status": status, "historicalOnly": True, "liveGalaxyVerified": False,
                "unread": unread, "observation": asdict(self.observation)
                if status == "observed" else None,
                "dashboard": status_snapshot(self.directory),
                "inventory": self.inventory.snapshot() if status == "observed" else None}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal-dir", type=Path, default=default_directory())
    args = parser.parse_args()
    result = JournalReader(args.journal_dir).poll()
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result["status"] == "observed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
