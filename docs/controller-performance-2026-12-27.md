# Controller performance, pass 1A — 2026-12-27

Scope: existing HUD Controller only. No changes to Scout ingestion, its loopback cadence, mining logic, private data contracts, layout settings, overlay animation or visual design. Keep cockpit design and planned SCAN COMPLETE cue for pass 2. This is an intentionally small, measurable change; not the final performance audit.

## Implementation

- Timer uses `pollState()`, which skips an ordinary background read if a controller state read is outstanding or the browser document is hidden. Normal visible 1s cadence and 4s request timeout remain unchanged. State reads additionally race a hard client-side deadline (including response parsing), so an abort-ignoring fetch cannot strand the single-flight reader. Explicit button-driven refresh/pairing can still start immediately, including while a prior ordinary read is outstanding; existing mutation epoch, controller generation/revision and request sequence fences remain intact. All success/error/early return paths release the counter in a finally block. Visibility refresh continues to invalidate/reacquire route authority; initial pageshow no longer duplicates the initial read, and persisted back-forward restores still refresh. The independent 200ms freshness check is unchanged.
- Separate PA rendering from the global Controller render: skip voice catalog, profile options and cue field work if not on Carrier PA; paint the latest accepted state when opened, without a new request. Once visible, share the catalog group markup among six choice controls rather than build the same catalog six times. Focused selections, unavailable voice identity, carrier scope, voice settings/actions and worker operation preserved. No change to user-triggered voice status queries or background speech.
- Cache generated markup exclusively owned by seven read-only or alert-list renderers (recent targets, modules, cargo mission needs, stolen cargo, cargo items, faction alerts and order alerts). Skip replacing an unchanged DOM subtree. Changed values/status still repaint normally; ACK handlers get bound on replacement, untouched ACK nodes stay bound. No changes to saved mining location rendering.

## Measured local regression (deterministic, mocked transport and DOM)

Baseline exact controller source blob `49821358863c8ac958b6a4307c2107e7b61f0d7f`, main `5bfa59352206e75cb7c5fd63724bca3e2bf8f188`. Same production JS through Node VM with delayed synthetic HTTP and identical snapshot fixtures:

| Case | Baseline | Candidate |
|---|---:|---:|
| Three unanswered ordinary timer-equivalent state reads | 3 | 1 |
| Five identical renders, seven selected list containers | 35 subtree replacements | 0 |
| Initial inactive PA voice select population (one representative select) | 1 markup write | 0 |

These are **operation counts**, not claimed real-machine CPU/GPU/FPS improvements. Visible UI polling remains 1 Hz; no telemetry slowdown. The explicit/forced request may overlap one already-in-flight ordinary read, by design, so a pilot action is not held behind a slow response.

Local passed: full shipped Controller smoke (new single ordinary read, forced/pairing response, late response fence, rejected read recovery, hidden skip, unchanged list writes, latest PA catalog on reveal), HUD refinement, all 18 mining browser regressions, HUD feed resource budget, and Python syntax checks. Local real-browser attempt could not start: environment's Chromium wrapper points to missing browser binary. Added deterministic real-browser performance regression to existing remote HUD Refinement Regression job (resource counts, changed cargo, unchanged ACK element and handler, immediate PA reveal, hidden/resume). Require end-to-end PR CI and exact release review before delivering any update. No CPU/GPU measurement or live-game validation claimed.

First remote qualification exposed the abort-ignoring hung response case and a new synthetic ACK fixture whose fixed clock prevented the existing pointer interaction hold from elapsing. Corrected these in the same PR; explicit resume-triggered overlap now exercises the original actual HTTP inversion/late-response safety test without reintroducing ordinary timer overlap. The browser ACK check advances its fake clock through that existing hold. Require rerun success.

Additional measured server-side baseline (unmodified HUD backend, offline synthetic profile-tablet fixture): 100 controller_state calls yielded 3,600 scout_state calls (36 full snapshot copies per response), and cProfile attributed ~0.263 of 0.497 profiled seconds to that method. A separate unprofiled 100-call run measured median 3.46ms / p95 7.48ms, ~12,853 response JSON bytes in this local environment. These are fixture-specific measurements, not Windows or gameplay resource figures. Nested mining projections have genuine selection/navigation side effects, so do not indiscriminately cache or bypass them; preserve mining behavior and scope, plan read-only request projection separately.

Remaining pass 1 work: assess other confirmed broad snapshot/hidden render work and profile actual Windows resource use before changing any producer/transport timing. Keep site interactions/authority, existing route freshness, and mining behavior intact. On-foot/AX and residual mining gameplay acceptance remain separate.
