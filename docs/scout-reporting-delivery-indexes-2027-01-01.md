# Scout delivery outbox: indexed idle claims

Baseline: `6751cffa4ebbc4dc95a7203d991cce4cdbb8868b`.

The reporting outbox deliberately retains acknowledged report identities and
receipts, including when payloads have been archived. With a large settled
history, an idle current-run claim or the market-only lane could repeatedly
scan that history. The restricted lane must still respect deferred receipts
across the same account/scope; optimizing just the run lookup is insufficient.

Added three SQLite-maintained indexes at existing outbox initialization:

- `delivery_reports_run`: reports by run.
- `delivery_market_run`: reports by run, only market reports.
- `delivery_deferred_due`: receipts by reason and due time, only deferred receipts.

These are additive, idempotent indexes, not a new ledger or schema version.
The existing claim transaction, report priority, owner/scope isolation,
shared backoff, retry rules, archive integrity checks and receipts are unchanged.
No history is deleted and no additional external reporting is enabled.

## Synthetic measurement

Same 50,000 acknowledged non-market records in one historic run under the
same owner and scope; current run is empty. SQLite on Linux, warmed cache,
25 actual claim calls per scenario. Reproduce with
`python scripts/benchmark_scout_delivery_indexes.py --source-root PATH_TO_SCOUT_SOURCE`
against the baseline and candidate. No player journal, website request,
game client or live database is used.

| Idle claim | Baseline median / p95 (ms) | Candidate median / p95 (ms) | Baseline / candidate VM instruction lower bound |
| --- | ---: | ---: | ---: |
| Current run, normal | 3.355 / 4.009 | 0.010 / 0.019 | 150,100 / 0 |
| Current run, market-only | 7.149 / 11.316 | 0.017 / 0.071 | 300,100 / 100 |
| Resumed scope, normal | 31.759 / 42.484 | 33.029 / 43.843 | 1,550,000 / 1,350,100 |
| Resumed scope, market-only | 9.637 / 11.643 | 0.015 / 0.051 | 600,000 / 100 |

VM counts are sampled in blocks of 100 instructions; zero means fewer than
100, not zero work. Index initialization including the existing migration
work took about 126 ms versus 82 ms on the synthetic old database, adding
581,632 allocated bytes. Real cost varies by history, SQLite version and
hardware. The full resumed-scope normal lane still scales with history and
the small measured wall-time increase in that scenario is not an improvement.
Capacity accounting and its archive checks are intentionally unchanged.

## Regression coverage

The existing full-outbox restart regression removes the new indexes from a
populated database, reopens it through real Scout initialization, verifies
the unchanged schema version and settled report/receipt counts, and tests
the current-run and restricted resumed idle claims with a deterministic
SQLite instruction budget rather than a wall-clock threshold. It then
continues normal capture/delivery and checks the archived source identity,
payload and exact acknowledgment counts. Existing cutover tests exercise
market priority, account-wide shared backoff, review and interrupted receipts,
same-owner restart, excluded receipts and fresh dock capture.

This is a query-efficiency improvement, not a change to EDDN transport or
a claim of improved in-game performance. Real gameplay validation remains
deferred.
