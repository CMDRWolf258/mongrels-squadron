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
and confirmed completed units. Tracked ship work uses verified journal evidence;
other tasks retain manual confirmation. One active trip is kept per commander.
Replacing or ending it requires explicit confirmation in the Scout UI;
editing/switching/deleting a wishlist does not change the saved trip. The
planner and active trip use separate views to keep the local frame bounded.
An active itinerary survives page closure, Scout restart, and game relogin.

Scout records a visit only when the journal-derived current system address
and the docked station market ID both match the next workshop. Visits and
jumps never mark upgrades complete. Use the manual unit controls to confirm
or undo untracked work, and skip/restore a workshop if needed. Tracked ship
tasks show journal-verified completed grades/effects instead of manual
buttons. Skipped or deferred work remains outstanding. Material requirements
subtract only verified completed grades/effects or whole manually confirmed
units; partial grades retain the full configured roll estimate. Stock
unknowns remain unknown. No game action or automatic route activation is performed.
The explicit Copy Next System button copies the next workshop's system name
to the PC clipboard; plot the desired jump route in the game.

The HUD Data Display layout offers **Engineering Itinerary** as a selectable
module. It shows the next workshop, current dock/distance, outstanding work,
observed visits, confirmed completion and up to eight verified
material shortages. It can explicitly copy the next system to the PC.
The paired controller reads the compact local projection only when the
module is visible, via a session-matched demand-only endpoint; it does not
receive the full wishlists, trip IDs, raw journal, or modify trip progress.
The trip is not sent to website reporting, Scout Link, or the development
bridge. This is not an automatically plotted hyperspace route; individual
material quantities still rely on qualified journal inventory snapshots.

## Ship builds and current engineering

In Engineering, select **Ship builds**. Scout displays the current ship's
qualified journal Loadout, including equipped module identities, recognized
blueprints, grade, journal Quality, and installed experimental effects.
Current-session verification applies only to the active ship; the separate
Observed fleet archive below retains last-known loadouts. Module
changes, ship changes, journal gaps and logout invalidate the observation
until a fresh qualified Loadout is received. A documented `EngineerCraft`
with an exact fitted slot and module symbol, explicit supported blueprint,
grade and cumulative Quality can update that verified observation in place.
The explicit `ApplyExperimentalEffect` field confirms a newly applied effect;
ordinary rolls on the same blueprint retain its known effect, while a new
blueprint does not inherit it. Conflicting, incomplete, unsupported or
out-of-order craft events invalidate the observation rather than granting
credit until a fresh qualified Loadout. This follows Frontier's
[Player Journal manual, EngineerCraft](https://hosting.zaonce.net/community/journal/v31/Journal_Manual_v31.pdf#page=40).

An imported build never becomes observed current-ship evidence.

### Copy the fitted ship to a planner

1. In Live Elite, enter the ship you want to inspect. In Scout, open
   **Engineering → Ship builds** and select **Current verified ship**.
   If viewing a planned build, choose **Show current ship** first.
2. Choose **Copy EDSY link** or **Copy Coriolis link**. Paste the link
   into your browser's address bar and press Enter. In EDSY, review the
   import and choose **Okay**. The copy action itself stays on this PC.
3. **Copy Loadout JSON** provides the same build as text. Use this if a
   link is too long. This is a filtered journal Loadout, suitable for
   importing through Scout's clipboard preview.

The copied build includes the hull, module symbols and slots, power settings,
blueprints, quality, experimental effects and reported modifiers. It omits
the commander, ship name, identifier, account and ship IDs, credits and
location. Anyone with a link can read the included build. Your browser
and planner can see it when you open the link. A planner may lack support
for a particular hull, module or special engineering modification.

Scout waits for a complete, verified Loadout. It never exports a saved
target or historical fleet entry as your active ship. A module change or
engineering craft can invalidate the full export even when Scout can
still track blueprint progress. If buttons remain disabled, return to the
main menu and enter Live in the ship to record a fresh Loadout.

### Import a planned build

To import a planned build, copy its full EDSY or Coriolis address, or
export and copy a single JSON build (prefer SLEF, Ship Loadout Exchange
Format). Choose **Paste build link / JSON & preview**. Scout explicitly
reads the PC clipboard; no URL is opened, requested, redirected, uploaded,
or stored. Supported inputs:

- EDSY current v20 (`#/L=K…`) native share hashes.
- Coriolis A-format `/outfit/<ship>?code=…` share links with structured
  gzip engineering records (or no engineering records); recognized older
  links may append a ship-settings field or omit the final non-engineerable
  Planetary Approach Suite. The formerly official coriolis.edcd.io domain
  is also recognized for the same supported formats.
- Data-bearing EDSY `#/I=…` or `/import?import=…` and Coriolis
  `/import?data=…` links (optional build name allowed), including EDMC's gzip/base64 loadout interchange
  and percent-encoded JSON (EDSY additionally supports zlib/base64).
- Single SLEF, journal-style Loadout JSON, and detailed Coriolis JSON.

Native share codes contain planner-local module/slot IDs. Scout maps them
to exact journal hull, item and slot identities using the pinned factual
crosswalk when every engineering-intent row resolves to a distinct verified
identity (including rows excluded for review). The source is then labeled
**share link (mapped)** and the ordinary current-ship comparison and tracking
rules apply. EDSY slot order and explicit overrides follow its published
journal-export contract, including ship-specific armour and named slots.
Coriolis uses its published ship-symbol and slot conventions but qualifies
each slot group only when its order and names agree with EDSY's independent
journal mapping. Some hulls, including Type-8 and Caspian hardpoints in
Coriolis, fail this check; a build with an unresolved engineering-intent
row stays inexact in its entirety. Uncheck **Compare** for a from-scratch
wishlist or export SLEF to compare. Previously saved inexact links remain
unchanged until the original link is re-imported. Data-bearing exact
SLEF/Loadout modules retain comparison eligibility. Native Coriolis detailed
JSON is inexact because it does not provide verified slot/item identity.
Unsupported variants, unknown recipe IDs, custom/pre-engineered EDSY
modifiers, and Coriolis provider-only/unverified modules are flagged for
review and excluded from material estimates. This is an engineering
intent import, not a full outfitting or stat simulator. Older or future
wire formats, unsupported ship layouts, legacy Coriolis modifiers and
short URLs are not guessed. Expand short links in the browser, or use
SLEF JSON if a full link is unsupported.

The decoder bounds the raw clipboard, compressed and decompressed sizes;
requires an official HTTPS provider host and recognized path, rejects
ambiguous query fields, malformed/truncated records, concatenated streams
and invalid slots, and does not execute any imported text. No external
code, provider API calls or provider libraries are used at runtime.

Select **Compare against my currently observed ship** before previewing to
subtract work only when the hull, exact per-slot module symbol, and
blueprint agree. A different equipped module, blueprint or slot does not
receive credit. A same-blueprint observed grade with Quality 1 satisfies
that grade; partial/missing Quality budgets the full estimated rolls for
that grade and all higher requested grades, without repeating earlier
grades already reached. Same installed experimental is credited only on
the exact matching blueprint/module. Higher observed grades can satisfy
lower target grades. A partial target is estimated through the full chosen
grade; per-grade rolls remain editable estimates, not exact recipe counts.
Imported special/unknown recipes, invalid variants and modified-only
native records remain excluded review items. Unengineered target modules
are omitted, not instructions to remove engineering.

Preview shows completed, pending and excluded modules before writing;
an observed loadout change invalidates a comparison preview. Explicit
**Create wishlist** imports supported remaining work into new private
wishlists (one per 24 entries if necessary), never overwriting previous
wishlists or changing an existing active trip. Only imports explicitly
compared against a qualified current ship create automatically tracked
entries. From-scratch imports, unmapped native links, older wishlists, and
manually created ship/personal upgrades remain manual because exact target
slot identity was not established. Raw
external exports and current ship engineering do not go to the website,
HUD or developer bridge; only the existing compact itinerary projection
is shared locally if explicitly activated.

### Automatically tracked ship wishlists

Import a mapped share link, exact SLEF or loadout build with **Compare
against my currently observed ship** checked. The preview explains the new binding. When you
choose **Create wishlist**, each unfinished target is bound locally to that
commander, ship ID, hull, slot, exact module symbol, target blueprint/grade
and target experimental. The original wishlist intent is preserved, and the
planner calculates only remaining work from absolute qualified state. It
never decrements an additive roll counter, so duplicated and replayed craft
records cannot deduct an upgrade twice. A fully completed target stays visible
as satisfied, with no materials or route work remaining. Grade completion
requires quality 1 (or progression to a higher grade); a partially completed
grade retains its full configured remaining-grade estimate. Actual stock is
updated independently by the existing inventory tracker.

Tracked progress persists across Scout restart and page closure. If the ship
is not currently verified, the last verified observation and its timestamp
are retained and marked as such; another ship, a journal gap or historical
archive cannot apply new credit. New observations of the same bound ship
restore remaining materials if its target module or blueprint changed or its
experimental was lost. Unfinished exact targets that are not currently fitted
plan from G0 until a matching module is observed. Editing a tracked entry
explicitly switches it to manual progress; removing it deletes only that
entry. Already-satisfied targets omitted by the original import are not
tracked. To enable this feature for an existing saved target, re-import it
with a current exact comparison.

Activating an itinerary snapshots the then-remaining work and its bindings.
Subsequent verified observations update the frozen trip's grade/effect
completion and required materials without changing its workshop order or
editable wishlist intent. If previously credited work that was not included
in the frozen route reopens, Scout pauses the route and directs the user to
re-preview from the wishlist; no unscheduled workshop is inserted. Manual
unit controls remain available for untracked tasks. A tracked trip cannot be
manually marked complete; refresh qualified evidence, or create a manual plan
if the target cannot be verified. Last verified tracking is explicitly labeled
in Scout. The HUD receives only the existing compact itinerary projection,
not module identities or private tracking metadata.

Tracked records extend the existing local wishlist/trip file shape. New Scout
reads older untracked files unchanged; downgrading to an earlier Scout that
predates tracking may make a tracked file unavailable (older validation
preserves it instead of rewriting it). Reopen it in a tracking-capable build.
All state remains commander-local; nothing is sent to providers or reporting.

Interchange references (format and factual IDs only, no application code
or UI copied): [SLEF specification](https://inara.cz/elite/inara-impexp-slef/),
[Coriolis detailed schema](https://github.com/EDCD/coriolis/blob/master/src/schemas/ship-loadout/4.json)
and its explicit export fields, and EDCD/FDevIDs
[outfitting.csv](https://github.com/EDCD/FDevIDs/blob/master/outfitting.csv)
(blob SHA 4222e51879b99418b54cf9ca74e3f719ec373f72). The embedded lookup
maps exact ordinary module symbols and supported variant identities to
the existing recipe families; unrecognized named special modules are
not guessed. Native share-link reader references (wire-format facts and
minimal identifier/family indexes only; no planner code, artwork, UI,
ship stats, or complete provider database copied):

- [EDSY](https://github.com/taleden/EDSY) `edsy.js` blob
  `dc47b094129cb9baed4fcf07b5166d88ba20e4d4` and `eddb.js` blob
  `24799da1e6263ca12385e149cd49f9129117abee` (v20, Dec 2026).
  EDSY is attributed to taleden, CC BY-NC 4.0; Frontier game data remains
  Frontier's property.
- [Coriolis](https://github.com/EDCD/coriolis) A-format `Ship.js` blob
  `15e82afbb1380d6332392f509015b9726717a699`; factual IDs and slot counts
  from [coriolis-data](https://github.com/EDCD/coriolis-data) tree
  `0db9234b5b9ce8c939ea84133d7ce336eea88e27`. Coriolis code MIT;
  Frontier game data remains Frontier's property.
- [EDMC](https://github.com/EDCD/EDMarketConnector) plugin link formats
  (`plugins/edsy.py`, `plugins/coriolis.py`, `shipyard_url_common`).

Provider IDs are matched to the existing Scout catalogue by recognized
module families and explicit blueprint/effect identifiers; the multicannon
provider `Weapon_Overcharged` alias maps to Scout's `MC_Overcharged`
recipe (identical grade material costs). The indexes are pinned, not
fetched on demand. The exact identity crosswalk uses the same EDSY/data
snapshots above and Coriolis serializer/ship-name contract tree
`68c042ca6e3db62372cbbb2077cf972345511712`; module numeric ID and journal
symbol agree with pinned outfitting.csv. EDSY Copperhead has no confirmed
ship numeric ID in this snapshot and retains from-scratch fallback.
Pre-engineered Coriolis aliases may map a known journal symbol for review
only, never ordinary recipe credit. A provider format or catalogue update
needs repeat qualification. Cross-ship current loadout matching and automatic
material/engineer unlock planning are not included.

### Saved planned builds and recalculation

After previewing an export, **Save target build** keeps the normalized target
in a separate, commander-local library (up to 16 builds). It never saves
the raw external JSON, the current observed ship, comparison credit, a
wishlist, or itinerary progress. Select a saved target and choose **Open
build** to preview it again, optionally checking **Compare against my
currently observed ship** before opening. **Recalculate preview** reruns
the selected comparison against the latest qualified current-ship Loadout
without another clipboard read, including when the old comparison is
marked stale. If the ship or evidence is unavailable/incompatible, the old
preview cannot grant stale credit; wait for a fresh Loadout or uncheck
comparison to plan from scratch. Unmapped native links and detailed Coriolis rows remain inexact.

Save is explicit and identical normalized targets are deduplicated.
**Remove saved build** deletes only that target, never a generated wishlist
or active itinerary. Saved targets persist across Scout restarts and are
isolated by commander, with bounded validated storage; unreadable files
are preserved without disabling ordinary wishlist planning or clipboard
preview. All comparison and recipe validation runs again when opening
a saved target. Each generated wishlist remains a separate snapshot;
refreshing a target does not rewrite existing wishlists or automatically
confirm workshop tasks. Saved mapped targets are revalidated against the
pinned identities when reopened; the original link is not stored.

### Observed fleet (last-known loadouts)

Scout records the complete, normalized current ship loadout automatically
when a qualified Live journal poll supplies a ready observation, even
when Engineering is closed. The **Observed fleet** selector keeps up to
64 distinct ship IDs per commander on this PC; results are paged 16 at a
time and retained across restarts. Ship IDs, not ship names, identify
records. Repeated identical polls do not rewrite the archive, and an
older event cannot replace a newer recorded timestamp. A corrupt or
externally changed archive is preserved and does not disable current
ship comparison or ordinary wishlist planning.

Select **Current verified ship** for current-session credit, or select
a historical observation to inspect the last recorded fitted modules,
grades, quality and experimental effects. Every historical observation
has its own journal timestamp and is **not a live ownership roster**:
changes, sales, transfers or refits after that timestamp may not be
reflected. An imported target can be compared to the selected historical
ship for review-only estimated remaining work, only with exact mapped or
SLEF module/slot identities and matching hull. Historical comparisons cannot
create a wishlist, even when a record is recent or matches the active
ship ID. Recalculate the target from the current verified ship or without
comparison to create a wishlist. A change to either selected baseline
or evidence marks a comparison stale. Saving a target never saves
historical credit. No wishlist or active itinerary is automatically
altered by recording a loadout.

**Forget observation** removes a selected inactive historical record
after confirmation; the currently observed ship is protected, and a
future qualified poll may record a forgotten ship again. The archive
does not silently evict ships at capacity. A full archive requires
removing an inactive record before another ship ID can be recorded.
**Recover from journals** explicitly scans the configured journal folder in
the background, newest sessions first. The scan reads older, complete Live
sessions (Open, Solo or Group) for the currently scoped commander, with
contiguous numbered journal parts, stable files, valid chronological records,
and a terminal Shutdown. It excludes the current and newer filename sessions,
Legacy, training, another commander, incomplete or unverifiable sessions.
It retains exact fitted loadouts and qualified engineering craft observations,
not inferred refits or an ownership roster. Recovery is limited to 2,048 files,
512 MiB, 20,000 directory entries, 64 parts per session and a 120-second scan
budget; the UI reports progress, skipped sessions, limits and merge counts.
A session rejected by those checks may still contain earlier observations,
but they are intentionally not recovered. The newest 64 distinct observations
are considered; an existing newer/equal record always wins, and a full archive
is never silently evicted. Cancel, close Engineering, or change commander/folder
to discard the detached results before they are applied. The worker cannot
write journals, progress, or archive files. Only the still-scoped desktop
merges verified results in a single guarded atomic archive write. A repeat
scan can recover a previously forgotten ship. Recovery is local-only and
never updates wishlist credit, active itineraries, reports, or the HUD.
Current-session validation is still required for an exact comparison to
create a tracked wishlist. No Frontier current-fleet roster synchronization
is included.

## Observed on-foot gear

In **Engineering → Wishlists & planner**, use **Use observed on-foot gear**
to select an individual suit or weapon seen through a qualified Live journal
loadout. Switch suit loadouts in game to populate additional equipment.
Identical models are separated by their exact item IDs (decimal strings,
including 64-bit IDs). The grade and occupied modification slots are locked to
the observation; already installed modifications cannot be selected again.
Choose a target grade and new compatible modifications. The resulting target
uses the existing Odyssey materials calculation and engineer itinerary.

Scout reconciles the target against newer exact-item observations, deducting
only verified completed grades and installed modifications. An UpgradeSuit or
UpgradeWeapon observation can confirm grade, while a complete loadout mod list
confirms modifications. Missing or conflicting lists are not treated as empty.
A sale or incompatible observation retains last verified progress and requires
target review; an unrelated item of the same model never earns credit. Review
targets cannot start new itineraries. Re-observe the gear, or explicitly edit
(detach tracking) or remove its target. Combined plans refuse duplicate
physical targets as alternatives, and active itineraries update from the same
verified evidence. A bound target survives Scout restart; live observations
are session-scoped (up to 32 recent items) and are not a complete locker inventory. Unsupported
catalogue items, unavailable current observations, and historical inventories
do not receive automatic credit. This local UI does not publish item data or
write to the game.

### Historical on-foot gear recovery

Engineering → **On-foot gear** displays exact suit and weapon observations, grade, recorded installed modifications, last observation time, and current-session versus historical status. Scout automatically retains qualified current observations in a separate local, commander-scoped archive (128 distinct items, 16 per page). **Recover from journals** scans older, complete, stable, same-commander Live sessions using the fleet recovery limits; canceling or leaving the view discards an unfinished scan. Recovery merges newer observations without overwriting equal/newer records or evicting existing items. Explicit sale or uncertain modification records are labeled; unavailable modification lists are never interpreted as empty. Incomplete identities, missing/unqualified sessions and items not recorded in the journals cannot be reconstructed. An old observation is not proof of present ownership. Forgetting an inactive observation leaves wishlist targets and itineraries intact; future scan or live evidence can record it again. Historical observations are never used as automatic engineering credit or as tracked-item choices: switch to the corresponding loadout in a qualified current Live session to establish that evidence. No gear archive is sent to the squadron website, Scout Link, HUD or other PCs.

### Direct Rhino login and mothership engineering

Elite can start a game session directly in the Rhino, with the SRV's ID in the LoadGame record and no current mothership loadout yet. Scout waits for a verified matching Rhino DockSRV event and an immediate complete Loadout with a distinct ship ID before it can identify the mothership. Wrong vehicle/ID, a journal gap, a new vehicle transition or an expired dock observation cannot bind an unverified loadout. Once the actual mothership is observed, the normal exact-slot comparison, fleet archive and tracked engineering updates work as usual. The exact Anaconda Mk II grade-3 armour symbol observed in a journal is mapped to bulkheads; unobserved special variants remain review-only. Previously saved build imports with an unknown module warning should be re-imported from their actual export, rather than assuming that every old warning is now resolved.

### Wishlist workspace navigation

The selected wishlist has three local workspace views: **Upgrades**, **Materials**, and **Workshops & itinerary**. The workspace buttons show planned/verified items, material types short or with unknown stock, and itinerary readiness or review status without scrolling through the entire wishlist. The separate Engineering mode bar highlights the last observed native mode. Switching workspace views does not send a native request, replace the draft editor, change the active wishlist, or calculate an itinerary. A different wishlist or loss of the qualified owner scope resets the workspace to Upgrades. The engineer directory remains available under Workshops & itinerary, or directly on the planner when no wishlist exists.

Both single-wishlist and combined itinerary previews are bound in the UI to the displayed travel preference. Changing it requires a fresh preview (or restoring the original preference) before activation can be offered. A newly observed preview synchronizes the preference selector. Stale location/access evidence and explicit activation confirmation remain unchanged; the underlying native itinerary validation is not altered. The workspace summaries are derived only from the existing qualified engineering frame.
