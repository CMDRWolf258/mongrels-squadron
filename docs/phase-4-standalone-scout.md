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
