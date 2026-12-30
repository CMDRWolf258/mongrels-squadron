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
FOOT_VALUES=(("oxygen",1),("health",1),("temperatureKelvin",100000),("gravityG",10000))
FOOT_FLAGS={"aimDownSight":5,"lowOxygen":6,"lowHealth":7,"cold":8,"hot":9,
            "veryCold":10,"veryHot":11,"breathableAtmosphere":16}
FOOT_LOCATIONS=((13,"Hangar"),(14,"Social space"),(15,"Exterior"),(3,"Station"),(4,"Planet surface"))
FOOT_LOCATION_NAMES=frozenset(("On foot",*(name for _,name in FOOT_LOCATIONS)))

def sanitize_foot(value):
    """Keep only optional measured vitals and explicit game flags."""
    value=mapping(value)
    location=value.get("location")
    if not isinstance(location,str) or location not in FOOT_LOCATION_NAMES:return None
    result={"location":location}
    for key,high in FOOT_VALUES:
        v=number(value.get(key),0,high)
        if v is not None:result[key]=v
    for key in FOOT_FLAGS:
        if type(value.get(key)) is bool:result[key]=value[key]
    weapon=label(value.get("selectedWeapon"))
    if weapon:result["selectedWeapon"]=weapon
    return result

def project_foot(snapshot,now):
    """Require the same fresh, current-session status scope as Scout.
    
    The renderer never uses ship readings as suit readings, extends the
    observation lease, or accepts Status.json from another system.
    """
    status=mapping(snapshot.get("status"))
    system=mapping(snapshot.get("system"))
    system_address=address(system.get("address"))
    at=observed_time(status.get("timestamp"))
    flags,flags2=status.get("flags"),status.get("flags2")
    if (snapshot.get("source")!="standalone-scout-hud-compatibility"
            or status.get("association")!="current_journal_session"
            or system_address is None or address(status.get("systemAddress"))!=system_address
            or at is None or not 0<=(now-at).total_seconds()<=30
            or status.get("onFoot") is not True
            or type(flags) is not int or not 0<=flags<2**64
            or type(flags2) is not int or not 0<=flags2<2**64
            or not flags2&1 or flags2&((1<<1)|(1<<2)|(1<<12)|(1<<17)|(1<<18))
            or flags&((1<<4)|(1<<24)|(1<<25)|(1<<26)|(1<<30))):
        return None
    location=next((name for bit,name in FOOT_LOCATIONS if flags2&(1<<bit)),"On foot")
    return sanitize_foot({**mapping(status.get("onFootStatus")),"location":location,
                          **{key:bool(flags2&(1<<bit)) for key,bit in FOOT_FLAGS.items()}})

def sanitize_own(value, connected):
    value=mapping(value)
    if value.get("verifiedOnFoot") is True:
        if not connected or value.get("verifiedShip") is True or value.get("telemetryMode")!="ON FOOT":return None
        foot=sanitize_foot(value.get("foot"))
        if foot is None:return None
        return {"verifiedOnFoot":True,"telemetryMode":"ON FOOT","ship":{},"status":{},"foot":foot}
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
    result={"verifiedShip":True,"telemetryMode":mode,"ship":own,"status":clean}
    if mode=="MOTHERSHIP" and value.get("assumedMothership") is True:
        result["assumedMothership"]=True
    return result

# Static variant reference from data/elite-knowledge-ax.json (reviewed
# 2026-09-14, ax-interceptor-variants and ax-thargon-swarms). These
# counts are starting specifications, never current encounter telemetry.
AX_INTERCEPTORS={
    "Cyclops":(4,450,32),"Basilisk":(5,530,64),
    "Medusa":(6,450,96),"Hydra":(8,450,128),
    "Orthrus":(0,None,None),
}

def ax_contact(ship):
    """Recognize exact ship-type labels, never a pilot name or partial match.

    The existing Scout bridge forwards a localized ship name when available.
    Unrecognized internal IDs/localizations stay in the normal target view.
    We do not infer a variant from heart names, scan stage, or hostile status.
    """
    ship=label(ship)
    if not ship:return None
    key=ship.casefold().strip()
    for variant,(hearts,speed,swarm) in AX_INTERCEPTORS.items():
        name=variant.casefold()
        if key in (name,"thargoid "+name,"thargoid interceptor "+name):
            reference={"heartTotal":hearts}
            if speed is not None:reference["speedMps"]=speed
            if swarm is not None:reference["swarmTotal"]=swarm
            return "Thargoid "+variant,{"type":"Interceptor","reference":reference}
    for name,kind in (("Thargoid","Variant not reported"),
                      ("Thargoid Interceptor","Variant not reported"),
                      ("Thargoid Scout","Scout"),
                      ("Thargoid Glaive","Thargoid craft"),
                      ("Thargoid Scythe","Thargoid craft")):
        if key==name.casefold():return name,{"type":kind}
    return None

def sanitize_target(value, connected):
    value=mapping(value)
    if not connected or value.get("verifiedTarget") is not True:
        return None
    target={"verifiedTarget":True}
    # Derive contact information on both sides of the frame boundary, never
    # trust supplied reference numbers or classify a player's name as AX.
    ax=ax_contact(ship_display(value.get("ship")))
    if ax:
        target["ship"],target["ax"]=ax
    else:
        for key in ("pilotName","ship","legalStatus"):
            v=ship_display(value.get(key)) if key=="ship" else label(value.get(key))
            if v: target[key]=v
        if not (target.get("pilotName") or target.get("ship")):
            return None
        bounty=integer(value.get("bounty"),0,MAX_SAFE)
        if bounty is not None: target["bounty"]=bounty
        raw=mapping(value.get("legalAmounts"))
        amounts={}
        for key in LEGAL_FIELDS:
            amount=integer(raw.get(key),0,MAX_SAFE)
            if amount is not None: amounts[key]=amount
        if amounts: target["legalAmounts"]=amounts
    stage=integer(value.get("scanStage"),1,3)
    if stage is not None: target["scanStage"]=stage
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

def combat_frame(snapshot, *, connected, age, own=None, status=None, now=None, include_own=True, include_target=True):
    """Use the HUD's existing own_ship_display result; never invoke it here."""
    available=fresh(connected,age)
    frame={"schema":1,"connected":available}
    if not available: return frame
    snapshot=mapping(snapshot)
    own=mapping(own)
    status=mapping(status)
    now=now or datetime.now(timezone.utc)
    standalone=snapshot.get("source")=="standalone-scout-hud-compatibility"
    if include_own:
        mode="OBSERVED"
        if standalone:
            display=mapping(snapshot.get("shipDisplay"))
            stamp=observed_time(display.get("timestamp"))
            elapsed=(now-stamp).total_seconds() if stamp is not None else None
            if elapsed is None or elapsed<0:
                mode="TELEMETRY UNAVAILABLE"
            else:
                mode="MOTHERSHIP" if display.get("mothership") is True else "LAST OBSERVED" if elapsed>30 or display.get("lastObserved") is True else "OBSERVED"
                retained=mapping(display.get("retainedShip"))
                if display.get("lastObserved") is True and label(retained.get("type")):
                    keys=("name","type","cargoCapacity","fuelCapacity","fuelReserveCapacity","maxJumpRange","hullHealth")
                    own={**{k:v for k,v in own.items() if k not in keys},
                         **{k:retained[k] for k in keys if k in retained}}
                # Only fields explicitly qualified by the standalone display
                # projection. Do not fall back to unqualified dashboard values.
                own={**own,**{key:display.get(key) for key in
                    ("shieldsUp","currentMass","currentJumpRange")}}
                status={**status,**{key:display.get(key) for key in
                    ("fuelMain","fuelReserve","cargo","pips","cargoPartial")}}
        # Keep the existing own-status instrument/geometry across profiles.
        # On foot it projects a separate measured-vitals domain, never ship data.
        foot=project_foot(snapshot,now) if standalone else None
        if foot is not None:
            projected=sanitize_own({"verifiedOnFoot":True,"telemetryMode":"ON FOOT","foot":foot},True)
        elif standalone and mapping(snapshot.get("status")).get("onFoot") is True:
            # A stale, contradictory or wrong-system claim must not display
            # previous ship readings as current personal status.
            projected=None
        else:
            projected=sanitize_own({"verifiedShip":True,"telemetryMode":mode,"ship":own,"status":status,
                                    "assumedMothership":standalone and mapping(snapshot.get("shipDisplay")).get("assumedMothership") is True},True)
        if projected is not None: frame["own"]=projected
    if include_target:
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

FOOT_SLOTS=("Primary 1","Primary 2","Secondary")

def sanitize_foot_loadout(value,connected):
    if not connected:return None
    state=value.get("state")
    if state=="WAITING":return {"mode":"FOOT","state":"WAITING","pilotName":"","ship":"","groups":{}}
    if state!="FITTED":return None
    def item(row,slot):
        row=mapping(row);name=label(row.get("name"));grade=integer(row.get("grade"),1,5);mods=row.get("mods")
        if row.get("slot")!=slot or not name or grade is None or "mods" not in row:return None
        if mods is not None:
            if not isinstance(mods,list) or len(mods)>grade-1 or any(not label(m) for m in mods):return None
            mods=[label(m) for m in mods]
            if len(set(mods))!=len(mods):return None
        return {"slot":slot,"name":name,"grade":grade,"mods":mods}
    name=label(value.get("pilotName"));at=observed_time(value.get("observedAt"))
    suit=item(value.get("suit"),"Suit");weapons=value.get("weapons")
    if not name or not at or not suit or not isinstance(weapons,list) or len(weapons)>len(FOOT_SLOTS):return None
    fitted={}
    for row in weapons:
        slot=mapping(row).get("slot")
        if slot not in FOOT_SLOTS or slot in fitted:return None
        clean=item(row,slot)
        if clean is None:return None
        fitted[slot]=clean
    return {"mode":"FOOT","state":"FITTED","pilotName":name,"ship":suit["name"],"groups":{},
            "observedAt":value["observedAt"],"suit":suit,"weapons":[fitted[k] for k in FOOT_SLOTS if k in fitted]}

def project_foot_equipment(snapshot,now=None):
    now=now or datetime.now(timezone.utc)
    supported=snapshot.get("supportedCapabilities")
    if not isinstance(supported,list) or "footEquipment" not in supported or "footEquipment" in (snapshot.get("unsupportedCapabilities") or ()):
        return None
    if project_foot(snapshot,now) is None:return None
    data=mapping(snapshot.get("footEquipment"));at=observed_time(data.get("observedAt"))
    if at is None or at>now:return None
    return sanitize_foot_loadout({"mode":"FOOT","state":"FITTED","pilotName":data.get("name"),
        "observedAt":data.get("observedAt"),"suit":data.get("suit"),"weapons":data.get("weapons")},True)

def sanitize_loadout(value,connected):
    """Only bounded, categorized OCR observations, never raw capture data."""
    value=mapping(value)
    if value.get("mode")=="FOOT":return sanitize_foot_loadout(value,connected)
    state=value.get("state")
    ax=value.get("mode")=="AX"
    if ax and state=="WAITING":
        return {"mode":"AX","state":"WAITING","pilotName":"","ship":"","groups":{k:[] for k in LOADOUT_GROUPS}} if connected else None
    pilot,ship=label(value.get("pilotName")),ship_display(value.get("ship"))
    if not connected or state not in (("FITTED",) if ax else ("READY","READING","OBSERVED","FAILED")) or not pilot or not ship:
        return None
    groups={}
    raw=mapping(value.get("groups"))
    if ax and set(raw)!=set(LOADOUT_GROUPS):return None
    for category in LOADOUT_GROUPS:
        rows=raw.get(category,[]) if state in ("READING","OBSERVED","FITTED") else []
        if not isinstance(rows,list) or len(rows)>64: return None
        clean=[]
        for row in rows:
            if not isinstance(row,dict): return None
            name,count=label(row.get("name")),integer(row.get("count"),1,64)
            if not name or count is None: return None
            clean.append({"name":name,"count":count})
        groups[category]=clean
    result={"state":state,"pilotName":pilot,"ship":ship,"groups":groups}
    if ax:
        at=observed_time(value.get("observedAt"))
        if (at is None or sum(r["count"] for rows in groups.values() for r in rows)>96
                or any(len({r["name"] for r in rows})!=len(rows) for rows in groups.values())):return None
        result.update(mode="AX",observedAt=value["observedAt"])
        if type(value.get("hardpointsDeployed")) is bool:result["hardpointsDeployed"]=value["hardpointsDeployed"]
    return result

def project_ax_equipment(snapshot,now=None):
    """Never substitute a target scan, cached mothership or imported build."""
    if snapshot.get("source")!="standalone-scout-hud-compatibility":return None
    supported=snapshot.get("supportedCapabilities")
    if (not isinstance(supported,list) or "axEquipment" not in supported
            or "axEquipment" in (snapshot.get("unsupportedCapabilities") or ())):return None
    data=mapping(snapshot.get("axEquipment"));ship=mapping(snapshot.get("ship"))
    when=observed_time(data.get("observedAt"))
    now=now or datetime.now(timezone.utc)
    if (type(data.get("shipId")) is not int or data["shipId"]!=ship.get("shipId")
            or when is None or when>now or mapping(snapshot.get("shipDisplay")).get("assumedMothership") is True
            or mapping(snapshot.get("status")).get("onFoot") is True or mapping(snapshot.get("status")).get("inSrv") is True
            or ship_display(data.get("shipType"))!=ship_display(ship.get("type"))):
        return None
    model={"mode":"AX","state":"FITTED","pilotName":data.get("shipName"),
        "ship":data.get("shipType"),"observedAt":data.get("observedAt"),"groups":data.get("groups")}
    status=mapping(snapshot.get("status"));system=mapping(snapshot.get("system"))
    t=observed_time(status.get("timestamp"));flags=status.get("flags");flags2=status.get("flags2")
    # The only live equipment state in this slice is the separately
    # qualified ship-wide hardpoint flag, not per-module ammo/health.
    if (status.get("association")=="current_journal_session" and address(system.get("address")) is not None
            and address(status.get("systemAddress"))==address(system.get("address"))
            and t is not None and 0<=(now-t).total_seconds()<=30
            and type(flags) is int and 0<=flags<2**64 and flags&(1<<24) and not flags&((1<<25)|(1<<26))
            and type(flags2) is int and 0<=flags2<2**64 and not flags2&((1<<0)|(1<<1)|(1<<2))
            and type(status.get("hardpointsDeployed")) is bool
            and status["hardpointsDeployed"]==bool(flags&(1<<6))):
        model["hardpointsDeployed"]=status["hardpointsDeployed"]
    return sanitize_loadout(model,True)
