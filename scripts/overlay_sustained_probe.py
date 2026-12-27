"""Test-only sustained resource/health probe. No game, production data or GPU attribution."""
from collections import deque
from pathlib import Path
from statistics import median
import json
import time

import psutil
from renderer_health import HealthLease, HEALTH_TTL

PERIOD = .2                    # same representative five updates/sec as the live bridge
SAMPLE_PERIOD = .5


class RecordingLease(HealthLease):
    """Keep every observed heartbeat, not just the last heartbeat at sample time."""
    def __init__(self, expected, **kwargs):
        super().__init__(expected, **kwargs)
        self.history = deque(maxlen=512)
        self.dropped = 0

    def push(self, raw):
        if not super().push(raw):
            return False
        with self.lock:
            if len(self.history) == self.history.maxlen:
                self.dropped += 1
            self.history.append((self.received, self.sequence,
                                 {k: dict(v) for k, v in self.rows.items()}))
        return True

    def observations(self):
        with self.lock:
            return list(self.history)


def ready(rows, keys, proof):
    return all(k in rows and rows[k]["loaded"] and rows[k]["visible"]
               and rows[k]["verified"] and not rows[k]["pending"]
               and (k != "navigation" or rows[k].get("proof") == proof)
               for k in keys)


def hidden(rows, keys):
    return all(k in rows and rows[k]["loaded"] and not rows[k]["visible"]
               and not rows[k]["verified"] and not rows[k]["pending"] for k in keys)


def sample_tree(root):
    """Windows private bytes where available; never substitute summed RSS."""
    now = time.monotonic()
    processes = {}
    errors = 0
    for proc in [root] + root.children(recursive=True):
        try:
            with proc.oneshot():
                identity = (proc.pid, proc.create_time())
                cpu = proc.cpu_times()
                mem = proc.memory_info()
            processes[identity] = (cpu.user + cpu.system, mem.rss, getattr(mem, "private", None))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            errors += 1
    return now, processes, errors


def resource_summary(samples):
    if len(samples) < 2 or any(not s[1] for s in samples):
        raise AssertionError("incomplete resource samples")
    times = [s[0] for s in samples]
    assert times[-1] > times[0]
    sizes = [len(s[1]) for s in samples]
    rss = [sum(v[1] for v in s[1].values()) / 1048576 for s in samples]
    private = [sum(v[2] for v in s[1].values()) / 1048576 if
               all(v[2] is not None for v in s[1].values()) else None for s in samples]
    cpu = 0
    observed_seconds = 0
    added = removed = 0
    for (t0, before, _), (t1, after, _) in zip(samples, samples[1:]):
        common = before.keys() & after.keys()
        if t1 > t0 and common:
            cpu += sum(max(0, after[k][0] - before[k][0]) for k in common)
            observed_seconds += t1 - t0
        added += len(after.keys() - before.keys())
        removed += len(before.keys() - after.keys())

    def memory(values):
        if any(x is None for x in values):
            return None
        # Robust endpoint medians; not a leak test. Use disjoint windows.
        n = min(5, len(values)//2)
        start, end = median(values[:n]), median(values[-n:])
        duration = median(times[-n:]) - median(times[:n])
        return {"initial_median_mib": round(start, 2), "final_median_mib": round(end, 2),
                "peak_mib": round(max(values), 2), "endpoint_delta_mib": round(end-start, 2),
                "endpoint_trend_mib_per_min": round((end-start)*60/duration, 2) if duration > 0 else None}

    return {"samples": len(samples), "sample_span_seconds": round(times[-1]-times[0], 3),
            "sampling_errors": sum(s[2] for s in samples),
            "cpu_observed_seconds": round(observed_seconds, 3),
            "cpu_core_equivalents": round(cpu/observed_seconds, 3) if observed_seconds else None,
            "summed_rss": memory(rss), "summed_private_bytes": memory(private),
            "min_processes": min(sizes), "max_processes": max(sizes),
            "observed_processes_added": added, "observed_processes_removed": removed}


def phase_health(history, start, end, keys, proof, changing=()):
    records = [(t, seq, rows) for t, seq, rows in history if start <= t <= end]
    required = set(keys)-set(changing)
    times = [start] + [t for t, _, _ in records] + [end]
    return {"heartbeats": len(records),
            "max_heartbeat_gap_seconds": round(max(b-a for a,b in zip(times,times[1:])), 3),
            "missed_heartbeat_sequences": sum(max(0, b[1]-a[1]-1) for a,b in zip(records,records[1:])),
            "unexpected_unverified_heartbeats": sum(not ready(r, required, proof) for _,_,r in records),
            "all_windows_verified_heartbeats": sum(ready(r, keys, proof) for _,_,r in records),
            "unexpected_hidden_heartbeats": sum(any(not r[k]["visible"] for k in required) for _,_,r in records)}


def run_sustained_probe(proc, send, payload, keys, lease, destination):
    """Run only on explicitly requested source/installed qualification, using production wire mode."""
    from frame_transport import OFFLINE
    from takeover_evidence import proof_for
    assert len(keys) == 10 and isinstance(lease, RecordingLease)
    keys = set(keys)
    proof = proof_for(payload)
    assert proof
    root = psutil.Process(proc.pid)
    report = {"schema": 1, "event": "unified_sustained_resource",
              "windows": len(keys), "frame_period_seconds": PERIOD,
              "sample_period_seconds": SAMPLE_PERIOD, "logical_cpus": psutil.cpu_count(),
              "phases": {}, "recoveries": [], "limitations": [
                  "Synthetic native renderer only; process tree excludes the game, Scout, HUD producer and GPU.",
                  "Summed RSS can double-count shared pages; Windows private bytes are private committed bytes, not resident RAM.",
                  "CPU uses only overlapping process identities; short-lived processes may be missed.",
                  "Heartbeat verification is reported renderer/DOM state, not continuous pixel observation.",
                  "Endpoint memory trends describe these bounded phases, not proof of a long-session leak or its absence.",
              ]}

    def check_alive():
        if proc.poll() is not None or lease.closed:
            raise AssertionError("renderer exited or health channel closed")
        assert not lease.dropped, "health recording capacity exceeded"

    def hold(label, seconds, packet, *, changing=()):
        start = time.monotonic()
        next_send = next_sample = start
        end = start + seconds
        samples, sends = [], []
        while time.monotonic() < end:
            check_alive()
            now = time.monotonic()
            if now >= next_send:
                send(packet(now-start))
                sent = time.monotonic()
                sends.append(sent)
                # No burst of queued stale frames after a slow sample.
                next_send = max(next_send+PERIOD, sent)
            if now >= next_sample:
                samples.append(sample_tree(root))
                next_sample = max(next_sample+SAMPLE_PERIOD, time.monotonic())
            time.sleep(max(0, min(.02, next_send-time.monotonic(), next_sample-time.monotonic())))
        stop = time.monotonic()
        check_alive()
        history = lease.observations()
        health = phase_health(history, start, stop, keys, proof, changing)
        if changing:
            # Each 2s active interval must produce a settled all-panel
            # heartbeat after allowing the input to reach the GUI tick.
            # This measures claimed renderer health, not exact fuel text.
            health["active_intervals"] = int(seconds/2)
            health["settled_active_intervals"] = sum(
                any(start+i*2+.4 <= at < start+(i+1)*2 and ready(rows, keys, proof)
                    for at, _, rows in history)
                for i in range(health["active_intervals"]))
        gaps = [b-a for a,b in zip([start]+sends, sends+[stop])]
        row = {"elapsed_seconds": round(stop-start, 3), "frames_sent": len(sends),
               "max_send_gap_seconds": round(max(gaps), 3), **resource_summary(samples), **health}
        report["phases"][label] = row
        # Fail on broken liveness or loss of an unrelated instrument, not
        # arbitrary CPU/memory thresholds from a shared CI runner.
        assert max(gaps) < 5, (label, "producer gap reached frame expiry", row)
        assert row["heartbeats"] >= 2 and row["max_heartbeat_gap_seconds"] < HEALTH_TTL, (label, row)
        assert not row["missed_heartbeat_sequences"] and not row["unexpected_unverified_heartbeats"], (label, row)
        assert row["all_windows_verified_heartbeats"] > 0, (label, "no all-window settled heartbeat", row)
        if changing:
            assert row["settled_active_intervals"] == row["active_intervals"], (label, "active interval did not settle", row)

    def transition(packet, predicate, *, no_send=False, timeout=12):
        started = time.monotonic()
        # Only accept a subsequent heartbeat sampled after initiating this transition.
        history = lease.observations()
        previous = history[-1][1] if history else 0
        deadline = started + timeout
        while time.monotonic() < deadline:
            check_alive()
            if not no_send:
                send(packet)
            recent = lease.observations()[-2:]
            # Two subsequent consecutive observations, not a stale row or
            # a single transitional heartbeat. Latency includes confirmation.
            if len(recent) == 2 and recent[1][1] == recent[0][1]+1 and all(
                    seq > previous and at >= started and predicate(rows)
                    for at, seq, rows in recent):
                return round(recent[-1][0]-started, 3)
            time.sleep(PERIOD)
        raise AssertionError(("health transition timed out", no_send, lease.snapshot()))

    def fuel_frame(value):
        own = payload["own"]
        return {**payload, "own": {**own, "status": {**own["status"], "fuelMain": value}}}

    steady = lambda _: payload
    active = lambda elapsed: fuel_frame(9 if int(elapsed/2)%2 == 0 else 10)
    all_ready = lambda r: ready(r, keys, proof)
    all_hidden = lambda r: hidden(r, keys)
    try:
        # Allow initial load/fitting to settle. Each hold still records
        # every 500ms heartbeat, even when the sampler is between samples.
        transition(payload, all_ready)
        hold("connected_idle", 20, steady)
        hold("active_own_ship", 30, active, changing=("own",))
        transition(payload, all_ready)
        hold("connected_idle_after_activity", 20, steady)
        for kind in ("explicit_offline", "explicit_offline", "frame_expiry"):
            loss = transition(OFFLINE, all_hidden, no_send=(kind == "frame_expiry"))
            recovery = transition(payload, all_ready)
            report["recoveries"].append({"kind": kind, "observed_loss_seconds": loss,
                                         "observed_recovery_seconds": recovery})
        hold("connected_idle_after_recovery", 15, steady)
        report["ok"] = True
    except BaseException:
        report["ok"] = False
        raise
    finally:
        destination = Path(destination)
        destination.write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
        print(json.dumps(report), flush=True)
