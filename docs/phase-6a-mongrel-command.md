# Phase 6A — Mongrel Command desktop

## Intent
Make Scout a polished native operations console rather than a developer status window. Preserve the qualified reporting candidate and existing data, control paths, credentials, and Windows installation. Theme: near-black graphite, layered steel-blue panels, silver text, icy blue accents; green indicates a qualified healthy observation, amber requires attention. No orange primary or excessive animation.

## Interface
- Dashboard: commander/vessel/system, four primary service cards, local report queue and last observed journal event.
- Connections: HUD bridge, squadron feed, Raven, Surveyor and Scout Link, with existing credential dialogs and HUD controls.
- Reporting: queue health, report review and the existing reporting dialogs.
- Exploration: persistent ledger state, observed bodies and confirmed lifetime sales; HUD/iPad retain expedition commands.
- Mining: current local session metrics, cargo and qualified market estimate; existing HUD retains shared archive actions.
- Navigation: route status, destination, next waypoint, remaining targets and completion receipt state; existing HUD retains route planning and activation.
- Settings: existing startup, tray, folder, update, diagnostics and development comparison controls.

The shell uses Tk already included in the packaged application, so no additional runtime or web dependencies. Page navigation and scrolling keep details off the dashboard. The original qualified rc.1 tag remains available. No database schema changes, live writes, automatic reporting activation or new cloud services in this batch.

## Evidence rules
Project only qualified, fresh reader/bridge fields. Bridge serving does not prove a HUD or iPad client is connected. Local outbox counts do not prove website rewards; an unavailable outbox is unknown, not empty. Raven armed is not remote delivery confirmation. Missing/expired evidence uses an em dash or waiting status. Inactive outbox inspection runs on the journal worker, at a bounded ten-second cadence, not in the GUI. Do not display secrets or raw journal dumps.

## Qualification
Pure projection fixtures cover stale evidence, disconnected/paused services, review counts, channel controls and mining/exploration/navigation metrics. The packaged Windows self-test constructs the native shell and visits all seven pages using synthetic observations; it verifies existing action wiring without any live network or game activity. Manual visual inspection at normal laptop DPI and actual gameplay remain outstanding.

## Next
Unify the remaining credential/review dialogs visually; enrich last-success timestamps and specific recovery guidance; implement safe candidate channel updater, then commander activity history. Keep automatic write recovery explicit and separately qualified.

## Phase 6C: recovery guidance
Connections and Reporting now show context-specific read-only recovery advice. Source timestamps are explicitly labeled: journal event time, verified squadron read time, authoritative Raven requirements time; failed, stale, missing or cached values remain unknown. A pending remembered HUD connection is distinguished from a manual disconnect. Surveyor cannot display active when the current session is unqualified. Recovery suggestions never send, retry uncertain writes, activate a route, or change ownership. Automated projection and packaged shell checks cover the new fields. No additional network requests or persistence.

## Phase 6D: candidate updater
The packaged channel policy determines the sole eligible release tag and ZIP asset. The existing bounded HTTPS and archive digest validation remains; candidate manifests require a nondecreasing RC version, matching full commit/sequence, reporting-capable policy and packaged qualification evidence. Setup independently runs the executable self-test before atomic replacement. Candidate update installation is explicit and blocked while reporting ownership, stop/start transitions, Raven writer, credential/review windows or Surveyor operations remain outstanding. Recheck before applying after download. Settings/ledger directories remain untouched; previous executable retained; no automatic writer activation on restart. The old rc.1 installer requires a one-time manual upgrade to a build containing this updater. Unsigned packages are checksum-verified, not publisher-signed. Actual in-app release download and update on the laptop remain to be qualified.

## Phase 6E.1: local Commander Activity
The eighth native page presents current retained journal observations plus up to three verified closed sessions from existing bounded recovery (at most seven days, eight files and 16 MiB). Session/category filters and retained-row summaries cover trade, mission completion, combat vouchers, cartographic sales and colonization. Qualified amounts remain journal candidates, never squadron rewards or full lifetime totals; unverified rows remain visible without amounts and omitted counts are labeled. No historical mining ledger or exobiology sale coverage in this batch. Earlier sessions may lack full trade/mission provenance; the original journal files are the source and no additional persistent database, network requests or reporting actions are introduced. Commander/folder/session changes and incomplete reads clear the affected view. Packaged UI and headless recovery tests exercise the new page.

## Phase 6E.2: personal mining and exobiology history
Add separate local-only retained observations for MiningRefined and SellOrganicData, independently of the reporting candidate list and its ordinals. Count refinery output from valid journal quantities (default one tonne when Count is absent), not cargo pickups, sales, or market estimates. Biological sale totals require all explicit nonnegative Value and Bonus entries plus matching observed station/system context. Preserve base and bonus separately; missing or malformed amounts remain unverified rather than partially summed. Require an observed LoadGame and keep the existing commander/session isolation and seven-day recovery bounds. Up to 300 additional personal rows per retained session, separate from the 300 reporting-preview rows; omitted counts and historical coverage remain explicit. No mining rate history, unsold biological estimate, new database, upload contract or reporting activation. Headless and packaged UI fixtures verify amounts, category views and isolation.

## Phase 6E.3: closed-session historical statistics
The Activity page opens an explicit cancellable historical scan on a separate worker. It reads up to 90 days, 128 files and 64 MiB from the selected journal directory. Only stable, complete, same-commander/version sessions with a terminal Shutdown are included; the current session is excluded. Aggregation happens per observed event rather than the retained 300-row timeline, with UTC calendar-day windows of 7, 30 and 90 days. Display skipped sessions and scan limits; qualified amounts and record counts are distinct. Each session evaluates provenance independently, so carried-in trade lots and mission origins may not qualify. No database, upload, market estimate, lifetime claim or live reporting dependency. Changing scope or closing Scout cancels the scan. Automated fixtures cover over 300 refinery observations, period selection, malformed/foreign sessions and cancellation; packaged qualification exercises a synthetic closed session. Manual visual and performance validation remain outstanding.

## Phase 6F: responsive Command Center polish
Preserve the eight-page graphite, steel-blue and silver design while compacting the sidebar, marking the active page, and reflowing three-column metric grids to two columns on narrow content widths. Wrap metric titles and service states; preserve per-page scroll position and native timeline/combobox wheel handling. Keep an unambiguous selected activity through same-session data refresh, clearing selection on scope/filter change. Packaged Tk checks exercise narrow/wide card placement, native scroll handling, and retained selection. No changes to reporting, release policy or live integrations. Manual Windows DPI, visual fit and responsiveness checks still required. Combined with Phase 6E.3 in a clean-base PR to avoid the earlier squash-merge conflict and repeated test cycles.
