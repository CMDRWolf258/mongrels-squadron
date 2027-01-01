"""Prebuilt advanced HUD installation contract; never invokes a compiler.

Qualification bundles are not publicly distributable. A public updater must
use an approved release manifest and a digest obtained from the official
release channel. The stable HUD and existing local candidate remain untouched.
"""
from pathlib import Path
import json
import os
import shutil
import stat
import tempfile
import zipfile

from sidecar_install import (HEX,REV,safe_name,sha,stage,activate,verify,
                             pointer,write_pointer,active_executable,read_json,filesystem_path)
from studio_layout import load,save,validate_runtime_profiles

CHANNEL="mongrel-hud-advanced"
HUD="MongrelHUDCandidate.exe"
RUNTIME="_internal/"
UPDATER="MongrelHUDAdvancedSetup.exe"
RENDERER="renderer.zip"
LAYOUT="starter-layout.json"
PROOF="qualification.json"
MANIFEST="advanced-build.json"
RECEIPT="advanced-installed.json"
MAX_BYTES=2*1024**3
MAX_EXPANDED=3*1024**3
MAX_FILES=16000
MAX_MANIFEST=4*1024**2
# Local defense in depth: withdrawn metadata may be cached or mistakenly
# restored. These exact incident identities are never eligible again.
HELD_SEQUENCE=330
HELD_COMMIT="80fe6d61caac41a1e1d8b71303d0a85767a5baba"
HELD_SETUP_SHA256="cd7e36b52a2e7e86b91a53cd7f042dddd298aa37996a60e6a5b152ec30836f6e"

def is_held_release(record):
    files=record.get("files")
    updater=files.get(UPDATER) if isinstance(files,dict) else None
    return (record.get("commit")==HELD_COMMIT or record.get("sequence")==HELD_SEQUENCE
            or isinstance(updater,dict) and updater.get("sha256")==HELD_SETUP_SHA256)

def require_not_held(record):
    if is_held_release(record):
        raise ValueError("Advanced HUD build is on security hold; use only a separately qualified replacement")
    return record

REQUIRED={HUD,RENDERER,LAYOUT,PROOF}
PROOF_FLAGS=("ok","packaged","legacyDefault","enabled","retry","disabled",
             "studioLaunch","duplicateStudioPrevented","legacyVisibilityTest")

def valid_release(m,*,qualification=False):
    if (not isinstance(m,dict) or set(m)!={"schema","channel","sequence","commit","qualificationOnly","files"}
            or type(m["schema"]) is not int or m["schema"]!=1 or m["channel"]!=CHANNEL
            or type(m["sequence"]) is not int or not 1<=m["sequence"]<=9999999999
            or not isinstance(m["commit"],str) or not REV.fullmatch(m["commit"])
            or type(m["qualificationOnly"]) is not bool or m["qualificationOnly"] and not qualification):
        raise ValueError("Invalid or unapproved advanced HUD release")
    rows=m["files"]
    if not isinstance(rows,dict) or not len(REQUIRED)<=len(rows)<=MAX_FILES or not REQUIRED<=set(rows):
        raise ValueError("Incomplete advanced HUD package")
    # Official distribution must keep the HUD's dependency runtime separable
    # from the executable. Existing historical qualification fixtures remain
    # readable only in explicit qualification mode.
    if not m["qualificationOnly"] and (UPDATER not in rows or not any(name.startswith(RUNTIME) for name in rows)
            or not {"hud-notices/distribution-review.json","hud-notices/source-offer.txt"}<=set(rows)):
        raise ValueError("Release must include its reviewed notices, versioned updater and separable HUD runtime")
    seen=set()
    for name,r in rows.items():
        safe_name(name)
        if name.casefold() in seen or (name not in REQUIRED|{UPDATER} and not name.startswith(("hud-notices/",RUNTIME))):
            raise ValueError("Unexpected advanced HUD package path")
        seen.add(name.casefold())
        if (not isinstance(r,dict) or set(r)!={"size","sha256"} or type(r["size"]) is not int
                or not 0<=r["size"]<=MAX_EXPANDED or not isinstance(r["sha256"],str)
                or not HEX.fullmatch(r["sha256"])):
            raise ValueError("Invalid file verification metadata")
    if sum(r["size"] for r in rows.values())>MAX_EXPANDED:
        raise ValueError("Expansion size limit")
    return m

def check_proof(path):
    evidence=read_json(path,32768)
    if (not isinstance(evidence,dict) or not all(evidence.get(k) is True for k in PROOF_FLAGS)
            or evidence.get("userManagedRuntime") is not False):
        raise ValueError("Packaged advanced HUD qualification missing")
    return evidence

def pack_qualification(destination,**inputs):
    """Create an internal package only, with no public publication authority."""
    return _pack_archive(destination,qualification_only=True,**inputs)

def _pack_archive(destination,*,hud,renderer,layout,proof,notices,commit,sequence,updater=None,qualification_only):
    # Public callers must first validate the committed exact-scope review in
    # scripts/advanced_hud_public_release.py. Qualification cannot opt out.
    if type(qualification_only) is not bool:raise ValueError("Invalid distribution channel")
    check_proof(proof)
    validate_runtime_profiles(load(layout))
    given={HUD:Path(hud),RENDERER:Path(renderer),LAYOUT:Path(layout),PROOF:Path(proof)}
    if updater is not None:given[UPDATER]=Path(updater)
    runtime=Path(hud).parent/RUNTIME.rstrip("/")
    if runtime.exists():
        if not runtime.is_dir() or runtime.is_symlink() or getattr(runtime.lstat(),"st_file_attributes",0)&0x400:
            raise ValueError("Unsafe HUD runtime")
        for path in runtime.rglob("*"):
            if path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&0x400:
                raise ValueError("Unsafe HUD runtime path")
            if path.is_file():given[RUNTIME+path.relative_to(runtime).as_posix()]=path
    notices=Path(notices)
    if not notices.is_dir():
        raise ValueError("Missing HUD dependency notices")
    for path in notices.rglob("*"):
        if path.is_file():
            given["hud-notices/"+path.relative_to(notices).as_posix()]=path
    if not any(name.startswith("hud-notices/") for name in given):
        raise ValueError("Empty HUD dependency notices")
    rows={}
    for name,path in given.items():
        safe_name(name)
        if not path.is_file() or path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&0x400:
            raise ValueError("Unsafe source package file")
        rows[name]={"size":path.stat().st_size,"sha256":sha(path)}
    manifest=valid_release({"schema":1,"channel":CHANNEL,"commit":commit,"sequence":sequence,
                            "qualificationOnly":qualification_only,"files":rows},qualification=qualification_only)
    destination=Path(destination)
    with zipfile.ZipFile(destination,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for name,path in sorted(given.items()):
            z.write(path,name,compress_type=zipfile.ZIP_STORED if name==RENDERER else zipfile.ZIP_DEFLATED)
        z.writestr(MANIFEST,json.dumps(manifest,sort_keys=True))
    if destination.stat().st_size>MAX_BYTES:
        destination.unlink()
        raise ValueError("Advanced package size limit")
    return {"commit":commit,"sequence":sequence,"size":destination.stat().st_size,"sha256":sha(destination)}

def validate_offer(offer):
    if (not isinstance(offer,dict) or not isinstance(offer.get("commit"),str) or not REV.fullmatch(offer["commit"])
            or type(offer.get("sequence")) is not int or not 1<=offer["sequence"]<=9999999999
            or not isinstance(offer.get("sha256"),str) or not HEX.fullmatch(offer["sha256"])
            or type(offer.get("size")) is not int or not 0<offer["size"]<=MAX_BYTES):
        raise ValueError("Trusted package offer required")
    return require_not_held(offer)


def extract_verified(archive,destination,offer,*,qualification=False):
    """Check outer digest and exact inventory before extracting any content."""
    archive,destination=filesystem_path(archive),filesystem_path(destination)
    validate_offer(offer)
    if archive.stat().st_size!=offer["size"] or sha(archive)!=offer["sha256"]:
        raise ValueError("Advanced HUD archive checksum mismatch")
    with zipfile.ZipFile(archive) as z:
        entries=z.infolist()
        if not 1<=len(entries)<=MAX_FILES+1:
            raise ValueError("Package file limit")
        names={}
        for e in entries:
            safe_name(e.filename)
            name=e.filename.casefold()
            mode=(e.external_attr>>16)&0xffff
            if name in names or e.is_dir() or stat.S_ISLNK(mode) or (mode and stat.S_IFMT(mode) not in (0,stat.S_IFREG)):
                raise ValueError("Unsafe or duplicate package entry")
            names[name]=e
        meta=names.get(MANIFEST.casefold())
        if meta is None or meta.filename!=MANIFEST or meta.file_size>MAX_MANIFEST:
            raise ValueError("Release metadata missing or oversized")
        m=require_not_held(valid_release(json.loads(z.read(meta)),qualification=qualification))
        if (m["commit"]!=offer["commit"] or m["sequence"]!=offer["sequence"]
                or {e.filename for e in entries}!={MANIFEST,*m["files"]}):
            raise ValueError("Package revision or inventory mismatch")
        for name,item in m["files"].items():
            if names[name.casefold()].file_size!=item["size"]:
                raise ValueError("Package file size mismatch")
        for name,item in m["files"].items():
            path=destination.joinpath(*safe_name(name).parts)
            path.parent.mkdir(parents=True,exist_ok=True)
            with z.open(names[name.casefold()]) as src,path.open("xb") as out:
                shutil.copyfileobj(src,out,1024*1024)
            if sha(path)!=item["sha256"]:
                raise ValueError("Package file checksum mismatch")
        check_proof(destination/PROOF)
        validate_runtime_profiles(load(destination/LAYOUT))
        (destination/MANIFEST).write_text(json.dumps(m,sort_keys=True),encoding="utf-8")
        return m

def check_installed(folder,commit,*,qualification=False):
    folder=filesystem_path(folder)
    m=valid_release(read_json(folder/MANIFEST,MAX_MANIFEST),qualification=qualification)
    if m["commit"]!=commit:raise ValueError("Installed HUD revision mismatch")
    # All official installed runtime files, not only the small launcher, are
    # checked before launch/rollback. A user-modified runtime is a separate
    # opt-in installation, never silently considered an official build.
    for name,row in m["files"].items():
        if name==RENDERER:continue  # extracted and verified independently below
        path=folder.joinpath(*safe_name(name).parts)
        if (not path.is_file() or path.is_symlink() or
                getattr(path.lstat(),"st_file_attributes",0)&0x400 or
                path.stat().st_size!=row["size"] or sha(path)!=row["sha256"]):
            raise ValueError("Installed HUD mismatch: "+name)
    runtime=folder/RUNTIME.rstrip("/")
    if runtime.exists():
        if runtime.is_symlink() or getattr(runtime.lstat(),"st_file_attributes",0)&0x400:
            raise ValueError("Unexpected installed HUD runtime link")
        actual=set()
        for path in runtime.rglob("*"):
            if path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&0x400:
                raise ValueError("Unexpected installed HUD runtime link")
            if path.is_file():actual.add(RUNTIME+path.relative_to(runtime).as_posix())
        if actual!={name for name in m["files"] if name.startswith(RUNTIME)}:
            raise ValueError("Unexpected installed HUD runtime files")
    check_proof(folder/PROOF)
    exe=active_executable(folder/"sidecar")
    if exe is None or exe.parent.name!=commit:
        raise ValueError("Installed renderer mismatch")
    # Bind the installed sidecar manifest to its independently verified package.
    receipt=read_json(folder/RECEIPT,4096)
    if (not isinstance(receipt,dict) or receipt.get("commit")!=commit
            or not isinstance(receipt.get("packageSHA256"),str) or not HEX.fullmatch(receipt["packageSHA256"])
            or receipt.get("rendererManifestSHA256")!=sha(exe.parent/"overlay-build.json")):
        raise ValueError("Renderer manifest verification failed")
    return m

def install_archive(archive,root,offer,*,import_layout=None,qualification=False,authorize_activation=None):
    """Stage and activate a prebuilt app; retain prior version and shared layout.

    Caller must first close HUD and Studio and serialize installation requests.
    This function deliberately does not launch anything or mutate the stable HUD.
    Public setup passes a fresh channel-approval callback after all staging and
    verification, immediately before activation. Inspection of a held previous
    install is permitted for a full-package migration, never for launch.
    """
    validate_offer(offer)
    original_root=Path(root)
    archive,root=filesystem_path(archive),filesystem_path(root)
    versions=root/"versions"
    versions.mkdir(parents=True,exist_ok=True)
    current=pointer(root)
    previous=current["active"]
    if previous == HELD_COMMIT:
        # The exact incident pointer is sufficient to prohibit launch/rollback.
        # Do not require the withdrawn files to be intact to replace them:
        # Defender may already have removed one. Never execute, copy, repair or
        # reuse any held package bytes. Only a newer full verified offer may
        # replace the pointer after successful staging and approval.
        if offer["sequence"] <= HELD_SEQUENCE:
            raise ValueError("Replacement must be newer than held Build 330")
        if "delta" in offer:
            from advanced_delta import is_delta_archive
            if is_delta_archive(archive,offer):
                raise ValueError("Held installation requires a complete replacement package")
        previous=None
    elif previous is not None:
        old=check_installed(versions/current["active"],current["active"],qualification=qualification)
        if offer.get("sequence",0)<=old["sequence"]:
            raise ValueError("Update is not newer than installed build")
        if is_held_release(old):
            # Retain old files for evidence, but never offer this rollback.
            previous=None
    target=versions/offer["commit"]
    shared=root/"studio-layout.json"
    # An existing installation missing its shared preferences must not
    # silently reset to the starter layout during an unrelated update.
    if current["active"] is not None and not shared.is_file():
        raise ValueError("Shared Studio layout missing; recover the saved layout before updating")
    incremental=False
    if "delta" in offer:
        from advanced_delta import is_delta_archive,stage_delta,delta_offer
        incremental=is_delta_archive(archive,offer)
        if incremental:
            d=delta_offer(offer)
            if current["active"]!=d["baseCommit"]:
                raise ValueError("Incremental base no longer active")
            if not target.exists():
                stage_delta(archive,root,offer,qualification=qualification)
    if target.exists() or target.is_symlink():
        if target.is_symlink(): raise ValueError("Unsafe staged version")
        m=require_not_held(check_installed(target,offer["commit"],qualification=qualification))
        receipt=read_json(target/RECEIPT,4096)
        if (m["sequence"]!=offer["sequence"] or receipt["packageSHA256"]!=offer["sha256"]
                or (not incremental and (Path(archive).stat().st_size!=offer["size"] or sha(Path(archive))!=offer["sha256"]))):
            raise ValueError("Previously staged package does not match the verified offer")
        if authorize_activation is not None:authorize_activation()
        if not shared.exists():
            # A verified first-install version can survive termination after
            # rename and before creating its shared layout/active pointer.
            # This is safe only with no active version (checked above).
            source=filesystem_path(import_layout) if import_layout is not None else target/LAYOUT
            if not source.is_file():
                raise ValueError("Selected previous Studio layout not found")
            save(shared,validate_runtime_profiles(load(source)))
        validate_runtime_profiles(load(shared))
        write_pointer(root,{"schema":1,"active":m["commit"],"previous":previous})
        return original_root/"versions"/offer["commit"]
    imported=None
    if shared.exists():
        validate_runtime_profiles(load(shared))
    elif import_layout is not None:
        source=filesystem_path(import_layout)
        if not source.is_file():
            raise ValueError("Selected previous Studio layout not found")
        imported=validate_runtime_profiles(load(source))
    temp=Path(tempfile.mkdtemp(prefix=".stage-",dir=versions))
    staged=False
    try:
        # The verified extraction reads only a private copy.
        local=temp/"release.zip"
        with Path(archive).open("rb") as src,local.open("xb") as dst:
            count=0
            while chunk:=src.read(1024*1024):
                count+=len(chunk)
                if count>MAX_BYTES or count>offer["size"]:
                    raise ValueError("Advanced HUD archive size limit")
                dst.write(chunk)
        payload=temp/"payload"
        payload.mkdir()
        m=extract_verified(local,payload,offer,qualification=qualification)
        renderer=stage(payload/RENDERER,payload/"sidecar",m["files"][RENDERER]["sha256"],m["commit"])
        activate(payload/"sidecar",m["commit"])
        verify(renderer,m["commit"])
        (payload/RECEIPT).write_text(json.dumps({"commit":m["commit"],
            "rendererManifestSHA256":sha(renderer/"overlay-build.json"),"packageSHA256":offer["sha256"]}),encoding="utf-8")
        (payload/RENDERER).unlink()
        require_not_held(check_installed(payload,m["commit"],qualification=qualification))
        if authorize_activation is not None:authorize_activation()
        # No edits to a saved Studio layout, even when installing a new version.
        starter=imported if imported is not None else load(payload/LAYOUT)
        if not shared.exists():
            save(shared,starter)
        payload.rename(target)
        staged=True
        write_pointer(root,{"schema":1,"active":m["commit"],"previous":previous})
        return original_root/"versions"/offer["commit"]
    except BaseException:
        if staged:
            try: still_inactive=pointer(root)["active"]!=offer["commit"]
            except (OSError,ValueError): still_inactive=False
            if still_inactive: shutil.rmtree(target,ignore_errors=True)
        raise
    finally:
        shutil.rmtree(temp,ignore_errors=True)

def launch_arguments(root,*,qualification=False):
    """Resolve the current validated installation; no shell execution."""
    root=Path(root)
    revision=pointer(root)["active"]
    if revision is None:
        raise ValueError("No advanced HUD installed")
    directory=root/"versions"/revision
    require_not_held({"commit":revision})
    require_not_held(check_installed(directory,revision,qualification=qualification))
    return [str(directory/HUD),"--run","--sidecar-root",str(directory/"sidecar"),
            "--layout",str(root/"studio-layout.json")]

def verified_updater(root,*,qualification=False):
    """Return the updater path and sequence from the same full verification."""
    root=Path(root)
    revision=pointer(root)["active"]
    if revision is None:raise ValueError("No advanced HUD installed")
    directory=root/"versions"/revision
    require_not_held({"commit":revision})
    manifest=require_not_held(check_installed(directory,revision,qualification=qualification))
    if UPDATER not in manifest["files"]:raise ValueError("Versioned updater missing")
    return str(directory/UPDATER),manifest["sequence"]

def updater_arguments(root,*,qualification=False):
    """Resolve the updater shipped with the verified active package.

    The immutable initial shortcut target delegates here; updates never
    overwrite the currently executing updater on Windows.
    """
    target,_=verified_updater(root,qualification=qualification)
    return [target,"--updates"]

def rollback(root,*,qualification=False):
    root=Path(root)
    p=pointer(root)
    if p["previous"] is None:
        raise ValueError("No previous advanced HUD version")
    require_not_held({"commit":p["active"]})
    require_not_held({"commit":p["previous"]})
    require_not_held(check_installed(root/"versions"/p["previous"],p["previous"],qualification=qualification))
    write_pointer(root,{"schema":1,"active":p["previous"],"previous":p["active"]})
    return launch_arguments(root,qualification=qualification)
