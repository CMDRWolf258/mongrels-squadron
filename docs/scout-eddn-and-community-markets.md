# Scout public EDDN and community market sources

## Consent and coverage
Scout's Connections page has an independent Community data (EDDN) control.
Default off; enabling requires a native confirmation and persists per Windows
Scout installation for all commanders in the selected journal directory.
Revocation stops new sends and clears queued observations; an already in-flight
HTTP request can finish. No Frontier or squad website credentials are passed.
The uploader ID is a random installation-specific identifier. Public records
may disclose which systems and ports have been observed. The EDDN relay
obfuscates uploader IDs; never treat public galaxy observations as private.

Initial coverage: Live journal Market.json commodity/3, Outfitting.json
outfitting/2, Shipyard.json shipyard/2; journal/1 Docked, Location, FSDJump,
CarrierJump, Scan and SAASignalsFound. Public fields are explicitly projected
and sidecars must match event timestamp, station, system and MarketID.
Live append qualification is independent of the website writer; historic
replay, unsupported game modes, malformed snapshots and legacy/beta versions
do not publish. The bounded volatile sender drops expired items (no disk
replay), retries transient failures once after >=60 seconds, never retries
HTTP 400/426, and exposes accepted/pending/dropped counts. Actual EDDN
acceptance does not guarantee when any downstream service ingests a record.

Journal-derived station market, shipyard and outfitting updates require
opening the respective game panels. Automatic dock-triggered CAPI collection,
additional EDDN schemas, and downstream service-specific integrations are
separate parity work. Do not run two community publishers for the same session.

## Website sources
Trader's Outpost compares Spansh, Ardent Insight v2, and recent direct Scout
observations. Commodity search supplements local-system and bounded radius
queries; rare buy-source allocation deliberately retains its established
Spansh/Scout logic. An absent result from a filtered provider is not evidence
that a commodity has zero demand. Explicit newer zeros override older prices.
Loop searches query the starting system and at most five nearest distinct
Spansh candidate systems. No galaxy-wide ingestion/stored replica. Every
route leg uses each commodity's observation timestamp and source, not a
blanket station refresh timestamp. A strict age cutoff applies per leg.
Direct Scout wins equal timestamps; other providers cannot revive older
orders omitted by a newer full snapshot. BGS ownership metadata is not
inferred from commodity data. Fleet carrier moves are not merged across
locations. Market search source status and incomplete coverage are visible.

## Qualification
- EDCD live protocol and exact schema definitions:
  https://github.com/EDCD/EDDN/tree/live/schemas
  https://github.com/EDCD/EDDN/blob/live/docs/Developers.md
- Public Ardent API contract:
  https://github.com/iaincollins/ardent-api/blob/main/README.md
- Automated fixture tests never send synthetic data to EDDN. The first
  actual opt-in live observation is required to verify downstream receipt.

## Direct market reliability follow-up

Direct squadron market reports are independent of opting in to public EDDN.
Trader's Outpost can use an acknowledged Scout snapshot even while external
providers still show a much older market. Prices, demand and supply are
observations, not guarantees. The exact capture timestamp does not change on
retry.

* A confirmed server-excluded activity receipt is acknowledged without credit
  or reward. Same-owner/same-journal legacy receipts with that exact exclusion
  reason are recoverable without replay. An explicit out-of-scope facility
  rejection is a skipped snapshot, not a token failure.
* An explicit non-market report rejection pauses ordered activity and reward
  delivery for review, but newly captured market observations can proceed in
  that same verified reporting session. Unknown authorization, integrity,
  scope or transport-security failures still stop delivery. Ambiguous earlier
  non-market receipts still require review before starting a new writer.
* Only independently timestamped, idempotent market snapshots retry transient
  server/network failures. Other ambiguous mutations remain review-only.
* Capture the exact matching market sidecar before a subsequent dock mutation
  in the same poll; keep the delayed sidecar resolution path. Authoritative
  Docked identities can restore missing (not contradictory) system context.
  Equivalent Odyssey-settlement type labels do not override exact identity.
* Scout Reporting shows the current market capture, queued/retry/review state,
  or exact acknowledged store receipt and observed time, separately from EDDN.
* The settlement fixture reaches the actual direct market storage and loop
  optimizer with a synthetic 60-day-old community observation, then verifies
  replacement with the newer capture, updated demand/quantity, price and source.
  It does not publish fake live observations or claim a particular live station
  was refreshed.

The server's direct market observation store and community sources still have
bounded coverage. A live observation must reach the store to change the result;
the app never substitutes the current clock for an old observation.
