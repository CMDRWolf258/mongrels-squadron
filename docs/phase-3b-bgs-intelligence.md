# Phase 3B · BGS intelligence (Stage 1)

Only existing BGS Control responses and configured goals may be used in Stage 1. No new Cloudflare runtime reads, writes, schedules, provider requests, payout logic or automatic BGS decisions.

## Completed

- [x] [#300](https://github.com/CMDRWolf258/mongrels-squadron/pull/300) compares successive BGS Control responses in the open browser session. A fetch timestamp, an observation timestamp and a confirmed change are separate concepts. Comparison results are not stored as historical facts and do not establish a BGS tick.
- [x] [#301](https://github.com/CMDRWolf258/mongrels-squadron/pull/301) adds read-only Goal Watch indicators for inherited or per-system influence targets and preferred/avoided Mongrel states. Incomplete, stale, mixed-age or undated boards remain unverified. Regression tests and required PR site smoke checks passed before merge. Cloudflare confirmed the PR preview; production rollout and live gameplay remain separately verifiable. No changes to rule engines, alerts or Daily Orders.

- [x] [#303](https://github.com/CMDRWolf258/mongrels-squadron/pull/303) stabilized the synthetic rare-trade allocation test across Central midnight, after the first post-merge smoke run exposed a calendar rollover issue. This affects test fixtures only, not the 1–8 PM Central rare-goods schedule or the live trade evaluator.

## Next independently supportable work

- [ ] Inspect existing historical *BGS* data (not Daily Order publication history) and add trustworthy read-only trend views only for retained observations. Do not invent dates or retroactively copy current data into a timeline.
- [ ] Aggregate changes from already-loaded observations into an optional daily BGS briefing. Clearly distinguish newly observed data from refetches and from unconfirmed tick timing.
- [ ] Compare available activity reports with subsequent observations conservatively; no causal attribution.
- [ ] Propose and separately approve any additional Cloudflare storage, scheduled work or retrieval needed for richer history.

## Evidence limitations and verification

Existing BGS Control already exposes configured target minimum/maximum, preferred/avoided states, the active Mongrel faction board, its source, freshness and completeness. Goal Watch must only interpret those same values. It is advisory; it does not modify targets or strategy.

There is no longitudinal evidence created by refreshing this browser page. Old observations not already retained cannot be reconstructed. A browser observation comparison should never be treated as confirmed historical BGS effects.

PR #301 tested goal boundaries (including zero), preferred/avoided states, source incompleteness, stale and mixed-age reports, missing values and invalid target ranges with synthetic fixtures. The full site smoke suite passed on the final PR head. Physical gameplay validation can follow later on Serenity.
