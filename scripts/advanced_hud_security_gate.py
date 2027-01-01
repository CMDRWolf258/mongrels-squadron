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
    "FreshSignatures", "CloudProtectionEnabled", "PUAProtection",
    "LocalNonSharedInspectionFolder",
    "NoConfiguredPathExtensionProcessExclusions", "TestFolderAndExpectedTargetsNotExcluded",
})
WORKSTATION = "owner-workstation-nonexecuting"
VM = "disposable-windows-vm"
ENVIRONMENTS = frozenset({WORKSTATION, VM})
SCAN_ID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
# Narrowly scoped alternative evidence path for the already sealed Build 331.
# This draft requires separate explicit review; no automatic downgrade of a
# download or guessed start-time exclusion result is permitted.
BUILD331_SOURCE = 'cb8f91a5517959d04647269b02ce5280ec2db0fb'
BUILD331_SEQUENCE = 331
BUILD331_CHECKPOINT = {"size":332398267,"digest":"sha256:318626a588e5631d80e9589b214289e8a0f57149cae522217ba838c5443bdee0"}
BUILD331_MEASUREMENT = {'assets': {'MongrelHUDAdvanced-ThirdPartyNotices.zip': {'digest': 'sha256:35fa071665b55f4bde591b751ee0a8f2e26b2950549d3bb17d6d5ae09bf4d6be',
                                                         'size': 3621939},
            'MongrelHUDAdvanced-Windows.zip': {'digest': 'sha256:466a4c17905d8635bd3369cc7bb5147a806f4489330bba84bbf84223a39a6425',
                                               'size': 315914695},
            'MongrelHUDAdvancedSetup.exe': {'digest': 'sha256:b9f32f504d40018447e8e846ee94b1ba706382dee0b6fe9a12f4fe9f8236562d',
                                            'size': 12820280},
            'advanced-public-receipt.json': {'digest': 'sha256:940e1f488e2bd873a5c82442e1bdcc862470b7c4c86113dc41f4dbda75899043',
                                             'size': 832}},
 'executables': {'hud': {'digest': 'sha256:a32f4bb09eb652f4636d61b7650f3666eaa9d91f5de4f5fb004a99f5d23b8d19',
                         'size': 428032},
                 'installedUpdater': {'digest': 'sha256:b9f32f504d40018447e8e846ee94b1ba706382dee0b6fe9a12f4fe9f8236562d',
                                      'size': 12820280},
                 'overlay': {'digest': 'sha256:5f70b281ba95c4e1322a26254b0cc066b4f56cb946caa734931d84dccce2d3cd',
                             'size': 2311437},
                 'setup': {'digest': 'sha256:b9f32f504d40018447e8e846ee94b1ba706382dee0b6fe9a12f4fe9f8236562d',
                           'size': 12820280}},
 'payloadFileCount': 4800,
 'payloadInventorySHA256': '70574a0b8157dd0a01245848aa939f94bf083a4df96aa4387dabda85e049f1c5'}
DIRECT = "direct-marked-setup"
MARKED_CHECKPOINT = "direct-observed-and-marked-checkpoint"
START_TARGET_VERIFIED = "verified-at-start"
START_TARGET_NOT_RETAINED = "start-output-not-retained-end-verified"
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


def check_readiness(ready, *, target_not_retained=False):
    exact_keys(ready, CHECKS, "missing/extra protected Windows readiness checks")
    for key, value in ready.items():
        if key == "TestFolderAndExpectedTargetsNotExcluded" and target_not_retained:
            # Unknown original output is neither excluded nor verified.
            require(value is None, "missing start output must be recorded as unknown")
        else:
            require(value is True, "protected Windows readiness failed")



def require_completed(scan, label, expected_digest):
    exact_keys(scan, {"result","explicitTargetCompleted","detectionCount","skippedCount","errorCount","logSHA256",
                      "scanId","preScanDigest","postScanDigest"}, label + " incomplete scan evidence")
    require(scan["result"] == "completed-no-detections" and scan["explicitTargetCompleted"] is True
            and all(type(scan[k]) is int and scan[k] == 0 for k in ("detectionCount","skippedCount","errorCount"))
            and isinstance(scan["logSHA256"],str) and HEX.fullmatch(scan["logSHA256"])
            and isinstance(scan["scanId"],str) and SCAN_ID.fullmatch(scan["scanId"])
            and scan["preScanDigest"] == scan["postScanDigest"] == expected_digest,
            label + " scan skipped, ambiguous, errored, detected, or differs from verified bytes")


def verify_qualification(measured, commit, sequence, review, evidence_raw, *, windows_trust, now=None):
    """Require separately owner-reviewed evidence for precisely measured final bytes."""
    require(isinstance(commit,str) and REV.fullmatch(commit) and commit != HELD_COMMIT
            and type(sequence) is int and sequence > 330, "held or invalid build identity")
    require(windows_trust in ("signed-and-reviewed", "unsigned-and-reviewed"),
            "explicit distribution trust mode required")
    exact_keys(review, {"schema","commit","sequence","assets","approved","reviewer","reviewedUTC",
                        "evidenceSHA256","incidentDispositionReviewed","windowsTrust","publisherSubject",
                        "environmentKind","sampleSubmissionConsent","ownerSamplePreferenceReviewed",
                        "nonIsolatedWorkstationReviewed","protectedDownloadRoute","archiveDownloadEvidenceReviewed",
                        "retrospectiveTargetExclusionReviewed"},
               "missing separate owner security review")
    require(type(review["schema"]) is int and review["schema"] == 4 and review["commit"] == commit
            and type(review["sequence"]) is int and review["sequence"] == sequence
            and review["assets"] == measured["assets"] and review["approved"] is True
            and review["incidentDispositionReviewed"] is True
            and review["environmentKind"] in ENVIRONMENTS
            and review["ownerSamplePreferenceReviewed"] is True
            and review["protectedDownloadRoute"] in (DIRECT, MARKED_CHECKPOINT)
            and review["archiveDownloadEvidenceReviewed"] is (review["protectedDownloadRoute"] == MARKED_CHECKPOINT)
            and type(review["retrospectiveTargetExclusionReviewed"]) is bool
            and review["nonIsolatedWorkstationReviewed"] is (review["environmentKind"] == WORKSTATION)
            and type(review["sampleSubmissionConsent"]) is int
            and review["sampleSubmissionConsent"] in ((1,2) if review["environmentKind"] == WORKSTATION else (2,))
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
    require(type(evidence["schema"]) is int and evidence["schema"] == 4 and evidence["commit"] == commit
            and type(evidence["sequence"]) is int and evidence["sequence"] == sequence
            and evidence["assets"] == measured["assets"] and evidence["windowsTrust"] == windows_trust,
            "protected Windows evidence not bound to exact final bytes and reviewed trust mode")
    env = evidence["environment"]
    exact_keys(env, {"kind","engine","signatureVersion","signatureUpdatedUTC","scanStartedUTC","scanCompletedUTC",
                      "startChecks","endChecks","startLogSHA256","endLogSHA256",
                      "sampleSubmissionConsentStart","sampleSubmissionConsentEnd",
                      "nonExecutingOnly","securitySettingsUnchanged","noManualSampleSubmission","startTargetObservation"},
               "incomplete protected Windows environment evidence")
    require(env["kind"] == review["environmentKind"] and env["kind"] in ENVIRONMENTS
            and env["engine"] == "Microsoft Defender Antivirus"
            and all(env[k] is True for k in ("nonExecutingOnly","securitySettingsUnchanged","noManualSampleSubmission"))
            and all(type(env[k]) is int and env[k] == review["sampleSubmissionConsent"]
                    for k in ("sampleSubmissionConsentStart","sampleSubmissionConsentEnd"))
            and all(isinstance(env[k],str) and HEX.fullmatch(env[k]) for k in ("startLogSHA256","endLogSHA256"))
            and isinstance(env["signatureVersion"],str)
            and re.fullmatch(r"\d+(?:\.\d+){3}",env["signatureVersion"]), "wrong environment, protection attestation, sample preference, engine or definitions")
    target_not_retained = env["startTargetObservation"] == START_TARGET_NOT_RETAINED
    require(env["startTargetObservation"] in (START_TARGET_VERIFIED, START_TARGET_NOT_RETAINED)
            and review["retrospectiveTargetExclusionReviewed"] is target_not_retained,
            "start target observation not explicitly reviewed")
    if target_not_retained or review["protectedDownloadRoute"] == MARKED_CHECKPOINT:
        require(commit == BUILD331_SOURCE and sequence == BUILD331_SEQUENCE and measured == BUILD331_MEASUREMENT
                and env["kind"] == WORKSTATION, "alternate evidence is limited to exact reviewed Build 331")
    check_readiness(env["startChecks"], target_not_retained=target_not_retained)
    check_readiness(env["endChecks"])
    updated, start, end, reviewed = (utc(env["signatureUpdatedUTC"]),utc(env["scanStartedUTC"]),
                                     utc(env["scanCompletedUTC"]),utc(review["reviewedUTC"]))
    now = now or datetime.now(timezone.utc)
    require(updated <= start <= end <= reviewed <= now and end-updated <= timedelta(hours=48)
            and now-end <= timedelta(days=7), "stale signatures/review, chronology or future timestamp")
    exact_keys(evidence["assetScans"], ASSET_NAMES, "not every exact distribution asset was scanned")
    for name, scan in evidence["assetScans"].items():
        require_completed(scan, name, measured["assets"][name]["digest"])
    payload = evidence["payload"]
    exact_keys(payload, {"fileCount","inventorySHA256","scan"}, "missing expanded full and renderer archive evidence")
    require(type(payload["fileCount"]) is int and payload["fileCount"] == measured["payloadFileCount"]
            and payload["inventorySHA256"] == measured["payloadInventorySHA256"],
            "expanded full/renderer archive scan inventory mismatch")
    require_completed(payload["scan"], "expanded package and renderer", "sha256:"+measured["payloadInventorySHA256"])
    scans = [*evidence["assetScans"].values(), payload["scan"]]
    require(len({scan["scanId"] for scan in scans}) == len(scans), "a scan ID was reused across distinct targets")
    download = evidence["protectedDownload"]
    exact_keys(download, {"asset","digest","result","markOfTheWeb","zoneId","realTimeProtection","noDetection",
                          "logSHA256","route","checkpoint"}, "missing ordinary protected download evidence")
    require(download["asset"] == SETUP and download["digest"] == measured["assets"][SETUP]["digest"]
            and download["result"] == "completed" and download["realTimeProtection"] is True
            and download["noDetection"] is True and download["route"] == review["protectedDownloadRoute"]
            and isinstance(download["logSHA256"],str) and HEX.fullmatch(download["logSHA256"]),
            "normal protected direct installer download not demonstrated for exact setup")
    if download["route"] == DIRECT:
        require(download["markOfTheWeb"] is True and type(download["zoneId"]) is int
                and download["zoneId"] in (3,4) and download["checkpoint"] is None,
                "direct download Internet origin not verified")
    else:
        require(download["markOfTheWeb"] is False and download["zoneId"] is None,
                "absent direct marker must not be represented as verified")
        archive = download["checkpoint"]
        exact_keys(archive, {"asset","measurement","setupMember","setupDigest","zoneId","markOfTheWeb",
                            "downloadCompleted","realTimeProtection","scanCompleted","noDetection","scanId",
                            "logSHA256"}, "missing marked checkpoint evidence")
        require(archive["asset"] == "MongrelHUD-Build331-PRIVATE-QUALIFICATION-ONLY.zip"
                and archive["measurement"] == BUILD331_CHECKPOINT
                and archive["setupMember"] == "release-stage/"+SETUP
                and archive["setupDigest"] == measured["assets"][SETUP]["digest"]
                and type(archive["zoneId"]) is int and archive["zoneId"] == 3
                and all(archive[k] is True for k in ("markOfTheWeb","downloadCompleted","realTimeProtection","scanCompleted","noDetection"))
                and isinstance(archive["scanId"],str) and SCAN_ID.fullmatch(archive["scanId"])
                and archive["scanId"] not in {x["scanId"] for x in scans}
                and isinstance(archive["logSHA256"],str) and HEX.fullmatch(archive["logSHA256"]),
                "marked, protected, scanned checkpoint does not prove exact contained setup")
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
