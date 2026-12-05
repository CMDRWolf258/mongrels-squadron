"""Regression checks for BGS publication guardrails; no live API calls."""
import unittest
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


if __name__ == "__main__":
    unittest.main()
