from __future__ import annotations

import io
import json
import sys
import tempfile
import types
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.modules.setdefault("tkinter", types.ModuleType("tkinter"))
sys.path.insert(0, str(ROOT / "downloads" / "mongrel-hud"))
import mongrel_hud as hud


class Response(io.BytesIO):
    def __init__(self, payload, status=200):
        super().__init__(json.dumps(payload).encode())
        self.status = status


def bridge_failure(url, status=502, upstream=500, code="cloudflare_1102"):
    headers = Message()
    headers["Content-Type"] = "application/json"
    payload = {
        "ok": False, "error": code, "errorCode": code,
        "endpoint": "https://user:private@ten16-archive.pages.dev/api/mining-centers?token=private",
        "upstreamStatus": upstream, "requestId": "a0123456789bcdef-ORD", "responseFormat": "json",
        "detail": "private database detail mscout_private_do_not_show",
    }
    return urllib.error.HTTPError(url, status, "Bad Gateway", headers, io.BytesIO(json.dumps(payload).encode()))


CENTER = {"id": 91, "body": "7b", "signal": 10, "latitude": -22.77, "longitude": -98.81, "systemName": hud.TEN16_SYSTEM, "systemAddress": hud.TEN16_ID64}
STATE = {
    "system": {"name": hud.TEN16_SYSTEM, "address": hud.TEN16_ID64, "starPos": [0, 0, 0]},
    "status": {"bodyName": hud.TEN16_SYSTEM + " 7 b", "latitude": -22.77, "longitude": -98.81, "planetRadius": 1234567},
}


class HudDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.temp.cleanup)
        for name in ("_mining_sync_loop", "_warm_ocr"):
            mock = patch.object(hud.MongrelHudApp, name, lambda self: None)
            mock.start()
            self.addCleanup(mock.stop)
        self.app = hud.MongrelHudApp(hud.LocalStore(Path(self.temp.name) / "state.json"), "")
        self.app.snapshot = hud.ScoutSnapshot(json.loads(json.dumps(STATE)), True, "")

    def test_material_inventory_is_paired_read_only_and_session_matched(self):
        scout={"source":"standalone-scout-hud-compatibility","commander":"Synthetic",
               "sessionId":"a"*32,"supportedCapabilities":["materialInventory"]}
        self.app.snapshot=hud.ScoutSnapshot(scout,True,"")
        material={"status":"ready","rows":[{"key":"iron","count":5}]}
        response={"ok":True,"sessionId":scout["sessionId"],"inventory":material}
        handler=object.__new__(hud.make_handler(self.app))
        handler.path="/api/material-inventory"
        sent=[];handler.send_json=lambda payload,status=200:sent.append((payload,status))
        handler.authorized=lambda:False
        with patch.object(hud.urllib.request,"urlopen",return_value=Response(response)) as req:
            handler.do_GET()
            self.assertEqual(sent.pop()[1],401);req.assert_not_called()
            handler.authorized=lambda:True
            handler.do_GET()
            self.assertEqual(sent.pop(),(response,200))
            self.assertEqual(req.call_args.args[0],hud.SCOUT_MATERIALS_URL)
        with patch.object(hud.urllib.request,"urlopen",return_value=Response({**response,"sessionId":"b"*32})):
            self.assertFalse(self.app.material_inventory()["ok"])
        def changed(*args,**kwargs):
            self.app.snapshot=hud.ScoutSnapshot({**scout,"commander":"Other"},True,"")
            return Response(response)
        with patch.object(hud.urllib.request,"urlopen",side_effect=changed):
            self.assertFalse(self.app.material_inventory()["ok"])
        self.app.snapshot=hud.ScoutSnapshot(scout,False,"")
        with patch.object(hud.urllib.request,"urlopen") as req:
            self.assertFalse(self.app.material_inventory()["ok"]);req.assert_not_called()
        handler.path="/api/material-inventory?scope=anything"
        handler.do_GET();self.assertEqual(sent.pop()[1],400)

    def test_engineering_trip_is_paired_read_only_and_session_matched(self):
        scout={"source":"standalone-scout-hud-compatibility","commander":"Synthetic",
               "sessionId":"a"*32,"supportedCapabilities":["engineeringTrip"]}
        self.app.snapshot=hud.ScoutSnapshot(scout,True,"")
        trip={"status":"active","name":"Test itinerary","unitsDone":1,"unitsTotal":3}
        response={"ok":True,"sessionId":scout["sessionId"],"trip":trip}
        handler=object.__new__(hud.make_handler(self.app));handler.path="/api/engineering-trip"
        sent=[];handler.send_json=lambda payload,status=200:sent.append((payload,status))
        handler.authorized=lambda:False
        with patch.object(hud.urllib.request,"urlopen",return_value=Response(response)) as req:
            handler.do_GET();self.assertEqual(sent.pop()[1],401);req.assert_not_called()
            handler.authorized=lambda:True
            handler.do_GET();self.assertEqual(sent.pop(),(response,200))
            self.assertEqual(req.call_args.args[0],hud.SCOUT_ENGINEERING_TRIP_URL)
        with patch.object(hud.urllib.request,"urlopen",return_value=Response({**response,"sessionId":"b"*32})):
            self.assertFalse(self.app.engineering_trip()["ok"])
        def changed(*args,**kwargs):
            self.app.snapshot=hud.ScoutSnapshot({**scout,"commander":"Other"},True,"")
            return Response(response)
        with patch.object(hud.urllib.request,"urlopen",side_effect=changed):
            self.assertFalse(self.app.engineering_trip()["ok"])
        self.app.snapshot=hud.ScoutSnapshot(scout,False,"")
        with patch.object(hud.urllib.request,"urlopen") as req:
            self.assertFalse(self.app.engineering_trip()["ok"]);req.assert_not_called()
        handler.path="/api/engineering-trip?scope=anything"
        handler.do_GET();self.assertEqual(sent.pop()[1],400)

    def test_odyssey_inventory_is_paired_read_only_and_session_matched(self):
        scout={"source":"standalone-scout-hud-compatibility","commander":"Synthetic",
               "sessionId":"a"*32,"supportedCapabilities":["odysseyInventory"]}
        self.app.snapshot=hud.ScoutSnapshot(scout,True,"")
        material={"locker":{"status":"ready"},"backpack":{"status":"waiting"},"rows":[{"key":"graphene","locker":5}]}
        response={"ok":True,"sessionId":scout["sessionId"],"inventory":material}
        handler=object.__new__(hud.make_handler(self.app))
        handler.path="/api/odyssey-inventory"
        sent=[];handler.send_json=lambda payload,status=200:sent.append((payload,status))
        handler.authorized=lambda:False
        with patch.object(hud.urllib.request,"urlopen",return_value=Response(response)) as req:
            handler.do_GET()
            self.assertEqual(sent.pop()[1],401);req.assert_not_called()
            handler.authorized=lambda:True
            handler.do_GET()
            self.assertEqual(sent.pop(),(response,200))
            self.assertEqual(req.call_args.args[0],hud.SCOUT_ODYSSEY_URL)
        with patch.object(hud.urllib.request,"urlopen",return_value=Response({**response,"sessionId":"b"*32})):
            self.assertFalse(self.app.odyssey_inventory()["ok"])
        def changed(*args,**kwargs):
            self.app.snapshot=hud.ScoutSnapshot({**scout,"commander":"Other"},True,"")
            return Response(response)
        with patch.object(hud.urllib.request,"urlopen",side_effect=changed):
            self.assertFalse(self.app.odyssey_inventory()["ok"])
        self.app.snapshot=hud.ScoutSnapshot(scout,False,"")
        with patch.object(hud.urllib.request,"urlopen") as req:
            self.assertFalse(self.app.odyssey_inventory()["ok"]);req.assert_not_called()
        handler.path="/api/odyssey-inventory?scope=anything"
        handler.do_GET();self.assertEqual(sent.pop()[1],400)

    def test_material_trader_typed_query_cache_and_scope(self):
        scout={"source":"standalone-scout-hud-compatibility","commander":"Synthetic",
               "sessionId":"a"*32,"system":{"name":"Diaba","address":"123"}}
        self.app.snapshot=hud.ScoutSnapshot(scout,True,"")
        body={"kind":"Raw","radius":100,"pad":"large","sessionId":scout["sessionId"],"address":"123"}
        station={"name":"Synthetic Port","system_name":"Synthetic System","market_id":1234,
                 "type":"Coriolis Starport","material_trader":"Raw","has_large_pad":True,
                 "distance":12.5,"distance_to_arrival":300}
        with patch.object(hud,"sourcing_verified_read",return_value=json.dumps({"results":[station]}).encode()) as read:
            report=self.app.material_traders(body)
            self.assertEqual(report["rows"][0]["pad"],"Large")
            self.assertEqual(report["rows"][0]["arrival"],300)
            self.assertEqual(report["origin"],"Diaba")
            payload=json.loads(read.call_args.args[0].data)
            self.assertEqual(payload["reference_system"],"Diaba")
            self.assertEqual(payload["filters"]["material_trader"],{"value":["Raw"]})
            self.assertEqual(payload["filters"]["has_large_pad"],{"value":True})
            self.assertEqual(self.app.material_traders(body),report)
            self.assertEqual(read.call_count,1)
            with self.assertRaisesRegex(ValueError,"trader_origin_changed"):
                self.app.material_traders({**body,"address":"999"})
            with self.assertRaisesRegex(ValueError,"invalid_trader"):
                self.app.material_traders({**body,"kind":"All"})
            with self.assertRaisesRegex(ValueError,"invalid_trader"):
                self.app.material_traders({**body,"radius":True})
        normalized=hud.normalize_material_traders({"results":[
            {**station,"market_id":5,"distance":5},
            {**station,"market_id":6,"distance":2,"material_trader":"Encoded"},
            {**station,"market_id":7,"distance":3,"has_large_pad":False},
            station,station]}, "Raw",100,"large")
        self.assertEqual([row["marketId"] for row in normalized["rows"]],["5","1234"])
        self.assertTrue(normalized["partial"])
        with self.assertRaises(ValueError):
            hud.normalize_material_traders({"results":[{**station,"distance":-1}]},"Raw",100,"any")
        self.assertEqual(hud.normalize_material_traders({"results":[]},"Raw",100,"any")["rows"],[])
        def move(*args):
            self.app.snapshot=hud.ScoutSnapshot({**scout,"system":{"name":"Sol","address":"456"}},True,"")
            return {"rows":[],"partial":False,"matches":0}
        with patch.object(hud,"fetch_material_traders",side_effect=move):
            with self.assertRaisesRegex(ValueError,"trader_origin_changed"):
                self.app.material_traders({**body,"radius":50})
        self.app.snapshot=hud.ScoutSnapshot(scout,False,"")
        with patch.object(hud,"fetch_material_traders") as read:
            with self.assertRaisesRegex(ValueError,"trader_origin_unavailable"):
                self.app.material_traders(body)
            read.assert_not_called()

    def test_material_trader_route_requires_pair_and_same_origin(self):
        handler=object.__new__(hud.make_handler(self.app))
        handler.path="/api/material-traders"
        handler.json_body=lambda:{"kind":"Raw","radius":100,"pad":"any","sessionId":"a","address":"123"}
        sent=[]
        handler.send_json=lambda payload,status=200:sent.append((payload,status))
        with patch.object(self.app,"material_traders",return_value={"ok":True}) as call:
            handler.same_origin=lambda:False
            handler.authorized=lambda:True
            handler.do_POST()
            self.assertEqual(sent.pop()[1],403)
            handler.same_origin=lambda:True
            handler.authorized=lambda:False
            handler.do_POST()
            self.assertEqual(sent.pop()[1],401)
            call.assert_not_called()
            handler.authorized=lambda:True
            handler.do_POST()
            self.assertEqual(sent.pop(),({"ok":True},200))
            call.assert_called_once()

    def test_http_failure_retains_bridge_and_upstream_without_private_details(self):
        with patch.object(hud.urllib.request, "urlopen", side_effect=bridge_failure(hud.MINING_CENTERS_URL)):
            with self.assertRaises(hud.HudRequestError) as caught:
                self.app._load_mining_bridge_payload(hud.MINING_CENTERS_URL, "invalid_mining_centers_payload")
        diagnostics = caught.exception.diagnostics
        self.assertEqual(caught.exception.status, 502)
        self.assertEqual(diagnostics["bridgeStatus"], 502)
        self.assertEqual(diagnostics["upstreamStatus"], 500)
        self.assertEqual(diagnostics["endpoint"], "https://ten16-archive.pages.dev/api/mining-centers")
        self.assertEqual(diagnostics["requestId"], "a0123456789bcdef-ORD")
        self.assertEqual(diagnostics["responseFormat"], "json")
        self.assertEqual(diagnostics["errorCode"], "cloudflare_1102")
        self.assertIn("Scout HTTP 502", str(caught.exception))
        self.assertIn("upstream HTTP 500", str(caught.exception))
        self.assertNotIn("private", json.dumps(diagnostics))

    def test_non_json_and_transport_failures_have_safe_diagnostics(self):
        headers = Message()
        headers["Content-Type"] = "text/html"
        error = urllib.error.HTTPError(hud.MINING_CENTERS_URL, 500, "Failure", headers, io.BytesIO(b"<html>private token</html>"))
        with patch.object(hud.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(hud.HudRequestError) as caught:
                hud.request_scout_json(hud.MINING_CENTERS_URL, "center_read_failed")
        self.assertEqual(caught.exception.diagnostics["responseFormat"], "html")
        self.assertNotIn("private", str(caught.exception))
        with patch.object(hud.urllib.request, "urlopen", side_effect=urllib.error.URLError(TimeoutError("private credential"))):
            with self.assertRaises(hud.HudRequestError) as caught:
                hud.request_scout_json(hud.MINING_CENTERS_URL, "center_read_failed")
        self.assertEqual(caught.exception.diagnostics["errorCode"], "network:TimeoutError")
        self.assertNotIn("private", str(caught.exception))

    def test_controller_posts_keep_upstream_failure_status_and_diagnostics(self):
        handler_type=hud.make_handler(self.app)
        # Both local save operations now succeed without touching the archive.
        for path,body in (("/api/site-center",{"siteNumber":10}),("/api/deposit",{"commodity":"Platinum","rigs":1,"signal":10}),("/api/alert-ack",{"alertId":"test-alert"})):
            handler=object.__new__(handler_type);handler.path=path
            handler.same_origin=lambda:True;handler.authorized=lambda:True;handler.json_body=lambda:body
            sent=[];handler.send_json=lambda payload,status=200:sent.append((payload,status))
            with patch.object(hud.urllib.request,"urlopen",side_effect=bridge_failure("http://127.0.0.1:43857",403,403,"site_admin_required")) as upstream:
                handler.do_POST()
            payload,status=sent[0]
            if path!="/api/alert-ack":
                self.assertEqual(status,200);upstream.assert_not_called()
                row=payload["site"] if path=="/api/site-center" else payload["deposit"]["site"]
                self.assertEqual(row["storage"],"local_only")
            else:
                self.assertEqual(status,403);self.assertEqual(payload["error"],"site_admin_required")
                self.assertEqual(payload["diagnostics"]["upstreamStatus"],403)

    def test_mining_health_get_preserves_read_only_bridge_result_and_safe_failure(self):
        handler_type = hud.make_handler(self.app)
        handler = object.__new__(handler_type)
        handler.path = "/api/mining-browser/health"
        handler.authorized = lambda: True
        sent = []
        handler.send_json = lambda payload, status=200: sent.append((payload, status))
        for code in ("site_admin_required", "scout_token_missing", "tls_failed", "mining_archive_unavailable"):
            with self.subTest(code=code):
                with patch.object(hud.urllib.request, "urlopen", return_value=Response({"ok":False,"error":code,"detail":"mscout_private"})) as request:
                    handler.do_GET()
                    self.assertEqual(request.call_args.args[0].get_method(), "GET")
                payload, status = sent.pop()
                self.assertEqual(status, 502)
                self.assertEqual(payload["error"], code)
                self.assertNotIn("mscout_private", json.dumps(payload))
        health={"ok":True,"dbBound":True,"legacyReady":True,"multiSchemaReady":True,
                "sharedOffSystemReady":False,"backupVerified":None}
        with patch.object(hud.urllib.request, "urlopen", return_value=Response(health)) as request:
            handler.do_GET()
            self.assertEqual(request.call_args.args[0].get_method(), "GET")
        self.assertEqual(sent.pop(),(health,200))

    def test_cache_is_fallback_and_central_success_replaces_it(self):
        self.app.mining_centers = [dict(CENTER)]
        self.app.mining_centers_source = "central"
        def failing_centers(request, **kwargs):
            if request.full_url == hud.MINING_CENTERS_URL:
                raise bridge_failure(request.full_url)
            return Response({"ok": True, "data": []})
        with patch.object(hud.urllib.request, "urlopen", side_effect=failing_centers):
            self.app._refresh_mining_data_once()
        status = self.app.mining_status_snapshot()
        self.assertEqual(status["centersSource"], "cache")
        self.assertEqual(status["centersDiagnostics"]["upstreamStatus"], 500)
        self.assertEqual(self.app.mining_centers[0]["id"], 91)
        fresh = {**CENTER, "id": 92, "latitude": -23.0}
        def healthy(request, **kwargs):
            return Response({"ok": True, "data": [fresh] if request.full_url == hud.MINING_CENTERS_URL else []})
        with patch.object(hud.urllib.request, "urlopen", side_effect=healthy):
            self.app._refresh_mining_data_once()
        self.assertEqual(self.app.mining_status_snapshot()["centersSource"], "central")
        self.assertEqual(self.app.mining_centers[0]["id"], 92)
        restarted = hud.MongrelHudApp(hud.LocalStore(self.app.store.path), "")
        self.assertEqual(restarted.mining_status_snapshot()["centersSource"], "cache")
        self.assertEqual(restarted.mining_centers[0]["id"], 92)
        restarted.mining_centers = []
        with patch.object(hud.urllib.request, "urlopen", side_effect=healthy):
            restarted._refresh_mining_data_once()
        self.assertEqual(restarted.mining_status_snapshot()["centersSource"], "central")
        self.assertEqual(restarted.mining_centers[0]["id"], 92)

    def test_stationary_surface_capture_and_disagreement_fail_closed(self):
        # The dashboard is expired, but direct surface capture still proves
        # this unchanged location belongs to the currently qualified session.
        system={"name":"Diaba","address":"123"}
        fix={"bodyName":"Diaba A 1","systemAddress":"123","hasLatLong":True,
             "latitude":-25.2,"longitude":93.1,"planetRadius":1000000,
             "surfaceObservedAt":"2026-10-01T12:00:00Z"}
        state={"system":system,"commander":"Synthetic","sessionId":"a"*32,
               "status":None,"surfaceDisplay":fix,"surfaceMining":fix}
        self.app.snapshot=hud.ScoutSnapshot(state,True,"")
        self.app.last_scout_success_monotonic=hud.time.monotonic()
        with patch.object(self.app,"_read_scout_state",return_value=state) as read:
            report=self.app.report_deposit("Monazite",2,"Test",signal=4)
            center=self.app.set_site_center(4)
        self.assertEqual(read.call_count,2)
        self.assertEqual(self.app.controller_state()["miningStorage"],"local_only")
        self.app.snapshot=hud.ScoutSnapshot({**state,"surfaceMining":None},True,"")
        self.assertEqual(self.app.controller_state()["miningStorage"],"surface_identity_unavailable")
        self.app.snapshot=hud.ScoutSnapshot(state,True,"")
        self.assertEqual(report["site"]["body"],"Diaba A 1")
        self.assertEqual(center["latitude"],-25.2)
        self.assertEqual(len(self.app.store.data["localMiningDeposits"]),1)
        before=json.loads(json.dumps(self.app.store.data))
        for candidate in ({**state,"surfaceMining":None},
                          {**state,"surfaceMining":{**fix,"bodyName":"Diaba A 2"}},
                          {**state,"surfaceMining":{**fix,"systemAddress":"999"}},
                          {**state,"commander":"Other"},
                          {**state,"sessionId":"b"*32},
                          {**state,"system":{"name":"Elsewhere","address":"999"}}):
            with self.subTest(candidate=candidate),patch.object(self.app,"_read_scout_state",return_value=candidate):
                with self.assertRaises(ValueError):
                    self.app.report_deposit("Monazite",2,"Rejected",signal=4)
                with self.assertRaises(ValueError):
                    self.app.set_site_center(4)
                self.assertEqual(self.app.store.data,before)
        # Current direct capture can recover from a momentary display rewrite
        # without the post-save selection trying to use a now-empty snapshot.
        self.app.snapshot=hud.ScoutSnapshot({**state,"surfaceDisplay":None,"surfaceMining":None},True,"")
        with patch.object(self.app,"_read_scout_state",return_value=state):
            result=self.app.report_deposit("Rutile",1,"Recovered",signal=4)
        self.assertEqual(result["site"]["body"],fix["bodyName"])
        # Central archive writes also use the captured fix, not expired status.
        central_fix={**fix,"bodyName":hud.TEN16_SYSTEM+" 7 b","systemAddress":hud.TEN16_ID64,
                     "latitude":CENTER["latitude"],"longitude":CENTER["longitude"]}
        central={**state,"system":STATE["system"],"surfaceMining":central_fix,"surfaceDisplay":central_fix}
        self.app.snapshot=hud.ScoutSnapshot(central,True,"")
        with patch.object(self.app,"_read_scout_state",return_value=central),patch.object(hud,"request_scout_json",return_value={"ok":True,"center":CENTER}) as send:
            saved=self.app.set_site_center(10)
            send.assert_not_called()
            send.return_value={"ok":True,"status":"saved","center":CENTER}
            self.app.publish_local_mining_record("center",str(saved["id"]))
        payload=json.loads(send.call_args.args[0].data)
        self.assertEqual(payload["body"],"7b")
        self.assertEqual(payload["latitude"],CENTER["latitude"])

    def test_missing_or_invalid_canonical_center_never_becomes_shared_success(self):
        # Local save is independent of an eventually successful share.
        self.app.mining_centers=[dict(CENTER)]
        saved=self.app.set_site_center(10)
        invalid=[None,{**CENTER,"id":0},{**CENTER,"body":"8b"},{**CENTER,"signal":11},{**CENTER,"latitude":float("nan")},{**CENTER,"longitude":181}]
        for center in invalid:
            with self.subTest(center=center),patch.object(hud,"request_scout_json",return_value={"ok":True,"status":"saved","center":center}):
                with self.assertRaises(ValueError):
                    self.app.publish_local_mining_record("center",str(saved["id"]))
                self.assertNotIn("sharedStatus",self.app.store.data["localMiningCenters"][0])
                self.assertEqual(self.app.mining_centers,[dict(CENTER)])
        with patch.object(hud,"request_scout_json",return_value={"ok":True,"status":"saved","center":CENTER}):
            reply=self.app.publish_local_mining_record("center",str(saved["id"]))
        self.assertTrue(reply["shared"])
        self.assertEqual(self.app.store.data["localMiningCenters"][0]["sharedId"],91)
        self.assertEqual(self.app.store.data["localMiningCenters"][0]["id"],saved["id"])

    def test_saved_unverified_cache_survives_but_cannot_become_central_data(self):
        cached = {key: value for key, value in CENTER.items() if key not in {"systemName", "systemAddress"}}
        cached["id"] = 0
        no_id = {key: value for key, value in cached.items() if key != "id"}
        no_id["signal"] = 11
        legacy_sites = {"original-key": {"systemAddress": hud.TEN16_ID64, "body": hud.TEN16_SYSTEM + " 9 a", "siteNumber": 3, "latitude": 1.25, "longitude": -2.5}}
        self.app.store.data["miningCenters"] = [cached, no_id]
        self.app.store.data["sites"] = legacy_sites
        self.app.store.save()
        restarted = hud.MongrelHudApp(hud.LocalStore(self.app.store.path), "")
        restarted.snapshot = hud.ScoutSnapshot(json.loads(json.dumps(STATE)), True, "")
        self.assertEqual(len(restarted.mining_centers), 2)
        self.assertEqual(restarted.mining_centers[0]["latitude"], cached["latitude"])
        self.assertEqual(restarted.mining_centers[0]["systemName"], hud.TEN16_SYSTEM)
        self.assertEqual(restarted.mining_status_snapshot()["centersSource"], "cache")
        self.assertTrue(restarted.mining_status_snapshot()["centersCacheUnverified"])
        self.assertEqual(restarted.store.data["sites"], legacy_sites, 'Legacy records are not migrated or cleared')
        def invalid_central(request, **kwargs):
            return Response({"ok": True, "data": [cached] if request.full_url == hud.MINING_CENTERS_URL else []})
        with patch.object(hud.urllib.request, "urlopen", side_effect=invalid_central):
            restarted._refresh_mining_data_once()
        self.assertFalse(restarted.mining_status_snapshot()["centersOk"])
        self.assertEqual(restarted.mining_status_snapshot()["centersSource"], "cache")
        self.assertTrue(restarted.mining_status_snapshot()["centersCacheUnverified"])
        self.assertEqual(restarted.mining_centers[0]["id"], 0)
        self.assertEqual(restarted.store.data["sites"], legacy_sites)

    def test_known_system_address_is_authoritative_over_stale_display_name(self):
        known = {**CENTER, "systemName": "Earlier stored display name"}
        self.assertEqual(hud.canonical_mining_center(known)["systemName"], hud.TEN16_SYSTEM)
        def healthy(request, **kwargs):
            return Response({"ok": True, "data": [known] if request.full_url == hud.MINING_CENTERS_URL else []})
        with patch.object(hud.urllib.request, "urlopen", side_effect=healthy):
            self.app._refresh_mining_data_once()
        self.assertTrue(self.app.mining_status_snapshot()["centersOk"])
        self.assertEqual(self.app.centers_for_current_body()[0]["id"], CENTER["id"])
        for invalid in ({**CENTER, "systemAddress": "999"}, {**known, "systemAddress": ""}):
            with self.assertRaises(ValueError):
                hud.canonical_mining_center(invalid)

    def test_all_site_panels_show_failure_and_retained_data(self):
        self.app._draw_title = lambda canvas, title, scale, width: 0
        self.app._draw_text = lambda canvas, x, y, text, *args: canvas.lines.append(str(text)) or len(canvas.lines)
        self.app._draw_progress = lambda *args: None
        renderers = [self.app._render_mission_canvas, self.app._render_trade_canvas, self.app._render_scoutboard_canvas, self.app._render_scoutnearby_canvas]
        status = {"ok": False, "error": "cloudflare_1102", "upstreamStatus": 500}
        self.app.snapshot.data["siteFeedStatus"] = status
        for renderer in renderers:
            canvas = types.SimpleNamespace(lines=[], bbox=lambda item: None)
            renderer(canvas, 1)
            self.assertTrue(any("SITE FEED UNAVAILABLE" in text and "UPSTREAM HTTP 500" in text for text in canvas.lines))
            self.assertFalse(any("WAITING FOR SITE FEED" in text for text in canvas.lines))
        self.app.snapshot.data["siteFeed"] = {
            "generatedAt": "2026-10-04T01:00:00Z",
            "mission": {"orderCount": 1, "orders": [{"system": "Diaba", "task": "Win CZs"}]},
            "trade": {"activeCount": 1, "routes": [{"title": "Platinum Loop"}]},
            "scout": {"summary": {"available": 1}, "jobs": [{"system": "Miwae", "coords": [1, 0, 0]}]},
        }
        for renderer, expected in zip(renderers, ["Win CZs", "Platinum Loop", "Miwae", "Miwae"]):
            canvas = types.SimpleNamespace(lines=[], bbox=lambda item: None)
            renderer(canvas, 1)
            self.assertTrue(any("STALE SITE FEED" in text for text in canvas.lines))
            self.assertTrue(any("LAST GOOD FEED" in text for text in canvas.lines))
            self.assertTrue(any(expected in text for text in canvas.lines))
        self.app.snapshot.data["siteFeedStatus"] = {"ok": True}
        self.assertEqual(self.app.site_feed_status_lines(self.app.scout_state(), True), [])

    def test_health_reads_local_state_without_probing_services(self):
        self.app.snapshot.data.update(pluginVersion="1.14.18", updatedAt="2000-01-01T00:00:00Z",
                                      colonization={"enabled": True, "error": "HTTP 403 secret", "stale": True})
        with patch.object(hud.urllib.request, "urlopen") as network, \
                patch.object(hud, "local_intelligence", return_value={"ok": True, "result": {
                    "enabled": False, "ready": True, "count": 0}}) as local:
            result = hud.intelligence_snapshot(self.app, "status")
            components = {item["name"]: item["state"] for item in result["health"]}
            self.assertEqual(components["EDMC journal"], "stale")
            self.assertEqual(components["Raven adapter"], "authentication failed")
            self.assertEqual(components["Evidence"], "disabled")
            self.assertEqual(components["Ardent Insight"], "not configured")
            self.assertNotIn("secret", json.dumps(result))
            local.assert_called_once_with("status", None)
            local.reset_mock()
            self.app.snapshot.data["pluginVersion"] = "1.14.17"
            self.assertEqual(hud.intelligence_snapshot(self.app, "export")["problem"], "incompatible")
            self.app.snapshot.connected = False
            self.assertEqual(hud.intelligence_snapshot(self.app, "status")["problem"], "disconnected")
            local.assert_not_called()
            network.assert_not_called()

    def test_health_failure_classes_and_last_success(self):
        for exc, label in [(TimeoutError(), "timeout"), (urllib.error.URLError(TimeoutError()), "timeout"),
                           (hud.ssl.SSLCertVerificationError("private"), "TLS validation failed"),
                           (bridge_failure("local",401), "authentication failed"),
                           (bridge_failure("local",429), "rate limited"),
                           (bridge_failure("local",503), "unavailable"),
                           (ValueError(), "invalid response")]:
            self.assertEqual(hud.failure_kind(exc), label)
        with patch.dict(hud._provider_health, {}, clear=True):
            hud.note_provider("Spansh")
            success = hud._provider_health["Spansh"]["last"]
            hud.note_provider("Spansh", TimeoutError("private"))
            self.assertEqual(hud._provider_health["Spansh"]["last"], success)
            self.assertEqual(hud._provider_health["Spansh"]["state"], "timeout")
            self.assertNotIn("private", json.dumps(hud._provider_health))

    def test_intelligence_requires_pairing_and_same_origin(self):
        handler_type = hud.make_handler(self.app)
        self.app.snapshot.data["pluginVersion"] = "1.14.18"
        for paired, same, action, expected in [(False, True, "status", 401), (True, False, "export", 403),
                                              (True, True, "clear", 400), (True, True, "remember", 400),
                                              (True, True, "recall", 400), (True, True, "export", 200)]:
            handler = object.__new__(handler_type)
            handler.path = "/api/intelligence"
            handler.same_origin = lambda: same
            handler.authorized = lambda: paired
            handler.json_body = lambda: {"action": action, "value": "private", "path": "/anything"}
            sent = []
            handler.send_json = lambda payload, status=200: sent.append((status, payload))
            with patch.object(hud, "local_intelligence", return_value={"ok": True, "result": {}}) as local:
                handler.do_POST()
                self.assertEqual(sent[0][0], expected)
                if expected == 200:
                    self.assertEqual(local.call_args_list[0].args, ("export", hud.APP_VERSION))
                    self.assertNotIn("private", json.dumps(sent))
                else:
                    local.assert_not_called()

    def test_activity_requires_pairing_and_local_capability(self):
        self.app.snapshot.data["pluginVersion"]="1.14.21"
        handler_type=hud.make_handler(self.app)
        for paired,same,body,expected in [(False,True,{},401),(True,False,{},403),(True,True,{"path":"private"},400),(True,True,{"category":"travel","query":"Diaba"},200)]:
            handler=object.__new__(handler_type)
            handler.path="/api/activity-log"
            handler.same_origin=lambda:same
            handler.authorized=lambda:paired
            handler.json_body=lambda:body
            sent=[]
            handler.send_json=lambda payload,status=200:sent.append((status,payload))
            with patch.object(hud,"local_intelligence",return_value={"ok":True,"result":{"rows":[]}}) as local:
                handler.do_POST()
                self.assertEqual(sent[0][0],expected)
                if expected==200:
                    local.assert_called_once_with("activity",body)
                else:
                    local.assert_not_called()
        self.app.snapshot.connected=False
        with patch.object(hud,"local_intelligence") as local:
            self.assertEqual(hud.activity_snapshot(self.app,{})["problem"],"disconnected")
            local.assert_not_called()

    def test_display_only_persistent_fallback(self):
        self.app.snapshot.data.update(pluginVersion="1.14.18", system={"name":"Test", "address":"123"})
        saved = {}
        def channel(action, value):
            if action == "remember":
                saved.update(json.loads(json.dumps(value)))
            return {"ok": True, "result": saved.copy()}
        directory = {"address": "123", "name": "Test", "stations": [{"economies":[{"percent":125.3}]}]}
        with patch.object(hud, "fetch_display_system", side_effect=[directory, TimeoutError(), TimeoutError()]) as fetch, \
                patch.object(hud, "local_intelligence", side_effect=channel) as local, patch.object(hud,"cached_display_vault",return_value=(None,"waiting")):
            result = self.app.data_display()
            local.assert_called_once_with("remember", result)
            self.app.data_display_cache.clear()  # Simulate a cold HUD.
            stale = self.app.data_display()
            self.assertEqual(stale["status"], "stale")
            self.assertEqual(stale["data"], directory)
            self.assertEqual(stale["fetchedAt"], result["fetchedAt"])
            self.assertEqual(self.app.data_display(), stale)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(self.app.sourcing_cache, {})
            self.assertNotIn("navigation", self.app.snapshot.data)
            self.app.snapshot.data["system"] = {"name": "Different", "address": "123"}
            self.assertEqual(self.app.data_display()["status"], "unavailable")

    def test_cold_directory_local_evidence(self):
        stamp="2026-12-13T00:00:00Z"
        scope={"system":"Test","address":"123","timestamp":stamp}
        self.app.snapshot.data.update(pluginVersion="1.14.22",system={"name":"Test","address":"123"},
            journalSystem={**scope,"population":0,"factions":[{"name":"Mongrels","influence":12.5}]},
            journalStation={**scope,"name":"Port","marketId":"345","services":["Repair"],"type":"Orbis"},
            exploration={"system":{"name":"Test","address":"123"},"bodies":[{"name":"Test A","bodyId":"1","personallyScanned":True,"planetClass":"Water world","lastDataAcquiredAt":stamp},
                       {"name":"External","bodyId":"2","scanType":"External"}]})
        with patch.object(hud,"fetch_display_system",side_effect=TimeoutError()) as fetch, patch.object(hud,"local_intelligence",return_value={"ok":True,"result":None}) as local, patch.object(hud,"cached_display_vault",return_value=(None,"waiting")):
            result=self.app.data_display()
            self.assertEqual(result["status"],"local")
            self.assertTrue(result["data"]["partial"])
            self.assertEqual(result["data"]["factions"][0]["influence"],12.5)
            self.assertEqual(result["data"]["stations"][0]["services"],["Repair"])
            self.assertEqual([b["name"] for b in result["data"]["bodies"]],["Test A"])
            self.assertIsNone(result["fetchedAt"])
            self.assertEqual(fetch.call_count,1)
            self.assertTrue(all(c.args[0]=="recall" for c in local.call_args_list))
            self.app.snapshot.data.pop("journalStation")
            self.assertEqual(self.app.data_display()["data"]["stations"],[])
            self.assertEqual(fetch.call_count,1)
            self.app.snapshot.data["system"]={"name":"Elsewhere","address":"999"}
            self.assertEqual(self.app.data_display()["status"],"unavailable")
            self.app.snapshot.data["status"]={"destination":{"name":"Test","systemAddress":"123"}}
            self.assertIsNone(self.app.data_display(target=True)["data"])
            self.app.snapshot.data["system"]={"name":"Test","address":"123"}
            self.app.snapshot.data["status"]={"destination":{"name":"Remote","systemAddress":"555"}}
            self.assertEqual(self.app.data_display(target=True)["status"],"unavailable")

    def test_date_aware_bgs_vault_and_local(self):
        from datetime import datetime, timezone, timedelta
        now=datetime.now(timezone.utc)
        old=(now-timedelta(days=6)).isoformat()
        recent=(now-timedelta(days=1)).isoformat()
        latest=(now-timedelta(minutes=5)).isoformat()
        address="9007199254740993"
        base={"id64":address,"name":"Test","population":6256103320,"date":old,
              "timestamps":{"factions":old},"factions":[{"name":"Mongrels","influence":.67},{"name":"Other","influence":.33}],
              "stations":[{"name":"Port","type":"Orbis","marketId":123}]}
        spansh=hud.display_system_dump(base,"Test",address)
        def node(name,inf):
            return {"updatedAt":recent,"influence":inf,"activeStates":["Boom"],"pendingStates":[],
                    "recoveringStates":[],"faction":{"name":name,"government":"Democracy","allegiance":"Independent"}}
        raw={"data":{"systemBySystemAddress":{"systemAddress":address,"name":"Test","population":"6350000000",
             "security":"HighCriminal","updatedAt":recent,"factionStates":{"totalCount":2,
             "nodes":[node("Mongrels",.715),node("Other",.285)]}}}}
        vault=hud.normalize_vault_bgs(raw,"Test",address)
        merged=hud.merge_display_bgs(spansh,vault)
        self.assertEqual(merged["population"],6350000000)
        self.assertEqual(merged["factions"][0]["influence"],71.5)
        self.assertEqual(merged["bgsFields"]["population"]["source"],"EliteHub Vault")
        self.assertEqual(merged["stations"],spansh["stations"])
        self.assertEqual(hud.merge_display_bgs(merged,spansh)["population"],6350000000)
        for n,a in [("Wrong",address),("Test","9007199254740992")]:
            with self.assertRaises(ValueError):
                hud.normalize_vault_bgs(raw,n,a)
        self.assertEqual(hud.merge_display_bgs(spansh,{**vault,"updatedAt":(now+timedelta(days=1)).isoformat()})["population"],6256103320)
        raw["data"]["systemBySystemAddress"]["factionStates"]["totalCount"]=3
        partial=hud.normalize_vault_bgs(raw,"Test",address)
        self.assertEqual(hud.merge_display_bgs(spansh,partial)["factions"],spansh["factions"])
        self.app.snapshot.data.update(pluginVersion="1.14.18", system={"name":"Test","address":address},
            journalSystem={"system":"Test","address":address,"timestamp":latest,"population":6400000000,
                           "factions":[{"name":"Mongrels","influence":75,"states":["Boom"]},{"name":"Other","influence":25}]})
        saved={}
        def channel(action,value):
            if action=="remember":saved.update(value)
            return {"ok":True,"result":None}
        with patch.object(hud,"fetch_display_system",return_value=spansh) as fetch, patch.object(hud,"cached_display_vault",return_value=(vault,"available")) as crosscheck, patch.object(hud,"local_intelligence",side_effect=channel):
            response=self.app.data_display()
            self.assertEqual(response["data"]["population"],6400000000)
            self.assertEqual(response["data"]["factions"][0]["states"],["Boom"])
            self.assertEqual(response["data"]["bgsFields"]["population"]["source"],"Local journal")
            self.assertEqual(saved["data"]["population"],6350000000)
            self.app.snapshot.data["journalSystem"]["population"]=6410000000
            self.assertEqual(self.app.data_display()["data"]["population"],6410000000)
            self.app.snapshot.data["journalSystem"]["timestamp"]=old
            self.assertEqual(self.app.data_display()["data"]["population"],6350000000)
            fetch.assert_called_once()
            crosscheck.assert_called_once()
            self.app.snapshot.data["journalSystem"]["timestamp"]=latest
            self.app.snapshot.data["journalSystem"]["population"]=0
            self.assertEqual(self.app.data_display()["data"]["population"],0)

    def test_vault_backoff_and_partial_fallback(self):
        from datetime import datetime, timezone
        stamp=datetime.now(timezone.utc).isoformat()
        vault={"name":"Test","address":"123","source":"EliteHub Vault","population":99,
               "partial":True,"updatedAt":stamp,"stations":[],"bodies":[],"factions":[]}
        self.app.snapshot.data.update(system={"name":"Test","address":"123"})
        with patch.object(hud,"fetch_display_system",side_effect=TimeoutError()), patch.object(hud,"fetch_display_vault",side_effect=[vault,TimeoutError()]) as fetch:
            first=self.app.data_display()
            self.assertEqual(first["source"],"EliteHub Vault")
            self.assertEqual(first["data"]["population"],99)
            self.assertTrue(first["data"]["partial"])
            self.assertEqual(self.app.data_display(),first)
            fetch.assert_called_once()
            self.app.data_display_cache.clear()
            self.assertEqual(self.app.data_display()["data"]["population"],99)
            fetch.assert_called_once()
            self.assertEqual(hud.cached_display_vault(self.app,"Other","456"),(None,"waiting"))
            self.app.data_display_vault_attempt-=901
            self.app.data_display_vault_cache[("123","test")]["attempt"]-=901
            data,status=hud.cached_display_vault(self.app,"Test","123")
            self.assertEqual(status,"cached")
            self.assertEqual(data["population"],99)
            self.assertEqual(fetch.call_count,2)

    def test_historical_market_fallback_never_enters_plan(self):
        from datetime import datetime, timezone, timedelta
        now=datetime.now(timezone.utc)
        request={"system":"Diaba","radius":50,"pad":3,"days":1,
                 "needs":{"steel":{"name":"Steel","quantity":10},"gold":{"name":"Gold","quantity":10}}}
        row={"commodityName":"steel","systemName":"Diaba","systemAddress":"123",
             "stationName":"Test Port","stationType":"Orbis","marketId":"456","maxLandingPadSize":3,
             "updatedAt":now.isoformat(),"stock":20,"buyPrice":100}
        invalid=[{**row,"marketId":"457","systemName":"Sol"},
                 {**row,"marketId":"458","maxLandingPadSize":2},
                 {**row,"marketId":"459","updatedAt":(now-timedelta(days=2)).isoformat()},
                 {**row,"marketId":"460","commodityName":"gold"},
                 {**row,"marketId":"461","stationType":"FleetCarrier"}]
        with patch.object(hud,"local_intelligence",return_value={"ok":True,"result":[row,*invalid]}) as local, \
                patch.object(hud,"sourcing_collection_plan") as plan:
            self.assertEqual(hud.historical_sourcing(request,[]),[])
            local.assert_not_called()
            result=hud.historical_sourcing(request,["steel"])
            local.assert_called_once_with("local_market",{"system":"Diaba","keys":["steel"]})
            self.assertEqual(len(result),1)
            self.assertEqual(result[0]["materials"][0]["provider"],"Local Scout observation")
            self.assertNotIn("planOrder",result[0])
            plan.assert_not_called()
        with patch.object(hud,"local_intelligence",return_value={"error":"incompatible"}):
            self.assertEqual(hud.historical_sourcing(request,["steel"]),[])

    def test_saved_raven_requirements_cannot_drive_sourcing(self):
        with self.assertRaisesRegex(ValueError,"raven_requirements_unverified"):
            hud.sourcing_request({"colonization":{"enabled":True,"offlineSnapshot":True,
                "projects":[{"system":"Diaba"}],"rows":[{"key":"steel","need":50}]}},
                {"reference":"project","system":"Diaba"})

    def test_loopback_capability_stays_local(self):
        key = "a"*64
        root = Path(self.temp.name) / "MongrelScout"
        root.mkdir()
        (root / "intelligence.key").write_text(key)
        with patch.dict(hud.os.environ, {"LOCALAPPDATA": self.temp.name}), \
                patch.object(hud.http.client, "HTTPConnection") as client, \
                patch.object(hud.urllib.request, "urlopen") as network:
            conn = client.return_value
            conn.getresponse.return_value = Response({"ok": True, "result": {"count": 0}})
            result = hud.local_intelligence("status")
            self.assertEqual(result["result"]["count"], 0)
            self.assertNotIn(key, json.dumps(result))
            self.assertEqual(client.call_args.args, ("127.0.0.1", 43857))
            self.assertEqual(conn.request.call_args.args, ("POST", "/v1/intelligence"))
            self.assertEqual(conn.request.call_args.kwargs["headers"]["X-Mongrel-Intelligence"], key)
            conn.getresponse.return_value = Response({}, 302)
            self.assertEqual(hud.local_intelligence("status")["error"], "unavailable")
            self.assertEqual(conn.request.call_count, 2)
            network.assert_not_called()

    def test_carrier_replayed_arrival_does_not_advance_loop(self):
        from datetime import datetime, timezone, timedelta
        now=datetime.now(timezone.utc)
        route={"id":"12345678-1234-1234-1234-123456789abc","routeType":"fleet_carrier",
               "status":"ready","source":"Sol","destination":"Diaba",
               "waypoints":[{"system":"Sol","distance":0,"fuelUsed":0,"fuelInTank":1000},
                            {"system":"Diaba","distance":120,"fuelUsed":30,"fuelInTank":970},
                            {"system":"Sol","distance":120,"fuelUsed":30,"fuelInTank":940},
                            {"system":"Diaba","distance":120,"fuelUsed":30,"fuelInTank":910}]}
        journey=hud._carrier_journey_create(route,"12345",now-timedelta(minutes=10))
        self.app.store.data["carrierJourney"]=journey
        def arrival(name,stamp):
            self.app._observe_carrier_journey_event({"type":"carrier.jump","marketId":"12345",
                "system":name,"timestamp":stamp.isoformat()})
        first=now-timedelta(minutes=5)
        arrival("Diaba",first)
        arrival("Sol",now-timedelta(minutes=2))
        self.assertEqual(journey["completedIndex"],2)
        arrival("Diaba",first)
        self.assertEqual(journey["completedIndex"],2)
        arrival("Diaba",now)
        self.assertEqual(journey["status"],"completed")

    def test_shared_mining_reference_survives_restart_without_navigation(self):
        import time
        row={"id":321,"systemName":hud.TEN16_SYSTEM,"systemAddress":hud.TEN16_ID64,
             "body":"7 b","commodity":"Gold","signal":10,"latitude":-22.77,
             "longitude":-98.81,"rigs":5,"notes":"not retained"}
        self.app._remember_mining_reference(hud.TEN16_ID64,hud.TEN16_SYSTEM,[
            row,{**row,"id":322,"latitude":91},{**row,"id":323,"systemAddress":"123"},
            {**row,"id":324,"body":"Wrong system 1 a"}])
        restored=hud.LocalStore(self.app.store.path)
        entries=restored.data["sharedMiningReference"]
        self.assertEqual(len(entries[hud.TEN16_ID64]["rows"]),1)
        self.assertNotIn("notes",entries[hud.TEN16_ID64]["rows"][0])
        self.app.store=restored
        self.app.mining_sites=[]
        self.app.mining_status={"ok":False,"depositsOk":False}
        data=self.app.browse_mining_system(hud.TEN16_ID64)
        self.assertEqual(data["historicalDeposits"][0]["id"],321)
        self.assertFalse(data["deposits"])
        self.assertTrue(data["historicalRetrievedAt"])
        with self.assertRaisesRegex(ValueError,"mining_location_not_found"):
            self.app.navigate_mining_browser_result(hud.TEN16_ID64,"deposit","321")
        self.assertIsNone(self.app.store.data.get("miningBrowserPendingNavigation"))
        entries[hud.TEN16_ID64]["retrievedAt"]=time.time()-hud.MINING_REFERENCE_AGE-1
        self.assertFalse(self.app.browse_mining_system(hud.TEN16_ID64)["historicalDeposits"])
        self.app._remember_mining_reference(hud.TEN16_ID64,hud.TEN16_SYSTEM,[row])
        self.app._remember_mining_reference(hud.TEN16_ID64,hud.TEN16_SYSTEM,[])
        self.assertFalse(self.app.browse_mining_system(hud.TEN16_ID64)["historicalDeposits"])

    def test_invalid_mining_payload_preserves_reference_and_live_scope(self):
        row={"id":321,"systemName":hud.TEN16_SYSTEM,"systemAddress":hud.TEN16_ID64,
             "body":"7 b","commodity":"Gold","signal":10,"latitude":-22.77,
             "longitude":-98.81,"rigs":5}
        self.app._remember_mining_reference(hud.TEN16_ID64,hud.TEN16_SYSTEM,[row])
        wrong={**row,"systemAddress":"123"}
        self.app._remember_mining_reference(hud.TEN16_ID64,hud.TEN16_SYSTEM,[wrong])
        self.assertEqual(self.app.store.data["sharedMiningReference"][hud.TEN16_ID64]["rows"][0]["id"],321)
        self.app.mining_sites=[row]
        for invalid in ([wrong],[{**row,"latitude":91}],[None]):
            with patch.object(self.app,"_load_mining_bridge_payload",return_value=invalid):
                self.app._refresh_mining_data_once(deposits_due=True,centers_due=False)
            self.assertFalse(self.app.mining_status["depositsOk"])
            self.assertEqual(self.app.mining_sites,[row])
        with patch.object(self.app,"_load_mining_bridge_payload",return_value=[wrong,row]):
            self.app._refresh_mining_data_once(deposits_due=True,centers_due=False)
        self.assertTrue(self.app.mining_status["depositsOk"])
        self.assertEqual(len(self.app.mining_sites),1)
        with patch.object(self.app,"_load_mining_bridge_payload",return_value=[]):
            self.app._refresh_mining_data_once(deposits_due=True,centers_due=False)
        self.assertTrue(self.app.mining_status["depositsOk"])
        self.assertEqual(self.app.mining_sites,[])
        self.assertNotIn(hud.TEN16_ID64,self.app.store.data["sharedMiningReference"])

    def test_off_system_mining_reference_remains_in_catalog(self):
        row={"id":2000000001,"systemName":"Diaba","systemAddress":"123",
             "body":"Diaba 1 a","commodity":"Gold","signal":3,"latitude":1.0,"longitude":2.0}
        self.app._remember_mining_reference("123","Diaba",[row])
        self.assertIn({"systemAddress":"123","systemName":"Diaba"},self.app.mining_browser_catalog()["systems"])
        with patch.object(self.app,"_load_mining_bridge_payload",side_effect=OSError("offline")):
            report=self.app.browse_mining_system("123")
            self.assertEqual(report["historicalDeposits"][0]["id"],row["id"])
            self.assertFalse(report["deposits"])
        with patch.object(self.app,"_load_mining_bridge_payload",return_value=[{**row,"systemAddress":"456"}]):
            report=self.app.browse_mining_system("123")
            self.assertEqual(report["historicalDeposits"][0]["id"],row["id"])
            self.assertFalse(report["deposits"])
            self.assertTrue(report["warning"])
        with patch.object(self.app,"_load_mining_bridge_payload",return_value=[]):
            report=self.app.browse_mining_system("123")
            self.assertFalse(report["historicalDeposits"])

    def test_passive_connection_health_distinguishes_age_and_failure(self):
        from datetime import datetime, timezone
        now = 1800000000
        stamp = datetime.fromtimestamp(now-30, timezone.utc).isoformat()
        old = datetime.fromtimestamp(now-3600, timezone.utc).isoformat()
        state = {"siteFeedStatus":{"ok":False,"updatedAt":stamp,"errorCode":"1102","upstreamStatus":503},
                 "savedSquadron":{"generatedAt":old}}
        self.app.mining_status={"depositsOk":True,"centersOk":False,"updatedAt":stamp,"centersSource":"cache"}
        self.app.sourcing_job={"status":"complete","completedAt":old,"failedQueries":[]}
        rows={r["name"]:r for r in hud.connection_health(self.app,state,True,now)}
        self.assertEqual(rows["Cloudflare upstream"]["state"],"unavailable")
        self.assertIn("not a global outage",rows["Cloudflare upstream"]["detail"])
        self.assertEqual(rows["Squadron website feed"]["state"],"unavailable")
        self.assertEqual(rows["Shared mining deposits"]["state"],"connected")
        self.assertEqual(rows["Shared mining centers"]["state"],"unavailable")
        self.assertEqual(rows["Spansh market sourcing"]["state"],"last known")
        self.assertEqual(rows["Spansh route planning"]["state"],"unknown")
        state["siteFeedStatus"]["updatedAt"]=old
        rows={r["name"]:r for r in hud.connection_health(self.app,state,True,now)}
        self.assertEqual(rows["Cloudflare upstream"]["state"],"last known failure")
        rows={r["name"]:r for r in hud.connection_health(self.app,state,False,now)}
        self.assertEqual(rows["Squadron website feed"]["state"],"unknown")
        self.assertEqual(rows["Cloudflare upstream"]["state"],"unknown")

    def test_independent_mining_read_recovery(self):
        self.assertEqual([self.app._mining_read_delay(n,{}) for n in range(6)],[60,120,240,480,600,600])
        self.assertEqual(self.app._mining_read_delay(1,{"upstreamStatus":429}),300)
        self.app.mining_status={"ok":False,"centersOk":False,"centersCheckedAt":"2026-12-13T00:00:00Z",
            "centersDiagnostics":{"detail":"Retained failure","upstreamStatus":503}}
        with patch.object(self.app,"_load_mining_bridge_payload",return_value=[]) as read:
            self.app._refresh_mining_data_once(deposits_due=True,centers_due=False)
            self.assertEqual(read.call_count,1)
            self.assertEqual(read.call_args.args[0],hud.MINING_DATA_URL)
            status=self.app.mining_status
            self.assertTrue(status["depositsOk"])
            self.assertFalse(status["centersOk"])
            self.assertEqual(status["centersCheckedAt"],"2026-12-13T00:00:00Z")
            self.assertEqual(status["centersDiagnostics"]["upstreamStatus"],503)
            stamp=status["depositsCheckedAt"]
            self.app._refresh_mining_data_once(deposits_due=False,centers_due=True)
            self.assertEqual(read.call_count,2)
            self.assertEqual(read.call_args.args[0],hud.MINING_CENTERS_URL)
            self.assertTrue(self.app.mining_status["ok"])
            self.assertEqual(self.app.mining_status["depositsCheckedAt"],stamp)

    def test_periodic_identical_centers_do_not_rewrite_store(self):
        # A minute-by-minute identical response updates freshness, not the
        # entire disk-backed HUD store or its recovery archive.
        with patch.object(self.app,"_load_mining_bridge_payload",return_value=[CENTER]):
            with patch.object(self.app.store,"save",wraps=self.app.store.save) as save:
                self.assertTrue(self.app._refresh_mining_data_once(deposits_due=False))
                self.assertEqual(save.call_count,1)
                prior=list(self.app.store.data["miningCenters"])
                for _ in range(3):
                    self.assertTrue(self.app._refresh_mining_data_once(deposits_due=False))
                self.assertEqual(save.call_count,1)
        changed={**CENTER,"latitude":-22.8}
        with patch.object(self.app,"_load_mining_bridge_payload",return_value=[changed]):
            with patch.object(self.app.store,"save",side_effect=OSError("storage temporarily busy")):
                self.assertFalse(self.app._refresh_mining_data_once(deposits_due=False))
            self.assertEqual(self.app.store.data["miningCenters"],prior)
            with patch.object(self.app.store,"save",wraps=self.app.store.save) as save:
                self.assertTrue(self.app._refresh_mining_data_once(deposits_due=False))
                self.assertEqual(save.call_count,1)
            self.assertEqual(self.app.store.data["miningCenters"][0]["latitude"],-22.8)

    def test_state_transport_retry_never_renews_or_overrides_authority(self):
        old={**STATE,"sessionId":"old"}
        new={**STATE,"sessionId":"new"}
        self.app.snapshot=hud.ScoutSnapshot(old,True,"")
        self.app.last_scout_success_monotonic=hud.time.monotonic()
        original=self.app.last_scout_success_monotonic
        with patch.object(hud.urllib.request,"urlopen",
                          side_effect=[urllib.error.URLError(TimeoutError("busy")),Response(new)]) as read:
            self.assertEqual(self.app._read_scout_state(),new)
            self.assertEqual([call.kwargs["timeout"] for call in read.call_args_list],[1.0,.35])
        # The request helper does not alter snapshot identity or freshness.
        self.assertEqual(self.app.snapshot.data,old)
        self.assertEqual(self.app.last_scout_success_monotonic,original)
        self.assertEqual(self.app._scout_poll_counts,{"transportRetries":1,"transportRecovered":1})
        with patch.object(hud.urllib.request,"urlopen",
                          side_effect=[ConnectionResetError("busy"),Response(new)]), \
             patch.object(self.app,"poll_scout_events") as received, \
             patch.object(hud.time,"sleep",side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                self.app.poll_scout()
        self.assertTrue(self.app.snapshot.connected)
        self.assertEqual(self.app.snapshot.data,new)
        self.assertGreaterEqual(self.app.last_scout_success_monotonic,original)
        received.assert_called_once_with(new)
        unavailable=urllib.error.HTTPError(hud.SCOUT_STATE_URL,503,"Unavailable",Message(),io.BytesIO(b"{}"))
        for error in (unavailable, urllib.error.URLError(ConnectionRefusedError("closed")), ValueError("bad JSON")):
            with patch.object(hud.urllib.request,"urlopen",side_effect=error) as read:
                with self.assertRaises(type(error)):
                    self.app._read_scout_state()
                self.assertEqual(read.call_count,1)
        self.app.last_scout_success_monotonic=hud.time.monotonic()-3
        with patch.object(hud.urllib.request,"urlopen",side_effect=TimeoutError("expired")) as read:
            with self.assertRaises(TimeoutError):
                self.app._read_scout_state()
            self.assertEqual(read.call_count,1)
        # Two interrupted reads still invalidate immediately through the
        # normal polling loop. An explicit 503 does so without any retry.
        for failures,attempts in (([TimeoutError("one"),TimeoutError("two")],2),([unavailable],1)):
            self.app.snapshot=hud.ScoutSnapshot(old,True,"")
            self.app.last_scout_success_monotonic=hud.time.monotonic()
            stamp=self.app.last_scout_success_monotonic
            with patch.object(hud.urllib.request,"urlopen",side_effect=failures) as read, \
                 patch.object(hud.time,"sleep",side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):
                    self.app.poll_scout()
            self.assertFalse(self.app.snapshot.connected)
            self.assertEqual(self.app.last_scout_success_monotonic,stamp)
            self.assertEqual(read.call_count,attempts)

    def test_offline_wait_is_not_a_repeated_read_failure(self):
        self.app.snapshot=hud.ScoutSnapshot({})
        self.app._scout_poll_counts={}
        self.app.last_scout_success_monotonic=None
        def tick(error):
            with patch.object(self.app,"_read_scout_state",side_effect=error), \
                 patch.object(hud.time,"sleep",side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):
                    self.app.poll_scout()
        def desktop():
            return hud.scout_desktop_status(self.app.snapshot.connected,
                getattr(self.app,"_scout_wait_kind","waiting"),
                getattr(self.app,"_presentation_pause_until",None),hud.time.monotonic())
        for _ in range(25):
            tick(urllib.error.URLError(TimeoutError("idle")))
            tick(urllib.error.URLError(ConnectionRefusedError("closed")))
            tick(urllib.error.HTTPError(hud.SCOUT_STATE_URL,503,"unavailable",Message(),io.BytesIO(b"{}")))
        self.assertEqual(self.app._scout_poll_counts,{})
        self.assertEqual(desktop(),"Scout: WAITING FOR LIVE DATA")
        live={**STATE,"sessionId":"new"}
        tick_return=lambda:live
        with patch.object(self.app,"_read_scout_state",side_effect=tick_return), \
             patch.object(self.app,"poll_scout_events"),patch.object(hud.time,"sleep",side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):self.app.poll_scout()
        self.assertEqual(desktop(),"Scout: CONNECTED")
        tick(TimeoutError("lost"))
        self.assertEqual(desktop(),"Scout: RECONNECTING")
        self.assertEqual(self.app._scout_poll_counts["stateFailures"],1)
        self.app.last_scout_success_monotonic=hud.time.monotonic()-10
        for _ in range(10):tick(TimeoutError("still offline"))
        self.assertEqual(desktop(),"Scout: WAITING FOR LIVE DATA")
        self.assertEqual(self.app._scout_poll_counts["stateFailures"],1)
        tick(ValueError("invalid data"))
        self.assertEqual(desktop(),"Scout: DATA UNAVAILABLE · Check Scout")
        self.assertEqual(self.app._scout_poll_counts["stateFailures"],2)
        self.assertEqual(hud.scout_desktop_status(False,"waiting",1,2),"Scout: WAITING FOR LIVE DATA")

    def test_slow_travel_event_burst_yields_to_live_state_without_event_loss(self):
        # One normally sized queue would take over 10 seconds of simulated
        # checkpoint latency. Exercise the real poll and durable cursor,
        # including transition events and one bounty, not an alternate queue.
        clock=[100.0]
        session="travel"
        state={**STATE,"sessionId":session}
        events=[{"sessionId":session,"seq":i,"type":
                 "travel.supercruise_entry" if i%2 else "travel.supercruise_exit"}
                for i in range(1,41)]
        events[-1].update(type="bounty.awarded",totalReward=99)
        from urllib.parse import urlparse,parse_qs
        samples=[]
        actual=self.app.process_scout_event
        def read(url,timeout):
            if url==hud.SCOUT_STATE_URL:
                samples.append(clock[0])
                return Response(state)
            after=int(parse_qs(urlparse(url).query)["after"][0])
            return Response({"sessionId":session,"after":after,"latestSeq":len(events),
                             "events":events[after:]})
        def slow_commit(event,cursor):
            actual(event,cursor=cursor)
            clock[0]+=.26
        def sleep(delay):
            clock[0]+=delay
            if self.app.store.data.get("eventCursor",{}).get("seq")==len(events):
                raise InterruptedError
            self.assertLess(len(samples),30,"event processing stopped advancing")
        with patch.object(hud.time,"monotonic",side_effect=lambda:clock[0]), \
             patch.object(hud.time,"sleep",side_effect=sleep), \
             patch.object(hud.urllib.request,"urlopen",side_effect=read), \
             patch.object(self.app,"process_scout_event",side_effect=slow_commit) as process, \
             patch.object(self.app,"handle_voice_event") as voice:
            with self.assertRaises(InterruptedError):
                self.app.poll_scout()
        self.assertGreater(len(samples),1)
        self.assertLessEqual(max(b-a for a,b in zip(samples,samples[1:])),1.0)
        self.assertEqual(process.call_count,len(events))
        self.assertEqual(voice.call_count,len(events))
        self.assertTrue(self.app.snapshot.connected)
        self.assertGreater(self.app._scout_poll_counts["eventBatchYields"],0)
        self.assertEqual(self.app.scout_event_status,"Event queue synchronized")
        persisted=hud.LocalStore(self.app.store.path)
        self.assertEqual(persisted.data["eventCursor"],{"sessionId":session,"seq":len(events)})
        self.assertEqual(persisted.data["bounty"]["unclaimed"],99)

    def test_unchanged_event_sequence_avoids_idle_transport_during_target_churn(self):
        # Target state changes independently of the ordered event sequence.
        # Exercise the actual poll with simulated slow empty event replies,
        # and ensure new ordered events still trigger immediate delivery.
        from urllib.parse import urlparse,parse_qs
        clock=[100.0]; reads=[]; event_reads=[]; events=[]
        session="target-churn"
        def read(url,timeout):
            if url==hud.SCOUT_STATE_URL:
                tick=len(reads)
                reads.append(clock[0])
                if tick in (17,61):
                    events.append({"sessionId":session,"seq":len(events)+1,"type":"bounty.awarded","totalReward":100})
                return Response({**STATE,"source":"standalone-scout-hud-compatibility","sessionId":session,
                    "seq":len(events),"target":{"locked":tick%3!=0,"pilotName":f"Contact {tick}"}})
            after=int(parse_qs(urlparse(url).query)["after"][0])
            event_reads.append((len(reads)-1,clock[0],after))
            clock[0]+=.8
            return Response({"sessionId":session,"after":after,"latestSeq":len(events),"events":events[after:]})
        def sleep(delay):
            clock[0]+=delay
            if len(reads)==100:raise InterruptedError
        with patch.object(hud.time,"monotonic",side_effect=lambda:clock[0]), \
             patch.object(hud.time,"sleep",side_effect=sleep), \
             patch.object(hud.urllib.request,"urlopen",side_effect=read), \
             patch.object(self.app,"handle_voice_event"):
            with self.assertRaises(InterruptedError):self.app.poll_scout()
        self.assertEqual(len(reads),100)
        self.assertLessEqual(len(event_reads),15,"do not request a confirmed unchanged queue every poll")
        self.assertGreater(len(event_reads),2,"retain periodic endpoint validation")
        self.assertIn(17,[tick for tick,_,_ in event_reads])
        self.assertIn(61,[tick for tick,_,_ in event_reads])
        self.assertLess(max(b-a for a,b in zip(reads,reads[1:])),1.1)
        self.assertTrue(self.app.snapshot.connected)
        self.assertEqual(self.app.snapshot.data["target"]["pilotName"],"Contact 99")
        persisted=hud.LocalStore(self.app.store.path)
        self.assertEqual(persisted.data["eventCursor"],{"sessionId":session,"seq":2})
        self.assertEqual(persisted.data["bounty"]["unclaimed"],200)
        print(f"Target churn fixture: {len(reads)} state reads, {len(event_reads)} event requests, both bounties committed.")

    def test_event_sequence_shortcut_requires_fresh_verified_session_and_cursor(self):
        clock=[100.]
        first={**STATE,"source":"standalone-scout-hud-compatibility","sessionId":"one","seq":0}
        def response(session="one",after=0):
            return Response({"sessionId":session,"after":after,"latestSeq":after,"events":[]})
        with patch.object(hud.time,"monotonic",side_effect=lambda:clock[0]), \
             patch.object(hud.urllib.request,"urlopen",side_effect=lambda *a,**k:response()) as read:
            self.app.poll_scout_events(first)
            self.app.poll_scout_events(first)
            self.assertEqual(read.call_count,1)
            clock[0]+=2.1
            self.app.poll_scout_events(first)
            self.assertEqual(read.call_count,2)
            for bad in ({**first,"seq":None},{**first,"seq":False},{**first,"source":"legacy"}):
                self.app.poll_scout_events(bad)
            self.assertEqual(read.call_count,5)
            # Reconfirm after failure; no stale marker can mask a malformed
            # reply, clock reversal, explicit state disconnect or new session.
            self.app.poll_scout_events(first)
            self.app.store.data["eventCursor"]={"sessionId":"one","seq":1}
            read.side_effect=lambda *a,**k: response(after=1)
            self.app.poll_scout_events(first)
            self.assertEqual(read.call_count,7)
            self.app.store.data.pop("eventCursor")
            read.side_effect=lambda *a,**k: response()
            self.app.poll_scout_events(first)
            self.assertEqual(read.call_count,8)
            clock[0]-=1
            self.app.poll_scout_events(first)
            self.assertEqual(read.call_count,9)
            clock[0]+=2.1
            read.side_effect=TimeoutError("test endpoint outage")
            with self.assertRaises(TimeoutError):self.app.poll_scout_events(first)
            read.side_effect=lambda *a,**k:response()
            self.app.poll_scout_events(first)
            self.assertEqual(read.call_count,11)
            with patch.object(self.app,"_read_scout_state",side_effect=ConnectionRefusedError("Scout exited")), \
                 patch.object(hud.time,"sleep",side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):self.app.poll_scout()
            self.app.poll_scout_events(first)
            self.assertEqual(read.call_count,12)
            read.side_effect=lambda *a,**k:response("two")
            self.app.poll_scout_events({**first,"sessionId":"two"})
            self.assertEqual(read.call_count,13)

    def test_event_session_mismatch_and_replay_protection(self):
        self.app.store.data["eventCursor"]={"sessionId":"old","seq":2}
        self.app.store.data["bounty"]={"unclaimed":10}
        event={"sessionId":"new","seq":1,"type":"bounty.awarded","totalReward":100}
        payload={"sessionId":"new","after":0,"latestSeq":1,"events":[event]}
        with patch.object(hud.urllib.request,"urlopen",return_value=Response(payload)):
            with self.assertRaisesRegex(ValueError,"scout_event_session_changed"):
                self.app.poll_scout_events({"sessionId":"old"})
        self.assertEqual(self.app.store.data["eventCursor"],{"sessionId":"old","seq":2})
        with patch.object(self.app,"handle_voice_event") as voice:
            with patch.object(hud.urllib.request,"urlopen",return_value=Response(payload)):
                self.app.poll_scout_events({"sessionId":"new"})
            self.app.process_scout_event(event,cursor={"sessionId":"new","seq":1})
            self.assertEqual(voice.call_count,1)
        self.assertEqual(self.app.store.data["bounty"]["unclaimed"],110)
        restored=hud.LocalStore(self.app.store.path)
        self.assertEqual(restored.data["eventCursor"],{"sessionId":"new","seq":1})
        self.assertEqual(restored.data["bounty"]["unclaimed"],110)

    def test_event_gap_and_failed_checkpoint(self):
        self.app.store.data["eventCursor"]={"sessionId":"one","seq":1}
        self.app.store.data["bounty"]={"unclaimed":10}
        event={"sessionId":"one","seq":4,"type":"bounty.awarded","totalReward":100}
        payload={"sessionId":"one","after":1,"latestSeq":4,"events":[event]}
        with patch.object(self.app,"handle_voice_event"):
            with patch.object(hud.urllib.request,"urlopen",return_value=Response(payload)):
                self.app.poll_scout_events({"sessionId":"one"})
        self.assertEqual(self.app.store.data["eventRecoveryGap"]["missing"],2)
        self.assertIn("incomplete",self.app.scout_event_status)
        self.assertEqual(self.app.store.data["bounty"]["unclaimed"],110)
        with patch.object(self.app.store,"save",side_effect=OSError("disk unavailable")):
            with self.assertRaises(OSError):
                self.app.process_scout_event({**event,"seq":5},cursor={"sessionId":"one","seq":5})
        self.assertEqual(self.app.store.data["eventCursor"]["seq"],4)
        self.assertEqual(self.app.store.data["bounty"]["unclaimed"],110)

    def test_render_error_snapshot_only_contains_panel_and_type(self):
        self.app.panel_windows = {"mission": {"renderError": "private mscout_token", "renderErrorType": "ValueError"}}
        errors = self.app.controller_state()["renderErrors"]
        self.assertEqual(errors, [{"panel": "mission", "errorType": "ValueError"}])
        self.assertNotIn("private", json.dumps(errors))


class HudStartupOwnershipTests(unittest.TestCase):
    def test_occupied_port_rejects_before_any_application_initialization(self):
        import socket
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"MongrelHUD"/"state.json"
            path.parent.mkdir()
            path.write_bytes(b'{"untouched":true}')
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as occupied:
                occupied.bind(("127.0.0.1",0))
                occupied.listen()
                port=occupied.getsockname()[1]
                with patch.object(hud,"CONTROLLER_HOST","127.0.0.1"),patch.object(hud,"CONTROLLER_PORT",port), \
                     patch.dict(hud.os.environ,{"LOCALAPPDATA":tmp}),patch.object(hud,"LocalStore") as store, \
                     patch.object(hud,"MongrelHudApp") as app,patch.object(hud,"resource_path") as resource, \
                     patch.object(hud.threading,"Thread") as worker,patch.object(hud,"_start_mdns_service") as mdns:
                    preview=Mock()
                    with self.assertRaisesRegex(SystemExit,"Could not open controller port"):
                        hud.main(preview_factory=preview)
                    for target in (store,app,resource,worker,mdns,preview):
                        target.assert_not_called()
                    self.assertEqual(path.read_bytes(),b'{"untouched":true}')

    def test_initialization_failure_releases_reserved_port(self):
        from unittest.mock import Mock
        with hud.HudControllerServer(("127.0.0.1",0),hud.BaseHTTPRequestHandler) as listener:
            port=listener.server_address[1]
        with patch.object(hud,"CONTROLLER_HOST","127.0.0.1"),patch.object(hud,"CONTROLLER_PORT",port), \
             patch.object(hud,"resource_path",return_value=Mock(**{"read_text.side_effect":RuntimeError("fixture startup failure")})):
            with self.assertRaisesRegex(RuntimeError,"fixture startup failure"):
                hud.main()
        with hud.HudControllerServer(("127.0.0.1",port),hud.BaseHTTPRequestHandler):
            pass

    def test_normal_start_and_clean_shutdown_release_controller(self):
        from unittest.mock import Mock
        with hud.HudControllerServer(("127.0.0.1",0),hud.BaseHTTPRequestHandler) as listener:
            port=listener.server_address[1]
        app=Mock()
        with patch.object(hud,"CONTROLLER_HOST","127.0.0.1"),patch.object(hud,"CONTROLLER_PORT",port), \
             patch.object(hud,"resource_path",return_value=Mock(**{"read_text.return_value":"<html>fixture</html>"})), \
             patch.object(hud,"LocalStore"),patch.object(hud,"MongrelHudApp",return_value=app), \
             patch.object(hud,"make_handler",return_value=hud.BaseHTTPRequestHandler), \
             patch.object(hud,"_start_mdns_service",return_value=None):
            hud.main()
        app.start_gui.assert_called_once()
        with hud.HudControllerServer(("127.0.0.1",port),hud.BaseHTTPRequestHandler):
            pass


class NavigationFreshnessTests(unittest.TestCase):
    def test_route_director_and_own_ship_do_not_show_stale_guidance_or_invent_clipboard_success(self):
        from unittest.mock import Mock
        from datetime import datetime, timezone, timedelta
        import time
        import threading
        # Use the actual legacy renderer methods, with a recording canvas
        # boundary instead of starting the GUI or any background workers.
        app=object.__new__(hud.MongrelHudApp)
        app.lock=threading.RLock()
        app.last_scout_success_monotonic=time.monotonic()
        route={"id":"12345678-1234-1234-1234-123456789abc","activatedAt":datetime.now(timezone.utc).isoformat(),"autoCopy":True,"destination":"Final","waypoints":[{"system":"Start"},{"system":"Next"},{"system":"Final"}]}
        nav={"active":True,"routeId":route["id"],"waypointIndex":0,"waypointCount":3,
             "nextSystem":"Next","destination":"Final","autoCopyEnabled":False,"refuelPending":True}
        state={"sessionId":"fixture","commander":"Fixture","ship":{"name":"Ship","shipId":"42"},"updatedAt":datetime.now(timezone.utc).isoformat(),
               "system":{"name":"Start"},"siteFeed":{"navigationRoute":route},
               "siteFeedStatus":{"ok":True},"navigation":nav}
        app.snapshot=hud.ScoutSnapshot(state,True,"")
        app.navigation_arrival={"routeId":route["id"],"kind":"waypoint","system":"Start","atMonotonic":time.monotonic()}
        app._draw_title=Mock(return_value=20)
        app._draw_text=Mock()
        def render(panel):
            app._draw_text.reset_mock()
            if panel=="own":
                app._render_own_canvas(None,1.0)
            else:
                app._render_navigation_panel(None,1.0,panel,True)
            return "\n".join(str(call.args[3]) for call in app._draw_text.call_args_list)
        self.assertIn("ROUTE ACTIVE",render("navcourse"))
        self.assertIn("MANUAL COPY",render("own"))
        self.assertNotIn("AUTO COPY",render("own"))
        self.assertNotIn("COPIED BY SCOUT",render("navsignal"))
        nav["autoCopyEnabled"]=True
        self.assertIn("AUTO COPY",render("own"))
        route["autoCopy"]=False
        self.assertNotIn("AUTO COPY",render("own"))
        route["autoCopy"]=True
        app.snapshot.connected=False
        for panel in ("navcourse","navsteps","navsignal","navfuel","own"):
            lines=render(panel)
            self.assertIn("UNVERIFIED",lines)
            self.assertNotIn("ROUTE ACTIVE",lines)
            self.assertNotIn("AUTO COPY",lines)
            self.assertNotIn("REFUEL NOW",lines)
            self.assertNotIn("PASTE WAYPOINT",lines)
        app.snapshot.connected=True
        app.last_scout_success_monotonic=time.monotonic()-6
        self.assertIn("UNVERIFIED",render("navcourse"))
        app.last_scout_success_monotonic=time.monotonic()
        state["updatedAt"]=(datetime.now(timezone.utc)-timedelta(seconds=301)).isoformat()
        self.assertIn("UNVERIFIED",render("navcourse"))
        state["updatedAt"]=datetime.now(timezone.utc).isoformat()
        state["siteFeedStatus"]["ok"]=False
        self.assertIn("UNVERIFIED",render("navcourse"))
        state["siteFeedStatus"]["ok"]=True
        route["id"]="different"
        self.assertIn("UNVERIFIED",render("navcourse"))
        route["id"]="12345678-1234-1234-1234-123456789abc"
        self.assertIn("ROUTE ACTIVE",render("navcourse"))
        nav["refuelPending"]=False
        self.assertTrue(app._route_manual_copy_allowed(state))
        with patch.object(hud,"request_scout_json",return_value={"ok":True}) as request:
            expected=hud._route_copy_context(state)
            self.assertIsNotNone(expected)
            self.assertEqual(app.route_control("copy")["error"],"route_context_changed")
            self.assertEqual(app.route_control("copy",copy_context={**expected,"nextSystem":"Different"})["error"],"route_context_changed")
            request.assert_not_called()
            self.assertTrue(app.route_control("copy",copy_context=expected)["ok"])
            request.assert_called_once()
            forwarded=json.loads(request.call_args.args[0].data)
            self.assertEqual(forwarded["copyContext"],expected)
        for stamp,connected,lag in ((301,True,0),(0,False,0),(0,True,6)):
            state["updatedAt"]=(datetime.now(timezone.utc)-timedelta(seconds=stamp)).isoformat()
            app.snapshot.connected=connected
            app.last_scout_success_monotonic=time.monotonic()-lag
            projected=app._controller_navigation_state(state,app._route_observation_fresh(state))
            self.assertIsNone(projected["navigation"])
            self.assertTrue(projected["savedNavigation"]["savedOnly"])
            self.assertTrue(state["navigation"]["active"])
            with patch.object(hud,"request_scout_json") as request:
                self.assertEqual(app.route_control("copy")["error"],"route_observation_unverified")
                request.assert_not_called()
        state["updatedAt"]=datetime.now(timezone.utc).isoformat()
        app.snapshot.connected=True
        app.last_scout_success_monotonic=time.monotonic()
        nav.update(active=False,completed=True,nextSystem="")
        self.assertIn("DESTINATION REACHED",render("navcourse"))
        self.assertNotIn("PASTE WAYPOINT",render("navcourse"))
        app.snapshot.connected=False
        self.assertNotIn("DESTINATION REACHED",render("navcourse"))
        self.assertIn("UNVERIFIED",render("navcourse"))


if __name__ == "__main__":
    unittest.main()
