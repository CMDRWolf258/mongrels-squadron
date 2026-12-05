"""Regression checks for BGS publication guardrails; no live API calls."""
import unittest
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


if __name__ == "__main__":
    unittest.main()
