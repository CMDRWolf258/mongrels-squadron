"""Headless comparison display and lifecycle checks."""
from pathlib import Path
import sys
import types
from concurrent.futures import Future
from unittest.mock import Mock, patch

tk = types.ModuleType("tkinter")
tk.ttk = tk.filedialog = tk.messagebox = types.SimpleNamespace()
sys.modules.setdefault("tkinter", tk)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from comparison_ui import ComparisonDialog, presentation, evidence
from desktop import Desktop

sample = {"status":"compared_historical","fields":{
    "system":{"production":"Diaba","standalone":"Diaba","status":"match"},
    "cargoCount":{"production":0,"standalone":30,"status":"difference"}}}
summary, rows = presentation(sample)
assert summary == "Historical comparison complete"
assert rows[0] == ("System","Diaba","Diaba","Match")
assert ("Cargo count","0","30","Difference") in rows
assert rows[1][-1] == "Unknown"
assert evidence(sample, "system") == "Evidence unavailable"
assert evidence({"status":"compared_historical","fields":{"cargoCount":{"reason":"cargo_times_not_aligned"}}}, "cargoCount") == "Cargo times differ"
assert evidence({"status":"stale_development"}, "system") == ""
unaligned = {"status":"observation_times_not_aligned","observationTimes":{"standalone":"2026-12-15T06:00:00+00:00","production":"2026-12-15T06:00:10+00:00","skewSeconds":10},"fields":{"system":{"production":"Diaba","standalone":"Diaba","status":"unknown","reason":"snapshot_times_not_aligned"}}}
summary, rows = presentation(unaligned)
assert "10.00 s apart" in summary and "EDMC:" in summary and "Standalone:" in summary
assert rows[0][1:] == ("Diaba","Diaba","Unknown")
assert evidence(unaligned,"system") == "Unqualified snapshot"
for status in ("stale_development","connection_or_contract_error","commander_not_matched"):
    _, rows = presentation({**sample,"status":status})
    assert all(row[1:] == ("Unknown","Unknown","Unknown") for row in rows)
dialog = ComparisonDialog.__new__(ComparisonDialog)
dialog.closed = False
dialog.future = None
dialog.after_id = None
dialog.endpoint = "http://127.0.0.1:12345"
dialog.token = "test"
dialog.window = Mock()
dialog.worker = Mock()
dialog.fetcher = Mock()
dialog.button = Mock()
dialog.status = Mock()
dialog.status.get.return_value = "Historical comparison complete"
dialog.render = Mock()
future = Future()
dialog.worker.submit.return_value = future
dialog.refresh()
dialog.refresh()
assert dialog.worker.submit.call_count == 1
future.set_result(sample)
dialog.check()
dialog.render.assert_called_with(sample)
assert dialog.future is None
dialog.close()
assert dialog.closed and dialog.token is None
dialog.window.destroy.assert_called_once()

desktop = Desktop.__new__(Desktop)
desktop.dev_bridge = None
desktop.show_comparison()
desktop.dev_bridge = Mock(token="test")
desktop.bridge_url = "http://127.0.0.1:12345"
desktop.root = Mock()
desktop.comparison_dialog = None
with patch("comparison_ui.ComparisonDialog") as factory:
    factory.return_value.closed = False
    desktop.show_comparison()
    desktop.show_comparison()
    factory.assert_called_once_with(desktop.root,desktop.bridge_url,"test")
    factory.return_value.window.lift.assert_called_once()
print("Standalone comparison interface presentation and manual refresh fixtures passed")
