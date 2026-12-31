"""Public EDDN collection tests. Every transport is fake; no live POST."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from datetime import datetime, timezone, timedelta
import time
import threading
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from eddn_reporting import EddnReporter, EddnCollector, market_rows, station_items, MAX_QUEUE
from journal_reader import JournalReader

def ts(delta=0):
    return (datetime.now(timezone.utc)+timedelta(seconds=delta)).isoformat().replace("+00:00","Z")

def event(kind, **fields):
    return {"event":kind,"timestamp":ts(),**fields}

def wait_for(check):
    deadline=time.monotonic()+2
    while not check() and time.monotonic()<deadline:
        time.sleep(.01)
    assert check()

for status in (400,426,413,429,503):
    with TemporaryDirectory() as temp:
        calls=[]
        reporter=EddnReporter(Path(temp),capable=True,transport=lambda message:(calls.append(message) or status))
        assert reporter.scope() is None
        assert reporter.set_enabled(True)
        reporter.enqueue("journal/1",{"timestamp":ts()},"4.0","build",reporter.scope())
        wait_for(lambda:len(calls)==1 and reporter.view()["status"]!="Sending community observation")
        assert reporter.view()["pending"]==(1 if status in (429,503) else 0)
        assert reporter.view()["sent"]==0
        reporter.set_enabled(False)
        assert reporter.view()["pending"]==0
        reporter.close()

with TemporaryDirectory() as temp:
    root=Path(temp)
    calls=[]
    reporter=EddnReporter(root,capable=True,transport=lambda message:(calls.append(message) or 200))
    assert not reporter.view()["enabled"]
    reporter.set_enabled(True)
    ident=reporter.ident
    assert EddnReporter(root,capable=True,transport=lambda _:200).ident==ident
    assert EddnReporter(root,capable=False).scope() is None
    path=root/("Journal."+datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S")+".01.log")
    def append(*records):
        with path.open("a",encoding="utf-8") as stream:
            for row in records:stream.write(json.dumps(row)+"\n")
    system={"StarSystem":"Fixture System","SystemAddress":12345,"StarPos":[0.,1.,-2.]}
    dock={"StationName":"Fixture Port","MarketID":42,"StationType":"Coriolis"}
    append(event("Fileheader",gameversion="4.0.12.3",build="r123/r0 ",part=1),
        event("LoadGame",Commander="PRIVATE_NAME",GameMode="Solo",Horizons=True,Odyssey=True,Balance=999),
        event("Location",**system,Docked=True,**dock))
    reader=JournalReader(root)
    reader.eddn_reporter=reporter
    reader.poll()
    assert not calls, "startup replay must never publish"
    market=event("Market",MarketID=42)
    append(market)
    reader.poll()
    assert not calls, "event without sidecar must not publish"
    assert reporter.view()["marketStatus"] == "Waiting for Market.json"
    items=[{"Name":"$Gold_name;","Category":"$MARKET_category_Metals;","Name_Localised":"Gold",
            "MeanPrice":34000,"BuyPrice":10000,"SellPrice":20000,"Stock":0,"StockBracket":0,
            "Demand":5000,"DemandBracket":3,"StatusFlags":["Consumer"],"id":999},
           {"Name":"$Drones_name;","Category":"$MARKET_category_NonMarketable;"}]
    (root/"Market.json").write_text(json.dumps({**market,"timestamp":ts(-30),**system,**dock,"Items":items}))
    reader.poll()
    assert not calls, "mismatched timestamp must not publish"
    (root/"Market.json").write_text(json.dumps({**market,**system,**dock,"MarketID":43,"Items":items}))
    reader.poll()
    assert not calls, "mismatched market must not publish"
    (root/"Market.json").write_text(json.dumps({**market,**system,**dock,"Items":items}))
    reader.poll()
    wait_for(lambda:reporter.view()["sent"]==1)
    message=calls[-1]
    assert message["$schemaRef"].endswith("/commodity/3")
    assert message["header"]["uploaderID"]==ident and message["header"]["gamebuild"]=="r123/r0 "
    assert message["message"]["commodities"]==[{"name":"gold","meanPrice":34000,"buyPrice":10000,"sellPrice":20000,
        "stock":0,"stockBracket":0,"demand":5000,"demandBracket":3,"statusFlags":["Consumer"]}]
    reader.poll();assert len(calls)==1
    shipyard=event("Shipyard",MarketID=42)
    outfit=event("Outfitting",MarketID=42)
    (root/"Shipyard.json").write_text(json.dumps({**shipyard,**system,**dock,"PriceList":[{"ShipType":"Python","ShipPrice":1}]}))
    (root/"Outfitting.json").write_text(json.dumps({**outfit,**system,**dock,"Items":[
        {"Name":"Int_Engine_Size3_Class5"},{"Name":"Int_PlanetApproachSuite"},{"Name":"Hpt_Secret","sku":"RANK_LOCKED"},{"Name":"PaintJob"}]}))
    append(shipyard,outfit)
    reader.poll();wait_for(lambda:reporter.view()["sent"]==3)
    assert {x["$schemaRef"].split("/schemas/")[-1] for x in calls}=={"commodity/3","shipyard/2","outfitting/2"}
    assert next(x["message"]["modules"] for x in calls if "/outfitting/" in x["$schemaRef"])==["int_engine_size3_class5"]
    assert next(x["message"]["ships"] for x in calls if "/shipyard/" in x["$schemaRef"])==["python"]
    append(event("FSDJump",**system, FuelLevel=12, JumpDist=13, Wanted=True,
                 Factions=[{"Name":"Faction","Influence":.5,"MyReputation":100,"SquadronFaction":True}],
                 PrivateToken="PRIVATE_TOKEN"),
           event("Scan",**system,BodyName="Fixture System A 1",BodyID=1,PlanetClass="Rocky body",Radius=100,
                 Materials=[{"Name":"iron","Percent":10,"Name_Localised":"Iron","Private":"PRIVATE_TOKEN"}]),
           event("Scan",SystemAddress=54321,BodyName="Wrong System A",BodyID=2),
           event("Docked",**system,**dock,ActiveFine=5000,Wanted=True))
    reader.poll();wait_for(lambda:reporter.view()["sent"]==6)
    assert all("PRIVATE" not in json.dumps(x) and "FuelLevel" not in json.dumps(x)
               and "MyReputation" not in json.dumps(x) and "Wanted" not in json.dumps(x) for x in calls)
    assert any(x["message"].get("event")=="Scan" for x in calls)
    # Public exploration events carry exact system context and no personal progress.
    append(event("FSSDiscoveryScan",SystemAddress=12345,SystemName="Fixture System",
                 BodyCount=7,NonBodyCount=1,Progress=0.25,Commander="PRIVATE_NAME"),
           event("FSSAllBodiesFound",SystemAddress=12345,Count=7),
           event("FSSBodySignals",SystemAddress=12345,BodyID=3,BodyName="Fixture System 3",
                 Signals=[{"Type":"$SAA_SignalType_Biological;","Type_Localised":"PRIVATE","Count":2,"Other":"PRIVATE"}]),
           event("ScanBaryCentre",SystemAddress=12345,BodyID=0,SemiMajorAxis=123.4,OrbitalInclination=-3.5,Private="PRIVATE"),
           event("NavBeaconScan",SystemAddress=12345,NumBodies=7),
           event("NavBeaconScan",SystemAddress=99999,NumBodies=11),
           event("FSSDiscoveryScan",SystemAddress=12345,BodyCount=1,NonBodyCount=1,SystemName="Other"),
           event("FSSAllBodiesFound",SystemAddress=12345,Count=True),
           event("FSSBodySignals",SystemAddress=12345,BodyID=3,Signals=[{"Type":"test","Count":-1}]),
           event("ScanBaryCentre",SystemAddress=12345,BodyID=1,SemiMajorAxis="bad"),
           event("FSSBodySignals",SystemAddress=12345,BodyID=4,StarPos=[1,2,3],Signals=[{"Type":"A","Count":1}]))
    reader.poll()
    wait_for(lambda:reporter.view()["sent"]==11)
    observations={p["$schemaRef"].split("/schemas/")[-1]:p["message"] for p in calls[6:]}
    assert set(observations)=={"fssdiscoveryscan/1","fssallbodiesfound/1","fssbodysignals/1","scanbarycentre/1","navbeaconscan/1"}
    assert "PRIVATE" not in json.dumps(observations) and "Progress" not in json.dumps(observations)
    assert all(m["StarPos"]==system["StarPos"] and m["SystemAddress"]==12345 for m in observations.values())
    assert observations["fssbodysignals/1"]["Signals"]==[{"Type":"$SAA_SignalType_Biological;","Count":2}]
    assert observations["scanbarycentre/1"]["OrbitalInclination"]==-3.5
    # Valid sidecars already on disk at departure must be processed in the same poll.
    next_market=event("Market",MarketID=42)
    append(next_market,event("Undocked",MarketID=42))
    (root/"Market.json").write_text(json.dumps({**next_market,**system,**dock,"Items":items}))
    reader.poll()
    wait_for(lambda:reporter.view()["sent"]==12)
    assert calls[-1]["message"]["timestamp"]==next_market["timestamp"]
    assert reporter.view()["marketStation"] == dock["StationName"]
    assert reporter.view()["marketObserved"] == next_market["timestamp"]
    assert reporter.view()["marketStatus"] == "Accepted by EDDN"
    # A file written only after undocking must still be ignored.
    late=event("Market",MarketID=42)
    append(event("Docked",**system,**dock),late,event("Undocked",MarketID=42))
    reader.poll()
    wait_for(lambda:reporter.view()["sent"]==13)
    (root/"Market.json").write_text(json.dumps({**late,**system,**dock,"Items":items}))
    reader.poll()
    assert len(calls)==13
    assert "before dock changed" in reporter.view()["marketStatus"]
    append(event("Market",MarketID=999))
    reader.poll()
    assert not reporter.view()["marketStation"] and "verify the dock" in reporter.view()["marketStatus"]
    reporter.set_enabled(False)
    assert not reporter.view()["marketStatus"] and not reporter.view()["marketStation"]
    append(event("FSDJump",**system))
    reader.poll()
    assert len(calls)==13
    assert not EddnReporter(root,capable=True).view()["enabled"]
    reporter.set_enabled(True)
    append(event("FSDJump",timestamp=ts(-3600),**system))
    reader.poll();assert len(calls)==13
    # Following a damaged journal, don't associate later sidecars with old scope.
    with path.open("ab") as stream:stream.write(b"bad-json\n")
    append(event("Docked",**system,**dock),event("Market",MarketID=42))
    reader.poll();assert len(calls)==13
    reporter.close()
    if os.environ.get("EDDN_SCHEMA_FIXTURE_DIR"):
        # Optional local validation against exact upstream live schema copies.
        import jsonschema
        for payload in calls:
            schema=payload["$schemaRef"].split("/schemas/")[-1].replace("/","-")
            source=Path(os.environ["EDDN_SCHEMA_FIXTURE_DIR"])/(schema+".json")
            jsonschema.validate(payload,json.loads(source.read_text()))

def extra_observations(root):
    from desktop import Desktop
    calls = []
    reporter = EddnReporter(root, capable=True, transport=lambda payload: calls.append(payload) or 200)
    assert not reporter.set_extra(True)
    reporter.set_enabled(True)
    assert reporter.extra_scope() is None and not reporter.view()["extra"]
    path = root / ("Journal." + datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S") + ".01.log")
    reader = JournalReader(root)
    reader.eddn_reporter = reporter
    home = dict(StarSystem="First", SystemAddress=12, StarPos=[1.0, 2.0, 3.0])
    away = dict(StarSystem="Second", SystemAddress=24, StarPos=[-2.0, 5.0, 4.0])
    port = dict(StationName="ABC-123", StationType="FleetCarrier", MarketID=12345)
    signal = event("FSSSignalDiscovered", SystemAddress=24, SignalName="Carrier ABC-123", IsStation=True,
                   TimeRemaining=61, SignalName_Localised="PRIVATE", Commander="PRIVATE")
    denied = event("DockingDenied", **port, Reason="RestrictedAccess", PrivateFine="PRIVATE")
    def poll(*rows):
        with path.open("a", encoding="utf-8") as stream:
            for r in rows:
                stream.write(json.dumps(r) + "\n")
        reader.poll()
    poll(event("Fileheader", gameversion="4.0.12.3", build="r111", part=1),
         event("LoadGame", Commander="PRIVATE", GameMode="Solo", Horizons=True, Odyssey=True),
         event("Location", **home), denied)
    poll(denied, signal)
    assert not calls and not reporter.pending and not reader.eddn_collector.signals
    app = SimpleNamespace(eddn=reporter, closed=False, refresh_command_shell=lambda: None)
    assert Desktop.toggle_eddn_extra(app, confirm=lambda *args: False)
    assert reporter.extra_scope() is None
    assert Desktop.toggle_eddn_extra(app, confirm=lambda *args: True)
    assert EddnReporter(root, capable=True).view()["extra"]
    # No single-event flood. Signals can precede the jump by several polls.
    poll(signal, {**signal, "SignalName":"Private", "USSType":"$USS_Type_MissionTarget;"})
    poll({**signal, "SignalName":"Wrong system", "SystemAddress":12},
         {**signal, "SignalName":"Contradiction", "StarSystem":"First"},
         event("FSSSignalDiscovered", SystemAddress=24, SignalName="$USS;", ThreatLevel=3))
    assert not calls and not reporter.pending
    poll(event("FSDJump", **away))
    wait_for(lambda: reporter.view()["sent"] == 2)
    batch = next(m["message"] for m in calls if "signals" in m["message"])
    assert batch["timestamp"] == signal["timestamp"] and batch["StarSystem"] == "Second"
    assert [s["SignalName"] for s in batch["signals"]] == ["Carrier ABC-123", "$USS;"]
    assert all("SystemAddress" not in s and "event" not in s and "TimeRemaining" not in s for s in batch["signals"])
    assert batch["signals"][1]["ThreatLevel"] == 3
    # A signal scanned after arrival uses the current system. Revocation
    # between polls invalidates any incomplete batch, including after re-enable.
    poll({**signal, "SignalName":"After arrival"}, event("Music", MusicTrack="Exploration"))
    wait_for(lambda: reporter.view()["sent"] == 3)
    poll({**signal, "SignalName":"Revoked"})
    old = reporter.extra_scope()
    reporter.set_extra(False)
    reporter.set_extra(True)
    reporter.enqueue("dockingdenied/1", denied, "4.0", "r111", old)
    reporter.enqueue("dockingdenied/1", denied, "4.0", "r111", reporter.scope())
    poll(event("Music", MusicTrack="Exploration"))
    assert not reporter.pending and len(calls) == 3
    settlement = event("ApproachSettlement", SystemAddress=24, BodyName="Second 1", BodyID=3,
                       Name="Research Base", MarketID=555, Latitude=-33.25, Longitude=110.25,
                       StationEconomies=[dict(Name="Industrial", Proportion=1.0, Private="PRIVATE")],
                       StationFaction=dict(Name="Test Faction", MyReputation="PRIVATE"),
                       StationServices=["Dock", "Refuel"], Name_Localised="PRIVATE")
    poll(settlement, {**settlement, "SystemAddress":12}, {**settlement, "Latitude":91},
         {**settlement, "MarketID":False}, {**settlement, "Longitude":-181},
         denied, event("DockingGranted", **port, LandingPad=3, Private="PRIVATE"),
         {**denied, "Reason":None}, {**denied, "SystemAddress":12})
    wait_for(lambda: reporter.view()["sent"] == 6)
    assert reader.eddn_collector.dock is None
    assert calls[3]["message"]["MarketID"] == 555 and calls[3]["message"]["StarSystem"] == "Second"
    assert calls[4]["message"]["Reason"] == "RestrictedAccess" and calls[5]["message"]["LandingPad"] == 3
    assert not any("StarPos" in p["message"] for p in calls[4:6])
    material = event("FCMaterials", MarketID=12345, CarrierName="Test Carrier", CarrierID="ABC-123")
    item = dict(id=123, Name="$chemical_sample_name;", Price=9000, Demand=0, Stock=13, Name_Localised="PRIVATE")
    side = root / "FCMaterials.json"
    def write(**kwargs):
        side.write_text(json.dumps({**material, "Items":[item], "PrivateBalance":"PRIVATE", **kwargs}))
    write()
    poll(material)
    assert len(calls) == 6
    write(CarrierID="XXX-000")
    poll(event("Docked", **away, **port), material)
    wait_for(lambda: reporter.view()["sent"] == 7)
    for changes in [dict(MarketID=99), dict(timestamp=ts(-5)), dict(Items=[{**item,"Demand":None}]),
                    dict(CarrierName="Different"), dict(Items=[item, item])]:
        write(**changes)
        reader.poll()
        assert len(calls) == 7 and "FCMaterials" in reader.eddn_collector.pending
    write()
    poll(event("Undocked", MarketID=12345))
    wait_for(lambda: reporter.view()["sent"] == 8)
    assert calls[-1]["message"]["Items"] == [{k:v for k,v in item.items() if k != "Name_Localised"}]
    assert all("PRIVATE" not in json.dumps(p) for p in calls)
    assert {p["$schemaRef"].split("/schemas/")[-1] for p in calls} == {
        "journal/1", "fsssignaldiscovered/1", "approachsettlement/1",
        "dockinggranted/1", "dockingdenied/1", "fcmaterials_journal/1"}
    if os.environ.get("EDDN_SCHEMA_FIXTURE_DIR"):
        import jsonschema
        for payload in calls:
            schema = payload["$schemaRef"].split("/schemas/")[-1].replace("/", "-")
            source = Path(os.environ["EDDN_SCHEMA_FIXTURE_DIR"]) / (schema + ".json")
            jsonschema.validate(payload, json.loads(source.read_text()))
    reporter.set_enabled(False)
    reporter.set_enabled(True)
    assert not reporter.view()["extra"] and not EddnReporter(root, capable=True).view()["extra"]
    reporter.close()


def revoke_during_send(root):
    started, finish = threading.Event(), threading.Event()
    def transport(payload):
        started.set()
        finish.wait(5)
        return 503
    reporter = EddnReporter(root, capable=True, transport=transport)
    reporter.set_enabled(True)
    reporter.set_extra(True)
    reporter.enqueue("dockinggranted/1", event("DockingGranted"), "4.0", "r111", reporter.extra_scope())
    assert started.wait(2) and reporter.view()["status"].startswith("Sending")
    reporter.set_extra(False)
    assert reporter.view()["enabled"] and reporter.view()["status"].startswith("Waiting")
    finish.set()
    reporter.enqueue("journal/1", event("Location"), "4.0", "r111", reporter.scope())
    wait_for(lambda: reporter.view()["status"].startswith("EDDN unavailable"))
    assert len(reporter.pending) == 1 and reporter.pending[0][0] == reporter.scope()
    reporter.close()


def queue_pressure(root):
    gate, started = threading.Event(), threading.Event()
    calls = []
    def transport(payload):
        calls.append(payload)
        if len(calls) == 1:
            started.set()
            gate.wait(5)
        return 503 if "/commodity/" in payload["$schemaRef"] else 200
    reporter = EddnReporter(root, capable=True, transport=transport)
    reporter.set_enabled(True)
    reporter.set_extra(True)
    scope = reporter.scope()
    def put(schema, message, token=scope):
        reporter.enqueue(schema, message, "4.0", "r111", token)
    put("journal/1", event("Location"))
    assert started.wait(2)
    market = dict(timestamp=ts(), stationName="Test Port", marketId=55)
    reporter.begin_market(scope, market["timestamp"], ("Test Port",55))
    put("commodity/3", market)
    for index in range(2*MAX_QUEUE):
        put("journal/1", event("Scan", BodyID=index))
    assert len(reporter.pending) == MAX_QUEUE and reporter.dropped == MAX_QUEUE+1
    put("dockinggranted/1", event("DockingGranted"), reporter.extra_scope())
    reporter.set_extra(False)
    assert len(reporter.pending) == MAX_QUEUE-1 and reporter.view()["marketStatus"] == "Queued"
    gate.set()
    wait_for(lambda: len(calls) == MAX_QUEUE and reporter.view()["pending"] == 1)
    assert "/commodity/" in calls[1]["$schemaRef"]
    assert reporter.view()["marketStatus"].startswith("Retry") and reporter.view()["status"].startswith("EDDN accepted")
    # A late retry must never overwrite a newer station's receipt.
    newer = ts()
    reporter.begin_market(scope, newer, ("New Port",56))
    with reporter.lock:
        token, payload, attempt, due = reporter.pending.popleft()
        assert attempt == 1 and due > time.monotonic()+50
        reporter.pending.append((token,payload,attempt,0))
        reporter.lock.notify_all()
    wait_for(lambda: len(calls) == MAX_QUEUE+1 and "503" in reporter.view()["status"])
    assert reporter.view()["marketStation"] == "New Port" and reporter.view()["marketStatus"].startswith("Waiting")
    with reporter.lock:
        put("commodity/3", {**market,"timestamp":ts(-4)})
        put("commodity/3", {**market,"timestamp":ts(-2)})
        put("commodity/3", {**market,"timestamp":ts(-8)})
        put("commodity/3", {**market,"marketId":56,"stationName":"New Port","timestamp":newer})
        assert len(reporter.pending) == 2
        assert [job[1]["message"]["marketId"] for job in reporter.pending] == [55,56]
    reporter.close()


with TemporaryDirectory() as temp:
    extra_observations(Path(temp))
with TemporaryDirectory() as temp:
    revoke_during_send(Path(temp))
with TemporaryDirectory() as temp:
    queue_pressure(Path(temp))
print("Extra EDDN observations, receipt isolation, in-flight revocation and queue pressure passed")

# Explicit non-Live/beta gates and malformed snapshot rejection.
assert market_rows([{"Name":"$gold_name;","BuyPrice":1}]) is None
assert station_items("Shipyard",{"PriceList":[]}) is None
for version in ("3.8.0","4.0 beta","4.0.0-alpha"):
    class Sink:
        def scope(self):return 1
        def enqueue(self,*args):raise AssertionError("Non-Live upload proposed")
    collector=EddnCollector();sink=Sink();now=datetime.now(timezone.utc)
    collector.observe(event("Fileheader",gameversion=version),sink,False,now)
    collector.observe(event("LoadGame",Commander="Pilot",GameMode="Solo"),sink,False,now)
    collector.observe(event("Location",StarSystem="Demo",SystemAddress=12,StarPos=[1,2,3]),sink,True,datetime.now(timezone.utc))
print("EDDN consent, fresh append, exact station sidecars, privacy, schema shapes, retry policy and revocation passed")

# The existing Windows qualification step runs the two independent feeds.
if __name__=="__main__":
    from test_standalone_scout_inara import main as check_inara
    check_inara()
    from test_standalone_market_export import main as check_market
    check_market()
