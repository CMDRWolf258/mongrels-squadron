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


# The standalone reader actually feeds the same projector during replay.
from tempfile import TemporaryDirectory
import json
from journal_reader import JournalReader
with TemporaryDirectory() as directory:
    root = Path(directory)
    timestamp = entry["timestamp"]
    def line(kind, **fields):
        return (json.dumps({"event":kind,"timestamp":timestamp,**fields})+"\n").encode()
    p = root / "Journal.2026-12-13T000000.01.log"
    p.write_bytes(line("Fileheader",gameversion="4.0",part=1)+line("Commander",Name="Pilot")+
                  line("Location",StarSystem="Diaba",SystemAddress=123))
    reader = JournalReader(root)
    result = reader.poll()
    assert result["shadowIntelligence"]["counts"] == {"system":1}
    assert reader.poll()["shadowIntelligence"]["counts"] == {"system":1}
    second = root / "Journal.2026-12-13T000000.02.log"
    second.write_bytes(line("Fileheader",gameversion="4.0",part=2)+
                       line("MarketBuy",Type="steel",Count=10,TotalCost=100))
    assert reader.poll()["shadowIntelligence"]["counts"] == {"system":1,"market":1}
    with second.open("ab") as stream:
        stream.write(line("Commander",Name="Other"))
    assert reader.poll()["shadowIntelligence"]["counts"] == {}
print("Shared intelligence reader integration fixtures passed")
