# Mongrel ecosystem integration assessment — December 28, 2026 (CT)

**Assessment complete; product corrections not yet implemented.** Exact inspected main: [`7f00a6be3fba570113768f16b6501b65c15c20e0`](https://github.com/CMDRWolf258/mongrels-squadron/commit/7f00a6be3fba570113768f16b6501b65c15c20e0), following site modernization. The main smoke [52411360235](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52411360235) passed. This is a source and targeted integration assessment, not a renewal of full desktop/website release qualification. Exact relevant JavaScript and Python source and dependencies were retrieved and checked against Git blob hashes; all new probes use inert fixtures, no real tokens, account, gameplay, Remote KV/DO, rewards, Raven delivery, route activation or production write. Actual installed builds, production deployment state/storage mode, real account headroom, Cloudflare latency and cross-PC gameplay were not established.

## Existing integration: preserve these working paths

| Path | Authority and current boundary | Evidence |
|---|---|---|
| Elite journal → Scout → website activity → Orders/rewards | Authenticated normalized event ingestion, source storage and single writer/receipt handling. Server matching uses system, faction, work-cycle and activity type. Ambiguity is held; reward reconciliation is separately authoritative. A receipt means accepted ingestion, not payout or complete journal coverage. | `standalone/scout/live_reporting.py`, `report_delivery.py`, `functions/api/operations/scout-activity.js`, `lib/frontier.js`, `lib/order-activity.js` |
| Website → Scout/HUD → controller | Owner-matched authenticated feed of published Daily Orders, trade routes, scout jobs, carriers, alerts and optional BGS intelligence. Bounded response and projections, staleness/expiry and existing pacing. Rendering is not a second progress authority. | `functions/api/hud/feed.js`, `standalone/scout/website_feed.py`, `hud_website_feed.py`, `hud_bridge.py`, `experiments/overlay-renderer/operations_frame.py` |
| Personal mission cargo → Scout mission sync → member Wing Mining planner | Own commander/Frontier identity, requirement ID, quantity and observed delivery; independent from ship cargo accounting. Existing terminal tombstone and monotonic merge semantics pass in serialized executions. Planner uses user-confirmed uncommitted stock, imported outstanding demand and advisory calculations. | `functions/api/operations/scout-mission-sync.js`, `lib/scout-mission-sync.js`, `functions/api/member/wing-mining-missions.js`, `standalone/scout/mission_observation.py`, `js/wing-mining-planner.js` |
| Local logistics planning | Commodity acquisition, crew workload, multi-commodity packing, staging and shortfall search are deliberately advisory, not a shared work assignment, cargo custody or stock reservation record. Copying imports a requirement, not ownership or delivery evidence. | `js/logistics-integrated.js`, `js/multi-commodity-operation.js`, existing Stage 2 site work |
| Raven construction, mining, Scout Link, Surveyor | Keep each independent consent, sender/recipient identity, observation freshness and receipt/review gate. A Raven requirement decrease is not interchangeable with a website event or planner estimate. Scout Link private ship share remains admin-scoped; no expansion of member telemetry exposure. | `standalone/scout/raven_runtime.py`, `docs/automatic-mining-deposit-sharing-2026-12-23.md`, `docs/scout-hud-website-integration-2026-12-25.md`, `functions/api/scout-link/ingest.js` |
| Wolf BGS Control → strategy | Owner-only, explicit read-only Strategic Assessment of saved policy and observations, separate publication authority. Sampled historical archive/imported outcome evidence and dormant compact ledger/pilot work do not constitute live causal intelligence. | `functions/api/operations/wolf-bgs-strategic-plan.js`, `docs/bgs-historical-intelligence-dashboard.md`, `docs/bgs-storage-cost-verification.md` |

## Confirmed gaps

### I-1 — High: incomplete squad progress is presented and cached as complete

In `functions/api/operations/order-reports.js` (`summarizeVerifiedCurrent` / `readOrderProgressSnapshot`, lines 198–288 on base), individual activity reads that fail are converted to null, and a failed whole aggregation returns an empty object. The cache accepts the resulting partial/empty map for up to the existing 10-minute age window. `functions/api/hud/feed.js` (`orderProgress`, lines 252–269) and `js/daily-orders-v2.js` (`reportBlock`, lines 357–373) interpret absence as zero and present numeric tracked progress with no read-coverage state. An outer feed timestamp is response-generation time, not proof each data source was complete. Even healthy account reads do not establish complete real journal coverage.

**Executed reproduction:** two distinct synthetic linked commanders, one INF order with target 8, contributions 2 and 5. Healthy 7/8 (87.5%); one failing source on a cache miss 2/8 (25%); recovering the store does not recover the next read (cache hit 2/8, no new activity reads); all activity-store reads failed yields an unqualified 0/8. No production failure was observed. Both website and HUD use the same snapshot helper; old cache can remain until expiry or existing invalidation. Manual reports remain independent.

**Correction acceptance:** explicitly distinguish complete **read of the known eligible cohort** from partial, unavailable, cached/stale, and no known sources. Preserve known contribution and its units as an explicitly qualified lower bound if useful; don't show failed/missing as zero, false completion/noncompletion or silently cache as a current complete snapshot. Carry coverage/source timestamp through website, Scout manual projection, HUD bridge and supported HUD renderer/controller; old clients need safe backward-compatible projection or version gate. Reuse current cache/polling/invalidation; no forced repeated expensive reads, new resource, reward-rule or inference changes. Test all-read failure, partial failure, recovery, cache hit/miss/expiry, genuine zero, missing bindings, legitimate source-list caps, unchanged successful matching/rewards and fresh feed with stale component.

### I-2 — High: cross-PC mission sync read/modify/write can lose terminal evidence

`functions/api/operations/scout-mission-sync.js` POST reads the owner's whole KV record, runs `mergeMissionSync`, then writes the whole record. `lib/scout-mission-sync.js` correctly guards terminal IDs in **serialized** merges. The endpoint does not serialize two requests which read the same prior state. A local one-writer policy does not necessarily serialize distinct machines with the same verified owner. This is an exposed concurrency condition, not evidence the owner has run both machines at once, or that their real mission data has been lost.

**Executed reproduction:** the same synthetic commander has two valid distinct Scout tokens; seed active mission 123 with 100 t and one update 40 t; terminal event is newer than old progress. A fixture holds both requests' read of the same prior record. Closure commit is deliberately first, the old progress commit last. Both actual endpoint responses are HTTP 200, accepted 1; GET returns the active 40/100 t mission. Sequential merge of identical events preserves the tombstone. A concurrent independent update could also be lost. Existing tests cover sequential cross-PC restore and identity, not this forced interleaving.

**Correction acceptance:** one authoritative atomic owner-scoped update, normal monotonic merge unchanged, both distinct missions retained, closure wins regardless of write order, same operation replayed idempotently, failure never acknowledged as durable; tests for restart, old-client compatibility, bounds, identity separation and recovery. Inspect existing transactional member-storage capacity/deployed mode first. Do not introduce a KV advisory lock as atomicity, create a new Cloudflare resource, migrate/delete existing records, or authorize a new account/cost without a separate owner-approved design, backup and rollback. This follows the existing activity migration and receipt principles. No real in-flight mission reenactment.

### I-3 — Medium-high: capped current orders hide important work without truthful omission disclosure

`functions/api/hud/feed.js:summarizeMission` counts all active orders but returns the first 24 in publication order. The standalone manual `website_feed.py:project` calculates omission after the server cap, and `hud_website_feed.py:project_hud_feed` does not retain the full server system list. `experiments/overlay-renderer/operations_frame.py` uses the received order list and a system filter; order beyond that list cannot be selected by system there. These bounds protect payload size and should remain.

**Executed reproduction:** 30 active orders, 30 systems, last entry critical. Raw feed count 30, returned 24, critical last omitted; actual manual Scout projection reports mission count 30 and omitted 0. HUD projection contains count 30 and 24 rows. This does not imply the real current squad has more than 24 active orders. It shows a bounded feed can hide important work precisely when the squad expands.

**Correction acceptance:** use a deterministic priority/relevance ordering or bounded explicit context request with no additional recurring calls, retain total/returned/omitted counts and scope, ensure relevant current/selected system and critical items are discoverable or link to the complete authorized website view. Do not change server actual order priorities, work-cycle membership, automatic publishing or claim an omitted row does not exist. Test 24/25/30+ orders, equal priorities, selected/current system, stale data, guest/no-access, mixed versions, and feed byte budget.

## Further integration design (not bugs established in production)

* **Manual fallback / late Scout delivery:** the website tells members to report only work Scout did not capture, and sums manual and verified contributions. Manual reports generally do not carry an exact journal occurrence ID. A late verified report could overlap a manually described action. Do not automatically subtract or overwrite manual reports based on numerical similarity. Review and label possible overlap, retain manual fallback and existing reward matching, and qualify only with evidence. No duplicate payout proven by this review.
* **Operation context:** published BGS orders already have stable IDs, revisions, logical keys, system/faction, reporting type and explicit work cycles. Expose a bounded display-only current/selected task context using that authority and locally observed system; optional clear user selection for ambiguity. Scout can show orders relevant to the commander's current location, launch the proper website view, show qualified progress/remaining amount and explain whether the last journal activity matches. The HUD should mirror the same projection; no implicit new assignment, job claim, route activation or payout. Journal events continue to be attributed by the existing server, not a local selection. A newer order revision or cycle must invalidate obsolete context.
* **Logistics context:** extend the handoff between the personal mission requirement, local multi-commodity / crew / carrier plans and the active flight context. Treat importing demand, confirmed cargo aboard, carrier custody, completed delivery, and Raven/mission confirmations as distinct. Start with an explicit read-only or copy handoff, not a new shared operation database. Any later squad-shared assignments, cross-member supply or cargo reservation need a clear authorization, actor and source/receipt contract. Do not expose other players' private mission or inventory records by default.
* **BGS feedback:** make qualified current-work observations readable as current operational evidence, not causal influence estimates. Explicitly keep historical evidence/cost/coverage and automation activation gates from `docs/bgs-storage-cost-verification.md` and the existing BGS master plan. Do not enable dormant capture, new polling, storage, automatic order generation/publication or history calibration here.

### Existing targeted regression results on inspected base

All completed successfully locally with real repository source (Node 24.24.0, Python 3.12.16); initial missing-file errors from the selective checkout were resolved by fetching exact dependencies and rerunning. No physical PC or live website request.

| Command | Result |
|---|---|
| `node scripts/test-scout-receipt-contract.mjs` | Actual Python codec, website receiver, order/reward units, replay/exclusions passed |
| `node scripts/smoke-standalone-activity-contract.mjs` | Historical and actual synthetic ingestion, cross-source colonization occurrence/replay, trade localization/occurrence/reconciliation passed |
| `node scripts/test-scout-mission-sync.mjs` | Serialized cross-PC identity/closure, contradictory quantity and 264 retained closure scenarios passed |
| `python scripts/test-scout-mission-sync.py` | Legacy and standalone client restore active-ID, explicit cargo progress, retries, identity and tombstone qualification passed |
| `node scripts/smoke-logistics-integrated.mjs` | 1,152 exact capacity/stock/budget cases and geometry/unknown/premium bounds passed |

Reproduce the three diagnostic probes at the assessed base with the complete repository checkout (Node + Python available):

```sh
node docs/integration-probes/order-progress-coverage.mjs
node docs/integration-probes/mission-sync-concurrency.mjs
node docs/integration-probes/order-feed-coverage.mjs
```

These probes print characterization observations; they deliberately use synthetic storage and the exact assessed code. They are not normative success tests or CI gates that bless the current defect. Convert those observations into positive failure/recovery regression assertions in each corrective PR. The concurrency fixture forces particular prior KV semantics and will need a new transactional fake after migration.

## Bounded recommended implementation sequence

1. **I-1, progress trust (first corrective PR, Sol High):** coverage contract and existing-cache recovery; qualified representations across website/Scout/HUD. No new production resources. Older clients must not silently turn unknown into zero.
2. **I-2, mission-sync atomicity (Sol Extra High for design):** assess existing transactional authority and storage mode, then qualify a compatible change. Separate explicit approval if production migration/resource/cost is required. No new storage until justified.
3. **I-3 + operational context (Sol High):** fix bounded feed omission/relevance and create a practical read-only current-order handoff with clear unit, cycle and receipt boundary. Qualify website/Scout/HUD cross-version and context switching. Keep targeted scope.
4. **Logistics flight-context handoff (Sol High):** use existing confirmed mission/hold/carrier/Raven observations without replacing the local planner or inventing shared custody. Defer shared assignments/storage until the read-only workflow is useful.
5. **Optional BGS feedback, only when existing evidence gates are met:** already part of the separate BGS master plan; do not duplicate that project or expand this audit into autonomous orders.

Stop assessment here. The next task is correcting I-1, not another broad audit or a UI rewrite. The prior website modernization remains closed. Separate real gameplay confirmation, native build publication and cloud deployment from synthetic qualification.
