"""Controlled delivery foundation, disabled for all development builds.

No historical rehearsal or qualification report import. Actual activation
requires release qualification and a separate explicit operator handoff.
"""
from datetime import timezone
from pathlib import Path
import http.client
import json
import ssl
import sqlite3

from lifecycle import InstanceLock
from report_cutover import CutoverCapture
from report_rehearsal import digest
from report_delivery import prepare,classify,Decision,MAX_REPLY,MAX_ATTEMPTS,LIMITS
from website_identity import HOST,PATH,MAX_RESPONSE,_get,identity_record,valid_token

# Deliberate source-level release gate. No CLI flag, setting or env override.
LIVE_RELEASE_ENABLED=False
ENDPOINTS={"activity":"/api/operations/scout-activity",
           "snapshot":"/api/operations/scout-ingest"}
MIN_SEND_INTERVAL=35


class WebsiteTransport:
    """Fixed-origin transport. No redirects, proxies, fallback or token logging."""
    def __init__(self,token,commander,*,handoff_confirmed=False,connection_factory=http.client.HTTPSConnection):
        if not LIVE_RELEASE_ENABLED:
            raise PermissionError("Production reporting release gate is closed")
        if handoff_confirmed is not True or not valid_token(token):
            raise PermissionError("Explicit qualified handoff required")
        status,data=_get(token,PATH,MAX_RESPONSE,connection_factory=connection_factory)
        record=identity_record(data)
        if not record or not commander or record[1].casefold()!=commander.casefold():
            raise PermissionError("Website identity does not match")
        self._token=token
        self._factory=connection_factory
        self.commander=record[1]
        self.closed=False

    def __call__(self,route,body):
        if self.closed or not LIVE_RELEASE_ENABLED:
            raise PermissionError("Reporting disabled")
        if route not in ENDPOINTS or not isinstance(body,bytes) or not 0<len(body)<=LIMITS[route]:
            raise ValueError("Invalid delivery request")
        connection=self._factory(HOST,443,timeout=8,context=ssl.create_default_context())
        try:
            connection.request("POST",ENDPOINTS[route],body=body,headers={
                "Authorization":"Bearer "+self._token,"Accept":"application/json",
                "Content-Type":"application/json","Cache-Control":"no-store","Connection":"close"})
            response=connection.getresponse()
            if response.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
                return response.status,b""
            return response.status,response.read(MAX_REPLY+1)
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

    def arm(self,reader,snapshot):
        if self.transport is None:
            raise ValueError("Explicit fixture transport required")
        if isinstance(self.transport,WebsiteTransport):
            raise PermissionError("Live delivery store is not released")
        super().arm(reader,snapshot)
        try:
            db=self.connection
            db.execute("""CREATE TABLE IF NOT EXISTS receipts (
                report_id TEXT PRIMARY KEY,run TEXT NOT NULL,attempt INTEGER NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('sending','deferred','acknowledged','review')),
                next_attempt INTEGER NOT NULL DEFAULT 0,reason TEXT NOT NULL)""")
            db.execute("UPDATE receipts SET state='review',reason='interrupted_attempt' WHERE state='sending'")
        except BaseException:
            self.close()
            raise

    def _claim(self,now):
        db=self.connection
        db.execute("BEGIN IMMEDIATE")
        try:
            # Preserve ordering; a deferred earlier report blocks later ones.
            row=db.execute("""SELECT p.id,p.kind,p.payload,p.payload_hash,
                COALESCE(r.attempt,0),COALESCE(r.next_attempt,0)
                FROM reports p LEFT JOIN receipts r ON r.report_id=p.id
                WHERE p.run=? AND (r.report_id IS NULL OR r.state='deferred')
                ORDER BY p.rowid LIMIT 1""",(self.run,)).fetchone()
            if row is None or row[5]>now:
                db.execute("COMMIT")
                return None
            key,kind,raw,ph,attempt,_=row
            payload=json.loads(raw)
            if digest(payload)!=ph or attempt>=MAX_ATTEMPTS:
                db.execute("""INSERT INTO receipts VALUES(?,?,?,'review',0,'stored_report_unverified')
                    ON CONFLICT(report_id) DO UPDATE SET state='review',reason='stored_report_unverified'""",
                    (key,self.run,attempt))
                db.execute("COMMIT")
                self.send_blocked=True
                return None
            db.execute("""INSERT INTO receipts VALUES(?,?,?,'sending',0,'')
                ON CONFLICT(report_id) DO UPDATE SET attempt=excluded.attempt,state='sending',next_attempt=0,reason=''
                WHERE receipts.run=excluded.run""",(key,self.run,attempt+1))
            db.execute("COMMIT")
            return key,kind,payload,attempt+1
        except BaseException:
            db.execute("ROLLBACK")
            raise

    def tick_delivery(self):
        if not self.active or self.send_blocked or self.connection is None:
            return "disabled"
        now=int(self.clock().astimezone(timezone.utc).timestamp())
        if self.last_send is not None and now-self.last_send<MIN_SEND_INTERVAL:
            return "paced"
        try:
            claim=self._claim(now)
        except (ValueError,TypeError,sqlite3.Error,RecursionError):
            self.send_blocked=True
            return "review"
        if claim is None:
            return "review" if self.send_blocked else "idle"
        key,kind,payload,attempt=claim
        self.last_send=now
        try:
            route,body=prepare(kind,payload)
            status,raw=self.transport(route,body)
            decision=classify(kind,payload,status,raw,attempt)
        except Exception:
            decision=Decision("review","transport_outcome_unknown")
        state={"simulated":"acknowledged","deferred":"deferred","review":"review"}[decision.outcome]
        deadline=now+decision.retry_after if state=="deferred" else 0
        try:
            changed=self.connection.execute("""UPDATE receipts SET state=?,next_attempt=?,reason=?
                WHERE report_id=? AND run=? AND attempt=? AND state='sending'""",
                (state,deadline,decision.reason,key,self.run,attempt)).rowcount
            if changed!=1 or state=="review":
                self.send_blocked=True
                return "review"
        except sqlite3.Error:
            self.send_blocked=True
            return "review"
        return state

    def summary(self):
        result=super().summary()
        states={}
        if self.connection is not None and self.run is not None:
            states=dict(self.connection.execute("SELECT state,COUNT(*) FROM receipts WHERE run=? GROUP BY state",(self.run,)))
        result.update(deliveryMode="offline_fixture_only",deliveryPaused=self.send_blocked,
                      receipts=states,awaitingReceipt=result["newReports"]-sum(states.values()))
        return result

    def close(self):
        try:
            super().close()
        finally:
            self.transport=None
