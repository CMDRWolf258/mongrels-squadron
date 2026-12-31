# Standalone Scout and EDMC — remaining compatibility work

The reference is the [EDMC functionality overview](https://github.com/EDCD/EDMarketConnector/wiki)
and its [output options](https://github.com/EDCD/EDMarketConnector/wiki/Installation-%26-Setup).
This tracks capabilities relevant to Scout, independent of whether the
original EDMC user interface, command line or plugin host is reproduced.

| Capability | Scout status |
| --- | --- |
| Current ship, location, cargo and materials | Independent journal and sidecar reader, HUD and Command Deck |
| Station commodity prices | Local table and CSV; separate opt-in public EDDN and authenticated website/Frontier reporting |
| Shipyard and outfitting | Local observed listings and CSV; public EDDN and independently opted-in website catalogue |
| Current fitted build | Verified loadout JSON, EDSY and Coriolis exports; archived builds are separately identified |
| Public galaxy and discovery data | Opt-in EDDN journal, station, survey and Codex schemas; downstream delivery depends on each consumer |
| Personal Inara synchronization | Local preview; live link requires application approval and controlled qualification |
| Personal EDSM synchronization | No direct personal sync; public EDDN and local expedition history exist |
| Direct current system/station browser links | Dashboard shortcuts to Inara system/station and EDSM system; available on verified local Live location, no personal synchronization needed |
| Additional export formats and CLI | Trade Dangerous, exact EDMC CLI compatibility and legacy player/fleet location CSV are optional gaps; use the actual requested workflows to prioritize |
| Third-party EDMC plugins | No general plugin host; implement useful features in Scout where requested |
| Operational retirement | Verify a real current standalone installation with normal gameplay, live receipts, restart and updater before removing fallback |

Local exports preserve observed timestamps and identities. They do not
activate external services. Inara and EDSM account publication remain
separate from public EDDN. The standalone release is a qualified candidate;
offline qualification does not establish member-specific live receipt success.
