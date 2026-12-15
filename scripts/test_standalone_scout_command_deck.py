"""Display contract, private-data exclusion, and bounded framing."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from command_deck_model import frame,encode,decode,MAX_FRAME
from command_deck_host import script_for
snapshot={"status":"observed","unread":False,"hudCompatibilityReady":True,
          "observation":{"commander":"Wolf <test>","system":"Diaba","last_event":"FSDJump","secret":"PRIVATE"},
          "inventory":{"ship":{"ShipName":"Copperhead","CargoCapacity":40},"cargo":{"count":0}},
          "token":"PRIVATE"}
bridge={"ship":{"fuelCapacity":32,"fuelReserveCapacity":1,"cargoCapacity":40,"maxJumpRange":25.62,"token":"PRIVATE"},
        "shipDisplay":{"fuelMain":32,"fuelReserve":.6,"cargo":0,"currentMass":300,"currentJumpRange":25,
                       "shieldsUp":True,"pips":[1,4,1],"private":"PRIVATE"},
        "routeAuthority":"PRIVATE"}
model=frame(snapshot,bridge,age=1,bridge_open=True)
assert model["commander"]=="Wolf <test>" and model["telemetry"]["cargo"]==0
assert model["telemetry"]["currentMass"]==300 and model["telemetry"]["fuelMain"]==32
assert b"PRIVATE" not in encode(model)
assert decode(encode(model))==model
assert frame(snapshot,bridge,age=7)["telemetry"]["cargo"] is None
assert frame(None,None,age=None)["telemetry"]["currentMass"] is None
assert script_for(model).startswith("window.renderScout(JSON.parse(")
for raw in (b'{}\n',b'x'*(MAX_FRAME+2),b'{"schema":1}'):
    try:
        decode(raw)
        raise AssertionError("Invalid frame accepted")
    except ValueError:
        pass
try:
    encode({"oversized":"x"*MAX_FRAME})
    raise AssertionError("Oversized frame accepted")
except ValueError:
    pass
print("Command Deck projection and framing checks passed")
