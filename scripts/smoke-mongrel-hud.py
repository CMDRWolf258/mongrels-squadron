from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path
from tempfile import TemporaryDirectory


class StubConfig:
    def __init__(self) -> None:
        self.values = {
            "MongrelScoutEnabled": 1,
            "MongrelScoutToken": "mscout_test",
            "MongrelScoutEndpoint": "https://example.invalid/scout",
        }

    def get_int(self, key: str) -> int:
        return int(self.values.get(key, 0) or 0)

    def get_bool(self, key: str) -> bool:
        return bool(self.values.get(key, 0))

    def get_str(self, key: str) -> str:
        value = self.values.get(key, "")
        return value if isinstance(value, str) else str(value)

    def set(self, key: str, value) -> None:
        self.values[key] = value


class DummySession:
    headers = {"User-Agent": "SmokeTest"}

    def post(self, *args, **kwargs):
        raise AssertionError("HUD smoke must not perform cloud network I/O")


tk = types.ModuleType("tkinter")
for name in ("Label", "IntVar", "StringVar", "Frame"):
    setattr(tk, name, type(name, (), {}))
tk.W = "w"
sys.modules["tkinter"] = tk

nb = types.ModuleType("myNotebook")
sys.modules["myNotebook"] = nb

timeout_session = types.ModuleType("timeout_session")
timeout_session.new_session = lambda timeout=8: DummySession()
sys.modules["timeout_session"] = timeout_session

config_module = types.ModuleType("config")
config_module.config = StubConfig()
sys.modules["config"] = config_module

monitor_module = types.ModuleType("monitor")
monitor_module.monitor = types.SimpleNamespace(is_live_galaxy=lambda: True)
sys.modules["monitor"] = monitor_module

root = Path(__file__).resolve().parents[1]
plugin_path = root / "downloads" / "mongrel-scout" / "load.py"
spec = importlib.util.spec_from_file_location("mongrel_scout_smoke", plugin_path)
assert spec and spec.loader
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)

import re
scout_heading = (Path(__file__).resolve().parents[1]/"downloads"/"mongrel-scout"/"README.md").read_text(encoding="utf-8").splitlines()[0]
scout_release = re.fullmatch(r"## Scout (\d+\.\d+\.\d+) — .+", scout_heading)
assert scout_release and plugin.PLUGIN_VERSION == scout_release.group(1), "Scout runtime and release notes disagree"
assert plugin.HUD_BRIDGE_HOST == "127.0.0.1"
assert plugin.HUD_BRIDGE_PORT == 43857
assert plugin.HUD_EVENT_LIMIT == 256
assert plugin.HUD_SITE_FEED_REFRESH_SECONDS == 30.0
assert plugin.HUD_MINING_REPORT_ENDPOINT == "https://ten16-archive.pages.dev/api/hud/mining-report"
assert plugin.HUD_MINING_CENTER_ENDPOINT == "https://ten16-archive.pages.dev/api/hud/mining-center"
assert plugin.HUD_MINING_DATA_ENDPOINT == "https://ten16-archive.pages.dev/api/mining"
assert plugin.HUD_MINING_CENTERS_ENDPOINT == "https://ten16-archive.pages.dev/api/mining-centers"
assert plugin.HUD_BRIDGE_VERSION == 9
assert plugin.KEY_LAST_SYSTEM == "MongrelScoutLastSystem"
assert plugin.KEY_LAST_SYSTEM_ADDRESS == "MongrelScoutLastSystemAddress"
assert plugin.KEY_CARGO_MISSIONS == "MongrelScoutCargoMissionCache"
assert plugin.KEY_CARGO_PRIORITY == "MongrelScoutCargoPriorityFaction"

expected_types = {
    "DockingRequested": "docking.requested",
    "DockingGranted": "docking.granted",
    "DockingDenied": "docking.denied",
    "DockingCancelled": "docking.cancelled",
    "DockingTimeout": "docking.timeout",
    "Docked": "docking.docked",
    "Undocked": "docking.undocked",
    "Location": "location.current",
    "CarrierJump": "carrier.jump",
    "CarrierJumpRequest": "carrier.jump_request",
    "CarrierJumpCancelled": "carrier.jump_cancelled",
    "CarrierStats": "carrier.stats",
    "FSDJump": "travel.fsd_jump",
    "SupercruiseEntry": "travel.supercruise_entry",
    "SupercruiseExit": "travel.supercruise_exit",
    "SupercruiseDestinationDrop": "travel.destination_drop",
    "Disembark": "player.disembark",
    "Embark": "player.embark",
    "ApproachSettlement": "facility.approach",
    "ShipTargeted": "combat.target",
    "HullDamage": "ship.hull",
    "Loadout": "ship.loadout",
    "Bounty": "bounty.awarded",
    "RedeemVoucher": "bounty.redeemed",
    "Died": "ship.died",
    "FSSDiscoveryScan": "exploration.honk",
    "FSSAllBodiesFound": "exploration.fss_complete",
    "Scan": "exploration.body_scan",
    "SAAScanComplete": "exploration.mapped",
    "FSSBodySignals": "exploration.body_signals",
    "SAASignalsFound": "exploration.surface_signals",
    "SellExplorationData": "exploration.sale",
    "MultiSellExplorationData": "exploration.sale",
}
assert plugin.HUD_EVENT_TYPES == expected_types

carrier_stats = {
    "event": "CarrierStats",
    "timestamp": "2026-10-02T22:00:00Z",
    "CarrierID": 3701258240,
    "Callsign": "ABC-123",
    "Name": "Pneuma",
    "DockingAccess": "SquadronFriends",
}
plugin._publish_hud_event("Wolf258", "Diaba", "", carrier_stats)
state = plugin._hud_state_snapshot()
assert state["ownerCarrier"]["carrierId"] == "3701258240"
assert state["ownerCarrier"]["name"] == "Pneuma"
assert json.loads(config_module.config.get_str(plugin.KEY_OWNER_CARRIER))["carrierId"] == "3701258240"

granted = {
    "event": "DockingGranted",
    "timestamp": "2026-10-02T22:01:00Z",
    "StarSystem": "Diaba",
    "SystemAddress": 123456789012345678,
    "StationName": "Pneuma",
    "StationType": "FleetCarrier",
    "MarketID": 3701258240,
    "LandingPad": 12,
}
normalized = plugin._normalize_hud_event("Wolf258", "Diaba", "", granted)
assert normalized is not None
assert normalized["type"] == "docking.granted"
assert normalized["relationship"] == "owner"
assert normalized["landingPad"] == 12
assert normalized["systemAddress"] == "123456789012345678"

plugin._publish_hud_event("Wolf258", "Diaba", "", granted)
state = plugin._hud_state_snapshot()
assert state["docking"]["status"] == "granted"
assert state["docking"]["station"]["relationship"] == "owner"
assert state["docking"]["station"]["marketId"] == "3701258240"

plugin._publish_hud_event(
    "Wolf258",
    "Diaba",
    "Pneuma",
    {
        "event": "Docked",
        "timestamp": "2026-10-02T22:02:00Z",
        "StarSystem": "Diaba",
        "SystemAddress": 123456789012345678,
        "StationName": "Pneuma",
        "StationType": "FleetCarrier",
        "MarketID": 3701258240,
    },
)
state = plugin._hud_state_snapshot()
assert state["station"]["name"] == "Pneuma"
assert state["station"]["relationship"] == "owner"

plugin._publish_hud_event(
    "Wolf258",
    "Diaba",
    "",
    {
        "event": "FSDJump",
        "timestamp": "2026-10-02T22:03:00Z",
        "StarSystem": "NGC 2546 Sector UZ-G d10-16",
        "SystemAddress": 987654321098765432,
    },
)
state = plugin._hud_state_snapshot()
assert state["system"]["name"] == "NGC 2546 Sector UZ-G d10-16"
assert state["system"]["address"] == "987654321098765432"
assert state["supercruise"] is True

plugin._publish_hud_event(
    "Wolf258",
    "NGC 2546 Sector UZ-G d10-16",
    "",
    {
        "event": "SupercruiseExit",
        "timestamp": "2026-10-02T22:04:00Z",
        "StarSystem": "NGC 2546 Sector UZ-G d10-16",
        "SystemAddress": 987654321098765432,
        "Body": "NGC 2546 Sector UZ-G d10-16 6 d",
        "BodyID": 37,
        "BodyType": "Planet",
    },
)
state = plugin._hud_state_snapshot()
assert state["supercruise"] is False

latest = plugin._hud_events_after(0, 0)
assert latest["latestSeq"] == 5
assert [row["type"] for row in latest["events"]] == [
    "carrier.stats",
    "docking.granted",
    "docking.docked",
    "travel.fsd_jump",
    "travel.supercruise_exit",
]
assert all(row["commander"] == "Wolf258" for row in latest["events"])
assert plugin._hud_events_after(4, 0)["events"][0]["type"] == "travel.supercruise_exit"

# Dashboard status feeds surface position and own-shield state without entering the event queue.
seq_before_status = plugin._hud_events_after(0, 0)["latestSeq"]
plugin.dashboard_entry("Wolf258", False, {
    "timestamp":"2026-10-02T22:04:10Z","Flags":(1<<3)|(1<<21)|(1<<26),"Flags2":0,
    "BodyName":"NGC 2546 Sector UZ-G d10-16 7 b","Latitude":-22.7738,"Longitude":-98.8161,
    "Altitude":14.0,"Heading":42.0,"PlanetRadius":1234567.0,"Pips":[4,2,6],"Fuel":{"FuelMain":27.5,"FuelReservoir":0.8},"Cargo":12,"FireGroup":3,
    "Destination":{"System":668059324240760,"Body":77,"Name":"Surface Signal #10"},
})
state = plugin._hud_state_snapshot()
assert state["status"]["shieldsUp"] is True
assert state["status"]["hasLatLong"] is True
assert state["status"]["inSrv"] is True
assert state["status"]["latitude"] == -22.7738
assert state["status"]["pips"] == [2.0, 1.0, 3.0]
assert state["status"]["fuelMain"] == 27.5
assert state["status"]["cargo"] == 12
assert state["status"]["fuelReserve"] == 0.8
assert "siteFeed" in state and "siteFeedStatus" in state
assert plugin._hud_events_after(0, 0)["latestSeq"] == seq_before_status

plugin._publish_hud_event("Wolf258","NGC 2546 Sector UZ-G d10-16","",{
    "event":"ShipTargeted","timestamp":"2026-10-02T22:04:20Z","TargetLocked":True,
    "Ship":"ferdelance","Ship_Localised":"Fer-de-Lance","PilotName":"Test Target","PilotRank":"Elite","ScanStage":3,
    "ShieldHealth":73.5,"HullHealth":88.0,"LegalStatus":"Wanted","Bounty":3842610,
    "Subsystem":"int_powerplant","Subsystem_Localised":"Power Plant","SubsystemHealth":62.0,
})
state = plugin._hud_state_snapshot()
assert state["target"]["pilotName"] == "Test Target"
assert state["target"]["bounty"] == 3842610
assert state["target"]["modules"]["power plant"]["health"] == 62.0
plugin._publish_hud_event("Wolf258","NGC 2546 Sector UZ-G d10-16","",{
    "event":"ShipTargeted","timestamp":"2026-10-02T22:04:21Z","TargetLocked":True,
    "Ship":"ferdelance","Ship_Localised":"Fer-de-Lance","PilotName":"Test Target",
    "Subsystem":"int_hyperdrive","Subsystem_Localised":"Frame Shift Drive","SubsystemHealth":71.0,
})
state = plugin._hud_state_snapshot()
assert set(state["target"]["modules"]) == {"power plant","frame shift drive"}
plugin._publish_hud_event("Wolf258","NGC 2546 Sector UZ-G d10-16","",{
    "event":"Loadout","timestamp":"2026-10-02T22:04:22Z","Ship":"cutter","ShipName":"Honey Badger","ShipIdent":"MONGRL",
    "UnladenMass":1000.0,"MaxJumpRange":31.127644,"CargoCapacity":512,"FuelCapacity":{"Main":64.0,"Reserve":1.0},
    "Modules":[
        {"Slot":"FrameShiftDrive","Item":"int_hyperdrive_size6_class5","Engineering":{"Modifiers":[{"Label":"FSDOptimalMass","Value":1800.0,"OriginalValue":1800.0}]}},
        {"Slot":"Slot01_Size5","Item":"int_guardianfsdbooster_size5_class1"}
    ]
})
ship_state=plugin._hud_state_snapshot()["ship"]
assert ship_state["name"]=="Honey Badger" and ship_state["maxJumpRange"]==31.127644 and ship_state["fuelCapacity"]==64.0
assert ship_state["unladenMass"]==1000.0 and ship_state["jumpModel"]["class"]==6 and ship_state["jumpModel"]["rating"]=="A"
assert 31.59 < ship_state["currentJumpRange"] < 31.61
assert ship_state["currentMass"]==1040.3 and ship_state["jumpFuelUsed"]==8.0
# EDMC's cached module dictionary can rebuild the jump model after a plugin restart.
with plugin._hud_condition:
    plugin._hud_state["ship"]["jumpModel"] = None
plugin._update_hud_ship_from_edmc_state({
    "ShipName":"Honey Badger","ShipType":"cutter","UnladenMass":1000.0,"MaxJumpRange":31.127644,
    "CargoCapacity":512,"FuelCapacity":{"Main":64.0,"Reserve":1.0},
    "Modules":{
        "FrameShiftDrive":{"Slot":"FrameShiftDrive","Item":"int_hyperdrive_size6_class5","Engineering":{"Modifiers":[{"Label":"FSDOptimalMass","Value":1800.0}]}},
        "Slot01_Size5":{"Slot":"Slot01_Size5","Item":"int_guardianfsdbooster_size5_class1"}
    }
})
assert plugin._hud_state_snapshot()["ship"]["jumpModel"]["guardianBoost"]==10.5
assert 31.59 < plugin._hud_state_snapshot()["ship"]["currentJumpRange"] < 31.61
plugin._publish_hud_event("Wolf258","NGC 2546 Sector UZ-G d10-16","",{"event":"HullDamage","timestamp":"2026-10-02T22:04:23Z","Health":0.873})
assert plugin._hud_state_snapshot()["ship"]["hullHealth"] == 87.3
bounty_event=plugin._normalize_hud_event("Wolf258","NGC 2546 Sector UZ-G d10-16","",{"event":"Bounty","timestamp":"2026-10-02T22:04:24Z","TotalReward":842615,"Target":"python"})
assert bounty_event and bounty_event["type"]=="bounty.awarded" and bounty_event["totalReward"]==842615
redeem_event=plugin._normalize_hud_event("Wolf258","Diaba","",{"event":"RedeemVoucher","timestamp":"2026-10-02T22:04:25Z","Type":"bounty","Amount":900000})
assert redeem_event and redeem_event["type"]=="bounty.redeemed" and redeem_event["amount"]==900000
plugin.cmdr_data({"ship":{"shipName":"Honey Badger","health":{"hull":0.941}}},False)
assert plugin._hud_state_snapshot()["ship"]["hullHealth"]==94.1

# Unknown journal events do not enter the local bridge.
assert plugin._normalize_hud_event("Wolf258", "Diaba", "", {"event": "Cargo"}) is None

# Station-host telemetry preserves 64-bit system IDs exactly and survives a target clear.
plugin._last_system_address = 668059324240760
plugin.dashboard_entry(
    "Wolf258",
    False,
    {
        "timestamp": "2026-10-02T22:04:30Z",
        "BodyName": "NGC 2546 Sector UZ-G d10-16 9 a",
        "Destination": {
            "System": 668059324240760,
            "Body": 61,
            "Name": "Rivers Hub",
        },
    },
)
plugin.dashboard_entry(
    "Wolf258",
    False,
    {
        "timestamp": "2026-10-02T22:04:31Z",
        "BodyName": "NGC 2546 Sector UZ-G d10-16 9 a",
    },
)
visit = plugin._build_station_visit_payload(
    {
        "event": "DockingRequested",
        "timestamp": "2026-10-02T22:04:32Z",
        "StarSystem": "NGC 2546 Sector UZ-G d10-16",
        "SystemAddress": 668059324240760,
        "StationName": "Rivers Hub",
        "StationType": "Outpost",
        "MarketID": 4391607555,
    },
    {
        "SystemAddress": 668059324240760,
        "Body": "NGC 2546 Sector UZ-G d10-16 9 a",
        "BodyID": 61,
        "BodyType": "Planet",
    },
    "NGC 2546 Sector UZ-G d10-16",
    "Rivers Hub",
)
assert visit is not None
assert visit["kind"] == "facility_visit"
assert visit["systemAddress"] == "668059324240760"
assert visit["dashboard"]["destination"]["name"] == ""
assert visit["dashboard"]["lastDestination"]["name"] == "Rivers Hub"
assert visit["dashboard"]["lastDestination"]["systemAddress"] == "668059324240760"
assert "commander" not in visit
assert "cmdr" not in visit

# Local Commander identity never changes the existing cloud facility payload.
facility = plugin._build_facility_payload(
    {
        "event": "ApproachSettlement",
        "timestamp": "2026-10-02T22:05:00Z",
        "StarSystem": "Diaba",
        "SystemAddress": 123456789012345678,
        "Name": "Test Settlement",
        "MarketID": 123456,
        "BodyID": 7,
        "BodyName": "Diaba 2 a",
        "Latitude": 10.5,
        "Longitude": -20.25,
    },
    "Diaba",
)
assert facility is not None
assert "commander" not in facility
assert "cmdr" not in facility

# Local cargo state uses EDMC CargoJSON and keeps mission requirements separated
# by issuing faction while sharing the physical cargo hold only once.
for mission_id, count, faction in [
    (7001, 30, "Regiment of Imperial Mongrels"),
    (7002, 46, "Regiment of Imperial Mongrels"),
    (7003, 40, "Perez Ring Brewery"),
]:
    plugin._update_cargo_missions_from_journal("Wolf258", {
        "event": "MissionAccepted",
        "timestamp": f"2026-10-04T10:00:0{mission_id - 7001}Z",
        "MissionID": mission_id,
        "Name": "Mission_Mining_name",
        "LocalisedName": f"Mine {count} units of Osmium",
        "Commodity": "$Osmium_Name;",
        "Commodity_Localised": "Osmium",
        "Faction": faction,
        "Count": count,
        "Wing": mission_id == 7003,
    })
plugin._update_cargo_missions_from_journal("Wolf258", {
    "event": "MissionAccepted",
    "timestamp": "2026-10-04T10:00:04Z",
    "MissionID": 7100,
    "Name": "Mission_Delivery_name",
    "LocalisedName": "Deliver 100 units of Gold",
    "Commodity": "$Gold_Name;",
    "Commodity_Localised": "Gold",
    "Count": 100,
})
cargo_state = {
    "CargoCapacity": 512,
    "CargoJSON": {
        "Vessel": "Ship",
        "Inventory": [
            {"Name": "osmium", "Count": 20, "Stolen": 0, "MissionID": 7001},
            {"Name": "osmium", "Count": 51, "Stolen": 0},
            {"Name": "gold", "Count": 100, "Stolen": 0, "MissionID": 7100},
            {"Name": "drones", "Count": 29, "Stolen": 0},
            {"Name": "lowtemperaturediamond", "Count": 6, "Stolen": 6},
        ],
    },
}
cargo = plugin._build_local_cargo_state("Wolf258", cargo_state, "2026-10-04T10:01:00Z")
assert cargo is not None
assert cargo["used"] == 206 and cargo["capacity"] == 512 and cargo["free"] == 306
assert cargo["limpets"] == 29
needs = {(row["faction"], row["key"]): row for row in cargo["missionNeeds"]}
mongrel_osmium = needs[("Regiment of Imperial Mongrels", "osmium")]
perez_osmium = needs[("Perez Ring Brewery", "osmium")]
unknown_gold = needs[("Faction Unknown", "gold")]
assert mongrel_osmium["required"] == 76
assert mongrel_osmium["inHold"] == 71
assert mongrel_osmium["stillNeeded"] == 5
assert perez_osmium["required"] == 40
assert perez_osmium["inHold"] == 0
assert perez_osmium["stillNeeded"] == 40
assert mongrel_osmium["missionReservedInHold"] == 20
assert unknown_gold["inHold"] == 100 and unknown_gold["ready"] is True
assert cargo["priorityMode"] == "auto" and cargo["priorityFaction"] == ""
assert [row["faction"] for row in cargo["missionNeeds"]] == [
    "Regiment of Imperial Mongrels",
    "Perez Ring Brewery",
    "Faction Unknown",
]

# Switching Next Run reallocates only interchangeable cargo. The 20 t tagged to
# mission 7001 remains with the Mongrels while Perez receives shared Osmium first.
perez_first = plugin._apply_cargo_priority(cargo, "Perez Ring Brewery")
perez_needs = {(row["faction"], row["key"]): row for row in perez_first["missionNeeds"]}
assert perez_first["priorityFaction"] == "Perez Ring Brewery"
assert perez_needs[("Perez Ring Brewery", "osmium")]["inHold"] == 40
assert perez_needs[("Perez Ring Brewery", "osmium")]["ready"] is True
assert perez_needs[("Regiment of Imperial Mongrels", "osmium")]["missionReservedInHold"] == 20
assert perez_needs[("Regiment of Imperial Mongrels", "osmium")]["inHold"] == 31
assert perez_needs[("Regiment of Imperial Mongrels", "osmium")]["stillNeeded"] == 45
assert perez_needs[("Faction Unknown", "gold")]["inHold"] == 100

auto_again = plugin._apply_cargo_priority(perez_first, "")
assert auto_again["priorityMode"] == "auto"
assert [row["faction"] for row in auto_again["missionNeeds"]] == [
    "Regiment of Imperial Mongrels",
    "Perez Ring Brewery",
    "Faction Unknown",
]
assert cargo["stolenItems"] == [{"key": "lowtemperaturediamond", "name": "Low Temperature Diamonds", "count": 6}]
assert {row["key"]: row["count"] for row in cargo["items"]} == {"gold": 100, "osmium": 71}
assert config_module.config.get_str(plugin.KEY_CARGO_MISSIONS)

# Partial wing delivery reduces only that faction's outstanding requirement. The
# shared hold remains allocated once, so the same Osmium cannot make both groups ready.
plugin._update_cargo_missions_from_journal("Wolf258", {
    "event": "CargoDepot",
    "MissionID": 7003,
    "ItemsDelivered": 10,
    "TotalItemsToDeliver": 40,
})
cargo = plugin._build_local_cargo_state("Wolf258", cargo_state)
needs = {(row["faction"], row["key"]): row for row in cargo["missionNeeds"]}
assert needs[("Regiment of Imperial Mongrels", "osmium")]["stillNeeded"] == 5
assert needs[("Perez Ring Brewery", "osmium")]["remaining"] == 30
assert needs[("Perez Ring Brewery", "osmium")]["stillNeeded"] == 30

# Mission lifecycle removes completed requirements, and cached mission details survive
# a Scout restart even though Elite's startup Missions event does not repeat commodity/count.
plugin._update_cargo_missions_from_journal("Wolf258", {"event": "MissionCompleted", "MissionID": 7001})
assert 7001 not in {row["missionId"] for row in plugin._cargo_mission_rows("Wolf258")}
saved_missions = config_module.config.get_str(plugin.KEY_CARGO_MISSIONS)
with plugin._cargo_missions_lock:
    plugin._cargo_missions.clear()
plugin._restore_cargo_missions()
assert config_module.config.get_str(plugin.KEY_CARGO_MISSIONS) == saved_missions
assert {row["missionId"] for row in plugin._cargo_mission_rows("Wolf258")} == {7002, 7003, 7100}
assert {row["missionId"]: row.get("faction") for row in plugin._cargo_mission_rows("Wolf258")}[7003] == "Perez Ring Brewery"

# If Elite reports an active MissionID that Scout never cached (for example a
# mission accepted before an update), recover its original MissionAccepted
# details locally from recent journal history instead of silently omitting it.
with TemporaryDirectory() as journal_dir:
    journal_path = Path(journal_dir) / "Journal.2026-10-05T220000.01.log"
    journal_path.write_text(
        "\n".join([
            json.dumps({
                "timestamp":"2026-10-05T22:10:00Z","event":"MissionAccepted","MissionID":7999,
                "Name":"Mission_Mining_name","LocalisedName":"Mine 45 units of Osmium",
                "Commodity":"$Osmium_Name;","Commodity_Localised":"Osmium",
                "Faction":"The Consortium","Count":45,"Wing":False,
            }),
            json.dumps({
                "timestamp":"2026-10-05T22:25:00Z","event":"CargoDepot","MissionID":7999,
                "ItemsDelivered":5,"TotalItemsToDeliver":45,
            }),
        ]) + "\n",
        encoding="utf-8",
    )
    plugin.monitor.currentdir = journal_dir
    plugin._update_cargo_missions_from_journal("Wolf258", {
        "event":"Missions",
        "Active":[
            {"MissionID":7002},
            {"MissionID":7003},
            {"MissionID":7100},
            {"MissionID":7999},
        ],
    })
    recovered = {row["missionId"]: row for row in plugin._cargo_mission_rows("Wolf258")}
    assert recovered[7999]["commodity"] == "osmium"
    assert recovered[7999]["faction"] == "The Consortium"
    assert recovered[7999]["count"] == 45
    assert recovered[7999]["delivered"] == 5
    plugin.monitor.currentdir = None

# EDMC increments its shared Cargo dictionary when an SRV collects a mining
# rig's ore, then increments it again when transferring toShip. Neither SRV
# pickup nor SRV ejection may change ship tonnage; only transfer changes it.
srv_test={
    "CargoCapacity":64,
    "Cargo": {"gold":10,"drones":2},
    "CargoJSON":{"Vessel":"Ship","Inventory":[
        {"Name":"gold","Count":10,"Stolen":0},
        {"Name":"drones","Count":2,"Stolen":0},
    ]},
}
with plugin._hud_condition:
    plugin._hud_state["status"]={"inSrv":False}
plugin._hud_srv_cargo_ghosts.clear()
plugin._hud_srv_vehicle.clear()
plugin._update_hud_cargo_from_edmc_state("Wolf258",srv_test)
assert plugin._hud_state["cargo"]["used"]==12
launch={"event":"LaunchSRV"}
plugin._update_hud_cargo_from_edmc_state("Wolf258",srv_test,entry=launch)
srv_test["Cargo"]["gold"]=13
plugin._update_hud_cargo_from_edmc_state("Wolf258",srv_test,entry={"event":"CollectCargo","Type":"gold","Count":3})
assert plugin._hud_state["cargo"]["used"]==12, "Collecting 3t into SRV cannot increase ship cargo"
assert plugin._hud_state["cargo"]["free"]==52
assert {v["key"]:v["count"] for v in plugin._hud_state["cargo"]["items"]}=={"gold":10}
# On transfer, EDMC adds those tons again. Keep the SRV ghost correction,
# so that only the ship's actual 2t receipt increases the displayed total.
srv_test["Cargo"]["gold"]=15
plugin._update_hud_cargo_from_edmc_state("Wolf258",srv_test,entry={
    "event":"CargoTransfer","Transfers":[{"Type":"gold","Count":2,"Direction":"toship"}]})
assert plugin._hud_state["cargo"]["used"]==14
assert {v["key"]:v["count"] for v in plugin._hud_state["cargo"]["items"]}=={"gold":12}
# Eject the 1t left in SRV: EDMC Cargo falls but ship cargo stays unchanged.
srv_test["Cargo"]["gold"]=14
plugin._update_hud_cargo_from_edmc_state("Wolf258",srv_test,entry={"event":"EjectCargo","Type":"gold","Count":1})
assert plugin._hud_state["cargo"]["used"]==14
# When the player docks the SRV, the stale Status flag must not falsely
# classify future ship pickups as SRV activity.
plugin._update_hud_cargo_from_edmc_state("Wolf258",srv_test,entry={"event":"DockSRV"})
# An authoritative Ship Cargo snapshot zeroes the accumulated correction,
# even if EDMC's CargoJSON still contains the earlier 10t snapshot.
srv_test["Cargo"]["gold"]=12
plugin._update_hud_cargo_from_edmc_state("Wolf258",srv_test,entry={
    "event":"Cargo","Vessel":"Ship",
    "Inventory":[{"Name":"gold","Count":12},{"Name":"drones","Count":2}]})
assert plugin._hud_state["cargo"]["used"]==14
assert plugin._hud_srv_cargo_ghosts["wolf258"]=={}
# SRV Cargo snapshot must remain excluded, even if EDMC supplies Cargo fallback.
assert plugin._build_local_cargo_state("Wolf258",{
    "Cargo":{"gold":500},
    "CargoJSON":{"Vessel":"SRV","Inventory":[{"Name":"gold","Count":2}]},
},srv_ghosts={"gold":5}) is None
# Different commanders on the same PC must never inherit a different SRV
# ghost correction or transient vehicle status.
assert plugin._hud_cargo_ghost_adjustments("Other",{"event":"CollectCargo","Type":"gold","Count":1})=={}
assert plugin._hud_srv_cargo_ghosts.get("other",{})=={}
print("✓ SRV rig pickups, transfers, ejections, ship snapshots and CMDR isolation preserve ship cargo")

# Elite writes CargoTransfer when items are moved under the ship, before
# boarding. EDMC CargoJSON can still be an older Ship snapshot or even an
# SRV snapshot. The ship HUD must honor the confirmed transfer immediately.
plugin._hud_ship_transfer_rows.clear()
plugin._hud_srv_cargo_ghosts.clear()
plugin._hud_srv_vehicle.clear()
test_ship={
    "CargoCapacity":289,
    "Cargo":{"methanolmonohydratecrystals":59},
    "CargoJSON":{"Vessel":"Ship","Inventory":[
        {"Name":"methanolmonohydratecrystals",
         "Name_Localised":"Methanol Monohydrate Crystals","Count":59,"Stolen":0},
    ]},
}
with plugin._hud_condition:
    plugin._hud_state["commander"]="Wolf258"
    plugin._hud_state["status"]={"inSrv":False}
plugin._update_hud_cargo_from_edmc_state("Wolf258",test_ship,entry={
    "event":"Cargo","Vessel":"Ship","Inventory":test_ship["CargoJSON"]["Inventory"],
})
assert plugin._hud_state["cargo"]["used"]==59
assert plugin._hud_state["cargo"]["capacity"]==289
plugin._update_hud_cargo_from_edmc_state("Wolf258",test_ship,entry={"event":"LaunchSRV"})
# Suppose Scout missed the SRV pickups (e.g. Scout was started mid-session):
# EDMC state["Cargo"] contains an SRV-inflated total but its CargoJSON is stale.
test_ship["Cargo"]["methanolmonohydratecrystals"]=193
plugin._update_hud_cargo_from_edmc_state("Wolf258",test_ship,entry={
    "event":"CargoTransfer",
    "Transfers":[{"Type":"methanolmonohydratecrystals",
                  "Type_Localised":"Methanol Monohydrate Crystals",
                  "Count":67,"Direction":"toship"}],
})
live_cargo=plugin._hud_state["cargo"]
assert live_cargo["used"]==126 and live_cargo["free"]==163
assert live_cargo["items"]==[{"key":"methanolmonohydratecrystals",
                               "name":"Methanol Monohydrate Crystals",
                               "count":126,"missionCount":0}]
# A later, unrelated journal event must NOT reintroduce old CargoJSON.
plugin._update_hud_cargo_from_edmc_state("Wolf258",test_ship,entry={"event":"FSSDiscoveryScan"})
assert plugin._hud_state["cargo"]["used"]==126
test_ship["CargoJSON"]={"Vessel":"SRV","Inventory":[{"Name":"methanolmonohydratecrystals","Count":6}]}
plugin._update_hud_cargo_from_edmc_state("Wolf258",test_ship,entry={"event":"Cargo","Vessel":"SRV"})
assert plugin._hud_state["cargo"]["used"]==126
# Reversing 6t back into the Rhino removes exactly 6t from ship cargo,
# regardless of the stale in-SRV inventory data.
plugin._update_hud_cargo_from_edmc_state("Wolf258",test_ship,entry={
    "event":"CargoTransfer","Transfers":[
        {"Type":"methanolmonohydratecrystals","Count":6,"Direction":"tosrv"},
    ],
})
assert plugin._hud_state["cargo"]["used"]==120
# A different commander cannot inherit another commander's transfer overlay.
assert plugin._hud_ship_transfer_rows.get("another pilot") is None
# When Elite supplies a full authoritative ship Cargo snapshot, clear the
# transfer override and use the actual journal inventory without double count.
test_ship["Cargo"]["methanolmonohydratecrystals"]=120
plugin._update_hud_cargo_from_edmc_state("Wolf258",test_ship,entry={
    "event":"Cargo","Vessel":"Ship","Inventory":[
        {"Name":"methanolmonohydratecrystals",
         "Name_Localised":"Methanol Monohydrate Crystals","Count":120},
    ],
})
assert plugin._hud_state["cargo"]["used"]==120
assert "wolf258" not in plugin._hud_ship_transfer_rows

# CargoTransfer preserves pre-existing mission reservation metadata rather
# than consuming a tagged mission stack as ordinary interchangeable cargo.
mission_state={
    "CargoCapacity":100,
    "Cargo":{"gold":5},
    "CargoJSON":{"Vessel":"Ship","Inventory":[
        {"Name":"gold","Count":5,"Stolen":0,"MissionID":7100},
    ]},
}
plugin._update_hud_cargo_from_edmc_state("Wolf258",mission_state,entry={
    "event":"Cargo","Vessel":"Ship","Inventory":mission_state["CargoJSON"]["Inventory"],
})
plugin._update_hud_cargo_from_edmc_state("Wolf258",mission_state,entry={
    "event":"CargoTransfer","Transfers":[{"Type":"gold","Count":3,"Direction":"toship"}],
})
assert plugin._hud_state["cargo"]["used"]==8
assert plugin._hud_state["cargo"]["_allocation"]["missionAvailable"]["7100\u0000gold"]==5
assert plugin._hud_state["cargo"]["_allocation"]["sharedAvailable"]["gold"]==3
plugin._hud_ship_transfer_rows.clear()

# SRV Cargo.json must never overwrite the retained ship-cargo snapshot.
assert plugin._build_local_cargo_state("Wolf258", {"CargoJSON": {"Vessel": "SRV", "Inventory": [{"Name": "gold", "Count": 2, "Stolen": 0}]}}) is None

print("✓ Mongrel Scout 1.12.0 local HUD bridge covers cargo journal backfill, dynamic faction-priority cargo math, exact mission reservations, surface HUD state, and authenticated mining-report proxying")


# Trade diagnostic state is local-only and never relaxes eligibility.
sale_event = {
    "event": "MarketSell",
    "timestamp": "2026-10-09T01:10:00Z",
    "Count": 20,
    "TotalSale": 400000,
    "AvgPricePaid": 12000,
}
plugin._update_trade_activity_status(sale_event, {"verified": False, "source": "unknown"}, None, True)
assert plugin._hud_state_snapshot()["tradeActivity"]["reason"] == "purchase_origin_unknown"
plugin._update_trade_activity_status(sale_event, {"verified": True, "stationType": "Coriolis", "stationFaction": "The Consortium"}, {"event": "MarketSell"}, True)
assert plugin._hud_state_snapshot()["tradeActivity"]["status"] == "queued"

original_session = plugin._session
class MockTradeResponse:
    status_code = 200
    def __init__(self, body):
        self.body = body
    def json(self):
        return self.body

class MockTradeSession:
    headers = {"User-Agent": "EDMC/Smoke"}
    def __init__(self, body):
        self.body = body
    def post(self, *args, **kwargs):
        return MockTradeResponse(self.body)

trade_batch = [{"event": "MarketSell", "timestamp": sale_event["timestamp"], "commodity": "Gold"}]
try:
    plugin._session = MockTradeSession({"ok": True, "received": 1, "normalized": 0, "rejected": 1})
    success, retryable = plugin._send_activity_batch("https://example.invalid/scout-activity", "mscout_test", trade_batch)
    assert success is False and retryable is False
    trade_status = plugin._hud_state_snapshot()["tradeActivity"]
    assert trade_status["status"] == "excluded" and trade_status["reason"] == "server_rejected"
    assert trade_status["serverRejected"] == 1

    plugin._session = MockTradeSession({"ok": True, "received": 1, "normalized": 1, "rejected": 0, "added": 1})
    success, retryable = plugin._send_activity_batch("https://example.invalid/scout-activity", "mscout_test", trade_batch)
    assert success is True and retryable is False
    trade_status = plugin._hud_state_snapshot()["tradeActivity"]
    assert trade_status["status"] == "accepted" and trade_status["serverNormalized"] == 1

    plugin._session = MockTradeSession({"ok": True, "received": 2, "normalized": 1, "rejected": 1})
    success, retryable = plugin._send_activity_batch("https://example.invalid/scout-activity", "mscout_test", trade_batch)
    assert success is True and retryable is False
    assert plugin._hud_state_snapshot()["tradeActivity"]["status"] == "partial"
finally:
    plugin._session = original_session

print("✓ Trade diagnostics preserve eligibility exclusions and distinguish server rejection from acceptance")

# Surveyor restart regression: after a complete EDMC restart there can be NO
# new journal event, but the local HUD must already display persisted scans.
# No BGS uploads, remote reads, or other HUD pipeline changes are required.
assert "_schedule_surveyor_startup_restore" in plugin.plugin_start3.__code__.co_names
surveyor_spec = importlib.util.spec_from_file_location(
    "surveyor_smoke_restart", root / "downloads" / "mongrel-scout" / "surveyor.py")
assert surveyor_spec and surveyor_spec.loader
surveyor_mod = importlib.util.module_from_spec(surveyor_spec)
surveyor_spec.loader.exec_module(surveyor_mod)
original_surveyor = plugin._get_surveyor
original_schedule = plugin._schedule_surveyor_history
original_monitor_dir = getattr(plugin.monitor, "currentdir", None)
original_monitor_cmdr = getattr(plugin.monitor, "cmdr", None)
try:
    with TemporaryDirectory() as tmp:
        fixture_root = Path(tmp)
        journal_dir = fixture_root / "journals"
        journal_dir.mkdir()
        journal_file = journal_dir / "Journal.2026-10-12T001800.01.log"
        journal_file.write_text(
            "\n".join(json.dumps(row) for row in [
                {"timestamp": "2026-10-12T00:18:00Z", "event": "Fileheader"},
                {"timestamp": "2026-10-12T00:18:01Z", "event": "Commander", "Name": "Wolf258"},
            ]) + "\n", encoding="utf-8")
        saved = surveyor_mod.Surveyor(fixture_root / "surveyor.sqlite3")
        system = "NGC 2546 Sector XR-F b39-1"
        address = 123456789123456789
        saved.apply("Wolf258", {"event": "FSDJump", "timestamp": "2026-10-12T00:18:02Z",
            "StarSystem": system, "SystemAddress": address})
        saved.apply("Wolf258", {"event": "FSSDiscoveryScan",
            "timestamp": "2026-10-12T00:18:03Z", "BodyCount": 10})
        for bid in range(1, 11):
            saved.apply("Wolf258", {"event": "Scan",
                "timestamp": f"2026-10-12T00:18:{bid+3:02d}Z",
                "BodyID": bid, "BodyName": f"{system} {bid}",
                "PlanetClass": "High metal content body", "MassEM": 0.3,
                "DistanceFromArrivalLS": 300 + bid * 100,
                "WasDiscovered": False, "WasMapped": False,
                "ScanType": "Detailed"})
        saved.apply("Wolf258", {"event": "SAAScanComplete",
            "timestamp": "2026-10-12T00:18:20Z",
            "BodyID": 1, "BodyName": f"{system} 1",
            "ProbesUsed": 4, "EfficiencyTarget": 6})
        plugin._get_surveyor = lambda: surveyor_mod.Surveyor(fixture_root / "surveyor.sqlite3")
        schedule_requests = []
        plugin._schedule_surveyor_history = lambda cmdr: schedule_requests.append(cmdr)
        plugin.monitor.currentdir = str(journal_dir)
        plugin.monitor.cmdr = "Wolf258"
        plugin._hud_state["commander"] = ""
        plugin._hud_state["exploration"] = None
        plugin._run_surveyor_startup_restore()  # simulate EDMC restart, no events
        restored = plugin._hud_state["exploration"]
        assert restored["system"]["name"] == system
        assert restored["personallyScannedBodies"] == 10
        assert restored["personallyMappedBodies"] == 1
        assert restored["mappingAdvisor"]["targets"][0]["bodyId"] != "1"
        assert schedule_requests == ["Wolf258"]

        # A live event for a different Commander must win the startup race.
        plugin._hud_state["commander"] = "Other CMDR"
        plugin._hud_state["exploration"] = None
        plugin._run_surveyor_startup_restore()
        assert plugin._hud_state["exploration"] is None

        # Conflicting monitor and journal Commander must not show wrong data.
        plugin._hud_state["commander"] = ""
        plugin.monitor.cmdr = "Other CMDR"
        plugin._run_surveyor_startup_restore()
        assert plugin._hud_state["exploration"] is None
finally:
    plugin._get_surveyor = original_surveyor
    plugin._schedule_surveyor_history = original_schedule
    if original_monitor_dir is None:
        plugin.monitor.__dict__.pop("currentdir", None)
    else:
        plugin.monitor.currentdir = original_monitor_dir
    if original_monitor_cmdr is None:
        plugin.monitor.__dict__.pop("cmdr", None)
    else:
        plugin.monitor.cmdr = original_monitor_cmdr
print("✓ Surveyor startup restores FSS/DSS SQLite data with no journal event and rejects crossed Commander identities")


# An unnamed replacement ship must not display the last named hull's callsign.
# EDMC state may learn the replacement before a complete Loadout arrives.
with plugin._hud_condition:
    plugin._hud_state["ship"] = {
        "name": "Honey Badger", "ident": "MONGRL", "type": "Cutter", "shipId": 42,
        "fuelCapacity": 64.0, "fuelScoopInstalled": True,
        "jumpModel": {"kind": "standard"},
    }
plugin._update_hud_ship_from_edmc_state({
    "ShipType": "AnacondaMkII", "ShipID": 777, "ShipName": "", "ShipIdent": "",
    "MaxJumpRange": 38.5, "CargoCapacity": 320,
})
unnamed = plugin._hud_state_snapshot()["ship"]
assert not unnamed.get("name") and not unnamed.get("ident")
assert unnamed["type"] == "Anaconda Mk II" and unnamed["shipId"] == 777
assert unnamed["maxJumpRange"] == 38.5 and unnamed["cargoCapacity"] == 320
assert "jumpModel" not in unnamed and "fuelCapacity" not in unnamed

# Frontier's Loadout event, not only a cached EDMC state change, must explicitly
# clear an old custom name, and must keep the new hull's own performance data.
plugin._publish_hud_event("Wolf258", "Diaba", "", {
    "event": "Loadout", "timestamp": "2026-10-26T00:15:00Z",
    "Ship": "AnacondaMkII", "ShipID": 777, "ShipName": "", "ShipIdent": "",
    "MaxJumpRange": 38.5, "CargoCapacity": 320, "UnladenMass": 700.0,
    "FuelCapacity": {"Main": 64.0, "Reserve": 1.0},
})
unnamed = plugin._hud_state_snapshot()["ship"]
assert unnamed["name"] == "" and unnamed["ident"] == ""
assert unnamed["type"] == "Anaconda Mk II" and unnamed["shipId"] == 777
assert unnamed["cargoCapacity"] == 320 and unnamed["maxJumpRange"] == 38.5
# A new custom name replaces the fallback; removing it again restores the type.
plugin._publish_hud_event("Wolf258", "Diaba", "", {
    "event": "Loadout", "Ship": "AnacondaMkII", "ShipID": 777,
    "ShipName": "Second Wind", "ShipIdent": "WOLF",
})
assert plugin._hud_state_snapshot()["ship"]["name"] == "Second Wind"
plugin._publish_hud_event("Wolf258", "Diaba", "", {
    "event": "Loadout", "Ship": "AnacondaMkII", "ShipID": 777,
    "ShipName": "", "ShipIdent": "",
})
assert plugin._hud_state_snapshot()["ship"]["name"] == ""
assert plugin._hud_state_snapshot()["ship"]["type"] == "Anaconda Mk II"
print("✓ Unnamed Anaconda Mk II falls back to ship type; old custom names are cleared")


# Raven construction requirements and shared carrier inventory remain separate
# from the existing cargo mission model. No live network calls in this smoke test.
raven = plugin._get_raven_module()
raw = [
    {"buildId": "a", "buildName": "First", "systemName": "Diaba", "marketId": 100,
     "commodities": {"steel": 100, "water": 0, "aluminium": 20},
     "linkedFC": [{"marketId": 123}]},
    {"buildId": "b", "buildName": "Second", "systemName": "Diaba", "marketId": 101,
     "commodities": {"steel": 100}, "linkedFC": [{"marketId": 123}]},
]
snapshot = {"projects": [raven.project_view(p) for p in raw], "primary": "",
            "stocks": {"123": {"steel": 120, "aluminium": 0}}, "updatedAt": "2026-01-01T00:00:00Z"}
cargo = {"updatedAt": "2026-01-01T00:00:00Z", "capacity": 100,
         "items": [{"key": "steel", "count": 50, "missionCount": 20}]}
view = raven.cart_view(snapshot, cargo, {"steel": {"name": "Steel", "category": "Metals", "supply": 10, "order": 0}})
assert view["remaining"] == 220 and view["toCollect"] == 70
assert raven.matches_construction_dock(snapshot["projects"],100,"diaba")
assert not raven.matches_construction_dock(snapshot["projects"],100,"Other")
assert not raven.matches_construction_dock(snapshot["projects"],100,None)
assert not raven.matches_construction_dock(snapshot["projects"],999,"Diaba")
assert not raven.matches_construction_dock(snapshot["projects"]*2,100,"Diaba")
assert not raven.matches_construction_dock([{**snapshot["projects"][0],"complete":True}],100,"Diaba")
assert not raven.matches_construction_dock([{**snapshot["projects"][0],"system":""}],100,"Diaba")
assert view["collectionTrips"] == 1 and view["deliveryTrips"] == 3
# A stolen portion of mission-tagged cargo is excluded only once.
mixed_hold = plugin._build_local_cargo_state("Wolf258", {"CargoCapacity":100,"CargoJSON":{"Vessel":"Ship","Inventory":[{"Name":"steel","Count":30,"Stolen":10,"MissionID":7001},{"Name":"steel","Count":40,"Stolen":5}]}}, "2026-01-01T00:00:00Z")
steel = next(row for row in mixed_hold["items"] if row["key"]=="steel")
assert steel["count"]==55 and steel["missionCount"]==20
mixed_cart = raven.cart_view(snapshot,mixed_hold)
assert next(row for row in mixed_cart["rows"] if row["key"]=="steel")["ship"]==35
assert mixed_cart["toCollect"]==65
unknown_stock = raven.cart_view({**snapshot,"stocks":{"123":None}},mixed_hold)
assert unknown_stock["toCollect"] is None and unknown_stock["collectionTrips"] is None
assert all(row["toCollect"] is None for row in unknown_stock["rows"])
unknown_hold = raven.cart_view(snapshot,None)
assert unknown_hold["toCollect"] is None and all(row["toCollect"] is None for row in unknown_hold["rows"])
assert unknown_hold["remaining"]==220
# A timestamp without a complete cargo manifest is not an empty ship.
for invalid_manifest in (
    {"updatedAt":"now","capacity":100},
    {"updatedAt":"now","capacity":100,"items":None},
    {"updatedAt":"now","capacity":100,"items":[{"key":"steel","count":50},None]},
    {"updatedAt":"now","capacity":100,"items":[{"key":"steel"}]},
    {"updatedAt":"now","capacity":100,"items":[{"key":"steel","count":"bad"}]},
):
    incomplete = raven.cart_view(snapshot, invalid_manifest)
    assert not incomplete["holdKnown"] and incomplete["toCollect"] is None
    assert incomplete["collectionTrips"] is None and incomplete["remaining"]==220
    assert all(row["ship"] is None and row["toCollect"] is None for row in incomplete["rows"])
empty = raven.cart_view(snapshot, {"updatedAt":"now","capacity":100,"items":[]})
assert empty["holdKnown"] and empty["toCollect"]==100
assert all(row["ship"]==0 for row in empty["rows"])
print("Raven cargo QA: legal mission reservation, shared carrier stock and unknown inventories passed")
assert view["showShip"] and view["showCarrier"]
assert {r["key"] for r in view["rows"]} == {"steel", "aluminium"}
assert [r["available"] for r in view["rows"] if r["key"] == "aluminium"] == [False]
assert raven.cart_view(snapshot, cargo, source="manual", selected=["b"])["remaining"] == 100
snapshot["primary"] = "a"
assert raven.cart_view(snapshot, cargo)["remaining"] == 120
snapshot["stocks"]["123"] = None
assert raven.cart_view(snapshot, cargo)["collectionTrips"] is None
snapshot["stocks"]["123"] = {}
assert not raven.cart_view(snapshot, {"updatedAt": "now", "capacity": 100, "items": []})["showShip"]
assert raven.cart_view(snapshot, cargo, construction=True)["rows"][0]["key"] == "aluminium"
assert raven.cart_view(snapshot, cargo, source="manual", selected=[])["remaining"] == 0
assert raven.reporting_request(snapshot["projects"], "Wolf258", "100", "Diaba", {
    "event": "ColonisationContribution", "MarketID": 100,
    "Contributions": [{"Name": "$steel_name;", "Amount": 15}],
}) == ("POST", "/api/project/a/contribute/Wolf258", {"steel": 15})
assert raven.reporting_request(snapshot["projects"], "Wolf258", "123", "Diaba", {
    "event": "CargoTransfer", "Transfers": [{"Type": "steel", "Count": 10, "Direction": "toship"}],
}) == ("PATCH", "/api/fc/123/cargo", {"steel": -10})
assert raven.reporting_request(snapshot["projects"], "Wolf258", "999", "Diaba", {
    "event": "CargoTransfer", "Transfers": [{"Type": "steel", "Count": 10, "Direction": "toship"}],
}) is None
depot = raven.reporting_request(snapshot["projects"], "Wolf258", "100", "Diaba", {
    "event": "ColonisationConstructionDepot", "MarketID": 100,
    "ResourcesRequired": [{"Name": "steel", "RequiredAmount": 200, "ProvidedAmount": 150},
                          {"Name": "aluminium", "RequiredAmount": 20, "ProvidedAmount": 20}],
})
assert depot[0:2] == ("PATCH", "/api/project/a")
assert depot[2]["commodities"] == {"steel": 50, "aluminium": 0}

class FakeRaven:
    key = "fake"
    def __init__(self):
        self.writes = []
    def request(self, path, method="GET", body=None, missing=None):
        if method == "GET":
            return raw
        self.writes.append((path, method, body))
        return True

with TemporaryDirectory() as folder:
    ledger = Path(folder) / "raven.sqlite3"
    client = FakeRaven()
    event = {"event": "ColonisationContribution", "MarketID": 100, "timestamp": "2026-01-01T00:00:00Z",
             "Contributions": [{"Name": "steel", "Amount": 15}]}
    assert raven.report_live_event(client, "Wolf258", "100", "Diaba", event, ledger) == "sent"
    assert raven.report_live_event(client, "Wolf258", "100", "Diaba", event, ledger) == "duplicate"
    assert len(client.writes) == 1

print("✓ Raven construction cart, multi-project allocation, dynamic columns and writeback deduplication")

# Match the live Raven client contract, including hidden builds and a stale primary.
class FakeRavenReads(raven.RavenClient):
    def __init__(self):
        self.paths = []
    def request(self, path, method="GET", body=None, missing=None):
        self.paths.append(path)
        if path.endswith("/active"):
            return [{"buildId": "a", "buildName": "Visible", "commodities": {"steel": 20}, "linkedFC": None},
                    {"buildId": "b", "buildName": "Hidden", "commodities": {"steel": 90}, "linkedFC": []}]
        if path.endswith("/primary"):
            return "old-completed-id"
        if path.endswith("/hiddenIDs"):
            return ["b"]
        raise AssertionError(path)
reads = FakeRavenReads()
result = reads.snapshot("Test Cmdr")
assert raven.API_ROOT == "https://ravencolonial.net"
assert result["primary"] == "" and result["hidden"] == ["b"]
assert raven.cart_view(result, cargo)["remaining"] == 20
assert raven.cart_view(result, cargo, source="manual", selected=["b"])["remaining"] == 90
assert reads.paths == ["/api/cmdr/Test%20Cmdr/active", "/api/cmdr/Test%20Cmdr/primary", "/api/cmdr/Test%20Cmdr/hiddenIDs"]
class FailingRavenReads(FakeRavenReads):
    def request(self, path, **kwargs):
        raise raven.RavenSyncError("HTTP 403")
try:
    FailingRavenReads().snapshot("Test Cmdr")
    raise AssertionError("expected sanitized stage error")
except raven.RavenSyncError as exc:
    assert str(exc) == "Active projects: HTTP 403"
print("✓ Raven canonical service, hidden-build parity, nullable links and safe error diagnostics")

# Alphabetical order must not depend on availability or market inventory order.
ordered = {"projects":[raven.project_view({"buildId":"sort","commodities":{"steel":20,"titanium":10,"aluminium":5,"copper":6},"linkedFC":[]})],"primary":"","stocks":{}}
market = {"steel":{"name":"Steel","category":"Metals","order":0,"supply":100},
          "titanium":{"name":"Titanium","category":"Metals","order":1,"supply":100}}
assert [r["name"] for r in raven.cart_view(ordered,cargo,market)["rows"]] == ["Aluminium","Copper","Steel","Titanium"]

# Exact game-confirmed carrier and depot events are visible without another Raven read.
base = {"projects":[raven.project_view(raw[0])],"primary":"","stocks":{"123":{"steel":120}}}
event = {"event":"CargoTransfer","Transfers":[{"Type":"steel","Count":10,"Direction":"toship"}]}
preview = raven.preview_live_event(base,"Wolf258","123","Diaba",event)
assert preview["stocks"]["123"]["steel"] == 110
assert base["stocks"]["123"]["steel"] == 120
back = raven.preview_live_event(preview,"Wolf258","123","Diaba",{"event":"CargoTransfer","Transfers":[{"Type":"steel","Count":10,"Direction":"tocarrier"}]})
assert back["stocks"]["123"]["steel"] == 120
depot = {"event":"ColonisationConstructionDepot","MarketID":100,"ResourcesRequired":[{"Name":"steel","RequiredAmount":100,"ProvidedAmount":100},{"Name":"aluminium","RequiredAmount":20,"ProvidedAmount":0}]}
preview = raven.preview_live_event(base,"Wolf258","100","Diaba",depot)
assert raven.cart_view(preview,cargo)["remaining"] == 20
assert base["projects"][0]["need"]["steel"] == 100
# Confirmed delivery previews are project-scoped, cumulative, and temporary.
first={"event":"ColonisationContribution","MarketID":100,"timestamp":"2026-11-30T19:00:01Z","Contributions":[{"Name":"steel","Amount":30}]}
second={**first,"timestamp":"2026-11-30T19:00:02Z","Contributions":[{"Name":"steel","Amount":20}]}
p1=raven.preview_live_event(base,"Wolf258","100","Diaba",first)
p2=raven.preview_live_event(p1,"Wolf258","100","Diaba",second)
assert p1["projects"][0]["need"]["steel"]==70 and p2["projects"][0]["need"]["steel"]==50
assert p2["_deliveryPending"]=={base["projects"][0]["id"]:{"steel":50}}
assert base["projects"][0]["need"]["steel"]==100
assert raven.preview_live_event(base,"Wolf258","999","Diaba",first) is base
assert raven.preview_live_event(base,"Wolf258","100","Other",first) is base
assert not raven.delivery_preview_reconciled(base,p2)
assert raven.delivery_preview_reconciled(p2,p2)
further={**base,"projects":[{**base["projects"][0],"need":{"steel":40,"aluminium":20}}]}
assert raven.delivery_preview_reconciled(further,p2)
absolute={**depot,"timestamp":second["timestamp"]}
p3=raven.preview_live_event(p2,"Wolf258","100","Diaba",absolute)
assert p3["projects"][0]["need"]["steel"]==0
assert raven.preview_live_event(p3,"Wolf258","100","Diaba",second) is p3
assert not raven.delivery_preview_reconciled(p2,p3)
assert raven.delivery_preview_reconciled(p3,p3)
# Missing projects, omitted commodities and ambiguous project identities are
# not positive evidence of delivery. Explicit zero or verified completion is.
assert not raven.delivery_preview_reconciled({"projects":[]},p3)
project_id=base["projects"][0]["id"]
assert not raven.delivery_preview_reconciled({"projects":[{"id":project_id,"need":{}}]},p3)
assert not raven.delivery_preview_reconciled({"projects":[{"id":project_id,"need":{"steel":0}},{"id":project_id,"need":{"steel":0}}]},p3)
assert not raven.delivery_preview_reconciled({"projects":[],"_verifiedCompletions":[("completion","other",{"marketId":"100","system":"Diaba"})]},p3)
assert raven.delivery_preview_reconciled({"projects":[{"id":project_id,"need":{"steel":0}}]},p3)
assert raven.delivery_preview_reconciled({"projects":[],"_verifiedCompletions":[("completion",project_id,{"marketId":"100","system":"Diaba"})]},p3)
assert raven.delivery_preview_reconciled({"projects":[]},base)
# Uncertain warnings resolve only against the relevant build or exact carrier stock.
target1=raven.report_verification_target(base,p1,"Wolf258","100","Diaba",first)
assert target1==("project",base["projects"][0]["id"],{"steel":70})
assert not raven.report_target_verified(base,target1)
assert raven.report_target_verified(p1,target1)
assert raven.report_target_verified(p2,target1)
assert not raven.report_target_verified({"projects":[]},target1)
assert not raven.report_target_verified({"projects":[{"id":target1[1],"need":{}}]},target1)
assert raven.report_verification_target(base,base,"Wolf258","999","Diaba",first) is None
carrier_event={"event":"CargoTransfer","Transfers":[{"Type":"steel","Count":10,"Direction":"toship"}]}
carrier_after=raven.preview_live_event(base,"Wolf258","123","Diaba",carrier_event)
carrier_target=raven.report_verification_target(base,carrier_after,"Wolf258","123","Diaba",carrier_event)
assert carrier_target==("carrier","123",{"steel":110})
assert raven.report_target_verified(carrier_after,carrier_target)
assert not raven.report_target_verified(base,carrier_target)
assert not raven.report_target_verified({"stocks":{"123":None}},carrier_target)
with plugin._raven_lock:
    saved=(plugin._raven_report_owner,plugin._raven_report_error,list(plugin._raven_report_targets))
    try:
        plugin._raven_report_owner="wolf258"
        plugin._raven_report_error=""
        plugin._raven_report_targets.clear()
        plugin._raven_note_report_warning("wolf258","Uncertain",target1)
        plugin._raven_note_report_warning("wolf258","Uncertain",carrier_target)
        plugin._raven_reconcile_report_warning("someone else",p2,raven)
        assert len(plugin._raven_report_targets)==2
        plugin._raven_reconcile_report_warning("wolf258",p2,raven)
        assert plugin._raven_report_targets==[carrier_target] and plugin._raven_report_error
        plugin._raven_reconcile_report_warning("wolf258",carrier_after,raven)
        assert not plugin._raven_report_targets and not plugin._raven_report_error
        plugin._raven_note_report_warning("wolf258","Unknown transaction",None)
        plugin._raven_reconcile_report_warning("wolf258",p2,raven)
        assert plugin._raven_report_error and plugin._raven_report_targets==[None]
    finally:
        plugin._raven_report_owner,plugin._raven_report_error=saved[:2]
        plugin._raven_report_targets[:]=saved[2]
print("✓ Raven reporting warnings clear only after relevant quantity verification")

# Completion is a separate irreversible write, based solely on an explicit
# game completion flag and a unique same-system market ID.
complete={"event":"ColonisationConstructionDepot","MarketID":100,"ConstructionComplete":True,
          "timestamp":"2026-11-30T20:00:00Z","ResourcesRequired":[]}
target=raven.completion_target(base["projects"],"100","Diaba",complete)
assert target==("completion",base["projects"][0]["id"],{"marketId":"100","system":"Diaba"})
path="/api/project/"+target[1]
assert raven.reporting_request(base["projects"],"Wolf258","100","Diaba",complete)==("POST",path+"/complete",None)
assert raven.preview_live_event(base,"Wolf258","100","Diaba",complete) is base
assert raven.report_verification_target(base,base,"Wolf258","100","Diaba",complete)==target
assert raven.reporting_request(base["projects"],"Wolf258","999","Diaba",complete) is None
assert raven.reporting_request(base["projects"],"Wolf258","100","Wrong system",complete) is None
assert raven.reporting_request(base["projects"]*2,"Wolf258","100","Diaba",complete) is None
assert raven.reporting_request(base["projects"],"Wolf258","100","Diaba",{**complete,"ConstructionComplete":False}) is None
assert raven.completion_target(base["projects"],"100","Diaba",{**complete,"ConstructionComplete":"true"}) is None
assert not raven.report_target_verified({"projects":[]},target)
assert raven.report_target_verified({"_verifiedCompletions":[target]},target)

class CompletionRaven(FakeRaven):
    def __init__(self, confirm=True, fail_write=False):
        super().__init__()
        self.confirm=confirm
        self.fail_write=fail_write
    def request(self,path,method="GET",body=None,missing=None):
        if method=="GET":
            if path.endswith("/active"):
                return raw
            return {**raw[0],"complete":self.confirm}
        self.writes.append((path,method,body))
        if self.fail_write:
            raise raven.RavenSyncError("Network failure")
        return True

with TemporaryDirectory() as folder:
    ledger=Path(folder)/"completion.sqlite3"
    client=CompletionRaven(confirm=False)
    try:
        raven.report_live_event(client,"Wolf258","100","Diaba",complete,ledger)
        raise AssertionError("unconfirmed closure")
    except raven.RavenCompletionUncertain as exc:
        assert exc.target==target
    assert client.writes==[(path+"/complete","POST",None)]
    client.confirm=True
    assert raven.report_live_event(client,"Wolf258","100","Diaba",{**complete,"timestamp":"2026-11-30T20:00:10Z"},ledger)=="sent"
    assert len(client.writes)==1
    assert raven.verify_completion(client,target)
    failed=CompletionRaven(confirm=False,fail_write=True)
    try:
        raven.report_live_event(failed,"Wolf258","100","Diaba",complete,Path(folder)/"failed.sqlite3")
        raise AssertionError("ambiguous write")
    except raven.RavenCompletionUncertain as exc:
        assert exc.target==target
    assert len(failed.writes)==1
print("✓ Game-confirmed project completion, exact site identity, durable deduplication and explicit Raven read-back")

# Known non-carrier purchases never wait behind Raven writes or start
# unnecessary active-project lookups. Unknown context and carriers retain
# the original guarded reporting path, and construction always reports.
for kind in ("Coriolis", "Orbis", "Ocellus", "Outpost", "PlanetaryPort", "Surface Settlement"):
    assert not plugin._raven_requires_report("MarketBuy",kind)
    assert not plugin._raven_requires_report("MarketSell",kind)
    assert plugin._raven_requires_report("ColonisationContribution",kind)
for kind in ("FleetCarrier","Drake-Class Carrier","",None,"Unknown"):
    assert plugin._raven_requires_report("MarketBuy",kind)
    assert plugin._raven_requires_report("MarketSell",kind)
assert plugin._raven_requires_report("CargoTransfer","Coriolis")
assert plugin._raven_requires_report("ColonisationConstructionDepot","Outpost")
plugin._raven_observe_context("Latency Test",{"event":"Docked","MarketID":999,"StationType":"Coriolis"})
assert plugin._raven_dock_type=="coriolis"
plugin._raven_observe_context("Latency Test",{"event":"Undocked"})
assert plugin._raven_dock_type==""
plugin._raven_observe_context("Latency Test",{"event":"Docked","MarketID":123,"StationType":"FleetCarrier"})
assert plugin._raven_requires_report("MarketBuy",plugin._raven_dock_type)
plugin._raven_observe_context("Other Commander",{"event":"LoadGame"})
assert plugin._raven_dock_type==""
# A docked market observation must belong to the current dock and be recent.
pilot_market="Market Freshness Test"
dock={"event":"Docked","MarketID":123,"StationType":"FleetCarrier","timestamp":"2026-11-27T00:00:00Z"}
market={"event":"Market","MarketID":123,"timestamp":"2026-11-27T00:01:00Z","Items":[{"Name":"steel","Stock":25}]}
plugin._raven_observe_context(pilot_market,dock)
plugin._raven_observe_context(pilot_market,market)
observed=plugin._raven_observation_time(market["timestamp"])
assert plugin._raven_current_market(pilot_market,observed)["steel"]["supply"]==25
assert plugin._raven_current_market(pilot_market,observed+900) is not None
assert plugin._raven_current_market(pilot_market,observed+901) is None
assert plugin._raven_current_market(pilot_market,observed-1) is None
assert plugin._raven_current_market("Other Commander",observed) is None
plugin._raven_observe_context(pilot_market,{**dock,"event":"CarrierJump","Docked":True,"timestamp":"2026-11-27T00:02:00Z"})
assert plugin._raven_current_market(pilot_market,observed+120) is None
plugin._raven_observe_context(pilot_market,market)
assert plugin._raven_current_market(pilot_market,observed+120) is None
plugin._raven_observe_context(pilot_market,{**market,"timestamp":"2026-11-27T00:02:30Z"})
assert plugin._raven_current_market(pilot_market,observed+120) is not None
plugin._raven_observe_context(pilot_market,{"event":"Undocked"})
assert plugin._raven_current_market(pilot_market,observed+120) is None
# Purchases, sales and delivery immediately use the confirmed delta, not stale CargoJSON.
pilot="Cargo Latency Pilot"
plugin._hud_state["commander"]=pilot
ship={"CargoCapacity":100,"CargoJSON":{"Vessel":"Ship","Inventory":[{"Name":"steel","Count":20}]},"Cargo":{"steel":20}}
plugin._update_hud_cargo_from_edmc_state(pilot,ship,"2026-11-27T00:00:00Z",{"event":"Cargo","Vessel":"Ship","Inventory":ship["CargoJSON"]["Inventory"]})
plugin._update_hud_cargo_from_edmc_state(pilot,ship,"2026-11-27T00:00:01Z",{"event":"MarketBuy","Type":"steel","Count":15})
assert plugin._hud_state["cargo"]["used"]==35
plugin._update_hud_cargo_from_edmc_state(pilot,ship,"2026-11-27T00:00:02Z",{"event":"MarketSell","Type":"steel","Count":5})
assert plugin._hud_state["cargo"]["used"]==30
plugin._update_hud_cargo_from_edmc_state(pilot,ship,"2026-11-27T00:00:03Z",{"event":"Cargo","Vessel":"Ship","Count":30})
assert plugin._hud_state["cargo"]["used"]==30
plugin._update_hud_cargo_from_edmc_state(pilot,ship,"2026-11-27T00:00:04Z",{"event":"ColonisationContribution","Contributions":[{"Name":"$steel_name;","Amount":30}]})
assert plugin._hud_state["cargo"]["used"]==0
plugin._update_hud_cargo_from_edmc_state(pilot,ship,"2026-11-27T00:00:05Z",{"event":"Cargo","Vessel":"Ship","Inventory":[]})
assert plugin._hud_state["cargo"]["used"]==0
# Missing inventory cannot fabricate an empty ship; a ship change invalidates
# the preceding hold until a confirmed Ship Cargo observation.
assert plugin._build_local_cargo_state(pilot,{"CargoCapacity":100}) is None
plugin._update_hud_cargo_from_edmc_state(pilot,ship,entry={"event":"Cargo","Vessel":"Ship","Inventory":ship["CargoJSON"]["Inventory"]})
assert plugin._hud_state["cargo"]["used"]==20
plugin._update_hud_cargo_from_edmc_state(pilot,ship,entry={"event":"ShipyardSwap"})
assert plugin._hud_state["cargo"] is None
assert plugin._cmdr_cache_key(pilot) not in plugin._mission_sync_cargo_source
plugin._update_hud_cargo_from_edmc_state(pilot,ship,entry={"event":"Loadout"})
assert plugin._hud_state["cargo"] is None
plugin._update_hud_cargo_from_edmc_state(pilot,ship,entry={"event":"Cargo","Vessel":"Ship","Count":20,"timestamp":"2026-11-27T00:00:06Z"})
assert plugin._hud_state["cargo"] is None
plugin._update_hud_cargo_from_edmc_state(pilot,ship,entry={"event":"Cargo","Vessel":"SRV","Inventory":[]})
assert plugin._hud_state["cargo"] is None
plugin._update_hud_cargo_from_edmc_state(pilot,ship,entry={"event":"Cargo","Vessel":"Ship","Count":0})
assert plugin._hud_state["cargo"]["used"]==0
assert plugin._cmdr_cache_key(pilot) not in plugin._hud_cargo_waiting
print("✓ Alphabetical market groups, immediate local ship/carrier/depot updates, authoritative reconciliation")

# Both adapters must qualify mining identity and cargo timestamps.
from datetime import datetime as MiningDateTime, timezone as MiningTimezone, timedelta as MiningDelta
def check_mining_context(model):
    t=MiningDateTime(2026,12,15,12,0,tzinfo=MiningTimezone.utc)
    entry={"event":"MiningRefined","timestamp":t.isoformat(),"Type":"platinum","Count":2}
    for owner,system,address,ship in (("","Diaba","123",42),("Pilot","","123",42),("Pilot","Diaba","",42),("Pilot","Diaba","123",None)):
        m=model()
        m.observe(owner,entry,system,address,ship)
        assert m.snapshot(None,t.timestamp())["status"]=="waiting"
    for kind in ("ShipyardBuy","ShipyardNew","ShipyardSwap"):
        m=model()
        m.observe("Pilot",entry,"Diaba","123",42)
        at=t.timestamp()+90
        hold={"vessel":"Ship","used":12,"capacity":100,"free":88,"limpets":10,"updatedAt":t.isoformat()}
        assert m.snapshot(hold,at)["fillSeconds"]==3960
        future={**hold,"updatedAt":(t+MiningDelta(seconds=91)).isoformat()}
        assert m.snapshot(future,at)["hold"] is None
        assert m.snapshot(future,at)["fillSeconds"] is None
        m.observe("Pilot",{"event":kind,"timestamp":(t+MiningDelta(seconds=90)).isoformat()},"Diaba","123",42)
        assert m.snapshot(hold,at)["status"]=="ended"
        assert m.snapshot(hold,at)["hold"] is None
    m=model()
    m.observe("Pilot",entry,"Diaba","123",42)
    m.session["refined"]["platinum"]["count"]=2**31-1
    m.observe("Pilot",entry,"Diaba","123",42)
    assert m.snapshot(None,t.timestamp())["endReason"]=="Observation limit reached"
    assert m.snapshot(None,t.timestamp())["refinedTons"]==2**31-1
    # Mission-reserved cargo occupies hold space but is not available to sell.
    m=model()
    m.observe("Pilot",entry,"Diaba","123",42)
    m.observe("Pilot",{"event":"Market","timestamp":t.isoformat(),"StationName":"Port One","MarketID":42,
                       "Items":[{"Name":"platinum","SellPrice":50000,"Demand":50}]},"Diaba","123",42)
    cargo={"vessel":"Ship","used":12,"capacity":100,"free":88,"limpets":0,"updatedAt":t.isoformat(),
           "items":[{"key":"platinum","count":12,"missionCount":10}]}
    view=m.snapshot(cargo,t.timestamp()+90)
    assert view["holdValue"]==100000 and view["outputValue"]==100000
    assert m.snapshot({**cargo,"items":[{"key":"platinum","count":12,"missionCount":12}]},t.timestamp()+90)["holdValue"] is None
    assert m.snapshot({**cargo,"items":[{"key":"platinum","count":12,"missionCount":13}]},t.timestamp()+90)["holdValue"] is None

check_mining_context(plugin.MiningSession)

# Raven buildType survives both selection paths without guessing unknown types.
facility = raven.project_view({"buildId":"typed","buildName":"Hayden Vision","buildType":"eupraxia","commodities":{"steel":5}})
assert facility["buildType"] == "eupraxia"
view = raven.cart_view({"projects":[facility],"primary":"typed","stocks":{}},cargo)
assert view["projects"][0]["buildType"] == "eupraxia"
assert view["availableProjects"][0]["buildType"] == "eupraxia"
assert raven.project_view({"buildId":"unknown","commodities":{}})["buildType"] == ""
print("✓ Raven facility type retained in selected and available projects")

# English labels are consistent with and without a loaded station market.
expected_labels = {
    "emergencypowercells": ("Machinery", "Emergency Power Cells"),
    "evacuationshelter": ("Consumer Items", "Evacuation Shelter"),
    "hazardousenvironmentsuits": ("Technology", "H.E. Suits"),
    "structuralregulators": ("Technology", "Structural Regulators"),
    "surfacestabilisers": ("Chemicals", "Surface Stabilisers"),
    "survivalequipment": ("Consumer Items", "Survival Equipment"),
    "robotics": ("Technology", "Robotics"),
    "mutomimager": ("Technology", "Muon Imager"),
    "heliostaticfurnaces": ("Machinery", "Microbial Furnaces"),
    "marinesupplies": ("Machinery", "Marine Equipment"),
    "terrainenrichmentsystems": ("Technology", "Land Enrichment Systems"),
    "cmmcomposite": ("Industrial Materials", "CMM Composite"),
    "coolinghoses": ("Industrial Materials", "Micro-weave Cooling Hoses"),
    "geologicalequipment": ("Machinery", "Geological Equipment"),
    "agriculturalmedicines": ("Medicines", "Agri-Medicines"),
}
for key, label in expected_labels.items():
    assert raven.commodity_label(key) == label
    assert raven.commodity_label(key, {"name":key,"category":"Other"}) == label
assert raven.commodity_label("hazardousenvironmentsuits",{"name":"Hazardous Environment Suits"}) == ("Technology","H.E. Suits")
assert raven.commodity_label("hesuits") == ("Technology","H.E. Suits")
assert raven.commodity_label("futureunknownthing") == ("Other","Unrecognized commodity")
assert raven.commodity_label("futureunknownthing",{"name":"Future Unknown Thing","category":"Technology"}) == ("Technology","Future Unknown Thing")
assert len(raven._COMMODITY_REFERENCE) >= 270
for symbol, category, name in raven._COMMODITY_REFERENCE:
    assert raven.commodity_label(raven.commodity_key("$"+symbol+"_Name;")) == (category,name)
    assert raven.commodity_label(raven.commodity_key(name)) == (category,name)
    assert category in raven.CATEGORIES
label_project = raven.project_view({"buildId":"labels","commodities":{key:1 for key in expected_labels}})
label_view = raven.cart_view({"projects":[label_project],"primary":"labels","stocks":{}},cargo)
assert {r["key"]:(r["category"],r["name"]) for r in label_view["rows"]} == expected_labels
assert all(r["category"] != "Other" for r in label_view["rows"])
assert [(r["category"].casefold(),r["name"].casefold()) for r in label_view["rows"]] == sorted((r["category"].casefold(),r["name"].casefold()) for r in label_view["rows"])
print("✓ Full commodity reference, verified English labels, market categories and raw-symbol prevention")

# EDGalaxyData EDDN Journal.Location, 2026-12-11, Live 4.5.0.0 (selected fields/services).
assert plugin._hud_ship_type_label("MediumSmuggler01") == "Copperhead"
assert plugin._hud_ship_type_label("unknown hull") == "unknown hull"
observed = {
    "event": "Location", "timestamp": "2026-12-11T00:19:18Z", "StarSystem": "LP 45-128",
    "SystemAddress": 5067927332257, "SystemSecurity": "$GALAXY_MAP_SECURITY_high_criminal;",
    "SystemGovernment": "$government_Anarchy;", "Population": 555680271,
    "Docked": True, "StationName": "Marusek Hub", "MarketID": 3226924032,
    "StationServices": ["dock", "contacts", "UnderworldContact"],
    "StationGovernment": "$government_Anarchy;",
    "Factions": [{"Name": "LP 45-128 Jet Syndicate", "Government": "Anarchy"}],
}
def observe_context(entry, cmdr="Test"):
    plugin._update_hud_system_context("", entry, {}, cmdr)
    return plugin._hud_state_snapshot()

evidence = observe_context(observed)
assert evidence["journalSystem"]["security"] == observed["SystemSecurity"]
assert evidence["journalStation"]["services"] == observed["StationServices"]
assert evidence["journalStation"]["marketId"] == "3226924032"
assert "journalCommander" not in evidence
board = plugin._build_payload(observed, "")
assert board["government"] == "$government_Anarchy;" and board["factions"][0]["government"] == "Anarchy"
assert not {"StationServices", "journalStation", "equipment", "journalLoadout"}.intersection(board)
# Synthetic localized text and malformed lists exercise fallbacks, not new identifiers.
evidence = observe_context(dict(observed, SystemSecurity_Localised="Translated", StationServices=[None, "  ", "contacts"]))
assert evidence["journalSystem"]["securityLocalized"] == "Translated"
assert evidence["journalStation"]["services"] == ["contacts"]
assert observe_context({"event":"HullDamage"})["journalSystem"] == evidence["journalSystem"]
assert "journalStation" not in observe_context({"event":"Undocked"})
assert "journalStation" not in observe_context(dict(observed, StationServices=None))
assert "journalStation" not in observe_context(dict(observed, Docked=False))
assert "journalStation" not in observe_context(dict(observed, SystemAddress=None))
observe_context(observed)
assert "journalSystem" not in observe_context({"event":"FSDJump", "StarSystem":"Diaba"})
observe_context(observed)
assert "journalSystem" not in observe_context(observed | {"event":"Shutdown"})
observe_context(observed)
assert "journalSystem" not in observe_context({"event":"HullDamage"}, "Other")
plugin._publish_hud_event("Test", "", "", {"event":"Loadout","timestamp":observed["timestamp"],"Ship":"cutter",
    "Modules":[{"Slot":"FrameShiftDrive","Item":"int_hyperdrive_size6_class5","Engineering":{"Modifiers":[]}},{}]})
assert plugin._hud_state_snapshot()["journalLoadout"] == {"timestamp":observed["timestamp"],
    "equipment":[{"slot":"FrameShiftDrive","item":"int_hyperdrive_size6_class5"}]}
plugin._update_hud_ship_from_edmc_state({"ShipType":"sidewinder"})
assert "journalLoadout" not in plugin._hud_state_snapshot()
print("✓ Local journal scope, explicit dock services, government and loadout evidence")

# Synthetic probes based on jixxed/ed-journal-schemas 1d8bf3d, 9 Dec 2026.
# These events must never become activity submissions or award notifications.
stamp = "2026-12-11T00:22:00Z"
for kind, jurisdiction in [
    ("CommitCrime", {"Fine":0, "Bounty":500, "Confirmed":False, "Hostile":False}),
    ("CrimeVictim", {"Bounty":500, "Confirmed":True}),
    ("CrimeConfirm", {"ConfirmedBounty":500, "ConfirmedFine":0}),
    ("CrimeBountyPayoff", {"CrimeTier":2, "Fine":0, "Bounty":500}),
]:
    row = dict(jurisdiction, Type="Faction", Name="$faction_PilotsFederation;", Name_Localised="Pilots' Federation", FactionID=123456789012345678)
    event = {"timestamp":stamp,"event":kind,"Jurisdictions":[row,None],"Victim":"Private","Offender":"Private"}
    if kind=="CrimeBountyPayoff":
        event["WasGlobalPayoff"]=0
    local = observe_context(event)["lastCrime"]
    assert local["Jurisdictions"] == [dict(row, FactionID=str(row["FactionID"]))]
    assert "Private" not in json.dumps(local)
    assert plugin._build_realtime_activity_payload(event, {}, "Diaba", "") is None
    assert plugin._normalize_hud_event("Test", "Diaba", "", event) is None
assert local["WasGlobalPayoff"] == 0
legacy = {"event":"CommitCrime","timestamp":stamp,"CrimeType":"assault","Faction":"Test","Bounty":100}
assert observe_context(legacy)["lastCrime"] == legacy
assert "lastCrime" not in observe_context({"event":"LoadGame"})
observe_context(legacy)
assert "lastCrime" not in observe_context({"event":"HullDamage"}, "Other")

def scan(**fields):
    plugin._publish_hud_event("Test", "Diaba", "", dict({"event":"ShipTargeted","TargetLocked":True,
        "timestamp":stamp,"PilotName":"First"},**fields))
    return plugin._hud_state_snapshot()["target"]

assert scan(Bounty=250)["bounty"] == 250
amounts = {"GlobalFine":0,"GlobalBounty":20000,"LocalUnconfirmedFactionFine":250,
           "LocalUnconfirmedFactionBounty":500,"LocalUnconfirmedPowerFine":100,"LocalUnconfirmedPowerBounty":750}
target = scan(**amounts)
assert target["legalAmounts"] == amounts and "bounty" not in target
assert scan(Subsystem="int_powerplant")["legalAmounts"] == amounts
assert scan(GlobalBounty=0,GlobalFine=True)["legalAmounts"] == {"GlobalBounty":0}
assert "legalAmounts" not in scan(PilotName="Second")
assert scan(TargetLocked=False) is None
copperhead = scan(Ship="mediumsmuggler01",GlobalBounty=50)
assert copperhead["ship"] == "Copperhead" and copperhead["shipRaw"] == "mediumsmuggler01"
assert observe_context({"event":"FSDJump","StarSystem":"Diaba"})["target"] is None
print("✓ Local-only crime jurisdictions, legacy events and independent target amounts")
