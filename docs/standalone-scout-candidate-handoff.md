# Standalone Scout reporting candidate — controlled handoff

## Already running standalone Scout?

For an ordinary same-channel update, use **Check for updates → Update and
restart**. You do not need to repeat EDMC migration, request a new token,
or have Elite running. The verified updater stops and drains its existing
writers. Qualified saved website/Raven reporting can restore after a fresh
game observation, with the same commander, journal folder and credentials;
temporary website connectivity failure waits and retries. If authorization
or outbox evidence requires review, follow the displayed instructions instead
of repeatedly resending. Prior unresolved receipts are preserved. A new
installation or a deliberate change of reporter still requires explicit
authorization. EDMC is not required to run the standalone candidate.

## Before switching from EDMC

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

## Consolidated Phase 6 / release-readiness check

Use one normal gameplay session rather than testing every intermediate commit. Before switching channels, record the version, build sequence and commit shown in Scout's sidebar or Settings / Diagnostics. A development build can update directly to a newer published development build; it cannot become a reporting candidate through the updater. The initial reporting candidate needs a one-time manual candidate Setup upgrade; newer candidates with the updater can update in their own channel. The installed executable, local preferences and records should remain intact after an in-channel update. Do not activate reporting merely to test updating.

- Installation: confirm the intended build, check for updates and verify settings and journal folder persisted after an ordinary restart.
- Normal gameplay: confirm commander, ship, system, a hyperspace arrival, docking, HUD/iPad and a representative activity. Only activate a new reporting owner after the explicit handoff above; check the website receipt separately from local observations. If public EDDN is opted in, inspect the individual market or docking receipt during normal station use. Check Raven only when relevant. Stop the relevant writer on ambiguous or duplicate activity.
- If convenient, open frequently used Scout pages and confirm the interface is usable at your normal resolution. Report anything materially incorrect or unusable instead of auditing every page or statistic.
- Record only the build identity, pass/fail, affected page or service and the symptom. Do not copy tokens or raw credentials. Keep EDMC installed until the actual standalone workflow is satisfactory.

For optional EDDN sharing and automatic station prices, see the
[Mongrel Tools community-data setup](https://mongrels-squadron.pages.dev/mongrel-tools/#community-data).
The individual public, private squadron and Frontier docking receipts are
separate. Neither public sharing nor direct personal Inara/EDSM integration
is required for squad reporting.

Automated qualification covers synthetic behavior and packaging; it does not demonstrate live gameplay, visual appearance at every Windows DPI or actual server acceptance. No need to perform every specialized gameplay activity in one session.

## Remaining EDMC compatibility audit (Phase 11D)

The standalone journal reader, website/Raven writer handoff, route controls and persistent Surveyor use standalone lifecycle code. The shared intelligence, Surveyor and Raven Python modules live in the legacy download directory but do not import EDMC; the existing local port and endpoint names are compatibility contracts, not a dependency on running EDMC. The original EDMC ledger is an optional migration source, not a new writer authority. Retain it for fallback.

The legacy HUD cargo-priority action now has a standalone local implementation. It redistributes only interchangeable non-stolen cargo among current mission requirements; tagged cargo remains reserved to its own mission. Selection is scoped to the current observed commander/reader session, clears when observation disappears or the faction is no longer present, and does not write to the website, report progress, import EDMC preferences or persist across Scout restarts. Verify the existing paired HUD/iPad priority control during an ordinary cargo mission if convenient.

Still review site-feed acknowledgement (currently rejected by standalone), mission requirement sync write lifecycle and specialized intelligence/controls against actual candidate evidence. Do not enable additional write authority merely for parity; distinguish implemented contracts, release policy, and live receipts. No claim of complete EDMC retirement until gameplay qualification.

### Alert acknowledgement and mission synchronization

The existing native HUD alert acknowledgement endpoint is now implemented for an explicitly activated reporting owner. The operation checks current local alert IDs, reloads the same active credential, verifies the commander and current authenticated feed, and sends one explicit request to the existing owner-scoped endpoint. Only a matching receipt is accepted; uncertain responses are not automatically retried. The existing reporting-stop drain covers this operation. No automatic acknowledgements, reward changes or new resources. Mission requirement synchronization already uses journal-derived accepted/progress/terminal events and the durable live outbox; the HUD now reports its write availability from the active reporting authority rather than a hard-coded false. This does not establish a successful live server receipt. Keep actual alert and mission synchronization qualification distinct from the mocked HTTPS tests.
