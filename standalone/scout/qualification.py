"""Packaged qualification with synthetic journals and disposable state only."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from app_support import APP_VERSION, diagnostics
from journal_reader import JournalReader
from lifecycle import InstanceLock, load_preferences, save_preferences
from shadow_surveyor import ShadowSurveyor
from tray import windows_icon


def qualify(output: Path) -> int:
    checks = {}
    stage = 'setup'
    try:
        with TemporaryDirectory(prefix="mongrel-scout-qualification-") as directory:
            root = Path(directory)
            journals = root / "journals"
            journals.mkdir()
            def event(kind, **fields):
                return {"event": kind, "timestamp": "2026-12-13T00:00:00Z", **fields}
            records = [
                event("Fileheader", gameversion="4.0", part=1),
                event("LoadGame", Commander="Synthetic", Ship="Type8", ShipID=8),
                event("Loadout", Ship="Type8", ShipID=8, CargoCapacity=395),
                event("Location", StarSystem="Synthetic System", SystemAddress=123),
                event("Cargo", Vessel="Ship", Count=2, Inventory=[{"Name":"steel","Count":2}]),
                event("Scan", SystemAddress=123, BodyID=2, BodyName="Synthetic System 2",
                      PlanetClass="Water world", MassEM=0.9, WasDiscovered=False,
                      WasMapped=False, ScanType="Detailed"),
            ]
            (journals / "Journal.2026-12-13T000000.01.log").write_text(
                "".join(json.dumps(row)+"\n" for row in records), encoding="utf-8")
            stage = 'surveyor_replay'
            surveyor = ShadowSurveyor()
            try:
                reader = JournalReader(journals, shadow_surveyor=surveyor)
                snapshot = reader.poll()
                checks["journal"] = (snapshot["observation"]["commander"] == "Synthetic"
                                     and snapshot["observation"]["system"] == "Synthetic System"
                                     and not snapshot["unread"])
                checks["inventory"] = snapshot["inventory"]["cargo"]["count"] == 2
                checks["intelligence"] = snapshot["shadowIntelligence"]["counts"].get("system") == 1
                survey = snapshot["shadowSurveyor"]
                checks["surveyor"] = (survey["status"] == "observed" and
                                      (survey["totals"]["estimatedUnsold"] or 0) > 0)
                report = diagnostics(snapshot)
                checks["readOnly"] = (not report["liveGalaxyVerified"] and
                                      report["hudConnection"] == report["websiteReporting"] == "disabled")
            finally:
                stage = 'surveyor_cleanup'
                surveyor.close()
            stage = "preferences"
            prefs = root / "preferences"
            save_preferences(prefs, journals)
            checks["preferences"] = load_preferences(prefs) == (journals, "loaded")
            stage = 'instance_lock'
            lock = InstanceLock(prefs)
            try:
                checks["instanceLock"] = lock.acquire()
            finally:
                lock.close()
            if sys.platform == "win32":
                stage = "tray_backend"
                icon = windows_icon(lambda: None, lambda: None)
                checks["trayBackend"] = icon.icon.size == (64, 64)
                import tkinter as tk
                from tkinter import ttk
                stage = "tk"
                window = tk.Tk()
                try:
                    window.withdraw()
                    ttk.Label(window, text="Synthetic qualification").pack()
                    window.update_idletasks()
                    checks["tk"] = True
                finally:
                    window.destroy()
    except Exception as exc:
        checks["exception"] = type(exc).__name__
        checks["failedStage"] = stage
    required = {"journal", "inventory", "intelligence", "surveyor", "readOnly", "preferences",
                "instanceLock", "trayBackend", "tk"}
    ok = required.issubset(checks) and all(value is True for value in checks.values())
    output.write_text(json.dumps({"version": APP_VERSION, "packaged": bool(getattr(sys, "frozen", False)),
                                  "ok": ok, "checks": checks}, indent=2), encoding="utf-8")
    return 0 if ok else 1
