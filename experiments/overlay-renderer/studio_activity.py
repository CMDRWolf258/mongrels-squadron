"""Opt-in per-profile emphasis; legacy layout visibility remains authoritative."""
import json
import os
import tempfile
from pathlib import Path
from studio_layout import PROFILES, PANELS,PARITY_KEYS

def path_for(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-activity.json")

def loadout_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-target-loadout-activity.json")

def parity_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-utility-activity.json")

def defaults():
    return {p:{k:"always" for k in PANELS} for p in PROFILES}

def validate(value):
    # Sparse data lets future instruments inherit the safe default.
    if not isinstance(value,dict) or not set(value)<=set(PROFILES):
        raise ValueError("invalid activity profiles")
    clean=defaults()
    for profile,rows in value.items():
        if not isinstance(rows,dict) or not set(rows)<=set(PANELS):
            raise ValueError("invalid activity instruments")
        for key,mode in rows.items():
            if mode not in ("always","intelligent"):
                raise ValueError("invalid activity mode")
            clean[profile][key]=mode
    return clean

def load(layout):
    try:
        with path_for(layout).open("rb") as stream: raw=stream.read(8193)
    except FileNotFoundError:
        return defaults()
    if len(raw)>8192: raise ValueError("activity settings too large")
    data=json.loads(raw)
    if not isinstance(data,dict) or set(data)!={"schema","profiles"} or type(data["schema"]) is not int or data["schema"]!=1:
        raise ValueError("unsupported activity settings")
    result=validate(data["profiles"])
    try:
        with loadout_path(layout).open("rb") as stream: extra=stream.read(8193)
    except FileNotFoundError: extra=None
    if extra is not None and len(extra)>8192: raise ValueError("loadout activity too large")
    if extra is not None:
        ext=json.loads(extra)
        if not isinstance(ext,dict) or set(ext)!={"schema","profiles"} or ext["schema"]!=1:
            raise ValueError("invalid loadout activity")
        profiles=ext["profiles"]
        if not isinstance(profiles,dict) or not set(profiles)<=set(PROFILES) or any(v not in ("always","intelligent") for v in profiles.values()):
            raise ValueError("invalid loadout activity")
        for profile,mode in profiles.items(): result[profile]["targetLoadout"]=mode
    try:
        with parity_path(layout).open("rb") as stream: raw=stream.read(8193)
    except FileNotFoundError: return result
    if len(raw)>8192:raise ValueError("utility activity too large")
    ext=json.loads(raw)
    if not isinstance(ext,dict) or set(ext)!={"schema","profiles"} or ext["schema"]!=1 or not isinstance(ext["profiles"],dict) or not set(ext["profiles"])<=set(PROFILES):raise ValueError("invalid utility activity")
    for profile,rows in ext["profiles"].items():
        if not isinstance(rows,dict) or not set(rows)<=set(PARITY_KEYS) or any(v not in ("always","intelligent") for v in rows.values()):raise ValueError("invalid utility activity")
        result[profile].update(rows)
    return result

def save(layout,value):
    clean=validate(value)
    path=path_for(layout)
    path.parent.mkdir(parents=True,exist_ok=True)
    def write(target,profiles):
        fd,name=tempfile.mkstemp(prefix=".studio-activity-",suffix=".tmp",dir=path.parent)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as stream:
                json.dump({"schema":1,"profiles":profiles},stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name,target)
        finally:
            if os.path.exists(name): os.unlink(name)
    write(path,{p:{k:v for k,v in rows.items() if v=="intelligent" and k!="targetLoadout" and k not in PARITY_KEYS} for p,rows in clean.items()})
    write(loadout_path(layout),{p:rows["targetLoadout"] for p,rows in clean.items()})
    write(parity_path(layout),{p:{k:rows[k] for k in PARITY_KEYS} for p,rows in clean.items()})
    return clean
