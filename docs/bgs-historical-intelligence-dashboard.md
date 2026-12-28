# Historical intelligence — owner workspace

Open Wolf BGS Control → Systems → Historical Intelligence. The workspace is read-only. Existing Daily Orders, strategic assessments, squad reporting, payouts, schedulers and game sources are unchanged.

## What is available

- **Sampled archive:** the existing 269-system public repository archive, derived from 11 selected preserved refreshes between September 19 and November 27, 2026. Search exact archived names and choose a range of retained dates; the default is NGC 2546 Sector UZ-G d10-16 if available. The influence chart uses actual retained Mongrel reports on a 0–100% scale. No interpolation of missing reports, no verified tick or live freshness, no work association by name. A singleton has no endpoint delta, and raw provider time is not converted into an assumed UTC observation.
- **Outcome investigations:** an operator can load a prior single outcome preview or a bounded intelligence packet. Comparisons require the underlying outcome engine's exact identity, roster and capture checks. Qualified provider observations, retrieval-only windows and repeated materialized reports are distinguished. A repeated report cannot establish no actual influence change. Typed amounts and source grades remain separate, and held/withdrawn/unassigned evidence is not credited. Counts of missing/withdrawn/unlocated ledger records are explicitly cohort-wide. No observed causal response or model calibration.
- **Reporting health:** an optional imported operator status snapshot (not a live connection) shows fixed pilot slots, gaps, leases, timestamps and available source measurements. Missing source status is unknown; zero is displayed only when measured. No automatic contact, polling, enrollment, collection, dispatch, or reporting.
- **Storage:** local closed SQLite page counts versus candidate ceilings: 512 MiB history, 128 MiB activity, up to 13 MiB reporting; 653 MiB total. The 13 MiB reporting reserve replaces the earlier outbox within the 16 MiB allowance (3 MiB unreserved). This is not measured account utilization, physical provider backups/PITR, free-tier eligibility or a bill guarantee. No new cloud database/binding or acquisition.
- Files are parsed only in the authorized browser's memory and are cleared from the dashboard when explicitly cleared or the existing site access view is revoked. Integrity digests detect corruption; they are not signed authentication. No uploading, persistence, or raw member identities. Avoid importing sensitive files on shared or untrusted devices.

## Offline export

Requires Node 22 with SQLite support, in the repository. Use **closed local**, independently verified history and compact ledger copies; never point at active sources. Keep operator snapshots and output private. No actual user evidence is included in the repository.

Create a JSON request list with one to twelve exact system IDs and capture digest pairs, using real IDs from the relevant local capture receipts, not system name guesses:

```json
[
  {"systemId":"00000000-0000-4000-8000-000000000000","fromCaptureId":"<64-character starting capture digest>","toCaptureId":"<64-character ending capture digest>"}
]
```

```sh
node --experimental-default-type=module scripts/bgs-evidence-dashboard.mjs history.sqlite activity.sqlite requests.json intelligence.json
# Optional final argument: private status snapshot JSON, {"capturedAt": "<UTC ISO timestamp>", "result": <actual reporting status result>}
```

The exporter reads both databases query-only and preserves existing schema/integrity checks; it measures local SQLite pages, builds outcome previews up to 48 hours, and retains recognized held comparisons without invented results. The optional reporting adapter copies only slot/status/timestamps/counts, dropping owner keys, raw events, acknowledgements' hashes, and credentials. The file is exclusive-create, owner permissions where supported, bounded to 2 MiB and limited to twelve comparisons, with nested preview and packet digests. The browser verifies format, digest, no automation flags and typed amounts. It rejects incompatible or corrupted files. The status snapshot's timestamp is operator-supplied and does not establish authenticity.

## Qualification and remaining work

Native smoke uses the actual outcome builder and ledger with explicitly synthetic data, including start-exclusive/end-inclusive timing, 8 reported mission pips, a held query, redaction, unknown-vs-zero, bounds and tamper checks. Browser controller has no network requests or persistent storage; archived data uses the existing shared static archive loader. Full authenticated live browser acceptance is still required; the local Chromium executable is unavailable in the development environment. No remote pilot has been deployed or authorized.

Next: obtain read-only account budget/headroom and explicit owner approval before any isolated native/remote rehearsal or capture/reporting activation. Then direct desktop receipt and durable cursor/repair, CAPI/reconciled sources, historical roster and alias proof, verified remote archive & retention/recovery, and holdout learning only when real observations and sufficient activity coverage exist. No automatic orders, compaction, or additional spend authorized.
