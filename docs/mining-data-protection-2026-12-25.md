# Mining data protection

The PC's HUD now maintains a location-only recovery ledger separate from its ordinary state.
On startup it seeds from existing valid personal off-system deposits and signal centers; on
subsequent durable state saves it adds or updates the corresponding location. A reset or empty
state does not remove locations from the ledger. It retains the most recent center for each
system ID64/full-body/signal and one deposit per exact point/commodity/signal. Coordinates,
rig counts, notes, timestamps and archive acknowledgement evidence are retained. The local
10-16 submission history (up to 100 existing receipts at initial migration) is retained as
evidence, not as restorable shared locations. The shared community cache, credentials and
commander identity are not copied.

Files beside the current state: `state-mining-recovery.json` (primary) and
`state-mining-recovery.previous.json` (previous valid snapshot). Atomic replacement and two
validated copies protect against ordinary interrupted writes and state resets. A damaged
copy is preserved by renaming; if neither copy can be validated, neither is overwritten.
A backup write failure leaves the ordinary saved state intact and reports review. Invalid
rows are flagged, not removed. The 32 MiB per-copy safety bound fails visibly rather than
pruning locations.

Surface Mining / Mining Data Protection shows backup status, last successful backup, counts,
and separate personal deposit archive statuses. Archive-confirmed means an acknowledgement
was recorded, not a fresh remote verification. Pending/duplicate/uncertain records are not
displayed as confirmed. The paired controller may export the independent ledger as JSON
and restore only missing off-system locations, with confirmation and a revision fence.
Existing records/centers and selection/pending navigation are not changed. Restored
unconfirmed records are kept out of automatic publication and require archive review;
acknowledged records retain their receipts. There is no new remote mutation from restore.
Keep a separate exported copy outside the PC for disk-failure protection. Data already
lost before this feature was installed cannot be recreated by this ledger.

## Portable backup import (manual PC-to-PC transfer)

On the source PC use **Export Backup** under Surface Mining / Mining Data Protection.
Move the exported JSON file to the destination PC (or a paired browser that can access
the file). On the destination select **Import Backup**, review the counts, then
**Merge Locations**. Cancel does not write anything.

The entire version-1 location-only file is validated (32 MiB maximum) and an exact
file/destination revision fences confirmation. Duplicate deposits and signal centers
already present in live state or the destination's recovery ledger are retained.
A conflicting center's destination coordinates win; an existing backup-only location
can still be recovered through Restore Missing. New records receive new local IDs;
the import never changes the selected site, navigation targets or existing notes.
No credentials, arbitrary application state, or 10-16 receipts are imported. Off-system
archive acknowledgements from another file are not locally verified: new imported
deposits are marked uncertain and centers require archive verification; neither is
automatically submitted. Validated imported locations participate in normal independent
local backup. If the destination has two unreadable recovery files, import is blocked
rather than silently overwriting them. No cloud sync or automatic cross-PC upload is
part of this change.

