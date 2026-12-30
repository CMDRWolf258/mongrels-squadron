"""Real SQLite and exact old reporting projection parity; no real game/HTTPS."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from threading import Event
import sqlite3
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
import live_reporting as report
from report_cutover import CutoverCapture
from operations_view import project


def original_summary(cap):
    # The exact previous DeliveryCapture.summary and LiveDeliveryCapture.summary
    # queries and field construction. Delivery and capture never use this oracle.
    result=CutoverCapture.summary(cap)
    states={}
    if cap.connection is not None and cap.run is not None:
        predicate,params=cap._claim_scope()
        states=dict(cap.connection.execute("SELECT r.state,COUNT(*) FROM reports p JOIN receipts r ON p.id=r.report_id WHERE ("+predicate+") GROUP BY r.state",params))
        result["newReports"]=cap.connection.execute("SELECT COUNT(*) FROM reports p WHERE ("+predicate+")",params).fetchone()[0]
    result.update(deliveryMode="offline_fixture_only",deliveryPaused=cap.send_blocked,
                  receipts=states,awaitingReceipt=result["newReports"]-sum(states.values()))
    result.update(deliveryMode="live_release_gated",
                  reportingEnabled=cap._delivery_allowed() and not cap.send_blocked,
                  marketReportingEnabled=cap._delivery_allowed() and (not cap.send_blocked or cap.market_only) and not cap.delivery_stop.is_set(),
                  uploadEligible=cap._delivery_allowed() and not cap.send_blocked,
                  websiteOwnershipVerified=False)
    if cap.connection is not None:
        result["outboxStates"]=report.outbox_counts(cap.connection)
    return result


def report_row(db,ident,run,hash_="fixture-hash"):
    db.execute("INSERT INTO reports VALUES(?,?,?,?,?,?,?,?)",
               (ident,run,"activity","fixture",1,"fixture-source",hash_,"{}"))


def receipt(db,ident,run,state):
    db.execute("""INSERT INTO receipts VALUES(?,?,1,?,0,'fixture')
                ON CONFLICT(report_id) DO UPDATE SET state=excluded.state""",
               (ident,run,state))


def old_run(db,run,scope,owner):
    db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?)",
               (run,scope,"","",0,"",0,"closed"))
    db.execute("INSERT INTO report_owners VALUES(?,?)",(run,owner))


with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.fixture.log"
    path.write_text("synthetic fixture",encoding="utf-8")
    st=path.stat()
    reader=SimpleNamespace(activity=SimpleNamespace(gap=False),path=path,
                           partial_line=False,discarding=False,directory=root,
                           identity=(st.st_dev,st.st_ino),offset=st.st_size)
    snap={"status":"observed","unread":False,
          "observation":{"commander":"Fixture","game_version":"4.0",
                         "timestamp":"2026-01-01T00:00:00Z"}}
    # Do not invoke WebsiteTransport.__init__: only its inert identity fields
    # and status gate are used. Any actual transport call is a test failure.
    transport=object.__new__(report.WebsiteTransport)
    transport.owner_key="fixture-owner"
    transport.commander="Fixture"
    transport.closed=False
    transport._token=None
    cap=report.LiveDeliveryCapture(root/"prefs",lambda:datetime(2026,1,1,0,0,1,tzinfo=timezone.utc),
                                   transport=transport)
    ext=None
    with patch.object(report,"LIVE_RELEASE_ENABLED",True), \
         patch.object(report.WebsiteTransport,"__call__",side_effect=AssertionError("no network")), \
         patch.object(report.WebsiteTransport,"ship_snapshot",side_effect=AssertionError("no telemetry")):
        try:
            cap.arm(reader,snap)
            db=cap.connection
            # Exercise the actual default rollback-journal connection too:
            # an external commit is visible and an exclusive lock cannot
            # masquerade as a healthy cached summary.
            assert db.execute("PRAGMA journal_mode").fetchone()[0]=="delete"
            db.execute("PRAGMA busy_timeout=50")
            ext=sqlite3.connect(cap.root/"capture-v1.sqlite3",timeout=.1,isolation_level=None)
            assert cap.summary()["outboxStates"]=={}
            report_row(ext,"default-mode",cap.run)
            assert cap.summary()["outboxStates"]=={"pending":1}
            ext.execute("DELETE FROM reports WHERE id='default-mode'")
            assert cap.summary()["outboxStates"]=={}
            ext.execute("BEGIN EXCLUSIVE")
            try:
                try:
                    cap.summary()
                    raise AssertionError("locked database reused cached counts")
                except sqlite3.Error:
                    assert cap._summary_cache is None
            finally:
                ext.execute("ROLLBACK")
            assert cap.summary()["outboxStates"]=={}
            ext.close()
            ext=None
            db.execute("PRAGMA busy_timeout=2000")
            # WAL permits a deterministic concurrent external commit between
            # separate read statements in the race tests. Production mode is
            # untouched; the existing cutover suite exercises default mode.
            assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0]=="wal"
            ext=sqlite3.connect(cap.root/"capture-v1.sqlite3",timeout=.1,isolation_level=None)
            statements=[]
            db.set_trace_callback(statements.append)
            clock=[100.]

            def check(aggregates=None):
                statements.clear()
                actual=cap.summary()
                calls=sum("COUNT(*)" in q.upper() for q in statements)
                if aggregates is not None:
                    assert calls==aggregates,(aggregates,calls,statements)
                assert actual==original_summary(cap),(actual,original_summary(cap))
                return actual

            with patch.object(report.time,"monotonic",side_effect=lambda:clock[0]):
                # Cold miss, unchanged hit budget, nested objects detached.
                assert check(3)["outboxStates"]=={}
                for _ in range(20):
                    check(0)
                changed=check(0)
                changed["receipts"]["bad"]=99
                changed["outboxStates"]["pending"]=99
                assert check(0)["outboxStates"]=={}
                assert check(0)["receipts"]=={}

                # Dynamic gate, paused, reason and session flags always live,
                # even when the underlying database has not changed.
                assert check(0)["reportingEnabled"]
                cap.send_blocked=True
                assert not check(0)["uploadEligible"] and check(0)["deliveryPaused"]
                cap.send_blocked=False
                cap.session_pending=True
                assert not check(0)["reportingEnabled"]
                cap.session_pending=False
                cap.session_waiting_location=True
                assert not check(0)["reportingEnabled"]
                cap.session_waiting_location=False
                cap.reason="fixture-reason"
                assert check(0)["status"]=="fixture-reason"
                cap.reason="capturing"
                assert check(0)["reportingEnabled"]
                worker=report.ReportingWorker(root/"prefs")
                worker.capture=cap
                worker.telemetry=SimpleNamespace(stop=Event(),status="stored",
                    waiting_reason=None,vehicle_context=None,resume_pending=False,
                    last_stored_at="fixture-time")
                assert worker.summary()["shipTelemetry"]["status"]=="stored"
                worker.telemetry.status="waiting_for_current_ship"
                worker.telemetry.vehicle_context="Rhino"
                worker.telemetry.resume_pending=True
                view=worker.summary()
                assert view["shipTelemetry"]["status"]=="waiting_for_current_ship"
                assert view["shipTelemetry"]["vehicleContext"]=="Rhino"
                assert view["shipTelemetry"]["resumePending"] is True
                assert check(0)["outboxStates"]=={}

                def dashboard(summary):
                    return project({"status":"observed","unread":False,"hudCompatibilityReady":True,
                                    "reportingRuntime":summary},None,age=1,reporting_capable=True)

                # Own DML including cursor-only writes invalidates conservatively.
                report_row(db,"local",cap.run)
                pending=check(3)
                assert pending["outboxStates"]=={"pending":1}
                assert dashboard(pending)["pending"]=="1"
                assert check(0)["awaitingReceipt"]==1
                for state in ("sending","deferred","acknowledged","review"):
                    receipt(db,"local",cap.run,state)
                    assert check(3)["outboxStates"]=={state:1}
                    assert check(0)["receipts"]=={state:1}
                db.execute("UPDATE runs SET cursor_offset=cursor_offset+1 WHERE id=?",(cap.run,))
                check(3)

                # Earlier runs, owner/scope changes, exact hash resolution.
                original_run=cap.run
                scope=cap.scope
                old_run(db,"same-owner",scope,transport.owner_key)
                old_run(db,"other-owner",scope,"other")
                old_run(db,"other-scope","different",transport.owner_key)
                for name in ("same-owner","other-owner","other-scope"):
                    report_row(db,name,name)
                # A mismatched receipt run must preserve the original join
                # semantics, not silently normalize an inconsistent store.
                receipt(db,"same-owner","other-owner","review")
                assert check(3)["newReports"]==1
                cap.resume_pending=True
                assert check(3)["newReports"]==2
                assert check(0)["outboxStates"]=={"pending":3,"review":1}
                transport.owner_key="other"
                assert check(3)["newReports"]==1
                transport.owner_key="fixture-owner"
                assert check(3)["newReports"]==2
                cap.scope="different"
                assert check(3)["newReports"]==1
                cap.scope=scope
                assert check(3)["newReports"]==2
                cap.run="same-owner"
                check(3)  # run identity invalidates even if predicate is unchanged
                cap.run=original_run
                check(3)
                cap.resume_pending=False
                assert check(3)["newReports"]==1
                cap.resume_pending=True
                check(3)

                # External transaction is not visible until committed; exact
                # payload-hash resolution then invalidates immediately.
                ext.execute("BEGIN")
                ext.execute("INSERT INTO resolutions VALUES(?,?,'operator_abandoned','fixture')",
                            ("local","wrong-hash"))
                assert check(0)["outboxStates"]["review"]==1
                ext.execute("COMMIT")
                assert check(3)["outboxStates"]["review"]==1
                ext.execute("UPDATE resolutions SET payload_hash='fixture-hash' WHERE report_id='local'")
                resolved=check(3)
                assert resolved["outboxStates"]["operator_abandoned"]==1 and resolved["newReports"]==1
                assert dashboard(resolved)["review"]=="0"

                # Exact local txn snapshot, no reusable cache after rollback,
                # even when SQLite total_changes does not change on rollback.
                db.execute("BEGIN")
                report_row(db,"rolled-back",cap.run)
                assert check(3)["outboxStates"]["pending"]==4
                assert cap._summary_cache is None
                changes=db.total_changes
                db.execute("ROLLBACK")
                assert db.total_changes==changes
                assert check(3)["outboxStates"]["pending"]==3
                db.execute("SAVEPOINT local_change")
                report_row(db,"committed",cap.run)
                assert check(3)["outboxStates"]["pending"]==4
                assert cap._summary_cache is None
                db.execute("RELEASE local_change")
                assert check(3)["outboxStates"]["pending"]==4

                # Local DDL need not change total_changes; schema identity does.
                changes=db.total_changes
                db.execute("CREATE INDEX fixture_index ON reports(run)")
                assert db.total_changes==changes
                check(3)
                check(0)
                db.execute("DROP INDEX fixture_index")
                check(3)

                # Periodic full read is only a backstop. Every hit checked its
                # SQLite revision, and backwards clock cannot prolong caching.
                clock[0]+=report.SUMMARY_RECHECK_SECONDS-.01
                check(0)
                clock[0]+=.02
                check(3)
                clock[0]-=1
                check(3)

                # A commit between two display queries gets a bounded direct
                # retry; the returned summary includes that new committed row.
                clock[0]+=report.SUMMARY_RECHECK_SECONDS+1
                raced=[]
                def race(q):
                    statements.append(q)
                    if "SELECT COUNT(*) FROM reports p WHERE" in q and not raced:
                        raced.append(True)
                        report_row(ext,"race",cap.run)
                db.set_trace_callback(race)
                actual=check(6)
                assert raced and actual["outboxStates"]["pending"]==5
                db.set_trace_callback(statements.append)
                check(0)

                # If a writer keeps racing both reads, never retain the
                # unsettled result. Next stable call must re-read exactly.
                clock[0]+=report.SUMMARY_RECHECK_SECONDS+1
                races=[]
                def repeatedly_race(q):
                    statements.append(q)
                    if "SELECT COUNT(*) FROM reports p WHERE" in q and len(races)<2:
                        ident="race-"+str(len(races))
                        races.append(ident)
                        report_row(ext,ident,cap.run)
                db.set_trace_callback(repeatedly_race)
                statements.clear()
                cap.summary()
                assert len(races)==2 and cap._summary_cache is None
                assert sum("COUNT(*)" in q.upper() for q in statements)==6
                db.set_trace_callback(statements.append)
                assert check(3)["outboxStates"]["pending"]==7
                check(0)

                # Failed metadata read must fall back to live counts, never
                # reuse a healthy empty badge. Normal aggregate errors still
                # propagate and clear cache instead of being swallowed.
                db.set_authorizer(lambda op,*args: sqlite3.SQLITE_DENY if op==sqlite3.SQLITE_PRAGMA else sqlite3.SQLITE_OK)
                check(3)
                check(3)
                assert cap._summary_cache is None
                db.set_authorizer(None)
                check(3)
                clock[0]+=report.SUMMARY_RECHECK_SECONDS+1
                db.set_authorizer(lambda op,table,*args: sqlite3.SQLITE_DENY if op==sqlite3.SQLITE_READ and table=="reports" else sqlite3.SQLITE_OK)
                try:
                    cap.summary()
                    raise AssertionError("aggregate read failure hidden")
                except sqlite3.Error:
                    assert cap._summary_cache is None
                db.set_authorizer(None)
                check(3)

                # A different SQLite connection may have equal version
                # integers. Identity is part of the cache key.
                replacement=sqlite3.connect(cap.root/"capture-v1.sqlite3",timeout=.1,isolation_level=None)
                cap.connection=replacement
                replacement.set_trace_callback(statements.append)
                db.close()
                assert check(3)["outboxStates"]["pending"]==7
                assert cap._summary_cache[0] is replacement
                check(0)
                replacement.close()
                try:
                    cap.summary()
                    raise AssertionError("closed database reused cached counts")
                except sqlite3.Error:
                    assert cap._summary_cache is None
                cap.connection=sqlite3.connect(cap.root/"capture-v1.sqlite3",timeout=.1,isolation_level=None)
                cap.connection.set_trace_callback(statements.append)
                check(3)
        finally:
            if ext is not None:
                ext.close()
            cap.close()
        assert cap._summary_cache is None
        assert cap.summary()==original_summary(cap) and "outboxStates" not in cap.summary()

print("Scout reporting display-summary parity, zero aggregate reads on hits, receipt/scope changes, external commits, transactional rollback, schema/clock, race retry, failure and reconnect passed")
