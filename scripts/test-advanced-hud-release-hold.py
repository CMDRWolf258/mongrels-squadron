"""Offline tests of exact release containment and older updater behavior."""
from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch

import advanced_hud_release_hold as hold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments/overlay-renderer"))
from advanced_update import select
from advanced_hud_public_release import authorized_review

def reject(call):
    try:
        call()
    except (ValueError, RuntimeError):
        return
    raise AssertionError("Unexpected acceptance")

fixture = {
    "id": hold.RELEASE_ID, "tag_name": hold.TAG,
    "target_commitish": hold.COMMIT, "draft": False, "prerelease": True,
    "name": hold.TITLE,
    "body": "\n".join(["Advanced HUD build sequence: 330",
                      "Advanced HUD commit: " + hold.COMMIT, hold.APPROVED, "",
                      hold.DOWNLOAD, "Windows publisher review: unsigned-and-reviewed",
                      "", "Source offers:", "https://example.invalid/source"]),
    "assets": [
        {"name": name, "size": size, "digest": digest, "state": "uploaded",
         "browser_download_url": f"https://github.com/{hold.REPO}/releases/download/{hold.TAG}/{name}"}
        for name, (size, digest) in hold.EXPECTED.items()
    ],
}
# Current source has the local incident denylist as well. Even accidental
# restoration of the old metadata must not make build 330 selectable again.
reject(lambda: select([fixture], 327))
metadata = hold.held_patch(fixture)
assert set(metadata) == {"name", "body"}
assert hold.APPROVED not in metadata["body"]
assert hold.HELD in metadata["body"]
assert "https://example.invalid/source" in metadata["body"]
paused = {**fixture, **metadata}
assert hold.held_patch(paused) is None
assert paused["assets"] == fixture["assets"]
# Already-installed clients must refuse this newer release, not silently
# downgrade to an older release. Test the actual deployed selection logic.
reject(lambda: select([paused], 327))
older = deepcopy(fixture)
older["tag_name"] = "mongrel-hud-advanced-" + "a" * 12
older["body"] = "Advanced HUD build sequence: 327\nAdvanced HUD commit: " + "a" * 40 + "\n" + hold.APPROVED
for a in older["assets"]:
    a["browser_download_url"] = a["browser_download_url"].replace(hold.TAG, older["tag_name"])
assert select([older], 0)["sequence"] == 327
reject(lambda: select([older, paused], 0))
for key, value in (("id", 0), ("tag_name", "other"), ("target_commitish", "0" * 40),
                   ("draft", True), ("prerelease", False), ("name", "changed")):
    reject(lambda: hold.held_patch({**fixture, key: value}))
bad = deepcopy(fixture)
bad["assets"][0]["digest"] = "sha256:" + "0" * 64
reject(lambda: hold.held_patch(bad))
reject(lambda: hold.held_patch({**fixture, "body": fixture["body"] + "\n" + hold.APPROVED}))
reject(lambda: hold.held_patch({**paused, "body": paused["body"] + "\n" + hold.APPROVED}))
reject(hold.require_publication_permitted)
# Even an old valid distribution approval cannot bypass the security hold;
# verification fails before consulting GitHub or approval records.
with patch("advanced_hud_public_release.auth_environment", side_effect=AssertionError("must not reach ordinary authorization")):
    reject(lambda: authorized_review("a" * 64))
print("Build 330 hold: validated identity, asset preservation, idempotency, original updater rejection and blocked future public authorization.")
