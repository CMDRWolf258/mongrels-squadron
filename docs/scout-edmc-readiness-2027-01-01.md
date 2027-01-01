# EDMC independence readiness — Scout Build 519

Review baseline: `a66b90325f96869483fc0f5a28d69a9a1ebc380c`
(website fallback), Scout Build 519 source
`b5c2f0ac7edb9799835549615e98cdac99101528`.
[Published unsigned reporting candidate](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-scout-rc-b5c2f0ac7edb).
The bundled qualification record matches sequence 519 and all 34 checks.
Advanced HUD Build 341 is unchanged. The permanent Build 330 hold remains.

## Scope

Review the practical EDMC functions needed by a Mongrel, not the whole
EDMC ecosystem. Reference: [EDMC functionality](https://github.com/EDCD/EDMarketConnector/wiki)
and [installation/output options](https://github.com/EDCD/EDMarketConnector/wiki/Installation-%26-Setup).
The existing [C1 compatibility inventory](c1-standalone-compatibility.md)
covers legacy plugin and HUD control compatibility; this is a current
release check, not a new completion gate.

| Workflow | Current implementation and disposition |
| --- | --- |
| Commander, current ship, system, cargo, materials, on-foot state | Local journal/sidecar reader; standalone telemetry and HUD. No EDMC process required. Unknown data remains unknown. |
| Market reports and local export | Direct journal-panel prices, local market table/CSV, durable squad outbox, independently opted-in public EDDN and eligible Frontier docking lookups. |
| Shipyard and outfitting | Observed panel lists, local CSV, public journal-panel EDDN, independently enabled private Frontier inventory on docking. Automatic *public* Frontier shipyard/outfitting is not included; use the actual in-game panels. |
| Build exports and external location links | Observed loadout JSON, EDSY and Coriolis exports; Inara/EDSM navigation links without personal sync. |
| Public system, faction, exploration and discovery observations | EDDN base, extra and Codex scopes; fifteen schema types supported by existing consent/collection paths. Public receipt is not downstream confirmation. |
| Squadron activity, mission sync, BGS, Raven, Surveyor, HUD and route controls | Independent journal/website and local services, existing owner/scope and review guards; retains legacy handoff/rollback. |
| Inara/EDSM personal sync | Inara deferred; direct EDSM personal sync not implemented. Public EDDN does not imply either personal account sync. No blocker for squad operation. |
| Legacy CLI, Trade Dangerous-specific files, plugin host, optional EDDiscovery and CAPI-only hull seed | Intentional optional differences, not current gates. Missing observations are not inferred; existing local CSV and tools cover the agreed workflows. |

The bundled shared intelligence, Surveyor and Raven source remain under
the legacy download directory; their location is not evidence of an EDMC
runtime dependency. The inspected standalone source/shared modules have no
EDMC/config/monitor/plugin imports. The normal frozen Windows qualification
builds the independent executable, not an EDMC launcher.

## Evidence on the baseline

The exact source passed the prior reporting-recovery PR 877 workflows and
main push qualification ([Windows reporting candidate](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/53196359932),
[development package](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/53196359925)).
The independently downloaded official ZIP, public checksum and internal
manifest were verified in the release step. This recheck read the retained
candidate qualification, not a new Defender test.

Current fixture runs (Python 3.12, Node 24) passed:

- `test_standalone_scout_journal.py`, `test_standalone_scout_eddn.py`,
  `test_standalone_scout_station_inventory.py`, `test_standalone_market_export.py`,
  `test_standalone_scout_community_links.py`, `test_standalone_scout_command_deck.py`
  (including build exports).
- `test_standalone_scout_report_cutover.py`,
  `test_standalone_scout_hud_integration.py`,
  `test_standalone_scout_development_updater.py`.
- `test-dock-markets.mjs`, `test-scout-market-storage.mjs`,
  `test-scout-receipt-contract.mjs`, `test-scout-mission-sync.mjs`,
  `test-spansh-coverage.mjs` (Node 24, sqlite available).
- `test_eddn_market.py`, `test-eddn-market.mjs` (pinned pyzmq 27.3.0
  in temporary test dependency path; local ZeroMQ/HTTP fixtures only).

Node 24 does not accept the old CI default-type flag; reran using the
installed runtime's module detection. The listener tests initially lacked
pyzmq, then both passed with the existing pinned dependency. No live
commander credentials, real EDDN submissions, game session or external
mutation were used. No new CAPI authorization, release channel, writer
authority, or automatic consent was added.

## Practical migration clarification

Mongrel Tools now separates an actual EDMC-to-standalone handoff from a
routine same-channel Scout update. The new community-data guide and
Member Portal link explain the existing public EDDN and private website
docking opt-ins, direct panel fallback and actual receipt boundaries.
Already-migrated members need not request a new token solely for updating.
The candidate handoff guide now calls for representative ordinary gameplay
rather than a tour of every page. Website guidance only: no new application
binary or permission change is needed.

## Finite remaining acceptance

No missing essential EDMC feature was identified in this scoped review.
Keep the current qualified candidate and the EDMC fallback; this is not
a declaration of general production parity or formal retirement. When
the owner has time, use a normal session (jump/dock, existing HUD/iPad,
representative authorized activity receipt, opted-in market/EDDN if
applicable, Raven only if relevant, ordinary restart/update). Troubleshoot
actual defects from that session. The existing independent audit/owner
acceptance dispositions in the completion baseline are unchanged.
Inara, EDSM account sync, additional output formats and general plugin
support are not new prerequisites.
