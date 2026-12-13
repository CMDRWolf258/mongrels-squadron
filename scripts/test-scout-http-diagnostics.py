"""Regression tests for cloud status/error preservation at the Scout bridge.

Uses isolated EDMC configuration and HTTPS fixtures; never accesses real tokens,
the running bridge, or central data.
"""
from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
from pathlib import Path


class Config:
    values = {"MongrelScoutToken": "mscout_fixture_only", "MongrelScoutEndpoint": "https://example.invalid/api/operations/scout-ingest"}
    def get_str(self, key): return str(self.values.get(key, ""))
    def get_int(self, key): return int(self.values.get(key, 0))
    def get_bool(self, key): return bool(self.values.get(key, 0))
    def set(self, key, value): self.values[key] = value


class Response:
    def __init__(self, status, payload, content_type="application/json", ray="abcdef0123456789-DFW"):
        self.status_code, self.payload = status, payload
        self.headers = {"Content-Type": content_type, "CF-Ray": ray}
    def json(self):
        if isinstance(self.payload, Exception): raise self.payload
        return self.payload


class Session:
    headers = {"User-Agent": "ScoutDiagnosticsRegression"}
    response = None
    calls = None
    def get(self, *args, **kwargs):
        if self.calls is not None: self.calls.append(args[0])
        if isinstance(self.response, Exception): raise self.response
        return self.response
    def post(self, *args, **kwargs): return self.get(*args, **kwargs)


session = Session()
tk = types.ModuleType("tkinter")
for name in ("Label", "IntVar", "StringVar", "Frame"):
    setattr(tk, name, type(name, (), {}))
sys.modules["tkinter"] = tk
sys.modules["myNotebook"] = types.ModuleType("myNotebook")
sys.modules["timeout_session"] = types.SimpleNamespace(new_session=lambda timeout=8: session)
sys.modules["config"] = types.SimpleNamespace(config=Config())
sys.modules["monitor"] = types.SimpleNamespace(monitor=None)
path = Path(__file__).resolve().parents[1] / "downloads/mongrel-scout/load.py"
spec = importlib.util.spec_from_file_location("scout_diagnostics_test", path)
scout = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(scout)

canonical = "https://ten16-archive.pages.dev"
assert scout.HUD_MINING_DATA_ENDPOINT == canonical + "/api/mining"
assert scout.HUD_MINING_CENTERS_ENDPOINT == canonical + "/api/mining-centers"
assert scout.HUD_MINING_REPORT_ENDPOINT == canonical + "/api/hud/mining-report"
assert scout.HUD_MINING_CENTER_ENDPOINT == canonical + "/api/hud/mining-center"
assert scout.DEFAULT_ENDPOINT == "https://mongrels-squadron.pages.dev/api/operations/scout-ingest"
assert scout._hud_site_feed_endpoint() == "https://example.invalid/api/hud/feed"

endpoint = "https://example.invalid/api/mining-centers"
session.response = Response(500, {"error": "mining_centers_unavailable", "privateBody": "private SQL details"})
result = scout._fetch_hud_mining_resource(endpoint)
assert result["error"] == "http_500"  # Existing mining-read error vocabulary remains usable.
assert result["errorCode"] == "mining_centers_unavailable"
assert result["upstreamStatus"] == 500
assert result["requestId"] == "abcdef0123456789-DFW"
assert result["responseFormat"] == "json"
assert result["endpoint"] == endpoint
assert "private SQL" not in json.dumps(result)
assert scout._hud_proxy_status(result) == 500  # The deployed failing boundary must survive the proxy.


class Handler:
    def __init__(self, path, payload=None):
        self.path = path
        body = json.dumps(payload or {}).encode()
        self.headers = {"Content-Length": str(len(body))}
        self.rfile = io.BytesIO(body)
        self.result = None
    def _write_json(self, payload, status=200): self.result = (status, payload)


for route, expected in [("/v1/mining/data", scout.HUD_MINING_DATA_ENDPOINT), ("/v1/mining/centers", scout.HUD_MINING_CENTERS_ENDPOINT)]:
    session.calls = []
    session.response = Response(200, [])
    handler = Handler(route)
    scout._HudBridgeHandler.do_GET(handler)
    assert session.calls == [expected] and handler.result[0] == 200
    session.response = TimeoutError("fixture outage")
    session.calls = []
    scout._HudBridgeHandler.do_GET(handler)
    assert session.calls == [expected]  # No second authority / remote Worker fallback.
    assert handler.result[0] == 502
for route, expected in [("/v1/mining/report", scout.HUD_MINING_REPORT_ENDPOINT), ("/v1/mining/center", scout.HUD_MINING_CENTER_ENDPOINT)]:
    session.calls = []
    session.response = Response(200, {"ok": True})
    handler = Handler(route, {"signal": 1})
    scout._HudBridgeHandler.do_POST(handler)
    assert session.calls == [expected] and handler.result[0] == 200
session.response = Response(500, {"error": "mining_centers_unavailable"})
handler = Handler("/v1/mining/centers")
scout._HudBridgeHandler.do_GET(handler)
assert handler.result[0] == 500
assert handler.result[1]["upstreamStatus"] == 500

session.response = Response(403, {"ok": False, "error": "site_admin_required"})
handler = Handler("/v1/mining/center", {"signal": 1})
scout._HudBridgeHandler.do_POST(handler)
assert handler.result[0] == 403
assert handler.result[1]["error"] == "site_admin_required"

session.response = Response(200, {"ok": True, "generatedAt": "2026-10-04T17:00:00Z", "mission": {}, "trade": {}, "scout": {}, "alerts": [{"id": "fixture-alert"}]})
assert scout._refresh_hud_site_feed_once() is True
previous_feed = scout._hud_state_snapshot()["siteFeed"]
for code, error in [(401, "invalid_scout_token"), (403, "hud_owner_not_bound"), (503, "hud_feed_unavailable")]:
    session.response = Response(code, {"ok": False, "error": error})
    assert scout._refresh_hud_site_feed_once() is False
    state = scout._hud_state_snapshot()
    assert state["siteFeed"] == previous_feed
    assert state["siteFeedStatus"]["error"] == error
    assert state["siteFeedStatus"]["upstreamStatus"] == code
    assert state["siteFeedStatus"]["requestId"] == "abcdef0123456789-DFW"
    assert state["siteFeedStatus"]["detail"] == f"HTTP {code} · {error}"

session.response = Response(502, ValueError("private HTML body"), "text/html")
assert scout._refresh_hud_site_feed_once() is False
status = scout._hud_state_snapshot()["siteFeedStatus"]
assert status["error"] == "http_502" and status["responseFormat"] == "html"
assert "private HTML" not in json.dumps(status)

for code, label in [(1101, "Worker exception"), (1102, "Worker resource limit")]:
    session.response = Response(503, {"error_code": code, "title": "private reflected body", "detail": "private upstream details"})
    assert scout._refresh_hud_site_feed_once() is False
    status = scout._hud_state_snapshot()["siteFeedStatus"]
    assert status["error"] == "http_503"  # Preserve the existing fallback error code.
    assert status["errorCode"] == str(code) and status["upstreamStatus"] == 503
    assert status["detail"] == f"HTTP 503 · Cloudflare {code} ({label})"
    assert "private" not in json.dumps(status)

for payload in [[], None, "private response", 42]:
    session.response = Response(503, payload)
    for operation in [lambda: scout._ack_hud_site_alerts(["fixture-alert"]), lambda: scout._submit_hud_mining_request(endpoint, {"signal": 1})]:
        result = operation()
        assert result["error"] == "http_503"
        assert result["upstreamStatus"] == 503 and result["responseFormat"] == "json"
        assert scout._hud_proxy_status(result) == 503
    session.response = Response(200, payload)
    assert scout._refresh_hud_site_feed_once() is False
    assert scout._hud_state_snapshot()["siteFeedStatus"]["error"] == "invalid_hud_feed"

session.response = Response(200, ValueError("malformed private JSON"))
assert scout._refresh_hud_site_feed_once() is False
assert scout._hud_state_snapshot()["siteFeedStatus"]["responseFormat"] == "invalid_json"

session.response = Response(401, {"error": "invalid_scout_token"})
handler = Handler("/v1/site-feed/ack", {"alertId": "fixture-alert"})
scout._HudBridgeHandler.do_POST(handler)
assert handler.result[0] == 401 and handler.result[1]["error"] == "invalid_scout_token"

secret = "mscout_never_expose_this"
secret_url = f"https://user:password@example.invalid/api/mining-centers?token={secret}#fragment"
session.response = TimeoutError(f"private failure URL {secret_url}")
result = scout._fetch_hud_mining_resource(secret_url)
assert result["error"] == "network:TimeoutError"
assert result["detail"] == "Connection failed (TimeoutError)"
assert result["endpoint"] == endpoint
assert result["upstreamStatus"] is None
for private in [secret, "password", "token=", "private failure"]:
    assert private not in json.dumps(result)
session.response = Response(500, {"error": f"invalid_{secret}", "message": secret}, ray=secret)
result = scout._submit_hud_mining_request(secret_url, {})
assert result["error"] == "http_500" and not result["requestId"]
assert secret not in json.dumps(result)

scout.config.values["MongrelScoutToken"] = ""
assert scout._refresh_hud_site_feed_once() is False
assert scout._hud_state_snapshot()["siteFeedStatus"]["error"] == "scout_token_missing"
assert scout._hud_proxy_status(scout._submit_hud_mining_request(endpoint, {})) == 401
print("Scout HTTP diagnostics regression passed: statuses, error codes, JSON/HTML/schema failures, request IDs, stale feed retention, and secret redaction")

# Intelligence requires a user-local capability in addition to loopback and no Origin.
key = "c" * 64
scout._intelligence = types.SimpleNamespace(secret=key.encode(), enabled=True,
                                           request=lambda *args, **kwargs: {"count": 0})
def intel_post(payload, headers, host="127.0.0.1"):
    h = Handler("/v1/intelligence", payload)
    h.client_address = (host, 43210)
    h.headers.update({"Content-Type": "application/json", **headers})
    scout._HudBridgeHandler.do_POST(h)
    assert key not in json.dumps(h.result)
    return h.result[0]

credential = {"X-Mongrel-Intelligence":key}
assert intel_post({"action":"status"}, {}) == 403
assert intel_post({"action":"status"}, {**credential,"Origin":"http://example.invalid"}) == 403
assert intel_post({"action":"status"}, credential, "192.0.2.1") == 403
assert intel_post({"action":"status"}, credential) == 200
assert intel_post({"action":"clear"}, credential) == 400
assert intel_post({"action":"export","value":"path/to/file"}, credential) == 400
assert intel_post({"action":"export","value":"1.0.0"}, credential) == 200
print("Local intelligence access and command restrictions passed")

assert intel_post({"action":"activity","value":{"category":"travel","query":"Diaba"}}, {}) == 403
assert intel_post({"action":"activity","value":{"category":"travel","query":"Diaba"}}, credential) == 200
assert intel_post({"action":"activity","value":{"category":"invalid"}}, credential) == 400
assert intel_post({"action":"activity","value":{"path":"private"}}, credential) == 400
scout._intelligence.enabled=False
assert intel_post({"action":"activity","value":{"category":"all"}}, credential) == 409

scout._hud_state["system"]={"name":"Test","address":"123"}
scout._journal_observations_locked({"event":"Location","StarSystem":"Test","SystemAddress":123,"timestamp":"2026-12-13T00:00:00Z","Factions":[{"Name":"Mongrels","Influence":0.125},{"Name":"Unknown","Influence":2}],"SystemFaction":{"Name":"Mongrels"}},"Test","123","Fixture")
assert scout._hud_state["journalSystem"]["factions"][0]["influence"]==12.5
assert scout._hud_state["journalSystem"]["factions"][1]["influence"] is None
assert scout._hud_state["journalSystem"]["controllingFaction"]=="Mongrels"

# Session-only market backup, explicit docking/sidecar scope and pad evidence.
from datetime import datetime, timezone, timedelta
stamp=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()
later=datetime.now(timezone.utc).isoformat()
dock={"event":"Docked","StarSystem":"Diaba","SystemAddress":123,"MarketID":456,
      "StationName":"Test Port","StationType":"Orbis","LandingPads":{"Large":2},"timestamp":stamp}
market={"event":"Market","MarketID":456,"timestamp":later,
        "Items":[{"Name":"$steel_name;","Stock":50,"BuyPrice":100},{"Name":"gold","Stock":0,"BuyPrice":5}]}
query={"system":"Diaba","keys":["steel","gold"]}
scout._observe_local_market("Fixture",dock)
scout._observe_local_market("Fixture",{**market,"MarketID":789})
assert scout._local_market_rows(query)==[]
scout._observe_local_market("Fixture",market)
rows=scout._local_market_rows(query)
assert len(rows)==1 and rows[0]["stock"]==50 and rows[0]["maxLandingPadSize"]==3
assert scout._local_market_rows({**query,"system":"Sol"})==[]
assert intel_post({"action":"local_market","value":query}, {})==403
assert intel_post({"action":"local_market","value":query}, credential)==200
assert intel_post({"action":"local_market","value":{"system":"Diaba","keys":["../file"]}}, credential)==400
scout._observe_local_market("Fixture",{"event":"Undocked"})
scout._observe_local_market("Fixture",{**market,"timestamp":datetime.now(timezone.utc).isoformat(),"Items":[]})
assert len(scout._local_market_rows(query))==1
scout._observe_local_market("Fixture",dock)
scout._observe_local_market("Fixture",{**market,"timestamp":(datetime.now(timezone.utc)+timedelta(seconds=1)).isoformat(),"Items":[]})
assert scout._local_market_rows(query)==[]
scout._observe_local_market("Fixture",{**dock,"LandingPads":{}})
scout._observe_local_market("Fixture",market)
assert scout._local_market_rows(query)==[]
scout._observe_local_market("Fixture",dock)
scout._observe_local_market("Fixture",{**market,"timestamp":(datetime.now(timezone.utc)+timedelta(seconds=2)).isoformat()})
assert scout._local_market_rows(query)
scout._observe_local_market("Other",{"event":"Location"})
assert scout._local_market_rows(query)==[]
print("Local market scope, depleted stock, pad evidence and capability checks passed")

# Offline Raven requirements must never become an authoritative write/preview cache.
import tempfile
from unittest.mock import patch
raven=scout._get_raven_module()
now=datetime.now(timezone.utc)
project={"id":"fixture","name":"Fixture Port","system":"Diaba","buildType":"Orbis",
         "marketId":"123","complete":False,"need":{"steel":50},"carriers":["456"]}
live={"projects":[project],"primary":"fixture","hidden":[],"stocks":{"456":{"steel":20}},
      "updatedAt":now.isoformat(),"_deliveryPending":{"fixture":{"steel":10}}}
with tempfile.TemporaryDirectory() as folder:
    path=Path(folder)/"raven-requirements.json"
    assert raven.save_offline_requirements("Fixture",live,path)
    saved=raven.load_offline_requirements("fixture",path)
    assert saved["projects"][0]["need"]=={"steel":50}
    assert "stocks" not in saved and "carriers" not in saved["projects"][0]
    assert "_deliveryPending" not in saved and "marketId" not in saved["projects"][0]
    assert raven.load_offline_requirements("Other",path) is None
    view=raven.offline_cart_view(saved,{"updatedAt":now.isoformat(),"capacity":100,
        "items":[{"key":"steel","count":80,"missionCount":0}]})
    assert view["remaining"]==50 and view["rows"][0]["ship"]==80
    assert not view["rows"][0]["fulfilled"] and view["rows"][0]["carrierUnknown"]
    assert view["toCollect"] is None and view["collectionTrips"] is None and view["deliveryTrips"] is None
    assert view["rows"][0]["toCollect"] is None
    payload=json.loads(path.read_text())
    payload["snapshot"]["updatedAt"]=(now-timedelta(days=8)).isoformat()
    path.write_text(json.dumps(payload))
    assert raven.load_offline_requirements("Fixture",path) is None
    path.write_text("{broken")
    assert raven.load_offline_requirements("Fixture",path) is None
    assert raven.save_offline_requirements("Fixture",live,path)

    class ImmediateThread:
        def __init__(self,target,**kwargs): self.target=target
        def start(self): self.target()

    scout.config.set(scout.KEY_RAVEN_ENABLED,1)
    scout._raven_owner=""
    scout._raven_cache=None
    scout._raven_preview=None
    scout._raven_refreshing=False
    scout._raven_report_running=False
    with patch.object(raven,"_offline_path",return_value=path), \
            patch.object(scout.threading,"Thread",ImmediateThread), \
            patch.object(raven.RavenClient,"snapshot",side_effect=raven.RavenSyncError("Network or TLS connection failed")):
        restored=scout._raven_snapshot({"commander":"Fixture"})
        assert restored["offlineSnapshot"] and restored["stale"] and not restored["connected"]
        assert restored["remaining"]==50 and not restored["deliveryPending"]
        assert scout._raven_cache is None and scout._raven_preview is None
        other=scout._raven_snapshot({"commander":"Other"})
        assert not other.get("offlineSnapshot") and not other["projects"]
        restored=scout._raven_snapshot({"commander":"Fixture"})
        assert restored["offlineSnapshot"]
    empty={**live,"projects":[],"primary":"","stocks":{}}
    with patch.object(raven,"_offline_path",return_value=path), \
            patch.object(scout.threading,"Thread",ImmediateThread), \
            patch.object(raven.RavenClient,"snapshot",return_value=empty):
        scout._raven_refresh("Fixture",force=True)
        recovered=scout._raven_snapshot({"commander":"Fixture"})
        assert recovered["connected"] and not recovered["offlineSnapshot"] and not recovered["projects"]
        assert raven.load_offline_requirements("Fixture",path)["projects"]==[]
        assert scout._raven_offline is None
    scout.config.set(scout.KEY_RAVEN_ENABLED,0)
print("Offline Raven restart, owner isolation, expiry, corrupt file and live recovery passed")

# Saved squadron reference is a separate projection, not an actionable feed.
scout.config.set(scout.KEY_TOKEN,"mscout_fixture_only")
scout._saved_squadron_reference=None
stamp=datetime.now(timezone.utc).isoformat()
scope=scout._squadron_scope("Fixture",scout._hud_site_feed_endpoint(),"mscout_fixture_only")
payload={"generatedAt":stamp,"mission":{"orders":[{"id":"private-order-id","system":"Diaba","task":"Trade","priority":"High","progress":{"current":100}}],
    "attention":[{"system":"Diaba","influence":25.5,"alerts":["Watch influence"]}]},
    "alerts":[{"id":"private-alert-id","type":"faction","title":"Watch","detail":"Prior report","acknowledged":False}],
    "navigationRoute":{"autoCopy":True},"rewards":{"balance":1000}}
scout._save_squadron_reference(payload,scope)
scout._saved_squadron_reference=None
saved=scout._saved_squadron_view({"commander":"Fixture"})
assert saved["readOnly"] and saved["orders"][0]["task"]=="Trade"
assert saved["watch"][0]["influence"]==25.5 and saved["alerts"][0]["title"]=="Watch"
raw=scout.config.get_str(scout.KEY_SAVED_SQUADRON)
assert all(x not in raw for x in ("private-order-id","private-alert-id","mscout_fixture_only","navigationRoute","rewards","progress"))
assert scout._saved_squadron_view({"commander":"Other"}) is None
scout.config.set(scout.KEY_TOKEN,"changed")
assert scout._saved_squadron_view({"commander":"Fixture"}) is None
scout.config.set(scout.KEY_TOKEN,"mscout_fixture_only")
expired=json.loads(raw)
expired["generatedAt"]=(datetime.now(timezone.utc)-timedelta(days=3)).isoformat()
scout.config.set(scout.KEY_SAVED_SQUADRON,json.dumps(expired))
scout._saved_squadron_reference=None
assert scout._saved_squadron_view({"commander":"Fixture"}) is None
scout.config.set(scout.KEY_SAVED_SQUADRON,"{broken")
scout._saved_squadron_reference=None
assert scout._saved_squadron_view({"commander":"Fixture"}) is None
print("Saved squadron reference projection, identity, expiry and restart checks passed")

# Deterministic clock: no network, sleep, extra polls or writes.
assert [scout._site_read_delay(n,{}) for n in range(7)] == [30,60,120,240,480,600,600]
assert scout._site_read_delay(1,{"errorCode":"1102"})==300
assert scout._site_read_delay(1,{"upstreamStatus":429})==300
assert scout._manifest_compatibility_failure({"upstreamStatus":404})
assert not scout._manifest_compatibility_failure({"upstreamStatus":503})
class LoopClock:
    def __init__(self): self.now=1000
    def monotonic(self): return self.now
    def time(self): return self.now
    def is_set(self): return self.now>1420
    def wait(self,seconds):
        assert seconds==30
        self.now+=seconds
        return self.is_set()
clock=LoopClock()
calls=[]
def full():
    calls.append(("full",clock.now))
    scout._set_site_feed_status(ok=True)
    return True
def manifest():
    calls.append(("manifest",clock.now))
    if clock.now==1030:
        return {"ok":False,"upstreamStatus":503,"errorCode":"1102","error":"1102"}
    return {"ok":True,"manifest":{"channels":{"orders":"1"}}}
with patch.object(scout.time,"monotonic",clock.monotonic), \
     patch.object(scout.time,"time",clock.time), \
     patch.object(scout,"_hud_site_feed_stop",clock), \
     patch.object(scout,"_refresh_hud_site_feed_once",full), \
     patch.object(scout,"_refresh_hud_site_manifest_once",manifest), \
     patch.object(scout,"_schedule_optional_scout_link_upload") as link:
    scout._hud_site_feed_loop()
assert calls[:5]==[("full",1000),("manifest",1000),("manifest",1030),("full",1330),("manifest",1330)],calls
assert ("full",1030) not in calls
assert calls[5]==("manifest",1360)
assert scout._hud_state["siteFeedStatus"]["retryDelaySeconds"] is None
assert link.call_count==15
print("Read-only backoff, resource-limit suppression and healthy recovery passed")

# Automatic Raven read backoff preserves explicit refresh and resets on success.
assert [scout._raven_read_delay(n) for n in range(6)]==[45,90,180,360,600,600]
scout.config.set(scout.KEY_RAVEN_ENABLED,1)
scout._raven_owner=""
scout._raven_refreshing=False
scout._raven_report_running=False
with tempfile.TemporaryDirectory() as folder:
    with patch.object(raven,"_offline_path",return_value=Path(folder)/"raven.json"), \
         patch.object(scout.threading,"Thread",ImmediateThread), \
         patch.object(raven.RavenClient,"snapshot",side_effect=raven.RavenSyncError("Network or TLS connection failed")) as read:
        scout._raven_refresh("Recovery Fixture")
        assert scout._raven_read_failures==1
        scout._raven_refresh("Recovery Fixture")
        assert read.call_count==1
        scout._raven_refresh("Recovery Fixture",force=True)
        assert read.call_count==2 and scout._raven_read_failures==2
    with patch.object(raven,"_offline_path",return_value=Path(folder)/"raven.json"), \
         patch.object(scout.threading,"Thread",ImmediateThread), \
         patch.object(raven.RavenClient,"snapshot",return_value=empty):
        scout._raven_refresh("Recovery Fixture",force=True)
        assert scout._raven_read_failures==0 and scout._raven_read_retry_at==0
scout.config.set(scout.KEY_RAVEN_ENABLED,0)
print("Automatic Raven backoff and explicit read recovery passed")
