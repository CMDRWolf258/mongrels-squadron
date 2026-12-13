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
       "ship":{"name":"Albatross","type":"Type8","cargoCapacity":395},"cargoCount":30}
prod = {"sessionId":"production","commander":"Pilot","updatedAt":stamp,
        "system":{"name":"Diaba"},"ship":{"name":"Albatross","type":"Type8","cargoCapacity":395},
        "cargo":{"used":31,"updatedAt":stamp}}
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
for bad in ("http://127.0.0.1:43857","http://127.0.0.1:43858","http://localhost:1234","http://example.com:1234","https://127.0.0.1:1234","http://127.0.0.1:1234/path"):
    try:
        endpoint_port(bad)
        raise AssertionError("Accepted invalid endpoint")
    except ValueError:
        pass

bridge = Bridge()
url = bridge.start()
try:
    bridge.publish({"status":"observed","observation":{"commander":"Pilot","system":"Diaba","timestamp":stamp},
                    "inventory":{"ship":{"ShipName":"Albatross","type":"Type8","CargoCapacity":395},
                                 "cargo":{"count":30}}})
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
