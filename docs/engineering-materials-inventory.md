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

## Nearest material traders

The Material Traders module is independently selectable. The Material Trading
preset places it beside the inventory without changing the Engineering preset or
existing saved layouts. Raw, Manufactured and Encoded searches are explicit,
using the current qualified standalone Scout location, selectable search radius,
and an optional large-pad requirement. Spansh's typed station search
(`material_trader`, rather than guessing from station economy) returns stations
sorted by distance. Only the closest 20 eligible responses are shown, with
arrival distance and reported pad availability when known. A five-minute bounded
cache avoids repeated identical searches. Search results are discarded if the
commander, session, system or filters change; service availability is not
guaranteed. Copy System is an explicit clipboard-only action, never an active
navigation route. Provider health goes to Intelligence; no periodic trader
provider queries or new overlay frame data.

## Remaining engineering roadmap

1. Material exchange calculator: explicit selected source and target, exchange
   ratios by grade and family, stock and capacity constraints; no automatic trades.
2. Odyssey inventory: separate locker and backpack assets, goods and data, with
   verified snapshot/mutation semantics.
3. **Engineering wishlists**: save multiple named plans for ship modules,
   on-foot weapons and suits. Offer a complete versioned catalogue of applicable
   blueprint grades, modifications, experimental effects and upgrade steps.
   Support individual equipment, quantities, current vs desired grades, unlocks,
   and manual edits when a loadout cannot be observed. Aggregate required
   resources across the whole wishlist; distinguish available, required and
   missing amounts, estimated vs known costs, and ship vs Odyssey resources.
   Completion should be tracked against the wishlist, not a generic checklist.
4. **Wishlist-driven engineering route**: assign wishlist work to compatible
   engineers with required grade/modification capability and access, respecting
   unlock and prerequisite ordering. Consolidate several tasks at one engineer
   where possible. Preview a route from the current qualified location (or
   explicit alternate origin) optimizing total distance and/or estimated jumps,
   with clear unmet requirements, each stop's upgrades and material needs, and
   optional return destination. Recalculate after wishlist changes; never
   automatically activate routes or copy waypoints. Generic nearest-engineer
   search is not a substitute for this workflow. Confirm the catalogue and
   route objective before implementing these later increments.

## Material exchange calculator

The independently selectable **Material Exchange** module and preset combine a
trade preview with inventory and the nearby trader finder. Select a wanted
material and desired ending stock or Fill to Capacity, and choose a reserve
(0–90% of each offered material's capacity; defaults to 25%). The calculator
shows a selected direct exchange or suggests one ranked by goal coverage, then
fewest material units spent, smallest bundle excess, and lower grade. This is
not an optimization of rarity or of a multi-step/multi-source trade sequence.

The versioned factual family mapping covers 108 common ship engineering
materials (28 raw, 50 manufactured, 30 encoded) in 23 families. Family
membership is cross-checked against [community trader tables](https://inara.cz/elite/logbook/97949/)
and [material trade rules](https://wiki.alioth.net/index.php/Elite_4/Material_Trader);
IDs, grades and trader categories must agree with Scout's catalogue. A grade
increase multiplies input by six, a grade decrease multiplies output by three,
and a family change multiplies input by six. The result is reduced to an exact
integer input/output bundle (e.g. cross-family G5 → G3 is 2:3). Only whole
non-overflow bundles are modeled. A small remaining capacity may prevent a full
bundle; no assumption is made about partial or lossy in-game transactions.
Verify quotes at the actual trader. Guardian, Thargoid and unknown IDs, unknown
capacity or inconsistent grades, and non-ready inventory reports cannot yield
a feasible preview. Preserve the source reserve, never exceed target capacity,
and show projected stock and remaining shortage.

The inventory read is shared with the existing module, scope-bound and only
performed while either module is visible. All mathematics is local and read-only;
there is no external exchange provider, write, trade execution, clipboard copy,
or change to the overlay frame. The next increment is the separate Odyssey
inventory, followed by persistent engineering wishlists and wishlist-driven
engineer route optimization.


## Live startup inventory correction

Actual Live journal evidence shows Commander, complete Materials, then
LoadGame (not the reverse). Scout now preserves a complete, ready Materials
baseline during the immediately preceding same-owner startup window, qualified
by matching commander, FID if present, ordered timestamps, and a bounded
five-minute interval. Startup evidence is consumed once. A bare or mismatched
LoadGame, commander change, shutdown, missing snapshot, or broken journal
continuity never restores previous stock. Scout restart reconstructs from
the bounded current session journal replay; an ordinary gameplay event is not
a substitute for an initial complete snapshot. No HUD update is necessary
for this fix.

## Engineering planner workspace

The approved direction is a dedicated Engineering page in standalone Scout,
with a compact active-wishlist / materials shortage / engineer route progress
Data Display companion. Keep blueprint selection, current and desired item
grades, experimental/modification choices, quantities, named wishlist editing,
aggregate requirements and engineer assignment in the full Scout workspace.
Use the existing local authority and explicit action pattern; do not put the
full recipe catalogue or personal wishlist into the regular fast HUD frame
or reporting feed. Future route preview and explicit activation remain
separate. This section defines the agreed architecture; the planner itself
is not implemented by the startup correction.
