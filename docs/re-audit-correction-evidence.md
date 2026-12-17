# Focused independent re-audit correction evidence — 2026-12-17

Independent re-audit baseline: `daafdbb746bf56cbc022ad7b24ddd0874209baec`.
Final corrected code baseline: `a09292c65cca188365ee8d3afa31a61826d60527`.
Scope: the five mandatory findings R1–R5 from the supplied 17 December
independent re-audit. R6/R7 are optional and not included. The eight original
findings already independently verified are not reopened except where directly
affected by these corrections. Automated qualification is not independent
acceptance or production readiness.

## Exact correction evidence

| Finding | PR / merge | Evidence and acceptance boundary |
|---|---|---|
| R1 / QA-A,C | #537 / `039af4a4e614616d9953346da8f144f183ab2669` | `lib/frontier.js`, `lib/trade-sale-integrity.js`, `lib/order-activity.js`: unique matching localized historical occurrence and economics, ambiguity/arithmetic review holds on merge and read, no settled ledger changes. `scripts/smoke-scout-trade.mjs` reproduces paid 10M replay, invalid 36M gross, same-second ordinals, repeat/read-only guards. Ambiguous historical evidence requires review, not a guessed translation. |
| R2 / QA-A,C | #537 | Frontier explicit market, provenance and cost exclusions survive Scout enrichment. Both Scout clients allocate sale ordinal before eligibility filtering. `scripts/test-scout-live-trade.py`, `scripts/smoke-standalone-activity-contract.mjs`, `scripts/smoke-scout-trade.mjs`: mixed same-second sales count 7M, ordinary pair 14M, both ingestion orders and retries. |
| R3 | #537 | Confirmed voucher precedence in shared reconciliation. `scripts/smoke-scout-trade.mjs`, `scripts/test-transactional-activity.mjs`: bounty and combat-bond confirmation, replay, amount and durable restart. |
| R4 | #536 / `69907454055b67155f85589d4395305944f0e883` | Exact notices filename permitted by strict updater; `scripts/package_standalone_scout_release.py` invokes actual unpack on actual final ZIP for both channels, checks executable/installer/notices. Previously affected installed clients need a one-time checksum-verified manual same-channel Setup upgrade. |
| R5 / QA-E | #538 / `a09292c65cca188365ee8d3afa31a61826d60527` | `standalone/scout/hud_navigation.py`, `hud_bridge.py`, `operations_view.py`, legacy Scout, HUD and controller: journal age independent of transport, matching route and waypoint, stale read projection, manual/automatic copy guards at owner thread, saved plan not authority. Tests: `scripts/test_standalone_scout_dev_bridge.py`, `scripts/test_standalone_scout_desktop.py`, `scripts/test-scout-route-clipboard.py`, `scripts/test-hud-http-diagnostics.py`, `scripts/test-hud-pairing-browser.py`, `scripts/smoke-mongrel-hud-controller.mjs`. |

## Qualification record

- #536 main: 49987942801 site; 49987942809 candidate; 49987942880 development: success.
- #537 exact PR head `bae8328df31f9bb4d93503cf99efae854463649d`:
  49988502506, 49988502492, 49988502323, 49988502507, 49988502303,
  49988502502, 49988502355, 49988502327 all success. Provisioning and
  PR publication jobs intentionally skipped.
  Main 49989022458, 49989022569, 49989022528 success.
  Site log job 154086227702 explicitly records the paid upgrade,
  contradictory history and mixed-sale reproduction passing.
  Actual SQLite runtime job 154086202616 passes restart and idempotency.
- #538 exact PR head `3b0ec7fcb287dd0eb7c90e4cecb8785f8dd56916`:
  49989703615, 49989703587, 49989703509, 49989703688, 49989703568,
  49989703489, 49989703562, 49989703475, 49989703474 all success.
  Actual paired Chromium job 154090098491 records fresh, 360s stale,
  6s poll lag and disconnected tests. Windows desktop job 154090097422
  passes dashboard and route authority fixtures. HUD qualification
  154090097750 succeeds. Candidate package job 154090097089 records
  exact produced archive passing same-channel updater validation.
  Advanced package inventory artifact 17087130342 is internal evidence,
  not authorization to redistribute binaries.
- Final main build runs: site 49990205442; development 49990205459;
  reporting candidate 49990205456; HUD 49990205488. Consult actual
  run conclusions and release asset digests; publication is distinct
  from PR qualification.

## Manual updater recovery

For an installed Scout version affected by R4, do not repeatedly retry
in-app update. Choose the qualified newer release in the **same channel**,
verify the release ZIP's SHA-256 against the published digest, extract
the archive and verify the installer against its internal SHA256.txt.
Close Scout and run MongrelScoutSetup.exe, preserving preferences and
local records. Confirm displayed build commit/sequence afterward. Do not
change channels or activate reporting merely to test updating. If a
newer package is unavailable, do not substitute an unqualified package.

## Focused independent verification

Review the exact corrected baseline above (or newer documentation-only
revision). Use the supplied re-audit's R1–R5 reproduction scripts on
isolated synthetic data and both storage adapters where relevant.
Confirm the actual runtime paths, both arrival orders, legitimate
same-second occurrences, historical ambiguity and arithmetic holds,
unchanged paid ledger, both voucher authorities, both final ZIPs via
actual updater, and stale/fresh/recovery/queued clipboard across all
affected surfaces. Report exact commands and outcomes, and any genuine
remaining blocker with reproduction. No broad redesign or new feature
audit. Do not claim a test was performed if it was blocked.

## Deferred owner acceptance

Production remains on legacy activity storage until an approved verified
freeze/backup/import/cutover/reconciliation per docs/qa-b-activity-storage.md.
No reporting activation, payout issuance, route activation, Cloudflare
provisioning or production data modification was performed for qualification.
Hold unreviewed rewards and the production writer handoff until the
migration and controlled reconciliation pass. Retain EDMC fallback.
Physical Windows/iPad Safari/gameplay acceptance remains mandatory for
its respective scope. Advanced renderer general redistribution is not
authorized. Earlier WebView2 startup failure root cause remains unproven.
R6/R7 remain optional; normalized-only receipts are not payout or
retention proof, and scheduled retries must not be mistaken for successful
delivery. No new development phase is implied.
