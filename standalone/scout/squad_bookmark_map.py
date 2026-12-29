"""Read-only, explicitly requested squad map pages. No ship position leaves Scout."""
from copy import deepcopy
import json
from http.client import HTTPException
import threading
from time import monotonic

from navigation_observation import coordinates
from personal_bookmarks import clean
from squad_bookmarks import exchange, PAGE, validate_result
from website_credentials import CredentialStore

LEASE_SECONDS = 120
MAX_VIEW = 16000
MAX_PAGES = (2000 + PAGE - 1) // PAGE
STATUSES = ("idle", "loading", "unavailable", "expired", "frame_limit")


def empty(status="idle"):
    return {"status": status, "rows": [], "query": "", "page": 0, "more": False}


def project(value):
    """Only contributor-reported geometry and display labels, never IDs or notes."""
    if not isinstance(value, dict):
        return None
    status = value.get("status")
    if status != "ready":
        return empty(status if status in STATUSES else "unavailable")
    try:
        rows, page, more = value["rows"], value["page"], value["more"]
        if (not isinstance(rows, list) or len(rows) > PAGE or type(page) is not int
                or not 0 <= page < MAX_PAGES or type(more) is not bool):
            return empty("unavailable")
        shown = []
        for row in rows:
            position = coordinates(row["coordinates"])
            if row["coordinates"] is not None and position is None:
                return empty("unavailable")
            shown.append({"name": clean(row["name"],160,required=True),
                          "system": clean(row["system"],160,required=True),
                          "body": clean(row["body"],160),
                          "category": clean(row["category"],40,required=True),
                          "coordinates": position})
        result = {"status":"ready","rows":shown,"query":clean(value["query"],140),
                  "page":page,"more":more}
        if len(json.dumps(result,ensure_ascii=True,separators=(",",":"),allow_nan=False).encode("ascii")) > MAX_VIEW:
            return empty("frame_limit")
        return result
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return empty("unavailable")


class SquadBookmarkMap:
    def __init__(self, root, clock=monotonic, *, transport=exchange, credential_factory=CredentialStore):
        self.root, self.clock, self.transport = root, clock, transport
        self.credentials = credential_factory(root)
        self.lock = threading.Lock()
        self.thread = None
        self.generation = 0
        self._clear("idle")

    def _clear(self, status):
        self.generation += 1
        self.context = None
        self.revision = None
        self.expires = None
        self.owner = None
        self.cursors = [""]
        self.next_cursor = ""
        self.state = empty(status)

    def invalidate(self):
        with self.lock:
            self._clear("idle")

    def _validate_context(self, context):
        if self.context is not None and (self.context != context or
                self.credentials.revision() != self.revision):
            self._clear("unavailable")
        elif self.expires is not None and not self.clock() < self.expires:
            self._clear("expired")

    def snapshot(self, context):
        with self.lock:
            self._validate_context(context)
            return deepcopy(self.state)

    def request(self, context, commander, kind, query=""):
        with self.lock:
            self._validate_context(context)
            if kind == "squad_clear":
                self._clear("idle")
                return "ok"
            if self.thread is not None and self.thread.is_alive():
                return "squad_busy"
            if kind == "squad_search":
                cursors, page, owner = [""], 0, None
            elif self.state["status"] == "ready":
                query, owner = self.state["query"], self.owner
                page = self.state["page"]
                cursors = list(self.cursors)
                if kind == "squad_prev" and page > 0:
                    page -= 1
                    cursors = cursors[:page+1]
                elif kind == "squad_next" and self.state["more"] and page+1 < MAX_PAGES:
                    page += 1
                    cursors = cursors[:page] + [self.next_cursor]
                else:
                    return "squad_unavailable"
            else:
                return "squad_unavailable"
            self.generation += 1
            generation = self.generation
            self.context = context
            self.revision = revision = self.credentials.revision()
            self.state = empty("loading")
            self.expires = None
            command = {"action":"list","expectedCommander":commander,"cursor":cursors[page],
                       "query":query,"category":"","kind":""}
            def guard():
                with self.lock:
                    return (generation == self.generation and self.context == context
                            and self.credentials.revision() == revision)
            def run():
                try:
                    value = validate_result(self.transport(self.root,command,guard),command)
                    if owner is not None and value["ownerId"] != owner:
                        raise ValueError("identity changed")
                    rows = [{k:r["row"][k] for k in ("name","system","body","category","coordinates")} for r in value["rows"]]
                    result = project({"status":"ready","rows":rows,"query":query,"page":page,"more":value["more"]})
                    with self.lock:
                        if (generation != self.generation or self.context != context or
                                self.credentials.revision() != revision):
                            return
                        self.state = result
                        self.owner = value["ownerId"]
                        self.cursors = cursors
                        self.next_cursor = value["nextCursor"]
                        self.expires = self.clock() + LEASE_SECONDS
                except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError,RuntimeError,HTTPException):
                    with self.lock:
                        if generation == self.generation:
                            self._clear("unavailable")
            self.thread = threading.Thread(target=run,daemon=True,name="squad-map-read")
            self.thread.start()
            return "ok"
