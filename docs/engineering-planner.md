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
  engineer unlock checks, engineer assignments, route or completion tracking
  are represented yet. Merc Coin requirements are shown separately; balance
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
