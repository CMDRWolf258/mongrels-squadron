"""Deterministic test-only probe accounting, including identity churn and stale health."""
from pathlib import Path
import os
import sys
import time

import psutil

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/"experiments/overlay-renderer"))
from renderer_health import encode_health
from overlay_sustained_probe import RecordingLease, phase_health, resource_summary, sample_tree

mib = 1048576
a, b, reused = (101, 1.), (102, 1.), (102, 2.)
samples = [
    (0., {a: (1., 100*mib, 80*mib), b: (3., 50*mib, 40*mib)}, 0),
    (1., {a: (1.5, 110*mib, 90*mib), reused: (20., 70*mib, 50*mib)}, 1),
    (3., {a: (2.5, 120*mib, 100*mib), reused: (20.5, 80*mib, 60*mib)}, 0),
]
out = resource_summary(samples)
assert out["cpu_core_equivalents"] == .667, out   # 2 CPU seconds / 3 observed seconds
assert out["observed_processes_added"] == out["observed_processes_removed"] == 1
assert out["cpu_observed_seconds"] == 3 and out["sampling_errors"] == 1
assert out["summed_rss"]["peak_mib"] == 200 and out["summed_rss"]["endpoint_delta_mib"] == 50
assert out["summed_private_bytes"]["peak_mib"] == 160
missing = [(t, {k: (c, r, None if k == a else p) for k, (c, r, p) in rows.items()}, e)
           for t, rows, e in samples]
assert resource_summary(missing)["summed_private_bytes"] is None
root_proc = psutil.Process(os.getpid())
assert (root_proc.pid, root_proc.create_time()) in sample_tree(root_proc)[1]

keys = {"navigation", "own"}
proof = "a"*64
healthy = {"navigation": {"loaded": True, "pending": False, "visible": True, "verified": True, "proof": proof},
           "own": {"loaded": True, "pending": False, "visible": True, "verified": True}}
pending = {**healthy, "own": {**healthy["own"], "pending": True, "visible": False, "verified": False}}
clock = [0.]
lease = RecordingLease(keys, clock=lambda: clock[0])
for i, rows in enumerate((healthy, pending, healthy), 1):
    clock[0] = i*.5
    assert lease.push(encode_health(i, rows))
# Snapshot alone would miss the middle unhealthy row.
assert lease.snapshot() == healthy
history = lease.observations()
idle = phase_health(history, 0., 2., keys, proof)
assert idle["unexpected_unverified_heartbeats"] == idle["unexpected_hidden_heartbeats"] == 1
assert idle["max_heartbeat_gap_seconds"] == .5 and idle["all_windows_verified_heartbeats"] == 2
active = phase_health(history, 0., 2., keys, proof, changing=("own",))
assert active["unexpected_unverified_heartbeats"] == active["unexpected_hidden_heartbeats"] == 0
assert phase_health(history, 0., 4., keys, proof)["max_heartbeat_gap_seconds"] == 2.5
assert phase_health([history[0], history[2]], 0., 2., keys, proof)["missed_heartbeat_sequences"] == 1
assert phase_health(history, 0., 2., keys, "b"*64)["unexpected_unverified_heartbeats"] == 3
assert not lease.push(encode_health(3, healthy)) and lease.closed
assert len(lease.observations()) == 3   # invalid heartbeat is not retained as healthy
print("Sustained probe accounting: Windows private-byte availability, PID identity churn, CPU interval accounting, full health history, active isolation and failure detection passed")
