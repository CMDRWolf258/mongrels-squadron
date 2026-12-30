"""Public EDDN collection tests. Every transport is fake; no live POST."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from datetime import datetime, timezone, timedelta
import time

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
    # A file written only after undocking must still be ignored.
    late=event("Market",MarketID=42)
    append(event("Docked",**system,**dock),late,event("Undocked",MarketID=42))
    reader.poll()
    wait_for(lambda:reporter.view()["sent"]==13)
    (root/"Market.json").write_text(json.dumps({**late,**system,**dock,"Items":items}))
    reader.poll()
    assert len(calls)==13
    reporter.set_enabled(False)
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
