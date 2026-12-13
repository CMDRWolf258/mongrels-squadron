"""Read-only standalone Scout journal foundation. No EDMC or network dependency."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, asdict
import json
import os
from pathlib import Path
import re


MAX_LINE = 256 * 1024
MAX_READ = 1024 * 1024
JOURNAL_NAME = re.compile(r"Journal\.\d{4}-\d{2}-\d{2}T\d{6}\.\d+\.log\Z", re.I)


@dataclass
class Observation:
    commander: str = ""
    system: str = ""
    ship: str = ""
    timestamp: str = ""
    game_version: str = ""
    last_event: str = ""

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
            if kind == "LoadGame" and self.commander:
                self.ship = text(event.get("Ship"))
        elif kind in {"Location", "FSDJump", "CarrierJump"} and self.commander:
            self.system = text(event.get("StarSystem"))
        self.last_event = kind[:100]
        self.timestamp = text(stamp)


def text(value) -> str:
    return value[:256] if isinstance(value, str) else ""


def default_directory() -> Path:
    # Windows default only. Redirected Saved Games and custom paths use --journal-dir.
    return Path.home() / "Saved Games" / "Frontier Developments" / "Elite Dangerous"


class JournalReader:
    """Bounded incremental read of the newest modern journal, with volatile cursor.

    This is an observation, not proof of a running game or live-galaxy eligibility.
    On file changes we discard context rather than assume identity across sessions.
    """
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.path: Path | None = None
        self.identity: tuple[int, int] | None = None
        self.offset = 0
        self.discarding = False
        self.observation = Observation()

    def _reset(self, path=None, identity=None):
        self.path = path
        self.identity = identity
        self.offset = 0
        self.discarding = False
        self.observation = Observation()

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
                if newest != self.path or identity != self.identity or stat.st_size < self.offset:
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
                        self.observation.accept(event)
                return self.snapshot("observed", unread=stat.st_size > self.offset)
        except OSError:
            # Do not serve previously observed identity as a fresh successful read.
            return self.snapshot("unavailable")

    def snapshot(self, status: str, unread: bool = False) -> dict:
        return {"status": status, "historicalOnly": True, "liveGalaxyVerified": False,
                "unread": unread, "observation": asdict(self.observation)
                if status == "observed" else None}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal-dir", type=Path, default=default_directory())
    args = parser.parse_args()
    result = JournalReader(args.journal_dir).poll()
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result["status"] == "observed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
