# Odyssey Materials Inventory

Data Display > Layout > Odyssey Materials, or choose Odyssey Materials in
any panel slot. The Odyssey Materials preset includes Navigation Target and
the inventory. Four categories, quantity filters and name search. Locker and
backpack free stock are separate; mission-bound quantities appear separately.
Total is available only when both locations are confirmed. Empty is not
inferred from missing observations. Consumables are included but do not imply
engineering eligibility.

## Evidence contract

Scout reconstructs current Live commander stock, never squad or other
commander stock. Complete four-category journal snapshots or sidecars
matching the latest journal marker establish a baseline. Backpack changes
after the baseline (including queued changes during sidecar delay) are
applied atomically. Locker mutations await a matching authoritative snapshot;
transaction events never add or subtract the same locker quantities again.
Mixed overlapping delta forms within a second, invalid stock, incomplete
snapshots and unqualified continuity fail closed. Own-ship embark empties
the backpack; other embark types or ambiguous transitions await evidence.
The 196 factual resource IDs/names are pinned to EDCD FDevIDs revision
87e3d7922bf335ac20006fa4c30717937a359033 (microresources.csv).
No capacity per item or engineering recipe is inferred.

Read-only loopback `/v1/odyssey-materials` and paired HUD
`/api/odyssey-inventory` are session-scoped. The full inventory is not added to regular state, squad reporting, development bridge, provider requests or overlay frames. The Advanced On-foot Backpack overlay has a separate bounded, current-session, backpack-only display projection (see [On-foot Backpack](on-foot-backpack-2026-12-27.md)); the Ship Locker remains private to the existing local inventory endpoint. Hidden Data Display modules do not request the full inventory. The new overlay uses the existing local snapshot, without extra requests. Mission IDs
are not included in the view. Quantities shown while awaiting refresh are
last confirmed and must not be used as current engineering availability.

Verification: synthetic journal replay, sidecar delays, transfers, resource
consumption, mission stock, underflow, commander and session boundaries,
bridge authorization, controller filters and responsive touch fixtures.
In-game live Odyssey journal/sidecar behavior still requires a real-session
check. Engineer recipes, wishlist persistence and engineer routing are
separate future work.
