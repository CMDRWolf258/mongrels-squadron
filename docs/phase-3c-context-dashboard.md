# Phase 3C · Context-aware HUD and modular iPad dashboard

## Stage 1
- [x] Audit existing Data Display: four interchangeable slots, per-browser layout and up to 24 named saved profiles are already implemented. Preserve their schema and existing preset indices.
- [x] Add a read-only Context Intelligence module using the already-loaded paired controller snapshot. Explicit route tracking, mining navigation, exploration profile, locked ship contact, mission cargo needs, selected Raven projects and reported destinations are evidence of those signals only, not inferred player intent.
- [x] Add Mining, Context Intelligence and Navigation presets, and an explicit suggested-layout button in the existing Layout dialog. No automatic switching or changes to saved profiles. Prioritize tracked carrier, ship route, mining, exploration, contact, cargo needs, selected projects and destination in that order; multiple signals remain visible. A disconnected Scout suppresses recommendations. Existing AUTO Operations retains route/exploration precedence and adds cargo when outstanding mission needs are explicitly reported.
- [x] Add controller regression coverage for signal priority, missing/disconnected data, escaped text, no request/persistence during derivation, manual preset loading and saved layout restoration.
- [ ] Verify released Windows HUD and paired iPad on Serenity, including both orientations, manual layout selection and reconnect behavior.

## Scope
HUD 0.18.49, Scout unchanged at 1.14.18. Existing controller snapshot and rendering cadence only; no new Worker, KV/D1, polling, provider queries, scheduled jobs or paid services. No auth, input, rewards or strategy changes. Loading a preset uses the existing user-triggered layout path; existing Data Display requests continue unchanged. Actual laser mining session/profit metrics, mission tracking and exploration expansion are later work and must use supported local evidence. This stage does not infer mining from cargo or surface profile, or a hostile target from a locked ship.
