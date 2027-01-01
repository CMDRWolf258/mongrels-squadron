"""Explicit post-boundary journal capture and no historical reimport."""
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from journal_reader import JournalReader
from report_cutover import CutoverCapture

class Shadow:
    def reset(self,*args): pass
    def observe(self,*args): pass
    def snapshot(self): return {}

with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    def event(kind,second=0,**fields):
        return {"event":kind,"timestamp":f"2026-12-13T10:00:{second:02d}Z",**fields}
    def append(path,*entries):
        with path.open("ab") as stream:
            for entry in entries:
                stream.write((json.dumps(entry)+"\n").encode())
    append(path,event("Fileheader",part=1,gameversion="4.0"),event("LoadGame",Commander="Pilot"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42),
        event("RedeemVoucher",Type="bounty",Amount=100,Faction="Mongrels"))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    snap=reader.poll()
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    cap=CutoverCapture(root/"prefs",lambda:clock[0])
    cap.arm(reader,snap)
    assert cap.summary()["newReports"]==0
    second=CutoverCapture(root/"prefs",lambda:clock[0])
    try:
        second.arm(reader,snap)
        raise AssertionError("Concurrent local capture permitted")
    except ValueError:
        pass
    clock[0]=datetime(2026,12,13,10,0,10,tzinfo=timezone.utc)
    sale=event("RedeemVoucher",6,Type="bounty",Amount=100,Faction="Mongrels")
    append(path,event("RedeemVoucher",5,Type="bounty",Amount=100,Faction="Mongrels"),sale,sale)
    reader.poll()
    assert cap.summary()["newReports"]==2
    reader.poll()
    assert cap.summary()["newReports"]==2
    # Delayed sidecar belongs to the newly appended journal reference.
    market=event("Market",7,StarSystem="Diaba",StationName="Port",StationType="Coriolis",MarketID=42)
    append(path,market)
    reader.poll()
    (root/"Market.json").write_text(json.dumps({**market,"Items":[{"Name":"gold","MeanPrice":10,"BuyPrice":5,
        "SellPrice":15,"Stock":100,"Demand":50}]}),encoding="utf-8")
    reader.poll()
    assert cap.summary()["newReports"]==3
    reader.poll()
    assert cap.summary()["newReports"]==3
    # Verified same-session adjacent part is supported; reset is not.
    path2=root/"Journal.2026-12-13T100000.02.log"
    append(path2,event("Fileheader",8,part=2,gameversion="4.0"),event("RedeemVoucher",8,Type="bounty",Amount=100,Faction="Mongrels"))
    reader.poll()
    assert cap.active and cap.summary()["newReports"]==4
    append(path2,event("Shutdown",9))
    reader.poll()
    assert not cap.active and cap.reason=="session_ended"
    assert not cap.summary()["uploadEligible"]
    cap.close()
print("Explicit post-boundary capture, local exclusivity, sidecar, adjacent rotation and shutdown fixtures passed")


# Complete fresh-capture-to-receipt path uses an explicitly injected fixture.
from live_reporting import DeliveryCapture,WebsiteTransport
from unittest.mock import Mock
factory=Mock()
try:
    WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
    raise AssertionError("Development release gate opened")
except PermissionError:
    pass
factory.assert_not_called()
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),event("LoadGame",Commander="Pilot"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42),
        event("RedeemVoucher",Type="bounty",Amount=100,Faction="Mongrels"))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    snap=reader.poll()
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    calls=[]
    def fixture(route,body):
        calls.append((route,json.loads(body)))
        if len(calls)==1:
            return 429,b'{"ok":false,"error":"scout_rate_limit_reached","retryAfterSeconds":30}'
        if len(calls)==2:
            return 200,b'{"ok":true,"accepted":true,"received":1,"normalized":1,"excluded":0,"rejected":0}'
        raise TimeoutError()
    cap=DeliveryCapture(root/"prefs",lambda:clock[0],transport=fixture)
    cap.arm(reader,snap)
    assert cap.tick_delivery()=="idle" and not calls
    clock[0]=datetime(2026,12,13,10,0,10,tzinfo=timezone.utc)
    append(path,event("RedeemVoucher",6,Type="bounty",Amount=200,Faction="Mongrels"),
        event("RedeemVoucher",7,Type="bounty",Amount=300,Faction="Mongrels"))
    reader.poll()
    assert cap.tick_delivery()=="deferred"
    assert cap.tick_delivery()=="paced"
    clock[0]=datetime(2026,12,13,10,0,45,tzinfo=timezone.utc)
    assert cap.tick_delivery()=="acknowledged"
    assert calls[0]==calls[1] and calls[0][1]["events"][0]["amount"]==200
    clock[0]=datetime(2026,12,13,10,1,20,tzinfo=timezone.utc)
    assert cap.tick_delivery()=="review"
    assert cap.tick_delivery()=="disabled"
    assert cap.summary()["receipts"]=={"acknowledged":1,"review":1}
    assert cap.summary()["uploadEligible"] is False
    cap.close()
    # A fresh run cannot claim old reports, even if review remains unresolved.
    reader=JournalReader(root,shadow_surveyor=Shadow())
    cap=DeliveryCapture(root/"prefs",lambda:clock[0],transport=fixture)
    cap.arm(reader,reader.poll())
    assert cap.tick_delivery()=="idle" and len(calls)==3
    cap.close()
print("Disabled release gate and fresh capture-to-delivery fixture passed")


# The production store is separately gated and never imports fixture rows.
# Exercise its lifecycle with mocked HTTPS, not the real website.
from live_reporting import LiveDeliveryCapture,inspect_live_outbox
from unittest.mock import patch
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    prefs=root/"prefs"
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),event("LoadGame",Commander="Pilot"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    snap=reader.poll()
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    live=LiveDeliveryCapture(prefs,lambda:clock[0])
    try:
        live.arm(reader,snap)
        raise AssertionError("Live release gate opened")
    except PermissionError:
        pass
    assert inspect_live_outbox(prefs)["status"]=="not_created"
    live.close()
    factory=Mock()
    connection=factory.return_value
    connection.connect.side_effect=[TimeoutError(),None,None,None]
    response=connection.getresponse.return_value
    response.status=200
    response.getheader.return_value="application/json"
    response.read.return_value=b'{"ok":true,"accepted":true,"received":1,"normalized":1,"excluded":0,"rejected":0}'
    # Test-only release gate override. No real connections possible.
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"test-owner","commander":"Pilot"})):
        def transport():
            return WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
        live=LiveDeliveryCapture(prefs,lambda:clock[0],transport=transport())
        live.arm(reader,snap)
        assert live.summary()["newReports"]==0
        assert live.summary()["websiteOwnershipVerified"] is False
        clock[0]=datetime(2026,12,13,10,0,10,tzinfo=timezone.utc)
        append(path,event("RedeemVoucher",6,Type="bounty",Amount=200,Faction="Mongrels"),
            event("RedeemVoucher",7,Type="bounty",Amount=300,Faction="Mongrels"))
        reader.poll()
        reader.poll()
        assert live.summary()["outboxStates"]=={"pending":2}
        assert live.tick_delivery()=="deferred"
        connection.request.assert_not_called()
        assert live.summary()["outboxStates"]=={"deferred":1,"pending":1}
        assert live.tick_delivery()=="paced"
        clock[0]=datetime(2026,12,13,10,0,45,tzinfo=timezone.utc)
        assert live.tick_delivery()=="acknowledged"
        assert connection.request.call_count==1
        live.close()
        assert inspect_live_outbox(prefs)["states"]=={"acknowledged":1,"pending":1}
        reader=JournalReader(root,shadow_surveyor=Shadow())
        live=LiveDeliveryCapture(prefs,lambda:clock[0],transport=transport())
        try:
            live.arm(reader,reader.poll())
            raise AssertionError("Unresolved production outbox silently bypassed")
        except PermissionError:
            pass
        assert connection.request.call_count==1
        assert inspect_live_outbox(prefs)["status"]=="review_required"
        live.close()
        # A different website owner cannot drain the original owner's queue.
        with patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"other-owner","commander":"Pilot"})):
            wrong=LiveDeliveryCapture(prefs,lambda:clock[0],transport=transport(),resume_pending=True)
            try:
                wrong.arm(reader,reader.poll())
                raise AssertionError("Cross-owner recovery permitted")
            except PermissionError:
                pass
            finally:
                wrong.close()
        # Explicit same-owner resume may drain known-unsent reports only.
        live=LiveDeliveryCapture(prefs,lambda:clock[0],transport=transport(),resume_pending=True)
        live.arm(reader,reader.poll())
        assert live.summary()["outboxStates"]=={"acknowledged":1,"pending":1}
        assert live.tick_delivery()=="acknowledged"
        assert connection.request.call_count==2
        assert json.loads(connection.request.call_args.kwargs["body"])["events"][0]["amount"]==300
        live.close()
        assert inspect_live_outbox(prefs)["status"]=="clear"
        # Simulate a genuinely ambiguous send, then prove no automatic retry.
        from live_reporting import review_live_reports,reconcile_live_report
        live=LiveDeliveryCapture(prefs,lambda:clock[0],transport=transport())
        live.arm(reader,reader.poll())
        clock[0]=datetime(2026,12,13,10,1,10,tzinfo=timezone.utc)
        append(path,event("RedeemVoucher",50,Type="bounty",Amount=400,Faction="Mongrels"))
        reader.poll()
        connection.request.side_effect=TimeoutError()
        assert live.tick_delivery()=="review"
        connection.request.side_effect=None
        live.close()
        reviewer=transport()
        rows=review_live_reports(prefs,reviewer,root)
        assert len(rows)==1 and rows[0]["state"]=="review" and rows[0]["amount"]==400
        live=LiveDeliveryCapture(prefs,lambda:clock[0],transport=transport(),resume_pending=True)
        try:
            live.arm(reader,reader.poll())
            raise AssertionError("Ambiguous report automatically resumed")
        except PermissionError:
            pass
        finally:
            live.close()
        report=rows[0]
        # A read-only identity can inspect old reports even in a release
        # gated build. It does not carry a send method or credential.
        from live_reporting import ReviewIdentity
        from report_review_ui import review_operation
        store=Mock()
        store.return_value.load.return_value=("mscout_"+"x"*43,"loaded")
        before=connection.request.call_count
        with patch("live_reporting.LIVE_RELEASE_ENABLED",False):
            identity=ReviewIdentity("mscout_"+"x"*43,"Pilot")
            assert not hasattr(identity,"_token") and not callable(identity)
            assert review_live_reports(prefs,identity,root)==rows
            identity_check=Mock(return_value=identity)
            scope=(1,"Pilot",str(root))
            assert review_operation(prefs,scope,lambda:True,store_factory=store,identity_factory=identity_check)==rows
            try:
                review_operation(prefs,scope,lambda:False,(report,"operator_abandoned"),
                    store_factory=store,identity_factory=identity_check)
                raise AssertionError("Changed scope resolved a report")
            except PermissionError:
                pass
            assert review_live_reports(prefs,identity,root)==rows
            with patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"other-owner","commander":"Pilot"})):
                other=ReviewIdentity("mscout_"+"x"*43,"Pilot")
                assert review_live_reports(prefs,other,root)==[]
            assert connection.request.call_count==before
        try:
            reconcile_live_report(prefs,reviewer,root,report["id"],report["payloadHash"],"operator_abandoned")
            raise AssertionError("Unconfirmed reconciliation accepted")
        except ValueError:
            pass
        reconcile_live_report(prefs,reviewer,root,report["id"],report["payloadHash"],"operator_abandoned",confirmed=True)
        reviewer.close()
        assert inspect_live_outbox(prefs)["states"]=={"acknowledged":2,"operator_abandoned":1}
        assert inspect_live_outbox(prefs)["status"]=="clear"
        live=LiveDeliveryCapture(prefs,lambda:clock[0],transport=transport(),resume_pending=True)
        live.arm(reader,reader.poll())
        assert live.tick_delivery()=="idle" and connection.request.call_count==3
        live.close()
        # No production store exists for fixture-only captures.
        fixture=DeliveryCapture(root/"fixture-only",lambda:clock[0],transport=lambda *args: (200,b"{}"))
        fixture.arm(reader,reader.poll())
        fixture.close()
        assert inspect_live_outbox(root/"fixture-only")["status"]=="not_created"
print("Separate live outbox, pre-request retry and restart reconciliation guard passed")

# Extended transport outages must not exhaust the retry budget for a
# provably unsent report. The real HTTPS adapter is mocked at the socket
# boundary: no POST is attempted until the network actually recovers.
from datetime import timedelta
from report_delivery import MAX_ATTEMPTS
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),
        event("LoadGame",Commander="Pilot",GameMode="Solo"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    factory=Mock()
    conn=factory.return_value
    conn.connect.side_effect=TimeoutError("fixture offline")
    response=conn.getresponse.return_value
    response.getheader.return_value="application/json"
    response.status=200
    response.read.return_value=b'{"ok":true,"accepted":true,"received":1,"normalized":1,"excluded":0,"rejected":0}'
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"test-owner","commander":"Pilot"})):
        def reopen(resume):
            reader=JournalReader(root,shadow_surveyor=Shadow())
            transport=WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
            cap=LiveDeliveryCapture(root/"prefs",lambda:clock[0],transport=transport,resume_pending=resume)
            try:
                cap.arm(reader,reader.poll())
            except BaseException:
                cap.close()
                raise
            return cap,reader
        cap,reader=reopen(False)
        clock[0]+=timedelta(seconds=5)
        append(path,event("RedeemVoucher",6,Type="bounty",Amount=200,Faction="Mongrels"),
            event("RedeemVoucher",7,Type="bounty",Amount=300,Faction="Mongrels"))
        reader.poll()
        report=cap.connection.execute("SELECT id,run,payload_hash,payload FROM reports ORDER BY rowid LIMIT 1").fetchone()
        for attempt in range(1,MAX_ATTEMPTS+4):
            assert cap.tick_delivery()=="deferred",attempt
            conn.request.assert_not_called()
            count=conn.connect.call_count
            deadline=int(clock[0].timestamp())+min(300,35*2**(attempt-1))
            assert cap.connection.execute("SELECT attempt,state,next_attempt,reason FROM receipts WHERE report_id=?",(report[0],)).fetchone()==(
                attempt,"deferred",deadline,"connection_not_sent")
            assert cap.summary()["outboxStates"]=={"deferred":1,"pending":1}
            assert not cap.send_blocked
            if attempt==MAX_ATTEMPTS+1:
                cap.close()
                cap,reader=reopen(True)
                assert cap.summary()["outboxStates"]=={"deferred":1,"pending":1}
            clock[0]=datetime.fromtimestamp(deadline-1,tz=timezone.utc)
            assert cap.tick_delivery() in ("paced","idle")
            assert conn.connect.call_count==count
            clock[0]+=timedelta(seconds=1)
        # A verified server rate limit is also a pre-mutation deferral, even
        # after the old limit. Its exact deadline must survive restart.
        conn.connect.side_effect=None
        response.status=429
        response.read.return_value=b'{"ok":false,"error":"scout_rate_limit_reached","retryAfterSeconds":600}'
        assert cap.tick_delivery()=="deferred"
        deadline=int(clock[0].timestamp())+600
        assert cap.connection.execute("SELECT state,next_attempt,reason FROM receipts WHERE report_id=?",(report[0],)).fetchone()==("deferred",deadline,"rate_limited")
        first_request=conn.request.call_args
        cap.close()
        cap,reader=reopen(True)
        clock[0]=datetime.fromtimestamp(deadline-1,tz=timezone.utc)
        assert cap.tick_delivery()=="idle" and conn.request.call_count==1
        clock[0]+=timedelta(seconds=1)
        response.status=200
        response.read.return_value=b'{"ok":true,"accepted":true,"received":1,"normalized":1,"excluded":0,"rejected":0}'
        assert cap.tick_delivery()=="acknowledged" and conn.request.call_count==2
        assert conn.request.call_args==first_request
        assert cap.connection.execute("SELECT id,run,payload_hash,payload FROM reports WHERE id=?",(report[0],)).fetchone()==report
        clock[0]+=timedelta(seconds=35)
        assert cap.tick_delivery()=="acknowledged" and conn.request.call_count==3
        assert json.loads(conn.request.call_args.kwargs["body"])["events"][0]["amount"]==300
        cap.close()
        assert inspect_live_outbox(root/"prefs")["states"]=={"acknowledged":2}
        # Old versions permanently reviewed this exact pre-POST condition.
        # Model two preserved reports, one known not sent and one ambiguous.
        cap,reader=reopen(False)
        clock[0]+=timedelta(seconds=1)
        append(path,*[{"event":"RedeemVoucher","timestamp":clock[0].isoformat(),
                      "Type":"bounty","Amount":amount,"Faction":"Mongrels"} for amount in (400,500)])
        reader.poll()
        rows=cap.connection.execute("SELECT id,run,payload_hash FROM reports WHERE run=? ORDER BY rowid",(cap.run,)).fetchall()
        assert len(rows)==2
        cap.connection.executemany("INSERT INTO receipts VALUES(?,?,?,'review',0,?)",
            [(rows[0][0],rows[0][1],MAX_ATTEMPTS,"connection_retry_limit"),
             (rows[1][0],rows[1][1],1,"transport_outcome_unknown")])
        cap.close()
        for resume,owner in ((False,"test-owner"),(True,"other-owner"),(True,"test-owner")):
            with patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":owner,"commander":"Pilot"})):
                try:
                    reopen(resume)
                    raise AssertionError("Legacy review bypassed a required reconciliation")
                except PermissionError:
                    pass
        reviewer=WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
        pending=review_live_reports(root/"prefs",reviewer,root)
        assert {r["reason"] for r in pending}=={"connection_retry_limit","transport_outcome_unknown"}
        # Explicit abandonment is a fixture decision, not a replay or a
        # server acknowledgment. Only the provably-unsent row can be resumed.
        reconcile_live_report(root/"prefs",reviewer,root,rows[1][0],rows[1][2],"operator_abandoned",confirmed=True)
        reviewer.close()
        cap,reader=reopen(True)
        assert cap.connection.execute("SELECT attempt,state,reason FROM receipts WHERE report_id=?",(rows[0][0],)).fetchone()==(
            MAX_ATTEMPTS,"deferred","connection_not_sent")
        assert cap.tick_delivery()=="idle" and conn.request.call_count==3
        clock[0]+=timedelta(seconds=35)
        assert cap.tick_delivery()=="acknowledged" and conn.request.call_count==4
        assert json.loads(conn.request.call_args.kwargs["body"])["events"][0]["amount"]==400
        assert cap.summary()["outboxStates"]=={"acknowledged":3,"operator_abandoned":1}
        # After a long offline period, a TLS failure remains a security stop;
        # an exception once POST is attempted remains an ambiguous mutation.
        import ssl
        guard_factory=Mock()
        guard_conn=guard_factory.return_value
        guard_transport=WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=guard_factory)
        guard_conn.connect.side_effect=ssl.SSLError("fixture TLS refusal")
        decision=DeliveryCapture._send_claim(guard_transport,"activity",json.loads(report[3]),8)
        assert (decision.outcome,decision.reason)==("review","transport_security_unverified")
        guard_conn.request.assert_not_called()
        guard_conn.connect.side_effect=None
        guard_conn.request.side_effect=TimeoutError("fixture ambiguous POST")
        decision=DeliveryCapture._send_claim(guard_transport,"activity",json.loads(report[3]),8)
        assert (decision.outcome,decision.reason)==("review","transport_outcome_unknown")
        guard_conn.request.assert_called_once()
        guard_transport.close()
        cap.close()
print("Extended provably-unsent outage, exact rate-limit deadline, owner restart, legacy recovery and ordered delivery passed")


# Desktop worker cannot activate from the development reader even with a
# test-only release gate. A disabled runtime creates no database or network.
from live_reporting import ReportingWorker
from concurrent.futures import ThreadPoolExecutor
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),event("LoadGame",Commander="Pilot"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    worker=ReportingWorker(root/"prefs")
    factory=Mock()
    with ThreadPoolExecutor(max_workers=1) as executor:
        snap=executor.submit(reader.poll).result()
        executor.submit(worker.after_poll,reader,snap).result()
        with patch("live_reporting.LIVE_RELEASE_ENABLED",True):
            try:
                executor.submit(worker.start,reader,"mscout_"+"x"*43,
                    handoff_confirmed=True,connection_factory=factory).result()
                raise AssertionError("Unverified live galaxy allowed")
            except PermissionError:
                pass
        worker.request_stop()
        executor.submit(worker.close).result()
    factory.assert_not_called()
    assert worker.summary()["status"]=="not_created"
print("Owner-scoped pending recovery, ambiguity reconciliation and desktop worker gates passed")

# Fresh preflight transport is transferred to the real journal owner without
# a second HTTPS identity lookup. A stale or mismatched proof cannot arm.
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-25T100000.01.log"
    def now_event(kind,**fields):
        return {"event":kind,"timestamp":datetime.now(timezone.utc).isoformat(),**fields}
    append(path,now_event("Fileheader",part=1,gameversion="4.0.0.102"),
        now_event("LoadGame",Commander="Pilot",GameMode="Solo"),
        now_event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
                  StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    reader.poll()
    append(path,now_event("Cargo",Vessel="Ship",Count=0))
    assert reader.reporting_evidence(reader.poll())
    token="mscout_"+"x"*43
    factory=Mock()
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"test-owner","commander":"Pilot","access":"site_admin"})) as identity:
        for mode in ("stale","other_token","unconfirmed"):
            proof=WebsiteTransport(token,"Pilot",handoff_confirmed=True,connection_factory=factory)
            if mode=="stale":proof._verified_at-=31
            worker=ReportingWorker(root/"prefs")
            try:
                worker.start(reader,("mscout_"+"y"*43) if mode=="other_token" else token,
                             handoff_confirmed=mode!="unconfirmed",resume_pending=True,verified_transport=proof)
                raise AssertionError("Invalid preflight granted reporting authority")
            except PermissionError:
                assert proof.closed and worker.capture is None
            finally:worker.close()
        proof=WebsiteTransport(token,"Pilot",handoff_confirmed=True,connection_factory=factory)
        identity.reset_mock()
        worker=ReportingWorker(root/"prefs")
        try:
            result=worker.start(reader,token,handoff_confirmed=True,resume_pending=True,
                                share_telemetry=True,verified_transport=proof)
            assert result["reportingEnabled"] and worker.capture.transport is proof
            assert worker.telemetry is not None
            identity.assert_not_called()
            factory.assert_not_called()
            assert worker.capture.summary()["outboxStates"]=={}
        finally:worker.close()
        assert proof.closed
print("Fresh verified transport transfer, stale proof, mismatched token and release/handoff fences passed")



# Match Live/Legacy version handling without treating replay as current play.
from journal_reader import live_version
from datetime import timedelta
assert all(live_version(v) for v in ("4.0","4.0.0.102","4.2.1","5.0.0"))
assert not any(live_version(v) for v in ("3.8.0","4.0 beta","4.0.0-alpha","garbage","",None))
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    def recent(kind,**fields):
        return {"event":kind,"timestamp":datetime.now(timezone.utc).isoformat(),**fields}
    append(path,recent("Fileheader",part=1,gameversion="4.0.0.102"),
        recent("LoadGame",Commander="Pilot",GameMode="Solo"),
        recent("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,
               StationName="Port",StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    snap=reader.poll()
    assert not reader.reporting_evidence(snap)
    assert not reader.reporting_evidence(reader.poll())
    append(path,recent("Cargo",Vessel="Ship",Count=0))
    snap=reader.poll()
    assert reader.reporting_evidence(snap)
    assert snap["historicalOnly"] and not snap["liveGalaxyVerified"]
    later=datetime.now(timezone.utc)+timedelta(minutes=5)
    assert not reader.reporting_evidence(snap,now=later)
    assert reader.reporting_evidence(snap,now=later,require_recent=False)
    # Continue across an adjacent journal part, but never through shutdown.
    part2=root/"Journal.2026-12-13T100000.02.log"
    append(part2,recent("Fileheader",part=2,gameversion="4.0.0.102"))
    assert reader.reporting_evidence(reader.poll())
    append(part2,recent("Shutdown"))
    assert not reader.reporting_evidence(reader.poll())
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,recent("Fileheader",part=1,gameversion="3.8.0"),
        recent("LoadGame",Commander="Pilot",GameMode="Solo"),
        recent("Location",StarSystem="Diaba",SystemAddress=123))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    reader.poll()
    append(path,recent("Cargo",Vessel="Ship",Count=0))
    assert not reader.reporting_evidence(reader.poll())
print("Live release-version and post-catch-up journal evidence fixtures passed")


# A running Scout retains authority across an observed clean shutdown and a
# verified next session. Startup events never become reports before identity.
for new_commander,skip,split in (("Pilot",False,False),("Other",False,False),
        ("Pilot",True,False),("Pilot",False,True)):
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        path=root/"Journal.2026-12-13T100000.01.log"
        append(path,event("Fileheader",part=1,gameversion="4.0"),
            event("LoadGame",Commander="Pilot",GameMode="Solo"),
            event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
                  StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
        reader=JournalReader(root,shadow_surveyor=Shadow())
        clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
        factory=Mock()
        with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"test-owner","commander":"Pilot"})):
            transport=WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
            cap=LiveDeliveryCapture(root/"prefs",lambda:clock[0],transport=transport)
            cap.arm(reader,reader.poll())
            original_run=cap.run
            clock[0]=datetime(2026,12,13,10,0,30,tzinfo=timezone.utc)
            append(path,event("RedeemVoucher",6,Type="bounty",Amount=100,Faction="Mongrels"),event("Shutdown",7))
            if skip:
                intermediate=root/"Journal.2026-12-13T100009.01.log"
                append(intermediate,event("Fileheader",9,part=1,gameversion="4.0"))
            new=root/"Journal.2026-12-13T100010.01.log"
            if split:
                new.touch()
            else:
                append(new,event("Fileheader",10,part=1,gameversion="4.0"))
            assert reader.poll()["unread"] # drain old session before moving on
            assert cap.reason=="session_ended"
            if split:
                assert reader.poll()["unread"] and cap.reason=="session_ended"
                header=(json.dumps(event("Fileheader",10,part=1,gameversion="4.0"))+"\n").encode()
                new.write_bytes(header[:10])
                assert reader.poll()["unread"] and cap.reason=="session_ended"
                assert not cap.active and cap.run==original_run
                with new.open("ab") as stream:stream.write(header[10:])
            reader.poll()
            if skip:
                assert not cap.active and cap.reason=="session_continuity_unverified"
            else:
                assert cap.active and cap.session_pending and cap.tick_delivery()=="disabled"
                append(new,event("Commander",11,Name=new_commander),event("LoadGame",12,Commander=new_commander,GameMode="Solo"),
                    event("Location",13,StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
                        StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42),
                    event("RedeemVoucher",14,Type="bounty",Amount=200,Faction="Mongrels"))
                reader.poll()
                if new_commander=="Pilot":
                    assert cap.active and cap.run==original_run and not cap.session_pending and not cap.session_waiting_location
                    rows=cap.connection.execute("SELECT payload FROM reports WHERE kind='activity' ORDER BY rowid").fetchall()
                    assert [json.loads(row[0])["amount"] for row in rows]==[100,200]
                else:
                    assert not cap.active and cap.reason=="session_identity_unverified"
            factory.assert_not_called()
            cap.close()
print("Clean game restart continuity, startup identity and skipped session guards passed")


# Mission sync is captured at the same live reporting boundary, not from replay.
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),
        event("LoadGame",Commander="Pilot",GameMode="Solo"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42),
        event("MissionAccepted",2,MissionID=1,Commodity="Gold",Count=100,Faction="Mongrels"),
        event("Missions",3,Active=[{"MissionID":1}]))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    snap=reader.poll()
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    factory=Mock()
    conn=factory.return_value
    response=conn.getresponse.return_value
    response.status=200
    response.getheader.return_value="application/json"
    response.read.return_value=b'{"ok":true,"accepted":1,"changed":true}'
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"test-owner","commander":"Pilot"})):
        transport=WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
        cap=LiveDeliveryCapture(root/"prefs",lambda:clock[0],transport=transport)
        cap.arm(reader,snap)
        assert cap.summary()["newReports"]==0
        clock[0]=datetime(2026,12,13,10,0,20,tzinfo=timezone.utc)
        append(path,event("CargoDepot",10,MissionID=1,TotalItemsToDeliver=100,ItemsDelivered=30))
        reader.poll()
        assert cap.summary()["outboxStates"]=={"pending":1}
        assert cap.tick_delivery()=="acknowledged"
        assert conn.request.call_args.args==("POST","/api/operations/scout-mission-sync")
        body=json.loads(conn.request.call_args.kwargs["body"])
        assert body["commander"]=="pilot" and body["operations"][0]["mission"]["delivered"]==30
        append(path,event("MissionAbandoned",15,MissionID=1))
        reader.poll()
        clock[0]=datetime(2026,12,13,10,0,56,tzinfo=timezone.utc)
        assert cap.tick_delivery()=="acknowledged"
        assert json.loads(conn.request.call_args.kwargs["body"])["operations"][0]["kind"]=="closed"
        cap.close()
print("Mission sync actual gated capture, fixed endpoint, acknowledgment and historical exclusion passed")

# QA-D: a full acknowledged outbox must accept fresh journal activity after
# restart without discarding settled evidence or re-sending historical reports.
from report_rehearsal import digest,canonical,MAX_ROWS
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),
        event("LoadGame",Commander="Pilot",GameMode="Solo"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    factory=Mock()
    conn=factory.return_value
    response=conn.getresponse.return_value
    response.status=200
    response.getheader.return_value="application/json"
    response.read.return_value=b'{"ok":true,"accepted":true,"received":1,"normalized":1,"excluded":0,"rejected":0}'
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"test-owner","commander":"Pilot"})):
        def new_transport():
            return WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
        reader=JournalReader(root,shadow_surveyor=Shadow())
        cap=LiveDeliveryCapture(root/"prefs",lambda:clock[0],transport=new_transport())
        cap.arm(reader,reader.poll())
        clock[0]=datetime(2026,12,13,10,0,10,tzinfo=timezone.utc)
        append(path,event("RedeemVoucher",6,Type="bounty",Amount=100,Faction="Mongrels"))
        reader.poll()
        assert cap.tick_delivery()=="acknowledged"
        db=cap.connection
        old=db.execute("SELECT * FROM reports").fetchone()
        # Seed an equivalent older history in the same on-disk schema.
        seeded=[(digest(["qa-settled",i]),old[1],old[2],old[3],old[4]+i+1,old[5],old[6],old[7])
                for i in range(MAX_ROWS-1)]
        db.execute("BEGIN IMMEDIATE")
        db.executemany("INSERT INTO reports VALUES(?,?,?,?,?,?,?,?)",seeded)
        db.executemany("INSERT INTO receipts VALUES(?,?,1,'acknowledged',0,'activity_normalized')",
                       [(row[0],row[1]) for row in seeded])
        db.execute("COMMIT")
        assert cap.summary()["outboxStates"]=={"acknowledged":MAX_ROWS}
        # An existing installation has the same table schema but no new indexes.
        delivery_indexes=("delivery_reports_run","delivery_market_run","delivery_deferred_due")
        for index in delivery_indexes:
            db.execute("DROP INDEX IF EXISTS "+index)
        cap.close()
        reader=JournalReader(root,shadow_surveyor=Shadow())
        cap=LiveDeliveryCapture(root/"prefs",lambda:clock[0],transport=new_transport(),resume_pending=True)
        cap.arm(reader,reader.poll())
        db=cap.connection
        assert db.execute("PRAGMA user_version").fetchone()[0]==1
        assert db.execute("SELECT COUNT(*) FROM reports").fetchone()[0]==MAX_ROWS
        assert db.execute("SELECT COUNT(*) FROM receipts WHERE state='acknowledged'").fetchone()[0]==MAX_ROWS
        # Count VM instructions rather than wall time: no timing-sensitive CI gate.
        # Both idle lanes should avoid walking the entire settled history.
        try:
            for resume,market_only in ((False,False),(True,True)):
                cap.resume_pending=resume
                cap.market_only=market_only
                ticks=[0]
                def count_vm():
                    ticks[0]+=1
                    return 0
                db.set_progress_handler(count_vm,100)
                try:
                    assert cap._claim(0) is None
                finally:
                    db.set_progress_handler(None,0)
                assert ticks[0]*100<10_000,(resume,market_only,ticks[0]*100)
        finally:
            cap.resume_pending=True
            cap.market_only=False
        assert set(delivery_indexes)<={
            row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert cap.tick_delivery()=="idle" and conn.request.call_count==1
        clock[0]=datetime(2026,12,13,10,1,0,tzinfo=timezone.utc)
        append(path,event("RedeemVoucher",50,Type="bounty",Amount=200,Faction="Mongrels"))
        reader.poll()
        assert cap.active
        assert cap.summary()["outboxStates"]=={"acknowledged":MAX_ROWS,"pending":1}
        db=cap.connection
        assert db.execute("SELECT COUNT(*) FROM archived_report_payloads").fetchone()[0]==MAX_ROWS
        assert db.execute("SELECT payload_hash,payload FROM archived_report_payloads WHERE report_id=?",(old[0],)).fetchone()==(old[6],old[7])
        assert db.execute("SELECT source_hash,payload_hash,payload FROM reports WHERE id=?",(old[0],)).fetchone()==(old[5],old[6],"")
        assert db.execute("SELECT COUNT(*) FROM receipts WHERE state='acknowledged'").fetchone()[0]==MAX_ROWS
        assert cap.tick_delivery()=="acknowledged" and conn.request.call_count==2
        assert json.loads(conn.request.call_args.kwargs["body"])["events"][0]["amount"]==200
        cap.close()
        reader=JournalReader(root,shadow_surveyor=Shadow())
        cap=LiveDeliveryCapture(root/"prefs",lambda:clock[0],transport=new_transport(),resume_pending=True)
        cap.arm(reader,reader.poll())
        assert cap.tick_delivery()=="idle" and conn.request.call_count==2
        assert cap.summary()["outboxStates"]=={"acknowledged":MAX_ROWS+1}
        cap.close()
print("QA-D: full settled outbox archives exact payloads, captures new report and never resends old history across restart")


# Small capacity fixture: an uncertain report must never be archived simply
# to make room. The original source identity remains a deduplication record.
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),event("LoadGame",Commander="Pilot"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    replies=iter([(200,b'{"ok":true,"accepted":true,"received":1,"normalized":1,"excluded":0,"rejected":0}')])
    def fixture(*args):
        return next(replies)
    cap=DeliveryCapture(root/"prefs",lambda:clock[0],transport=fixture)
    cap.arm(reader,reader.poll())
    with patch("report_cutover.MAX_ROWS",2):
        clock[0]=datetime(2026,12,13,10,0,10,tzinfo=timezone.utc)
        append(path,event("RedeemVoucher",6,Type="bounty",Amount=100,Faction="Mongrels"),
            event("RedeemVoucher",7,Type="bounty",Amount=200,Faction="Mongrels"))
        reader.poll()
        assert cap.tick_delivery()=="acknowledged"
        db=cap.connection
        settled=db.execute("SELECT p.* FROM reports p JOIN receipts r ON r.report_id=p.id").fetchone()
        clock[0]=datetime(2026,12,13,10,0,45,tzinfo=timezone.utc)
        assert cap.tick_delivery()=="review"
        uncertain=db.execute("SELECT p.id,p.payload FROM reports p JOIN receipts r ON r.report_id=p.id WHERE r.state='review'").fetchone()
        append(path,event("RedeemVoucher",8,Type="bounty",Amount=300,Faction="Mongrels"))
        reader.poll()
        assert cap.active
        assert db.execute("SELECT COUNT(*) FROM archived_report_payloads").fetchone()[0]==1
        assert db.execute("SELECT payload FROM reports WHERE id=?",(uncertain[0],)).fetchone()[0]==uncertain[1]
        source={"file":settled[3],"offset":settled[4],"sha256":settled[5]}
        db.execute("BEGIN IMMEDIATE")
        cap._insert(settled[2],source,json.loads(settled[7]))
        db.execute("COMMIT")
        assert db.execute("SELECT COUNT(*) FROM reports").fetchone()[0]==3
        assert db.execute("SELECT payload FROM reports WHERE id=?",(settled[0],)).fetchone()[0]==""
        append(path,event("RedeemVoucher",9,Type="bounty",Amount=400,Faction="Mongrels"))
        reader.poll()
        assert cap.reason=="capture_review_required"
        assert db.execute("SELECT COUNT(*) FROM archived_report_payloads").fetchone()[0]==1
        assert db.execute("SELECT COUNT(*) FROM reports").fetchone()[0]==3
    cap.close()
print("QA-D: uncertain and pending reports retain capacity and payload; archived source replay is deduplicated")

# Live regression: a scheduled website report waits beyond Scout's 5-second
# bridge lease. Real desktop journal polling and bridge publication must
# continue, even through later due times and while the receipt is outstanding.
# No real HTTP or game data; the delivery duration is simulated.
from threading import Event, get_ident
from desktop import Desktop
from hud_bridge import HudBridge,MAX_AGE
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-25T100000.01.log"
    append(path,recent("Fileheader",part=1,gameversion="4.0.0.102"),
        recent("LoadGame",Commander="Pilot",GameMode="Solo"),
        recent("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    reader.poll()
    append(path,recent("Cargo",Vessel="Ship",Count=0))
    assert reader.reporting_evidence(reader.poll())
    worker=ReportingWorker(root/"prefs")
    factory=Mock()
    conn=factory.return_value
    entered,release=Event(),Event()
    response=Mock(status=200)
    response.getheader.return_value="application/json"
    response.read.return_value=b'{"ok":true,"accepted":true,"received":1,"normalized":1,"excluded":0,"rejected":0}'
    owner_thread=get_ident()
    def held_response():
        assert get_ident()!=owner_thread, "Network send ran on journal thread"
        entered.set()
        assert release.wait(10),"Test did not release held report"
        return response
    conn.getresponse.side_effect=held_response
    ticks=[0.]
    bridge=HudBridge(clock=lambda:ticks[0])
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"test-owner","commander":"Pilot"})):
        worker.start(reader,"mscout_"+"x"*43,handoff_confirmed=True,connection_factory=factory)
        cap=worker.capture
        base=cap.clock()
        cap.clock=lambda:base+timedelta(seconds=ticks[0])
        # Ensure the sale lies strictly after the live acquisition boundary.
        append(path,{"event":"RedeemVoucher","timestamp":(base+timedelta(milliseconds=1)).isoformat(),"Type":"bounty","Amount":100,"Faction":"Mongrels"})
        try:
            # Fresh timestamps cannot be in the future relative to real journal clock.
            import time
            time.sleep(.03)
            ticks[0]=1.
            _,snap=Desktop.read(reader,root,reporting=worker)
            assert entered.wait(2)
            bridge.publish(snap)
            assert bridge.state is not None and bridge.record_hud_receipt(bridge.session)
            session=bridge.session
            assert cap.summary()["outboxStates"]=={"sending":1}
            assert worker.summary()["deliveryInFlight"] is True
            for second in range(2,81):
                ticks[0]=float(second)
                _,snap=Desktop.read(reader,root,reporting=worker)
                bridge.publish(snap)
                state,age=bridge.read_state()
                assert state is not None and state["sessionId"]==session and 0<=age<=MAX_AGE
                assert bridge.record_hud_receipt(session) and bridge.receipt_confirmed_locked()
                assert cap.summary()["outboxStates"]=={"sending":1}
                assert conn.request.call_count==1
            # Reporter captures another new event while earlier receipt is delayed.
            append(path,recent("RedeemVoucher",Type="bounty",Amount=200,Faction="Mongrels"))
            _,snap=Desktop.read(reader,root,reporting=worker)
            bridge.publish(snap)
            assert cap.summary()["outboxStates"]=={"sending":1,"pending":1}
            worker.begin_update_stop()
            release.set()
            assert cap.finish_delivery(wait=True)=="acknowledged"
            assert worker.summary()["deliveryInFlight"] is False
            _,snap=Desktop.read(reader,root,reporting=worker)
            assert cap.summary()["outboxStates"]=={"acknowledged":1,"pending":1}
            assert conn.request.call_count==1
            # Actual invalidation still immediately drops live presentation.
            bridge.publish({"status":"failed"})
            assert bridge.read_state()[0] is None
        finally:
            release.set()
            worker.close()
            bridge.close()
        assert inspect_live_outbox(root/"prefs")["states"]=={"acknowledged":1,"pending":1}
print("Slow network regression: 79 seconds of current bridge state, one in-flight report, new journal capture, stop/drain and genuine invalidation passed")

# Revocation during connection establishment cannot start a subsequent POST.
from live_reporting import ConnectionNotSent
with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"test-owner","commander":"Pilot"})):
    factory=Mock()
    transport=WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
    stop=Event()
    factory.return_value.connect.side_effect=stop.set
    try:
        transport("activity",b"{}",stop=stop)
        raise AssertionError("Stopped request proceeded")
    except ConnectionNotSent:
        pass
    factory.return_value.request.assert_not_called()
    factory.return_value.close.assert_called_once()
    transport.close()
print("In-flight connection stopped before POST without ambiguous retry")

# Markets take the next paced production slot without changing relative
# non-market ordering or bypassing a deferred receipt. Exercise the actual
# claim transaction against a disposable SQLite fixture, with no network.
import sqlite3
from live_reporting import LiveDeliveryCapture
from report_rehearsal import canonical,digest
with TemporaryDirectory() as tmp:
    cap=LiveDeliveryCapture(Path(tmp),transport=None)
    cap.run="r"
    db=cap.connection=sqlite3.connect(":memory:",isolation_level=None)
    db.execute("CREATE TABLE reports (id TEXT PRIMARY KEY,run TEXT,kind TEXT,payload TEXT,payload_hash TEXT)")
    DeliveryCapture._before_new_run(cap,db)
    for key,kind in (("a","activity"),("b","facility_visit"),("m","market"),("c","activity")):
        payload={"id":key}
        db.execute("INSERT INTO reports VALUES(?,?,?,?,?)",(key,"r",kind,canonical(payload),digest(payload)))
    db.execute("INSERT INTO receipts VALUES('a','r',1,'deferred',100,'rate_limited')")
    db.execute("INSERT INTO receipts VALUES('b','r',1,'deferred',105,'connection_not_sent')")
    assert cap._claim(99) is None and cap._claim(100) is None
    db.execute("DELETE FROM receipts WHERE report_id='b'")
    first=cap._claim(100)
    assert first[0]=="a"
    db.execute("UPDATE receipts SET state='acknowledged' WHERE report_id='a'")
    market_claim=cap._claim(101)
    assert market_claim[0]=="m" and market_claim[1]=="market"
    db.execute("UPDATE receipts SET state='acknowledged' WHERE report_id='m'")
    assert cap._claim(102)[0]=="b"
    db.execute("UPDATE receipts SET state='acknowledged' WHERE report_id='b'")
    assert cap._claim(103)[0]=="c"
    db.close()
    cap.connection=None
print("Live market priority, deferred receipt ordering, and non-market order passed")

# The server explicitly excludes some legitimate activity (e.g. carrier
# trading). It is acknowledged without a reward; unrelated reporting proceeds.
from report_delivery import classify
assert classify("activity",{},200,b'{"ok":true,"accepted":true,"received":1,"normalized":0,"excluded":1,"rejected":0}').reason=="activity_excluded_no_reward"
assert classify("facility_visit",{},403,b'{"ok":false,"error":"system_not_authorized"}').reason=="snapshot_outside_authorized_scope"
assert classify("market",{},403,b'{"ok":false,"error":"system_not_authorized"}').outcome=="review"
assert classify("market",{},401,b'{"ok":false,"error":"invalid_scout_token"}').outcome=="review"
assert classify("market",{},503,b'{"ok":false,"error":"storage_unavailable"}').outcome=="deferred"
assert classify("activity",{},503,b'{"ok":false,"error":"storage_unavailable"}').outcome=="review"

# One poll sees Market and Undocked. Its stable exact sidecar must be captured
# before the later event clears docking context; no stale/mismatched sidecars.
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),
        event("LoadGame",Commander="Pilot"),event("Location",StarSystem="Diaba",SystemAddress=123,
        Docked=True,StationName="Port",StationType="Coriolis",MarketID=42))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    cap=CutoverCapture(root/"prefs",lambda:clock[0])
    cap.arm(reader,reader.poll())
    clock[0]=datetime(2026,12,13,10,0,10,tzinfo=timezone.utc)
    market=event("Market",7,StarSystem="Diaba",StationName="Port",StationType="Coriolis",MarketID=42)
    (root/"Market.json").write_text(json.dumps({**market,"Items":[{"Name":"gold","MeanPrice":10,"BuyPrice":5,
        "SellPrice":15,"Stock":100,"Demand":50}]}),encoding="utf-8")
    append(path,market,event("Undocked",8,MarketID=42))
    reader.poll()
    assert cap.connection.execute("SELECT COUNT(*) FROM reports WHERE kind='market'").fetchone()[0]==1
    assert reader.snapshot_preview.market_status["state"]=="captured"
    cap.close()
print("Market fast-departure capture and explicit excluded/scope receipts passed")

# Market-only continuation cannot replay ordered activity, cannot activate
# telemetry/mission authority, and cannot continue after an auth failure.
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),event("LoadGame",Commander="Pilot"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    factory=Mock()
    response=factory.return_value.getresponse.return_value
    response.getheader.return_value="application/json"
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"test-owner","commander":"Pilot"})):
        transport=WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
        cap=LiveDeliveryCapture(root/"prefs",lambda:clock[0],transport=transport)
        cap.arm(reader,reader.poll())
        append(path,event("RedeemVoucher",6,Type="bounty",Amount=200,Faction="Mongrels"),
            event("RedeemVoucher",7,Type="bounty",Amount=300,Faction="Mongrels"))
        clock[0]=datetime(2026,12,13,10,0,10,tzinfo=timezone.utc)
        reader.poll()
        response.status=400
        response.read.return_value=b'{"ok":false,"error":"invalid_activity"}'
        outcome=cap.tick_delivery(); assert outcome=="review" and cap.send_blocked and cap.market_only,(outcome,cap.summary(),cap.connection.execute("SELECT kind FROM reports").fetchall())
        assert not cap.summary()["reportingEnabled"] and cap.summary()["marketReportingEnabled"]
        market=event("Market",8,StarSystem="Diaba",StationName="Port",StationType="Coriolis",MarketID=42)
        (root/"Market.json").write_text(json.dumps({**market,"Items":[{"Name":"gold","MeanPrice":10,"BuyPrice":5,
            "SellPrice":15,"Stock":100,"Demand":50}]}),encoding="utf-8")
        append(path,market)
        reader.poll()
        clock[0]=datetime(2026,12,13,10,0,46,tzinfo=timezone.utc)
        response.status=200
        response.read.return_value=json.dumps({"ok":True,"accepted":True,"kind":"market","stored":True,
            "marketId":"42","station":"Port","system":"Diaba","updatedAt":market["timestamp"],"commodityCount":1}).encode()
        assert cap.tick_delivery()=="acknowledged"
        assert cap.market_receipt(reader.snapshot_preview.sources["market"])=={"state":"acknowledged","reason":"snapshot_stored"}
        assert cap.summary()["outboxStates"]=={"acknowledged":1,"pending":1,"review":1}
        worker=ReportingWorker(root/"prefs")
        worker.capture,worker.reader=cap,reader
        assert "stored by website" in worker.summary()["marketMessage"]
        assert worker.mining_authority() is None
        clock[0]=datetime(2026,12,13,10,1,22,tzinfo=timezone.utc)
        assert cap.tick_delivery()=="review" # pending activity remains blocked
        assert factory.return_value.request.call_count==2,factory.return_value.request.call_args_list
        market=event("Market",49,StarSystem="Diaba",StationName="Port",StationType="Coriolis",MarketID=42)
        (root/"Market.json").write_text(json.dumps({**market,"Items":[{"Name":"gold","MeanPrice":10,"BuyPrice":5,
            "SellPrice":15,"Stock":100,"Demand":50}]}),encoding="utf-8")
        append(path,market)
        reader.poll()
        queued_source=dict(reader.snapshot_preview.sources["market"])
        assert cap.market_receipt(queued_source)=={"state":"pending","reason":""}
        # An already queued market must survive process restart, even with
        # a proven rejection still awaiting review. Preserve a shared
        # server backoff on the other pending activity.
        deadline=int(clock[0].timestamp())+20
        pending=cap.connection.execute("""SELECT p.id,p.run FROM reports p LEFT JOIN receipts r
            ON p.id=r.report_id WHERE p.kind='activity' AND r.report_id IS NULL""").fetchone()
        assert pending
        cap.connection.execute("INSERT INTO receipts VALUES(?,?,1,'deferred',?,'rate_limited')",(*pending,deadline))
        worker.close()
        def reopen(resume=True):
            fresh_reader=JournalReader(root,shadow_surveyor=Shadow())
            fresh=LiveDeliveryCapture(root/"prefs",lambda:clock[0],
                transport=WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory),
                resume_pending=resume)
            fresh.arm(fresh_reader,fresh_reader.poll())
            return fresh,fresh_reader
        for force_resume in (False,True):
            # Explicit resume and the same website owner are both required.
            with patch("live_reporting._get",return_value=({"status":"ok"},
                    {"ownerId":"test-owner" if not force_resume else "other-owner","commander":"Pilot"})):
                try:
                    reopen(force_resume)
                    raise AssertionError("Unqualified restart allowed")
                except PermissionError:
                    pass
        cap,reader=reopen()
        assert cap.send_blocked and cap.market_only
        assert cap.summary()["marketReportingEnabled"] and not cap.summary()["reportingEnabled"]
        assert cap.tick_delivery()=="review" # prior shared backoff remains binding
        assert factory.return_value.request.call_count==2
        clock[0]=datetime.fromtimestamp(deadline,timezone.utc)
        response.status=200
        response.read.return_value=json.dumps({"ok":True,"accepted":True,"kind":"market","stored":True,
            "marketId":"42","station":"Port","system":"Diaba","updatedAt":market["timestamp"],"commodityCount":1}).encode()
        assert cap.tick_delivery()=="acknowledged"
        assert cap.summary()["outboxStates"]=={"acknowledged":2,"deferred":1,"review":1}
        assert cap.market_receipt(queued_source)=={"state":"acknowledged","reason":"snapshot_stored"}
        assert cap.market_receipt({**queued_source,"sha256":"0"*64}) is None
        assert factory.return_value.request.call_count==3
        # No rejected or deferred ordered report was submitted by recovery.
        assert cap.connection.execute("SELECT state,reason FROM receipts WHERE report_id=?", (pending[0],)).fetchone()==("deferred","rate_limited")
        clock[0]=datetime(2026,12,13,10,2,18,tzinfo=timezone.utc)
        market=event("Market",49,StarSystem="Diaba",StationName="Port",StationType="Coriolis",MarketID=42)
        market["timestamp"]="2026-12-13T10:02:01Z"
        (root/"Market.json").write_text(json.dumps({**market,"Items":[{"Name":"gold","MeanPrice":10,"BuyPrice":5,
            "SellPrice":15,"Stock":100,"Demand":50}]}),encoding="utf-8")
        append(path,market)
        reader.poll()
        response.status=401
        response.read.return_value=b'{"ok":false,"error":"invalid_scout_token"}'
        assert cap.tick_delivery()=="review"
        assert not cap.market_only and not cap.summary()["marketReportingEnabled"]
        cap.close()
        try:
            reopen()
            raise AssertionError("Authorization review incorrectly bypassed")
        except PermissionError:
            pass
print("Known non-market rejection isolates markets before and after same-owner restart; shared backoff, exact receipts and auth stop passed")

with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),event("LoadGame",Commander="Pilot"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    factory=Mock()
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",return_value=({"status":"ok"},{"ownerId":"test-owner","commander":"Pilot"})):
        def bound_transport():
            return WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
        cap=LiveDeliveryCapture(root/"prefs",lambda:clock[0],transport=bound_transport())
        cap.arm(reader,reader.poll())
        append(path,event("RedeemVoucher",6,Type="bounty",Amount=200,Faction="Mongrels"))
        clock[0]=datetime(2026,12,13,10,0,10,tzinfo=timezone.utc)
        reader.poll()
        claim=cap._claim(int(clock[0].timestamp()))
        assert claim
        from report_delivery import Decision
        assert cap._record_delivery(claim,int(clock[0].timestamp()),Decision("review","activity_excluded"))=="review"
        cap.close()
        # The old receipt was explicitly excluded, not ambiguous. Same owner
        # and same journal scope can reopen without replay or manual deletion.
        reader=JournalReader(root,shadow_surveyor=Shadow())
        cap=LiveDeliveryCapture(root/"prefs",lambda:clock[0],transport=bound_transport(),resume_pending=True)
        cap.arm(reader,reader.poll())
        assert cap.summary()["outboxStates"]=={"acknowledged":1}
        assert cap.connection.execute("SELECT reason FROM receipts").fetchone()==("activity_excluded_no_reward",)
        assert cap.tick_delivery()=="idle"
        factory.return_value.request.assert_not_called()
        cap.close()
print("Existing explicit excluded receipts recover without resending activity passed")

# A public auto-market request marker belongs only to a newly observed,
# qualified Live Docked report while local EDDN consent is active. The
# account-side preference remains an independent server decision.
from eddn_reporting import EddnReporter
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/("Journal."+datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S")+".01.log")
    def live_event(kind,**fields):
        return {"event":kind,"timestamp":datetime.now(timezone.utc).isoformat(),**fields}
    system={"StarSystem":"Fixture","SystemAddress":123,"StarPos":[1,2,3]}
    port={"StationName":"Test Port","MarketID":42,"StationType":"Coriolis"}
    append(path,live_event("Fileheader",part=1,gameversion="4.0.0",build="r1"),
           live_event("LoadGame",Commander="Pilot",GameMode="Solo",Horizons=True,Odyssey=False),
           live_event("Location",**system))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    feed=EddnReporter(root/"prefs",capable=True,transport=lambda _:200)
    reader.eddn_reporter=feed
    snap=reader.poll()
    cap=CutoverCapture(root/"prefs")
    cap.arm(reader,snap)
    def capture(*events):
        append(path,*events)
        reader.poll()
        assert cap.active,cap.reason
        return [json.loads(r[0]) for r in cap.connection.execute(
            "SELECT payload FROM reports WHERE kind='facility_visit' ORDER BY offset")]
    rows=capture(live_event("Docked",**system,**port))
    assert len(rows)==1 and "eddnDock" not in rows[-1]
    feed.set_enabled(True)
    rows=capture(live_event("Undocked",MarketID=42),live_event("DockingRequested",**system,**port),
                 live_event("Docked",**system,**port))
    assert len(rows)==3 and "eddnDock" not in rows[-2]
    assert rows[-1]["eddnDock"]=={"version":1,"horizons":True,"odyssey":False}
    # The display snapshot and native local EDDN publisher never expose this
    # marker or a website token; it is detached solely for the facility report.
    assert "eddnDock" not in reader.snapshot_preview.latest["facility_visit"]
    feed.set_enabled(False)
    rows=capture(live_event("Undocked",MarketID=42),live_event("Docked",**system,**port))
    assert len(rows)==4 and "eddnDock" not in rows[-1]
    cap.close();feed.close()
print("Automatic public market marker: qualified fresh dock, local EDDN consent, real capture and display isolation passed")
