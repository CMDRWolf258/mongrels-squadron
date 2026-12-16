# C4 — integration evidence matrix

Review started 2026-12-16. Fixed scope: [completion baseline](mongrel-completion-baseline.md). Main reviewed at c72004a3fdd3a7cb3d52650d588c9b2883153d95; prospective C1 changes reviewed at PR 521 revision 2123a765cb7c1746a96c746c365c1459367fb0b0. The latter is **not merged or qualified** at review time. This is an evidence inventory, not a certification that every test has passed against the final integrated revision.

## Native bridge contract inventory

Compared actual URL references in downloads/mongrel-hud/mongrel_hud.py with dispatch in standalone/scout/hud_bridge.py and PATHS/WRITE_PATHS in standalone/scout/mining_archive.py. All 14 distinct native HUD route paths have implementation candidates at PR 521. Do not equate route presence with feature parity, successful response, or authority.

| HUD request path(s) | Implementation / authorization | Existing regression evidence |
|---|---|---|
| /v1/state, /v1/events | Exclusive local port, Host and origin guards, fresh qualified reader, bounded events and per-session cursor; historical state not live authority | test_standalone_scout_dev_bridge.py; test_standalone_scout_hud_integration.py |
| /v1/cargo-priority | Current scoped mission/manifest; local allocation only | test_standalone_scout_dev_bridge.py |
| /v1/site-feed/ack | Explicit authenticated owner-matched unacknowledged IDs; no retry on ambiguity | test_standalone_scout_dev_bridge.py |
| /v1/route | Local read or qualified owner/telemetry-backed controls; explicit activation and guarded clipboard | test_standalone_scout_dev_bridge.py; test-scout-route-clipboard.py; smoke-scout-spansh-route.mjs |
| /v1/colonization/control | Scoped Raven runtime; read/control separate from gated delivery writer | test_standalone_scout_dev_bridge.py |
| /v1/exploration/control | Persistent Surveyor and reader-thread actions; PR 521 adds manual current-system quote and opt-in community catalogue. Optional EDD actions deliberately unavailable | test_standalone_shadow_surveyor.py; test_surveyor.py; test_surveyor_intel.py; PR 521 checks pending |
| /v1/intelligence | PR 521 only: explicit local collector, separate key, source-aware HUD; historical market results excluded from live collection plan | test_scout_intelligence.py; test_standalone_scout_dev_bridge.py; test-hud-http-diagnostics.py; PR 521 checks pending |
| /v1/mining/systems, /v1/mining/data, /v1/mining/centers, /v1/mining/health | Fixed upstream endpoint map, scoped data validation; restricted health | test_standalone_scout_dev_bridge.py; test_hud_refinement.py |
| /v1/mining/report, /v1/mining/center | Explicit authority and system validation; no ambiguous automatic resubmission | test_standalone_scout_dev_bridge.py |

Legacy /v1/health has no current native HUD caller; standalone local diagnostics cover health separately. Legacy pluginVersion gates for intelligence become source/capability checks in PR 521; no fabricated plugin version. The source comparison found no other version_tuple gates on pluginVersion in native HUD at that revision. EDMC compatibility remains a separate regression requirement.

## Cross-component evidence

Paths below are relative to scripts/. Test names and relevant assertions or fixture coverage were inspected at main or in the preceding PR 521 logs; re-run final revision rather than claim old evidence applies unchanged.

| Workflow / contract | Reviewed evidence | Still to verify under C4 / C5 / C7 |
|---|---|---|
| Journal identity, sidecars, telemetry → Scout → HUD | test_standalone_scout_journal.py; test_standalone_scout_hud_integration.py (zero cargo, integral JSON floats, idle retained telemetry, scope invalidation, display-only jump estimate); test_standalone_scout_snapshot_contract.py (offline BGS/facility/market parity) | C4 final source-to-consumer freshness/unknown fields; C7 actual jump/dock |
| Scout → website reporting | live_reporting.py fixed activity/snapshot/mission_sync paths and authenticated transport; report_delivery.py explicit receipt classification and review on unknown outcomes; test_standalone_scout_report_cutover.py (exclusive capture, rotation, owner-scoped pending reconciliation, actual gated mission sync capture) | C4 compare website receiver acknowledgments, unit and dedup semantics; C7 one controlled real event and receipt |
| BGS + missions → orders, rewards and HUD | smoke-hud-feed.mjs verifies observation freshness and unknown vs zero; smoke-mission-inf-dedupe.mjs verifies Scout/CAPI dedup, Frontier priority, same-second distinct missions; smoke-reward-payments.mjs verifies same-CMDR settlement, admin and write-ahead guards | C4 correlate accepted event with reward calculations, website projection and iPad values; no real settlement in synthetic checks |
| Raven logistics | test_standalone_scout_dev_bridge.py covers shared adapter, offline requirements, tagged cargo exclusion, delivery preview, authoritative reconciliation and non-replaying writer; smoke-colonization-rewards.mjs covers duplicate debt and blocked provenance | C4 units, source and identity through HUD sourcing; C7 selected live build only if relevant |
| Mining and exploration | same bridge regressions validate archive scope, stale/invalid vs explicit empty, explicit reporting; test_standalone_shadow_surveyor.py persistent migration, exclusion and live journal scope; PR 521 adds market and community intelligence | C4 distinguish estimates and confirmed amounts, current/retained data and source; C7 representative activity |
| Navigation and carriers | Phase 9 QA-030–033 documents future-time/fuel guards, route clipboard identity, owner carrier and carrier manifest validation; test_standalone_scout_dev_bridge.py; smoke-mongrel-hud-controller.mjs | C4 trace actual route/event schemas and carrier measurements; C7 real owner event/focus and clipboard |
| Paired iPad → native HUD | smoke-mongrel-hud-controller.mjs, test-hud-http-diagnostics.py, test-hud-pairing-browser.py; source labels, local controls and redacted activity | C4 recheck paired authorization, source negotiation and failures on final C1 code; C5 actual synthetic browser results and C7 real iPad |
| Native HUD → advanced renderer | test-overlay-frame-contract.py (connection freshness, route context, counts, redaction); qualify_installed_hud_bridge.py; qualify_overlay_sidecar.py; PR 519 passed automated packaging qualification | C4 review frame fields and fallback for each existing instrument; C5 presentation; C7 actual Windows gameplay and separate distribution clearance |
| Startup, update and recovery | PR 515/516 unified launcher, explicit HUD launch/reuse; test_standalone_scout_lifecycle.py, test_standalone_scout_local_install.py, test_standalone_scout_development_updater.py, test_hud_updater.py | C3 ordinary physical restart, port conflicts and rollback; no need to invent extra launcher features |

## Findings and next review boundary

- C1 PR 521 candidate test failure: both Linux workflows rejected a test request omitting the native HUD's system field. Corrected test request to send the existing empty string field, assert malformed request rejection, and added scoped asynchronous catalogue fixtures. Exact head 2123a765cb7c1746a96c746c365c1459367fb0b0 awaiting all checks. This is not a new C4 blocker.
- No new missing route identified by this inventory. The intentional EDD and CAPI limitations are in the C1 inventory, not additional dependencies to build.
- C4 is **in progress**, not complete: review receiver schemas/receipts and consumer projections against the source revision after C1 merges; classify only reproducible consequential gaps as P0/P1. C5 evidence remains separate. No new feature scope, new cloud resources, live reporting or claims of end-to-end production qualification.

## Receiver and reward review (main c1d9947e7a27c924316b49637cd7e333b8db8045)

Compared report_delivery.py prepare/classify with the actual scout-activity.js, scout-ingest.js and scout-mission-sync.js receivers. Activity counts distinguish normalized, excluded and rejected; duplicate accepted activity is not proof of reward settlement. BGS and snapshot replies carry matching system/time, and facility/market replies carry kind, identity and commodity counts as required by classifier. Quarantined facility_host is intentionally not a standalone report kind. Mission sync has numeric accepted count and boolean changed, and is isolated from order credit. Existing frontier.js event merge canonicalizes identity, prefers confirmed Frontier mission/trade data, and invalidates HUD progress when events change. Its read/modify/write storage behavior is not proof of atomic concurrent production writes; do not claim distributed exactly-once delivery from sequential tests. No new resources or write policy in this PR.

Reviewed order-activity.js conversion of raw credit amounts into millions and INF plus-sign units, reward-rules.js block/cap logic, and server recomputation of trade profit and exclusions. Added test-scout-receipt-contract.mjs to exercise actual Python prepare/classify, actual activity and mission-sync handlers, in-memory KV, repeated submissions, excluded/rejected events, owner authorization, mission closure and real matching/reward preview functions. Runs in existing Scout smoke suite. Evidence pending CI; synthetic input, no production payment or report. Snapshot receiver shape review is source-level only; existing snapshot fixtures remain relevant. Remaining C4 work: freshness/source projection, Raven/renderer/HUD consumption checks and current-revision qualification.
