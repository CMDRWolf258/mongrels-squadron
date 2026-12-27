# Scout reporting display-summary optimization — 2026-12-27

## Scope

This is a read-only presentation optimization following the long-session reporting
measurement in PR #755. Baseline main 195dccdf88e63be63e24bed1026c67775fd8f85c;
baseline live_reporting.py blob 0bc18a5f669665f311d5d2b5c4d3f22f37c33ab4.
The desktop polls for a reporting summary; before this change it repeated
historical aggregate queries even when the database was unchanged.

The live capture retains a detached copy of its display-only report counts,
receipt-state totals, awaiting-receipt count and global outbox state totals.
The key includes exact SQLite connection identity, run, scope, resume mode,
owner and the exact claim-scope predicate and parameters. Every eligible call
checks connection total_changes, main.schema_version and main.data_version:
own changes, schema changes and commits by other connections invalidate the
cache. Ten seconds on a monotonic clock is a maximum interval before a full
read, not a ten-second delay for showing updates. Open transactions, absent
connection/run, metadata-check failure and reconnects cannot reuse a cached
result. Cache entries are discarded before SQL that may fail; failed full reads
still propagate as before. The cached dictionaries are copied before returning.
The fixture base capture is not cached; one redundant current-run count that
was overwritten by the scoped count was removed.

A revision check after an aggregate refresh prevents retaining a read that
raced with an external commit; one bounded retry is allowed. If revisions
continue moving, return the uncached SQL projection with the same best-effort
multi-query semantics as before. This adds neither a snapshot transaction nor
a writer lock. A commit just after a revision check is visible on the next
poll. The periodic full read also bounds reuse if a failure cannot be
observed through the revision metadata. Reporting status, connection, gate,
ownership and live ship telemetry remain evaluated on each call. No raw
payload, timestamp, receipt decision or authorization is cached. The code
uses the existing single journal executor. No schema change, data migration,
network change, delivery claim/order/retry, capacity, cursor or pacing
change. The optimization cannot guarantee resolution of in-game HUD flicker.

## Synthetic benchmark

Exact baseline and candidate method bodies extracted by
scripts/benchmark_scout_outbox_history.py; same temporary SQLite schema,
archived acknowledged reports with owner and run records, two resume modes,
40 measurements per size after five warm-up calls. Local Linux Python 3.12,
not Windows gameplay measurements. Median and p95 in milliseconds, first
paired run (resume enabled):

| Archived reports | Baseline median / p95 | Candidate unchanged revision median / p95 | Candidate forced refresh median / p95 |
|---:|---:|---:|---:|
| 100 | 0.157 / 1.776 | 0.015 / 0.032 | 0.159 / 0.234 |
| 1,000 | 1.456 / 2.326 | 0.015 / 0.017 | 1.206 / 2.033 |
| 10,000 | 15.142 / 19.103 | 0.016 / 0.017 | 14.947 / 27.113 |
| 50,000 | 82.194 / 92.493 | 0.016 / 0.018 | 76.454 / 83.677 |

Aggregate SQL statements per summary: four previously, zero on a hit
(two metadata PRAGMAs), three on a full refresh (four metadata PRAGMAs).
At 50,000 resume-enabled archived reports the progress-handler lower bound
(1,000-instruction sampling quantum) was 4.6 million VM instructions on an
old summary and below that sampling threshold on a cache hit; this does not
mean no SQLite instructions execute. Idle delivery claim (roughly 29 ms) and
capture usage (roughly 21 ms) still scale with history; neither path is
optimized here. Frequent writes can invalidate the display cache each poll.

A second paired run simulated 40 one-second display polls at 50,000 archived
reports, measuring real query time with SQL tracing in both variants and a
virtual monotonic clock. The writes incremented the actual run cursor column.

| Write frequency | Baseline aggregates / mean ms | Candidate aggregates / mean ms |
|---|---:|---:|
| None | 160 / 79.691 | 12 / 7.738 |
| Every fifth poll | 160 / 78.296 | 24 / 15.378 |
| Every poll | 160 / 84.784 | 120 / 88.883 |

The periodic refresh remains visible even without writes. Under constant
writes there is no hit benefit, and this measurement was slightly slower;
these timings are not an end-to-end latency or CPU savings estimate. The
deterministic query counts are asserted by the benchmark.

## Verification

- New real SQLite regression compares the candidate display summary against
  the prior SQL projection. It detects aggregate execution on hits and covers
  nested dictionary isolation, dynamic gates and live ship telemetry,
  dashboard pending/review counts, local and external receipt-state changes,
  exact-hash resolution and mismatched receipt run, changed owner/run/scope
  and resume mode, transaction rollback/savepoint, DDL, clock expiry/reversal,
  one and repeated racing writes, denied metadata, aggregate read failure,
  closed/reopened connection, and external commits/lock failure with the
  default rollback journal as well as WAL fixtures.
- The full existing local report-cutover regression passes: capture
  boundaries, ownership and delivery gates, durable receipts, outbox recovery
  and ambiguity, desktop integration, restart and mission sync, archive
  capacity, uncertain receipts, slow transport with bridge progress, and
  stop/drain including pre-POST cancellation.
- The new regression is included in the standalone Windows checks workflow.
  Frozen executable qualification and release publication remain separate
  requirements. No live account or gameplay was used for these tests.
