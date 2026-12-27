# Scout Command Deck quality audit — 2026-12-27

Owner direction: improve existing features for a spacecraft cockpit; operational actions and mission intelligence first, background provenance and diagnostics secondary. Preserve meaning, useful density, instruments and motion, and all reporting/navigation/recovery authorities. Do not make unrelated mining changes while the owner tests it. This is source review plus synthetic profiling; no Scout runtime edits or visual Windows acceptance in this checkpoint.

## Source and baseline

Exact main `b14c7152ac5ae5cb1dc372fdca2c9841868ce5c6`. Local bytes checked against nine Git blob identities: `standalone/scout/command_deck.html` 5663dae897aad0cabba1de85708e78bb39314dcd; `standalone/scout/command_deck_model.py` df75222d5c4b74a3c597a2c8a8685a29740d9904; `standalone/scout/command_deck_host.py` 0c65fc973539d6509eee542f4c4c7933067cb08e; `standalone/scout/command_deck_pipe.py` 1c0a9b6886e7acc68a40da64e0cc663ce0141481; `standalone/scout/desktop.py` 30532743fa819667a19abcda7a64752d4aa5fc31; `standalone/scout/operations_view.py` 64bdc9a27ebfa9f4f119ac4c593cf55b4034a803; `standalone/scout/engineering_planner.py` b69ce4ccb0eb375c645f19c526489da6b11724f9; `standalone/scout/command_ui.py` 060b5412f6789210ee4cdde9ae32792f4969c873; `scripts/test_standalone_scout_command_deck.py` 42262803e356cd48c8d03ccf9157c49f7eb39cf8. Existing primary Command Deck regression script passed in full (typed requests, privacy, current-vs-retained telemetry, connection/restore/updates, stale clearing, framing, engineering/build/fleet/itinerary, mining/navigation, saved layouts and recovery). The separate complete standalone Scout desktop fixture suite also passed (historical display/worker, protected writer and connection transitions, truthful dashboard and recovery, refinery/biological/report isolation, retained ship continuity, scoped Raven delivery and uncertain-write protection). There is no working local Chromium executable (wrapper exists, underlying binary missing), nor native Windows WebView2. Existing Windows self-test verifies DOM behavior but previous candidate run artifacts are unavailable. Capture actual Windows screenshots before declaring layout findings visually validated; use synthetic fixtures only.

## Page-by-page source observations

| Page | Finding / next change candidate |
|---|---|
| Dashboard | Flight instrumentation and map are strong cockpit elements. Eight full service cards below them repeat technical state/details; keep a glanceable truthful service/attention row or compact cards with explicit link to Connections for detail. Repeated "01 /" and "02 /" captions and footer "Presentation · No writer authority" consume space without aiding routine decisions. Actual channel limitations must remain explicit where the operator attempts unavailable actions. The Fuel dial measures main tank but its large total or main-only caption resembles the pre-#743 HUD ambiguity; clarify TOTAL vs main vs reserve, preserve known/unknown and avoid rounded near-full. |
| Connections | Six setup cards plus separate launcher and repeated recovery cards, then Surveyor and website/Raven controls. Status, source evidence, recovery and controls are scattered. Co-locate each service's primary verified state and action; retain distinct launch vs bridge vs receipt, identity and authority, recovery and evidence in expandable diagnostics. |
| HUD | Distinct desktop overlay app management and controller, preserve launch, update, Studio and recovery controls; avoid duplicate launch functions and ambiguous status. |
| Reporting | Pending/review/acknowledged cards repeat the identical reportDetail; review controls and actual status important. Put one shared detail into its appropriate section, not each card; distinguish acknowledged from pending, uncertain and disabled. Avoid moving or changing protected reporting activation. |
| Exploration | Existing native exploration control, persistent ledger status, recent discovery history. Keep action and observed metrics prominent, source/recovery under the same Surveyor card. |
| Expedition Journal | Existing private bounded timeline/filter/cursor; keep records, omissions, source freshness; no redesign without Windows visual evidence. |
| Engineering | Existing six mode controls, wishlist editor, material shopping, itinerary, assignment and directory. Preserve named mode, selection and unsaved state; inspect actual dense layout before changing the complex editor. Existing informational catalogue details already collapsible. |
| Mining | Existing live, history and location/commodity comparison. Preserve all scope, accounting and recovery behavior; defer layout changes during owner mining acceptance. |
| Navigation | Mongrel route versus independently observed in-game plot are vital distinctions; avoid redundant labels only if the two scopes remain explicit and route activation still requires approval. |
| Activity | Existing private scoped timeline and full history/statistics; keep omissions, timestamps, categories and values, avoid unnecessary repeated generic page description. |
| Settings | Native recovery and diagnostics already reachable, together with update and startup preferences. Keep real errors and authorization clear; make diagnostics easy to find rather than sending it to the main Dashboard. |

Cross-app status policy: never disguise disabled/retained/unverified data as live, never claim a bridge serving proves a HUD receiving, or an accepted request proves completion. Move redundant normal implementation/provenance text only, not critical evidence or actions. All existing pages remain available. Keep the native recovery view intact.

## Measured display-only performance

Local Python 3.12 fixture, warmed, 300 repetitions of frame construction plus encode, current scoped synthetic journal + bridge. Not a Windows CPU, FPS, network, or active gameplay benchmark:

| Fixture | Wire bytes (incl newline) | Visible activity rows | Median ms | p95 ms |
|---|---:|---:|---:|---:|
| Idle | 4419 | 0 | 0.109 | 0.245 |
| Full normal history | 14004 | 45 | 0.274 | 0.636 |
| Deliberately long escaped Unicode stress | 26336 | 9 | 3.430 | 5.245 |

Profile of 100 Unicode stress frames: activity_view dominated (0.410 of 0.456 seconds profiled; 3800 JSON dumps, including repeated full escaped-budget trimming). This is a bounded edge case, not evidence of a substantial real-world issue. Do not prioritize a speculative cache or alter the wire cap/omission/freshness rules. Repeated view of existing dense-wishlist/gear fixture, 80 identical warmed observations, median 0.013 ms / p95 0.015 ms (this exercises already cached view; not first-load cost). Existing owner-thread refresh cadence, two-second unchanged heartbeat, six-second stale guard, deduplicated transport and hidden/unchanged DOM guards are intentional. No change recommended to that path without a heavier reproducible fixture.

## Bounded implementation sequence

First Scout change: Command Deck shell / Dashboard glanceable service states and clear fuel instrument, with all existing operational pathways. Start with actual screenshots of existing at supported desktop sizes using the native WebView2 qualification harness; capture post-change screenshots in the same fixtures. Confirm dashboard and all page navigation, active/live/standby/attention states, unknown/retained/partial fuel/cargo, stale model clearing, and builds with writer authority disabled. Then organize Connections/Reporting to reduce repeated details only if actual screenshots support it. Do not undertake an engineering editor rewrite or new feature expansion. Keep standalone install/recovery, exact source, reporting/ownership, current-session, and frozen package checks and official release process. This audit does not block or expand the already-approved HUD release.
