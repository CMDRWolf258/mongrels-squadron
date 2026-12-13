"""Parity tests against current production Scout formulas, without loading EDMC."""
import ast
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standalone" / "scout"))
import ship_model as model

def definitions(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    result = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            result[node.name] = ast.dump(node, include_attributes=False)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    result[target.id] = ast.dump(node, include_attributes=False)
    return result

production = definitions(ROOT / "downloads/mongrel-scout/load.py")
candidate = definitions(ROOT / "standalone/scout/ship_model.py")
assert len(candidate) == 12, sorted(candidate)
for key, value in candidate.items():
    assert production[key] == value, f"Standalone ship formula diverged: {key}"

loadout = {"Modules":[
    {"Slot":"FrameShiftDrive","Item":"int_hyperdrive_overcharge_size5_class5",
     "Engineering":{"Modifiers":[{"Label":"FSDOptimalMass","Value":1800},
                                {"Label":"MaxFuelPerJump","Value":5.5}]}},
    {"Slot":"Slot01","Item":"int_guardianfsdbooster_size5"},
    {"Slot":"Slot02","Item":"int_fuelscoop_size5_class5"}]}
jump = model._extract_jump_model(loadout)
assert jump["kind"] == "sco" and jump["optimalMass"] == 1800
assert jump["maxFuelPerJump"] == 5.5 and jump["guardianBoost"] == 10.5
assert model._fuel_scoop_installed(loadout)
ship = {"jumpModel":jump,"unladenMass":500}
model._update_current_jump_range_locked(ship, {"fuelMain":12,"fuelReserve":1,"cargo":30})
assert ship["currentMass"] == 543 and ship["jumpFuelUsed"] == 5.5
assert ship["currentJumpRange"] > 0
model._update_current_jump_range_locked(ship, {"fuelMain":12,"fuelReserve":1,"cargo":200})
assert ship["currentMass"] == 713
assert model._extract_jump_model({"Modules":[]}) is None
model._update_current_jump_range_locked(ship, {})
assert ship["currentJumpRange"] is None
print("Standalone FSD candidate exactly matches production Scout formulas")


from inventory import ShipInventory
inventory = ShipInventory()
inventory.observe({"event":"Loadout","timestamp":"2026-12-13T00:00:00Z",
                   "Ship":"Type8","ShipID":8,"UnladenMass":500,**loadout},"Pilot")
assert inventory.snapshot()["ship"]["jumpModel"] == jump
assert inventory.snapshot()["ship"]["fuelScoopInstalled"]
assert "currentJumpRange" not in inventory.snapshot()["ship"], "Do not combine unassociated dashboard fuel"
inventory.observe({"event":"Loadout","timestamp":"2026-12-13T00:00:01Z",
                   "Ship":"Type8","ShipID":9,"Modules":[]},"Pilot")
assert "jumpModel" not in inventory.snapshot()["ship"]
assert inventory.snapshot()["ship"]["fuelScoopInstalled"] is False
print("Standalone historical loadout projection fixtures passed")


# Candidate calculation uses the shared formula only with coherent historical
# journal and dashboard data; a dashboard alone cannot prove commander identity.
from datetime import datetime, timezone, timedelta
from fuel_estimate import estimate, project_estimate
now = datetime.now(timezone.utc)
t = now.isoformat()
ship = {"source":"Loadout","timestamp":t,"shipId":8,"CargoCapacity":395,"UnladenMass":500,
        "FuelCapacity":{"Main":32,"Reserve":1},"jumpModel":jump}
cargo = {"source":"journal","timestamp":t,"count":30}
dashboard = {"status":"observed","timestamp":t,"Flags":1<<24,"Flags2":0,"cargo":30,
             "fuel":{"FuelMain":12,"FuelReservoir":1}}
sample = {"status":"observed","unread":False,"observation":{"commander":"Pilot","timestamp":t},
          "inventory":{"ship":ship,"cargo":cargo},"dashboard":dashboard}
fuel = estimate(sample,now)
assert fuel["status"] == "estimated_historical" and not fuel["commanderVerified"]
assert fuel["estimate"]["currentMass"] == 543
assert fuel["estimate"]["jumpFuelUsed"] == 5.5
assert fuel["estimate"]["currentJumpRange"] > 0
assert project_estimate(fuel) == fuel
assert estimate({**sample,"unread":True},now)["status"] == "recovering"
assert estimate({**sample,"dashboard":{**dashboard,"Flags":1<<26}},now)["status"] == "dashboard_not_main_ship"
assert estimate({**sample,"dashboard":{**dashboard,"Flags2":1}},now)["status"] == "dashboard_not_main_ship"
assert estimate({**sample,"dashboard":{**dashboard,"cargo":31}},now)["status"] == "cargo_unverified"
assert estimate({**sample,"dashboard":{**dashboard,"timestamp":(now-timedelta(seconds=10)).isoformat()}},now)["status"] == "observation_times_not_aligned"
assert estimate({**sample,"dashboard":{**dashboard,"fuel":{"FuelMain":0,"FuelReservoir":1}}},now)["status"] == "fuel_unverified"
assert estimate({**sample,"dashboard":{**dashboard,"fuel":{"FuelMain":33,"FuelReservoir":1}}},now)["status"] == "fuel_unverified"
assert estimate({**sample,"observation":{**sample["observation"],"shutdown_observed":True}},now)["status"] == "session_unverified"
assert estimate({**sample,"inventory":{**sample["inventory"],"cargo":None}},now)["status"] == "cargo_unverified"
assert project_estimate({**fuel,"commanderVerified":True})["estimate"] is None
print("Standalone conditional fuel estimate and invalidation fixtures passed")
