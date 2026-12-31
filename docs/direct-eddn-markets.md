# Direct EDDN market pilot for Trader’s Outpost

The repository defaults to off. This adds no member software, permissions or accounts.
The pilot listens for public commodity prices. It cannot upload to EDDN or write to the private Scout market store.
The existing Windows Scout publisher, account connections, ordinary commodity searches, automatic watches and Community Goal jobs are independent.

## Scope

- One private subscriber connects to the [EDDN relay](https://github.com/EDCD/EDDN/blob/live/docs/Developers.md#receiving-messages). It receives the stream, decompresses bounded messages locally and keeps only the newest eligible [commodity/3](https://github.com/EDCD/EDDN/blob/live/schemas/commodity-v3.0.json) snapshot for each market ID.
- The receiver accepts numeric Live 4.x and CAPI-Live-market versions. It skips test schemas, known carriers, malformed or duplicate fields, invalid quantities, future timestamps and observations older than 24 hours. The public feed is untrusted. Passing these checks does not authenticate a price.
- A single container holds up to 20,000 markets or 48 MiB of serialized price data, whichever fills first. Older insertions are evicted first. Data past 24 hours cannot be served. Restarts empty the cache. No replay, raw frame archive, uploader tracking or per-message database writes.
- The interactive two- and three-leg loop search makes at most one private lookup with up to 200 numeric market IDs. The listener receives no member credentials, commander names, loadouts or planned routes. A 900 ms deadline, a 2 MiB response limit, loss of traffic for 90 seconds or loss of eligible observations for five minutes protects the normal search. A failed lookup leaves the existing results in place.
- The listener supplements known station and commodity candidates. An exact market ID, station and system match is required, with a strictly newer in-game observation for that commodity. Ties keep the existing source. Explicit zeroes can remove a trade. An omitted commodity keeps its original price and age. No station metadata, rare allocations or ownership changes. Carrier and megaship candidates are excluded.
- The feed cannot discover a station omitted by all other sources. It cannot recover observations sent before it connected. No new observation means no new timestamp.

## Verify locally

From the repository root use Python 3.12 with pyzmq 27.3.0 and Node 22 with ES modules enabled (or Node 24).

```sh
python3 scripts/test_eddn_market.py
node --experimental-default-type=module scripts/test-eddn-market.mjs
node --experimental-default-type=module scripts/smoke-trade-loops.mjs
```

On Node 24 omit the experimental default type flag. The first two tests use a synthetic ZeroMQ publisher, local HTTP service and stub market providers. The third covers the existing website sources. The optional read-only command below listens for 45 seconds and prints aggregate counts only. It runs no website service.

```sh
python3 workers/eddn-market/listener.py --sample 45
```

A successful program exit with zero retained markets does not qualify the network connection. Compare compressedBytes, frames, market, retained, olderOrDuplicate and invalid. The [EDDN monitor](https://eddn.edcd.io/) shows overall network counts. A short sample cannot establish freshness in any particular system.

### Read the pilot results

Run `python3 scripts/test_eddn_market.py --probe` to repeat the workflow's
read-only sample. Over 45 seconds it selects the first eligible report in
each of up to five distinct public systems. For each report it requests
Spansh and Ardent as soon as the listener delivers it, then repeats both
lookups 30 seconds after the first comparison finishes. Both passes use
the same captured report. The Spansh-only comparison reuses the first
response. No Scout data, site settings or paid listener are involved.
Only aggregate counts are printed.

- Compare `compared`, `exactMatches`, `newerOrders`, `changedOrders` and
  `clearedOrders` in each pass. Equal timestamps with conflicting values
  are counted separately. A newer timestamp can have identical prices
  and quantities.
- The follow-up tracks the original newer orders by market and commodity.
  A missing price stays unverified even if the total number of matches rises.
- The simulation checks same-system, two-leg searches for a 1,234 t ship
  requiring large pads, up to 200 stations. `limited` counts searches with
  a partial page or unavailable provider separately from `complete` searches.
  `withRoute` counts systems with a viable loop before
  or after applying the sample. `changedBest` includes a route appearing
  or disappearing and changes to the recommended stops, cargo, price,
  load, bulk risk or scouting status. A new source label alone has no effect.
- Check provider availability and matching counts for both passes. Missing
  coverage can change the denominator. Orders at one station are related,
  and these short samples do not establish performance across the galaxy.

## One-day trial, only after infrastructure approval

1. Check Workers Paid, Containers, billing headroom and service-binding support in the same account as Pages. Review [Container pricing](https://developers.cloudflare.com/containers/pricing/), [Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/) and [Durable Object pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/). No Cloudflare deployment is performed by this repository's pilot check.
2. From workers/eddn-market with Docker and Wrangler installed, validate with `wrangler deploy --dry-run`. Set PILOT_START_UTC to one fixed ISO UTC start time with Z in the deploy configuration. Deploy the private mongrel-eddn-market-pilot Worker only. No public routes or workers.dev preview. The five-minute trigger addresses one named object and one Lite container. Each restart uses the same absolute end time. Never set the start from the current time on each tick.
3. In Pages, bind the service as EDDN_MARKETS and set EDDN_MARKET_MODE to `compare`. Redeploy Pages. Only the private Worker may serve the pilot lookup. Blank mode and unknown values skip it. The trigger owns startup, so allow a tick to start and warm up. If traffic is missing the search will show an unavailable notice. Check aggregate container logs before drawing conclusions.
4. Run ordinary same-system and radius searches at different times for active and quiet systems. Use the comparison notice and eddnComparison response. Check matched stations, newerOrders, changedOrders and clearedOrders. A newer timestamp alone can describe an unchanged price. No rankings or alerts change during comparison.
5. Consider `live` only after reviewing evidence and approving activation. This allows newer individual prices to affect interactive loop rankings inside the same window. Check both prices and ages on each leg, including low demand and explicit zeros. Never advertise this as guaranteed fresh pricing.
6. End early by removing EDDN_MARKET_MODE, redeploying Pages and stopping the pilot Worker. The listener also exits at start plus 24 hours. Remove the binding and the pilot resources after the trial to stop scheduled invocations. The trial has no automatic extension or persistent market data to migrate.

## Illustrative cost

For one Lite instance running 720 hours, Cloudflare's published rates give 180 GiB-hours of memory and 1,440 GB-hours of disk. With all monthly inclusions available, the memory and disk overage totals about $1.71. CPU is measured separately. At the full 1/16 vCPU allocation throughout, the CPU overage would add about $2.79. If applicable allowances were already consumed, the three components at that utilization would total about $5.22. These are illustrative compute estimates, excluding the Workers subscription, Worker and Durable Object usage, networking, logging, taxes and other account activity. The trial lasts at most 24 hours. A plan upgrade is a separate decision.
