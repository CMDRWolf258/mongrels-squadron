"""Exact-byte Advanced HUD security review guard.

This is a verifier of a separately reviewed lab evidence record, not a
scanner or signing service. It must not create a real approval. The incident
hold stays independent, and the original build is not eligible for release.
No staged file is executed or extracted to an executable location.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import zipfile

SETUP = "MongrelHUDAdvancedSetup.exe"
PACKAGE = "MongrelHUDAdvanced-Windows.zip"
NOTICES = "MongrelHUDAdvanced-ThirdPartyNotices.zip"
RECEIPT = "advanced-public-receipt.json"
ASSET_NAMES = frozenset({SETUP, PACKAGE, NOTICES, RECEIPT})
RENDERER = "renderer.zip"
HUD = "MongrelHUDCandidate.exe"
OVERLAY = "MongrelOverlayCandidate.exe"
ROOT = Path(__file__).resolve().parents[1]
APPROVAL = ROOT / "docs/advanced-hud-final-security-approval.json"
EVIDENCE = ROOT / "docs/advanced-hud-final-security-evidence.json"
HELD_SETUP = "cd7e36b52a2e7e86b91a53cd7f042dddd298aa37996a60e6a5b152ec30836f6e"
HELD_COMMIT = "80fe6d61caac41a1e1d8b71303d0a85767a5baba"
HEX = re.compile(r"[a-f0-9]{64}")
REV = re.compile(r"[a-f0-9]{40}")
CHECKS = frozenset({
    "ActiveDefender", "RealTimeProtection", "BehaviorMonitor",
    "DownloadProtection", "OnAccessProtection", "ArchiveScanning",
    "FreshSignatures", "CloudProtectionEnabled", "NeverSendAutomaticSamples",
    "NoConfiguredPathExtensionProcessExclusions", "TestFolderAndExpectedTargetsNotExcluded",
})
MAX_ASSET = 2 * 1024**3
MAX_PAYLOAD = 6 * 1024**3
MAX_MEMBER = 2 * 1024**3
MAX_FILES = 28000
MAX_RECORD = 8 * 1024**2


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def require(condition, message):
    if not condition:
        raise ValueError("Security qualification: " + message)


def exact_keys(obj, keys, message):
    require(isinstance(obj, dict) and set(obj) == set(keys), message)


def no_duplicate_keys(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate JSON field")
        out[key] = value
    return out


def read_record(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and not getattr(path.lstat(),"st_file_attributes",0)&0x400,
            "missing or unsafe reviewed evidence record")
    require(path.stat().st_size <= MAX_RECORD, "oversized reviewed evidence record")
    data = path.read_bytes()
    return data, json.loads(data, object_pairs_hook=no_duplicate_keys)


def stream_hash(stream, limit, copy=None):
    h = hashlib.sha256()
    size = 0
    while chunk := stream.read(1024*1024):
        size += len(chunk)
        require(size <= limit, "measured file exceeds limit")
        h.update(chunk)
        if copy is not None:
            copy.write(chunk)
    return {"size": size, "digest": "sha256:" + h.hexdigest()}


def file_measure(path):
    require(path.is_file() and not path.is_symlink() and not getattr(path.lstat(),"st_file_attributes",0)&0x400,
            "missing or unsafe stage file")
    size = path.stat().st_size
    require(0 < size <= MAX_ASSET, "stage file size out of range")
    with path.open("rb") as f:
        measured = stream_hash(f, size)
    require(measured["size"] == size, "stage file changed during measurement")
    return measured


def safe_member(info):
    name = info.filename
    parts = PurePosixPath(name).parts
    require(bool(name) and not name.startswith("/") and "\\" not in name and ":" not in name
            and all(part not in ("", ".", "..") for part in name.split("/"))
            and str(PurePosixPath(name)) == name
            and not info.is_dir() and stat.S_IFMT(info.external_attr >> 16) in (0,stat.S_IFREG)
            and not info.flag_bits & 1, "unsafe or encrypted archive entry")
    require(bool(parts) and 0 <= info.file_size <= MAX_MEMBER, "archive member size out of range")
    return name


def add_zip_rows(z, rows, prefix="", nested=None):
    seen = set()
    total = sum_size(rows)
    for info in z.infolist():
        name = safe_member(info)
        require(name.casefold() not in seen, "duplicate archive entry")
        seen.add(name.casefold())
        key = prefix + name
        require(key not in rows and len(rows) < MAX_FILES, "archive entry count or key invalid")
        total += info.file_size
        require(total <= MAX_PAYLOAD, "archive expansion limit")
        with z.open(info, "r") as source:
            measured = stream_hash(source, info.file_size, nested if name == RENDERER and not prefix else None)
        require(measured["size"] == info.file_size, "archive member changed during measurement")
        rows[key] = measured


def sum_size(rows):
    return sum(x["size"] for x in rows.values())


def measure_stage(folder):
    """Hash final top-level files and every outer/renderer file without executing them."""
    folder = Path(folder)
    require(folder.is_dir() and not folder.is_symlink(), "missing or unsafe stage folder")
    require({p.name for p in folder.iterdir()} == ASSET_NAMES,
            "expected exact four final assets; no late additions or unreviewed delta")
    assets = {name: file_measure(folder/name) for name in sorted(ASSET_NAMES)}
    require(assets[SETUP]["digest"] != "sha256:" + HELD_SETUP, "held setup not eligible")
    payload = {}
    with tempfile.SpooledTemporaryFile(max_size=8*1024**2, mode="w+b") as inner:
        with zipfile.ZipFile(folder/PACKAGE) as outer:
            require(RENDERER in outer.namelist(), "renderer archive missing")
            add_zip_rows(outer, payload, nested=inner)
        inner.seek(0)
        with zipfile.ZipFile(inner) as renderer:
            add_zip_rows(renderer, payload, prefix=RENDERER+"::")
    require({SETUP, HUD, RENDERER, RENDERER+"::"+OVERLAY} <= set(payload),
            "first-party executables absent from staged package")
    require(payload[SETUP] == assets[SETUP], "versioned updater differs from standalone setup")
    executables = {"setup": assets[SETUP], "installedUpdater": payload[SETUP],
                   "hud": payload[HUD], "overlay": payload[RENDERER+"::"+OVERLAY]}
    return {"assets": assets, "payloadFileCount": len(payload),
            "payloadInventorySHA256": digest(canonical(payload)),
            "executables": executables}


def utc(text):
    require(isinstance(text,str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z",text),
            "timestamp must be explicit UTC")
    try:
        return datetime.fromisoformat(text.replace("Z","+00:00"))
    except ValueError as e:
        raise ValueError("Security qualification: invalid UTC timestamp") from e


def check_readiness(ready):
    exact_keys(ready, CHECKS, "missing/extra protected-lab readiness checks")
    require(all(v is True for v in ready.values()), "protected lab readiness failed")


def require_completed(scan, label):
    exact_keys(scan, {"result","explicitTargetCompleted","detectionCount","skippedCount","errorCount","logSHA256"},
               label + " incomplete scan evidence")
    require(scan["result"] == "completed-no-detections" and scan["explicitTargetCompleted"] is True
            and all(type(scan[k]) is int and scan[k] == 0 for k in ("detectionCount","skippedCount","errorCount"))
            and isinstance(scan["logSHA256"],str) and HEX.fullmatch(scan["logSHA256"]),
            label + " scan skipped, ambiguous, errored, detected, or lacks reviewed log digest")


def verify_qualification(measured, commit, sequence, review, evidence_raw, *, windows_trust, now=None):
    """Require separately owner-reviewed evidence for precisely measured final bytes."""
    require(isinstance(commit,str) and REV.fullmatch(commit) and commit != HELD_COMMIT
            and type(sequence) is int and sequence > 330, "held or invalid build identity")
    require(windows_trust in ("signed-and-reviewed", "unsigned-and-reviewed"),
            "explicit distribution trust mode required")
    exact_keys(review, {"schema","commit","sequence","assets","approved","reviewer","reviewedUTC",
                        "evidenceSHA256","incidentDispositionReviewed","windowsTrust","publisherSubject"},
               "missing separate owner security review")
    require(type(review["schema"]) is int and review["schema"] == 2 and review["commit"] == commit
            and type(review["sequence"]) is int and review["sequence"] == sequence
            and review["assets"] == measured["assets"] and review["approved"] is True
            and review["incidentDispositionReviewed"] is True
            and isinstance(review["reviewer"],str) and review["reviewer"].strip()
            and review["windowsTrust"] == windows_trust
            and review["evidenceSHA256"] == digest(evidence_raw), "review not bound to exact final bytes and evidence")
    signed = windows_trust == "signed-and-reviewed"
    if signed:
        require(isinstance(review["publisherSubject"],str) and review["publisherSubject"].strip(),
                "signed review requires a verified publisher subject")
    else:
        require(review["publisherSubject"] is None,
                "unsigned review must not claim a verified publisher")
    evidence = json.loads(evidence_raw, object_pairs_hook=no_duplicate_keys)
    exact_keys(evidence, {"schema","commit","sequence","assets","environment","assetScans",
                         "payload","publishers","protectedDownload","windowsTrust"}, "incomplete lab record")
    require(type(evidence["schema"]) is int and evidence["schema"] == 2 and evidence["commit"] == commit
            and type(evidence["sequence"]) is int and evidence["sequence"] == sequence
            and evidence["assets"] == measured["assets"] and evidence["windowsTrust"] == windows_trust,
            "lab evidence not bound to exact final bytes and reviewed trust mode")
    env = evidence["environment"]
    exact_keys(env, {"kind","engine","signatureVersion","signatureUpdatedUTC","scanStartedUTC","scanCompletedUTC",
                      "startChecks","endChecks"}, "incomplete protected Windows environment evidence")
    require(env["kind"] == "disposable-windows-vm" and env["engine"] == "Microsoft Defender Antivirus"
            and isinstance(env["signatureVersion"],str)
            and re.fullmatch(r"\d+(?:\.\d+){3}",env["signatureVersion"]), "wrong lab, engine or definitions")
    check_readiness(env["startChecks"])
    check_readiness(env["endChecks"])
    updated, start, end, reviewed = (utc(env["signatureUpdatedUTC"]),utc(env["scanStartedUTC"]),
                                     utc(env["scanCompletedUTC"]),utc(review["reviewedUTC"]))
    now = now or datetime.now(timezone.utc)
    require(updated <= start <= end <= reviewed <= now and end-updated <= timedelta(hours=48)
            and now-end <= timedelta(days=7), "stale signatures/review, chronology or future timestamp")
    exact_keys(evidence["assetScans"], ASSET_NAMES, "not every exact distribution asset was scanned")
    for name, scan in evidence["assetScans"].items():
        require_completed(scan, name)
    payload = evidence["payload"]
    exact_keys(payload, {"fileCount","inventorySHA256","scan"}, "missing expanded full and renderer archive evidence")
    require(type(payload["fileCount"]) is int and payload["fileCount"] == measured["payloadFileCount"]
            and payload["inventorySHA256"] == measured["payloadInventorySHA256"],
            "expanded full/renderer archive scan inventory mismatch")
    require_completed(payload["scan"], "expanded package and renderer")
    download = evidence["protectedDownload"]
    exact_keys(download, {"asset","digest","result","markOfTheWeb","realTimeProtection","noDetection","logSHA256"},
               "missing ordinary protected installer download evidence")
    require(download["asset"] == SETUP and download["digest"] == measured["assets"][SETUP]["digest"]
            and download["result"] == "completed" and download["markOfTheWeb"] is True
            and download["realTimeProtection"] is True and download["noDetection"] is True
            and isinstance(download["logSHA256"],str) and HEX.fullmatch(download["logSHA256"]),
            "normal protected download not demonstrated for exact setup")
    exact_keys(evidence["publishers"], measured["executables"], "missing first-party publisher evidence")
    for label, measured_exe in measured["executables"].items():
        signer = evidence["publishers"][label]
        exact_keys(signer, {"asset","status","subject","certificateThumbprint"}, "incomplete Authenticode evidence")
        require(signer["asset"] == measured_exe, "changed executable after trust inspection")
        if signed:
            require(signer["status"] == "Valid" and signer["subject"] == review["publisherSubject"]
                    and isinstance(signer["certificateThumbprint"],str)
                    and re.fullmatch(r"[A-Fa-f0-9]{40}",signer["certificateThumbprint"]),
                    "unsigned, invalid or wrong publisher executable")
        else:
            # A missing, failed, invalid, untrusted, or mixed signature is
            # not the same observation as an explicitly reviewed unsigned file.
            require(signer["status"] == "NotSigned" and signer["subject"] is None
                    and signer["certificateThumbprint"] is None,
                    "unsigned review requires exact NotSigned status and no publisher certificate")
    return digest(evidence_raw)


def require_final_asset_security(folder, wanted, revision, sequence, *, windows_trust):
    # Only a maintainer-reviewed independent record on official source control
    # can authorize exact bytes; build staging cannot author its own approval.
    measured = measure_stage(folder)
    require(measured["assets"] == wanted, "stage bytes differ from publication inventory")
    _, review = read_record(APPROVAL)
    evidence_raw, _ = read_record(EVIDENCE)
    return verify_qualification(measured, revision, sequence, review, evidence_raw,
                                windows_trust=windows_trust)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",type=Path)
    args = parser.parse_args()
    print(json.dumps(measure_stage(args.stage),indent=2,sort_keys=True))
    print("Measurement only: no security approval, scan, publication, or installer execution.",file=__import__("sys").stderr)


if __name__ == "__main__":
    main()
