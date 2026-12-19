"""Per-profile overlay opacity companion to the backward-compatible layout."""
import json
import os
from pathlib import Path
import tempfile
from studio_layout import PROFILES,PANELS,finite,strict

def path_for(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-opacity.json")

def bounty_opacity_path(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-bounties-opacity.json")

def defaults():
    return {profile:{key:1.0 for key in PANELS} for profile in PROFILES}

def validate(value):
    strict(value,PROFILES)
    result={}
    for profile,panels in value.items():
        if isinstance(panels,dict) and set(panels)==set(PANELS)-{"bounties"}:
            panels={**panels,"bounties":1.0}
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
    except FileNotFoundError: return result
    if len(raw)>16384: raise ValueError("bounty opacity too large")
    extra=json.loads(raw)
    strict(extra,("schema","profiles"))
    if type(extra["schema"]) is not int or extra["schema"]!=1: raise ValueError("unsupported bounty opacity")
    strict(extra["profiles"],PROFILES)
    for p,v in extra["profiles"].items():result[p]["bounties"]=finite(v,.20,1.0)
    return result

def save(layout,value):
    clean=validate(value)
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
    write(bounty_opacity_path(layout),{p:v["bounties"] for p,v in clean.items()})
    write(path,{p:{k:v for k,v in rows.items() if k!="bounties"} for p,rows in clean.items()})
    return clean
