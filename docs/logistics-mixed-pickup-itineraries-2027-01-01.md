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
