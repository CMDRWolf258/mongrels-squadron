# On-foot own-status instrument

Build 240 added isolated AX and On Foot profiles. Scout 349+ already
projects optional on-foot health, oxygen, temperature, gravity and
selected weapon from the current-session Status.json observation.

This increment makes the existing Advanced **Own status (ship / on
foot)** instrument adapt to a qualified on-foot observation. Its
instrument ID, existing layouts, appearance, opacity, position and
window budget do not change. No separate panel is automatically enabled
and no existing profile is rewritten. On Foot wide/compact starter
presets now explicitly select Own status; the compact preset replaces
Nearby Scout Jobs to keep four non-overlapping windows. Studio previews
the corresponding synthetic on-foot layout when editing that profile.

The live frame requires fresh connected Scout, the standalone
current-journal-session dashboard association, exact current system
address, a non-future observation no older than 30 seconds, positive
on-foot flags and no incompatible vehicle flags. The existing Scout
qualification is not relaxed. Only allowlisted measured values and
explicit game warning flags are copied into the display frame. Missing
values are marked unavailable and never substituted with zero. A stale
or contradictory on-foot claim suppresses own-status data instead of
borrowing retained ship values. Returning to a vehicle uses the existing
ship-status projection. This does not expose suit battery, shields,
ammunition or inferred combat data; game telemetry has not established
those readings.

The on-foot instrument uses independent health and oxygen meters,
temperature (K), gravity (g, matching Scout's existing normalized field),
atmosphere, selected weapon and explicit low-health/oxygen or temperature
warning cues. The renderer verifies displayed meter values, widths,
unknown states, warnings and active layout through its existing DOM
acknowledgement. No input/game automation, website/Scout changes or
mining continuity changes. Only the existing Own Status key and
first-party HTML/Python are touched. AX profile remains available;
specialized AX telemetry and controls are a separate later increment.

Eight local offline suites passed (combat, transport, layout, controller,
appearance, instrument layout, unified capture, Scout/HUD integration).
JavaScript extracted from live own/target and Studio previews passed syntax
checks. Native/packaged Qt render and 300/360/500 px on-foot layout tests
are included in Windows qualification. Physical gameplay is not yet tested.
