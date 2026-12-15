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

# Requests never carry data, commands, credentials or arbitrary method names.
from command_deck_actions import ACTIONS,encode_action,decode_action,ActionGate,dispatch
from unittest.mock import Mock,patch
for action in ACTIONS:
    assert decode_action(encode_action(action))==action
for action in ("start_reporting","connect_hud","set_token","open_url","website_dialog\nsettings",{},None):
    try:
        encode_action(action)
        raise AssertionError("Unexpected action accepted")
    except ValueError:
        pass
for raw in (b"website_dialog\nsettings\n",b"website_dialog",b"x"*65+b"\n"):
    try:
        decode_action(raw)
        raise AssertionError("Invalid action frame accepted")
    except ValueError:
        pass
clock=[0.0]
gate=ActionGate(lambda:clock[0])
assert gate.accept("website_dialog") and not gate.accept("settings")
clock[0]=1.1
assert gate.accept("settings")
app=Mock()
app.closed=False
with patch("release_policy.REPORTING_CAPABLE",False):
    assert dispatch(app,"website_dialog")
    app.show_website.assert_called_once_with()
    app.command_shell.show.assert_called_once_with("Connections")
    app.toggle_hud_bridge.assert_not_called()
    app.start_reporting.assert_not_called()
    app.closed=True
    assert not dispatch(app,"website_dialog")
app.closed=False
with patch("release_policy.REPORTING_CAPABLE",True):
    assert not dispatch(app,"website_dialog")
assert app.show_website.call_count==1
print("Command Deck allowlist, pacing and native confirmation boundaries passed")
