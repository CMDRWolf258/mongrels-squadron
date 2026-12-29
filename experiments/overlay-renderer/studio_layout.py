"""Development-only layout model. No legacy settings or telemetry mutations."""
import json
import math
import os
from pathlib import Path
import tempfile

SCHEMA=1
LEGACY_PROFILES=("combat","surface","navigation","exploration")
NEW_PROFILES=("ax","onfoot")
PROFILES=LEGACY_PROFILES+NEW_PROFILES
PROFILE_TITLES={"combat":"Combat","surface":"Surface mining","navigation":"Navigation",
                "exploration":"Exploration","ax":"AX","onfoot":"On foot"}
APPEARANCES=("standard","glass","contrast")
MOTION=("system","off")
TARGET_MOTION=(*MOTION,"on")
MILESTONE_MOTION_KEYS=("own","explorationSummary")
MOTION_OVERRIDE_KEYS=("target",*MILESTONE_MOTION_KEYS)
# Stable advanced IDs, with legacy visibility mapping where one exists.
PANELS={
    "navigation":"navcourse","miningCompass":"surface","dss":"surveyor_dss",
    "own":"own","target":"target","carrier":"navcarrier",
    "logistics":"colonization","cargo":"cargo","miningSession":"miningsession",
    "mission":"mission","trade":"trade","scoutBoard":"scoutboard",
    "scoutNearby":"scoutnearby","localIntel":None,
    "factionAlerts":"alerts","orderAlerts":"orderalerts","bounties":"bounties",
    "explorationSummary":"surveyor","exobiology":"surveyor_bio",
    "bodyIntelligence":None,"discoveryAlerts":None,"discoveryLog":"surveyor_log","targetLoadout":"subsystems","miningIntel":"miningintel","notes":"notes","routeItinerary":"navsteps","surfaceNavigation":None,
}
TITLES=dict(zip(PANELS,("Route Director","Mining compasses","Exploration Target Director",
    "Own status (ship / on foot)","Target intelligence","Fleet Carrier Director","Colonization logistics",
    "Cargo hold","Mining productivity","Mission Control","Trader's Outpost",
    "Scout Board","Nearby Scout Jobs","System Intelligence","Faction Alerts","Daily Order Changes","Bounties","Exploration Summary","Exobiology","Body Intelligence","Discovery Alerts","Exploration Discovery Log","Loadout (target / AX / on foot)","Mining Intel","Notes","Route Itinerary","Surface Navigation")))

SURVEY_KEYS=("explorationSummary","exobiology")
DISCOVERY_KEYS=("bodyIntelligence","discoveryAlerts")
DISCOVERY_LOG_KEYS=("discoveryLog",)
LOADOUT_KEYS=("targetLoadout",)
PARITY_KEYS=("miningIntel","notes","routeItinerary")
SURFACE_NAV_KEYS=("surfaceNavigation",)
PRE_SURFACE_KEYS=tuple(k for k in PANELS if k not in SURFACE_NAV_KEYS)
BUILD147_KEYS=tuple(k for k in PRE_SURFACE_KEYS if k not in PARITY_KEYS)
BUILD144_KEYS=tuple(k for k in BUILD147_KEYS if k not in LOADOUT_KEYS)
BUILD100_KEYS=tuple(k for k in BUILD144_KEYS if k not in DISCOVERY_LOG_KEYS)
BUILD82_KEYS=tuple(k for k in BUILD100_KEYS if k not in DISCOVERY_KEYS)
LEGACY_KEYS=tuple(k for k in BUILD82_KEYS if k not in SURVEY_KEYS)
MAX_BYTES=65536
UNIFIED_LIMIT=10
ROLLBACK_LIMIT=6

def finite(value,lo,hi):
    if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:
        raise ValueError("invalid layout number")
    return value

def checked_text(value):
    if not isinstance(value,str) or not 1<=len(value)<=128 or any(ord(c)<32 for c in value):
        raise ValueError("invalid screen key")
    return value

def choice(value,choices):
    if value not in choices: raise ValueError("unsupported layout option")
    return value

def strict(row,keys):
    if not isinstance(row,dict) or set(row)!=set(keys):
        raise ValueError("invalid layout fields")

def default_panel():
    return {"visible":False,"screen":"primary","x":0.02,"y":0.08,
            "width":0.30,"height":0.70,"scale":1.0,
            "appearance":"standard","motion":"system"}

def panel_defaults(key):
    p=default_panel()
    if key=="discoveryAlerts":p.update(x=.25,y=.03,width=.50,height=.13)
    if key=="discoveryLog":p.update(x=.76,y=.25,width=.23,height=.42)
    if key=="targetLoadout":p.update(x=.76,y=.14,width=.23,height=.48)
    if key=="miningIntel":p.update(x=.76,y=.25,width=.23,height=.45)
    if key=="notes":p.update(x=.02,y=.57,width=.23,height=.30)
    if key=="routeItinerary":p.update(x=.76,y=.20,width=.23,height=.48)
    if key=="surfaceNavigation":p.update(x=.76,y=.61,width=.23,height=.30)
    return p

def defaults():
    # New renderer is always opt-in. No surprise windows after reset.
    return {"schema":SCHEMA,"enabled":False,
        "profiles":{p:{k:panel_defaults(k) for k in PANELS} for p in PROFILES}}

def validate(value):
    strict(value,("schema","enabled","profiles"))
    if type(value["schema"]) is not int or value["schema"]!=SCHEMA:
        raise ValueError("unsupported layout schema")
    if type(value["enabled"]) is not bool: raise ValueError("invalid enable flag")
    # All historical four-profile documents are still accepted; new profiles
    # are initially empty rather than changing any existing user selection.
    profiles=value["profiles"]
    if not isinstance(profiles,dict) or set(profiles) not in (set(LEGACY_PROFILES),set(PROFILES)):
        raise ValueError("invalid layout profiles")
    profiles={**{p:{k:panel_defaults(k) for k in PANELS} for p in NEW_PROFILES},**profiles}
    result={"schema":SCHEMA,"enabled":value["enabled"],"profiles":{}}
    for profile,panels in profiles.items():
        if isinstance(panels,dict) and set(panels) in (set(PRE_SURFACE_KEYS),set(BUILD147_KEYS),set(BUILD144_KEYS),set(BUILD100_KEYS),set(BUILD82_KEYS),set(LEGACY_KEYS),set(LEGACY_KEYS)-{"bounties"}):
            panels={**panels,**{k:panel_defaults(k) for k in PANELS if k not in panels}}
        strict(panels,PANELS)
        cleaned={}
        for key,p in panels.items():
            strict(p,default_panel())
            if type(p["visible"]) is not bool: raise ValueError("invalid visibility")
            cleaned[key]={"visible":p["visible"],"screen":checked_text(p["screen"]),
                "x":finite(p["x"],0,1),"y":finite(p["y"],0,1),
                "width":finite(p["width"],.10,1),"height":finite(p["height"],.10,1),
                "scale":finite(p["scale"],.75,1.5),
                "appearance":choice(p["appearance"],APPEARANCES),
                "motion":choice(p["motion"],TARGET_MOTION if key in MOTION_OVERRIDE_KEYS else MOTION)}
        result["profiles"][profile]=cleaned
    return result

def visible_keys(layout,profile):
    choice(profile,PROFILES)
    keys=tuple(key for key in PANELS if layout["profiles"][profile][key]["visible"])
    if len(keys)>UNIFIED_LIMIT:
        raise ValueError(f"{PROFILE_TITLES[profile]} has {len(keys)} visible instruments; maximum is {UNIFIED_LIMIT}")
    return keys

def validate_runtime_profiles(layout):
    # Old over-budget files remain structurally loadable for repair, but
    # neither the editor nor the save API may persist another invalid layout.
    for profile in PROFILES:
        visible_keys(layout,profile)
    return layout

def replace_panel(layout,profile,panel,changes):
    """Copy and validate, leaving the original layout untouched on failure."""
    out=validate(layout)
    choice(profile,PROFILES)
    choice(panel,PANELS)
    if not isinstance(changes,dict) or not set(changes)<=set(default_panel()):
        raise ValueError("invalid layout changes")
    out["profiles"][profile][panel].update(changes)
    return validate(out)

def rectangle(panel,screens,primary,minimum=(300,240)):
    """Resolve normalized logical coordinates to an available screen rectangle.
    Missing monitor falls back to the primary screen, with explicit indication.
    Never place a window partly outside the current available desktop.
    """
    if primary not in screens: raise ValueError("missing primary screen")
    key=panel["screen"]
    fallback=key!="primary" and key not in screens
    selected=primary if key=="primary" or fallback else key
    sx,sy,sw,sh=screens[selected]
    if any(type(v) is not int for v in (sx,sy,sw,sh)) or sw<=0 or sh<=0:
        raise ValueError("invalid screen geometry")
    w=min(sw,max(minimum[0],round(sw*panel["width"])))
    h=min(sh,max(minimum[1],round(sh*panel["height"])))
    x=sx+min(max(0,round(sw*panel["x"])),sw-w)
    y=sy+min(max(0,round(sh*panel["y"])),sh-h)
    return {"screen":selected,"fallback":fallback,"rect":(x,y,w,h)}

def bounty_layout_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-bounties.json")

def target_motion_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-target-motion.json")

def milestone_motion_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-milestone-motion.json")

def milestone_flags(profiles):
    return {p:{k:rows[k]["motion"]=="on" for k in MILESTONE_MOTION_KEYS} for p,rows in profiles.items()}

def compatible_motion(profiles):
    return {p:{k:({**v,"motion":"system"} if k in MILESTONE_MOTION_KEYS and v["motion"]=="on" else v)
               for k,v in rows.items()} for p,rows in profiles.items()}

def apply_milestone_flags(profiles,flags):
    strict(flags,PROFILES)
    for profile,rows in flags.items():
        strict(rows,MILESTONE_MOTION_KEYS)
        for key,enabled in rows.items():
            if type(enabled) is not bool:raise ValueError("invalid milestone motion setting")
            if enabled and profiles[profile][key]["motion"]=="system":
                profiles[profile][key]["motion"]="on"

def extra_visibility_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-extra-visibility.json")

def survey_layout_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-survey.json")

def discovery_layout_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-discovery.json")

def discovery_log_layout_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-discovery-log.json")

def loadout_layout_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-target-loadout.json")

def parity_layout_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-utility-instruments.json")

def surface_navigation_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-surface-navigation.json")

def new_profiles_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-additional-profiles.json")

def read_additional(path,limit):
    try:
        with Path(path).open("rb") as stream: raw=stream.read(limit+1)
    except FileNotFoundError:
        return None
    if len(raw)>limit:raise ValueError("additional profile settings too large")
    data=json.loads(raw)
    strict(data,("schema","profiles"))
    if type(data["schema"]) is not int or data["schema"]!=1:
        raise ValueError("unsupported additional profile settings")
    strict(data["profiles"],NEW_PROFILES)
    return data["profiles"]

def load(path):
    """Missing file is a clean start; corrupt/future settings are not overwritten."""
    path=Path(path)
    try:
        with path.open("rb") as stream: raw=stream.read(MAX_BYTES+1)
    except FileNotFoundError: return defaults()
    if len(raw)>MAX_BYTES: raise ValueError("layout too large")
    result=validate(json.loads(raw.decode("utf-8")))
    try:
        with bounty_layout_path(path).open("rb") as stream: extension=stream.read(MAX_BYTES+1)
    except FileNotFoundError: extension=None
    if extension is not None:
        if len(extension)>MAX_BYTES: raise ValueError("bounties layout too large")
        ext=json.loads(extension)
        strict(ext,("schema","profiles"))
        if type(ext["schema"]) is not int or ext["schema"]!=1: raise ValueError("unsupported bounties layout")
        strict(ext["profiles"],LEGACY_PROFILES)
        for profile,panel in ext["profiles"].items():
            result["profiles"][profile]["bounties"]=panel
    # Keep the old layout readable on rollback. The new explicit opt-in
    # never overrides a later explicit Reduced motion setting in the base.
    try:
        with target_motion_path(path).open("rb") as stream: extra=stream.read(4097)
    except FileNotFoundError: extra=None
    if extra is not None:
        if len(extra)>4096: raise ValueError("target motion settings too large")
        extra=json.loads(extra)
        strict(extra,("schema","profiles"))
        if type(extra["schema"]) is not int or extra["schema"]!=1:
            raise ValueError("unsupported target motion settings")
        strict(extra["profiles"],LEGACY_PROFILES)
        for profile,enabled in extra["profiles"].items():
            if type(enabled) is not bool: raise ValueError("invalid target motion setting")
            if enabled and result["profiles"][profile]["target"]["motion"]=="system":
                result["profiles"][profile]["target"]["motion"]="on"
    # Older installers retain their original six-window budget. Keep their
    # readable base selection and restore up to four additional enabled
    # instruments on current builds. If an older editor changes the base
    # selection, do not resurrect a stale extra selection on re-upgrade.
    try:
        with extra_visibility_path(path).open("rb") as stream: visibility=stream.read(4097)
    except FileNotFoundError: visibility=None
    if visibility is not None:
        if len(visibility)>4096: raise ValueError("extra visibility settings too large")
        ext=json.loads(visibility)
        strict(ext,("schema","profiles"))
        if type(ext["schema"]) is not int or ext["schema"]!=1:
            raise ValueError("unsupported extra visibility settings")
        strict(ext["profiles"],LEGACY_PROFILES)
        for profile,row in ext["profiles"].items():
            strict(row,("base","extra"))
            base,extra=row["base"],row["extra"]
            if (not isinstance(base,list) or not isinstance(extra,list)
                    or len(base)>ROLLBACK_LIMIT or len(extra)>UNIFIED_LIMIT-ROLLBACK_LIMIT
                    or any(type(k) is not str or k not in LEGACY_KEYS for k in base+extra)
                    or len(set(base+extra))!=len(base+extra)
                    or extra and len(base)!=ROLLBACK_LIMIT):
                raise ValueError("invalid extra visibility settings")
            panels=result["profiles"][profile]
            if set(base)=={k for k,p in panels.items() if p["visible"]}:
                for key in extra: panels[key]["visible"]=True
    # Preserve the exact Build 80 settings format. New instruments are
    # opt-in, and an older editor's changed selection wins on re-upgrade.
    for extension_path,base_keys,extension_keys in ((survey_layout_path(path),LEGACY_KEYS,SURVEY_KEYS),
            (discovery_layout_path(path),BUILD82_KEYS,DISCOVERY_KEYS),
            (discovery_log_layout_path(path),BUILD100_KEYS,DISCOVERY_LOG_KEYS),
            (loadout_layout_path(path),BUILD144_KEYS,LOADOUT_KEYS),
            (parity_layout_path(path),BUILD147_KEYS,PARITY_KEYS)):
        try:
            with extension_path.open("rb") as stream: raw=stream.read(MAX_BYTES+1)
        except FileNotFoundError: raw=None
        if raw is not None:
            if len(raw)>MAX_BYTES: raise ValueError("instrument layout too large")
            ext=json.loads(raw)
            strict(ext,("schema","profiles"))
            if type(ext["schema"]) is not int or ext["schema"]!=1: raise ValueError("unsupported instrument layout")
            strict(ext["profiles"],LEGACY_PROFILES)
            for profile,row in ext["profiles"].items():
                strict(row,("base","panels"))
                base=row["base"]
                if (not isinstance(base,list) or len(base)>UNIFIED_LIMIT
                        or any(type(k) is not str or k not in base_keys for k in base)
                        or len(set(base))!=len(base)):
                    raise ValueError("invalid instrument layout selection")
                strict(row["panels"],extension_keys)
                panels=result["profiles"][profile]
                matches=set(base)=={k for k in base_keys if panels[k]["visible"]}
                for key,panel in row["panels"].items():
                    strict(panel,default_panel())
                    if type(panel["visible"]) is not bool: raise ValueError("invalid instrument visibility")
                    panels[key]={**panel,"visible":panel["visible"] and matches}
    new=read_additional(new_profiles_path(path),MAX_BYTES)
    if new is not None:result["profiles"].update(new)
    # Keep a separate all-profile companion. The immediately preceding
    # build sees its exact old additional-profile keys on rollback.
    result=validate(result)
    try:
        with surface_navigation_path(path).open("rb") as stream: surface=stream.read(MAX_BYTES+1)
    except FileNotFoundError: surface=None
    if surface is not None:
        if len(surface)>MAX_BYTES:raise ValueError("surface navigation layout too large")
        extra=json.loads(surface)
        strict(extra,("schema","profiles"))
        if type(extra["schema"]) is not int or extra["schema"]!=1:raise ValueError("unsupported surface navigation layout")
        strict(extra["profiles"],PROFILES)
        for profile,row in extra["profiles"].items():
            strict(row,("base","panel"))
            base=row["base"]
            if (not isinstance(base,list) or len(base)>UNIFIED_LIMIT
                    or any(type(k) is not str or k not in PRE_SURFACE_KEYS for k in base)
                    or len(set(base))!=len(base)):
                raise ValueError("invalid surface navigation layout selection")
            panel=row["panel"];strict(panel,default_panel())
            if type(panel["visible"]) is not bool:raise ValueError("invalid surface navigation visibility")
            rows=result["profiles"][profile]
            matches=set(base)=={k for k in PRE_SURFACE_KEYS if rows[k]["visible"]}
            rows["surfaceNavigation"]={**panel,"visible":panel["visible"] and matches}
    # Explicit per-instrument overrides stay in an independent file, so every
    # older build still reads only the original system/off layout values.
    try:
        with milestone_motion_path(path).open("rb") as stream: raw_motion=stream.read(4097)
    except FileNotFoundError: raw_motion=None
    if raw_motion is not None:
        if len(raw_motion)>4096:raise ValueError("milestone motion settings too large")
        extension=json.loads(raw_motion)
        strict(extension,("schema","profiles"))
        if type(extension["schema"]) is not int or extension["schema"]!=1:
            raise ValueError("unsupported milestone motion settings")
        apply_milestone_flags(result["profiles"],extension["profiles"])
    return validate(result)

def save(path,layout):
    """Atomic replacement in a caller-selected separate development directory."""
    path=Path(path)
    clean=validate_runtime_profiles(validate(layout))
    # Keep the shared base selection runnable by previous six-window builds;
    # the complete ten-window layout is reconstructed by the current reader.
    milestone_motion=(json.dumps({"schema":1,"profiles":milestone_flags(clean["profiles"])},allow_nan=False)+"\n").encode("utf-8")
    compatible=compatible_motion(clean["profiles"])
    old_profiles={p:compatible[p] for p in LEGACY_PROFILES}
    rollback_profiles={}
    visibility={}
    for p,rows in old_profiles.items():
        active=[k for k in LEGACY_KEYS if rows[k]["visible"]]
        baseline,extra=active[:ROLLBACK_LIMIT],active[ROLLBACK_LIMIT:]
        visibility[p]={"base":baseline,"extra":extra}
        rollback_profiles[p]={k:{**v,"visible":k in baseline} for k,v in rows.items()}
    legacy={**clean,"profiles":{p:{k:({**v,"motion":"system"} if k=="target" and v["motion"]=="on" else v)
                                  for k,v in rows.items() if k in LEGACY_KEYS and k!="bounties"} for p,rows in rollback_profiles.items()}}
    target_motion=(json.dumps({"schema":1,"profiles":{p:rows["target"]["motion"]=="on"
                       for p,rows in old_profiles.items()}},allow_nan=False)+"\n").encode("utf-8")
    raw=(json.dumps(legacy,indent=2,ensure_ascii=True,allow_nan=False)+"\n").encode("utf-8")
    extension=(json.dumps({"schema":1,"profiles":{p:rows["bounties"] for p,rows in rollback_profiles.items()}},allow_nan=False)+"\n").encode("utf-8")
    survey_extension=(json.dumps({"schema":1,"profiles":{p:{"base":[k for k in LEGACY_KEYS if rows[k]["visible"]],"panels":{k:rows[k] for k in SURVEY_KEYS}} for p,rows in old_profiles.items()}},allow_nan=False)+"\n").encode("utf-8")
    discovery_extension=(json.dumps({"schema":1,"profiles":{p:{"base":[k for k in BUILD82_KEYS if rows[k]["visible"]],"panels":{k:rows[k] for k in DISCOVERY_KEYS}} for p,rows in old_profiles.items()}},allow_nan=False)+"\n").encode("utf-8")
    log_extension=(json.dumps({"schema":1,"profiles":{p:{"base":[k for k in BUILD100_KEYS if rows[k]["visible"]],"panels":{k:rows[k] for k in DISCOVERY_LOG_KEYS}} for p,rows in old_profiles.items()}},allow_nan=False)+"\n").encode("utf-8")
    loadout_extension=(json.dumps({"schema":1,"profiles":{p:{"base":[k for k in BUILD144_KEYS if rows[k]["visible"]],"panels":{k:rows[k] for k in LOADOUT_KEYS}} for p,rows in old_profiles.items()}},allow_nan=False)+"\n").encode("utf-8")
    parity_extension=(json.dumps({"schema":1,"profiles":{p:{"base":[k for k in BUILD147_KEYS if rows[k]["visible"]],"panels":{k:rows[k] for k in PARITY_KEYS}} for p,rows in old_profiles.items()}},allow_nan=False)+"\n").encode("utf-8")
    extra_visibility=(json.dumps({"schema":1,"profiles":visibility},allow_nan=False)+"\n").encode("utf-8")
    if len(raw)>MAX_BYTES: raise ValueError("layout too large")
    path.parent.mkdir(parents=True,exist_ok=True)
    # Atomically write each independent settings file; an interrupted save
    # cannot make the legacy layout structurally unreadable.
    def write(target,data):
        fd,name=tempfile.mkstemp(prefix=".overlay-studio-",suffix=".tmp",dir=path.parent)
        try:
            with os.fdopen(fd,"wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name,target)
        finally:
            if os.path.exists(name): os.unlink(name)
    write(bounty_layout_path(path),extension)
    write(target_motion_path(path),target_motion)
    write(milestone_motion_path(path),milestone_motion)
    write(extra_visibility_path(path),extra_visibility)
    write(path,raw)
    write(survey_layout_path(path),survey_extension)
    write(discovery_layout_path(path),discovery_extension)
    write(discovery_log_layout_path(path),log_extension)
    write(loadout_layout_path(path),loadout_extension)
    write(parity_layout_path(path),parity_extension)
    write(new_profiles_path(path),(json.dumps({"schema":1,"profiles":{p:{k:compatible[p][k] for k in PRE_SURFACE_KEYS} for p in NEW_PROFILES}},
          ensure_ascii=True,allow_nan=False)+"\n").encode("utf-8"))
    # Write the new companion last, so a partial save still leaves a valid
    # old layout; a changed prior-build base selection suppresses visibility.
    write(surface_navigation_path(path),(json.dumps({"schema":1,"profiles":{
        p:{"base":[k for k in PRE_SURFACE_KEYS if clean["profiles"][p][k]["visible"]],
           "panel":clean["profiles"][p]["surfaceNavigation"]} for p in PROFILES}},
        ensure_ascii=True,allow_nan=False)+"\n").encode("utf-8"))
    return clean
