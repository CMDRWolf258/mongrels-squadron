# Post-Codex correction evidence — 2026-12-16

Scope: the original eleven QA-A–K findings, not a new development phase.
Correction baseline: `ba94e551376123fac4f67f55377ae16fcf1fd048` on main. All original findings have merged
code changes. This is a remote implementation/evidence milestone, NOT
a declaration of production acceptance or independent re-audit success.

## Findings and verification

| Finding | Correction PR(s) | Targeted evidence / outstanding qualification |
|---|---|---|
| QA-A duplicate trade | #525, #532 | scripts/smoke-scout-trade.mjs, scripts/test-scout-live-trade.py, scripts/smoke-standalone-activity-contract.mjs: canonical raw code, both arrival orders, same-second occurrences, older English display names, localized new records; old translated-only data cannot be reliably guessed. |
| QA-B concurrent loss | #529, #531 | scripts/test-transactional-activity.mjs: local SQLite-backed workerd transaction, overlapping authenticated Scout and Frontier writes, retry, restart, isolation, multi-chunk state, migration freeze. **Production remains legacy; provisioning, backup, frozen migration, verification and rollback rehearsal deferred.** |
| QA-C gross arithmetic | #525, #532 | scripts/smoke-scout-trade.mjs and actual client payload tests; reject contradictory journal quantity/price/total; derive profit, preserve eligibility guards. |
| QA-D settled outbox capacity | #527 | scripts/test_standalone_scout_report_cutover.py: 10,000 settled records, restart/rearm, new receipt, pending/uncertain retention and no replay. Archive remains in same DB; disk growth not claimed bounded. |
| QA-E stale Route Director | #528, #533 | scripts/test-hud-http-diagnostics.py, scripts/test-overlay-live-bridge.py, scripts/qualify_installed_hud_bridge.py: stale/disconnected/fresh observation, saved unverified route, advanced projection and native fallback. Live gameplay not verified. |
| QA-F mission closure retention | #526 | scripts/test-scout-mission-sync.mjs: >256 closures, active mission retained, restart/tombstone replay; existing 90-day policy unchanged. |
| QA-G startup port conflict | #528 | scripts/test-hud-http-diagnostics.py: real occupied socket, failure cleanup, no worker or state initialization before bind; Windows premerge package workflow. |
| QA-H false Auto Copy | #528 | scripts/test-hud-http-diagnostics.py: live copy setting and matching route authority, manual label, no invented clipboard success. |
| QA-I Studio seventh instrument | #530 | scripts/test-overlay-studio-layout.py, scripts/test-overlay-studio-editor.py, scripts/test-overlay-unified-preview.py: same six-window budget, save refusal without destroying valid file, legacy repair. |
| QA-J 768x1024 tablet overflow | #528 | scripts/test_intelligence_tablet.py: actual Chromium 1024x768, 820x1180, 1180x820, 768x1024, touch controls; original unsupported Ubuntu runner corrected, assertions retained. Physical iPad Safari deferred. |
| QA-K Studio Save below viewport | #530 | scripts/test-overlay-studio-editor.py: actual Qt window at 720px height, reachable footer and scrollable controls; real monitor/DPI acceptance deferred. |

## Verified GitHub evidence

Exact PR head SHA and workflow run IDs (repository Actions URLs use
https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/ followed by ID).
Every listed PR workflow completed successfully; skipped publication and
provisioning jobs are intentional, not evidence of deployment.

| PR | Exact head | Passing workflow run IDs |
|---|---|---|
| 525 | 5e4beee681064a3c75e1651ad6742590d9ce2936 | 49908152114 |
| 526 | 4dd73487566639afcb85ceb51e096e6350fc6d24 | 49908376023 |
| 527 | 301d998effd7a3a6c3b0b09aedef9937bd657d52 | 49909425500, 49909425126, 49909425194, 49909425466 |
| 528 | 0cac50a2e86d50ffde5877af6aa6d851fbaa56fa | 49913767815, 49913767519, 49913767740, 49913767722, 49913767496 |
| 529 | 37eeb76e0f91d1d0c98377c355603729fa54d582 | 49911766362, 49911766294 |
| 530 | d1af9854c9c5c3bce30cf7097499ecbc8d348d2b | 49912600035, 49912600193, 49912600022, 49912599985 |
| 531 | 62cb0130e98872d604f22336630420d6cf26efe7 | 49913541630, 49913541744 |
| 532 | 4918d59f7917c9b08b0a11996575eb1877eb7183 | 49914801250, 49914801211, 49914801238, 49914801348, 49914801186, 49914801251, 49914801214, 49914801222 |
| 533 | 788defb57413f8c121e56122c6732caa23e22ebe | 49915368228, 49915368200, 49915368213, 49915368166 |
| 535 | 50dc6accef424d340ee92901370470f558ad10e5 | 49943210395, 49943210369, 49943210460, 49943210444, 49943210554 |

## Package evidence and limits

- Stable HUD 0.18.77: main revision b25a489b5108d508046feb24484e93b3557fc99a,
  build/publish run 49914552819 passed; verified rolling release asset
  MongrelHUD-Windows.zip, 115375812 bytes, SHA-256
  d7a969658f69b8fa525345a80664873289e2c22f5c4c8393aed95818b8c1db08.
- Legacy Scout 1.14.39: merged df4b5400324537052f776a6fb28ea21bccb168a4.
- Standalone 0.1.0-rc.1: reporting-candidate package run 49915406472
  succeeded on df4b5400324537052f776a6fb28ea21bccb168a4; private Actions
  artifact MongrelScout-candidate-package, ID 17052199037. This is not a
  published candidate-channel release or a production reporting approval.
- Standalone 0.1.0-dev.1: same main revision, run 49915406363 first attempt
  failed at packaged WebView2 wait_loaded, despite executable self-test
  passing. Retry failed at the same stage (job 153855677496). The underlying
  cause is not established. PR #535 isolates the renderer profile and adds
  explicit failure diagnostics. All five exact-head PR workflows passed,
  including both packaged Scout channels and actual WebView2. Merged as
  ba94e551376123fac4f67f55377ae16fcf1fd048. Post-merge package checks remain
  separate; do not claim publication or root-cause certainty.
- Advanced renderer Qt 6.8.3: #533 internal Windows candidate build and
  native tests succeeded, inventory artifact 17054745763. No redistribution
  approval. No claim that a Windows runner is actual Elite gameplay.
- Subsequent merge #533 changes only advanced renderer and its test/build
  workflow. Do not relabel prior package commits as the new main revision.
  #535 subsequently changed Scout renderer startup, with both package tests
  passing on its exact PR head. A final reviewer should record exact code
  and package revisions separately.

## Focused independent re-audit prompt

Review the post-Codex correction baseline above and the current main revision
of CMDRWolf258/mongrels-squadron. This is a focused delta review of the original
QA-A–K, not a new feature inventory. Inspect the original audit report if
available, each linked correction, and the actual production call paths.
Independently reproduce the original failures and run relevant regression
tests listed here; record exact revision, commands, outcomes and limitations.
Do not rely on a green workflow alone.

For QA-A/C, trace language-independent identity, occurrence ordinal, gross/cost/
profit eligibility, both ingestion orders, historical ambiguity and settled
payout immutability. For QA-B, run actual concurrent runtime tests and inspect
all authoritative readers/writers, initialization, migration, freeze, rollback,
failure semantics, and resource binding; production remains legacy, so classify
production cutover separately. For QA-D/F, check durable acknowledgement,
capacity recovery, uncertain records, scope and active mission retention.
For QA-E/G/H, compare both renderers and fallback on stale and disconnected
evidence, port ownership, and the actual copy setting. For QA-I/J/K, run
native Qt and Chromium regression with exact viewport/budget; distinguish
synthetic display from physical device behavior. Review package identity,
update/rollback, and candidate vs stable channel policy.

Report each of the eleven original findings as fixed in tested code, partial,
not fixed, or blocked, with severity, reproduction and evidence. Distinguish
a genuine release blocker from an untested assumption. List any consequential
regression introduced by these corrections under its existing acceptance gate.
Do not add new feature scope. Cloudflare provisioning/migration, actual game
acceptance, production reporting, EDMC retirement and Qt redistribution
remain deferred. Do not deploy, activate reporting, change rewards, or
publish packages. Do not expose credentials or personal journal data.

## Remaining acceptance gates

- C1–C5: original correction code merged; inspect final packaging outcomes.
- C6: focused independent review above. Can begin without Cloudflare access.
- C7: representative gameplay on the intended PC/iPad after appropriate
  package/channel approval, with controlled writer handoff only after QA-B
  production cutover is verified.
- Cloudflare: owner has approved the private Worker but deferred configuration.
  Follow docs/qa-b-activity-storage.md; keep legacy mode until verified.
- Advanced renderer: internal only until separate license/source/replacement/
  distribution gates and gameplay acceptance. Retain legacy fallback.
