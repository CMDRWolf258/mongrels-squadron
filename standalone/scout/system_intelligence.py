"""Scoped, timestamped journal observations; never infer current BGS conditions."""
import math
from datetime import datetime,timezone
from inventory import stamp
from navigation_observation import address,label,ARRIVALS

MAX_POP=9007199254740991
def mapping(value):
    return value if isinstance(value,dict) else {}

def clean_faction(row):
    row=mapping(row)
    name=label(row.get("name"))
    if not name: return None
    result={"name":name}
    for key in ("state","government","allegiance"):
        value=label(row.get(key))
        if value: result[key]=value
    value=row.get("influence")
    if type(value) in (int,float) and math.isfinite(value) and 0<=value<=100:
        result["influence"]=value
    return result

def project_system(value,system,now=None):
    row=mapping(value)
    system=mapping(system)
    name=label(row.get("system"))
    ident=address(row.get("address"))
    when=stamp(row.get("timestamp"))
    observed=stamp(system.get("observedAt"))
    now=now or datetime.now(timezone.utc)
    if (not name or not ident or ident!=address(system.get("address"))
        or name.casefold()!=label(system.get("name")).casefold()
        or when is None or observed is None or when!=observed or when>now
        or row.get("source") not in ARRIVALS or row["source"]!=system.get("source")):
        return None
    result={"system":name,"address":ident,"timestamp":row["timestamp"],"source":row["source"]}
    for key in ("security","securityLocalized","government","governmentLocalized",
                "controllingFaction","allegiance","economy","secondaryEconomy"):
        value=label(row.get(key))
        if value: result[key]=value
    pop=row.get("population")
    if type(pop) is int and 0<=pop<=MAX_POP: result["population"]=pop
    factions=row.get("factions")
    if isinstance(factions,list):
        result["factions"]=[f for raw in factions[:64] if (f:=clean_faction(raw)) is not None]
    # An absent faction list is not evidence of zero factions.
    return result if any(k in result for k in ("security","securityLocalized","government","governmentLocalized","population","controllingFaction","allegiance","economy","secondaryEconomy","factions")) else None

def arrival_system(event,system,now=None):
    if event.get("event") not in ARRIVALS: return None
    row={"system":event.get("StarSystem"),"address":event.get("SystemAddress"),
         "timestamp":event.get("timestamp"),"source":event["event"],
         "security":event.get("SystemSecurity"),"securityLocalized":event.get("SystemSecurity_Localised"),
         "government":event.get("SystemGovernment"),"governmentLocalized":event.get("SystemGovernment_Localised"),
         "population":event.get("Population"),"allegiance":event.get("SystemAllegiance"),
         "economy":event.get("SystemEconomy_Localised") or event.get("SystemEconomy"),
         "secondaryEconomy":event.get("SystemSecondEconomy_Localised") or event.get("SystemSecondEconomy"),
         "controllingFaction":mapping(event.get("SystemFaction")).get("Name")}
    if isinstance(event.get("Factions"),list):
        row["factions"]=[]
        for raw in event["Factions"][:64]:
            f=mapping(raw)
            influence=f.get("Influence")
            row["factions"].append({"name":f.get("Name"),"state":f.get("FactionState"),
                "government":f.get("Government"),"allegiance":f.get("Allegiance"),
                "influence":round(influence*100,2) if type(influence) in (int,float) and math.isfinite(influence) and 0<=influence<=1 else None})
    return project_system(row,system,now)
