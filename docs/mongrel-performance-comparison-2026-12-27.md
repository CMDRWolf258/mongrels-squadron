# Mongrel performance audit — paired integrated comparison (2026-12-27)

## Scope and method

Owner-selected final comparative pass after #752, #753, #754, #755 and #756.
Scout baseline release Build 378, source `17233e9a2c7660956786033d7ca9d833d26a6709`;
HUD baseline Build 279, approval source `7de0291056041631a3595576aca614c3f9005df5`.
Candidate main `771d73ed78fc9654b453b1d11944af2c42754fed` (Scout 383 source,
only context differs from published Scout target). Exact verified changed
source blobs:
- Journal reader old `61069aa76fdc7d788d2c906ab19ba90579552bb7`, new
  `2294d735d030e29a41dc2e666c0c36afb57f8cb5`.
- Live reporting old `0bc18a5f669665f311d5d2b5c4d3f22f37c33ab4`, new
  `941262bf39cb239aa83f6d6ece3b9fafa765f039`.
- HUD old `3670751ce8ad40be16939d80479c70ac19bb1552`, new
  `75b64b65363d85c85986eb78716d442b6a045b86`.

Same local Linux Python 3.12.16 source dependencies (Scout 378→383 production
diff is only the two files above; HUD 279→candidate only the HUD file).
Forty measured serial cycles following five warmups per case. Round 1 old
then new; round 2 new then old. Actual Desktop.read with real journal reader,
recent synthetic append establishes HUD compatibility; live-reporting class
summary against exact extracted schema, synthetic owner/run, acknowledged
historical reports, no delivery; actual HudBridge.publish, real HTTP GET and
JSON decode over an ephemeral 127.0.0.1 port; synthetic heading change and
(in large cases) 100 carriers and 100 exploration bodies injected after
decode; actual MongrelHudApp.controller_state and JSON encode. HUD background
workers disabled; temporary store; no real game, account, external network,
credentials or delivery. The reporting module clock alone is virtual, 1s
between cycles, 10s periodic refresh exercised. Actual cursor-column writes
occur outside measured interval; trace collector counts actual COUNT queries
during measured calls. Large display response ~426 KB after injection; not a
representative assertion about user data. No renderer, scheduled delays,
multithreaded overlap, delivery claim, capture capacity, game FPS or GPU in
this serial test. Uninstrumented wall time not claimed; SQL tracing present
in both variants. Selected downstream semantic digest (report summary,
commander/system, heading, connected, route copy allowed, sites and mining
locations) matches all paired cases, not a full state equality assertion.
Full Controller projection parity and source-cache parity separately tested.

Reproduce with `python scripts/benchmark_mongrel_combined_pipeline.py /path/to/source-tree`
on the same machine, both source trees, each order; preserve source
dependencies and exact baselines. Result JSON lines include mean/median/p95
per stage, aggregate query counts, response size and selected digest.
Post-run harness adds input-bound and count assertions; measured iterations
unchanged. Full rerun of the final harness on candidate passed all four
aggregate-count assertions and reproduced selected semantic digests; included
in raw JSON as candidate-only harness recheck, not a third paired speed claim.
No wall-time CI thresholds.

## Paired results

Times in ms, mean / median / p95 for the serial cycle. Neither run omitted.

### Round 1

| Workload | Baseline mean / median / p95 | Candidate mean / median / p95 | Aggregate SQL old → new |
|---|---:|---:|---:|
| 100 files / 100 reports, unchanged | 4.730 / 4.680 / 6.104 | 9.044 / 8.093 / 15.491 | 160 → 12 |
| 5k files / 50k reports, unchanged | 171.324 / 169.850 / 187.172 | 68.929 / 53.625 / 175.604 | 160 → 12 |
| 5k / 50k, write every fifth | 177.561 / 171.763 / 195.306 | 95.643 / 64.778 / 225.242 | 160 → 24 |
| 5k / 50k, write every poll | 182.944 / 177.645 / 226.032 | 232.848 / 207.209 / 327.661 | 160 → 120 |

### Round 2

| Workload | Baseline mean / median / p95 | Candidate mean / median / p95 | Aggregate SQL old → new |
|---|---:|---:|---:|
| 100 files / 100 reports, unchanged | 5.810 / 5.305 / 9.087 | 3.645 / 3.277 / 5.635 | 160 → 12 |
| 5k files / 50k reports, unchanged | 206.279 / 203.458 / 273.356 | 49.614 / 32.709 / 120.146 | 160 → 12 |
| 5k / 50k, write every fifth | 173.346 / 162.424 / 209.329 | 52.283 / 35.070 / 123.978 | 160 → 24 |
| 5k / 50k, write every poll | 166.207 / 162.802 / 186.953 | 141.741 / 124.017 / 239.165 | 160 → 120 |

The large unchanged or occasional-write median improves in both orders.
Small-history and every-poll-write total medians are mixed; the occasional
write first-run p95 and constantly-writing p95 increased, so no universal
speedup. Candidate full-refresh spikes and host variability remain visible.
Separate Controller repeatable benchmark on current source: full-copy
control 24 vs 17 full copies, all eight response/store/save scenarios passed;
15,996-byte fixture median/p95 29.701/36.756 → 26.027/32.480 ms,
small 1.428/2.658 → 1.334/1.943. This is a controlled full-copy toggle,
not a standalone measurement of total HUD performance. Prior exact
per-hot-path benchmarks remain authoritative for their own workloads.
No need to change claim or capacity authority: previous 50k synthetic costs
~29/21ms respectively are known, but no live evidence establishes benefit
of more complex state-changing work. Preserve network scheduling and
renderer cadence. [Raw measured stage JSON](mongrel-performance-comparison-2026-12-27.json).

## Release acceptance and remaining checks

Scout 383 exact publication verified; HUD official publication requires
fresh successful exact-scope qualification and release receipt under
[performance distribution review](advanced-hud-release-review-2026-12-27-performance-audit.md).
Actual native Windows ten-overlay sustained source qualification retained:
169/169 verified heartbeats, all active intervals settled, no process
identity churn in 85 seconds; not compared against different earlier
diagnostic workload as a percentage or considered a multi-hour leak test.
Owner reports no further flickering since manual Windows clock sync;
clock drift is a stronger suspect, not proven cause, no runtime flicker
fix asserted. Defer Serenity clock-sync reliability troubleshooting
until owner requests it; don't touch PC or relax freshness gates. Live
Rhino deposit sharing and user-machine CPU/GPU/FPS remain unverified.
End the bounded comparative audit; continue cockpit usability and
test live issues when the owner is ready, rather than speculative rewrites.
