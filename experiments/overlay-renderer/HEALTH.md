# Internal renderer health protocol

Explicit unified preview `--health` uses stdout only for a bounded JSON heartbeat every 500 ms. It is mutually exclusive with diagnostics. The parent-side lease validates the exact selected instrument inventory, schema, monotonic sequence and boolean flags. No route names, game data, actions or credentials are emitted. A missing heartbeat expires after two seconds; malformed, replayed or closed streams invalidate the lease. Each child requires its own lease.

Each selected native instrument reports loaded, pending, visible and verified flags. Verified means a previous successful render callback, no pending render and a visible window at the heartbeat sample. It is **not** proof that the latest input is painted, that a historical display is current, that the game compositor shows it, or that click-through is working. A healthy hidden instrument is distinct from a verified visible one. Do not suppress a legacy overlay merely because the child is running or loaded.

The Windows regression observes actual native navigation heartbeat changes, telemetry timeout, recovery, offline and EOF. Additional parent lifecycle wiring, multi-instrument stale-frame correspondence, explicit fallback rules, hung-process containment and physical game testing are required before enabling legacy suppression. No production HUD/Scout changes.
