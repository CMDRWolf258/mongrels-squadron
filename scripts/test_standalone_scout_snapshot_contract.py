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

# Dock metadata allows direct-only stations to satisfy large-pad and faction
# filters. A market sidecar may omit redundant metadata, but may not contradict
# the verified dock, MarketID or timestamp.
p=SnapshotPreview()
p.observe("Pilot",arrival)
p.observe("Pilot",{**dock,"StationFaction":{"Name":"Regiment of Imperial Mongrels"},
                   "LandingPads":{"Large":2,"Medium":3},"DistFromStarLS":515})
assert p.latest["facility_visit"]["maxLandingPadSize"]==3
assert p.latest["facility_visit"]["starPos"]==[1,2,3]
p.observe("Pilot",{**dock,"event":"DockingRequested"})
assert "maxLandingPadSize" not in p.latest["facility_visit"]
assert "starPos" not in p.latest["facility_visit"]
p.observe("Pilot",event("Market",MarketID=42))
p.resolve_market({**full,"MarketID":43})
assert "market" not in p.latest
p.resolve_market({**full,"StationName":"Wrong Port"})
assert "market" not in p.latest
p.resolve_market({k:v for k,v in full.items() if k not in ("StationName","StationType","StarSystem")})
assert p.latest["market"]["maxLandingPadSize"]==3
assert p.latest["market"]["stationControllingFaction"]=="Regiment of Imperial Mongrels"
assert p.latest["market"]["distanceToArrivalLs"]==515
assert p.latest["market"]["timestamp"]==market["timestamp"]
print("Verified direct station metadata and optional sidecar identity passed")

# Docked has enough verified identity to recover absent earlier location data;
# it cannot replace conflicting already-known identity.
p=SnapshotPreview()
p.observe("Pilot",dock)
p.observe("Pilot",market)
p.resolve_market(full)
assert p.latest["market"]["systemAddress"]==123
assert p.latest["market"]["starPos"] is None
assert p.market_status["state"]=="captured"
p=SnapshotPreview()
p.observe("Pilot",arrival)
p.observe("Pilot",{**dock,"SystemAddress":124})
p.observe("Pilot",market)
assert p.market_status["state"]=="dock_unverified"
assert "market" not in p.latest
print("Explicit docking identity recovery and capture diagnostics passed")
# The same settlement can be described by distinct provider/journal type labels.
# The authoritative market ID, timestamp, station name, and system still match.
p=SnapshotPreview()
p.observe("Pilot",{**dock,"StationType":"OnFootSettlement"})
p.observe("Pilot",{**market,"StationType":"Odyssey Settlement"})
p.resolve_market({**full,"StationType":"Settlement"})
assert p.latest["market"]["stationType"]=="OnFootSettlement"
p=SnapshotPreview()
p.observe("Pilot",{**dock,"StationType":"OnFootSettlement"})
p.observe("Pilot",{**market,"StationType":"Coriolis"})
assert p.market_status["state"]=="dock_unverified"
print("Odyssey settlement label equivalence with strict market identity passed")

# Market capture is a station-agnostic contract, not a per-station exception.
# Exercise ordinary dock and already-docked startup across station families.
for typ in ("Coriolis","Orbis","Ocellus","Dodec","Outpost","AsteroidBase","MegaShip",
            "PlanetaryPort","PlanetaryOutpost","OnFootSettlement","FleetCarrier"):
    for arrival_kind in ("Docked","Location"):
        p=SnapshotPreview()
        p.observe("Pilot",{**dock,"event":arrival_kind,"Docked":True,"StationType":typ,
            "LandingPads":{"Small":2,"Medium":1,"Large":1}})
        abbreviated={k:v for k,v in market.items() if k!="StationType"}
        p.observe("Pilot",abbreviated)
        wrong={**full,"StationType":typ,"MarketID":43}
        p.resolve_market(wrong)
        assert p.market_status["state"]=="waiting_sidecar" and "market" not in p.latest
        p.resolve_market({**full,"StationType":typ})
        assert p.market_status["state"]=="captured"
        assert p.latest["market"]["stationType"]==typ
        assert p.latest["market"]["maxLandingPadSize"]==3
        assert p.counts["market"]==1
        p.resolve_market({**full,"StationType":typ})
        assert p.counts["market"]==1
print("Station-family × arrival-mode matrix: identity rejection and exact capture passed")
