# Scout Connections and Reporting usability pass — 2026-12-27

This is a display-only follow-up to the surface/on-foot and deposit sharing fix (#747), not a replacement for it. The native recovery UI, reporting ownership/consent, credential verification, queue contents, polling cadence, command allowlist, public API and HUD/mining behaviors stay unchanged.

## Cockpit presentation

- Connections shows one instrument per service: journal, HUD data bridge, incoming squadron intelligence, HUD application, website activity, private Scout Link, Raven delivery reporting, Surveyor. Launch/connect, folder and credential controls remain available. The same live controls remain accessible from Reporting; Raven and personal ship sharing have their own controls rather than being conflated with website activity.
- Scout Link standby remains neutral and explicitly says sharing resumes automatically. A real warning, unverified HUD receipt, Raven delivery syncing, missing credentials, or prior ship upload requiring review stays visible. No data still means waiting/unknown, not a fabricated success.
- Reporting prioritizes its three independent channels and the local activity queue. A single queue scope label avoids repeating the same disclaimer in each instrument. Positive unresolved review counts receive attention color; zero and unavailable remain distinct. Squad intelligence lives under Connections, not repeated in Reporting.
- Full exact source details, recovery hints, and evidence timestamps remain available on demand. They do not occupy normal cockpit space. The disclosure state is independent per page.
- Cards are retained by service and visible fields. A timestamp-only heartbeat or unrelated service change does not replace an active control or re-render closed diagnostic evidence. Existing local request gates, debounce, and the host's actual authority checks still apply.

## Verification plan

- Local syntax, Scout desktop and Command Deck regression tests; frozen native WebView2 host independently tests connection status colors, explicit launch, identity, feed, reporting, Surveyor and updater controls.
- Extend independent Chromium dashboard qualification with before/after Connections/Reporting at 880x560, 1024x720, 1250x800 and 1600x900. Capture geometry and screenshots, verify control elevation, horizontal containment, exact states and warning details, evidence-only heartbeat stability/focus, per-page disclosures, queue, safe action requests, update gates, missing credentials, and no stale green/authority.
- No physical PC/gameplay acceptance. Current local environment lacks the Chromium executable; actual layout must be verified with the repository's Windows browser qualification before merge.
