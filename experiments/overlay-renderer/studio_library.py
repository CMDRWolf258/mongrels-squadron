"""Validated, portable Advanced overlay layout sets; no game or auth data."""
from copy import deepcopy
from datetime import datetime,timezone
from functools import lru_cache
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

def transaction_path(path):
    path=Path(path)
    return path.with_name(path.stem+"-layout-transaction.json")


def companion_paths(path):
    path=Path(path)
    return (path,layout.bounty_layout_path(path),layout.target_motion_path(path),
        layout.extra_visibility_path(path),layout.survey_layout_path(path),
        layout.discovery_layout_path(path),layout.discovery_log_layout_path(path),
        layout.loadout_layout_path(path),layout.parity_layout_path(path),
        opacity.path_for(path),opacity.bounty_opacity_path(path),opacity.survey_opacity_path(path),
        opacity.discovery_opacity_path(path),opacity.discovery_log_opacity_path(path),
        opacity.loadout_opacity_path(path),opacity.parity_opacity_path(path),
        activity.path_for(path),activity.loadout_path(path),activity.parity_path(path))


def _transaction_bytes(path):
    try:
        with transaction_path(path).open("rb") as f: raw=f.read(MAX_BYTES+16385)
    except FileNotFoundError:
        return None
    if len(raw)>MAX_BYTES+16384:raise ValueError("layout recovery record too large")
    return raw


@lru_cache(maxsize=4)
def _decode_transaction(path,raw):
    if raw is None:return None
    value=json.loads(raw)
    layout.strict(value,("schema","id","pending","bundle","present"))
    if (type(value["schema"]) is not int or value["schema"]!=1
            or not isinstance(value["id"],str) or not re.fullmatch(r"[a-f0-9]{32}",value["id"])
            or type(value["pending"]) is not bool
            or not isinstance(value["present"],list)
            or any(not isinstance(name,str) or name not in {p.name for p in companion_paths(path)}
                   for name in value["present"])
            or len(set(value["present"]))!=len(value["present"])
            or Path(path).name not in value["present"]):
        raise ValueError("invalid layout recovery record")
    return {**value,"bundle":validate(value["bundle"])}


def transaction(path):
    return deepcopy(_decode_transaction(Path(path),_transaction_bytes(path)))


def current_with_status(path):
    # The persisted generation remains present after commit, so a complete
    # save racing a read cannot look like "no transaction" at both ends.
    # Readers keep using the last complete bundle while files are staged.
    path=Path(path)
    for _ in range(3):
        raw=_transaction_bytes(path)
        record=_decode_transaction(path,raw)
        if record and record["pending"]:return deepcopy(record["bundle"]),True
        try:
            paths=companion_paths(path)
            if record and any(not p.is_file() for p in paths if p.name in record["present"]):
                raise ValueError("A saved layout companion is missing; open Studio to recover")
            if not path.is_file() and (any(p.exists() for p in paths[1:]) or history(path)):
                raise ValueError("Saved base layout is missing; existing settings retained")
            # Each component reader already validates its complete result.
            value={"schema":1,"layout":layout.load(path),"opacity":opacity.load(path),"activity":activity.load(path)}
        except (OSError,ValueError,TypeError,KeyError,RecursionError):
            if _transaction_bytes(path)!=raw:continue
            raise
        if _transaction_bytes(path)==raw:return value,False
    raise ValueError("Layout changed during read; try again")


def current(path):
    return current_with_status(path)[0]


def _latest_history(path):
    for candidate in history(path):
        try:return read(candidate)
        except (OSError,ValueError,TypeError,RecursionError):continue
    return None


def recovery_bundle(path):
    """Validated local snapshot, only when the current settings need repair."""
    try:
        record=transaction(path)
        if record and record["pending"]:return record["bundle"]
        try:
            current(path)
            return None
        except (OSError,ValueError,TypeError,KeyError,RecursionError):
            if record is not None:return record["bundle"]
            raise
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        previous=_latest_history(path)
        if previous is not None:return previous
        raise


def requires_recovery(path):
    return recovery_bundle(path) is not None


def _atomic_bytes(path,raw):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,temporary=tempfile.mkstemp(prefix=".mongrel-layout-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)


def _write_transaction(path,value,*,pending):
    value=validate(value)
    present=[p.name for p in companion_paths(path) if p.is_file()]
    if Path(path).name not in present:present.insert(0,Path(path).name)
    raw=(json.dumps({"schema":1,"id":uuid4().hex,"pending":pending,"bundle":value,"present":present},
                  ensure_ascii=True,allow_nan=False,separators=(",",":"))+"\n").encode("ascii")
    if len(raw)>MAX_BYTES+16384:raise ValueError("layout recovery record too large")
    _atomic_bytes(transaction_path(path),raw)


def protect_existing(path):
    # First launch of a pre-transaction installation: record a verified
    # current snapshot without rewriting any rollback-compatible companion.
    path=Path(path)
    if transaction(path) is not None or not path.is_file():return
    value=current(path)
    if transaction(path) is None:_write_transaction(path,value,pending=False)


def _save_companions(path,value):
    layout.save(path,value["layout"])
    opacity.save(path,value["opacity"])
    activity.save(path,value["activity"])
    # Check the legacy-compatible representation actually written to disk.
    if bundle(layout.load(path),opacity.load(path),activity.load(path))!=value:
        raise ValueError("Saved layout verification failed")


def commit(path,before,after):
    """One logical Studio/controller change; legacy readers keep their format."""
    before,after=validate(before),validate(after)
    layout.validate_runtime_profiles(after["layout"])
    record=transaction(path)
    if record and record["pending"]:raise ValueError("Interrupted layout save; open Studio to recover first")
    if current(path)!=before:raise ValueError("Saved layout changed; refresh and try again")
    if before==after:return before
    backup(path,before)
    _write_transaction(path,before,pending=True)
    # A failed write intentionally leaves the durable pre-change bundle
    # available to current readers and recovery. Do not claim partial success.
    _save_companions(path,after)
    _write_transaction(path,after,pending=False)
    return after


def recover(path):
    """Explicit local Studio action, not a controller or renderer side effect."""
    value=recovery_bundle(path)
    if value is None:raise ValueError("No validated layout recovery record")
    layout.validate_runtime_profiles(value["layout"])
    # Preserve every existing companion byte before any replacement. Even
    # old-build edits and malformed files remain available for inspection.
    folder=library_dir(path)/"retained"/("recovery-"+uuid4().hex)
    retained={}
    for target in (*companion_paths(path),transaction_path(path)):
        try:raw=target.read_bytes()
        except FileNotFoundError:raw=None
        retained[target]=raw
        if raw is not None:_atomic_bytes(folder/target.name,raw)
    for target,raw in retained.items():
        try:observed=target.read_bytes()
        except FileNotFoundError:observed=None
        if observed!=raw:raise ValueError("Layout changed before recovery")
    if recovery_bundle(path)!=value:raise ValueError("Layout changed before recovery")
    _write_transaction(path,value,pending=True)
    _save_companions(path,value)
    _write_transaction(path,value,pending=False)
    return value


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
    _atomic_bytes(path,raw)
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
