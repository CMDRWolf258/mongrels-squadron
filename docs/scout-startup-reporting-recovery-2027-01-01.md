# Scout remembered website reporting: startup recovery

Baseline: `fd6d2e2b20ff26345f6f0dce8f3f3df92506b273` (Build 515 fallback).

The previous restore path consumed the existing DPAPI-protected, build-
and journal-scoped receipt before starting a worker that checked the
website identity. A temporary failure at that check lost the remembered
handoff and required another manual connection. Reproduced against the
baseline with an offline fixture.

## Changes

- After the existing journal qualification and saved-credential digest
  checks, start one read-only fixed-origin identity GET on its own
  bounded-worker executor, not the journal executor. The receipt is
  still unclaimed; there is no local reporting writer or POST authority.
- Temporary connection unavailability, HTTP 5xx and 429 wait for
  automatic recheck at 60, 120, 240 and then 300-second intervals.
  Valid numeric and HTTP-date Retry-After values can extend the wait.
  Persist the retry deadline in the same protected receipt for restart
  continuity; its creation time, scope, build, consent and original
  expiry are unchanged. In-process pacing uses monotonic time.
- Auth denial, owner/commander mismatch, redirects, malformed identity,
  TLS/security failures and other unexpected outcomes remain terminal.
  No less restrictive TLS context, new credential storage, or fallback
  origin is used.
- When verified, recheck receipt validity, journal scope and saved
  credential, durably consume the website portion, then transfer the
  same freshly verified transport to the journal owner. The transport
  is bound to the token and commander and must still be at most 30
  seconds old. A second network identity lookup on the journal thread
  is not needed. The existing Live evidence, exclusive SQLite writer,
  owner/scope/outbox and stop guards still apply. Actual outbox ambiguity
  is never reclassified as a transient startup failure.
- Stop, scope/credential change, expiry, failed durable claim and close
  cannot grant authority from a late background result. A failed claim
  closes the result and remains a review condition, not another automatic
  send attempt. Raven's separate receipt can proceed independently while
  the website identity is waiting, but not during the journal-owner
  transition.
- Dashboard/Connections show checking, retry scheduled or review instead
  of treating an offline startup as a completed connection. The existing
  Stop reporting action also cancels a pending remembered handoff.

This is limited to remembered website reporting. The previously approved
ordinary restart (30 days) and update (15 minutes unless marked wait-for-
game) lifetimes are unchanged, and another qualified game journal read
is required before restoration. No receipt is invented after an
unexpected exit. No historical events are captured retroactively while
offline, and neither EDDN nor Inara behavior is changed.

## Evidence

Offline fixtures exercise a blocked GET while repeated desktop restore
ticks continue; connection failure, interruption/restart and persisted
cooldown; 503 and 429 with server delays; verified GET-only completion;
durable receipt consumption before transfer; actual journal worker
activation without a second identity GET; proof expiry and token mismatch;
TLS denial, redirects, wrong commander, malformed response, auth denial,
late cancellation, changed scope/credential, expiration and storage
failure. Existing updater, Command Deck, outbox and desktop tests pass
locally. No live game, user credentials, actual external write or manual
Defender inspection is implied.
