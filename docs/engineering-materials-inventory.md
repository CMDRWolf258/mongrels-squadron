# Engineering Materials inventory — first increment

The Data Display layout has an **Engineering Materials** module and an Engineering
preset. The preset places inventory in the large slot, with system directory and
selected target beside it. Existing layouts are not changed. The module has
All / Raw / Manufactured / Encoded categories, search, grade and stock filters,
name/grade/quantity sorting, and per-material observed quantity and reference capacity.

Scout reconstructs ship engineering material quantities from a complete Materials
journal event, followed by the documented signed mutations (collection, discard,
trade, mission reward, synthesis, engineering, broker unlock and scientific research).
Known catalogue types absent from a complete snapshot have zero stock; unknown
observed symbols remain visible. An ambiguous, incomplete, contradictory or
over-cap change freezes the last confirmed quantities with Review status. A new
complete Materials event reconciles it. No snapshot is represented as zero.
Journal replay is scoped to the current qualified Live commander and session.

The catalogue consists of the game's factual symbols, English names, categories and
grades from [EDCD FDevIDs material.csv](https://github.com/EDCD/FDevIDs/blob/87e3d7922bf335ac20006fa4c30717937a359033/material.csv).
The catalogue may lag new game material types. Grade-based reference limits
(300/250/200/150/100) are not used to clamp journal observations; inconsistent
limits are withheld. See [engineering guide](https://newp.io/engineeringguide)
and Frontier's [journal manual](https://hosting.zaonce.net/community/journal/v34/Journal_Manual_v34.pdf)
for journal field definitions. The journal localized name takes precedence for
observed entries. No third-party program code, artwork or layout is used.

Inventory is available from Scout's local read-only /v1/materials endpoint,
proxied only through the paired controller's /api/material-inventory route.
The full catalogue is not part of the regular HUD state or overlay frame;
the visible panel alone triggers a bounded, independent read at most every
two seconds. The controller discards expired reports and mismatched sessions.
There is no website reporting, trade execution, route activation, provider call
or new dependency. Ship engineering inventory is separate from Odyssey locker
and backpack resources, which are reserved for a subsequent increment.

Future: nearest verified material traders, Odyssey assets/goods/data inventory,
engineering blueprint requirements, and route planning that accounts for
engineering unlocks, material deficits and observed locations.
