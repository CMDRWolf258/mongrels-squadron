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
in browser storage or sent to the website. On a scope change or disconnect the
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

All bookmark changes remain local to the PC currently running Scout.
Cross-PC sync and website sharing are not included.
