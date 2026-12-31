"""Retain one unsigned installer for restricted, non-executing review only.

Only the dedicated private, owner-controlled GitHub staging repo may run the
build entrypoint. The public repo contains the template, not an active upload
workflow. This is not a Defender test, signing service, or publication gate.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
CHECK = runpy.run_path(str(ROOT / "scripts/build-advanced-hud-setup-check.py"))
REPO = "CMDRWolf258/mongrels-release-staging"
SOURCE_REPO = "https://github.com/CMDRWolf258/mongrels-squadron.git"
HELD_COMMIT = "80fe6d61caac41a1e1d8b71303d0a85767a5baba"
HELD_HASH = "cd7e36b52a2e7e86b91a53cd7f042dddd298aa37996a60e6a5b152ec30836f6e"
SETUP = "MongrelHUDAdvancedSetup.exe"
RECEIPT = "restricted-setup-receipt.json"
PURPOSE = "unsigned-restricted-review-only"
SHA40 = re.compile(r"[a-f0-9]{40}")
SHA64 = re.compile(r"[a-f0-9]{64}")
NUMBER = re.compile(r"[1-9][0-9]*")

def require(condition, message):
    if not condition:
        raise ValueError("Restricted setup stage: " + message)

def valid_source(source):
    require(isinstance(source, str) and SHA40.fullmatch(source)
            and source != HELD_COMMIT, "expected non-held exact source commit")

def valid_lane(env):
    require(env.get("GITHUB_ACTIONS") == "true"
            and env.get("GITHUB_REPOSITORY") == REPO
            and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and env.get("RUNNER_OS") == "Windows"
            and env.get("RUNNER_ARCH") == "X64"
            and env.get("MONGREL_RESTRICTED_REVIEW") == "true",
            "must be explicitly dispatched on the dedicated private hosted Windows lane")
    for key in ("GITHUB_REPOSITORY_ID", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"):
        require(NUMBER.fullmatch(env.get(key, "")), "missing " + key)
    require(SHA40.fullmatch(env.get("GITHUB_SHA", "")), "missing staging workflow revision")

def private_identity(record, expected_id):
    require(isinstance(record, dict) and record.get("full_name") == REPO
            and type(record.get("id")) is int and str(record["id"]) == expected_id
            and record.get("private") is True and record.get("visibility") == "private"
            and record.get("fork") is False and record.get("archived") is False,
            "repository is not the dedicated private non-fork destination")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected GitHub API redirect")

def verify_private_repo(env):
    valid_lane(env)
    token = env.get("GH_TOKEN")
    require(bool(token), "read-only GitHub token missing")
    endpoint = "https://api.github.com/repos/" + REPO
    request = urllib.request.Request(endpoint, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Mongrel-restricted-stage-check",
    })
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
        data = response.read(1024**2 + 1)
        require(len(data) <= 1024**2, "oversized repository response")
    private_identity(json.loads(data), env["GITHUB_REPOSITORY_ID"])

def verify_source_commit(source):
    valid_source(source)
    local = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    # Direct public upstream lookup (no authentication, no branch/tag alias).
    remote = subprocess.check_output(["git", "ls-remote", SOURCE_REPO, "refs/heads/main"],
                                     cwd=ROOT, text=True, timeout=30).split()
    require(local == source and remote == [source, "refs/heads/main"],
            "checked-out source must equal the current official public main commit")

def safe_file(path):
    require(path.is_file() and not path.is_symlink()
            and not getattr(path.lstat(), "st_file_attributes", 0) & 0x400,
            "missing or unsafe file: " + path.name)

def measure(path):
    safe_file(path)
    size = path.stat().st_size
    require(0 < size <= CHECK["MAX_ARCHIVE"], "unexpected file size")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    require(path.stat().st_size == size, "file changed during measurement")
    return {"bytes": size, "sha256": digest}

def make_receipt(audit, env):
    require(audit["bootloaderTextMatchesPinnedWheel"] is True
            and audit["firstPartyCodeMatches"] == list(CHECK["MODULES"])
            and audit["nativeMatchesReviewed330"] == audit["nativeMemberCount"] == 68
            and audit["nativeNamesRequiringReview"] == []
            and audit["executed"] is False and audit["retainedForRelease"] is False,
            "incomplete build-only provenance")
    valid_source(audit["commit"])
    require(audit["runId"] == env["GITHUB_RUN_ID"], "audit run mismatch")
    return {
        "schema": 1, "purpose": PURPOSE, "sourceCommit": audit["commit"],
        "repository": REPO, "repositoryId": env["GITHUB_REPOSITORY_ID"],
        "workflowCommit": env["GITHUB_SHA"], "runId": env["GITHUB_RUN_ID"],
        "runAttempt": env["GITHUB_RUN_ATTEMPT"], "setup": audit["setup"],
        "firstPartyCodeMatches": audit["firstPartyCodeMatches"],
        "nativeMemberCount": 68, "nativeMatchesReviewed330": 68,
        "nativeInventory": audit["nativeInventory"],
        "bootloaderTextMatchesPinnedWheel": True,
        "signatureStatus": "NotSigned", "installerExecuted": False,
        "malwareClearance": False, "eligibleForPublicRelease": False,
    }

def verify_folder(folder, source, env, *, report=True):
    require(folder.is_dir() and not folder.is_symlink()
            and not getattr(folder.lstat(), "st_file_attributes", 0) & 0x400,
            "missing or unsafe stage folder")
    require({p.name for p in folder.iterdir()} == {SETUP, RECEIPT},
            "expected exactly unsigned setup and restricted-review receipt")
    safe_file(folder / RECEIPT)
    require((folder / RECEIPT).stat().st_size <= 128 * 1024, "oversized receipt")
    def unique(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, "duplicate receipt field")
            result[k] = v
        return result
    receipt = json.loads((folder / RECEIPT).read_text(encoding="utf-8"), object_pairs_hook=unique)
    expected_keys = {"schema", "purpose", "sourceCommit", "repository", "repositoryId",
        "workflowCommit", "runId", "runAttempt", "setup", "firstPartyCodeMatches",
        "nativeMemberCount", "nativeMatchesReviewed330", "nativeInventory",
        "bootloaderTextMatchesPinnedWheel", "signatureStatus", "installerExecuted",
        "malwareClearance", "eligibleForPublicRelease"}
    require(isinstance(receipt, dict) and set(receipt) == expected_keys
            and type(receipt["schema"]) is int and receipt["schema"] == 1
            and receipt["purpose"] == PURPOSE
            and receipt["sourceCommit"] == source and receipt["repository"] == REPO
            and receipt["repositoryId"] == env["GITHUB_REPOSITORY_ID"]
            and receipt["workflowCommit"] == env["GITHUB_SHA"]
            and receipt["runId"] == env["GITHUB_RUN_ID"]
            and receipt["runAttempt"] == env["GITHUB_RUN_ATTEMPT"]
            and receipt["firstPartyCodeMatches"] == list(CHECK["MODULES"])
            and receipt["nativeMatchesReviewed330"] == receipt["nativeMemberCount"] == 68
            and receipt["bootloaderTextMatchesPinnedWheel"] is True
            and receipt["signatureStatus"] == "NotSigned"
            and receipt["installerExecuted"] is False
            and receipt["malwareClearance"] is False
            and receipt["eligibleForPublicRelease"] is False,
            "receipt identity/provenance/restriction mismatch")
    valid_source(source)
    inventory = receipt["nativeInventory"]
    baseline = json.loads(CHECK["BASELINE"].read_text(encoding="utf-8"))
    expected = {r["path"]: (r["bytes"], r["sha256"]) for r in baseline}
    require(isinstance(inventory, list) and len(inventory) == len(expected) == 68,
            "native inventory missing or incomplete")
    observed = {}
    for row in inventory:
        require(isinstance(row, dict)
                and set(row) == {"path", "bytes", "sha256", "matchesReviewed330NativeMember"}
                and isinstance(row["path"], str) and row["path"] not in observed
                and type(row["bytes"]) is int and row["bytes"] > 0
                and isinstance(row["sha256"], str) and SHA64.fullmatch(row["sha256"])
                and row["matchesReviewed330NativeMember"] is True,
                "invalid native inventory row")
        observed[row["path"]] = (row["bytes"], row["sha256"])
    require(observed == expected, "native receipt differs from reviewed baseline")
    measured = measure(folder / SETUP)
    require(measured["sha256"] != HELD_HASH and receipt["setup"] == measured,
            "held or changed executable")
    if report:
        print("RESTRICTED_STAGE_RECEIPT " + json.dumps({
            "sourceCommit": source, "setup": measured,
            "receiptSHA256": measure(folder / RECEIPT)["sha256"],
            "runId": env["GITHUB_RUN_ID"], "runAttempt": env["GITHUB_RUN_ATTEMPT"],
            "purpose": PURPOSE}, separators=(",", ":")), flush=True)
    return receipt

def stage_path(env):
    return Path(env["RUNNER_TEMP"]) / (
        "mongrel-restricted-setup-" + env["GITHUB_RUN_ID"] + "-" + env["GITHUB_RUN_ATTEMPT"])

def confirm_unsigned(path):
    env = dict(os.environ, MONGREL_UNSIGNED_SETUP_PATH=str(path))
    response = subprocess.check_output([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
        "(Get-AuthenticodeSignature -LiteralPath $env:MONGREL_UNSIGNED_SETUP_PATH -ErrorAction Stop).Status.ToString()"
    ], env=env, text=True, timeout=30).strip()
    require(response == "NotSigned", "unexpected setup signature status")

def confirm_hold():
    from advanced_hud_release_hold import require_publication_permitted
    try:
        require_publication_permitted()
    except RuntimeError as exc:
        require("public release paused for security review" in str(exc), "unexpected hold state")
    else:
        raise ValueError("Incident hold changed; review restricted workflow before reuse")

def preflight(source, env):
    verify_private_repo(env)
    verify_source_commit(source)
    confirm_hold()

def build(source, env):
    preflight(source, env)
    require(sys.platform == "win32" and sys.version_info[:3] == (3, 12, 10)
            and struct.calcsize("P") == 8 and sys.prefix != sys.base_prefix,
            "expected pinned isolated Windows x64 build environment")
    from importlib.metadata import version
    for package, locked in CHECK["locked_versions"]().items():
        require(version(package) == locked, "unexpected package version: " + package)
    target = stage_path(env)
    require(not target.exists(), "stage directory already exists; no overwrite")
    with tempfile.TemporaryDirectory(prefix="mongrel-private-build-", dir=env["RUNNER_TEMP"]) as directory:
        setup = CHECK["freeze_setup"](Path(directory))
        audit = CHECK["audit_setup"](setup, source_commit=source)
        confirm_unsigned(setup)
        receipt = make_receipt(audit, env)
        target.mkdir()
        shutil.copyfile(setup, target / SETUP)
        (target / RECEIPT).write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        verify_folder(target, source, env)
    print("Exact unsigned setup retained in the private runner pending restricted artifact upload; not executed.")

def self_test():
    env = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": REPO,
           "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": "refs/heads/main",
           "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_OS": "Windows", "RUNNER_ARCH": "X64",
           "MONGREL_RESTRICTED_REVIEW": "true", "GITHUB_REPOSITORY_ID": "123",
           "GITHUB_RUN_ID": "456", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_SHA": "b"*40}
    identity = {"full_name": REPO, "id": 123, "private": True, "visibility": "private",
                "fork": False, "archived": False}
    source = "a"*40
    def rejects(fn, *args):
        try:
            fn(*args)
        except ValueError:
            return
        raise AssertionError("Unsafe input accepted")
    valid_lane(env)
    for key, value in (("GITHUB_REPOSITORY", "CMDRWolf258/mongrels-squadron"),
                       ("GITHUB_EVENT_NAME", "pull_request"), ("GITHUB_REF", "refs/heads/unreviewed"),
                       ("MONGREL_RESTRICTED_REVIEW", "false"), ("RUNNER_ENVIRONMENT", "self-hosted")):
        rejects(valid_lane, dict(env, **{key: value}))
    private_identity(identity, "123")
    rejects(private_identity, dict(identity, private=False, visibility="public"), "123")
    rejects(private_identity, dict(identity, fork=True), "123")
    rejects(private_identity, identity, "999")
    rejects(valid_source, HELD_COMMIT)
    rejects(valid_source, "main")
    with tempfile.TemporaryDirectory() as t:
        folder = Path(t)
        (folder / SETUP).write_bytes(b"inert source-test fixture; not an executable")
        baseline = json.loads(CHECK["BASELINE"].read_text(encoding="utf-8"))
        fixture = {"commit": source, "runId": env["GITHUB_RUN_ID"],
                   "bootloaderTextMatchesPinnedWheel": True,
                   "firstPartyCodeMatches": list(CHECK["MODULES"]),
                   "nativeMatchesReviewed330": 68, "nativeMemberCount": 68,
                   "nativeNamesRequiringReview": [], "executed": False, "retainedForRelease": False,
                   "nativeInventory": [dict(row, matchesReviewed330NativeMember=True) for row in baseline],
                   "setup": measure(folder / SETUP)}
        receipt = make_receipt(fixture, env)
        def save(r):
            (folder / RECEIPT).write_text(json.dumps(r), encoding="utf-8")
        save(receipt)
        verify_folder(folder, source, env, report=False)
        for key, value in (("eligibleForPublicRelease", True), ("malwareClearance", True),
                           ("signatureStatus", "Valid"), ("runId", "999"),
                           ("sourceCommit", HELD_COMMIT)):
            save(dict(receipt, **{key: value}))
            rejects(verify_folder, folder, source, env)
        save(receipt)
        (folder / "extra.zip").write_bytes(b"inert")
        rejects(verify_folder, folder, source, env)
        (folder / "extra.zip").unlink()
        (folder / SETUP).write_bytes(b"tampered inert bytes")
        rejects(verify_folder, folder, source, env)
    print("Restricted-stage source fixtures passed; no build, execution, upload or security approval.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("self-test", "preflight", "build", "pre-upload"))
    parser.add_argument("--source-commit")
    args = parser.parse_args()
    if args.mode == "self-test":
        self_test()
    elif args.mode == "preflight":
        preflight(args.source_commit, os.environ)
    elif args.mode == "build":
        build(args.source_commit, os.environ)
    else:
        preflight(args.source_commit, os.environ)
        verify_folder(stage_path(os.environ), args.source_commit, os.environ)
        confirm_unsigned(stage_path(os.environ) / SETUP)
