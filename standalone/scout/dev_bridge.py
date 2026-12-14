"""Isolated read-only development bridge with separately armed local commands. Never starts on import.

Loopback/ephemeral port and per-instance token; no production protocol,
production writes, discovery, CORS or website operations.
"""
from __future__ import annotations

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
import hmac
import json
import secrets
import threading
from inventory_comparison import amount, boolean, standalone_totals
from navigation_observation import project_navigation
from route_recovery import route_summary
from fuel_estimate import project_estimate
from exploration_diagnostics import project_exploration
from expedition_session import project_session
from expedition_credits import project_credits
from expedition_commands import CommandBroker, PATH

SCHEMA = 1
MAX_BODY = 16 * 1024


def _text(value):
    return value[:256] if isinstance(value, str) else ""


def _count(value):
    return value if type(value) is int and 0 <= value <= 2**31 - 1 else None


def project(snapshot):
    data = snapshot if isinstance(snapshot, dict) else {}
    status = data.get("status")
    if status not in ("observed", "no_journal", "unavailable", "failed"):
        status = "not_read"
    observed = status == "observed"
    obs = (data.get("observation") or {}) if observed else {}
    inv = (data.get("inventory") or {}) if observed else {}
    ship = inv.get("ship") or {}
    cargo = inv.get("cargo") or {}
    fuel = ship.get("FuelCapacity") or {}
    return {
        "schemaVersion": SCHEMA,
        "source": "standalone-scout-development",
        "historicalOnly": True,
        "liveGalaxyVerified": False,
        "reportingEnabled": False,
        "readerStatus": status,
        "recovering": bool(data.get("unread")) if observed else False,
        "shutdownObserved": bool(obs.get("shutdown_observed")),
        "commander": _text(obs.get("commander")),
        "system": _text(obs.get("system")),
        "systemObservedAt": _text(obs.get("system_timestamp")),
        "systemSource": obs.get("system_source") if obs.get("system_source") in ("Location", "FSDJump", "CarrierJump") else "",
        "navigationObservation": project_navigation(data.get("navigationObservation") if observed else None),
        "routeRecovery": route_summary(data.get("routeRecovery") if observed and not data.get("unread") and not obs.get("shutdown_observed") else None),
        "fuelEstimate": project_estimate(data.get("fuelEstimate") if observed and not data.get("unread") and not obs.get("shutdown_observed") else None),
        "expeditionCredits": project_credits(data.get("expeditionCredits") if observed and not data.get("unread") and not obs.get("shutdown_observed") else None),
        "expeditionDevelopment": project_session(data.get("expeditionDevelopment") if observed and not data.get("unread") and not obs.get("shutdown_observed") else None),
        "explorationDiagnostics": project_exploration(data.get("shadowSurveyor") if observed and not data.get("unread") and not obs.get("shutdown_observed") else None),
        "ship": {"name": _text(ship.get("ShipName")),
                 "type": _text(ship.get("type")),
                 "shipId": _count(ship.get("shipId")),
                 "observedAt": _text(ship.get("timestamp")),
                 "source": ship.get("source") if ship.get("source") in ("LoadGame", "Loadout") else "",
                 "cargoCapacity": _count(ship.get("CargoCapacity")),
                 "ident": _text(ship.get("ShipIdent")),
                 "maxJumpRange": amount(ship.get("MaxJumpRange")),
                 "unladenMass": amount(ship.get("UnladenMass")),
                 "fuelCapacity": amount(fuel.get("Main")),
                 "fuelReserveCapacity": amount(fuel.get("Reserve")),
                 "fuelScoopInstalled": boolean(ship.get("fuelScoopInstalled"))},
        "cargoCount": _count(cargo.get("count")),
        "cargoTotals": standalone_totals(cargo),
        "cargoObservedAt": _text(cargo.get("timestamp")),
        "cargoSource": cargo.get("source") if cargo.get("source") in ("journal", "matchedCargoSidecar") else "",
        "observedAt": _text(obs.get("timestamp")),
    }


class LocalServer(HTTPServer):
    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(2)
        return sock, address


class Bridge:
    def __init__(self):
        self.token = secrets.token_urlsafe(32)
        self.commands = CommandBroker()
        self._lock = threading.Lock()
        self._state = project(None)
        self._updated_at = None
        self._server = None
        self._thread = None

    def publish(self, snapshot):
        projected = project(snapshot)
        # Optional body details must not crowd out the existing state contract.
        if len(json.dumps(projected, ensure_ascii=True).encode("ascii")) > MAX_BODY - 128:
            projected["explorationDiagnostics"]["systemDetail"] = None
        # A large manifest must not crowd out the existing state contract.
        if len(json.dumps(projected, ensure_ascii=True).encode("ascii")) > MAX_BODY - 128:
            projected["cargoTotals"] = None
        with self._lock:
            self._state = projected
            self._updated_at = datetime.now(timezone.utc).isoformat()

    def start(self):
        if self._server is not None:
            raise RuntimeError("Bridge already started")
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass  # Do not log authentication or journal data.

            def send_json(self, code, body):
                raw = json.dumps(body, ensure_ascii=True, allow_nan=False).encode("ascii")
                if len(raw) > MAX_BODY:
                    code, raw = 500, b'{"error":"response_too_large"}'
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(raw)
                self.close_connection = True

            def do_GET(self):
                expected_host = "127.0.0.1:" + str(self.server.server_port)
                if self.headers.get_all("Host") != [expected_host] or self.headers.get("Origin") is not None:
                    self.send_json(403, {"error": "local_client_required"})
                    return
                auth = self.headers.get_all("Authorization") or []
                if len(auth) != 1 or not hmac.compare_digest(
                        auth[0].encode("utf-8"), ("Bearer " + owner.token).encode("ascii")):
                    self.send_json(401, {"error": "unauthorized"})
                    return
                with owner._lock:
                    if self.path == "/dev/v1/health":
                        body = {"schemaVersion": SCHEMA, "source": "standalone-scout-development",
                                "historicalOnly": True, "reportingEnabled": False,
                                "lastPublishedAt": owner._updated_at}
                    elif self.path == "/dev/v1/state":
                        body = {**owner._state, "lastPublishedAt": owner._updated_at}
                    else:
                        body = None
                self.send_json(200, body) if body is not None else self.send_json(404, {"error": "not_found"})

            def do_POST(self):
                if self.path != PATH:
                    return self.send_json(405, {"error":"read_only"})
                expected_host = "127.0.0.1:" + str(self.server.server_port)
                if self.headers.get_all("Host") != [expected_host] or self.headers.get("Origin") is not None:
                    return self.send_json(403, {"error":"local_client_required"})
                auth=self.headers.get_all("Authorization") or []
                if len(auth)!=1 or not owner.commands.authorized(auth[0]):
                    return self.send_json(401, {"error":"command_authorization_required"})
                lengths=self.headers.get_all("Content-Length") or []
                if (len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit()
                        or len(lengths[0])>4 or not 1<=int(lengths[0])<=1024
                        or self.headers.get("Transfer-Encoding") is not None
                        or self.headers.get_all("Content-Type")!=["application/json"]):
                    return self.send_json(400, {"error":"invalid_command_body"})
                try:
                    raw=self.rfile.read(int(lengths[0]))
                    if len(raw)!=int(lengths[0]):
                        raise ValueError("truncated")
                    body=json.loads(raw)
                except (ValueError,UnicodeError,OSError,RecursionError):
                    return self.send_json(400, {"error":"invalid_command_body"})
                status,result=owner.commands.submit(auth[0],body)
                self.send_json(status,result)

            def reject_write(self):
                self.send_json(405, {"error":"read_only"})

            do_PUT = reject_write
            do_PATCH = reject_write
            do_DELETE = reject_write
            do_OPTIONS = reject_write

        self._server = LocalServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever,
                                        kwargs={"poll_interval": 0.2},
                                        name="ScoutDevelopmentBridge", daemon=True)
        self._thread.start()
        return "http://127.0.0.1:" + str(self._server.server_port)

    def close(self):
        self.commands.disable()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._thread.join(3)
            self._server = self._thread = None
