# Controller display-field performance — 2026-12-27

Scope: seven read-only field lookups during Controller state assembly.
Previously, each cloned the entire detached Scout JSON observation even
when the consumer needed only a system, surface status, carrier ID, or
faction scope. Each now uses a fresh lock-protected JSON projection of
exactly the needed top-level keys, retaining missing versus null, nested
detachment, and the original lookup points. The main observation and all
command-capable selection/navigation paths still use their ordinary full
reads. There are no cache, poll cadence, journal, render, route authority,
mining capture, sharing, or reporting changes. Pinned row checks, pending
navigation activation, and center-only navigation remain unchanged.

## Qualification

Existing permanent Controller PA projection test extended with an
8-scenario read-only display comparison. It restores full reads at the
same seven lookup points as a control; compares complete Controller
responses (except monotonic revision), complete temporary store contents
and save call counts; requires exactly seven fewer complete reads in each
scenario. Cases include missing surfaceDisplay, explicit null,
Rhino/current body versus retained ship body, mismatched system and body,
missing state, queued center-only navigation and off-body pending
navigation, owner-carrier change, and faction balance. Explicit selection
and bearing behavior are not rewritten. The fixture also checks detached
nested data and fresh re-sampling after observation replacement.

Exact pre-change HUD source blob
`3670751ce8ad40be16939d80479c70ac19bb1552` plus existing PA test passed
locally (24 full reads for each generic/large-registry response). Candidate
passed the same existing PA test (17/17 full reads) and added eight cases.
Source compilation passed.

Optional benchmark:
`python scripts/test-hud-controller-voice-projection.py --benchmark-display`
(no timing threshold in CI). Local Linux interpreter, background workers
disabled, isolated temporary store, no renderer or external network.
100 warmed calls per scenario and mode; full-copy control uses the new
source but restores the original full-read overhead at the same points.
The deliberately synthetic larger observation includes a site-feed registry
and exploration body list; no user data.

| Fixture | Scout JSON size | Full-copy control median / p95 | Projected median / p95 |
|---|---:|---:|---:|
| Small | 369 bytes | 1.248 / 3.438 ms | 1.181 / 3.174 ms |
| Larger | 15,996 bytes | 35.387 / 49.292 ms | 30.068 / 40.248 ms |

The deterministic result is 7 fewer full copies (24 to 17 in the generic
PA fixture, 29%); local timing varies, especially small observations.
Neither the benchmark nor this change establishes actual Windows / game
FPS, renderer resource use, or live Rhino deposit sharing. Owner's reported
flickering is still open pending the next mining session; this optimization
is not a flicker fix.
