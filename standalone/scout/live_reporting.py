"""Controlled delivery foundation, disabled for all development builds.

No historical rehearsal or qualification report import. Actual activation
requires release qualification and a separate explicit operator handoff.
"""
from datetime import datetime,timezone
from contextlib import closing
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
import http.client
import json
import ssl
import sqlite3
import time

from lifecycle import InstanceLock
from report_cutover import CutoverCapture
from report_rehearsal import digest,scope_key,DIGEST
from inventory import stamp
from report_delivery import prepare,classify,Decision,MAX_REPLY,MAX_ATTEMPTS,LIMITS
from website_identity import HOST,PATH,MAX_RESPONSE,_get,identity_record,valid_token,website_tls_context

# Deliberate source-level release gate. No CLI flag, setting or env override.
from release_policy import REPORTING_CAPABLE
LIVE_RELEASE_ENABLED=REPORTING_CAPABLE
ENDPOINTS={"activity":"/api/operations/scout-activity",
           "snapshot":"/api/operations/scout-ingest",
           "mission_sync":"/api/operations/scout-mission-sync"}
MIN_SEND_INTERVAL=35
# These exact outcomes prove no report mutation was attempted/applied.
# Keep the durable attempt fence increasing, but do not permanently block
# the outbox simply because the internet or a verified rate limit persists.
KNOWN_UNSENT_RETRY_REASONS=frozenset(("connection_not_sent","rate_limited"))
# A periodic full display read is a safety backstop, not a stale-data TTL.
SUMMARY_RECHECK_SECONDS=10


class ConnectionNotSent(OSError):
    """Connection establishment failed before any HTTP request was attempted."""


class WebsiteIdentityUnavailable(PermissionError):
    """Read-only verification was temporarily unavailable; no writer exists."""
    def __init__(self,reason,retry_after=None):
        super().__init__("Website identity temporarily unavailable")
        self.reason=reason
        self.retry_after=retry_after


IDENTITY_PROOF_SECONDS=30


class WebsiteTransport:
    """Fixed-origin transport. No redirects, proxies, fallback or token logging."""
    def __init__(self,token,commander,*,handoff_confirmed=False,connection_factory=http.client.HTTPSConnection):
        if not LIVE_RELEASE_ENABLED:
            raise PermissionError("Production reporting release gate is closed")
        if handoff_confirmed is not True or not valid_token(token):
            raise PermissionError("Explicit qualified handoff required")
        status,data=_get(token,PATH,MAX_RESPONSE,connection_factory=connection_factory)
        reason=status.get("status")
        http_status=status.get("httpStatus")
        if (reason in ("connection_unavailable","rate_limited") or
                (reason=="website_unavailable" and type(http_status) is int and 500<=http_status<600)):
            raise WebsiteIdentityUnavailable(reason,status.get("retryAfterSeconds"))
        record=identity_record(data)
        if reason!="ok" or not record or not commander or record[1].casefold()!=commander.casefold():
            raise PermissionError("Website identity does not match")
        self._token=token
        self._factory=connection_factory
        self.commander=record[1]
        self.owner_key=digest([record[0]])
        self.admin=data.get("access")=="site_admin"
        self.closed=False
        self._verified_at=time.monotonic()

    def fresh_for(self,token,commander):
        return (not self.closed and self._token==token and isinstance(commander,str)
                and self.commander.casefold()==commander.casefold()
                and 0<=time.monotonic()-self._verified_at<=IDENTITY_PROOF_SECONDS)

    def __call__(self,route,body,*,stop=None):
        if self.closed or not LIVE_RELEASE_ENABLED:
            raise PermissionError("Reporting disabled")
        if route not in ENDPOINTS or not isinstance(body,bytes) or not 0<len(body)<=LIMITS[route]:
            raise ValueError("Invalid delivery request")
        if stop is not None and stop.is_set():
            raise ConnectionNotSent("Delivery stopped before request")
        connection=self._factory(HOST,443,timeout=8,context=website_tls_context())
        try:
            try:
                connection.connect()
            except ssl.SSLError:
                # Do not retry certificate or TLS configuration failures.
                raise
            except OSError as exc:
                raise ConnectionNotSent("Connection unavailable before request") from exc
            if stop is not None and stop.is_set():
                raise ConnectionNotSent("Delivery stopped before request")
            connection.request("POST",ENDPOINTS[route],body=body,headers={
                "Authorization":"Bearer "+self._token,"Accept":"application/json",
                "Content-Type":"application/json","Cache-Control":"no-store","Connection":"close"})
            response=connection.getresponse()
            if response.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
                return response.status,b""
            return response.status,response.read(MAX_REPLY+1)
        finally:
            connection.close()

    def ship_snapshot(self,body,*,stop):
        if self.closed or not LIVE_RELEASE_ENABLED or not self.admin or stop.is_set():
            return "disabled"
        if not isinstance(body,bytes) or not 0<len(body)<=4096:
            return "invalid_snapshot"
        connection=self._factory(HOST,443,timeout=8,context=website_tls_context())
        try:
            connection.connect()
            if stop.is_set() or self.closed or not LIVE_RELEASE_ENABLED:
                return "stopped"
            connection.request("POST","/api/scout-link/ingest",body=body,headers={
                "Authorization":"Bearer "+self._token,"Accept":"application/json",
                "Content-Type":"application/json","Cache-Control":"no-store","Connection":"close"})
            response=connection.getresponse()
            if response.status!=200 or response.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
                return "telemetry_unavailable"
            raw=response.read(4097)
            if len(raw)>4096:
                return "invalid_receipt"
            value=json.loads(raw)
            if not isinstance(value,dict) or value.get("ok") is not True or value.get("accepted") is not True:
                return "invalid_receipt"
            if value.get("stored") is True:
                return "stored"
            if value.get("stored") is False and value.get("reason")=="older_observation":
                return "older_observation"
            return "invalid_receipt"
        except (OSError,http.client.HTTPException,ValueError,TypeError,RecursionError):
            return "telemetry_unavailable"
        finally:
            connection.close()

    def close(self):
        self.closed=True
        self._token=None


class DeliveryCapture(CutoverCapture):
    """New boundary plus durable per-report receipts, with injected fixtures.

    Development instances are physically separate from any future live store.
    No previous run, rehearsal DB, or qualification DB can be selected for send.
    """
    def __init__(self,root,clock=None,*,transport=None):
        super().__init__(root,clock)
        self.root=Path(root)/"report-delivery-fixtures"
        self.lock=InstanceLock(self.root)
        self.transport=transport
        self.last_send=None
        self.send_blocked=False
        self.market_only=False
        self.delivery_executor=None
        self.delivery_future=None
        self.delivery_claim=None
        self.delivery_stop=Event()

    def arm(self,reader,snapshot):
        if self.transport is None:
            raise ValueError("Explicit fixture transport required")
        if isinstance(self.transport,WebsiteTransport):
            raise PermissionError("Live delivery store is not released")
        super().arm(reader,snapshot)

    def _before_new_run(self,db):
        db.execute("""CREATE TABLE IF NOT EXISTS receipts (
            report_id TEXT PRIMARY KEY,run TEXT NOT NULL,attempt INTEGER NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('sending','deferred','acknowledged','review')),
            next_attempt INTEGER NOT NULL DEFAULT 0,reason TEXT NOT NULL)""")
        db.execute("UPDATE receipts SET state='review',reason='interrupted_attempt' WHERE state='sending'")
        # The current-run claim should not walk unrelated report history.
        # SQLite maintains this ordinary index atomically with row writes.
        db.execute("CREATE INDEX IF NOT EXISTS delivery_reports_run ON reports(run)")
        # Additive migration: keep every report ID, source hash, payload hash,
        # run and receipt. Only settled payloads can move into the archive.
        db.execute("""CREATE TABLE IF NOT EXISTS archived_report_payloads (
            report_id TEXT PRIMARY KEY,payload_hash TEXT NOT NULL,payload TEXT NOT NULL)""")

    def _settled_archive_predicate(self):
        return """EXISTS (SELECT 1 FROM receipts r WHERE r.report_id=p.id
                    AND r.run=p.run AND r.state='acknowledged')"""

    def _archive_settled_payloads(self):
        # Called within the same transaction as capture/cursor advancement.
        # Never remove the deduplication record or alter the original receipt.
        predicate=self._settled_archive_predicate()
        db=self.connection
        db.execute("""INSERT INTO archived_report_payloads(report_id,payload_hash,payload)
            SELECT p.id,p.payload_hash,p.payload FROM reports p
            WHERE p.payload<>'' AND ("""+predicate+")")
        db.execute("""UPDATE reports AS p SET payload='' WHERE p.payload<>'' AND
            ("""+predicate+""") AND EXISTS (SELECT 1 FROM archived_report_payloads a
            WHERE a.report_id=p.id AND a.payload_hash=p.payload_hash AND a.payload=p.payload)""")

    def _capture_usage(self):
        return self.connection.execute("""SELECT COUNT(*),COALESCE(SUM(length(p.payload)),0)
            FROM reports p LEFT JOIN archived_report_payloads a
            ON a.report_id=p.id AND a.payload_hash=p.payload_hash
            WHERE a.report_id IS NULL OR p.payload<>''""").fetchone()

    def _ensure_capacity(self,payload_size):
        try:
            super()._ensure_capacity(payload_size)
        except ValueError:
            self._archive_settled_payloads()
            super()._ensure_capacity(payload_size)

    def _delivery_allowed(self):
        return self.active

    def _claim_scope(self):
        return "p.run=?", (self.run,)

    def _claim_order(self):
        return "p.rowid"

    def _claim_filter(self):
        return "", ()

    def _send_allowed(self):
        return not self.send_blocked

    def _shared_backoff(self,now,predicate,params):
        return False

    def _claim(self,now):
        db=self.connection
        db.execute("BEGIN IMMEDIATE")
        try:
            # Preserve ordering; a deferred earlier report blocks later ones.
            predicate,params=self._claim_scope()
            if self._shared_backoff(now,predicate,params):
                db.execute("COMMIT")
                return None
            extra,extra_params=self._claim_filter()
            row=db.execute("""SELECT p.id,p.kind,p.payload,p.payload_hash,
                COALESCE(r.attempt,0),COALESCE(r.next_attempt,0),p.run,COALESCE(r.reason,'')
                FROM reports p LEFT JOIN receipts r ON r.report_id=p.id AND r.run=p.run
                WHERE ("""+predicate+""") AND (r.report_id IS NULL OR r.state='deferred') """+extra+"""
                ORDER BY """+self._claim_order()+" LIMIT 1",params+extra_params).fetchone()
            if row is None or row[5]>now:
                db.execute("COMMIT")
                return None
            key,kind,raw,ph,attempt,_,run,reason=row
            payload=json.loads(raw)
            # An attempt remains a monotonically increasing receipt fence,
            # including when connection setup failed. Only proven unsent or
            # pre-mutation deferred receipts may exceed the old attempt cap.
            if (digest(payload)!=ph or type(attempt) is not int or not 0<=attempt<2**63-1
                    or (attempt>=MAX_ATTEMPTS and reason not in KNOWN_UNSENT_RETRY_REASONS)):
                db.execute("""INSERT INTO receipts VALUES(?,?,?,'review',0,'stored_report_unverified')
                    ON CONFLICT(report_id) DO UPDATE SET state='review',reason='stored_report_unverified'""",
                    (key,run,attempt))
                db.execute("COMMIT")
                self.send_blocked=True
                self.market_only=False
                return None
            changed=db.execute("""INSERT INTO receipts VALUES(?,?,?,'sending',0,'')
                ON CONFLICT(report_id) DO UPDATE SET attempt=excluded.attempt,state='sending',next_attempt=0,reason=''
                WHERE receipts.run=excluded.run""",(key,run,attempt+1)).rowcount
            if changed!=1:
                raise ValueError("Receipt run mismatch")
            db.execute("COMMIT")
            return key,kind,payload,attempt+1,run
        except BaseException:
            db.execute("ROLLBACK")
            raise

    @staticmethod
    def _send_claim(transport,kind,payload,attempt,stop=None):
        """Network-only step: no SQLite, journal reader, UI or shared lock."""
        try:
            route,body=prepare(kind,payload)
            if stop is not None and stop.is_set():
                raise ConnectionNotSent("Delivery stopped before request")
            if stop is not None and isinstance(transport,WebsiteTransport):
                status,raw=transport(route,body,stop=stop)
            else:
                status,raw=transport(route,body)
            return classify(kind,payload,status,raw,attempt,retry_known_unsent=True)
        except ConnectionNotSent:
            # No request was made. Back off from 35 seconds to five minutes
            # and keep trying while the verified reporting owner is active.
            # Cap the exponent too: attempts can now exceed the old limit.
            return Decision("deferred","connection_not_sent",min(300,MIN_SEND_INTERVAL*2**min(attempt-1,4)))
        except (ssl.SSLError, PermissionError):
            return Decision("review","transport_security_unverified")
        except (OSError,http.client.HTTPException):
            if kind=="market" and attempt<MAX_ATTEMPTS:
                return Decision("deferred","market_transport_retry",min(300,MIN_SEND_INTERVAL*2**(attempt-1)))
            return Decision("review","transport_outcome_unknown")
        except Exception:
            return Decision("review","transport_outcome_unknown")

    def _record_delivery(self,claim,now,decision):
        # Only the journal owner may commit receipts. The attempt's identity
        # and run must match its durable sending marker exactly.
        key,_,_,attempt,run=claim
        state={"simulated":"acknowledged","deferred":"deferred","review":"review"}[decision.outcome]
        deadline=now+decision.retry_after if state=="deferred" else 0
        try:
            changed=self.connection.execute("""UPDATE receipts SET state=?,next_attempt=?,reason=?
                WHERE report_id=? AND run=? AND attempt=? AND state='sending'""",
                (state,deadline,decision.reason,key,run,attempt)).rowcount
            if changed!=1 or state=="review":
                self.send_blocked=True
                self.market_only=False
                return "review"
        except sqlite3.Error:
            self.send_blocked=True
            self.market_only=False
            return "review"
        return state

    def finish_delivery(self,*,wait=False):
        """Settle an already claimed attempt on its original SQLite thread."""
        future=self.delivery_future
        if future is None:
            return None
        if not wait and not future.done():
            return "sending"
        claim=self.delivery_claim
        try:
            decision=future.result()
        except Exception:
            decision=Decision("review","transport_outcome_unknown")
        self.delivery_future=self.delivery_claim=None
        now=int(self.clock().astimezone(timezone.utc).timestamp())
        return self._record_delivery(claim,now,decision)

    def tick_delivery(self,*,background=False):
        # Never claim a second report while a previously marked attempt is
        # in flight, even if this poll occurs after the pacing interval.
        pending=self.finish_delivery()
        if pending is not None:
            return pending
        if (not self._delivery_allowed() or not self._send_allowed() or self.connection is None
                or self.delivery_stop.is_set()):
            return "disabled"
        now=int(self.clock().astimezone(timezone.utc).timestamp())
        if self.last_send is not None and now-self.last_send<MIN_SEND_INTERVAL:
            return "paced"
        try:
            claim=self._claim(now)
        except (ValueError,TypeError,sqlite3.Error,RecursionError):
            self.send_blocked=True
            self.market_only=False
            return "review"
        if claim is None:
            return "review" if self.send_blocked else "idle"
        _,kind,payload,attempt,_=claim
        self.last_send=now
        if not background:
            # Existing explicit synchronous fixture/API path.
            return self._record_delivery(claim,now,self._send_claim(self.transport,kind,payload,attempt))
        # Network latency cannot starve live journal polls or the five-second
        # HUD bridge lease. The claim was committed before this submission.
        try:
            if self.delivery_executor is None:
                self.delivery_executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutReportSend")
            self.delivery_claim=claim
            self.delivery_future=self.delivery_executor.submit(self._send_claim,self.transport,kind,payload,attempt,self.delivery_stop)
        except Exception:
            # Be conservative if submission itself fails: do not silently
            # retry the durable sending marker as a new report.
            self.delivery_future=self.delivery_claim=None
            return self._record_delivery(claim,now,Decision("review","transport_outcome_unknown"))
        return "sending"

    def _read_summary_counts(self):
        # Presentation only. The superclass current-run count was immediately
        # overwritten by this scope count; no delivery code uses these totals.
        count=0
        states={}
        if self.connection is not None and self.run is not None:
            predicate,params=self._claim_scope()
            states=dict(self.connection.execute("SELECT r.state,COUNT(*) FROM reports p JOIN receipts r ON p.id=r.report_id WHERE ("+predicate+") GROUP BY r.state",params))
            count=self.connection.execute("SELECT COUNT(*) FROM reports p WHERE ("+predicate+")",params).fetchone()[0]
        return {"newReports":count,"receipts":states,"awaitingReceipt":count-sum(states.values())}

    def _summary_counts(self):
        # Fixture captures do not memoize anything.
        return self._read_summary_counts()

    def summary(self):
        result={"status":self.reason,"reportingEnabled":False,"uploadEligible":False,
                "websiteOwnershipVerified":False,"deliveryMode":"offline_fixture_only",
                "deliveryPaused":self.send_blocked}
        result.update(self._summary_counts())
        return result

    def close(self):
        # Keep the outbox owner and credentials until the single in-flight
        # transport is settled. A crash still leaves a durable sending marker
        # for the existing interrupted-attempt reconciliation.
        self.delivery_stop.set()
        try:
            self.finish_delivery(wait=True)
        finally:
            try:
                if self.delivery_executor is not None:
                    self.delivery_executor.shutdown(wait=True,cancel_futures=False)
                    self.delivery_executor=None
            finally:
                try:
                    super().close()
                finally:
                    self.transport=None


def _summary_revision(db):
    """An autocommit-only token, on this exact SQLite connection.

    total_changes covers own DML (also conservatively invalidates on rollback);
    data_version detects commits by other connections; schema_version covers
    local DDL, which need not increment total_changes. Do not cache a
    transaction snapshot: rollback can keep the same total_changes.
    Metadata failure means bypass the cache and perform the original SQL.
    """
    try:
        if db.in_transaction:
            return None
        schema=db.execute("PRAGMA main.schema_version").fetchone()
        external=db.execute("PRAGMA main.data_version").fetchone()
        if (db.in_transaction or schema is None or external is None
                or type(schema[0]) is not int or type(external[0]) is not int):
            return None
        return db.total_changes,schema[0],external[0]
    except sqlite3.Error:
        return None


def outbox_counts(db):
    """Aggregate pending/receipt states without exposing report content."""
    has_resolutions=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='resolutions'").fetchone()
    if has_resolutions:
        rows=db.execute("""SELECT CASE WHEN z.disposition IS NOT NULL THEN z.disposition
            WHEN r.report_id IS NULL THEN 'pending' ELSE r.state END,COUNT(*)
            FROM reports p LEFT JOIN receipts r ON p.id=r.report_id AND p.run=r.run
            LEFT JOIN resolutions z ON p.id=z.report_id AND p.payload_hash=z.payload_hash GROUP BY 1""")
    else:
        rows=db.execute("""SELECT CASE WHEN r.report_id IS NULL THEN 'pending' ELSE r.state END,
            COUNT(*) FROM reports p LEFT JOIN receipts r ON p.id=r.report_id AND p.run=r.run
            GROUP BY 1""")
    return dict(rows)


def inspect_live_outbox(root):
    """Read-only diagnostics, including unresolved reports from earlier runs."""
    path=Path(root)/"report-delivery-live"/"capture-v1.sqlite3"
    result={"status":"not_created","states":{},"reportingEnabled":False}
    if not path.exists():
        return result
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
            if db.execute("PRAGMA user_version").fetchone()[0]!=1:
                raise ValueError("Unsupported outbox schema")
            states=outbox_counts(db)
            result.update(status="review_required" if any(n for k,n in states.items()
                if k not in ("acknowledged","operator_confirmed_received","operator_abandoned")) else "clear",states=states)
    except (sqlite3.Error,OSError,ValueError):
        result["status"]="unavailable"
    return result


class LiveDeliveryCapture(DeliveryCapture):
    """Separate production outbox lifecycle. Release gate remains closed.

    Never reuse fixture data or silently take ownership on restart.
    An explicit resume can drain previously captured, definitely unsent rows
    for the same website owner and journal scope. Uncertain sends still block.
    A local lock is not a server ownership lease.
    """
    supports_mission_sync=True

    def __init__(self,root,clock=None,*,transport=None,resume_pending=False):
        super().__init__(root,clock,transport=transport)
        self.root=Path(root)/"report-delivery-live"
        self.lock=InstanceLock(self.root)
        self.resume_pending=resume_pending is True
        self.session_pending=False
        self.session_waiting_location=False
        self.session_version=None
        self._summary_cache=None

    def arm(self,reader,snapshot):
        if not LIVE_RELEASE_ENABLED:
            raise PermissionError("Production reporting release gate is closed")
        obs=snapshot.get("observation") or {}
        if (not isinstance(self.transport,WebsiteTransport) or self.transport.closed
                or not obs.get("commander")
                or self.transport.commander.casefold()!=obs["commander"].casefold()):
            raise PermissionError("Qualified website identity required")
        CutoverCapture.arm(self,reader,snapshot)
        self.session_version=obs["game_version"]

    def halt(self,reason):
        # A clean observed shutdown may still drain already captured reports.
        # Other verification loss prevents any not-yet-sent request.
        if reason!="session_ended":
            self.delivery_stop.set()
        if not self.active and self.reason=="session_ended" and reason!="session_ended":
            self.reason=reason
            if self.connection is not None:
                self.connection.execute("UPDATE runs SET status=? WHERE id=?",(reason,self.run))
            return
        super().halt(reason)

    def rotate_clean_session(self,previous,offset,new,identity,header):
        """Continue only while the same process owns the verified boundary."""
        if self.reason!="session_ended" or self.connection is None:
            return False
        from journal_reader import live_version
        if (not LIVE_RELEASE_ENABLED or not isinstance(header,dict)
                or not live_version(header.get("gameversion"))
                or previous!=self.file or offset!=self.offset):
            self.halt("session_continuity_unverified")
            return False
        when=stamp(header.get("timestamp"))
        if when is None or when<=self.boundary or when>self.clock():
            self.halt("session_clock_unverified")
            return False
        self.connection.execute("UPDATE runs SET cursor_file=?,cursor_offset=0,status='capturing' WHERE id=?",
                                (new,self.run))
        self.file,self.identity,self.offset=new,identity,0
        self.segments={new:0}
        self.session_pending=True
        self.session_waiting_location=True
        self.session_version=header["gameversion"]
        self.active=True
        self.reason="capturing"
        return True

    def accept(self,commander,identity,source,end,event,shapes):
        if not self.active:
            return
        kind=event.get("event")
        if kind=="Fileheader" and event.get("gameversion")!=self.session_version:
            self.halt("session_version_changed")
            return
        if self.session_pending:
            if (commander and commander!=self.commander) or shapes or kind=="Shutdown":
                self.halt("session_identity_unverified")
                return
            if kind=="LoadGame":
                if commander!=self.commander or event.get("GameMode") not in ("Open","Solo","Group"):
                    self.halt("session_identity_unverified")
                    return
                self.session_pending=False
            # Startup records without a commander advance the cursor only.
            super().accept(self.commander,identity,source,end,event,[])
            return
        if kind=="LoadGame" and (commander!=self.commander or event.get("GameMode") not in ("Open","Solo","Group")):
            self.halt("session_identity_unverified")
            return
        if self.session_waiting_location:
            if kind in ("Location","FSDJump","CarrierJump") and event.get("StarSystem"):
                self.session_waiting_location=False
            elif shapes or kind=="Shutdown":
                self.halt("session_location_unverified")
                return
        super().accept(commander,identity,source,end,event,shapes)

    def _before_new_run(self,db):
        super()._before_new_run(db)
        # The market-only lane is intentionally restricted to known-safe
        # market candidates, but it must still respect account-wide deferred
        # receipts. Index those exact predicates, not a cached authority or
        # a duplicate pending-report ledger. These small partial indexes are
        # additive for old databases and maintained by SQLite on every write.
        db.execute("CREATE INDEX IF NOT EXISTS delivery_market_run ON reports(run) WHERE kind='market'")
        db.execute("""CREATE INDEX IF NOT EXISTS delivery_deferred_due ON receipts(reason,next_attempt)
            WHERE state='deferred'""")
        db.execute("""CREATE TABLE IF NOT EXISTS report_owners (
            run TEXT PRIMARY KEY,owner_key TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS resolutions (
            report_id TEXT PRIMARY KEY,payload_hash TEXT NOT NULL,
            disposition TEXT NOT NULL CHECK(disposition IN ('operator_confirmed_received','operator_abandoned')),
            resolved_at TEXT NOT NULL)""")
        # Older releases put explicitly excluded activity in review even
        # after receiving a valid server receipt. It was never rewardable.
        # Repair only this proven receipt, only for the verified owner/scope;
        # do not silently settle ambiguous sends or other review reasons.
        db.execute("""UPDATE receipts SET state='acknowledged',reason='activity_excluded_no_reward'
            WHERE state='review' AND reason='activity_excluded' AND report_id IN (
            SELECT p.id FROM reports p JOIN runs u ON p.run=u.id
            JOIN report_owners o ON p.run=o.run WHERE p.kind='activity' AND u.scope=? AND o.owner_key=?)""",
            (self.scope,self.transport.owner_key))
        unresolved=db.execute("""SELECT p.id,r.state,r.reason,u.scope,o.owner_key,p.kind,p.run,r.attempt
            FROM reports p LEFT JOIN receipts r ON p.id=r.report_id AND p.run=r.run
            LEFT JOIN runs u ON p.run=u.id LEFT JOIN report_owners o ON p.run=o.run
            LEFT JOIN resolutions z ON p.id=z.report_id AND p.payload_hash=z.payload_hash
            WHERE z.report_id IS NULL AND (r.state IS NULL OR r.state!='acknowledged')""")
        market_only_recovery=False
        legacy_connection_reviews=[]
        for key,state,reason,scope,owner_key,kind,run,attempt in unresolved:
            known_unsent=(state is None or (state=="deferred" and reason in KNOWN_UNSENT_RETRY_REASONS))
            # Earlier releases used this exact reason only after the fifth
            # pre-POST failure. It is recoverable on explicit verified
            # same-owner resume, unlike generic rate-limit or transport review.
            legacy_connection_review=(state=="review" and reason=="connection_retry_limit"
                                      and attempt==MAX_ATTEMPTS)
            idempotent_market_retry=(kind=="market" and state=="deferred" and reason in
                                     ("market_server_retry","market_transport_retry"))
            # Explicitly rejected, non-market receipts never authorize a
            # replay of the rejected mutation. They can coexist with the
            # restricted market lane after a confirmed same-owner restart.
            known_rejection=(kind!="market" and state=="review" and
                             reason in ("report_rejected","activity_rejected"))
            if (not self.resume_pending or not (known_unsent or idempotent_market_retry or known_rejection or legacy_connection_review)
                    or scope!=self.scope or owner_key!=self.transport.owner_key):
                raise PermissionError("Previous outbox requires reconciliation")
            if legacy_connection_review:
                legacy_connection_reviews.append((key,run,attempt))
            market_only_recovery |= known_rejection
        if legacy_connection_reviews:
            deadline=int(self.clock().astimezone(timezone.utc).timestamp())+MIN_SEND_INTERVAL
            db.execute("BEGIN IMMEDIATE")
            try:
                for key,run,attempt in legacy_connection_reviews:
                    changed=db.execute("""UPDATE receipts SET state='deferred',next_attempt=?,reason='connection_not_sent'
                        WHERE report_id=? AND run=? AND attempt=? AND state='review' AND reason='connection_retry_limit'""",
                        (deadline,key,run,attempt)).rowcount
                    if changed!=1:
                        raise ValueError("Legacy receipt changed before recovery")
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        if market_only_recovery:
            self.send_blocked=True
            self.market_only=True

    def _settled_archive_predicate(self):
        # Explicit operator resolutions are final too, but only for the exact
        # payload hash. Unresolved review/sending/deferred rows stay intact.
        return super()._settled_archive_predicate()+""" OR EXISTS (
            SELECT 1 FROM resolutions z WHERE z.report_id=p.id AND z.payload_hash=p.payload_hash)"""

    def _record_new_run(self,db):
        db.execute("INSERT INTO report_owners VALUES(?,?)",(self.run,self.transport.owner_key))

    def _claim_scope(self):
        if not self.resume_pending:
            return super()._claim_scope()
        return """p.run IN (SELECT u.id FROM runs u JOIN report_owners o ON u.id=o.run
                    WHERE u.scope=? AND o.owner_key=?)
                    AND NOT EXISTS (SELECT 1 FROM resolutions z WHERE z.report_id=p.id AND z.payload_hash=p.payload_hash)""", (self.scope,self.transport.owner_key)

    def _claim_order(self):
        # Market snapshots are independently idempotent, unlike ordered activity
        # and mission mutations. Give them the next paced slot, but never bypass
        # a deferred receipt or change the order of non-market reports.
        return "CASE WHEN r.state='deferred' THEN 0 WHEN p.kind='market' THEN 1 ELSE 2 END,p.rowid"

    def _claim_filter(self):
        # Never resume a blocked activity or reward mutation. The base
        # claim scope already limits a new run to its own rows, or an
        # explicitly resumed run to the verified same owner/journal.
        return (" AND p.kind='market'",()) if self.market_only else ("",())

    def _shared_backoff(self,now,predicate,params):
        # No delivery lane may evade a prior eligible account-wide
        # rate limit or shared transport outage on a different report.
        # The partial deferred-receipt index bounds the idle check.
        return self.connection.execute("""SELECT 1 FROM reports p
            JOIN receipts r ON r.report_id=p.id AND r.run=p.run
            WHERE ("""+predicate+""") AND r.state='deferred'
            AND r.reason IN ('rate_limited','connection_not_sent','market_transport_retry')
            AND r.next_attempt>? LIMIT 1""",params+(now,)).fetchone() is not None

    def _send_allowed(self):
        return not self.send_blocked or self.market_only

    def _record_delivery(self,claim,now,decision):
        was_market_only=self.market_only
        result=super()._record_delivery(claim,now,decision)
        # Check the exact durable receipt before relaxing the market lane.
        # Unknown transport/authentication, SQLite, and integrity failures
        # still stop everything. No change to restart or reward authority.
        if result=="review" and claim[1]!="market" and decision.reason in ("report_rejected","activity_rejected"):
            try:
                row=self.connection.execute("SELECT state,reason,attempt FROM receipts WHERE report_id=? AND run=?",
                                           (claim[0],claim[4])).fetchone()
                self.market_only=row==("review",decision.reason,claim[3])
            except sqlite3.Error:
                self.market_only=False
        elif result!="review" and was_market_only:
            self.market_only=True
        return result

    def market_receipt(self,source):
        if not self.connection or not self.run or not isinstance(source,dict):
            return None
        if not isinstance(source.get("file"),str) or type(source.get("offset")) is not int:
            return None
        key=digest([self.scope,source["file"].casefold(),source["offset"],"market"])
        try:
            predicate,params=self._claim_scope()
            row=self.connection.execute("""SELECT COALESCE(r.state,'pending'),r.reason
                FROM reports p LEFT JOIN receipts r ON p.id=r.report_id AND p.run=r.run
                WHERE p.id=? AND p.source_hash=? AND ("""+predicate+")",
                (key,source.get("sha256"))+params).fetchone()
            return {"state":row[0],"reason":row[1] or ""} if row else None
        except sqlite3.Error:
            return {"state":"unavailable","reason":""}

    def _delivery_allowed(self):
        return (LIVE_RELEASE_ENABLED and isinstance(self.transport,WebsiteTransport)
                and not self.transport.closed
                and not self.session_pending and not self.session_waiting_location
                and (self.active or self.reason=="session_ended"))

    def _read_summary_counts(self):
        counts=super()._read_summary_counts()
        if self.connection is not None:
            counts["outboxStates"]=outbox_counts(self.connection)
        return counts

    def _summary_context(self):
        return (self.run,getattr(self,"scope",None),self.resume_pending,
                getattr(self.transport,"owner_key",None),self._claim_scope())

    def _summary_counts(self):
        # Only cache detached, display-only aggregates. All access stays on
        # the existing journal owner thread. No status, gate, lease, raw
        # payload, receipt decision or report timestamp is retained.
        db=self.connection
        if db is None or self.run is None:
            self._summary_cache=None
            return self._read_summary_counts()
        try:
            context=self._summary_context()
            revision=_summary_revision(db)
            now=time.monotonic()
            cached=getattr(self,"_summary_cache",None)
            if (revision is not None and cached is not None and cached[0] is db
                    and cached[1]==context and cached[2]==revision
                    and 0<=now-cached[3]<SUMMARY_RECHECK_SECONDS):
                return deepcopy(cached[4])
            # Discard before any SQL that can fail. A racing external commit
            # gets one fresh retry; if still unstable, use only the direct
            # read as before (no memoization or new transaction/writer lock).
            self._summary_cache=None
            counts=self._read_summary_counts()
            if (revision is not None and self.connection is db
                    and self._summary_context()==context):
                after=_summary_revision(db)
                if after is not None and after!=revision:
                    revision=after
                    counts=self._read_summary_counts()
                    after=(_summary_revision(db) if self.connection is db
                           and self._summary_context()==context else None)
                if after==revision:
                    self._summary_cache=(db,context,revision,now,deepcopy(counts))
            return counts
        except BaseException:
            self._summary_cache=None
            raise

    def summary(self):
        result=super().summary()
        result.update(deliveryMode="live_release_gated",
            reportingEnabled=self._delivery_allowed() and not self.send_blocked,
            marketReportingEnabled=self._delivery_allowed() and self._send_allowed() and not self.delivery_stop.is_set(),
            uploadEligible=self._delivery_allowed() and not self.send_blocked,
            websiteOwnershipVerified=False)
        return result

    def close(self):
        self._summary_cache=None
        transport=self.transport
        try:
            super().close()
        finally:
            if isinstance(transport,WebsiteTransport):
                transport.close()


class ReviewIdentity:
    """Read-only authenticated identity, not a delivery transport."""
    def __init__(self,token,commander,*,connection_factory=http.client.HTTPSConnection):
        if not valid_token(token) or not commander:
            raise PermissionError("Qualified website identity required")
        status,data=_get(token,PATH,MAX_RESPONSE,connection_factory=connection_factory)
        record=identity_record(data)
        if status.get("status")!="ok" or not record or record[1].casefold()!=commander.casefold():
            raise PermissionError("Website identity does not match")
        self.commander=record[1]
        self.owner_key=digest([record[0]])

def _review_scope(transport,directory):
    if isinstance(transport,ReviewIdentity):
        return scope_key(transport.commander,directory),transport.owner_key
    if (not LIVE_RELEASE_ENABLED or not isinstance(transport,WebsiteTransport)
            or transport.closed):
        raise PermissionError("Qualified website identity required")
    return scope_key(transport.commander,directory),transport.owner_key


def review_live_reports(root,transport,directory):
    """Local, bounded review details for the authenticated owner; no network send."""
    scope,owner=_review_scope(transport,directory)
    path=Path(root)/"report-delivery-live"/"capture-v1.sqlite3"
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0]!=1:
            raise ValueError("Unsupported outbox schema")
        rows=db.execute("""SELECT p.id,p.kind,p.payload_hash,p.payload,r.state,r.reason
            FROM reports p JOIN runs u ON p.run=u.id JOIN report_owners o ON u.id=o.run
            LEFT JOIN receipts r ON p.id=r.report_id AND p.run=r.run
            LEFT JOIN resolutions z ON p.id=z.report_id AND p.payload_hash=z.payload_hash
            WHERE u.scope=? AND o.owner_key=? AND z.report_id IS NULL
                AND (r.state IS NULL OR r.state!='acknowledged')
            ORDER BY p.rowid LIMIT 300""",(scope,owner))
        result=[]
        for key,kind,ph,raw,state,reason in rows:
            payload=json.loads(raw)
            if digest(payload)!=ph:
                raise ValueError("Stored report integrity mismatch")
            result.append({"id":key,"kind":kind,"payloadHash":ph,"state":state or "pending",
                "reason":reason or "", "timestamp":payload.get("timestamp"),
                "event":payload.get("event"),"system":payload.get("system"),
                "station":payload.get("station") or payload.get("stationName"),
                "amount":payload.get("amount"),"commodity":payload.get("commodity"),
                "count":payload.get("count"),"total":payload.get("total")})
        return result


def reconcile_live_report(root,transport,directory,report_id,payload_hash,disposition,*,confirmed=False):
    """Record an explicit operator decision; never resend an ambiguous attempt.

    Confirmed received is an operator assertion, not a verified server receipt.
    Abandoned means it will not be delivered by Scout; it does not award credit.
    """
    scope,owner=_review_scope(transport,directory)
    if (confirmed is not True or disposition not in ("operator_confirmed_received","operator_abandoned")
            or not isinstance(report_id,str) or not DIGEST.fullmatch(report_id)
            or not isinstance(payload_hash,str) or not DIGEST.fullmatch(payload_hash)):
        raise ValueError("Explicit report-specific reconciliation required")
    folder=Path(root)/"report-delivery-live"
    path=folder/"capture-v1.sqlite3"
    if not path.is_file():
        raise ValueError("Outbox unavailable")
    lock=InstanceLock(folder)
    if not lock.acquire():
        raise PermissionError("Stop active reporting before reconciliation")
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=rw",uri=True,timeout=2,isolation_level=None)) as db:
            db.execute("PRAGMA synchronous=FULL")
            if db.execute("PRAGMA user_version").fetchone()[0]!=1:
                raise ValueError("Unsupported outbox schema")
            db.execute("BEGIN IMMEDIATE")
            try:
                row=db.execute("""SELECT p.payload_hash,p.payload,r.state
                    FROM reports p JOIN runs u ON p.run=u.id JOIN report_owners o ON u.id=o.run
                    LEFT JOIN receipts r ON p.id=r.report_id AND p.run=r.run
                    WHERE p.id=? AND u.scope=? AND o.owner_key=?""",(report_id,scope,owner)).fetchone()
                if (not row or row[0]!=payload_hash or digest(json.loads(row[1]))!=payload_hash
                        or row[2]=="acknowledged"):
                    raise ValueError("Report unavailable or changed")
                if db.execute("SELECT 1 FROM resolutions WHERE report_id=?",(report_id,)).fetchone():
                    raise ValueError("Report already resolved")
                db.execute("INSERT INTO resolutions VALUES(?,?,?,?)",
                    (report_id,payload_hash,disposition,datetime.now(timezone.utc).isoformat()))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
    finally:
        lock.close()


class ReportingWorker:
    """Journal-worker-owned capture and delivery, not a background network daemon.

    The UI may request stop from another thread. Opening/closing SQLite and all
    capture/delivery operations stay on the single journal executor thread.
    """
    def __init__(self,root):
        self.root=Path(root)
        self.capture=None
        self.reader=None
        self.stopping=Event()
        self.update_stopping=Event()
        self.telemetry=None

    def start(self,reader,token,*,handoff_confirmed=False,resume_pending=False,share_telemetry=False,
              connection_factory=http.client.HTTPSConnection,verified_transport=None):
        # An automatic restore transfers a freshly verified, fixed-origin
        # transport from the read-only probe. It performs no second network
        # handshake on the journal executor. Explicit starts keep the old path.
        transport=verified_transport
        capture=None
        try:
            if not LIVE_RELEASE_ENABLED or self.stopping.is_set() or self.update_stopping.is_set():
                raise PermissionError("Reporting release gate is closed")
            if self.capture is not None:
                raise ValueError("Reporting already started")
            if handoff_confirmed is not True:
                raise PermissionError("Explicit handoff required")
            snapshot=reader.poll()
            if not reader.reporting_evidence(snapshot):
                raise PermissionError("Live galaxy not verified")
            commander=(snapshot.get("observation") or {}).get("commander")
            if transport is None:
                transport=WebsiteTransport(token,commander,handoff_confirmed=True,
                                           connection_factory=connection_factory)
            elif (not isinstance(transport,WebsiteTransport) or not transport.fresh_for(token,commander)):
                raise PermissionError("Fresh website identity required")
            capture=LiveDeliveryCapture(self.root,transport=transport,resume_pending=resume_pending)
            if self.stopping.is_set() or self.update_stopping.is_set():
                raise PermissionError("Reporting stopping")
            # Re-read after verification so the capture boundary is current.
            snapshot=reader.poll()
            if not reader.reporting_evidence(snapshot):
                raise PermissionError("Live galaxy not verified")
            commander=(snapshot.get("observation") or {}).get("commander")
            if not transport.fresh_for(token,commander):
                raise PermissionError("Fresh website identity required")
            capture.arm(reader,snapshot)
        except BaseException:
            if capture is not None:
                capture.close()
            elif isinstance(transport,WebsiteTransport):
                transport.close()
            raise
        self.capture,self.reader=capture,reader
        if share_telemetry is True and transport.admin and not capture.send_blocked:
            from ship_link import TelemetryPublisher
            self.telemetry=TelemetryPublisher(transport)
        return self.summary()

    def set_ship_telemetry(self,enabled):
        """Change owner-only sharing without stopping capture or opening a
        second reporting writer. Called only on the existing journal executor."""
        if type(enabled) is not bool or self.capture is None or self.stopping.is_set() or self.update_stopping.is_set():
            raise PermissionError("Reporting owner unavailable")
        if enabled:
            if (not self.capture.active or self.capture.send_blocked
                    or not self.capture._delivery_allowed() or not self.capture.transport.admin):
                raise PermissionError("Qualified owner reporting required")
            if self.telemetry is None:
                from ship_link import TelemetryPublisher
                self.telemetry=TelemetryPublisher(self.capture.transport)
        elif self.telemetry is not None:
            self.telemetry.close()
            self.telemetry=None
        return self.summary()

    def before_poll(self,reader):
        if self.capture is not None and (self.stopping.is_set() or reader is not self.reader):
            self.close()

    def after_poll(self,reader,snapshot):
        if self.capture is None:
            return
        if self.stopping.is_set() or reader is not self.reader:
            self.close()
            return
        self.capture.finish_delivery()
        if snapshot.get("status")!="observed":
            self.capture.halt("journal_verification_lost")
            return
        if snapshot.get("unread") is not False:
            return
        if self.capture.reason=="session_ended":
            # A clean shutdown ends capture, but already qualified reports can
            # drain while the owning process is still running.
            if not self.update_stopping.is_set():self.capture.tick_delivery(background=True)
            return
        if self.capture.active and (self.capture.session_pending or self.capture.session_waiting_location):
            return
        if not reader.reporting_evidence(snapshot,require_recent=False):
            self.capture.halt("journal_verification_lost")
            return
        # A queued update stop owns the next executor task. Don't start
        # another send, but retain the final journal/capture verification.
        if self.update_stopping.is_set():return
        self.capture.tick_delivery(background=True)
        if self.telemetry is not None and self.capture.active and not self.capture.send_blocked:
            self.telemetry.tick(snapshot)

    def begin_update_stop(self):
        # Block new route/mining/telemetry authority immediately without
        # closing the journal-owned capture before its final poll settles.
        self.update_stopping.set()
        if self.capture is not None:self.capture.delivery_stop.set()
        if self.telemetry is not None:self.telemetry.stop.set()

    def request_stop(self):
        self.stopping.set()
        if self.capture is not None:self.capture.delivery_stop.set()
        if self.telemetry is not None:
            self.telemetry.stop.set()

    def close(self):
        if self.telemetry is not None:
            self.telemetry.close()
            self.telemetry=None
        if self.capture is not None:
            capture,self.capture=self.capture,None
            reader,self.reader=self.reader,None
            try:
                capture.close()
            finally:
                if reader is not None and reader.report_capture is capture:
                    reader.report_capture=None

    def mining_authority(self):
        capture=self.capture
        if (self.stopping.is_set() or self.update_stopping.is_set() or capture is None or not capture.active
                or capture.send_blocked or not capture._delivery_allowed()):
            return None
        from hashlib import sha256
        return sha256(capture.transport._token.encode("ascii")).hexdigest()

    def route_authority(self):
        # Private desktop-to-bridge context, never included in an HTTP response.
        capture=self.capture
        if (self.stopping.is_set() or self.update_stopping.is_set() or capture is None or not capture.active or capture.send_blocked
                or not capture._delivery_allowed() or not capture.transport.admin or self.telemetry is None
                or self.telemetry.stop.is_set()):
            return None
        from hashlib import sha256
        return {"credential":sha256(capture.transport._token.encode("ascii")).hexdigest(),
                "telemetry":self.telemetry.confirmed}

    def _market_message(self,result):
        capture=self.capture
        preview=getattr(self.reader,"snapshot_preview",None)
        if preview is None:
            return "Direct market: website reporting not active"
        status=preview.market_status
        state=status.get("state")
        if state=="waiting":
            return "Direct market: waiting for a new Market event"
        station=status.get("station") or "unknown station"
        when=status.get("observedAt") or ""
        suffix=" · "+when if when else ""
        prefix="Direct market · "+station
        if state!="captured":
            reason={"waiting_sidecar":"waiting for matching Market.json","dock_unverified":"dock identity unverified",
                "scope_unverified":"system identity unverified","sidecar_not_captured":"market sidecar not captured before departure",
                "invalid_commodity_list":"market commodity list invalid","invalid_commodity_row":"market commodity row invalid"}.get(state,"capture unavailable")
            return (prefix+" · "+reason+suffix)[:180]
        receipt=capture.market_receipt(preview.sources.get("market")) if capture else None
        if not receipt:
            reason="captured outside reporting boundary"
        else:
            reason={"pending":"queued","sending":"uploading","deferred":"retry scheduled","review":"upload needs review",
                "unavailable":"receipt unavailable"}.get(receipt["state"],receipt["state"])
            if receipt["state"]=="acknowledged":
                reason=("stored by website" if receipt["reason"]=="snapshot_stored" else
                        "website already holds same/newer snapshot" if receipt["reason"]=="snapshot_accepted_not_stored" else "website accepted")
            elif receipt["state"] in ("pending","deferred") and not result.get("marketReportingEnabled"):
                reason="queued; reporting paused"
        return (prefix+" · "+reason+suffix)[:180]

    def summary(self):
        result=self.capture.summary() if self.capture is not None else inspect_live_outbox(self.root)
        result["marketMessage"]=self._market_message(result)
        telemetry=self.telemetry
        capture=self.capture
        # Only a task still owned by the journal worker can explain a
        # sending receipt. An interrupted or failed-to-record attempt is
        # not a routine in-flight upload.
        result["deliveryInFlight"]=bool(capture is not None and
            getattr(capture,"delivery_future",None) is not None and
            getattr(capture,"delivery_claim",None) is not None)
        active=bool(telemetry is not None and capture is not None and capture.active
                    and not capture.send_blocked and capture._delivery_allowed()
                    and not self.stopping.is_set() and not self.update_stopping.is_set()
                    and not telemetry.stop.is_set())
        result["shipTelemetry"]={"enabled":telemetry is not None,"active":active,
            "status":telemetry.status if telemetry is not None else "disabled",
            "waitingReason":getattr(telemetry,"waiting_reason",None),
            "vehicleContext":getattr(telemetry,"vehicle_context",None),
            "resumePending":getattr(telemetry,"resume_pending",False) is True,
            "lastStoredAt":getattr(telemetry,"last_stored_at",None)}
        return result
