# Portable multi-commodity operation drafts — January 1, 2027

The Member Portal's Logistics Command Center supports explicit local Save draft
and Open saved draft actions. A versioned JSON draft contains operation settings,
commodity targets, previously entered custody quantities, purchase eligibility,
and copied construction/wing requirement provenance. It is suitable for resuming
a long operation after closing a tab or moving the file to another device.

Opening a file previews its title, saved date, count, and total without modifying
the active draft. Restore explicitly replaces the current manifest. Unfinished
commodity edits must be finished or canceled before saving or restoring.
Invalid files leave the current plan intact. Files are bounded to 64 KiB,
with strict version, field, number, stage and destination checks.

The file is not a telemetry snapshot, a shared assignment, a reservation, or a
delivery receipt. Restored custody and purchase eligibility need fresh review.
Carrier location and free space, transfer and receiver access, manifest and
departure confirmations are cleared. Previously calculated stage actions and crew
handoffs are invalidated; ship hold continues to use the existing shared planner.
The existing confirmed-stage Scout flight brief is unchanged.

Files are downloaded/read locally, not automatically saved, synced, or uploaded.
No new backend data store, API, authentication, or desktop release is required.
