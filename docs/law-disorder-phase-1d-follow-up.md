# Phase 1D follow-up — 9 December 2026

Source: [Frontier release notes via Steam](https://steamdb.info/patchnotes/27235210/). Initial [community reports](https://www.reddit.com/r/EliteDangerous/comments/1ygrb7s/law_disorder_is_now_live_patch_notes_included/) corroborate the Copperhead restrictions but do not establish exact stats.

- Verify raw journal and provider service identifiers for Record Cleaner, Administrative Contact, retired Interstellar Factors and black-market availability before changing runtime mapping. Preserve historical records.
- Verify new module identifiers, ratings, numeric performance, purchase locations, prices and engineering options. Do not infer them from display names.
- Verify both new MERC modules' purchase and upgrade costs and available engineering paths. Unknown is not zero.
- Review remaining station-service display and equipment guidance in separate increments. No BGS or reward policy changes.

## Phase 2 checkpoint — 11 December 2026

- [x] #281: preserve raw and optional localized Scout security evidence; regression coverage.
- [x] #282: Scout 1.14.15 source release merged. Live download verification remains open.
- [x] #283: canonicalize explicit Record Cleaner and Administrative Contact labels; preserve historical and unknown labels. All five PR checks passed.
- [x] #286: label Spansh security classifications explicitly in HUD destination and current-system panels; regression coverage for current-system metadata. Merged; not a journal observation.
- [ ] Verify deployed Scout 1.14.15 ZIP version (source merge is not deployment proof).
- [x] [#288](https://github.com/CMDRWolf258/mongrels-squadron/pull/288): HUD 0.18.45 source release merged, including #283 and #286; runtime/release-note version consistency tests updated. Cloudflare PR preview succeeded.
- [ ] Verify production HUD ZIP independently; preview deployment is not production download proof.
- Scout and HUD binary verification are independent of information-panel implementation; proceed with evidence-backed display improvements while these remain open.
- [ ] Review HUD/iPad equipment and security display paths independently of unverified module statistics.
- [ ] Evidence blocked: authentic station service identifiers and flags, module identifiers and stats, MERC prices and upgrade paths, quantitative BGS effects. Do not infer values or availability. Existing MERC reference already lists new modules with unverified costs.
- [ ] Live gameplay validation when CMDR returns; does not block independent work.

Keep reward and BGS policy unchanged. Advance independent work rather than repeatedly checking completed milestones.
