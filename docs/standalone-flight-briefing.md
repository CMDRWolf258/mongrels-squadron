# Scout Navigation — in-game flight briefing

Open **Navigation** in Scout. The existing Mongrel route cards are separate
from the new **In-game plotted route** section. Plot the route in Elite, not
in Scout. There are no route activation, clipboard, autopilot, or game-input
actions in this display.

The briefing shows the destination, current observed system, observed
jump completion and remaining plotted distance, the upcoming eight waypoints,
their per-leg geometric distances and recorded star classes. A star of exact
class O, B, A, F, G, K or M is marked as a standard scoop class; the first
such upcoming star is identified even if it is beyond the eight visible
rows. Unknown or other class strings are not extrapolated. This is a star
classification, not a fuel range/consumption estimate, guarantee of scooping,
or automatic routing recommendation.

## Observation and scope

- A plot is accepted only if the game's NavRoute journal timestamp matches
  the bounded, stable NavRoute.json file and its origin matches observed
  system address, name and coordinates. Repeated addresses or invalid
  waypoints are rejected. The matched plan is held locally; no provider call.
- Track only consecutive FSDJump arrivals matching the next expected
  waypoint address, name and coordinates. A same-location Location observation
  may update the current timestamp but cannot advance progress. A different
  game FSD target or mismatched remaining jump count is labeled separately;
  the briefing is not an assertion that the plot is still selected.
- A plot and jumps received in one poll can be associated with a still
  matching sidecar by verifying the bounded buffered sequence. Sidecar reads
  are retried at a bounded cadence after the original location changes.
- New plots replace old ones. Route clear, commander or journal scope
  change, shutdown, death, divergence, carrier movement or a journal gap
  discard the tracked route. Incomplete or stale frames hide it. A route
  can only be recovered after restart when the original plot event, exact
  matching sidecar and complete observed arrival sequence remain available.
- The separate historical route recovery bridge remains origin-bound,
  with its existing fields and semantics; the new briefing is removed from
  shared bridge and website reporting paths. No HUD update or database
  migration is needed.
- The underlying route has a maximum of 512 unique waypoints. Remaining
  distances are geometric sums, not fuel burn, actual travelled distance or
  an arrival-time promise. Actual game observations are still required to
  validate behavior on the owner's installed system.

Qualification includes exact address/coordinate matching, delayed
sidecar association, target conflicts, divergence, cancellation, completed
route, restart replay, invalid sources, stale/current frame scope, 512-point
bound, journal gaps, bridge isolation, and the packaged WebView2 page.

## Cockpit layout

Navigation keeps the verified Mongrel route tracker in its own compact
card, with the observed in-game plot directly below. The next plotted
waypoint, standard scoop-class candidate and target mismatch are ahead
of the full jump list. Navigation details and recovery stay available
in a disclosure below the briefing; idle or unverified tracker state
remains visible without opening it. Clearing or losing the in-game plot
does not change the separate tracker. No command or route activation is
added to this view; Route Director remains the explicit navigation path.
