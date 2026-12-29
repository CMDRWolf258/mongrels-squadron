"""Explicit paired Controller requests. The network never holds the bridge lock."""
import re
import secrets
import sqlite3
import threading
import time

from personal_bookmarks import BookmarkStore, ID, clean
from squad_bookmarks import exchange, make_share, save_copy, ERROR_MESSAGES, CONTEXT
from website_credentials import CredentialStore

UNAVAILABLE = {"ok": False, "error": "squad_bookmarks_unavailable"}
LEASE_SECONDS = 120
KEY = re.compile(r"[a-f0-9]{64}")


class SquadBookmarkController:
    def __init__(self, root, *, transport=exchange, credential_factory=CredentialStore, clock=time.monotonic):
        self.root = root
        self.transport = transport
        self.credentials = credential_factory(root) if root is not None else None
        self.clock = clock
        self.serial = threading.Lock()
        self.lease = None

    def control(self, request, current, local):
        """current() reads live (scope, commander); local(expected, fn) fences SQLite."""
        if self.credentials is None or not self.serial.acquire(False):
            return {"ok": False, "error": "squad_bookmarks_busy"}
        try:
            expected = current()
            if expected is None or not isinstance(request, dict) or request.get("scope") != expected[0]:
                return dict(UNAVAILABLE)
            revision = self.credentials.revision()
            def guard():
                return current() == expected and revision == self.credentials.revision()
            action = request.get("action")
            response = {"ok": True, "scope": expected[0]}
            base = {"action", "scope"}
            command = {"action": action, "expectedCommander": expected[1]}
            if action == "list":
                if set(request) != base | {"cursor", "query", "category", "kind"}:
                    raise ValueError("invalid request")
                cursor, kind = request["cursor"], request["kind"]
                if not isinstance(cursor, str) or (cursor and not KEY.fullmatch(cursor)) or kind not in ("", "system", "body"):
                    raise ValueError("invalid request")
                command.update(cursor=cursor, kind=kind, query=clean(request["query"],160),
                               category=clean(request["category"],40))
                value = self.transport(self.root, command, guard)
                if not guard():raise ValueError(CONTEXT)
                self.lease = (expected, revision, value["ownerId"], secrets.token_hex(16), self.clock())
                return {**response, "lease": self.lease[3], "rows": value["rows"],
                        "nextCursor": value["nextCursor"], "more": value["more"], "role": value["role"]}
            lease = self.lease
            if (not lease or lease[:2] != (expected, revision) or request.get("lease") != lease[3]
                    or not 0 <= self.clock()-lease[4] < LEASE_SECONDS):
                return {"ok": False, "error": "squad_bookmarks_refresh_required"}
            base.add("lease")
            command["expectedOwnerId"] = lease[2]
            if action == "share":
                if set(request) != base | {"id","revision","name","category","notes","includeIdentity"}:
                    raise ValueError("invalid request")
                ident, rev = request["id"], request["revision"]
                if not all(isinstance(x,str) and ID.fullmatch(x) for x in (ident,rev)) or type(request["includeIdentity"]) is not bool:
                    raise ValueError("invalid request")
                def prepare():
                    row = next((r for r in BookmarkStore(self.root,expected[1]).list()
                                if r["id"] == ident and r["revision"] == rev),None)
                    if row is None:raise ValueError("personal_changed")
                    return make_share(row,request["notes"],name=request["name"],category=request["category"],
                                      include_identity=request["includeIdentity"])
                command["row"] = local(expected,prepare)
            elif action in ("edit","delete","resolve","save_copy"):
                if set(request) != base | {"key","revision"} | ({"metadata"} if action=="edit" else set()):
                    raise ValueError("invalid request")
                key,rev=request["key"],request["revision"]
                if not isinstance(key,str) or not KEY.fullmatch(key) or not isinstance(rev,str) or not ID.fullmatch(rev):
                    raise ValueError("invalid request")
                command.update(key=key,revision=rev)
                if action=="save_copy":command["action"]="resolve"
                if action=="edit":
                    m=request["metadata"]
                    if not isinstance(m,dict) or set(m)!={"name","category","notes"}:
                        raise ValueError("invalid request")
                    command["metadata"]={k:clean(m[k],n,required=k!="notes",multiline=k=="notes")
                                         for k,n in (("name",160),("category",40),("notes",1000))}
            else:
                raise ValueError("invalid request")
            if not guard():raise ValueError(CONTEXT)
            value = self.transport(self.root, command, guard)
            if not guard():raise ValueError(CONTEXT)
            if action=="save_copy":
                def persist():
                    # Credential revision and current journal lease must still match
                    # at the local write boundary. Never import claimed identity.
                    if self.credentials.revision()!=revision:raise ValueError(CONTEXT)
                    return save_copy(BookmarkStore(self.root,expected[1]),value["record"])
                local(expected,persist)
                return {**response,"status":"saved"}
            return {**response,"status":value["status"],
                    **({"record":value["record"]} if "record" in value else {})}
        except ValueError as exc:
            # Fixed codes only; no credential, server body or notes in errors.
            codes={v:k for k,v in ERROR_MESSAGES.items()}
            code=codes.get(str(exc))
            if str(exc)=="personal_changed":code="bookmark_changed"
            elif str(exc)=="That system or body is already bookmarked. Edit the existing entry.":code="bookmark_duplicate"
            elif str(exc)=="Current squad membership and a matching website token are required.":code="squad_membership_required"
            elif str(exc)=="Save a bound website token in Scout first.":code="squad_token_required"
            elif str(exc)=="invalid request":code="squad_request_rejected"
            self.lease=None
            return {"ok":False,"error":code or "squad_bookmarks_unavailable"}
        except (OSError,sqlite3.Error,TypeError,KeyError,AttributeError,RecursionError):
            self.lease=None
            return dict(UNAVAILABLE)
        finally:
            self.serial.release()
