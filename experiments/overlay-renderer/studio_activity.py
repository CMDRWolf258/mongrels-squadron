"""Opt-in per-profile emphasis; legacy layout visibility remains authoritative."""
import json
import os
import tempfile
from pathlib import Path
from studio_layout import PROFILES, PANELS

def path_for(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-activity.json")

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
    return validate(data["profiles"])

def save(layout,value):
    clean=validate(value)
    path=path_for(layout)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=".studio-activity-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump({"schema":1,"profiles":{p:{k:v for k,v in rows.items() if v=="intelligent"} for p,rows in clean.items()}},stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)
    return clean
