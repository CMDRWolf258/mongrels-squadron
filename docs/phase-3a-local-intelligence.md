# Phase 3A · Local intelligence

## Implementation checklist

- [x] Scout 1.14.18 adds opt-in collection, configurable storage and retention, a bounded worker, journal checkpoints, redacted manual export and a local clear control.
- [x] The same local database accepts time-stamped community directory reports and supports a read-only fallback. The user-local capability is separate from site credentials. The bridge accepts no remote clear action, journal path or export destination.
- [ ] Connect the HUD directory cache, health view and paired iPad controls.
- [ ] Verify release packages and document the hardware checklist.

## Storage and privacy

Collection starts off. Enable it in EDMC under Mongrel Scout and save. Historical scans cover all profiles in the configured EDMC journal folder. Only enable with their agreement. Normal Scout transmissions and Surveyor remain separate. No network client exists in the collector.

The worker reads complete lines from Journal*.log. It checkpoints a byte offset, a digest of the preceding bytes and sanitized session context in the same transaction as the records. A new scan resumes interrupted work. Use Rescan all after replacing an old journal in place. Oversized or malformed records are skipped. Progress reports skipped records and file errors. The original files are opened read-only.

The separate intelligence.sqlite3 file in %LOCALAPPDATA%/MongrelScout defaults to 64 MiB and 90 days from ingestion. Limits range from 8 to 512 MiB and 1 to 3650 days. Space is reserved for incoming records. Oldest receipts can expire early under pressure. SQLite recovery files, quarantined damaged databases, the private local key and manual exports are separate from this budget. A newer unsupported schema is left untouched. Never share the database or intelligence.key.

Use Export JSON to replace evidence.json in that folder. The file holds up to 5,000 recent observations with a 5 MiB observation budget. Unmapped field names and service strings are research leads. Unknown values and private free text are excluded. Only matching Live Market and Outfitting sidecars are read. Market catalogues stay local. Exported outfitting listings are filtered to MERC offers. Review the remaining system names, markets, equipment and times before manually sharing. Disabling stops collection. Clear also removes this feature's active cache, observations, checkpoints and current export. Previously shared copies and quarantined files are outside this control.

The [eight Phase 2 evidence requirements](law-disorder-phase-1d-follow-up.md) stay open until independently verified. No observation changes reward, voucher, carrier, BGS or security policy. No new Cloudflare runtime requests, data storage, schedules or paid services are required. Only the two existing Scout ZIP builders include the new Python source for distribution.
