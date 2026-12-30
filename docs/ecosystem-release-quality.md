# Ecosystem reliability qualification

The Mongrel ecosystem spans independent journal writers, status sidecars,
Scout delivery, website ingestion/stores, data-source merging, HUD, and
presentation. A green local component or a successful installer build is not
proof that this entire path works in the game. Do not use a member's repeated
play session as the primary regression test.

## Immediate release gate: market observations

For each release affecting market reporting, run the standalone capture and
delivery checks, website market/loop smoke checks, and the generated
journal-to-store-to-loop integration fixture. Cover the following cases without
publishing fabricated observations:

- All supported station families and already-docked startup; delayed, partial,
  stale or wrong station sidecars; rapid departure; current-session and identity
  changes; exact timestamps (not receiver time).
- Positive and zero supply/demand, low demand relative to hold, price changes,
  older/duplicate writes and different sources. A direct station record may
  repair a stale external observation; a partial community row must not
  refresh unrelated commodities.
- Known server exclusions, scoped authorization, transient idempotent market
  failures, rate limiting, negative receipts, real authority loss,
  interrupted sends, and preservation of reward review boundaries.
- The visible final quote must show the source, observed timestamp, demand,
  supply and recalculated route. Distinguish local capture, queue, accepted
  receipt, and actually stored market instead of using a generic green light.

**Production limitation:** local fixtures do not prove that a particular
member's report reached deployed storage. A live qualification must observe
the same market ID and timestamp at capture, receipt, and rendered quote. Use
existing observed records and authorized read-only diagnostics where possible.
Do not ask members to fly a route repeatedly merely to diagnose the pipeline.

## Reliability work before broadening features

1. Trade storage: replace the aggregate Scout market read/modify/write key with
   a concurrency-safe store. Test interleavings between multiple reporters,
   repeated market IDs, out-of-order observations, bounded read cost, and
   migration from current data. Retain current data until migration and rollback
   have been demonstrated. Do not introduce unreviewed storage cost.
2. Reporting: inventory each independently idempotent stream against ordered
   reward and mission mutations; verify restart, credential, clock,
   queue saturation, offline and recovery transitions. Expose receipts per
   stream and specific actionable error causes.
3. HUD: replay broad scenarios (target cycling, FSS, on-foot, ship/SRV/fighter
   transitions, docking, jumping, stale transitions, rendering/transport
   recovery and Windows clock variation). Measure visibility discontinuities
   and unchanged overlay churn. Preserve real scope invalidation.
4. Surface/race navigation: verify setup from verified stationary fixes, inputs
   and vehicle variants, checkpoint creation/save/reopen, state transitions,
   interruptions and practice/guidance. Do not require motion just to create a
   course.
5. Multi-component release: verify the actual published desktop build and
   deployed website revision, document the tests performed, any remaining
   production qualification and what (if anything) the member must do.
   A simulated result is not a claim of live verification.

The first market gate is enforced by the existing CI smoke and Scout test
workflows. Items 1–5 are scoped qualification work; they are not all completed
by this release.
