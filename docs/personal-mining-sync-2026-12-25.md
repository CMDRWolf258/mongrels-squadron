# Personal mining location synchronization (opt-in)

The HUD Controller's Surface Mining → Mining Data Protection → Personal Cross-PC Sync is separate from the shared 10-16 archive, the existing archive publishing queue, Raven and Scout Link. It requires a current qualified Scout session, a production Scout with the new capability, a saved Scout website token bound to the live commander and the same website account on each PC. It starts disabled. No existing data is uploaded during an update.

On each PC, explicitly enable personal sync after confirming the local off-system locations belong to the verified commander. This authorizes the current valid live deposits and site centers, and future newly captured locations by that commander. Records with known different commander provenance are excluded. Manually imported/restored locations are not automatically enrolled while sync is already enabled; disable and explicitly re-enable to enroll those current locations if they are yours. Sync Now wakes the background worker; ordinary exchanges run approximately every minute and paged catch-up proceeds in bounded batches. No activity reporting handoff or additional squad-sharing permission is enabled by this feature.

The website stores the narrowly projected location records (coordinates, system/body, signal, commodity, rigs, sanitized mining notes and planet radius) in a separate owner-and-commander scoped D1 table in the existing SCOUT_AUTH_DB binding. Website operators with database access can access those copies. Bearer credentials remain in Scout's existing protected storage and are sent only to the fixed squadron website over verified HTTPS. The server derives ownership from the existing bound Scout token, not a client-supplied owner ID; the client-supplied expected owner and commander must match. The local bridge checks live session continuity, token replacement, local-only request origin and explicit action header; the paired HUD controller requires its existing same-origin/authenticated controller boundary. The vault never calls the shared archive.

A capped append-only insert per canonical wire key makes retry after a lost response idempotent. Server key validation uses canonical scope/commodity/coordinate bytes; HUD separately validates the exact physical identity and projects each pulled record through the recovery merge. Never trust transferred squad archive receipts or send imported data to the archive. Existing destination records/centers win conflicts; the first stored cloud version is retained, with conflict counters in the HUD. This is merge-only location synchronization, not bidirectional editing, deletion, or last-writer-wins reconciliation. Local backup-only rows remain available via Restore Missing. 10-16 entries already use their separate shared archive and are not included. Local selections, navigation, credentials, telemetry, shared cache and report receipts are excluded.

Disable stops future exchanges on that PC, retains all local and website copies, and may not cancel a request already in flight. It does not delete cloud records; there is not yet a user-facing cloud deletion or account-rebinding feature. A different commander pauses exchanges, and a different website owner cannot silently reuse the enrolled local vault. Pending records and pull cursor survive restart; failed local saves do not advance the cursor. At the per-account/commander ceiling of 10,000 locations, new locations remain queued locally with a capacity warning. Local recovery files and manual export/import remain independent fallback options; cloud backup is not a disk-loss guarantee.

Tests use synthetic users, real local HTTP boundaries and a SQLite-backed D1 fixture. No production private mining data was accessed, uploaded or removed during implementation. Physical dual-PC verification is still required after both applications and the website are released.

## Uniform all-system update (2026-12-26)

The same local-first save path now handles every system. Both deposits and
centers are personally saved before any archive request; a connected commander
can automatically queue new deposits (existing Save & Share behavior remains
the default), or turn automatic sharing off. Turning it off pauses previously
queued deposits, and new deposits saved while off do not acquire a publishing
permission; in-flight requests may finish. Centers are explicitly shared using
the browser. Personal and squadron browser filters apply equally to all
systems. The browser no longer preselects the original archive's system in
preference to the active/saved system.

Only the original archive transport still uses its historical short numbered
body identifiers. The HUD translates exact system/body identities when
sending explicit or queued submissions; original central IDs and backing
records are retained. Unsupported legacy body spellings fail closed for
sharing, not for personal capture. Shared public caches are never enrolled as
owned discoveries. Personal recovery includes the original system's local
records and their validated original deposit submission receipts only with a
new explicit all-system opt-in. Historical shared centers remain discoverable
as shared records; their original author cannot be inferred from the cache.
No database records are deleted or moved, and original recovery receipts are
retained. A personal sync import does not create squad-sharing authority.

Existing v1 consent is not silently widened: disable and enable personal sync
once on each updated PC to authorize every system. The versioned v2 exchange
requires compatible Scout; old clients still receive their original filtered
view and cannot submit newly included records. Re-enrollment resets the
owner-scoped cursor for an idempotent catch-up. Both PCs must update Scout and
HUD for the new functionality. Physical dual-PC and live gameplay verification
remain outstanding.
