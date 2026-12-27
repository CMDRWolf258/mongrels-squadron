# Resource and telemetry audit — Scout journal polling (2026-12-27)

Owner-approved additional performance/efficiency work following Scout 378 / Advanced HUD 279. First demonstrated hot path: the regular journal poll enumerated and checked every matching historical journal file twice whenever the reader was already following the newest file. The second list reconstructed a replay suffix the caller did not use. As the journal directory grows, both repeated metadata checks and Path object construction scale with unrelated historical logs.

## Scoped change

- Use directory-entry file classification (normally metadata already returned by the enumeration) and keep only matching filenames until the chosen current/replay paths are needed. Matching directories remain excluded. Follow symlinks as the previous Path.is_file did, falling back to the prior error policy if entry classification raises OSError.
- Retain full fresh enumeration on **every** poll. Do not cache a directory, throttle or delay detection of a new part/session, or change numeric part ordering. Skip building the replay suffix only if the reader already follows the newest path. Cold recovery or a different newest path still enumerates its bounded replay suffix and retains the existing duplicate, gap, byte-limit and part-order rules.
- Continue the actual open, fstat identity/size validation, partial-write, timestamp, continuity and clean shutdown/restart checks. No journal event processing, freshness lease, authority, polling cadence, direct 200 ms Status.json path, mining, website reporting, Surveyor or HUD runtime change. The ordinary scan can still cost more on filesystems requiring a separate metadata check per directory entry.

## Repeatable isolated measurement

Exact baseline main 20bee13d670ee4d85f673fd34ce2a3bfb89878f5, journal_reader.py Git blob 61069aa76fdc7d788d2c906ab19ba90579552bb7. Same standard-library benchmark script in both source states on the same Linux Python 3.12.16 environment. One mock-counted poll separate from 40 uninstrumented, steady-state full JournalReader.poll calls per size; all results equal the initial snapshot. Synthetic historical empty files, one current valid fixture journal and one newer matching-name directory. No actual player logs, credentials, network, system resources or live game used.

| Historical files | Median wall ms before → after | p95 wall ms before → after | Median process CPU ms before → after | Path.is_file calls before → after |
|---|---:|---:|---:|---:|
| 100 | 0.963 → 0.247 | 1.424 → 0.714 | 0.964 → 0.249 | 204 → 0 |
| 1,000 | 8.923 → 1.036 | 11.145 → 1.313 | 8.926 → 1.037 | 2,004 → 0 |
| 5,000 | 47.050 → 4.924 | 69.424 → 6.489 | 47.050 → 4.926 | 10,004 → 0 |

At 5,000 historical files, this fixture removes ~89.5% of median poll processing time; the prior two Path.iterdir enumerations become one os.scandir call. Path.is_file counts are not kernel I/O counters. These are measured local fixture results, not Windows application CPU utilization, in-game FPS, latency through the complete telemetry chain, or a measurement of Wolf's directory. The real production reader also performs other enabled service work; do not extrapolate the reduction to total Scout workload.

Reproduce on the same machine and source trees with `python scripts/benchmark_standalone_scout_journal.py` (default 100/1000/5000 files and 40 polls; optional --files and --polls). The script creates its own temporary synthetic directory. It has no production dependencies or credentials and does not contact the game or website. No absolute time threshold in CI.

## Qualification

The existing full journal fixture passes on exact baseline and changed source. Added permanent deterministic work-budget assertion with 256 historical files: each of three steady polls has precisely one scandir, zero replay-suffix builds and no per-journal Path.is_file calls; unchanged snapshots equal prior observation. Confirmed the added test fails on exact baseline and passes on the candidate, including live append, newly visible next part, retained valid identity, same-path replacement, removed newest path and a matching-name directory. Existing journal suite covers numeric part sorting, malformed and split append, bounded cold recovery, sidecar continuity, persistent Surveyor and clock guards, ship/cargo/material/engineer observations and direct Rhino login/dock continuity. Full Windows, frozen Scout and integration qualification still required before distribution.

## Next bounded audit step

Measure the full isolated Scout/HUD/Controller process tree and the observation-to-frame pipeline with existing fixture drivers; compare idle, ten overlays with changing telemetry and a long-run scenario. Distinguish dispatch counts, latency and actual sampled resource use. No blind telemetry throttling, shared mutable cache, or new production high-frequency diagnostics. Actual Serenity/laptop game frame time, GPU and live Rhino deposit sharing require owner-machine evidence; no game validation inferred from this benchmark.
