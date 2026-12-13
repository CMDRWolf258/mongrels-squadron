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


def load_preferences(root: Path) -> tuple[Path | None, str]:
    """Do not overwrite an unreadable or future-version settings file."""
    try:
        with (root / "settings.json").open("rb") as stream:
            raw = stream.read(MAX_SETTINGS + 1)
        if len(raw) > MAX_SETTINGS:
            return None, "invalid"
        value = json.loads(raw)
        if not isinstance(value, dict) or type(value.get("schema")) is not int:
            return None, "invalid"
        if value["schema"] != 1:
            return None, "unsupported"
        folder = value.get("journalDirectory")
        if folder is None:
            return None, "loaded"
        if not isinstance(folder, str) or not folder or "\0" in folder or len(folder) > 4096:
            return None, "invalid"
        path = Path(folder)
        return (path, "loaded") if path.is_absolute() else (None, "invalid")
    except FileNotFoundError:
        return None, "missing"
    except OSError:
        return None, "unavailable"
    except (ValueError, UnicodeError, RecursionError):
        return None, "invalid"


def save_preferences(root: Path, folder: Path | None) -> None:
    if load_preferences(root)[1] not in {"loaded", "missing"}:
        raise OSError("Existing settings unavailable or unsupported; not overwritten")
    value = str(folder) if folder is not None else None
    if folder is not None and (not folder.is_absolute() or len(value) > 4096 or "\0" in value):
        raise ValueError("Invalid journal directory")
    raw = json.dumps({"schema": 1, "journalDirectory": value}, ensure_ascii=True).encode("utf-8")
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
