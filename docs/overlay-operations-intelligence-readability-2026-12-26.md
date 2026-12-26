# Operations and Scout intelligence overlay readability

Focused presentation pass for Mission Control, Trader's Outpost, Scout Board,
Nearby Scout Jobs and System Intelligence. The existing cockpit theme, saved
geometry, profile selection, opacity and gesture/refresh behavior are unchanged.

- Mission Control: correctly inflect the order count and separate qualified
  progress quantities, percentage and target-met cue. Keep the existing
  single progress indicator and preserve unknown values and historical status.
- Trader's Outpost: correctly inflect the route count, align negative/zero/
  positive estimated profit values with their unit labels, keep unknown
  buy/sell price counterparts explicit and visually distinguish the two
  endpoints of each route leg. At compact widths the FROM and TO rows stack
  instead of squeezing long system and station names into half-width columns.
  Wide panels retain a side-by-side route and directional arrow. No route
  selection, market assumption or navigation behavior is changed.
- Scout Board and Nearby Scout Jobs: visually separate claim, job status,
  reward, bonus reason and observation details; retain explicit stale
  qualification and hide unavailable values as before. Display the existing
  nearby qualification consistently with the Scout Board.
- System Intelligence: improve population hierarchy/right alignment, retain
  exact controlling-faction and system names, and apply the reviewed government
  and faction state vocabulary. Keep the current local-journal source
  distinction; broader Data Display source details remain in Intelligence.

No new polling, animation, proportional material bars, external assets,
persistent preferences or changes to reporting and authorization. Source ages
and observation detail are kept on these operational overlays; empty footers
do not reserve space. Actual game presentation remains subject to player review.

## Validation

Local display-only fixtures execute the actual templates, verifying direction,
count grammar, signed/zero/unknown values, estimate units, labels, timestamps,
custom names, stale/unknown and disconnected clearing. Existing appearance,
catalog, instrument layout, operations frame, Scout intelligence frame and
transport tests passed locally. Native Windows compact regression captures both
ordinary and long-label stress previews at 300 and 500 pixels for the five
affected instruments, checks direction and horizontal containment at 300,
360 and 500 pixels across the complete instrument collection. Existing real
browser pairing tests assert the new visible profit/claim structures. Native
and installed package results are required before release; no physical game
session is claimed.
