"""Local refinery output includes the Rhino; no inventory or reporting mutations."""
import ast
from collections.abc import Mapping
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from typing import Any

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
from mining_session import MiningSession
from journal_reader import JournalReader

# Qualify the legacy EDMC class without loading EDMC or touching its state.
legacy=ROOT/"downloads/mongrel-scout/load.py"
tree=ast.parse(legacy.read_text(encoding="utf-8"))
names={"_commodity_key","_commodity_display","MiningSession"}
module=ast.Module(body=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names],type_ignores=[])
ns={"Mapping":Mapping,"datetime":datetime,"Any":Any,"re":re}
exec(compile(module,str(legacy),"exec"),ns)

START=datetime(2026,1,1,tzinfo=timezone.utc)
def row(kind,seconds,**fields):
    return {"event":kind,"timestamp":(START+timedelta(seconds=seconds)).isoformat(),**fields}

for cls in (MiningSession,ns["MiningSession"]):
    s=cls()
    def observe(kind,t,*,srv=False,**fields):
        s.observe("Synthetic",row(kind,t,**fields),"Example",123,42,srv,"Port")
    # Two surface legs (67 + 68 tons), matching the observed Rhino event
    # shape; no Count field means one ton. Equal-timestamp records are distinct.
    for i in range(67):
        observe("MiningRefined",i//2,srv=True,Type="$monazite_name;",Type_Localised="Monazite")
    observe("CargoTransfer",40,srv=True,Transfers=[{"Type":"monazite","Count":67,"Direction":"toship"}])
    observe("MaterialCollected",45,srv=True,Category="Raw",Name="nickel",Count=5)
    for i in range(68):
        observe("MiningRefined",60+i//2,srv=True,Type="$monazite_name;",Type_Localised="Monazite")
    observe("CargoTransfer",100,srv=True,Transfers=[{"Type":"monazite","Count":68,"Direction":"toship"}])
    observe("CargoTransfer",101,srv=True,Transfers=[{"Type":"monazite","Count":10,"Direction":"tosrv"}])
    observe("CollectCargo",102,srv=True,Type="gold",Count=3)
    observe("MiningRefined",103,srv=True,Type="gold",Count=True)
    observe("MiningRefined",104,srv=True,Type="drones")
    out=s.snapshot(None,START.timestamp()+120)
    assert out["refinedTons"]==out["surfaceRefinedTons"]==135 and out["shipRefinedTons"]==0
    assert out["refinedPerHour"]==4050 and out["refined"]==[{"key":"monazite","name":"Monazite","count":135}]
    assert out["surfacePickups"]==[{"key":"gold","name":"Gold","count":3}]
    assert out["outputValue"] is None
    observe("Market",120,MarketID=12,Items=[{"Name":"monazite","SellPrice":1000,"Demand":200}])
    out=s.snapshot(None,START.timestamp()+120)
    assert out["outputValue"]==135000 and out["revenuePerHour"]==4050000
    observe("DockSRV",121)
    observe("MiningRefined",122,Type="platinum",Count=2)
    out=s.snapshot({"vessel":"Ship","updatedAt":row("Cargo",123)["timestamp"],"used":137,
        "capacity":200,"free":63,"limpets":0},START.timestamp()+180)
    assert out["refinedTons"]==137 and out["shipRefinedTons"]==2 and out["surfaceRefinedTons"]==135
    assert out["fillSeconds"] is None and out["hold"]["used"]==137
    # New system and ship-only session still allows the existing forecast.
    observe("FSDJump",181)
    observe("MiningRefined",182,Type="platinum",Count=4)
    out=s.snapshot({"vessel":"Ship","updatedAt":row("Cargo",183)["timestamp"],"used":4,
        "capacity":200,"free":196,"limpets":0},START.timestamp()+242)
    assert out["refinedTons"]==out["shipRefinedTons"]==4 and out["surfaceRefinedTons"]==0
    assert out["fillSeconds"]==2940
    # A surface-only session with no pickup must not calculate ship-fill.
    s=cls()
    observe("MiningRefined",0,srv=True,Type="monazite")
    out=s.snapshot({"vessel":"Ship","updatedAt":row("Cargo",1)["timestamp"],"used":0,
        "capacity":200,"free":200,"limpets":0},START.timestamp()+60)
    assert out["refinedTons"]==1 and out["fillSeconds"] is None
print("Rhino and ship refinery source counts, mixed session, transfer exclusion, valuation and ship-fill guard passed for both adapters")

# Exercise the actual reader's live append/vehicle path. Historical events
# seed context but are not credited to a newly started productivity session.
with TemporaryDirectory() as directory:
    root=Path(directory)
    now=datetime.now(timezone.utc).replace(microsecond=0)
    path=root/("Journal."+now.strftime("%Y-%m-%dT%H%M%S")+".01.log")
    def live(kind,**fields):
        return (json.dumps({"event":kind,"timestamp":now.isoformat(),**fields})+"\n").encode()
    path.write_bytes(live("Fileheader",gameversion="4.5.0.2",part=1)
        +live("LoadGame",Commander="Synthetic",GameMode="Solo",Ship="type8",ShipID=42)
        +live("Location",StarSystem="Example",SystemAddress=123)
        +live("Loadout",Ship="type8",ShipID=42,CargoCapacity=200)
        +live("LaunchSRV",SRVType="mev_rhino",PlayerControlled=True)
        +live("MiningRefined",Type="monazite"))
    reader=JournalReader(root)
    assert reader.poll()["miningSession"]["status"]=="waiting"
    def append(*events):
        with path.open("ab") as f:
            for e in events:f.write(e)
        return reader.poll()["miningSession"]
    out=append(*[live("MiningRefined",Type="$monazite_name;",Type_Localised="Monazite") for _ in range(67)])
    assert out["surfaceRefinedTons"]==67 and out["refinedTons"]==67
    out=append(live("CargoTransfer",Transfers=[{"Type":"monazite","Count":67,"Direction":"toship"}]),
        *[live("MiningRefined",Type="$monazite_name;",Type_Localised="Monazite") for _ in range(68)],
        live("CargoTransfer",Transfers=[{"Type":"monazite","Count":68,"Direction":"toship"}]))
    assert out["refinedTons"]==out["surfaceRefinedTons"]==135
    assert reader.poll()["miningSession"]["refinedTons"]==135
    out=append(live("DockSRV"),live("MiningRefined",Type="platinum",Count=2))
    assert out["refinedTons"]==137 and out["shipRefinedTons"]==2 and out["surfaceRefinedTons"]==135
    assert JournalReader(root).poll()["miningSession"]["status"]=="waiting"
print("Live journal Rhino throughput, historical isolation and same-record poll deduplication passed")
