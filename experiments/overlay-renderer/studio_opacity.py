"""Per-profile overlay opacity companion to the backward-compatible layout."""
import json
import os
from pathlib import Path
import tempfile
from studio_layout import PROFILES,PANELS,finite,strict

def path_for(layout):
    path=Path(layout)
    return path.with_name(path.stem+"-opacity.json")

def defaults():
    return {profile:{key:1.0 for key in PANELS} for profile in PROFILES}

def validate(value):
    strict(value,PROFILES)
    result={}
    for profile,panels in value.items():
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
    return validate(data["profiles"])

def save(layout,value):
    clean=validate(value)
    path=path_for(layout)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=".studio-opacity-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump({"schema":1,"profiles":clean},stream,allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)
    return clean
