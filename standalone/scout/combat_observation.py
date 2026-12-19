"""Local ShipTargeted display evidence, never historical replay or reporting."""
from datetime import datetime,timezone
from inventory import stamp,count
from navigation_observation import address,label

MAX_AGE=120
MAX_SAFE=9007199254740991
LEGAL_FIELDS=tuple(prefix+kind for prefix in
    ("Global","LocalUnconfirmedFaction","LocalUnconfirmedPower") for kind in ("Bounty","Fine"))
CLEAR_EVENTS=frozenset(("LoadGame","Location","FSDJump","CarrierJump","StartJump",
    "SupercruiseEntry","SupercruiseExit","SupercruiseDestinationDrop","Docked","Undocked",
    "Died","Shutdown","ShipyardSwap","ShipyardBuy","ShipyardNew","Loadout",
    "Embark","Disembark","LaunchSRV","DockSRV","FighterLaunch","LaunchFighter",
    "DockFighter","SwitchToFighter","SwitchToMothership"))

def credit(value):
    value=count(value)
    return value if value is not None and value<=MAX_SAFE else None

def legal_status(raw, stage, amounts):
    """Display-only classification from observed Law & Disorder fields.

    Global bounty includes local unconfirmed bounties; never add them again.
    A local unconfirmed bounty is Wanted, a known global bounty with zero
    observed local bounties is Warrant. Unknown incomplete scans stay pending.
    """
    raw=label(raw)
    key=raw.casefold()
    explicit={"wanted":"Wanted","warrant":"Warrant","clean":"Clean","fined":"Fined"}
    if key in explicit:
        return explicit[key]
    local=(amounts.get("LocalUnconfirmedFactionBounty"),amounts.get("LocalUnconfirmedPowerBounty"))
    if any(v is not None and v>0 for v in local):
        return "Wanted"
    total=amounts.get("GlobalBounty")
    if total is not None and total>0:
        return "Warrant" if 0 in local else "Bounty"
    if stage==3 and total==0 and amounts.get("GlobalFine")==0 and (
            amounts.get("LocalUnconfirmedFactionBounty")==0 and
            amounts.get("LocalUnconfirmedFactionFine")==0 and
            all(v==0 for v in amounts.values())) and key=="unknown":
        return "Clean"
    if stage==3 and total==0 and any(v>0 for k,v in amounts.items() if k.endswith("Fine")):
        return "Fined"
    return "Scan pending" if key in ("hunter","unknown","") else raw


def target_event(event,system,*,live_append,now):
    """One observed target event only: do not merge identity-ambiguous scans."""
    when=stamp(event.get("timestamp"))
    sysaddr=address(system.get("address"))
    sysname=label(system.get("name"))
    if (not live_append or event.get("TargetLocked") is not True
            or when is None or not 0<=(now-when).total_seconds()<=MAX_AGE
            or not sysaddr or not sysname):
        return None
    ship=label(event.get("Ship_Localised")) or label(event.get("Ship"))
    pilot=label(event.get("PilotName_Localised")) or label(event.get("PilotName"))
    if not (ship or pilot):
        return None
    result={"locked":True,"source":"standalone_live_ship_targeted",
            "systemAddress":sysaddr,"systemName":sysname,"timestamp":event["timestamp"]}
    for key,val in (("ship",ship),("pilotName",pilot)):
        if val: result[key]=val
    amounts={key:credit(event.get(key)) for key in LEGAL_FIELDS}
    amounts={key:val for key,val in amounts.items() if val is not None}
    stage=event.get("ScanStage")
    if type(stage) is int and 1<=stage<=3: result["scanStage"]=stage
    result["legalStatus"]=legal_status(event.get("LegalStatus"),stage,amounts)
    bounty=credit(event.get("Bounty"))
    if bounty is None: bounty=amounts.get("GlobalBounty")
    if bounty is not None: result["bounty"]=bounty
    if amounts: result["legalAmounts"]=amounts
    sub=(label(event.get("Subsystem_Localised")) or label(event.get("SubSystem_Localised"))
         or label(event.get("Subsystem")) or label(event.get("SubSystem")))
    if sub: result["subsystem"]={"name":sub}
    return result

def project_target(value,system,now=None):
    """Recheck source, identity and time on every bridge read."""
    now=now or datetime.now(timezone.utc)
    if not isinstance(value,dict): return None
    when=stamp(value.get("timestamp"))
    name=label(system.get("name"))
    ident=address(system.get("address"))
    if (value.get("locked") is not True or value.get("source")!="standalone_live_ship_targeted"
            or when is None or not 0<=(now-when).total_seconds()<=MAX_AGE
            or not name or not ident or ident!=address(value.get("systemAddress"))
            or name.casefold()!=label(value.get("systemName")).casefold()):
        return None
    # Rebuild from a restricted journal-shaped mapping so arbitrary private
    # fields cannot enter the public local HUD state.
    event={"TargetLocked":True,"timestamp":value["timestamp"],"Ship":value.get("ship"),
           "PilotName":value.get("pilotName"),"LegalStatus":value.get("legalStatus"),
           "Bounty":value.get("bounty"),"ScanStage":value.get("scanStage")}
    amounts=value.get("legalAmounts")
    if isinstance(amounts,dict):
        event.update({key:amounts.get(key) for key in LEGAL_FIELDS})
    sub=value.get("subsystem")
    if isinstance(sub,dict): event["Subsystem"]=sub.get("name")
    return target_event(event,system,live_append=True,now=now)
