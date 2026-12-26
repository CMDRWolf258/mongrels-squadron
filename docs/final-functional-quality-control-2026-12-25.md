# Final functional quality control — 2026-12-25

## Decision and scope

**Remote functional qualification passed on the reviewed baseline; physical gameplay acceptance remains open.** No additional runtime correction was required during this pass. Visual refinement is the next planned development task. This is not a new release promotion, an independent audit, proof of every gameplay mode or a claim that deferred issues are fixed.

Baseline source: main `078ddf77d8d91e3042ae15d80547ca9acf260cca` (PR #676 source `df89dce07166033262d1c6dfd31288f3cf21edc1`, followed by exact-scope Advanced HUD approval). Local sources and test scripts used for execution were checked against the Git tree; the older local journal test was replaced with its exact current version. Tests use synthetic fixtures, isolated local home/app-data paths, mocked external services and authorized localhost boundaries; no production account, journal, website write, payout, Raven delivery, route activation or game change was made. Existing sharing and reporting authorization rules, refresh timing and data are unchanged.

## Results and evidence

| Functional area | Evidence | Result |
|---|---|---|
| Journal ingestion, session/ship identity, telemetry, cargo, and startup | Journal, startup, desktop, bridge, comparison and flight briefing suites | Pass |
| Report ownership, single-writer cutover, uncertain delivery, website identity and stale-result rejection | Report cutover, dev bridge, Scout/HUD integration; real mocked endpoint/receipt paths | Pass |
| Mining and surface navigation, historical ledger, recovery/import, personal cross-PC vault | Mining history/productivity, recovery, personal-sync Python and SQLite/D1-style JS fixtures, mining frame/browser | Pass |
| Exploration, exobiology, Surveyor snapshots and local expedition state | Historical Surveyor, expedition-journal, survey frame, bridge; current standalone Windows and Surveyor CI | Pass |
| Raven logistics, cargo ownership, duplicate/uncertain writes, confirmed requirements | Dev bridge, fallback canvas and logistics frame; synthetic delivery and reconciliation | Pass |
| Navigation, carrier scope and approved route actions | Flight briefing, dev bridge, carrier/operations frames and HUD companion | Pass |
| Bounty accounting, target classification, alert isolation, and controller reads | Bounty, combat/alerts, HUD HTTP diagnostics, HUD refinement/controller contracts | Pass |
| Overlay presentation values, transport, profiles, and saved preferences | All nine specialized frame suites, shared transport, saved-state and controller layout | Pass |
| Installer integrity, protected preferences, interrupted update and rollback | Scout local installation/updater, Advanced installation and sidecar, Windows updater recovery; actual qualified Windows archives | Pass |
| Whole website and API consistency | Current official-main website smoke workflow [51888925517](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/51888925517): JavaScript parse, 83 distinct test/smoke scripts, Orrery model/data and curated POI checks passed | Pass |

All 40 targeted local scripts below exited successfully. The final PR #676 head `2c4b62cf661563bf8314f0eb429172c904de8497` also passed all nine GitHub workflows: Site smoke 51888135662, Surveyor 51888135660, updater recovery 51888135723, HUD refinement 51888135684, standalone Windows 51888135698, standalone dev candidate 51888135702, standalone reporting candidate 51888135766, legacy HUD Windows 51888135699 and Advanced HUD candidate 51888135678. No duplicate count is claimed for overlapping local/CI suites.

Transactional activity storage and trade/reward integrity: the earlier real local Durable Object integration in [run 49988502492](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/49988502492), PR #537, passed. All 15 files in that workflow's explicit tracked trigger scope match current main by blob hash (no added/deleted/changed scope files). The current full site smoke and local reporting/bridge checks also passed. This is retained regression evidence, not a fresh full transactional integration run on all transitive dependencies and not production database parity. The old October trade-occurrence draft and December comparison PR were not merged from stale branches: current main already contains trade occurrence/reconciliation and timestamp-skew comparison regressions. Open feature specification/draft issues are not implied resolved or closed.

Scout Build 260 official reporting-candidate qualification/publish [51888858207](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/51888858207) passed and the public commit-specific prerelease `mongrel-scout-rc-df89dce07166` explicitly identifies sequence 260, with archive/digest assets. This retains its candidate/unsigned classification, not general production clearance. Legacy HUD official qualification/publish 51888858231 passed. Advanced HUD Build 179 official exact-scope qualification/publish [51888925484](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/51888925484): still running at the time this record was prepared; consult the linked official run for the eventual result. The PR qualification passed.

## Remaining acceptance and boundaries

- Gameplay on Serenity/laptop (Elite compositor, focus, DPI, full-session stability, natural jump/dock and real overlay visibility) has not been independently observed. Continue ordinary gameplay; compare representative telemetry and legitimate report receipts as naturally encountered, reporting anomalies rather than performing artificial transactions.
- A legitimate personal mining sync across two physical PCs, actual provider/website deploy availability and Cloudflare account-wide real quota headroom are not established by synthetic fixtures or CI; the current 245-system feed budget and local owner-scoped sync tests passed. No private database access, new resources or production publishing action is required for this review.
- Raven/Surveyor automatic session reauthorization after closing/reopening Elite is intentionally deferred at the owner's request. Nominal same-owner/unsafe-writer and history fixtures passing does not prove that reported continuity symptom fixed. Previously discussed automatic mining-location sharing remains outside this functional QA scope.
- This review did not establish which builds the owner has installed or perform a real gameplay acceptance test. Respect the existing explicit route, reporting, mining-sharing and writer approvals. Never resend an uncertain report to test it.
- Next planned step: visual quality (capitalization, names, typography, spacing, graphics and consistent display across overlays, controller and desktop). No new runtime tasks have been added to the agreed plan.

## Local commands

Executed from the repository root with the existing Python/Node tools and isolated temporary home/app-data paths. All exit codes 0:

- `python scripts/test_standalone_scout_journal.py`
- `python scripts/test_standalone_scout_startup.py`
- `python scripts/test_standalone_scout_desktop.py`
- `python scripts/test_standalone_scout_report_cutover.py`
- `python scripts/test_standalone_scout_dev_bridge.py`
- `python scripts/test_standalone_scout_hud_integration.py`
- `python scripts/test_standalone_scout_command_deck.py`
- `python scripts/test_standalone_scout_hud_comparison.py`
- `python scripts/test_standalone_scout_flight_briefing.py`
- `python scripts/test_standalone_scout_expedition_journal.py`
- `python scripts/test_standalone_shadow_surveyor.py`
- `python scripts/test_standalone_scout_mining_history.py`
- `python scripts/test_standalone_scout_mining_productivity.py`
- `python scripts/test-mining-recovery.py`
- `python scripts/test-personal-mining-sync.py`
- `node scripts/test-personal-mining-sync.mjs`
- `python scripts/test-hud-saved-data.py`
- `python scripts/test_standalone_scout_local_install.py`
- `python scripts/test_standalone_scout_development_updater.py`
- `python scripts/test-advanced-hud-install.py`
- `python scripts/test-advanced-controller-layout.py`
- `python scripts/test-overlay-sidecar-install.py`
- `python scripts/test-hud-http-diagnostics.py`
- `python scripts/test-hud-bounty-factions.py`
- `python scripts/test_hud_refinement.py`
- `node scripts/test-hud-refinement-controller.mjs`
- `node scripts/test-mining-browser-controller.mjs`
- `python scripts/test-overlay-alerts-frame.py`
- `python scripts/test-overlay-carrier-frame.py`
- `python scripts/test-overlay-combat-frame.py`
- `python scripts/test-overlay-cargo-mining-frame.py`
- `python scripts/test-overlay-logistics-frame.py`
- `python scripts/test-overlay-mining-frame.py`
- `python scripts/test-overlay-operations-frame.py`
- `python scripts/test-overlay-scout-intel-frame.py`
- `python scripts/test-overlay-survey-frame.py`
- `python scripts/test-overlay-frame-transport.py`
- `python scripts/smoke-mongrel-hud-companion.py`
- `node scripts/smoke-hud-feed.mjs`
- `node scripts/test-hud-feed-resource-budget.mjs`
