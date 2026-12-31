"""Emergency release containment for Advanced HUD build 330.

This tool changes only the title and approval text of the exact affected
release; it never removes, downloads, uploads, modifies or executes assets.
It is not a malware scanner and is not clearance to resume distribution.
"""
import json
import os
import re
import subprocess

REPO = "CMDRWolf258/mongrels-squadron"
RELEASE_ID = 504351439
TAG = "mongrel-hud-advanced-80fe6d61caac"
COMMIT = "80fe6d61caac41a1e1d8b71303d0a85767a5baba"
TITLE = "Mongrel HUD Advanced · build 330"
HELD_TITLE = TITLE + " — SECURITY HOLD"
APPROVED = "Advanced HUD distribution: approved"
HELD = "Advanced HUD distribution: held-for-security-review"
DOWNLOAD = ("Download the Windows setup executable. Third-party notices are available as a separate asset. "
            "The first installation requires acceptance of the Microsoft runtime terms included in setup; "
            "open-source software retains its own licenses.")
NOTICE = ("**SECURITY HOLD — do not install or update Advanced HUD from this release.** "
          "A Windows Defender detection of the setup file is under investigation. "
          "The original release assets are retained as evidence; their availability is not clearance. "
          "Do not bypass antivirus warnings. Third-party notices and source offers are retained.")
EXPECTED = {
    "advanced-public-receipt.json": (1009, "sha256:b2857f7370fc2a5527dcc889d345be3bec52af6106d4872a29be0c6af116b679"),
    "MongrelHUDAdvanced-Delta-327-cf45327dfd2203850594fbea132f82427bd7ee55.zip": (15662346, "sha256:84345489d1c33efb50c130a3907ee28252bea9210354dfd388f8b61c4ef17892"),
    "MongrelHUDAdvanced-ThirdPartyNotices.zip": (3621949, "sha256:e2a0ac373156d5a9611b5443767f4e5e0fd1b19db92c522abce68204fab0b5cf"),
    "MongrelHUDAdvanced-Windows.zip": (315906280, "sha256:7f4e3d38ed8aceed1a512026f6f6a29e0819fc710a1461ce99b4eff4a26df066"),
    "MongrelHUDAdvancedSetup.exe": (12817501, "sha256:cd7e36b52a2e7e86b91a53cd7f042dddd298aa37996a60e6a5b152ec30836f6e"),
}

def require_publication_permitted():
    """Separate from distribution review; no ordinary approval clears this hold."""
    raise RuntimeError(
        "Advanced HUD public release paused for security review of build 330. "
        "A new source-controlled security qualification and explicit reopening "
        "decision are required; ordinary release approval is insufficient."
    )

def validate_identity(data):
    if not isinstance(data, dict) or (
        data.get("id"), data.get("tag_name"), data.get("target_commitish"),
        data.get("draft"), data.get("prerelease")
    ) != (RELEASE_ID, TAG, COMMIT, False, True):
        raise ValueError("Unexpected release identity; no metadata changed")
    rows = data.get("assets")
    if not isinstance(rows, list) or len(rows) != len(EXPECTED):
        raise ValueError("Unexpected release assets; no metadata changed")
    actual = {}
    for a in rows:
        if not isinstance(a, dict) or a.get("state") != "uploaded" or a.get("name") in actual:
            raise ValueError("Unexpected asset record")
        actual[a.get("name")] = (a.get("size"), a.get("digest"))
    if actual != EXPECTED:
        raise ValueError("Release asset digest or size differs; no metadata changed")

def held_patch(data):
    """Return the exact safe metadata patch, or None for an already-held release."""
    validate_identity(data)
    body = data.get("body")
    if not isinstance(body, str):
        raise ValueError("Missing release notes")
    lines = body.splitlines()
    if (lines.count("Advanced HUD build sequence: 330") != 1
            or lines.count("Advanced HUD commit: " + COMMIT) != 1):
        raise ValueError("Unexpected release notes identity")
    # The existing updater's parser accepts this exact anchored approval marker.
    approved_lines = re.findall(r"(?m)^Advanced HUD distribution: approved[ \t\r]*$", body)
    if (data.get("name") == HELD_TITLE and lines.count(HELD) == 1
            and not approved_lines and NOTICE in body and DOWNLOAD not in body):
        return None
    if (data.get("name") != TITLE or lines.count(APPROVED) != 1 or len(approved_lines) != 1
            or HELD in lines or body.count(DOWNLOAD) != 1 or NOTICE in body):
        raise ValueError("Unexpected existing approval/notes; review manually")
    new_body = body.replace(APPROVED, HELD, 1).replace(DOWNLOAD, NOTICE, 1)
    return {"name": HELD_TITLE, "body": new_body}

def gh_api(*args, payload=None):
    command = ["gh", "api", *args]
    if payload is not None:
        command += ["--input", "-"]
    result = subprocess.run(command, input=None if payload is None else json.dumps(payload),
                            text=True, capture_output=True, check=True)
    return json.loads(result.stdout)

def main():
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_REPOSITORY") != REPO
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") != "push"):
        raise RuntimeError("Apply hold only on an official main-branch push")
    uri = f"repos/{REPO}/releases/{RELEASE_ID}"
    before = gh_api(uri)
    patch = held_patch(before)
    if patch is not None:
        gh_api("--method", "PATCH", uri, payload=patch)
    after = gh_api(uri)
    if held_patch(after) is not None:
        raise RuntimeError("Release hold not verified")
    if patch is not None and (after["name"] != patch["name"] or after["body"] != patch["body"]):
        raise RuntimeError("Unexpected release metadata after hold")
    print(f"Verified build 330 security hold for {TAG}: approval marker withdrawn, all five asset digests and sizes preserved.")
    print("Direct links remain available as evidence; do not install or update. No file was uploaded or executed.")

if __name__ == "__main__":
    main()
