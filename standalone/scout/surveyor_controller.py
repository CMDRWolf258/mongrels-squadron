"""Opt-in read-only development Surveyor page on the existing paired HUD server."""
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

from hud_comparison import validate_connection
from surveyor_view import fetch_surveyor, presentation, unavailable

PAGE = "/dev/surveyor"
API = "/dev/api/surveyor"
MIN_INTERVAL = 2.0


def response(view):
    return {"source":"standalone-scout-development","historicalOnly":True,
            "reportingEnabled":False,"status":view["status"],"observedAt":view["observedAt"],
            "tabs":presentation(view)}


class ControllerSurveyor:
    """Credentials stay in PC memory; never in controller HTML, state or logs."""
    def __init__(self,fetcher=fetch_surveyor,clock=monotonic):
        self.lock=Lock()
        self.fetcher=fetcher
        self.clock=clock
        self.connection=None
        self.generation=0
        self.busy=False
        self.last_attempt=None
        self.closed=False

    def connect(self,endpoint,token):
        validate_connection(endpoint,token)
        with self.lock:
            if self.closed:
                raise ValueError("Controller Surveyor closed")
            self.connection=(endpoint,token)
            self.generation+=1
            self.last_attempt=None

    def disconnect(self):
        with self.lock:
            self.connection=None
            self.generation+=1

    def close(self):
        with self.lock:
            self.closed=True
            self.connection=None
            self.generation+=1

    def read(self):
        with self.lock:
            if self.connection is None or self.closed:
                return response(unavailable("disabled"))
            if self.busy:
                return response(unavailable("busy"))
            now=self.clock()
            if self.last_attempt is not None and now-self.last_attempt<MIN_INTERVAL:
                return response(unavailable("rate_limited"))
            self.last_attempt=now
            self.busy=True
            connection=self.connection
            generation=self.generation
        try:
            view=self.fetcher(*connection)
            result=response(view)
        except Exception:
            result=response(unavailable("connection_unavailable"))
        finally:
            with self.lock:
                self.busy=False
                if self.closed or self.generation!=generation:
                    result=response(unavailable("disabled"))
        return result


def add_controller_link(html):
    # A separate page avoids altering the production controller render/poll loop.
    anchor="</body>"
    if html.count(anchor)!=1:
        raise ValueError("Controller document layout changed")
    return html.replace(anchor,
        '<a href="/dev/surveyor" style="display:block;text-align:center;padding:16px;color:#56d7ef">Development Surveyor (read-only)</a>\n'+anchor)


def development_handler(base,service):
    """Preserve all production routes; require existing pairing on new reads."""
    class Handler(base):
        def _development_path(self):
            try:
                return urlsplit(self.path).path
            except ValueError:
                return ""

        def do_GET(self):
            path=self._development_path()
            if path not in (PAGE,API):
                return super().do_GET()
            if self.path!=path or not self.same_origin():
                return self.send_json({"ok":False,"error":"origin_or_path_rejected"},403)
            if path==PAGE:
                # Public static shell contains no commander data or credentials.
                body=Path(__file__).with_name("surveyor_controller.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type","text/html; charset=utf-8")
                self.send_header("Cache-Control","no-store")
                self.send_header("X-Content-Type-Options","nosniff")
                self.send_header("X-Frame-Options","DENY")
                self.send_header("Referrer-Policy","no-referrer")
                self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
                self.send_header("Content-Length",str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if not self.authorized():
                return self.send_json({"ok":False,"error":"pair_required"},401)
            data=service.read()
            # Pairing may have been revoked during a local read.
            if not self.authorized():
                return self.send_json({"ok":False,"error":"pair_required"},401)
            return self.send_json(data)

        def do_POST(self):
            if self._development_path() in (PAGE,API):
                return self.send_json({"ok":False,"error":"read_only"},405)
            return super().do_POST()

        def _reject_write(self):
            self.send_json({"ok":False,"error":"read_only"},405)

        def do_PUT(self):
            if self._development_path() in (PAGE,API):
                return self._reject_write()
            self.send_error(501)

        do_PATCH=do_DELETE=do_OPTIONS=do_PUT
    return Handler
