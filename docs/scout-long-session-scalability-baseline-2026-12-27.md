# Scout long-session scalability baseline — 2026-12-27

No production runtime change. Measurements at main
`4d321b82ca8e9676526e9b78cb4f37b82dcf93c7`.
Reporting is sensitive; these measurements are not grounds to loosen capture,
receipt, retry, ordering, ownership, review or authorization checks.

## SQLite outbox growth

`python scripts/benchmark_scout_outbox_history.py`

Isolated SQLite temporary store using exact extracted methods and table
schemas from `report_cutover.py` blob
`0acd91d91255a1827d27aa35fec912a35461e588` and
`live_reporting.py` blob `0bc18a5f669665f311d5d2b5c4d3f22f37c33ab4`.
Synthetic archived/acknowledged rows in an earlier run of the same owner and
scope, empty current run, no pending deliveries and no live credentials or
transport. Historical archive rows intentionally exceed the active capture
capacity in the stress case; these are not measured owner database sizes.
40 warmed calls per case. VM instruction lower bound (1000-instruction
progress handler quantum), not I/O, syscall count or a full Scout poll.

Desktop source `POLL_MS=1000` and `desktop.py:878-889` call reporting
`after_poll` and `summary` with a live capture; inactive outbox inspection
is already cadence-limited separately. In qualified idle, delivery may claim
when paced and permitted, even if no row is pending. Read-only summary
counts and no-row claim query both scale with history. Capacity check is a
separate capture operation, not included in every idle poll.

Representative second run (Linux Python 3.12.16, units ms):

| Archived rows | Resume cross-run scope | Summary median/p95 | Empty claim median/p95 | Capacity median/p95 | Summary lower-bound VM instructions |
|---:|:---:|---:|---:|---:|---:|
| 100 | no | 0.097/0.157 | 0.012/0.029 | 0.030/0.050 | 4,000 |
| 100 | yes | 0.157/0.267 | 0.051/0.072 | 0.030/0.051 | 10,000 |
| 1,000 | no | 0.618/0.755 | 0.043/0.063 | 0.294/0.348 | 48,000 |
| 1,000 | yes | 1.208/1.545 | 0.461/0.614 | 0.311/0.659 | 92,000 |
| 10,000 | no | 6.385/8.220 | 0.352/0.447 | 3.349/4.282 | 481,000 |
| 10,000 | yes | 12.586/14.346 | 5.007/6.069 | 3.449/4.119 | 920,000 |
| 50,000 | no | 40.255/43.753 | 2.218/2.545 | 19.316/21.004 | 2,400,000 |
| 50,000 | yes | 74.801/77.227 | 27.575/29.621 | 19.329/20.803 | 4,600,000 |

First run resume-mode 10k summary 14.123 ms median, 50k 83.256 ms; similar
deterministic VM counts. Variance between local runs is expected. Do not
assert these costs on Serenity or in a live mining session.

Next narrow opportunity: avoid re-querying unchanged **display-only** outbox
summary aggregates when the exact connection, run, owner/scope, local writes
and external DB writes have not changed. Evaluate local total_changes and
external PRAGMA data_version (including reconnect, rollback, external
resolution, failed read and changed scope). Keep all availability flags,
ship telemetry, event/cursor persistence, claim, capacity, receipt durability,
authorization and actual data reads for commands unchanged. Never retain a
healthy/empty badge across uncertainty. Query plan/index changes for claims
or capacity must be a separate exact behavior/ordering/qualification pass;
no speculative runtime change here.

## Virtual network scheduling

`python scripts/benchmark_scout_network_scheduling.py`

Actual `TelemetryPublisher` and `HudFeedWorker` scheduling classes and constants,
extracted from exact ship_link blob
`00378be31014c9fcf309c343518e5648321a85e0` and hud_website_feed blob
`a72e5125b5d6f53a91435ddfab24f108d6f5e60f`. Inject fake qualification/payload,
one-worker executor and results, virtual clock and 3,600 one-second polls.
No actual HTTP requests. Launch count is **worker launches**, not number
of HTTP requests/bytes (feed workers can do identity + endpoint reads).
Tests single-flight timing and scope rejection, not transport correctness,
live game authorization, or Rhino deposit publication.

| Fixture, each worker | Virtual latency | Launches/hour | Minimum launch gap |
|---|---:|---:|---:|
| Success | 1 s | 60 | 61 s |
| Slow success | 90 s | 24 | 150 s |
| Failure | 1 s | 30 | 121 s |

Injected Rhino context in ship snapshot scheduler for virtual minutes 10–40:
30 launches across the hour, none during that interval. This is expected
ship-only telemetry standby, not a deposit-sharing result. Injected 90 s
website-feed scope switch: no second launch while old request is running,
old result discarded, new scope result accepted. No evidence here for
reducing current network refresh rates. Report delivery separately paces
attempts with 35 s interval and a single in-flight claim; full real
network/recovery acceptance remains a different task.

## Model guidance

Current measurement/design checkpoint: Sol High. For implementing changes
to reporting summary or database reads, recommend Sol Extra High or other
strong reasoning model with careful exact-state parity and failure tests;
independent Codex Astra High/Extra High review when a release-critical
cross-component change warrants it. Do not begin with a delivery-path rewrite.
