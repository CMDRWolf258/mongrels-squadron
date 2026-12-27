"""Read-only AX fitted equipment from the qualified current ship loadout.

Use exact journal identifiers already present in the local build catalogs.
No target OCR, provider lookup, planned build, or guessed live ammunition.
"""
from datetime import datetime,timezone
from inventory import stamp
from ship_engineering import symbol,label,MAX_MODULES
from ship_build_exact_ids import EDSY_JOURNAL_ITEMS,CORIOLIS_JOURNAL_ITEMS

KNOWN_ITEMS=frozenset(EDSY_JOURNAL_ITEMS.values())|frozenset(
    item for group in CORIOLIS_JOURNAL_ITEMS.values() for item in group.values())
GROUPS=("offense","defense","special")
FAMILIES=(
    ("offense","hpt_guardian_gausscannon_","Guardian Gauss Cannon"),
    ("offense","hpt_guardian_plasmalauncher_","Guardian Plasma Charger"),
    ("offense","hpt_guardian_shardcannon_","Guardian Shard Cannon"),
    ("offense","hpt_atmulticannon_","AX Multi-cannon"),
    ("offense","hpt_atdumbfiremissile_","AX Missile Rack"),
    ("offense","hpt_flakmortar_","Remote Release Flak Launcher"),
    ("offense","hpt_causticmissile_","Caustic Missile"),
    ("defense","hpt_causticsinklauncher_","Caustic Sink Launcher"),
    ("defense","hpt_heatsinklauncher_","Heat Sink Launcher"),
    ("defense","hpt_antiunknownshutdown_","Shutdown Field Neutraliser"),
    ("defense","int_guardianhullreinforcement_","Guardian Hull Reinforcement"),
    ("defense","int_guardianmodulereinforcement_","Guardian Module Reinforcement"),
    ("defense","int_guardianshieldreinforcement_","Guardian Shield Reinforcement"),
    ("defense","int_metaalloyhullreinforcement_","Meta-Alloy Hull Reinforcement"),
    ("defense","int_hullreinforcement_","Hull Reinforcement"),
    ("defense","int_modulereinforcement_","Module Reinforcement"),
    ("defense","int_shieldgenerator_","Shield Generator"),
    ("defense","hpt_shieldbooster_","Shield Booster"),
    ("special","hpt_xenoscannermk2_","Xeno Scanner Mk II"),
    ("special","hpt_xenoscanner_","Xeno Scanner"),
    ("special","int_repairer_","Auto Field-Maintenance Unit"),
    ("special","int_dronecontrol_decontamination_","Decontamination Limpet Controller"),
    ("special","int_dronecontrol_repair_","Repair Limpet Controller"),
    ("special","int_multidronecontrol_xeno_","Xeno Multi-Limpet Controller"),
    ("special","int_dronecontrol_research_","Research Limpet Controller"),
    ("special","int_multidronecontrol_rescue_","Rescue Multi-Limpet Controller"),
)

def mapping(value):return value if isinstance(value,dict) else {}

def classify(item):
    # Only exact known module identities, then map their supported family.
    if item not in KNOWN_ITEMS:return None
    for group,prefix,name in FAMILIES:
        if item.startswith(prefix):
            if prefix in ("hpt_atmulticannon_","hpt_atdumbfiremissile_") and item.endswith("_v2"):
                name="Enhanced "+name
            elif item=="hpt_antiunknownshutdown_tiny_v2":
                name="Thargoid Pulse Neutraliser"
            elif item=="hpt_xenoscanner_advanced_tiny":
                name="Advanced Xeno Scanner"
            return group,name
    return None

def view(snapshot,ship,status,now=None):
    """Session-bound fitted quantities, independent of target lock.

    The engineering tracker already invalidates on ambiguous ship/module
    transitions, gaps and account changes. Bind its complete current loadout
    to the current ship ID and original journal hull, not a display label.
    """
    snapshot=mapping(snapshot);ship=mapping(ship);status=mapping(status)
    inventory=mapping(snapshot.get("inventory"));raw=mapping(inventory.get("ship"))
    current=mapping(snapshot.get("shipEngineering"));hud=mapping(snapshot.get("hudObservation"))
    at=stamp(current.get("timestamp"));loaded=stamp(hud.get("loadAt"))
    now=now or datetime.now(timezone.utc)
    sid=current.get("shipId");hull=symbol(current.get("hull"))
    flags=status.get("flags")
    flags2=status.get("flags2")
    if (snapshot.get("status")!="observed" or snapshot.get("unread") is not False
            or snapshot.get("hudCompatibilityReady") is not True
            or current.get("status")!="ready" or type(sid) is not int or not 0<sid<2**53
            or raw.get("shipId")!=sid or ship.get("shipId")!=sid
            or not hull or hull!=symbol(raw.get("type"))
            or hull in ("mev_rhino","testbuggy","combat_srv","srv")
            or at is None or loaded is None or not loaded<=at<=now
            or inventory.get("inSrv") is True or status.get("onFoot") is True or status.get("inSrv") is True
            or type(flags) is int and flags&((1<<25)|(1<<26))
            or type(flags2) is int and flags2&((1<<0)|(1<<1)|(1<<2))):
        return None
    rows=current.get("rows")
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_MODULES:return None
    groups={k:{} for k in GROUPS};seen=set()
    for row in rows:
        row=mapping(row);slot=symbol(row.get("slot"));item=symbol(row.get("item"))
        if not slot or not item or slot in seen:return None
        seen.add(slot)
        classified=classify(item)
        if classified:
            category,name=classified
            groups[category][name]=groups[category].get(name,0)+1
    return {"shipId":sid,"observedAt":current["timestamp"],
        "shipName":label(ship.get("name"),label(current.get("name"),hull,80),80),
        "shipType":label(ship.get("type"),hull,80),
        "groups":{k:[{"name":name,"count":n} for name,n in sorted(v.items())] for k,v in groups.items()}}
