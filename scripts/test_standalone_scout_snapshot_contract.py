"""Compare real production payload builders to standalone journal shapes offline."""
import ast
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any,Optional
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"standalone"/"scout"))
from snapshot_contract import SnapshotPreview
from journal_reader import JournalReader
source=root/"downloads/mongrel-scout/load.py"
wanted={"_build_payload","_state_names","_conflict_side","_build_facility_payload","_build_market_payload"}
functions=[n for n in ast.parse(source.read_text(encoding="utf-8")).body if isinstance(n,ast.FunctionDef) and n.name in wanted]
assert len(functions)==len(wanted)
scope={"Mapping":Mapping,"Any":Any,"Optional":Optional,"_last_system_address":123,
       "_last_system_name":"Diaba","_last_star_pos":[1,2,3]}
exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),"exec"),scope)
p=SnapshotPreview()
def event(kind,**kw):
    return {"event":kind,"timestamp":"2026-12-13T10:00:00Z",**kw}
arrival=event("Location",StarSystem="Diaba",SystemAddress=123,StarPos=[1,2,3],Population=10000,
              Factions=[{"Name":"Regiment of Imperial Mongrels","Influence":0.5,"FactionState":"Boom"},
                        {"Name":"Other","Influence":0.5}],SystemFaction={"Name":"Regiment of Imperial Mongrels"})
p.observe("Pilot",arrival)
assert p.latest["bgs"]==scope["_build_payload"](arrival,"Diaba")
dock=event("Docked",StarSystem="Diaba",SystemAddress=123,StationName="Port",StationType="Coriolis",MarketID=42)
p.observe("Pilot",dock)
assert p.latest["facility_visit"]["marketId"]=="42"
facility=event("ApproachSettlement",StarSystem="Diaba",SystemAddress=123,Name="Test Facility",
               MarketID=42,BodyID=2,BodyName="Diaba 2",Latitude=0,Longitude=0)
p.observe("Pilot",facility)
assert p.latest["facility"]==scope["_build_facility_payload"](facility,"Diaba")
market=event("Market",StarSystem="Diaba",StationName="Port",StationType="Coriolis",MarketID=42)
full={**market,"Items":[{"Name":"$Gold_Name;","Name_Localised":"Gold","MeanPrice":10,"BuyPrice":5,
                        "SellPrice":15,"Stock":100,"Demand":50}]}
p.observe("Pilot",market)
with TemporaryDirectory() as directory:
    directory=Path(directory)
    path=directory/"Market.json"
    path.write_text(json.dumps({**full,"MarketID":43}),encoding="utf-8")
    p.resolve(directory)
    assert "market" not in p.latest
    path.write_text(json.dumps(full),encoding="utf-8")
    p.resolve(directory)
    assert p.latest["market"]==scope["_build_market_payload"](full,"Diaba","Port")
    assert p.counts["market"]==1
    p.resolve(directory)
    assert p.counts["market"]==1
    p.observe("Pilot",market)
    p.observe("Pilot",event("Undocked"))
    p.resolve(directory)
    assert p.counts["market"]==1
    # Full reader integration, with a lightweight disposable surveyor stub.
    class Shadow:
        def reset(self,*args): pass
        def observe(self,*args): pass
        def snapshot(self): return {}
    entries=[event("Fileheader",part=1,gameversion="4.0"),event("LoadGame",Commander="Pilot"),arrival,dock,market]
    journal=directory/"Journal.2026-12-13T100000.01.log"
    journal.write_text("".join(json.dumps(x)+"\n" for x in entries),encoding="utf-8")
    result=JournalReader(directory,shadow_surveyor=Shadow()).poll()["websiteSnapshotPreview"]
    assert result["latest"]["market"]["marketId"]==42
    assert not result["reportingEnabled"]
assert p.snapshot(True)["latest"]=={}
p.observe("Other",arrival)
assert "market" not in p.latest
print("Offline BGS, facility and market payload parity and sidecar qualification passed")
