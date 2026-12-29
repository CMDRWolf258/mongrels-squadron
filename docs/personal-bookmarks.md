# Personal bookmarks — Scout

Scout Navigation opens the native Personal bookmarks manager. It is separate
from the dashboard Map's Home/HQ markers and the HUD's surface-coordinate
destinations. It supports named system and body locations (one record per
normalized full location), a custom or preset category, notes, favorite, search and type filters.
Use Current System fills from the complete matching journal arrival; if
persistent Surveyor has bodies for that exact address, the editable body field
offers their full names. Manual locations are welcome, but do not get fabricated
IDs or coordinates. A saved ID is not a live location claim.

Copy system copies its exact name to the existing Windows clipboard on the
user's explicit click; paste into the game map or HUD Controller's existing
route field. Copy body copies the complete body name. Neither operation plots,
activates, changes or cancels a route. Existing Home/HQ and saved surface
destinations are untouched.

The local SQLite library lives in Scout's preferences root under
`personal-bookmarks/`, with one hashed filename per locally observed commander.
It has a 2,000-record cap, transactional writes, unique normalized location keys
and revision-checked edit/delete. It is not a squadron report, network resource,
or cloud backup. Commander qualification uses Scout's complete journal scope;
the dialog clears rows and draft fields when the identity becomes unavailable
or changes, and rechecks that scope on every operation. A stale session cannot
copy or write a previous commander's record. A same-name commander is considered
the same local journal identity, consistent with existing Scout local libraries.

The Scout Dashboard map's Find visited systems & bookmarks section includes a
paginated personal bookmark browser. Locations with saved, journal-qualified
system coordinates have a distinct map marker. Body bookmarks at the same
system share one marker; a distant result centers the local map without moving
the ship, altering the plotted route or pretending to know surface coordinates.
Manual locations without coordinates remain visible as unplottable list entries.
The map shows the nearest 32 plotted bookmarked systems within 100 ly of the
ship, plus the current result page. Search and pagination reach the entire
library. The local map and existing Home/HQ markers keep their separate roles.

Save selected system resolves the selected name and exact coordinates against
the active commander's saved travel catalogue. It creates a General bookmark
or adds verified system identity to an existing matching manual system
bookmark while preserving its description, category, notes and favorite. It
does not save unvisited route geometry, write a game journal or start a route.
The map reads the native store with a cached, bounded positive-field
projection, not a duplicate database. Scope changes invalidate both map
selection and outstanding requests. Private notes, raw IDs and revisions do
not cross the Command Deck renderer boundary.

## Paired HUD Controller

The Flight Deck's Personal Bookmarks drawer works in every profile, with a
touch-friendly searchable, paginated list (eight rows per request), favorites
and system/body filters, and explicit create, edit and delete. It reads the
native Scout SQLite library over the existing loopback compatibility bridge.
Only the paired Controller can make HTTP requests through HUD. Scout requires
a live, complete named journal observation, a current publication lease and an
opaque commander/session/folder token. Every edit, delete and navigation
handoff revalidates the selected row revision; no website credentials or live
reporting enabling are required.

The bridge publishes only a capability and scope token in ordinary telemetry;
bookmark rows, notes and identifiers are demand-only. They are not persisted
in browser storage or sent to the website by the paired Controller. On a scope change or disconnect the
Controller drops rows/drafts and invalidates in-flight responses. A backgrounded
Controller discards its view and reloads after a fresh state. Use Current System
fills the last verified current system, only while the same system is still
observed; a save associates identity only when Scout has matching evidence.
Unverified manual names remain manual.

Use Ship Route and Use Carrier Route fill the existing destination field only.
The Navigation profile may need to be opened for ship plotting; carrier
handoff opens the Carrier Comms workspace. Neither starts or plots a route,
copies to the clipboard, moves a ship or schedules a carrier jump.
Surface Destinations opens the existing saved-coordinate chooser filtered
by exact saved system address, system name and full body name. Only bookmarks
with a verified system address and a body name can apply this filter.
The pilot still selects Navigate explicitly on a matching coordinate. No
latitude or longitude is invented from a body bookmark, and existing targets
are not changed by browsing. Clear the filter to restore all saved destinations.
The HUD remains the sole writer of the separate coordinate library.

## Optional private cross-PC sync (Phase 4)

On each PC, open **Scout → Navigation → Personal bookmarks**, choose **Enable
private sync**, and review the consent dialog. Use a saved website token bound
to the same website owner and verified commander. The website identity check
does not transfer activity reporting ownership or enable telemetry. A fresh
complete journal session is required on each PC; no data is uploaded by an
installation or before explicit enrollment. Disable pauses future exchanges
on that PC, and a request already sent may finish. Existing copies, pending
operations, tombstones and reviewed versions remain on disk/website.

Scout exchanges up to eight mutations and reads up to eight current records
per request, roughly once a minute while the commander is qualified. Catch-up
continues in short bounded batches, independent of journal and overlay polling.
Sync now wakes the same worker. The native window, the existing paired
Controller and the Scout map still use the same local SQLite library.
Reopen or refresh the Controller bookmark list to see newly synchronized rows;
there is no new Controller or HUD build required. The native conflict controls
are intentionally on Scout only.

All bookmark fields and verified system/body identity are transferred; local
row IDs/revision tokens, actual ship locations, route selections, credentials,
squadron records and the separate numeric surface destination library are not.
The website derives owner and commander from the saved bound token, which is
read from existing protected storage and sent to the fixed website over
verified HTTPS. The private origin endpoint has no squadron or public read
path. Website database operators can access the copies (not end-to-end
encrypted). A different account cannot silently reuse an enrolled local library.
No account-rebind/reset or full-cloud-vault deletion UI is provided yet.

The protocol uses frozen Python 3.12 Unicode casefold location keys (SHA-256 of
the UTF-8 canonical JSON array of folded full system and body names). Therefore
two PCs independently saving the same location cannot create duplicate server
records. The server owns monotonic per-owner/commander revisions, not wall
clocks. Each mutation includes its last reviewed revision. Exact repeated
payloads are idempotent, while differing stale edits, initial duplicates and
edit/delete races retain both versions. A stale client cannot recreate a
deleted record without reviewing that tombstone; after seeing a deletion,
explicitly creating that location again is a new intentional restore.

Review conflicts shows both complete versions, including notes, identity and
deletion state. Keep this PC rebases the current local version against exactly
the reviewed website version; the next exchange still does a compare-and-set.
Use website version modifies only this local library. A newer conflict must
be reviewed again. A changed system or body location is a delete at the old
key plus creation at the new key, not an atomic cross-location rename. If the
new location conflicts it remains available locally for review.

The library retains a durable, bounded outbox before sending, plus the last
acknowledged cloud baseline and any conflicting copy in the same SQLite file.
The outbox, imported rows and cursor are committed transactionally; a lost
response, restart or local edit during a request cannot silently acknowledge
a different payload. Remote edits issue new local row revisions so stale
native and tablet edits fail closed. Text resembling a website bearer token
is retained locally rather than uploaded; the status reports blocked rows.
A malformed or mismatched response cannot advance the local cursor.

Website storage is a separate owner/commander state table within the existing
SCOUT_AUTH_DB D1 binding. At most 2,000 live locations and 10,000 total distinct
location keys (including compact permanent tombstones) per owner/commander
are retained; no per-edit event history. The cap protects storage and prevents
old offline devices resurrecting deleted records. At capacity, unsent records
remain local and the status reports the limit. Local storage still supports
2,000 live bookmarks; a download that cannot fit becomes a reviewable
conflict rather than deleting anything to make space.

The synthetic two-PC test exercises the actual website handler through a
SQLite-backed D1 fixture, including owner/token isolation, revisions, duplicate
Unicode locations, stale edits/deletions, lost acknowledgement followed by
local deletion/restart, paging, opt-out, stale credential/journal scope and
capacity. No production private bookmarks were accessed or uploaded.
Physical dual-PC verification is still required after release.
