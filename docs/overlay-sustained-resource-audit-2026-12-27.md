# Sustained native renderer resource audit — 2026-12-27

## Scope

Test-only addition, no runtime, installer contents, overlay timing, animation,
Scout journal, bridge, or reporting changes. The existing ten-instrument
native Windows qualification has a short changing-alert resource sample and
exact DOM/visibility acknowledgements, per-window render dispatch counts,
expiry, restoration, EOF, and production health verification. Keep those.
Extend the **production health wire mode** ten-window run on Windows source CI
with the optional `--sustained-resource-report` path. Default package
qualification is unchanged. This avoids diagnostic stdout work contaminating
the prolonged process-tree resource measurements.

Representative combat-profile set: navigation, own status, target, hold,
Scout board, nearby Scout jobs, local intelligence, faction alerts, order
alerts, bounties. Synthetic observations only; not a simulation of live Rhino
mining, a game FPS test, or a diagnosis of the owner's flicker.

- 20 s healthy connected idle: repeatedly send identical validated fresh
  snapshots, at representative 200 ms intervals (no conflation with expiry).
- 30 s connected active: alternate the own-ship fuel value every 2 s, keep
  other instruments unchanged. Every 2 s active interval must report settled
  verified health after allowing the GUI tick to respond. No unexpected
  loss of health/visibility in the other nine instruments.
- 20 s connected idle after activity.
- Two deliberate explicit offline/online cycles and one no-frame expiry/
  recovery cycle. Require two consecutive fresh health observations of all
  ten hidden/settled and subsequently visible/verified/settled. Navigation
  proof must match. Measured transition times include confirmation over the
  health channel, not exact visual latency or the owner's incident timing.
- 15 s connected idle after recovery.

Sample actual renderer process tree every 500 ms, with per-identity CPU
deltas, min/max process counts and observed churn, summed RSS and, when every
process exposes it, Windows private committed bytes. Robust disjoint endpoint
medians and trends are descriptive; do not gate on CI timing, RSS, private
bytes or arbitrary resource thresholds. Sum RSS can double-count shared
pages. Short-lived processes may be missed; only overlapping identities
contribute CPU. No GPU/system-wide attribution or guarantee of absence of
memory leaks. Track sampling errors. Producer gaps, heartbeat gaps, missing
heartbeats, any unexpected unverified/hide event, or no settled active
interval fail the qualification. Deliberately changing own status may be
pending between GUI callbacks; loss of unrelated instrument health may not.

The health channel reports real renderer/DOM verification at each heartbeat,
not continuous pixels and not exact value proof for every non-navigation
panel. Existing diagnostic DOM value checks and dispatch counters still run
as separate qualification, not included in the resource phase timings.

## Reproduce

```sh
python scripts/test-overlay-sustained-probe.py
python scripts/test-overlay-unified-preview.py --sustained-resource-report overlay-sustained-resource-report.json
```

Second command requires existing Windows Qt dependencies and native test
environment. Report is printed as JSON and uploaded by source CI. Locally
the deterministic accounting test and Python syntax pass on Linux; native
Windows results must come from CI. No actual user telemetry or production
credentials are read or uploaded.
