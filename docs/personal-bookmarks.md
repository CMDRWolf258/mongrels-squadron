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

This initial release deliberately does not expose personal bookmarks to the
HUD Controller, renderer feed, website, or other PCs. Later integration should
reuse this bounded private store or a separately authorized sync, never publish
the contents through ordinary activity reporting. No game journal is modified.
