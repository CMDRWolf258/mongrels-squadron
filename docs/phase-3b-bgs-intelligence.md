# Phase 3B · BGS intelligence (Stage 1)

Only existing BGS Control responses and configured goals may be used in Stage 1. No new Cloudflare runtime reads, writes, schedules, provider requests, payout logic or automatic BGS decisions.

## Completed

- [x] [#300](https://github.com/CMDRWolf258/mongrels-squadron/pull/300) compares successive BGS Control responses in the open browser session. A fetch timestamp, an observation timestamp and a confirmed change are separate concepts. Comparison results are not stored as historical facts and do not establish a BGS tick.
- [x] [#301](https://github.com/CMDRWolf258/mongrels-squadron/pull/301) adds read-only Goal Watch indicators for inherited or per-system influence targets and preferred/avoided Mongrel states. Incomplete, stale, mixed-age or undated boards remain unverified. Regression tests and required PR site smoke checks passed before merge. Cloudflare confirmed the PR preview; production rollout and live gameplay remain separately verifiable. No changes to rule engines, alerts or Daily Orders.

- [x] [#303](https://github.com/CMDRWolf258/mongrels-squadron/pull/303) stabilized the synthetic rare-trade allocation test across Central midnight, after the first post-merge smoke run exposed a calendar rollover issue. This affects test fixtures only, not the 1–8 PM Central rare-goods schedule or the live trade evaluator.

## Repository history audit (December 2026)

The current published BGS pipeline does **not** store a continuous central influence timeline. `lib/bgs-snapshot-store.js` uses a single `public-bgs-snapshot-pair-v1` KV key holding the latest validated presence/board pair, with bundled `data/live-bgs*.json` as an initial fallback. Replacing that key does not append a historical observation. The bundled fallback was last committed on **2026-11-27** and must not be mistaken for current live BGS data.

`functions/api/operations/scout-ingest.js` stores a latest Scout snapshot per system, plus limited conflict-phase `conflictHistory` markers. `wolf-bgs-control-v1` has manual latest boards and alert episode metadata, not a dated full influence board sequence. Scout Job cycles and Daily Order publication history retain activity/order history but **are not longitudinal faction-influence observations**. No account-level KV dataset was directly inspected in this audit; these are verified storage contracts and repository files.

**Recoverable archival evidence:** GitHub preserves **514** historical refresh commits for `data/live-bgs.json`, dating from **2026-09-12 through 2026-11-27**. We sampled one valid committed refresh approximately every seven days, retained only complete, successfully generated records, and rejected the incomplete Sep 12 sample. The static `data/bgs-archived-history.json` contains **11 validated sampled refreshes**, **269 systems**, and **997 distinct retained observations**, spanning **2026-09-19–2026-11-27**. Each point carries the actual archive capture time, original source report timestamp, public reported Mongrel influence/state/security/control, and a source commit reference. Repeated identical observations were collapsed. The date of the archive capture is **not** the BGS tick date, and no timezone was invented for raw community-provider report timestamps. This is a sparse historical sample, **not complete daily history** or a live continuation.

The new **Archived BGS History** panel loads this public-source archive only on demand inside authenticated BGS Control. It charts sampled Mongrel influence for any recovered system and exposes the original dated observations and commit references. It does not infer unexplained changes, add source polling, call new Worker endpoints, read/write KV, change refresh schedules, or affect orders and rewards. Opening the panel fetches **one static Pages archive asset** (additional static transfer, but no Worker/D1 runtime work); there are no new scheduled or server-side computations. The archive itself is public BGS source data, not member activity or private strategy. Future source updates after Nov 27 are **not** represented.

**How to rebuild without Cloudflare runtime operations:** Run `node scripts/build-bgs-archived-history.mjs` in a full local checkout of the repository with Git history available. This reads historical Git commits locally, verifies each sampled snapshot, and writes the static JSON asset. It is not installed as a scheduled task.

## Next independently supportable work

- [x] Audit actual BGS retention and recover GitHub-backed archived influence trends. A sampled read-only viewer exists with explicit temporal coverage and provenance; full post-migration history remains unavailable without separate approval for storage.
- [x] Implement optional Daily BGS Intelligence Briefing in the existing site-admin view, derived from the loaded payload and latest in-page comparison. Display-only prioritization, retained alerts, goal checks, board quality, states, conflict participants and independently sourced security; influence differences only for coherent same-source timestamped reports. No new API, static asset, storage, or scheduled jobs. Automated checks and production/manual verification are tracked separately.
- [ ] Compare available activity reports with subsequent observations conservatively; no causal attribution.
- [ ] Propose and separately approve any additional Cloudflare storage, scheduled work or retrieval needed for richer history.

## Evidence limitations and verification

Existing BGS Control already exposes configured target minimum/maximum, preferred/avoided states, the active Mongrel faction board, its source, freshness and completeness. Goal Watch must only interpret those same values. It is advisory; it does not modify targets or strategy.

There is no longitudinal evidence created by refreshing this browser page. Old observations not already retained cannot be reconstructed. A browser observation comparison should never be treated as confirmed historical BGS effects.

PR #301 tested goal boundaries (including zero), preferred/avoided states, source incompleteness, stale and mixed-age reports, missing values and invalid target ranges with synthetic fixtures. The full site smoke suite passed on the final PR head. Physical gameplay validation can follow later on Serenity.

## Daily briefing scope and remaining evidence gaps

The briefing is collapsed by default, ranks only the display (retreat and retained alerts first), and exposes remaining monitored systems on expansion. Existing alert acknowledgment is not resolution. Newness is relative to the latest comparison in the open page session, not the current calendar day; reload and manual writes reset the comparison baseline. No new data requests, including the archive, are made by the briefing. Existing JavaScript/HTML transfers grow slightly; no additional static resource request is introduced. Current security is displayed with its own source and timestamp. A changed security report requires independently advancing security timestamps and matching sources; active/pending state differences require coherent comparable faction boards. No long-term trend or activity causality is inferred. No persistent day-over-day comparison can be reconstructed from the current payload. A separate Stage 2 proposal would require explicit approval of retention, costs, deduplication and access. Production browser validation remains pending until independently performed.
