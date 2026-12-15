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

# Web settings are explicit desired states; never accept arbitrary arguments.
from command_deck_actions import PREFERENCES
from lifecycle import load_deck_preferences,save_deck_preferences,save_background_preferences,load_background_preferences
from tempfile import TemporaryDirectory
for action in PREFERENCES:
    assert decode_action(encode_action(action))==action
with TemporaryDirectory() as folder:
    root=Path(folder)
    assert load_deck_preferences(root)=={"theme":"imperial","animations":True,"compact":False}
    save_background_preferences(root,True,False)
    save_deck_preferences(root,"arctic",False,True)
    assert load_deck_preferences(root)=={"theme":"arctic","animations":False,"compact":True}
    assert load_background_preferences(root)==(True,False)
    try:
        save_deck_preferences(root,"https://example.com",True,False)
        raise AssertionError("Invalid theme accepted")
    except ValueError:
        pass
    assert load_deck_preferences(root)["theme"]=="arctic"
    (root/"settings.json").write_text('{"schema":99}')
    try:
        save_deck_preferences(root,"imperial",True,False)
        raise AssertionError("Unsupported settings overwritten")
    except OSError:
        pass
    assert (root/"settings.json").read_text()=='{"schema":99}'
app=Mock()
app.closed=False
app.apply_deck_preference.return_value=True
with patch("release_policy.REPORTING_CAPABLE",False):
    assert dispatch(app,"theme_arctic")
    app.apply_deck_preference.assert_called_once_with("theme","arctic")
    app.show_window.assert_not_called()
with patch("release_policy.REPORTING_CAPABLE",True):
    assert not dispatch(app,"startup_on")
    assert app.apply_deck_preference.call_count==1
settings=frame(None,None,age=None,preferences={"theme":"arctic","animations":False,"compact":True,
    "closeToTray":False,"trayAvailable":True,"token":"PRIVATE","startWithWindows":1,
    "result":{"sequence":1,"key":"theme","ok":True,"message":"Preference saved","private":"PRIVATE"}})
assert settings["settings"]["theme"]=="arctic"
assert settings["settings"]["animations"] is False
assert settings["settings"]["result"]["ok"] is True
assert "startWithWindows" not in settings["settings"]
assert b"PRIVATE" not in encode(settings)
print("Command Deck saved settings, desired state requests and result framing passed")

from datetime import datetime,timezone
from copy import deepcopy
now=datetime.now(timezone.utc).isoformat()
local=deepcopy(snapshot)
local["inventory"]["ship"].update(source="Loadout",timestamp=now,shipId=8,UnladenMass=100,
    FuelCapacity={"Main":32,"Reserve":1},MaxJumpRange=25.62)
local["hudObservation"]={"loadAt":now,"dashboardInvalidatedAt":now}
local["dashboard"]={"status":"observed","timestamp":now,"Flags":(1<<24)|(1<<3),"Flags2":0,
    "cargo":0,"fuel":{"FuelMain":32,"FuelReservoir":.6},"pips":[1,4,1]}
standalone=frame(local,None,age=1,bridge_open=False)
assert standalone["telemetry"]["cargo"]==0
assert abs(standalone["telemetry"]["currentMass"]-132.6)<.001
assert frame(local,None,age=8)["telemetry"]["cargo"] is None
row={"time":now,"category":"Trade","event":"MarketSell","system":"Diaba","station":"Port",
     "status":"qualified","value":1234567890,"unit":"Cr","secret":"PRIVATE"}
local["commanderActivity"]={"sessions":[{"session":"Test","rows":[row]*20,"closed":False,
    "totals":{"Trade":{"count":20,"qualifiedValue":1234567890}},"omitted":0}]}
m=frame(local,None,age=1,connections={"websiteSaved":True,"ravenSaved":False,"token":"PRIVATE"})
assert len(m["activity"][0]["rows"])==15
assert m["activity"][0]["totals"]["Trade"]["qualifiedValue"]==1234567890
assert m["connections"]=={"websiteSaved":True,"ravenSaved":False}
assert b"PRIVATE" not in encode(m)
assert frame(local,None,age=8)["activity"]==[]
print("Command Deck local ship telemetry, bounded activity timeline and protected setup indicators passed")

local["navigationObservation"]={"system":{"source":"FSDJump","name":"Diaba","address":"123",
    "coordinates":[-20.5,40,0],"observedAt":now},"target":{"source":"FSDTarget","name":"Target",
    "address":"456","starClass":"K","remainingJumps":4,"observedAt":now}}
location=frame(local,None,age=1)["location"]
assert location=={"name":"Diaba","coordinates":[-20.5,40,0],"target":"Target","starClass":"K","remainingJumps":4}
assert frame(local,None,age=8)["location"]["coordinates"] is None
local["navigationObservation"]["target"]["source"]="unverified"
assert frame(local,None,age=1)["location"]["target"]=="—"
print("Qualified local navigation context and stale clearing passed")
