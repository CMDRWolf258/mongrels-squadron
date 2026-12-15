"""Local, redacted diagnostics and explicit restart command for Scout desktop."""
from __future__ import annotations

from datetime import datetime, timezone
import os
import re
from pathlib import Path
import subprocess
import sys

from release_policy import VERSION,REPORTING_CAPABLE,CHANNEL
APP_VERSION = VERSION

try:
    from build_revision import BUILD_SEQUENCE,BUILD_COMMIT
except ImportError:
    BUILD_SEQUENCE,BUILD_COMMIT=0,""


def build_identity():
    """Expose only stamped release metadata; never infer a revision from version."""
    valid=(type(BUILD_SEQUENCE) is int and BUILD_SEQUENCE>0 and isinstance(BUILD_COMMIT,str)
           and re.fullmatch(r"[a-f0-9]{40}",BUILD_COMMIT) is not None)
    return {"channel":CHANNEL,"buildSequence":BUILD_SEQUENCE if valid else None,
            "buildCommit":BUILD_COMMIT if valid else None}


def build_label():
    identity=build_identity()
    return (f"Build {identity['buildSequence']} · {identity['buildCommit'][:12]}"
            if identity['buildSequence'] is not None else "Unstamped build")


def diagnostics(snapshot, completed_at=None, *, tray_ready=False, worker_pending=False):
    """Return only operational metadata, never raw journal or identity fields."""
    data = snapshot if isinstance(snapshot, dict) else {}
    status = data.get("status", "not_read")
    if status not in {"observed", "unavailable", "no_journal", "failed", "not_read"}:
        status = "unknown"
    dashboard = (data.get("dashboard") or {}).get("status", "not_read")
    if dashboard not in {"observed", "missing", "invalid", "oversized", "changing", "unavailable", "not_read"}:
        dashboard = "unknown"
    observation = data.get("observation") or {}
    inv = data.get("inventory") or {}
    intelligence = data.get("shadowIntelligence") or {}
    counts = intelligence.get("counts") or {}
    categories = sum(1 for value in counts.values() if type(value) is int and value > 0)
    age = None
    if isinstance(completed_at, datetime) and completed_at.tzinfo is not None:
        age = max(0, int((datetime.now(timezone.utc) - completed_at).total_seconds()))
    return {
        "version": APP_VERSION,
        **build_identity(),
        "build": "packaged" if getattr(sys, "frozen", False) else "source",
        "mode": "reporting-capable candidate" if REPORTING_CAPABLE else "development/read-only",
        "journal": status,
        "lastPollAgeSeconds": age,
        "workerPending": bool(worker_pending),
        "recovering": bool(data.get("unread")),
        "replayingPriorPart": bool(data.get("replayingPriorPart")),
        "commanderObserved": bool(observation.get("commander")),
        "shipObserved": bool(inv.get("ship")),
        "cargoObserved": inv.get("cargo") is not None,
        "cargoAwaitingSidecar": bool(inv.get("cargoAwaitingSidecar")),
        "dashboard": dashboard,
        "dashboardIdentityVerified": False,
        "intelligenceCategories": categories,
        "trayAvailable": bool(tray_ready),
        "liveGalaxyVerified": False,
        "hudConnection": "disabled",
        "websiteReporting": "disabled",
    }


def restart_command(directory: Path):
    args = ["--journal-dir", str(directory.absolute()), "--show-window"]
    if getattr(sys, "frozen", False):
        return [sys.executable, *args]
    return [sys.executable, str(Path(__file__).with_name("desktop.py").resolve()), *args]


def launch_restart(directory: Path):
    """Call only after desktop worker shutdown and release of instance ownership."""
    env = os.environ.copy()
    # A new PyInstaller one-file process must not depend on the old unpack dir.
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return subprocess.Popen(restart_command(directory), env=env, close_fds=True)
