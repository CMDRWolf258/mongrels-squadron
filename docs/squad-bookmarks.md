# Squad bookmarks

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

The paired HUD Controller also has a separate **Squad bookmarks** panel.
Refresh explicitly to verify squad membership. On the private bookmark panel,
select a personal bookmark and choose **Share selected**; the shared notes
start empty. Review the fields and confirm publication. The squad panel supports
search/filter/pagination, save personal copy, revision-checked edit/delete,
and filling ship/carrier route destinations without plotting or activation.
The Controller receives neither the website token nor the Discord account ID;
the Scout holds a short-lived local lease scoped to its current journal and
credential revision. Website network calls run outside the live-state lock.
No requests are triggered by automatic HUD polling. Shared rows expire after
two minutes, or when the commander/connection or Controller visibility changes.
The Scout Command Deck galactic map now has an explicit Squad bookmarks refresh/search. Violet dashed markers show only the current authenticated page (12 records per page) and only those with reported coordinates within 100 LY of the selected map center. A distant result can be centered directly. Member-reported geometry never counts as a journal visit. Pages expire after two minutes or when the journal scope/website credential changes; no automatic network requests, position reporting or local writes occur. Sharing saved surface targets or race courses remains a later integration. Actual member/officer accounts and deployed D1/Discord
remain live smoke-test requirements.
