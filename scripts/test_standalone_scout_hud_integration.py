"""Read-only HUD snapshot and explicit development integration fixtures."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch
import importlib.util

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "standalone" / "scout"))
from hud_dev_integration import capture_hud_snapshot, fetch_hud_comparison, HudDevelopmentComparison
from hud_dev_launcher import development_app_class
from dev_bridge import Bridge

# Actual HUD class and snapshot contract, without constructor/worker/network I/O.
spec = importlib.util.spec_from_file_location("hud_integration_fixture", root / "downloads/mongrel-hud/mongrel_hud.py")
hud = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = hud
spec.loader.exec_module(hud)
app = hud.MongrelHudApp.__new__(hud.MongrelHudApp)
app.lock = threading.RLock()
stamp = datetime.now(timezone.utc).isoformat()
prod = {"sessionId":"fixture","commander":"Pilot","updatedAt":stamp,
        "system":{"name":"Diaba","secret":"not copied"},
        "ship":{"name":"Albatross","type":"Type8","shipId":8,"cargoCapacity":395},
        "cargo":{"used":30,"vessel":"Ship","updatedAt":stamp,"items":["not copied"]},
        "credentials":"not copied"}
app.snapshot = hud.ScoutSnapshot(prod, True)
app.last_scout_success = time.time()
copied = capture_hud_snapshot(app)
assert copied["system"] == {"name":"Diaba"}
assert "credentials" not in copied and "items" not in copied["cargo"]
copied["system"]["name"] = "Other"
assert prod["system"]["name"] == "Diaba"
assert capture_hud_snapshot(app, app.last_scout_success+6) == {}
app.snapshot.connected = False
assert capture_hud_snapshot(app) == {}
app.snapshot.connected = True
bridge = Bridge()
endpoint = bridge.start()
try:
    bridge.publish({"status":"observed","observation":{"commander":"Pilot","system":"Diaba",
                    "timestamp":stamp,"system_timestamp":stamp,"system_source":"Location"},
                    "inventory":{"ship":{"ShipName":"Albatross","type":"Type8","shipId":8,
                                 "CargoCapacity":395,"timestamp":stamp,"source":"Loadout"},
                                 "cargo":{"count":30,"timestamp":stamp,"source":"journal"}}})
    result = fetch_hud_comparison(app, endpoint, bridge.token)
    assert result["productionSource"] == "hud_cached_edmc_snapshot"
    assert result["fields"]["cargoCount"]["status"] == "match"
    assert result["historicalOnly"] and not result["reportingEnabled"]
    assert fetch_hud_comparison(app,endpoint,"x"*43)["status"] == "connection_or_contract_error"
    app.snapshot.connected = False
    assert fetch_hud_comparison(app,endpoint,bridge.token)["status"] == "production_unavailable"
    assert app.snapshot.data is prod
finally:
    bridge.close()

app.root = Mock()
factory = Mock()
factory.return_value.closed = False
panel = HudDevelopmentComparison(app, dialog_factory=factory)
with patch("tkinter.simpledialog.askstring", side_effect=["http://127.0.0.1:12345","x"*43]) as ask:
    panel.open()
    panel.open()
    assert ask.call_count == 2 and factory.call_count == 1
    assert ask.call_args.kwargs["show"] == "*"
    factory.return_value.window.lift.assert_called_once()
panel.close()
factory.return_value.close.assert_called_once()
assert panel.dialog is None
with patch("tkinter.simpledialog.askstring", return_value=None) as ask:
    panel.open()
    ask.assert_not_called()
panel = HudDevelopmentComparison(app, dialog_factory=factory)
with patch("tkinter.simpledialog.askstring", side_effect=["http://127.0.0.1:43857","x"*43"]), patch("tkinter.messagebox.showerror") as error:
    panel.open()
    error.assert_called_once()
assert factory.call_count == 1

class Base:
    def refresh_ui(self):
        self.refreshes += 1
    def _set_update_status(self, **kwargs):
        self.update = kwargs

dev = development_app_class(SimpleNamespace(MongrelHudApp=Base))()
dev.root = Mock()
dev.refreshes = 0
with patch("hud_dev_launcher.tk.Menu") as menu:
    dev.refresh_ui()
    dev.refresh_ui()
    assert menu.call_count == 1 and dev.refreshes == 2
    dev.root.protocol.assert_called_once()
dev.check_for_update()
assert dev.update["error"] == "source_development_build"
dev.close_development()
assert dev.root is None and dev.development_panel.closed
print("HUD development snapshot isolation, loopback comparison and explicit desktop menu fixtures passed")
