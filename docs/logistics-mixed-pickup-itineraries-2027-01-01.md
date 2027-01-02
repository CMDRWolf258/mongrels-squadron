# Mixed-supplier pickup itineraries — January 1, 2027

The member logistics planner can turn the selected combined-supplier or
lowest-cost procurement proposal into complete pickup/load groups. The commander
explicitly chooses a return/receiving or carrier staging system; the reference
system is an option, not implicitly the receiver. Each load starts at that
system, visits its listed suppliers and returns there to unload. This does not
plan an initial repositioning leg, docking/approach time, fuel, actual jumps or ETA.

The comparison first packs each supplier's allocated commodity quantities into
full holds and one residual, reusing the current priority-ordered packing
routine. Repeated full loads are compressed. It compares independent supplier
shuttles against capacity-conserving combinations of residual pickups. The
combined grouping reaches the minimum shared-hold load count; two bounded
residual grouping strategies are evaluated when trustworthy geometry exists.
Within each circuit, nearest-neighbour ordering and bounded 2-opt may reduce
straight-line distance. The selected priority chooses fewer loads or shorter
geometric distance, with transparent alternate estimates. These are feasible
heuristics, not a globally optimal vehicle routing solution. Station visits may
increase when combining pickups saves unloading trips.

System position evidence is taken only from eligible, physically reconciled
market observations with trusted coordinate provenance. Same-system position
evidence may be reused; conflicting triples, identities, and manually entered
coordinates are checked. The return-system name can match available market
evidence; otherwise the commander can enter all three coordinates. Missing or
conflicting geometry automatically falls back to **quantity-only grouping**:
no distance, optimized visit order or fabricated location. Itinerary capacity
is limited to 100 selected suppliers, with paginated load groups.

The exact purchase proposal's market/commodity quantity and price totals are
preserved. Unallocated requirements remain separate. No purchase, stock
reservation, delivery, custody, navigation or Scout activation occurs.
The itinerary is an advisory local calculation; copying plain-text load groups
is explicit. Search batches, changed allocations/filters and expired market
observations invalidate previous itineraries; no new market calls, API,
backend storage or desktop release are needed.

## Paired Controller pickup guidance

Copy a selected pickup load to Scout, review it and accept it. On any Flight
Deck profile, open **Pickup Itinerary** below Overlay Options. The summary
follows the current supplier when it still has items to buy. Otherwise it
shows the first outstanding stop. The full list keeps the website order and
labels quantity-only plans. Each amount covers one trip, even when several
identical loads were grouped on the website.

Scout counts matching journal purchases. Check your hold before buying or
returning, especially after transfers, sales or a skipped same-second purchase.
A completed list does not establish cargo custody or delivery. Review paused
counts and resume in Scout. The Controller cannot accept, clear or advance a
plan, set a route, or update a squad record.

Scout sends accepted stop rows on the existing local bridge separately from
the cargo overlay. The paired Controller uses its ordinary state poll. Its
display expires within five seconds of the last successful HUD read of Scout,
or sooner on detected disconnect, hidden page, plan expiry or removal. A
website outage alone does not invalidate journal counts. A fresh snapshot can
restore them. Basic briefs, previews alone and older Scout versions have no
pickup panel. After a HUD update, reload an already-open Controller page.
