"""Combat display contract: only explicitly observed, allowlisted fields."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from combat_frame import combat_frame
from frame_transport import encode,decode
from host import fixtures

now=datetime(2026,12,15,tzinfo=timezone.utc)
def stamp(age): return (now-timedelta(seconds=age)).isoformat()
own={"name":"Triad","type":"Corsair","hullHealth":87,"fuelCapacity":16,"shieldsUp":True,
     "currentMass":1000,"currentJumpRange":25,"maxJumpRange":29,"shipId":123}
status={"fuelMain":10,"fuelReserve":0,"cargo":0,"pips":[2.5,1.5,2],
        "massLocked":True,"overheating":False}
target={"locked":True,"timestamp":stamp(2),"ship":"Chieftain","pilotName":"Contact",
        "legalStatus":"Wanted","bounty":186000,"legalAmounts":{"GlobalBounty":180000,
        "LocalUnconfirmedFactionFine":6000,"Other":123},"subsystem":{"name":"Power Plant","health":90},
        "modules":{"private":1}}
snapshot={"target":target}
def project(state=snapshot,**kw):
    return combat_frame(state,**{"connected":True,"age":0,"own":own,"status":status,"now":now,**kw})
frame=project()
assert frame["own"]["telemetryMode"]=="OBSERVED"
assert frame["own"]["ship"]["fuelCapacity"]==16
assert frame["own"]["ship"]["hullHealth"]==87 and frame["own"]["status"]["cargo"]==0
assert frame["own"]["status"]["pips"]==[2.5,1.5,2]
assert "shipId" not in frame["own"]["ship"]
assert frame["target"]["bounty"]==186000
assert frame["target"]["legalAmounts"]=={"GlobalBounty":180000,"LocalUnconfirmedFactionFine":6000}
assert frame["target"]["subsystem"]=={"name":"Power Plant"}
assert "modules" not in frame["target"]
assert "target" not in project({"target":{**target,"locked":False}})
assert "target" not in project({"target":{**target,"timestamp":stamp(-1)}})
assert "target" not in project({**snapshot,"unsupportedCapabilities":["combatTarget"]})
assert "target" not in project({"target":{**target,"pilotName":None,"ship":None}})
assert project(age=5.1)=={"schema":1,"connected":False}
assert project(connected=False)=={"schema":1,"connected":False}
assert "own" not in project(own={})
bad=project(own={**own,"hullHealth":101,"shieldsUp":1},status={**status,"pips":[1.2,2,2],"cargo":True})
assert "hullHealth" not in bad["own"]["ship"] and "shieldsUp" not in bad["own"]["ship"]
assert "cargo" not in bad["own"]["status"] and "pips" not in bad["own"]["status"]
standalone={**snapshot,"source":"standalone-scout-hud-compatibility",
            "shipDisplay":{"timestamp":stamp(2),"shieldsUp":False,"fuelMain":0,"lastObserved":False}}
fresh=project(standalone)
assert "target" not in fresh and fresh["own"]["ship"]["shieldsUp"] is False
qualified={**standalone,"supportedCapabilities":["combatTarget"],"system":{"name":"Diaba","address":"123"},
           "target":{**target,"source":"standalone_live_ship_targeted","systemAddress":"123","systemName":"Diaba"}}
assert project(qualified)["target"]==frame["target"]
assert "target" not in project({**qualified,"system":{"name":"Diaba","address":"456"}})
assert "target" not in project({**qualified,"target":{**qualified["target"],"timestamp":stamp(121)}})
assert "target" not in project({**qualified,"unsupportedCapabilities":["combatTarget"]})
assert fresh["own"]["status"]["fuelMain"]==0 and "cargo" not in fresh["own"]["status"]
assert "currentJumpRange" not in fresh["own"]["ship"]
last=project({**standalone,"shipDisplay":{**standalone["shipDisplay"],"timestamp":stamp(45)}})["own"]
assert last["telemetryMode"]=="LAST OBSERVED" and "massLocked" not in last["status"]
old=project({**standalone,"shipDisplay":{**standalone["shipDisplay"],"timestamp":stamp(301)}})["own"]
assert old["telemetryMode"]=="LAST OBSERVED" and old["status"]["fuelMain"]==0
assert old["ship"]["shieldsUp"] is False and old["ship"]["maxJumpRange"]==29
idle=project({**standalone,"shipDisplay":{**standalone["shipDisplay"],"timestamp":stamp(86400)}})["own"]
assert idle["telemetryMode"]=="LAST OBSERVED" and idle["status"]["fuelMain"]==0
invalid=project({**standalone,"shipDisplay":{"timestamp":stamp(-1)}})["own"]
assert invalid["telemetryMode"]=="TELEMETRY UNAVAILABLE" and not invalid["status"]
nav=fixtures()[0][0]
combined={**nav,"own":frame["own"],"target":frame["target"]}
assert decode(encode(combined))==combined
assert "own" not in decode(encode({**combined,"connected":False}))
assert "target" not in decode(encode({**combined,"connected":False}))
dirty={**combined,"target":{**combined["target"],"modules":{"private":1}}}
assert decode(encode(dirty))==combined
print("Combat projection: known/unknown/zero, retained telemetry, unsupported target, legal fields and transport passed")

stage_frame=project({"target":{**target,"scanStage":2}})
assert stage_frame["target"]["scanStage"]==2
assert decode(encode({**nav,"target":stage_frame["target"]}))["target"]["scanStage"]==2
for invalid in (0,4,True,2.5,"2"):
    assert "scanStage" not in project({"target":{**target,"scanStage":invalid}})["target"]
print("Optional scan stage survives bounded frame transport; malformed stages rejected")

# The exact standalone session-associated dashboard projection, rather
# than retained ship status or a guessed suit loadout.
foot_status={"association":"current_journal_session","timestamp":stamp(1),"systemAddress":"123",
    "flags":0,"flags2":1|(1<<4)|(1<<6)|(1<<8),"onFoot":True,
    "onFootStatus":{"health":.84,"oxygen":.42,"temperatureKelvin":218.5,"gravityG":.24,
        "selectedWeapon":"TK Aphelion","lowOxygen":False,"private":"not displayed","shield":1}}
foot_state={**qualified,"status":foot_status}
foot=project(foot_state)["own"]
assert foot["verifiedOnFoot"] and foot["telemetryMode"]=="ON FOOT"
assert foot["ship"]==foot["status"]=={} and "verifiedShip" not in foot
assert foot["foot"]=={"location":"Planet surface","health":.84,"oxygen":.42,
    "temperatureKelvin":218.5,"gravityG":.24,"selectedWeapon":"TK Aphelion",
    "aimDownSight":False,"lowOxygen":True,"lowHealth":False,"cold":True,"hot":False,
    "veryCold":False,"veryHot":False,"breathableAtmosphere":False}
assert decode(encode({**nav,"own":foot}))["own"]==foot
assert "own" not in decode(encode({**nav,"own":foot,"connected":False}))
dirty={**foot,"ship":own,"status":status,"foot":{**foot["foot"],"oxygen":True,"health":float("inf"),"private":"secret"}}
from combat_frame import sanitize_own
clean=sanitize_own(dirty,True)
assert clean["ship"]==clean["status"]=={} and "oxygen" not in clean["foot"] and "health" not in clean["foot"]
assert "private" not in clean["foot"]
assert sanitize_own({**foot,"verifiedShip":True},True) is None
# Absence is unknown; literal zero is measured zero.
missing=project({**foot_state,"status":{**foot_status,"onFootStatus":{"oxygen":0}}})["own"]["foot"]
assert missing["oxygen"]==0 and "health" not in missing and "temperatureKelvin" not in missing
for fields in ({"timestamp":stamp(31)},{"timestamp":stamp(-1)},{"systemAddress":"456"},
               {"association":"other_session"},{"flags":1<<26},{"flags2":1|(1<<1)},{"flags2":True}):
    assert "own" not in project({**foot_state,"status":{**foot_status,**fields}})
# Entering ship or SRV discards the on-foot values; existing own-ship
# presentation and its explicit retained-data modes are unchanged.
returned=project({**foot_state,"status":{**foot_status,"onFoot":False,"flags2":0}})["own"]
assert returned["verifiedShip"] and "foot" not in returned
assert project(foot_state,age=5.01)=={"schema":1,"connected":False}
print("On-foot own-status projection: qualified scope, flags, zero/unknown, expiry, transport and return to ship passed")

# On-foot opt-in presets and Studio preview preserve the old instrument ID.
from studio_layout import defaults,visible_keys,default_panel
from studio_library import bundle,starter_profile
from studio_preview import preview_html
import studio_opacity,studio_activity
before=bundle(defaults(),studio_opacity.defaults(),studio_activity.defaults())
for mode in ("wide","compact"):
    after=starter_profile(before,"onfoot",mode)
    assert "own" in visible_keys(after["layout"],"onfoot")
    assert all(after["layout"]["profiles"][p]==before["layout"]["profiles"][p] for p in before["layout"]["profiles"] if p!="onfoot")
root=Path(__file__).resolve().parents[1]
assert "renderShipCombat(window.onFootFixture);" in preview_html(root,"own",default_panel(),profile="onfoot")
assert "renderShipCombat(window.shipCombatFixture);" in preview_html(root,"own",default_panel(),profile="ax")
print("On-foot starter configuration and synthetic Studio preview remain profile-isolated")

# AX uses only the current qualified ship-type label and the reviewed
# static guide. Do not interpret the pilot name as a Thargoid or the
# reference as a live encounter state.
from combat_frame import sanitize_target
ref_rows={"Cyclops":(4,450,32),"Basilisk":(5,530,64),"Medusa":(6,450,96),"Hydra":(8,450,128)}
for variant,(hearts,speed,swarm) in ref_rows.items():
    for model in (variant,"Thargoid "+variant,"Thargoid Interceptor "+variant):
        packet={**qualified,"target":{**qualified["target"],"ship":model,"scanStage":3,
            "ax":{"type":"spoofed","reference":{"heartTotal":999}},"subsystem":{"name":"Heart","health":0},
            "pilotName":"Unknown","heartsDestroyed":9}}
        v=project(packet)["target"]
        assert v=={"verifiedTarget":True,"ship":"Thargoid "+variant,
                   "ax":{"type":"Interceptor","reference":{"heartTotal":hearts,"speedMps":speed,"swarmTotal":swarm}},
                   "scanStage":3,"subsystem":{"name":"Heart"}},v
        assert decode(encode({**nav,"target":v}))["target"]==v
        assert "target" not in project({**packet,"target":{**packet["target"],"locked":False}})
        assert "target" not in project({**packet,"target":{**packet["target"],"timestamp":stamp(121)}})
        assert "target" not in project({**packet,"target":{**packet["target"],"systemAddress":"456"}})
        assert "target" not in project({**packet,"supportedCapabilities":[]})
orth=project({**qualified,"target":{**qualified["target"],"ship":"Thargoid Orthrus"}})["target"]
assert orth["ax"]=={"type":"Interceptor","reference":{"heartTotal":0}}
assert decode(encode({**nav,"target":orth}))["target"]==orth
for model in ("Thargoid","Thargoid Interceptor","Thargoid Scout","Thargoid Glaive","Thargoid Scythe"):
    v=project({**qualified,"target":{**qualified["target"],"ship":model}})["target"]
    assert "ax" in v and "reference" not in v["ax"] and "legalStatus" not in v
    assert decode(encode({**nav,"target":v}))["target"]==v
for model in ("Diamondback Scout","Unknown","Hydra Transporter","Thargoid Research Vessel","Interceptor"):
    v=project({**qualified,"target":{**qualified["target"],"ship":model,"pilotName":"Thargoid Cyclops",
                                      "ax":{"type":"Interceptor"}}})["target"]
    assert "ax" not in v and v["legalStatus"]=="Wanted" and v["pilotName"]=="Thargoid Cyclops"
    assert decode(encode({**nav,"target":v}))["target"]==v
raw=project({**qualified,"target":{**qualified["target"],"ship":"Thargoid_Basilisk"}})["target"]
assert raw["ship"]=="Thargoid Basilisk" and raw["ax"]["reference"]["heartTotal"]==5
assert decode(encode({**nav,"target":raw}))["target"]==raw
assert "target" not in decode(encode({**nav,"connected":False,"target":raw}))
assert "ax" not in sanitize_target({"verifiedTarget":True,"pilotName":"Thargoid Hydra","ax":raw["ax"]},True)
assert "renderShipCombat(window.axTargetFixture);" in preview_html(root,"target",default_panel(),profile="ax")
assert "renderShipCombat(window.shipCombatFixture);" in preview_html(root,"target",default_panel(),profile="combat")
print("AX target projection: exact labels, reference-only values, qualified source expiry, transport, unlock, spoof rejection and profile preview passed")
