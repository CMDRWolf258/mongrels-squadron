# QA-B: transactional activity storage

The existing activity history is owner-scoped in DAILY_ORDERS KV. Its
read/modify/write operation is not atomic. The new namespace is SQLite-backed
and uses one Durable Object per owner. The transaction includes reconciliation
and all changed snapshot chunks; the existing 1000-event rolling retention
policy and reward semantics are unchanged. This is not an expansion of history.

## Deployment and migration (not automatic)
- Default ACTIVITY_STORE_MODE is legacy; the new worker is namespace-only,
  with workers.dev and previews disabled. No secrets are required by it.
- Deploy workers/activity-store/wrangler.toml using a properly scoped account
  credential. Bind MemberActivityStore to the Pages project as ACTIVITY_STORE.
  Keep the current legacy mode until local and remote staging qualification.
- Enumerate every frontier-bgs-events: key (including Scout-only owners).
  Back up the exact JSON records and key inventory securely, not in Git.
- Stop activity ingestion and scheduled Frontier sync, set mode freeze,
  redeploy, drain old in-flight requests, and verify that the KV inventory
  and contents are stable after KV propagation. Reads still use KV; writes
  fail closed. Do not use a stale preview deployment for ingestion.
- In the freeze deployment, use the site-admin migration endpoint to seed
  each owner and verify exact equality (including metadata). Repeated seeds
  never overwrite an initialized object. Investigate any mismatch before
  proceeding. Confirm the entire inventory is verified; do not proceed on
  partial migration. Do not delete the old KV records.
- Set mode durable and redeploy only after verification. All activity reads
  and writes then use the binding. Missing bindings or unmigrated existing
  owners fail closed. New owners with no legacy record bootstrap empty.
  Resume normal ingestion after checking both sources and reconciled totals.
  Do not enable standalone reporting or change settled rewards as part of
  this migration.
- If rollback is required AFTER writes occur, set durable-readonly, stop
  ingestion, drain requests and export every authoritative object (including
  newly created owners). Reconcile and restore those exact snapshots to KV
  under a write freeze; verify parity before re-enabling legacy mode. Never
  simply flip the mode back to legacy after new activity has committed.
  Keep backups and the Durable Object namespace until independent acceptance.

The shared HUD signal remains best-effort and outside the transaction.
The storage operation does not acknowledge until its transaction completes.
A retry after a lost response uses the existing deterministic identity rules.
Actual Cloudflare account bindings, migration, monitoring, and production
reconciliation require deployment access; GitHub CI cannot establish these.

## One-time provisioning from GitHub

The manual **Provision approved activity store** workflow builds the Worker
without credentials first. With the provision input unchecked it only performs
a dry run. With the input checked on main, it deploys only the private Worker
defined in workers/activity-store/wrangler.toml. It does not change Pages or
copy any activity records.

Create an account-scoped Cloudflare API token limited to the necessary Workers
Scripts edit permission (and Account Settings read if needed for deployment).
Put it in the repository's Actions secret
ACTIVITY_STORE_CLOUDFLARE_API_TOKEN. Set the repository Actions variable
ACTIVITY_STORE_CLOUDFLARE_ACCOUNT_ID to the intended account ID. Do not put
credentials in a chat, file, code commit, or workflow input. The token is not
the existing BGS publication token. Remove or revoke it after provisioning
if ongoing automated Worker updates are not needed.

Cloudflare dashboard: Workers & Pages -> the existing Pages project ->
Settings -> Bindings -> Durable Object. Add ACTIVITY_STORE pointing to
MemberActivityStore in mongrel-activity-store. Keep ACTIVITY_STORE_MODE
unset (legacy) until the controlled migration. The new Worker has no public
route or workers.dev URL. Do not bind a preview deployment to a production
namespace for testing writes. A binding needs a redeployment to take effect.

Migration interface: authenticated site administrator, same-origin
/api/frontier/activity-migration. GET inventory supports cursor pagination;
GET with ownerId returns exact state and SHA-256. POST with ownerId and sha256
requires X-Mongrels-Request: mongrel-activity-migration and freeze mode.
Only a matching legacy record can seed the object; check every inventory
entry against its original hash. The read-only durable rollback inventory
also includes inventory=new. Backups contain private activity and must
stay local and protected. No automated cutover is permitted by this workflow.

Official deployment references:
- https://developers.cloudflare.com/workers/ci-cd/external-cicd/github-actions/
- https://developers.cloudflare.com/pages/functions/bindings/
