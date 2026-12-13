# Phase 3C · Context-aware HUD and modular iPad dashboard

## Stage 1
- [x] Audit existing Data Display: four interchangeable slots, per-browser layout and up to 24 named saved profiles are already implemented. Preserve their schema and existing preset indices.
- [x] Add a read-only Context Intelligence module using the already-loaded paired controller snapshot. Explicit route tracking, mining navigation, exploration profile, locked ship contact, mission cargo needs, selected Raven projects and reported destinations are evidence of those signals only, not inferred player intent.
- [x] Add Mining, Context Intelligence and Navigation presets, and an explicit suggested-layout button in the existing Layout dialog. No automatic switching or changes to saved profiles. Prioritize tracked carrier, ship route, mining, exploration, contact, cargo needs, selected projects and destination in that order; multiple signals remain visible. A disconnected Scout suppresses recommendations. Existing AUTO Operations retains route/exploration precedence and adds cargo when outstanding mission needs are explicitly reported.
- [x] Add controller regression coverage for signal priority, missing/disconnected data, escaped text, no request/persistence during derivation, manual preset loading and saved layout restoration.
- [ ] Verify released Windows HUD and paired iPad on Serenity, including both orientations, manual layout selection and reconnect behavior.

## Scope
HUD 0.18.49, Scout unchanged at 1.14.18. Existing controller snapshot and rendering cadence only; no new Worker, KV/D1, polling, provider queries, scheduled jobs or paid services. No auth, input, rewards or strategy changes. Loading a preset uses the existing user-triggered layout path; existing Data Display requests continue unchanged. Actual laser mining session/profit metrics, mission tracking and exploration expansion are later work and must use supported local evidence. This stage does not infer mining from cargo or surface profile, or a hostile target from a locked ship.

## Stage 2 — Mining Intelligence

- [x] Shared in-memory Scout session based on observed journal events. Refined output and SRV pickups are separate; no transfer/purchase attribution. Ends on docking, travel, ship change, death or logout; no persistent history or replay. Scope changes reset or end observations.
- [x] iPad Mining Intelligence module and Mining preset; optional independently configured PC Mining Session overlay, off by default. Existing deposit overlay preserved.
- [x] Current hold and limpets only from coherent ship inventory; conditional time-to-full assumes net fill equals refined output and excludes unverified surface pickups. Gross hold/output estimates use only existing observed Market items with positive demand covering quantities, at most six hours old. No extra requests, price claims, net profit or reward changes.
- [x] Synthetic Scout and controller tests, HUD overlay fixtures and release version updates (Scout 1.14.19, HUD 0.18.50).
- [ ] Verify physical game journal events, both mining styles and paired iPad/PC overlay on Serenity. A surface cargo pickup does not establish mining origin; surface-specific verified collection and live pricing coverage remain evidence-dependent. Session history does not survive Scout restart.

## Stage 3 — Personal Mission Intelligence

- [x] Separate read-only local journal mission membership/details ledger with full-width IDs, bounded active records and recent observed outcomes. Login, logout and commander switches reset it. Full board membership is distinct from detailed acceptance, redirects and depot observations; no invented completion, progress or reward.
- [x] Interchangeable iPad Mission Intelligence module and Missions preset, with explicit context suggestion. Existing squadron Mission Control and cargo allocation remain separate and unchanged.
- [x] Advertised credit rewards, actual reported terminal rewards, deadlines (passed is not failed), destinations, cargo progress and target requirements where supplied. Unknown stays unknown; no kill attribution or automatic mission actions.
- [x] Synthetic journal and controller regression fixtures, Scout 1.14.20 and HUD 0.18.51. No new storage, sync, API or Cloudflare runtime consumption.
- [ ] Physical Serenity testing and real journal evidence for redirects, mission variants, expirations and non-cargo progress. Older accepted mission details are not reconstructed from history in this stage.

## Stage 4 — Expanded Exploration Intelligence

- [x] Three interchangeable read-only Data Display modules (Survey Intelligence, Exobiology Intelligence, Discovery History) and expanded Exploration preset. Preserve saved custom layouts, existing HUD overlays and expedition controls.
- [x] Present existing local FSS count/completion and personal scan coverage separately; DSS opportunities use existing Surveyor ranking, not ETA. Separate current-system, expedition, outstanding estimates and journal sales. No added accounting model.
- [x] Biological signals, confirmed genera, sample progress, completed base estimates, conditional first-log bonuses and actual Vista sales. Current-system history separates journal, identity-verified EDDiscovery and community records; never combines valuations.
- [x] Identity mismatch, disconnected Scout or local Surveyor failure suppress system-specific data. Bounded existing snapshot; no new requests, storage, background work or Scout change. HUD 0.18.52.
- [x] Synthetic controller tests covering identity, missing/invalid counts, FSS completion, source separation, sampling and preset assignment.
- [ ] Physical iPad and live exploration test on Serenity. Current-system discovery history only; broader commander activity history is Stage 5. Existing Surveyor estimates and unknown evidence retain their limitations.

## Stage 5 — Commander Activity Log

- [x] Extend existing opt-in evidence categories for selected mining, mission and exploration observations. No new database, remote requests, identity tracking or changes to retention. Historical checkpoints require explicit Rescan all for newly supported records.
- [x] Paired Intelligence tab activity search by category and text (newest 500 collected candidate records per search, 50 results sorted by event time). Summary only, no raw export, secrets or session IDs. All consenting profiles in the configured journal folder; cannot attribute to a specific commander. Deduplication and bounded coverage mean this is not an accounting ledger.
- [x] Existing user-local capability and pairing/same-origin checks, disabled collection rejects search, explicit user requests only, no browser persistence. Scout 1.14.21 / HUD 0.18.53. Synthetic privacy, filter and access tests.
- [ ] Physical Serenity verification of full scan, search, collection toggle and paired iPad view; historical completeness and individual commander attribution are not established. Phase 3C implementation complete after release checks; all hardware verification remains deferred.
