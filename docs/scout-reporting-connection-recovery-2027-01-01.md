# Scout website reporting: recover from extended outages

Baseline: `b169e4024e0cfe3def5871a441391c1c4cec5271` (Scout Build 513 fallback).

## Reproduced failure
The durable outbox previously turned a connection failure before any POST
into `review / connection_retry_limit` on the fifth attempt. With the
35/70/140/280 second deferrals this could halt reporting after less than
ten minutes of unavailable network access. The new offline regression
fails on attempt five with the baseline source, even though the mock
HTTPS connection never submits a report.

## Recovery policy
- A verified `ConnectionNotSent` remains deferred, with exponential
  backoff from 35 seconds to a maximum five minutes while the qualified
  owner is active. It does not bypass stop, journal or identity fences.
- The exact existing validated website rate-limit rejection for activity
  and snapshot routes can also remain deferred beyond five attempts,
  respecting its advertised delay. The activity and ingest server handlers
  return this rejection before applying the report. Other or malformed
  429 responses still require review.
- The attempt counter continues increasing as a durable completion fence.
  Only the exact known-unsent deferral reasons permit claiming beyond the
  old attempt cap. Ambiguous, idempotent market retries remain bounded
  by the original total attempt budget; a long offline period can therefore
  leave no additional ambiguous retries. Non-market ambiguous writes,
  interrupted sends, auth/TLS failures, invalid receipts and integrity
  failures still stop for review.
- All eligible lanes respect a shared account/scope network or rate-limit
  deadline, including when more than one deferred receipt exists. No changes
  to payloads, ordering, capture authority, EDDN consent, security policy,
  or external endpoints.
- Earlier `connection_retry_limit` receipts are recoverable only after
  explicit same-owner/same-journal resume and validation of every
  unresolved receipt. Restore just the exact fifth-attempt review to a
  paced unsent deferral; never alter other review reasons or resolved rows.
  This uses the same schema and retains the report ID, hash and attempt.
  Older applications remain conservative if rolled back.

## Presentation
The reporting dashboard now counts deferred reports as queued, not
manual review. The single sending row counts as queued only while its
actual in-flight task is owned by the local journal worker. An unowned
sending receipt still appears as review. A healthy writer with deferred
receipts displays **Retry scheduled** and explains automatic retry; a
confirmed recovery returns to Active. The classic reporting message
also identifies queued automatic retry.

## Validation
Mock HTTPS + real disposable journal/SQLite: eight pre-POST failures,
persisted cooldown, clean same-owner restart, verified 600-second rate
limit, exact original report and ordered next report delivered after
recovery. A pre-existing fifth-attempt review is recovered only when
no other unresolved blockers remain; incorrect owner and no explicit
resume are rejected. A genuine uncertain report stays subject to the
operator reconciliation policy. Tested continued TLS/refused and
ambiguous-write stops after the previous attempt limit, malformed 429,
bounded ambiguous market policy, shared backoff for both lanes, and
owned versus interrupted sending display. No live account, game client,
external send, or manual security inspection was used for these tests.
