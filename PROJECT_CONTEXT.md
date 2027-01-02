# Mongrel ecosystem — current project handoff

_Last verified: 2027-01-01 (Central time). Maintained as the entry point for future chats and Codex sessions._

**Read this section first.** The repository and live release receipts are authoritative. The older website/EDMC history below is preserved for reference, not a statement of current architecture or release status. Do not restart a completed migration simply because an old section describes it as planned. Before any change, fetch current main, the exact target files and current release evidence; never reuse remembered SHAs.

## Development workflow — model and effort recommendations (owner preference)

Wolf requests a model recommendation as part of normal task updates and handoffs, especially now that he has upgraded his ChatGPT plan. Each meaningful checkpoint should state the verified result, what remains or is blocked, the next suggested task(s), and **recommended model / reasoning effort for each next task**. In particular, explicitly say whether to stay on the current model or switch, and why a change is warranted. Keep recommendations brief and proportionate; no need to interrupt routine progress to change models.

- **Fast explanations, status, straightforward design feedback:** GPT-6.2 Sol Instant (or available fast equivalent).
- **Normal source changes, UI/HUD improvements, debugging and test implementation:** GPT-6.2 Sol High (or available capable reasoning equivalent); prefer continuity.
- **Difficult cross-component debugging, architecture, performance profiling, journal/replay/state-authority issues, migration or release-critical tradeoffs:** GPT-6.2 Sol High or the stronger available reasoning option; recommend higher/extra-high effort when complexity and risk genuinely justify it.
- **Large repository-wide implementation, extensive multi-file investigations, independent code/security/release reviews, qualification or complex refactor:** consider Codex Astra High, escalating to Extra High for unusually difficult or high-risk audits when available. Recommend Codex only when its repository/agent workflow or independent review offers a real advantage rather than as a routine extra handoff.
- Use the actual model names and effort options available in Wolf's picker; these names are workflow preferences, not claims of universal availability or performance guarantees. Do not assume model changes happen automatically, require any particular paid tier, or imply that highest effort replaces tests, source verification, or live owner acceptance.
- Do not make the owner spend extra time or allowance merely to switch models, repeat prompts, or run duplicate work. Preserve context and continue on the current suitable model unless there is a clear advantage to switching.

## Current continuation point — January 1, 2027

**Verified release baseline:** main before this context update is
`7c97fa1194ec36255bfeb34a2453ec0e6ad63e9b`.
[Mongrel Tools](https://mongrels-squadron.pages.dev/mongrel-tools/) serves
[Scout Build 527](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-19d61338b931)
and [Advanced HUD Build 345](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-hud-advanced-7c97fa1194ec)
through the official download channel and verified fallback metadata. The ordinary
builds are unsigned. PR #885 passed twelve workflows and PR #886 passed six.
Official packages were independently checked against their manifests/receipts; see
[Flight Deck release review](docs/advanced-hud-release-review-2027-01-01-flight-access.md). Automated qualification does not establish real gameplay acceptance.

### Completed work — avoid reopening by default

| Area | Current disposition | Evidence |
| --- | --- | --- |
| HUD security hold, release infrastructure and installer recovery | Routine automated publication restored. Build 330 permanently excluded from distribution and rollback. Held/missing installation recovery and existing configuration preservation qualified; no new protected scan claim. | [Routine release](docs/advanced-hud-routine-release-2026-12-31.md), [345 review](docs/advanced-hud-release-review-2027-01-01-flight-access.md), PR #867 |
| HUD/Scout connection and telemetry recovery | Target-change event polling, atomic availability sampling, offline/retained display and recovery improved. Bounded cockpit/performance pass is closed. | [HUD polling](docs/hud-event-poll-interruption-recovery-2027-01-01.md), [Scout state](docs/scout-hud-state-response-consistency-2027-01-01.md), PRs #867, #871, #873 |
| Automatic commodity reporting on docking | Implemented, separately opted in, matches qualified journal/Frontier market observations and maintains independent public EDDN and private squad receipts. Delayed market reads recover within existing visit budget. | [Community markets](docs/scout-eddn-and-community-markets.md), PRs #869, #872 |
| EDDN coverage and connection recovery | Fifteen live schema types, observed market and station-service exports, bounded queue/rate-limit recovery and verified pre-request connection retry implemented. No claim of downstream ingestion or exact-once remote delivery. | [EDDN recovery](docs/scout-eddn-connection-recovery-2027-01-01.md), PRs #868, #872, #877 |
| Spansh incomplete station lists | Bounded additional pages and partial results across unreliable totals; source/freshness labels and eligible newer community/Scout observations. No guarantee of complete global coverage. | [Community market coverage](docs/scout-eddn-and-community-markets.md#station-coverage-in-traders-outpost), PR #870 |
| Private reporting recovery and efficiency | Durable queue indexing, known-unsent transport and temporary startup recovery. Ambiguous delivery/identity/security errors retain review safeguards. | [Delivery indexes](docs/scout-reporting-delivery-indexes-2027-01-01.md), [connection recovery](docs/scout-reporting-connection-recovery-2027-01-01.md), [startup recovery](docs/scout-startup-reporting-recovery-2027-01-01.md), PRs #874–876 |
| Standalone EDMC replacement essentials | Scoped readiness review found no missing essential EDMC feature. Independent journal/sidecars, activity, markets, local exports, EDSY/Coriolis, HUD and existing squad integrations qualified. Live acceptance/retirement remains open. | [Readiness review](docs/scout-edmc-readiness-2027-01-01.md), [capability matrix](docs/scout-edmc-replacement.md), PR #878 |
| Controller activity access | Completed, exact published HUD 345. Profile-specific jumps for all six profiles, direct shared tool shortcuts, active dashboard elevated. Existing tabs, profiles, overlay controls, pickup guidance, notes and authority retained. Phone/tablet browser and Windows packaging passed. | [Flight Deck access](docs/controller-flight-deck-access-2027-01-01.md), PR #886 |
| Logistics workflow | Local portable multi-commodity drafts, combined suppliers, capacity-aware pickup circuits, explicit selected-load Scout handoff, journal-confirmed counts, commander/folder-scoped checkpoints, paired iPad Flight Deck itinerary and loss/recovery guidance are implemented and released. | [Drafts](docs/logistics-portable-operation-drafts-2027-01-01.md), [suppliers](docs/logistics-combined-supplier-comparison-2027-01-01.md), [pickup itinerary](docs/logistics-mixed-pickup-itineraries-2027-01-01.md), PRs #879–885 |

### Remaining work and decisions

- **EDMC independence — implementation checkpoint complete, operational acceptance pending.** Wolf is traveling and has postponed game testing. The scoped readiness review and the representative [candidate handoff guide](docs/standalone-scout-candidate-handoff.md) define a finite acceptance check in normal gameplay when convenient. Keep EDMC installed as fallback and never run competing reporting writers; do not require testing every intermediate build. Removal of the fallback remains a separate decision after satisfactory live use.
- **Refinement only when justified.** Do not schedule another generic market-reporting, EDDN-coverage, Spansh, performance or EDMC-replacement pass simply because these themes recur in old notes. A concrete missing workflow, reproducible defect, actual receipt discrepancy, measured performance problem, or changed upstream contract can justify targeted work. Compare current code/tests and feature documents with the proposed task first. A missing live result is not evidence that another speculative implementation is necessary.
- **Known live acceptance items:** ordinary Scout update/restart and settings persistence; representative jump/dock and independent authorized website/public EDDN receipts where opted in; physical iPad connectivity, HUD target changes and pickup guidance; Raven/Surveyor restoration and Rhino-sharing receipt where relevant. Test across normal sessions as applicable, no new exhaustive owner checklist. Journal counts establish recorded purchases only, not current cargo custody or final delivery.
- **Intentionally deferred:** direct Inara personal sync and Artie coordination, general EDSM/EDMC plugin/CLI parity, additional optional export formats, race guidance expansion and paused engineering phases. No need to reopen these as EDMC gates.
- **Next development choice:** keep completed batches closed. With owner acceptance deferred, select a distinct already-requested ecosystem improvement with a demonstrable remaining gap after reviewing current code and context, or pause the completed area. No new scope or extended acceptance requirements solely to keep development moving.
- **Model:** Sol High for normal development and targeted live issues; higher reasoning for an identified cross-component correctness problem. Sol Instant for status and straightforward questions.

### Ecosystem refinement direction (owner clarification, January 1)

Wolf wants continuous, practical improvements across the existing ecosystem:
reliability and automatic recovery, measured performance and efficiency, clear
HUD/Scout status and controls, navigable website and Controller workflows, and
important activities visible when relevant to the current task. Elite has many
activities and no single cockpit arrangement fits all of them. Use confirmed
profile/activity to prioritize useful information, preserve manual selection
and customization, retain safe access to secondary tools and keep diagnostics
accessible. Avoid auto-switching layouts or taking control on the pilot's behalf
without explicit agreement.

Rotate small, related release batches among Controller/HUD, Scout, website and
cross-application integration. Fix a concrete usability or reliability problem,
measure before optimizing, qualify the changed path, and move on once it is
practically good. Avoid extended perfection passes, recurring generic audits,
speculative feature expansion and changing unrelated established behavior.
Meaningful live operational problems can interrupt the rotation.

**Completed refinement — Flight Deck activity access (PR #886).** The small
navigation batch is released. Do not extend it into another cockpit redesign
without new evidence. Existing workspace tabs, profile buttons and instrument
controls remain. The shortcuts now expose the active profile's existing
sections, with direct common-tool access. At 768px the first Exploration
card begins approximately 158px higher in the paired browser fixture. Physical
iPad and in-game checks remain deferred. Rotate to another existing ecosystem
area next, such as checking website activity access for a concrete discoverability
gap. Keep each batch tied to demonstrated need. Sol High.

**Member Portal activity access — bounded website refinement.** The Overview
now leads with Daily Orders and active/planned Projects & Events. The counts
exclude completed/closed orders and paused, cancelled or completed projects;
outstanding order semantics match Mission Control. Open project and event
previews link to their actual board entries, with a separate Events filter
link. My Pathway and the logistics job boards are direct Operational tools
entries. Rewards, escort and PvP remain available in the same Overview below
those entry points. Existing navigation, onboarding, authorization, feed
retry/error states and logistics planner state remain unchanged. No new API,
polling, storage, or desktop release is needed. The browser qualification
includes mixed active/closed data and direct event and job-board navigation.
After qualification, rotate to a different concrete website or ecosystem
usability gap rather than expanding or re-auditing this dashboard. Sol High.

**Daily Orders to execution — bounded website refinement.** Member Portal
previews now open the exact currently published order using its opaque order
ID, publication cycle and revision. Stale, closed, duplicate or unavailable
links do not select a different order; normal Daily Orders remain accessible.
The structured briefing restores officer-authored task/detail alongside the
derived task type, target, rewards and reporting, and offers an explicit
system-copy button within the order. No route activation, assignment, report
submission, additional API request or desktop release is introduced. Legacy
orders without a usable cycle/ID retain the general Daily Orders link.
Qualification covers exact links, stale requests, original instructions,
explicit copy and existing navigation/reporting on desktop and phone. This
closes the Member Portal-to-Daily Orders access pass; next rotate to a
different concrete existing workflow. Sol High.

**Daily Orders handoff follow-up.** Browser reruns for the next website batch
exposed intermittent startup/focus loss. The structured controller now waits
for the existing authorized controller's initial render, or recognizes an
already-rendered member panel if its script loads late. It no longer issues a
speculative parallel startup request. The exact-order jump is committed only
after the connected target is focused; superseded frame work is canceled.
Qualification deliberately delays the first orders response and checks the
absence of a duplicate request before releasing it. No new permissions, writes
or changes to order semantics. Keep the Scout Jobs batch pending until the
exact combined head passes browser qualification.

**Scout Jobs — personal reservation access.** A dedicated personal reservation
strip and local filter make the authenticated viewer's current reservations
easy to find, including a releasable reservation on freshly scouted data.
Ownership comes only from the existing server-provided claim identity. The
shortcut is read-only; it changes the local filter and clears search, never
claims, releases, submits or requests data. A failed refresh marks the count
last known; successful refresh removes no-longer-reserved entries. Existing
open-work filters, route origin, sorting, server authority and refresh cadence
remain unchanged. Desktop/phone browser coverage includes owned/unowned
claims, zero results, failed refresh and recovery. This is a bounded website
pass, not a new desktop build. Sol High.

**Rewards — member-funded settlement access.** Promote incoming receipts to
confirm and outgoing payments to send above the general account balance.
Counts and amounts come from the existing authorized lists; direct links
reach the first corresponding existing action, with actionable rows first.
Pending recipient confirmation is separate from work to send. A failed
outgoing read reports unavailable rather than zero, independently of incoming
rewards. No requests added, payment actions duplicated, payout calculations,
settlement rules, permissions or desktop builds changed. Desktop/phone
qualification covers both directions, direct links, waiting/zero state and
independent refresh failure/recovery without payment submission. Sol High.

**Projects & Events — schedule visibility.** Timed events preserve the authored UTC
date/time and show the corresponding browser-local weekday, calendar date, time
and zone (including date rollover and DST). Date-only posts never invent a local
appointment; missing or invalid dates remain identifiable. The Open Events view
orders upcoming scheduled posts first, then unscheduled posts, then past-start
posts; only upcoming scheduled posts count in the Upcoming Events summary.
A past start is not completion, cancellation or closure; RSVP authority and
archive, manual filtering, exact event links and UTC authoring are preserved.
The existing refresh detects schedule boundaries without new requests or writes.
Desktop/phone browser fixtures cover the clock/date, sorting, transition, and
archive. Website only, Sol High.

**Combat assignment access — bounded website refinement.** Combat Escort now
opens on the request board, with an explicit jump to the existing creation
form. Open requests emphasize urgency; responders can filter their own open
responses, and requesters can find their own open posts. All retains closed
history. A manual refresh preserves form inputs and the current filter, marks
last-loaded requests when refresh fails, and hides the board on revoked
authorization. No polling, new endpoint, Discord or permission changes.
Bounty Board supports local case-insensitive target CMDR/system search within
its existing status/member view, with matching counts, clear search and
distinct no-match feedback; no claim or payment authority change. Both
workflows are qualified with synthetic member data at desktop and phone
sizes. Website only; no Scout or HUD build. Sol High.

The owner expects routine updates, preserved configurations and simple installs.
Retain the permanent Build 330 hold; Build 331's security evidence applies only
to its exact assets. Ordinary releases use automated functional, packaging,
integrity and available security checks with independent investigation of
meaningful warnings. No VM, paid signing, external malware-analysis submission
or bypass of security protections is required. Use exact current release evidence.

## Historical December 28 checkpoint and earlier planning

The following detailed dated checkpoints are historical reference. Their older
build numbers and proposed next steps have been superseded by the current
continuation point where applicable. Preserve them as design and evidence
history; check current code before acting on any prior pending item.

At this checkpoint the bounded performance audit and all planned cockpit usability passes (Dashboard, Connections/Reporting, HUD, Activity, Settings, Engineering, Navigation/Mining, Exploration/Expedition Journal) are complete. Scout 393 / Advanced HUD 282 qualified and published; Scout 393 remains the existing unsigned limited reporting-candidate channel. Owner switched to Sol Extra High for BGS evidence architecture; stay there for Stage B2 source and ingestion qualification. **Close the bounded performance/cockpit pass; do not create more speculative changes or audits.** Owner now prioritizes website improvements including Wolf BGS Control (see current continuation point). Desktop live acceptance remains a separate pending follow-up during ordinary Gameplay, particularly automatic new Rhino deposit sharing without returning to ship (verify independent Squadron/website receipt, local archive retention is not proof). Sol High for live acceptance and targeted fixes; Sol Extra High if fresh evidence supports difficult cross-runtime/state-authority debugging, Codex Astra High/Extra High only if independent review or large work adds value. Sol Instant for routine questions. No owner live acceptance or runtime hardware gain is implied by automated qualification. User reports no flicker seen since manual Serenity clock synchronization; root cause not proved. Defer Serenity automatic clock-sync reliability work until requested.

### Dec 28 — Squadron Logistics: workflow consolidation (Phase 10)

- **Prior verified:** [PR #791](https://github.com/CMDRWolf258/mongrels-squadron/pull/791), tested head `9db973f8cc625543343d1e8e86d6aa2406af36d2`, squash `745c25dc72cc101cbf4ebe6b64e3820f90ead084`; all 19 changed blobs matched. [Site smoke](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52357182042), [Member Portal browser](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52357182034), [hauling browser](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52357181938) and [main smoke](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52357516119) passed, receipt #8160077006. Production/gameplay acceptance is separate.
- **Phase 10:** consolidate portal navigation into a local Logistics tools index (find work, source cargo, plan transport, coordinate crew). Remove redundant top-level planner links and retain existing deep-link IDs. Keep all calculators mounted in the original portal tab; board and prepared wing/operation buy searches open separate tabs with noopener. Return links preserve the page-local drafts. Move multi-commodity review/access confirmations below the manifest and stage selection alongside the packed loads, using form-associated controls; existing model and confirmations remain authoritative. Refresh mixed packing and invalidate stale handed-off crew proposals when the existing browser-local shared capacity changes in another tab. No new server storage, polling, APIs, payments, automatic navigation or changed custody authority.
- **Qualification:** full site and desktop/mobile browser tests required; expanded checks for local task navigation without extra API reads, original wing and mixed-cargo draft retained after actual prepared buy-search popup, capacity change across tabs, preserved custody and stale crew invalidation. Verify exact squash/main and post-merge smoke plus PR receipt. Fixture verification is not live gameplay acceptance.
- **Next:** treat this as the bounded consolidation checkpoint; owner gameplay acceptance of the core workflows is the next valuable step. Address observed concrete defects rather than adding indefinite phases. Joint multi-commodity market-route solving and saved collaborative manifests remain separate unscheduled capabilities; discuss need, source reliability, limits, and storage before adding either. Sol High for normal acceptance/fixes; Extra High only for genuinely complex optimization or architecture. 

### Dec 28 — Squadron Logistics: multi-commodity operation planning (Phase 9)

- **Prior verified:** [PR #790](https://github.com/CMDRWolf258/mongrels-squadron/pull/790), final head `7c2916c049d1151deddddcd2bf27cc36b2eccba3`, squash `fd25d5483be100e8b5b65db4cc5954d5f5b481cb` verified identical to main before Phase 9; [site smoke 52353492616](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52353492616), [Member Portal browser 52353492412](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52353492412), [hauling browser 52353492396](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52353492396), [main smoke 52353849508](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52353849508) passed, receipt #8159518302. Wolf continued Phase 9. Production/gameplay owner acceptance remains outstanding.
- **Phase 9:** Member Portal → Logistics Command Center → Multi-commodity operation planner, one origin + one final destination, direct delivery or one Fleet Carrier. Up to 20 distinct commodity lines, 128M combined target max, explicit high/normal/low priorities and market-purchase permission per line. For every commodity enter four mutually exclusive confirmed quantities (at origin not aboard, aboard carrier, destination stock not yet delivered, delivered). No default cargo evidence; reject blank/negative/duplicate/over-target inputs and direct-mode cargo aboard. Show missing acquisition, stock, aboard, delivered, shared lift and later-lift tonnage. Explicit manifest/context re-confirmation after edit; check transfer and final receiving access separately; no auto progress or credit.
- **Shared capacity:** Use existing hauling hold, pack one actionable stage at a time into priority-ordered mixed-commodity loads; compare minimum combined hold count to separate-commodity loads, compress repeated full loads and conserve exact quantities. Acquisition packing is a theoretical cargo bound, not confirmed stock or a multi-station route. Carrier mode uses actual entered carrier free space plus aggregate operation cargo already aboard, optional current lift total, actual confirmed current location, priority-first (may reserve capacity for missing high-priority cargo) or ready-stock-first (then priority); per-line current lift, actionable load now and later-lift amounts. No duplicate capacity across commodities, no impossible readiness from unknown location/space, unload only at confirmed destination with transfer access; final receiver access for staged stock; direct origin delivery requires both ends. Departure review only for actual entered current lift already aboard and explicit checks. No route activation, invented ETA/fuel, repeat-lift commitment, or automatic movement.
- **Connections:** Copy a finite commodity-specific construction requirement only from a posted market-scoped job with linked depot, named system and build; copy a single exact destination wing group only when every included mission has that system and station. Explicit import opens unsaved demand draft; no prior delivered/wing stock imported, target is remaining amount as of copy; actual custody must be entered. Reject destination mismatch, duplicate commodity and conflicting draft; copied source destination remains bound until explicit detach or target edit, original requirement is a manual snapshot and must be rechecked, not live sync. Explicit market-eligible row with confirmed manifest, reference, pad and positive acquisition need opens prepared buy search in new tab (existing search machinery, no automatic market search); target and available hold are editable estimates. Existing single-commodity Phase 5–8 sourcing/optimization remains authoritative for each search; multi-commodity planner does **not** consolidate actual market stops/jump paths across independent commodities. Explicit stage copy or crew aggregate tonnage handoff; crew assignment is total per stage only, invalidated after operation edits; no per-commodity crew assignment. No new APIs, server storage, traffic schedules, telemetry or persistent operation records, no writes or payout changes. Local manifest lost on reload/close; prepared buy tab only uses normal existing page/API reads on explicit navigation.
- **Qualification:** new local smoke 3,584 shared-hold packing combinations and 1,500 shared-custody/lift combinations, compact 128M single-ton load example, exact source destination/amount and crew boundary tests; existing board, crew (1,584), sourcing (384), integrated (1,152), route (3,584), custody (10,005) tests passed. Partial local checkout cannot run wing/backend integrated smoke without its dependencies; full remote site and desktop/mobile Member Portal + hauling Chromium required. Browser tests include construction/wing imports, no multi-destination import, unconfirmed cargo, shared carrier space, priorities, mode/destination invalidation, crew handoff and prepared purchase search. Verify exact main squash and main smoke plus PR receipt. Automated fixtures are not live gameplay acceptance.

**Upcoming tasks (Squadron Logistics lane — bounded):**
1. Sol High: normal owner acceptance during gameplay, including construction/wing sourcing scope, complete multi-commodity operation, shared hold/free carrier capacity and manual custody changes. No new production auth requirement to continue design; live verification must be labelled separately.
2. Sol High: consolidate and review Logistics Command Center as a coherent workflow (discover opportunities → choose operation → source cargo → manage crew/staging → deliver). Assess discoverability, redundancy, and practical usability; fix concrete gaps rather than continually opening new phases. Consider cross-commodity consolidated pickup/route comparison only if useful and evidence from multiple actual market snapshots can be collected explicitly without unnecessary repeated queries. No claimed global route/ETA/fuel.
3. Sol High: if Wolf explicitly wants persistent collaborative operation manifests/assignments, define roles, visibility, stale/cancel state, custody ownership, limits and budget first; do not add silently or alter verified delivery/reward authority. Prefer useful, bounded storage only.
4. Sol Extra High only if returning to parked BGS Cloudflare usage/account verification or isolated rehearsal/live authorization; Scout/HUD normal live acceptance remains separate. 

### Dec 28 — Squadron Logistics: integrated procurement and route optimization (Phase 8)

- **Prior verified:** [PR #789](https://github.com/CMDRWolf258/mongrels-squadron/pull/789), final head `bcb991292d331d4bc7338b634aea09f76f110330`, squash `67a418a2fc0e6c4aae99409bd9256f748ad85fa5` verified identical to main before Phase 8; [site smoke 52350947171](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52350947171), [Member Portal Chromium 52350947054](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52350947054), [hauling Chromium 52350947030](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52350947030), [main smoke 52351340632](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52351340632) passed, receipt #8159138334. Wolf continued Phase 8. Live authenticated production/gameplay acceptance remains pending.
- **Phase 8:** Trader's Outpost → Commodity sourcing planner → Logistics route comparison → Optimize purchases + hauling. Set existing route priority (hauler geometric LY, fewest loads or direct carrier LY with destination) and explicit maximum extra purchase credits over exact lowest reported price across all selected eligible markets (default 0 Cr). Compare alternatives covering exactly the same proposed tonnage; if already short, every option preserves that shortage. Exact integer purchase prices and premium via BigInt, no presumed credits-per-minute or conversion from distance to actual time/fuel. Show cheapest baseline, recommended within budget, best enumerated route even above cap (comparison-only), and bounded cost/effort alternatives. Adopt an in-budget plan only by explicit click, including source amounts and chosen hub; ordinary purchase strategies remain available. No artificial saving when baseline is geometry-unknown.
- **Bounded solver:** reuse same authenticated explicit market snapshot and Phase 5 eligibility/age/pad/source gates. Reject conflicting coordinate identities, exclude unproven coordinates from geometry only, keep all-eligible cheapest cost as benchmark even if its route cannot be compared. If reliable coordinate stock cannot reach same tonnage, or no route within existing 20-market bound, show limitation; no silent reduction of target. Resolve optional endpoints against consistent eligible system positions or entered complete XYZ; carry canonical coordinates into Phase 7 so endpoint names still resolve after purchase allocation changes. Enumerate price, reference-distance, stock, freshness and distance/price mixtures around up to 18 candidate anchors seeded from entered endpoints and selected sources; where budget allows, generate partial substitutions from cheapest geometry-capable allocation toward more expensive alternatives without iterating per tonne. Maximum 118 distinct generated allocations, capped 100 eligible markets and 20 actual purchase markets per compared route. Reuse Phase 7 pickup circuits and candidate hubs; exact constraints, adaptive bounded strategies, **not guaranteed globally optimal** for arbitrary allocations or real jump routes. Extra-hub/destination are optional candidate sites, not observed carrier locations. No invented ETA, fuel, supercruise, parking availability, ship relocation, actual navigation or market reservation.
- **State/authority:** applied plan uses same sourcing summary, purchase list, copy brief and existing staging handoff. Explicit changes to budget/target/hold/pad/purchase strategy/selected markets/route settings/new search invalidate prior integrated choice; recompute on explicit user action. Fingerprint selected market evidence and inputs, rematerialize quantities against refreshed eligibility; abort copy/handoff if adopted evidence has expired rather than transfer an unreviewed manual fallback. Current route hub can be manually reselected without changing purchase amount. Staging still requires explicit user confirmation of location, custody, departure, stock and access; no actual game operation or reward authority. No new server paths, cache/records/storage fields, scheduled collection, network calls or Scout/HUD release.
- **Qualification:** local syntax and Python compile, new 1,152 stock/hold/budget scenarios, exact huge purchase costs, missing/conflicting geometry, partial stock, budget substitution, destination name resolution, >20-market rejection, 100-row workload (41 generated allocations in ~41 ms on test machine; not a hardware-performance promise). Existing 3,584 route, 384 sourcing and 10,005 custody cases pass. Require full site and desktop/mobile member/hauling browser suites on exact PR head, main identity and main smoke. Browser synthetic tests exercise zero and increased budget, explicit adoption/reset, expired evidence abort and carrier handoff. Record verification receipt in PR comment; no production acceptance claim.

**Upcoming tasks (Squadron Logistics lane):**
1. Sol High: normal owner acceptance during gameplay for sourcing/route/optimization and carrier staging with real market data (separate from automated qualification). No sign-in or polling required for continued advisory work.
2. Sol High: review/consolidate Logistics Command Center and consider the next high-value capability: multi-commodity operation planning (construction, wing mission groups, carrier supply) with explicit per-commodity demand, shared ship/carrier capacity/custody and priority. Bound its scope and compare usefulness before expanding.
3. Sol High: assess shared squadron plans only if requested; define visibility, roles, commitments, cancellation/stale state and storage policy before adding persistence, assignment, payout or shared writes. Never silently expand to an indefinite list of features.
4. Sol Extra High only if returning to BGS: actual Cloudflare usage/account and isolated rehearsal/live authorization parked; Scout/HUD standard live acceptance remains separate. Do not reopen completed phases absent evidence/request.

### Dec 28 — Squadron Logistics: route and staging comparison (Phase 7)

- **Prior verified:** [PR #788](https://github.com/CMDRWolf258/mongrels-squadron/pull/788), final head `4186add36162fbc838b3bc400a6823c535b756c7`, squash `9b5754fc74b61cff4c18a2c3e0e9819ae1c53c6a` identical to main before Phase 7; [site smoke 52348103106](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52348103106), [Member Portal Chromium 52348103006](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52348103006), [hauling Chromium 52348103102](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52348103102), [main smoke 52348435647](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52348435647) passed; receipt #8158680616. Wolf approved continued logistics route optimization. Live authenticated gameplay/owner acceptance still pending.
- **Phase 7 scope:** Trader's Outpost → Commodity sourcing planner → Logistics route comparison. For one existing selected buy proposal (1–20 source markets, positive planned tonnage, explicit free cargo hold), use complete system positions with named-source provenance only. Fix atomic coordinate validation and Scout array starPos handling; never interpret missing axes as zero or claim legacy cached positions without provenance are valid. Conflicting same-system identities/coordinates reject geometry; unknown geometry does not invalidate the original purchase proposal. Existing market normalization, cache and Scout records carry a small additional provenance field, no new retained record type/service, background jobs, API calls or polling; ordinary explicit market refresh may recover newly normalized coordinates.
- **Calculator:** compare candidate loading hubs at selected source systems plus optional destination and another explicitly entered hub. User can enter known X/Y/Z for external systems; matching selected-source names reuse observed coordinates. Compare compact repeated full-load direct shuttles versus full shuttles plus nearest-next consolidated residual pickups; exact cargo conservation and hold bounds, selected priority (total hauler straight-line LY, number of loads, or direct carrier LY to known destination), both alternatives displayed, explicit selected candidate and copyable pickup circuits. Incomplete proposal shortages excluded from route totals. These are lower-bound geometry comparisons among enumerated strategies, not a global optimal multi-commodity/procurement route, actual jump path/ETA/fuel/docking eligibility, in-system travel, or carrier relocation to the hub. Destination-as-hub may avoid a carrier transfer leg but require longer hauling; compare both numbers. No movement or navigation triggered.
- **Handoff:** existing explicit Prepare carrier staging fragment carries only bounded advisory origin recommendation, geometric distance/load count and optional carrier destination metric. On Member Portal, the user may explicitly adopt suggested origin name only into empty field; never confirm position, cargo, stock, access or departure readiness. Malformed optional suggestion is discarded independently of valid sourcing. No Scout/HUD release, reward/custody authority, shared assignments, provisioning or new scheduled work.
- **Qualification:** local route smoke (3,584 cargo/hold combinations plus unknown/contradictory geometry and 128M-ton compact repeated loads), existing custody 10,005 cases and sourcing 384 cases, JS syntax and Python compile. Remote full site smoke and desktop/mobile member/hauling Chromium required on exact PR head; verify main squash and push smoke, record receipt in PR comment. No production authentication or live game test implied.

**Upcoming tasks (Squadron Logistics lane; do not silently add scope):**
1. Sol High: qualify this bounded Phase 7 and perform owner acceptance during ordinary gameplay. Confirm fresh coordinate coverage, real station source selection, route suggestions and manually adopted staging; distinguish synthetic verification from live acceptance.
2. Sol High: compare alternative purchase allocations jointly with haul effort and price (e.g. more expensive but fewer trips), use a reliable explicit existing route preview only where appropriate; no invented jump/fuel/ETA or automatic navigation. Agree on whether measured travel/cost or rough geometry should drive the first version. Do not require this to use Phase 7.
3. Sol High: consolidate Logistics Command Center workflows; assess whether multi-commodity/multi-lift plans or persistent shared coordination are truly high value. Define custody, role/visibility/commitment policies with Wolf before any shared writes, assignments or payouts; prefer no unnecessary storage.
4. Sol Extra High only if returning to BGS: Cloudflare account/actual usage and isolated rehearsal/live authorization remain parked; desktop Scout/HUD normal gameplay acceptance remains separate. 

### Dec 28 — Squadron Logistics: Fleet Carrier staging and transport coordination (Phase 6)

- **Prior verified:** [PR #787](https://github.com/CMDRWolf258/mongrels-squadron/pull/787), final head `6fc4f5281d9bc74429b4b64290a4a396d45dc734`, squash `2cedfab0be1874ff91ab3f9ebcb60577cc774380` identical to main before Phase 6, [PR site smoke 52345112274](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52345112274), [member browser 52345112149](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52345112149), [hauling browser 52345112157](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52345112157), [main smoke 52345439061](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52345439061) passed; receipt #8158218942. Initial prior smoke had old script version assertions, corrected and requalified. Live authenticated gameplay remains unverified. Wolf approved Phase 6 and clarified that logistics priorities should drive the solver, not always lowest purchase price.
- **Bounded Phase 6 implementation:** Member Portal → Logistics Command Center → Fleet Carrier staging planner. One operation/commodity/carrier, explicit total target, confirmed carrier/loading/destination systems and current location (unknown/origin/transit/destination). Four mutually exclusive, manually confirmed custody quantities: at loading location not aboard, aboard, at destination not yet delivered, already delivered. Unknown blanks prevent calculation; reject totals above operation target; uncovered quantity is acquisition requirement. Separate stages for acquisition, loading (only ready stock), carrier transfer, unloading (only at confirmed destination and transfer access), final delivery (only entered destination stock and confirmed receiving eligibility). Stage quantities are sequential, not additive. No inferred stock or delivery from posts, market prices, or proposed purchases.
- **Capacity/readiness:** At loading location, current lift capped by remaining carrier-leg requirement and entered aboard + confirmed free space for this operation; optional smaller explicit lift includes current aboard; later lift requirement visible, no assumption of repeat trips, replenishment, services, fuel consumption, ETA or route. Readiness for owner review only when lift target is aboard with confirmed access and owner fuel/destination/schedule check. Carrier/location changes clear readiness; quantity changes clear departure check; no automatic move. Crew planner can receive one currently actionable acquisition/loading/unloading/final-delivery target; changes to staging clear imported crew estimates. Separate final-destination stage (not credited construction). No real commitments, transfers, assignments, delivery verification or reward changes.
- **Connections:** Carrier board active loading/unloading post provides carrier/commodity and posted system context; posted remaining quantity is activity-specific and never an operation target/custody. Board refresh/failure invalidates linked staging/crew estimates until reselected or detached; incompatible carrier/commodity not silently merged. From explicit standard buy sourcing proposal, user may select Prepare carrier staging; bounded fragment-only transfer (20 proposed source markets, 18k encoded chars max), validated again locally, removed from URL when received; no API/storage or automatic market refresh. Market list/time/partial/shortage preserved as proposal only; user can explicitly adopt net acquisition target as new operation target, but must separately enter actual cargo; no origin or destination guessed from market reference system. Larger proposals can use existing copied brief/manual plan. No new storage/telemetry/schedule/implementation of route plotting, no account changes, no Scout/HUD release. Reuse existing portal reads upon navigation.
- **Qualification:** Local JS syntax, Python compile, Phase 4 and 5 smoke retained, Phase 6 custody/readiness/handoff test passed including 10,005 exhaustive conserved-cargo cases. Full site smoke and actual desktop/mobile Member Portal and hauling browser previews on exact PR head required; verify squash/main and smoke receipt. Synthetic fixtures are not authenticated production or gameplay acceptance.

**Upcoming tasks (Squadron Logistics lane):**
1. Sol High: complete Phase 6 qualification and normal owner acceptance of actual board posts, source handoff, carrier custody and destination delivery eligibility. Do not block advisory improvement on owner login.
2. Sol High: integrate reliable selected-system geometry or explicit existing route preview provider where available, compare route/travel costs and staging options. Never fabricate inter-market distances, fuel cost, reachability or ETA from reference distances. Consider a consolidated multi-commodity/multi-lift plan only with explicit capacity/custody rules and bounded workload; do not auto-activate navigation.
3. Sol High: review squadron-useful workflows and whether owner wants authenticated shared plans, commitments, roles and visibility. No persistent shared assignment or payout behavior until policy is explicitly chosen; keep verified delivery/reward authority separate. Assess remaining high-value improvements before expanding.
4. Sol Extra High only if Wolf returns to BGS: actual Cloudflare usage/account verification and isolated rehearsal/live authorization remain parked; normal Scout/HUD gameplay acceptance remains separate.

### Dec 28 — Squadron Logistics: intelligent commodity sourcing (Phase 5)

- **Prior verified:** [PR #786](https://github.com/CMDRWolf258/mongrels-squadron/pull/786), head `230c6cde00fb34728102514fd0d34e01be85da58`, squash `63646258398b6822fbfef452c3582c30e2da2e49` verified identical to main before Phase 5, [site smoke 52342538183](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52342538183), [Member Portal Chromium 52342538245](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52342538245), [main smoke 52342852141](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52342852141) passed, receipt #8157819733. Owner asked to continue with commodity sourcing. Authentic portal/gameplay acceptance remains pending.
- **Source contract:** Existing authenticated Trader's Outpost Commodity Search already returns normalized `marketId`, commodity, station type, system/station, stock, price, pad, distance from named reference system, observation timestamp and source. It merges existing Spansh and Scout observations and may return cache fallback/partial/capped results. Fetched time is not observation freshness. No new API, database, schedule, telemetry, collector or server retention. Only ordinary explicit search calls the existing market/cache pipeline. No automatic route, purchase, cargo reservation, assignment, payout or navigation.
- **Phase 5:** For standard buy searches only, a collapsible sourcing planner compares lowest reported purchase cost, nearest-to-reference priority, fewest source markets, and newest observations first. The member enters or reviews remaining target, explicit required pad and optional free hold; can deselect eligible markets. Use the latest observed row once per market ID, reject conflicting/invalid observations and ambiguous port IDs; exclude mismatched commodities, nonqualifying rows, rare allocations, fleet carriers/unconfirmed station types, unknown/too-small pads, unknown/mismatched reference distance, invalid prices/stock and observations outside original query's age limit. Recompute age on user actions, no timer; show timestamp-based ages, partial/cache and capped-snapshot limitations. Allocate exact tons once per selected market, cap by reported supply, preserve unallocated shortage, exact integer credit estimates, minimum theoretical cargo loads and separate-market pickups. Lowest cost and fewest distinct markets are optima only within the returned eligible selected rows; proximity/newness are prioritizations, not route optimization. Distance is from the named reference, not station-to-station; no assumed replenishment, ETA, docking, route, station-to-station geometry or guaranteed stock. Copy proposal explicitly. Changing search filters/preparing another query/refreshing/failing clears old proposal; new query results cannot populate a proposal if the form changed in flight. Target/hold stay page-local. 
- **Wing handoff:** Explicit purchase-eligibility confirmation remains mandatory. The prepared buy search now includes positive net acquisition target and available hold as editable local URL inputs, defaults to minimum supply 1 t instead of a full hold (previous Phase 3 behavior), and retains selected search pad/reference. This permits partial-stock markets within the existing capped result list; no search runs automatically. Target is an estimate from an earlier page, not an active mission verification. No new Scout/HUD release.
- **Qualification:** Local JS syntax checks, Python compile, and new smoke: 384 exhaustive price/market-count cases plus duplicate, newest-zero, contradictory, pad, age, distance, wrong commodity, invalid/rare/sell, shortage and exact integer credit tests. Remote full site smoke, actual desktop/mobile member portal and hauling Chromium (trade page changed) required for exact PR head; squash/main identity and smoke receipt before concluding. Live authenticated gameplay/market/mission template coverage not established.

**Upcoming tasks (Squadron Logistics lane):**
1. Sol High: complete Phase 5 qualification and normal owner acceptance of actual market snapshots, wing purchase eligibility and sourcing handoff when convenient.
2. Sol High: carrier staging and multi-stage transport coordination, with confirmed acquisition, loading, jump/transfer, unloading and destination requirements kept distinct; use existing selected market locations and explicit readiness. Consider actual inter-system geometry / route sequencing only where reliable coordinates or an existing route provider are available, avoid implied route or ETAs from reference distances.
3. Sol High: consider authenticated shared commitments, roles and visibility only if Wolf explicitly selects a policy; keep actual verified deliveries and reward authority unchanged. Reassess high-value improvements instead of speculative storage expansion.
4. Sol Extra High only if Wolf returns to BGS: actual Cloudflare usage/account gate and isolated rehearsal/live authorization remain parked; normal Scout/HUD gameplay acceptance remains separate.

### Dec 28 — Squadron Logistics: multi-commander workload and carrier staging (Phase 4)

- **Prior verified:** [PR #785](https://github.com/CMDRWolf258/mongrels-squadron/pull/785), head `bbf19badea3486f32a81d10eee4ba33d2736d2ab`, squash `b16f3a43933db20c3a9a369497ce7788c041a494` verified identical to main before Phase 4. [PR site smoke 52337138129](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52337138129), [member browser 52337138148](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52337138148), [hauling browser 52337138182](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52337138182), [main site smoke 52337419946](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52337419946) passed; receipt #8156982369. Authentic gameplay/Scout template coverage remains unverified. Owner requested continuation.
- **Phase 4 scope:** Member Portal → Logistics → Crew workload planner. Member chooses a single known-remaining construction delivery, carrier cargo/loading/unloading/tritium-transfer post, wing commodity acquisition net of explicitly entered stock, or manual stage. No source for zero/unknown/met/paused workloads; board source displays posted quantity basis and post age, not live cargo inventory. Imported target/stage/location are locked; source refresh/failure, wing selection or entered stock change clears estimates until member selects the current workload again or switches to manual. Acquisition, carrier loading, unloading and construction delivery are separate stages, not summed or credited twice. No automatic source, route, docking, cargo owner or timing assumptions.
- **Workload model:** Add up to 32 distinct commander names (case-insensitive, normalized whitespace), optional ship name, commander-confirmed free cargo per load and maximum available loads. Can explicitly copy the existing local personal capacity. Strategy defaults to fewest virtual rounds (at most one load per commander per round; not time or travel ETA), minimizing total loads within that minimum feasible round budget; alternate fewest total loads. Largest holds first with deterministic tie-break. Exact partial final loads, capped availability and visible unallocated tonnage; never allocate greater than target or available entered capacity. Unknown locations, availability, market supply, shared commitments, travel and pad compatibility must be checked by players. Crew and proposal remain in page memory; copy shareable brief only on explicit click. No actual assignment, reservation, market purchases, navigation, deliveries, mission completion, reward change, shared posting, new requests, database, telemetry, retention or polling. No Scout/HUD release.
- **Qualification:** local JS syntax checks and planner smoke (1,584 exhaustive strategy comparisons plus direct heterogeneous capacity, shortage, validation and source tests). Local Chromium executable unavailable (wrapper exists but binary missing); remote Member Portal Chromium preview and site smoke required on the exact PR head, then squash/main smoke and recorded receipt before declaring source qualification. Fixtures are synthetic, not authenticated live gameplay; no broader account or storage changes.

**Upcoming tasks (Squadron Logistics lane):**
1. Sol High: finish Phase 4 CI and exact main verification. Short authenticated owner acceptance of board sources, actual Scout mission candidates, crew proposal and buy-search handoff during normal gameplay when convenient; do not block advisory development on owner login.
2. Sol High: source comparison and efficient acquisition sequencing from existing explicit market-search observations, selected stations, landing-pad suitability, freshness, partial supply and delivery geography. Start with a bounded advisory plan; no background polling or invented prices/stocks/route guarantees.
3. Sol High: improve carrier staging across separately confirmed stages and selected lifters/haulers, only evaluate authenticated shared commitments/visibility after owner explicitly chooses policy; keep authoritative cargo delivery and reward verification separate. Avoid building persistent duplicate data.
4. Sol Extra High only if Wolf returns to BGS: actual Cloudflare account/usage gate and isolated rehearsal/live authorization remain parked; normal Scout/HUD gameplay acceptance is separate.

### Dec 28 — Squadron Logistics: Wing Mining Mission advisory coordination (Phase 3)

- **Prior verified:** [PR #784](https://github.com/CMDRWolf258/mongrels-squadron/pull/784), tested head `63f62a746ac914020a43be874b7959b5d52eb9f5`, squash `b68167c5b725a6ee880d2129e83554a0b36fccd0` identical to main at continuation start. [PR smoke 52333202533](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52333202533), [Chromium 52333202511](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52333202511), [main smoke 52333487916](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52333487916) passed; receipt #8156374835. Authenticated production gameplay acceptance remains unverified. Wolf selected Wing Mining Mission coordination.
- **Existing source contract:** Scout's private cargo mission sync uses `missionSyncKey(ownerId,commander)`, verified token-owner Frontier identity, upserted MissionAccepted/CargoDepot observations and terminal tombstones, capped visible records and 90-day accepted-operation window; sync records do not include a current active board, authoritative expiry, full inventory or purchase-eligibility guarantee. Existing Scout local mission needs already allocates legal untagged cargo once and tagged cargo per mission; no Scout/HUD code, sync cadence, reporting switches, or release channel changed here.
- **New advisory planner:** Member Portal → Logistics → Wing Mining Mission planner. On explicit user request, new GET `/api/member/wing-mining-missions` uses signed member session and server-linked Frontier account to read only that member/commander's existing private sync key. Ignores URL owner/commander input even for admin. Recognized internal mining templates with actual wing flag and outstanding valid quantities only; no localized-name inference, expired old records, terminal or non-mining records. Snapshot candidates not live active confirmations; member selects only after checking current in-game missions. Missing/unavailable/no candidate states distinguished. Separate in-memory manual mode for distinct wing missions (unique local reference, commodity, required/delivered, destination); never sum Scout and manual modes together. Group by commodity, list delivery locations, explicitly enter legal uncommitted cargo once per commodity; blank is unknown, no automatic inventory or reservation. Shared available ship capacity estimates acquisition loads and last partial load, not deliveries or a route. Explicit purchase eligibility confirmation for every included mission, reset on selection changes. Prepared buy search in existing Trader's Outpost uses commodity/reference system, one-load supply filter (editable), selected pad, default 100 ly, no auto-search/purchase. Only an actual user market search uses existing market/cache pipeline; no new market collector or retention. Manual copy brief is user-initiated and contains aggregate quantities/destinations, not private Scout mission IDs. No shared posting/claiming, completion, payouts, automatic missions, new storage or polling. Browser page-local plan clears on reload. Imported data never exposes another owner; user chooses manual mode when unknown mission template or source unavailable.
- **Validation:** local signed-session/owner isolation, terminal/non-wing exclusion, snapshot age, deduplication, stock allocation, unknown/explicit-zero distinctions, exact remainder and explicit handoff smoke passed; JS syntax and Python compile passed. Browser fixtures verify actual desktop/mobile member portal, lazy own snapshot, failure clearing, no automatic market search, and trading page handoff. Verify exact PR, real Chromium and main site smoke receipts before claiming qualification. Live authenticated data/mission behavior not exercised in development.

**Upcoming tasks (Squadron Logistics lane):**
1. Sol High: qualify Phase 3 and perform a short owner gameplay check of real wing mining template names, Scout snapshot coverage, mission quantity/purchase eligibility and buy-search handoff when convenient. No new blocking input for advisory work.
2. Sol High: multi-commander workload distribution and carrier staging using commander-confirmed available cargo capacity, stock and distinct mission references/commitments; keep acquisition and delivery/credit authority separate, handle unequal capacities, no double-counting shared wing mission, do not post/claim/allocate without an explicit user decision. Start advisory with a shareable plan; evaluate authenticated shared posting only when the owner chooses policy/visibility.
3. Sol High: source comparison and efficient acquisition sequencing from existing market observations / selected stations, pad and freshness, partial supply and delivery geography. No invented prices, supplies or guaranteed mission completion; use existing explicit market searches rather than background polling.
4. Sol Extra High only if Wolf returns to BGS: actual Cloudflare account/usage gate and explicit isolated rehearsal/live authorization remain parked. Normal Scout/HUD live acceptance remains distinct.

### Dec 28 — Squadron Logistics: Member Portal Logistics Command Center (Phase 2)

- **Prior verified:** [PR #783](https://github.com/CMDRWolf258/mongrels-squadron/pull/783), tested final head `e95aa1ed8e656dacb3b0ff14cf23a96b0ab9a196`, squash `71a1977c58a30af6cdbc2d9e7acadfbfdab37a93` verified identical to main at the start of this continuation. [PR site 52330896805](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52330896805), [browser 52330896695](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52330896695), [main site 52331132418](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52331132418) passed; receipt #8155994982. Authenticated production deployment/gameplay acceptance remains unverified. Wolf selected the Logistics Command Center.
- **Phase 2 scope:** Member Portal → Logistics Command Center consolidates the existing carrier and trade previews instead of duplicating them. Three lanes preserve authoritative board links: verified construction requests, carrier operations (cargo first and urgent posts within cargo), and strategic squad trade (optional personal trade). Shared search across loaded feeds; filter and expand four rows at a time; reuse browser-local ship capacity to estimate posted construction and carrier shiploads, including unknown/target met distinctions. Post timestamps are edits, not live commodity/depot observations; managed trade evaluation age is shown separately when available. Board checked time is retrieval time, not data freshness; expired status excluded, past listed trade expiry flagged. Funding labels are not reward guarantees. No fabricated markets, ship availability, orders, jobs, or assignments.
- **Cost and authorization boundary:** carrier and trade reuse existing authenticated portal reads; construction is explicitly loaded/refreshed by a member instead of triggering its expensive per-member verification/history/ledger scan at every portal entry. Existing GET may initialize existing history baseline as before; no new backend, new database, retention, background polling, API writes from this UI, award, dispatch, or automatic tasking. Each lane separately validates member response and recognized statuses, clears unavailable results, and supports independent retry/refresh. Search, local capacity, and expansion issue no requests; no new server storage. Ordinary portal reads remain independent. Browser tests exercise actual member page using synthetic local data, sign-in, lazy request, error isolation, filtering, shared capacity, and desktop/mobile layout. Modern baseline comparisons no longer require reproducing a bug already corrected in a previous PR. Exact PR/main CI receipts must be checked before claiming qualification; live account and gameplay checks are separate.

**Upcoming tasks (Squadron Logistics lane):**
1. Sol High: qualify this Phase 2 with full site/actual Chromium tests and main smoke; short authenticated portal/board acceptance during ordinary gameplay when convenient. No new user action blocking feature work.
2. Sol High: Wing Mining Mission coordination and sourcing design—inventory vs mission requirements, permitted commodities, wing sharing/credit authority, existing trade market timestamps and station/pad access; use explicit inputs and existing journal/Scout/market data where authorized. Start as an advisory mission workload and sourcing planner; no invented missions, guaranteed credit, new retention or automatic orders. Verify exact source contracts before writing features.
3. Sol High: multi-commander workload distribution and carrier staging using commander-confirmed capacities and commitments; avoid double-counting or claiming reserved cargo. Assess integration with existing verified delivery and mission workflows before adding mutation paths.
4. Sol Extra High only if Wolf returns to BGS: Cloudflare actual usage/account verification, scoped remote rehearsal and separate limited live authorization remain parked; no provisioning or activation. Desktop Scout/HUD normal gameplay acceptance remains pending.

### Dec 28 — Squadron Logistics: shared hauling planner (Phase 1)

- **Prior checkpoint:** [PR #782](https://github.com/CMDRWolf258/mongrels-squadron/pull/782), head `75cac6dee1eb6ebdfc2b8c9a6e67cab20d0c2c0b`, squash `895e051372e9ba5731a1caa012e10c5e7011a2f1`, PR site smoke [52328625956](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52328625956) and main smoke [52328789106](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52328789106) passed, receipt #8155633590. Wolf explicitly moved on from the Cloudflare cost/account verification gate and selected Squadron Logistics; see older section below for deferred BGS/cost follow-up. No remote rehearsal, capture expansion, account sign-in/provisioning, automatic orders, or storage changes authorized.
- **Phase 1 scope:** Existing authenticated Trader's Outpost → Colonization Jobs and Carrier Coordination now share a browser-local, optional available-cargo input (tons). On each eligible post, show remaining tonnage, integer estimated shiploads and final shipment, using existing board responses only. Construction is the remaining *posted target* minus verified attributed cargo, not the live depot requirement; open-ended, met, invalid/missing, and inactive jobs are separate states. Carrier estimates use positive owner-entered remaining quantity only; legacy zero/missing is unconfirmed rather than completed. Cross-links retain capacity within the same browser/origin; no new API reads, telemetry, storage service, assignments, routes, payments, reward math, or automatic actions. Existing pad access, inventory, time, verification and reward rules still apply. 
- **Progress accuracy correction:** Existing mutation responses contain metadata with default zero verified-progress fields. Keep authoritative board GET progress instead of letting those defaults override it during the recent-update overlay; planner suppresses estimates during mutation/refresh and on refresh failure until a valid board arrives. Tests cover exact and partial shiploads, verified-zero vs unknown, open/target-met/paused/archived, carrier zero vs positive, filters, sign-out, viewport layout, cross-board persistence, refresh failure and read-only capacity changes. Local Node smoke/syntax and Python compile passed; exact PR/main/browser CI receipt must be checked before claiming qualification. Authenticated live gameplay/deployment acceptance remains distinct.

**Upcoming tasks (Squadron Logistics lane; owner moved cost/account gate to deferred):**
1. Sol High: qualify Phase 1 through exact PR browser/site CI and main smoke; then perform a short normal authenticated owner check on the existing boards when convenient.
2. Sol High: use existing authenticated feeds to surface eligible construction requests and carrier cargo work alongside strategic trade in the Member Portal, with independent failures and source freshness; avoid duplicate jobs, new data retention or authoritative reward claims. Use existing board links rather than new posting permissions.
3. Sol High: design practical coordinated Wing Mining Mission / trade sourcing and multi-hauler planning, based on actually available mission/cargo data. Start with advisory calculations and explicit commander input; do not fabricate offered missions, commodity availability, delivery commitments, or reward eligibility. Verify ownership/target units, overlap and freshness before any automation.
4. Sol Extra High only when Wolf returns to BGS: finish private cost/usage verification, scoped synthetic remote rehearsal and separate live candidate authorization as described below. Do not restart these parked steps automatically. Normal Scout/HUD live acceptance remains pending in ordinary gameplay.

### Dec 28 — Cloudflare storage and cost verification (account gate open)

- **Prior verified:** [PR #781](https://github.com/CMDRWolf258/mongrels-squadron/pull/781), head `43e37b9266f31265a0de4f01a065cd6c1fcf1513`, squash `6884bef4d0fbbace1a977f5fabcfedb3ba4b7864` verified identical to main at this continuation start; 14 changed files byte-equivalent, [evidence 52326032943](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52326032943), [site 52326033040](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52326033040), [Chromium 52326033028](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52326033028), [main smoke 52326397402](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52326397402) passed, receipt comment #8155260617. Actual historical workspace browser regression verified with synthetic activity; authenticated owner/live deployment still unverified.
- **Current verification:** see [cost verification and account gate](docs/bgs-storage-cost-verification.md). Exact proposed 653 MiB (512 history +128 ledger + 3×4 MiB source +1 directory), 684,720,128 bytes = 0.685 decimal GB or 13.7% of published 5 GB SQLite DO included allowance. 13 MiB reporting replaces old 16 MiB outbox; 3 MiB unreserved. On standard Paid nominal excess storage alone ≤$0.14/month for fully incremental 653 MiB, assuming no other change, before rounding, backups/PITR/WAL, other dimensions/tax. No new charge or actual headroom claimed. Free limit and Paid storage allowance differ; Paid minimum $5/account/month, DO per-product request/duration/SQL rates separate. Existing runtime MemberActivityStore, KV, Workers/Pages, D1 and R2 may already use account quotas. Current Cloudflare rate and guard docs verified Dec 28; account spending limits NOT invoice cap (storage/subscription excluded, account-wide shutdown risk) and no alerts or spending settings changed.
- **Local verified benchmark** from #781 evidence run: 30k synthetic two-effect events 11,530,240 bytes, ~384 incremental/event; 1k/day 90d ~32.9 MiB; 291 systems/12 captures/day synthetic repeated 1,634,304 bytes/day (140.3 MiB/90d), all changed 5,353,472 bytes/day (459.5 MiB/90d; 512 MiB in ~100d). These are scenario measurements not live usage, a hard upper bound or a working rolling retention policy. Existing 3×480 ingest/drain grants/day each = 2,880 total grants/day, up to 34,560 input envelopes/day at 24/wave; not unique events, SQL row counts or global request limit. Free 100k writes/day and existing quotas may be the limiting factors. Proposed manual early warning 70/85%, pause at 95% or early based on trend, explicit archive proof/retention before cap. No actual account plan, usage, backup expense or headroom yet verified; private dashboard requires sign-in. Keep account data/secrets out of tracked docs. No provisioning/upgrades/activation/capture/dispatch/compaction/new spend authorized. Exact new PR/check receipts to be verified.

**Upcoming tasks (supersedes earlier list):**
1. Sol Extra High: complete private read-only Cloudflare Account → Billing Subscriptions/Billable Usage/Spend Management and current resource/DO analytics (owner sign-in or redacted screenshots). Actual plan, existing usage, peak UTC-day/month-cycle, SQL/DO/Workers/KV, D1/R2/backup and alerts; unknown ≠ zero. Only after read-only assessment request explicit scoped approval for a small isolated synthetic remote rehearsal, implement reduced caps first, record provider metrics/bookmarks/export and independent restore; no account changes before approval. Proposed small envelope in doc is not authorization. No manual account-wide limit that disrupts production without informed owner approval.
2. Sol Extra High: separate approval for 1-member limited live Scout candidate receipt, durable cursor/recovery, CAPI/reconciled sources, roster/alias identity, independent archive and correction/floor proof, measured volume/cost/coverage before scale. No deletion/compaction or capture/reporting switches without explicit scope/owner decision.
3. Sol Extra High: learning and holdout replay with adequate real evidence, then owner controlled ranking/manual overrides; separate approval for automatic Daily Orders. Sol High: normal authenticated dashboard and desktop Scout/HUD gameplay acceptance separately.

### Dec 28 — historical and activity intelligence workspace

- **Prior verified:** [PR #780](https://github.com/CMDRWolf258/mongrels-squadron/pull/780), tested head `ba38dd364da40f50d3789cbd86b9ada1a17c63ad`, squash `637a6fe9ab1bce014b882061d79bd7e9c29ad074` identical to main when this continuation began. Evidence [52289171023](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52289171023), PR site [52289170978](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52289170978), main smoke [52289504365](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52289504365) passed; PR receipt comment #8149398800. Enrolled private pilot is qualified locally, not deployed or approved live.
- **Continuation candidate** `bgs-historical-intelligence-dashboard`: [operator instructions](docs/bgs-historical-intelligence-dashboard.md). Owner-only Systems → Historical Intelligence, real existing sampled repository archive (269 systems, 11 preserved refreshes, Sep 19–Nov 27, 2026); exact system selection and actual retained-date filtering, 0–100% dots, sample delta only with two endpoints, preserved raw provider times/commits. Default 10-16: ten retained samples, 64.98% to 64.93% (not continuous/live/tick proof). Separate imported outcome investigations (strict observation vs retrieval vs same materialized report), all faction differences, typed work/source/status, held query list, cohort-wide uncertainty, optional redacted reporting status and measured local pages versus candidate limits. No join of archive by name to activity. Unknown versus zero explicit; no causal/learning claim. No new production routes, data sources, jobs, database, uploads, collection, billing, or order changes. File import session-memory only, clears on access loss or explicit clear; max 2 MiB / 12 comparison requests. Local exporter over closed native DBs, exact digest-checked comparisons, optional sanitized snapshot, no member identifiers or raw events. Digests detect corruption not source authentication.
- Candidate caps unchanged: 512 MiB history, 128 MiB activity, 13 MiB reporting within 16 MiB allowance = 653 MiB reserved plan, 3 MiB unreserved reporting allowance. Actual account/persistence/backup/operations costs not measured. Native test using actual outcome/ledger builders passed (explicitly synthetic 8 INF pips, +1.4 pp; timing, hold, redaction, unknown versus zero, mutation/format/size rejection). Syntax checks passed. Local Chromium launcher exists but executable missing; visual/authenticated browser acceptance not complete. Exact new PR/check/main receipts must be verified on GitHub; do not claim live deployment without independent receipt.

**Upcoming tasks (supersedes earlier list):**
1. Sol Extra High: verify current GitHub PR and main receipts, then obtain authorized read-only account plan/headroom, operations/PITR/backups/storage/alerts. Ask Wolf for explicit scoped approval before any isolated bounded remote archive/activity/reporting rehearsal, frozen seeds/bookmarks, recovery or new expense. No remote provisioning, live capture/collection, activation or dispatch until approved.
2. Sol High: authenticated owner acceptance of Historical Intelligence when site available; inspect desktop/mobile, import genuine independently verified operator evidence only when available, and fix actual feedback. No user gameplay required for offline development.
3. Sol Extra High: qualify direct desktop Scout candidate receipt and durable client journal cursor/repair (lossless address/UTC limitations), authorized CAPI/reconciled sources, historical roster/alias constraints, independent remote archive/recovery proof, controlled pilot/cutover/rollback; actual source footprint and charges must fit independently verified limits. No retention deletion/compaction without independently verified recovery and explicit approval.
4. Sol Extra High: uncertainty-aware dose/response learning and holdout replay only with sufficient verified evidence, no calibration on retrieval-only boards/unknown coverage; feasible task ranking/reservations and manual overrides, explicit separate owner approval before automatic orders. Separate Sol High normal gameplay acceptance for Scout/HUD.

### Dec 28 — explicitly enrolled private Scout reporting pilot

- **Prior verified:** [PR #779](https://github.com/CMDRWolf258/mongrels-squadron/pull/779), exact head `96d01a407f3492c8de898cf707019f85fb291150`, squash `d32258b8c37e01ddeddb1febaabe6d1f1b5cc82b` identical to main before this change; all ten files byte-equivalent, [evidence 52286623147](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52286623147), [PR site 52286623166](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52286623166), [main smoke 52286888266](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52286888266) passed. Native compact activity recovery and actual local source page/restart qualified; no remote restoration.
- **Continuation candidate** `bgs-enrolled-scout-reporting-pilot`, verified base above. See [pilot design and operator limitations](docs/bgs-enrolled-reporting-pilot.md). Actual existing Scout token auth and normalizer used in a new private isolated candidate worker; token registry read-only; explicit admin reserved exact owner/token + independently trusted seed digest and receipt; one fixed coordinator, 3 lifetime fixed source slot names, no reuse or arbitrary creation. Pause/resume explicit; separate admin/internal/projection secrets, source HMAC pinned; no client-supplied owner/destination/ack. Private entry point has no public routes/config; no active source/Scout/API/reward/order changes. No remote provisioning or expense authorized.
- **Budget:** 4 MiB SQLite pages per source including ordinary retained state and compact queue, 1 MiB directory, max 13 MiB reserved pages fitting the existing 16 MiB reporting allowance **instead of** running separate prototype outbox alongside. Existing 1 MiB logical queue/16 chunks and 512/128 MiB historical/ledger caps unchanged. Pilot grants at most 120/hour and 480/day for each of ingest and manual drain per owner, durable lease, no auto dispatch/timers. These are local page/grant bounds, not account bill limits or actual usage. Real source SQLite transaction cap qualification in CI; remote PITR/WAL/export/account costs unverified.
- **Coverage:** strict raw explicit UTC event clock and exact positive mission target tuple through actual normalizer; reject unknown/naive/future/sub-ms-loss/unsafe-address/inferred/conflicting/restricted recipients and silently truncated waves; candidate holds unsafe uint64 rather than rounding through the existing converter. Source receipt hash/receiver UTC and raw event clock extrema; accepted ordinary+queue commit is distinct from validated destination ack. Durable per-owner status for source reservation/active/paused, pending/acked high-water/hash/database page size, last contact/confirm/event/drain/delivery, bounded quotas, sticky gap/holds and interrupted attempts. In-flight expiry fences stale response but cannot prove previous request did not commit. Normalized response counts are not unique work; ledger dedupes. No durable client journal cursor, historical roster or external activity coverage yet; drained is NOT comprehensive activity, no causal learning/tick or orders. Real CAPI/other trusted source adapter and credential rotation/cutover remain gates. Native qualification and prior bridge/archive/outcome regressions passed. Exact new CI and merge receipts must be checked from GitHub.
 
**Upcoming tasks (supersedes earlier list):**
1. Verify exact pilot PR/local actual DO checks and main smoke. Sol Extra High: verify account plan/headroom/operations/PITR/backup/storage and alert limits from authorized read-only account information; obtain Wolf's explicit scoped approval for isolated bounded remote archive/activity/reporting rehearsal, independently sourced frozen seeds/bookmarks and recovery. No provisioning, spending, live reporting/capture/dispatch until specifically approved.
2. Sol High: build owner read-only historical/faction influence, actual work, confidence/coverage/gaps and storage dashboard over evidence/preview data; can develop before remote activation. Explicit empty/held states and timestamps; no fabricated data or false observed model.
3. Sol Extra High: qualify direct desktop Scout candidate receipt and durable journal cursor/repair (including existing lossless address/clock limitations), authorized CAPI/other reconciled sources, historical roster/alias constraints, production freeze/cutover/rollback and controlled pilot; actual source footprint must fit/pilot cap revised only explicitly. Separate approval for live activation. Sol Extra High: uncertainty-aware dose/response learning and holdout replay only with adequate evidence; no calibration on retrieval-only boards or unknown coverage.
4. Sol Extra High: independently verified remote archive and monotone late correction/replay-floor/rollup proof; no deletion/compaction without recovery proof and explicit owner retention authority. Feasible task ranking/reservations, manual overrides, separate owner approval before automatic orders. Desktop normal gameplay acceptance separate Sol High.
 
### Dec 28 — activity recovery and historical outcome investigation

- **Continuation candidate** on `bgs-activity-archive-outcome-investigation` from verified main `36583baaf472614c1835edc73330bc0ff3600e37`; prior #777 main smoke 52284581897 and #778 documentation main smoke 52284762516 passed. See [operator design and limitations](docs/bgs-activity-archive-and-outcomes.md). Exact new PR/merge and check receipts must be read from GitHub; this entry does not assert successful merge or cloud deployment.
- **Native activity recovery:** independent trusted source checkpoint (opaque owner roster/latest sequence and batch hash, counts, chained logical page hashes including mutable old rows). Private local DO source checkpoint/page only. Source must be quiesced/consistent; before/after monotone checkpoint prevents intervening candidate writes. Independent metadata namespace/object/bookmark/complete required; closed exact-schema SQLite integrity/FK checks; exclusive staged, verified native restoration including dispositions/receipts, never overwrite. Test restored 43 rows, preserved tombstone/dispute and latest retry, rejected tamper at unchanged receipt/count and source changes, incomplete manifest and existing target. New CI includes actual local DO private page/checkpoint restart test; native recovery only, no isolated remote DO restore/import/activation. No automatic backups/deletion/compaction, new billing, namespace or production reporting.
- **First outcome investigation:** compare two recorded receipts for exact system ID/address/name and matching endpoint faction roster, within 48 hours. Fully qualified observation-clock window or explicitly weaker retrieval-window, distinct repeated materialized report; current clock/identity/generation disputes block. Join exact-label historical endpoint factions with compact reported activity within (start,end], full UTC microseconds; separate typed amounts/source grade, exclude held/disputed/alias/retracted/unassigned evidence from credited totals, no names/IDs of members. Synthetic test +1.4 influence points and 8 mission INF pips, not causation; no materialized change ≠ no actual activity, endpoint names ≠ historical roster proof, opposition and coverage unknown; no tick confirmation, calibration, learning or orders. Native regression activity ledger/30,000 events/291-system volume and retention preview passed; CI exact head pending at authoring.
- All current candidate limits unchanged: 512 MiB history, 128 MiB activity, separate 16 MiB prototype outbox, 1 MiB logical pending payload per source owner (not a physical or aggregate account budget). Private cold backup approximately one closed compact SQLite file, native recovery transient second copy. No new cloud allocation, automatic retention, or expense authorized; real operation/storage/account budget awaits verification.

**Upcoming tasks (supersedes previous list; no new speculative audits):**
1. Verify exact candidate PR checks/merge and main smoke. Sol Extra High: finish explicitly enrolled authenticated source integration, physical aggregate storage/operation guard, delivery/backpressure/status/gap handling and direct Scout observation/ack coverage/clock, historical roster/aliases. All changes remain dormant.
2. Sol Extra High: verify actual account headroom and operation/storage/backup costs and alerts; request explicit scoped approval for isolated bounded *remote* history/activity snapshot/bookmark, export and recovery rehearsal; native recovery cannot substitute for real remote verification. Separate owner approval for any production capture/dispatch/activation or expenditure.
3. Sol High: build usable owner BGS system-history, actual-work, confidence and storage dashboard over read-only investigation results; owner selects real systems/intervals, no fabricated data. Sol Extra High for uncertainty-aware outcome/dose learning and holdout replay when sufficient source evidence exists; do not calibrate from retrieval-only boards or unknown squad/other activity.
4. Sol Extra High: independently verified archive/rollup and correction/replay-floor authority; no compaction/deletion without verified recovery and explicit retention approval. Feasible task ranking/reservations, controlled pilot, manual overrides and explicit owner approval before automatic orders. Desktop real gameplay acceptance separate, Sol High.

### Dec 28 — atomic source reporting bridge and 90-day retention preview

- **Merged and qualified:** [PR #777](https://github.com/CMDRWolf258/mongrels-squadron/pull/777), exact tested head `0b2949ce5e7a7992598ced0376b2df64898fca8d`, squash `57c7b2b0e765bddee4480bbee9678e7a8db751d1`; all 12 modified/new files verified byte-equivalent. [Evidence incl. local SQLite DO bridge and 90-day preview 52284401236](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52284401236), [transactional activity 52284401226](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52284401226), [private bundle validation 52284401302](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52284401302), and [PR site smoke 52284401191](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52284401191) all passed. Local actual DO test: source/normal parity, 1,050 durable before 1,000 retained, inter-namespace delivery and restart, 1,052 after concurrent merges, real capacity hold, no public/ack route. Read-only preview preserved disputed/rejected/unassigned/retracted and exact typed totals. [Main smoke 52284581897](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52284581897) started; inspect final result. Private Worker validation without Cloudflare credentials; no cloud provisioning, capture or activation.
- Prior #775 all four PR checks passed, #776 documentation-only main `567ddb85417951228b4afebc03666ca67723b0ea` [main smoke 52281825675](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52281825675) passed (earlier 52281698872 superseded). Existing history/ledger candidate budget unchanged: 512 MiB capture, 128 MiB ledger, 16 MiB separate prototype outbox, no new finance/provisioning/capture.
- New [source bridge and retention preview](docs/bgs-source-bridge-and-retention-preview.md): private dormant candidate uses the actual existing activity chunk-storage helpers and accepted reconciliation. Atomically stage compact queue and ordinary source state (exact seed of old retained snapshot and ordinary state/result preserved); 1,205 pre-retention vs 1,000 ordinary test passed. Chunk at 300 rows / 256 KiB, at most 16 chunks and 1 MiB **logical pending payload per named owner**. Exact latest request retry doesn't restage an already committed wave; destination event-level dedupe remains. Independently sequenced private binding delivery outside source transaction, exact receipt and totals, lost ack leaves durable head, malformed ack/failed write/queue full hold without accepting partial source state. Named object scope from ctx.id.name, HMAC owner and stable secret, no body-supplied scope/destination/ack; no dispatch alarms/public route/production config. Native tests, actual local DO qualification and normal PR tests passed. Candidate per-source bound is not an aggregate physical account budget; actual enrollment/aggregate guard, authorization and delivery scheduling/backpressure diagnostics remain before live integration. Source-grade evidence is not direct Scout observation/identity or proof of coverage. Normal active worker still follows existing behavior.
- Read-only 90-day preview over native SQLite inputs: max seven-day UTC windows; activity event-day typed integer totals/unknown/unassigned, disputed/retracted/alias states and source quality, cohort-private no raw member/event IDs; BGS retrieval receipt-day ranges, first/last reported influence/state and explicit repeated/rejected and later-disputed board evidence, live/archive separation, no tick or calibration claim. Proposed replay floor contiguous; old/undated late corrections go to archive review, not re-count or silent discard. Native tests prove deterministic preview, large integer sums and both inputs query-only unchanged. **No deletion, summary durable persistence, verified activity export/restore or replay-floor enforcement yet.** No claimed live storage savings. Preview is not a qualification to delete exact reports/receipts; independently verified archived data + explicit owner retention/compaction approval required. No new namespace/billing/capture or order/reward changes.

**Upcoming checkpoints (supersedes earlier list):**
1. **Complete:** exact PR local DO restart, private binding receipt, concurrent merge and capacity hold, archive/retention and ordinary site regression tests. Inspect linked post-merge smoke; no production activation.
2. Sol Extra High: finish bounded authenticated reporting adapter/candidate enrollment and account-wide physical budget; safe dispatch/ack retry, status/backpressure and explicit gap handling, direct Scout observation/receipt clock, source coverage/historical roster and alias constraints. Implement verified **activity** export/restore and daily compaction/archive dry-run/replay-floor/correction authority; no deletion without export/recovery and explicit approval.
3. Sol Extra High: establish actual account headroom, operation/compute/read/write/storage/backup costs and alerts. Obtain explicit approval for isolated bounded remote BGS/activity namespace rehearsal; verify independent cold export/restore and receipts; separate approval for live capture/source activation. No production changes or new expenses authorized.
4. Sol Extra High: retrieval-window comparisons and uncertainty-aware outcome/dose learning/holdout replay; do not assume tick/coverage from repeated retrievals. Sol High: owner territory/system history, actual work, confidence and storage dashboard.
5. Sol Extra High: feasible task ranking/reservations, controlled pilot/manual overrides and owner approval before automation. Desktop normal live acceptance separate, Sol High; no broad audit repetition.

### Dec 28 — bounded historical storage and durable activity candidate

- **Candidate merged and qualified:** [PR #775](https://github.com/CMDRWolf258/mongrels-squadron/pull/775), exact tested head `ee1c1b1d589e0f8741b4afc474df70f58d4a2d1c`, squash `e0fc59f216262680a47dda15cc1ad7ffb81efb8e`; all 11 modified/new files verified byte-equivalent. [Evidence/runtime/volume 52281515851](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52281515851), [transactional activity 52281515823](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52281515823), [private bundle validation 52281515825](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52281515825) and [PR site smoke 52281515831](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52281515831) all passed. CI logs independently confirm 30,000 events / 11,530,240 bytes and 291-system modeled changed/repeated history at ~483/147 MB per 90 days, plus genuine local DO outbox/ledger restart and exact retry/confirmation. [Main smoke 52281698872](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52281698872) started; check final result. No cloud credentials for private bundle validation; no remote rehearsal/capture/provisioning/spend.
Owner is concerned about potentially expensive storage. See [storage budget and candidate](docs/bgs-intelligence-storage-budget.md): preserve decision-relevant compact records, avoid raw journal copies, use a rolling detailed-history target with older archive and daily summaries only after verified retention/rollup approval; no auto-deletion yet. Native benchmark (synthetic, not live account usage): 30,000 two-effect events / 30 modeled owners = 11,530,240 bytes (~384 incremental bytes/event); 1,000 events/day across squad modeled 90-day ~34.5 MB. 291 four-faction boards × 12 retrievals/day: all changed ~483–484 MB / 90 modeled days, initially identical then repeated ~147 MB (first-day growth extrapolated, conservative). Not actual squad size, rate, upper bounds or pricing guarantee. Cloudflare published free 5 GB account allowance and paid 5 GB-month included then $0.20/GB-month; operations, compute and existing account usage separate. Actual plan/headroom unverified.
- **Candidate guards:** historical capture now defaults to 512 MiB (2 GiB remains export/recovery technical ceiling); cohort-wide compact activity candidate 128 MiB; isolated candidate outbox 16 MiB. Sum ~0.688 decimal GB, nominal ~$0.14/month of storage-only at paid excess rate if held all month above included usage, before rounding/other dimensions. These are per-store limits, not total account billing controls or current allocation. Capacity fails closed and preserves committed receipts; no account changes or production activation.
- **Dormant actual-work ledger and outbox:** compact delta before the ordinary 1,000-event cut, opaque owner/event and sale proof keys, one row per event, last contiguous sequenced receipt, exact lost-ack retry, source-grade priority, same-grade disagreement review, terminal retractions, cross-retention 1:1 localized trade suppression or ambiguity hold, distinct ordinals, bounded history queries and writes. Native tests passed, including separate DB restart, 1,005 before retention, malformed content, source and destination budget rollback and 30,000-event volume. Candidate namespace not deployed. No changes to active Daily Orders/reward behavior, no raw journal copy, no confirmed tick/effect. Source outbox **not yet atomically attached to actual member activity transaction**, and 90-day target is not implemented auto-retention: recent first arrivals only and cap hold; older retained evidence remains until approved compaction. No blanket guarantee of historical identity or coverage.
- Prior PR #773 main smoke 52278332773 and context-only #774 main smoke 52278551272 passed. New candidate's exact PR/local DO and website checks passed; see receipt above.

**Upcoming ordered checkpoints — supersedes earlier list:**
1. **Complete:** exact PR including actual local DO source-outbox/ledger durable restart, local archive/recovery, and site/transactional tests. Verify linked main smoke final result; no live activation.
2. Sol Extra High: real source transaction/outbox bridge **offline first**: atomic seed/delta + source state before rolling cut, chunk oversized accepted input, per-owner/total budgets, fail-closed delivery/backpressure, independent receipt and authorization. Direct Scout observation time/source coverage; historical roster and alias limitations. Dry-run 90-day archive + compact older per-day summaries, monotone replay floor and late-correction review; explicitly preserve unknown/disputed/unassigned and private scope.
3. Sol Extra High: verify actual account limits/headroom and costs for storage, read/write/compute/request and recovery; obtain explicit owner approval for bounded isolated remote archive + activity rehearsal and verify cold export/reconstruction, billing/alerts. Separate approval to activate capture/production writes. No new namespace, production write or billing change authorized at this checkpoint.
4. Sol Extra High: retrieval-window comparisons, robust uncertainty-aware outcome/dose learning and holdout replay; no false tick precision, no universal coefficient. Sol High: owner dashboard for territory/system trends, actual work by type, uncertainty and storage health.
5. Sol Extra High: feasible task ranking, shared transactional reservations and owner-controlled pilot before automation. Separate Sol High ordinary gameplay acceptance of Scout/HUD/Rhino; no repeated broad audit.

### Dec 28 — historical recovery and actual-work intelligence foundations

- **Merged and locally qualified:** [PR #773](https://github.com/CMDRWolf258/mongrels-squadron/pull/773), exact tested head `f2b4624c32829cbe403398b0f8243fc184e6db09`, squash `44ee25ebf0faaebc12fc260eb7a5d03bc988cfd3`, all 11 changed files verified byte-equivalent. [BGS evidence storage and local DO recovery 52278151872](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52278151872), [transactional activity 52278152019](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52278152019), [private Worker validation 52278151892](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52278151892), [PR site smoke 52278151881](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52278151881) all passed. Local DO restoration successfully resumed after restart and matched native receipt/history; public routes denied, capture endpoint absent. [Main smoke 52278332773](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52278332773) started after merge; check its final result. No isolated remote rehearsal or active capture. No need to redo local qualification unless relevant code changes.
- Added the offline export verifier and separate logical recovery candidate, with original receipt sequence, evidence grades and dispute history retained. Native qualification passed: wrong/stale high-water, incomplete export, hash/semantic tampering, interrupted restore, exact batch retry, non-overwrite, equality of all five evidence tables and history/receipts. Checked-in 269-system archive restored with zero admitted observations. Local Durable Object restart/restore and PR CI passed. No real remote export/recovery, private namespace or capture activated.
- Added a dormant actual-work projection at the accepted reconciliation boundary before 1,000-event rolling retention. Native tests verify Scout/Frontier duplicate reconciliation, source confidence, 1,005 projected vs 1,000 retained, exact-address/current-roster matching, owner-scoped event keys, typed pips/credits, excluded/unassigned/review work, retractions, ordinary state/result parity. Not a durable ledger, verified historic roster, or live ingestion; cross-retention aliases and durable retry/correction are next. No new reward or Daily Order logic or writes.
- See [historical and activity foundations](docs/bgs-history-activity-foundations.md) for limitations, operator CLI and rehearsal plan. Stay on **Sol Extra High** for the durable ledger, interval learning and storage qualification. Sol High for the owner-facing historical dashboard once foundations are ready.

**Current upcoming checkpoints (supersedes the earlier list):**
1. **Complete:** candidate CI and merged-tree receipt; local DO restoration across restart passed. Verify final linked main smoke result before further relevant changes. No production activation. 
2. Sol Extra High: durable actual-work ledger/outbox and cross-retention alias/retraction authority, source coverage/direct Scout observations, bounded private retention. Work offline while remote gate pending; do not count unassigned work or conflate with rewards.
3. Sol Extra High: establish bounded private remote archive export/reconstruction rehearsal plan, account/usage/90-day cap, credential and independent receipt checks. Ask owner for explicit rehearsal/provisioning approval before action; separate approval before capture start. No production writes or billing changes authorized.
4. Sol Extra High: retrieval-window outcome comparisons, robust uncertainty-aware priors/forecast learning, holdout replay, no false tick precision or universal coefficient.
5. Sol High: owner historical intelligence surface (territory/system trends, actual work by type, uncertainty); Sol Extra High: ranked feasible allocation, shared transactional reservations and owner-controlled pilot before automation.
6. Sol High: separate ordinary-game acceptance of Scout/HUD and Rhino sharing. Do not reopen unrelated completed audit.

### Dec 28 — confirmed pragmatic assessment release and independent identity candidate

- [PR #769](https://github.com/CMDRWolf258/mongrels-squadron/pull/769) head `ddf98f5bcb03c7b30bf3c875f4828e5e720b1751`; [PR site smoke 52239195905](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52239195905) and [Chromium 52239195864](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52239195864) passed, merged `0f3b0ad0546e24689a5c271652b9c05441c892a7`. Initial main refresh failed before jobs (job-level runner context). [#770](https://github.com/CMDRWolf258/mongrels-squadron/pull/770) corrected only the workflow's temporary capability path via RUNNER_TEMP/GITHUB_ENV, merged `ee9329e2ac95ac48ef05a1daab039a0a24a2ed32`; PR and main smoke passed.
- [Verified live refresh 52239975319](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52239975319): existing authorized schema discovery showed `totalCount`, `pageInfo.hasNextPage`, `system.id`, `system.name`, `system.systemAddress` supported, `system.factionsObservedAt` absent. Connection-only query returned 291/291 boards, zero errors, 291 schema-partial; validated, published and independently read back both public KV URLs, presence `2026-12-28T06:31:12Z`, boards `2026-12-28T06:33:47Z`. 291 retrievals are NOT 291 actual game observations or qualified recommendations. Both evidence opt-in steps skipped. No signed-in owner interface check; no automated orders or rewards changed.
- **Independent identity lane — qualified and merged.** [PR #771](https://github.com/CMDRWolf258/mongrels-squadron/pull/771), exact tested head `b2ea22d0fef2af74097bd773650103e2bbf431b3`, squash `e3a1eb141afd4a1bc44dd57b2ff1f04a9df19fbd`; all ten changed files verified byte-equivalent. [PR smoke 52242624543](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52242624543), [evidence runtime 52242624568](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52242624568), and [main smoke 52242781953](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52242781953) passed. [Live refresh 52242780013](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52242780013) passed in identity mode: 291/291 complete retrieved boards, **291 unique exact same-query reported addresses, 0 duplicate claims, 0 unavailable, 0 refresh errors**, 291 observation-clock-unqualified (zero provider observations admitted). Published and both live KV URLs independently read back; presence generation `2026-12-28T06:51:11Z`, board generation `2026-12-28T06:53:44Z`. Both evidence opt-in steps skipped. Not an independently corroborated Scout identity or actual game timestamp/tick; no owner-authenticated workload count. No new capture, orders, rewards, deployment or billing authorization. Next archive verifier/logical recovery and B3 actual-work projection; preserve explicit remote rehearsal/activation gates.

- **Independent same-query address/coverage lane details.** See [identity + archive readiness](docs/bgs-identity-and-archive-readiness.md). Use provider-declared identity fields and complete connection without the unavailable clock; retain exact text address in a versioned identity proof *separate* from strict observation metadata. Duplicate or malformed identity holds; no name-derived Frontier join, no promotion of legacy report to observation/tick/calibration, no workload-cap increase. Locally verified 21 Python tests, native SQLite replay/backup, 54 reference parity fixtures, 269 strict and 291 estimated deterministic aggregates, 43-system real owner route read/no-write including mixed identity collisions. Exact PR and main qualification recorded above; the owner-authenticated recommendation count is not measured here.
- **Archive recovery scope:** Cloudflare's Dec 22 export release can export SQLite without waking the DO or changing it; cold storage can lag committed writes and may produce an incomplete export. It explicitly does NOT support file import/restore. Existing local VACUUM INTO is not a remote recovery rehearsal. Use a validated, versioned logical reconstruction into a separate recovery-only namespace (not a replay of reports as newly live or an import endpoint on the production Worker); retain original receipt sequence/status and dispute evidence. Review actual account plan/headroom, isolate credentials and authorize bounded remote rehearsal before provisioning; separate explicit owner approval for real capture and 90-day budget. No production evidence capture/scheduler/namespace activation in this candidate.

**Upcoming tasks — ordered completion checkpoints:**
1. **Complete:** candidate CI and live refresh verified; see exact receipt above. Owner may independently check Strategic Assessment on iPad; signed-in recommendation count is unverified. Sol Extra High for source evidence, Sol High for UI.
2. Build the export receipt/hash/integrity and isolated logical reconstruction tooling; qualify against local SQLite and actual local DO runtime; perform a scoped real remote export/recovery rehearsal and check account quota, measured usage and proposed 90-day cap. Obtain explicit owner approval for scoped provisioning/rehearsal and later capture start; no production write or billing change without that approval. Sol Extra High.
3. **B3 actual work attribution** (can develop/test offline while remote gate pending): project accepted Scout/CAPI events before activity truncation, dedupe journal vs confirmation identities, distinguish actual work from reward matching, exact system/faction joins and unassigned/conflicted categories; no raw journals/tokens or payout changes. Use separate activity types/units and bounded retention. Sol Extra High.
4. **B3 retrieval-window outcomes and interval learning:** same-system snapshots plus uncertain windows; no-change, absent observations and opposition remain explicit unknowns. Robust priors/forecasts and out-of-sample replay; no false tick precision or universal coefficient. System-total reservations, idempotency, manual overrides and cooldown before automated work. Sol Extra High.
5. **B4 owner historical intelligence** with quality labels, outcome/dose and uncertainty, then Stage C ranked feasible allocation, Stage D shared transactional authority, Stage E owner-scoped pilot and Stage F expansion. Sol High for UI, Sol Extra High for architecture/release gates; targeted Codex Astra independent review only when justified.
6. Separately pending ordinary-game desktop acceptance for Scout 393/HUD 282 (especially independent squadron confirmation of newly shared Rhino deposits without boarding ship); defer clock-sync investigation unless requested. Do not reopen completed cockpit/performance audit. Sol High for live acceptance.

### Dec 28 — practical decisions under uncertainty

Owner direction: timely good-enough decisions, educated guesses, estimation and extrapolation are welcome when game data is limited; explicit confidence/assumptions, reversible bounded action and learning from new measurements are required. See [pragmatic estimation Stage B2](docs/bgs-pragmatic-estimation-stage-b2.md). Strategic Assessment v2 separates qualified reference workload from Estimated and recon/monitor decisions. For a coherent recently fetched Vault materialized board with missing strict metadata, recommend at most 20% of saved routine baseline (cap 5 INF mission reward pips total per system once); if revision age is old/unknown-as-observation, condition on a current in-game board check and at most 10% (cap 2), subject to all stated other gates. These are provisional workload caps, not predicted influence percentages, and both require confirmation of current board and work already done. Keep actual observation/tick unknown. Owner policy, conflict, identity, parity and floor protections remain. No Daily Orders, rewards or persistent writes. Archive-only replay: 26 recent-revision, 242 older conditional source candidates and 1 bad sum out of 269; not live policy-qualified counts. Same-job existing presence introspection selects exact available board metadata, no extra provider request; connection-only evidence can prove coverage but not actual observation time. Next scope and validate remote archive export/restore/budget for weaker marked reports as well as strict reports before explicit activation approval; don't wait for unavailable perfect data before capturing useful lower-grade materialized reports. Then actual-work attribution, forecast outcome/uncertainty tracking, robust calibration and system-total reservation/idempotency with owner overrides. Stay Sol Extra High for evidence/learning architecture; Sol High for routine touchscreen UI. Earlier strict-only collection language below is superseded by this graded approach, not by relaxing provenance or activation safety.


**Live Stage B2 result (Dec 27 CT):** [Refresh 52234317846](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52234317846) completed successfully, both public KV URLs verified (presence `2026-12-28T05:47:52Z`, boards `2026-12-28T05:50:23Z`); 291 active systems, metadata mode `legacy`, coverage `schema-unavailable: 291` (zero qualified external boards), one schema-specific fallback. No evidence capture/namespace writes; both opt-in steps skipped. Deployed Vault API does not expose at least one requested added field, though upstream source defines related columns; logs intentionally did not identify which field. Next use the existing authorized presence GraphQL introspection, shared within the same refresh, to map the precise supported types/fields and contract, identify only necessary safe metadata, avoid repetitive known-unsupported probes and preserve current publication. If the deployed API cannot provide explicit observation/address, keep that evidence held and pursue qualified direct Scout/alternate authorized observation path; do not invent clocks or IDs. No remote backup/restore/activation until actual evidence path qualifies. Stay on Sol Extra High. Controller hardening [#768](https://github.com/CMDRWolf258/mongrels-squadron/pull/768) qualified head `0827ee2f8f1529708a3c789136847a93f9fb0545`, synthetic `b847fd9b1dce41ccdfe2a0cdb291e8597c21593e`, merged `5bcc9a567553bb630a3d6d2e4e85fa89c7daafb7`, exact tree `6bc6d7acc7007694e77adb0fb387fd71ebe742df`, [PR smoke 52234562937](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52234562937) passed. External generic systemReportedAt is explicitly not a controller observation, advisory review only. No manual policy, reward, or activity changes.

- **BGS Automation Stage B2 — source contract and opt-in ingestion merged; live provider validation and scoped activation still pending.** [#767](https://github.com/CMDRWolf258/mongrels-squadron/pull/767), exact head `9cfe8e07f75db4d0433c5d7a4efcc51434a05659`, synthetic `be36403e581f56e6ad3fe2e3a4e2441f887fe307`, merge `d99aaa2e791e466fc3423556164160beb4aaf683`, identical tree `83be474ab16def322fc40dfb9c588cd679d00efc`. PR [evidence 52233954950](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52233954950), [smoke 52233954942](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52233954942), [Chromium 52233954928](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52233954928), and [main smoke 52234317844](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52234317844) passed; first attempt failed obsolete v1 assessment asset assertion, corrected and requalified exact tree. [Normal provider refresh 52234317846](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52234317846) started; inspect final log/coverage.  Controller qualification hardening: the existing presence producer selects generic updated/timestamp/date as systemReportedAt, so even a zoned value is provenance only, not a verified controller observation. External controller remains a reported claim, requires review (direct Scout controller evidence remains supported); same-time external controller disagreement cannot be judged until dedicated clock qualification. Native controls unchanged.  [Stage B2 contract, tests, gates](docs/bgs-evidence-stage-b2.md). Same existing board refresh query adds exact system address, explicit actual provider observation time and connection completeness with one schema-specific fallback; proof only if all identities, metadata and rows agree. Strategic Assessment no longer mistakes external revision times for observations, blocks unqualified or newer-other-source cases; native labels external revision age without changing manual policy/queue. Dormant authenticated current-pair evidence capture adapter and independently opted-in scheduler steps; no new provider polling, KV writes by adapter, namespace provision, production capture, approved budget, owner approval or automatic orders. Native local SQLite backup/restore and unit/strategic tests passed; check exact GitHub CI and normal Refresh BGS data workflow receipts for real coverage, then verify scoped account/backup restore and obtain owner activation approval. Remain on Sol Extra High for B2 live qualification and B3 attribution/interval; Sol High for B4 interface. No presumed tick/calibration evidence. See existing B1 record below for prior exact receipts.

- **BGS Automation Stage B1 — isolated evidence journal and provider clock contract (#766) — exact-tree qualified and merged, deliberately dormant.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/766); base `29eff82061d2948b870a9065fa6fd5891274d589`, qualified head `dba80c928c4775cbac859a0af68da1b2adcbeec2`, synthetic merge `439a615fa638494a9d2fde004279138273a9a4f6`, squash `bbc00c2cff4de742de4eeb24518e78d15371eae5`, identical tree `ef7fae35619ceab2dcbbdc8215450a1b7838b256`. [Evidence runtime 52227917051](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52227917051), [PR site smoke 52227917074](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52227917074), [main smoke 52228033004](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52228033004) passed. [Stage B1 source audit, candidate and delivery gates](docs/bgs-evidence-stage-b1.md). **Critical source correction:** pinned Vault schema/worker `e01e74bc250217102f438cf0da72390d523795d3` shows faction updatedAt changes on materialized revisions, not every observation; timezone-less revision columns differ from timezone-bearing system factionsObservedAt (last applied EDDN message). Anti-revert filtering may suppress revisions, so even factionsObservedAt is not a confirmed tick/raw snapshot. Current producer does not retrieve explicit factionsObservedAt or game SystemAddress in the same complete board query. Native normalizeSourceTime appends Z to naive values; existing Stage A data labels are advisory, not qualified evidence or publication authority. Do not generalize the legacy time assumption. Pinned November fallback audit 269 systems, 1,097 faction rows, all revision clocks without explicit timezone, 269 distinct provider UUIDs, 268 valid sums. Isolated new SQLite-backed DO candidate `workers/bgs-evidence`, no public endpoint/binding/provisioning/deployment, use same existing future authenticated publisher path only after qualification. Atomic captures, compact immutable report/receipt records, projection digest/idempotent retry, exact provider UUID + Frontier uint64 decimal text (never infer from names), explicit provenance, structural/clock/address/coverage holds, archive raw revision-only evidence, late/generation/source-clock/identity disputes, dynamic read-time revocation, bounded keyset pagination, 2 GiB fail-closed capacity guard; descriptive difference only, tickConfirmed/calibrationEligible always false. Legacy archive replay 268 stored/held, 1 rejected, zero admitted, 458,752 local SQLite bytes; 269 systems × 12 four-faction synthetic captures, 3,228 distinct reports, 5,005,312 bytes (~4.77 MiB/day), CI 441 ms local (not live CPU or account billing). Native SQLite injected partial-failure rollback/identity/time/replay/capacity tests and actual pinned Miniflare SQLite DO concurrent duplicate, conflict, 269-system and restart tests passed. No existing publisher, KV, activity, UI, orders, rewards, policies or Scout/HUD changed. No production account capacity, deployed provider schema, actual live observations/identity, tick/activity evidence, worker provisioning or owner acceptance verified. Next B2 source metadata + safe ingestion and export/rollback contract on Sol Extra High; B3 operational attribution/interval, then B4 owner read-only history.

- **BGS Automation Stage A2 — Strategic Assessment Command workspace (#765) — exact-tree qualification passed, merged and public asset tags verified.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/765); base `abc79156a37a0c8dca3c12bccac1b1fbf3c8614f`, qualified head `7bf23f331679748bd786490a520e7d71e61c2600`, synthetic merge `5e6cbbdb6ac5447801999a97f06c8799e4801544`, squash merge `14e953d3c149b9d9ab6912f70943ee4dd93b71de`, identical tree `bb1c0ff1818eaeef7d0b0735e183be5a13be3ec6`. [PR site smoke 52222303350](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52222303350) and [Chromium 52222303371](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52222303371) passed; [main smoke 52222606267](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52222606267) passed. [Stage A2 interface, qualification and limitations](docs/bgs-strategic-assessment-stage-a2.md). Command → Strategic Assessment (third independent Command subworkspace), explicit compact assessment of total managed footprint, counts and filter/search/priority/order by reported concerns, 12 systems/page, selected-system source/report age/clock/findings/reason inspector, explicit demand-loaded full diagnostic. Full response replaces prior summary atomically **in the display**, not transactionally in storage; never combines snapshots. Optional existing manual system navigation and explicit read of an already-mounted preview; compare kind, faction, amount and optional flags, not evidence equivalence or publication authorization. No new polling, persistence, API, settings/reward/order writes, queue changes, policy activation or Scout/HUD release. Browser fixtures 29 systems, summary/full changed counts, pagination, escaped hostile text, access loss, native refresh, failures, optional manual preview and all 22 panes, zero assessment writes. First attempt hit ambiguous test selector; narrowed to native navigation, application bytes unchanged. Chromium 1440×900, 1180×820, 820×1180, 390×844; visible assessment controls ≥44px, no page horizontal overflow. Final verified ZIP artifact `18020667752` digest `sha256:5078fc6c338179654494291680548734da30f05cbc273f13e520da33ea4f9154`; reviewed desktop/tablet/phone captures (sticky header overlays captured at scroll position, not new fixed overlay); existing Ask the Mongrels launcher remains unchanged. [Live public page](https://mongrels-squadron.pages.dev/wolf-bgs/#strategic-assessment) confirmed new section, assessment CSS/JS v1 and command-deck JS v2, signed-out access gate. Actual saved-policy results, physical iPad/Safari and authenticated owner acceptance remain unverified. Stage A read-only interface delivered, with owner review and later independently qualified shared planner migration still open. Next Stage B evidence design/qualification; Sol Extra High for architecture, Sol High for owner visual feedback.

- **BGS Automation Stage A1 — independent read-only reference evaluator (#764) — exact-tree qualification passed and merged.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/764); base `b0c1bca8fe5d8f746b7eb4961c98d20b3b9d7290`, tested head `75c8e81a3d73c0540e5905b1ad445090226a49d1`, synthetic merge `bc60ee45480c2c3c19d0e06b20371ceb5ec9992f`, squash `d78cbb571d6234f10595015619045b7ea5b51817`, identical tree `40919cac5cf684bf594b6536e3250ca746a2bd9a`. [PR site smoke 52220371912](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52220371912) and [main site smoke 52220510014](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52220510014) passed. [Stage A1 implementation, evidence and boundaries](docs/bgs-strategic-planner-stage-a1.md). Owner-only GET `/api/operations/wolf-bgs-strategic-plan`, compact summary default and `?view=full` diagnostic, strict read-only existing board + saved policy, all discovered presence systems without page/card/draft dependence, five saved-document reads/two source reads each, no scheduler or writes. Pure reference core preserves base preview workloads; 54 structural browser equivalence fixtures (documented Retreat stop-text difference), deterministic 269-system fixture, 43-system real handler test with mock feeds/KV and signed role sessions, fail-closed error/shape checks, same-time conflicting source gate, stale/incomplete/mixed/future/partial/conflict and policy gates. No order writer or reward integration, no UI calls or production owner-session checks. Local replay of checked-in Nov 27 feed with blank config held all 269 stale systems, zero tasks; compact 212,235 vs detailed 550,744 bytes (~61.5% reduction), not measured live performance. Statuses are read-only diagnostic, all `publishable:false`; `atomicRevision:false`, not publication authority. Conflict planner, resource allocation, actual daily outcome, physical iPad and signed-in live validation still pending. Browser remains independent parity oracle until unified adapter migration. Scout 393/HUD 282 unchanged.

- **BGS automation research/master plan — completed design-only checkpoint (Dec 27).** Owner switched to Sol Extra High; wants eventual full automation with manual override. [Evidence and delivery plan](docs/bgs-automation-master-plan-2026-12-27.md) audits exact main `1f313f0459bd8bfce038dc792ceb2d63b366e429`, distinguishes official patch mechanics from community heuristics and unsupported coefficients, checks sparse archive coverage (997 observations/269 systems, median 2, no day-or-shorter consecutive observations), and identifies browser/draft/page-dependent planning, evidence/tick gaps, operational-vs-reward attribution, and owner/scheduler transactional authority prerequisites. Target Observe/Shadow/Review/Auto-approved, scoped, versioned policy and owner kill switch; no autonomous negative/expansion/asset-changing campaign absent explicit scope authorization. No live saved policy or current player activity inspected; no runtime changes, no new settings, no orders or payouts changed, no activation. Stage A next; later storage, calibration/shadow pilot, publication concurrency and owner opt-in are explicit gates, not inferred completion.

- **Website Phase 4 — read-only influence history and strategic target intelligence (#763) — qualified, merged and live asset tags verified.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/763); base `31f96d28358945cf247454ff5be65dc840fdd322`, qualified head `ca777ea40f621c44c1944f963c8476958dc7a785`, synthetic merge `23b5903bfc74c32ac7a2e8f847039e0c690f4d53`, squash merge `24473e16194ca5eacaccfe33450acf64c58fdbec`, identical tree `ec8fb72a2a63aed2a7306bc48ca9fa0d4714fc0a`. Seventh per-system History pane (and Intelligence shortcut) clearly separates active reported observation/source/time/quality, bounded temporary same-source session samples (up to 16 per system / 512 systems, native GET responses only; resets on reload, native save or access loss), and existing 997 archived observations across 269 systems from 11 selected GitHub captures 2026-09-19 through 2026-11-27 UTC. Single samples use compact readout, multi-point plots use full 0–100% scale, sampled percentage-point endpoint differences within each series only; raw historical report timestamps and commit references retained, no timezone assumption for archive reports. No cross-gap trend, inferred tick or causal claim, new retention, API, backend write, scheduler or polling. Reject stale/incomplete/mixed-age, invalid and manual/fallback session samples; source changes reset series; same-time conflicts and older reports prevent comparative claims until strictly newer evidence; repeated retrieval is not a new report. Explicit lazy archive fetch shared by local and existing global archive views, successful cache only, retry after failure. Goal Watch shows configured influence band and trustworthy position/distance in pp; no marker on unverified observations and no fabricated percentage-complete; existing advisory evaluator and configured goals remain authoritative. User's actual rules, save collectors and queue/publish logic untouched. Initial unit/smoke and Chromium passed; visual review found excess one-sample chart height, compacted. Subsequent browser test found a baseline scroll-position measurement race (corrected to document coordinates; application bytes unchanged on final revision). [Final exact-head smoke 52215352023](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52215352023) and [Chromium 52215352025](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52215352025) passed; native synthetic GET refresh, dedupe/conflict, source/quality, retry/cache, exact system lookup, stale objective marker, all seven panes, auth gate, prior native parsed PUT equivalence and two-card behavior verified. [Main smoke 52215599259](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52215599259) passed. Independently downloaded artifact `18018346782` ZIP digest `sha256:ea81620ad264d3e7844331d0f9a1a0bab9a842a8eb660059896ec5680e530e15` matched. History card single-sample compact revision height 1463→1148 (1440 and 1180), 1677→1298 (820 portrait iPad), 1841→1602 (390 phone) px; seven nav targets >=44px, unchanged board document position and no page-level overflow at four viewports. Reviewed actual Chromium desktop, iPad and phone captures. [Live BGS page](https://mongrels-squadron.pages.dev/wolf-bgs/) reload confirmed wolf-bgs.js v33, wolf-command-deck.css v3, history helper v1 and private owner gate; no signed-in production/physical Safari test. Existing Ask the Mongrels launcher can temporarily obscure lower-right content; address in future shared responsive pass. Scout 393/HUD 282 unchanged; no installation necessary.

- **Website Phase 3 — individual BGS tactical system workspace (#762) — qualified, merged, live public version tags verified.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/762); base `23fae3cb1d39f15ca7381f8cff4a7ab856d9d836`, corrected head `f8bd40c4f3290b8e5e139713a13149da8726a900`, synthetic merge `edb6608b75089f01903b85ad5e5a69a0b5a7d539`, squash merge `ff900d2dd5594fe1625aa9b60cbcb7a061e8cdf6`, identical tree `68a0d7b26fbdfa20f3994af5ef3ac3c36fc7951a`. Six per-system workspaces: Intelligence read-only (reported faction influence bars, controller, states/pending/recovering and existing advisory goal/freshness checks), Manual status including screenshot import, Strategy including faction and Economy/Security objectives, Automation/tick/rollover, Conflicts, Order preview/calibration. Tablet/phone manual faction, strategy and slider tables use labeled responsive row cards (same native table/input nodes). System settings save remains shared between Strategy and Automation and appears directly after the base settings controls, not after the separate faction/slider saves. Explicit scopes and reload note; snapshot collector, strategy collector, endpoints, native rules and queue/publish logic unchanged. Switching panes keeps the same form nodes; the current pane is retained on a native reload that reopens that system. The preexisting authoritative reload still replaces unsaved edits (not a new draft-recovery mechanism). Existing lazy two-card cache and Mandalore Lab isolation preserved; no new polling/observer/network or storage for tab navigation. Browser tested all six panes, native modules, seven faction fixture, stale observation, edit/add/remove, unsaved fields, two-card LRU eviction and restoration of exact draft, distinct manual vs settings PUT bodies byte-equivalent as parsed JSON to exact prior renderer for same edits, auth gate and integration routes (all writes intercepted, no real mutations). Initial check caught CSS specificity hiding settings save; fixed. Second run functional checks passed but baseline board geometry was sampled from the hidden Command workspace; fixed comparison to select Systems first, application bytes unchanged on last revision. [Exact-head browser 52210506168](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52210506168) and [site smoke 52210506172](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52210506172) passed; main site smoke [52210734210](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52210734210) passed. Independently downloaded artifact `18015409340` SHA256 `23ce330b9185b314c53518092e672d7c7e053aa1ba0ab25feea6bf9307bfc875`; geometry expanded original → read-only default: 5784→826 (1440×900), 6156→826 (1180×820), 7229→910 (820×1180), 9664→1414 (390×844). All six nav targets >=44px, three editable tables contained (phone slider 1px rounding tolerance), no page-level horizontal overflow; reviewed desktop, tablet and phone previews. Live [BGS page](https://mongrels-squadron.pages.dev/wolf-bgs/) reload confirmed wolf-bgs.js v32, wolf-command-deck.css v2, station script v1 and signed-out owner gate; authenticated production and physical Safari iPad not tested. Existing Ask the Mongrels launcher can still cover the lower-right control temporarily; scroll as needed and address shared launcher in subsequent responsive work. No Scout/HUD change; Scout 393 / HUD 282 unchanged.

- **Website Phase 2 — Admiral's Wolf BGS command deck (#761) — qualified, merged, public deployment verified.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/761); base `21a69447e9358a8eadb7a636cd2b5bc8d1a8c28f`, final head `b466dfbd0d43be9fe428dc33852cb9a9a0a99fb3`, tested synthetic merge `7879af911b95594a19026b9f7cf72173d10d55f9`, squash merge `2b413fb8dbc79a4859e2ee471f7e714a6bb244f5`, identical tree `4149cd47716af1c8faf395862e9e7d0e9b7a65b8`. Owner asked to replace long accordion stack with polished Imperial-admiral command console, preserving iPad touchscreen function. Authenticated masthead, six mission-critical KPIs, seven top-level workspaces (Command, Systems, Daily Orders, Logistics, Rewards, Network, Strategy), 21 directly addressable panes, sticky tablet/desktop nav and compact system filters. Existing Command briefing/alerts share desktop view, native filter and system-open events retained, direct hashes/history supported, dynamic Health pane is below station nav and existing Strategy inputs retain unsaved state. All original form controls/data selectors and links preserved; system defaults moved intact to Strategy. Blue/steel palette with restrained champagne/gold accent. No API, auth, BGS policy, order publication, accounting, state authority, storage or Scout/HUD changes. Deliberate Reward engine & reconcile disclosure retained because native open triggers an existing reconcile POST; navigation, bookmarks and history do not trigger it; actual payment remains separate. Intercepted synthetic browser tests fully exercised every pane, public/member/officer gate, alert/summary filters, briefing→system, touch taps, unsaved config, direct links/back/forward, one *mocked* explicit reconcile POST and zero other writes. Initial tests found a rigid asset-version assertion and landscape system row below fold; corrected semantic script order check and compacted header/filters. Exact-head [browser 52208145385](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52208145385) and [site smoke 52208145361](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52208145361) passed; main site smoke [52208412718](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52208412718) passed. Independently downloaded, SHA256-verified artifact 18014039036 `9244551aa4ed0048f2d120ba515a507e7df9d066f8484a6a734b692d220b4498`; system board y4215→404 (1440×900), 4303→404 (1180×820 landscape), 4390→482 (820×1180 portrait), 5614→755 (390×844 phone). First system y4679→653, 4867→653, 5190→1014, 6668→1583 respectively. 48px primary nav, 44px favorite and queue targets, no page-level horizontal overflow for all four. Verified refreshed [live BGS URL](https://mongrels-squadron.pages.dev/wolf-bgs/) serves wolf-bgs-briefing v3, command-deck JS/CSS v1 and all seven stations, signed-out gate still visible/private shell hidden. No authenticated owner production test or physical iPad Safari test yet; historical baseline and final browser used synthetic data and Chromium touch emulation. Expanded individual system faction-board/strategy tables still retain prior dense layout and local horizontal scrolling, and shared Ask the Mongrels launcher can overlap card edges. Phone first row still needs normal scrolling. These are concrete follow-up design opportunities, not release blockers for this focused navigation pass. Scout 393 / Advanced HUD 282 unchanged.

- **Website Phase 1 — Member Portal command center (#760) — qualified, merged and live public assets verified.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/760); exact base `93a25ab0f79930556a0668bcaeda1305f043e0cc`, head `f3b26d003bf36bd83e60d3b91dc11323654b445a`, synthetic merge `7594e0c85b937d5f4ea974b27746ef79616f7084` and squash merge `51ca2b19df0656c2c6db2370d6c3d7371dae484d` identical tree `83cbb8a05547fab4c619d90faa9c1fe21017bb28`. Exact-base Chromium reproduced held carrier request blocking orders and unrelated projects failure falsely labeling Daily Orders unavailable. Approved Discord session now gates all eight independent reads (orders, projects, carriers, trades, bounties, rewards, onboarding, Frontier); each service has 15s deadline and explicit independent retry, missing/failed financial summary never becomes an asserted zero. No automatic retry/polling or POST additions, no server-side permission/strategy/accounting changes. Signed-in dashboard prioritizes Daily Orders and Rewards; Operations, Personal & Community, Connections, existing Quick Links and Officer Tools remain, all original href destinations preserved; Wolf BGS Control owner shortcut unchanged. Signed-out hero remains. [Browser workflow 52204197598](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52204197598) and [Site smoke 52204196639](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52204196639) both passed. Synthetic fixtures use intercepted read-only APIs, independently downloaded artifact 18013696532 SHA256 `156915430713305501193172c4389bfd204d27ff1b776bd64a53a5841f5ddfb9`; verified four before/after full-page and viewport screenshots. Orders top y739→374 (1366×900), 775→374 (1024×768), 897→501 (820×1180), 1294→518 (390×844); no horizontal overflow; desktop page height 4216→3234 and phone 8400→6513. Existing assistant launcher can overlay right-hand card content at some viewports; address as a shared navigation/assistant follow-up. Phone Rewards still needs a short scroll to show entire card. Local executable was missing; real browser qualification ran in Actions, not local. Public live check initially showed auth-ui v68/dashboard v92; subsequent live refresh confirmed auth-ui v69/dashboard v93, new member-portal.css and new workspace DOM. Main site smoke 52204457448 passed. Private authenticated production behavior remains unverified by owner. Scout 393 / HUD 282 unchanged.
- **Next website work — BGS automation Stage B2 (owner priority).** [Stage B1](docs/bgs-evidence-stage-b1.md) evidence journal is qualified/merged and deliberately dormant. Stay on **Sol Extra High**. Verify exact deployed provider schema and fetch behavior via existing authorized refresh path: acquire system factionsObservedAt and lossless SystemAddress alongside same complete board and consistent provider UUID/name/connection completeness; do not confuse revision updatedAt, generatedAt, EDDN observation or Frontier tick. Preserve raw revision data; qualify actual accepted observation coverage and clearly correct assessment/native source clock labels without changing manual order/reward authority. Design/test opt-in authenticated evidence capture from the existing publish path (no additional provider polling), independent retry/reconciliation and full export/restore/retention/cost guard before scoped production binding and activation. Stage B3 append-only accepted operational activity attribution (not rewards, not pruned member store) and conservative tick interval inference; B4 iPad historical interface on Sol High. No calibration claims or automatic publication until later gates and explicit owner opt-in; Codex Astra High/Extra High independent review if warranted. Stage A2 owner-signed-in/physical iPad acceptance still pending; Sol High for bounded UI. Native planner remains manual authority/independent parity oracle until deliberate shared adapter migration. Desktop performance audit closed, Scout 393 / HUD 282 unchanged, Rhino auto-sharing acceptance pending during normal Gameplay and Serenity clock sync deferred until requested.

- **Exploration and Expedition Journal cockpit closeout (#759) — qualified, merged and Scout Build 393 reporting candidate published; Advanced HUD 282 unchanged.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/759), exact corrected head `79b474ec24f429cc525f253034ceacea9ed2b2c2`, base `197722a2efedfa3543246fa840948c4268aa1c6a`, tested synthetic merge `3976a95760d99af598ddbc39798d530fd3915ef2` and squash merge `fefb11a9b15a517c5021fbf4e09d2694500380c3` identical tree `4ad49da683455d3f99af7c6343db872f6efb2c58`. Compact Surveyor metrics distinguish personally mapped bodies and lifetime confirmed sales; recovery evidence collapsed below metrics. Journal has local Discovery timeline / Values & payouts panes, visible summary and top filters/pagination, no extra query for pane selection, correct UTC display for offset timestamps. Functional bug reproduced on exact base: after owner feed expires and refresh is requested, old UI stayed disabled with no timeout; corrected UI times out and restores retry, guards late rejection, acknowledges changed observed revision only and clears stale owner data; native loading remains authoritative. Native ledger, accounting, reports, query scope and HUD unchanged; packaged host changes self-test only. First two Chromium runs exposed test assumptions (themed uppercase display and async disclosure toggle); corrected semantic assertion and waited for visible content, application bytes unchanged. All five exact-head PR workflows success: WebView2/Chromium [52193286363](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52193286363), Windows checks 52193286442, candidate 52193286432, development 52193286522, site 52193286375. Independently downloaded and hash-verified artifact 18009318437 SHA256 `cdb2eba420356b7e499b32df404cc6713125c1ba0c73578e3f1008e8cfb04c84`; inspected 12 new screenshots at 880×560/1024×720/1250×800/1600×900, no horizontal overflow. Timeline filters y866→396 at 880×560, y779→333 at 1024×720, y680→333 at 1250×800 and 1600×900; journal first row section y919→510 at min size. At smallest viewport detailed rows and financial notes still require normal vertical scrolling; no CPU/FPS claim. Real qualified synthetic native projection covers date offset, estimated vs actual payout, excluded and unknown specimen values, native filtering/pagination, stable DOM, loading, owner loss and late responses. Main site 52193683163, development 52193683149 and [candidate 52193683195](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52193683195) success, frozen/installer/rollback and publish completed. [Release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-fefb11a9b15a) exact non-draft limited unsigned prerelease, ZIP 38003607 bytes SHA256 `b958e90c185eb20342cae2d07762704fe4df9771d0672c3ad76358fd56d4713c`, checksum 102 bytes SHA256 `156e851a26da5748b0e09ec4bc9718fb8ab2e137bc3e28d868860ca904d25e4b`. **Bounded performance and cockpit usability audit now closed.** Live owner acceptance pending; do not extend scope without fresh evidence or an owner request. Next: normal play and verify automatic Rhino deposit sharing while driving, without returning to ship; check actual squad receipt separately from local archive. Sol High recommended; escalate only for evidence-supported state/authority debugging. Clock-sync work deferred until requested. No user data committed.

- **Navigation and Mining cockpit workspace (#758) — qualified, merged, Scout Build 389 reporting candidate published; HUD 282 unchanged.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/758), corrected head `bcf6387dfe5e488d8a26e29d1c5e44bf653c84e0`, base `efae2df1a4a183f956c1095699baa4ede5703a7f`, synthetic merge `4494c435958762884236e504c9eab0fc2dd9d34d` and squash merge `a8298d7aceeb2778cb4627a8e9772bf22acfe6cc` identical tree `adee246d8eaa19ca57696626d6179bd85177af01`. Only Command Deck HTML, packaged renderer self-test (no runtime host changes), Chromium browser test and flight/mining docs changed. Compact separate verified Mongrel tracker and observed game plot, target mismatch/next waypoint and scoop-class candidate from existing frame; recovery disclosure below, no route actions. Live mining remains visible with local history/comparison panes, 280px scrollable history and selected detail beside list on larger windows, immediately below narrowly; local pane selection and filters retained, no added requests, existing native pagination, owner scope and stale clearing unchanged. Fixed an actual pre-existing inline comparison-bar layout defect (bar over subsequent rows/footnote); corrected block display and tested geometry at all sizes in Chromium plus WebView2. First head Chromium passed but packaged self-test used obsolete generic route card selector; corrected test checks distinct tracker/game destinations, visible Mining panes, bar row containment, preserved selection and stale clearing. Exact-head all five PR workflows success: [52191068778](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52191068778) WebView2/Chromium, Scout Windows 52191068767, site 52191068764, candidate 52191068782, development 52191068781. Exact artifact 18008855780, independently downloaded SHA256 `c651b3f7dc5c465209ac6a0d1898f2e3cb7659e6cd7f79750b8cfcdd6d2dfef5`, inspected all 12 screenshots/no horizontal overflow. 880×560: next y836→426, live vehicle metrics y549→284, selected detail y1909→862, history page height 2341→1294; 1250×800 selected detail y1848→438 (side by side). 1024×720 and 1600×900 also passed; at narrow size the selected detail still requires some scrolling and list is deliberately scrollable. Real projected synthetic rows cover tracked/different target, arrived, cleared, unverified separate tracker, live Rhino fill unknown, storage warning, owner loss, comparison filters/rate, no new native requests, selection/DOM retention and native pagination. No CPU/FPS speedup claim, no native archive/reporting/journal/route authority/HUD changes. Main site 52191370693, [candidate 52191370691](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52191370691), development 52191370740 all success, including frozen executable, TLS, WebView2, actual installer/rollback and separate publication. [Release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-a8298d7aceeb) exact target non-draft prerelease, ZIP 38003159 bytes SHA256 `49d368e33aaeb60766797e4d1b6c2fce85558e9b06fea7b5a8013220236eb58a`, checksum asset 102 bytes SHA256 `e9490e46a5d64718d6b2c6dfd6fa26a1a442a55bed1d7f5fc2355e6150f53649`. Owner live acceptance pending. Next suggested: one bounded review of Exploration and Expedition Journal (Sol High), stop cockpit pass if no evidence-supported meaningful improvements; live automatic Rhino deposit sharing acceptance when owner mines; clock sync deferred until requested. No user data committed.

- **Engineering wishlist workspace (#757) — qualified, merged, Scout Build 386 reporting candidate published; HUD 282 unchanged.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/757), exact corrected head `8db8a4d119fc126ae480a0aa512e83affb62833d`, base `6143f6984ec5e2b7ff9227bef9247c971f2920d9`, tested synthetic merge `220d76cb5815cda81ce6cc901fc704750eeef7b7` and squash merge `69494ac1b05c331b8b1886d3f58280552cd24126` identical tree `348774a42dbcdbc691e6657a9b5baa3a24d9ab10`. Only `standalone/scout/command_deck.html`, browser test, and planner docs changed. Local Upgrades / Materials / Workshops & itinerary switches preserve mounted editor/draft, use existing qualified view only and issue zero native requests. Active native mode is highlighted on observed view; different wishlist or owner-scope loss resets local workspace; directory available with no wishlist or in Workshops. Single-wishlist route preference mismatch disables activation and displays recalculate warning, with explicit confirmation and native authority unchanged. No new native features, reporting or journal changes. Initial min-size browser check failed (workspace y609), corrected redundant introduction/empty layout spacing and required full nav within viewport. Exact-head all five PR workflows success: WebView2+Chromium [52189159059](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52189159059), Windows checks 52189159058, candidate 52189159069, dev 52189159068, site 52189159090. Browser layout artifact 18006084576 independently downloaded (SHA256 `cc808edcdf9a2922235d46df8c3c715212a2f4282b1e6056740b17cad99af1dc`), inspected all 12 new screenshots; no horizontal overflow at 880×560/1024×720/1250×800/1600×900. At 880×560 workspace bottom 494.39, material summary y1739→574, itinerary button y2274→522, upgrades page 3398→1690px. Real temporary native planner fixtures verify draft/node retention, counts (short/unknown), no native requests on pane switch, preference mismatch/revert/new token/staleness, observed native gear mode, scope loss and empty directory. No CPU/GPU performance claim. Main site smoke 52189450851 passed; official candidate [52189450906](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52189450906) qualify (frozen, TLS, WebView2, actual installer/rollback) and publish-candidate success. [Release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-69494ac1b05c) exact target, non-draft prerelease, uploaded ZIP 38001284 bytes SHA256 `65d190160dc5ca21f1e70792df808ff423357a8ba18c1e3e210dca83e542d55e`, checksum asset 102 bytes SHA256 `04a9a3166383de3304e1e0ef10dac94ce47269305842ea0d22bdc8b26bc6def1`. Main development distribution workflow 52189450949 completed successfully (qualify and publish-development, including packaged install/rollback). Owner live acceptance remains pending. Next: continue bounded cockpit usability pass (Sol High; assess Navigation/Mining layout based on evidence, no new engineering phases without agreement); live automatic Rhino deposit sharing when owner next mines. Clock-sync reliability on Serenity deferred as requested; no flickering observed after manual sync, not established root cause. No user data committed.

- **Bounded comparative performance audit complete; official combined update pair Scout 383 / Advanced HUD 282 verified.** Current user is back on Sol High; user reports no further overlay flicker since synchronizing Serenity's clock, not proof of root cause. **Deferred owner request:** investigate Serenity's reliable automatic clock synchronization later (earlier fix apparently not reliable); do not perform now. [Final comparison](docs/mongrel-performance-comparison-2026-12-27.md), [raw stage data](docs/mongrel-performance-comparison-2026-12-27.json), opt-in `scripts/benchmark_mongrel_combined_pipeline.py`. Exact installed release baseline 378/279 source vs candidate main `771d73ed78fc9654b453b1d11944af2c42754fed` three runtime files (two Scout, one HUD); real Desktop.read→report summary→HudBridge HTTP→Controller assembly and JSON, synthetic histories, virtual 1s reporting clock, large ancillary feed injected after HTTP, no live site or renderer. Two 40-poll paired runs reversed order: large 5k journals / 50k acknowledged reports unchanged median 169.850→53.625 / 203.458→32.709ms, cursor write every fifth 171.763→64.778 / 162.424→35.070ms, every poll 177.645→207.209 / 162.802→124.017ms, small 4.680→8.093 / 5.305→3.277ms. All selected semantic digests matched, 160→12/24/120 SQL aggregates for unchanged/occasional/continuous writes, final harness retest passed all deterministic counts. Mixed small/continuous timings and some tail regressions; no universal speedup, no PC CPU/GPU/FPS or multi-hour leak claim. No further state-changing SQL or throttling justified now. Controller exact 7 fewer copies and eight fixtures passed again. [HUD distribution review](docs/advanced-hud-release-review-2026-12-27-performance-audit.md), exact approval-only commit `b906c878a8dba39baf6707b8380aa98c3b0ddb47`; downloaded qualification artifacts 18000151165 / 18004855352 / 18003584391 checked digests, prior and new full scopes compared (one first-party mongrel_hud.pyc hash change, 2118 renderer rows/92 notices/2572 HUD paths/two native collections same membership, third-party hashes unchanged other than nonshipped launcher RECORD entries). Official [run 52186578759](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52186578759) package and publish-approved success, site 52186578744 success; fresh actual inventory 18006567634 independently downloaded, SHA256 `31631ecb03562c091d96b1ba6d8ec1010a3f34b0c47e92cacdccdebbcbeb0ad8`, exact canonical approved scope `70db0e07f257cdcf1d7182871025f7d3f846be0bd6f253d5fda6528398f49664` unchanged; qualification inventory is intentionally marked not for redistribution, separate official staging and publication passed. [HUD 282 release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-hud-advanced-b906c878a8db) exact approval target, non-draft approved prerelease, verified uploaded release assets: `advanced-public-receipt.json` 1009 bytes SHA-256 `a60e3766153259a4cdcd250584f1e679d019af6f6e1597c2199df2ddcdcf7c05`; `MongrelHUDAdvanced-Delta-279-7de0291056041631a3595576aca614c3f9005df5.zip` 16040011 bytes SHA-256 `151f10b706a999560d38869add429c54d9bbc3698c8c2c8f3a3d7dd1a1a4dcab`; `MongrelHUDAdvanced-ThirdPartyNotices.zip` 3621932 bytes SHA-256 `dc00d63ace577805129a20cd4d4bda53a0738c32c1336d8e0ebef27fae19a1b3`; `MongrelHUDAdvanced-Windows.zip` 315773778 bytes SHA-256 `f60f355fb21b15eaf3e4948b9c643e848edb85a974701fc6286664d2bce078f0`; `MongrelHUDAdvancedSetup.exe` 12814296 bytes SHA-256 `8c132570d5d483a0499a61bb05ded3954aa46a3c4b2d3f7862ca3d691864c523`. Scout 383 already published, no new Scout build required. Recommend updating both via existing supported updater when convenient, no need for intermediate versions. Owner live install, Rhino automatic squad deposit sharing and actual system resources remain unverified. Next: resume cockpit usability/Engineering Planner work (Sol High; no model switch needed), accept live Rhino reporting when owner next mines, and investigate clock-sync reliability separately only when requested. No user data, game events or credentials committed.

- **Scout reporting database display-summary optimization (#756) — qualified and merged; official unsigned Scout reporting candidate Build 383 qualified and published.** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/756) exact head `ad2e3b52f767eac99def89c40f522ceb4292adeb`, base `195dccdf88e63be63e24bed1026c67775fd8f85c`, merged `81874e1629cf04a2316fd36abd41fb5edf7d1eab`; all five paths/blobs and tested synthetic-merge tree `9ed064d16c01e66a1d8e58f66da330e35cbe542d` verified. [Method and benchmark](docs/scout-reporting-summary-performance-2026-12-27.md). Only display aggregate counts memoized on existing journal executor: exact connection/run/scope/owner/resume/predicate + SQLite total_changes, main.data_version and main.schema_version; 10s monotonic forced refresh, copies detached, no open-transaction reuse, no retention after query failure, metadata failure bypass, one bounded retry if revision races and no cache on repeated race. All live gates, ship telemetry, report capture, receipt/retry/claim/ordering/capacity and authorization unchanged; no DB migration, locking or timing-policy change. Synthetic 50k archive/resume summary median 82.194→0.016 ms on hit (p95 92.493→0.018), full refresh 76.454 ms median; 40 virtual 1s polls, 160→12 aggregate SQL with no writes, 160→24 cursor write every fifth poll, 160→120 every poll (mean 84.784→88.883 ms in constant write case; no hit benefit). Idle claim ~29ms and capacity ~21ms at synthetic 50k unchanged; not live system utilization, gameplay FPS or proof of flicker resolution. Local full cutover regression and new real SQLite parity tests passed; actual Windows source suite 52184670527, site 52184670525, packaged development 52184670596 and candidate 52184670516 all success incl. true installer/rollback, TLS and WebView2. Exact merged-source push site 52184995876, development 52184995883 and [official release 52184995842](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52184995842) all success; qualify plus publish-candidate passed including checksum verification. [Build 383 release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-81874e1629cf), tag `mongrel-scout-rc-81874e1629cf`, target exact merged SHA, non-draft prerelease, both uploaded assets: ZIP 37999129 bytes SHA-256 `c6a42cd66b1659457911b293e8a918f14d3366a50606f1d1226b2bfcb741c287`; checksum file 102 bytes SHA-256 `49225d5b7f2879e993bda0c56263f52764a7af1ed1b475a665e082a7185c8a5c`. Verified publication receipt and workflow, not a separate local binary download or owner installation. HUD 279 unchanged; #753 remains qualified source pending final comparative/combined packaging. Do not require owner to install each interim build. Next: Sol High recommended for bounded final comparative performance and combined release-scope review; stay on Sol Extra High only for evidence-supported deeper state-changing query redesign or renewed complex flicker diagnosis. Avoid speculative claim/capacity changes without separate measurement, integrity and ordering qualification. Owner's Rhino flicker and automatic deposit sharing still await in-game acceptance, prioritize recurrence.

- **Additional efficiency audit: sustained native renderer and Scout database/network baselines — qualified, merged, no runtime change / public release.** [#754](https://github.com/CMDRWolf258/mongrels-squadron/pull/754) exact head `7fc7f1be411fbb801610dc62ab794e7bb6581415`, merged `4469582ce83beef72e805974e85dd5e5d79b0353`, all five paths/blobs verified; site 52181510636, actual Windows source Qt 52181510707, advanced package 52181510677 all success. New optional production-health-mode ten-window qualification, existing source/diagnostic dispatch and DOM checks retained; package default unchanged. Actual artifact 18003624089 ZIP SHA-256 `637a928400abd3efe0cd0853ce3017e647c2bd6901b46931b09484e6cdc1a3b6` independently downloaded and verified. 20s connected idle, 30s active Own Ship fuel changes, 20s idle, two deliberate explicit offline cycles and one true frame expiry/recovery, 15s final idle: **425 frames, 169/169 all-window verified heartbeats, 15/15 active intervals settled, zero missed/unexpected-hidden/unverified heartbeat samples, 11 sampled processes throughout, zero observed identity churn/errors**, max observed heartbeat gap .516s/producer gap .204s, all three confirmed recoveries .828–1.328s (two fresh heartbeat confirmations, not pixel latency). CPU-core equivalents .046/.012/0.000 rounded/.069; peak summed RSS 868.69/863.73/863.72/891.62 MiB, private committed bytes median 388.12→386.62 / 386.71→387.79 / 387.80→387.82 / 398.64→395.96 MiB. Short bounded synthetic representative combat profile; no live Rhino, actual game FPS/GPU or multi-hour leak claim; RSS counts shared pages. No same-workload before/after claim versus older short diagnostic run. [Results](docs/overlay-sustained-resource-results-2026-12-27.md), [method](docs/overlay-sustained-resource-audit-2026-12-27.md). [#755](https://github.com/CMDRWolf258/mongrels-squadron/pull/755) exact head `db74fe2b7a385f40341560f1c2c429b384a09e4c` merged `7f9b759fd01dc8e4a1b84f1559c6bd0513ed7ee2`, exact four files verified, site 52182316871 success; permanent [Scout long-session baseline](docs/scout-long-session-scalability-baseline-2026-12-27.md) and two repeatable scripts. Exact extracted summary/claim/capacity methods/schema from `report_cutover.py` and `live_reporting.py`, temporary synthetic archive, 40 warmed calls each. Resume cross-run scope 1k/10k/50k archived acknowledged old rows summary median 1.208/12.586/74.801 ms (first run 1.36/14.123/83.256), idle no-row claim .461/5.007/27.575 ms; summary approximate VM lower bounds 92k/920k/4.6m instructions; actual desktop 1s poll. Synthetic stress sizes not Wolf's database, no production writes or network. Network virtual-hour exact scheduling methods with fake qualification/executor: 60 successful worker launches, 24 at 90s latency, 30 failure-backed-off per hour each, no overlapping in-flight requests; old scope result discarded, injected Rhino standby no ship-only launches during its window. Worker launches not actual HTTP requests, no Rhino deposit-sharing acceptance. **Next target (recommend Sol Extra High if available; otherwise Sol High with careful parity review):** isolate display-only outbox aggregate caching based on exact connection, local changes + external SQLite data version, run/scope/owner identity; never cache authority flags, telemetry, claim, receipts, queue order, capture or capacity; validate external writes, failures, rollback, reconnect, resolution, pending/sending state and exact projection before considering query-plan/index changes separately. No need to lower network rates or change renderer cadence on this evidence. Then final comparative benchmark, release-scope review and combined HUD release (current official Scout 381 / HUD 279). Live flicker remains open and takes priority if owner reports recurrence. No user install or testing required for these test-only changes.

- **Controller display-copy performance (#753) — qualified and merged, not published:** [PR](https://github.com/CMDRWolf258/mongrels-squadron/pull/753) exact head `7b8f14f27b21fc74877f7ed05a5ee2dea438baa0`, base `de9589b0d8d838707044e3c4712615d10dd84b41`, merged `94fbc673fd734e8ccea3af262dda48e50ddd71ac`; all three reviewed paths/SHAs verified. Seven read-only Controller lookups now clone exactly required top-level Scout fields at their original fresh lock-protected lookup points; absent vs null preserved. No caching, selection/pin/pending-navigation/capture/write authorization, sharing, reporting, journal, renderer or cadence changes. Exact prior source blob `3670751ce8ad40be16939d80479c70ac19bb1552` and prior test 24 full copies, new 17 (29% fewer); eight fixture variants compare complete response, complete local store and save counts against full-copy control (including explicit null, retained mothership+Rhino body, queued center-only and mismatched body, faction/owner). [Permanent test and benchmark](docs/controller-display-field-performance-2026-12-27.md). Local mining recovery/portable import, bounty faction and refinement suites passed. Separate ad-hoc exact source comparison, Python 3.12.16 Linux, 13,022-byte synthetic site/exploration feed, 400 consecutive assemblies changing heading: median 13.718→11.638 ms, p95 20.210→14.223 ms, CPU 5.938→4.787 s; separate 100-call post-GC tracemalloc retained delta zero both, not a process memory or leak qualification. All six exact-head PR workflows passed: HUD refinement/browser 52178466990, Surveyor 52178467078, updater 52178466973, site 52178467113, legacy Windows executable 52178467042, [advanced installer 52178466958](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52178466958), including actual archive install, rollback, native windows and frozen HUD controls. Synthetic merge tree identical to merged tree (`26bbca40d0a8fccf085084ae636a8ee9448a973d`). No new public HUD release: retain approved 279 and bundle qualified first-party source changes after remaining performance work and exact package distribution review, unless urgent fix needs earlier release. Scout 381 latest verified. Owner asked to continue while between mining sites and will report flicker recurrence; no live acceptance or evidence of flicker resolution. Next meaningful check: extend existing ten-window synthetic native qualification in `scripts/test-overlay-unified-preview.py` (currently just 12 × .25s active samples) to compare healthy connected idle with repeated identical fresh frames, sustained active and repeated activity/recovery transitions, resource slope/private memory where supported, process stability, dispatch counts and exact DOM acks. No thresholds based on one short runner sample; then sustained Scout/network/DB audit and final comparative review. No gameplay FPS/device attribution.

- **P0 live Rhino recurrence — open, prioritize over performance audit.** Owner reports all overlays flicker repeatedly for several seconds about every 20s while Rhino mining, installed Scout **378** / Advanced HUD **279**, so unpublished-to-owner Scout 381 journal enumeration optimization cannot have caused this incident. Screenshot during flicker: Journal Catching up / Historical journal recovery, HUD bridge Waiting / Waiting for qualified state, Website reporting Paused / Capturing. Inspected owner-provided journal locally only: all complete records valid/ordered, entire log below single poll read budget, short mining/Cargo/MaterialCollected bursts and inter-burst gaps of roughly 16–21s; post-hoc log does not retain partial-write completion times or actual Windows clock offset. Do not commit raw log, exact private data, payloads or identities. Reproduced **the exact three service labels and 200→503→200** in isolated real loopback using exact Build 378 journal reader blob `61069aa76fdc7d788d2c906ab19ba90579552bb7` and unchanged bridge/operations projection, first for a complete synthetic mining event 2s ahead of local clock, then a same-file incomplete synthetic mining line held longer than 400 ms settling retry. Both set unread+liveAppendCatchup, replayingPriorPart false; clock-wait only for first. Existing Dashboard projection calls every unread snapshot "Historical journal recovery", unlike native display; true cause cannot be distinguished from screenshot. HUD ordinary 503 immediately marks disconnected; exponential polling backoff can prolong recovery. Owner subsequently reported no observed flickering since syncing the Windows clock (2026-12-27); monitor rather than assert root cause or a product fix. Owner requests future help making Serenity clock synchronization consistently reliable because the earlier fix seems not to work, explicitly deferred for now; do not change Windows settings or freshness gates at this checkpoint. Next: if symptom persists, precise bounded local recovery diagnostics (live append vs clock wait vs true replay/gap; no raw record), specific temporary confirmed same-file synchronization recovery path (never treat 503 as live, never extend lease or authorize stale actions/writes; consider normal-paced known-transient recovery and clearly marked display-only continuity only if rigorously validated). Avoid blind timing changes. No runtime fix or live acceptance in this incident review. User was mining on 378/279; latest official 381/279 remain verified. Deposit sharing acceptance still open.

- **Owner-approved additional efficiency audit, first measured hot path (#752) — qualified, merged and official Scout Build 381 verified.** Exact head `039a507a96b61af1a4ffcfdeec1b53c15706f9a4`, base `20bee13d670ee4d85f673fd34ce2a3bfb89878f5`. Actual baseline reconstructed exact journal reader blob `61069aa76fdc7d788d2c906ab19ba90579552bb7`; steady poll unnecessarily listed and stat-classified matching journal files twice and created Path objects for unrelated historical files. Enumerate names using directory entry metadata, preserve symlinks/error policy, fresh list every poll, only bypass replay suffix when already following newest path; actual open/fstat, rotation/replacement/recovery and all freshness/authority/cadence checks unchanged. [Repeatable benchmark and evidence](docs/scout-journal-poll-performance-2026-12-27.md), standard-library script `scripts/benchmark_standalone_scout_journal.py`. Same Linux Python 3.12.16 source trees, 40 warmed full polls each: 100/1000/5000 historical files median 0.963→0.247 / 8.923→1.036 / 47.050→4.924 ms, 5000 p95 69.424→6.489 ms and median CPU 47.050→4.926 ms; 10,004→0 Path.is_file calls and two listings→one scandir in that fixture. Not kernel syscall counts, Windows utilization or game FPS. Exact baseline full journal suite passed; added deterministic operation-budget test fails original and passes candidate. Explicitly added journal suite to Windows Scout CI. All four final-head PR workflows success: Windows 52175047002 (actual new budget, live append/rollover/replacement, mining/Rhino, reporting, Surveyor, bridge integration and rollback passed), frozen dev 52175047036/reporting 52175046994, site 52175046988. Squash merged `3aafb70fabdb43f64abfd10e2ae53ea0d8def919`; exact five reviewed paths/blobs independently verified. Official [Build 381 release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-3aafb70fabdb), [run 52175385015](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52175385015) qualify and publish-candidate both success, development 52175385059 and site 52175385039 success. Exact target and sequence, nondraft prerelease, ZIP 37,999,180 bytes SHA-256 `0a51757f0c1c526728b49df4dd8bd2bc41c982eb0ddc25d47de372378d5ed333`, checksum 102 bytes SHA-256 `4c61ff9b82f3aa295ceaf62450ab450dc3e4d2bf66a56e18b29e31dac3248fdb`, both uploaded. No HUD change; latest verified Scout 381 / Advanced HUD 279. Do not require intermediate installs; live Rhino deposit acceptance remains unverified.

- **Additional audit baseline and next scope (no runtime change):** actual previous HUD 279 official Windows packaged run 52169970922 job 161322546496 logged `unified_resource_sample` for ten active native windows, 12 samples across ~3s, peak summed RSS 910.3 MiB, CPU-core equivalents 0.663, peak processes 11. Source Qt PR 52168885199 job 161319039511 measured 1 overlay active 0.096 core/220.8 MiB, timeout idle 0.020 core/220.9 MiB; 3 active 0.242 core/341.1 MiB, timeout idle 0.032 core/341.6 MiB; ten active 0.508 core/881.9 MiB in separate source workload. Shared memory may be double counted, idle timeout is not healthy connected idle, runners/scenarios differ, no GPU or game attribution. A fresh **isolated actual journal → HudBridge.publish → loopback HTTP decode → HUD Controller assembly and JSON encode** local fixture (80 sequential cycles, fake commander/empty hold, shadow stub enabling activity, no real network or credentials, background HUD workers disabled, no site feed, no renderer or scheduled wait) measured median 0.329 / 0.119 / 1.260 / 1.306 / 0.098 ms respectively, total median 3.283 ms, p95 4.656 ms. Scout 2,423 bytes and Controller 12,948–12,949 bytes, actual 24 complete Scout copies per Controller assembly. cProfile 100 Controller assemblies 0.227 s total, 2,400 scout_state calls 0.108 s cumulative; sites_for_current_body 1,000 calls, 0.057 s cumulative (overlap, not additive). Baseline fixture derived from actual reader↔HudBridge HTTP test and #739 LocalStore fixture; local ad-hoc script not yet permanent. Candidate for next measured pass: distinguish redundant read-only projections from side-effectful mining selection/pending navigation; preserve current body scope, saved data, authority and direct 200 ms telemetry. Formalize comparable healthy connected idle, active ten panels, large site/exploration feed and sustained process/latency baseline; do not blindly cache or throttle. Then extended-session/network/scalability and final comparative benchmark. Actual Serenity/laptop CPU/GPU/FPS and live Rhino share still require owner-machine evidence. Engineering feature work remains deferred until quality audit complete.

- **Settings cockpit pass (PR [#751](https://github.com/CMDRWolf258/mongrels-squadron/pull/751)) — qualified, merged and official Scout Build 378 verified:** exact head `17f2b4e973164ebcd7f59e3606d8aa4b0c13e435` on `89b29051bc647f761b2491a5aca497b56875a0d7`. Reproduced actual model-expiry timer stopping redraw before existing update (10s) and preference (7s) deadlines; existing 1s timer now services only expired requests even with no model, no new timer/idle full render. Late rejected promise cannot overwrite retry. Explicit observed On/Off, unknown, availability and saving; retained appearance not asserted as current preference; updater first, compact groups, all native actions/gates unchanged. Exact-base hash, JS/Python syntax, isolated baseline/fix/late-response passed; local Chromium binary unavailable. All five exact-head workflows succeeded: native/browser 52172661377, Windows 52172661287 (desktop, Surveyor, mining, flight briefing, report rehearsal/cutover, local install, dev updater/bridge and Scout/HUD integration separately passed), frozen dev 52172661390/reporting 52172661349, site 52172661348 (site smoke incl mission/mining-sync). Actual browser artifact 18001261795 ZIP SHA-256 `d0bcf4dd76ea75a14a9a42d3b6eac9a29c050dccd4fa583ebf4d0c9f4e90d268` verified, all four after and 1250 before visually inspected, no horizontal overflow. Actual virtual clock baseline both timeout false; after both true including late response/retry/owner result/progress. Check/update button y 336→173 across widths; page height 880 1301→1096, 1024 1262→1066, 1250 1262→800, 1600 1262→900. Merged `17233e9a2c7660956786033d7ca9d833d26a6709`; only main drift PROJECT_CONTEXT.md; merged precise 3 reviewed files with matching blob SHAs. Official **Scout Build 378 published and verified** [release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-17233e9a2c76), [52173063456](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52173063456) qualify and publish-candidate succeeded; exact target, sequence, non-draft prerelease, ZIP 37,994,360 bytes SHA-256 `257a4d622683563844b2597b0d88c3589b244681e3a550202b33c893c5815403`, checksum 102 bytes SHA-256 `b41b5b8fba4ae7c3e4e4ab4c0c9c5938e83d71f2107648bae14208143a955daa` uploaded. Site run 52173063518 superseded by successful context-only 52173117280. No mining/reporting/navigation/updater backend or authority changes, no new HUD version. [Design/tests](docs/scout-settings-feedback-2026-12-27.md). Latest verified Scout 378/HUD 279; no interim Scout installation needed. Owner/Rhino live acceptance still open. No automated fixture is proof of a live squad write or real CPU/FPS gain.

- **Activity cockpit pass (PR [#750](https://github.com/CMDRWolf258/mongrels-squadron/pull/750)) — qualified, merged and official Scout Build 376 verified:** exact head `63df3306930b9b10b6595e68eb3ead7e5670c264` based on `8e3d56da3a4f6c0ad81717f7ab7925ac51331b51`. Reproduced identical-session close leaving menu labeled Current, event date omitted and offset falsely labeled UTC. Existing option label now updates in place; existing timezone-aware formatter displays complete UTC date and preserves raw unparseable values. Compact seven existing totals, exact filtered preview count / retained count / older omissions, no repeated per-card provenance. No ledger/journal/mining/reporting/navigation/schema change, native history/statistics unchanged. Baseline and fixed isolated execution, JS/Python syntax passed; local Chromium underlying binary missing. All five exact-head workflows succeeded: WebView2/browser 52171121722, Windows 52171121724, Scout frozen dev 52171121790/reporting 52171121702, site 52171121736. Actual Windows browser artifact 18000735893 ZIP SHA-256 `11672c897fed145e77fb0f454d58211c8efdbe54e369b3b02276916028030ffb` verified, all four after captures visually inspected, 880 before inspected, no horizontal overflow; baseline closed label false at every width, after true. At 880/1024/1250/1600 first row y 954→576, 954→497, 815→497, 815→418; totals H 543→231, 543→152, 404→152, 404→73 px. Merged `f4b1b6a2c1287b8d9d8c6f4a1b4c5e2bc84c504e`; main drift only PROJECT_CONTEXT.md, merged diff precisely 3 reviewed files, all 3 blob SHAs verified identical. Official **Scout Build 376 published and verified** [release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-f4b1b6a2c128), [52171475477](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52171475477) qualify and publish-candidate both success; exact target, sequence, nondraft prerelease, ZIP 37,996,670 bytes SHA-256 `d6095acc6370fb54a7a320942c12e964b6901163ee964700fb138e5ed5423ad5`, 102-byte checksum SHA-256 `a8a4e743d9f86827fade5329ab7ea24e0dcf7d23f5537a010f449b008f0eea7b` uploaded. Site run 52171475524 superseded by context-only 52171535965 successful. Current verified Scout 376 / Advanced HUD 279 public; no need for intermediate Scout 374. No HUD version change required. Live owner/Rhino acceptance unverified. [Design and tests](docs/scout-activity-workspace-2026-12-27.md).

- **HUD management pass (#749) — qualified, merged, both official releases verified:** exact final head `385b1d20fcda93918c26ae021b7efa986002f9e0`; all nine PR workflows succeeded (Windows Scout 52168885234; frozen Scout dev 52168885143 and reporting 52168885074; browser/WebView2 52168885116; site 52168885179; overlay WebView2 52168885237, Qt 52168885199 and compact 52168885207; Advanced HUD package 52168885111). Browser artifact 17998953971 SHA-256 `88f841b4bba67515f6997b56b3beffd46791dc1b60c1c9688a6fdeacbab1020a`; visual review 880/1024/1250/1600 px, no overflow, 880 px HUD page 1058→778 px, profile y 666→253. Bug: Scout lost management observation in active AX/On-foot despite native HUD support. Explicit six-mode capabilities, legacy four fallback, local/owner-side gates, stable DOM updates and observed acknowledgements, consolidated HUD control layout. No mining/reporting/navigation or saved overlay change. Merged `5afe26565c62674c1011ca50c130dda4a6e67602` tree identical to qualified synthetic revision `9162c689001b458eb2a0f95410d89fa5f15c11f7`. [Exact package review](docs/advanced-hud-release-review-2026-12-27-scout-hud-management.md), qualification artifact 18000151165 SHA-256 `14421117197021e9446078cd689926fb36aed8bc09f262ed28498c25a0a204e8`, scope `967cce4162325eb65217511ebf9cdd88b50e847bfdef3096e1d95045e9d7d06a`, identical third-party scope, only first-party hud_desktop.pyc changed relative to prior. Approval-only commit `7de0291056041631a3595576aca614c3f9005df5`. **Scout Build 374 official release verified**, [release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-5afe26565c62), official [52169860597](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52169860597) qualify and publish-candidate completed success; exact target merged SHA, published nondraft prerelease, ZIP 37,996,755 bytes SHA-256 `0d9748081bdbf18d2ebddde2121cf45cc896ea786ff71af02a7d65728a23ee09`, checksum asset 102 bytes SHA-256 `50e527d90ce74afe56f10829b371f00a501f61ea541102b0b97c3f83ca0125b4`. **Advanced HUD Build 279 official release verified**, [release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-hud-advanced-7de029105604), [52169970922](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52169970922) package and publish-approved completed success; exact approval target, sequence and distribution-approved nondraft prerelease, all five uploaded assets/digests independently verified. Full ZIP 315,771,039 bytes SHA-256 `9f85ea2d86d7b3945adca6ea5192d272a4bb62ae5fe38247c1656d2d5d210be3`, Setup SHA-256 `74f7dbca6302cf502ecbce4c15d5c636660b122be37072fe775e13c494a9f556`, receipt SHA-256 `cc39d58b6ee07e1626f5e7af25280149304ea5a588ee3ac54172128042a6cf82`, delta from 276 15,614,735 bytes SHA-256 `1a7134617b84b66f5ef6cc05b6156d864451cb76fd68dc740946636699a261f9`, notices SHA-256 `c64cadf5b93bbd3a32488d233d174bbb647dc45772d7fa6f1a41239ccd0db932`. Both updates needed for six-mode interoperability. Recommend update to Scout 374 + Advanced HUD 279, no intermediate install required. Live Rhino surface deposit share acceptance and owner installation remain unverified. [Design and tests](docs/scout-hud-management-workspace-2026-12-27.md).

- **Release checkpoint — Scout Link surface/off-ship + squad deposits (#747): both official releases published and verified.** Exact qualified head `ff9a1e63147caef52fd8ad2af24fe6904136e4dc`, all nine PR workflows passed; Advanced run 52163401936 attempt 2 passed the actual archive install/rollback/native/frozen controls step after first attempt timed out (cause unknown). Merged `4147f7f217dec797807e7f5717ea686875888c1e`. [Scout Build 369 published](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-4147f7f217de), official run 52165993970 qualification and publication success; candidate ZIP 37,994,623 bytes SHA-256 `0ac687323822d7d121b39b258cc2b5daa4344fae50a0f2f871384890cdb8432b`; checksum asset SHA-256 `1fdbfb367880cb5a9af595bec814ce3ab4700c4b30e8d58dd3f1325c7f06e1a1`. Verify exact target and both uploaded assets independently. Advanced review artifact 17997934573 verified against prior approved scope; only first-party controller.html and mongrel_hud.pyc changed in 2572 HUD runtime entries; renderer, notices, native fingerprints unchanged. [Review](docs/advanced-hud-release-review-2026-12-27-surface-standby.md), scope `7cf74945a6c18490fb9abd4756db0f416de8c6a1489e18673c7ec38be9d4c4ae`, approval-only commit `c7643643f392b628b1d6c23fbb2b9b9d69031a13`. Official Advanced Build 276 run [52166272354](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52166272354) package and publish-approved succeeded. [Published release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-hud-advanced-c7643643f392) non-draft prerelease, exact approval target/sequence and all five uploaded digests verified through release metadata, workflow verified receipt and uploaded assets. Full 315,772,311 bytes SHA-256 `358097a9d6346c5ec28c433ae50c28ae2ac2c78023f99aa5fddda97f87e8adba`, setup SHA-256 `d528fab6725ed092db6f9f413ba5bf53469798b6a5369faaaa26bc07a2096dc0`, receipt SHA-256 `8d36f156b1f42251e07ce76895a2ef0692c7d74d93409360b92a954ffea169ea`, qualified delta 16,199,245 bytes from 274 (SHA-256 `32023d62be00718be981148337544931d529482fc623b077a05e3bed53d2cff0`). Do not claim live acceptance before Wolf updates both and verifies SRV standby, website activity remains active, new deposit SQUAD SHARED / personal copy retained, and return to ship resumes normal Stored. No live squad write was performed by developer. Source of previous intermittent queue still unproven.
- **Communications cockpit PR #748 qualified, merged and published as Scout Build 371.** Original exact head `e4c9fb03869eb8bfac18df19dfb13552f92944b2` passed all five workflows; screenshot artifact 17998815735 verified SHA-256 `dd75d83ee0db610040d1195e64c99e61ded1110117302ec27b48a382f616bb9e`. Inspected all 8 after screenshots at 880/1024/1250/1600 widths, no clipping/overlap; at 880 synthetic Connections height 2232→1324, controls y 1378→413; Reporting height 1567→694, controls y 964→151. At 1600 Connections height 2051→1064, controls y 1271→293; Reporting controls y 772→151. No horizontal overflow, unchanged Dashboard screenshots. Retargeted PR to main after #747 official approval staged, merged current main into feature branch with only the 3 UI/test/doc files applied from original qualified diff; exact new head `0d69709d9c390c63d0a7ece5c3435f6f5e3bcb38`, fresh PR workflows 52166389001 (dev), 52166388890 (WebView2), 52166388971 (candidate), 52166388920 (Windows), 52166388933 (site). All five passed. Final layout artifact 17998456914 verified SHA-256 `fe70dc08dfc465555f820939e65bbfa1862ff1a7b5be5bcb2f61af7bc44e1e7f`; same geometry and all screenshot contents unchanged except two images (visually checked both). Merged `44b06edbc4a99d229c757dcc2b2aaedc8a939de2` after HUD 276 publication, current main drift only PROJECT_CONTEXT.md. Official Scout candidate [Build 371 run 52167174639](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52167174639) qualification and publish-candidate both succeeded. [Published Build 371 release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-44b06edbc4a9), exact target and sequence, non-draft unsigned reporting-candidate prerelease, both uploaded assets independently checked. Candidate ZIP 37,994,562 bytes SHA-256 `68db16096aac0aacc13f80d1fa8746b6b9562a0e2dbc314eac924a82c46ef9fc`; checksum asset SHA-256 `9b0f4bf1947bbf00dee4ef61b0ff29098d71b360c17e1b27854dcfdee313b300`. Now ask Wolf to update directly to Scout 371 + Advanced HUD 276 (369 also has surface fix, but no need to install intermediate). Live Rhino/share acceptance remains outstanding. No reporting authority or actual gameplay changes in #748.

- Owner: CMDR Wolf258 (Michael); Regiment of Imperial Mongrels, official home Diaba, personal system NGC 2546 Sector UZ-G d10-16. Repository: [CMDRWolf258/mongrels-squadron](https://github.com/CMDRWolf258/mongrels-squadron); website: [mongrels-squadron.pages.dev](https://mongrels-squadron.pages.dev/).
- Latest completed feature merge at this checkpoint: PR [#737](https://github.com/CMDRWolf258/mongrels-squadron/pull/737), `56b50984019c7dab27665ea66e712fe91f4ebda8`. On-foot Mission Intelligence uses the existing Mission Control placement and a fourth responsive On-foot HUD Controller card. Scout identifies only explicitly marked settlement/Odyssey missions, shows reported destinations/targets, required counts, deadlines and latest confirmed outcome. Same-system missions first; maximum six visible rows with omission and other/unclassified counts. Exact MissionID matches current backpack stock privately, without IDs, locker data or inferred completion. Travel in a ship retains observed missions but clears current carried-stock evidence; mismatched session, source, system and disconnect fail closed. Other profiles retain their existing Mission Control. See [feature documentation](docs/on-foot-mission-intelligence-2026-12-27.md). Prior [#736](https://github.com/CMDRWolf258/mongrels-squadron/pull/736) added the [three On-foot dashboard cards](docs/on-foot-controller-dashboard-2026-12-27.md); [#735](https://github.com/CMDRWolf258/mongrels-squadron/pull/735) added [Backpack](docs/on-foot-backpack-2026-12-27.md), [#734](https://github.com/CMDRWolf258/mongrels-squadron/pull/734) active Equipment. No capacity/ammo inference or unverified planned gear.
- All eleven Mission Intelligence PR workflows passed, including native Qt, compact readability (192 observations, zero containment/numeric wrap issues), paired controller, phone/tablet at 390/768/1024 px, inspected three new tablet and four compact screenshots, Surveyor, WebView2, site, Scout Windows desktop and both frozen Scout candidates, legacy HUD and Advanced frozen Windows install/rollback. Local journal replay, Scout bridge, overlay transport, controller, operations and mining/Rhino regressions passed. Actual gameplay remains untested.
- **Last verified published Scout Build 365:** [official release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-00f33e2d4f18), [successful official run 52160855700](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52160855700). Exact target `00f33e2d4f18bd459a12f0766a8ebb63d1b70d3c`, non-draft unsigned reporting-candidate prerelease, exact release sequence/commit checked; candidate ZIP 37,988,801 bytes SHA-256 `07a69ed992d059b1138760dbadb863d0cd04498406791554d6c7c19f9899ebec`, checksum asset uploaded SHA-256 `0b243edafdf7ebdea592ad5268177ef437f4d75a78463dfc66bfb30b18b33369`; publish job verified qualification artifact and candidate package checksum; development release 52160855715 also passed. **Last verified published Advanced HUD Build 274:** [official release](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-hud-advanced-38c073e4d9a6), [successful official run 52157854728](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52157854728) (package and publish-approved jobs passed). Target `38c073e4d9a689ef4d6d96a8add99c4d4c81b7e2`, non-draft prerelease, exact build/commit/approved body. Verified all five uploaded assets/digests including public receipt and 16,396,518-byte delta from 259, no Scout runtime changed. Advanced HUD full package 315,771,744 bytes SHA-256 `20acb7daaecc19bd5f8910c544af57953648e33edd1d6bffdd72d22cf4dea2e1`; setup SHA-256 `bc9e2f7d9ddb3b02f0f4751c772d2fbe39380f86d5c6cc141fcc6f9012b4c1f0`; receipt asset SHA-256 `92da77758861d71e24af3ed06d1ab65a2e8ef4eb290c96df47c49ad560b36e2b`. Official publish job verified the receipt and all asset hashes before/after undrafting; independently checked exact GitHub metadata/digests. Actual user update/installation and gameplay not yet tested.
- Previous quality change: PR [#738](https://github.com/CMDRWolf258/mongrels-squadron/pull/738), merged `59760f97468faf9ddb3077c56314fa6f576bbbf2`. Controller ordinary polling is single-flight and pauses while hidden, bounded state-read timeout recovers even from an abort-ignoring fetch; explicit pairing/refresh retains immediate request and exact route safety. PA catalog renders only when active, seven stable list subtrees no longer redraw on unchanged polls. Synthetic baseline 3→1 ordinary pending requests and 35→0 list subtree replacements over five identical renders; actual Chromium regression verifies 1/0 and immediate PA reveal, ACK, cargo change and visibility recovery. All five PR workflows passed: [HUD refinement](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52146810594), [legacy Windows](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52146810552), [Advanced frozen installer/rollback](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52146810660), Surveyor, site. Local Controller, mining browser, feed budget and synthetic server profiling passed. No Scout, mining, saved layout or animation runtime changes. Advanced publication not requested in this checkpoint; still Build 259 and Scout 361 last verified. Legacy main workflow may roll separately; do not infer publication from PR. See [Controller performance pass 1A](docs/controller-performance-2026-12-27.md) for evidence and initial qualification correction. Snapshot profiling found 36 complete Scout copies per controller state in offline fixture (not Windows CPU/FPS); nested mining selections have side effects, so avoid blanket caching or changing live scope/timing.
- Latest quality change: PR [#739](https://github.com/CMDRWolf258/mongrels-squadron/pull/739), merged `2494530fa3449368a6da6e751343e14520fe1479`. Controller PA read-only response reuses the one detached Scout observation, resolves the carrier context and profile options once, preserves local/owner/published/default precedence and leaves commands, event dispatch, route leases and mining selection untouched. Offline synthetic 36→23 complete Scout reads/Controller response, median 3.480→1.158 ms, p95 6.371→2.254 ms; large registry PA assembly 1,203→0 extra full copies. All six PR workflows passed (HUD refinement 52148468441, legacy Windows 52148468434, Advanced frozen install/rollback 52148468454, Surveyor 52148468460, site 52148468445, updater recovery 52148468436). Permanent deterministic parity, identity, response isolation and stale-write tests added to CI. Local Chromium unavailable; GitHub actual browser and Windows qualification passed. [Evidence](docs/controller-snapshot-performance-2026-12-27.md). No in-game perf claim or Advanced release publication.
- Purposeful motion: PR [#740](https://github.com/CMDRWolf258/mongrels-squadron/pull/740), merged `abb9fc9def257d019c1e25f39df7efee82b9aeec` from qualified exact head `361cb47b6ca4ec22a8b62871393a6f097ba13ccd`. 2.4-second green SCAN COMPLETE confirmation and sweep in Exploration Summary's existing system-scan progress instrument, followed by static FSS COMPLETE. One same-system live incomplete→verified complete transition, including omitted pre-completion FSS flag with observed incomplete coverage; no count-only inference, initial/historical/reconnect/profile-reopen replay, correction retrigger or extra vertical space. Native visibility/fit before presenting, four-second pending expiry, System/Off motion settings. Corrected native test exercised valid Exploration motion settings; all nine corrected-head workflows passed (Qt 52149684725, compact 52149684758, WebView2 52149684699, Advanced frozen 52149684707, HUD refinement 52149684693, legacy Windows 52149684689, updater 52149684692, Surveyor 52149684703, site 52149684697). No in-game acceptance or new publication.
- **Qualified pilot-facing source hierarchy:** PR [#742](https://github.com/CMDRWolf258/mongrels-squadron/pull/742), merged `caee0efb02266266f280ccfeac3dc64cfbe9f8b5` from exact head `b88746f3ded32b6856f73640b3d9c16bac6349ce`. Exact OBSERVED/CURRENT/LOCAL SCAN/LOCAL TELEMETRY/JOURNAL OBSERVED labels retain DOM and assistive text, become quiet secondary text on wide eligible headers and assistive-only on compact <=380 CSS px headers. Actual degradation, uncertainty, warning override, active/route, ownership, retained and completion states retain existing explicit chips. Keep Surface navigation, Mining Intel, Mining Session, Cargo Hold and Discovery Alerts banner status styling unchanged during user testing. Remove repeating MONGREL // prefix from non-mining category captions; keep role names, original art, gauges, cue and placement. All 14 synchronized offline templates and existing tests passed locally. Initial head `87eecfd66b310e4f83685fd2b815b93f7d5d2c5c` passed actual compact Windows 192 observations, 0 issues; verified artifact 17991374780 and visually inspected Ship Status, Exploration Summary, Target Intelligence before/after. At 300px Exploration Summary/WANTED target panels each 21px shorter; Ship Status height unchanged. Native three-panel test exposed a string collision with the exact Surface aria-label in shared CSS (not leaked panel); switched CSS exclusions to existing instrument IDs and locally verified actual isolated Survey HTML against the original assertion, with original test retained. All five corrected-head workflows passed: WebView2 52151928705, site 52151928676, compact 52151928715, Qt 52151928766, frozen Advanced candidate 52151928682. [Design/evidence](docs/overlay-source-hierarchy-2026-12-27.md). Last verified public builds Scout 361 / Advanced HUD 259; batch only after official release gates.
- **Qualified Ship Status fuel refinement:** PR [#743](https://github.com/CMDRWolf258/mongrels-squadron/pull/743), merged `a47e8fa0648dbb088bd6fb78c05d58ec1298e8b8` from exact head `b762da0e0b5cb03572ae5f4d4bf9bf3fdfa9015c`. Main tank gauge remains; TOTAL FUEL and RESERVE FUEL occupy the existing six slots in three metric rows. Unknown/zero/inconsistent inputs separated, near-full does not round to 100%; rounded coincident quantities marked approximate. 1.4-second localized green sweep on exact main full, re-arm at or below 95% on the same live verified ship/capacity, no startup/reconnect/mothership/unknown/disabled-motion replay, low warning takes priority. No mining or Scout runtime changes. Local JS/native numeric and motion tests, appearance, combat/AX/on-foot projection, shared styling and syntax checks passed. New native live and actual animation checks plus compact near-full test included; all five exact-head workflows passed (WebView2 52153246616, site 52153246638, compact 52153246711, Qt 52153246630, frozen Advanced 52153246672). [Design/evidence](docs/ship-fuel-instrument-2026-12-27.md). Actual compact artifact 17993755655 downloaded and inspected (300px before/after): after 192 observations, zero containment/numeric wrap issues; main-tank 99% and approximate caption correct; Ship Status panel height unchanged before/after at 300/360/500 normal/stress. No publication or in-game acceptance yet.
- **Qualified Controller flight-deck shell:** PR [#744](https://github.com/CMDRWolf258/mongrels-squadron/pull/744), merged `fb664da446eb1ffdc6362f6c6089faa5cf2d51ba` from corrected exact head `16a9211cdda25ca6e71fef3280a7c0a644ffdcaa`. Existing five workspaces reordered/named FLIGHT DECK, SHIP CONTROLS, DATA DISPLAY, CARRIER COMMS, LOGS & HEALTH. Compact navigation/profile/overlay settings chrome, active pressed state, pending/failure feedback beside six profile buttons (confirmed selection visually by active state), concise connection/disconnected/event-history/display attention header; one tap to existing Connection health with prior sanitized technical detail and focus. No new control, authority, store, endpoint, mining/sync/reporting or Data Display content change. Local controller VM, companion, refinement/AX/on-foot, mining tests and syntax checks passed. Initial browser qualification exposed two stale test assumptions: old main-only fuel label (#743 changed the meaning of TOTAL FUEL) and a private load() function unavailable in the paired browser. Corrected assertions verify the observed main gauge plus unknown total/reserve and the actual ordinary paired status poll, retaining original checks. All five corrected exact-head workflows passed: HUD refinement 52154836179, Surveyor 52154836176, frozen Advanced 52154836184, legacy Windows 52154836195, site 52154836271. Actual artifact 17994396729 downloaded; inspected Combat headers at 390/768 and saved captures also at 1024. No gameplay or publication. [Design/evidence](docs/controller-flight-deck-2026-12-27.md).
- **Qualified Data Display MFD shell:** PR [#745](https://github.com/CMDRWolf258/mongrels-squadron/pull/745), exact head `01d0390930edf994eda363be2bd4a0ea4372ce11`. At <=620 CSS px, full-width phone stack follows existing placement order, scroll chaining at inner limits retained only on phone; wide one-to-four-panel quadrants, primary, saved order/module/layout profiles unchanged. Text-labelled 44px HIDE, FOCUS, RETURN controls, dynamic module names and pressed state, previous stack-scroll restoration, actual resolved AUTO mode indicator (precedence unchanged), no redundant live header branding/slot numbering or fallback source name. Keep all degraded/retained/estimated/partial and record-date warnings; no new runtime authority or route/Scout/mining/reporting changes. Local VM, companion, AX/on-foot, refinement, mining and syntax checks passed. Added browser 320/390/768/1024 display geometry, control/action, scroll-chain/focus and persistence checks plus screenshots; existing engineering inventory/bar checks retained. First head `282dc7e74993d5fa026293863558d6859ea80131` superseded for phone scroll behavior. At second head `8d2ae9cc64ccb9c7bdb8325f9fe06dda486bb890`, HUD refinement 52155917243 passed (actual Chromium MFD geometry, materials, paired profile and polling checks); artifact 17994571919 downloaded and all four shell widths inspected. Visual review identified long labels split mid-word, obsolete glyph/source footer and excessive sparse phone panel height; next head `c4a5eca0c0a99301013f8bcfcbe907d35e2a9730` used shorter EXPLORE, bounded adaptive phone panel heights, concise Layout restore hint and explicit one-line labels. The stricter actual browser test 52156384182 identified remaining label split at 390px (other browser checks passed; sparse System Directory measured ~252px versus former 460px, no width overflow). Final head uses whole-control wrapping, no mid-word breaks in directory/manual task labels, three-column Operations mode buttons at all phone widths; added explicit failing-button diagnostics. Local refinement and syntax passed. Exact-head HUD refinement 52156767291, legacy Windows 52156767220, site 52156767214, and Surveyor 52156767230 completed successfully. Final screenshot artifact 17994971434 downloaded; actual 320/390/768/1024 Chromium captures inspected, directory labels fit and stack/quadrant layouts confirmed. Actual tablet MFD, material geometry, Controller resource budget, and paired profile checks passed. Advanced frozen package run 52156767233 completed successfully (actual installation, rollback, native windows and frozen HUD controls); all five exact-head workflows passed. Squash merged `d161b3aaee8190c8eda8a2daa30fc86c879fd619`. [Design/evidence](docs/data-display-mfd-shell-2026-12-27.md). No physical gameplay test; local Chromium binary missing.
- **Cockpit quality release published:** exact final qualification inventory 17995565045, ZIP SHA-256 `b16fd47ab2a048e1bfcf716d159a662ead4884053e01986e415e881f39cd9d34` verified. Scope `57e31b72a0b4a8711ba3c34f1d950a79c1edb2b4073af386e480bc15ebff8830`; direct Git tree comparison of qualified synthetic merge `e907dfcd48feafffc5bd3c48e1489a39c6784b36` and actual merge differs solely in PROJECT_CONTEXT.md. All native/notices and replacement proof/instructions unchanged; 14 first-party renderer HTML and controller HTML match actual merged sources, first-party HUD bytecode changed; no new dependency. Three executables NotSigned as in previously authorized channel. Existing four retained source/notice releases confirmed. [Exact review](docs/advanced-hud-release-review-2026-12-27-cockpit-quality.md), approval-only commit `38c073e4d9a689ef4d6d96a8add99c4d4c81b7e2`; fresh official [Windows release run 52157854728](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52157854728) passed both package and publication. Official inventory artifact 17994339361 ZIP SHA-256 `10696255ff117958cefe8e3e0e1475efe064c788d967313fcc8f4f3537c272c3` matched GitHub digest; canonical scope exactly equals qualified and approved scope; fresh sequence 274, repeated native installed qualification, publisher review and release staging succeeded. Published Build 274 verified above; Scout 361 remains unchanged.
- Current approval and per-feature evidence: [cockpit quality distribution review](docs/advanced-hud-release-review-2026-12-27-cockpit-quality.md), [exact scope approval](docs/advanced-hud-release-approval.json), approval commit `38c073e4d9a689ef4d6d96a8add99c4d4c81b7e2`. Read newer reviews and source before subsequent approvals; this checkpoint does not substitute for release guards.

- **Scout Dashboard qualified, merged and official Build 365 published:** PR [#746](https://github.com/CMDRWolf258/mongrels-squadron/pull/746), qualified head `5c84817423b944f64aee26ca90c02852d197cbc8`, actual merge `00f33e2d4f18bd459a12f0766a8ebb63d1b70d3c`; exact compare changes solely PROJECT_CONTEXT.md. Presentation-only eight-service readiness bank below instruments/navigation, actionable warnings alone near top, true status distinctions, details/recovery disclosure and existing tab shortcuts; main tank vs total/reserve explicit, unknown/near-full/partial data preserved, stable DOM. No mining, journal, bridge, reporting or credential/update authority changes. Local command deck and desktop fixture suites passed twice. Final exact-head WebView2/Chromium 52160435505, Windows 52160435595, site 52160435552 (existing unrelated HUD travel event scheduling timing assertion failed attempt 1, rerun passed without edits), frozen dev 52160435571 and reporting candidate 52160435513 all passed, PR publishing jobs skipped by design. Qualified capture artifact 17995758119 verified ZIP SHA256 `e027117c00a325c2b73d33b5c277451ebe89cd00d5a2abe82d502d4b407d32c2`; four normal sizes 880/1024/1250/1600 and two stressed captures; screenshots at common sizes pixel-identical to inspected prior captures, 1600 verified, geometry confirms no overflow, service bank height 405→100 / 405→100 / 206→100 / 206→48 px, instruments 35 px earlier. Test harness issues resolved by awaiting disclosure count and stale rendered state without weakening CSP. [Design/test](docs/scout-dashboard-cockpit-2026-12-27.md). Official push: development 52160855715, candidate 52160855700 both passed qualify + publish; site 52160855663 superseded by context-only push site run 52160912264 (passed). GitHub release tag/sequence/exact commit and uploaded assets verified; Scout 365 reporting candidate available, HUD 274 unchanged. No user-machine update or gameplay acceptance yet. Next: Connections/Reporting presentation pass, no mining changes.

## Architecture and decisions to carry forward

- Scout is now a standalone Windows application in `standalone/scout/` (native desktop, Command Deck, local journal/sidecar ingestion, private engineering planner, updater, website/reporting bridge). No required EDMC host. Keep old EDMC/legacy HUD paths compatible where intentional; one active reporting writer and one owner of the production loopback bridge. Do not run simultaneous uploaders or overwrite protected credentials or saved state.
- Advanced HUD lives in `experiments/overlay-renderer/`, reusing the HUD core/controller in `downloads/mongrel-hud/`. Scout loopback state is the observed telemetry source. Advanced windows use bounded, validated local frames and independent saved layouts. HUD Controller and Data Display are different interfaces; preserve existing per-profile placement, scaling, opacity and activity settings. Six profiles: Combat, Surface, Navigation, Exploration, AX, On-foot. Ten-overlay limit per profile remains; all eligible overlays can be configured individually. AX Equipment and On-foot Equipment use the existing target-loadout placement in their respective profiles; Combat still shows target scanner results. On-foot Backpack uses the existing Cargo placement only in On-foot; normal ship cargo and retained mothership behavior remain unchanged elsewhere. The On-foot HUD Controller dashboard reuses the qualified overlay data and exact existing own/targetLoadout/cargo/mission visibility rows. On-foot Mission Intelligence is personal, separate from squadron Mission Control; only journal-confirmed objective facts and exact current tagged stock, no inferred completion or new authority. Do not add a second layout authority or automatically rearrange saved layouts. See [controller profiles](docs/advanced-hud-release-review-2026-12-26-ax-on-foot-profiles.md), [AX target](docs/ax-target-intelligence-2026-12-27.md), [AX equipment](docs/ax-equipment-2026-12-27.md), [AX controller](docs/advanced-hud-release-review-2026-12-27-ax-controller.md), [on-foot status](docs/on-foot-own-status-2026-12-27.md).
- Distribution remains separate Scout reporting-candidate and Advanced HUD channels. Wolf approved verified unsigned Windows packages, prefers the normal squadron-site installers and built-in updates, and should not be told to compile locally. Preserve exact-scope approval, source offers/notices, publisher review, fresh official-main build, digest validation, rollback and the existing publish gates. Confirm successful official run AND exact release metadata/assets before saying an update is available. PR package qualification is not publication. See [distribution architecture](docs/advanced-hud-public-distribution.md); initial historical qualification-only wording in that document is superseded by later exact approvals.
- Engineering is a dedicated Scout page, with Data Display for observed materials and active itinerary. Ship and Odyssey upgrade/modification wishlists, observed grades and exact module/item tracking, materials comparison, engineer assignment and route planning, current ship/fleet observations, and supported EDSY/Coriolis/SLEF build import are implemented. Imported targets are not verified current fittings; unknown or inexact identities remain review-only; don't assume a complete equipment inventory. Wider 7px engineering material bars use existing horizontal space without adding row height. See [engineering planner](docs/engineering-planner.md), [materials](docs/engineering-materials-inventory.md), [Odyssey inventory](docs/odyssey-materials-inventory.md), [bar layout review](docs/advanced-hud-release-review-2026-12-26-material-bar-layout.md).
- Mining is in live user testing, and Wolf reported much better stability after corrections, with rare flicker still possible. Do not make unrelated mining changes while developing new overlays. The former SRV position flicker was distinct from all-overlay reconnect/stall when collecting rig ore. The latter reproduced a partial journal line causing a transient 503; qualified live append now has a short bounded settling retry without extending freshness or accepting future records. Preserve exact-once refinery/transfer accounting, selected body/site scopes and diagnostic guards. See [live ore append continuity](docs/scout-mining-live-append-continuity-2026-12-27.md), [HUD continuity](docs/hud-live-state-continuity-2026-12-26.md), [mining history](docs/standalone-mining-history.md).
- Wolf explicitly wants the ship/cargo overlay to retain the last known mothership details across Elite restarts during extended Rhino operations until verified replacement information arrives. Scoped display-only fallback retains ship/hold/fuel and valid signed transfers; never present it as live/reporting/route authority; different verified ship, death or incompatible scope supersedes it. See [mothership continuity](docs/ship-hold-continuity-2026-12-27.md).
- Personal Cross-PC Sync and squadron deposit sharing are separate permissions. Synchronize personal deposits/centers across all systems using the same verified user/commander, not a special normal-versus-off-system label relative to 10-16. Controller Surface Mining → Report Deposit has “Automatically share newly saved deposits with the squadron”; prior saved records have explicit share controls. Acknowledged archive receipt distinguishes shared, pending, duplicate review and uncertain; never blindly retry ambiguous writes. Private sync is opt-in and is not sharing with the squad. See [personal mining sync](docs/personal-mining-sync-2026-12-25.md), [automatic deposits](docs/automatic-mining-deposit-sharing-2026-12-23.md), and current controller implementation (older descriptions limited to off-system records are historical).
- Preserve explicit user authorization for navigation/clipboard activation, reporting, sharing, Raven and protected Scout credentials. Automatic recovery of already-authorized services must respect real revocation, owner/session scope and uncertain writes. Existing report ownership, payout, save-data and migration safeguards stay intact; do not assert a live service or physical gameplay has passed solely from CI. See [cross-app integration](docs/scout-hud-website-integration-2026-12-25.md), [functional QA](docs/final-functional-quality-control-2026-12-25.md), and [installer recovery](docs/installation-recovery-quality-2026-12-25.md).

## Standing cockpit design principle (owner clarification)

Wolf wants the Mongrel ecosystem to feel like piloting a complex spacecraft, surrounded by purpose-built HUD instruments, multifunction displays (MFDs) and flight/mission controls — not a generic dashboard or diagnostics console. Simplify clutter, not the cockpit experience or useful information density. Preserve the distinctive blue/cyan instrument aesthetic, meaningful gauges/scales, concise tactical data, useful role-specific information and restrained animation/visual flair that communicates meaningful change. Make the pilot's current task, next action, flight status and mission progress the focus; surface relevant secondary information without requiring an extra interaction while flying. Routine provenance, implementation details, connection internals and debugging belong in dedicated diagnostics/details, off to the side. Keep meaningful degraded/retained/estimated status and real actionable warnings explicit, in pilot-facing language, without exposing unnecessary technical internals. Avoid simplistic generic naming such as "Game Controls"; prefer cockpit vocabulary (e.g. Flight Deck, Ship Systems, Mission Systems, Tactical/MFD views) when it accurately describes the existing function. No blanket restyling, unnecessary decorative text, feature removal, saved-layout reset or indiscriminate hiding of meaningful telemetry. Evaluate improvements by usefulness, at-a-glance legibility and cockpit immersion together.

- **Owner-approved motion design:** add creative, meaningful milestone animations as part of HUD refinement (not a separate feature-expansion pass). First example: a brief overlay-wide **SCAN COMPLETE** celebration on System Scan Progress, comparable in prominence to WANTED/WARRANT, only on a newly confirmed live FSS completion in the current visit. Return to normal instruments with persistent completed state. Distinguish FSS complete from full surface mapping; use explicit `FSSAllBodiesFound` / verified `fssComplete`, not rounded percentages, history, reconnect or profile reopen. Mix overlay-wide announcements for rare major milestones with localized sweeps, segment fills, highlights and short transitions for meaningful state changes; commodity-by-commodity refinement, polling, repeated scan stages and other rapid events must not trigger distracting alerts. Honor existing motion settings and reduced-motion behavior; no continuous decorative animations, replays, performance regressions, or hiding urgent information. See the quality review for examples and test gates.

## Next work (owner-approved direction)

Wolf explicitly requested improving the existing ecosystem rather than adding features: performance, human-machine interaction, confusing layouts and unnecessary warnings. See [existing-feature usability/performance review](docs/existing-feature-usability-performance-review-2026-12-27.md) for source/CI screenshot findings, reproduced overlapping Controller reads and bounded work plan. Measured read-side performance passes 1A and 1B are merged and qualified. The first purposeful milestone (#740) is merged and fully qualified. The pilot-facing header refinement (#742) is merged and qualified. Ship fuel clarity and localized full-tank cue (#743) are merged and fully qualified, including inspected compact results. Controller flight-deck shell (#744) is merged and qualified; Data Display MFD shell (#745) is merged and qualified. The approved official Advanced release Build 274 is published and verified; no actual gameplay/Windows CPU benchmark yet. Prioritize:

1. Measured Controller performance pass is complete for the current batch (#738 and #739). Do not continue speculative micro-optimization; remaining mining selection methods may have effects and must retain live scope and authority. Batch Advanced publication using exact approval/release safeguards completed (274).
2. HUD overlay readability, status hierarchy and purposeful motion: quiet redundant routine source tags/decoration, keep meaningful active/attention/degraded/retained/authorization states visible; bounded overlay pass complete for this batch (#740, #742, #743); do not expand without a demonstrated gap. Preserve saved placement and current mining behavior.
3. Controller flight-deck shell (#744) and MFD (#745) complete, qualified and merged; all final captures inspected. The approved official Windows release completed both jobs and release metadata/assets verified; Advanced HUD 274 is published. Then Scout interface/performance pass. [Scout Command Deck source audit and measured baseline](docs/scout-command-deck-quality-audit-2026-12-27.md) is complete; first Dashboard shell/service and fuel clarity pass qualified, merged in PR #746 and published as Scout 365; official metadata and assets verified. Connections/Reporting (#748), HUD management (#749) are complete and published. Activity (#750) qualified and published as Scout 376; Settings (#751) qualified and published as Scout 378, and cross-app Windows/website integration fixtures passed. Exploration and Navigation source reviewed; preserve observed vs retained/qualified distinctions and investigate demonstrated issues only. Owner Rhino/live acceptance is the next meaningful validation; no speculative feature expansion or new release just for review.
4. Scout and cross-app quality: page-by-page UI/status clarity, measured hot-path optimization, end-to-end replay/reporting/recovery and frozen installer/rollback qualification. Stop expanding scope after these four passes; disclose unexpected blockers rather than add speculative work.

Real-world gameplay acceptance remains separately open on Serenity/travel laptop and iPad (particularly AX/on-foot and residual mining flicker); investigate specific reproducible symptoms/logs if supplied. Keep engineering phases 2 and 3 deferred and don't disturb ongoing mining testing. No feature expansion without explicit agreement.

## Workflow for future context updates

Keep the dated current continuation point concise, current and durable. Update **PROJECT_CONTEXT.md** after meaningful completed features, migration/architecture changes, important bugs/owner decisions and development handoffs. Before recommending the next batch, compare it against current main and the completed-work table; mark implementation, release qualification, live acceptance and deferrals distinctly. Refresh the baseline and dispositions when a batch closes. Keep implementation and qualification evidence in linked feature documents and release reviews. Do not promote historical 'next' items without checking whether they are still open. Record exact merges, verified publication status versus pending runs, open gameplay limitations and the next steps; don't copy private journal contents, tokens or personal credentials into GitHub. When starting a new chat, read this section, then actual repository/release state, and continue from the last verified checkpoint. Every user-facing development summary should finish with concrete next steps and clearly distinguish what is implemented, tested, released and still pending. Prefer remote GitHub changes and qualification; don't repeatedly ask Wolf to perform tasks the agent can complete independently.

---

## Historical project reference (October 2026 and earlier)

The following older material remains available for historical and website architecture reference. Where it conflicts with the current handoff or current code, use the current handoff/code. Older version numbers, phase plans, profile counts and deployment instructions are not current.

## Compact Exploration Discovery Log — Scout 1.14.3 / HUD 0.18.3 (October 14, 2026)

- User-approved continuation after PR #221: prioritize first-system candidate and HMC + biological alerts above the newest first-body discoveries. Compact body rows show only the relative suffix (A 1, C A B 2, etc.), not the system repeated for every row. System name appears once in the header.
- Default shows the **latest 10** body discoveries, with older rows counted as collapsed. iPad **Exploration → Exploration Discovery Log** offers **5 / 10 / 15 / All**, persisted to local HUD settings via `/api/discovery-log-limit`; no cloud reads. High-priority rows always remain pinned and visible; new entries pulse subtly for 4 seconds, existing entries on HUD startup do not flash again.
- Scout maintains a bounded **512-event local current-visit** history and separate `explorationAlertCounts` for body/system/HMC kinds, preserved across restarts and cleared on next live arrival. Old pre-upgrade visit logs only know counts for retained entries. `All` shows all currently retained details and labels any older missing rows, never silently claims a complete history.
- Removed two yellow HUD-only footers: DSS Target Director `RECOMMENDATIONS ARE PROVISIONAL · NOT ETA` and Surveyor expedition `SALES NOT RECONCILED TO SAMPLE ORIGIN · DO NOT ADD`. Advisor confidence, non-ETA semantics, biology sales-origin uncertainty, credits and expedition accounting remain unchanged.
- Release gates now exercise 40 Frontier scans, live-count dedupe, restarts, display size/pinning/order/count/controls and legacy HUD/Surveyor coverage in `scripts/test_surveyor_compact_log.py` and `scripts/test-surveyor-log-controller.mjs`. Changes are local to Scout's Surveyor and the Windows HUD/iPad controller; site integration and unrelated overlays remain unchanged.
- Production designation applies only after PR merge plus confirmed Pages and Windows rolling publication.

# Mongrels Squadron Website — Project Context

_Last updated: 2026-10-04_

## Read this first

**AI / developer handoff:** read this file, then inspect the current repository before changing anything. The repository is the source of truth. If this document, memory, an old chat, screenshots, or release notes conflict with current code, **current code wins**.

Never reuse remembered file SHAs. Fetch the current target file immediately before modifying it and use the current SHA.

This is an architecture/handoff guide, not a changelog. Update it after meaningful workflow, permission, storage, integration, navigation, Pathway, campaign, or project-direction changes.

---

## Multi-star first-discovery fix (Scout 1.14.2 / HUD 0.18.2, October 14, 2026)
- Live reproduction: NGC 2546 Sector FD-F b39-0 shows first-discovery body alerts for stars A, B, C but no **first-discovery system** alert. Frontier's primary arrival star can be named `<System> A` with a nonzero `BodyID`; the former detector only accepted ID 0 or the unsuffixed system name. This also left `discoveryStatus` incorrectly at `new_body_candidates`.
- `surveyor.py` shares one strict primary-star classifier for journal alerts and system status. Undiscovered, personally scanned primary `<System> A` (or ID 0 / unsuffixed system name) qualifies for **first-discovery system candidate**. Secondary stars B/C and planets remain **body** alerts; missing/past events do not invent a system claim. `_snapshot` safely repairs already-recorded **live current-visit** misclassified primary-A alert rows, without journal replay, new BGS/expedition credit, or mutation of historical scan data. Alert remains a **candidate**, not a guaranteed first-credit award.
- `mongrel_hud.py` now withdraws the large main Exploration Alerts window if only first-body discovery rows exist. The compact Discovery Log continues to show those body entries.
- Regression `scripts/test_surveyor_multistar_discovery.py`: explicit A/B/C Frontier Scan fixtures; A with nonzero ID, late A, previous discovery A, historic no-alert, persisted current-visit migration, departure clear, secondary-star false-positive prevention, plus major-only window guard. Wired into Surveyor and HUD build release-qualification CI. No Cloudflare requests or additional persistent data storage.
- Versions: Scout **1.14.2** and HUD **0.18.2**, intended as coordinated production bugfix after PR tests, merge, Pages deployment and Windows rolling build are verified.

## Follow-up HUD refinement — Scout 1.14.1 + HUD 0.18.1 (PR #220, October 14, 2026)

- Approved owner refinements, not an Exploration architecture rewrite. Controller Exploration profile now highlights; Faction Alerts, Live Trade Profit Diagnostics, Daily Order Changes, Ship Cargo and Trader's Outpost route selection appear only within the **Combat controller section**; Surveyor/EDDiscovery/biological controls appear only under **Exploration controller**. **Existing saved HUD overlay profile assignments stay customizable and are not moved or reset.**
- Overlay Layout remains available from all profiles. Mission Control's system filter uses large tappable rows. Surface Mining's saved-system browser adds **CLEAR ✕** to empty the search field and immediately show the saved system list without changing the chosen mining destination.
- Trader's Outpost local iPad route selector has **All Routes** (default) and remembered **Custom Selection**, filtering only the local HUD's displayed routes by stable ID. No new Cloudflare reads or changes to published routes. iPad Combat Bounties offers a confirmed local **clear tracked unclaimed** action; no Frontier redemption, bounty run totals or BGS records are changed.
- Body Intelligence now labels **EXOBIOLOGY · DETECTED BIO SIGNALS** and displays an observed count or NONE CONFIRMED, not a species identification claim.
- The primary Surveyor alert overlay presents only **first-discovery system** and **HMC + BIO** alerts, one at a time, prioritizing system discovery with 12-second flashing intervals; it holds the last cue steady when no next major event is queued. The new independent **Exploration Discovery Log** overlay shows all current-visit system/body/HMC alerts, newest first with a compact, subtle 4-second pulse. Scout's per-visit bounded local alert history increases from 16 to 32, clearing on the next live system arrival; historic replay does not synthesize alerts.
- Source: `downloads/mongrel-hud/{mongrel_hud.py,controller.html}`, `downloads/mongrel-scout/{load.py,surveyor.py}`. Added `scripts/test_hud_refinement.py`, `scripts/test-hud-refinement-controller.mjs`, and PR-specific `.github/workflows/hud-refinement-regression.yml`; preserve original Scout/HUD/Surveryor/website CI and rolling HUD production publish gate.
- Versions and release only become production after passing checks, merging PR #220 into `main`, and confirming the Windows GitHub Actions rolling build succeeds. Scout still installs separately per PC; HUD updater updates only HUD.

## Production Surveyor / Exobiology release — Scout 1.14.0 + HUD 0.18.0 (October 14, 2026)

- **Wolf approved production promotion** of the existing merged Surveyor + Exobiology work. No new display or HUD-control redesign belongs to this release. Scout 1.13.16 becomes **1.14.0** and HUD 0.17.23 becomes **0.18.0**.
- Normal Scout website ZIPs: `/api/downloads/mongrel-scout` and `/downloads/mongrel-scout.zip`. Both source lists already include `load.py`, `mission_sync.py`, `surveyor.py`, `surveyor_history.py`, `surveyor_intel.py`, `surveyor_edd_bridge.py`, README, licenses and notices. Cloudflare Pages deploys from `main`. Scout installs separately into EDMC on every Elite PC; never delete the persistent Surveyor SQLite database or EDMC configuration when upgrading.
- Normal HUD release: `.github/workflows/build-mongrel-hud-windows.yml` builds the Windows PyInstaller ZIP and publishes to rolling GitHub release `mongrel-hud-latest`. Production update metadata is advertised **after** successful asset upload. HUD updater verifies SHA-256 and updates only HUD, not Scout; stable site link `/api/downloads/mongrel-hud` redirects to the rolling Windows release. The production build now has a Scout/HUD/Surveyor regression prerequisite.
- Frontier Journal Scan/FSS/DSS/ScanOrganic/CodexEntry/Disembark/SellOrganicData feed Scout's local SQLite Surveyor; Scout local bridge 127.0.0.1:43857 provides HUD data; HUD controller LAN 43858. EDDiscovery WS (6502) and Spansh/EDSM reference are optional, locally requested. **No new Cloudflare reads or raw journal uploads** for Exobiology.
- Current Exobiology functions: 96 published Vista base prices independent of partial 61-species habitat model; all DSS-confirmed genera in one color-coded roster (neutral estimated ranges, cyan exact identified including Codex variants like `Bacterium Bullaris - Gold`, green SAMPLE COMPLETE); single active 3-box sample; genetic spacing with fresh same-body GPS on foot/ship/SRV; body atmosphere, FSS excluding belt clusters; Expedition Carto + biological confirmed sales/provisional values kept separate. Main Surveyor panel stops after DSS mapped and first discovery candidates.
- IMPORTANT uncertainty: biological habitat model incomplete, repeat composition scanner scans might not generate CodexEntry, first footfall does **not** prove first-logged Vista bonus, Genomics sales are not reliably attributed to source bodies, and current two-PC private sync only covers cargo mission requirements, not complete Surveyor journals.
- **Next chat:** Wolf intends follow-up changes to HUD display presentation and iPad controls, plus further implementations. Ask for the specific desired changes; work on latest `main`; do not change unrelated features. Preserve the live mining, BGS, combat, cargo, voice, route, carrier and cross-PC mission pipelines. Test fixtures before merges and avoid repeated installations.

## Project identity

- **Squadron:** Regiment of Imperial Mongrels
- **Commander / Site Admin:** CMDR Wolf258 (Wolf)
- **Official home:** Diaba
- **Repository:** `CMDRWolf258/mongrels-squadron`
- **Production:** `https://mongrels-squadron.pages.dev/`
- **Hosting/runtime:** Cloudflare Pages + Pages Functions + KV-backed server features
- **Theme:** black/charcoal with restrained cyan/blue military/HUD styling
- **Navigation convention:** use **CARRIERS**, not Fleet

The site is both a public squadron presence and a private operational platform: recruitment, Discord integration, member auth, Mission Control/BGS, projects, carriers, trading, PvP, profiles/roster, guides, gallery, Ask the Mongrels, Start Here, and My Pathway.

---

## Development behavior

### Website vs Discord

- **Website = structured source of truth** for applications, profiles, projects, tasking, status, Pathway preferences/progress, campaign state, specialty-training state, and admin workflows.
- **Discord = identity/community + communication + notifications + immediate coordination.**

Do not duplicate structured website workflows into Discord unless there is a clear reason.

### Device support

Wolf uses desktop, phone, and iPad. Member/admin tools must remain practical on all three.

### Implementation rules

- Prefer direct GitHub implementation; Wolf usually does not want manual whole-file replacement.
- Keep progress updates short during multi-step work.
- GitHub commit success does **not** prove Cloudflare deployment. Do not call a feature live/validated unless production is actually checked or Wolf confirms it.
- Avoid base64 image workflows unless truly necessary; prefer normal repo assets.
- Preserve one authoritative state model per domain instead of creating parallel copies of the same data.
- Wolf often reviews a batch of recent features later rather than stopping development after every addition.
- **Bug-fix contract:** when Wolf reports something behaving incorrectly, treat the current intended behavior/configuration as the specification. Fix the mechanism without redesigning the feature, changing defaults, removing configurability, or assuming operator error. If a design change may help, explain it separately and get Wolf's approval before implementing it.
- **Mongrel HUD profile behavior:** per-panel profile assignment is intentionally user-configurable with **Combat / Surface / Both**. Profile-switch bugs must be fixed without changing or hard-coding those assignments unless Wolf explicitly requests a redesign.

### KV/read-efficiency safeguards

- Optimize redundant reads without reducing active feature freshness. Source-of-truth records remain authoritative; caches are disposable derived data only.
- BGS Control Scout Network keeps its 30-second refresh cadence only while that panel is open and the browser tab is visible. It refreshes immediately when reopened/returned to, and still performs the initial page-load refresh.
- Daily Order/Mission Control shared progress uses a derived current-cycle snapshot of manual report records + verified squad totals. The snapshot is valid only while both the current order/cycle fingerprint and the existing HUD mission-progress signal match. Manual report mutations and Scout/Frontier activity invalidate through that signal; order/cycle changes invalidate through the fingerprint.
- The Mission Control derived snapshot has a 10-minute safety expiry and falls back to the original full authoritative calculation if the cache is absent, stale, malformed, or unavailable. Viewer-specific summaries/permissions remain calculated per request.
- Do not optimize by removing refreshes that carry practical situational value, weakening reward/verification correctness, or bypassing Discord/HUD/BGS change pipelines.

### Live SRVSurvey comparison: Codex biological variants and consolidated roster

- SRVSurvey's `PlotBioStatus.onJournalEntry(CodexEntry)` uses Codex category/subcategory and EntryID reference to identify composition-scanned biology, with localized names like `Bacterium Bullaris - Gold`. Our older `_bio_record_codex` required exact `BIO_REFERENCE_VALUES` name and silently discarded that variant. New `_bio_codex_identity` uses case-insensitive **delimited** lookup against known priced species, retains the separate variant, and rejects unknown/geological names. Exact BodyID and local bio evidence are still mandatory.
- Only **CodexEntry** replay may bypass the prior journal digest suppression to repair previously ignored Codex observations; journal/completion/sale events remain once-only. A repeated composition scan without a journal event still cannot be inferred from unrelated telemetry.
- HUD Biological Intelligence now shows active 3-box sampler then **one unified DSS genus roster**. Rows are colored: range-only neutral, species identified cyan, sample complete green with `SAMPLE COMPLETE` alongside price. No separate repeated completed section. iPad mirrors.
- Body Intelligence displays `Scan.Atmosphere` or `AtmosphereType` directly below body classification, including status when no atmosphere type has been observed.
- Tests: `scripts/test_surveyor_codex_variant.py`, plus existing journal, HUD, iPad, price and expedition regressions. Owner still requires coordinated paired test package; do not overwrite normal public installers.

### Vista biological prices decoupled from predictions (full DSN published table)

- Scout `surveyor.py` now carries **96 published DSN/Canonn Vista Genomics base-price entries**, while existing habitat predictions remain 61 curated conditions. New prices include Fonticulua Digitos (1,804,100 Cr), other Fonticulua, Concha, Recepta, Frutexa, Fumerola, etc.
- DSS `genusOverview` uses *unfiltered genus-wide prices* when that genus lacks habitat rules, with conspicuous partial-confidence labeling; must not present as environmentally predicted. Exact ScanOrganic/Codex identification replaces ranges.
- Historical completed species (old SQLite NULL price) and expedition completion ledger NULL price are **revalued read-time**, without modifying saved journaling/sale totals or faking first-logged eligibility.
- Regression: `test_surveyor_bio_prices.py`, CI and private paired packaging quality gate. No new Cloudflare reads or public installer modifications.

### Exobiology specimen workflow + expedition accounting (pending PR)

- Exactly one active incomplete `ScanOrganic` specimen per body. New `Log` for a different species drops former partial record and continues preserving all completed species, without inventing discarded scan credits. Old database snapshots keep a legacy-aware fallback only when no active-ID marker exists.
- New `genusOverview` in Surveyor snapshot: full DSS-confirmed genus roster (not merely four species) with source-limited per-genus Vista base-value min/max. Once Frontier `CodexEntry` identifies a known biological species with an explicit body ID and biological evidence, or `ScanOrganic` confirms species, the genus row becomes exact. CodexEntry is NOT emitted for all previously known repeat composition scans, so never pretend unreported scan identifications are confirmed. Unknown genera remain visible with "range unknown."
- HUD and iPad display one active 3-slot sampler, compact completed list (species/base price, no boxes), then each genus/range in DSS roster. Genetic-range navigation uses the one active sample only.
- Shared existing expedition Start/End adds a **separate** per-species/body SQLite completion-credit ledger, active-session bio estimate (base + conditional first-logged bonus) and confirmed Vista Genomics sales received since session start. Sales cannot be reliably assigned to originating bodies; do NOT add sale credits to estimated completions as though independent, and do NOT erase completed records on sale.
- New Surveyor dashboard bio-expedition section is under cartographic values and **above FSS coverage** so the prior owner's hard footer cut after DSS Mapped / First Discovery Candidates remains intact.
- Tests: `scripts/test_surveyor_bio_workflow.py`, existing Surveyor expedition and bio tests, HUD/iPad tests, mission-sync/site smoke. Public update channel remains untouched until staged paired builds pass.

### Exobiology Live Acceptance fixes (PR #215, October 2026)

- Approved owner findings from NGC 2546 Sector LX-S c17-3 B 7: HUD wrongly kept Bacterium genus candidates after FSS/DSS even though sulfur dioxide atmospheric type was available in Elite; only `Atmosphere` was read and gas names lacked full normalization. Scout Surveyor now retains `AtmosphereType` and `AtmosphereComposition`, normalizes sulfur/sulphur dioxide, preserves prior detailed scan fields on partial AutoScan, and recomputes predictions from combined journal evidence.
- Adds volcanism-gated `Bacterium Tela` (base 1,949,000 CR); no claim of Tela without helium/iron/silicate/ammonia volcanism support. Existing genus/source tables and partial coverage safeguards remain.
- `Scan.WasFootfalled` plus subsequent on-planet `Disembark` or live `ScanOrganic` makes **first footfall indicated**. That is **not guaranteed first-logged bonus**, so HUD/iPad show a conditional estimated 5x total rather than confirmed sale. First-logged cash remains confirmed only by `SellOrganicData`.
- Three-slot graphical progress strip for organic sampling in HUD/iPad. Base, conditional bonus and potential total displayed alongside 1/3, 2/3, 3/3 labels. Same-system/body recent GPS in ship and SRV/Nomad is accepted for *distance calculation*; capturing sample source coordinates stays foot-only.
- `Belt Cluster` records excluded from primary FSS/scanned/mapped/first-candidate body counts while retaining the journal database; example 37 journal Scan records = 31 real bodies plus six asteroid clusters.
- **UI Option B:** original Expedition Telemetry panel stops immediately after `DSS MAPPED` + `FIRST DISCOVERY CANDIDATES`. All lines below (DSS targets elsewhere, external intel, local journal statistics, provisional banners) were removed **only from flight display**, not from the database/diagnostic controller.
- Regression: `scripts/test_surveyor_bio_live_fixes.py` replays sulfur planet, Tela, first-footfall valuation, 31+6 counts. Updated HUD and iPad tests cover sample slots and in-vehicle navigation.
- After merging, do **one coordinated staging Scout+HUD package**; don't disturb production auto-updater/public downloads or ask for repeated installs.

### Surveyor Phase 4 — Callback integration, 60-species model, staged paired builds

- `surveyor.py` now has **60 source-attributed species across ten genera**, including all Tubus/Tussock species, with independently published Vista Genomics base prices. Model `mongrel-habitats-2026-10-stage4-v1`; source details and partial regional/starlight/volcanic coverage in `SURVEYOR_BIO_PREDICTIONS.md`.
- Frontier `Scan.Genuses` and `SAASignalsFound.Genuses` are both accepted; empty later lists do not erase evidence. A live `ScanOrganic` may use fresh, matched same-system on-foot Status to name a previously unknown body, and saves `lastOrganicBodyId` for biological focus.
- **GPS system-scoping correction:** Scout binds `status.systemAddress` when `Status.json` was captured and does not rewrite it on a later journal callback. HUD/iPad range checks require that original system match, plus body name, GPS freshness and radius. Never show a "ready to sample" claim solely because distance is met.
- `scripts/test_surveyor_bio_pipeline.py` runs true Scout status/journal callback functions and real Surveyor SQLite, passes serialized state into actual HUD guidance code, and tests body identity, stale-system positions and sale isolation.
- `.github/workflows/surveyor-test-artifacts.yml` now has owner-only on-demand paired Exobiology builds, gated on regression tests. Scout testing ZIP **must** contain `mission_sync.py` alongside five core/Surveyor .py dependencies. `EXOBIOLOGY_TESTING.md` documents installation and rollback. No production release created.
- Before a live owner test, complete CI and owner-only GitHub Actions artifacts, then coordinate **one** Scout/HUD install on Serenity; don't ask for repeated installations after each incremental merge.

### Surveyor Phase 3A — Biological HUD + iPad UI (merged PR #213)

- Existing `exobiology` snapshot now emits predictions for **40 species across 8 genera**, including Bacterium/Cactoida/Fungoida, using conditionally-applied atmospheres, planet type and gravity; model `mongrel-habitats-2026-10-stage3-v1`. Unknown and volcanism-dependent possibilities remain unvalued, not rejected.
- HUD adds independent `surveyor_bio` panel in Exploration with ordinary visibility/size/profile controls; no behavioral changes to original `surveyor`, DSS, mining or status panels.
- The existing `great_circle_nav` guides the active organic sample's minimum genetic spacing by **measured distance from last captured sample position**, only with fresh, matching on-foot Status. All missing coordinate or body context yields unverified.
- Paired iPad controls show read-only biology previews and optional body selector, which never changes ship nav targets. Vistas sales shown separately from UC.
- Offline tests: `test_surveyor_bio_hud.py` and `test-surveyor-bio-controller.mjs`. Expanded rules tested in `test_surveyor_bio_predictions.py`.
- There is **no released Scout or HUD installer**, changed Cloudflare read volume, or new remote storage yet. Further verified species completeness and paired package testing should precede first owner install. See `downloads/mongrel-scout/SURVEYOR_BIO_PREDICTIONS.md`.

### Surveyor Exobiology biological intelligence (Phase 2, on feature branch)

- Journal-local **23 curated species / 5 genus** compatibility rules plus **15 Odyssey genus sample distances**; source-attributed and versioned `mongrel-habitats-2026-10-stage2-v1`, details in `downloads/mongrel-scout/SURVEYOR_BIO_PREDICTIONS.md`.
- No GPL/AGPL copy of BioScan/StratumFinder. Sources are public species habitat references; internal inference engine uses Frontier Scan class, thin atmospheric gas, Kelvin temperature, gravity, DSS genus confirmation, and sampled species.
- All rule results distinguish *compatible* from *confirmed*. Missing condition => `insufficient_data`; mismatched condition rejects candidate. Unverified parent-star facts, first-footfall and bonus remain unknown. Partial catalog cannot yield exact planet totals.
- Stored existing body properties feed predictions through local Surveyor snapshot; no new Scout ZIP file/module, cloud reads or new HUD panels in this phase. CI: `scripts/test_surveyor_bio_predictions.py`.
- **Owner installation remains deferred** until Exobiology HUD presentation and companion/iPad settings are integrated and verified.

### Surveyor Exobiology foundation (PR #211; staging, not released)

- Frontier journal `SAASignalsFound.Genuses` provides **confirmed genera**, NOT confirmed species. `FSSBodySignals` biological counts similarly do not imply Stratum. Surveyor separately captures genus evidence, per-body `ScanOrganic` Log/Sample/Analyse progression, and `SellOrganicData.BioData` confirmed base/bonus sales.
- `Surveyor.apply` extends the existing commander-scoped, event-deduplicated local SQLite ledger; new `bio_sales` records are distinct from Universal Cartographics sales and do not inflate existing cartographic expedition totals.
- The organic sale event does **not** identify each sold sample's originating planet. Confirm lifetime payout, but keep outstanding estimates unresolved until reconciliation is provable; do not mark species sold by guess.
- On-foot Status coordinates are attached to organic events only after same-system, same-body and timestamp checks; never treat historical journal scans as having known GPS positions.
- `exobiology` is added to the existing Surveyor snapshot. Current biological price catalog is explicitly partial and does not yet supply full BioInsights species prediction; unknown values remain unknown.
- No new Cloudflare storage, outbound journal uploads, downloadable Scout module dependencies or HUD panels added in this stage. Continue with a fully researched/permissioned species rule catalog, prediction refinement, sample compass and iPad controls before coordinating new Scout/HUD releases.
- Offline acceptance: `scripts/test_surveyor_bio.py` in the existing Surveyor CI workflow.

### Mongrel HUD / Scout integration

The local data path is Scout's EDMC HTTPS session → loopback bridge `127.0.0.1:43857` → HUD data model → paired controller `43858` → independent desktop panels. Site data originates at the authenticated `/api/hud/feed`; Scout retains the last successful feed and reports the latest refresh status separately. A failed refresh must remain visible when old data is displayed.

Surface Mining deposits and body + Signal # centers share the curated 10-16 Pages API and its existing authoritative D1 `DB` binding: `/api/mining`, `/api/mining-centers`, `/api/hud/mining-report`, and `/api/hud/mining-center`. The legacy `ten16-api.michael-schroll.workers.dev/api/mining` reader is not a second authority or a write destination. Do not recreate/reseed D1 from a stale local JSON file or an unverified Worker response. Local center storage is an explicitly identified outage cache; a successful center save requires the canonical central record, never synthesized local coordinates.

Controller profile/layout/panel mutations must remain ordered. Evaluate toggle intent against the latest completed mutation; a delayed profile response must not restore an earlier visibility/lock state. Keep every existing panel assignment and default configurable.

Mongrel HUD 0.9.0 controller QoL architecture:
- The desktop companion advertises the stable LAN name `mongrel-hud.local:43858` with mDNS/zeroconf and still shows the raw LAN IP as a fallback. The authenticated Member Portal links directly to that local controller address; the website does not proxy or embed the controller.
- iPad/controller trust is persistent across HUD restarts and upgrades. Successful PIN pairing issues a high-entropy one-year HttpOnly SameSite=Strict cookie; only SHA-256 hashes of trusted tokens are stored in local HUD state. **Pair New Device** must not revoke existing devices. Revocation is explicit through **Forget Paired Devices**.
- The Windows HUD self-updater checks the rolling GitHub release metadata using Windows PowerShell, requires GitHub's SHA-256 asset digest, downloads and stages the ZIP under the local HUD data directory, then uses a temporary PowerShell updater to replace the stopped EXE and relaunch it. Existing `state.json` is never replaced. The relaunch PowerShell process must set `PYINSTALLER_RESET_ENVIRONMENT=1` before starting the new EXE; without it, a PyInstaller one-file restart can inherit the old `_PYI_*` state, reuse the old `_MEI` temp directory, and fail after the old process cleans that directory.
- Release publishing must upload/clobber the new Windows ZIP before changing the rolling release title to the new semantic version; this prevents clients from seeing new-version metadata while the previous asset is still live.
- Updater live-test finding (0.10.1 → 0.11.0): the HUD could close and relaunch but return as the previous version. Treat this as a PyInstaller one-file wrapper/EXE-lock handoff failure, not successful installation. From 0.11.1 onward the PowerShell updater retries the backup/replacement operation while the executable lock clears, verifies the target EXE SHA-256 equals the staged EXE before launch, keeps rollback behavior, and writes local diagnostics to `%LOCALAPPDATA%\\MongrelHUD\\update\\apply-update.log`.
- The HUD updater updates only Mongrel HUD. Mongrel Scout remains a separate EDMC plugin/update path.
- **Scout 1.13.16 private mission sync:** the standalone `downloads/mongrel-scout/mission_sync.py` syncs whitelisted cargo mission requirements through `/api/operations/scout-mission-sync`. Remote operations are bound to the Scout token's ownerId and ownerCommander; the recipient must first have a live Elite `Missions.Active` ID before restoring the details. Terminal missions are tombstoned so a stale PC cannot restore them. Network activity stays off EDMC's journal callback and keeps a durable local retry queue. Ship inventory, trade purchase provenance, raw journal and earnings never sync. Endpoint uses an owner/Commander-scoped bounded KV key with event timestamps; test simultaneous long-running sessions for KV contention before promising strict real-time multi-writer guarantees.
- **Scout 1.13.15 website ZIP contract:** `/api/downloads/mongrel-scout` and the legacy `/downloads/mongrel-scout.zip` ZIP functions must ship `MongrelScout/load.py` together with `surveyor.py`, `surveyor_history.py`, `surveyor_intel.py`, and `surveyor_edd_bridge.py`. The member README and EDDiscovery Apache-2.0 notices/license are included at the ZIP root. Releasing only `load.py` silently disables Surveyor even when the plugin version string is current; smoke tests enforce complete packaging. GitHub source merges alone do not establish Cloudflare Pages deployment.


Mongrel HUD 0.10.0 / Scout 1.10.0 carrier-PA architecture:
- Voice remains **local-only**: Elite journal → Scout loopback bridge → HUD queue → Windows System Speech. No voice text, Commander identity, carrier identity, or speech requests are sent to a cloud TTS service.
- Carrier PA v1 is owner-carrier scoped. Scout persists owner identity from `CarrierStats`; `CarrierJumpRequest` also establishes the owner Carrier ID and adds local `carrier.jump_request` / `carrier.jump_cancelled` events.
- Keep Elite's built-in voices enabled. Each Mongrel PA cue has configurable Min/Max delay and cooldown in the iPad controller so built-in ATC/carrier speech can finish first.
- Voice cues queue serially. Newer lifecycle events cancel stale queued lines (grant cancels request; docked cancels request/grant; undocked cancels delayed welcome; jump-cancel/jump-complete cancel pending jump-scheduled speech). Duplicate triggers are suppressed by cue cooldown.
- v1 carrier cues: docking request (disabled by default), docking granted, docked/welcome, undocked/departure, jump scheduled, jump cancelled, jump complete. Combat voice callouts are a separate future pass.
- Voice configuration lives in the existing local HUD `state.json` and therefore survives HUD self-updates. The HUD updater still updates only Mongrel HUD; Scout 1.11.0 remains a separate EDMC plugin update.

Mongrel HUD 0.16.0 shared dialogue manager / ambient carrier life:
- Carrier dialogue is now website-backed rather than release-only. Site storage key `carrier-dialogue-v1` lives in the CARRIERS KV namespace and is delivered read-only to member HUDs through the authenticated Scout HUD feed.
- Only the exact configured Site Admin account (`ADMIN_USER_ID`) may use the dialogue API. Other members can receive dialogue but cannot mutate the shared library.
- Carriers page now exposes an admin-only Dialogue Manager with carrier/category/audience filters, add/edit/delete, enable/disable, and rarity controls. Rarity weights are Common 6, Uncommon 3, Rare 1.
- Categories: docking request/granted/docked/undocked; jump scheduled/10m/5m/cancelled/complete/cooldown; Hangar Ambient; Concourse Ambient; Concourse Bulletin/News; Concourse Advertisement.
- Audiences: Everyone, Owner, Mongrel squadmate, Visitor. Audience=Everyone combines with the current relationship-specific pool.
- First manager load seeds existing starter personality lines into the shared library so Wolf can see/edit the actual baseline dialogue. Empty initialized profiles remain empty and are not silently re-seeded after deletions.
- HUD shared dialogue takes priority over packaged personality pools when a relevant shared pool exists. If all relevant shared rows are disabled, that pool is silent. If no shared rows exist for the event/audience, the packaged starter pool remains fallback.
- Ambient playback uses Elite/Scout on-foot context: OnFootInHangar => `ambient.hangar` + Hangar PA; station/social-space => combined `ambient.concourse` / `bulletin.concourse` / `advertisement.concourse` + Interior PA.
- Each carrier has shared randomized ambient timing defaults (hangar 120–240s, concourse 90–210s), configurable in the Dialogue Manager. Minimum enforced 45s.
- HUD 0.16.0 adds four local Concourse Voice Ensemble slots. Slot 1 defaults enabled; slots 2–4 default disabled. Every PC can choose installed System/WinRT/Kokoro voices independently. Concourse lines rotate among enabled local voices while shared writing remains identical.
- Manual Bulletin/News and Advertisement lines are live categories now. Automatic website-derived bulletins are intentionally deferred; future engine should build temporary up-to-four-sentence bulletins from approved structured sources (Newsroom, Events, GalNet, BGS conflicts, etc.) and feed the existing concourse bulletin path with editorial/rate-limit rules.
- Smoke coverage was refreshed from stale Scout 1.10/HUD 0.13 expectations to Scout 1.11.1 / HUD 0.16.0, and a dedicated carrier-dialogue smoke test was added.

Mongrel HUD 0.15.0 / Scout 1.11.1 carrier identity and personality foundation:
- Carrier voice logic is no longer Pneuma-hard-coded. The iPad Carrier PA heading is dynamic and identifies the relevant carrier as YOUR CARRIER, SQUADMATE CARRIER, SQUAD CARRIER, or VISITING CARRIER.
- The existing authenticated website carrier registry is now the shared carrier identity source. HUD feed includes registered carrier callsign, learned numeric Elite Market/Carrier ID, name, owner/relationship, official status, and shared HUD personality.
- Scout 1.11.1 appends the player's locally known owner carrier ID/callsign/name to its authenticated HUD-feed request after CarrierStats has identified it. The server uses this only to bind that member's existing registry record to Elite's numeric ID; callsign remains the fallback.
- Carrier registry records now persist marketId and voicePersonality. The carrier editor exposes HUD Personality: Personal Carrier, Professional Carrier, and leadership-only Imperial Mongrels. Official squad carriers can therefore use the Mongrels personality while every member still chooses their own TTS voice, rate, volume, and local-comms character locally.
- HUD resolves carrier relationship at runtime as owner, squadmate, or generic visitor. Registered official carriers use the shared Mongrels personality; registered personal carriers use their selected personality; unknown Fleet Carriers use a restrained generic visitor profile.
- Voice event gating now accepts recognized Fleet Carrier contexts beyond only the player's own carrier. A Mongrel visiting another registered Mongrel carrier is treated as squadmate, never owner. Unknown carriers receive generic visitor dialogue.
- Acoustic room selection also works on other Fleet Carriers; supercruise explicitly forces Remote Radio so stale docking references cannot keep Local Comms active after departure.
- Starter dialogue pools exist for Personal, Professional, Imperial Mongrels, and Generic profiles with relationship-specific docking granted/docked/undocked lines and owner jump lines where appropriate. A short per-carrier/cue anti-repeat memory prevents immediate repetition.
- Existing per-cue phrase editing remains a local hard override. Leaving a cue at its default enables personality-pool selection.
- Spoken carrier destinations now abbreviate procedural system names: HIP systems remain intact; long coded systems collapse to their final token (examples b34-2, d10-16). NGC 2546 Sector UZ-G d10-16 has the explicit spoken alias 10-16.
- Next major phase: expand personality libraries into larger weighted pools (routine/uncommon/rare), add more event/context categories, and eventually centralize editable shared dialogue/theme content for official carriers.

Mongrel HUD 0.14.4 local comms tuning workflow:
- Wolf wants Local Carrier Comms to blend better with Elite's included comms: lower clarity and some radio/static character, but clearly less degraded than Remote Radio.
- To avoid repeated rebuilds for subjective 5–10% audio tuning, 0.14.4 adds a persistent Local Comms character setting with four presets: Clean, Light, Blend, and Gritty.
- Blend is the new default target. Clean preserves the prior studio-like reference; Light adds subtle bandwidth/compression/static; Blend is the recommended Elite-style mix; Gritty is the strongest local-radio treatment while remaining below Remote Radio.
- Changing the Local Comms character from the iPad saves it as the live setting and immediately queues the same Local Carrier Comms announcement sample, allowing rapid A/B comparison without another HUD release.
- Interior PA, Hangar PA, and Remote Radio behavior are unchanged from the accepted 0.14.2/0.14.3 tuning.

Mongrel HUD 0.14.2 carrier-acoustic tuning:
- Wolf's 0.14.1 live test confirmed the profiles were now distinguishable but still conservative. Interior/hangar should sound more reverberant; Remote Radio sounded mainly quieter rather than convincingly transmitted; short link tones before/after were requested.
- 0.14.2 strengthens Interior PA to 55/115/205/335/500 ms reflections and Hangar PA to 80/180/330/520/760/1050 ms with higher wet gains and darker speaker roll-off; Local carrier comms remains the clean reference.
- Remote Radio is tightened to roughly 460–2650 Hz with stronger tanh compression/saturation, slight deterministic carrier texture, a 14 ms slap, and RMS loudness compensation so bandwidth reduction does not simply make it quieter.
- Remote Radio now adds a short two-tone pre-link chirp and reversed-style two-tone post-link chirp with small gaps. These tones are generated locally in the PCM post-process, so all voice providers get the same effect.
- Rolling Windows release published successfully as `0.14.2`. Subjective live tuning remains the deciding test; if needed, adjust wet gains/tone amplitudes rather than changing the role/context architecture.

Mongrel HUD 0.14.1 acoustic audibility correction:
- Live test of 0.14.0 found the four acoustic preview choices could sound effectively identical. The selector/API/profile-routing path was correct; the first PA mix was too conservative and, critically, reflections ended with the dry WAV so there was no audible room tail after the final word.
- 0.14.1 extends PA/hangar output by the longest reflection delay so the room tail remains audible. Interior PA now uses stronger 50/105/175/260 ms early reflections with mild speaker roll-off; hangar PA uses larger 70/155/285/430/620 ms reflections and a slightly darker speaker response.
- Remote radio is strengthened to roughly 380–3000 Hz with more obvious compression/saturation plus a tiny 18 ms slap, while Local carrier comms remains the clean reference.
- iPad test feedback now names the exact manually selected acoustic profile when a test is queued. Runtime status still reports the last role/profile actually used.
- Physical subjective retest required after updating to 0.14.1; use Local carrier comms as the clean A/B reference, then compare Remote radio, Carrier interior PA, and Carrier hangar PA.

Mongrel HUD 0.14.0 / Scout 1.11.0 carrier voice roles and acoustic context:
- Voice identity and acoustic environment are independent. Carrier speech has two persistent roles: `announcement` and `atc`. Docking request/granted/docked/undocked cues use ATC; jump scheduling/countdowns/cancel/arrival/cooldown use Announcements.
- Existing pre-0.14 single-voice settings migrate into both roles on first normalization. The legacy top-level voice identity mirrors Announcements for compatibility; new controller changes persist under `voice.roles.announcement` and `voice.roles.atc`.
- The paired iPad controller exposes separate Announcement and ATC selectors/test buttons plus an acoustic-preview selector. Manual preview can force Remote radio / Local carrier comms / Carrier interior PA / Carrier hangar PA; ordinary cues always choose context automatically at playback time.
- Scout 1.11.0 bumps the local bridge to v8. It normalizes `SupercruiseDestinationDrop` as `travel.destination_drop`, plus `Disembark` / `Embark`, and decodes Status `Flags2` into local on-foot-in-station / hangar / social-space / exterior / planet booleans.
- `travel.destination_drop` stores the target Market ID as `instanceDestination`. Owner-carrier docking, embark and disembark provide fallback owner-Market-ID anchors. Entering supercruise or making an FSD jump clears the instance marker.
- Same system **does not** count as local. Acoustic resolution defaults to `remote_radio` until the state proves the Commander is in the owner carrier's normal-space instance. In that instance the default is `local_comms`; on-foot station/social-space becomes `carrier_pa`; on-foot hangar becomes `hangar_pa`.
- All supported speech providers now produce a temporary local WAV before playback so one provider-neutral post-processing path can apply the room/equipment sound. Remote radio applies roughly 280–3600 Hz communications bandwidth plus gentle saturation/compression; local comms is intentionally clean; interior PA uses short early reflections; hangar PA uses longer/larger reflections. Final volume scaling, synchronous playback and cleanup stay local.
- Kokoro removal now falls back each role independently if that role was using Kokoro.
- The rolling Windows release is `0.14.0`; the GitHub build workflow published the Windows ZIP successfully after the source/controller changes. Scout remains a separate EDMC-plugin download; its Pages `/downloads/mongrel-scout.zip` function packages the current `downloads/mongrel-scout/load.py` + README dynamically.
- Physical flight-test still required: verify `SupercruiseDestinationDrop` Market-ID matching on a real drop at Pneuma, ATC while approaching/docked, Status/Disembark transition into concourse and hangar, and subjective tuning of the four acoustic profiles. Do not claim those physical Elite transitions validated until Wolf tests them.

Mongrel HUD 0.13.0 optional local-neural voice pack:
- Core HUD remains lightweight. Kokoro is an optional per-PC install under `%LOCALAPPDATA%\MongrelHUD\voices\kokoro`; never bundle its model/runtime into the rolling HUD ZIP.
- Paired iPad controls may initiate **Install / Repair / Remove**. The iPad does not receive the model; the Windows HUD downloads and installs it locally on the PC.
- Installer assets are pinned and SHA-256 verified before extraction: sherpa-onnx v1.13.8 Windows x64 shared-MT TTS runtime (`6dffdc715a4465b989446a6105265d2cb345e7101591a17d35534b6758f6e8df`) and `kokoro-multi-lang-v1_0` (`c5f7e2d2caf082bc1d20fb70334a61d99d20b484500aad32e7cf84c128ea3298`).
- Install is staged, validated, then atomically promoted. Failed/interrupted staging must never appear in the voice catalog. Repair performs a fresh verified install. Remove deletes only the optional pack; if Kokoro is selected, voice state falls back to the legacy Windows system default.
- Kokoro provider exposes the 28 English speaker IDs 0–27 with stable voice keys (US female/male and UK female/male). Selection persists as `voiceProvider=kokoro`, `voiceId=<stable key>`, and display-only `voiceName`.
- Playback uses the installed `sherpa-onnx-offline-tts.exe` with the Kokoro model/voices/tokens/espeak data/US-English lexicon, maps the existing PA rate setting to Kokoro speed, locally scales PCM16 WAV output for PA volume, plays synchronously, then deletes the temporary WAV.
- Existing carrier triggers, editable phrases, placeholders, queue ordering, countdowns and cooldown timing remain provider-neutral.

Mongrel HUD 0.12.0 voice-provider architecture:
- Carrier PA voice output is provider-based. Supported providers in this release are `system` (legacy `System.Speech`) and `winrt` (`Windows.Media.SpeechSynthesis`). Keep carrier event, phrase, queue, countdown, cooldown and anti-spam behavior provider-neutral.
- Voice state persists `voiceProvider`, `voiceId`, and display-only `voiceName`. Existing 0.11.x `voiceName`-only selections migrate automatically to the legacy provider with `voiceId = voiceName`.
- WinRT discovery enumerates `SpeechSynthesizer.AllVoices` and targets the returned unique voice ID. Provider discovery failures are isolated so one provider failing does not hide voices from the other provider.
- WinRT playback stays local, applying the existing PA volume/rate controls through `SpeechSynthesizer.Options.AudioVolume` and `SpeakingRate`, synthesizing to a local temporary stream/file, playing it synchronously, then deleting the temporary file.
- The provider interface is the future extension point for optional local neural voice packs. Do not bundle large neural models into the core HUD EXE or couple a future local-neural provider to carrier trigger logic.
- Microsoft controls which installed signed voices WinRT exposes. If Andrew/Ava still do not appear after 0.12.0, treat that as a Windows provider-visibility result to diagnose, not as proof the voices are absent from the machine.

Mongrel HUD 0.11.0 carrier-PA configuration:
- Carrier PA is a separate iPad controller tab from HUD/overlay controls. Do not mix carrier voice settings back into the overlay-layout section.
- Windows System Speech voices are enumerated locally and selectable by name; the current backend only offers voices Windows exposes through `System.Speech.Synthesis.SpeechSynthesizer.GetInstalledVoices()`. Voice selection, volume, and speech rate persist in HUD `state.json`.
- Every PA cue has a locally editable phrase plus per-cue test/reset controls. Supported placeholders are `{carrier}`, `{destination}`, `{pad}`, and `{minutes}`; phrase expansion happens locally at playback.
- `CarrierJumpRequest.DepartureTime` drives local 10-minute and 5-minute departure announcements. A jump cancellation or replacement request cancels stale countdowns before new timers are scheduled.
- Owner-carrier `CarrierJump` starts a configurable ready-for-next-jump timer. Default offset is 180 seconds and the controller permits 0–900 seconds; do not hard-code the practical cooldown as exactly three minutes.
- Future countdown/cooldown entries are persisted as local `voiceSchedule` rows with absolute UTC fire times and sanitized carrier/destination context so a HUD restart can restore still-future announcements. Lifecycle cancellation removes both in-memory and persisted stale cues.

The October 4 integration investigation identified production feed failures with Cloudflare `1102` (resource limits) and mining failures with D1's exhausted daily read allowance. Repeated date formatter construction and repeated schema/backfill work were measurable contributors. Reuse only bounded pure calendar conversions and schema initialization, not authoritative site/mining data. Diagnostics retain the public endpoint, bridge/upstream HTTP status, safe error code, response format, and request correlation ID without tokens, raw response bodies, or private request values.

CI and isolated tests do not establish Windows release readiness. Before publishing, verify authenticated production site data through the running HUD, repeated profile/overlay/lock controls, central center save and fresh-client retrieval, and access to existing deposits. The canonical Pages deposit read must be checked against the existing central records once D1 requests work again. Identify any remaining physical Elite/EDMC test explicitly; do not label a build ready while live quota/API failures remain.

---

## Automated smoke tests

Primary files:
- `scripts/smoke-test.mjs`
- `scripts/smoke-exobiology.mjs`
- `scripts/smoke-pve.mjs`
- `scripts/smoke-pvp.mjs`
- `scripts/smoke-operations.mjs`
- `scripts/smoke-colonization.mjs`
- `.github/workflows/site-smoke-tests.yml`

The workflow runs on pull requests and normal pushes to `main`; commits that only refresh `data/live-bgs.json` are ignored. It can also be run manually.

Current regression coverage includes:
- all shared full-Pathway provider catalogs covered by the main suite remain structurally valid;
- Exploration provider, Assistant context, mount/client wiring, and generic-card suppression;
- Exobiology’s five-route catalog, beginner first task, three-sample genetic loop, Assistant context, shared-provider registration, My Pathway mount/client, and duplicate-card suppression;
- PvE Combat’s five-route catalog, beginner first task, legal WANTED-target lesson, measurable three-kill beginner capstone, Conflict Zone → Daily Orders handoff, Assistant context, shared-provider registration, My Pathway mount/client, and duplicate-card suppression;
- PvP’s five-route catalog, Open/no-combat-logging beginner doctrine, legitimate in-game escape training, Assistant context, provider registration, My Pathway mount/client, and duplicate-card suppression;
- Operations’ five-route catalog, Runner-to-extraction beginner loop, mixed ship/on-foot preparation, phase-transition training, visible naming, Assistant context, provider registration, My Pathway mount/client, and duplicate-card suppression;
- Colonization’s five-route catalog, beginner no-ownership rule, live-project construction-support loop, System Architect claim/shadow and primary-port decisions, Assistant context, provider registration, My Pathway mount/client, duplicate-card suppression, and public Activities-hub status;
- cross-path Engineering Prep mappings point only to real current Trade/Mining tasks and tracked Engineering facts;
- Engineering campaign fact-completed dependency propagation;
- Improve Shields later/persistent Lei/Dweller access reuse;
- Improve Jump Range reuse of First Engineering Win Scout/Felicity/G2 progress;
- Improve Speed & Mobility reuse of Felicity access/reputation;
- Improve Power Distributor reuse of The Dweller reputation;
- Improve Power & Heat reuse of Felicity/higher-grade Power Plant access and its no-engineering/G1/G2/experimental/G3 stopping points;
- Improve Weapon Package package-first flow, multiple stopping points, and family-specific Engineer-access guardrail;
- Community Goal Hauler Prep’s 14 unique steps and survive-and-deliver doctrine;
- Ask the Mongrels query-selected Pathway/campaign/specialty/cross-path context;
- critical Cloudflare Function modules import cleanly and retain `headers()` / `reply()` helpers;
- critical pages/assets are present and wired.

Notable successful runs:
- #5 — Assistant Pathway intent wording
- #13 — Jump Range cross-campaign reuse
- #20 — Mobility/Felicity reuse
- #28 — Community Goal Hauler Prep
- #40 — cross-path Trade/Mining Engineering Prep
- #47 — Power Distributor / The Dweller reuse
- #54 — Power & Heat / higher-grade Power Plant access reuse
- #61 — Weapon Package package-first flow and family-specific Engineer guardrail
- #69 — Exploration full provider and wiring
- #80 — dedicated Exobiology full-Pathway regression suite
- #81 — Exobiology public Activities-hub cleanup with the complete smoke workflow still green
- #91 — dedicated PvE Combat full-Pathway regression suite
- #102 — dedicated PvP full-Pathway regression suite
- #115 — dedicated Operations full-Pathway regression suite and naming guard
- **#126 — dedicated Colonization full-Pathway regression suite**

Smoke tests are a regression safety net, **not** a browser or production test.

---

## Authentication / authority

Discord OAuth is implemented in `lib/auth.js` and `/api/auth/*`.

Access tiers:
1. Public
2. Member
3. Officer
4. Site Admin — intentionally Wolf-only

Important rules:
- `ADMIN_USER_ID` resolves to `site_admin`.
- `OFFICER_ROLE_IDS` drives Officer access.
- `MEMBER_ROLE_ID` drives Member access.
- Authenticated Discord server users without Member role may still have `access:no_access` with `membershipVerified:true` for applicant flows.
- Sessions use signed `mongrels_session` cookies.
- Discord OAuth callback is CPU-budget hardened: normal server-member sign-in resolves identity + guild roles from the single `guilds.members.read` current-member response, falling back to `/users/@me` only when that member response cannot identify the user. The imported HMAC key is cached per warm Worker isolate to avoid repeated key-import cost.
- UI hiding is never a substitute for server authorization.
- Never expose Discord secrets, session secrets, API keys, or hidden IDs.

Important KV bindings:
- **`PROJECTS`** — applications, profiles, onboarding, Pathway preferences/progress, Start Here tasks, Engineering campaigns/facts, CG Hauler specialty state, and related member state.
- **`DAILY_ORDERS`** — private Mission Control/BGS strategy/configuration.

Do not create a new KV namespace casually when an existing binding is appropriate.


### Discord channel naming / rename safety

Current decorated operational labels include:
- 🧪〡system-testing
- 📢〡announcements
- 📅〡squad-events
- 🎯〡mission-control
- 🚨〡faction-alerts
- 📡〡scout-network
- 🏗️〡colonization-jobs
- 🗃️〡colonization-archive
- 💰〡squad-payouts
- 🐺〡mongrel-pursuits
- 🛡️〡combat-escort-requests
- 📚〡training-resources
- ☕〡training-grounds
- 🏛️〡squad-structure
- 📕〡squad-rules

Rename behavior:
- system-testing, announcements, mission-control, faction-alerts, scout-network, colonization-jobs, colonization-archive, and squad-payouts are webhook-bound; renaming the Discord channel does not break the existing webhook connection.
- bot-owned/name-discovered channels must accept their decorated name plus a sensible plain fallback. Squad Events, Training Resources, Pursuits, Combat Escort, Squad Structure, and Squad Rules follow this pattern.
- do not create replacement channels solely because of a label/emoji change; preserve channel IDs/history where possible.

### Trader's Outpost / Trade Intelligence

Primary framework files:
- `trading/index.html`
- `js/trading.js`
- `css/trade-control.css`
- `functions/api/trades/index.js`
- `functions/api/trade-control/index.js`
- `functions/api/discord/interactions.js`
- `lib/trade-intelligence.js`
- `lib/trade-discord.js`
- `scripts/smoke-trade-intelligence.mjs`

Authority / storage:
- ordinary authenticated Members may continue creating and maintaining their own trade posts; Officers/Site Admin retain board moderation.
- the advanced **Trade Operations Control** at the bottom of Trader's Outpost is Officer/Site Admin only; backend authorization is authoritative.
- reuse the existing `TRADES` KV binding. The route board remains `trade-board-v1`; Trade Control configuration is `trade-control-v1`; per-user alert subscriptions use isolated `trade-alert-sub-v1:<routeId>:<discordUserId>` keys.
- do not persist a global Fresh/Aging/Stale label on a market observation. Persist its observation timestamp and classify age against the priority profile of the search/watch/card viewing it.

Priority / freshness:
- four starting profiles are **Critical, High, Standard, Low** and are Officer-configurable.
- no refresh cadence may be configured below **5 minutes**.
- initial Critical defaults: refresh 5 min, Fresh <=30 min, Aging <=90 min, Stale >90 min.
- initial Standard defaults: refresh 60 min, Fresh <=24 h, Aging <=48 h, Stale >48 h.
- Commodity Search defaults to the selected profile's **Fresh through** cutoff rather than silently accepting the full Aging window. Trade Loop Finder is intentionally different: routine Standard/Low loop discovery keeps older candidate markets visible so potentially valuable loops can be identified and sent for scouting.
- routine Trade Loop Finder searches default to **Standard**: <=24 h is classified as fresh, but data older than 24 h is **not hidden**. Older profitable candidates remain ranked and are marked **NEEDS SCOUTING**, including the stale station(s), so leadership can verify them instead of losing visibility into a potentially good loop. The newest available observation always wins per MarketID; a newer Mongrel Scout visit supersedes older Spansh price/supply/demand immediately. **High** (Fresh <=2 h) and Critical remain hard-cutoff profiles for short-lived/high-traffic scenarios such as CG-adjacent loops or rapidly depleted markets.
- profile cutoffs are scenario-specific; the same 73-minute-old observation can be Aging in a CG watch and Fresh in an ordinary route.
- Trade Control presents **Refresh / Fresh through / Aging through** as paired **hours + minutes** inputs while the API/KV model remains total minutes. A minutes entry below 60 combines normally with the hours field (for example, 1 hr + 30 min = 1 hr 30 min). A minutes entry of 60 or more is treated as the duration being entered in that minutes box and **replaces rather than adds to the existing hours** when normalized (for example, 90 min → 1 hr 30 min and 120 min → 2 hr 0 min even if the hours box previously contained another value). On change/save, profile bounds are normalized to the existing backend limits, including the 5-minute refresh floor.
- monitoring priority and alert severity/delivery are separate concepts.

Discord lifecycle:
- development/test destination is **🧪〡system-testing**, channel ID `1552127291234983956`.
- intended production destination is **💰〡trader’s-outpost**, channel ID `1029221573988720722`.
- until Wolf explicitly approves launch, Trade Control remains locked to TESTING; the web UI does not expose the live switch.
- website-owned trade cards use the existing Imperial Mongrels Website bot and tracked Discord message IDs. Edits update the same message instead of posting duplicates.
- ordinary automated cards are created with Discord's suppress-notifications flag and routine edits remain non-notifying.
- each active Discord trade card has **🔔 Alert Settings**. Because a shared Discord message cannot display a different button label to each viewer, clicking it opens a personalized ephemeral panel showing **Alerts Enabled ✓** or **Alerts Disabled** with an explicit Enable/Disable action; no per-watch Discord role is created.
- threshold events should remain visible but silent in the shared trade channel; subscribed users receive the opt-in alert privately. Discord/user notification settings may still prevent delivery.
- old/closed/superseded cards should normally be compacted to short history instead of deleted.
- ordinary Discord conversation in trader’s-outpost is never treated as website data and is never modified by the website.

Market-data direction:
- the framework deliberately separates market observations, priority profiles, watches/searches, route cards, trigger state, and Discord delivery.
- authenticated Members now have **Live Market Intelligence → Commodity Search** on Trader's Outpost. The browser calls the Mongrels backend only; it never queries public galaxy sources directly.
- the interactive search primary is **Spansh station search** through `lib/trade-market.js` and `/api/trade-market/search`. Ordinary commodities use one station-index query with reference system, radius, commodity market-side filters, supply/demand, price, station/carrier types, and an exact market-update timestamp range. Known unique rare-source buys may instead query their fixed source system without radius/age/commodity-index filtering and inspect the source station's returned market locally. All paths normalize returned station-market rows into the Mongrel observation model.
- Spansh market results are locally filtered again for exact pad, carrier, freshness, price, and volume semantics, then sorted for Best Price / Nearest / Freshest / Highest Volume. **Freshest-source precedence is authoritative per MarketID:** when Mongrel Scout has a newer direct station-market observation than Spansh, Scout prices/supply/demand replace the older market row while useful Spansh station metadata such as pad capability, arrival distance, ownership/economy context, and reference-system distance is retained when available. The interactive candidate page is capped; if Spansh reports more matches than the returned candidate page, the UI must mark the result as partial rather than imply exhaustive galaxy ranking.
- the member results UI keeps up to 100 normalized matches from one search, displays **10 results per page**, and can re-sort the already-returned dataset instantly by Best Price, Nearest System, Freshest Data, Highest Supply/Demand, or Shortest Arrival without running another live market query.
- Trader’s Outpost distance presentation is normalized to **at most 2 decimal places in light-years** across live search results, posted trade cards, saved Watch Current Best/Fallback Markets, and Discord Watch cards. Large market threshold inputs (price and supply/demand in live search + Watch editor) use comma-grouped whole-number entry such as `5,000,000` while preserving plain numeric values in API/storage.
- **EDData is no longer the blocking interactive market search source** after repeated production timeouts during Gold/Diaba testing. It remains available for lightweight commodity-catalog data and as a future secondary/cache-feeding source.
- if the live source is temporarily unavailable and matching same-reference-system observations already exist in the Mongrel cache, the backend may return those with an explicit cache-fallback warning.
- every successful search normalizes returned records and merges them into the existing `TRADES` KV under per-commodity `trade-market-observations-v1:<commodity>` records (capped working cache). Source health is stored under `trade-market-health-v1` and appears in Officer Trade Control.
- the commodity picker catalog is fetched server-side from Spansh’s station `field_values/marketplace` vocabulary and cached in `TRADES` under `trade-market-commodities-v1`; this intentionally puts ordinary and **rare commodities in the same selector** using Spansh’s exact display spellings. EDData remains a catalog fallback only. Catalog failure does not block a typed exact-name search. No new Cloudflare binding is required.
- classic unique-source **rare trade commodities** are classified by `lib/trade-rares.js`. When the user is looking to **buy** one of these rares, the reference system is retained only for distance calculation and neither the radius nor market-age cutoff may hide the unique source. The Spansh request omits both distance and `market_updated_at` filters for rare-source buys, and local filtering keeps an older source eligible while still classifying/displaying its true Fresh/Aging/Stale age. Selling a rare still respects radius and freshness because that is a destination-market search. The UI disables the radius field and explains the all-distance behavior for rare-source searches.
- rare commodity aliases are resolved at both the outbound Spansh filter and inbound market-row matcher. In particular, **Soontill Relics / Soontil Relics** are treated as the same commodity, share one cache key, and both spellings are included in the Spansh search vocabulary so a source cannot disappear because one provider uses the alternate spelling.
- known rare production sources may use a deterministic source-system lookup instead of relying on Spansh's galaxy-wide commodity index. **Soontill Relics** is pinned to **Cheranovsky City · Ngurii**: rare-source searches ask Spansh for market stations in Ngurii, then inspect Cheranovsky City's returned market locally for Soontill/Soontil Relics and apply the user's price/supply criteria. The known source is also stored on saved Watch queries so Trade Control can show the location even when there is no current qualifying market observation.
- if Spansh omits a known rare source station entirely, the backend may use the last matching observation from the Mongrel rare-source cache, including legacy alias cache keys, with an explicit warning. This fallback is intentionally labeled cached/stale rather than presented as a fresh live observation.
- rare-source cache fallback also applies when Spansh returns the known source station but **omits the rare commodity row** on that refresh. A normalized live commodity row remains authoritative: if Spansh explicitly reports the rare with supply below the user's minimum (including supply 0), stale cached stock is **not** substituted. This prevents upstream row omissions from making a source flicker while still respecting explicit fresh no-stock data.
- the browser uses the same Soontill/Soontil alias identity for rare UI behavior, so either spelling disables the irrelevant radius control. Trader's Outpost HTML is served with no-cache/no-store headers on Cloudflare Pages to reduce cross-device stale-client drift; JS/CSS assets remain version-busted in the page.

- the member Commodity field is a custom searchable combobox: focus/click opens the list, typing filters exact/prefix/contains matches, keyboard arrows + Enter select, Escape closes, and submit validates against the loaded catalog to reduce spelling mistakes.
- **Mongrel Scout direct market writes are live.** EDMC Market events are stored as one bounded station snapshot (not one KV write per commodity) and can supersede older public observations immediately. The same Scout station cache is consumed by Commodity Search, Saved Watch evaluation, Trade Loop Finder, managed-loop reevaluation, and the CG solver so those tools do not disagree about which source is freshest.
- **Saved Watches are now enabled for Officers/Site Admin only.** After any successful Commodity Search—including a zero-match search—leadership can use **Save as Watch** to persist the full normalized search query, priority, Discord-publish preference, creator, and lifecycle state in the existing `TRADES` KV under `trade-watches-v1`. Regular Members cannot create/manage watches through the UI or API.
- The Save/Edit Watch dialog exposes the watch criteria directly before persistence: name, commodity, buy/sell side, reference system, radius, price threshold, minimum supply/demand, pad, Fleet Carrier mode, exact max data age, monitoring priority, preferred ranking, and Discord-publish preference. Officers can therefore tighten/loosen thresholds without rerunning the source search first.
- Officer Trade Control lists saved watches and supports **Edit**, **Run Now**, **Load Search**, **Pause/Resume**, and **Remove**. Edit updates the existing watch in place instead of creating a duplicate; query changes reset evaluation state/current-best data so automation starts cleanly from the new criteria.
- **Scheduled Watch evaluation is enabled.** GitHub Actions wakes the protected internal endpoint every five minutes (offset from the top of the hour); the endpoint evaluates only active watches whose current priority profile is due. Current default cadence is Critical 5m / High 15m / Standard 60m / Low 360m and remains Officer-configurable through Trade Control with a 5-minute floor.
- evaluator batch defaults: up to 6 due watches per wake, processed two at a time, with an 8-second live-market timeout per watch. Deferred watches remain due for a later wake. The endpoint uses `TRADE_WATCH_CRON_TOKEN` with `SCOUT_DISCORD_CRON_TOKEN` as the existing-secret fallback.
- each successful evaluation stores last attempt/success, next nominal due time, match count, the **top 5 ranked qualifying markets**, current preferred market, source/partial state, and a meaningful transition baseline. Ranking follows the Watch’s saved preference (price / distance / freshness / volume). Recorded transition types are **baseline**, **condition_met**, **condition_cleared**, and **best_market_changed**. A failed lookup records an error but preserves the previous successful market shortlist.
- **ranked replacement-market promotion is enabled:** if rank #1 stops qualifying but another shortlisted/result market remains, the next result automatically becomes `currentBest`, the Watch/Discord cards update their fallback list, and the existing `best_market_changed` transition can alert subscribers. Website and Discord Watch cards both show the full saved fallback set #2–#5.
- **first-pass BGS enrichment is enabled for Spansh market results.** The station search already carries station controlling faction, controlling-faction state, station/system economy fields, and station metadata update time, so these are normalized into each market observation without extra per-result API calls. Live result cards, saved Watch Current Best/fallbacks, and Watch Discord cards can display that context.
- BGS/ownership freshness is deliberately tracked separately from market freshness. `market_updated_at` answers “when was price/stock seen?” while station `updated_at` is treated as the best currently available proxy for “when was controller/state/station metadata seen?”. This is not treated as proof that ownership itself changed at that timestamp.
- **Infrastructure Failure is a first-class low-price trade signal for the entire `Metals` commodity category**, not only Gold. Gold, Silver, Palladium, Cobalt, and any other Spansh market entry categorized as `Metals` receive the same signal when the Watch/search direction is **buy from station** and the station controlling faction is in Infrastructure Failure.
- Infrastructure Failure metal signals always keep the real supply and buy price visible rather than applying a hidden stock threshold; the user's Min Supply criterion determines what quantity is meaningful for that search/Watch.
- ownership-change blind spot policy: if an Infrastructure Failure metal opportunity is detected but station controller/BGS metadata is missing, older than 24 hours, or lags the market observation by more than 24 hours, the result is marked **Ownership needs confirmation**. We do not silently assume a stale controller still owns the port. MongrelScout is the planned first-party source for closing this blind spot with newer station-controller observations.

- evaluator writes are optimistic: if an Officer edits/pauses a watch while its external lookup is running, the stale result is not applied to the changed watch.
- saved Watch cards show last check, next due, match count, current best market, ranked fallback markets, errors/warnings, and last meaningful transition; Officer **Run Now** forces an immediate one-watch evaluation for validation.
- Discord Watch cards show the full saved fallback set **#2–#5** beneath Current Best when all five ranked markets exist, matching the website’s top-5 Watch intelligence.
- **Automated Watch Discord cards are enabled in the current testing channel.** Active Watches with Discord publishing enabled own one silent website-managed card in the configured Trade channel. Routine evaluations edit that same card in place with criteria, match count, current-best market, freshness/priority context, and watcher count. Paused / website-only / removed Watches are compacted rather than leaving stale interactive cards.
- Watch cards use the existing per-item **Alert Me** subscription system. Discord interactions recognize both ordinary Trade posts and saved Watches. The private settings response clearly shows **Alerts Enabled ✓** when subscribed. Removing a Watch clears its alert subscriptions.
- meaningful Watch transitions create a separate **silent channel alert** and DM only the members subscribed to that specific Watch. Alertable transitions are **condition_met**, **condition_cleared**, and **best_market_changed**. Baseline creation and routine same-market refreshes never alert. Transition detection returns a new event only once, preventing repeated alerts on unchanged evaluator passes.
- Officers/Site Admins have a **Test Alert** action on active Discord-enabled Watches. It requires confirmation, uses the exact same silent-channel + subscriber-DM delivery helpers as real alerts, and is unmistakably labeled **TEST ALERT**. It deliberately does **not** mutate evaluator state, baseline, match count, current-best market, last-transition, or normal alert history.
- Watch Discord automation remains routed to **🧪〡system-testing** until Wolf explicitly changes Trade Control to production. **not yet enabled:** BGS-specific search/Watch filters or automatic alerts when BGS state changes without a market-rank transition. Cross-source Spansh/Mongrel Scout promotion and direct Scout market writes are now enabled.
- future market-source changes must not require Trader's Outpost UI/card code to know whether an observation came from Spansh, EDData, MongrelScout, or another adapter.

### PvP Bounty Board Discord integration

Channel:
- preferred Discord channel: **💀〡bounty-board**
- plain `bounty-board` remains a fallback.
- optional explicit override: `DISCORD_BOUNTY_BOARD_CHANNEL_ID`
- existing Imperial Mongrels Website bot + `GUILD_ID` are reused; no new Cloudflare resource.

Authority and lifecycle:
- website `/pvp/#bounty-board` remains authoritative and member-only.
- creating a website bounty saves the bounty first, then creates one Discord card.
- editing a bounty edits the same Discord message using stored `discordMessageId` + `discordChannelId`.
- **Active → Claimed → Complete** updates the same card; Claimed/Complete cards remain in Discord as contract history.
- explicit website Delete removes the tracked Discord card after the website record is removed.
- Discord sync failure never rolls back the website bounty.
- Discord tracking metadata is stored on the BOUNTIES record: message/channel ID, last sync timestamp, last error.
- normal member API responses hide Discord IDs and expose only linked/sync-health state.

Discord card:
- target Commander, reward, optional system/location, contract terms, proof requirement, poster, expiration.
- status colors: Active red, Claimed amber, Complete green.
- **View Bounty Board** link returns to `/pvp/#bounty-board`.
- no pings and no Discord-side claim button in v1; the website status remains authoritative.
- no automatic pinning and no channel creation/rename.
- required permissions: View Channel, Send Messages, Embed Links, Read Message History.

Primary files:
- `lib/bounty-discord.js`
- `functions/api/bounties/index.js`
- `scripts/smoke-bounty-discord.mjs`

### Squad Payouts Discord visibility

Channel:
- **💰〡squad-payouts** is webhook-bound through `DISCORD_SQUAD_PAYOUTS_WEBHOOK_URL`.

Public payout board behavior:
- Squad Payouts uses **two separately tracked persistent Discord messages** so the funding systems are visually and operationally distinct:
  - **💰 Squad-Funded Rewards** — Regiment treasury total, squad payout requests, and squad-funded outstanding balances;
  - **🐺 Personal Job Rewards** — individually funded work with recipient, amount, named payer, payment state, and job/reward description;
- Discord tracking state is version 2 under `discord-rewards-v1`: `summary` tracks the squad-funded message and `personalSummary` tracks the personal-job message independently.
- **Squad Treasury** totals remain squad-funded only. Personal/member-funded obligations must never inflate the Regiment treasury balance;
- **Personal Job Rewards** is explicitly labeled **Separate from the Squad Treasury** and uses a stacked recipient/amount → Paid by/Status → job-description layout for clarity;
- member-funded entries in `OWED` and `PAYMENT_SENT` states are public on the board; `PAYMENT_SENT` is shown as awaiting recipient confirmation;
- personal rewards are grouped by payer + recipient + source job so repeated verified reward entries do not create noisy duplicate lines;
- individual Discord payout-request cards remain reserved for the existing squad-funded collection-request lifecycle;
- member-funded payment actions now refresh the Discord board immediately when the payer marks **SENT** or the recipient confirms **PAID**;
- the member-funded payment authority model is unchanged: only the recorded payer can mark sent, and only the reward recipient can confirm receipt.

Rationale:
- leadership/member-funded jobs should be visible so the squad can see that personal work is being rewarded;
- payer attribution keeps personal obligations transparent without making them look like Regiment treasury debt.

Primary files:
- `lib/reward-discord.js`
- `functions/api/rewards/member-payments.js`
- `scripts/smoke-reward-discord.mjs`

### Mission Control Daily Orders and reporting

Member-facing Daily Orders live under `/operations/#daily-orders`.

Primary files:
- `js/daily-orders.js` — authenticated order loading and Officer/Site Admin editor.
- `js/daily-orders-v2.js` — compact member rendering grouped into expandable system cards.
- `css/mission-control-orders-v2.css` — member card/reporting layout.
- `functions/api/operations/orders.js` — private current-order document.
- `functions/api/operations/order-reports.js` — member structured reporting and squad aggregation.
- `scripts/smoke-daily-orders.mjs` — focused regression coverage.
- `js/wolf-bgs-publish.js` + `css/wolf-bgs-publish.css` — site-admin reviewed-preview queue and explicit BGS Control → Daily Orders publisher.

Current member UX:
- collapsed system cards show system, priority/basic task context and squad progress;
- expanded cards keep full briefing/orders beside the relevant report block on desktop and stack reporting immediately below on narrower layouts;
- INF reporting uses +2/+3/+4/+5 reward counters;
- bounty-voucher, profitable-trade and exploration-data orders use a shared M Cr reporter with direct numeric entry plus quick −5/−1/+1/+5/+10 controls;
- trade reporting records **profit**, not gross cargo sale value; exploration reporting records the Universal Cartographics sale value; bounty reporting records vouchers actually redeemed for the ordered faction;
- War/Civil War reporting uses Low/Medium/High CZ wins, optional failure details, Solo/Wing mode and Combat Bonds redeemed;
- one shared wing CZ instance is one result regardless of participant count;
- an individual wingmate disconnecting/leaving is not a failed CZ if at least one Mongrel remains and the shared instance is won;
- failed/abandoned or full-instance-disconnected CZs subtract their difficulty weight from net squad CZ progress;
- current starting CZ weights are Low 1.0, Medium 1.3, High 1.6;
- Blitz can exceed its nominal benchmark and remains visibly open rather than becoming a stop condition.


BGS Control publishing:
- generated live-system tasks carry explicit kind/faction/amount metadata through the base preview, conflict layer and contribution-options layer;
- Wolf explicitly queues reviewed system previews; generating or changing a preview never publishes by itself;
- queued snapshots show when the underlying preview changed and can be refreshed before publishing;
- one confirmed publish replaces the current Daily Orders set and deliberately starts a new `cycleId`;
- published orders carry `source:"wolf-bgs"`, faction, kind and reporting metadata into Mission Control;
- Mandalore is always excluded from the publish queue;
- the existing Officer/Site Admin Daily Orders editor remains a manual fallback and preserves the structured metadata on edits.

Report storage uses the existing `DAILY_ORDERS` binding. The current order document has a `cycleId`; member reports are stored per cycle + order + Discord user so simultaneous CMDR reports do not overwrite one another. Officer edits preserve the current cycle; a publisher that omits the current cycle ID begins a new progress bucket. Old report keys remain available for later history/calibration work.

---

## Navigation / information architecture

Canonical navigation behavior:
- `js/site.js`
- `css/navigation-v2.css`

Public groups:
- Start Here
- Activities
- Command
- Resources
- Community
- Join Us
- logo = Home

Learning / resource architecture:
- **Activities** = discovery: “what do I want to do?”
- **My Pathway** = personalized progression: “what should I practice next?”
- **Mongrel Field Manual** = learning/reference umbrella at `/guides/`.
  - Guides = learn an activity / understand why.
  - Reference Database = exact mechanics and dense lookups.
  - Glossary = terminology and acronyms.
  - **Mongrel Toolbox** = curated external sites, apps, databases and specialist community tools; URL remains `/guides/resources/`.
- **Member Portal → Quick Links** is navigation to member tools, not another training/resource library.
- Resources top-level menu remains; submenu wording is **Learn & Look Up** plus **Build & Tools**.
- Command → Coordination includes Combat Escort Network.
- Do not create a separate Training Hub page unless the architecture is deliberately changed later; Discord training-resources should route into the Field Manual rather than duplicate it.

Authenticated member menu:
- My Pathway
- Member Portal
- My Profile
- Sign Out

Responsive behavior:
- **>=1281px:** normal desktop navigation
- **1061–1280px:** compressed but fully visible navigation
- **<=1060px:** compact `MENU` drawer

Compact drawer uses **focus mode**: one open top-level group hides siblings, owns the scrollable drawer, and keeps its summary sticky. Closing it restores the root list.

Legacy:
- `js/navigation-v2.js` is only a compatibility shim;
- canonical behavior belongs to `js/site.js`.

The latest 1061–1280 tablet/iPad compression is implemented but not yet production-validated by Wolf.

---

## Ask the Mongrels

Primary files:
- `functions/api/assistant/index.js`
- `lib/assistant-context.js`
- `lib/assistant-pathway-context.js`
- `js/mongrel-assistant.js`

The Assistant is **read-only**. It may explain current member state but must never claim to mark Pathway/campaign/specialty progress complete or to change squad/site data.

### Navigation help

`lib/assistant-context.js` owns a query-selective navigation map. Current destinations include Carrier Coordination/Registry, Projects, Daily Orders/Mission Control, Member Portal/My Pathway/Profile, PvP Bounty Board, Trader's Outpost, Roster, Rules, Ship Catalogue, Engineering/Mining/BGS/PvP guides, Reference/Field Manual/Glossary, Start Here, and Recruitment.

Use trusted server `{label,href}` values for Related buttons; the model should not invent arbitrary links.

Useful anchors include:
- `/operations/#daily-orders`
- `/projects/#project-list`
- `/carriers/#carrier-directory`
- `/carriers/#carrier-coordination`
- `/pvp/#bounty-board`
- `/about/#squad-rules`

Carrier-loading navigation convention:
- desktop/tablet: **Command → Carrier Coordination**
- compact: **MENU → Command → Carrier Coordination**
- member alternate: Member Portal → Carrier Coordination → Open Carrier Board
- create: New Coordination Post → Activity: Loading

### Mission Control filtering

Mission Control system data is query-filtered before being sent to the Assistant. An empty filtered subset does **not** mean Mission Control has no systems. Preserve authoritative totals and selector metadata.

Faction-presence wording such as “what systems our faction is in,” “where are we present,” “territory,” and “footprint” should return an active-presence subset while preserving the authoritative total.

### Personalized My Pathway context

`lib/assistant-pathway-context.js` gives query-selective, read-only access to the authenticated member's own Pathway data.

Recognized concepts include:
- current Pathway assignment/task/step;
- PvE Combat assignment/task/step, including PvE, NPC combat, bounty-hunting and Conflict Zone wording;
- PvP assignment/task/step, including duel, player-combat, Open-combat, wing-PvP, and fixed-weapon-practice wording;
- **Operations** assignment/task/step, including Operation Runner, Merc Coin, Hard Operation, scenario-choice, and multi-role wording;
- **Colonization** assignment/task/step, including colony/colonisation, construction, primary-port, colony-build, and system-claim wording;
- Exploration assignment/task/step, including survey/deep-space/neutron-route wording;
- Exobiology assignment/task/step, including exobio, bio survey, Genetic Sampler, Vista Genomics, biological signal, and biological heatmap wording;
- Engineering Campaign Planner and all six current Engineering campaign goals;
- Engineering Prep / cross-path Engineering questions;
- Community Goal Hauler / hostile-hauling/interdiction/escape-drill wording.

When selected, `modules.pathway` can contain:
- selected activities, priority, experience, play style, and current goal;
- relevant full-route assignment progress/current task, including PvE Combat, PvP, Operations, Colonization, Exploration, and Exobiology;
- optional Engineering Prep attached to the current Trade/Mining task;
- active Engineering campaign goal/ship/progress/next step/stopping-point state;
- query-selected Community Goal Hauler Prep state.

Rules:
- only read the signed-in member's own state from `PROJECTS`;
- My Pathway/Campaign Planner/specialty UI remain authoritative;
- Assistant may explain but never write completion;
- CG Hauler state is loaded only for clearly relevant wording;
- preserve query selectivity to control prompt size/monthly AI usage.

### Operations naming boundary

The Elite Dangerous feature is **Operations**. Its persisted My Pathway ID remains `surface` only for backwards compatibility with saved preferences/progress. The separate ID `operations` means **Squad Operations** / Mission Control / Daily Orders. Keep query matching specific enough that the two concepts do not collapse into one another.

---

## Start Here

`/start/` answers: **“What is one useful thing I can do next?”** It is intentionally lower-overwhelm than My Pathway.

Primary files:
- `start/index.html`
- `js/start-tasks.js`
- `css/start-tasks.css`
- `functions/api/start/tasks.js`
- `lib/start-tasks.js`

Storage:
- `PROJECTS`
- `start-daily-v1:<local date>:<ownerId>`

Rules:
- Member/Officer/Site Admin only;
- categories derive from Pathway preferences;
- daily tasks never change Pathway progress;
- task types: Activity Task, Challenge, Squad Opportunity;
- maximum 3 reveals/category/local day, server-authoritative;
- revealed choices remain saved in the daily carousel;
- BGS/Squad Operations may include Mission Control opportunities but Daily Orders remain authoritative.

Wolf visually validated the daily-task cards/carousel.

---

## My Pathway — core model

Primary files:
- `pathway/index.html`
- `css/pathway.css`
- `css/pathway-activity-sections.css`
- `js/pathway.js`
- `js/pathway-full-routes.js`
- `functions/api/pathway/preferences.js`
- `functions/api/pathway/assignments.js`

Storage:
- preferences: `pathway-preferences-v1:<ownerId>`
- progress: `pathway-progress-v1:<ownerId>:<activity>`

Experience values:
- `new` → Beginner
- `some` → Developing
- `comfortable` → Experienced
- `experienced` → Veteran / Mentor

Task statuses:
- Complete
- Already Know / Have This
- Skip for Now
- pending/reopen

Only Complete and Already Know earn progress. Skip does not; skipped work resurfaces after untouched pending work is exhausted.

Assignment types:
- Learn
- Build
- Demonstrate
- Challenge
- Wing / Team
- Teach / Mentor

### Activity collapse UX

The right-hand **Your Pathway** area uses compact `<details>` sections. Current full-route categories are:
- PvE Combat
- PvP
- Operations
- Colonization
- Anti-Xeno
- Background Simulation
- Mining
- Trade & Hauling
- Carrier Logistics
- Engineering & Shipbuilding
- Exploration
- Exobiology

Rules:
- collapsed by default;
- category header controls expansion;
- multiple categories may remain open;
- each route renderer owns its own loading/visibility/content;
- `js/pathway-full-routes.js` suppresses the old generic preview card whenever a matching full-route section is visible;
- do not introduce another controller that forcibly shows route roots.

A previous regression was caused by accidentally removing shared `headers()` / `reply()` helpers from `functions/api/pathway/assignments.js`; smoke tests guard them.

Lasting beginner design rule:
> **Do → observe → compare → understand → optimize → lead/teach**

Avoid hiding hours of prerequisite work inside one early assignment.

---

## Full Pathway providers

`functions/api/pathway/assignments.js` hosts shared provider/progress behavior.

Current full providers:
1. Anti-Xeno — `ax-v2`
2. BGS — `bgs-v1`
3. Mining — `mining-v1`
4. Trade & Hauling — `trade-v2`
5. Carrier Logistics — `carrier-logistics-v1`
6. Engineering & Shipbuilding — `engineering-v1`
7. Exploration — `exploration-v1`
8. Exobiology — `exobiology-v1`
9. PvE Combat — `pve-v1`
10. PvP — `pvp-v1`
11. Operations — `operations-v1` (persisted activity ID remains `surface`)
12. **Colonization — `colonization-v1`**

### Anti-Xeno
- Scout School — Vulture
- Interceptor Academy — Chieftain
- Interceptor Hunter — Basilisk
- Guardian Systems — AX Specialist
- Hellhound Development — Hunt, Lead, Teach

### BGS
- Foundations — Read Before You Push
- Operator — Execute With Precision
- Strategist — Shape the Board
- Lead/Mentor — Plan, Calibrate, Teach

Critical doctrine: mission **INF = mission influence reward ticks/pips, not faction influence percentage**. Mission Control remains authoritative for live squad BGS instructions.

### Mining
- Mining Foundations — First Full Loop
- Efficient Miner — Find the Bottleneck
- Advanced Extraction — Core/Subsurface/Surface
- Rhino Field Operations
- Mining Specialist — Scout/Compare/Support
- Mining Lead — Survey/Coordinate/Teach

### Trade & Hauling v2
- Trade Foundations — Build, Haul, Discover
- Route Runner — Learn What Makes a Route Good
- Medium-Pad Specialist — Access Over Raw Capacity
- Strategic Hauler — Move What the Pack Needs
- Market Specialist — Verify, Benchmark, Adapt
- Logistics Lead — Plan, Coordinate, Teach

Trade participates in carrier loading/unloading, but carrier ownership/movement/tritium/jump planning/staging belong to Carrier Logistics.

### Carrier Logistics
- Carrier Foundations — Join the Operation
- Carrier Crew — Load, Move, Unload
- Cargo Coordinator — Stage, Measure, Control
- Movement Planner — Jumps, Tritium, Timing
- Carrier Logistics Lead — Plan, Recover, Teach

Carrier ownership is optional.

### Engineering & Shipbuilding
- Engineering Foundations — Improve One Ship
- Engineer Network — Unlock, Gather, Pin
- Role Builder — Make the Whole Ship Agree
- Combat Systems — Weapons, Defense, Core Tradeoffs
- Ship Architect — Diagnose, Test, Refine
- Engineering Mentor — Review, Explain, Teach

Engineering route cycling stays within the selected experience band:
- Beginner → Foundations only
- Developing → Role Builder / Engineer Network
- Experienced → Ship Architect / Combat Systems / Role Builder
- Veteran → Mentor / Ship Architect

### Exploration

Primary files:
- `lib/pathway-exploration.js`
- `js/pathway-exploration.js`
- shared provider registration in `functions/api/pathway/assignments.js`
- mount in `pathway/index.html`

Routes:
- **Exploration Foundations — Leave, Survey, Return**
- **Surveyor — Read the Route, Not Just the Destination**
- **Deep-Space Navigator — Range, Neutrons & Recovery**
- **Discovery Specialist — Scout With a Purpose**
- **Expedition Lead — Plan, Recover, Teach**

Progression moves from the safe complete exploration loop through survey efficiency, neutron/remote recovery, purposeful discovery/scouting, and expedition leadership/mentoring.

**Boundary:** Exploration supports travel/discovery and may encounter biological signals, but it does not absorb Exobiology.

### Exobiology

Primary files:
- `lib/pathway-exobiology.js`
- `js/pathway-exobiology.js`
- shared provider registration in `functions/api/pathway/assignments.js`
- mount in `pathway/index.html`
- focused regression suite: `scripts/smoke-exobiology.mjs`

Routes:
- **First Bio Survey — Find, Sample, Sell**
- **Field Surveyor — Read Terrain & Signals**
- **Efficient Naturalist — Find the Time Sink**
- **Target Specialist — Hunt Biology With a Purpose**
- **Expedition Bio Lead — Survey, Coordinate, Teach**

Progression intent:
- Beginner learns the complete loop: practical ship + Artemis/Genetic Sampler → select a landable bio body → DSS heatmap + terrain → visual field search → three genetically distinct accepted samples → surface safety → Vista Genomics sale → repeat independently.
- Field Surveyor develops heatmap/terrain judgement, repeatable search patterns, species-dependent sample-spacing judgement, movement-mode choices, and multi-species management.
- Efficient Naturalist measures the whole stop, uses a biological-detour rule, improves landing choice, optimizes the complete three-sample sequence, and learns when to relocate or abandon a poor search.
- Target Specialist uses candidate intelligence, ground-truths predictions, documents repeatable field reports, adapts after evidence, and turns findings into squad-useful reconnaissance.
- Veteran/Mentor route focuses on survey objectives, group roles, adaptation, report quality control, mentoring, and debrief.

Important guardrails:
- do not hard-code one universal colony spacing distance; it varies by organism/species, so use Genetic Sampler feedback;
- Exobiology is its own full provider even though it naturally complements Exploration;
- first-path teaching prioritizes a complete find/sample/sell loop over credits-per-hour optimization.

### PvE Combat

Primary files:
- `lib/pathway-pve.js`
- `js/pathway-pve.js`
- shared provider registration in `functions/api/pathway/assignments.js`
- mount in `pathway/index.html`
- focused regression suite: `scripts/smoke-pve.mjs`

Routes:
- **Combat Foundations — Scan, Fight, Cash In**
- **Bounty Hunter — Pips, Position, Pressure**
- **Conflict Zone Specialist — Survive the Battle**
- **Combat Specialist — Diagnose, Adapt, Sustain**
- **Combat Lead — Coordinate, Recover, Teach**

Progression intent:
- Beginner uses a rebuy-safe ship, confirms legal WANTED targets before firing where local law applies, practices active pip management and fight selection, learns to disengage before destruction is inevitable, returns/cashes bounty vouchers, then completes a short independent three-kill bounty session.
- Bounty Hunter measures an honest session, improves fire-group logic, proactive pip rhythm, useful time-on-target, purposeful subsystem targeting, and sustained-session resource management before testing one measured change.
- Conflict Zone Specialist audits for sustained pressure, stays integrated with friendly pressure, prioritizes useful targets, maintains battlefield awareness, increases difficulty deliberately, practices wing focus/recovery, and checks **Daily Orders / Mission Control** before assuming a CZ result helps current BGS/squad strategy.
- Combat Specialist uses a repeatable difficult benchmark to separate applied damage, defensive failure, resource limits, and technique problems; changes one measured issue and retests it.
- Veteran/Mentor route focuses on objective/stop-condition planning, target calls, focus fire, recovery, mentoring, and debrief.

Important guardrails:
- no particular combat hull is mandatory; the Ship Catalogue provides Mongrel examples, not gates;
- beginner progression prioritizes control, legality, pips, target choice, survival, and return before damage optimization;
- PvE teaches NPC combat and squad combat operations. PvP is a separate Pathway because human-opponent prediction, range control, matchup knowledge, Open survival, and organized PvP require their own progression.

### PvP

Primary files:
- `lib/pathway-pvp.js`
- `js/pathway-pvp.js`
- PvP learning guide: `guides/pvp/index.html`
- shared provider registration in `functions/api/pathway/assignments.js`
- mount in `pathway/index.html`
- focused regression suite: `scripts/smoke-pvp.mjs`

Routes:
- **PvP Foundations — Survive, Fight, Learn**
- **Duelist — Range, Pips & Pressure**
- **Precision Fighter — Aim, Prediction & Weapon Application**
- **Wing Fighter — Focus, Comms & Mutual Support**
- **PvP Lead — Plan, Command, Teach**

Core doctrine:
- Open Play is the squad standard;
- combat logging is not an escape technique;
- beginners use a rebuy-safe learning platform rather than being forced into one meta hull;
- controlled squadmate drills teach pips, movement, legitimate disengagement, and debrief before random hostile encounters become the main teacher;
- later progression develops range control, precision application, matchup diagnosis, focus fire, concise comms, leadership, and mentoring.

Field Manual structure:
- foundations and rebuy-safe learning platform;
- Open-play awareness and interdiction survival;
- active SYS / ENG / WEP pip management;
- movement, boost purpose, lateral/vertical thrust, and short FA-Off use;
- range control and weapon application;
- shields, cells, module protection, heat, and Silent Running;
- legitimate low-wake / high-wake disengagement with an explicit no-combat-logging standard;
- build diagnosis, controlled duels, wing focus fire/comms, matchup adaptation, leadership, and a quick troubleshooting reference;
- links back to My Pathway, the PvP hub/Bounty Board, Engineering Guide, Ship Catalogue, and Rules & ROE.

### Operations

Primary files:
- `lib/pathway-operations.js`
- `js/pathway-operations.js`
- shared provider registration in `functions/api/pathway/assignments.js`
- visible catalog label in `functions/api/pathway/preferences.js`
- personalized Assistant integration in `lib/assistant-pathway-context.js`
- mount in `pathway/index.html`
- focused regression suite: `scripts/smoke-operations.mjs`

Routes:
- **Operations Foundations — Launch, Adapt, Extract**
- **Multi-Role Operator — Ship, Foot & Transition**
- **Scenario Specialist — Pick the Right Job**
- **Hard Operations Specialist — Sustain Under Pressure**
- **Operations Lead — Brief, Adapt, Teach**

Progression intent:
- Beginner learns the complete Runner loop: choose a manageable scenario → prepare both ship and suit/on-foot capability → deploy → handle a real phase transition → recover/redeploy if needed → extract → verify reward → repeat independently.
- Multi-Role Operator develops ship-role discipline, on-foot objective discipline, explicit handoffs, redundancy, and mixed-phase bottleneck diagnosis.
- Scenario Specialist builds breadth across multiple scenario types, matches squad capability to mission demand, chooses Easy/Hard for evidence-based reasons, and ties Merc Coin or training goals to scenario choice.
- Hard Operations Specialist uses a repeatable benchmark, manages whole-run resources, keeps role discipline under pressure, identifies the first repeatable failure mode, changes one major variable, and retests or deliberately changes difficulty/scenario.
- Veteran/Mentor route plans sessions, assigns primary/secondary roles and redundancy, adapts the plan, recovers the squad, mentors another operator, and preserves useful debriefs.

Important naming / architecture guardrail:
- user-facing feature name is **Operations**, never the legacy “Surface Operations” label;
- `surface` remains the persisted activity ID only for backwards compatibility;
- `operations` remains the separate **Squad Operations** / Mission Control / Daily Orders activity;
- literal uses of “surface” in unrelated domains (surface mining, planetary surface travel, etc.) remain valid.

### Colonization

Primary files:
- `lib/pathway-colonization.js`
- `js/pathway-colonization.js`
- shared provider registration in `functions/api/pathway/assignments.js`
- personalized Assistant integration in `lib/assistant-pathway-context.js`
- mount in `pathway/index.html`
- focused regression suite: `scripts/smoke-colonization.mjs`

Routes:
- **Colonization Foundations — Join a Build, Finish a Loop**
- **Construction Operator — Supply, Stage, Close**
- **System Architect — Claim With a Purpose**
- **Colony Developer — Build a System, Not a Pile of Sites**
- **Colonization Lead — Plan, Coordinate, Teach**

Progression intent:
- Beginner joins a real current project, understands the claim/primary-port/construction loop, uses an existing suitable ship, sources only what the build still needs, contributes cargo through the correct construction interface, verifies the requirement changed, observes the next state, then repeats the support loop independently.
- Construction Operator manages accurate requirement snapshots, sensible load splitting, optional carrier staging, live multi-hauler updates, bottleneck diagnosis, and clean closeout/handoff.
- System Architect defines system purpose, evaluates the candidate system, performs or shadows the claim sequence, compares primary-port choices, drafts the first build sequence, reality-checks logistics burden, and produces an actionable squad brief.
- Colony Developer chooses one measurable development goal, records a baseline, selects one build or operational intervention, measures the result after activation, and preserves evidence/uncertainty for later decisions.
- Veteran/Mentor route plans a staged colony project, assigns logistics/scouting/construction/reporting work, tracks the live bottleneck, adapts the plan, mentors another Commander, and preserves a useful debrief.

Important guardrails:
- **ownership is not required for beginner progression**; supporting another Mongrel's active colony is a valid learning path;
- current in-game construction requirements beat old screenshots, estimates, or planned future needs;
- Fleet Carriers are optional logistics tools, not mandatory extra handling;
- primary-port and build-sequence decisions should follow the colony's actual purpose rather than prestige;
- economy/system-stat effects can be moving or partially opaque, so later development emphasizes observed results over false certainty;
- Projects & Events is the natural coordination surface for live colony work.

---

## Engineering Campaign Planner

Framework files:
- `lib/engineering-campaign.js`
- `lib/engineering-campaign-data.js`
- `lib/engineering-campaign-shields.js`
- `lib/engineering-campaign-jump-range.js`
- `lib/engineering-campaign-mobility.js`
- `lib/engineering-campaign-distributor.js`
- `lib/engineering-campaign-power-thermal.js`
- `lib/engineering-campaign-weapons.js`
- `functions/api/pathway/engineering-campaign.js`
- `js/engineering-campaign-planner.js`
- `css/engineering-campaign-planner.css`

Storage:
- `PROJECTS`
- `engineering-campaign-v1:<ownerId>`

Pacing rule: never hide a multi-hour/day prerequisite chain inside an ordinary-looking task. Partial improvement is valid. No-engineering/G1/G2/G3 can all be legitimate stopping points when the measured problem is solved.

Dependency principles:
- facts completing a node unlock downstream work exactly like manual completion;
- later/permanent access may prove earlier prerequisites were satisfied;
- never force experienced Commanders to reconstruct historical counters when a later access milestone already proves the chain;
- generic setup stops at **assess current state → choose useful stopping point → map dependencies**;
- material planning occurs only after the goal-specific module/blueprint choice is known.

Six audited campaigns are implemented:
1. **Improve Shields** — useful G2/G3 Shield Generator phase; reuses Dweller/Lei access; G2 is a valid stop.
2. **Improve Jump Range** — G2 Increased Range FSD first; reuses Felicity/First Win; experimental and G3 are separate optional jobs.
3. **Improve Speed & Mobility** — G2 Thrusters first; Felicity reuse; fly/test before experimental/G3.
4. **Improve Power Distributor** — diagnose SYS/ENG/WEP behavior; The Dweller reuse; G2/experimental/G3 stops.
5. **Improve Power & Heat** — test module priorities first; Power Plant G1/G2/experimental/G3 only if the measured problem remains.
6. **Improve Weapon Package** — treat hardpoints as one package; layout-only stop, representative G2 test slice, optional experimentals, full G2 rollout, selective G3. Engineer access is deliberately weapon-family-specific.

### Campaign Planner UI

My Pathway → Engineering hosts a collapsed **Campaign Planner** above the Prep Tracker.

Inactive state:
- compact selector for the six audited campaigns;
- asks for ship and specific problem/goal;
- visible history capped at 4;
- paused campaigns Resume;
- completed campaigns Reopen;
- Remove from History archives instead of deleting shared facts.

Active state:
- one next step at a time;
- progress meter;
- trusted resource links;
- permanent-access shortcut buttons where safe;
- counter steps open the Prep Tracker;
- compact step history with correction actions;
- Pause Campaign;
- goal-aware Take-the-Win copy.

Plain-language explanatory label is **Why this is a separate step**.

`js/engineering-campaign-planner.js` and `js/engineering-prep-tracker.js` synchronize through `mongrels:engineering-campaign-updated`.

**Development direction:** the six-campaign Engineering expansion block is intentionally paused. Do **not** continue adding Engineering campaigns by default. A whole-ship / Ship Architect campaign remains a later candidate after broader Pathway coverage exists.

---

## Engineering Prep Tracker / cross-path prep

Current numeric facts:
- `trade.markets-visited-distinct`
- `trade.black-markets-used-distinct`
- `mining.ore-mined-total-tonnes`

Visible milestones:
- 50 distinct commodity markets for Lei Cheung preparation;
- 5 distinct black markets for The Dweller preparation;
- 500 tonnes mined for Selene Jean's meeting requirement; this does **not** imply Selene is fully unlocked.

Prep Tracker supports quick adds, exact actual progress, and Set / Correct Total.

Primary cross-path files:
- `lib/pathway-engineering-prep.js`
- `lib/pathway-engineering-prep-facts.js`
- `js/pathway-engineering-prep.js`
- `functions/api/pathway/assignments.js`
- `functions/api/pathway/engineering-campaign.js`

Rules:
- relevant Trade assignments may optionally record **genuinely new** commodity markets toward Lei Cheung;
- relevant Mining assignments may optionally record **actual ore mined** toward Selene Jean;
- never auto-award unique markets, black markets, tonnage, or similar prerequisites from ordinary task completion;
- the Commander explicitly records what actually happened;
- optional Engineering prep does not complete, score, block, or modify the source Pathway assignment;
- resetting/changing the source activity route does not erase the shared Engineering fact;
- Ask the Mongrels may explain current-task overlap but remains read-only.

---

## Community Goal Hauler Prep — Trade specialty

Primary files:
- `lib/pathway-cg-hauler-prep.js`
- `functions/api/pathway/cg-hauler-prep.js`
- `js/cg-hauler-prep.js`
- `css/cg-hauler-prep.css`
- mount in `pathway/index.html`

Storage:
- `PROJECTS`
- `specialty-cg-hauler-v1:<ownerId>`

Core doctrine:
> **The win condition is survive and deliver. Killing the attacker is not required.**

This is nested inside **My Pathway → Trade & Hauling**, not a separate top-level provider.

Status semantics mirror Pathway: Complete/Already Know earn credit; Skip does not; untouched pending work comes before skipped work; specialty progress is independent of the main Trade route.

The 14-step progression moves from a real existing hauler and baseline through survivability/power/heat, pips/boost, high-vs-low-wake planning, interdiction response, controlled squadmate escape practice, busy-system awareness, pressure docking, escort/comms, contingency planning, and a hostile-delivery capstone.

---

## First Engineering Win

Optional Start Here onboarding. It can appear even if Engineering is not selected and stops nagging after completion/dismissal.

Implementation:
- `lib/engineering-campaign-data.js`
- `/api/pathway/engineering-campaign`
- `js/first-engineering-win.js`
- `css/first-engineering-win.css`
- `start/index.html`

Current code contains **18 small steps**.

Default target:
- FSD G2 Increased Range;
- range-focused experimental as a separate small job;
- replot/test a familiar trip.

UX:
- one current step;
- progress meter;
- Done / Already Did This;
- Undo Previous Step, including after final completion;
- Hide this starter.

The Felicity path includes dedicated Deciat/Open safety guidance: rebuy, protect exploration data, high vs low wake, preselected escape system, minimize Meta-Alloy exposure, optional Mongrel escort.

Wolf validated the card and Undo behavior on phone, but not the complete in-game sequence.

---

## Squadron Announcements

Primary files:
- `announcements/index.html`
- `css/announcements.css`
- `js/announcements.js`
- `functions/api/announcements/index.js`
- `lib/announcements-discord.js`
- `lib/discord-webhook.js`
- `scripts/smoke-announcements.mjs`

Architecture:
- the website is the authoritative announcement record; Discord is the delivery surface;
- announcements are member-only on the website;
- initial authoring authority is **Site Admin only**;
- storage uses the existing `PROJECTS` KV binding under `announcements-v1`;
- drafts are private to Site Admin;
- published announcements are visible to members and publish through the dedicated `DISCORD_ANNOUNCEMENTS_WEBHOOK_URL`;
- editing a published announcement updates the tracked Discord message rather than creating a duplicate;
- if the tracked Discord message was removed, a later sync may recreate it;
- archiving preserves the website record and leaves the Discord historical post intact;
- archived announcements are read-only until restored;
- changing the configured announcements webhook creates future/tracked delivery in the newly configured channel; do not assume an old-channel message can be edited by a different webhook.

This is the first feature in the broader Squad Communications direction. Future Events, Rules, Training Resources, Squadron Structure, role/job selection, and similar communication surfaces should reuse this source-of-truth + delivery pattern when appropriate rather than creating parallel Discord-only records.

## Gallery Contributions / Moderation

Primary files:
- `gallery/index.html`
- `js/gallery.js`
- `css/gallery-contributions.css`
- `functions/api/gallery/index.js`
- `functions/api/gallery/image.js`
- `functions/media/gallery/[file].js`
- `lib/gallery-submissions.js`
- `scripts/smoke-gallery-submissions.mjs`

Architecture:
- The existing curated `data/gallery.json` + repo image archive remains intact.
- Authenticated Member / Officer / Site Admin users may submit screenshots from the Gallery page with drag/drop or file picker.
- Submission metadata uses the existing `PROJECTS` KV binding under `gallery-submissions-v1`; do not create a second public Gallery database.
- Image bytes reuse the existing private R2 bucket currently bound as `EVENT_IMAGES`, stored under the separate `gallery/` prefix.
- Daily upload limit is **10 submissions per Discord user per UTC day**. Approved, rejected, and still-pending submissions all count because the limit is on uploads, not publications.
- Accepted source formats: PNG, JPEG, WebP. Browser source limit: 25 MB. Files already <=8 MB upload directly; larger files are resized/compressed to WebP before the server hard 8 MB limit.
- Every submission starts `pending`. Only Officer / Site Admin may approve or reject.
- Pending images are not public media. The submitter and leadership preview them through authenticated `/api/gallery/image?key=...`.
- Public `/media/gallery/<file>` checks current submission state and only serves an R2 object when its submission is `approved`.
- Approved member submissions merge into the existing public Gallery filter/grid/lightbox at runtime; the lightbox credits the submitting CMDR.
- Gallery page order is intentionally visitor-first: hero → public image archive → member submission tools → leadership review → Site Admin published-member-image management. Do not move the upload drop zone above the public Gallery.
- Leadership review happens on the Gallery page and may correct title, caption, and up to three controlled tags before approval, with an optional review note.
- Rejected images are removed from R2 after the rejected state is persisted; the metadata record remains so the submitter can see the result and the upload still counts toward that day's limit.
- Post-approval removal is **Site Admin only**. Officers may approve/reject pending submissions but cannot remove an already-approved image. Site Admin removal first marks the record `removed` (immediately unpublishing it), then deletes its R2 object and preserves lightweight submission/review/removal history; it continues to count toward the original daily upload quota.
- Controlled Gallery tags currently include AX, BGS, Carriers, Colonization, Combat, Community, Engineering, Events, Exobiology, Exploration, Mining, Operations, PvP, Scenic, Ships, and Trade.
- Current KV/R2 concurrency is appropriate for squad scale. If the upload quota ever needs strict high-concurrency enforcement across many PoPs, move quota accounting to a serialized store rather than pretending KV is strongly consistent.

## Frontier Activity Diagnostics

Primary files:
- `functions/api/frontier/admin-events.js`
- `js/wolf-bgs-frontier-diagnostics.js`
- `css/wolf-bgs-frontier-diagnostics.css`
- `wolf-bgs/index.html`
- `scripts/smoke-frontier-diagnostics.mjs`

Behavior:
- Wolf BGS Control → Verification Review includes a **Site Admin-only Stored Frontier Activity** diagnostic panel.
- The panel reads the production Frontier event store (`frontier-bgs-events:<userId>`) and is intentionally read-only.
- Connected CMDR selector shows each account's last successful Sync time; the selected member summary also shows latest journal-event timestamp, last known system, and total stored-event count.
- Recent stored events are shown independently of Daily Order and reward state. A stored event can exist with **No Daily Order Match**, which proves Scout collected it even if it did not attach to an active order or generate a reward.
- Trade rows expose commodity, tons, sale value, profit, average purchase price, cargo provenance, BGS trade eligibility, explicit eligibility reason, system, station, station faction, and any Daily Order match.
- Diagnostics currently returns up to 300 most-recent stored events for the selected connected member; client filters by activity type and system.
- Only `site_admin` may call `/api/frontier/admin-events`; there are no write methods on this endpoint.
- Important diagnostic distinction: **stored Frontier evidence → order match → reward obligation** are three separate stages. Never infer missing stored evidence solely from a missing reward or verification row.

## Scout Board refresh resilience

Primary client/API:
- `js/scout-jobs.js`
- `functions/api/operations/scout-jobs.js`

Behavior:
- Scout Board performs background refreshes, but a transient GET failure must **never replace an already-rendered good board with an unavailable/empty state**.
- The last successful payload remains visible and the status line reports that live refresh is delayed.
- Automatic polling uses recursive `setTimeout` with a single in-flight request guard and short failure backoff instead of overlapping `setInterval` requests.
- GET requests use a 20-second client timeout.
- Frontier account lookup is non-critical for Scout Board rendering; if it fails, the API falls back to the authenticated session identity rather than failing the board request.
- If the initial request itself fails and no good payload exists yet, the normal Scout Board unavailable state is still shown.

## Announcements images / R2

Primary files:
- `functions/api/announcements/index.js`
- `functions/api/announcements/image.js`
- `functions/media/announcements/[file].js`
- `lib/announcement-images.js`
- `lib/announcements-discord.js`
- `js/announcements.js`
- `css/announcements.css`

Behavior:
- Site Admin may attach one optional image to each announcement through drag/drop or file browse.
- PNG/JPEG/WebP sources up to 25 MB are accepted by the browser; files over the 8 MB server limit are resized to max 2400 px and compressed to WebP before upload.
- Reuse existing private R2 binding `EVENT_IMAGES`; announcement objects use the `announcements/` prefix. No new Cloudflare resource is required.
- Draft image previews are authenticated through `/api/announcements/image?key=...` and are not exposed through the public media route.
- Published or archived announcement images are served through `/media/announcements/<file>` only when the R2 key is attached to an announcement in published/archived state. This public URL is required for Discord embed image rendering.
- Replacing/removing a saved image deletes the old managed R2 object after the announcement record is updated. Deleting a draft cleans its saved image. Abandoning a newly uploaded unsaved image attempts to delete the temporary R2 object.
- Published announcement edits continue editing the same tracked Discord webhook message; the embed image is added, replaced, or removed with the same edit.
- Website announcement cards display the attached image with `object-fit:contain` so banners and screenshots are not aggressively cropped.

## Combat Escort Network

Primary files:
- `escort/index.html`
- `js/combat-escort.js`
- `css/combat-escort.css`
- `lib/combat-escort.js`
- `lib/combat-escort-discord.js`
- `functions/api/combat-escort/index.js`
- shared Discord interaction endpoint: `functions/api/discord/interactions.js`
- focused regression suite: `scripts/smoke-combat-escort.mjs`

Storage / authority:
- Existing `PROJECTS` KV is reused under `combat-escort-requests-v1`; no new Cloudflare resource is required.
- The website record is authoritative. Discord delivery/update failure never rolls back a saved request or member response.
- Member/Officer/Site Admin may create requests.
- Request owner, Officer, or Site Admin may Complete or Cancel an open request.
- Request owners cannot volunteer as their own escort.

Request fields:
- title
- system
- optional destination / area
- timing
- urgency: Routine / Priority / Immediate
- objective
- optional notes
- responder state

Responder lifecycle:
- `I Can Help` → `available`
- `On My Way` → `on_my_way`
- `Stand Down` removes that member's response
- Complete/Cancelled requests retain history but no longer accept responses.

Discord:
- One live Discord message per Escort Request; edits happen in place as responders/status change.
- Existing Imperial Mongrels Website bot and existing `/api/discord/interactions` endpoint are reused.
- Channel discovery accepts `🛡️〡combat-escort-requests`, `combat-escort-requests`, or `combat-escort-request`.
- Optional exact override: `DISCORD_COMBAT_ESCORT_CHANNEL_ID`.
- Every request card keeps persistent website shortcuts: **New Escort Request** → `/escort/#request-form` and **Open Escort Network** → `/escort/`. Open requests show these alongside responder controls; Complete/Cancelled history cards retain the two shortcuts after response controls disappear.
- One persistent **Combat Escort Network** launcher card is maintained in the Discord channel and stored under `combat-escort-discord-launcher-v1` in `PROJECTS`. It is edited/recreated instead of duplicated.
- Launcher pinning is intentionally manual. The bot maintains/edits the persistent launcher message but never changes its pin state; leadership controls whether it stays pinned.
- Cards never ping roles automatically in v1. Pursuit-based notification opt-ins remain a future layer so activity interest does not imply notification consent.
- Required channel permissions: View Channel, Send Messages, Embed Links, Read Message History. No pin-management permission is required.

Member surfaces:
- dedicated member page at `/escort/`
- Member Portal primary card + Quick Access link
- Ask the Mongrels navigation knows how to direct members to the Escort Network.

## Squad Rules / ROE Discord Integration

Purpose:
- The website `/about/#squad-rules` remains the authoritative full Rules & ROE source.
- Discord **📕〡squad-rules** gets one concise persistent summary card with **View Full Rules & ROE** linking back to the website.
- Existing legacy embeds from RIMM/Carl Bot are not managed or deleted by the website bot. Wolf may remove those manually after validating the replacement card.

Primary files:
- `lib/squad-rules-discord.js`
- `functions/api/squad-rules/index.js`
- `js/squad-rules-admin.js`
- Site Admin control lives inside the existing About → Standards & Rules of Engagement section.
- focused smoke suite: `scripts/smoke-squad-rules.mjs`

Storage:
- existing `PROJECTS` KV under `squad-rules-discord-v1`
- no new Cloudflare resources.

Discord:
- preferred channel: **📕〡squad-rules**
- plain `squad-rules` fallback accepted.
- optional explicit override: `DISCORD_SQUAD_RULES_CHANNEL_ID`
- one bot-owned message is created once and edited in place on later syncs.
- concise fields: Open Play standard, BGS Open-only rule, no combat logging, combat/ROE summary, Mongrel conduct standard.
- no pings, no interactions, no automatic pinning.
- required permissions: View Channel, Send Messages, Embed Links, Read Message History.

Authority:
- Publish / Sync is Site Admin-only in both UI and server API.
- Website remains authoritative even if Discord sync fails.
- Bot never searches for or removes Carl Bot / RIMM legacy messages.

---

## Training Resources Discord Integration

Purpose:
- Discord **📚〡training-resources** is an index/doorway into the existing website learning system, not a duplicate content library.
- The existing Discord conversation channel is **☕〡training-grounds** and is intentionally reused for questions, mentoring, builds, screenshots, troubleshooting, and member-to-member help. The integration never creates, renames, clears, or replaces it.

Primary files:
- `lib/training-resources-discord.js`
- `functions/api/training-resources/index.js`
- `js/training-resources-admin.js`
- Site Admin control lives on `/guides/`
- focused smoke suite: `scripts/smoke-training-resources-discord.mjs`

Storage:
- existing `PROJECTS` KV under `training-resources-discord-v1`
- no new Cloudflare resources.

Discord channel discovery:
- resources channel: preferred **`📚〡training-resources`**; plain `training-resources` or another decorated name ending in `〡training-resources` also works
- conversation channel: preferred existing **`☕〡training-grounds`** (plain `training-grounds` or any decorated name ending in `〡training-grounds` also accepted). Legacy `training-chat` matching remains as fallback.
- optional explicit overrides: `DISCORD_TRAINING_RESOURCES_CHANNEL_ID`, `DISCORD_TRAINING_CHAT_CHANNEL_ID`

Persistent card:
- one bot-owned message maintained in place by message/channel ID.
- links to Mongrel Field Manual, My Pathway, Reference Database, Mongrel Toolbox, Ship Catalogue, Glossary, Ask the Mongrels, and **Training Grounds** when discoverable.
- website remains the organized source of truth; Discord remains discovery + conversation.
- link-only buttons; no Discord interaction handler required.
- no automatic channel creation and no automatic pin management. Leadership may pin the index manually.
- required permissions in training-resources: View Channel, Send Messages, Embed Links, Read Message History.

Admin:
- Site Admin sees a hidden-by-default **Publish / Sync Discord Card** control on the Mongrel Field Manual page.
- regular members/public visitors do not see the control.

## Mongrel Pursuits

Primary files:
- `pursuits/index.html`
- `js/pursuits.js`
- `css/pursuits.css`
- `lib/mongrel-pursuits.js`
- `lib/mongrel-pursuits-discord.js`
- `functions/api/pursuits/index.js`
- `functions/api/discord/interactions.js`
- `functions/api/profiles/index.js`
- `scripts/smoke-pursuits.mjs`

Concept:
- **Mongrel Pursuits** answers “what Elite activities do you enjoy, specialize in, or want to participate in with other Mongrels?”
- Pursuits are interests, not duties, rank, authority, leadership appointments, or Specialist Corps status.
- Discord channel target: `🐺〡mongrel-pursuits`; plain `mongrel-pursuits` is accepted as a fallback. Optional explicit override: `DISCORD_MONGREL_PURSUITS_CHANNEL_ID`. The old `job-selection` channel is not discovered, renamed, edited, or otherwise managed by this feature.
- Current catalog has 16 pursuits grouped under Squad & Strategic, Combat, Industry & Logistics, and Discovery & Community.

Storage / synchronization:
- Existing `PROJECTS` KV is reused under `mongrel-pursuits-v1`; no new Cloudflare resource is required.
- Website and Discord use one canonical per-member selection record keyed by Discord user ID.
- If a member has no Pursuits record yet, the website may derive an initial selection from legacy Member Profile activity labels without writing on GET.
- Saving Pursuits updates the member's `profiles-v1` activity labels when a profile exists. The Profile editor no longer edits activities independently.
- Creating a new profile imports existing canonical Pursuit selections when available.
- Roster/profile presentation labels member activities as **Mongrel Pursuits** and the roster remains filterable by them.

Discord:
- Existing Imperial Mongrels Website bot and existing `/api/discord/interactions` endpoint are reused.
- Site Admin **Publish / Sync Discord Card** initializes one persistent selector message and creates any missing unhoisted/non-mentionable Discord roles named `Pursuit · <label>`.
- The persistent Discord selector uses custom ID `mongrels_pursuits_select`. Members choose every pursuit they want active; submitting replaces the current selection because a static Discord select menu cannot show per-user default choices.
- Discord selections write the same website record, mirror activities to the member profile when present, and add/remove the managed Pursuit roles.
- Website saves also attempt to add/remove the matching Discord roles.
- Website selection remains authoritative and saved even when Discord role synchronization fails; Discord errors do not roll back the member's Pursuits.
- Bot permissions needed for full Discord setup: View Channel, Send Messages, Embed Links, Read Message History, and Manage Roles. The bot's Discord role must be above the generated Pursuit roles. Manage Channels is not required because Pursuits never renames channels.

Current v1 deliberately excludes Trainer/Mentor or leadership-style roles because those imply qualification/authority rather than simple activity interest. Add approval-controlled capability roles later as a separate layer if desired.

## Squad Structure / Discord sync

Primary files:
- `about/index.html`
- `js/squad-structure.js`
- `css/squad-structure-admin.css`
- `lib/squad-structure.js`
- `lib/squad-structure-discord.js`
- `functions/api/squad-structure/index.js`
- `scripts/smoke-squad-structure.mjs`

Architecture:
- The existing About → Squad Structure section remains the public presentation, but its command/assignment/count data is now rendered from one authoritative structured model instead of hard-coded roster HTML.
- Fixed role/rank names and descriptions live in `lib/squad-structure.js`; mutable assignments and pilot-rank counts use the existing `PROJECTS` KV binding under `squad-structure-v1`.
- Defaults mirror the former hard-coded About-page structure so the public page remains useful before the first persisted edit.
- Site Admin only may edit Regiment Command holders, Captain assignments/vacancies, Field Leadership assignments, Specialist holders/focus, and Pilot Rank counts through the About-page management panel.
- Saving structure data attempts Discord sync but the website save remains authoritative even if Discord is unavailable.
- Discord uses the existing Imperial Mongrels Website bot. It auto-discovers the existing decorated channel `🏛️〡squad-structure` using `GUILD_ID`; plain `squad-structure` remains an accepted fallback. Optional `DISCORD_SQUAD_STRUCTURE_CHANNEL_ID` still overrides discovery.
- Discord presentation is one persistent bot message containing four embeds: Regiment Command; Operational Commands / Captain Corps; Field Leadership & Specialist Corps; Pilot Rank Progression. Updates edit the tracked message rather than creating duplicates, and a deleted tracked message is recreated.
- The Discord message includes a View Full Squad Structure link to `/about/#structure` and does not ping users/roles.
- Recommended Discord permissions: bot View Channel, Send Messages, Embed Links, Read Message History; members should be denied Send Messages if the channel is intended to be read-only.
- Leadership/rank assignments are controlled structure data. They are intentionally separate from the future member self-selected job/activity-role system.
- Ask the Mongrels no longer carries a hard-coded leadership roster; leadership/rank queries read the shared Squad Structure model.

## Squad Events / RSVPs

Primary files:
- `projects/index.html`
- `js/projects.js`
- `css/projects-events-v2.css`
- `functions/api/projects/index.js`
- `functions/api/projects/rsvp.js`
- `functions/api/projects/event-image.js`
- `functions/media/events/[file].js`
- `lib/event-images.js`
- `functions/api/discord/interactions.js`
- `lib/squad-events.js`
- `scripts/smoke-squad-events.mjs`

Architecture:
- Squad Events reuse the existing Projects & Events `board-v1` record in `PROJECTS`; do not create a parallel event database.
- Officers / Site Admin create events through Projects & Events. Existing member Project behavior remains unchanged.
- Event statuses include Planning, Active, Paused, Cancelled, and Complete.
- Planning events remain website-only until activated.
- Active events publish a bot-owned message to the configured `DISCORD_SQUAD_EVENTS_CHANNEL_ID`.
- Event edits update the tracked Discord message instead of creating duplicates.
- Cancelled / Complete events remain in website history and keep the Discord event card, but RSVP buttons become disabled.
- A Discord-posted event cannot be hard-deleted through the ordinary Projects editor; cancel or complete it instead so communication history is preserved.
- Website and Discord both support one RSVP per Discord user: Going, Maybe, or Can’t Make It. Changing the choice replaces that member's prior RSVP.
- RSVP counts and member-name rosters are rendered on the website and Discord event card.
- Events may optionally store a public HTTPS `eventImageUrl`; when present it renders as a wide image on both the website event card and the Discord embed. No default image is currently forced, and blank remains a valid event presentation.
- The normal event-image workflow is now drag/drop or file picker in the Event editor. Authenticated Officers/Site Admin upload PNG/JPG/WebP through `/api/projects/event-image` into the private Cloudflare R2 binding `EVENT_IMAGES`; managed images are served publicly through `/media/events/<file>` so Discord can fetch them without making the bucket public.
- Browser uploads accept source images up to 25 MB; files already <=8 MB upload directly, while larger files are resized to a maximum 2400 px dimension and WebP-compressed before the server's hard 8 MB upload cap.
- Managed R2 images persist `eventImageKey` only for editable event records. Replacing/removing a saved managed image cleans up the prior object after save; abandoning an editor session cleans up a newly uploaded unsaved image when possible. External public HTTPS URLs remain available as an advanced fallback.
- The Discord event card uses natural Discord field spacing; the earlier zero-width spacer fields were removed after visual review because Discord rendered them too tall.
- Projects/Event KV reads explicitly use Cloudflare KV `cacheTtl:30` to reduce cross-location RSVP staleness from the previous default window.
- The Projects & Events client checks quietly every 5 seconds while visible, but only rerenders when returned board data changes; Discord-originated RSVP updates should therefore surface automatically once the 30-second KV cache can see them.
- Discord buttons use the existing Imperial Mongrels Website interaction endpoint and existing Ed25519 verification / bot token. No second Discord app is needed.
- By default the existing bot auto-discovers **📅〡squad-events** using the existing `GUILD_ID`; plain `squad-events` remains a fallback. No new Cloudflare value is required for that normal path.
- `DISCORD_SQUAD_EVENTS_CHANNEL_ID` remains an optional explicit override if the event channel uses a different name or discovery should be bypassed.
- The existing bot must be able to view the channel, send messages, and embed links.
- The event card uses legacy Action Row/Button message components, which remain supported by Discord; custom IDs route back to the existing `/api/discord/interactions` handler.
- The website remains authoritative; Discord is an interaction and delivery surface.

Concurrency note:
- current RSVP state is stored inside the authoritative event record in `board-v1`. This is appropriate for current squad scale, but if RSVP traffic becomes highly concurrent, migrate RSVP writes to a stronger serialized store rather than creating silent last-write-wins behavior.

## Recruitment / Discord integration

Use the existing Discord app/bot **Imperial Mongrels Website**.

Recruitment requires both:
1. website application; and
2. Elite Dangerous Squadron application to **Regiment of Imperial Mongrels [R1MM]**.

The website cannot accept the in-game application. After leadership accepts it in Elite, the applicant must confirm/join in-game.

Application statuses:
- draft
- submitted
- under_review
- accepted
- declined

Accepted/Declined are terminal in the normal workflow. Discord Member role assignment must succeed before website acceptance is finalized. Private officer notes never become applicant-facing decline text.

---

## Newsroom / The Morning Walk / GalNet Wire

Primary files:
- `newsroom/index.html`
- `js/newsroom.js`
- `css/newsroom.css`
- `functions/api/newsroom/index.js`
- `functions/api/galnet.js`
- `lib/galnet.js`
- `scripts/smoke-newsroom.mjs`

Architecture:
- **The Morning Walk** remains the Mongrels' own publication and keeps its existing Site Admin draft/publish/archive workflow in `PROJECTS` under `newsroom-v1`.
- **GalNet Wire** is a separate read-only external feed. GalNet records are never inserted into the Morning Walk editorial document and cannot be edited or published through the Morning Walk desk.
- The browser reads `/api/galnet`; it does not call the external provider directly.
- The primary provider is Frontier's official GalNet JSON:API CMS endpoint at `cms.zaonce.net`; EDData's documented `/v2/news/galnet` endpoint is retained as a fallback. The backend normalizes either source to publication/GalNet date, headline, concise teaser, source link and optional image.
- Reuse the existing `PROJECTS` binding for the small `galnet-wire-v1` last-known-good cache; no new Cloudflare binding is required.
- A successful upstream result is treated as fresh for 15 minutes. If refresh fails, the API may return the last successful feed marked stale so The Morning Walk remains unaffected by external outages.
- Only concise teasers are exposed by the Mongrels API; full GalNet articles remain linked to their original/source URL.
- GalNet source URLs/images must be HTTPS. Client-rendered external links open separately with `noopener noreferrer`.
- The feed is public and additive. Existing Morning Walk authoring, images, categories and permissions must remain independent.

Validation:
- `scripts/smoke-newsroom.mjs` covers the external feed wiring and normalization in addition to the existing Morning Walk publishing checks.
- CI success does not prove the upstream provider is reachable from Cloudflare production; verify the deployed `/api/galnet` response and Newsroom layout after merge.

---

## Current roadmap

Broad core Pathway coverage is nearly complete. Colonization is now implemented, leaving:
- **Squadron Operations** — next definite full Pathway, centered on Mission Control, Daily Orders, Projects, carrier coordination, BGS execution, cross-activity support, reporting, and leadership.
- **Powerplay** — conditional final Pathway; build only when squad doctrine is mature enough to support stable teaching instead of immediate rewrites.

Do not automatically build every item without inspecting current authoritative site content first. Specialty paths should normally live inside the most relevant full Pathway unless there is a strong information-architecture reason to promote them.

Engineering campaign expansion stays paused while the site gets broader. The whole-ship / Ship Architect Engineering campaign is intentionally deferred.

---

## Validation status

Validated / accepted by Wolf or CI:
- original AX beginner route direction;
- Start Here random-task cards/carousel;
- compact navigation focus mode;
- full My Pathway assignment loading after restoring shared assignment API helpers;
- First Engineering Win card and Undo behavior on phone;
- Engineering Prep Tracker concept/styling;
- initial Improve Shields Campaign Planner review including Reopen / Remove from History wording;
- automated workflow through **run #126**, including focused Exobiology, PvE Combat, PvP, Operations, and Colonization regression suites, all six Engineering campaigns, Community Goal Hauler Prep, cross-path Engineering Prep, personalized Assistant context, API imports, and key page wiring.

Implemented but **not yet production-validated unless Wolf later confirms/live checks succeed**:
- **Exploration full Pathway** — all five routes, My Pathway UI, progress persistence, generic-card suppression, and Assistant context;
- **Exobiology full Pathway** — all five routes, My Pathway UI, progress persistence, generic-card suppression, Assistant context, and Activities-hub status;
- **PvE Combat full Pathway** — all five routes, My Pathway UI, progress persistence, generic-card suppression, Assistant context, CZ → Daily Orders operational handoff, and Activities-hub status;
- **PvP full Pathway** — all five routes, My Pathway UI, progress persistence, generic-card suppression, Assistant context, PvP-hub linkage, and focused regression coverage;
- **Operations full Pathway** — all five routes, mixed ship/on-foot beginner flow, My Pathway UI, progress persistence, generic-card suppression, Assistant context, Activities-hub status, and visible Operations naming;
- **Colonization full Pathway** — all five routes, no-ownership beginner support loop, My Pathway UI, progress persistence, generic-card suppression, Assistant context, Activities-hub status, System Architect claim/primary-port training, and focused regression coverage;
- Improve Jump Range;
- Improve Speed & Mobility;
- Improve Power Distributor;
- Improve Power & Heat;
- Improve Weapon Package;
- cross-path Engineering Prep on relevant Trade/Mining assignments;
- Community Goal Hauler Prep full progression;
- personalized Ask the Mongrels Pathway/campaign/specialty/cross-path context under real member state;
- full end-to-end Engineering campaign gameplay sequences;
- fact-completed dependency propagation / later-access prerequisite supersession under real member state;
- Campaign Planner ↔ Prep Tracker live synchronization under all campaign cases;
- 1061–1280 compressed tablet/iPad navigation;
- generalized Assistant navigation buttons;
- Mission Control faction-presence Assistant selection guardrail;
- latest direct Carrier Coordination / Member Portal anchors;
- Trade v2, Carrier Logistics, Engineering full Pathways under full production review;
- latest numeric Engineering Prep layout;
- Engineering route filtering;
- latest collapsible My Pathway category UX;
- complete First Engineering Win in-game sequence.

Production deployment can lag GitHub commits. Always distinguish **committed / CI-checked** from **confirmed live / production-validated**.

---

## System Orrery prototype

The additive public `/orrery/` feature uses local Three.js/OrbitControls, the shared navigation/theme, and a reusable data-driven renderer for NGC 2546 Sector UZ-G d10-16 and Diaba. 10-16 remains the default. `ORRERY.md` documents its architecture, controls, scale, data authority and validation. `data/orrery/README.md` documents the dated EDSM/Spansh snapshots, sourced installation associations and offline import procedure.

Primary files are `js/orrery/app.js`, `js/orrery/renderer.js`, `lib/orrery-model.js`, `data/orrery/systems.json`, `orrery/index.html` and `css/orrery.css`. Add future systems through schema-compatible data and catalog entries. Real immediate-parent relationships, shared barycentres and moons of moons are retained; visual sizes, spacing, phases and installation markers are schematic rather than a live navigation solution. Unknown body associations remain unplaced; unknown coordinates/orbits remain null.

`scripts/import-orrery-edsm.mjs` accepts paired `--system-name` and `--system-id` options and retains the 10-16 default. Diaba's core snapshot has 15 physical bodies (one star, three planets, eleven moons), one planetary ring, two stellar asteroid belts and 38 sourced facilities (28 EDSM plus ten Spansh-only). Thirty-five facilities have host bodies, ten retain directly sourced EDSM surface-coordinate pairs, and three carriers remain unplaced. Facility union uses market IDs and prefers richer EDSM records. No Diaba hotspots or surface-resource deposits are inferred, no curated provider is configured, and no personal-site dependency is introduced. The existing screenshot supplement is restricted to the exact 10-16 system identity; `sources/` stays read-only. The committed 10-16 snapshot, reusable renderer and camera controls are unchanged.

Body raw-material percentages are distinct from commodity deposits/hotspots. The personal 10-16 site's existing D1 mining store and approval/edit workflow remain authoritative for its curated locations. `data/orrery/systems.json` configures its existing `/api/mining?format=poi` representation, joined at runtime by `lib/orrery-locations.js`. The shared `{schemaVersion:1, systemId64, locations}` contract supports original stable IDs, journal body IDs or exact case/whitespace-normalized body names, optional exact ring names, known/null coordinates, commodities/resource tags, notes, provenance and optional public mining metadata. It preserves `canonicalId` and namespaces joined IDs instead of copying a second edited dataset. EDSM/Spansh core data and the importer remain independent. Future systems may provide static JSON or their own canonical endpoint without depending on the personal site. `CURATED_POIS.md` documents the schema and paired deployment ordering; the empty local `resource-locations.json` remains an example. No new Cloudflare binding, database or API path is added; preserve provider publication rules and exclude private contributor identities.

**Mongrel Scout facility placement:** Scout v1.4.0 passively captures Elite `ApproachSettlement` events and sends only public facility placement fields: facility name/Market ID, exact decimal system address, host body ID/name, latitude/longitude and journal timestamp. The ingest path reuses Scout-token authentication and existing system access/active-claim rules; facility observations do not complete Scout Jobs or create rewards. The newest observation per Market ID is stored under per-system `orrery-facility-observations-v1:<systemId64>` records in the existing `DAILY_ORDERS` binding, without Commander/token identity. Public `/api/orrery/facility-observations?systemId64=...` returns only sanitized placement facts.

The Orrery applies that feed after imported system data and any curated POI provider. It matches exactly one existing non-carrier facility by Market ID, verifies the system address and journal body ID/name, refuses body conflicts, never invents coordinates, and does not overwrite exact imported coordinates. A successful observation upgrades only schematic/unplaced surface placement and adds separate `positionObservation` provenance; EDSM/Spansh remains the facility identity/source. Facility-feed failure is non-fatal.

**Mongrel Scout local HUD/voice bridge:** v1.4.0 also creates a loopback-only read bridge on `127.0.0.1:43857` for the planned Windows overlay/voice companion. It normalizes docking requested/granted/denied/cancelled/timeout/docked/undocked, Location, FSDJump, SupercruiseEntry/Exit, CarrierJump, CarrierStats and ApproachSettlement into a stable local vocabulary. `GET /v1/health`, `/v1/state`, and `/v1/events?after=<seq>&wait=<seconds>` expose the current local state and a 256-event in-memory queue. Long polling is capped at 25 seconds. The bridge binds only to loopback, intentionally emits no permissive CORS header, and these trigger events are **not uploaded** to the Mongrels website.

The local bridge may contain the active Commander name because future owner/squadmate greetings need the local pilot identity; that does not change the cloud privacy boundary. `CarrierStats` learns the current Commander's own carrier ID/callsign/name/docking access and persists that identity only in EDMC's local config, allowing later matching MarketID events to be labeled `relationship: owner`. Other carriers remain `unknown` until a future trusted squad carrier registry exists. The v1.4 bridge does not yet render an overlay, speak audio, register squadmate carriers, or upload general docking/travel history.

`scripts/smoke-orrery.mjs` covers the shared model and page/module/vendor wiring; `scripts/smoke-orrery-data.mjs` covers both real-system relationships, provenance, catalog registration and offline import; `scripts/smoke-curated-pois.mjs` covers exact body joins, immutable canonical identities, coordinate/metadata preservation, tags and unchanged core data. All run in the existing site smoke workflow. Smoke success does not establish mouse/touch behavior or production deployment; browser checks remain necessary for system switching, camera, selection, filters, fallback and desktop/iPad/phone layouts in both systems, and the personal POI representation must be verified deployed separately.
