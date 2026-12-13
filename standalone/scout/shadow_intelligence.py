"""Read-only standalone adapter for Scout's existing intelligence projector.

Use the actual plugin implementation, not a copy of its event vocabulary.
No collector, database, transport, credentials or EDMC lifecycle is started.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

CORE_PATH = Path(__file__).resolve().parents[2] / "downloads" / "mongrel-scout" / "intelligence.py"
MAX_PROJECTED_BYTES = 64 * 1024


def load_core():
    if getattr(sys, "frozen", False):
        import intelligence
        return intelligence
    spec = importlib.util.spec_from_file_location("mongrel_shared_intelligence", CORE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("shared_intelligence_unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ShadowIntelligence:
    """One last bounded projection per recognized category, scoped to one commander."""

    def __init__(self):
        self.core = load_core()
        self.commander = ""
        self.latest: dict[str, dict[str, Any]] = {}
        self.counts: dict[str, int] = {}

    def reset(self, commander: str = ""):
        self.commander = commander
        self.latest.clear()
        self.counts.clear()

    def observe(self, commander: str, entry: dict) -> bool:
        if commander != self.commander:
            self.reset(commander)
        if not commander or not isinstance(entry, dict):
            return False
        event = entry.get("event")
        if not isinstance(event, str) or event not in self.core.EVENTS:
            return False
        timestamp = entry.get("timestamp")
        if self.core.valid_time(timestamp) is None:
            return False
        category = self.core.EVENTS[event]
        try:
            fields, _ = self.core.project(entry, category)
            value = {"event": event, "timestamp": timestamp, "fields": fields}
            if len(self.core.encoded(value).encode("utf-8")) > MAX_PROJECTED_BYTES:
                return False
        except (ValueError, TypeError, OverflowError, RecursionError):
            return False
        self.latest[category] = value
        self.counts[category] = min(self.counts.get(category, 0) + 1, 2**63 - 1)
        return True

    def snapshot(self):
        # Detached results: consumers cannot mutate retained data.
        import json
        return {"historicalOnly": True, "liveGalaxyVerified": False,
                "counts": dict(self.counts),
                "latest": json.loads(self.core.encoded(self.latest))}
