# Phase 3D — Independence and Reliability

## Stage 1: Dependency audit (2026-12-13)

Source baseline: main `a884509ad0d19d332c02ee4b81bfe3ceca37b205`, Scout 1.14.21 and HUD 0.18.53. The preceding #312 merge's seven check runs concluded successfully and the rolling Windows release advertised 0.18.53. This is a static source audit, not a live Serenity outage test, package integrity probe or complete account-wide website resource audit. No runtime changes, new services, scheduled tasks, API requests, storage allocations or app version bumps are introduced by this document.

### Scope and trust boundaries

- Frontier game journals, Status.json and local EDMC state are the primary evidence for the commander's own activity. EDMC is currently Scout's actual plugin host, configuration/UI runtime and event source; a standalone reader is a future architectural project, not a drop-in replacement. Do not run two activity uploaders or award engines.
- Scout/HUD local bridge and paired controller are our own code. Preserve the loopback capability, same-origin and pairing protections. The optional persistent evidence store is bounded, redacted and may include consenting profiles; it is not an individual accounting ledger.
- Keep squadron shared state (orders, membership, payouts, mission synchronization, facility reports and route coordination) distinct from personal local views. Offline views may display last observations; they must not claim an acknowledged shared write or replace remote authority. Never modify reward eligibility, cargo allocation, influence guardrails, objectives, auth or protected trade behavior as a reliability side effect.
- No new Cloudflare Worker/KV/D1/cron/polling or paid dependency. Existing paths and usage remain unchanged. Prefer reuse and reductions in duplicate calls. Local data storage changes require explicit limits, retention and privacy controls.

### Inventory and disposition

| Dependency | Runtime responsibility / existing fallback | Recommended disposition |
|---|---|---|
| EDMC | `downloads/mongrel-scout/load.py`: myNotebook, config, timeout_session, monitor, journal and dashboard callbacks; existing history replay for Surveyor/evidence. | Keep host; first isolate local normalized read-only facts from EDMC adapter. Only later prototype independent journal tailer, status and sidecar handling; no duplicate uploads. |
| EDDiscovery | Optional loopback current-system history via `surveyor_edd_bridge.py`; own Surveyor SQLite/journal history already tracks personal scans, mapping, bio and expedition estimates. | Keep opt-in. Continue local history coverage; distinguish sale/valuation and identity limitations. Preserve attribution in THIRD_PARTY_NOTICES and Apache license. |
| SRVSurvey | HUD facility images from public njthomson.github.io/SrvSurvey/colony via raven_facility_image; reference only, not a required installed app. | Preserve source credits; use existing schematic/class fallback if missing. Before bundling images, verify redistribution rights; no unapproved asset copies. |
| Spansh | HUD direct system dump (fetch_display_system), direct station market search (spansh_sourcing_rows); optional Scout community exploration; cloud-mediated neutron, galaxy and carrier plotting (lib/scout-route.js). Directory memory cache and opt-in Scout persistent fallback; sourcing in-memory TTL; saved carrier route manifest. | Highest priority local fallback for observed system directory and previously observed markets. Keep full-galaxy search/planning online; no invented systems, stock, routes or tritium. Preserve explicit navigation activation. |
| EDData | Optional station services crosscheck after successful Spansh dump, retains base report on failure. | Keep optional, track source and age; do not infer unavailable station services. |
| EDSM | Optional community bodies via surveyor_intel.py; route system resolution via lib/scout-route.js; BGS coordinates via scripts/update_bgs.py. | Keep optional for community history; don't treat absence as discovery proof. Preserve exact system identity. |
| Raven Colonial | Optional public directory enrichment; selected project requirements and optional authorized reporting via raven_colonization.py; in-memory last good cache, local pending/verification ledger, live previews. | Keep authoritative project/carrier assignments and reporting. Consider bounded read-only last-good project snapshot, scoped by commander/project and marked stale after restart/outage. No replay or new writes without existing verified logic. |
| Ardent Insight | HUD health explicitly reports not configured; active sourcing uses Spansh. | No new integration or dormant probes; do not resurrect obsolete error paths. |
| EliteHub/Vault | Existing site BGS refresh uses GraphQL endpoint in scripts/update_bgs.py; journal provides direct scoped faction reports. | Separate site-wide upstream audit from client work. No replacement inferred from local visits. Preserve existing refresh schedule. |
| Mongrels site and ten16 archive | Scout's authenticated feed/ingest, mission sync, carrier registration, shared route actions and mining reads/reports; optional Scout Link; existing cached mining data, queued mission sync and local carrier plans. | Preserve remote authority and existing routes; degrade read-only local views on outage. Do not reclassify shared writes as local success. |
| Windows / Python runtime | Tkinter, ctypes, Windows input/window/voice and PowerShell updater; OCR optional numpy/Pillow/RapidOCR; zeroconf optional LAN discovery; certifi/truststore for verified TLS. | Keep existing platform and certificate validation. Optional OCR/mDNS failures must not block core operation; raw LAN IP fallback exists. No insecure TLS fallback. |
| Kokoro / sherpa-onnx | Optional local neural voices, downloadable engine/model from GitHub; Windows voices remain available. | Keep optional; don't require model download to use HUD, preserve local voice choices. |
| GitHub Actions / releases / Cloudflare Pages | Build, ZIP publishing, smoke/release tests; Scout website ZIP is assembled from static sources via explicit file list. HUD uses GitHub SHA-256 asset digest, staged replacement and rollback. | Keep; stage 5 will verify artifact integrity, version consistency and recoverability, not simply increase polling. |

### Concrete findings from code review

1. **Current system directory has a local evidence gap.** HUD data_display first calls Spansh and then optional Raven and EDData enrichment. On failure it uses the identity-matched prior memory report or persistent directory; a cold cache returns unavailable even though hud_journal_system and Surveyor may supply local facts. Existing Data Display may already show some of these independent of directory data. Add a clearly separate local-only partial directory on cold failure, with individual source/timestamp and no inference of unseen bodies, station services or population. Never mark it as a Spansh success, persist it as a community report or substitute a previous system.
2. **Sourcing has no independent provider at runtime.** `commodity_sourcing` uses direct Spansh per commodity with a bounded in-memory cache, deadline and stop after consecutive errors. Freshness and station demand/supply are not proved by cached stock. Evaluate reuse of already-collected market observations only after assessing scope, sidecar identity, timestamps and coverage. No additional market polling, fake availability or guaranteed collection plan. Stale market entries should be explicitly historical, not silently ranked as live.
3. **Existing route state is partly independent already.** HUD retains ready carrier manifest and progress, but new route plotting and coordinated start/stop/complete currently use Scout → squadron site → Spansh. A saved itinerary is not a new validated route. Keep existing copy/approval behavior and route identity. Do not create a second planner or upload pathway in this stage.
4. **Raven refresh coupling needs measurement.** `_raven_snapshot` calls `_raven_refresh` (which has existing throttling and concurrency guards). Audit refresh triggers and deduplication before changing cadence. Local project caches must preserve pending/uncertain delivery status, prevent duplicate reporting and never auto-complete a remote project from stale data.
5. **Release configuration drift is a real static finding.** The manual `.github/workflows/surveyor-test-artifacts.yml` Scout file list omits `intelligence.py` and `raven_colonization.py`, unlike the website download list. Its Windows dependency install/collect flags omit certifi and truststore present in production. Align manual package contents and qualification with canonical production checks in stage 5. Production build has several unpinned dependencies; assess reproducibility, lock compatible versions and avoid untested dependency upgrades. Existing live Spansh probe is a warning in production, not a requirement that public API uptime gate an otherwise valid package.
6. **No performance baseline from live PC yet.** Source audit cannot establish CPU, RAM, disk throughput, network overhead or responsiveness on Serenity. Existing synthetic tests demonstrate behavior only. Measure local operation latencies, cache hit rates and resource footprint in a later stage without new cloud telemetry.

### Execution plan and acceptance gates

- [x] Stage 1 — Source inventory, existing fallbacks, gaps and trust boundaries documented. No functional change.
- [ ] Stage 2 — Provider fallback/local caching. First cold-cache local journal directory fallback with exact system identity and partial coverage. Then evaluate local market evidence and safe stale labels. Synthetic tests for unavailable providers, malformed responses, cross-system data, old timestamps, empty observations and no extra upstream calls.
- [ ] Stage 3 — Offline operation. Audit which cached site feed, mining and route functions remain useful; display disconnected/stale/unknown states, protect remote writes and credentials. Investigate Raven read-only snapshot with retention/ownership boundaries. Offline test matrix (EDMC, provider, website, LAN) before changing behavior.
- [ ] Stage 4 — Recovery. Audit existing timers and failure classes, backoff/circuit breakers, reconnect and last-good cache invalidation. Avoid retry storms or additional polling; never retry ambiguous mutations blindly.
- [ ] Stage 5 — Release reliability. Resolve manual test packaging drift, verify exact version/asset digest/content, simulate failed update/rollback, assess dependency reproducibility and isolate public provider outage from package correctness.
- [ ] Stage 6 — Performance. Measure on Serenity; optimize only observed bottlenecks. Existing resource limits must remain effective. No additional cloud telemetry.
- [ ] Physical test on Serenity (deferred from 3A/3C): EDMC restart, paired iPad orientations, actual gameplay events, interrupted networks, saved layouts, mining/mission/exploration modules and release update.

Stage 2 begins with the narrow local directory fallback. This audit is not authorization to remove essential providers, rewrite EDMC hosting, change squadron policy or alter existing remote reporting.

### Stage 2A — Local directory fallback

- [x] HUD 0.18.54, Scout 1.14.22: existing Spansh and identity-matched community cache take precedence; cold failure displays explicit local partial arrival, docking and personal Surveyor records. No remote destination borrowing or community cache writes. Per-source timestamps and unknown coverage retained; no added upstream requests. Scout exposes local faction board and station type without changing BGS upload or reward behavior.
- [ ] Live Serenity outage test, including system and commander changes. Local directory only includes current scoped observations and bounded Surveyor snapshot; full historical station/material/ring coverage is not yet implemented. Stage 2B commodity sourcing remains separate.

### Stage 2B — Local commodity sourcing fallback

- Scout 1.14.23 captures up to 12 ordinary station markets per game session (250 items each) from live Market events or exact MarketID/timestamp sidecar matches. Explicit dock system/address/station and positive observed pad counts required; no fleet carriers, guessed pads, history replay, storage or uploads. Reset on commander change, LoadGame, Shutdown or restart. A newer valid depleted market replaces older stock.
- HUD 0.18.55 asks the existing protected loopback intelligence capability once, only after failed/skipped Spansh queries. Local results are exact reference-system matches only, filtered by failed commodity, pad, price, stock and report age. No cross-system distance inference, no additional upstream polling. Missing local capability or evidence leaves existing behavior unchanged.
- Local observations are displayed separately, with historical stock/price labels. Never counted in the Spansh collection plan, guaranteed availability or cloud market data. Same-system scope and volatile cache are intentional initial limits; cross-system geometry and persistent history require separate evaluation.
- [ ] Verify regression CI and Windows release; [ ] live market opening (including actual LandingPads coverage), provider outage, commander/session reset and iPad layout on Serenity. No live coverage or performance claim yet.

### Stage 3A — Offline Raven requirements

- Scout 1.14.24 saves one bounded commander-hash-scoped snapshot of accepted live requirements (100 projects, 250 material keys per project, 256 KiB, seven-day restore/display limit). Local JSON atomic replacement; no credentials, carrier IDs/inventory, previews, pending reports or journal data. New live reports replace it including empty projects. Disk failures do not affect existing live operation. Expired files are not displayed; file overwritten on the next accepted report.
- On cold restart, the existing refresh worker loads the separate display-only cache once per commander before the normal Raven request. Live data wins, and restored data never enters authoritative cache or delivery previews; reporting ledger and remote writes unchanged. Local visibility and project selection remain available. No new polling.
- HUD 0.18.56 labels saved requirements, original timestamp and unverified progress on all colonization views; suppresses collection/delivery estimates and ready indicators, blocks sourcing from restored requirements. No stale completion declaration. Current cargo can still be shown, but not as verified coverage.
- [ ] Verify automated checks and Windows artifact. [ ] Serenity tests: successful refresh, restart during Raven outage, commander switch, pending delivery, empty/live recovery, PC overlay and paired iPad. Existing in-session cache behavior otherwise unchanged.

### Stage 3B — Navigation resilience

- Scout 1.14.25 saves one bounded last-confirmed active flight manifest (128 KiB, 512 waypoints) in EDMC local config, including route identity, activation, commander, ship and hull ID where present, waypoint index, and neutron/fuel-stop flags. No credentials or cloud storage; unchanged saves are skipped.
- On a failed/unavailable site feed, the last scoped manifest is display-only. Existing checkpoint is preserved, clipboard (including pending callbacks) and remote completion/advancement are suspended; no inferred activation. Verified inactive feed clears the manifest. On recovery, existing checkpoint logic resumes; multiple waypoints passed during outage are not inferred.
- HUD 0.18.57 renders saved manifests in route controls and PC panels with unverified activation/frozen progress. Existing local carrier itineraries remain; older/replayed carrier arrival/request events cannot advance a looping journey.
- [ ] Automated checks and release verification. [ ] Physical Serenity restart, outage, recovery, fuel stop and carrier jump testing. No new provider or cloud polling.

### Stage 3C — Squadron intelligence reference (orders and alerts)

- Scout 1.14.26 saves a bounded last-good 64 KiB historical projection from existing feed reads, scoped by commander/endpoint/credential fingerprint and limited to 48 hours of display. Orders, BGS watch and alert text only; never restored into the operational feed, navigation, acknowledgement, claims or accounting.
- HUD 0.18.58 renders separate historical reference on iPad and cold-cache PC mission/alert panels. No active alert cue from an unverified feed.
- Existing local mining observations and saved mining centers are retained unchanged. Shared deposit restart persistence remains a separate follow-up; do not restore shared coordinates into live navigation or report workflows without validating scope and provenance.
- [ ] Automated checks and release verification. [ ] Physical Serenity outage/restart/reconnection testing.

### Stage 3C follow-up — Shared mining deposit reference

- HUD 0.18.59 retains validated shared deposit coordinates from the existing periodic 10-16 read and on-demand multi-system reads. Exact system address/name, body, signal, ID and finite coordinate checks; maximum eight systems, 500 rows per system, 512 KiB serialized reference, 30-day display limit. Unchanged references are refreshed at most hourly; successful empty reads remove older entries. No new network requests or Scout changes.
- Historical systems appear in the local browser catalog, with separate historicalDeposits and retrieval timestamp when live records are unavailable. Historical rows are never loaded into compass, navigation, sharing, duplicate-review or central-report data. Previously saved local deposits and centers remain unchanged.
- [ ] Automated checks and Windows release verification. [ ] Physical iPad browser restart/outage, recovery, filters and coordinates; existing 10-16 data with missing explicit ID64 is excluded from this reference.

### Stage 3D — Passive connection awareness

- HUD 0.18.60 expands the existing Intelligence connection-health section using existing status observations only. Separate squadron feed, reported Cloudflare errors, mining deposits/centers, and market search outcomes. Old successes/failures are historical, not current availability; a local Scout outage does not imply upstream outage. No independent Spansh route health claim or global Cloudflare outage claim. No new probes, schedules or storage.
- [ ] Verify automated checks and release; [ ] test paired iPad with actual disconnects, provider failures and recovery on Serenity.

### Stage 4A — Site-feed read recovery

- Scout 1.14.27 preserves normal 30-second manifest and 600-second full safety cadence. Failed read cycles back off 60/120/240/480/600 seconds; auth/rate-limit/1102 at least 300 seconds. Manifest transient failure no longer triggers another full read immediately. Explicit unsupported manifests use existing full-feed fallback with a ten-minute compatibility window. Endpoint/token change resets the local scheduler. Retry timing surfaced in siteFeedStatus; no new timers, writes, polling or cloud resources. Existing optional link scheduler unchanged.
- [ ] Automated checks and Windows release verification. [ ] Physical recovery on Serenity; verify Raven/mining backoff separately in next stage.

### Stage 4B — Raven and mining read recovery

- Scout 1.14.28 bounds automatic Raven read retries at ten minutes, resets after an accepted read or commander change, retains forced refresh and existing delivery verification paths unchanged.
- HUD 0.18.61 maintains independent periodic deposit/center backoff and per-endpoint check times; a skipped endpoint retains its prior observation. No new polls, write retries, or remote storage. Explicit post-report refresh unchanged.
- [ ] Automated checks, Windows artifact and Serenity outage/recovery testing; local bridge recovery remains a separate stage.

### Stage 4C — Local bridge reconnection

- HUD 0.18.62 validates state/event session identity and exact sequence range, reports bounded-buffer gaps, atomically commits bounty ledger and consumed cursor, and rejects duplicate same-session events. No inferred route arrival across reconnect. Local disconnected poll backoff capped at two seconds; no new polling or cloud calls. Existing trusted-device persistence unchanged. Controller distinguishes HUD disconnection from Scout disconnection.
- Limitations: events lost during a stopped Scout process or evicted from its bounded queue cannot be recovered by this change; no cross-session journal deduplication. Best-effort downstream carrier/voice side effects may be omitted if interrupted after checkpoint. Persistent gap warning requires future reconciliation UX. Physical restart/pairing testing and release verification deferred.

### Stage 5A — Private build parity

- The #323 merge's production Windows build and site smoke workflows completed successfully, including release qualification and rolling publish jobs. This is a CI observation, not a downloaded binary integrity check.
- Private Scout ZIP builder now derives its entries from both member download manifests, checks required module/document coverage, rejects divergent or invalid paths, verifies ZIP integrity and byte-for-byte source parity, and adds the two private test guides at the archive root. The normal Scout smoke test executes the builder in a temporary directory; private workflow uses the same script for its artifact.
- Private HUD build now includes production TLS dependencies and collects their modules, with the same packaged TLS self-test and non-gating live Spansh warning. No production runtime, version bump, new scheduled workflows or cloud requests in the installed apps. Dependency version locking and updater rollback tests remain separate.
- [ ] Verify PR CI; private Windows build is workflow_dispatch-only and requires an actual manual run to validate the packaged executable. Physical install/update testing on Serenity remains deferred.

### Stage 5B — Windows build dependency baseline

- #324 site smoke and HUD regression workflows passed before merge; private Windows build remains manually qualified.
- Captured all 24 installed/resolved packages from the successful HUD 0.18.62 production Windows job 150978444848 (run 49081818968), including preinstalled packaging and colorama dependencies. Both Windows HUD workflows install the same exact-version requirements file, run pip check and record pip freeze. Existing packaged TLS tests and optional live-provider warning remain unchanged.
- Normal smoke checks require exact unique version entries, required core dependencies and the shared install/check steps in both workflows. No version bump, game runtime changes or new scheduled jobs. This is a package-version baseline, not hash locking, a pinned runner image, or a guarantee of byte-identical artifacts. Python remains on the supported 3.12 series. Future dependency/security updates require deliberate qualification rather than indefinite pinning.
- [ ] Verify PR regression CI and the first pinned production Windows build after merge. Actual private artifact build and physical installation remain deferred.

### Stage 5C — Verified update recovery

- HUD 0.18.63 clears previous temporary downloads, checks advertised SHA-256 and supplied positive size, requires a unique root executable and rejects ambiguous/undersized archives before handing off installation. Backup is unique to the attempt and hash-verified before target mutation. Rollback checks backup and restored target hashes, retains failed-attempt backup and suppresses fallback launch if rollback cannot be verified or the old process remains alive. No settings or pairing data mutation.
- Offline updater tests exercise failed downloads, wrong digest/size, missing/duplicate/nested/undersized executable, handoff failure and successful staging; production Windows qualification executes the actual generated PowerShell on inert temporary files to exercise staged-hash rejection and failed-launch rollback without touching an installed application. Existing smoke suite runs the Python fixtures.
- Limits: not a power-loss-atomic executable swap, no persistent startup acknowledgment beyond the existing three-second process check, no guarantee of recovering a locked target, no authenticated code-signing beyond GitHub digest checks. Existing clients only gain the new updater after installing this version. Stage 5B merged after all three regression workflows passed; its first pinned build still needs verification. No new scheduled jobs or runtime network requests.
- [ ] PR regression, Windows build/rollback fixture and release asset verification; [ ] physical update/rollback testing on Serenity.
