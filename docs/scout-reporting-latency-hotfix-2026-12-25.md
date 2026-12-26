# Urgent Scout bridge continuity hotfix

Owner reports Scout 252 / Advanced HUD 170 repeatedly disconnecting and
repopulating every minute or two without either desktop process restarting.

Confirmed source issue: the active reporting worker sent HTTP reports on
the same serial executor that reads live journals. Desktop publishes Scout
state only after that call returns. A single report HTTPS request can wait
8 seconds, while the HUD bridge rejects a state older than 5 seconds.
The previous implementation therefore has a direct path to ecosystem-wide
flicker on a slow report, rather than merely a single overlay redraw.

Fix: claim the exact report and persist its sending marker on the existing
journal-owned SQLite connection; send the bounded request on a single
network-only executor; process its matching receipt back on the original
SQLite thread. Keep at most one in-flight attempt, existing pacing and
retry/review rules, owner/release gates, journal verification and 5-second
bridge expiry. Stop blocks an unsent request, including during connection
establishment. Close joins the existing attempt and settles its receipt
before releasing the outbox owner or remembering update authorization.
Interrupted sends retain the existing durable reconciliation behavior.

Regression: injected held website response across 79 simulated seconds
with real Desktop.read and HudBridge.publish/read_state calls, continuous
session/receipt and fresh bridge state, new journal capture during send,
one POST, stop/drain, real invalidation and preserved pending receipt.
Additional stop-before-POST and updater ambiguity tests. All reporting,
desktop, command-deck, HUD integration, dev-bridge and startup suites
passed locally. Physical gameplay confirmation still required; no local
user logs were accessed. No HUD rendering, format, freshness or report
schema changes.
