"""Explicit local development expedition command broker.

Network threads only submit bounded requests. The desktop owner thread alone
prepares and executes permits after a completed journal poll. No production
control, remote browser access, automatic retry or website reporting.
"""
from concurrent.futures import Future, TimeoutError
from datetime import datetime, timezone
from hashlib import sha256
import hmac
import json
import re
import secrets
from threading import Lock
from time import monotonic

from expedition_session import scope
from inventory import stamp
from navigation_observation import address, label, ARRIVALS

ACTIONS=("start","end","exclude","undo")
PERMIT_TTL=20
TOKEN=re.compile(r"[A-Za-z0-9_-]{43}\Z")
PATH="/dev/v1/expedition-command"


def fail(status,reason):
    return status,{"ok":False,"error":reason}


def request_body(value):
    if not isinstance(value,dict):
        return None
    if set(value)=={"operation","action"} and value["operation"]=="prepare" and value["action"] in ACTIONS:
        return value
    if (set(value)=={"operation","permit"} and value["operation"]=="execute"
            and isinstance(value["permit"],str) and TOKEN.fullmatch(value["permit"])):
        return value
    return None


def binding(app):
    snapshot=app.last_snapshot
    identity=scope(snapshot,app.directory)
    observed_at=getattr(app,"last_poll_at",None)
    now=datetime.now(timezone.utc)
    if (app.closed or identity is None or observed_at is None
            or observed_at.tzinfo is None or not 0<=(now-observed_at).total_seconds()<=5):
        raise ValueError("reader_not_ready")
    obs=snapshot["observation"]
    nav=(snapshot.get("navigationObservation") or {}).get("system") or {}
    sid=address(nav.get("address"))
    arrived=stamp(nav.get("observedAt"))
    journal=stamp(obs.get("timestamp"))
    if (sid is None or arrived is None or journal is None or not arrived<=journal<=now
            or nav.get("source") not in ARRIVALS or nav.get("source")!=obs.get("system_source")
            or arrived!=stamp(obs.get("system_timestamp")) or not label(nav.get("name"))
            or label(nav.get("name")).casefold()!=label(obs.get("system")).casefold()):
        raise ValueError("system_unverified")
    marker,state=app.expedition.load()
    if state not in ("missing","loaded"):
        raise ValueError("expedition_unavailable")
    if marker is not None and any(marker[k]!=identity[k] for k in identity):
        raise ValueError("scope_unverified")
    credit_state=None
    if marker is not None:
        data,status=app.expedition_credits._load(marker)
        if data is None:
            raise ValueError("credits_unavailable")
        credit_state=sha256(json.dumps(data,sort_keys=True,ensure_ascii=True).encode("ascii")).hexdigest()
    return {"generation":app.generation,"identity":identity,"navigation":nav,
            "journal":obs,"marker":marker,"credits":credit_state}


class CommandBroker:
    def __init__(self,clock=monotonic):
        self.clock=clock
        self.lock=Lock()
        self.token=None
        self.generation=0
        self.pending=None
        self.permit=None

    def enable(self):
        self.disable()
        with self.lock:
            self.token=secrets.token_urlsafe(32)
            return self.token

    def invalidate(self):
        with self.lock:
            self.generation+=1
            self.permit=None
            if self.pending:
                self.pending[2].cancel()
                self.pending=None

    def disable(self):
        with self.lock:
            self.token=None
            self.generation+=1
            self.permit=None
            if self.pending:
                self.pending[2].cancel()
                self.pending=None

    def authorized(self,authorization):
        with self.lock:
            return bool(self.token and isinstance(authorization,str) and hmac.compare_digest(
                authorization.encode("utf-8"),("Bearer "+self.token).encode("ascii")))

    def enqueue(self,authorization,body):
        if request_body(body) is None:
            return fail(400,"invalid_command")
        with self.lock:
            if not self.token or not hmac.compare_digest(
                    authorization.encode("utf-8"),("Bearer "+self.token).encode("ascii")):
                return fail(401,"command_authorization_required")
            if self.pending is not None and not self.pending[2].cancelled():
                return fail(409,"command_pending")
            future=Future()
            self.pending=(self.generation,body,future)
            return future

    def submit(self,authorization,body):
        future=self.enqueue(authorization,body)
        if not isinstance(future,Future):
            return future
        try:
            return future.result(timeout=3)
        except TimeoutError:
            if future.cancel():
                return fail(503,"not_executed")
            return fail(503,"outcome_unknown_refresh_do_not_retry")
        except Exception:
            return fail(409,"command_cancelled")

    def process(self,app):
        # Only called on the desktop owner thread, after completed poll.
        with self.lock:
            pending,self.pending=self.pending,None
            if pending is None:
                return
            generation,body,future=pending
            if not future.set_running_or_notify_cancel():
                return
            if self.token is None or generation!=self.generation:
                future.set_result(fail(409,"command_cancelled"))
                return
            try:
                result=self._process(app,body)
            except (ValueError,OSError,TypeError,KeyError):
                self.permit=None
                result=fail(409,"command_rejected_refresh")
            except Exception:
                self.permit=None
                result=fail(503,"outcome_unknown_refresh_do_not_retry")
            future.set_result(result)

    def _process(self,app,body):
        if body["operation"]=="prepare":
            self.permit=None
            bound=binding(app)
            action=body["action"]
            marker=bound["marker"]
            active=marker is not None and marker["endedAt"] is None
            if (action=="start" and active) or (action!="start" and not active):
                return fail(409,"action_unavailable")
            permit=secrets.token_urlsafe(32)
            self.permit=(permit,action,bound,self.clock()+PERMIT_TTL)
            return 200,{"ok":True,"permit":permit,"action":action,"expiresInSeconds":PERMIT_TTL,
                        "commander":bound["identity"]["commander"],
                        "system":bound["navigation"]["name"],"historicalOnly":True,
                        "reportingEnabled":False}
        saved,self.permit=self.permit,None
        if (saved is None or not hmac.compare_digest(saved[0],body["permit"])
                or self.clock()>=saved[3]):
            return fail(409,"permit_invalid_or_expired")
        if binding(app)!=saved[2]:
            return fail(409,"observation_or_expedition_changed")
        action=saved[1]
        snap,folder=app.last_snapshot,app.directory
        if action=="start":
            app.expedition.start(snap,folder)
        elif action=="end":
            app.expedition.end(snap,folder)
        else:
            app.expedition_credits.exclude(snap,folder,undo=action=="undo")
        # The next publication reflects the same local stores. No production
        # call or command retry on an ambiguous response.
        return 200,{"ok":True,"action":action,"status":"executed_local_development",
                    "historicalOnly":True,"reportingEnabled":False}
