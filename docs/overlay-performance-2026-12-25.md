# Exploration overlay dispatch performance — 2026-12-25

The immutable, validated receiver frame is unchanged. The DSS Director,
Exploration Summary, Exobiology, Body Intelligence, Discovery Alerts and
Discovery Log dispatch gates now share their display projections with the
actual renderers. Independent survey changes no longer wake every window.
System/connection/presentation/focus changes, alert phases and identity,
full-log selection, viewport fit retries, pending DOM work, and stale
clearing remain explicit dependencies or retry conditions.

## Repeatable workload

The unified preview regression sends 100 validated frames, with continuous
exobiology spacing updates and intermittent changes to other instruments.

| Instrument | Previous dispatches | New dispatches |
| --- | ---: | ---: |
| DSS Director | 100 | 4 |
| Exploration Summary | 100 | 10 |
| Exobiology | 100 | 100 |
| Body Intelligence | 100 | 5 |
| Discovery Alerts | 100 | 2 |
| Discovery Log | 100 | 3 |
| Total | 600 | 124 |

There are 476 avoided dispatches (79.3%) in this specific fixture. Dispatch
counts are not GPU/CPU utilization, frame rate, memory savings, or an
in-game benchmark. The receiver interval, validated state, journal
collection, alert timing, and authorization policies are unchanged.
The Windows unified preview also exercises actual native views and logs
dispatch counters; it verifies banner phase transitions, expiry, log updates,
offline clearing and stable exobiology fit. This is not a physical gameplay
test. No change to the deferred Raven or Surveyor session-authorization issue.
