# Standalone Scout reporting candidate — controlled handoff

## Before switching

- Keep EDMC installed as a fallback. Do not run EDMC Scout reporting and standalone reporting concurrently.
- Download the trusted commit-specific candidate ZIP and compare its SHA-256 with the release checksum. The build is unsigned.
- Exit standalone Scout and use the graphical installer. The candidate starts in normal mode; no development launch flag is required.
- Close EDMC and verify its outgoing activity and Raven deliveries are complete. Issue a separate owner-bound Scout token through the website and revoke the old reporting token before enabling standalone reporting. Do not paste any credential into chat.
- Connect HUD. An occupied port is a blocker, not permission to displace the existing owner.
- Enter the game and perform a normal fresh journal action. In Website identity, verify and save the new token for the same commander. Connect persistent Surveyor if desired; the old database is copied once and never overwritten. Save the Raven API key under Raven connection. Confirm that it belongs to the observed commander.

## Representative qualification

Start independent website reporting only after the handoff is confirmed. Optional owner ship sharing enables Route Director. Start Raven reporting separately when ready. Use ordinary gameplay, not a large reward-producing or irreversible action just to test:

1. Check HUD/iPad system, ship, fuel and cargo. Confirm a hyperspace arrival and station docking appear.
2. Complete one normal reportable activity. Check the website's actual receipt/progress; the local queue alone is not a receipt. Review ambiguous results without automatic resends.
3. If applicable, check a single construction delivery against Raven's authoritative requirements, then verify the overlay. A local preview is not a confirmed delivery.
4. Check normal exploration or mining when convenient. Confirm existing expedition history and a new observation. Check route planning only with explicit activation.

Do not assume all features are live-qualified from synthetic tests. If unexpected duplicate, uncertain, missing or incorrect reports occur, stop that writer and review before continuing. Note that production queue pacing can delay a report.

## Fallback

Stop and drain Raven and website reporting, pause persistent Surveyor, and disconnect HUD to clear remembered restoration before exiting Scout. Review uncertain reports. Restore an appropriately authorized EDMC credential only after standalone reporting stops; revoke the standalone token if abandoning that owner. Reopen EDMC and verify its HUD connection. The original Surveyor database is retained but observations made solely in the standalone copy are not automatically merged back. Do not delete EDMC until the candidate is satisfactory.

Candidate release packaging and automated tests are not proof of live server acceptance. No cloud resources are added by this release.
