"""Shared Scout projection fixtures; do not start EDMC or persistent collection."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from shadow_intelligence import ShadowIntelligence

shadow = ShadowIntelligence()
entry = {"event":"FSDJump", "timestamp":"2026-12-13T00:00:00Z",
         "StarSystem":"Diaba", "SystemAddress":123, "Population":100,
         "Factions":[{"Name":"Example", "Influence":0.25,"PrivateUnknown":"ignore"}],
         "Commander":"Pilot","FID":"secret","UnknownField":"not a known value"}
assert not shadow.observe("", entry)
assert shadow.observe("Pilot", entry)
result = shadow.snapshot()
assert result["historicalOnly"] and not result["liveGalaxyVerified"]
assert result["counts"] == {"system":1}
fields = result["latest"]["system"]["fields"]
assert fields["StarSystem"] == "Diaba" and fields["SystemAddress"] == 123
assert fields["Factions"] == [{"Name":"Example","Influence":0.25}]
assert not {"Commander","FID","UnknownField"}.intersection(fields)
fields.clear()
assert shadow.snapshot()["latest"]["system"]["fields"]["StarSystem"] == "Diaba"
assert shadow.observe("Pilot", {"event":"MarketBuy","timestamp":entry["timestamp"],"Type":"steel","Count":10,"TotalCost":100})
assert shadow.snapshot()["counts"] == {"system":1,"market":1}
assert not shadow.observe("Pilot", {"event":[],"timestamp":entry["timestamp"]})
assert not shadow.observe("Pilot", {"event":"MarketBuy","timestamp":"bad"})
assert not shadow.observe("Pilot", {"event":"SendText","timestamp":entry["timestamp"],"Message":"private"})
assert not shadow.observe("Pilot", {**entry, "Factions":[{"Name":"x"*256} for _ in range(1000)]})
assert shadow.snapshot()["counts"] == {"system":1,"market":1}
assert shadow.observe("Other", {**entry, "StarSystem":"Sol"})
assert shadow.snapshot()["counts"] == {"system":1}
assert shadow.snapshot()["latest"]["system"]["fields"]["StarSystem"] == "Sol"
shadow.reset()
assert not shadow.snapshot()["latest"]
print("Standalone shared intelligence projection fixtures passed")
