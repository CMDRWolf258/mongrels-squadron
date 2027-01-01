# Combined commodity sourcing — January 1, 2027

The mixed-operation planner can compare purchase proposals for its outstanding,
explicitly market-eligible requirements. It uses the existing authenticated
Trader's Outpost market search and the existing sourcing eligibility checks
(Spansh, Ardent and Scout data as available). There's no new endpoint, storage
resource or background market refresh. Existing market search/cache behavior is
unchanged. Search requires manifest confirmation, reference system, compatible
landing pad, available hold, radius and age limit. It issues up to four
sequential requests per user action and retains completed observations for the
next batch. A stop, retry, or refresh is explicit. Search failures, missing,
rare, cached and partial snapshots are distinguished from qualifying stock.

Market grouping uses physical IDs and mutually consistent system/station names,
pad and reference distance; conflicting IDs are excluded conservatively.
For each commodity, the lowest purchase-price allocation fills up to the
unmet requirement from reported stock. Two bounded greedy grouping strategies
compare opportunities to obtain that same quantity across fewer distinct
suppliers and station-only loads, choosing the best of those alternatives
and the baseline. The comparison includes exact integer credits, any extra cost,
stock, unallocated tonnes, returned observation time/source and the
minimum shared-hold loads versus loads if each supplier is visited separately.
Supplier results are paginated in groups of 20 so large searches do not mount thousands of cards.
The solver is heuristic, not a global optimum, route, ETA or jump estimate.
It does not combine rare allocations, Fleet Carrier access, transactions,
reservations, custody or actual delivery confirmation.

Changing manifest, capacity, search filters or confirmation invalidates the
comparison, including late replies from an obsolete search. The local view
re-evaluates observation age without contacting a server. Portable draft files,
ordinary individual commodity searches and Scout flight briefs remain unchanged.
