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
from eddn_reporting import EddnReporter, EddnCollector, market_rows, station_items, project_conflicts, market_metadata, MAX_QUEUE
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
    assert message["message"]["stationType"] == "Coriolis"
    assert "carrierDockingAccess" not in message["message"]
    assert market_metadata({"CarrierDockingAccess":"all"}, "FleetCarrier")=={"stationType":"FleetCarrier","carrierDockingAccess":"all"}
    assert market_metadata({"StationType":"FleetCarrier"}, "Coriolis")=={}
    assert market_metadata({"StationType":"OnFootSettlement"}, "OdysseySettlement")=={"stationType":"OnFootSettlement"}
    assert market_metadata({"StationType":"Coriolis","CarrierDockingAccess":"all"})=={"stationType":"Coriolis"}
    assert market_metadata({})=={}
    assert station_items("Market",{"Items":[],"StationType":"FleetCarrier","CarrierDockingAccess":"none"})=={
        "commodities":[],"stationType":"FleetCarrier","carrierDockingAccess":"none"}
    reader.poll();assert len(calls)==1
    shipyard=event("Shipyard",MarketID=42)
    outfit=event("Outfitting",MarketID=42)
    append(shipyard,outfit)
    reader.poll()
    assert reporter.view()["shipyardStatus"] == "Waiting for Shipyard.json"
    assert reporter.view()["outfittingStatus"] == "Waiting for Outfitting.json"
    assert reporter.view()["marketStatus"] == "Accepted by EDDN"
    (root/"Shipyard.json").write_text(json.dumps({**shipyard,**system,**dock,"PriceList":[{"ShipType":"Python","ShipPrice":1}]}))
    (root/"Outfitting.json").write_text(json.dumps({**outfit,**system,**dock,"Items":[
        {"Name":"Int_Engine_Size3_Class5"},{"Name":"Int_PlanetApproachSuite"},{"Name":"Hpt_Secret","sku":"RANK_LOCKED"},{"Name":"PaintJob"}]}))
    reader.poll();wait_for(lambda:reporter.view()["sent"]==3)
    for kind,obs in (("shipyard",shipyard),("outfitting",outfit)):
        assert reporter.view()[kind+"Status"] == "Accepted by EDDN"
        assert reporter.view()[kind+"Station"] == dock["StationName"]
        assert reporter.view()[kind+"Observed"] == obs["timestamp"]
    assert {x["$schemaRef"].split("/schemas/")[-1] for x in calls}=={"commodity/3","shipyard/2","outfitting/2"}
    assert next(x["message"]["modules"] for x in calls if "/outfitting/" in x["$schemaRef"])==["int_engine_size3_class5"]
    assert next(x["message"]["ships"] for x in calls if "/shipyard/" in x["$schemaRef"])==["python"]
    conflict={"WarType":"civilwar","Status":"active",
              "Faction1":{"Name":"Faction","Stake":"","WonDays":0,"Private":"PRIVATE"},
              "Faction2":{"Name":"Other Faction","Stake":"Fixture Port","WonDays":3,"Stake_Localised":"PRIVATE"},
              "MyReputation":"PRIVATE"}
    append(event("FSDJump",**system, FuelLevel=12, JumpDist=13, Wanted=True,
                 Factions=[{"Name":"Faction","Influence":.5,"MyReputation":100,"SquadronFaction":True}],
                 Conflicts=[conflict], PrivateToken="PRIVATE_TOKEN"),
           event("Scan",**system,BodyName="Fixture System A 1",BodyID=1,PlanetClass="Rocky body",Radius=100,
                 Materials=[{"Name":"iron","Percent":10,"Name_Localised":"Iron","Private":"PRIVATE_TOKEN"}]),
           event("Scan",SystemAddress=54321,BodyName="Wrong System A",BodyID=2),
           event("Docked",**system,**dock,ActiveFine=5000,Wanted=True))
    reader.poll();wait_for(lambda:reporter.view()["sent"]==6)
    assert all("PRIVATE" not in json.dumps(x) and "FuelLevel" not in json.dumps(x)
               and "MyReputation" not in json.dumps(x) and "Wanted" not in json.dumps(x) for x in calls)
    assert any(x["message"].get("event")=="Scan" for x in calls)
    clean_conflict={"WarType":"civilwar","Status":"active",
                    "Faction1":{"Name":"Faction","Stake":"","WonDays":0},
                    "Faction2":{"Name":"Other Faction","Stake":"Fixture Port","WonDays":3}}
    assert next(x["message"]["Conflicts"] for x in calls if x["message"].get("event")=="FSDJump")==[clean_conflict]
    assert project_conflicts([])==[]
    for invalid in (None, {"Conflicts":[]}, [conflict, {"WarType":"war"}],
                    [{**conflict,"Faction2":{**conflict["Faction2"],"WonDays":True}}],
                    [{**conflict,"Faction2":{**conflict["Faction2"],"Stake":None}}],
                    [{**conflict,"Faction2":{**conflict["Faction2"],"WonDays":-1}}]):
        assert project_conflicts(invalid) is None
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
    arrival=event("Docked",**system,**dock)
    late=event("Market",MarketID=42)
    append(arrival,late,event("Undocked",MarketID=42))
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
    arrival = event("Docked", **away, **port)
    material = event("FCMaterials", MarketID=12345, CarrierName="Test Carrier", CarrierID="ABC-123")
    write(CarrierID="XXX-000")
    poll(arrival, material)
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


def codex_discoveries(root):
    from command_deck_actions import dispatch
    from command_deck_model import frame
    from desktop import Desktop
    from unittest.mock import patch
    calls = []
    reporter = EddnReporter(root, capable=True, transport=lambda payload: calls.append(payload) or 200)
    assert not reporter.set_codex(True)
    reporter.set_enabled(True)
    reporter.set_extra(True)
    assert reporter.codex_scope() is None and not EddnReporter(root, capable=True).view()["codex"]
    app = SimpleNamespace(eddn=reporter, closed=False, refresh_command_shell=lambda: None,
                          open_deck_dialog=lambda action: action=="eddn_codex")
    assert dispatch(app, "eddn_codex")
    assert Desktop.toggle_eddn_codex(app,confirm=lambda *args:False)
    assert reporter.codex_scope() is None
    path = root / ("Journal."+datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S")+".01.log")
    reader = JournalReader(root)
    reader.eddn_reporter = reporter
    def poll(*events):
        with path.open("a",encoding="utf-8") as stream:
            for e in events:
                stream.write(json.dumps(e)+"\n")
        reader.poll()
    def status(body="Fixture 7 a", **fields):
        data = event("Status", Flags=8, BodyName=body, Balance=42, Latitude=87, Longitude=165,
                     Destination={"Name":"PRIVATE","Body":912,"System":900}, **fields)
        (root/"Status.json").write_text(json.dumps(data),encoding="utf-8")
    system = dict(StarSystem="Fixture", SystemAddress=12345, StarPos=[1.,2.,3.])
    location = event("Location", **system, Body="Fixture 7 a", BodyType="Planet", BodyID=0)
    base = dict(System="Fixture",SystemAddress=12345,
                Name="$Codex_Ent_Bacterial_01_Name;",Name_Localised="PRIVATE",
                Category="$Codex_Category_Biology;",Region="$Codex_RegionName_18;",
                SubCategory="$Codex_SubCategory_Organic_Structures;",
                Latitude=12.1, Longitude=-23.4, Traits=["$Codex_Trait_Ice;"],
                NewTraitsDiscovered=True, IsNewEntry=True, VoucherAmount=999,
                Commander="PRIVATE", NearestDestination="PRIVATE", Notes="PRIVATE")
    # Windows clock ticks (and real Elite timestamps) may cover multiple
    # entries. Give distinct discoveries distinct IDs. Reuse a row for replay.
    ids = iter(range(100, 200))
    def discovery(**fields):
        return event("CodexEntry",**{**base,"EntryID":next(ids),**fields})
    poll(event("Fileheader",gameversion="4.1.0.3",build="r133",part=1),
         event("LoadGame",Commander="PRIVATE",GameMode="Solo",Horizons=True,Odyssey=True),
         location, discovery())
    poll(discovery())
    assert not calls and not reporter.pending
    assert Desktop.toggle_eddn_codex(app,confirm=lambda title,msg:"exact surface coordinates" in msg)
    assert reporter.codex_scope() and EddnReporter(root,capable=True).view()["codex"]
    # Replaying the same file on restart never sends historical discoveries.
    reader = JournalReader(root)
    reader.eddn_reporter = reporter
    reader.poll()
    assert not calls and not reporter.pending
    reporter.set_extra(False)
    assert reporter.codex_scope()
    def send(*events):
        before = reporter.view()["sent"]
        poll(*events)
        wait_for(lambda:reporter.view()["sent"]==before+1)
        payload = calls[-1]
        assert payload["$schemaRef"].endswith("/codexentry/1")
        assert reporter.view()["codexStatus"].startswith("Accepted by EDDN")
        return payload["message"]
    status()
    d = discovery()
    msg = send(d)
    assert msg["EntryID"]==d["EntryID"] and msg["BodyID"]==0 and msg["BodyName"]=="Fixture 7 a"
    assert msg["Latitude"]==12.1 and msg["Longitude"]==-23.4 and msg["Traits"]==base["Traits"]
    assert msg["StarPos"]==system["StarPos"] and msg["System"]=="Fixture" and msg["odyssey"]
    assert not set(msg).intersection(("NewTraitsDiscovered","IsNewEntry","VoucherAmount","NearestDestination"))
    deck=frame({}, {}, age=0, connections={"eddn":reporter.view()})["connections"]["eddn"]
    assert deck["codex"] and deck["codexObserved"]==d["timestamp"] and "coordinates included" in deck["codexStatus"]
    assert "Fixture" not in json.dumps(deck) and "Latitude" not in json.dumps(deck)
    poll(d, discovery(System="Other"), discovery(SystemAddress=123), discovery(StarPos=[0,0,0]),
         discovery(timestamp=ts(-3600)), discovery(EntryID=True), discovery(EntryID=0))
    assert len(calls)==1 and not reporter.pending and reporter.view()["codexStatus"].startswith("Skipped")
    second = discovery(timestamp=d["timestamp"])
    assert send(second)["EntryID"]==second["EntryID"]!=d["EntryID"]
    # A different binary moon can be present without a new ApproachBody.
    status("Fixture 7 b")
    msg = send(discovery(BodyID=0, BodyName="Fixture 7 a"))
    assert msg["BodyName"]=="Fixture 7 b" and not {"Latitude","Longitude","BodyID"}.intersection(msg)
    status(timestamp=ts(-90))
    missing = {"Latitude","Longitude","BodyName","BodyID"}
    assert not missing.intersection(send(discovery()))
    status("Other 1")
    assert not missing.intersection(send(discovery()))
    status(None)
    assert not missing.intersection(send(discovery(BodyName="Fixture 7 a", BodyID=0)))
    (root/"Status.json").write_text("{", encoding="utf-8")
    assert not missing.intersection(send(discovery()))
    status()
    assert not missing.intersection(send(event("LeaveBody"),discovery()))
    poll(event("ApproachBody",**system,Body="Fixture 7 a",BodyID=12))
    status()
    msg = send(event("SupercruiseEntry"),discovery(Latitude=91,Traits=["PRIVATE"]))
    assert msg["BodyID"]==12 and "Latitude" not in msg and "Longitude" not in msg and "Traits" not in msg
    name_only = discovery()
    del name_only["SystemAddress"]
    assert send(name_only)["SystemAddress"]==12345
    address_only = discovery()
    del address_only["System"]
    assert send(address_only)["System"]=="Fixture"
    before = len(calls)
    del address_only["SystemAddress"]
    poll(address_only, discovery(SystemAddress=True))
    assert len(calls)==before and not reporter.pending
    # Map public genus codes only, and reject contradictions in scan coordinates.
    genus = "$Codex_Ent_Bacterial_Genus_Name;"
    poll(event("SAASignalsFound",SystemAddress=12345,BodyID=12,BodyName="Fixture 7 a",
               Genuses=[{"Genus":genus,"Genus_Localised":"PRIVATE","Notes":"PRIVATE"}]),
         event("Scan",SystemAddress=12345,StarPos=[9,9,9],BodyName="Fixture 7 a"))
    wait_for(lambda:reporter.view()["sent"]==before+1)
    assert calls[-1]["message"]["Genuses"]==[{"Genus":genus}]
    poll(event("FSDJump", **{**system, "StarSystem":"Away", "SystemAddress":4455}), discovery())
    wait_for(lambda:reporter.view()["sent"]==before+2)
    status()
    assert not missing.intersection(send(discovery(System="Away",SystemAddress=4455)))
    # A future entry pauses the reader until its clock catches up.
    before = len(calls)
    poll(discovery(System="Away",SystemAddress=4455,timestamp=ts(120)))
    assert len(calls)==before and not reporter.pending and reader._clock_wait
    assert "PRIVATE" not in json.dumps(calls) and "_Localised" not in json.dumps(calls)
    # Revocation takes effect even when the preference write fails.
    with patch("eddn_reporting._save", side_effect=OSError("disk")):
        try:
            reporter.set_codex(False)
        except OSError:
            pass
        else:
            raise AssertionError("expected a preference failure")
    assert not reporter.codex_scope() and not reporter.view()["codexStatus"]
    reporter.set_enabled(False)
    reporter.set_enabled(True)
    assert not reporter.codex_scope() and not EddnReporter(root,capable=True).view()["codex"]
    reporter.close()
    if os.environ.get("EDDN_SCHEMA_FIXTURE_DIR"):
        import jsonschema
        for payload in calls:
            schema = payload["$schemaRef"].split("/schemas/")[-1].replace("/", "-")
            source = Path(os.environ["EDDN_SCHEMA_FIXTURE_DIR"]) / (schema + ".json")
            jsonschema.validate(payload,json.loads(source.read_text()))


def codex_revocation(root):
    started, finish = threading.Event(), threading.Event()
    calls = []
    def transport(payload):
        calls.append(payload)
        if len(calls)==1:
            started.set()
            finish.wait(5)
            return 503
        return 200
    reporter = EddnReporter(root, capable=True, transport=transport)
    reporter.set_enabled(True)
    reporter.set_extra(True)
    reporter.set_codex(True)
    old = reporter.codex_scope()
    def put(index, scope=old, schema="codexentry/1"):
        reporter.enqueue(schema,event("CodexEntry",EntryID=index),"4.1","r1",scope)
    put(1,reporter.scope())
    put(2,reporter.extra_scope())
    put(3,reporter.scope(),"journal/1")
    assert reporter.thread is None
    put(4)
    assert started.wait(2)
    put(5)
    reporter.set_extra(False)
    assert len(reporter.pending)==1 and reporter.view()["codexStatus"].startswith("Queued")
    reporter.set_extra(True)
    reporter.enqueue("dockingdenied/1",event("DockingDenied"),"4.1","r1",reporter.extra_scope())
    reporter.set_codex(False)
    assert len(reporter.pending)==1 and reporter.pending[0][0]==reporter.extra_scope()
    assert not reporter.view()["codexStatus"] and not reporter.view()["codexObserved"]
    reporter.set_codex(True)
    put(6)
    assert len(reporter.pending)==1
    finish.set()
    wait_for(lambda:reporter.view()["sent"]==1)
    assert not reporter.pending and not reporter.view()["codexStatus"] and len(calls)==2
    assert calls[1]["message"]["event"]=="DockingDenied"
    reporter.set_enabled(False)
    reporter.set_enabled(True)
    assert not reporter.codex_scope() and not reporter.extra_scope()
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
        token, payload, attempt, due, fingerprint = reporter.pending.popleft()
        assert attempt == 1 and due > time.monotonic()+50
        reporter.pending.append((token,payload,attempt,0,fingerprint))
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
with TemporaryDirectory() as temp:
    codex_discoveries(Path(temp))
with TemporaryDirectory() as temp:
    codex_revocation(Path(temp))
print("EDDN Codex consent, spatial checks, genus labels, privacy and delivery receipts passed")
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

# Complete sidecars can precede a carrier jump or a fast departure in the
# same journal poll. Preserve the original location; never send a late file.
def panel_boundary_coverage(root):
    calls = []
    reporter = EddnReporter(root, capable=True, transport=lambda msg: calls.append(msg) or 200)
    reporter.set_enabled(True)
    reader = JournalReader(root)
    reader.eddn_reporter = reporter
    path = root / ("Journal." + datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S") + ".01.log")
    home = dict(StarSystem="Old System", SystemAddress=11, StarPos=[1, 2, 3])
    away = dict(StarSystem="New System", SystemAddress=22, StarPos=[4, 5, 6])
    port = dict(StationName="XYZ-123", MarketID=777, StationType="FleetCarrier")
    gold = dict(Name="Gold", MeanPrice=100, BuyPrice=99, SellPrice=101, Stock=5, StockBracket=1, Demand=5, DemandBracket=1)
    def poll(*rows):
        with path.open("a", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row)+"\n")
        reader.poll()
    def write(kind, row, system, **fields):
        (root/(kind+".json")).write_text(json.dumps({**row, **system, **port, **fields}))
    poll(event("Fileheader", gameversion="4.0.12.3", build="r123", part=1),
         event("LoadGame", Commander="PRIVATE", GameMode="Open", Horizons=True, Odyssey=True),
         event("Location", **home, **port, Docked=True))
    assert not calls
    market=event("Market", MarketID=777)
    shipyard=event("Shipyard", MarketID=777)
    outfitting=event("Outfitting", MarketID=777)
    write("Market",market,home,Items=[gold],CarrierDockingAccess="all",Private="PRIVATE")
    write("Shipyard",shipyard,home,PriceList=[{"ShipType":"Python"}])
    write("Outfitting",outfitting,home,Items=[{"Name":"int_engine_size3_class5"}])
    poll(market,shipyard,outfitting,event("CarrierJump",**away,**port,Docked=True,Conflicts=[]))
    wait_for(lambda:reporter.view()["sent"]==4)
    panels={m["$schemaRef"].split("/schemas/")[1]:m["message"] for m in calls if "marketId" in m["message"]}
    assert set(panels)=={"commodity/3","shipyard/2","outfitting/2"}
    assert all(x["systemName"]=="Old System" and x["marketId"]==777 for x in panels.values())
    market_message=panels["commodity/3"]
    assert market_message["timestamp"]==market["timestamp"] and market_message["stationType"]=="FleetCarrier"
    assert market_message["carrierDockingAccess"]=="all"
    assert next(m["message"] for m in calls if m["message"].get("event")=="CarrierJump")["Conflicts"]==[]
    # A new visit shares only its own exact sidecar. A stale file or
    # carrier metadata cannot accidentally follow the carrier to its new system.
    late=event("Market",MarketID=777)
    poll(late,event("StartJump",JumpType="Hyperspace"))
    assert not reader.eddn_collector.pending and reader.eddn_collector.dock is None
    write("Market",late,away,Items=[gold],CarrierDockingAccess="friends")
    reader.poll()
    assert len(calls)==4
    # A panel with a timestamp earlier than the current dock is not a new visit.
    arrival=event("Docked",**away,**port)
    # Windows may return the same clock tick for two adjacent event() calls.
    # Make the intentionally earlier observation strictly older on every OS.
    earlier=event("Market",MarketID=777,timestamp=(datetime.fromisoformat(arrival["timestamp"])-timedelta(seconds=1)).isoformat().replace("+00:00","Z"))
    write("Market",earlier,away,Items=[gold])
    poll(arrival,earlier)
    wait_for(lambda:reporter.view()["sent"]==5)
    assert not reader.eddn_collector.pending and "verify the dock" in reporter.view()["marketStatus"]
    market=event("Market",MarketID=777)
    write("Market",market,away,Items=[gold],StationType="Coriolis",CarrierDockingAccess="friends")
    poll(market,event("SupercruiseEntry",**away))
    wait_for(lambda:reporter.view()["sent"]==6)
    assert calls[-1]["message"]["systemName"]=="New System"
    assert "stationType" not in calls[-1]["message"]
    assert "carrierDockingAccess" not in calls[-1]["message"]
    assert not reader.eddn_collector.pending and reader.eddn_collector.dock is None
    # Malformed conflict arrays are omitted, never represented as empty.
    poll(event("FSDJump",**home,Conflicts=[{"WarType":"war"}]))
    wait_for(lambda:reporter.view()["sent"]==7)
    assert "Conflicts" not in calls[-1]["message"]
    poll(event("Docked",**home,**port))
    wait_for(lambda:reporter.view()["sent"]==8)
    revoked=event("Market",MarketID=777)
    poll(revoked)
    assert "Market" in reader.eddn_collector.pending
    reporter.set_enabled(False)
    write("Market",revoked,home,Items=[gold],CarrierDockingAccess="all")
    reporter.set_enabled(True)
    poll(event("Undocked",MarketID=777))
    assert len(calls)==8 and not reader.eddn_collector.pending
    assert "PRIVATE" not in json.dumps(calls)
    reporter.close()
    if os.environ.get("EDDN_SCHEMA_FIXTURE_DIR"):
        import jsonschema
        for payload in calls:
            filename=payload["$schemaRef"].split("/schemas/")[-1].replace("/","-")+".json"
            jsonschema.validate(payload,json.loads((Path(os.environ["EDDN_SCHEMA_FIXTURE_DIR"])/filename).read_text()))

with TemporaryDirectory() as temp:
    panel_boundary_coverage(Path(temp))
print("EDDN conflict intelligence, station/carrier metadata, same-poll relocation and strict visit boundaries passed")

# Station-service receipts distinguish retries, failures and later observations
# without changing the existing upload policy or contacting the live gateway.
with TemporaryDirectory() as temp:
    started=threading.Event(); released=threading.Event()
    def station_transport(payload):
        if payload["$schemaRef"].endswith("/shipyard/2"):
            started.set()
            assert released.wait(2)
            return 503
        return 400
    reporter=EddnReporter(Path(temp),capable=True,transport=station_transport)
    reporter.set_enabled(True);scope=reporter.scope()
    old=ts(-1);new=ts()
    shipyard={"timestamp":old,"stationName":"Old Port","marketId":42,"ships":[]}
    outfit={"timestamp":old,"stationName":"Old Port","marketId":42,"modules":[]}
    reporter.begin_station("Shipyard",scope,old,("Old Port",42))
    reporter.enqueue("shipyard/2",shipyard,"4.0","build",scope)
    assert started.wait(2)
    assert reporter.view()["shipyardStatus"]=="Sending"
    reporter.begin_station("Shipyard",scope,new,("New Port",43))
    reporter.begin_station("Outfitting",scope,old,("Old Port",42))
    reporter.enqueue("outfitting/2",outfit,"4.0","build",scope)
    released.set()
    wait_for(lambda:reporter.view()["outfittingStatus"]=="EDDN rejected observation (HTTP 400)")
    v=reporter.view()
    assert v["shipyardStation"]=="New Port" and v["shipyardStatus"]=="Waiting for Shipyard.json"
    assert v["outfittingStation"]=="Old Port" and not v["marketStatus"]
    reporter.station_observed("Shipyard",scope,new,("New Port",43),"No matching Shipyard.json before dock changed")
    assert "before dock changed" in reporter.view()["shipyardStatus"]
    reporter.set_enabled(False)
    assert not any(reporter.view()[key+"Status"] for key in ("market","outfitting","shipyard"))
    reporter.close()
print("Independent station-service EDDN receipts, delayed retry isolation and revocation passed")

# The station snapshots have separate identities, even for a single station.
# A failed old list must not be retried when a newer list has arrived.
def station_supersession(root):
    started, release = threading.Event(), threading.Event()
    calls = []
    def transport(payload):
        calls.append(payload)
        if len(calls) == 1:
            started.set()
            assert release.wait(2)
            return 503
        return 200
    reporter = EddnReporter(root, capable=True, transport=transport)
    reporter.set_enabled(True)
    scope = reporter.scope()
    old, new = ts(-2), ts(-1)
    def put(schema, kind, at, port, market_id, values):
        msg = {"timestamp":at, "stationName":port, "marketId":market_id, **values}
        reporter.begin_station(kind, scope, at, (port, market_id))
        reporter.enqueue(schema, msg, "4.0", "fixture", scope)
    try:
        put("shipyard/2","Shipyard",old,"Port A",1,{"ships":["sidewinder"]})
        assert started.wait(2)
        put("shipyard/2","Shipyard",new,"Port A",1,{"ships":["cobra_mk_iii"]})
        put("outfitting/2","Outfitting",old,"Port A",1,{"modules":["int_old"]})
        put("outfitting/2","Outfitting",new,"Port A",1,{"modules":["int_new"]})
        put("commodity/3","Market",new,"Port A",1,{"commodities":[]})
        put("shipyard/2","Shipyard",new,"Port B",2,{"ships":["eagle"]})
        assert len(reporter.pending) == 4
        release.set()
        wait_for(lambda: reporter.view()["sent"] == 4)
        assert len(calls) == 5 and reporter.view()["pending"] == 0
        assert calls[1]["$schemaRef"].endswith("/commodity/3")
        assert reporter.view()["dropped"] == 2
        assert [p["message"]["ships"] for p in calls[1:] if "ships" in p["message"]] == [["cobra_mk_iii"], ["eagle"]]
        assert [p["message"]["modules"] for p in calls if "modules" in p["message"]] == [["int_new"]]
        assert reporter.view()["shipyardStation"] == "Port B"
        assert reporter.view()["shipyardStatus"] == "Accepted by EDDN"
    finally:
        release.set()
        reporter.close()
        if reporter.thread is not None: reporter.thread.join(2)

with TemporaryDirectory() as temp:
    station_supersession(Path(temp))

# HTTP 429 pauses the whole gateway queue, including new captures, until the
# supplied Retry-After deadline. Inject both clocks; never sleep for 60s or send
# real requests. Expiry/consent and the one-retry policy still apply.
from unittest.mock import patch
from email.utils import format_datetime
import eddn_reporting as eddn

with TemporaryDirectory() as temp:
    started, release = threading.Event(), threading.Event()
    calls = []
    clock = [100.]
    wall = [datetime.now(timezone.utc).replace(microsecond=0)]
    def transport(payload):
        calls.append(payload)
        if len(calls) == 1:
            started.set()
            assert release.wait(2)
            return 429, "90"
        return 429 if len(calls) == 2 else 200
    def advance(seconds):
        with reporter.lock:
            clock[0] += seconds
            wall[0] += timedelta(seconds=seconds)
            reporter.lock.notify_all()
    def put(schema, at, **fields):
        reporter.enqueue(schema, {"timestamp":at.isoformat(), **fields}, "4.0", "fixture", reporter.scope())
    with patch.object(eddn, "utc", lambda: wall[0]):
        reporter = EddnReporter(Path(temp), capable=True, transport=transport, clock=lambda:clock[0])
        try:
            reporter.set_enabled(True)
            at = wall[0]
            put("commodity/3", at, marketId=1)
            assert started.wait(2)
            put("journal/1", at-timedelta(seconds=290), event="Scan", BodyID=1)
            put("shipyard/2", at, marketId=2)
            release.set()
            wait_for(lambda: reporter.view()["status"] == "EDDN rate limited — uploads paused")
            assert reporter.rate_limited_until == 190
            assert len(calls) == 1 and reporter.view()["pending"] == 3
            advance(89)
            wait_for(lambda: reporter.view()["pending"] == 2)
            assert len(calls) == 1 and reporter.view()["dropped"] == 1
            # Fresh traffic must also respect the shared pause.
            put("outfitting/2", wall[0], marketId=3)
            assert len(calls) == 1 and reporter.view()["pending"] == 3
            advance(1)
            wait_for(lambda: reporter.rate_limited_until == 250)
            assert len(calls) == 2 and reporter.view()["pending"] == 2
            assert calls[0] == calls[1]  # One retry of the exact snapshot.
            assert reporter.view()["dropped"] == 2
            # Disable/re-enable clears pending and receipts, but not a
            # server rate limit. New eligible observations can resume later.
            reporter.set_enabled(False)
            assert reporter.view()["pending"] == 0
            reporter.set_enabled(True)
            put("journal/1", wall[0], event="Scan", BodyID=2)
            advance(59)
            assert len(calls) == 2
            advance(1)
            wait_for(lambda: reporter.view()["sent"] == 1)
            assert len(calls) == 3 and calls[-1]["message"]["BodyID"] == 2
        finally:
            release.set()
            reporter.close()
            if reporter.thread is not None: reporter.thread.join(2)

now = datetime.now(timezone.utc).replace(microsecond=0)
assert eddn.rate_limit_delay("0", now) == 60
assert eddn.rate_limit_delay("invalid", now) == 60
assert eddn.rate_limit_delay(None, now) == 60
assert eddn.rate_limit_delay("120", now) == 120
assert eddn.rate_limit_delay(format_datetime(now+timedelta(seconds=180), usegmt=True), now) == 180
assert eddn.rate_limit_delay(format_datetime(now-timedelta(seconds=180), usegmt=True), now) == 60
print("EDDN station-service supersession, gateway-wide Retry-After, expiry and bounded recovery passed")

# An optional report can be revoked during its in-flight POST. The response
# still establishes the gateway wait, without reviving the revoked report.
with TemporaryDirectory() as temp:
    clock = [10.]
    started, release = threading.Event(), threading.Event()
    calls = []
    def revoked_transport(payload):
        calls.append(payload)
        if len(calls) == 1:
            started.set()
            assert release.wait(2)
            return 429, "75"
        return 200
    reporter = EddnReporter(Path(temp), capable=True, transport=revoked_transport, clock=lambda:clock[0])
    try:
        reporter.set_enabled(True)
        reporter.set_extra(True)
        reporter.enqueue("dockingdenied/1", event("DockingDenied"), "4.0", "fixture", reporter.extra_scope())
        assert started.wait(2)
        reporter.set_extra(False)
        reporter.enqueue("journal/1", event("Scan"), "4.0", "fixture", reporter.scope())
        release.set()
        wait_for(lambda: reporter.view()["status"] == "EDDN rate limited — uploads paused")
        assert len(calls) == 1 and reporter.view()["pending"] == 1 and not reporter.view()["extra"]
        with reporter.lock:
            clock[0] = 85.
            reporter.lock.notify_all()
        wait_for(lambda: reporter.view()["sent"] == 1)
        assert len(calls) == 2 and calls[1]["message"]["event"] == "Scan"
    finally:
        release.set()
        reporter.close()
        if reporter.thread is not None: reporter.thread.join(2)

# Exercise the actual production transport boundary without network access.
from unittest.mock import Mock
connection = Mock()
connection.getresponse.return_value.status = 429
connection.getresponse.return_value.getheader.return_value = "180"
with patch.object(eddn.http.client, "HTTPSConnection", return_value=connection), patch.object(eddn, "website_tls_context"):
    assert eddn.send_message({"fixture":True}) == (429, "180")
connection.getresponse.return_value.getheader.assert_called_once_with("Retry-After")
connection.close.assert_called_once()
assert connection.request.call_args.args[:2] == ("POST", "/upload/")
print("EDDN revoked-report gateway pause and transport Retry-After extraction passed")

# A failed TLS connection before POST is not an uncertain publication.
# Keep the whole gateway paced, without burning the single ambiguous retry.
# All clocks and HTTPS calls are fixtures.
import ssl

with TemporaryDirectory() as temp:
    clock = [100.]
    wall = [datetime.now(timezone.utc).replace(microsecond=0)]
    connects, posts = [], []
    failures = [OSError("offline"), OSError("still offline"), OSError("offline again"),
                None, None]
    def connection_factory(*args, **kwargs):
        c = Mock()
        def connect():
            connects.append(clock[0])
            failure = failures.pop(0)
            if failure is not None:
                raise failure
        c.connect.side_effect = connect
        c.request.side_effect = lambda *a, **k: posts.append(json.loads(a[2]))
        c.getresponse.return_value.status = 200
        return c
    with patch.object(eddn, "utc", lambda:wall[0]), patch.object(eddn.http.client, "HTTPSConnection", side_effect=connection_factory), patch.object(eddn, "website_tls_context"):
        reporter = EddnReporter(Path(temp), capable=True, clock=lambda:clock[0])
        def advance(seconds):
            with reporter.lock:
                clock[0] += seconds
                wall[0] += timedelta(seconds=seconds)
                reporter.lock.notify_all()
        def put(schema, **fields):
            reporter.enqueue(schema, {"timestamp":wall[0].isoformat(), **fields}, "4.0", "fixture", reporter.scope())
        try:
            reporter.set_enabled(True)
            put("commodity/3", marketId=1)
            wait_for(lambda:len(connects)==1 and reporter.view()["pending"]==1)
            put("journal/1", event="Scan", BodyID=1)
            assert not posts and reporter.view()["status"] == "EDDN connection unavailable — uploads paused"
            advance(59)
            assert len(connects)==1
            advance(1)
            wait_for(lambda:len(connects)==2 and reporter.view()["pending"]==2)
            advance(60)
            wait_for(lambda:len(connects)==3 and reporter.view()["pending"]==2)
            advance(60)
            wait_for(lambda:reporter.view()["sent"]==2)
            assert connects == [100.,160.,220.,280.,280.]
            assert len(posts)==2 and posts[0]["message"]["marketId"]==1
            assert posts[0]["message"]["timestamp"]==(wall[0]-timedelta(seconds=180)).isoformat()
            assert posts[1]["message"]["BodyID"]==1 and reporter.view()["dropped"]==0
        finally:
            reporter.close()
            if reporter.thread is not None: reporter.thread.join(2)

print("EDDN confirmed-unsent connection recovery, gateway pacing and exact observation retention passed")

# Connection failures after an ambiguous response must not replenish its
# retry allowance. A certificate error is terminal and is never a POST.
with TemporaryDirectory() as temp:
    clock = [10.]
    wall = [datetime.now(timezone.utc).replace(microsecond=0)]
    results = iter(["lost", "offline", "lost", "tls"])
    connects, posts = [], []
    def connection_factory(*args, **kwargs):
        result = next(results)
        c = Mock()
        connects.append(result)
        if result == "offline":
            c.connect.side_effect = OSError("offline")
        elif result == "tls":
            c.connect.side_effect = ssl.SSLCertVerificationError("fixture certificate")
        else:
            c.request.side_effect = lambda *a, **k: posts.append(json.loads(a[2]))
            c.getresponse.side_effect = TimeoutError("reply lost")
        return c
    with patch.object(eddn, "utc", lambda:wall[0]), patch.object(eddn.http.client, "HTTPSConnection", side_effect=connection_factory), patch.object(eddn, "website_tls_context"):
        reporter = EddnReporter(Path(temp), capable=True, clock=lambda:clock[0])
        def advance(seconds):
            with reporter.lock:
                clock[0] += seconds
                wall[0] += timedelta(seconds=seconds)
                reporter.lock.notify_all()
        try:
            reporter.set_enabled(True)
            reporter.enqueue("commodity/3", {"timestamp":wall[0].isoformat(), "marketId":1}, "4.0", "fixture", reporter.scope())
            wait_for(lambda:len(posts)==1 and reporter.view()["pending"]==1)
            advance(60)
            wait_for(lambda:len(connects)==2 and reporter.view()["pending"]==1)
            advance(60)
            wait_for(lambda:reporter.view()["dropped"]==1)
            assert posts[0]==posts[1] and reporter.view()["pending"]==0
            reporter.enqueue("journal/1", {"timestamp":wall[0].isoformat(), "event":"Scan"}, "4.0", "fixture", reporter.scope())
            wait_for(lambda:reporter.view()["dropped"]==2)
            assert reporter.view()["pending"]==0 and "TLS verification failed" in reporter.view()["status"]
            assert connects==["lost","offline","lost","tls"] and len(posts)==2
            advance(60)
            assert not reporter.pending
        finally:
            reporter.close()
            if reporter.thread is not None: reporter.thread.join(2)

with TemporaryDirectory() as temp:
    clock = [10.]
    wall = [datetime.now(timezone.utc).replace(microsecond=0)]
    calls = []
    def offline(payload):
        calls.append(payload)
        raise eddn.EddnConnectionNotSent("fixture")
    with patch.object(eddn, "utc", lambda:wall[0]):
        reporter = EddnReporter(Path(temp), capable=True, transport=offline, clock=lambda:clock[0])
        def advance(seconds):
            with reporter.lock:
                clock[0] += seconds
                wall[0] += timedelta(seconds=seconds)
                reporter.lock.notify_all()
        try:
            reporter.set_enabled(True)
            reporter.enqueue("commodity/3", {"timestamp":(wall[0]-timedelta(seconds=280)).isoformat(), "marketId":1}, "4.0", "fixture", reporter.scope())
            wait_for(lambda:len(calls)==1 and reporter.view()["pending"]==1)
            advance(21)
            wait_for(lambda:reporter.view()["dropped"]==1 and not reporter.pending)
            assert len(calls)==1
            reporter.set_enabled(False)
            reporter.set_enabled(True)
            reporter.enqueue("journal/1", {"timestamp":wall[0].isoformat(), "event":"Scan"}, "4.0", "fixture", reporter.scope())
            assert reporter.view()["status"]=="EDDN connection unavailable — uploads paused"
            advance(38)
            assert len(calls)==1
            advance(1)
            wait_for(lambda:len(calls)==2 and reporter.view()["pending"]==1)
            reporter.set_enabled(False)
            advance(60)
            assert len(calls)==2 and not reporter.pending
        finally:
            reporter.close()
            if reporter.thread is not None: reporter.thread.join(2)

# Model a rolling history eviction during a blocked send. Never multiply
# queued or in-flight jobs even when their fingerprint aged out of the cache.
from collections import deque
with TemporaryDirectory() as temp:
    started, release = threading.Event(), threading.Event()
    calls = []
    def blocked(payload):
        calls.append(payload)
        if len(calls)==1:
            started.set()
            assert release.wait(2)
        return 200
    reporter=EddnReporter(Path(temp), capable=True, transport=blocked)
    try:
        reporter.set_enabled(True)
        reporter.seen=deque(maxlen=2)
        messages=[event("Scan", BodyID=i) for i in range(4)]
        def put(i):
            reporter.enqueue("journal/1",messages[i],"4.0","fixture",reporter.scope())
        put(0)
        assert started.wait(2)
        put(1); put(2); put(3)
        assert len(reporter.pending)==3
        put(0); put(1)
        assert len(reporter.pending)==3
        release.set()
        wait_for(lambda:reporter.view()["sent"]==4)
        assert [p["message"]["BodyID"] for p in calls]==[0,1,2,3]
    finally:
        release.set()
        reporter.close()
        if reporter.thread is not None: reporter.thread.join(2)

print("EDDN bounded ambiguous retry, TLS stop, expiry, consent and active-job deduplication passed")
