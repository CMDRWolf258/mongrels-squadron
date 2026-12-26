# Scout engineering planner — catalogue and wishlist foundation

Private, local commander-specific wishlists, editing, and aggregate inventory
coverage. The planner is not a game automation tool, a reporting writer, or
an authority for navigation. A qualified Live commander session is required
to access saved plans. The catalogue is delivered once to the renderer; only
the visible planner's bounded view is carried in recurring frames.

## Recipe scope and interpretation

- 48 ship module groups, 85 ordinary ship blueprint recipes, 86 experimental
  effects, three suit types, eleven weapon types and 31 personal modification
  recipes (including weapon technology variants).
- Ship recipes are per roll, not a guaranteed completed grade. Default 1, 2,
  3, 4, 5 rolls assume maximum unlocked engineer reputation. The commander
  can select the last completed grade, desired final grade, and rolls for
  each included grade, plus an experimental. Partial grade progress can
  be represented by reducing the next included grade's rolls.
- Odyssey upgrade requirements are summed for each grade between the current
  and desired grade. New modifications are limited by remaining slots and
  the catalogue's equipment compatibility. The user specifies existing slots.
- Twenty-eight special acquisition/reward recipes are deliberately excluded
  from standard selectable blueprints. Experimental and modification menus
  describe known source applicability; special module/weapon variant
  availability and game changes should be confirmed in game. No credit costs,
  engineer unlock prerequisites, optimized route or completion tracking
  are represented yet; observed engineer access and assignments are described below. Merc Coin requirements are shown separately; balance
  is not compared.
- Owned ship materials are compared only against a qualified ready snapshot.
  On-foot materials require both ready Ship Locker and Backpack observations;
  mission-bound stock is not available. Unknown material IDs/stock remain
  unknown. The game facts and community data are versioned, not a live API.
- Maximum 12 named wishlists, 24 entries per wishlist and 20 units per entry.
  Local storage is atomic and scoped by a hashed commander name; no file write
  when identity, revision or scope is incorrect. Corrupt stores are preserved
  rather than overwritten. A future catalogue migration will need to preserve
  entries whose recipe IDs change.

## Provenance

Pinned [Elite Dangerous Almanac Core](https://github.com/Elite-Dangerous-Almanac/Almanac-Core/tree/26dbc82705a7d3e22dfaf477628d6e0cc2fe89f8),
revision 26dbc82705a7d3e22dfaf477628d6e0cc2fe89f8, factual recipe costs and
compatibility extracted into Mongrel's own compact schema:
`data/ships/blueprint-costs.jsonc`, `engineering-options.jsonc`,
`experimental-effect-costs.jsonc`, `blueprint-merc-coin-costs.jsonc`;
`data/equipment/upgrade-costs.jsonc`, `modification-costs.jsonc`,
`modifications.jsonc`, `suits.jsonc`, `weapons.jsonc`; English factual
names from the associated i18n tables.

Almanac credits EDCD/coriolis-data, EDSY (CC BY-NC 4.0), Inara, and
[Odyssey Materials Helper](https://github.com/jixxed/ed-odyssey-materials-helper)
(revision 2e6d4c3e767d2b714ffddc5c9386831d66812916). See its pinned
[LICENSE](https://github.com/Elite-Dangerous-Almanac/Almanac-Core/blob/26dbc82705a7d3e22dfaf477628d6e0cc2fe89f8/LICENSE)
and [ATTRIBUTIONS](https://github.com/Elite-Dangerous-Almanac/Almanac-Core/blob/26dbc82705a7d3e22dfaf477628d6e0cc2fe89f8/ATTRIBUTIONS.md)
for upstream terms. Game data is Frontier Developments' game data, not
relicensed as MIT. The intended application is a non-commercial, independent
fan tool; no third-party artwork, UI, code, descriptions or assets are
reproduced. Applicable upstream terms remain applicable. The full MIT notices
are embedded in the shipped catalogue and accessible under Catalogue details.

## Engineer directory and work assignment

The dedicated planner now includes the 25 ship engineers and 13 Odyssey
engineers, with journal IDs, workshop locations, Galactic XYZ coordinates,
region, and known permit requirements. Ship provider choices are derived
from the intersection of the provider lists for every requested grade of the
specific blueprint within the selected module group. The group containing
both missile types and the group containing both heat/caustic sink launchers
use common grade providers; variant-only missile experimental effects are
flagged for confirmation. Multi-cannon Phasing Sequence has no verified
provider in this dataset, so it is explicitly left unassigned. No inferred
compatibility is treated as a verified provider. Odyssey modification
providers come from the existing recipe catalogue. Odyssey grade upgrades
are Pioneer Supplies tasks rather than required engineer visits.

Sources (factual identities, coordinates and capability sets only):

- EDCD/FDevIDs [engineers.csv](https://github.com/EDCD/FDevIDs/blob/87e3d7922bf335ac20006fa4c30717937a359033/engineers.csv),
  revision 87e3d7922bf335ac20006fa4c30717937a359033.
- Odyssey Materials Helper, pinned 2e6d4c3e767d2b714ffddc5c9386831d66812916,
  `enums/Engineer.java`, `constants/horizons/{core_internals,optional_internals,hardpoints,utilitymounts}/*Blueprints.java`
  and `constants/horizons/ExperimentalEffectBlueprints.java`. Only factual
  provider, location and grade lists are transformed; no upstream app logic,
  visual assets, stats, descriptions or UI copied. Its MIT notice is included
  with the existing catalogue. The same FSD lists are used for SCO and
  ordinary FSD variants; current variant applicability must be verified in
  the game.
- Inara [engineer directory](https://inara.cz/elite/engineers/?param1=1)
  (cross-reference of names, location and module grades), and per-grade
  Operations recipe availability (fuel scoop rate enhancement and three
  laser plasma conversions). Ship engineering availability is versioned,
  not a live provider service.
- Journal reference [EngineerProgress](https://elite-journal.readthedocs.io/en/latest/Station%20Services.html#engineerprogress):
  startup summaries and incremental updates including rank-only ship
  updates. Personal grade and modification separation is described in the
  [Odyssey engineering guide](https://edfieldmanual.com/wiki/Suit_Engineering).

Journal access is local-only, associated with the current Live journal
commander. A startup summary before LoadGame may qualify once when the
same commander/FID loads within the startup window. Rank-only ship updates
are accepted, absent engineers remain unknown (not presumed locked), and
invalid continuity clears previous access evidence. Explicit unlocked
Odyssey status is distinct from ship reputation. No engineer access is
published to Scout Link, squadron reporting or HUD state.

The planner supports a saved compatible manual provider choice per work
item and an Auto suggestion. Suggestions prefer observed ready access,
then rank-up, then uncertain access, with proximity used where a current
Galactic XYZ position is available. A known or invited locked engineer can
be chosen manually for future work, never marked ready. Permit requirements
are noted but permit ownership is not verified. Experimental effects are
separate work units; an appropriate same-module engineer may be preferred
without assuming that an effect can be fitted before the blueprint work.
Current-grade and roll assumptions remain manual; no material requirement
is modified by a suggestion. Assignments clear on editing/removing a
planned item. Existing wishlist files without assignments remain valid.
The suggestions are independent task choices, not an optimized route or
guaranteed accessible workshop sequence. No automatic route activation,
unlock-prerequisite tracking, or automatic engineer rank-up estimate.

## Engineer itinerary preview

Use **Preview itinerary** on the active Engineering wishlist. It uses the
last qualified current system's Galactic XYZ position and current-session
engineer evidence. It does not change saved assignments or a navigation
route, issue clipboard actions, or query external route services.

For each task, compatible manual assignments take precedence. Explicitly
locked, barred, known or invited manual choices and tasks without a usable
candidate are shown separately, not represented as travel-ready. Automatic choices default to the nearest broad region (Bubble/Witch Head
or Colonia) if a viable provider is available there; the All regions option
removes this preference. Within the eligible region tier, choices prefer
observed grade-ready access, then rank-up, unknown rank, and unknown access;
within a tier, non-permit systems are preferred. Cross-region visits are
flagged; manual assignments are retained regardless of region.
Unknown access, reputation, permits and variant-specific effects remain
review items even if included in a provisional travel sequence.

A bounded set-cover search minimizes distinct workshops over these candidate
sets, with deterministic nearest-path tie-breaking and a complete greedy
fallback. For the chosen workshop set, open-path ordering is exact for up
to eleven workshops when first-grade-before-experimental dependencies are
acyclic; larger routes use a deterministic precedence-aware heuristic with
bounded improvement. A cyclic assignment can require a revisit. The
scheduler preserves first-grade dependencies, including on repeat visits,
and defers an experimental if its prerequisite grade has no route choice.
It does not infer equipment grade changes from travel. Pioneer Supplies
grade work and unavailable engineer tasks are listed separately. There is
no return leg or actual jump/permit/ship-range/route-service calculation;
displayed distances are straight-line Galactic LY. The selected workshop
set is optimized for visit count, not guaranteed globally shortest travel
among every possible assignment.

Only an explicit local preview request computes or refreshes an itinerary.
A new observed system or changed engineer evidence marks the previous
preview stale without silently reordering the trip. Edits, wishlist swaps,
session scope loss and page close discard it. The route uses compact task
indexes resolved against the same scoped wishlist frame and is not stored
in the wishlist or published to HUD, website, or other commanders. A
dedicated navigation handoff and compact in-flight companion are future
work.

## Active engineering itinerary and Data Display

Activate a current, non-stale preview explicitly. The active itinerary is a
separate locally stored, commander-scoped snapshot of its source wishlist,
including its workshop order, vendor and deferred work, per-task quantities,
and manually confirmed completed units. One active trip is kept per commander.
Replacing or ending it requires explicit confirmation in the Scout UI;
editing/switching/deleting a wishlist does not change the saved trip. The
planner and active trip use separate views to keep the local frame bounded.
An active itinerary survives page closure, Scout restart, and game relogin.

Scout records a visit only when the journal-derived current system address
and the docked station market ID both match the next workshop. Visits and
jumps never mark upgrades complete. Use the manual unit controls to confirm
or undo work, and skip/restore a workshop if needed. Skipped or deferred
work remains outstanding. Material requirements subtract only confirmed
completed units using the chosen grade/roll assumptions; stock unknowns
remain unknown. No game action or automatic route activation is performed.
The explicit Copy Next System button copies the next workshop's system name
to the PC clipboard; plot the desired jump route in the game.

The HUD Data Display layout offers **Engineering Itinerary** as a selectable
module. It shows the next workshop, current dock/distance, outstanding work,
observed visits, manually confirmed completion and up to eight verified
material shortages. It can explicitly copy the next system to the PC.
The paired controller reads the compact local projection only when the
module is visible, via a session-matched demand-only endpoint; it does not
receive the full wishlists, trip IDs, raw journal, or modify trip progress.
The trip is not sent to website reporting, Scout Link, or the development
bridge. This is not an automatically plotted hyperspace route; individual
material quantities still rely on qualified journal inventory snapshots.
