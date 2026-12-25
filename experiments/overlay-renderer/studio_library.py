"""Validated, portable Advanced overlay layout sets; no game or auth data."""
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from uuid import uuid4

import studio_layout as layout
import studio_opacity as opacity
import studio_activity as activity

MAX_BYTES=128*1024
HISTORY_LIMIT=12
HISTORY_PATTERN=re.compile(r"auto-\d{8}T\d{12}Z-[a-f0-9]{8}\.json")
NAME_PATTERN=re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,47}")
RESERVED={"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}

def bundle(settings,op,act):
    return {"schema":1,"layout":layout.validate(settings),"opacity":opacity.validate(op),"activity":activity.validate(act)}

def validate(value):
    layout.strict(value,("schema","layout","opacity","activity"))
    if type(value["schema"]) is not int or value["schema"]!=1:
        raise ValueError("unsupported layout set")
    return bundle(value["layout"],value["opacity"],value["activity"])

def current(path):
    return bundle(layout.load(path),opacity.load(path),activity.load(path))

def revision(value):
    return hashlib.sha256(json.dumps(validate(value),sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")).hexdigest()

def read(path):
    with Path(path).open("rb") as f: raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("layout set too large")
    return validate(json.loads(raw))

def write(path,value,*,allow_over_budget=False):
    clean=validate(value)
    if not allow_over_budget:layout.validate_runtime_profiles(clean["layout"])
    raw=(json.dumps(clean,indent=2,ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
    if len(raw)>MAX_BYTES:raise ValueError("layout set too large")
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,temporary=tempfile.mkstemp(prefix=".mongrel-layout-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)
    return clean

def library_dir(path):
    return Path(path).with_name(Path(path).stem+"-layout-library")

def named_path(path,name):
    if not isinstance(name,str):raise ValueError("invalid layout name")
    name=name.strip()
    if not NAME_PATTERN.fullmatch(name) or name.upper() in RESERVED:
        raise ValueError("Name must be 1–48 letters, numbers, spaces, hyphens or underscores.")
    return library_dir(path)/"named"/(name+".json")

def named_sets(path):
    folder=library_dir(path)/"named"
    return sorted((p for p in folder.glob("*.json") if p.is_file() and NAME_PATTERN.fullmatch(p.stem)
                   and p.stem.upper() not in RESERVED),key=lambda p:p.stem.casefold())

def history(path):
    folder=library_dir(path)/"history"
    return sorted((p for p in folder.glob("auto-*.json") if p.is_file() and HISTORY_PATTERN.fullmatch(p.name)),reverse=True)

def backup(path,previous):
    # Capture the complete pre-change state in a single atomically replaced
    # file BEFORE modifying any rollback-compatible live companion.
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target=library_dir(path)/"history"/f"auto-{stamp}-{uuid4().hex[:8]}.json"
    write(target,previous,allow_over_budget=True)
    for old in history(path)[HISTORY_LIMIT:]:
        try:old.unlink()
        except OSError:pass
    return target

def copy_profile(value,source,destination):
    clean=validate(value)
    layout.choice(source,layout.PROFILES);layout.choice(destination,layout.PROFILES)
    if source==destination:raise ValueError("choose a different destination profile")
    clean["layout"]["profiles"][destination]=deepcopy(clean["layout"]["profiles"][source])
    for field in ("opacity","activity"):clean[field][destination]=deepcopy(clean[field][source])
    layout.validate_runtime_profiles(clean["layout"])
    return clean

# Deliberate opt-in starting layouts. Never select a preset automatically:
# unusual cockpits/monitors and user-arranged overlays must stay untouched.
WIDE_STARTERS={
    "combat":("target","targetLoadout","bounties","own","cargo","logistics"),
    "surface":("miningCompass","miningIntel","miningSession","own","cargo","notes"),
    "navigation":("navigation","routeItinerary","scoutNearby","own","carrier","cargo"),
    "exploration":("explorationSummary","bodyIntelligence","exobiology","dss","discoveryLog","own"),
}
COMPACT_STARTERS={
    "combat":("target","targetLoadout","own","bounties"),
    "surface":("miningCompass","miningIntel","miningSession","cargo"),
    "navigation":("navigation","routeItinerary","own","carrier"),
    "exploration":("explorationSummary","exobiology","dss","bodyIntelligence"),
}

def starter_profile(value,profile,mode):
    clean=validate(value)
    layout.choice(profile,layout.PROFILES);layout.choice(mode,("wide","compact"))
    keys=(WIDE_STARTERS if mode=="wide" else COMPACT_STARTERS)[profile]
    rows=clean["layout"]["profiles"][profile]
    for p in rows.values():p["visible"]=False
    columns=3 if mode=="wide" else 2
    width=.19 if mode=="wide" else .24
    height=.30 if mode=="wide" else .45
    for i,key in enumerate(keys):
        rows[key].update(visible=True,screen="primary",x=.01 if i<columns else 1-width-.01,
            y=.04+(i%columns)*(height+.015),width=width,height=height,scale=1.0 if mode=="wide" else .9)
    if profile=="exploration":
        rows["discoveryAlerts"].update(visible=True,screen="primary",x=.28,y=.02,width=.44,height=.13,
            scale=1.0 if mode=="wide" else .9)
    # Preserve other profiles plus existing appearance/motion/opacity/activity.
    layout.validate_runtime_profiles(clean["layout"])
    return clean
