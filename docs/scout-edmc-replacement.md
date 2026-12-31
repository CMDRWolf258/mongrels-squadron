# Standalone Scout and EDMC — remaining compatibility work

The reference is the [EDMC functionality overview](https://github.com/EDCD/EDMarketConnector/wiki)
and its [output options](https://github.com/EDCD/EDMarketConnector/wiki/Installation-%26-Setup).
This tracks capabilities relevant to Scout, independent of whether the
original EDMC user interface, command line or plugin host is reproduced.
The goal is for a Mongrel commander to operate Scout without EDMC, not to
replace EDMC throughout the Elite community or duplicate unused features.

| Capability | Scout status |
| --- | --- |
| Current ship, location, cargo and materials | Independent journal and sidecar reader, HUD and Command Deck |
| Station commodity prices | Local table and CSV; separate opt-in public EDDN and authenticated website/Frontier reporting |
| Shipyard and outfitting | Local observed listings and CSV; public EDDN and independently opted-in website catalogue |
| Current fitted build | Verified loadout JSON, EDSY and Coriolis exports; archived builds are separately identified |
| Public galaxy and discovery data | Opt-in EDDN journal, station, survey and Codex coverage (15 live schema types); includes public conflict and carrier market metadata. Downstream delivery depends on each consumer. |
| Personal Inara synchronization | Optional, deferred; local preview only. Inara already has direct Frontier import. Faster, limited profile updates would require application approval and controlled qualification |
| Personal EDSM synchronization | No direct personal sync; public EDDN and local expedition history exist |
| Direct current system/station browser links | Dashboard shortcuts to Inara system/station and EDSM system; available on verified local Live location, no personal synchronization needed |
| Additional export formats and CLI | Trade Dangerous, exact EDMC CLI compatibility and legacy player/fleet location CSV are optional gaps; use the actual requested workflows to prioritize |
| Third-party EDMC plugins | No general plugin host; implement useful features in Scout where requested |
| Operational retirement | Verify a real current standalone installation with normal gameplay, live receipts, restart and updater before removing fallback |

Local exports preserve observed timestamps and identities. They do not
activate external services. Inara and EDSM account publication remain
separate from public EDDN. The standalone release is a qualified candidate;
offline qualification does not establish member-specific live receipt success.

## Remaining operational work

The existing Inara Frontier account import is sufficient for normal profile
updates. The Scout-specific live API link is intentionally deferred; no
request to Inara or new live personal sender is needed for EDDN. Automatic public commodity reporting on ordinary docks
is now a separate member opt-in, with current Scout EDDN sharing and verified website
reporting required. Private CAPI snapshots are not silently republished.
Further EDMC retirement work should focus on actual live receipts and
installation/restart verification. A general
EDMC plugin host, the deprecated black-market schema, planned-route
publication, exact CLI compatibility and unused exports are not gates to
standalone operation. Treat them as optional requests, not an expanding
replacement checklist.
