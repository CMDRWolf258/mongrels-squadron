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

Coverage includes Live journal Market.json commodity/3, Outfitting.json
outfitting/2, Shipyard.json shipyard/2; journal/1 Docked, Location, FSDJump,
CarrierJump, Scan and SAASignalsFound. Surface mapping reports include the
public biological genus codes when Elite supplies them. Scout also publishes the v1 schemas for
FSSDiscoveryScan, FSSAllBodiesFound, FSSBodySignals, NavBeaconScan and
ScanBaryCentre with a confirmed current system. Personal FSS progress, raw
routes and localized fields are excluded. Public fields are explicitly projected
and sidecars must match event timestamp, station, system and MarketID.
Live append qualification is independent of the website writer; historic
replay, unsupported game modes, malformed snapshots and legacy/beta versions
do not publish. The bounded volatile sender drops expired items (no disk
replay), retries uncertain transient HTTP/request outcomes once after >=60
seconds, never retries HTTP 400/426 or TLS verification failures, and exposes
accepted/pending/dropped counts. A verified connection failure before any
POST pauses all public uploads for 60 seconds and can retry while the original
observation is still fresh; this does not consume the single uncertain-send
retry. A gateway HTTP 429 independently pauses all pending and newly collected
public uploads for at least 60 seconds (longer for a valid Retry-After value).
The original five-minute observation freshness limit and consent remain in
force during both pauses. An exact queued or in-flight observation cannot
acquire a second upload job even when the recent-fingerprint history rolls
over. A lost HTTP response is still not proof of non-delivery; a bounded
retry of an uncertain public observation may be received twice by EDDN. Actual EDDN
acceptance does not guarantee when any downstream service ingests a record.

Journal-derived station market, shipyard and outfitting updates require
opening the respective game panels. Scout checks already-written, matching
panel files before clearing the current visit on a quick undock, jump,
supercruise departure, carrier relocation or replacement arrival. Panel events
must be at or after the verified dock, and files arriving after departure
cannot be attached to the next visit. Reports retain the original system and
timestamp. Avoid two publishers for the same feed.

Commodity reports include the observed station type and, for fleet carriers,
the docking access explicitly supplied by the matching market file. An
observed dock type can fill an absent market type; conflicting classifications
are omitted without discarding correctly identified prices. No owner's private
carrier settings are substituted. System arrivals also include complete
public BGS conflict observations (type, status, competing factions, stakes
and days won). Missing or malformed conflicts are omitted, not reported as
an empty array. Explicitly observed empty conflict arrays remain empty.

### Live schema coverage

Scout supports 15 of the 18 schema types in EDCD's live schema directory,
using only qualified journal events and matching sidecars. The remaining
three are deliberately outside this publisher:

| Schema | Reason |
| --- | --- |
| blackmarket/1 | Deprecated by EDDN; no need to duplicate historical sales publication |
| navroute/1 | Would publish the commander's plotted route, potentially including future destinations; not included in existing consent |
| fcmaterials_capi/1 | Alternative Frontier Companion API source; the journal bartender schema is already supported, and the website's private CAPI lookups do not publish to EDDN |

The live schema definition, not the number of supported types, determines
what actually gets shared. Automatic public commodity uploads on ordinary docking are available through
the separately opted-in Frontier path below. Automatic public shipyard and
outfitting CAPI uploads are not included. The private website lookup remains
independent.

## Inspect a local station market and save a CSV

1. While docked in Live Elite, open the in-game Commodity Market.
2. In Scout, choose **Logistics → Station market & CSV**. In the classic
   desktop interface the same control is under Reporting.
3. Check the station, system and UTC observation time. Search by commodity
   name or symbol and select any column heading to sort. **You buy** and
   **You sell** show the commander's prices in credits per tonne.
4. Set **Planned sale (t)** to the actual amount you plan to sell.
   Scout suggests ship capacity when available. At 1,234 t the demand
   guide flags positive demand below 4,936 units. It leaves every row
   available and makes no prediction about the final payout.
5. Select **Save all as CSV…** and choose a local file. Search filters
   the table only. Both UTF-8 layouts include every commodity, the
   original market time, system, station, commodity symbol, sell and buy
   prices, demand, supply and their brackets. **Classic CSV** uses ten
   columns. The default adds average price and the Frontier item ID when
   available, for twelve columns.

The window compares the current commander's dock and journal event with
Market.json and checks again after the Save dialog closes. If the file is
still being written, Scout retries briefly. If the table stays empty,
reopen the Commodity Market and select **Refresh**. Opening or exporting
this table does not send data or require website, Frontier or EDDN
connections. Check reporting separately to verify delivery.

## Inspect local shipyard and outfitting listings

In Scout, open **Logistics → Station ships & modules** (Reporting in the
classic desktop). While docked in Live Elite, open the in-game Shipyard
or Outfitting panel. Select the corresponding view in Scout and use Refresh
if Elite is still writing its file. Each panel retains its own observation
time at the same visit. Leaving the dock, changing commander, or losing
journal continuity clears that evidence.

Search by name, journal symbol or Frontier ID, and select a column heading
to sort. Prices come directly from the observed panel; an unavailable price
is blank rather than estimated. Items may require game-specific access or
unlocks. A missing or invalid file is shown as waiting; a confirmed empty
list is shown separately. Scout uses localized names when provided and the
same pinned identity catalogue as the website for other known items.
Unrecognized module symbols remain visible.

**Save all as CSV** exports the selected service's complete observed list,
including the system, station, market ID, service, item symbol, name, price,
Frontier ID and original UTC observation time. Search only filters the table.
Scout checks the same visit and unchanged contents when the save dialog
closes. There is no automatic file export, upload, Frontier request or
EDDN consent requirement. These are Scout CSV layouts; compatibility with
every legacy EDMC command-line consumer has not been established.

Source for the two sidecar formats: [Frontier Player Journal guide](https://hosting.zaonce.net/community/journal/v31/Journal_Manual_v31.pdf).

## Check station-service delivery

Scout → Connections → Community data (EDDN) keeps separate receipts for
Commodity market, Shipyard and Outfitting. Open the corresponding in-game
panel while docked. Each receipt identifies the latest observed station,
observation time and delivery state (including waiting for the sidecar,
sending, accepted, retry, rejection or a missed visit). A different report
type or a late response to an older observation cannot mark a newer panel
as accepted. Receipts describe direct journal panel reports only, not private
website inventory or automatic Frontier docking reports. They remain
session-local and are cleared when public sharing is disabled.

## Check a commodity report

In Scout → Connections → Community data (EDDN), look at **Commodity market**.
With EDDN enabled, open the in-game Commodity Market while docked. The receipt
shows the most recently observed market this session, its original observation
time and its delivery state. A missing or mismatched Market.json cannot
produce a positive receipt. A scan accepted by EDDN only updates the general
activity indicator. Check Scout → Reporting for the separate website receipt.
EDDN acceptance does not confirm that Trader’s Outpost, Inara or any other
consumer has imported a report.

While a request is in flight, newly captured observations wait. When that
request finishes, ready commodity reports go first, then station inventories
and then other observations. A full queue discards lower-priority observations
first. Newer commodity, shipyard and outfitting snapshots replace queued
older snapshots of the same service and market ID, including pending retries.
Other services and stations remain independent. If a newer observation
arrives while an older one is in flight, the already-started request may
finish, but its failed retry cannot replace the newer queued observation.
Disabling the public feed clears the local receipt and unsent reports; it
does not lift an outstanding gateway rate limit. The website and private Inara preview are unaffected.

## Extra public observations

Extra observations start off, including after an upgrade. To opt in, enable
EDDN sharing, then choose **Enable extra observations** on the same card and
confirm in Scout. This applies to all commanders on the installation. You
can disable just the extra observations without interrupting commodity sharing.
Turning off EDDN also turns off this extra permission.

* Scanner signals, including carriers and installations, use
  `fsssignaldiscovered/1`. Consecutive signals wait for the next distinct
  journal event, even across polls. Scout checks each signal against the
  arriving or current system, limits a run to 512 observations, and omits
  mission targets, localized fields and personal countdowns.
* `approachsettlement/1` includes the settlement's public latitude and
  longitude, body, system, market ID when present, and available services.
* `dockinggranted/1` and `dockingdenied/1` share a pad assignment or
  denial reason. These never establish a confirmed dock or trigger prices.
* `fcmaterials_journal/1` reports a fleet carrier bartender's public
  buy and sell orders. Visit the bartender while docked. Scout requires
  a matching FCMaterials.json, timestamp, market ID and carrier callsign.
  It does not send the commander's backpack or inventory.

The network can reveal which systems, carriers and stations you visit.
Plotted routes and private notes are excluded. A request in flight can
finish after revocation. No new permission is required for existing price
reports.

## Share Codex discoveries

1. In Scout, open **Connections → Community data (EDDN)**. Enable sharing
   if you want to contribute public observations.
2. Choose **Enable Codex sharing** and read the confirmation. This applies
   to every commander on this installation and can reveal discovery times
   and exact surface locations. It starts off, even if extra observations
   were already on. Neither EDMC nor an EDSM account is required.
3. The next time Live Elite records a new `CodexEntry`, check **Latest
   Codex entry**. Simply opening the Codex or collecting another genetic
   sample may produce no such event. Old journal entries are never replayed.
4. Check the receipt for that discovery. **Accepted by EDDN** confirms the
   gateway received it. Other sites process observations independently.
   You can disable Codex sharing alone. Disabling all sharing also clears
   the Codex permission and unsent reports. A request in flight can finish.

Scout checks the discovery against the current Location, FSDJump or
CarrierJump and uses `codexentry/1`. It skips contradictory system data or
an invalid entry ID. The receipt describes the location detail sent.

| Receipt detail | What is included |
| --- | --- |
| System only | The verified system and discovery, without a reliable current surface fix |
| Body name only | A recent Status body without a matching journal ID, as can happen near binary moons |
| Body verified | The dashboard and journal agree on the body. No valid coordinate pair was supplied |
| Coordinates included | The discovery event supplied valid latitude and longitude for a verified body |

Scout checks Status.json only for body identity. It never substitutes the
ship's current coordinates or selected target for the discovery location.
The report excludes commander names, personal progress flags, vouchers,
localized labels, nearby destinations and plotted routes. The Connections
card retains the latest receipt and observation time in memory.

## Automatic prices for Trader’s Outpost

1. Connect Elite in Member Portal → Connections and keep Scout website reporting active.
2. Under Station prices on docking, choose Enable automatic prices. This is
   optional per member and Frontier authorization. Reconnecting requires a
   new opt-in. Turning this off clears the most recent lookup receipt.
3. Dock at an ordinary station in a system where Scout can report a visit.
   A live Docked receipt from Scout 480 or later starts a background check.
   Docking requests, carriers, megaships, construction ships, old visits,
   unsupported scopes and log replays do not trigger a lookup.
4. Choose Refresh status to see the last attempt. This reads the receipt
   without requesting prices. Run a new search in Trader’s Outpost to see
   the latest available observations. If the check failed, opening the
   Commodity Market still supplies the direct Scout observation.

The website needs the existing SCOUT_AUTH_DB binding, linked Frontier account
and writable durable market store. Preferences and the last outcome use
one row per participating member in D1. Renewal of expired Frontier access
uses a short conditional claim per member to coordinate with journal sync.
The lookup does not run the journal sync or change the last activity time.

Scout visits must be within 90 seconds. The website allows one lookup per
minute per opt-in and waits until seven seconds after docking for Frontier
to settle. A stale or cached response, or a matching commander whose profile
still points at a previous dock, can trigger one shared read retry after
2.5 seconds if the visit and background time budget permit. Authorization
and consent are checked again before the retry. Invalid or future timestamps,
fresh contradictory identities, rate limits and credential failures do not
trigger recovery. Public EDDN writes are never retried by this mechanism.
It checks /profile and /market against the linked commander,
system and station, accepts a recent response timestamp or HTTP Date, and
rejects incomplete rows. Direct observations from the visit take priority
when present at the storage checks. The durable writer rejects older reports.
The private prices setting alone never sends Frontier responses to EDDN.
Automatic public commodity reporting uses the separate opt-in below.
Direct Inara and EDSM integrations remain separate work.

Run `node --experimental-sqlite --experimental-default-type=module scripts/test-scout-market-storage.mjs`
for the simulated Frontier-to-loop path. All network responses in the
docking qualification are fixtures.

## Public EDDN prices on ordinary docking

1. Update Scout to a build containing the public docking marker. In Scout,
   enable Community data (EDDN) and start verified website reporting.
2. Open Member Portal → Connections. Link the Frontier account if needed.
   Enable **Public EDDN on docking**. This is independent of both private
   prices and private inventory reporting. No existing member is opted in
   automatically.
3. Dock at an eligible ordinary port. Opening Commodity Market is not
   required. Refresh the public status in the Member Portal. **EDDN
   accepted** is a gateway receipt, not proof of downstream ingestion.
   The desktop EDDN receipt is for the separate direct panel observations.
4. Disable the Member Portal public preference to revoke the background
   sender. Turning off Scout EDDN prevents new eligible native docking
   captures. A report already captured/queued or a network request already
   sent may finish; disable the website preference for the immediate
   server-side revocation check. Disconnecting Frontier clears all dock
   preferences, and a changed account link requires renewed opt-in.

The native marker carries only the existing local public-sharing eligibility
and actual expansion booleans from a newly appended, qualified Live Docked
event. It never activates the server preference. Restricted Scout tokens lacking system or claim permission,
old/legacy/beta/replayed events, requests rather than actual docks, fleet
carriers, megaships and construction ships do not trigger this sender.
A recent, authenticated facility receipt is still required. Trusted Scout
tokens cover ordinary stations; restricted tokens require their normal
system/claim authorizations.

Each participating member uses one new preference/receipt row in the existing
SCOUT_AUTH_DB D1 binding, created only on opt-in. Private and public claims
are independent, with a one-minute cooldown each. When both are enabled,
they share a verified Frontier profile and market lookup, including the single
bounded read retry described above. The profile
must identify the linked commander, dock, system and station; the market
must match the market ID, any supplied station/system identity and a recent
source timestamp (or HTTP Date) during that visit. Stale, cached, contradictory
and incomplete data that cannot be qualified are skipped. A direct-market snapshot received during
the visit suppresses the automatic public upload to avoid redundant
publication. This is not a positive EDDN receipt; check the local Scout
receipt for the panel report.

The sender creates a strict commodity/3 payload with CAPI-Live-market
source identity, original observation time, a random consent-specific
uploader identifier, exact brackets and quantities, and available public
station/economy/prohibition/status fields. It sends only to the fixed live
EDDN HTTPS gateway, never forwards Frontier or Scout credentials or the
raw response, and never follows redirects or retries an ambiguous upload.
A final account, token, scope and consent check precedes publication. The
website's public receipt keeps only station, time, status and commodity
count, not the EDDN payload. Public observations can reveal visited ports.
The live Cloudflare-to-EDDN transport will be confirmed only by the first
eligible consenting gameplay receipt, not by fabricated market data.

## Ships and modules on docking

1. Connect Elite in Member Portal → Connections. Under Shipyard and outfitting
   on docking choose Enable inventory reports. This applies only to the
   linked commander. Automatic prices and public EDDN are separate settings.
2. Keep Scout website reporting active. At the next eligible dock select
   Refresh status to view the last inventory result. If both lookups are
   enabled they share one profile check. A current market receipt skips only
   the price lookup. Stock collection never requires a commodity market.
3. Open Trader’s Outpost → Ships & modules, choose Ship or Module and filter
   the catalogue. Select an exact variant, optionally choose the minimum
   landing pad or an exact system, then select Find stations. All members
   can search without contributing. Results show up to 50 recent reports.
   Verify stock and access before travelling.

The website requests /shipyard only for advertised shipyard or outfitting
services. The linked commander, system, station, market ID, response time
and reporting scope must match. Only shipyard_list and qualifying module
symbols are used. Unavailable ships, personal or restricted variants,
cosmetics, loadouts and raw CAPI responses are excluded. Presence is a
recent observation. It cannot establish current stock or individual unlocks.
If Frontier returns an empty or malformed service list, Scout leaves the
previous observation in place with its original date. Opening the relevant
panel in Elite may help Frontier populate future responses. Panel events for
public EDDN remain independent of this private member search.

The existing SCOUT_AUTH_DB binding holds a separate equipment preference and
receipt per contributor. The inventory table keeps the latest usable snapshot
per market ID and service, with no user identifier. Searches exclude records
over 30 days old. Successful writes prune that service to 30 days and the
latest 3,000 stations. Disabling clears the private receipt and stops new
lookups. Shared stock remains subject to the normal retention period.
Data structures initialize on opt-in. No new Worker binding or operator
migration is required. Scout 483 supplies the existing Docked report, pad
and system details. This change is website-only.

English item identities are derived from EDCD/FDevIDs shipyard.csv and
outfitting.csv. Source blob identifiers are pinned in
js/station-stock-catalogue.js. That catalogue only supplies item names.
No inventory availability is inferred from it.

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
If Spansh lacks a starting position, a complete Ardent coordinate set
can locate nearby Scout markets within the chosen radius. A fixed port
reported by Scout without coordinates can use a matching Ardent position
only when market ID, system and station agree. Conflicting locations are
excluded. These lookups preserve the prices and times of the original
observations and require no separately hosted EDDN listener.
Direct Scout wins equal timestamps; other providers cannot revive older
orders omitted by a newer full snapshot. BGS ownership metadata is not
inferred from commodity data. Fleet carrier moves are not merged across
locations. Market search source status and incomplete coverage are visible.

## Station coverage in Trader’s Outpost

A manual commodity or loop search can retrieve up to three Spansh pages
when the first page omits stations. A first page with a valid total that
matches the distinct station IDs checked needs one request. If the total
is absent, invalid, changes between ordinary pages, or is lower than the
IDs already seen, the search cannot establish completeness. It continues
within the same request budget while new IDs appear, keeps any recovered
markets and explicitly marks the station total uncertain (including an empty
response with no total). Scheduled and rare searches keep one request.
The extra pages share up to four seconds within the existing request timeout.
The search stops if a page fails or repeats without adding any station IDs.
It keeps the usable results and marks limited coverage. A missing station
does not establish zero stock or demand.

An overflowing loop search may sample all three pages (up to 600 stations)
before shortlisting. It retains eligible starting stations, the best
two-leg stops using the same cargo, bulk demand, freshness and ranking
rules as the optimizer, and nearby stations for newer community data.
Three-leg shortlisting also considers outbound and inbound opportunities
separately, so a potential intermediate stop need not form a round trip.
This is a heuristic for three-leg routes and for prices that change when
Scout or Ardent data is merged. It is not an exhaustive galaxy search.

For commodity searches with two full pages and more than 300 reported
stations, the final request may refine the original price, volume or
market-age filter across the entire radius using up to the tenth best
observed matching quote as its threshold. Distance searches still page
by distance. The refinement retains the original constraints and first
two pages. It can return fewer new stations or no new stations. It never
uses the subset count as the full search count.

| Search | Maximum Spansh markets retained |
| --- | ---: |
| Two-leg radius | 300 |
| Same system or three legs | 200 |
| Ordinary commodity search | 300 |

These limits apply before supplementing the results with Ardent and Scout.
They do not change the number of routes shown. Large-pad searches filter
before paging. Same-system loops use a narrow distance filter and verify
the exact system name locally. The server's `spanshCoverage` includes the
reported station count, distinct IDs checked, usable market count, markets
retained from later requests, pages read and the reason for partial
coverage. It also reports the normalized sample size when shortlisting
and whether the final commodity request used a refined filter. When totals
are unreliable, `countUncertain` is true, `reported` retains the greatest
valid count or number of distinct IDs checked for compatibility, and the
user-facing warning uses the actual checked count rather than asserting a
reported total. A refinement requires a reliable original search count.
A high count can include stations without a usable price.

Managed routes with the same search settings share a lookup and stop
paging once their saved stations are present. Saved stops take priority
over ordinary candidates when a sample exceeds the cap. A missing stop in an
incomplete lookup leaves the last confirmed figures intact and records
a failed check without a route-loss alert. A confirmed lack of stock
or demand can still invalidate a route. Commodity watches, Community Goal
checks and rare buy-source searches keep their one-page request budget.

Run `node scripts/test-spansh-coverage.mjs` to exercise paging with fixtures.
The optional `node scripts/probe-spansh-stations.mjs` checks public searches
near Sol. It logs aggregate coverage and elapsed time only. Live counts vary.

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
