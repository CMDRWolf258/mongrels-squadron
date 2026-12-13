"""Verify private diagnostics and restart ownership ordering without launching GUI."""
import json
import sys
import types
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

tk = types.ModuleType("tkinter")
tk.filedialog = tk.ttk = tk.messagebox = types.SimpleNamespace()
sys.modules.setdefault("tkinter", tk)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
import app_support as support
import desktop

snapshot = {"status":"observed", "unread":True, "replayingPriorPart":True,
            "observation":{"commander":"PRIVATE CMDR", "system":"PRIVATE SYSTEM"},
            "inventory":{"ship":{"ShipName":"PRIVATE SHIP"}, "cargo":{"count":30}},
            "dashboard":{"status":"observed"},
            "shadowIntelligence":{"counts":{"system":3,"market":1}}}
report = support.diagnostics(snapshot, datetime.now(timezone.utc), tray_ready=True)
assert report["recovering"] and report["replayingPriorPart"]
assert report["commanderObserved"] and report["shipObserved"] and report["cargoObserved"]
assert report["intelligenceCategories"] == 2 and report["trayAvailable"]
assert not report["liveGalaxyVerified"] and not report["dashboardIdentityVerified"]
assert report["hudConnection"] == report["websiteReporting"] == "disabled"
assert "PRIVATE" not in json.dumps(report)
assert support.diagnostics(None)["journal"] == "not_read"
folder = Path.cwd() / "Test Journals"
args = support.restart_command(folder)
assert args[-3:] == ["--journal-dir", str(folder), "--show-window"]
with patch.object(sys, "frozen", True, create=True), patch.object(sys, "executable", "MongrelScout.exe"):
    assert support.restart_command(folder) == ["MongrelScout.exe", *args[-3:]]
with patch("app_support.subprocess.Popen") as launch:
    support.launch_restart(folder)
    assert launch.call_args.kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert launch.call_args.kwargs["close_fds"] is True

# The main entry point must join worker and release ownership before launching.
events = []
lock = Mock()
lock.acquire.return_value = True
lock.close.side_effect = lambda: events.append("release")
app = Mock()
app.directory = folder
app.restart_requested = True
app.executor.shutdown.side_effect = lambda **kwargs: events.append("worker")
app.tray.join.side_effect = lambda: events.append("tray")
root = Mock()
with patch.object(sys, "argv", ["desktop.py"]), \
     patch.object(desktop, "InstanceLock", return_value=lock), \
     patch.object(desktop, "load_preferences", return_value=(folder, "loaded")), \
     patch.object(desktop.tk, "Tk", return_value=root, create=True), \
     patch.object(desktop, "Desktop", return_value=app), \
     patch.object(desktop, "launch_restart", side_effect=lambda path: events.append("launch")):
    assert desktop.main() == 0
assert events == ["tray", "worker", "release", "launch"]
print("Standalone Scout redacted diagnostics and restart ownership fixtures passed")
