## Scout 1.14.43 — Rhino refinery productivity

Count observed ship and SRV `MiningRefined` output once, distinguish its source, and exclude unrelated pickups and transfers from refinery totals. Ship-fill forecasts are withheld when surface refinery output contributes to the session. No cargo ownership, shared reporting or reward-policy changes.

## Scout 1.14.42 — Bound manual waypoint copy

A paired Copy Next must match the displayed session, route activation and waypoint. The owner-thread callback revalidates that context before writing. Older HUDs must be updated for manual Copy Next.

## Scout 1.14.41 — Route observation authority

Suppress live guidance and clipboard actions when observation or site feed is stale, including on the queued owner-thread callback. Preserve saved flight plans without granting route authority.

## Scout 1.14.40 — Trade occurrence parity

Count valid MarketSell occurrences before eligibility filtering so excluded same-second sales do not shift subsequent Scout/Frontier identities. Existing reporting policy is unchanged.

## Scout 1.14.39 — Language-independent trade identity

Reports the original journal commodity code alongside its display label, so new localized Scout reports reconcile with Frontier journal sales. Preserves distinct same-second sale ordinals and rejects inconsistent sale totals locally. Existing English display-only reports remain compatible. Historical translated-only records without raw identity cannot always be reconciled automatically. No reporting authority, reward policy or HUD protocol change.

## Scout 1.14.38 — Biological expedition exclusion boundaries

Record a separate biological credit row boundary when excluding existing expedition data, so same-second samples already recorded are excluded while subsequent samples still count. Undo restores estimates without changing underlying observations. An additive local SQLite column preserves existing exclusion records and their prior semantics.

## Scout 1.14.37 — Mining session reliability

Align mining-session context requirements with standalone Scout, end sessions on additional shipyard changes, bound legacy output totals, and withhold cargo/fill estimates if a cargo timestamp is in the future. Hold valuation excludes mission-reserved cargo; newer empty market observations invalidate older standalone quotes.

## Scout 1.14.36 — Ship cargo context

Missing inventory no longer produces an artificial empty hold. A new ship or login waits for an explicit ship cargo observation instead of displaying the preceding ship's cached inventory.

## Scout 1.14.35 — Construction facility identity

A Raven project market ID alone no longer establishes construction context. Both adapters require a unique active project matching the observed system and market when inferring the construction display. Explicit EDMC journal construction evidence remains valid.

## Scout 1.14.34 — Construction market freshness

Construction market availability in EDMC now expires after 15 minutes, matching standalone Scout. A new dock observation, including a carrier jump, invalidates the prior market snapshot until newer matching evidence is observed.

## Scout 1.14.33 — Construction delivery verification

Local delivery estimates now require the same positive Raven evidence as report warnings. A missing project or commodity no longer silently confirms a delivery. Existing bounded preview and reconciliation-warning behavior remains in place.

## Scout 1.14.32 — Incomplete construction cargo manifests

The shared Raven cart now distinguishes a confirmed empty ship hold from missing or malformed inventory. Collection estimates remain unknown until usable cargo data is available.

## Scout 1.14.31 — Construction cargo accuracy

Mission-tagged stolen cargo is no longer subtracted twice from usable construction inventory. Collection quantities stay unknown when relevant ship or linked-carrier inventory is unavailable; confirmed material requirements and delivery estimates are unchanged.

## Scout 1.14.30 — Cross-PC mission restore consistency

Restored mission requirements preserve established delivery progress, reject contradictory cargo quantities and compare actual timestamp instants. Current ship cargo remains local to Elite.

## Scout 1.14.29 — Construction contribution identity

Distinct construction deliveries recorded in the same second retain separate occurrence numbers. Retries reuse the original queued contribution. The website reconciles the same delivery from Scout and Frontier rather than counting it twice.

## Scout 1.14.28 — Raven read recovery

Automatic construction refresh failures back off from the existing 45-second cadence to 90, 180, 360 and at most 600 seconds. Successful accepted reads reset the delay. Explicit refreshes and existing delivery verification retain their existing behavior; no write retries are added.

## Scout 1.14.27 — Read-only site feed recovery

Normal 30-second manifest cadence and 10-minute full safety refresh retained. Failed reads back off progressively to ten minutes; authentication, rate limits and Cloudflare 1102 wait at least five minutes. Explicit unsupported manifest responses retain legacy full-feed compatibility without repeated manifest requests. No change to reporting, reward or mission write retry behavior. A fresh successful read restores the normal cadence.

## Scout 1.14.26 — Saved squadron reference

Keeps a bounded 64 KiB display-only projection of the last successful squadron feed in EDMC configuration, scoped to the same commander, endpoint and credential fingerprint, with a 48-hour display limit. Includes order text, BGS watch entries and alert text; excludes action IDs, balances, progress counters and navigation activation. No new network polling or cloud storage. This is a local historical copy, not verification of current access or orders.

## Scout 1.14.25 — Saved flight manifest

Retains the last verified active ship-route manifest and checkpoint in local EDMC configuration (128 KiB maximum, 512 waypoints). Matched by commander, ship name and hull ID where available. When the site feed is unavailable, the itinerary is display-only: no automatic advancement, clipboard copying, completion writes or activation. A verified inactive feed clears the saved plan. Existing route checkpoints resume when the site confirms the active route.

## Scout 1.14.24 — Restart-safe Raven requirements

One commander-scoped last-successful requirements snapshot at `%LOCALAPPDATA%/MongrelScout/raven-requirements.json` (256 KiB maximum; seven-day display limit; overwritten by the next accepted live report). No credentials, carrier inventory, journal or pending delivery estimates stored in this file. Read-only restoration does not feed Raven reporting, preview, deduplication or completion logic. Existing Raven refresh cadence is unchanged.

## Scout 1.14.23 — Local market observations

Session-only cache of up to 12 visited ordinary station markets (250 items per market), using explicit docking identity, observed pad counts and matching market timestamps/IDs. Cleared on commander change, LoadGame, Shutdown or restart; no uploads or disk history. Protected local capability only, used on demand after sourcing query failure.

## Scout 1.14.22 — Local directory evidence

Arrival journal observations now include scoped faction names, explicitly reported influence and states, controlling faction, allegiance and economy. The docking observation includes station type. These fields are local display evidence only; no change to BGS uploads, orders, rewards or existing reporting. HUD 0.18.54 uses them for a partial current-system directory if community data and its cache are unavailable.

## Scout 1.14.21 — Local Commander Activity Log

The opt-in evidence store now retains selected mission, mining and exploration journal summaries alongside travel, trade and combat reports. Existing retention and disk budgets apply. Paired HUD searches return bounded redacted summaries while collection is enabled. The store may cover all consenting profiles in the configured journal folder; identities are deliberately not retained. No raw journal, secret, session ID or export file is returned. Rescan all explicitly for newly supported historical events. Identical observations may deduplicate; this is not a transaction or reward ledger. Review expanded fields before sharing manual evidence exports.

## Scout 1.14.20 — Local Mission Intelligence

Read-only session-local mission board from Frontier journal Missions, acceptance, redirect, depot and terminal events. All observed mission types can appear. Missing objectives, destination, expiry, advertised reward and progress remain unknown. An active-ID snapshot confirms membership, not completion or detailed objectives; the last 20 observed outcomes are separate. No history replay or additional sync, storage or upload. Existing cargo allocation, cross-PC sync and squadron rewards remain unchanged. Reset on commander change, login or shutdown.

## Scout 1.14.19 — Local mining session telemetry

MiningRefined records start a local session automatically. Explicit SRV cargo pickups are recorded separately as unclassified cargo, never as proven mined tonnes. Docking, system/ship changes, entering supercruise, logout and death end the session. The latest session is kept in memory until the next session or Scout restart; no historical replay, new data upload or change to activity eligibility. The existing local HUD snapshot carries the shared session and, when an already-received Market journal report provides recent positive prices and enough demand, indicative gross value. No additional market retrieval or new Cloudflare operation.

## Scout 1.14.18 — Local intelligence and journal evidence

Collection starts **off**. In EDMC's Mongrel Scout settings, enable local evidence and save to include Live events and the configured journal folder across profiles. Only enable it if all players using that folder agree. Scanning reads journals in the background. Scan resumes, Rescan all rereads complete records, and Cancel stops the scan. Disabling stops new collection. Clear asks for confirmation and stops collection before removing this feature's records, progress, cache and current export.

The default database budget is 64 MiB and 90 days from collection. Adjust both in settings. Export JSON replaces the local file in %LOCALAPPDATA%/MongrelScout/evidence.json. Review locations and times before sharing. No automatic upload. Evidence is unverified and has no effect on rewards or navigation.

## Scout 1.14.17 — Local crime and target reports

The HUD can read the last crime, victim, confirmation or payoff report for this session and separate global and unconfirmed scan amounts. These observations stay on the local bridge for your HUD and paired controller. They exclude victim and offender names. They never create a voucher, payment or squadron contribution. Old target scans with a single bounty remain readable.

## Scout 1.14.16 — Journal observations for the HUD and BGS

The local HUD feed now includes timestamped system security and government, docked station services and the last reported loadout slots and items. Station services and loadout details stay local. The Copperhead has a readable ship name even when EDMC supplies only its internal code. The existing faction board upload includes reported system and faction governments. Unknown journal values are preserved. No change to rewards or BGS calculations.

## Scout 1.14.15 — Law & Disorder security evidence

Preserves the optional localized system security label alongside the original journal security identifier in Scout BGS snapshots. Unknown identifiers remain unclassified; historical entries without localized labels remain compatible. No changes to reward eligibility, payouts, BGS calculations or refresh cadence. Live gameplay validation remains pending.

## Scout 1.14.14 — Automatic construction completion

When a live ColonisationConstructionDepot journal event explicitly reports ConstructionComplete=true, Scout matches a unique active Raven project by market ID and system, queues its completion after earlier delivery reports, calls Raven's dedicated completion endpoint and verifies the exact project's complete flag. Zero calculated materials alone never trigger closure. Repeated completion events cannot resend an ambiguous irreversible write; verification can resolve a pending warning without another POST. Projects remain visible until Raven's active list changes. Reporting must be enabled with the existing API key. HUD 0.18.41 is unchanged. Historical deliveries/completions are not replayed.

## Scout 1.14.13 — Automatic Raven warning reconciliation

Uncertain reports retain session-local verification targets separately from the temporary display preview. A successful Raven read clears the warning only after all known affected construction requirements or carrier quantities reconcile. Construction requirements can be lower due to other contributions; carrier inventory must match the expected quantities. Missing projects, unknown inventory, unverified transactions and queue overflow remain uncertain. No automatic resubmission or extra polling. HUD 0.18.41 is unchanged.

## Scout 1.14.12 — Lighter construction logistics reporting

Purchases and sales at explicitly identified ordinary stations update local cargo without entering Raven's reporting queue or making an unnecessary active-project lookup. Carrier, unknown-dock and construction events keep existing reporting safeguards. Confirmed depot and carrier previews, 45-second background refresh and duplicate protection are unchanged. Confirmed live delivery events now preview the remaining requirement for the matching project, tagged as an estimate, and reconcile with Raven after the existing reporting queue drains. An absolute depot observation takes precedence; a lagging read keeps the labelled estimate for up to 120 seconds before a successful mismatching read restores Raven totals with a warning. If Raven is unreachable, the last preview stays labelled stale/uncertain until a successful read. No automatic write retries.

## Scout 1.14.11 — Colonization Logistics commodity labels

Updated the standard commodity reference to cover 270 known commodity symbols and their English market names, with aliases for journal symbols and display names. Fixes H.E. Suits, missing consumer items, surface materials, and incorrect categories. Unknown symbols without a verified label are marked unrecognized rather than displayed as raw internal keys. No change to quantities, reporting or refresh cadence. HUD 0.18.19 is unchanged.

## Scout 1.14.10 — Colonization Logistics

The Raven integration now retains the exact facility build type alongside the facility name for both selected and available projects. The settings label is updated; existing preferences are preserved. Pair with HUD 0.18.19 for the new display.

## Scout 1.14.9 — Responsive colonization cart

Commodity names are alphabetical within their categories. Local journal-confirmed ship cargo changes are applied immediately, even when EDMC has an older CargoJSON snapshot. With Raven reporting enabled, known carrier movements and complete local depot snapshots are previewed locally, then reconciled with the authoritative Raven read after reporting. Background refresh stays at 45 seconds. HUD 0.18.18 is unchanged.

## Scout 1.14.8 — Raven refresh compatibility

Uses Raven's canonical service address and hidden-project selection, tolerates missing carrier links and a retired primary selection, and provides sanitized failure-stage diagnostics. Update alongside HUD 0.18.16. Existing API key and settings are retained.

## Scout 1.14.7 — Raven Colonial Cart

Requires HUD 0.18.15. In EDMC Settings → Mongrel Scout, enable the Raven Colonial construction cart and enter your Raven API key from Raven account settings. The key stays in local EDMC settings and is not exposed to the iPad or squad site. To replace SRVSurvey's Raven reporting, stop or disable its Raven reporting first, then enable **Report deliveries and carrier movements to Raven** in Scout. Only one reporter should be active. Ambiguous write failures are not retried; check Raven inventory/progress if a reporting warning appears. Raven remains authoritative, and the existing Cargo overlay is unchanged.

## Scout 1.14.6 — Include selected pre-start Surveyor scans

Surveyor can now include specific scans made up to 24 hours before **Start Exploration**. On the paired iPad HUD, open **Exploration → Surveyor → Include Previous Scans** and select eligible journal-observed bodies from the current system. Those estimated values join the current expedition only when explicitly selected. The local ledger prevents duplicate credits and preserves later DSS mapping increments, Already Explored, and Undo Exclusion. No historical EDD data or manual guessed credit amounts are imported.

Install **Scout 1.14.6** alongside **HUD 0.18.14**; both are required for this control. The on-PC Surveyor SQLite ledger and existing expeditions are preserved when replacing the EDMC plugin folder. No Cloudflare database changes or new recurring requests.

## Scout 1.14.5 — Spansh Fleet Carrier routing bridge

Adds a separate on-demand authenticated carrier planner to the existing local HUD bridge. The iPad sends carrier departure system, destination, used capacity, tank Tritium and stored Tritium via the paired Windows HUD. Scout forwards them to the Site Admin-protected Route Director endpoint, which resolves exact system id64s and requests **Spansh /api/fleetcarrier/route** using the required repeated-key encoding. Spansh results preserve its per-hop fuel/restock information.

No automatic carrier movement, no background polling, no extra Cloudflare feeds, and no changes to ship navigation checkpoints or mission/trade history. Carrier routing requires **Mongrel HUD 0.18.4** and Scout 1.14.5, both installed on the Elite PC running the controller. The User must confirm their Carrier Management Used Capacity and Tritium values each time.

## Scout 1.14.4 — Unnamed ship identity fix

**Production hotfix for ship-name display; HUD itself does not need an update.**
Scout now clears the previous ship's custom name/registration when EDMC reports
a different ship hull, including the Anaconda Mk II, and honors an empty
`ShipName`/`ShipIdent` on the authoritative Frontier `Loadout` event.
If the current hull is unnamed, the existing HUD's **Your Ship** display falls
back to its model name instead of carrying over the previously piloted ship's
name. The Anaconda Mk II's journal identifier `AnacondaMkII` is presented as
**Anaconda Mk II** even before EDMC adds a localized display name.

Ship mass, cargo capacity, jump range, fuel and FSD calculations continue to
come from Frontier/EDMC observations; there is no change to BGS processing,
cloud sync, controller layout or HUD executables. Install the updated
`MongrelScout.zip` folder on any EDMC computer that runs the HUD.

## Scout 1.14.3 — Production Surveyor / Exobiology integration

**Released through the normal Mongrel Scout website download.** This is the
stable follow-up to the owner-only Exobiology test builds. Install the complete
`MongrelScout` folder from **MongrelScout.zip** on each Elite/EDMC computer;
the plugin folder contains its own Surveyor, EDDiscovery bridge and private
mission-sync modules. Scout is **not** updated automatically by HUD.

- **Exploration:** Frontier FSS/DSS/cartographic body records, first discovery
  estimates, mapping advisor, local historical journal and optional EDDiscovery
  reference. Asteroid-belt cluster scans do not inflate the system body count.
- **Exobiology:** all DSS-confirmed genera, partial source-attributed habitat
  predictions, **96 published Vista Genomics base values**, genus value ranges,
  species/variant confirmation from biological Codex entries or ScanOrganic,
  active three-part sampling, genetic distance in ship/SRV/on-foot when
  position evidence is valid, and saved completed species.
- **Expeditions:** separate biological completed-sample estimates, conditional
  first-logged bonus projections and confirmed Vista sales alongside cartographic
  data. First footfall is not proof of first-logged eligibility. Sales lack
  guaranteed originating-body attribution.
- **Privacy and costs:** Surveyor history and biology stay local on each PC.
  No new Cloudflare database, journal upload or recurring site-read dependency;
  the original cross-PC *cargo mission requirements* sync is unchanged.
- **Compatibility:** pair with Mongrel HUD **0.18.3** or later for the unified
  biological roster, Body Intelligence atmosphere label, and the in-flight
  displays. Previously saved Surveyor data is preserved and revalued in place.

**Upgrade:** Close EDMC; back up the existing MongrelScout folder; unzip the
new website package and replace the entire plugin folder; restart EDMC.
Do **not** delete `%LOCALAPPDATA%\\MongrelScout\\surveyor.sqlite3` or
existing EDMC configuration. HUD is a separate Windows download/update.
See the older notes below for the original mission sync design.

### Previous Scout 1.13.16 — Private cross-PC mission cargo synchronization

Scout automatically synchronizes active cargo mission requirements and delivery
progress between your computers, using your existing Commander-bound Scout
token. The current Elite `Missions` list on each PC decides which mission IDs
are eligible for restoration; terminal mission events prevent an old laptop from
reviving completed missions. Changes are queued locally during outages and
retried. Only mission IDs, commodity requirements, faction, destination and
delivery progress are shared privately. Ship cargo, raw journals and trade
purchase provenance remain local. There is no additional BGS credit.

**First time on both PCs:** update Scout to 1.13.16, sign in to Elite normally
on each computer, and allow a few moments for the active mission list to
reconcile. A mission whose original acceptance was logged on the first
computer is automatically transferred when that computer has connected at
least once with the new version. HUD 0.17.23 is compatible and needs no update.

### Previous Scout 1.13.15 — Surveyor exploration integration

Scout 1.13.15 adds Mongrel Surveyor's local exploration records, EDDiscovery historical scan integration, the Discovery Report's estimated credit values, the DSS mapping advisor, and live first-discovery / high-metal-content biological-signal HUD alerts. Historical exploration values are identified separately and do **not** count as new expedition earnings. Biological signal counts do not identify the species or prove first footfall.

The optional EDDiscovery connection and Surveyor display settings are available on the paired HUD controller. To use the new HUD exploration alerts, also update Mongrel HUD to a version supporting Surveyor (0.17.23 or newer). Scout continues to handle existing trade, mining, cargo, BGS, routing and carrier events.

### Previous Scout 1.13.8 — Rapid consecutive trade-sale reconciliation

When a station-market sale arrives before EDMC refreshes the Cargo count for
its preceding sale, Scout now retains verified station-purchase origin for the
immediately following sale only when the exact preceding pre/post inventory,
commodity, station, market, and timestamp agree (within 15 seconds). Genuine
unexplained cargo changes, unverified transfers, and carrier-market purchases
remain excluded. This change does not replay earlier trades or alter the server
reward rules.

### Previous Scout 1.13.6 — Verifiable personal carrier storage in trade BGS

Station-bought commodities temporarily stored in the **owner's personal
fleet carrier hold** and transferred back to the ship retain their station
purchase provenance. The plugin tracks those FIFO lots by Commander, verified
owned carrier MarketID and commodity in local EDMC configuration, including
across restarts and multiple days. The event's `tocarrier`/`toship`
direction is required; carrier market purchases, mined stock, foreign/unknown
carrier identity, missing amounts or unknown inventory remain ineligible.

Only a profitable real station `MarketSell` creates a new eligible Daily
Orders contribution. No stored cargo, purchase prices, journal history or
private inventories are uploaded. Historical previously excluded sales are
not retroactively credited without separate verification. No Cloudflare
read/write increase, HUD/website schema migration or UI update required.

## Scout 1.13.5 — Live SRV cargo transfers

Confirmed Frontier `CargoTransfer` journal events now update the **ship**
cargo HUD immediately when moving ore between an SRV and the ship, even if
EDMC's `CargoJSON` remains stale until boarding. The previously displayed
ship inventory is used as the pre-transfer base. The correction remains local
until Frontier reports another complete `Cargo` snapshot for Vessel Ship;
the full snapshot is authoritative and prevents double-counting.

SRV pickups still do not count as ship cargo until transferred. Mission-bound
cargo and stolen allocations are preserved, and there are no new Cloudflare
reads or activity uploads. If Frontier does not emit CargoTransfer on
confirmation, live HUD updates cannot be inferred reliably without verifying
a separate event.

## Scout 1.13.4 — SRV mining cargo accounting

Elite Market Connector updates its shared Cargo totals for SRV CollectCargo
and EjectCargo, even though the ship cargo hold has not changed. Scout now
keeps a per-Commander, local-only SRV adjustment and removes those provisional
SRV tons from the **ship-only** cargo HUD. A genuine CargoTransfer **toShip**
increases the ship hold once, and a fresh Ship Cargo journal snapshot clears
the adjustment. CargoJSON mission-reservation and stolen-goods metadata remain
available; unrelated mission, mining, trade and BGS accounting is unchanged.
No new website reads or Cloudflare writes are required.

## Live Universal Cartographics reporting (Scout v1.13.3)

Scout now uploads verified **SellExplorationData** and **MultiSellExplorationData**
journal transactions immediately, using the TotalEarnings value and confirmed
redemption station/faction. It uploads **only** the sale amount, journal
timestamp, event type, system ID, station and faction, plus a sale occurrence
number. Discovery names, scans, mapped bodies and full journals stay local.
Unsold scans, exobiology payouts and fleet carrier sales are not counted by
this feature.

The server gives each sale exactly one event identity across Scout and the
existing Frontier sync. Frontier confirmation replaces the provisional Scout
version, not adds to it. Identical Cartographics pages redeemed in the same
second remain individually countable. Existing Daily Orders exploration
targets, faction matching and BGS rules are unchanged.

## Trade split-sale reconciliation (Scout v1.13.2)

Scout now assigns per-sale occurrence ordinals to consecutive identical MarketSell journal entries, even when multiple chunks share one timestamp, commodity, quantity and price. It retains the ordinal on retry. The shared server normalizes Scout/CAPI sale identities and replaces live provisional reports with matching Frontier confirmations instead of stacking both reports. A future Frontier sync can reconcile previously merged historical duplicate IDs and confirm genuine repeated chunks. No source purchases or cargo inventory are uploaded.

# Mongrel Scout

**Short version:** install it in EDMC, paste in your Scout token, and leave it running while you play. You do **not** need to edit any files inside the plugin.

Full setup guide and current download:
https://mongrels-squadron.pages.dev/member/#mongrel-scout-setup

## Optional ChatGPT Scout Link (v1.13.1)

The private **Scout Link** setting is **off by default**. If enabled by the player **and** by the site's feature flags, Scout sends a small ship/system snapshot so the player's own ChatGPT plugin can read an accurate jump range. It uses a separate non-blocking upload path and does not alter existing BGS/trade/HUD pipelines.

The paired HUD controller now lets the Site Admin load a ready route by ID and explicitly Start or Stop Navigation without a ChatGPT action-approval prompt. The companion **Route Director** can retrieve a Spansh neutron route from ChatGPT and, **after the player explicitly activates navigation**, automatically copy each next route waypoint into the local Windows clipboard (paste into Elite's Galaxy Map). A separate checkbox lets the player disable automatic copying. Neither feature operates the game or sends full journal files.

A disabled, disconnected or stale Scout Link does not prevent ordinary Scout operations.

Scout 1.13.1 additionally saves confirmed waypoint progress locally so
restarting EDMC between neutron systems will not lose the next replot point.
It can re-copy the current target on explicit iPad command and recognizes
verified route completion without copying a phantom waypoint.

## What Scout does

Mongrel Scout is an EDMC plugin for the squad. It quietly sends the specific Elite data our tools need, such as:

- BGS faction-board updates
- station market prices, supply and demand
- station/facility placement information for the Orrery
- selected mission, bounty, eligible purchased-cargo trade-profit and colonization results used by Mission Control

It is event-driven. There is nothing you need to "run" inside the plugin after setup.

**Live trade-profit progress (v1.12.4):** Scout tracks purchase-origin quantities **locally** and batches eligible profitable sales at ordinary station markets into Mission Control within the existing 8-second activity upload window. When Scout was not running for a purchase, it can reconstruct purchase origins from recent local Frontier journals on the next live sale. Recovery requires a known ship-cargo starting point, the same Commander, a unique matching sale, continuous journal history and reconciled cargo quantities; ambiguous or incomplete evidence remains excluded. Historic purchases and sales are **not uploaded**. Mined cargo, carrier-bought cargo, black-market/stolen sales and unverifiable or mixed-origin cargo remain ineligible; use Frontier **Sync Activity** if journal recovery cannot verify a transaction. No cargo inventory or purchase history is uploaded.

## Install

1. Install and open **Elite Dangerous Market Connector (EDMC)**.
2. Download **MongrelScout.zip** from the Mongrels site and unzip it.
3. In EDMC go to **File → Settings → Plugins → Open**.
4. Windows will open EDMC's real plugin folder. **Use that folder. Do not go looking under Program Files.**
5. Copy the whole extracted **MongrelScout** folder into the plugin folder.
6. Restart EDMC.
7. Open **Settings → Mongrel Scout**.
8. Paste the Scout token given to you by squad leadership.
9. Make sure **Enable Mongrel Scout** is checked.

That is it. Do not move, rename or edit the individual files inside the MongrelScout folder.

## How to know it is working

In the EDMC window, Mongrel Scout shows a short status message.

| Message | Meaning |
| --- | --- |
| **Armed** | Scout is ready and waiting for Elite events. |
| **Updated <system>** | A BGS update was accepted. |
| **Market updated: <station>** | That station's market data was sent. |
| **Facility mapped: <facility>** | Scout captured verified surface-facility coordinates. |
| **Station context recorded: <station>** | Scout saw the station, but its host body was not directly verified. |
| **Host verified: <station> → <body>** | Scout verified the station's host body. |
| **Already newer** | The server already has newer data. Nothing is wrong. |
| **Not assigned: <system>** | Your Scout token is not allowed to report that system. |
| **Token rejected** | Your token is invalid or has been revoked. Ask leadership for help. |
| **Upload failed** | Scout could not reach the Mongrels server. Check your connection first. |

For a normal BGS refresh, entering a Mongrel system can be enough when Elite writes a fresh faction board.

For **market data**, you must actually visit the station.

## Updating Scout

1. Close EDMC.
2. Download the newest **MongrelScout.zip**.
3. Unzip it.
4. Replace the old **MongrelScout** plugin folder with the new one.
5. Start EDMC again.

Your Scout token is stored in EDMC's settings and normally does not need to be entered again.

## Using Mongrel HUD too?

Mongrel HUD talks to Scout locally, so Scout should be installed, enabled and running whenever you use the HUD.

## Privacy

Scout does **not** upload your full journal, Commander name, cargo inventory, credit balance, ship build, materials, or general route history.

It only sends the squad data it is designed to report, such as BGS snapshots, public station-market data, facility-placement facts, and selected mission/bounty/colonization/**eligible trade-sale** results used by Mongrel tools. Local purchase-origin tracking stays on the PC and is never uploaded.

## Need help?

Use the setup guide on the Member Portal:
https://mongrels-squadron.pages.dev/member/#mongrel-scout-setup

If that does not solve it, post the exact status message you see in EDMC so we know where the problem is.

---

Developer/engineering details are intentionally kept out of this README. They are preserved in the repository at:

`downloads/mongrel-scout/TECHNICAL_NOTES.md`
