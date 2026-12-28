"""Regression checks for BGS publication guardrails; no live API calls."""
import unittest
from datetime import datetime, timezone
from enrich_bgs_boards import refresh_statistics
from update_bgs import Schema, build_presence_selection
import io
import json
import urllib.error
from contextlib import redirect_stdout
from unittest.mock import patch
from publish_bgs_cloudflare import describe_error, read_current, seed, response_details
from validate_bgs_snapshots import validate_pair


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.p = dict(syncOk=True, requestedSystems=272, successfulSystems=272, generatedAt="2026-12-04T20:00:00Z")
        self.b = {**self.p, "generatedAt": "2026-12-04T20:02:00Z", "sourcePresenceGeneratedAt": self.p["generatedAt"]}

    def test_valid_pair(self):
        validate_pair(self.p, self.b)

    def test_failed_or_partial(self):
        for change in ({"syncOk": False}, {"successfulSystems": 271}, {"requestedSystems": 0}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_pair(self.p, {**self.b, **change})

    def test_mismatched_pair(self):
        for change in ({"sourcePresenceGeneratedAt": "2026-12-04T19:00:00Z"},
                       {"requestedSystems": 273, "successfulSystems": 273},
                       {"generatedAt": "2026-12-04T19:00:00Z"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_pair(self.p, {**self.b, **change})

    def test_baseline_guard(self):
        validate_pair(self.p, self.b, baseline=(
            {"generatedAt": "2026-12-04T18:00:00Z"}, {"generatedAt": "2026-12-04T18:02:00Z"}))
        with self.assertRaises(ValueError):
            validate_pair(self.p, self.b, baseline=(self.p, self.b))
        with self.assertRaises(ValueError):
            validate_pair(self.p, self.b, baseline=(self.p, {"generatedAt": "2026-12-04T21:00:00Z"}))


class CloudflareDiagnosticTests(unittest.TestCase):
    def test_http_diagnostics_do_not_expose_body_or_url(self):
        err = urllib.error.HTTPError("https://example.test/?secret=private", 403, "private",
            {"Content-Type": "text/html; charset=utf-8", "CF-Mitigated": "challenge",
             "CF-Ray": "1234567890abcdef-IAD"}, io.BytesIO(b"private"))
        result = describe_error(err)
        self.assertIn("HTTP 403", result)
        self.assertIn("challenge=True", result)
        self.assertNotIn("private", result)

    def test_invalid_headers_and_json_are_sanitized(self):
        self.assertNotIn("private", response_details({"X-BGS-Snapshot-Source": "private",
                                                      "Content-Type": "private"}))
        self.assertNotIn("private", describe_error(json.JSONDecodeError("private", "private", 0)))

    def test_missing_source_and_malformed_pair_fail_closed(self):
        for response in [({}, None), ([], "bundled-fallback"), ({"presence": {}}, "cloudflare-kv")]:
            with self.subTest(response=response), patch("publish_bgs_cloudflare.request", return_value=response):
                with self.assertRaises(ValueError):
                    read_current()

    def test_seed_reports_real_failure_without_writing(self):
        err = urllib.error.HTTPError("https://example.test/", 503, "unavailable", {}, None)
        output = io.StringIO()
        with patch("publish_bgs_cloudflare.read_current", side_effect=err), \
             patch("publish_bgs_cloudflare.time.sleep"), \
             patch("publish_bgs_cloudflare.Path.write_text") as write, redirect_stdout(output):
            with self.assertRaisesRegex(RuntimeError, "HTTP 503"):
                seed()
            write.assert_not_called()
        self.assertIn("BGS seed attempt 12/12: HTTP 503", output.getvalue())


class BoardObservationTests(unittest.TestCase):
    def setUp(self):
        self.item = {"name": "Fixture", "systemId": "00000000-0000-4000-8000-000000000001"}
        self.meta = {"id": self.item["systemId"], "name": "Fixture",
                     "systemAddress": "18446744073709551615", "factionsObservedAt": "2026-12-27T18:00:00.123456Z"}
        self.nodes = [{"faction": {"name": "Faction " + str(i)}, "influence": 50,
                       "updatedAt": "2026-11-01T12:00:00", "system": dict(self.meta)} for i in range(2)]
        self.connection = {"nodes": self.nodes, "totalCount": 2, "pageInfo": {"hasNextPage": False}}

    def fetch(self):
        from enrich_bgs_boards import fetch_board_batch
        with patch("enrich_bgs_boards.BOARD_METADATA_MODE", "probe"), patch("enrich_bgs_boards.gql", return_value={"b0": self.connection}) as call:
            row = fetch_board_batch([self.item])["fixture"]
            self.assertIn("factionsObservedAt", call.call_args.args[0])
            return row

    def test_exact_complete_observation(self):
        row = self.fetch()
        self.assertEqual(row["observationEvidence"]["status"], "qualified")
        self.assertEqual(row["systemAddress"], self.meta["systemAddress"])
        self.assertEqual(row["factionsObservedAt"], self.meta["factionsObservedAt"])
        self.assertEqual(row["updatedAt"], "2026-11-01T12:00:00")

    def test_partial_connection_and_malformed_metadata(self):
        from copy import deepcopy
        original = deepcopy(self.connection)
        for mutation in [
            lambda c: c.update(totalCount=3),
            lambda c: c["pageInfo"].update(hasNextPage=True),
            lambda c: c["nodes"][1]["system"].update(id="wrong"),
            lambda c: c["nodes"][1]["system"].update(name="wrong"),
            lambda c: c["nodes"][1]["system"].update(factionsObservedAt="2026-12-27T17:00:00Z"),
            lambda c: [n["system"].update(systemAddress=18446744073709551615) for n in c["nodes"]],
            lambda c: [n["system"].update(factionsObservedAt="2026-12-27T18:00:00") for n in c["nodes"]],
            lambda c: [n["system"].update(factionsObservedAt="2026-12-27T18:00:00+00:99") for n in c["nodes"]],
            lambda c: c["nodes"][1]["faction"].update(name="Faction 0"),
        ]:
            self.connection = deepcopy(original)
            mutation(self.connection)
            row = self.fetch()
            self.assertEqual(row["observationEvidence"]["status"], "held")
            self.assertIsNone(row["systemAddress"])
            self.assertIsNone(row["factionsObservedAt"])

    def test_exact_same_query_identity_without_observation(self):
        from copy import deepcopy
        import enrich_bgs_boards as e
        original = deepcopy(self.connection)
        for n in original["nodes"]:
            n["system"].pop("factionsObservedAt")
        with patch.object(e, "BOARD_METADATA_MODE", "identity"), patch.object(e, "gql", return_value={"b0": original}) as call:
            board=e.fetch_board_batch([self.item])["fixture"]
            self.assertEqual(call.call_count,1)
            self.assertIn("system { id name systemAddress }",call.call_args.args[0])
            self.assertNotIn("factionsObservedAt",call.call_args.args[0])
            self.assertEqual(board["observationEvidence"]["reason"],"observation-clock-unqualified")
            self.assertEqual(board["observationEvidence"]["status"],"held")
            self.assertIsNone(board["systemAddress"])
            self.assertIsNone(board["factionsObservedAt"])
            self.assertEqual(board["identityEvidence"], {"contract":"vault-board-identity-v1","status":"verified",
                "systemId":self.item["systemId"],"name":"Fixture","systemAddress":self.meta["systemAddress"],"nodeCount":2})
        for mutation in [
            lambda c:c.update(totalCount=3),
            lambda c:c["pageInfo"].update(hasNextPage=True),
            lambda c:c["nodes"][1]["system"].update(id="wrong"),
            lambda c:c["nodes"][1]["system"].update(name="wrong"),
            lambda c:c["nodes"][1]["system"].update(systemAddress="1"),
            lambda c:[n["system"].update(systemAddress=18446744073709551615) for n in c["nodes"]],
            lambda c:c["nodes"][1]["faction"].update(name="Faction 0"),
        ]:
            conn=deepcopy(original)
            mutation(conn)
            with patch.object(e,"BOARD_METADATA_MODE","identity"),patch.object(e,"gql",return_value={"b0":conn}):
                board=e.fetch_board_batch([self.item])["fixture"]
                self.assertNotIn("identityEvidence",board)
                self.assertIsNone(board["factionsObservedAt"])
                self.assertEqual(board["observationEvidence"]["status"],"held")

    def test_single_schema_fallback_and_no_auth_fallback(self):
        import enrich_bgs_boards as e
        with patch.object(e, "BOARD_METADATA_MODE", "probe"), patch.object(e, "gql", side_effect=[
                e.VaultGraphQLError('Cannot query field "factionsObservedAt" on type "System".'),
                {"b0": self.connection}, {"b0": self.connection}]) as call:
            self.assertEqual(e.fetch_board_batch([self.item])["fixture"]["observationEvidence"]["reason"], "schema-unavailable")
            e.fetch_board_batch([self.item])
            self.assertEqual(call.call_count, 3)
            self.assertIn("factionsObservedAt", call.call_args_list[0].args[0])
            self.assertNotIn("factionsObservedAt", call.call_args_list[1].args[0])
            self.assertNotIn("factionsObservedAt", call.call_args_list[2].args[0])
        for error in [e.VaultGraphQLError("Permission denied"), RuntimeError("Vault HTTP 403"), e.VaultRateLimitError("rate limit")]:
            with patch.object(e, "BOARD_METADATA_MODE", "probe"), patch.object(e, "gql", side_effect=error) as call:
                with self.assertRaises(type(error)):
                    e.fetch_board_batch([self.item])
                self.assertEqual(call.call_count, 1)
                self.assertEqual(e.BOARD_METADATA_MODE, "probe")

    def test_http_400_schema_error_is_recognized(self):
        import enrich_bgs_boards as e
        err = urllib.error.HTTPError("https://example.test", 400, "bad", {},
                io.BytesIO(json.dumps({"errors": [{"message": 'Cannot query field "systemAddress" on type "System".'}]}).encode()))
        with patch("enrich_bgs_boards.urllib.request.urlopen", side_effect=err):
            with self.assertRaises(e.VaultGraphQLError) as failure:
                e.gql("query test { test }")
            self.assertTrue(e.metadata_schema_error(failure.exception))


class SchemaHintTests(unittest.TestCase):
    def schema(self, missing=()):
        from update_bgs import Schema
        def field(name, target, kind="SCALAR", list_field=False):
            typ={"name":target,"kind":kind}
            if list_field:
                typ={"name":None,"kind":"NON_NULL","ofType":{"name":None,"kind":"LIST","ofType":{"name":None,"kind":"NON_NULL","ofType":typ}}}
            return {"name":name,"type":typ}
        fields={
            "Query":[field("factionStates","FactionStatesConnection","OBJECT")],
            "FactionStatesConnection":[field("nodes","FactionState","OBJECT",True),field("totalCount","Int"),field("pageInfo","PageInfo","OBJECT")],
            "FactionState":[field("system","System","OBJECT")],
            "System":[field("id","UUID"),field("name","String"),field("systemAddress","BigInt"),field("factionsObservedAt","Datetime")],
            "PageInfo":[field("hasNextPage","Boolean")],
        }
        for name in missing:
            for k in fields:
                fields[k]=[f for f in fields[k] if f["name"]!=name]
        return Schema({"__schema":{"queryType":{"name":"Query"},"types":[{"name":name,"kind":"OBJECT","fields":v} for name,v in fields.items()]+[{"name":s,"kind":"SCALAR"} for s in ["UUID","String","BigInt","Datetime","Int","Boolean"]]}})

    def test_schema_discovery_modes_and_exact_names(self):
        from update_bgs import board_metadata_capabilities
        full=board_metadata_capabilities(self.schema())
        self.assertEqual(full["mode"],"enhanced")
        self.assertTrue(all(full["available"].values()))
        partial=board_metadata_capabilities(self.schema(["factionsObservedAt"]))
        self.assertEqual(partial["mode"],"identity")
        self.assertFalse(partial["available"]["system.factionsObservedAt"])
        self.assertEqual(board_metadata_capabilities(self.schema(["hasNextPage"]))["mode"],"legacy")
        self.assertEqual(board_metadata_capabilities(self.schema(["system"]))["mode"],"connection")
        self.assertEqual(board_metadata_capabilities(self.schema(["systemAddress"]))["mode"],"connection")

    def test_capability_hint_bound_to_same_presence_generation(self):
        import tempfile,os
        from pathlib import Path
        from update_bgs import write_board_schema_hint
        from enrich_bgs_boards import schema_hint_mode,build_board_query
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"BGS_VAULT_CAPABILITY_FILE":str(Path(d)/"hint.json")}):
            generation="2026-12-27T18:00:00Z"
            write_board_schema_hint(self.schema(["factionsObservedAt"]),generation)
            self.assertEqual(schema_hint_mode({"generatedAt":generation,"syncOk":True}),"identity")
            self.assertEqual(schema_hint_mode({"generatedAt":generation,"syncOk":False}),"probe")
            self.assertEqual(schema_hint_mode({"generatedAt":"2026-12-27T19:00:00Z","syncOk":True}),"probe")
            item={"name":"Fixture","systemId":"00000000-0000-4000-8000-000000000001"}
            query,_=build_board_query([item],"connection")
            self.assertIn("totalCount pageInfo",query)
            self.assertNotIn("factionsObservedAt",query)
            self.assertNotIn("systemAddress",query)
            identity_query,_=build_board_query([item],"identity")
            self.assertIn("system { id name systemAddress }",identity_query)
            self.assertIn("totalCount pageInfo",identity_query)
            self.assertNotIn("factionsObservedAt",identity_query)

    def test_connection_only_retains_coverage_without_qualifying_clock(self):
        import enrich_bgs_boards as e
        item={"name":"Fixture","systemId":"00000000-0000-4000-8000-000000000001"}
        nodes=[{"faction":{"name":"One"},"influence":0.4,"activeStates":[],"pendingStates":[],"recoveringStates":[],"updatedAt":"2026-12-27T18:00:00"}]
        with patch.object(e,"BOARD_METADATA_MODE","connection"),patch.object(e,"gql",return_value={"b0":{"nodes":nodes,"totalCount":1,"pageInfo":{"hasNextPage":False}}}) as call:
            board=e.fetch_board_batch([item])["fixture"]
            self.assertEqual(call.call_count,1)
            proof=board["observationEvidence"]
            self.assertTrue(proof["connectionComplete"])
            self.assertEqual(proof["reason"],"schema-partial")
            self.assertEqual(proof["status"],"held")
            self.assertIsNone(board["systemAddress"])
            self.assertIsNone(board["factionsObservedAt"])


class RefreshStatisticsTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 8, 18, tzinfo=timezone.utc)

    def faction(self, stamp, influence=12, active=None):
        return dict(name="Mongrels", updatedAt=stamp, influence=influence,
                    activeStates=active or [], pendingStates=[], recoveringStates=[])

    def board(self, faction, **extra):
        return dict(ok=True, stale=False, factions=[faction], **extra)

    def test_government_selection_handles_optional_vault_schema(self):
        def field(name, kind):
            return {"name": name, "type": {"name": kind}}
        for kind in [None, "String", "GovernmentEnum", "Nested"]:
            system_fields = [field("name", "String"), field("security", "String")]
            if kind:
                system_fields.append(field("government", kind))
            schema = Schema({"__schema": {"queryType": {"name": "Query"}, "types": [
                {"name": "String", "kind": "SCALAR"}, {"name": "GovernmentEnum", "kind": "ENUM"},
                {"name": "Nested", "kind": "OBJECT"},
                {"name": "System", "fields": system_fields},
                {"name": "Presence", "fields": [field("system", "System"), field("influence", "String")]},
            ]}})
            selection, meta = build_presence_selection(schema, {"name":"presences"}, "list", "Presence")
            self.assertIn("security", selection)
            self.assertEqual("government" in meta, kind in ("String", "GovernmentEnum"))
            self.assertEqual("government" in selection, "government" in meta)

    def test_new_report_with_unchanged_values(self):
        old = {"System": self.board(self.faction("2026-12-08T12:00:00Z"))}
        new = {"system": self.board(self.faction("2026-12-08T16:00:00Z"),
                                    fetchedAt="2026-12-08T18:00:00Z")}
        result = refresh_statistics(old, new, self.now)
        self.assertEqual(result["newer_source_systems"], 1)
        self.assertEqual(result["unchanged_faction_systems"], 1)
        self.assertEqual(result["changed_faction_systems"], 0)

    def test_fetch_time_is_not_source_time(self):
        old = {"A": self.board(self.faction("2026-12-07T12:00:00Z"))}
        new = {"A": self.board(self.faction("2026-12-07T12:00:00Z"),
                               fetchedAt="2026-12-08T18:00:00Z")}
        result = refresh_statistics(old, new, self.now)
        self.assertEqual(result["newer_source_systems"], 0)
        self.assertEqual(result["old_source_systems"], 1)
        self.assertEqual(result["stale_or_failed_boards"], 0)

    def test_changed_values_and_unordered_states(self):
        old = {"A": self.board(self.faction("2026-12-08T12:00:00Z", active=["Boom", "War"])),
               "B": self.board(self.faction("2026-12-08T12:00:00Z"))}
        new = {"A": self.board(self.faction("2026-12-08T12:00:00Z", active=["War", "Boom"])),
               "B": self.board(self.faction("2026-12-08T12:00:00Z", influence=14))}
        result = refresh_statistics(old, new, self.now)
        self.assertEqual(result["changed_faction_systems"], 1)
        self.assertEqual(result["unchanged_faction_systems"], 1)

    def test_unknown_new_and_failed_are_distinct(self):
        result = refresh_statistics({}, {
            "A": self.board(self.faction(None)),
            "B": self.board(self.faction("2026-12-09T18:00:00Z"), conflictStale=True),
            "C": {"ok": False, "stale": True, "factions": []},
        }, self.now)
        self.assertEqual(result["new_systems"], 2)
        self.assertEqual(result["unknown_source_systems"], 2)
        self.assertEqual(result["stale_or_failed_boards"], 1)
        self.assertEqual(result["conflict_stale_systems"], 1)
        self.assertEqual(result["newer_source_systems"], 0)


if __name__ == "__main__":
    unittest.main()
