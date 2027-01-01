"""Headless presentation and worker lifecycle tests for standalone Scout."""
import json
import sys
import types
from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory

tk = types.ModuleType("tkinter")
tk.filedialog = types.SimpleNamespace()
tk.ttk = types.SimpleNamespace()
tk.messagebox = types.SimpleNamespace()
sys.modules.setdefault("tkinter", tk)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from desktop import Desktop, display_snapshot

assert display_snapshot(None)["commander"] == "Unknown"
assert display_snapshot({"status":"unavailable","observation":{"commander":"Old"}})["commander"] == "Unknown"
assert display_snapshot({"status":"failed"})["status"] == "Reader error — retrying"

# The native dashboard and Command Deck use the same field-scoped catalog.
from operations_view import project
from copy import deepcopy
from command_deck_model import frame as command_frame
raw={"status":"observed","unread":False,"hudCompatibilityReady":True,
     "observation":{"commander":"pilot","ship":"orca","system":"demo system"},
     "inventory":{"ship":{"type":"orca"}}}
original=deepcopy(raw)
assert display_snapshot(raw)["ship"]=="Orca"
assert project(raw,{},age=0)["ship"]=="Orca"
assert command_frame(raw,{},age=0)["ship"]=="Orca"
assert raw==original
raw["inventory"]["ship"]["ShipName"]="orca"
assert display_snapshot(raw)["ship"]=="orca"
assert project(raw,{},age=0)["ship"]=="orca"
assert command_frame(raw,{},age=0)["ship"]=="orca"


with TemporaryDirectory() as directory:
    root = Path(directory)
    journal = root / "Journal.2026-12-13T080000.01.log"
    def event(kind, **fields):
        return json.dumps({"event":kind,"timestamp":"2026-12-13T08:00:00Z",**fields})+"\n"
    journal.write_text(event("Fileheader",gameversion="4.0",part=1)+
                       event("LoadGame",Commander="Pilot",Ship="Type8",ShipID=8,GameMode="Solo")+
                       event("Loadout",Ship="Type8",ShipID=8,ShipName="Test Ship",CargoCapacity=395)+
                       event("Location",StarSystem="Diaba")+
                       event("Cargo",Vessel="Ship",Count=5,Inventory=[{"Name":"steel","Count":5}]),
                       encoding="utf-8")
    reader, snap = Desktop.read(None,root)
    view = display_snapshot(snap)
    assert view["commander"] == "Pilot" and view["ship"] == "Test Ship"
    assert view["system"] == "Diaba" and view["cargo"] == "5 / 395 t"
    assert "unverified" in view["status"]
    assert display_snapshot({**snap,"unread":True})["status"].startswith("Recovering")
    assert display_snapshot({**snap,"unread":True,"liveAppendCatchup":True})["status"]=="Finishing live journal append…"
    assert display_snapshot({**snap,"unread":True,"journalClock":"waiting"})["status"]=="Waiting for journal clock to catch up…"
    assert display_snapshot({**snap,"unread":True,"journalClock":"ahead"})["status"]=="Journal ahead of Windows clock"
    with journal.open("a",encoding="utf-8") as stream:
        stream.write(event("Shutdown"))
    same, snap = Desktop.read(reader,root)
    assert same is reader and "Shutdown" in display_snapshot(snap)["status"]

# Exercise stale result suppression without constructing widgets or threads.
app = Desktop.__new__(Desktop)
app.closed = False
app.generation = 2
app.future_generation = 1
app.future = Future()
app.future.set_result(("old-reader", {"status":"observed"}))
app.reader = None
app.directory = Path("new-directory")
seen = []
app.render = seen.append
submitted = []
app.executor = types.SimpleNamespace(submit=lambda *args: submitted.append(args) or Future())
app.root = types.SimpleNamespace(after=lambda *args: None)
app.tick()
assert not seen and app.reader is None
assert submitted[0][1:] == (None, Path("new-directory"))
# Pending work is never duplicated.
app.tick()
assert len(submitted) == 1
app.future.set_exception(RuntimeError("synthetic"))
app.tick()
assert seen == [{"status":"failed"}] and app.reader is None
print("Standalone Scout desktop historical display and worker fixtures passed")


from shadow_surveyor import ShadowSurveyor
with TemporaryDirectory() as directory:
    root = Path(directory)
    journal = root / "Journal.2026-12-13T090000.01.log"
    journal.write_text(event("Commander",Name="Pilot")+
                       event("Location",StarSystem="Diaba",SystemAddress=123)+
                       event("Scan",SystemAddress=123,BodyID=2,BodyName="Diaba 2",
                             PlanetClass="Water world",MassEM=0.9,WasDiscovered=False,
                             WasMapped=False,ScanType="Detailed"),encoding="utf-8")
    shadow = ShadowSurveyor()
    try:
        reader, snap = Desktop.read(None,root,shadow)
        assert snap["shadowSurveyor"]["status"] == "observed"
        assert snap["shadowSurveyor"]["eventCounts"]["bodyScans"] == 1
        old_path = shadow.ledger.path
        _, snap = Desktop.read(None,root/"absent",shadow)
        assert snap["status"] == "unavailable" and not old_path.exists()
        assert shadow.snapshot()["totals"] is None
    finally:
        shadow.close()
print("Desktop opt-in disposable Surveyor lifecycle fixtures passed")


# Persistent development markers: no journal credits, no production storage,
# restart recovery, scope mismatch and preservation of invalid state.
from datetime import datetime,timezone,timedelta
from expedition_session import ExpeditionSession, FILE_NAME, project_session
with TemporaryDirectory() as directory:
    root = Path(directory)
    prefs = root/"dev"
    journal_dir = root/"journal"
    now = datetime.now(timezone.utc)
    sample = {"status":"observed","observation":{"commander":"Pilot","timestamp":now.isoformat()}}
    manager = ExpeditionSession(prefs)
    assert manager.view(sample,journal_dir)["status"] == "missing"
    started = manager.start(sample,journal_dir,now)
    assert ExpeditionSession(prefs).view(sample,journal_dir)["status"] == "active"
    assert manager.view(sample,root/"other")["status"] == "scope_unverified"
    assert manager.view({**sample,"unread":True},journal_dir)["status"] == "scope_unverified"
    for operation in (lambda:manager.start(sample,journal_dir,now),
                      lambda:manager.end(sample,root/"other",now),
                      lambda:manager.end(sample,journal_dir,now-timedelta(seconds=1))):
        try:
            operation()
            raise AssertionError("Invalid operation accepted")
        except ValueError:
            pass
    ended = ExpeditionSession(prefs).end(sample,journal_dir,now+timedelta(seconds=5))
    assert ended["id"] == started["id"]
    view = manager.view(sample,journal_dir)
    assert view["status"] == "ended" and not view["accountingEnabled"]
    assert project_session(view) == view
    assert "commander" not in project_session({**view,"commander":"Pilot","folder":"private"})
    (prefs/FILE_NAME).write_text("invalid",encoding="utf-8")
    try:
        manager.start(sample,journal_dir,now)
        raise AssertionError("Invalid record overwritten")
    except ValueError:
        pass
    assert (prefs/FILE_NAME).read_text(encoding="utf-8") == "invalid"
    assert manager.view(sample,journal_dir)["status"] == "invalid"
print("Standalone persistent development expedition boundaries passed")


from expedition_credits import ExpeditionCredits, project_credits
with TemporaryDirectory() as directory:
    root=Path(directory)
    now=datetime.now(timezone.utc)
    start=now-timedelta(seconds=60)
    folder=root/"journals"
    base_sample={"status":"observed","observation":{"commander":"Pilot","timestamp":start.isoformat()}}
    manager=ExpeditionSession(root/"dev")
    marker=manager.start(base_sample,folder,start)
    def row(body,kind,amount,seconds):
        return {"address":"123","bodyId":str(body),"kind":kind,"amount":amount,
                "observedAt":(start+timedelta(seconds=seconds)).isoformat()}
    rows=[row(1,"Scan",100,-1),row(2,"Scan",200,10),row(2,"SAAScanComplete",300,20),
          row(2,"Scan",999,25)]
    sample={**base_sample,"observation":{"commander":"Pilot","timestamp":now.isoformat()},
            "navigationObservation":{"system":{"address":"123"}},
            "shadowSurveyor":{"status":"observed","creditCandidates":rows}}
    credits=ExpeditionCredits(manager)
    result=credits.ingest(sample,folder,now)
    assert result["estimate"]==500 and result["scanCount"]==result["mapCount"]==1
    assert ExpeditionCredits(ExpeditionSession(root/"dev")).ingest(sample,folder,now)==result
    assert credits.ingest(sample,root/"other",now)["estimate"] is None
    cutoff=now+timedelta(seconds=1)
    excluded=credits.exclude(sample,folder,now=cutoff)
    assert excluded["estimate"]==0 and excluded["excludedEstimate"]==500
    later=now+timedelta(seconds=2)
    next_sample={**sample,"observation":{"commander":"Pilot","timestamp":later.isoformat()},
                 "shadowSurveyor":{"status":"observed","creditCandidates":rows+[row(3,"Scan",400,62)]}}
    assert credits.ingest(next_sample,folder,later)["estimate"]==400
    assert credits.exclude(next_sample,folder,now=later)["estimate"]==400
    assert credits.exclude(next_sample,folder,undo=True,now=later)["estimate"]==900
    manager.end(next_sample,folder,later)
    assert credits.ingest(next_sample,folder,later)["estimate"]==900
    assert project_credits(credits.ingest(next_sample,folder,later))["estimate"]==900
    path=credits.root/(marker["id"]+".json")
    path.write_text("bad",encoding="utf-8")
    assert credits.ingest(next_sample,folder,later)["status"]=="invalid"
    assert path.read_text(encoding="utf-8")=="bad"
print("Persistent candidate credits, restart deduplication and reversible exclusions passed")


# Expanded accounting: explicit previous scans, species identity, unknown
# values, system exclusion undo and completed-marker archive across restart.
with TemporaryDirectory() as directory:
    root=Path(directory)
    now=datetime.now(timezone.utc)
    start=now-timedelta(seconds=60)
    folder=root/"journals"
    manager=ExpeditionSession(root/"dev")
    initial={"status":"observed","observation":{"commander":"Pilot","timestamp":start.isoformat()}}
    marker=manager.start(initial,folder,start)
    old=row(1,"Scan",100,-1)
    completed={"address":"123","bodyId":"2","kind":"BioComplete","speciesId":"species-a",
               "amount":1000,"possibleBonus":4000,"observedAt":(start+timedelta(seconds=15)).isoformat()}
    unknown={**completed,"speciesId":"species-b","amount":None,"possibleBonus":None}
    sample={**initial,"observation":{"commander":"Pilot","timestamp":now.isoformat()},
            "navigationObservation":{"system":{"address":"123"}},
            "shadowSurveyor":{"status":"observed","systemContext":{"address":"123"},
                "creditCandidates":[old,completed,completed,unknown],
                "priorScanEvidence":[{**old,"name":"Prior body"}]}}
    credits=ExpeditionCredits(manager)
    result=credits.ingest(sample,folder,now)
    assert result["estimate"]==0 and result["bioCompleted"]==2
    assert result["bioBaseEstimate"]==1000 and result["bioPossibleBonus"]==4000 and result["bioUnknownValues"]==1
    assert credits.prior_options(sample,folder)[0]["bodyId"]=="1"
    selected={x["bodyId"]:x for x in credits.prior_options(sample,folder)}
    changed={**sample,"navigationObservation":{"system":{"address":"456"}},
             "shadowSurveyor":{**sample["shadowSurveyor"],"systemContext":{"address":"456"},
                  "priorScanEvidence":[{**old,"address":"456","name":"Other body"}]}}
    for snapshot,marker_id in ((changed,marker["id"]),(sample,"different")):
        try:
            credits.include_previous(snapshot,folder,["1"],expected_marker=marker_id,expected_rows=selected)
            raise AssertionError("Stale selection accepted")
        except ValueError:
            pass
    assert credits.include_previous(sample,folder,["1"],expected_marker=marker["id"],expected_rows=selected)["estimate"]==100
    assert credits.prior_options(sample,folder)==[]
    assert credits.ingest(sample,folder,now)["priorScanCount"]==1
    assert credits.exclude(sample,folder,now=now)["bioCompleted"]==0
    assert credits.exclude(sample,folder,undo=True,now=now)["bioCompleted"]==2
    manager.end(sample,folder,now)
    assert len(credits.history(sample,folder))==1
    manager.start(sample,folder,now+timedelta(seconds=1))
    history=ExpeditionCredits(ExpeditionSession(root/"dev")).history(sample,folder)
    assert len(history)==1 and history[0]["credits"]["estimate"]==100
    assert history[0]["credits"]["bioCompleted"]==2
    assert credits.history(sample,root/"other")==[]
print("Expanded expedition estimates and archived boundaries passed")


# Standalone-only window clears old rows on failed refresh; no production calls.
from surveyor_ui import SurveyorDialog
from unittest.mock import Mock
panel=SurveyorDialog.__new__(SurveyorDialog)
panel.tables={name:Mock() for name in ("System","Mapping","Exobiology","Expedition")}
for table in panel.tables.values():
    table.get_children.return_value=["old"]
panel.status=Mock()
panel.render({"status":"stale_publication"})
for table in panel.tables.values():
    table.delete.assert_called_once_with("old")
    table.insert.assert_not_called()
panel.closed=False
panel.future=None
panel.worker=Mock()
panel.fetcher=Mock()
panel.endpoint="http://127.0.0.1:12345"
panel.token="x"*43
panel.button=Mock()
panel.window=Mock()
panel.refresh()
panel.refresh()
panel.worker.submit.assert_called_once_with(panel.fetcher,panel.endpoint,panel.token)
panel.close()
assert panel.token is None and panel.endpoint is None
panel.worker.shutdown.assert_called_once_with(wait=False,cancel_futures=True)
print("Standalone Surveyor presentation, refresh and cleanup fixtures passed")


# Owner-thread commands: exact scope, one-use permits, expiry, local mutation
# invalidation and separate authorization. No real game or production calls.
from expedition_commands import CommandBroker
from types import SimpleNamespace
with TemporaryDirectory() as directory:
    root=Path(directory)
    now=datetime.now(timezone.utc)
    when=now.isoformat()
    folder=root/"journal"
    marker=ExpeditionSession(root/"dev")
    credits=ExpeditionCredits(marker)
    sample={"status":"observed","observation":{"commander":"Pilot","system":"Diaba",
        "timestamp":when,"system_timestamp":when,"system_source":"Location"},
        "navigationObservation":{"system":{"name":"Diaba","address":"123","source":"Location","observedAt":when}}}
    app=SimpleNamespace(last_snapshot=sample,last_poll_at=now,directory=folder,closed=False,
        generation=1,expedition=marker,expedition_credits=credits)
    clock=[100.]
    broker=CommandBroker(clock=lambda:clock[0])
    token=broker.enable()
    auth="Bearer "+token
    def invoke(body):
        future=broker.enqueue(auth,body)
        app.last_poll_at=datetime.now(timezone.utc)
        broker.process(app)
        return future.result()
    def prepare(action):
        status,result=invoke({"operation":"prepare","action":action})
        assert status==200,result
        return result["permit"]
    def execute(permit):
        return invoke({"operation":"execute","permit":permit})
    permit=prepare("start")
    assert marker.load()[1]=="missing"
    assert execute(permit)[0]==200
    assert execute(permit)[0]==409
    assert marker.view(sample,folder)["status"]=="active"
    permit=prepare("exclude")
    app.generation+=1
    assert execute(permit)[0]==409
    permit=prepare("exclude")
    assert execute(permit)[0]==200
    assert credits._load(marker.load()[0])[0]["exclusions"].get("123")
    permit=prepare("undo")
    clock[0]+=21
    assert execute(permit)[0]==409
    permit=prepare("undo")
    assert execute(permit)[0]==200
    assert not credits._load(marker.load()[0])[0]["exclusions"]
    permit=prepare("end")
    broker.invalidate()
    assert execute(permit)[0]==409
    permit=prepare("end")
    assert execute(permit)[0]==200
    assert marker.view(sample,folder)["status"]=="ended"
    broker.disable()
    assert broker.enqueue(auth,{"operation":"prepare","action":"start"})[0]==401
print("Local command owner, permits, scope, expiry and mutation fixtures passed")


# Manual website check: fixed HTTPS endpoint, no redirect, bounded response,
# no identity secrets or production reporting, current journal association.
from website_identity import check_identity,associate,journal_identity,HOST,PATH,probe_website_tls
import ssl
from website_credentials import CredentialStore,dpapi
import os
token="mscout_"+"x"*43
connection=Mock()
response=connection.getresponse.return_value
response.status=200
response.getheader.return_value="application/json; charset=utf-8"
response.read.return_value=json.dumps({"ok":True,"ownerId":"private","commander":"Pilot","access":"site_admin"}).encode()
factory=Mock(return_value=connection)
verification=check_identity(token,connection_factory=factory)
assert verification=={"status":"website_identity_verified","commander":"Pilot","reportingEnabled":False}
assert factory.call_args.args==(HOST,443)
context=factory.call_args.kwargs["context"]
assert context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname is True
if sys.platform=="win32":
    import truststore
    assert isinstance(context,truststore.SSLContext)
assert connection.request.call_args.args==("GET",PATH)
assert connection.request.call_args.kwargs["headers"]["Authorization"]=="Bearer "+token
assert associate(verification,"pilot")["status"]=="commander_matched"
assert associate(verification,"Other")["status"]=="commander_mismatch"
assert associate(verification,None)["status"]=="journal_identity_unverified"
for status,expected in ((401,"invalid_or_revoked"),(403,"owner_not_bound"),(302,"website_unavailable"),(429,"rate_limited")):
    response.status=status
    assert check_identity(token,connection_factory=factory)["status"]==expected
response.status=200
response.read.return_value=b"x"*8193
assert check_identity(token,connection_factory=factory)["status"]=="invalid_response"
factory.reset_mock()
assert check_identity("bad",connection_factory=factory)["status"]=="invalid_token_format"
factory.assert_not_called()
# Verification refusal must not be retried; the probe sends no HTTP or token.
bad=Mock()
bad.request.side_effect=ssl.SSLCertVerificationError("synthetic certificate rejection")
bad_factory=Mock(return_value=bad)
assert check_identity(token,connection_factory=bad_factory)["status"]=="tls_failed"
assert bad_factory.call_count==1
bad.close.assert_called_once()
probe=Mock()
probe_factory=Mock(return_value=probe)
assert probe_website_tls(connection_factory=probe_factory)["ok"] is True
probe.connect.assert_called_once()
probe.request.assert_not_called()
probe.close.assert_called_once()
probe.connect.side_effect=ssl.SSLCertVerificationError("synthetic certificate rejection")
assert probe_website_tls(connection_factory=probe_factory)["status"]=="tls_failed"
probe.request.assert_not_called()
with TemporaryDirectory() as directory:
    # Synthetic codec verifies file lifecycle without pretending to be encryption.
    codec=lambda raw,protect: bytes(x^0xA5 for x in raw)
    store=CredentialStore(Path(directory),codec=codec)
    assert store.load()==(None,"missing")
    store.save(token)
    assert token.encode() not in store.path.read_bytes()
    assert store.load()==(token,"loaded")
    store.path.write_bytes(b"invalid")
    try:
        store.save(token)
        raise AssertionError("Invalid credential silently overwritten")
    except OSError:
        pass
    assert store.path.read_bytes()==b"invalid"
    store.remove()
    assert store.load()==(None,"missing")
    if os.name=="nt":
        # Actual DPAPI current-user protection on Windows CI.
        real=CredentialStore(Path(directory))
        real.save(token)
        assert real.load()==(token,"loaded")
        assert token.encode() not in real.path.read_bytes()
        real.remove()
print("Website identity, fixed HTTPS transport and protected credential fixtures passed")


# Manual authenticated feed: owner mismatch rejected, no route/credential
# disclosure, fixed query-free GETs, no feed read on auth rejection.
from website_feed import fetch_feed, project as project_feed, FEED, lines
from datetime import datetime,timezone
now=datetime.now(timezone.utc)
payload={"ok":True,"generatedAt":now.isoformat(),
         "viewer":{"userId":"owner","commander":"Pilot","access":"site_admin"},
         "mission":{"orderCount":1,"orders":[{"system":"Diaba","task":"Trade","progress":{"coverageState":"complete","observedAt":now.isoformat(),"current":5,"target":10,"unit":"M Cr"}}]},
         "trade":{"activeCount":1,"routes":[{"title":"Trade A","profitPerTon":4000}]},
         "scout":{"summary":{"available":51},"jobs":[{"system":str(i),"rewardMillions":2} for i in range(51)]},
         "carriers":[{"name":"Carrier","callsign":"ABC-123","ownerId":"private"}],
         "alerts":[{"title":"Alert","acknowledged":False}],"unacknowledgedCount":1,
         "navigationRoute":{"secret":"DO NOT COPY"},"carrierDialogue":{"private":"DO NOT COPY"}}
summary=project_feed(payload,"owner","Pilot",now)
assert summary["status"]=="feed_ready" and not summary["reportingEnabled"]
assert summary["tabs"]["Mission Control"][0]["current"]==5
assert summary["omitted"]["Scout jobs"]==11 and summary["counts"]["Scout jobs"]==51
assert "DO NOT COPY" not in json.dumps(summary) and "ownerId" not in json.dumps(summary)
assert "Active orders: 1" in lines(summary,"Mission Control")
assert "Progress: 5" in lines(summary,"Mission Control")
assert "Profit (Cr/t, est.): 4,000" in lines(summary,"Trade")
assert "Loop Profit (Cr, est.): —" in lines(summary,"Trade")
assert "Available jobs: 51" in lines(summary,"Scout jobs")
assert "Reward (M Cr): 2" in lines(summary,"Scout jobs")
assert "Assigned to Me: No" in lines(summary,"Scout jobs")
assert "Unacknowledged alerts: 1" in lines(summary,"Alerts")
assert "Website snapshot: "+now.strftime("%Y-%m-%d %H:%M:%S UTC") in lines(summary,"Mission Control")
assert project_feed(payload,"different","Pilot",now)["status"]=="feed_identity_mismatch"
assert project_feed({**payload,"generatedAt":"2000-01-01T00:00:00Z"},"owner","Pilot",now)["status"]=="feed_timestamp_unverified"
auth_conn,feed_conn=Mock(),Mock()
for conn,body in ((auth_conn,{"ok":True,"ownerId":"owner","commander":"Pilot"}),(feed_conn,payload)):
    reply=conn.getresponse.return_value
    reply.status=200
    reply.getheader.return_value="application/json"
    reply.read.return_value=json.dumps(body).encode()
factory=Mock(side_effect=[auth_conn,feed_conn])
assert fetch_feed(token,"Pilot",connection_factory=factory)["status"]=="feed_ready"
assert auth_conn.request.call_args.args==("GET",PATH)
assert feed_conn.request.call_args.args==("GET",FEED)
assert factory.call_count==2
factory=Mock(return_value=auth_conn)
assert fetch_feed(token,"Other",connection_factory=factory)["status"]=="commander_mismatch"
assert factory.call_count==1
print("Independent squadron feed, identity, bounded projection and request isolation fixtures passed")


# Dry run recognizes only journal-evidenced candidates, never uploads.
from activity_preview import ActivityPreview
preview=ActivityPreview()
def observe(kind,**fields):
    preview.observe("Pilot",{"event":kind,"timestamp":"2026-12-13T10:00:00Z",**fields})
def dock(typ="Coriolis"):
    observe("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,
        StationName="Port",StationType=typ,StationFaction={"Name":"Mongrels"},MarketID=42)
dock()
observe("Cargo",Vessel="Ship",Count=0)
observe("MarketBuy",Type="gold",Count=4,MarketID=42)
observe("MarketSell",Type="gold",Count=2,TotalSale=200,AvgPricePaid=50,SellPrice=100,MarketID=42)
observe("MarketSell",Type="gold",Count=2,TotalSale=200,AvgPricePaid=50,SellPrice=100,MarketID=42)
assert [x["profit"] for x in preview.rows]==[100,100]
assert all(x["status"]=="candidate" for x in preview.rows)
assert preview.rows[0]["ordinal"]!=preview.rows[1]["ordinal"]
observe("MiningRefined",Type="gold")
observe("MarketSell",Type="gold",Count=1,TotalSale=100,AvgPricePaid=50,SellPrice=100)
assert preview.rows[-1]["status"]=="cargo_origin_unverified"
observe("Cargo",Count=0)
observe("MarketBuy",Type="gold",Count=1)
observe("CargoTransfer",Transfers=[{"Type":"gold","Count":1,"Direction":"tocarrier"}])
observe("MarketSell",Type="gold",Count=1,TotalSale=100,AvgPricePaid=50,SellPrice=100)
assert preview.rows[-1]["status"]=="cargo_origin_unverified"
observe("MissionAccepted",MissionID=5,Faction="Mongrels")
observe("MissionCompleted",MissionID=5,FactionEffects=[{"Faction":"Mongrels","Influence":[{"SystemAddress":123,"Influence":"+++"}]}])
assert preview.rows[-1]["status"]=="candidate" and preview.rows[-1]["effects"][0]["influence"][0]["ticks"]==3
observe("RedeemVoucher",Type="bounty",Amount=1000,Factions=[{"Faction":"Mongrels","Amount":1000}])
assert preview.rows[-1]["status"]=="candidate"
observe("SellExplorationData",TotalEarnings=1000,Systems=["secret scan origin"])
assert preview.rows[-1]["status"]=="candidate"
assert "secret scan origin" not in json.dumps(preview.snapshot())
dock("FleetCarrier")
observe("MultiSellExplorationData",TotalEarnings=1000)
assert preview.rows[-1]["status"]=="carrier_excluded"
observe("ColonisationContribution",MarketID=42,Contributions=[{"Name":"steel","Amount":50}])
assert preview.rows[-1]["status"]=="candidate"
observe("ColonisationConstructionDepot",MarketID=42)
assert preview.rows[-1]["status"]=="depot_observation"
assert preview.snapshot(True)["rows"]==[]
preview.invalidate()
observe("RedeemVoucher",Type="bounty",Amount=1000,Faction="Mongrels")
assert preview.rows[-1]["status"]=="system_unverified"
assert not preview.snapshot()["reportingEnabled"]
print("Historical activity recognition and conservative trade provenance fixtures passed")


# Bulk station purchases through explicitly observed personal carrier storage.
# No assumption of empty storage from CarrierID alone.
preview=ActivityPreview()
dock()
observe("Cargo",Count=0)
observe("MarketBuy",Type="gold",Count=1234)
observe("CarrierStats",CarrierID=88,SpaceUsage={"Cargo":0})
observe("Docked",StationName="Pneuma",StationType="FleetCarrier",StationFaction={"Name":"FleetCarrier"},MarketID=88)
observe("CargoTransfer",MarketID=88,Transfers=[{"Type":"gold","Count":1234,"Direction":"tocarrier"}])
assert preview.trade.summary()["trackedStationPurchasedCarrier"]==1234
observe("Cargo",Count=0)
observe("CargoTransfer",MarketID=88,Transfers=[{"Type":"gold","Count":1234,"Direction":"toship"}])
assert preview.trade.summary()["trackedStationPurchasedShip"]==1234
dock()
for n in (300,300,300,334):
    observe("MarketSell",Type="gold",Count=n,TotalSale=n*100,AvgPricePaid=50,SellPrice=100)
assert all(x["status"]=="candidate" for x in preview.rows)
assert sum(x["count"] for x in preview.rows)==1234
assert sum(x["profit"] for x in preview.rows)==61700
assert len({x["ordinal"] for x in preview.rows})==4
# Unknown pre-existing carrier cargo must not become eligible.
preview=ActivityPreview()
dock()
observe("Cargo",Count=0)
observe("MarketBuy",Type="gold",Count=10)
observe("CarrierStats",CarrierID=88,SpaceUsage={"Cargo":100})
observe("Docked",StationName="Pneuma",StationType="FleetCarrier",StationFaction={"Name":"FleetCarrier"},MarketID=88)
observe("CargoTransfer",Transfers=[{"Type":"gold","Count":10,"Direction":"tocarrier"}])
observe("CargoTransfer",Transfers=[{"Type":"gold","Count":10,"Direction":"toship"}])
dock()
observe("MarketSell",Type="gold",Count=10,TotalSale=1000,AvgPricePaid=50,SellPrice=100)
assert preview.rows[-1]["status"]=="cargo_origin_unverified"
# Known ship inventory: unrelated unknown cargo does not erase a purchased lot.
preview=ActivityPreview()
dock()
observe("Cargo",Count=3,Inventory=[{"Name":"silver","Count":3}])
observe("MarketBuy",Type="gold",Count=5)
observe("Cargo",Count=8,Inventory=[{"Name":"gold","Count":5},{"Name":"silver","Count":3}])
observe("MarketSell",Type="gold",Count=5,TotalSale=500,AvgPricePaid=50,SellPrice=100)
assert preview.rows[-1]["status"]=="candidate"
observe("MarketSell",Type="silver",Count=3,TotalSale=300,AvgPricePaid=50,SellPrice=100)
assert preview.rows[-1]["status"]=="cargo_origin_unverified"
# Mixed/mined provenance cannot qualify a whole mixed sale.
observe("Cargo",Count=0)
observe("MarketBuy",Type="gold",Count=2)
observe("MiningRefined",Type="gold")
observe("MarketSell",Type="gold",Count=3,TotalSale=300,AvgPricePaid=50,SellPrice=100)
assert preview.rows[-1]["tradeSource"]=="mixed" and preview.rows[-1]["status"]=="cargo_origin_unverified"
# Resolve mission effects to observed origin/destination, never guess a system.
observe("MissionAccepted",MissionID=8,Faction="Mongrels")
observe("FSDJump",StarSystem="Other",SystemAddress=456)
observe("MissionCompleted",MissionID=8,FactionEffects=[{"Faction":"Mongrels","Influence":[{"SystemAddress":123,"Influence":"+++"}]},{"Faction":"Other Faction","Influence":[{"SystemAddress":456,"Influence":"++"}]}])
assert preview.rows[-1]["status"]=="candidate"
effects=preview.rows[-1]["effects"]
assert effects[0]["influence"][0]["role"]=="source" and effects[0]["influence"][0]["system"]=="Diaba"
assert effects[1]["influence"][0]["role"]=="secondary" and effects[1]["influence"][0]["system"]=="Other"
# Commander switch and read gaps clear volatile provenance.
preview.observe("Different",{"event":"Location","timestamp":"2026-12-13T10:00:00Z","StarSystem":"Other","SystemAddress":456})
assert preview.rows==[] and not preview.trade.summary()["personalCarrierObserved"]
print("Volatile purchase lot, carrier storage and mission attribution fixtures passed")


# Recovery from a clean preceding journal session, not from old activity rows.
from activity_history import recover as recover_history
from datetime import datetime,timezone
with TemporaryDirectory() as directory:
    root=Path(directory)
    old=root/"Journal.2026-12-12T100000.01.log"
    new=root/"Journal.2026-12-13T100000.01.log"
    def journal_line(kind,day=12,**fields):
        return json.dumps({"event":kind,"timestamp":f"2026-12-{day}T10:00:00Z",**fields})+"\n"
    old.write_text("".join([
        journal_line("Fileheader",part=1,gameversion="4.0"),
        journal_line("LoadGame",Commander="Pilot"),
        journal_line("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,
            StationName="Port",StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42),
        journal_line("MissionAccepted",MissionID=8,Faction="Mongrels"),
        journal_line("Cargo",Count=0),
        journal_line("MarketBuy",Type="gold",Count=100),
        journal_line("CarrierStats",CarrierID=88,SpaceUsage={"Cargo":0}),
        journal_line("Docked",StationName="Pneuma",StationType="FleetCarrier",StationFaction={"Name":"FleetCarrier"},MarketID=88),
        journal_line("CargoTransfer",Transfers=[{"Type":"gold","Count":100,"Direction":"tocarrier"}]),
        journal_line("Shutdown")]),encoding="utf-8")
    seed,state=recover_history(root,new,"Pilot","4.0",datetime(2026,12,13,10,tzinfo=timezone.utc))
    assert state=="recovered_pending_confirmation" and 8 in seed["missions"]
    assert seed["carrier"]["stored"]["gold"]==[("station_market",100)]
    assert recover_history(root,new,"Other","4.0",datetime(2026,12,13,10,tzinfo=timezone.utc))[0] is None
    new.write_text("".join([
        journal_line("Fileheader",13,part=1,gameversion="4.0"),
        journal_line("LoadGame",13,Commander="Pilot"),
        journal_line("Missions",13,Active=[{"MissionID":8}]),
        journal_line("Location",13,StarSystem="Diaba",SystemAddress=123,Docked=True,
            StationName="Pneuma",StationType="FleetCarrier",StationFaction={"Name":"FleetCarrier"},MarketID=88),
        journal_line("CarrierStats",13,CarrierID=88,SpaceUsage={"Cargo":100}),
        journal_line("Cargo",13,Count=0),
        journal_line("CargoTransfer",13,Transfers=[{"Type":"gold","Count":100,"Direction":"toship"}]),
        journal_line("Docked",13,StationName="Port",StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42),
        journal_line("MarketSell",13,Type="gold",Count=100,TotalSale=10000,AvgPricePaid=50,SellPrice=100),
        journal_line("MissionCompleted",13,MissionID=8,FactionEffects=[{"Faction":"Mongrels",
            "Influence":[{"SystemAddress":123,"Influence":"+++"}]}])]),encoding="utf-8")
    shadow=ShadowSurveyor()
    try:
        reader,snap=Desktop.read(None,root,shadow)
        result=snap["activityPreview"]
        assert result["historyStatus"]=="recovered_pending_confirmation"
        assert [x["event"] for x in result["rows"]]==["MarketSell","MissionCompleted"]
        assert all(x["status"]=="candidate" for x in result["rows"])
        # Reconstruct on restart, never append previous-session candidates.
        _,again=Desktop.read(None,root,shadow)
        assert again["activityPreview"]==result
    finally:
        shadow.close()
    preview=ActivityPreview()
    observe("LoadGame",Commander="Pilot")
    preview.restore_context(seed)
    observe("CarrierStats",CarrierID=88,SpaceUsage={"Cargo":99})
    assert not preview.trade.summary()["carrierStorageBaselineKnown"]
    observe("Missions",Active=[])
    assert not preview.missions and not preview.pending_missions
    old.write_text(old.read_text(encoding="utf-8").replace(journal_line("Shutdown"),""),encoding="utf-8")
    assert recover_history(root,new,"Pilot","4.0",datetime(2026,12,13,10,tzinfo=timezone.utc))[0] is None
print("Bounded cross-session journal provenance recovery fixtures passed")


# Offline shape, never a queued or uploaded batch.
from activity_contract import SaleOrdinals, safe_address
assert safe_address(2**53) is None
preview=ActivityPreview()
dock()
observe("Cargo",Count=0)
observe("MarketBuy",Type="gold",Count=4)
for _ in range(2):
    observe("MarketSell",Type="gold",Count=2,TotalSale=200,AvgPricePaid=50,SellPrice=100)
payloads=[row["offlineContractRow"] for row in preview.rows]
assert [row["saleOrdinal"] for row in payloads]==[1,2]
assert payloads[0]["commodity"]=="Gold" and payloads[0]["tradeSourceVerified"]
assert preview.snapshot()["reportingEnabled"] is False
observe("MiningRefined",Type="gold")
observe("MarketSell",Type="gold",Count=1,TotalSale=100,AvgPricePaid=50,SellPrice=100)
assert "offlineContractRow" not in preview.rows[-1]
print("Offline activity row shape and sale ordinal fixtures passed")


# Reporting ownership is explicit, never initiated by a development build.
from unittest.mock import patch
from website_ui import WebsiteDialog
app=Desktop.__new__(Desktop)
app.closed=False
app.reader=object()
app.future=None
app.reporting_owned=False
app.reporting_action=None
app.reporting=Mock()
app.executor=Mock()
app.executor.submit.return_value=Future()
app.reporting_message="disabled"
token="mscout_"+"x"*43
assert not app.request_reporting_start(token,confirmed=True,resume_pending=True)
app.executor.submit.assert_not_called()
with patch("live_reporting.LIVE_RELEASE_ENABLED",True):
    assert not app.request_reporting_start(token,confirmed=False)
    assert not app.request_reporting_start("bad",confirmed=True)
    assert app.request_reporting_start(token,confirmed=True,resume_pending=True)
    assert app.reporting_action[0]=="start"
    args=app.executor.submit.call_args.args
    assert args[1:]==(app.reporting,app.reader,None,token,True)
    assert not app.request_reporting_start(token,confirmed=True)
    assert not app.request_reporting_stop()
    app.reporting_action=None
    app.reporting_owned=True
    app.settings_text=Mock()
    app.change_directory(Path("other"))
    app.settings_text.set.assert_called_once()
    assert app.request_reporting_stop()
    app.reporting.request_stop.assert_called_once()
    assert app.reporting_action[0]=="stop"
# A prior poll result from a different reader must not start capture.
pending=Future()
pending.set_result((object(),{}))
try:
    Desktop._start_reporting(app.reporting,app.reader,pending,token,True)
    raise AssertionError("Stale reader accepted")
except ValueError:
    pass
app.reporting.start.assert_not_called()
panel=WebsiteDialog.__new__(WebsiteDialog)
panel.reporting_available=False
panel.closed=False
panel.future=None
panel.app=Mock()
panel.start_reporting()
panel.app.request_reporting_start.assert_not_called()
panel.reporting_available=True
panel.verified=Mock(return_value=True)
panel.checked_token=token
panel.window=Mock()
panel.status=Mock()
panel.reporting_status=Mock()
with patch("website_ui.messagebox.askyesno",return_value=False,create=True):
    panel.start_reporting()
panel.app.request_reporting_start.assert_not_called()
with patch("website_ui.messagebox.askyesno",return_value=True,create=True):
    panel.start_reporting()
panel.app.request_reporting_start.assert_called_once_with(token,confirmed=True,resume_pending=True)
# A loaded saved token is reverified rather than requiring an extra save,
# and a read-only refresh performs its own identity check.
panel=WebsiteDialog.__new__(WebsiteDialog)
panel.closed=False
panel.future=None
panel.reporting_available=True
panel.save_after_check=panel.start_after_check=False
panel.entry=Mock()
panel.entry.get.return_value=token
panel.store=Mock()
panel.store.load.return_value=(token,"loaded")
panel.worker=Mock()
panel.window=Mock()
panel.status=Mock()
panel.output=Mock()
panel.buttons=[]
panel.section=Mock(return_value="Mission Control")
panel.app=Mock()
panel.scope=Mock(return_value=(1,"Pilot"))
panel.checked_token=panel.checked_scope=panel.checked_at=None
panel.load()
from website_identity import check_identity
panel.worker.submit.assert_called_once_with(check_identity,token)
panel.future=None
panel.worker.reset_mock()
panel.refresh_feed()
from website_feed import fetch_feed
panel.worker.submit.assert_called_once_with(fetch_feed,token,"Pilot")
panel.future=Future()
panel.future.set_result({"status":"commander_mismatch"})
panel.poll()
assert "does not match" in panel.feed_error
panel.output.insert.assert_called_with("1.0",panel.feed_error)
panel.worker.reset_mock()
panel.start_reporting()
assert panel.start_after_check
panel.worker.submit.assert_called_once_with(check_identity,token)
panel.future=Future()
panel.future.set_result({"status":"website_identity_verified","commander":"Pilot"})
panel.reporting_status=Mock()
with patch("website_ui.messagebox.askyesno",return_value=False,create=True):
    panel.poll()
panel.app.request_reporting_start.assert_not_called()
assert panel.verified()
# Reopening a dialog loads the protected credential and refreshes read-only data
# without starting or resuming the independent reporting writer.
panel.future=None
panel.checked_token=panel.checked_scope=panel.checked_at=None
panel.worker.reset_mock()
panel.load(refresh=True)
panel.entry.insert.assert_called_with(0,token)
panel.worker.submit.assert_called_once_with(fetch_feed,token,"Pilot")
panel.app.request_reporting_start.assert_not_called()
print("Desktop reporting release gate, explicit handoff, reader ownership and stop controls passed")


# Separate Raven key storage: never share the website path or DPAPI entropy.
from website_credentials import RavenCredentialStore
with TemporaryDirectory() as directory:
    root=Path(directory)
    codec=lambda raw,protect: bytes(x^0xA5 for x in raw)
    web=CredentialStore(root,codec=codec)
    raven=RavenCredentialStore(root,codec=codec)
    key="fixture-raven-key"
    web.save(token)
    raven.save(key)
    assert web.path!=raven.path and web.load()==(token,"loaded")
    assert raven.load()==(key,"loaded") and key.encode() not in raven.path.read_bytes()
    for invalid in ("","has space","newline\n","x"*513):
        try:
            raven.save(invalid)
            raise AssertionError("Invalid key accepted")
        except ValueError:
            pass
    assert raven.load()==(key,"loaded")
    raven.remove()
    assert web.load()==(token,"loaded") and raven.load()==(None,"missing")
    if os.name=="nt":
        web.remove()
        real_web=CredentialStore(root)
        real_raven=RavenCredentialStore(root)
        real_web.save(token)
        real_raven.save(key)
        assert real_raven.load()==(key,"loaded")
        assert real_web.load()==(token,"loaded")
        # Valid ASCII plaintext alone cannot bypass the separate DPAPI scope.
        real_raven.path.write_bytes(real_web.path.read_bytes())
        assert real_raven.load()[0] is None
        real_raven.remove()
        real_web.remove()

from raven_runtime import RavenWriter
writer=RavenWriter(Mock(),("session","Pilot"),"fixture-key")
writer.executor.shutdown(wait=True)
writer.executor=Mock()
writer.queue.append({"fixture":True})
writer.close()
assert writer.stop.is_set() and not writer.queue and not writer.key
writer.executor.shutdown.assert_called_once_with(wait=True,cancel_futures=True)
print("Separate protected Raven key storage and writer drain safeguards passed")


# Normal-launch local integration restoration is explicitly remembered.
# No automatic network reporting activation, no fresh ledger migration.
from lifecycle import load_integration_restore,save_integration_restore,save_background_preferences,save_preferences,load_preferences,load_background_preferences
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    folder=root/"journals"
    scope={"commander":"Pilot","directory":str(folder.resolve())}
    assert load_integration_restore(root)[0]=={"hud":False,"surveyor":None}
    save_preferences(root,folder)
    save_background_preferences(root,True,True)
    save_integration_restore(root,True,scope)
    assert load_integration_restore(root)[0]=={"hud":True,"surveyor":scope}
    assert load_preferences(root)[0]==folder and load_background_preferences(root)==(True,True)
    try:
        save_integration_restore(root,False,scope)
        raise AssertionError("Invalid restore scope saved")
    except ValueError:
        pass
    app=Desktop.__new__(Desktop)
    app.preferences_root=root
    app.directory=folder
    app.integration_restore=load_integration_restore(root)[0]
    app.restore_pending=True
    app.restore_surveyor_pending=scope
    app.last_snapshot={"observation":{"commander":"Pilot"},"hudCompatibilityReady":False}
    app.future=None
    app.reader=Mock()
    app.reader.reporting_evidence.return_value=True
    app.reader.navigation.system={"address":123}
    app.surveyor_action=None
    app.reporting_action=None
    app.executor=Mock()
    app.settings_text=Mock()
    app.hud_button=Mock()
    app.persistent_surveyor_button=Mock()
    app.hud_bridge=None
    app.connect_hud_bridge=Mock(return_value=False)
    app.restore_integrations()
    app.connect_hud_bridge.assert_not_called()
    app.last_snapshot["hudCompatibilityReady"]=True
    app.restore_integrations()
    app.connect_hud_bridge.assert_called_once()
    app.executor.submit.assert_not_called()
    assert not app.restore_pending and app.restore_surveyor_pending is None
    assert load_integration_restore(root)[0]=={"hud":False,"surveyor":None}
    app.restore_pending=True
    app.restore_surveyor_pending=scope
    app.connect_hud_bridge=Mock(return_value=True)
    app.hud_bridge=Mock()
    app.last_snapshot["observation"]["commander"]="Other"
    app.restore_integrations()
    app.executor.submit.assert_not_called()
    app.restore_surveyor_pending=scope
    app.last_snapshot["observation"]["commander"]="Pilot"
    app.reader.reporting_evidence.return_value=False
    app.restore_integrations()
    assert app.restore_surveyor_pending==scope
    app.executor.submit.assert_not_called()
    app.reader.reporting_evidence.return_value=True
    app.reader.navigation.system={}
    app.restore_integrations()
    assert app.restore_surveyor_pending==scope
    app.executor.submit.assert_not_called()
    app.reader.navigation.system={"address":123}
    app.restore_integrations()
    app.executor.submit.assert_called_once_with(app._change_surveyor,app.reader,None,root,True,scope)
    assert app.restore_surveyor_pending is None
    # Cancelling the remembered HUD connection leaves independent Surveyor pending.
    app.hud_bridge=None
    app.restore_pending=True
    app.restore_surveyor_pending=scope
    app.toggle_hud_bridge()
    assert not app.restore_pending and app.restore_surveyor_pending==scope
    assert load_integration_restore(root)[0]=={"hud":False,"surveyor":None}
    # Restore worker will not create a ledger if the existing file disappears.
    reader=Mock()
    reader.directory=folder
    reader.observation.commander="Pilot"
    try:
        Desktop._change_surveyor(reader,None,root,True,scope)
        raise AssertionError("Automatic Surveyor migration accepted")
    except PermissionError:
        pass
from lifecycle import load_surveyor_startup,save_surveyor_startup
from surveyor_migration import destination,legacy_path
with TemporaryDirectory() as tmp:
    root=Path(tmp)/"Standalone"
    folder=root/"journals"
    scope={"commander":"Pilot","directory":str(folder.resolve())}
    assert load_surveyor_startup(root)=={"enabled":True,"scope":None}
    app.preferences_root=root
    app.directory=folder
    app.restore_pending=False
    app.restore_surveyor_pending={}
    app.hud_bridge=None
    app.integration_restore={"hud":False,"surveyor":None}
    app.surveyor_action=None
    app.executor.reset_mock()
    app.last_snapshot={"observation":{"commander":"Pilot"},"hudCompatibilityReady":True}
    app.restore_integrations()
    app.executor.submit.assert_called_once_with(app._change_surveyor,app.reader,None,root,True,scope,True)
    assert app.surveyor_remember and app.restore_surveyor_pending is None
    save_surveyor_startup(root,False)
    assert load_surveyor_startup(root)=={"enabled":False,"scope":None}
    save_integration_restore(root,True,scope)
    assert load_surveyor_startup(root)=={"enabled":False,"scope":None}
    save_surveyor_startup(root,True,scope)
    assert load_surveyor_startup(root)=={"enabled":True,"scope":scope}
    save_integration_restore(root,False)
    assert load_surveyor_startup(root)=={"enabled":True,"scope":scope}
    # Legacy copy needs explicit action; no new ledger or migration.
    source=legacy_path(root)
    source.parent.mkdir(parents=True)
    source.write_bytes(b"legacy fixture")
    app.restore_surveyor_pending={}
    app.surveyor_action=None
    app.executor.reset_mock()
    app.restore_integrations()
    app.executor.submit.assert_not_called()
    assert app.surveyor_startup_issue=="import_required"
    assert source.read_bytes()==b"legacy fixture" and not destination(root).exists()
    # Cancelling pending Surveyor alone persists the opt-out.
    app.restore_surveyor_pending={}
    app.closed=False
    assert app.request_deck_surveyor(False)
    assert load_surveyor_startup(root)=={"enabled":False,"scope":None}
# Actual reader + SQLite worker: no Cargo event, no HUD or network writer.
from shadow_surveyor import ShadowSurveyor
from journal_reader import JournalReader
with TemporaryDirectory() as tmp:
    root=Path(tmp)/"Standalone"
    folder=Path(tmp)/"Journals"
    folder.mkdir()
    log=folder/"Journal.2026-12-13T120000.01.log"
    def current(kind,**fields):
        return json.dumps({"timestamp":datetime.now(timezone.utc).isoformat(),"event":kind,**fields})+"\n"
    log.write_text(current("Fileheader",gameversion="4.0",part=1)
        +current("LoadGame",Commander="Pilot",GameMode="Solo",Ship="sidewinder",ShipID=42)
        +current("Location",StarSystem="Diaba",SystemAddress=123),encoding="utf-8")
    shadow=ShadowSurveyor()
    try:
        reader=JournalReader(folder,shadow_surveyor=shadow)
        scope={"commander":"Pilot","directory":str(folder.resolve())}
        assert not reader.reporting_evidence(reader.poll())
        try:
            Desktop._change_surveyor(reader,None,root,True,scope,True)
            raise AssertionError("Automatic historical activation")
        except PermissionError:
            pass
        assert not destination(root).exists()
        with log.open("a",encoding="utf-8") as stream:
            stream.write(current("Music",MusicTrack="NoTrack"))
        assert reader.reporting_evidence(reader.poll())
        source=legacy_path(root)
        source.parent.mkdir(parents=True)
        source.write_bytes(b"legacy")
        try:
            Desktop._change_surveyor(reader,None,root,True,scope,True)
            raise AssertionError("Automatic legacy import")
        except PermissionError:
            pass
        assert source.read_bytes()==b"legacy" and not destination(root).exists()
        source.unlink()
        _,result=Desktop._change_surveyor(reader,None,root,True,scope,True)
        assert result["persistentSurveyor"]["status"] in ("active","current_system_unavailable")
        assert destination(root).is_file()
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(destination(root))) as db:
            assert db.execute("SELECT COUNT(*) FROM events").fetchone()==(0,)
        _,result=Desktop._change_surveyor(reader,None,root,False)
        assert result["persistentSurveyor"]["status"]=="stopped"
        _,result=Desktop._change_surveyor(reader,None,root,True,scope)
        assert result["persistentSurveyor"]["status"] in ("active","current_system_unavailable")
    finally:
        shadow.close()
print("Remembered local integration scope, cancellation, occupied-port blocker and no automatic migration passed")


# Command dashboard projection never confuses missing evidence with healthy
# connections or empty report queues.
from operations_view import project
v=project(None,None)
assert v["pending"]=="—" and v["health"][0]=="WAITING FOR JOURNAL"
snap={"status":"observed","unread":False,"hudCompatibilityReady":True,
      "observation":{"commander":"Pilot","system":"Diaba","last_event":"FSDJump"},
      "inventory":{"ship":{"ShipName":"Albatross","CargoCapacity":1234},"cargo":{"count":500}},
      "dashboardOutbox":{"status":"review_required","states":{"pending":2,"review":1,"acknowledged":4,"operator_abandoned":1}},
      "persistentSurveyor":{"status":"active","data":{"knownBodies":8,"personallyMappedBodies":3}},
      "miningSession":{"status":"active","refinedTons":200,"refinedPerHour":150}}
bridge={"colonization":{"connected":True,"reportingEnabled":False},"siteFeedStatus":{"ok":True},
        "updatedAt":datetime.now(timezone.utc).isoformat(),
        "siteFeed":{"navigationRoute":{"id":"12345678-1234-1234-1234-123456789012","ship":"Albatross",
        "source":"Diaba","destination":"Destination","autoCopy":True,"activatedAt":datetime.now(timezone.utc).isoformat(),
        "waypoints":[{"system":"Diaba"},{"system":"Next"},{"system":"Destination"}]}},
        "navigation":{"active":True,"routeId":"12345678-1234-1234-1234-123456789012",
        "waypointIndex":0,"destination":"Destination","nextSystem":"Next","remainingTargets":3}}
v=project(snap,bridge,bridge_open=True,reporting_capable=True,age=1)
assert v["commander"]=="Pilot" and v["cargo"]=="500 t"
assert (v["pending"],v["review"],v["acknowledged"])==("2","1","4")
assert v["health"][0]=="ATTENTION REQUIRED"
services={r["label"]:r for r in v["services"]}
assert services["HUD bridge"]["state"]=="Serving" and "unverified" in services["HUD bridge"]["detail"]
assert services["Website reporting"]["state"]=="Not started" and services["Raven Colonial"]["state"]=="Read-only"
# Startup restoration has separate presentation from active delivery, and
# a terminal identity failure remains visible after its receipt is consumed.
for status,pending,expected,tone in (
    ("checking",True,"Restoring","muted"),
    ("retry_scheduled",True,"Retry scheduled","muted"),
    ("review",True,"Review","warn"),
    ("review",False,"Review","warn"),
):
    restoring={**snap,"websiteRestorePending":pending,"websiteRestoreStatus":status}
    row=next(r for r in project(restoring,bridge,bridge_open=True,reporting_capable=True,age=1)["services"] if r["label"]=="Website reporting")
    assert (row["state"],row["tone"])==(expected,tone)
    if status=="retry_scheduled":assert "no uploads started" in row["detail"]
# Distinguish an ordinary retry or owned network attempt from a genuinely
# uncertain persisted sending receipt after a stopped/interrupted process.
runtime={"reportingEnabled":True,"status":"capturing","deliveryInFlight":True,"receipts":{"deferred":1,"sending":1,"acknowledged":4},
         "outboxStates":{"pending":2,"deferred":1,"sending":1,"acknowledged":4}}
retry_snap={**snap,"reportingRuntime":runtime}
retry_view=project(retry_snap,bridge,bridge_open=True,reporting_capable=True,age=1)
assert (retry_view["pending"],retry_view["review"],retry_view["acknowledged"])==("4","0","4")
website_row=next(r for r in retry_view["services"] if r["label"]=="Website reporting")
assert website_row["state"]=="Retry scheduled" and website_row["tone"]=="muted"
assert "No manual resend" in website_row["recovery"]
assert "retry automatically" in Desktop.format_reporting(runtime)
from command_deck_model import frame as retry_deck_frame
assert next(r for r in retry_deck_frame(retry_snap,bridge,age=1,reporting_capable=True)["services"] if r["label"]=="Website reporting")["state"]=="Retry scheduled"
stopped={**snap,"dashboardOutbox":{"status":"review_required","states":runtime["outboxStates"]}}
stopped_view=project(stopped,bridge,bridge_open=True,reporting_capable=True,age=1)
assert (stopped_view["pending"],stopped_view["review"])==("3","1")
uncertain_view=project({**retry_snap,"reportingRuntime":{**runtime,"deliveryInFlight":False}},
                      bridge,bridge_open=True,reporting_capable=True,age=1)
assert (uncertain_view["pending"],uncertain_view["review"])==("3","1")
recovered={**runtime,"deliveryInFlight":False,"receipts":{"acknowledged":8},"outboxStates":{"acknowledged":8}}
recovered_view=project({**snap,"reportingRuntime":recovered},bridge,bridge_open=True,reporting_capable=True,age=1)
assert (recovered_view["pending"],recovered_view["review"])==("0","0")
assert next(r for r in recovered_view["services"] if r["label"]=="Website reporting")["state"]=="Active"
assert "retry automatically" not in Desktop.format_reporting(recovered)
for raven,state,tone in (
    ({"connected":True,"reportingEnabled":True,"deliveryPending":True,"reportQueue":1},"Armed","good"),
    ({"connected":True,"reportingEnabled":True,"reportError":"Progress not yet verified"},"Armed","warn"),
    ({"connected":True,"reportingEnabled":False,"reportError":"Uncertain response"},"Review","warn"),
    ({"connected":True,"reportingEnabled":False,"deliveryPending":True},"Read-only","muted"),
):
    row=next(r for r in project(snap,{**bridge,"colonization":raven},bridge_open=True,age=1)["services"] if r["label"]=="Raven Colonial")
    assert row["state"]==state and row["tone"]==tone
waiting={**snap,"ravenUpdateRestore":"waiting","reportingRuntime":{"shipTelemetry":{
    "enabled":True,"status":"waiting_for_current_ship","waitingReason":"cargo"}}}
rows={r["label"]:r for r in project(waiting,bridge,bridge_open=True,age=1)["services"]}
assert rows["Raven Colonial"]["state"]=="Restoring"
for game_status,expected,tone in (("waiting","Restoring","muted"),("review","Review","warn")):
    row=next(r for r in project({**snap,"hudCompatibilityReady":False,"ravenGameRestore":game_status},None,age=1)["services"] if r["label"]=="Raven Colonial")
    assert row["state"]==expected and row["tone"]==tone
assert "cargo weight" in rows["Scout Link"]["detail"]
# An active opt-in is distinct from fresh ship telemetry. Both Dashboard and
# Connections consume the same service projection. Real failures remain
# distinct from ordinary vehicle standby, and stale frames cannot show live.
for context,expected in (("srv","SRV standby"),("on_foot","On-foot standby"),("other_vehicle","Vehicle standby"),(None,"Awaiting ship update")):
    projection={**snap,"reportingRuntime":{"reportingEnabled":True,"shipTelemetry":{
        "enabled":True,"active":True,"status":"stored","vehicleContext":context,
        "resumePending":True,"lastStoredAt":"2026-12-15T16:00:00+00:00"}}}
    row=next(r for r in project(projection,bridge,age=1)["services"] if r["label"]=="Scout Link")
    assert row["state"]==expected and row["tone"]=="muted"
    assert row["evidence"]=="2026-12-15 16:00:00 UTC"
    assert "resumes automatically" in row["recovery"]
    from command_deck_model import frame as _link_frame
    assert next(r for r in _link_frame(projection,bridge,age=1)["services"] if r["label"]=="Scout Link")["state"]==expected
    assert next(r for r in project(projection,bridge,age=10)["services"] if r["label"]=="Scout Link")["state"]!=expected
projection["reportingRuntime"]["shipTelemetry"].update(active=False,vehicleContext="srv")
assert next(r for r in project(projection,bridge,age=1)["services"] if r["label"]=="Scout Link")["state"]=="Paused"
projection["reportingRuntime"]["shipTelemetry"].update(active=True,status="telemetry_unavailable")
assert "needs review" in next(r for r in project(projection,bridge,age=1)["services"] if r["label"]=="Scout Link")["detail"]
rows={r["label"]:r for r in project({**waiting,"ravenUpdateRestore":"scope_changed"},bridge,bridge_open=True,age=1)["services"]}
assert rows["Raven Colonial"]["state"]=="Review" and "changed" in rows["Raven Colonial"]["detail"]
assert v["mining"][1]=="200 t" and v["exploration"][1]=="8" and v["navigation"][1]=="Next"
assert project({**snap,"dashboardOutbox":{"status":"unavailable","states":{}}},None,age=1)["pending"]=="—"
assert project(snap,bridge,age=10)["commander"]=="Commander not observed"
assert project(snap,bridge,age=10)["navigation"][1]=="—"
stale_bridge={**bridge,"updatedAt":(datetime.now(timezone.utc)-timedelta(seconds=360)).isoformat()}
stale_view=project(snap,stale_bridge,age=1)
assert stale_view["navigation"][1]=="—"
assert next(r for r in stale_view["services"] if r["label"]=="Navigation")["state"]=="Unverified"
from command_deck_model import frame as deck_frame
assert deck_frame(snap,stale_bridge,age=1)["navigation"][1]=="—"
assert deck_frame(snap,bridge,age=1)["navigation"][1]=="Next"
# The actual desktop handoff must preserve enough read-only route evidence
# to verify the next waypoint in both native Scout and Command Deck, without
# handing the full site feed or credentials to a display.
from operations_view import dashboard_bridge_view
source={**bridge,"credential":"not-display","siteFeed":{**bridge["siteFeed"],"mission":{"private":"omit"},"viewer":{"userId":"omit"}}}
detached=dashboard_bridge_view(source,True)
assert set(detached["siteFeed"])=={"navigationRoute"} and "credential" not in detached
assert detached["hudReceiptConfirmed"] and detached["navigation"] is not source["navigation"]
assert project(snap,detached,age=1)["navigation"][1]=="Next"
assert deck_frame(snap,detached,age=1)["navigation"][1]=="Next"
assert project(snap,dashboard_bridge_view(stale_bridge,True),age=1)["navigation"][1]=="—"
mismatch={**bridge,"navigation":{**bridge["navigation"],"nextSystem":"Wrong"}}
assert deck_frame(snap,dashboard_bridge_view(mismatch,True),age=1)["navigation"][1]=="—"

assert project({**snap,"hudCompatibilityReady":False},bridge,age=1)["mining"][1]=="—"
snap["reportingRuntime"]={"reportingEnabled":True,"outboxStates":{"acknowledged":5},"shipTelemetry":{"status":"stored"}}
assert {r["label"]:r["state"] for r in project(snap,bridge,age=1,reporting_capable=True)["services"]}["Website reporting"]=="Active"
assert {r["label"]:r["state"] for r in project(snap,bridge,age=1,reporting_capable=True,reporting_action="stop")["services"]}["Website reporting"]=="Stopping"
assert {r["label"]:r["state"] for r in project(snap,bridge,age=1,reporting_capable=False)["services"]}["Website reporting"]=="Read-only build"
print("Command dashboard truthful health, report queue, stale data and gameplay metrics fixtures passed")

# Recovery guidance stays local, conservative and evidence-scoped.
from operations_view import timestamp
def service_map(v):
    return {s["label"]:s for s in v["services"]}
t="2026-12-15T16:00:00+00:00"
clean={**snap,"observation":{**snap["observation"],"timestamp":t}}
qualified={**bridge,"siteFeedStatus":{"ok":True,"updatedAt":t},
    "colonization":{"connected":True,"requirementsObservedAt":t}}
s=service_map(project(clean,qualified,bridge_open=True,age=1))
assert s["Journal"]["evidence"]=="2026-12-15 16:00:00 UTC"
assert s["Squadron feed"]["evidence"]==s["Raven Colonial"]["evidence"]==s["Journal"]["evidence"]
assert timestamp("2026-12-15T16:00:00") is None and timestamp("not a timestamp") is None
s=service_map(project(clean,{"siteFeedStatus":{"ok":False,"updatedAt":t,"error":"tls_failed"},
    "colonization":{"connected":True,"stale":True,"requirementsObservedAt":t}},bridge_open=True,age=1))
assert "do not bypass TLS" in s["Squadron feed"]["recovery"]
assert s["Squadron feed"]["evidence"]==s["Raven Colonial"]["evidence"]=="—"
s=service_map(project(clean,qualified,bridge_open=True,age=10))
assert all(row["evidence"]=="—" for row in s.values())
s=service_map(project(clean,None,age=1,restore_pending=True))
assert "Saved connection" in s["HUD bridge"]["recovery"]
s=service_map(project({**clean,"hudCompatibilityReady":False},None,age=1))
assert s["Surveyor"]["state"]=="Waiting"
s=service_map(project(clean,{"siteFeedStatus":{"ok":False,"error":"invalid_or_revoked"}},bridge_open=True,age=1))
assert "verify your standalone token" in s["Squadron feed"]["recovery"]
assert s["Squadron feed"]["state"]=="Review"
for error,refreshing,label in (("not_started",True,"Refreshing"),("credential_missing",False,"Not configured"),
                              ("commander_mismatch",False,"Review"),("tls_failed",False,"Unavailable")):
    row=service_map(project(clean,{"siteFeedStatus":{"ok":False,"error":error,"refreshing":refreshing}},bridge_open=True,age=1))["Squadron feed"]
    assert row["state"]==label and row["evidence"]=="—"

s=service_map(project({**clean,"reportingRuntime":{"outboxStates":{"review":1}}},None,age=1,reporting_capable=True))
assert "Do not resend" in s["Website reporting"]["recovery"]
assert project({**clean,"persistentSurveyor":{"status":"ledger_unavailable"}},None,age=1)["health"][0]=="ATTENTION REQUIRED"
print("Command recovery guidance, evidence timestamps, safe transitions and stale data passed")

# Commander Activity is a local bounded journal view, never an upload ledger.
from activity_history import session_view,history_view,recover
from inventory import stamp
from journal_reader import JournalReader
from shadow_surveyor import ShadowSurveyor
when="2026-12-14T12:00:00Z"
preview={"rows":[
    {"event":"MarketSell","timestamp":when,"status":"candidate","profit":2000,"system":"Diaba",
     "offlineContractRow":{"secret":"not projected"}},
    {"event":"MarketSell","timestamp":when,"status":"cargo_origin_unverified","profit":9000},
    {"event":"RedeemVoucher","timestamp":when,"status":"candidate","amount":500},
    {"event":"ColonisationContribution","timestamp":when,"status":"candidate",
     "contributions":[{"commodity":"steel","amount":5},{"commodity":"titanium","amount":8}]},
    {"event":"ColonisationConstructionDepot","timestamp":when,"status":"depot_observation"},
    {"event":"MissionCompleted","timestamp":when,"status":"mission_origin_unverified"}],
    "omitted":2}
view=session_view(preview,"current")
assert view["totals"]["Trade"]=={"count":2,"qualifiedValue":2000}
assert view["totals"]["Combat"]["qualifiedValue"]==500
assert view["totals"]["Colonization"]["qualifiedValue"]==13
assert view["totals"]["Missions"]["count"]==1 and view["omitted"]==2
assert view["rows"][1]["value"] is None and "offlineContractRow" not in view["rows"][0]
assert history_view({"status":"observed","unread":True},"current",[]) is None
assert history_view({"status":"observed","unread":False,"activityPreview":{"gapObserved":True}},"current",[]) is None

with TemporaryDirectory() as directory:
    root=Path(directory)
    def write_session(filename,commander,t,closed):
        records=[
            {"event":"Fileheader","part":1,"gameversion":"4.0"},
            {"event":"LoadGame","Commander":commander,"GameMode":"Solo","Ship":"Type8"},
            {"event":"Location","StarSystem":"Diaba","SystemAddress":123},
            {"event":"Docked","StationName":"Port","StationType":"Coriolis","MarketID":42,"StationFaction":{"Name":"Faction"}},
            {"event":"RedeemVoucher","Type":"bounty","Amount":500,"Faction":"Faction"}]
        if closed:
            records.append({"event":"Shutdown"})
        path=root/filename
        path.write_text("".join(json.dumps({**e,"timestamp":t})+"\\n" for e in records).replace("\\n","\n"),encoding="utf-8")
        return path
    write_session("Journal.2026-12-13T120000.01.log","Other","2026-12-13T12:00:00Z",True)
    write_session("Journal.2026-12-14T120000.01.log","Pilot",when,True)
    latest=write_session("Journal.2026-12-15T120000.01.log","Pilot","2026-12-15T12:00:00Z",False)
    archive=[]
    seed,state=recover(root,latest,"Pilot","4.0",stamp("2026-12-15T12:00:00Z"),archive=archive)
    assert len(archive)==1 and archive[0]["closed"] and archive[0]["totals"]["Combat"]["qualifiedValue"]==500
    shadow=ShadowSurveyor()
    try:
        reader=JournalReader(root,shadow_surveyor=shadow)
        snap=reader.poll()
        history=snap["commanderActivity"]
        assert history["commander"]=="Pilot" and len(history["sessions"])==2
        assert not history["sessions"][0]["closed"] and history["sessions"][1]["closed"]
        write_session("Journal.2026-12-15T130000.01.log","Other","2026-12-15T13:00:00Z",False)
        snap=reader.poll()
        assert snap["commanderActivity"]["commander"]=="Other"
        assert all(s["session"]!="Journal.2026-12-14T120000" for s in snap["commanderActivity"]["sessions"])
    finally:
        shadow.close()
print("Personal activity projection, bounded prior-session recovery and commander isolation passed")

# Personal refinery and biology events cannot enter the activity report queue.
from activity_preview import ActivityPreview
a=ActivityPreview()
def personal(kind,**fields):
    a.observe("Pilot",{"event":kind,"timestamp":"2026-12-14T12:00:00Z",**fields})
personal("MiningRefined",Type="platinum")
assert not a.personal_rows
personal("LoadGame",Commander="Pilot")
personal("Location",StarSystem="Diaba",SystemAddress=123)
personal("MiningRefined",Type="platinum",Type_Localised="Platinum")
personal("MiningRefined",Type="platinum",Count=2)
personal("CollectCargo",Type="platinum",Count=90)
personal("MiningRefined",Type="platinum",Count=True)
personal("Docked",StationName="Port",StationType="Coriolis",MarketID=42,StationFaction={"Name":"Faction"})
personal("SellOrganicData",BioData=[{"Value":100,"Bonus":400},{"Value":200,"Bonus":0}])
personal("SellOrganicData",BioData=[{"Value":100,"Bonus":400},{"Value":200}])
assert not a.rows and not a.counts and a.ordinal==0
s=session_view(a.snapshot(),"current")
assert s["totals"]["Mining"]=={"count":3,"qualifiedValue":3}
assert s["totals"]["Exobiology"]=={"count":2,"qualifiedValue":700}
bio=next(row for row in s["rows"] if row["category"]=="Exobiology" and row["value"] is not None)
assert (bio["base"],bio["bonus"])==(300,400)
assert a.snapshot(True)["personalRows"]==[]
assert all("offlineContractRow" not in row for row in a.personal_rows)
personal("Shutdown")
personal("MiningRefined",Type="platinum")
assert len(a.personal_rows)==5
a.reset()
assert not a.personal_rows and not a.personal_omitted
print("Separate personal refinery, biological sale evidence and reporting isolation passed")

# Long-term statistics use all qualified observations from each stable closed
# session, not the last 300 timeline rows or the active journal.
from activity_statistics import scan,summarize
from datetime import datetime,timezone
with TemporaryDirectory() as directory:
    root=Path(directory)
    def make(name,day,owner="Pilot",closed=True,amount=1,repeat=1):
        records=[{"event":"Fileheader","part":1,"gameversion":"4.0"},
                 {"event":"LoadGame","Commander":owner},
                 {"event":"Location","StarSystem":"Diaba","SystemAddress":123}]
        records.extend({"event":"MiningRefined","Type":"platinum","Count":amount} for _ in range(repeat))
        if closed:
            records.append({"event":"Shutdown"})
        (root/name).write_text("".join(json.dumps({**e,"timestamp":day+"T12:00:00Z"})+"\n" for e in records),encoding="utf-8")
    make("Journal.2026-10-20T120000.01.log","2026-10-20",amount=5)
    make("Journal.2026-12-12T120000.01.log","2026-12-12",repeat=350)
    make("Journal.2026-12-13T120000.01.log","2026-12-13",owner="Other",amount=99)
    make("Journal.2026-12-14T120000.01.log","2026-12-14",closed=False,amount=99)
    make("Journal.2026-12-15T120000.01.log","2026-12-15",amount=99)
    now=datetime(2026,12,15,18,tzinfo=timezone.utc)
    result=scan(root,"Journal.2026-12-15T120000","Pilot","4.0",now=now)
    assert result["sessions"]==2 and result["skipped"]==2
    assert summarize(result,7)["Mining"]=={"count":350,"qualifiedValue":350}
    assert summarize(result,30)["Mining"]["qualifiedValue"]==350
    assert summarize(result,90)["Mining"]=={"count":351,"qualifiedValue":355}
    assert summarize(result,90)["Combat"]["qualifiedValue"] is None
    try:
        scan(root,"Journal.2026-12-15T120000","Pilot","4.0",now=now,cancelled=lambda:True)
        raise AssertionError("Cancelled scan returned results")
    except InterruptedError:
        pass
print("Long-term closed-session statistics, retained-row independence and cancellation passed")

# Routine Deck actions must never reveal the recovery dashboard.
app=Mock()
app.deck_hidden=True
app.hud_bridge=object()
app.restore_pending=False
with patch("command_deck_dialogs.deck_work_area",return_value=(-1920,0,0,1040)),patch("command_deck_dialogs.present") as present,patch("command_deck_dialogs.prompt",return_value=False) as prompt:
    assert Desktop.open_deck_dialog(app,"website_dialog")
    app.show_website.assert_called_once_with()
    present.assert_called_once_with(app.website_dialog.window,(-1920,0,0,1040))
    app.show_window.assert_not_called()
    app.root.deiconify.assert_not_called()
    assert Desktop.open_deck_dialog(app,"hud_control")
    app.toggle_hud_bridge.assert_not_called()
    prompt.return_value=True
    assert Desktop.open_deck_dialog(app,"hud_control")
    app.toggle_hud_bridge.assert_called_once()
    assert callable(app.toggle_hud_bridge.call_args.kwargs["confirm"])
    assert callable(app.toggle_hud_bridge.call_args.kwargs["warn"])
print("Dedicated Deck dialog presentation and explicit bridge confirmation passed")

# Owner telemetry may toggle without stopping the existing report capture.
from live_reporting import ReportingWorker
with TemporaryDirectory() as folder:
    reporting=ReportingWorker(Path(folder))
    transport=Mock(admin=True)
    capture=Mock(active=True,send_blocked=False,transport=transport)
    capture._delivery_allowed.return_value=True
    capture.summary.return_value={}
    reporting.capture=capture
    with patch("ship_link.TelemetryPublisher") as factory:
        telemetry=factory.return_value
        assert reporting.set_ship_telemetry(True)["shipTelemetry"]["enabled"]
        assert reporting.capture is capture and reporting.telemetry is telemetry
        reporting.set_ship_telemetry(True)
        factory.assert_called_once_with(transport)
        assert not reporting.set_ship_telemetry(False)["shipTelemetry"]["enabled"]
        telemetry.close.assert_called_once_with()
        assert reporting.capture is capture
        for block,admin in ((True,True),(False,False)):
            capture.send_blocked=block
            transport.admin=admin
            try:
                reporting.set_ship_telemetry(True)
                raise AssertionError("Non-owner or blocked telemetry activated")
            except PermissionError:
                pass
        factory.assert_called_once_with(transport)
print("Scout Link changes share one existing owner and do not restart capture")

# Idle display data survives hours without refreshing any operational authority.
from hud_observation import ship_display,dashboard_projection,HudObservation
from datetime import timedelta
now=datetime.now(timezone.utc)
old=(now-timedelta(hours=2)).isoformat()
loaded=(now-timedelta(hours=3)).isoformat()
dash={"status":"observed","timestamp":old,"Flags":(1<<24)|(1<<3),"Flags2":0,
      "fuel":{"FuelMain":10,"FuelReservoir":.4},"cargo":8,"pips":[2,2,2]}
ship={"shipId":42,"cargoCapacity":100,"fuelCapacity":32,"fuelReserveCapacity":.5}
snap={"dashboard":dash,"hudObservation":{"loadAt":loaded,"dashboardInvalidatedAt":loaded},
      "inventory":{"mainShipDashboard":dash}}
shown=ship_display(snap,ship,None,now=now)
assert shown["fuelMain"]==10 and shown["cargo"]==8 and shown["lastObserved"]
assert dashboard_projection(snap,ship,None,now=now) is None
assert ship_display({**snap,"dashboard":{"status":"invalid"}},ship,None,now=now)==shown
assert ship_display({**snap,"hudObservation":{"loadAt":loaded,"dashboardInvalidatedAt":now.isoformat()}},ship,None,now=now) is None
assert ship_display({**snap,"dashboard":{**dash,"Flags":1<<26}},ship,None,now=now) is None
fresh_dash={**dash,"timestamp":now.isoformat(),"cargo":0}
shown_new=ship_display({**snap,"dashboard":fresh_dash},ship,None,now=now)
assert shown_new["cargo"]==0 and not shown_new["lastObserved"]
print("Idle ship display retained; fresh telemetry, context invalidation and actual updates remain distinct")

# Ordinary station purchases do not consume Raven reporting queue or network
# budget. Carrier and construction events still reach the exact market guard.
obs=types.SimpleNamespace(commander="Pilot",system="Diaba")
nav=types.SimpleNamespace(system={"name":"Diaba","address":"123"})
hud=HudObservation()
hud.station={"marketId":"42","type":"Coriolis"}
event={"event":"MarketBuy","MarketID":42,"timestamp":now.isoformat(),"Type":"steel","Count":100}
hud.observe(event,obs,nav,live_append=True,now=now)
assert hud.raven_seq==0
hud.station={"marketId":"42","type":"FleetCarrier"}
hud.observe(event,obs,nav,live_append=True,now=now)
assert hud.raven_seq==1
hud.station={"marketId":"42","type":"Coriolis"}
hud.observe({**event,"event":"ColonisationContribution"},obs,nav,live_append=True,now=now)
assert hud.raven_seq==2
hud.station={"marketId":"42","type":"NewUnknownStation"}
hud.observe(event,obs,nav,live_append=True,now=now)
assert hud.raven_seq==3

# Preflight-only retries must never retry actual Raven delivery mutations.
from raven_runtime import RavenWriter,RavenRuntime,CONFIRM_TIMEOUT_MESSAGE
from unittest.mock import patch
class FixtureRavenError(Exception): pass
class FixtureClient:
    calls=[]
    failures=2
    post_failure=False
    get_error="HTTP 503"
    def __init__(self,key): self.key=key
    def request(self,path,method="GET",body=None,missing=None):
        FixtureClient.calls.append(method)
        if method=="GET" and FixtureClient.failures>0:
            FixtureClient.failures-=1
            raise FixtureRavenError(FixtureClient.get_error)
        if method=="POST" and FixtureClient.post_failure:
            raise FixtureRavenError("HTTP 503")
        return []
def fake_report(client,*args,**kwargs):
    client.request("/api/fixture")
    client.request("/api/fixture",method="POST",body={})
    return "sent"
module=types.SimpleNamespace(RavenClient=FixtureClient,RavenSyncError=FixtureRavenError,report_live_event=fake_report)
writer=RavenWriter(module,("session","Pilot"),"fixture-key")
row={"commander":"Pilot","market":"42","system":"Diaba","entry":{"timestamp":now.isoformat()}}
try:
    with patch("raven_runtime.RAVEN_WRITE_RELEASE_ENABLED",True),patch.object(writer.stop,"wait",return_value=False):
        assert writer._send(row,"fixture-key")=="sent"
        assert FixtureClient.calls==["GET","GET","GET","POST"]
        FixtureClient.calls.clear();FixtureClient.post_failure=True
        assert writer._send(row,"fixture-key")=="uncertain"
        assert FixtureClient.calls==["GET","POST"]
        FixtureClient.calls.clear();FixtureClient.failures=1;FixtureClient.get_error="HTTP 403"
        assert writer._send(row,"fixture-key")=="preflight_auth"
        assert FixtureClient.calls==["GET"]
        FixtureClient.calls.clear();FixtureClient.failures=9;FixtureClient.get_error="HTTP 429"
        assert writer._send(row,"fixture-key")=="preflight_busy"
        assert FixtureClient.calls==["GET"]*4
finally:
    writer.close()

# Confirm only after related observations settle and the writer drains. Retain
# targets through a 60s timeout; a later authoritative read can still resolve it.
with TemporaryDirectory() as folder:
    clock=[0.]
    module=types.SimpleNamespace(report_target_verified=lambda data,target:data.get("need")==target)
    rr=RavenRuntime(Path(folder),module=module,fetcher=Mock(),clock=lambda:clock[0])
    try:
        rr.targets=[50];rr.preview_started=rr.preview_changed_at=0.
        rr.preview={"need":50}
        rr.preview_base={"snapshot":{"need":100}}
        cache={"snapshot":{"need":50}}
        rr.writer=types.SimpleNamespace(future=Future(),queue=[])
        clock[0]=2;rr._reconcile_preview(cache)
        assert rr.preview is not None and rr.targets
        clock[0]=6;rr._reconcile_preview(cache)
        assert rr.preview is not None and rr.targets
        rr.writer.future=None
        # A later related event restarts only the quiet window and confirmation
        # deadline; it does not change the reporting permission.
        rr.preview_changed_at=5
        rr._reconcile_preview(cache)
        assert rr.preview is not None
        clock[0]=10;rr._reconcile_preview(cache)
        assert rr.preview is None and not rr.targets and not rr.preview_error
        rr.targets=[20];rr.preview_started=rr.preview_changed_at=10
        rr.preview={"need":20};rr.preview_base=cache
        clock[0]=69;rr._reconcile_preview(cache)
        assert rr.preview is not None and not rr.preview_error
        clock[0]=70;rr._reconcile_preview(cache)
        assert rr.preview is None and rr.targets==[20] and rr.preview_error==CONFIRM_TIMEOUT_MESSAGE
        rr._reconcile_preview({"snapshot":{"need":20}})
        assert not rr.targets and not rr.preview_error
    finally:
        rr.writer=None
        rr.close()
print("Raven two-delivery confirmation, unrelated market filtering, safe retries and uncertain-write protection passed")
