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
