# Quality control — HUD saved-data protection

Baseline after PR #674 (Scout Build 258 and Advanced HUD Build 173 publication
pipeline). User is independently validating the earlier live bridge stability
fix. Do not change game telemetry, reporting authority or refresh scheduling.

## HUD local state

- A new installation can still start with defaults. Invalid JSON (including
  duplicate keys, wrong known container types), inaccessible state, or a
  missing state with surviving recovery evidence no longer silently enters
  the normal writable application on defaults.
- Commit primary state through a unique same-directory temporary file,
  flush/fsync, check the observed primary file revision and atomically replace
  it. Detect an external change rather than overwrite it. A primary write
  failure retains existing bytes; a failure to refresh the independent
  preference copy does not misreport a completed primary save as failed.
- Capture the last validated local profile, legacy overlay layout, voice
  preferences (including carrier-specific profiles), notes, mission filter,
  discovery-log size, mining compass mode and Target Director display settings in a separate local recovery file.
  Unchanged preferences do not rewrite this file on journal-event saves.
- Recovery requires an explicit desktop confirmation, before HUD worker or
  controller startup. Keep exact damaged primary bytes separately. Never
  restore previous controller tokens, personal mining sharing consent, mining
  publication records, queued operations, routes, scheduled voice or event
  cursors from that preference copy. Confirmed recovery also prevents obsolete
  stable HUD carrier voice settings from being re-imported. Recover mining locations through the
  existing independent location-only ledger, rather than recreating or
  republishing their report queue. If a compatible preference copy is absent,
  leave the primary untouched and explicitly report the problem. This is not
  a full-state backup or reconstruction of lost historical game events.

## Advanced overlay layouts

- On first launch with a readable already-installed layout, create a complete
  local recovery checkpoint without rewriting the rollback-format files.
- Studio/controller changes are one logical transaction. Before writing any
  layout, opacity or activity companion, retain the prior complete bundle.
  While a transaction is pending, the renderer uses the previous complete
  generation and paired-controller edits are blocked. A read racing a
  successful commit is retried. Only after verifying all actual companion
  values does the complete new generation become visible. All earlier readers
  retain their existing companion format; valid later edits by an older
  editor are respected by the current reader.
- If the process terminates in the middle of a save, or a previously recorded
  companion becomes missing or damaged, explicitly recover the latest
  validated complete local snapshot in Studio; preserve existing bytes in a
  unique retained folder before replacing anything. Older installations
  without a snapshot may use existing validated layout history when available.
  Recovery can be older than the last edits and never silently imports a
  preset. Missing historical companions that were never saved remain valid
  legacy defaults. A complete snapshot is not created from unreadable state.

## Verification

Synthetic preference-only recovery and refusal paths; interruption before
atomic replacement, backup failure, external change, missing and unreadable
state, no credential/queue restoration, independent mining ledger preserved.
Synthetic layout failure between companions, rollback-compatible recovery,
reader during/racing commit, missing/corrupt companions, pre-transaction
history fallback and older editor changes. The new deterministic suite runs
both in the Linux HUD regression workflow and the Windows package workflow.

Scout's existing SQLite mining/Surveyor persistence and expedition-boundary
tests remain part of the local regression review; no changes to Scout runtime
in this PR. Real PC data is not inspected or altered.

Next: cross-application data consistency and validation of shared contracts,
then functional sign-off and the separately requested visual-quality pass.
