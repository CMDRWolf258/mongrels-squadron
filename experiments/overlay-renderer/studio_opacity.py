"""Per-profile overlay opacity companion to the backward-compatible layout."""
import json
import os
from pathlib import Path
import tempfile
from studio_layout import PROFILES,LEGACY_PROFILES,NEW_PROFILES,read_additional,PANELS,LEGACY_KEYS,SURVEY_KEYS,DISCOVERY_KEYS,DISCOVERY_LOG_KEYS,BUILD100_KEYS,BUILD82_KEYS,BUILD144_KEYS,LOADOUT_KEYS,BUILD147_KEYS,PARITY_KEYS,PRE_SURFACE_KEYS,finite,strict

def path_for(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-opacity.json")

def bounty_opacity_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-bounties-opacity.json")

def survey_opacity_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-survey-opacity.json")

def discovery_opacity_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-discovery-opacity.json")

def discovery_log_opacity_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-discovery-log-opacity.json")

def loadout_opacity_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-target-loadout-opacity.json")

def parity_opacity_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-utility-opacity.json")

def surface_opacity_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-surface-navigation-opacity.json")

def additional_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-additional-opacity.json")

def defaults():
    return {profile:{key:1.0 for key in PANELS} for profile in PROFILES}

def validate(value):
    if not isinstance(value,dict) or set(value) not in (set(LEGACY_PROFILES),set(PROFILES)):
        raise ValueError("invalid opacity profiles")
    value={**defaults(),**value}
    result={}
    for profile,panels in value.items():
        if isinstance(panels,dict) and set(panels) in (set(PRE_SURFACE_KEYS),set(BUILD147_KEYS),set(BUILD144_KEYS),set(BUILD100_KEYS),set(BUILD82_KEYS),set(LEGACY_KEYS),set(LEGACY_KEYS)-{"bounties"}):
            panels={**panels,**{k:1.0 for k in PANELS if k not in panels}}
        strict(panels,PANELS)
        result[profile]={key:finite(opacity,.20,1.0) for key,opacity in panels.items()}
    return result

def load(layout):
    try:
        with path_for(layout).open("rb") as stream: raw=stream.read(16385)
    except FileNotFoundError:
        return defaults()
    if len(raw)>16384: raise ValueError("opacity settings too large")
    data=json.loads(raw)
    strict(data,("schema","profiles"))
    if type(data["schema"]) is not int or data["schema"]!=1:
        raise ValueError("unsupported opacity settings")
    result=validate(data["profiles"])
    try:
        with bounty_opacity_path(layout).open("rb") as stream: raw=stream.read(16385)
    except FileNotFoundError: raw=None
    if raw is not None:
        if len(raw)>16384: raise ValueError("bounty opacity too large")
        extra=json.loads(raw)
        strict(extra,("schema","profiles"))
        if type(extra["schema"]) is not int or extra["schema"]!=1: raise ValueError("unsupported bounty opacity")
        strict(extra["profiles"],LEGACY_PROFILES)
        for p,v in extra["profiles"].items():result[p]["bounties"]=finite(v,.20,1.0)
    for extension_path,keys in ((survey_opacity_path(layout),SURVEY_KEYS),(discovery_opacity_path(layout),DISCOVERY_KEYS),(discovery_log_opacity_path(layout),DISCOVERY_LOG_KEYS),(loadout_opacity_path(layout),LOADOUT_KEYS),(parity_opacity_path(layout),PARITY_KEYS)):
        try:
            with extension_path.open("rb") as stream: raw=stream.read(16385)
        except FileNotFoundError: raw=None
        if raw is not None:
            if len(raw)>16384: raise ValueError("survey opacity too large")
            ext=json.loads(raw)
            strict(ext,("schema","profiles"))
            if type(ext["schema"]) is not int or ext["schema"]!=1: raise ValueError("unsupported survey opacity")
            strict(ext["profiles"],LEGACY_PROFILES)
            for profile,rows in ext["profiles"].items():
                strict(rows,keys)
                result[profile].update({k:finite(v,.20,1.0) for k,v in rows.items()})
    new=read_additional(additional_path(layout),16384)
    if new is not None:result.update(new)
    result=validate(result)
    try:
        with surface_opacity_path(layout).open("rb") as stream:surface=stream.read(16385)
    except FileNotFoundError:surface=None
    if surface is not None:
        if len(surface)>16384:raise ValueError("surface navigation opacity too large")
        extra=json.loads(surface)
        strict(extra,("schema","profiles"));strict(extra["profiles"],PROFILES)
        if type(extra["schema"]) is not int or extra["schema"]!=1:raise ValueError("unsupported surface navigation opacity")
        for p,v in extra["profiles"].items():result[p]["surfaceNavigation"]=finite(v,.20,1.0)
    return validate(result)

def save(layout,value):
    clean=validate(value)
    old={p:clean[p] for p in LEGACY_PROFILES}
    path=path_for(layout)
    path.parent.mkdir(parents=True,exist_ok=True)
    def write(target,profiles):
        fd,name=tempfile.mkstemp(prefix=".studio-opacity-",suffix=".tmp",dir=path.parent)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as stream:
                json.dump({"schema":1,"profiles":profiles},stream,allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name,target)
        finally:
            if os.path.exists(name): os.unlink(name)
    write(bounty_opacity_path(layout),{p:v["bounties"] for p,v in old.items()})
    write(path,{p:{k:v for k,v in rows.items() if k in LEGACY_KEYS and k!="bounties"} for p,rows in old.items()})
    write(survey_opacity_path(layout),{p:{k:rows[k] for k in SURVEY_KEYS} for p,rows in old.items()})
    write(discovery_opacity_path(layout),{p:{k:rows[k] for k in DISCOVERY_KEYS} for p,rows in old.items()})
    write(discovery_log_opacity_path(layout),{p:{k:rows[k] for k in DISCOVERY_LOG_KEYS} for p,rows in old.items()})
    write(loadout_opacity_path(layout),{p:{k:rows[k] for k in LOADOUT_KEYS} for p,rows in old.items()})
    write(parity_opacity_path(layout),{p:{k:rows[k] for k in PARITY_KEYS} for p,rows in old.items()})
    write(additional_path(layout),{p:{k:clean[p][k] for k in PRE_SURFACE_KEYS} for p in NEW_PROFILES})
    write(surface_opacity_path(layout),{p:clean[p]["surfaceNavigation"] for p in PROFILES})
    return clean
