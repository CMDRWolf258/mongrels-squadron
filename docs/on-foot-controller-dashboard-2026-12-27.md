# On-foot HUD Controller dashboard (2026-12-27)

The On-foot Controller profile has a responsive three-card workspace, using the
existing Advanced HUD layout controls. This is the paired HUD Controller, not the
separate Data Display or Ship Deck. No additional window or layout slot is added.

- Personal status: observed health/oxygen bars (unknown differs from zero), suit
  temperature/gravity, atmosphere, selected weapon, reported warning flags, current
  system/body/position and observation age. Coordinates are only shown with a
  current-session on-foot status and the position flag.
- Active equipment: observed active suit/loadout, weapon slots, grades and
  modifications. Unknown modifications are distinct from verified empty mods.
- Backpack: assets, goods, data, consumables, mission-bound quantities, bounded
  observed item rows, explicit additional item-type count and total carried. A
  verified empty backpack is distinct from waiting. Capacity is unverified, no
  estimated ammunition and no ship-locker inventory are shown.

The Advanced controller derives these read-only projections from the single
existing detached /api/state Scout snapshot and applies the same current-session,
same-system, freshness and vehicle guards used by live overlays. Equipment and
backpack capability availability are independent. Invalid/missing data does not
reuse a prior observation; disconnect, profile switch and re-entering a vehicle
clear the cards. Legacy controllers retain the prior basic location view when
Advanced capability is absent, without inventing the enhanced readings.

Each card's Overlay Options button opens the existing paired layout drawer and
focuses the corresponding existing On-foot row (own, targetLoadout or cargo).
These are shortcuts, not new layout mutations. Normal revision/profile/Studio
ownership guards apply to edits. Existing Combat, Surface, Navigation, Exploration
and AX behavior, saved settings, retained mothership information and mining remain
unchanged. No new network requests, game input, or telemetry publication.

Qualification: extend the Python controller projection test, JavaScript
controller regression and real paired browser/tablet profile tests. Exercise
fresh/unknown/zero vitals, signed GPS, escaped names, independently supported
equipment/backpack, confirmed empty vs waiting, stale scope, disconnect, return to
ship, profile isolation and the exact three saved-layout shortcuts at phone and
tablet widths. Actual Elite gameplay remains a separate user acceptance check.
