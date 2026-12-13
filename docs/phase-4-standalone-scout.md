# Phase 4 — Standalone Mongrel Scout

## Goal and transition rules

Replace the required EDMC host with an independently installed Windows Scout application, with a simple update process, while preserving the existing Scout/HUD contract and squadron policy. Do not run two active uploaders or bind two bridges to the existing production port. EDMC remains supported until independent operation is verified. No existing user settings are migrated without explicit transition and recovery procedures.

## Stage 4.1 — Independent journal foundation

The initial source prototype is in `standalone/scout/journal_reader.py`. Run with Python 3.12 using `python standalone/scout/journal_reader.py --journal-dir "path to Elite Dangerous journals"`. The default is the standard Saved Games folder; redirected folders require the flag. One invocation produces a bounded historical observation, not live game confirmation. The reusable reader supports incremental polling, partial-line retry, bounded oversized-line skipping, new-file and truncation resets, and conservative commander/system/ship observations. No EDMC imports, bridge, network calls, raw journal export, persisted settings, rewards or reporting. This is not a shipped Windows application.

Initial limits: modern journal filenames only; newest file only; rotation can lose prior context, and only the observed prefix of a large file is read in a single CLI invocation. Same-size file rewrites are not detected. No live versus legacy/beta classification or Status.json association yet. No claim of equivalent EDMC state.

## Next stages

1. Expand journal continuity and status/sidecar reads, validate game mode, session, commander and exact sidecar identity; build synthetic and consenting local replay fixtures.
2. Isolate host-neutral normalized state and compare independent observations with the existing EDMC adapter, with no remote writes or live bridge during shadow testing.
3. Add independent local configuration, secure credential handling, Windows application shell, tray and diagnostics, single-instance ownership, and test-only HUD bridge compatibility.
4. Package a standalone Windows executable and qualification/update/rollback process; verify version, archive and executable integrity. Do not distribute a production replacement until qualification.
5. Explicit migration with backups, EDMC reporting disabled, one bridge/uploader, and reversible switch back. Verify real gameplay, reporting, navigation, mining, colonization, exploration and reconnect on Serenity.

Deferred Phase 3D physical performance/recovery work remains in the reliability roadmap. Existing site, plugin and HUD versions are unchanged by Stage 4.1.

## Stage 4.2A — Journal continuity and dashboard observation

The reader now retains its prior commander, ship and system only for an adjacent part of the same filename session, when the previous file has no unread bytes, its identity is unchanged, shutdown has not been observed, and the new file header confirms its part and game version. Otherwise it discards context. It records explicitly observed game mode, expansion and shutdown. Status.json is read separately with a 64 KiB limit, stable file-read check, timezone-bearing timestamp and integer flag validation; unavailable or malformed data is never replaced with prior dashboard values. The dashboard remains historical and unassociated with a commander. No live/legacy authorization, cargo or other sidecar association, raw data upload, bridge or production application change. Cold startup still begins at the newest journal part; unconsumed or missing previous parts are not replayed and same-size rewrites are not detected. Fixtures exercise these boundaries.

## Stage 4.2B — Ship and inventory observation

Standalone reader projects bounded, historical LoadGame/Loadout ship identity, callsign, capacity, range, mass and observed fuel fields; dashboard fuel remains explicitly unassociated. Ship cargo accepts full journal snapshots or a bounded Cargo.json read matching the journal's timestamp, vessel and total, with count reconciliation and mission/stolen fields retained. SRV cargo is not substituted for ship cargo. Materials accept complete three-category journal snapshots. Known inventory mutations invalidate affected snapshots rather than guessing deltas; ship/commander changes clear relevant state. No live inventory authority, full mutation coverage, module engineering, current jump calculation, live-galaxy eligibility, carrier storage, credentials, bridge, reporting or app version change. Cargo sidecar matching is evidence, not independent proof of commander identity; identical timestamps and undetected journal gaps remain limitations. Synthetic tests cover identity switches, delayed/mismatched sidecars, invalid totals, empty holds, and mutation invalidation.

## Stage 4.2C — Bounded cold session replay

Cold startup selects the newest filename session and replays its contiguous suffix of at most 16 parts, capped at 64 MiB of prior-part data at selection. Each poll retains its existing 1 MiB journal read budget; the CLI makes at most 64 polls and labels incomplete recovery with unread/replayingPriorPart. The latest part itself can be larger than the prior-part limit. No earlier session is borrowed; missing parts, mismatched headers, unfinished old lines, shutdown and identity changes break continuity. Sidecar matching waits until the latest part is caught up. Observations remain historical and cannot trigger uploads, awards or navigation. No persistent cursor, active-game verification, guaranteed complete recovery for unusually large or missing journals, same-size rewrite detection, or production application change. Tests cover restart reconstruction, cargo mutation replay, gaps, bounds and partial old files.

## Stage 4.3A — Shared intelligence shadow adapter

Standalone historical journal replay now uses the existing Scout intelligence.py event vocabulary, timestamp validation and positive field-list projector directly from its canonical repository source. It never constructs the collector or database. One latest bounded projection (64 KiB max) and a saturating observation count per supported category are held in memory; identity switches and broken continuity clear them. Unknown event types and oversized or invalid projections are ignored. Output remains historical and incomplete; counts are observations, not unique events, earnings or reward eligibility. No new network, writes, bridge, plugin version, persistence or privacy claim beyond existing projection rules. This is source-tree integration; a later standalone package must include the canonical module and verify its location. Fixtures cover fields, filtering, malformed/oversized inputs, identity reset, adjacent rotation and integration. Stage 4.2C merged following corrected prior-part-drain fixture and successful smoke checks.

## Stage 4.3B — Shared Surveyor shadow replay

Opt-in `--shadow-surveyor` runs the canonical Scout Surveyor engine against a newly created disposable database, never the production Scout store. All accepted events use historic=True, require a valid timestamp and explicit observed arrival address, and reject contradictory addresses. No live system pointer, live alerts, expedition controls, network or uploads. The output is a limited historical estimate/sales summary, not lifetime or active-expedition totals; duplicate handling is inherited from Surveyor. At most 2,000 qualifying event attempts per continuous identity scope, with explicit limited/failed status. Identity changes and continuity breaks dispose of the old store; normal CLI exit cleans temporary storage. Abrupt process termination may leave a temporary directory. This opt-in prototype is not a performance-qualified live collector. Tests exercise estimates, duplicate scans, identity resets, arrival validation and protection of an existing production-store sentinel. Production plugin and HUD remain unchanged.
