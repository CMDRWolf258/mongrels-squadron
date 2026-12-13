# Phase 3A · Local intelligence

## Implementation checklist

The five local features are released. Use `python3 scripts/verify_mongrel_downloads.py` from a matching checkout to verify a future release. The product versions are independent of HUD manifest version 1 and Scout bridge version 9, which remain unchanged.

- [x] Scout 1.14.18 adds opt-in collection, configurable storage and retention, a bounded worker, journal checkpoints, redacted manual export and a local clear control.
- [x] The same local database accepts time-stamped community directory reports and supports a read-only fallback. The user-local capability is separate from site credentials. The bridge accepts no remote clear action, journal path or export destination.
- [x] HUD 0.18.48 connects Data Display to the persistent cache. The paired Intelligence tab shows evidence counts, outstanding research, local coverage and connection health. Controls request new records, rescan all, cancel or export on the PC.
- [x] [Scout #297](https://github.com/CMDRWolf258/mongrels-squadron/pull/297) merged after all five checks passed. Both public routes delivered the same verified 1.14.18 ZIP. SHA-256 `abfe6e9aeba06ab967522884f154513cb7671c0d429ad3a8de9d9b6bd15f0379`.
- [x] [Windows release qualification and build](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/49064923691) passed. The [production HUD ZIP](https://mongrels-squadron.pages.dev/api/downloads/mongrel-hud) matched the GitHub release asset (115,335,341 bytes). SHA-256 `cf755cc3dd5784eb1081bf75760940d383691c6bb385f362aaa2d099ef7b8727`. The embedded runtime version, controller and README matched HUD 0.18.48. The [production Scout download](https://mongrels-squadron.pages.dev/api/downloads/mongrel-scout) and [alternate route](https://mongrels-squadron.pages.dev/downloads/mongrel-scout.zip) were checked separately. These links roll forward on future releases.

## Storage and privacy

Collection starts off. Enable it in EDMC under Mongrel Scout and save. Historical scans cover all profiles in the configured EDMC journal folder. Only enable with their agreement. Normal Scout transmissions and Surveyor remain separate. No network client exists in the collector.

The worker reads complete lines from Journal*.log. It checkpoints a byte offset, a digest of the preceding bytes and sanitized session context in the same transaction as the records. A new scan resumes interrupted work. Use Rescan all after replacing an old journal in place. Oversized or malformed records are skipped. Progress reports skipped records and file errors. The original files are opened read-only.

The separate intelligence.sqlite3 file in %LOCALAPPDATA%/MongrelScout defaults to 64 MiB and 90 days from ingestion. Limits range from 8 to 512 MiB and 1 to 3650 days. Space is reserved for incoming records. Oldest receipts can expire early under pressure. SQLite recovery files, quarantined damaged databases, the private local key and manual exports are separate from this budget. A newer unsupported schema is left untouched. Never share the database or intelligence.key.

Use Export JSON to replace evidence.json in that folder. The file holds up to 5,000 recent observations with a 5 MiB observation budget. Unmapped field names and service strings are research leads. Unknown values and private free text are excluded. Only matching Live Market and Outfitting sidecars are read. Market catalogues stay local. Exported outfitting listings are filtered to MERC offers. Review the remaining system names, markets, equipment and times before manually sharing. Disabling stops collection. Clear also removes this feature's active cache, observations, checkpoints and current export. Previously shared copies and quarantined files are outside this control.

The [eight Phase 2 evidence requirements](law-disorder-phase-1d-follow-up.md) stay open until independently verified. No observation changes reward, voucher, carrier, BGS or security policy. No new Cloudflare runtime requests, data storage, schedules or paid services are required. Only the two existing Scout ZIP builders include the new Python source for distribution.

## HUD and controller

The paired Intelligence page reads local status while visible. Tap a health row to see the last observation, last request where available and recovery guidance. A five-minute gap produces a stale label for provider requests and EDMC journal observations. A quiet game may produce no new events. The display does not test providers or restart anything. Ardent Insight is unconfigured because the current commodity search uses Spansh.

The Data Display stores already requested community directories when collection is enabled. If Spansh fails, the HUD checks its existing memory cache and then Scout by system address and name. A cached report shows its source and age. EDData service supplements and Raven designs belong to the report that supplied them. Missing services remain unknown. Raven logistics keeps its own read-back and stale-data safeguards. There is no replay into ship state, controls, routes, markets, rewards or external reporting.

The controller requires the existing pairing cookie and origin check for every command. The HUD uses direct loopback with a per-user key to reach Scout. Neither raw observations nor the exported file are served by these controls. Scan and export commands are requests. Confirm the progress or export time before using the result. Older Scout versions retain the existing controls and show an upgrade notice for Intelligence.

## Verification record · 13 December 2026

- [HUD #298](https://github.com/CMDRWolf258/mongrels-squadron/pull/298) passed all five checks on head `d8edbc4`. The release build used merged commit `c867053`. Earlier Scout and HUD versions can continue using their existing controls. New evidence controls require both updates.
- Local site, HUD, controller and Surveyor suites passed. The 14 HUD diagnostics tests cover pairing, origin checks, sanitized failures, older Scout versions, cache identity and isolation from controls. Scout tests cover synthetic journal data, privacy, source separation, retention, interruptions, schema migration and corruption recovery. These tests do not establish in-game behavior.
- An offline loopback test with temporary profiles rejected an unpaired export, completed a paired synthetic export and recovered a previously captured public Spansh directory for LP 45-128 with 43 stations and 28 bodies after the in-memory cache was cleared. Outbound HTTP was blocked. Activity added to the two distribution functions is limited to including the new Python file in ZIP downloads.
- A separate synthetic stress test cancelled after 384 of 18,002 lines and resumed the remaining 17,618 with 70 concurrent live observations. The next scan parsed zero unchanged lines. The journal digest was unchanged. The queue reported zero drops, and budget eviction kept the database under the configured 8 MiB.
- The offline Chromium test `python scripts/test_intelligence_tablet.py` uses Playwright for development only. It checked 768 × 1024 and 820 × 1180 portrait, 1024 × 768 and 1180 × 820 landscape, default page fit, 44-pixel touch targets, disclosure state, local commands and return to the HUD controls.

## Hardware checks remaining on Serenity

- [ ] **EDMC on Windows** — Confirm collection is initially off, enable it with the configured journal folder and compare the first Live records against the game version and session. Check startup responsiveness during a large import and normal play.
- [ ] **Journal and storage** — Check real session rotation, scan cancellation and resume across an EDMC restart. Confirm the export timestamp and inspect the redacted JSON before sharing. Use a disposable profile for any clear or recovery test.
- [ ] **Windows HUD** — Confirm the packaged app connects under the same Windows user, shows current and destination ages after an outage, and keeps historical reports separate from controls, navigation and commodity sourcing.
- [ ] **Paired iPad** — Check Safari in both orientations, retained disclosure state, local scan controls, export to PC and reconnection after a network interruption. Verify normal flight, camera, Data Display and logistics controls remain usable.

Collection and export cannot establish Administrative Contact mappings, missing provider flags, crime sequences, MERC engineering costs or fitted variants, equipment performance or quantitative BGS attribution on their own. The linked Phase 2 checklist specifies the corroboration needed for each.
