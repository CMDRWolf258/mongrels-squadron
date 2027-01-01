# Scout HUD response consistency — 2027-01-01

Baseline: main `edb3dd159980461d8e27dc59a2bd209d266b6063`
(Scout Build 509 source `4817df02f7d47ed82b4639750d1ae0650189b72a`,
identical bridge). No Advanced HUD binary, renderer, polling cadence,
website/EDDN reporting, credentials, settings, installer or release policy
change is included.

## Reproduced faults and scoped corrections

- The real HTTP state endpoint previously gathered state/age and then
  independently re-read the current publication to classify a missing
  snapshot. If a same-session journal append completed between those reads,
  the 503 reply could be classified as a hard disconnect rather than a
  qualified catch-up. The converse could borrow a later catch-up
  classification for a genuinely unavailable sample. The state, age and
  error classification now come from the same locked publication sample.
  Native callers retain their existing two-value API. The existing
  presentation-only catch-up lease is not extended or renewed. Neither
  503 result authorizes any command, receipt or event processing.
- Invalid event cursor responses and unavailable Raven command responses
  previously performed HTTP output while holding the shared publication
  lock. Their existing status codes and error data are captured under the
  lock, but serialized and transmitted after releasing it. Raven command
  execution, freshness checks and event cursor validation still use the
  same authority lock. No new concurrency or additional worker is added.

## Verification

`python scripts/test-overlay-stability.py` extends the existing real
journal -> Scout -> loopback HTTP test. It uses completed/partial Music
records and a controlled interleaving after the state read; verifies both
directions of the classification race, subsequent healthy HTTP state, and
strict authority invalidation. It also delays actual HTTP error response
generation at the handler boundary, asserts the publication lock is
available, and successfully makes an independent state call while the
error response is held. A fake Raven command implementation must never run
on the unavailable path. No live website request or player data is used.

The old source fails the new catch-up race check and, when independently
exercised, both blocked-error lock checks. The changed source passes all
three and the reverse-classification case. The existing full journal,
HUD integration, shared overlay stability and native race-runtime
(`--bridge`) tests also pass locally.

These tests establish a specific timing and lock-contention correction,
not that the reported real in-game map/target flicker has been fully
resolved. Ordinary gameplay remains the practical validation of that
symptom; no dedicated owner testing or manual security inspection is
required for this source change. Routine frozen Windows qualification and
release integrity checks remain separate from the local fixtures.
