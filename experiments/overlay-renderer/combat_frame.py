"""Read-only ship and target display data, independent of gameplay controls."""
from datetime import datetime, timezone
from frame_contract import mapping, label, fresh
from mining_frame import number
from game_labels import ship_display
from survey_frame import observed_time, integer, MAX_SAFE, address

WARNINGS=("massLocked","silentRunning","lowFuel","overheating")
LEGAL_FIELDS=tuple(prefix+kind for prefix in
    ("Global","LocalUnconfirmedFaction","LocalUnconfirmedPower") for kind in ("Bounty","Fine"))
MODES=("OBSERVED","LAST OBSERVED","MOTHERSHIP","TELEMETRY UNAVAILABLE")

def sanitize_own(value, connected):
    value=mapping(value)
    ship=mapping(value.get("ship"))
    status=mapping(value.get("status"))
    mode=value.get("telemetryMode")
    if not connected or value.get("verifiedShip") is not True or mode not in MODES:
        return None
    own={"name":label(ship.get("name")),"type":ship_display(ship.get("type"))}
    own={key:v for key,v in own.items() if v}
    if not own:
        return None
    for key,bound in (("hullHealth",100),("maxJumpRange",1000000),("fuelCapacity",1000000000)):
        v=number(ship.get(key),0,bound)
        if v is not None: own[key]=v
    clean={}
    if mode!="TELEMETRY UNAVAILABLE":
        for key in ("currentJumpRange","currentMass"):
            v=number(ship.get(key),0,1000000000)
            if v is not None: own[key]=v
        if type(ship.get("shieldsUp")) is bool:
            own["shieldsUp"]=ship["shieldsUp"]
        for key in ("fuelMain","fuelReserve"):
            v=number(status.get(key),0,1000000000)
            if v is not None: clean[key]=v
        cargo=integer(status.get("cargo"),0,MAX_SAFE)
        if cargo is not None:
            clean["cargo"]=cargo
            if status.get("cargoPartial") is True: clean["cargoPartial"]=True
        pips=status.get("pips")
        if (isinstance(pips,list) and len(pips)==3 and
                all(number(v,0,4) is not None and v*2==int(v*2) for v in pips)):
            clean["pips"]=pips[:]
    if mode=="OBSERVED":
        for key in WARNINGS:
            if type(status.get(key)) is bool: clean[key]=status[key]
    return {"verifiedShip":True,"telemetryMode":mode,"ship":own,"status":clean}

def sanitize_target(value, connected):
    value=mapping(value)
    if not connected or value.get("verifiedTarget") is not True:
        return None
    target={"verifiedTarget":True}
    for key in ("pilotName","ship","legalStatus"):
        v=ship_display(value.get(key)) if key=="ship" else label(value.get(key))
        if v: target[key]=v
    if not (target.get("pilotName") or target.get("ship")):
        return None
    stage=integer(value.get("scanStage"),1,3)
    if stage is not None: target["scanStage"]=stage
    bounty=integer(value.get("bounty"),0,MAX_SAFE)
    if bounty is not None: target["bounty"]=bounty
    raw=mapping(value.get("legalAmounts"))
    amounts={}
    for key in LEGAL_FIELDS:
        amount=integer(raw.get(key),0,MAX_SAFE)
        if amount is not None: amounts[key]=amount
    if amounts: target["legalAmounts"]=amounts
    name=label(mapping(value.get("subsystem")).get("name"))
    if name: target["subsystem"]={"name":name}
    return target

def sanitize_bounties(value,connected):
    row=mapping(value)
    if connected is not True: return None
    keys=("unclaimed","runEarned","runKills","last")
    if any(type(row.get(k)) is not int or not 0<=row[k]<=9007199254740991 for k in keys): return None
    result={k:row[k] for k in keys}
    faction=mapping(row.get("controllingFaction"))
    name=label(faction.get("name"))
    if (name and type(faction.get("partial")) is bool
            and all(type(faction.get(k)) is int and 0<=faction[k]<=row[k] for k in ("unclaimed","runEarned"))):
        result["controllingFaction"]={"name":name,"unclaimed":faction["unclaimed"],
            "runEarned":faction["runEarned"],"partial":faction["partial"]}
    return result

def combat_frame(snapshot, *, connected, age, own=None, status=None, now=None):
    """Use the HUD's existing own_ship_display result; never invoke it here."""
    available=fresh(connected,age)
    frame={"schema":1,"connected":available}
    if not available: return frame
    snapshot=mapping(snapshot)
    own=mapping(own)
    status=mapping(status)
    now=now or datetime.now(timezone.utc)
    standalone=snapshot.get("source")=="standalone-scout-hud-compatibility"
    mode="OBSERVED"
    if standalone:
        display=mapping(snapshot.get("shipDisplay"))
        stamp=observed_time(display.get("timestamp"))
        elapsed=(now-stamp).total_seconds() if stamp is not None else None
        if elapsed is None or elapsed<0:
            mode="TELEMETRY UNAVAILABLE"
        else:
            mode="MOTHERSHIP" if display.get("mothership") is True else "LAST OBSERVED" if elapsed>30 or display.get("lastObserved") is True else "OBSERVED"
            # Only fields explicitly qualified by the standalone display
            # projection. Do not fall back to unqualified dashboard values.
            own={**own,**{key:display.get(key) for key in
                ("shieldsUp","currentMass","currentJumpRange")}}
            status={**status,**{key:display.get(key) for key in
                ("fuelMain","fuelReserve","cargo","pips","cargoPartial")}}
    projected=sanitize_own({"verifiedShip":True,"telemetryMode":mode,"ship":own,"status":status},True)
    if projected is not None: frame["own"]=projected
    target=mapping(snapshot.get("target"))
    unsupported=snapshot.get("unsupportedCapabilities")
    supported=snapshot.get("supportedCapabilities")
    stamp=observed_time(target.get("timestamp"))
    qualified=not standalone
    if standalone:
        system=mapping(snapshot.get("system"))
        sysaddr=address(system.get("address"))
        sysname=label(system.get("name"))
        qualified=(isinstance(supported,list) and "combatTarget" in supported
                   and target.get("source")=="standalone_live_ship_targeted"
                   and stamp is not None and 0<=(now-stamp).total_seconds()<=120
                   and sysaddr is not None and sysaddr==address(target.get("systemAddress"))
                   and bool(sysname) and sysname.casefold()==(label(target.get("systemName")) or "").casefold())
    if (qualified and not (isinstance(unsupported,list) and "combatTarget" in unsupported)
            and target.get("locked") is True and stamp is not None and stamp<=now):
        clean=sanitize_target({**target,"verifiedTarget":True},True)
        if clean is not None: frame["target"]=clean
    return frame


LOADOUT_GROUPS=("offense","defense","special")

def sanitize_loadout(value,connected):
    """Only bounded, categorized OCR observations, never raw capture data."""
    value=mapping(value)
    state=value.get("state")
    pilot,ship=label(value.get("pilotName")),ship_display(value.get("ship"))
    if not connected or state not in ("READY","READING","OBSERVED","FAILED") or not pilot or not ship:
        return None
    groups={}
    raw=mapping(value.get("groups"))
    for category in LOADOUT_GROUPS:
        rows=raw.get(category,[]) if state in ("READING","OBSERVED") else []
        if not isinstance(rows,list) or len(rows)>64: return None
        clean=[]
        for row in rows:
            if not isinstance(row,dict): return None
            name,count=label(row.get("name")),integer(row.get("count"),1,64)
            if not name or count is None: return None
            clean.append({"name":name,"count":count})
        groups[category]=clean
    return {"state":state,"pilotName":pilot,"ship":ship,"groups":groups}
