# HUD live-state continuity hotfix — 2026-12-26

Owner reports Scout 264 and Advanced HUD 183: all or nearly all overlay
windows flicker/disappear periodically (roughly one minute) and on
supercruise entry/exit, while Scout service tiles stay green. Build 185
is the already-published visual update, not a continuity correction.

Source review confirmed three paths capable of causing presentation
interruptions even with a healthy Scout desktop:

- A single interrupted loopback state request immediately invalidates the
  HUD snapshot. Allow exactly one short (350 ms) retry only for interrupted
  transport (timeout, reset, broken pipe, remote disconnect, incomplete
  transfer), only while a previously connected observation is at most
  two seconds old. Explicit HTTP errors (including 503), refused
  connections, malformed snapshots, failed retries and expired state
  continue to fail closed. A retry never renews the five-second observation
  lease or changes the published identity; only a validated response does.
- The serial live-state poll also commits each journal event to disk, then
  processes its cue. A catch-up burst can therefore exceed the renderer's
  existing observation lease. Validate the whole queue, then yield between
  successful durable checkpoints after 500 ms of event processing or 16
  events. Re-fetch from the existing persisted cursor. Preserve exact
  session, sequence, gap handling, and atomic bounty/cursor persistence.
  One unusually slow individual commit can still exceed this work budget;
  it is not an I/O cancellation or forced deadline.
- The 60-second shared mining center refresh rewrites the entire
  disk-backed HUD store even if the canonical rows are identical, holding
  the shared lock. Skip identical writes and restore the previous
  in-memory saved value if a changed write fails, so the next refresh can
  retry. Freshness tracking, real empty responses, and changed data still
  follow the existing rules.

Local, process-lifetime aggregate counters distinguish failed state
reads, short retries/recoveries, event batch yields, and renderer capture
or encoding failures. They contain no identity, credentials, private
journal rows, endpoint payload or exception text. The desktop shows a
compact read/recovery/frame-error line only if a failure or recovery
occurred; the existing paired controller state carries the same
counters for diagnosis. No new network requests or persistent log files.

Regression: actual HUD polling and durable event processing with 40
synthetic supercruise events/cues, a bounty, and simulated 260 ms
checkpoint work per event; every event committed exactly once in order
while state polls continued at intervals no greater than one second in
the fixture. Simulated transport recovery, hard failure, actual 503,
expired state, saved-state and repeated mining refresh/failed-write
retry tests passed. Existing authority, frame expiry and renderer
validation remain unchanged. No changes to Scout, native overlay
visibility/permission settings, saved layouts, website reporting,
Raven or Surveyor authority. The exact cause of the owner's physical
gameplay flicker is not established by synthetic tests; use the new
counters and ordinary gameplay to determine whether it persists.
