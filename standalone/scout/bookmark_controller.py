"""On-demand access to the same private SQLite library from the paired HUD.

The bridge owns the lock and the publication lease. No bookmark rows are
included in telemetry, event streams or persistent HUD data. Optional Scout
website synchronization is independently consented and not exposed here.
"""
import secrets
import sqlite3
from personal_bookmarks import BookmarkStore, ID, clean, matches, observed_location, owner_key

PAGE_SIZE = 8
FIELDS = ("system", "body", "name", "category", "notes", "favorite")
ROW_FIELDS = (*FIELDS, "id", "revision", "address")
UNAVAILABLE = {"ok": False, "error": "bookmarks_unavailable"}


class BookmarkController:
    def __init__(self, root):
        self.root = root
        self.context = None
        self.token = None
        self.snapshot = None

    def publish(self, snapshot, state, epoch, directory):
        # project_state already qualifies the live ship/commander. Require
        # complete journal identity separately, not website/route authority.
        context = None
        if (self.root is not None and directory is not None and isinstance(epoch, str)
                and epoch and isinstance(state, dict) and isinstance(snapshot, dict)
                and snapshot.get("status") == "observed" and snapshot.get("unread") is False
                and not snapshot.get("journalClock") and not snapshot.get("replayingPriorPart")):
            obs = snapshot.get("observation") or {}
            commander = state.get("commander")
            try:
                if (isinstance(obs, dict) and not obs.get("shutdown_observed")
                        and owner_key(commander) == owner_key(obs.get("commander"))
                        and isinstance(state.get("sessionId"), str) and state["sessionId"]):
                    context = (directory, epoch, state["sessionId"], commander)
            except (ValueError, TypeError):
                pass
        if context != self.context:
            self.context = context
            self.token = secrets.token_hex(16) if context else None
        self.snapshot = snapshot if context else None
        return self.token

    def control(self, request, *, fresh):
        if (not fresh or self.context is None or self.token is None
                or not isinstance(request, dict) or request.get("scope") != self.token):
            return dict(UNAVAILABLE)
        action = request.get("action")
        base = {"action", "scope"}
        response = {"ok": True, "scope": self.token}
        try:
            store = BookmarkStore(self.root, self.context[-1])
            if action == "list" and set(request) == base | {"query", "page", "kind", "favorites"}:
                query = clean(request["query"], 160)
                page, kind, favorites = request["page"], request["kind"], request["favorites"]
                if (type(page) is not int or not 0 <= page < 250
                        or kind not in ("", "System", "Body") or type(favorites) is not bool):
                    raise ValueError("Invalid search.")
                rows = [row for row in store.list() if matches(row, query, kind=kind, favorites=favorites)]
                pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)
                page = min(page, pages - 1)
                location = observed_location(self.snapshot)
                return {**response, "rows": [self.project(r) for r in rows[page*PAGE_SIZE:(page+1)*PAGE_SIZE]],
                        "total": len(rows), "page": page, "pages": pages,
                        "currentSystem": location["system"] if location else ""}
            if action == "create" and set(request) == base | {"fields"}:
                row = store.save(request["fields"], capture=observed_location(self.snapshot))
                return {**response, "row": self.project(row)}
            if action in ("update", "delete", "resolve"):
                expected = base | {"id", "revision"} | ({"fields"} if action == "update" else set())
                ident, revision = request.get("id"), request.get("revision")
                if (set(request) != expected or not isinstance(ident, str) or not ID.fullmatch(ident)
                        or not isinstance(revision, str) or not ID.fullmatch(revision)):
                    raise ValueError("Invalid selection.")
                if action == "update":
                    row = store.save(request["fields"], ident=ident, revision=revision,
                                     capture=observed_location(self.snapshot))
                    return {**response, "row": self.project(row)}
                if action == "delete":
                    store.delete(ident, revision)
                    return response
                row = next((row for row in store.list() if row["id"] == ident and row["revision"] == revision), None)
                if row is None:
                    return {"ok": False, "error": "bookmark_changed"}
                return {**response, "row": self.project(row)}
            raise ValueError("Invalid action.")
        except ValueError as exc:
            # Only translate known fixed store messages; never echo arbitrary
            # request content or exceptions (including corrupt JSON).
            code = {"Bookmark changed. Refresh before editing.": "bookmark_changed",
                    "Bookmark changed. Refresh before deleting.": "bookmark_changed",
                    "That system or body is already bookmarked. Edit the existing entry.": "bookmark_duplicate",
                    "Bookmark library is full.": "bookmark_library_full",
                    "Unsupported bookmark library version.": "bookmark_library_unavailable",
                    "Invalid bookmark library record.": "bookmark_library_unavailable"}.get(str(exc), "bookmark_request_rejected")
            return {"ok": False, "error": code}
        except (TypeError, KeyError, AttributeError, RecursionError):
            return {"ok": False, "error": "bookmark_request_rejected"}
        except (sqlite3.Error, OSError):
            return {"ok": False, "error": "bookmark_library_unavailable"}

    @staticmethod
    def project(row):
        return {k: row[k] for k in ROW_FIELDS}
