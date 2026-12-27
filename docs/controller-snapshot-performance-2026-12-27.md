# Controller snapshot performance — 2026-12-27

Follow-up to Controller single-flight polling and stable DOM update pass. Scope is
the read-only Carrier PA fields in the existing Controller state response, not
the command path or Scout producer. One detached observation is already captured
under the Scout lock; PA context, options, owner identity and published settings
now resolve from it rather than repeatedly cloning complete Scout state.
Settings retain existing local-override/owner/published/default precedence.
Carrier details are independently detached for the response. No persistent cache
or changed refresh interval; no change to mining selection, carrier navigation
authority, voice events, PA write authorization, updater or packet schema.

## Offline measurement

Same synthetic exploration/target/site-feed fixture, same interpreter, 100
unprofiled calls then 100 profiled calls. Response JSON size remained 12,853
bytes. These are local timings, not a claim about in-game FPS or latency.

| Metric | Before | After |
|---|---:|---:|
| Complete Scout snapshot reads per Controller response | 36 | 23 |
| Median local Controller response assembly | 3.480 ms | 1.158 ms |
| p95 local assembly | 6.371 ms | 2.254 ms |
| Profiled time, 100 calls | 0.568 s | 0.258 s |

Permanent regression exercise uses a separate synthetic fixture. Generic PA
projection formerly needed 13 Scout reads; the 109-row registry fixture (99
unique choices in the existing 100-row window) needed 1,203. Each now needs zero
additional Scout reads; full Controller fixture uses 24 reads with either
registry size. Exact previous field assembly parity, owner vs visiting vs
local voice precedence, published roles, duplicate/capped registry choices,
nested-field isolation, and replacement of the observation during a response
are checked. A stale observation cannot authorize a voice settings write.
The ordinary live command and event path retains no-observation resolution.
No live-game performance claim; no new release publication in this source pass.

The remaining full reads include mining/navigation helpers with selection
side effects. Do not blindly share/memoize those calls. Prioritize pilot-facing
milestone animations and cockpit interface work after this targeted optimization.
