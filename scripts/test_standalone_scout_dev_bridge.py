"""Exercise actual loopback HTTP with synthetic data; no production services."""
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from dev_bridge import Bridge

opener = build_opener(ProxyHandler({}))
bridge = Bridge()
url = bridge.start()
try:
    def request(path, token=bridge.token, headers=None, method="GET"):
        fields = {} if token is None else {"Authorization": "Bearer " + token}
        fields.update(headers or {})
        try:
            with opener.open(Request(url + path, headers=fields, method=method), timeout=4) as response:
                assert response.headers.get("Cache-Control") == "no-store"
                assert response.headers.get("Access-Control-Allow-Origin") is None
                return response.status, json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code, json.load(exc)

    assert url.startswith("http://127.0.0.1:")
    assert request("/dev/v1/state", None)[0] == 401
    assert request("/dev/v1/state", "wrong")[0] == 401
    assert request("/dev/v1/state", headers={"Host":"example.com"})[0] == 403
    assert request("/dev/v1/state", headers={"Origin":"https://example.com"})[0] == 403
    assert request("/dev/v1/state", method="POST")[0] == 405
    assert request("/v1/state")[0] == 404
    assert request("/dev/v1/state")[1]["readerStatus"] == "not_read"
    assert request("/dev/v1/state")[1]["explorationDiagnostics"]["status"] == "disabled"
    assert request("/dev/v1/state")[1]["routeRecovery"]["route"] is None
    snapshot = {"status":"observed", "unread":True,
                "observation":{"commander":"Synthetic", "system":"Diaba",
                               "timestamp":"2026-12-13T00:00:00Z", "private":"DO NOT SEND"},
                "inventory":{"ship":{"ShipName":"Synthetic ship","CargoCapacity":395},
                             "cargo":{"count":30,"items":[{"name":"steel","count":30,"missionId":123}]}},
                "secret":"DO NOT SEND"}
    bridge.publish(snapshot)
    code, state = request("/dev/v1/state")
    assert code == 200 and state["source"] == "standalone-scout-development"
    assert state["historicalOnly"] and not state["liveGalaxyVerified"] and not state["reportingEnabled"]
    assert state["recovering"] and state["system"] == "Diaba" and state["cargoCount"] == 30
    assert state["ship"]["cargoCapacity"] == 395
    assert state["cargoTotals"] == {"steel":30}
    assert state["cargoObservedAt"] == "" and state["cargoSource"] == ""
    assert state["systemObservedAt"] == ""
    bridge.publish({"status":"observed","observation":{"ship":"stale"}})
    assert request("/dev/v1/state")[1]["ship"]["type"] == ""
    bridge.publish(snapshot)
    state = request("/dev/v1/state")[1]
    assert "DO NOT SEND" not in json.dumps(state) and "items" not in json.dumps(state) and "missionId" not in json.dumps(state)
    assert request("/dev/v1/health")[1]["lastPublishedAt"] == state["lastPublishedAt"]
    bridge.publish({"status":"unavailable", "observation":snapshot["observation"]})
    state = request("/dev/v1/state")[1]
    assert not state["commander"] and not state["system"] and state["cargoCount"] is None
finally:
    bridge.close()
assert bridge._thread is None
assert Bridge().token != bridge.token
print("Standalone development bridge authentication, isolation and projection fixtures passed")


# Ensure desktop startup is opt-in and lifecycle ordering retains the lock.
import types
from unittest.mock import Mock, patch
tk = types.ModuleType("tkinter")
tk.filedialog = tk.ttk = tk.messagebox = types.SimpleNamespace()
sys.modules.setdefault("tkinter", tk)
import desktop

events = []
lock = Mock()
lock.acquire.return_value = True
lock.close.side_effect = lambda: events.append("release")
app = Mock()
app.restart_requested = False
app.executor.shutdown.side_effect = lambda **kwargs: events.append("worker")
app.close_surveyor.side_effect = lambda: events.append("surveyor")
app.tray.join.side_effect = lambda: events.append("tray")
root = Mock()
dev = Mock()
dev.start.return_value = "http://127.0.0.1:12345"
dev.close.side_effect = lambda: events.append("bridge")
with patch.object(desktop, "InstanceLock", return_value=lock), \
     patch.object(desktop, "load_preferences", return_value=(None, "missing")), \
     patch.object(desktop.tk, "Tk", return_value=root, create=True), \
     patch.object(desktop, "Desktop", return_value=app) as factory, \
     patch("dev_bridge.Bridge", return_value=dev) as bridge_factory:
    with patch.object(sys, "argv", ["desktop.py"]):
        assert desktop.main() == 0
    bridge_factory.assert_not_called()
    assert factory.call_args.kwargs["dev_bridge"] is None
    assert events == ["tray", "worker", "surveyor", "release"]
    events.clear()
    with patch.object(sys, "argv", ["desktop.py", "--dev-bridge"]):
        assert desktop.main() == 0
    bridge_factory.assert_called_once()
    assert factory.call_args.kwargs["dev_bridge"] is dev
    assert events == ["tray", "worker", "surveyor", "bridge", "release"]
print("Standalone desktop development bridge opt-in and shutdown fixtures passed")


# The ordinary token can never authorize the separate local command path.
from expedition_commands import PATH
from expedition_command_client import post
bridge=Bridge()
url=bridge.start()
try:
    assert post(url,bridge.token,{"operation":"prepare","action":"start"})[0]==401
    token=bridge.commands.enable()
    assert token!=bridge.token
    assert post(url,token,{"operation":"prepare","action":"unexpected"})[0]==400
    assert post(url,bridge.token,{"operation":"prepare","action":"start"})[0]==401
    # No desktop owner processes the queue: timeout must cancel the request.
    status,data=post(url,token,{"operation":"prepare","action":"start"})
    assert status==503 and data["error"]=="not_executed"
    assert bridge.commands.pending[2].cancelled()
    bridge.commands.disable()
    assert post(url,token,{"operation":"prepare","action":"start"})[0]==401
finally:
    bridge.close()
print("Separate local command authorization and cancelled-timeout fixtures passed")
