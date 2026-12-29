# Squad bookmarks (phase 1)

In Scout, open **Personal bookmarks** and select **Squad bookmarks** to search
the squad's shared system/body list. Select a personal bookmark and use
**Share selected with squad**, review the name, category and optional location
identity, and explicitly confirm publication. Shared notes start blank. The
private library, favorites, local identifiers and private notes are never
uploaded by this feature. The optional private cross-PC sync is unchanged.

The shared library is live, not an offline cache. It requires a saved,
commander-bound Scout website token and current member/officer Discord role
(or existing configured site admin). Access fails closed if the live role
lookup is not available. The server reads the configured guild, checks the
identity on every request, and stores at most 2,000 shared locations per guild
in an independent D1 table. Only the contributor and authorized officers/admin
can edit metadata or delete; CAS prevents stale edits and deletion, including
after recreation. Exactly one squad record per casefolded system/full body.
Search, category and body/system filters operate before bounded pagination.

Saving a personal copy is explicit; existing private entries never get
overwritten. Shared coordinates and IDs are contributor-reported rather than
locally observed, so the copy uses names and shared notes, without importing
those IDs or coordinates as journal proof. Copy system is a clipboard-only
action. No automatic routing, telemetry or activity reporting is performed.

The current UI is in Scout. HUD Controller, map visibility and sharing saved
surface lat/long targets or race courses are later integrations; this initial
library covers the existing system/body bookmark types. Real squad accounts
and the deployed D1/Discord integration require a live smoke check.
