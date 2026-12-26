# Quality control — installation and interrupted update recovery

Baseline: Scout reporting Build 255 and Advanced HUD Build 170, after the
live-bridge latency hotfix. Keep live stability testing independent of this
installer-only change.

## Corrected defects

- Scout used to overwrite its previous-version executable before attempting
  atomic activation. If activation failed (including during rollback), the
  older useful rollback copy could be lost. Retain the previous file; stage
  and flush the current executable to a pending backup, activate atomically,
  then finalize the rollback copy. Reconcile an interrupted promotion under
  the existing instance lock at the next install/rollback. Preserve older
  rollback on identical-build reinstall; first repeat install retains a
  local backup as before. An activation that committed but could not finalize
  its backup gives a specific warning, not a false failure.
- Advanced HUD could strand a fully verified first-install version after
  termination before shared layout creation. Retry exact verified package
  activation, using explicitly selected import or verified starter only when
  no installed version exists. Save initial layout before exposing a new
  version. An active installation with missing shared layout now refuses to
  silently replace it with defaults. Existing valid layouts remain unchanged.

## Verification

Synthetic Scout failures before activation, after activation/before backup
promotion, and ordinary promotion failure; exact preference, protected
credential fixture, and mining ledger bytes retained. HUD synthetic stranded
first install, imported layout, active missing layout and preserved extension
files; full and incremental verification, rollback and package tamper rejection.
Local suites also passed: Scout local install, updater, desktop, command deck,
startup, reporting cutover, HUD integration, mining history, shadow Surveyor,
expedition journal; Advanced HUD install, sidecar install, installed bridge,
mining recovery, personal mining sync and HUD updater.

No new live rendering, journal collection, telemetry, authorization, website
schema or data migration behavior. Physical game validation remains with the
owner (Build 255/170). Windows packaged release checks are still required.

## Remaining QC

Audit persistence and failure handling of HUD state and profile files,
including invalid/unreadable settings, independent multi-file profile writes,
and Scout exploration/mining persistence across interrupted writes. Then
perform cross-tool data consistency and a focused live checklist. No broad
visual upgrades until functional quality control is complete. Keep the
previously deferred Raven/Surveyor reconnect issue separate.
