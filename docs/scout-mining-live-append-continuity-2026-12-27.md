# Live ore-collection append continuity (2026-12-27)

Owner reports Scout 345 / Advanced HUD 234: while collecting ore from
surface mining rigs, all overlays flicker, the HUD's Scout connection drops
and restores, and Scout itself warns or stalls. This is distinct from the
previous surface-coordinate-only display gaps. Current releases 349 / 240
primarily add optional on-foot/AX features, not this correction.

Reproduced a concrete disconnect mechanism with the existing native desktop
poll, actual loopback HUD HTTP endpoint and synthetic Rhino refinery journal:
a qualified live append that is read before its terminating newline is
published immediately as unqualified (503). The next desktop poll can
recover after the game finishes writing. A slightly future-dated record is
also deliberately held at the exact append cursor until its timestamp
qualifies. Physical ore collection has not yet been traced with the
incident journal or warning; other sources of stalls remain possible.

The normal desktop journal worker now gives an already-qualified live
append up to three short re-reads within a 400 ms settling window (50,
100, 200 ms delays, limited by elapsed time). This is a bounded retry
budget, not a hard disk-I/O deadline. Only the reader's existing
liveAppendCatchup evidence allows it. Every retry uses the normal parsing,
identity, timing, capture and cursor verification; no future record is
accepted, no snapshot freshness is renewed by a retry, and the existing
five-second bridge expiry remains unchanged. Persistent incomplete tails,
hard clock violations, actual shutdown, replay, replacement and gaps
still fail closed. The archival view and Surveyor finish run after the
settling attempt rather than after each retry. The desktop status distinguishes
a normal pending live append, a clock wait, a blocking clock discrepancy,
and historical replay.

Regression with the actual desktop reader and HTTP bridge: the first split
refinery record previously caused HTTP 503; with the change four consecutive
records each complete
in the same poll and keeps the same HUD session, with accurate exactly-once
tonnage. A persistent incomplete tail still returns 503 and recovers
without duplicate tonnage; split shutdown still returns 503. Controlled
clock fixture proves no acceptance or capture of the future record until
clock catch-up. Local journal, desktop, development bridge, HUD integration,
mining productivity/history, reporting cutover and persistent/shadow
Surveyor suites passed. No user journal copied into the repository;
no HUD renderer, authority gates, data format or release policy changes.
