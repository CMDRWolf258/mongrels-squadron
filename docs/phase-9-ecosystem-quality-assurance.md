# Phase 9 — Ecosystem quality assurance

Baseline: main commit f9acbf7871a32c0b8306f0565db247bdad8e9988 (merged PR 430, December 15, 2026). All five PR qualification workflows succeeded. This is a qualified development implementation baseline, not evidence of live gameplay or production writer acceptance. The post-merge development/candidate package publication is tracked separately.

## Scope and acceptance boundaries

- Complete a read-only contract and visual audit of website/Cloudflare, EDMC Scout, standalone Scout, HUD, iPad controller and provider boundaries (Raven, Spansh, other intelligence).
- No production writer transfer, token rotation, live report submission, route activation, new Cloudflare resources, or removal of existing applications as part of the audit.
- The primary development Command Deck can use the existing native security and recovery dialogs. Whether to retire those dialogs and ship the renderer in the reporting candidate is an explicit remaining decision, not a completed cutover.
- Separate verified code/test evidence, reproduced defects, risks requiring a fixture, and live/device evidence. Do not describe successful synthetic CI as a live test.

## Baseline contract inventory

| Boundary | Actual producer / consumer files | Existing regression evidence | Audit next |
|---|---|---|---|
| Standalone local evidence to web command deck | standalone/scout/journal_reader.py, hud_observation.py, command_deck_model.py, command_deck_pipe.py, command_deck_host.py, command_deck.html | scripts/test_standalone_scout_command_deck.py; scripts/qualify_command_deck_package.py | Field parity, first-frame readiness, unknown values, layout, frame age, performance |
| Standalone to HUD | standalone/scout/hud_bridge.py, hud_observation.py; downloads/mongrel-hud/mongrel_hud.py | scripts/test_standalone_scout_hud_integration.py; scripts/test_standalone_scout_hud_comparison.py | Compare production-compatible publication and HUD consumption; identity, reconnect, ship/cargo/loadout and navigation |
| HUD to iPad | downloads/mongrel-hud/mongrel_hud.py; controller.html | scripts/smoke-mongrel-hud-controller.mjs; scripts/test-hud-refinement-controller.mjs; scripts/test-hud-pairing-browser.py | Controller field shapes, touch layout, stale/unknown status, pairing and update retention |
| Standalone activity to website | standalone/scout/activity_contract.py, activity_history.py; functions/api/operations/scout-ingest.js; lib/scout-activity.js | scripts/smoke-standalone-activity-contract.mjs uses the production normalizer offline; checks trade ordinals, influence effects, exploration sales, colonization and exclusions | Compare durable identity, deduplication, timestamp and quantity semantics with EDMC reporting; no production writes |
| Website identity/feed | functions/api/hud/auth.js, feed.js; standalone/scout/website_identity.py, website_feed.py, command_deck_credentials.py; downloads/mongrel-scout/load.py | scripts/smoke-hud-feed.mjs; scripts/test_command_deck_credentials.py; scripts/test-hud-feed-resource-budget.mjs | Owner scope, omitted vs zero, expiry, update timestamps, read/load budget, error vocabulary |
| Raven, mission sync and navigation | downloads/mongrel-scout/raven_colonization.py, mission_sync.py; functions/api/operations/scout-mission-sync.js; lib/scout-route.js; functions/api/hud/route.js | scripts/test-scout-mission-sync.py, .mjs; scripts/smoke-colonization.mjs; scripts/smoke-scout-spansh-route.mjs | Trace standalone equivalents, authoritative receipts, retry/reconciliation, route command gating; expand inventory before conclusions |

Existing tests listed here are entry points, not proof that every listed behavior is covered. Record specific fixtures and their execution results during each audit pass.

## Initial findings register — source inspection

| ID | Classification | Finding and source | Proposed disposition |
|---|---|---|---|
| QA-001 | Confirmed presentation divergence; low severity | Command Deck uses locale formatting with up to two fractional digits for fuel, mass, range and cargo (command_deck.html, fmt/draw). HUD combat_panel_texts and iPad controller ownFuel/ownMass display one decimal for mass/fuel, two fixed decimals for jump range, and integral cargo. | Adopt a common display contract: tonnes (fuel/mass 1 decimal, cargo integer), LY 2 decimals, consistent thousands separators and unknown marker. Preserve underlying numeric precision. Check other HUD panels before changing shared presentation. |
| QA-002 | Confirmed conditional semantic divergence; needs reproduction | Command Deck draw requires both fuelMain and fuelReserve for total fuel; HUD combat_panel_texts and controller ownFuel treat missing reserve as zero when main fuel exists. hud_observation.ship_display emits both together for valid standalone display. Missing-reserve case can affect legacy/partial observations; not evidence of a live mismatch today. | Decide explicitly whether to display main-only with a label or show unknown. Never silently invent reserve fuel in a total. Preserve route-authority rules and compare both Scout sources. |
| QA-003 | Positive code-level evidence; not live qualification | hud_bridge.project_state and command_deck_model.local_ship_projection both call hud_observation.ship_display. The function qualifies timestamps and load context; retains display observations up to 300 s; distinguishes them from stricter dashboard/route authority. HUD own_ship_display separately rejects disconnected and expired observations. | Test the same journal/sidecar fixture through bridge-open, bridge-closed, HUD and controller. Verify ship swaps, stale/partial fuel, 0 cargo, missing cargo and 30/300 s boundaries. Do not reintroduce the previously removed intrusive Last Observed label; assess unobtrusive freshness metadata during visual audit. |
| QA-004 | Documentation drift | downloads/mongrel-hud/TECHNICAL_NOTES.md still describes EDMC Scout 1.11.1+ and separate EDMC-only updater instructions, while the standalone compatibility path exists. It is labeled historical engineering material, so this is not necessarily misleading member-facing guidance. | Review actual current installation guides and distinguish historical notes from current supported modes. |

Do not treat the register as a comprehensive audit. Initial source review covered the flight instruments and identified the existing offline normalization and controller checks. Website contracts, all other gameplay domains, security, actual device layouts and performance still need review.

## Focused live acceptance (when Wolf has access to a Windows gaming PC)

1. Install/update the newest verified development package, record build identity, choose Command Deck on launch, restart once. Check navigation and resize, and verify a native recovery dialog is reachable.
2. In a normal Elite session, compare commander/system/ship, a jump and docking, fuel/cargo/mass/range and HUD/iPad data. Verify saved website identity and one manual squadron snapshot. Avoid an actual writer handoff. Only one bridge owner at a time; keep EDMC installed and its existing reporting credential unchanged. A standalone HUD bridge test requires EDMC's local bridge to be stopped, not a production writer transfer.
3. Check background/tray recovery, a focus/window change and one representative activity when convenient. Record only build, expected/observed values and redacted screenshots. Do not send tokens or raw journals.
4. If the development app fails, return to the native recovery window or previous trusted build. Actual reporting candidate handoff is a separate controlled process documented in standalone-scout-candidate-handoff.md. Do not call the read-only development build a production replacement.

## Next work

Trace the first complete telemetry fixture across all four display paths, then website reporting and Raven/mission synchronization. Build a cross-component field dictionary and regression suite from verified source rather than duplicating adapters or assuming an API contract. Follow with the layout audit, independent Codex/Work review prompt (requested for later), and launcher/process consolidation feasibility. Prioritize real defects over cosmetic preferences. No live testing or independent review has been performed in this baseline.

## Telemetry pass 1 — controller display parity

**QA-005 (confirmed source-contract defect):** HUD's `own_ship_display` qualifies the standalone `shipDisplay` observation, but `controller_state` returned only the raw Scout state and the browser's `render` used its raw `ship` and `status` fields. This bypasses the display-only mass/range/fuel/cargo projection on iPad. A separate detached `ownShipDisplay` field now carries exactly the HUD presentation fields; the iPad instruments consume it without altering raw state or route/reporting authority. The old response shape remains supported. The controller also labels main-only fuel instead of presenting an incomplete total. Other displays' formatting standardization remains open (QA-001/002).

Proposed HUD release 0.18.68. Added one shared synthetic observation through the actual compatibility bridge, Command Deck with/without bridge, and HUD controller projection, plus actual JavaScript instrument rendering tests for zero/false, missing, and invalid values. These checks are submitted for CI, not yet passed. Live iPad and Windows comparison remains pending. No writer handoff, website change, or new resources.
