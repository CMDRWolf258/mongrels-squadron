# Windows sustained ten-overlay resource results — 2026-12-27

Actual source native Windows Qt production health-mode qualification
[run 52181510707](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52181510707),
PR [#754](https://github.com/CMDRWolf258/mongrels-squadron/pull/754),
exact head `7fc7f1be411fbb801610dc62ab794e7bb6581415`.
Downloaded `overlay-qt-report` artifact 18003624089 (4,140 bytes);
verified ZIP SHA-256
`637a928400abd3efe0cd0853ce3017e647c2bd6901b46931b09484e6cdc1a3b6`.
Actual `overlay-sustained-resource-report.json` reports ok=true, four logical
CPUs, 10 configured native windows. [Method and limits](overlay-sustained-resource-audit-2026-12-27.md).

| Phase | seconds | Frames sent | Samples | Verified/observed heartbeats | CPU-core equivalents | Peak summed RSS MiB | Windows private bytes: start → end median MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Connected idle | 20 | 100 | 40 | 40/40 | 0.046 | 868.69 | 388.12 → 386.62 |
| Active Own Ship | 30 | 150 | 60 | 59/59 | 0.012 | 863.73 | 386.71 → 387.79 |
| Idle after activity | 20 | 100 | 40 | 40/40 | 0.000 (rounded) | 863.72 | 387.80 → 387.82 |
| Idle after recovery | 15 | 75 | 30 | 30/30 | 0.069 | 891.62 | 398.64 → 395.96 |

15/15 changing-fuel intervals settled. 425 frames/169 verified heartbeats
over 85 measured connected seconds; zero missed heartbeat sequences, zero
unexpected hidden/unverified heartbeat samples, zero sampled process-tree
errors. All phases min/max process count 11, zero observed identities
added/removed. Max observed heartbeat gap 0.516 s and producer gap 0.204 s.
Windows private committed bytes fell in the initial and final idle phases,
rose slightly during activity (+1.08 MiB) and remained ~7.84 MiB higher at
the final median versus initial. This is neither an unbounded growth finding
nor proof of no leak. RSS can double count shared pages; private committed
bytes are not resident RAM. CPU sample resolution/runner variability matter;
do not infer the active phase is intrinsically cheaper than idle.

| Intentional loss/recovery stimulus | Observed confirmed loss | Observed confirmed restoration |
|---|---:|---:|
| Explicit offline 1 | 0.953 s | 1.328 s |
| Explicit offline 2 | 0.922 s | 0.828 s |
| Stop sending until frame expires | 5.984 s | 0.906 s |

Observed transition times include two consecutive 500 ms heartbeats; not
exact visual/pixel latency. No claim about Wolf's real recurring flicker or
live Rhino archive shares. This is a synthetic representative combat-profile
native process-tree test, not game/Scout/HUD producer/GPU or long-hour
resource monitoring, nor a same-workload comparison with the older short
diagnostic source/package test. No runtime optimization or release is
justified solely by this sample. Retain probe for final comparative and
longer runs if an actual renderer resource symptom warrants them.
