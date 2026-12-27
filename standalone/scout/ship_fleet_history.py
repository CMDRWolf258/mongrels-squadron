"""Read-only, bounded recovery of last-known ship observations.

A worker may read journals but never writes the fleet archive, publishes live
evidence, or changes wishlist progress. Only qualified closed Live sessions
for the selected commander are eligible; the desktop commits results on its
own thread, after checking the still-current engineering scope.
"""
from datetime import timedelta
from pathlib import Path
from threading import Event, Thread
from time import monotonic
import json
import re

from activity_history import NAME, MAX_LINE, read_session
from engineer_progress import instant
from ship_engineering import CurrentShipEngineering, MAX_FLEET, validated_fleet_entry

MAX_DIRECTORY = 20000
MAX_FILES = 2048
MAX_BYTES = 512 * 1024 * 1024
MAX_PARTS = 64
MAX_SECONDS = 120
MODES = ("Open", "Solo", "Group")


def _live_version(value):
    # Same conservative game-version contract as JournalReader.live_version.
    match = re.fullmatch(r"(\d{1,3})(?:\.\d{1,9}){1,4}", value.strip()) if isinstance(value, str) and len(value) <= 80 else None
    return bool(match and int(match[1]) >= 4)


def _retain(rows, value):
    """Keep the newest bounded distinct ship observations, not a roster."""
    prior = rows.get(value["shipId"])
    if prior is not None and instant(prior["timestamp"]) >= instant(value["timestamp"]):
        return False
    rows[value["shipId"]] = value
    if len(rows) > MAX_FLEET:
        oldest = min(rows.values(), key=lambda s: (instant(s["timestamp"]), s["shipId"]))
        del rows[oldest["shipId"]]
        return True
    return False


class _Collector:
    gap = False

    def __init__(self):
        self.tracker = CurrentShipEngineering()
        self.rows = {}
        self.eligible = False
        self.truncated = False

    def observe(self, commander, event):
        if event.get("event") == "LoadGame":
            self.eligible = event.get("GameMode") in MODES
        if not self.eligible:
            return
        revision = self.tracker.revision
        self.tracker.observe(event, commander)
        if self.tracker.status == "ready" and self.tracker.revision != revision:
            current = self.tracker.data
            try:
                value = validated_fleet_entry(current)
            except (ValueError, TypeError, RecursionError, UnicodeError, OverflowError):
                self.gap = True
                return
            self.truncated |= _retain(self.rows, value)

    def context(self):
        return (list(self.rows.values()), self.truncated) if self.eligible and not self.gap else None


def scan(directory, active_file, commander, cutoff, *, cancelled=lambda: False, progress=lambda _: None,
         collector_factory=_Collector, retain=_retain, limit_key="shipLimit"):
    """Return detached rows and aggregate coverage; no writes or live status."""
    active_match = NAME.fullmatch(active_file.name)
    if active_match is None or not commander or cutoff is None:
        raise ValueError("No qualified current journal")
    groups = {}
    deadline = monotonic() + MAX_SECONDS
    stats = {"scanned": 0, "qualified": 0, "skipped": 0, "files": 0, "bytes": 0,
             "found": 0, "limited": False, limit_key: False}
    rows = {}

    def stop():
        return cancelled() or monotonic() >= deadline

    for i, path in enumerate(Path(directory).iterdir()):
        if stop() or i >= MAX_DIRECTORY:
            # Enumeration is incomplete; do not claim the newest sessions
            # were visited when the directory limit or deadline was reached.
            stats["limited"] = True
            return [], stats
        match = NAME.fullmatch(path.name)
        if not match or match[1] >= active_match[1]:
            continue
        part = int(match[2])
        group = groups.setdefault(match[1], {})
        group[part] = path if part not in group else None

    for name in sorted(groups, reverse=True):
        if stop() or stats["files"] >= MAX_FILES or stats["bytes"] >= MAX_BYTES:
            stats["limited"] = True
            break
        stats["scanned"] += 1
        parts = groups[name]
        try:
            if (not parts or max(parts) > MAX_PARTS or set(parts) != set(range(1, max(parts) + 1))
                    or any(p is None or p.is_symlink() or not p.is_file() for p in parts.values())):
                raise ValueError("Incomplete journal parts")
            paths = [parts[i] for i in range(1, max(parts) + 1)]
            def signature(p):
                st=p.stat();return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns
            signatures=[signature(p) for p in paths]
            size = sum(st[2] for st in signatures)
            if size <= 0:
                raise ValueError("Empty journal session")
            if stats["files"] + len(paths) > MAX_FILES or stats["bytes"] + size > MAX_BYTES:
                stats["limited"] = True
                stats["skipped"] += 1
                progress(dict(stats))
                continue
            # Count all attempted bytes, including rejected sessions.
            stats["files"] += len(paths)
            stats["bytes"] += size
            with paths[0].open("rb") as stream:
                line = stream.readline(MAX_LINE + 1)
            if len(line) > MAX_LINE or not line.endswith(b"\n"):
                raise ValueError("Incomplete journal header")
            header = json.loads(line)
            version = header.get("gameversion") if isinstance(header, dict) else None
            if not _live_version(version):
                raise ValueError("Not a supported Live journal")
            result = read_session(paths, commander, version, None, cutoff,
                                  preview_factory=collector_factory, max_age=timedelta(days=36500),
                                  max_bytes=size, cancelled=stop)
            if result is None or any(p.is_symlink() or signature(p)!=st for p,st in zip(paths,signatures)):
                raise ValueError("Session could not be verified")
            stats["qualified"] += 1
            values,truncated=result
            stats[limit_key] |= truncated
            for value in values:
                stats[limit_key] |= retain(rows, value)
        except (OSError, ValueError, TypeError, RecursionError, UnicodeError, OverflowError):
            stats["skipped"] += 1
        stats["found"] = len(rows)
        progress(dict(stats))
    if stop():
        stats["limited"] = True
    return list(rows.values()), stats


class FleetScan:
    """One detached background scan. Results are consumed only by its owner."""

    @staticmethod
    def scan(*args, **kwargs):
        return scan(*args, **kwargs)

    def __init__(self, directory, active_file, commander, cutoff):
        self.cancelled = Event()
        self.progress = {}
        self.result = None
        self.thread = Thread(target=self._run, args=(directory, active_file, commander, cutoff),
                             name="Scout fleet recovery", daemon=True)
        self.thread.start()

    def _run(self, directory, active_file, commander, cutoff):
        def update(value):
            self.progress = value
        try:
            rows, stats = self.scan(directory, active_file, commander, cutoff,
                               cancelled=self.cancelled.is_set, progress=update)
            self.result = (rows, stats, False)
        except (OSError, ValueError, TypeError, RecursionError, UnicodeError, OverflowError):
            self.result = ([], {}, True)

    def cancel(self):
        self.cancelled.set()
