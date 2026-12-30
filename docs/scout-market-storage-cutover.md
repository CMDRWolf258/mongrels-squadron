# Transactional Scout market storage — issue #831

## Behavior and limits

The old `trade-market-scout-snapshots-v1` KV record used read/modify/write for
all markets, so concurrent successful reports could overwrite each other. It
also silently discarded older stations after 300 entries.

The existing private SQLite-backed `mongrel-activity-store` Worker now has an
isolated market schema in one reserved Durable Object ID. No additional
namespace, service, public Worker endpoint, Pages binding, or activity/reward
schema migration is required. Calls use the existing `ACTIVITY_STORE` binding.
Market rows are keyed by market ID (text, not a JavaScript number); a strictly
newer observation wins atomically, equal and older observations do not replace
it. Successful writes wait for storage durability. The original KV key is
retained and never written after cutover.

Capacity is deliberately limited to **3,000 complete market records**, up to
250 commodities and 256 KiB per serialized record. No global eviction: at
capacity, new IDs receive an explicit retryable 503; known IDs can still be
updated. The size cap bounds payloads; the system has one record per station,
not an ever-growing observation history. Monitor count/capacity before
expanding. The theoretical maximum raw data is 750 MiB plus indexes and SQLite
overhead; typical full station records are smaller. Existing 300-record
limit is retained in legacy mode until cutover. Query windows select up to
300 station markets or 8 MiB of serialized snapshots — exact provider IDs first, then named systems and
verified radius — and report partial coverage when the result window clips.
Reads use indexes and bounded output; even if a coordinate range scans a
large portion of the database, the initial maximum is 3,000 station rows.
No new paid service or billing plan is enabled by this implementation.
Actual account headroom must be checked before enabling; Worker requests,
duration and SQLite rows still count toward the current plan's allowances.
See [SQLite storage pricing](https://developers.cloudflare.com/workers/platform/pricing/#sqlite-storage-backend)
and [SQLite API](https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/).
One upsert changes at most one snapshot and the associated indexes and
occasionally one counter/activation row; no full aggregate rewrites.

## Safe production activation (one deployment, no Scout/HUD update)

`SCOUT_MARKET_STORE_MODE` is an independent Pages environment variable.
Unset/default `legacy` deliberately preserves the prior website behavior.
The new store must be provisioned and verified before accepting live writes.
The existing activity/mission storage settings remain unchanged.

1. On main, run **Provision approved activity store** with `provision=true`
   using the already approved Worker deployment credential. Verify deploy
   success. It deploys the Worker code only, not any bindings or modes.
   Do not use synthetic reports against live storage.
2. Confirm the production Pages revision includes this change, the private
   Worker status is available, and the plan has storage headroom. The admin
   page is `/operations/market-storage-migration.html`. It displays the
   legacy market count, SHA-256 fingerprint and new store readiness.
3. Set production Pages variable `SCOUT_MARKET_STORE_MODE=freeze` and deploy
   that same revision. Verify the admin page shows **freeze**. Legacy reads
   remain available; market submissions receive retryable 503, not false
   success. Plan for a short pause; do not ask a commander to revisit a
   station. Leave other Scout streams and activity storage unchanged.
4. Wait at least two minutes after the frozen revision is serving traffic,
   to let pre-cutover KV writes become visible and old in-flight requests
   settle. Refresh status and verify the original fingerprint is stable.
   If other production deployments can still accept legacy writes, stop
   them before continuing. Click **Verify and migrate**. The server copies
   rows in bounded batches, verifies exact market identities and SHA-256
   fingerprints, and marks the database initialized only if the complete
   manifest matches. No legacy deletion or new fake market observation.
   Check the verified count and original fingerprint again. If the original
   fingerprint has changed, do NOT proceed. Recheck freeze, and use the
   reset-staging action only before any durable upsert has occurred.
5. Set `SCOUT_MARKET_STORE_MODE=durable-readonly` and deploy. Inspect status
   and one existing previously recorded market via Trade Loop Finder and/or
   market search. Confirm its actual market ID, timestamp, price and volumes
   match the stored observation. Reads never fall back to stale KV.
6. Set `SCOUT_MARKET_STORE_MODE=durable` and deploy. Normal reports resume.
   Confirm the next naturally occurring Scout receipt and matching route
   information when possible. No forced gameplay test. Report any missing
   live verification separately from automated tests.

When a migration is paused or partially seeded, repeat **Verify and migrate**
with the same fingerprint; the seed is idempotent. If a fingerprint changed
during the freeze, after verifying the changed source is stable, a site admin
may use the page's **Reset unactivated staging** control; the Worker refuses
this operation after any durable upsert. It deletes only unactivated staging
rows, not the KV source or any active market database.

## Failure and rollback rules

* Before any durable upsert, the operator may abort and return to legacy mode
  (with the original key intact); later re-freeze and re-verify before a new
  migration. Do not leave two deployments accepting traffic using different
  writers.
* After durable activation the safe rollback is **durable-readonly**, not
  legacy. Keep the new Worker and data, pause writes and investigate. Returning
  to the old KV writer after durable writes would omit new observations. A
  separate verified export/restore would be required; there is deliberately
  no destructive automated active-store reset.
* Missing bindings, failed commits, capacity, or uninitialized database cause
  failure receipts; no fallback write to the old KV key. Community market
  results display an explicit warning if the direct store is unavailable.
* The site's authenticated administrator endpoint verifies signed sessions,
  admin role, same-origin requests, frozen state and expected fingerprints
  before seeding. The public Worker remains 404.

## Qualification

The CI storage test runs the actual private Worker dispatch and SQL statements
against Node's SQLite engine with committed transactions. It also invokes the
actual authenticated market ingress, admin migration endpoints, commodity search
and loop optimizer using synthetic observations in isolated test storage.
It covers concurrent reports by distinct commanders and same-market older
replays, rejected/duplicate requests, interrupted migration and exact manifests,
read-only and durable modes, transaction rollback, delayed storage acknowledgment,
restart, more than 300 retained stations, bounded reads, capacity, and source
outages. The Wrangler dry-run checks the actual Worker bundle. Neither proves
production binding, live migration, or Hara's market freshness. The final
qualification must record those separately.
