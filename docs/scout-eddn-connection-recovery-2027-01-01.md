# Public EDDN connection recovery and active-job deduplication

Baseline: Build 517, website fallback commit `feff892a3ac89d5ab52b1d8e4ba57792be3a6431`.

The original sender made the HTTPS request without an explicit connection
phase. Every network exception looked like a possibly submitted observation;
only one retry was allowed, and queued observations could each attempt a
connection during the same outage. The mocked HTTPS recovery fixture fails
against this baseline.

- Explicitly establish the existing fixed-origin, verified TLS connection
  before POST. Only an ordinary OSError from that connection phase is
  classified as known-unsent. TLS failures receive no automatic retry.
- On known-unsent failures wait 60 seconds across the entire gateway queue,
  including new captures; this pause survives consent toggles in the process.
  An eligible original observation can retry again within its existing
  five-minute lifetime. The original payload and timestamp never change.
- Preserve the previous single uncertain-send retry budget (including 429
  and transient server responses). Known-unsent failures consume none of
  that budget and never replenish an already-used retry. A lost response
  may still mean EDDN accepted an observation; this is not an exactly-once
  delivery guarantee. The existing Retry-After behavior remains independent.
- Prune expired jobs while waiting, retain priority/queue capacity,
  latest-station-snapshot replacement, consent epochs, and no disk replay.
- Keep each queued and active job's exact payload fingerprint independent of
  the bounded rolling history; refresh missing history on completion.
  No identical pending/in-flight job is added under cache churn. This is
  bounded in-memory deduplication, not durable remote deduplication.
- Display a gateway connection pause separately from a gateway rate limit.
  The squad website's durable outbox and Inara are unchanged.

Tests: actual production HTTP transport with fake HTTPS connection objects
and injected clocks; three consecutive pre-POST failures, original market
and scan delivery in priority order after recovery, uncertain response
followed by offline connection and another lost response, TLS rejection,
expiry during pause, consent revocation and re-enable, and rolling history
eviction during a blocked send. The existing public EDDN suite exercises
all prior projection, privacy, rate limiting, supersession and consent
regressions. No real uploads or live game session were used.
