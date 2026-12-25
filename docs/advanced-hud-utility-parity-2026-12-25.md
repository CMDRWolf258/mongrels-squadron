# Advanced HUD — utility instrument parity (follow-up to Build 147)

## User-facing changes

- **Mining Intel:** nearest five saved deposits for the selected signal on the verified current body, plus a selected deposit outside that list. Distance is computed using the compass's existing verified surface projection; unqualified position is explicitly unavailable. No location coordinates are included in the renderer frame.
- **Notes:** existing HUD Controller saved notes, readable even if Scout is disconnected. Only the explicitly selected instrument receives the local note. Scan/visibility gates and transport expiry remain in force. No web access, new persistence or reporting.
- **Route Itinerary:** the next six verified stops, remaining route progress, planned fuel stop even beyond six stops, neutron waypoint labels, existing qualified arrival cue, and mandatory planned refueling hold. Neutron replot routes show waypoints rather than claiming exact jumps or a fuel plan. No route activation, clipboard or game input. This consolidates the old waypoint, fuel and arrival-signal instruments; the Navigation Director remains independent.

All three are opt-in for each of the four profiles. Ten-window concurrent limit is unchanged; existing selections, appearance, position, scale and opacity are preserved. Utility layout, opacity and activity sidecars are isolated from Build 147's files. At small sizes lower-priority rows are omitted with an explicit count, not a scroll bar or automatic window resize. Selected mining targets outside the nearest five are identified and prioritized.

## Qualification

The source regression suite covers the local notes permission and disconnected/expiry paths, same-body distance ordering and missing fixes, wrong route and expiry rejection, exact fuel stop beyond the visible window, and rollback settings. Windows qualification renders the actual package's three new Studio previews and the three independent native windows, including their transition to offline notes and disconnect. No in-game PC/Elite test is implied.
