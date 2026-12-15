"""Explicit, non-destructive migration of the existing local Surveyor ledger.

No historical upload, credential copy, source mutation or automatic overwrite.
Use SQLite backup, including committed WAL data, rather than copying live files.
"""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import sqlite3
import time

MAX_BYTES=512*1024*1024
MAX_SECONDS=30
REQUIRED={
    "events":{"commander","digest"},
    "systems":{"commander","address","info"},
    "bodies":{"commander","address","body_id","info"},
    "meta":{"commander","active_address"},
    "sales":{"commander","digest","total","timestamp"},
    "expeditions":{"id","commander","started_at","ended_at"},
    "expedition_credits":{"expedition_id","digest","address","body_id","occurred_at","kind","amount"},
    "expedition_exclusions":{"expedition_id","address","marked_at"},
}

def destination(root):
    return Path(root)/"surveyor-live"/"surveyor.sqlite3"

def legacy_path(root):
    return Path(root).parent/"MongrelScout"/"surveyor.sqlite3"

def validate(db):
    if db.execute("PRAGMA quick_check(1)").fetchone()!=("ok",):
        raise ValueError("Surveyor database integrity check failed")
    for name,fields in REQUIRED.items():
        cols={row[1] for row in db.execute("PRAGMA table_info("+name+")")}
        if not fields.issubset(cols):
            raise ValueError("Unsupported Surveyor database schema")
    # Reject unexpected executable schema objects. The shared Surveyor uses
    # ordinary tables and indexes only.
    if db.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view') LIMIT 1").fetchone():
        raise ValueError("Unsupported Surveyor database objects")

def migrate(root,*,confirmed=False,source=None):
    """Return a local destination path. The caller owns the application lock.

    Confirm that EDMC is closed before taking the snapshot. This is an
    operator assertion, not proof that another process is absent. Existing
    standalone data is never replaced.
    """
    if confirmed is not True:
        raise PermissionError("Explicit Surveyor migration confirmation required")
    source=Path(source) if source is not None else legacy_path(root)
    target=destination(root)
    if target.exists():
        raise FileExistsError("Standalone Surveyor ledger already exists")
    if not source.is_file():
        raise FileNotFoundError("Existing Surveyor ledger unavailable")
    if source.resolve()==target.resolve() or source.stat().st_size>MAX_BYTES:
        raise ValueError("Invalid Surveyor source")
    target.parent.mkdir(parents=True,exist_ok=True)
    deadline=time.monotonic()+MAX_SECONDS
    def progress(status,remaining,total):
        if time.monotonic()>deadline or total*page_size>MAX_BYTES:
            raise TimeoutError("Surveyor backup limit exceeded")
    with TemporaryDirectory(prefix="migration-",dir=target.parent) as tmp:
        copy=Path(tmp)/"surveyor.sqlite3"
        with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as src:
            page_size=src.execute("PRAGMA page_size").fetchone()[0]
            pages=src.execute("PRAGMA page_count").fetchone()[0]
            if pages*page_size>MAX_BYTES:
                raise ValueError("Surveyor database exceeds migration limit")
            with closing(sqlite3.connect(copy,timeout=2)) as dst:
                src.backup(dst,pages=256,progress=progress,sleep=.05)
                dst.execute("PRAGMA journal_mode=DELETE")
                validate(dst)
        # Hard-link the completed snapshot into place atomically, failing if
        # a destination already exists. Both paths are on the same volume.
        with copy.open("r+b") as stream:
            os.fsync(stream.fileno())
        os.link(copy,target)
    return target

def inspect(root):
    target=destination(root)
    return {"standaloneExists":target.is_file(),
            "legacyAvailable":legacy_path(root).is_file(),
            "migrationRequired":not target.is_file() and legacy_path(root).is_file()}
