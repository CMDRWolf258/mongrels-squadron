# Ship fuel instrument — 2026-12-27

## Pilot-facing behavior

The Own Ship overlay now distinguishes the existing main-tank percentage and quantity from the separately observed reserve quantity and total. The six metrics occupy the existing three two-column rows: current/unladen jump range, total/reserve fuel, cargo/mass. The source hierarchy, shields, power distributor, on-foot vitals, warning states, and existing saved geometry remain unchanged.

The main gauge is qualified by observed tank capacity and a main quantity within that capacity. Missing capacity does not hide an observed quantity; missing reserve is unknown, not assumed zero. Total requires both quantities, and zero is a legitimate measurement. The percentage cannot announce 100% from rounding; where one-decimal quantities appear equal before actual full, the tank caption marks them approximate.

A short green sweep around the existing ring marks a transition to exact observed main-tank full. Duration 1.4 seconds; no full-window takeover. Only a same-ship, same-capacity live observation previously at or below 95% arms the sweep. It does not replay on startup, repeated full readings, jitter above 95%, stale/retained mothership data, unknown readings, changed ship/capacity or reconnect. A low-fuel warning takes priority. Reduced-motion/system and off settings suppress the animation without queuing it for later. This is a visual milestone, not a verified refueling transaction or a statement about reserve capacity.

No changes to Scout journal ingestion, mining, route authority, fuel controls, sync/reporting or published packages.

## Evidence and qualification

- Offline deterministic exercise of actual JS display/motion and independent Python native expectations, including unknown/zero/inconsistent cases, near-full, threshold, duplicate, stale, changed ship and disabled motion.
- Existing combat/on-foot/AX projection and appearance/label consistency checks.
- Native acknowledgement verifies main percentage, main caption, total and reserve as rendered, including retained mothership.
- Qt compact layout stress uses near-full quantities, asserts the six metrics and a single-line tank caption at all reviewed widths. Frozen package qualification exercises exact full, jitter, stale, unknown and motion suppression against the actual animation.
- PR Windows/WebView2/Qt/compact/frozen qualification is required before merging. Actual gameplay and official release qualification are separate.
