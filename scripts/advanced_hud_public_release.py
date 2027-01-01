"""Fail-closed public advanced HUD release preparation and publication.

Only a fresh official main-branch Windows dispatch or exact approval-only push may prepare a public build.
Qualification PR artifacts are never read. The authorization record is deliberately
not supplied until the precise third-party scope and publisher review are complete.
"""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
from advanced_install import _pack_archive,extract_verified,validate_offer,UPDATER
from sidecar_install import sha,REV

REPO="CMDRWolf258/mongrels-squadron"
APPROVAL=ROOT/"docs/advanced-hud-release-approval.json"
SETUP="MongrelHUDAdvancedSetup.exe"
PACKAGE="MongrelHUDAdvanced-Windows.zip"
NOTICES="MongrelHUDAdvanced-ThirdPartyNotices.zip"
RECEIPT="advanced-public-receipt.json"
SOURCE_PREFIX="https://github.com/"+REPO+"/releases/tag/"
TAG_PREFIX="mongrel-hud-advanced-"
QT_NOTICE_TAG="mongrel-hud-third-party-notices-qt-6.8.3"
QT_NOTICE_ASSETS={
    "Qt-PySide-6.8.3-source-notices.zip":(4252715,"03faeaa070f6b6747c10dbc664c93a26bf310e6d6026c8d0fd87c503319d7226"),
    "source-notices-receipt.json":(579778,"b4142e3962c314c244f1104830989dc173b78df30b92fdec7ce11e5c1f50a8fc"),
}
NATIVE_SOURCE_TAG="mongrel-hud-third-party-source-native-v1"

def json_bytes(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":")).encode("utf-8")

def digest(obj):return hashlib.sha256(json_bytes(obj)).hexdigest()

def semantic_base_library(path):
    """Hash every member byte and name, not ZIP order/timestamps/compression."""
    rows={}
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            name=member.filename
            if (name in rows or member.is_dir() or name.startswith("/")
                    or "\\" in name or any(part in ("",".","..") for part in name.split("/"))
                    or stat.S_ISLNK(member.external_attr>>16)):
                raise ValueError("Unexpected base library ZIP member")
            content=archive.read(member)
            rows[name]={"size":len(content),"sha256":hashlib.sha256(content).hexdigest()}
    if not rows:raise ValueError("Empty base library ZIP")
    return digest(rows)

def record_rows(path):
    rows={}
    with path.open("r",encoding="utf-8",newline="") as f:
        for row in csv.reader(f,strict=True):
            if len(row)!=3 or not row[0] or row[0] in rows:
                raise ValueError("Invalid distribution RECORD")
            rows[row[0]]=row[1:]
    if not rows:raise ValueError("Empty distribution RECORD")
    return rows

def semantic_record(path,runtime=None):
    """Retain actual shipped fields, not generated hashes of absent wheel files.

    RECORD describes the original pip wheel installation, not the frozen
    package. Generated launchers in Scripts/ and omitted .py source files can
    have varying RECORD fields despite not being in the frozen application.
    All actual runtime bytes are separately scoped and package-verified.
    """
    rows=record_rows(path)
    if runtime is None:return digest(rows)
    runtime=Path(runtime).resolve()
    normalized={}
    for name,fields in rows.items():
        parts=PurePosixPath(name)
        if (not parts.is_absolute() and "\\" not in name and ":" not in name
                and not any(k in ("",".","..") for k in name.split("/"))):
            shipped=runtime.joinpath(*parts.parts)
            if shipped.is_file() and shipped.resolve().is_relative_to(runtime):
                # RECORD itself has no content hash in the wheel metadata.
                normalized[name]={"shipped":True,"fields":fields}
                continue
        normalized[name]={"shipped":False}
    return digest(normalized)

def record_review_evidence(folder):
    folder=Path(folder)
    result={}
    for path in sorted(folder.glob("*.dist-info/RECORD")):
        result[path.relative_to(folder).as_posix()]={"sha256":sha(path),"rows":record_rows(path)}
    return result

def scoped_hash(path,name):
    if name in ("base_library.zip","_internal/base_library.zip"):
        return {"kind":"zip-members","sha256":semantic_base_library(path)}
    parts=PurePosixPath(name).parts
    if len(parts)==2 and parts[0].endswith(".dist-info") and parts[1]=="RECORD":
        return {"kind":"shipped-record-rows","sha256":semantic_record(path,path.parent.parent)}
    return sha(path)

def file_rows(folder,exclude=(),*,generated_metadata=False):
    result={}
    for path in sorted(Path(folder).rglob("*")):
        if path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&0x400:
            raise ValueError("Unexpected scope link")
        if path.is_file():
            name=path.relative_to(folder).as_posix()
            if name not in exclude:result[name]=scoped_hash(path,name) if generated_metadata else sha(path)
    return result

def scope(bundle,notices,evidence,hud):
    # Include renderer package runtime and original notice files, and the
    # actual frozen HUD/setup native/model fingerprints. Only the application
    # bootstrap executable and commit-dependent evidence metadata are excluded.
    # Source changes are checked separately against the reviewed revision.
    renderer=file_rows(bundle,("MongrelOverlayCandidate.exe","notices/build-evidence.json"),generated_metadata=True)
    hud_notices=file_rows(notices,("build-evidence.json",))
    runtime=Path(hud).parent/"_internal"
    if not runtime.is_dir():raise ValueError("Missing external HUD runtime")
    hud_runtime=file_rows(runtime,generated_metadata=True)
    if not hud_runtime:raise ValueError("Empty external HUD runtime")
    final_native={}
    for stem in ("MongrelHUDCandidate","MongrelHUDAdvancedSetup"):
        p=Path(evidence)/(stem+"-native-assets.json")
        items=json.loads(p.read_text(encoding="utf-8"))
        if not items:raise ValueError("Missing actual frozen native fingerprint")
        final_native[stem]=sorted(items,key=lambda row:row["path"])
    return {"schema":3,"renderer":renderer,"hudNotices":hud_notices,
            "hudRuntime":hud_runtime,"frozenNative":final_native}

def auth_environment():
    revision=os.environ.get("GITHUB_SHA","")
    if (os.environ.get("GITHUB_REPOSITORY")!=REPO or os.environ.get("GITHUB_REF")!="refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("workflow_dispatch","push") or not REV.fullmatch(revision)):
        raise RuntimeError("Public release requires a fresh official main-branch dispatch or approval-only push")
    actual=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    if actual!=revision:raise RuntimeError("Checked-out revision does not match official build")
    return revision

def source_url(url):
    u=urlsplit(url)
    if (u.scheme!="https" or not u.hostname or u.username or u.password or u.port not in (None,443)
            or u.fragment):raise ValueError("Invalid reviewed source location")
    return url

def check_review(review,scope_sha):
    required={"schema","reviewedRevision","scopeSHA256","reviewer","reviewRecord",
              "sourceCorrespondenceVerified","noticesVerified","replacementInstructionsVerified",
              "publisherReviewPassed","distributionApproved","sourceOffers","windowsTrust"}
    if not isinstance(review,dict) or set(review)!=required or review["schema"]!=1:
        raise ValueError("Missing complete exact-scope publication review")
    if (not isinstance(review["reviewedRevision"],str) or not REV.fullmatch(review["reviewedRevision"])
            or review["scopeSHA256"]!=scope_sha or not re.fullmatch(r"[0-9a-f]{64}",scope_sha)
            or any(review[k] is not True for k in ("sourceCorrespondenceVerified","noticesVerified",
                "replacementInstructionsVerified","publisherReviewPassed","distributionApproved"))
            or any(not isinstance(review[k],str) or not review[k].strip() for k in ("reviewer","reviewRecord"))
            or review["windowsTrust"] not in ("signed-and-reviewed","unsigned-and-reviewed")):
        raise ValueError("Distribution review does not approve these exact inputs")
    offers=review["sourceOffers"]
    if not isinstance(offers,list) or len(offers)<4 or len(offers)!=len(set(offers)):
        raise ValueError("Missing native and upstream source offers")
    for url in offers:source_url(url)
    if not {SOURCE_PREFIX+"mongrel-hud-third-party-source-qt-6.8.3",
            SOURCE_PREFIX+"mongrel-hud-third-party-source-python-deps-v1",
            SOURCE_PREFIX+QT_NOTICE_TAG,SOURCE_PREFIX+NATIVE_SOURCE_TAG}<=set(offers):
        raise ValueError("Reviewed source offers omit retained Qt/Python/native sources or Qt notices")
    return review

def approval_push_scope(event,revision,parent,review,paths):
    """Automatic release requires an explicit, single approval-record commit.

    The reviewed source must be the immediate previous official main commit;
    no application, packaging, workflow, or unrelated files may change.
    """
    record=review.get("reviewRecord")
    repository=event.get("repository") if isinstance(event,dict) else None
    if (not isinstance(repository,dict) or repository.get("full_name")!=REPO
            or event.get("ref")!="refs/heads/main" or event.get("after")!=revision
            or event.get("before")!=parent or not isinstance(parent,str) or not REV.fullmatch(parent)
            or any(event.get(flag) is not False for flag in ("created","deleted","forced"))
            or parent==revision or review.get("reviewedRevision")!=parent
            or not isinstance(record,str) or not re.fullmatch(r"docs/advanced-hud-release-review-[a-zA-Z0-9-]+[.]md",record)
            or set(paths)!={"docs/advanced-hud-release-approval.json",record}):
        raise ValueError("Automatic publication requires one new exact-scope approval and its review record only")

def verify_approval_push(revision,review):
    path=Path(os.environ["GITHUB_EVENT_PATH"])
    with path.open("rb") as f:
        raw=f.read(5*1024*1024+1)
    if len(raw)>5*1024*1024:raise ValueError("Invalid approval push event")
    event=json.loads(raw)
    parents=subprocess.check_output(["git","rev-list","--parents","-n","1",revision],cwd=ROOT,text=True).split()
    if len(parents)!=2 or parents[0]!=revision:raise ValueError("Automatic publication requires a single-parent approval commit")
    parent=parents[1]
    paths=subprocess.check_output(["git","diff","--name-only","--no-renames","-z",parent,revision],cwd=ROOT,text=True).strip("\0").split("\0")
    approval_push_scope(event,revision,parent,review,paths)
    record=ROOT/review["reviewRecord"]
    if not record.is_file() or record.is_symlink() or APPROVAL.is_symlink():
        raise ValueError("Missing original review record")

def authorized_review(scope_sha):
    # Preserve the historical incident lane; it cannot be reused for publication.
    from advanced_hud_release_hold import require_publication_permitted
    require_publication_permitted()

def routine_authorized_review(scope_sha):
    from advanced_hud_routine_release import authorize_environment
    revision=auth_environment()
    authorize_environment(revision)
    if not APPROVAL.is_file():raise RuntimeError("Public distribution review has not been completed: "+str(APPROVAL))
    review=check_review(json.loads(APPROVAL.read_text(encoding="utf-8")),scope_sha)
    if os.environ.get("GITHUB_EVENT_NAME")=="push":
        verify_approval_push(revision,review)
    # The review itself may be committed after the reviewed app source,
    # but never authorize a change to source, packaging or workflow inputs.
    ancestor=subprocess.run(["git","merge-base","--is-ancestor",review["reviewedRevision"],revision],cwd=ROOT)
    if ancestor.returncode:raise ValueError("Reviewed revision is not in official main history")
    diff=subprocess.run(["git","diff","--quiet",review["reviewedRevision"],revision,"--",
        "experiments/overlay-renderer","downloads/mongrel-hud","shared/icons","scripts","standalone/scout/hud_desktop.py",
        ".github/workflows/build-overlay-candidate.yml"],cwd=ROOT)
    if diff.returncode:raise ValueError("Application or packaging changed after the reviewed revision")
    return revision,review

def windows_trust_evidence(*paths):
    if sys.platform!="win32":raise RuntimeError("Windows trust inspection requires Windows")
    result={}
    for path in paths:
        path=Path(path)
        env=os.environ.copy()
        env["MONGREL_REVIEW_EXE"]=str(path.resolve())
        # Actions starts Python from PowerShell 7. Do not carry its module
        # search path into Windows PowerShell 5.1, whose Security module
        # otherwise may be resolved against an incompatible .NET runtime.
        env.pop("PSModulePath",None)
        powershell=Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"PowerShell"/"7"/"pwsh.exe"
        if not powershell.is_file():
            powershell=Path(os.environ["SystemRoot"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
        command=(
            "$ErrorActionPreference='Stop'; Import-Module Microsoft.PowerShell.Security -ErrorAction Stop; "
            "$s=Get-AuthenticodeSignature -LiteralPath $env:MONGREL_REVIEW_EXE; "
            "$subject=$null; $thumbprint=$null; "
            "if ($null -ne $s.SignerCertificate) { "
            "$subject=$s.SignerCertificate.Subject; $thumbprint=$s.SignerCertificate.Thumbprint }; "
            "[PSCustomObject]@{status=([string]$s.Status); signer=$subject; thumbprint=$thumbprint} "
            "| ConvertTo-Json -Compress"
        )
        raw=subprocess.run([str(powershell),"-NoProfile","-NonInteractive","-Command",command],
            env=env,check=False,capture_output=True,text=True,timeout=30)
        if raw.returncode:raise RuntimeError("Windows publisher inspection failed: "+raw.stderr[:1000])
        status=json.loads(raw.stdout)
        result[path.name]={"sha256":sha(path),**status}
    return result

def verify_windows_trust(review,*paths):
    mode=review["windowsTrust"]
    if mode not in ("signed-and-reviewed","unsigned-and-reviewed"):
        raise ValueError("Unknown reviewed Windows trust mode")
    expected="Valid" if mode=="signed-and-reviewed" else "NotSigned"
    actual=windows_trust_evidence(*paths)
    if (set(actual)!={Path(path).name for path in paths} or len(actual)!=len(paths)
            or any(row["status"]!=expected for row in actual.values())):
        raise ValueError("Windows trust status differs from reviewed publisher state")
    if expected=="NotSigned" and any(row["signer"] is not None or row["thumbprint"] is not None
                                    for row in actual.values()):
        raise ValueError("Unsigned review cannot claim a publisher certificate")
    return actual

def verify_qt_notices(folder):
    folder=Path(folder)
    if {p.name for p in folder.iterdir()}!=set(QT_NOTICE_ASSETS):
        raise ValueError("Unexpected retained Qt notice assets")
    for name,(size,digest_value) in QT_NOTICE_ASSETS.items():
        path=folder/name
        if not path.is_file() or path.stat().st_size!=size or sha(path)!=digest_value:
            raise ValueError("Retained Qt notice digest mismatch")

def fetch_qt_notices(folder):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=False)
    for name in QT_NOTICE_ASSETS:
        gh("release","download",QT_NOTICE_TAG,"--repo",REPO,"--pattern",name,"--dir",str(folder))
    verify_qt_notices(folder)

def prepare(destination,*,bundle,hud,renderer,layout,proof,notices,evidence,updater):
    scope_sha=digest(scope(bundle,notices,evidence,hud))
    revision,review=routine_authorized_review(scope_sha)
    trust=verify_windows_trust(review,hud,updater,Path(bundle)/"MongrelOverlayCandidate.exe")
    replacement=json.loads((Path(evidence)/"user-managed-library-proof.json").read_text(encoding="utf-8"))
    if (replacement.get("officialUnchanged") is not True or replacement.get("separateCopy") is not True
            or any(not re.fullmatch(r"[a-f0-9]{64}",replacement[k]["loadedModifiedSHA256"])
                   or replacement[k]["loadedModifiedSHA256"]==replacement[k]["originalSHA256"]
                   for k in ("qtCore","geos"))):
        raise ValueError("Actual isolated modified-library qualification missing")
    from advanced_runtime_terms import TERMS_SHA256,TERMS_FILE
    if (not (Path(notices)/TERMS_FILE).is_file() or sha(Path(notices)/TERMS_FILE)!=TERMS_SHA256):
        raise ValueError("Windows runtime terms missing or inconsistent")
    if not (Path(notices)/"USER-MANAGED-RUNTIME.txt").is_file():
        raise ValueError("Required user-managed runtime replacement instructions missing")
    destination=Path(destination)
    destination.mkdir(parents=True,exist_ok=False)
    from advanced_hud_routine_release import sequence as routine_sequence, validate_provenance, reject_held_assets
    sequence=routine_sequence()
    provenance=json.loads((Path(evidence)/"routine-setup-provenance.json").read_text(encoding="utf-8"))
    validate_provenance(provenance,revision,sha(updater))
    # Copy the unchanged qualification notices plus the independent review and
    # source offer. Do not relabel the underlying evidence as approval.
    staged=destination.parent/"reviewed-notices"
    shutil.copytree(notices,staged)
    (staged/"distribution-review.json").write_bytes(json_bytes(review))
    (staged/"source-offer.txt").write_text("\n".join(review["sourceOffers"])+"\n",encoding="utf-8")
    (staged/"windows-publisher-evidence.json").write_bytes(json_bytes(trust))
    (staged/"user-managed-library-proof.json").write_bytes(json_bytes(replacement))
    try:
        # Deliver the verified upstream Qt/PySide/Chromium notices in both the
        # installed package and the downloadable standalone notices archive.
        retained=ROOT/"retained-qt-notices"
        verify_qt_notices(retained)
        shutil.copytree(retained,staged/"qt-source-notices")
        # Construct a fresh public package from this run's qualified prebuilt
        # files; never edit or promote an earlier qualification archive.
        offer=_pack_archive(destination/PACKAGE,hud=hud,renderer=renderer,layout=layout,
            proof=proof,notices=staged,commit=revision,sequence=sequence,updater=updater,
            qualification_only=False)
        shutil.copyfile(updater,destination/SETUP)
        with zipfile.ZipFile(destination/NOTICES,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            for folder,prefix in ((staged,"hud-and-setup/"),(Path(bundle)/"notices","renderer/")):
                for path in sorted(folder.rglob("*")):
                    if path.is_file():z.write(path,prefix+path.relative_to(folder).as_posix())
        receipt={"schema":1,"commit":revision,"sequence":sequence,"scopeSHA256":scope_sha,
                 "reviewSHA256":digest(review),"offer":offer,"routineSetupProvenance":provenance,
                 "assets":{name:{"size":(destination/name).stat().st_size,
                    "digest":"sha256:"+sha(destination/name)} for name in (SETUP,PACKAGE,NOTICES)}}
        reject_held_assets(receipt["assets"])
        (destination/RECEIPT).write_bytes(json_bytes(receipt))
        # Test public-format acceptance using actual public bytes before upload.
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            manifest=extract_verified(destination/PACKAGE,Path(temp),offer)
            if manifest["files"][UPDATER]["sha256"]!=sha(updater):
                raise ValueError("Public package updater differs from qualified setup")
    finally:shutil.rmtree(staged,ignore_errors=True)

def gh(*args,check=True):
    # GitHub CLI emits UTF-8 on Windows too; locale decoding can corrupt
    # the exact Unicode security-hold title and notice before validation.
    return subprocess.run(["gh",*args],check=check,capture_output=True,encoding="utf-8")

def verified_subset(assets,wanted):
    seen=set()
    for a in assets:
        name=a.get("name")
        if (name not in wanted or name in seen or a.get("state")!="uploaded" or
                any(a.get(k)!=v for k,v in wanted[name].items())):
            raise ValueError("Unknown or unverified advanced release asset")
        seen.add(name)
    return seen

def prepare_incremental_asset(folder,offer):
    """Build a small, optional patch from the latest verified public revision.
    An older updater still consumes the normal package. Never alter a prior
    release, and never create an incremental asset from a PR artifact.
    """
    import tempfile
    from advanced_update import select
    from advanced_delta import asset_name,pack_delta
    pages=json.loads(gh("api","--paginate","--slurp",f"repos/{REPO}/releases?per_page=100").stdout)
    if not isinstance(pages,list) or any(not isinstance(page,list) for page in pages):
        raise ValueError("Invalid release index for incremental package")
    tag=TAG_PREFIX+offer["commit"][:12]
    previous=select([row for page in pages for row in page if row.get("tag_name")!=tag],0)
    if previous is None:
        print("No previous approved HUD build; full package only.",flush=True)
        return None
    if previous["sequence"]>=offer["sequence"]:
        raise ValueError("A newer public HUD build already exists")
    with tempfile.TemporaryDirectory(prefix="hud-incremental-source-") as tmp:
        tmp=Path(tmp)
        previous_tag=TAG_PREFIX+previous["commit"][:12]
        gh("release","download",previous_tag,"--repo",REPO,"--pattern",PACKAGE,"--dir",str(tmp))
        archive=tmp/PACKAGE
        if archive.stat().st_size!=previous["size"] or sha(archive)!=previous["sha256"]:
            raise ValueError("Previous approved package checksum mismatch")
        name=asset_name(previous)
        patch=pack_delta(folder/name,archive,previous,folder/PACKAGE,offer)
        if patch is None:
            print("Incremental package would save too little; full package only.",flush=True)
            return None
        print("Qualified incremental package from build",previous["sequence"],":",
            patch["size"],"bytes of",offer["size"],"full bytes",flush=True)
        return name,{"size":patch["size"],"digest":"sha256:"+patch["sha256"]}

def publish(folder):
    folder=Path(folder)
    receipt=json.loads((folder/RECEIPT).read_text(encoding="utf-8"))
    from advanced_hud_routine_release import (sequence as routine_sequence, check_remote_history,
        validate_provenance, reject_held_assets, verify_uploaded_bytes, check_tag)
    revision,review=routine_authorized_review(receipt["scopeSHA256"])
    if (receipt["schema"]!=1 or receipt["commit"]!=revision or receipt["reviewSHA256"]!=digest(review)
            or receipt["sequence"]!=routine_sequence()):
        raise ValueError("Publication receipt not from the current verified main build")
    offer=validate_offer(receipt["offer"])
    if offer["commit"]!=revision or offer["sequence"]!=receipt["sequence"]:raise ValueError("Wrong build offer")
    wanted=receipt["assets"]
    if set(wanted)!={SETUP,PACKAGE,NOTICES} or {p.name for p in folder.iterdir()}!={SETUP,PACKAGE,NOTICES,RECEIPT}:
        raise ValueError("Unexpected release staging assets")
    for name,d in wanted.items():
        if d!={"size":(folder/name).stat().st_size,"digest":"sha256:"+sha(folder/name)}:
            raise ValueError("Release asset checksum mismatch")
    if wanted[PACKAGE]!={"size":offer["size"],"digest":"sha256:"+offer["sha256"]}:
        raise ValueError("Release package changed after qualification")
    # Keep full-package-only until deltas are qualified before publication.
    wanted[RECEIPT]={"size":(folder/RECEIPT).stat().st_size,"digest":"sha256:"+sha(folder/RECEIPT)}
    reject_held_assets(wanted)
    validate_provenance(receipt.get("routineSetupProvenance"),revision,wanted[SETUP]["digest"][7:])
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        manifest=extract_verified(folder/PACKAGE,Path(temp),offer)
        if manifest["files"][UPDATER]["sha256"]!=wanted[SETUP]["digest"][7:]:
            raise ValueError("Public package updater differs from qualified setup")
    check_remote_history(revision,receipt["sequence"],gh)
    check_tag(revision,gh)
    tag=TAG_PREFIX+revision[:12]
    # Refuse to modify any existing published release. Draft upload can be
    # resumed only when its exact identity/metadata and assets match.
    trust_notice=("This release is unsigned and does not have a verified Windows publisher. Do not bypass security warnings.\n"
                  if review["windowsTrust"]=="unsigned-and-reviewed" else "")
    body=("Advanced HUD build sequence: "+str(receipt["sequence"])+"\n"
          "Advanced HUD commit: "+revision+"\n"
          "Advanced HUD distribution: approved\n\n"
          "Download the Windows setup executable. Third-party notices are available as a separate asset. The first installation requires acceptance of the Microsoft runtime terms included in setup; open-source software retains its own licenses.\n"
          "Windows publisher review: "+review["windowsTrust"]+"\n"+trust_notice+
          "Routine CI: functional, distribution-scope, frozen setup source/bootloader and package integrity checks. "
          "No protected Defender scan or malware-clearance claim for this build.\n"
          "Routine per-build receipt SHA-256: "+wanted[RECEIPT]["digest"][7:]+"\n\nSource offers:\n"+"\n".join(review["sourceOffers"]))
    def current():
        r=gh("release","view",tag,"--repo",REPO,"--json","databaseId,isDraft,isPrerelease,tagName,body",check=False)
        if r.returncode:return None
        meta=json.loads(r.stdout)
        if meta["tagName"]!=tag or not meta["isPrerelease"] or meta["body"].strip()!=body.strip():
            raise ValueError("Release tag is occupied by different metadata")
        return meta
    meta=current()
    if meta is None:
        gh("release","create",tag,"--repo",REPO,"--target",revision,"--draft","--prerelease","--latest=false",
           "--title","Mongrel HUD Advanced · build "+str(receipt["sequence"]),"--notes",body)
        meta=current()
    if meta is None:raise RuntimeError("Public draft not found")
    def assets():return json.loads(gh("api",f"repos/{REPO}/releases/{int(meta['databaseId'])}/assets?per_page=100").stdout)
    missing=set(wanted)-verified_subset(assets(),wanted)
    if missing and not meta["isDraft"]:raise RuntimeError("Refusing to overwrite published assets")
    for name in sorted(missing):gh("release","upload",tag,str(folder/name),"--repo",REPO)
    for attempt in range(5):
        try:
            if verified_subset(assets(),wanted)==set(wanted):break
        except ValueError:
            if attempt==4:raise
        if attempt==4:raise RuntimeError("Public release asset verification failed")
        time.sleep(5)
    if meta["isDraft"]:
        before=assets()
        if verified_subset(before,wanted)!=set(wanted):raise RuntimeError("Draft asset verification failed")
        verify_uploaded_bytes(before,wanted,sha=sha)
        after=assets()
        if verified_subset(after,wanted)!=set(wanted) or {a["name"]:a["id"] for a in before}!={a["name"]:a["id"] for a in after}:
            raise RuntimeError("Draft changed during independent verification")
        check_remote_history(revision,receipt["sequence"],gh)
        check_tag(revision,gh)
        gh("release","edit",tag,"--repo",REPO,"--draft=false","--prerelease","--latest=false")
    confirmed=current()
    if not confirmed or confirmed["isDraft"] or verified_subset(assets(),wanted)!=set(wanted):
        raise RuntimeError("Publication not confirmed")
    check_tag(revision,gh,must_exist=True)
    print("Verified setup: https://github.com/"+REPO+"/releases/download/"+tag+"/"+SETUP)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    args=parser.parse_args()
    publish(args.folder)
