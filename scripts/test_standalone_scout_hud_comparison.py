"""Offline comparison and actual development bridge client fixtures."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from hud_comparison import compare, fetch_comparison, endpoint_port, read_json
from dev_bridge import Bridge

now = datetime.now(timezone.utc)
stamp = now.isoformat()
dev = {"schemaVersion":1,"source":"standalone-scout-development","historicalOnly":True,
       "liveGalaxyVerified":False,"reportingEnabled":False,"readerStatus":"observed",
       "recovering":False,"shutdownObserved":False,"lastPublishedAt":stamp,
       "observedAt":stamp,"commander":"Pilot","system":"Diaba",
       "systemObservedAt":stamp,"systemSource":"Location",
       "ship":{"name":"Albatross","type":"Type8","cargoCapacity":395,"shipId":8,
               "observedAt":stamp,"source":"Loadout"},"cargoCount":30,
       "cargoObservedAt":stamp,"cargoSource":"journal"}
prod = {"sessionId":"production","commander":"Pilot","updatedAt":stamp,
        "system":{"name":"Diaba"},"ship":{"name":"Albatross","type":"Type8","cargoCapacity":395,"shipId":8},
        "cargo":{"used":31,"updatedAt":stamp,"vessel":"Ship"}}
result = compare(dev,prod,now)
assert result["status"] == "compared_historical"
assert result["fields"]["system"]["status"] == "match"
assert result["fields"]["cargoCount"]["status"] == "difference"
assert result["historicalOnly"] and not result["reportingEnabled"]
assert compare({**dev,"lastPublishedAt":(now-timedelta(seconds=6)).isoformat()},prod,now)["status"] == "stale_development"
assert compare({**dev,"recovering":True},prod,now)["status"] == "development_not_ready"
assert compare({**dev,"shutdownObserved":True},prod,now)["status"] == "development_not_ready"
assert compare({**dev,"commander":"Other"},prod,now)["status"] == "commander_not_matched"
assert compare({**dev,"reportingEnabled":True},prod,now)["status"] == "invalid_development_contract"
assert compare(dev,{**prod,"updatedAt":(now-timedelta(seconds=10)).isoformat()},now)["status"] == "observation_times_not_aligned"
assert compare(dev,{**prod,"cargo":{"used":0}},now)["fields"]["cargoCount"]["status"] == "unknown"
assert result["fields"]["system"]["reason"] == "snapshot_values_only"
assert result["fields"]["shipName"]["productionObservedAt"] is None
assert result["fields"]["cargoCount"]["reason"] == "cargo_timestamps_aligned"
old = (now-timedelta(minutes=2)).isoformat()
assert compare({**dev,"cargoObservedAt":old},prod,now)["fields"]["cargoCount"]["reason"] == "cargo_times_not_aligned"
aligned = compare({**dev,"cargoObservedAt":old},{**prod,"cargo":{**prod["cargo"],"updatedAt":old}},now)
assert aligned["fields"]["cargoCount"]["status"] == "difference"
assert aligned["fields"]["cargoCount"]["standaloneObservedAt"] == old
assert compare({**dev,"cargoSource":""},prod,now)["fields"]["cargoCount"]["status"] == "unknown"
assert compare(dev,{**prod,"cargo":{**prod["cargo"],"vessel":"SRV"}},now)["fields"]["cargoCount"]["reason"] == "production_ship_hold_unverified"
assert compare({**dev,"systemObservedAt":""},prod,now)["fields"]["system"]["status"] == "unknown"
wrong_ship = compare(dev,{**prod,"ship":{**prod["ship"],"shipId":9}},now)
assert wrong_ship["fields"]["shipName"]["status"] == "unknown"
assert wrong_ship["fields"]["cargoCount"]["reason"] == "ship_identity_mismatch"
assert wrong_ship["fields"]["system"]["status"] == "match"
for bad in ("http://127.0.0.1:43857","http://127.0.0.1:43858","http://localhost:1234","http://example.com:1234","https://127.0.0.1:1234","http://127.0.0.1:1234/path"):
    try:
        endpoint_port(bad)
        raise AssertionError("Accepted invalid endpoint")
    except ValueError:
        pass

bridge = Bridge()
url = bridge.start()
try:
    bridge.publish({"status":"observed","observation":{"commander":"Pilot","system":"Diaba","timestamp":stamp,"system_timestamp":stamp,"system_source":"Location"},
                    "inventory":{"ship":{"ShipName":"Albatross","type":"Type8","CargoCapacity":395,"shipId":8,
                                         "timestamp":stamp,"source":"Loadout"},
                                 "cargo":{"count":30,"timestamp":stamp,"source":"journal"}}})
    def read(port,path,limit,token=None):
        if port == 43857:
            assert path == "/v1/state" and token is None
            return prod
        return read_json(port,path,limit,token)
    with patch("hud_comparison.read_json",side_effect=read):
        result = fetch_comparison(url,bridge.token)
        assert result["status"] == "compared_historical"
        assert result["fields"]["system"]["status"] == "match"
        assert fetch_comparison(url,"x"*43)["status"] == "connection_or_contract_error"
finally:
    bridge.close()
print("Standalone HUD comparison freshness, isolation and loopback fixtures passed")
