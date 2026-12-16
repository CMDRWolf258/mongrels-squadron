# C1 — standalone compatibility inventory

Baseline: c72004a3fdd3a7cb3d52650d588c9b2883153d95. Scope: existing workflows only. Comparison of actual legacy `downloads/mongrel-scout/load.py`, HUD call sites and standalone bridge/reader/worker code; not live qualification. This matrix belongs to C1 of [the fixed completion baseline](mongrel-completion-baseline.md).

| Existing capability | Standalone implementation / decision | Status |
|---|---|---|
| EDMC runtime imports, config, callbacks | Own journal/Status/Cargo/Market sidecar reader; bundled shared intelligence, Surveyor and Raven modules load without EDMC. Legacy EDMC config and lifecycle are not imported. | Source implementation; frozen builds qualified separately |
| State/events, flight/target/ship, station/system, carrier | /v1/state and /v1/events, journal observation and display projections. CAPI hull/name seed not available; do not invent hull %. | Core implemented; CAPI-only enrichment remains unqualified; no requirement to introduce CAPI credentials for this |
| Health endpoint | Legacy /v1/health not used by current native HUD; standalone status/diagnostics already exist. | Intentional compatibility difference; not a core HUD blocker |
| Website, mission sync, alerts, cargo priority | Owner-checked feed, gated durable outbox, existing mission sync read/write, explicit ack and local priority (#517–518). | Implemented; live receipts C7 |
| Navigation/route, mining archive, Raven | Existing route GET/POST, mining GET/POST, colonization control, guarded writer and local mining session. | Implemented; live actions C7 |
| Persistent Surveyor and expedition controls | Own copied SQLite ledger, fresh live append, start/end/mark/undo/include previous. | Core implemented; C7 |
| Intelligence /v1/intelligence status, scan, cancel, export, activity, directory remember/recall | Existing shared collector, separate local store and key, explicit Scout setting, source-aware HUD. No EDMC data/credential import. History reconstructed from selected journals; retains legacy all-profile scope and retention. | Submitted for CI in this batch; not yet live qualified |
| Historical market fallback (/v1/intelligence local_market) | Legacy recent local Market.json cache; standalone currently has market observations for other purposes, but no exact HUD fallback rows. | Confirmed missing; C1 remaining |
| Community exploration intelligence (intel_on/off/refresh) | Legacy optional provider controls and shared surveyor_intel; no standalone runtime yet. | Confirmed missing existing workflow; C1 remaining |
| Manual cartographic reference (record_quote) | Legacy ledger record_carto_reference; standalone control not wired. | Confirmed missing existing workflow; C1 remaining |
| EDDiscovery bridge (edd_connect/off/refresh) | Legacy optional provider; standalone local journal/Solver model covers primary evidence, no equivalent optional native integration. | Intentional candidate fallback only if owner agrees no longer required; not silently counted as equivalent |
| CAPI hull/name seed | Legacy cmdr_data callback; standalone lacks Frontier CAPI authorization, never invent missing values. | Review actual user impact and available journal evidence; no new authentication system by default |

The authenticated intelligence service is opt-in in Scout native Settings and runs only while HUD is connected; no additional persistent process or network writer. It does not share the EDMC store/key, does not migrate legacy cached reports, and does not claim a complete history. An attached collector may initially lack live session context until observed journal boundaries; existing historical scan supplies retained context. Export is local and explicitly requested. New HUD source capability replaces plugin-version gating for these existing features; old HUD still needs update to use them. Historical market fallback is explicitly not enabled for standalone in this batch. Do not activate live reporting to test local intelligence.

Remaining C1 work is the three confirmed existing workflows above (market fallback, community intelligence and manual quote), plus evidence-based disposition of CAPI-only enrichment and optional EDDiscovery. Recheck final matrix against actual release and independent audit; do not interpret a successful CI run as gameplay acceptance.
