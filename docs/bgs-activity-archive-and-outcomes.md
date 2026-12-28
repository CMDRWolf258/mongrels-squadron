# Activity recovery and outcome investigation (dormant candidate)

These are owner/operator tools for local qualification, not production endpoints, an automatic archive schedule, a live activation or a trained BGS model. Existing orders, rewards and reporting remain unchanged.

## Low-storage recovery

The independent saved ledger contains compact event information, not copied game journals. A private source traversal produces a versioned trusted checkpoint: opaque owner roster and latest source sequence/hash, exact counts and chained SHA-256 of ordered logical pages including receipts, corrections, ambiguous records, suppressed aliases and terminal tombstones. It is limited to 256 owners, 16 rows/page, 1 MiB/page, and capped total work; exceeding a bound requires an intentional revision, not truncation. Source sequence/count must be identical before and after the traversal. Operate on a quiesced source or consistent snapshot; future compaction/direct mutations are not allowed during traversal. The source DO exposes only internal candidate checkpoint/page operations; the public fetch remains 404.

Keep the trusted manifest separately from the exported SQLite file. It must come from independently trusted source traversal, never from the backup under verification. Preserve namespace/object/bookmark, export UTC, and explicit complete status. When testing native snapshots:

```bash
node --experimental-default-type=module scripts/bgs-evidence-activity-archive.mjs checkpoint trusted-source.sqlite source-metadata.json trusted-manifest.json
node --experimental-default-type=module scripts/bgs-evidence-activity-archive.mjs verify closed-export.sqlite trusted-manifest.json
node --experimental-default-type=module scripts/bgs-evidence-activity-archive.mjs restore closed-export.sqlite trusted-manifest.json recovered.sqlite
```

Metadata: `{"namespace":"...","object":"...","bookmark":"...","exportedAt":"2026-12-28T00:00:00Z","incomplete":false}`. The operator must independently establish authenticity, source/bookmark coherence, and completeness. The actual DO export metadata and remote retrieval/reconstruction workflow have not been qualified. Native input requires the exact logical ledger schema, integrity and FK checks, closed sidecar-free file and less than 128 MiB. Do not supply a running database. The restore stages and verifies all row contents in a new private temporary native file; only after matching every independently trusted hash/count and integrity check does it publish the new filename using an exclusive link. Existing target/source unchanged. No remote import/activation. A manifest alone cannot authenticate a malicious source or a forged independently trusted checkpoint.

No additional persistent cloud store. An offline cold export occupies approximately the SQLite file size (plus small source manifest); a restore rehearsal temporarily needs a second file. Actual storage, operation, backup and account headroom require separate measurement. Do not schedule backup, duplicate to billable storage, or delete records yet. The 90-day compaction preview and replay-floor policy are still design-only.

## Outcome investigation

```bash
node --experimental-default-type=module scripts/bgs-evidence-outcomes.mjs history.sqlite ledger.sqlite SYSTEM_UUID FROM_CAPTURE_DIGEST TO_CAPTURE_DIGEST private-preview.json
```

Verified, coherent, closed private source exports are the operator prerequisite; the CLI checks SQLite integrity and candidate identity/receipt metadata, but is not an independent source authentication service. Process one requested system and two actual capture receipts at a time, with an at-most 48-hour comparison window. If both reports have a qualified observation clock, use those UTC instants. Otherwise stable exact system address/ID/name and matching endpoint faction roster can support weaker retrieval-window comparisons; materialized revision clocks are never observation timestamps. Compare increasing board generation timestamps within the same capture mode. Repeated report references indicate an unchanged **report**, not an unchanged game. Held identity, contradictory clocks, capture generation conflicts, changed roster, missing evidence, or invalid bounds fail closed; no guessed joins. Endpoint equality is not continuous roster proof. Source review/uncertainty remains explicit.

Reported activity is joined only through exact address and matching normalized system/faction labels from the endpoint roster. Event-clock interval is (start, end], retaining microsecond precision. INF pips, credits and different work kinds/source grades remain separate, with arbitrary-sized integer decimal totals. Retracted/alias/disputed/held/unassigned/excluded/informational components cannot become credited evidence; missing-address counts and known/unknown-date withdrawals are cohort-wide caveats, not assigned to the selected system. Nothing exposes raw owner IDs. No activity detected is not proof of zero activity. Other commanders and opposition are unknown, coverage unknown, and a game tick is NOT established. Output is a private read-only investigation of simultaneous observations, not a causal effectiveness estimate, model calibration row or automatic instruction.

## Remaining work (bounded release sequence)

1. Authenticated, explicitly enrolled source integration, aggregate physical storage and operation limits, direct Scout clock/coverage, enrollment and delivery/backpressure/gap health, historical roster and identity/aliases.
2. Verified account headroom and cost/alerts; obtain explicit owner approval before isolated remote source/evidence/activity export/restore rehearsal. No production bindings/finance/activation. Confirm real recovery of activity state into isolated DO and independently obtained source export/bookmark; native recovery is not a cloud disaster recovery claim.
3. Read-only historical and actual-work dashboard, stable outcome history/coverage UI; add evaluation samples, bounded uncertainty-aware dose/response analysis and holdout replay only when evidence permits. Present cautious estimates explicitly, not automatic orders. 
4. Independently verified archive and correction/replay-floor rehearsals; owner retention approval before real compaction; separate approval to activate capture/reporting and any automatic orders. Controlled pilot and manual overrides, no broad additional audits unless actual failure.
