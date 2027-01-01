# Advanced HUD: avoid redundant event polling during changing telemetry

The user's report of simultaneous overlay disappearance during system-map
and target changes merits attention to the shared state transport. The
existing Build 339 five-second scoped, non-renewing presentation grace and
immediate command invalidation are unchanged. This change removes one
demonstrable source of contention; it is not a diagnosis of the user's game.

Standalone Scout publishes `state.seq` and `events.latestSeq` from the same
bridge sequence. ShipTargeted updates the target projection but does not
append one of the ordered HUD events. Previously, the single HUD state poll
thread requested the ordered queue after every live state read, even if the
sequence was unchanged. An unnecessary blocked event request can delay the
next state read by up to its existing socket timeout.

After a validated complete event response and durable event commits, HUD
keeps an in-memory marker of the Scout session, confirmed sequence and
monotonic probe time. The next fresh Standalone state may skip the event
request only when that marker, current sequence and persisted cursor agree
and the probe is less than two seconds old. Zero is valid for a newly
verified empty queue; legacy sources and missing/malformed sequence fields
keep the original path. A changed sequence, session, cursor, disconnect,
expired/backward clock or failed/incomplete read forces validation. Existing
gap handling, persistent cursor, ordered event processing, retry and
bounded checkpoint-work loop are unchanged. The marker is never telemetry,
command, route or event authority. No service, permission, polling cadence,
observation lease, cache persistence or diagnostic counter is added.

## Regression

On local Python 3.12.16, a deterministic 100-state-read target-churn
fixture simulates 0.8 seconds of event transport latency per request with
two bounty events. The added work-budget assertion fails on the original
HUD (100 event requests), passes on the new code (11 event requests), with
both bounty events durably committed. The fixture verifies periodic
endpoint checks and immediate reads on the two event sequence changes.
The second regression covers valid zero, expiry, missing/malformed sequence,
legacy source, cursor change, reversed monotonic clock, endpoint failure,
disconnect and new session. All local HUD HTTP diagnostics and shared
overlay stability tests passed. This is a simulated request-count result,
not an in-game FPS, Windows compositor or actual network-latency measurement.
The existing Windows package and exact-source distribution review apply
before publishing a new HUD installer. Build 330 remains held.
