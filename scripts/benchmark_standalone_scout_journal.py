"""Opt-in synthetic local journal poll benchmark; never reads a player's files.

Run the same script in the baseline and candidate source trees on the same
machine. Timings are diagnostic only; the journal regression suite gates
portable operation counts instead of variable wall-clock thresholds.
"""
import argparse
from datetime import datetime, timedelta
import json
import math
import os
from pathlib import Path
import statistics
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from journal_reader import JournalReader


def event(kind, **fields):
    return json.dumps({"event": kind, "timestamp": "2026-12-13T08:00:00Z", **fields}) + "\n"


def measure(count, trials):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for i in range(count):
            day = datetime(2025, 1, 1) + timedelta(seconds=i)
            (root / ("Journal." + day.strftime("%Y-%m-%dT%H%M%S") + ".01.log")).touch()
        current = root / "Journal.2026-12-13T080000.01.log"
        current.write_text(event("Fileheader", gameversion="4.0", part=1) +
                           event("LoadGame", Commander="Pilot", Ship="Type8", ShipID=8, GameMode="Solo") +
                           event("Location", StarSystem="Diaba", SystemAddress=123), encoding="utf-8")
        (root / "Journal.2030-01-01T000000.01.log").mkdir()
        reader = JournalReader(root)
        expected = reader.poll()
        assert reader.path == current and expected["observation"]["commander"] == "Pilot"
        assert expected["unread"] is False
        # Instrument a separate poll so mocks cannot distort the timing sample.
        with patch.object(Path, "is_file", autospec=True, side_effect=Path.is_file) as files, \
                patch.object(Path, "iterdir", autospec=True, side_effect=Path.iterdir) as listings, \
                patch("os.scandir", wraps=os.scandir) as scans:
            assert reader.poll() == expected
            counts = {"pathIsFile": files.call_count, "pathIterdir": listings.call_count,
                      "scandir": scans.call_count}
        wall, cpu = [], []
        for _ in range(trials):
            cpu_start = time.process_time()
            start = time.perf_counter()
            result = reader.poll()
            wall.append((time.perf_counter() - start) * 1000)
            cpu.append((time.process_time() - cpu_start) * 1000)
            assert result == expected
        return {"historicalFiles": count, "trials": trials, "counts": counts,
                "medianMs": round(statistics.median(wall), 3),
                "p95Ms": round(sorted(wall)[math.ceil(.95 * trials) - 1], 3),
                "medianCpuMs": round(statistics.median(cpu), 3)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, nargs="+", default=[100, 1000, 5000])
    parser.add_argument("--polls", type=int, default=40)
    args = parser.parse_args()
    if any(not 0 <= n <= 50000 for n in args.files) or not 1 <= args.polls <= 1000:
        parser.error("Use 0–50000 historical files and 1–1000 measured polls per case.")
    print(json.dumps({"python": sys.version.split()[0], "platform": sys.platform,
                      "scope": "isolated synthetic JournalReader.poll; not game FPS/GPU"}), flush=True)
    for n in args.files:
        print(json.dumps(measure(n, args.polls)), flush=True)
