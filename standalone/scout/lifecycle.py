"""Separate local settings and OS-owned desktop lock for development Scout."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

MAX_SETTINGS = 16 * 1024


def settings_root() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return base / "MongrelScoutStandaloneDev"


def _read_preferences(root: Path) -> tuple[dict, str]:
    """Read only known schema; preserve incompatible settings."""
    try:
        with (root / "settings.json").open("rb") as stream:
            raw = stream.read(MAX_SETTINGS + 1)
        if len(raw) > MAX_SETTINGS:
            return {}, "invalid"
        value = json.loads(raw)
        if not isinstance(value, dict) or type(value.get("schema")) is not int:
            return {}, "invalid"
        if value["schema"] != 1:
            return {}, "unsupported"
        folder = value.get("journalDirectory")
        if folder is not None and (not isinstance(folder, str) or not folder or "\0" in folder
                                   or len(folder) > 4096 or not Path(folder).is_absolute()):
            return {}, "invalid"
        for key in ("closeToTray", "launchMinimized", "localIntelligence"):
            if key in value and type(value[key]) is not bool:
                return {}, "invalid"
        if "integrationRestore" in value and not valid_integration_restore(value["integrationRestore"]):
            return {}, "invalid"
        if "surveyorStartup" in value and not valid_surveyor_startup(value["surveyorStartup"]):
            return {}, "invalid"
        return value, "loaded"
    except FileNotFoundError:
        return {}, "missing"
    except OSError:
        return {}, "unavailable"
    except (ValueError, UnicodeError, RecursionError):
        return {}, "invalid"


def load_preferences(root: Path) -> tuple[Path | None, str]:
    value, status = _read_preferences(root)
    folder = value.get("journalDirectory")
    return (Path(folder) if folder is not None else None), status


def load_background_preferences(root: Path) -> tuple[bool, bool]:
    value, _ = _read_preferences(root)
    return value.get("closeToTray", False), value.get("launchMinimized", False)


def save_preferences(root: Path, folder: Path | None) -> None:
    value, status = _read_preferences(root)
    if status not in {"loaded", "missing"}:
        raise OSError("Existing settings unavailable or unsupported; not overwritten")
    path = str(folder) if folder is not None else None
    if folder is not None and (not folder.is_absolute() or len(path) > 4096 or "\0" in path):
        raise ValueError("Invalid journal directory")
    value.update(schema=1, journalDirectory=path)
    _save(root, value)


def save_background_preferences(root: Path, close_to_tray: bool, launch_minimized: bool) -> None:
    if type(close_to_tray) is not bool or type(launch_minimized) is not bool:
        raise ValueError("Invalid background preferences")
    value, status = _read_preferences(root)
    if status not in {"loaded", "missing"}:
        raise OSError("Existing settings unavailable or unsupported; not overwritten")
    value.update(schema=1, closeToTray=close_to_tray, launchMinimized=launch_minimized)
    _save(root, value)


def load_intelligence_preference(root):
    value,_=_read_preferences(root)
    return value.get("localIntelligence") is True

def save_intelligence_preference(root,enabled):
    if type(enabled) is not bool:
        raise ValueError("Invalid intelligence preference")
    value,status=_read_preferences(root)
    if status not in ("loaded","missing"):
        raise OSError("Existing settings unavailable or unsupported; not overwritten")
    value.update(schema=1,localIntelligence=enabled)
    _save(root,value)


def load_deck_preferences(root):
    value,_=_read_preferences(root)
    prefs=value.get("commandDeck")
    if not isinstance(prefs,dict):
        prefs={}
    return {"theme":prefs.get("theme") if prefs.get("theme") in ("imperial","arctic") else "imperial",
            "animations":prefs.get("animations") if type(prefs.get("animations")) is bool else True,
            "compact":prefs.get("compact") if type(prefs.get("compact")) is bool else False}


def save_deck_preferences(root,theme,animations,compact):
    if theme not in ("imperial","arctic") or type(animations) is not bool or type(compact) is not bool:
        raise ValueError("Invalid Command Deck preferences")
    value,status=_read_preferences(root)
    if status not in ("loaded","missing"):
        raise OSError("Existing settings unavailable or unsupported; not overwritten")
    value.update(schema=1,commandDeck={"theme":theme,"animations":animations,"compact":compact})
    _save(root,value)


def load_hud_startup(root):
    value,status=_read_preferences(root)
    return status=="loaded" and value.get("launchAdvancedHud") is True


def save_hud_startup(root,enabled):
    if type(enabled) is not bool:
        raise ValueError("Invalid HUD startup preference")
    value,status=_read_preferences(root)
    if status not in ("loaded","missing"):
        raise OSError("Existing settings unavailable or unsupported; not overwritten")
    value.update(schema=1,launchAdvancedHud=enabled)
    _save(root,value)


def load_deck_primary(root,*,default=False):
    value,status=_read_preferences(root)
    if status not in ("loaded","missing"):
        return False
    if "commandDeckPrimary" not in value:
        return default is True
    return value.get("commandDeckPrimary") is True


def primary_deck_on_launch(root,*,packaged=False):
    """Qualified renderer capability, not reporting authority, controls startup."""
    from release_policy import command_deck_available
    return command_deck_available() and load_deck_primary(root,default=packaged)


def save_deck_primary(root,enabled):
    if type(enabled) is not bool:
        raise ValueError("Invalid primary interface preference")
    value,status=_read_preferences(root)
    if status not in ("loaded","missing"):
        raise OSError("Existing settings unavailable or unsupported; not overwritten")
    value.update(schema=1,commandDeckPrimary=enabled)
    _save(root,value)


def valid_integration_restore(value):
    if not isinstance(value,dict) or set(value)!={"hud","surveyor"} or type(value["hud"]) is not bool:
        return False
    scope=value["surveyor"]
    if scope is None:
        return True
    if not value["hud"] or not isinstance(scope,dict) or set(scope)!={"commander","directory"}:
        return False
    commander,folder=scope["commander"],scope["directory"]
    return (isinstance(commander,str) and 0<len(commander)<=128
        and not any(ord(c)<32 for c in commander)
        and isinstance(folder,str) and 0<len(folder)<=4096 and "\0" not in folder
        and Path(folder).is_absolute())

def load_integration_restore(root):
    value,status=_read_preferences(root)
    return value.get("integrationRestore",{"hud":False,"surveyor":None}),status

def save_integration_restore(root,hud,surveyor=None):
    restore={"hud":hud,"surveyor":surveyor}
    if not valid_integration_restore(restore):
        raise ValueError("Invalid integration preferences")
    value,status=_read_preferences(root)
    if status not in ("loaded","missing"):
        raise OSError("Existing settings unavailable or unsupported; not overwritten")
    value.update(schema=1,integrationRestore=restore)
    _save(root,value)

def valid_surveyor_startup(value):
    return (isinstance(value,dict) and set(value)=={"enabled","scope"}
            and type(value["enabled"]) is bool
            and (value["enabled"] or value["scope"] is None)
            and valid_integration_restore({"hud":True,"surveyor":value["scope"]}))

def load_surveyor_startup(root):
    """Default new local ledgers on; retain previous pauses and scoped restores.

    Older versions did not distinguish an unconfigured installation with an
    existing ledger from a deliberate pause. Do not silently resume those.
    """
    value,status=_read_preferences(root)
    if status not in ("loaded","missing"):
        return {"enabled":False,"scope":None}
    if "surveyorStartup" in value:
        return value["surveyorStartup"]
    scope=value.get("integrationRestore",{}).get("surveyor")
    from surveyor_migration import destination
    return {"enabled":scope is not None or not destination(root).exists(),"scope":scope}

def save_surveyor_startup(root,enabled,scope=None):
    preference={"enabled":enabled,"scope":scope}
    if not valid_surveyor_startup(preference):
        raise ValueError("Invalid Surveyor startup preference")
    value,status=_read_preferences(root)
    if status not in ("loaded","missing"):
        raise OSError("Existing settings unavailable or unsupported; not overwritten")
    value.update(schema=1,surveyorStartup=preference)
    _save(root,value)

def _save(root: Path, value: dict) -> None:
    raw = json.dumps(value, ensure_ascii=True).encode("utf-8")
    if len(raw) > MAX_SETTINGS:
        raise ValueError("Settings too large")
    root.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix="settings-", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, root / "settings.json")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class InstanceLock:
    """OS releases the lock after exit/crash; never delete a locked file.

    Scope is the current user's standalone development settings directory,
    not the production plugin or a future production reporting owner.
    """

    def __init__(self, root: Path):
        self.root = root
        self.stream = None

    def acquire(self) -> bool:
        if self.stream is not None:
            return True
        self.root.mkdir(parents=True, exist_ok=True)
        stream = (self.root / "desktop.lock").open("a+b")
        try:
            stream.seek(0, os.SEEK_END)
            if stream.tell() == 0:
                stream.write(b"\0")
                stream.flush()
            stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            stream.close()
            return False
        self.stream = stream
        return True

    def close(self):
        if self.stream is not None:
            self.stream.close()
            self.stream = None
