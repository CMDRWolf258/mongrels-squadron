"""Verified, single-base incremental HUD packages. No in-place patching.

The optional release asset is authenticated by its official asset digest and
binds both the prior installation and the approved full-package offer. Every
target file is either copied into a new private directory or extracted there;
its exact target SHA-256 is checked before a version can be activated.
"""
import json
from pathlib import Path
import os
import re
import shutil
import stat
import tempfile
import zipfile

from sidecar_install import (sha, safe_name, filesystem_path, pointer,
    write_pointer, read_json, validate_manifest, stage, verify,
    MANIFEST as SIDE_MANIFEST, MAX_FILES as SIDE_FILES, MAX_MANIFEST as SIDE_LIMIT)
from advanced_install import (MANIFEST, RECEIPT, RENDERER, MAX_FILES, MAX_BYTES,
    MAX_MANIFEST, valid_release, check_installed, validate_offer, install_archive, require_not_held)

META="update.json"
PREFIX="MongrelHUDAdvanced-Delta-"
LIMIT=MAX_MANIFEST+SIDE_LIMIT+65536
NAME=re.compile(re.escape(PREFIX)+r"([1-9][0-9]{0,9})-([a-f0-9]{40})\.zip")

def asset_name(base):
    return PREFIX+str(base["sequence"])+"-"+base["commit"]+".zip"

def identity(offer):
    validate_offer(offer)
    return {k:offer[k] for k in ("commit","sequence","size","sha256")}

def delta_offer(offer):
    d=offer.get("delta")
    if not isinstance(d,dict) or set(d)!={"name","url","size","sha256","baseSequence","baseCommit"}:
        raise ValueError("Missing incremental update metadata")
    match=NAME.fullmatch(d["name"]) if isinstance(d["name"],str) else None
    if (not match or type(d["baseSequence"]) is not int
            or int(match[1])!=d["baseSequence"] or match[2]!=d["baseCommit"]
            or not 1<=d["baseSequence"]<offer["sequence"]
            or type(d["size"]) is not int or not 0<d["size"]<offer["size"]
            or not isinstance(d["sha256"],str) or not re.fullmatch(r"[a-f0-9]{64}",d["sha256"])):
        raise ValueError("Invalid incremental update metadata")
    require_not_held({"commit":d["baseCommit"],"sequence":d["baseSequence"]})
    return d

def is_delta_archive(path,offer):
    if "delta" not in offer:return False
    d=delta_offer(offer)
    path=filesystem_path(path)
    return path.stat().st_size==d["size"] and sha(path)==d["sha256"]

def manifests(folder,commit,*,qualification=False):
    folder=filesystem_path(folder)
    hud=require_not_held(valid_release(read_json(folder/MANIFEST,MAX_MANIFEST),qualification=qualification))
    side=folder/"sidecar"/"versions"/commit
    renderer=validate_manifest(read_json(side/SIDE_MANIFEST,SIDE_LIMIT))
    if hud["commit"]!=commit or renderer["commit"]!=commit:
        raise ValueError("Incremental base revision mismatch")
    return hud,renderer

def file_map(hud,renderer):
    return {**{"hud/"+name:row for name,row in hud["files"].items() if name!=RENDERER},
            **{"renderer/"+name:row for name,row in renderer["files"].items()}}

def disk_path(folder,commit,key):
    prefix,name=key.split("/",1)
    parts=safe_name(name).parts
    if prefix=="hud":return folder.joinpath(*parts)
    if prefix=="renderer":return folder.joinpath("sidecar","versions",commit,*parts)
    raise ValueError("Invalid incremental file group")

def regular(path,root):
    # Never follow a junction, symlink or reparse point for reused content.
    while True:
        info=path.lstat()
        if path.is_symlink() or getattr(info,"st_file_attributes",0)&0x400:
            raise ValueError("Linked incremental update path")
        if path==root:break
        path=path.parent

def changed_files(old,new):
    return {key for key,row in new.items() if old.get(key)!=row}

def verify_archive(path,offer):
    d=delta_offer(offer)
    path=filesystem_path(path)
    if path.stat().st_size!=d["size"] or sha(path)!=d["sha256"]:
        raise ValueError("Incremental archive checksum mismatch")

def metadata(archive,offer,base,*,qualification=False):
    entries=archive.infolist()
    if not 1<=len(entries)<=MAX_FILES+SIDE_FILES+1:
        raise ValueError("Incremental file limit")
    names={}
    for e in entries:
        key=e.filename
        if key!=META:
            if not key.startswith(("hud/","renderer/")):raise ValueError("Unexpected incremental entry")
            safe_name(key.split("/",1)[1])
        mode=e.external_attr>>16&0xffff
        if key.casefold() in names or e.is_dir() or stat.S_ISLNK(mode) or (mode and stat.S_IFMT(mode) not in (0,stat.S_IFREG)):
            raise ValueError("Unsafe or duplicate incremental entry")
        names[key.casefold()]=e
    meta=names.get(META)
    if meta is None or meta.filename!=META or meta.file_size>LIMIT:
        raise ValueError("Incremental metadata missing or oversized")
    value=json.loads(archive.read(meta))
    if (not isinstance(value,dict) or set(value)!={"schema","base","target","hud","renderer"}
            or type(value["schema"]) is not int or value["schema"]!=1
            or value["target"]!=identity(offer) or value["base"]!=base):
        raise ValueError("Incremental update identity mismatch")
    hud=valid_release(value["hud"],qualification=qualification)
    renderer=validate_manifest(value["renderer"])
    if (hud["commit"]!=offer["commit"] or hud["sequence"]!=offer["sequence"]
            or renderer["commit"]!=offer["commit"]):
        raise ValueError("Incremental target manifest mismatch")
    return hud,renderer,names

def reconstruct(archive,old_folder,payload,offer,*,qualification=False,progress=None):
    """Construct and verify a new version inside a private staging directory."""
    d=delta_offer(offer)
    base={"commit":d["baseCommit"],"sequence":d["baseSequence"]}
    old_folder,payload=filesystem_path(old_folder),filesystem_path(payload)
    old_hud,old_renderer=manifests(old_folder,base["commit"],qualification=qualification)
    if old_hud["sequence"]!=base["sequence"]:raise ValueError("Incremental base sequence mismatch")
    old=file_map(old_hud,old_renderer)
    with zipfile.ZipFile(filesystem_path(archive)) as z:
        hud,renderer,entries=metadata(z,offer,base,qualification=qualification)
        new=file_map(hud,renderer)
        changed=changed_files(old,new)
        if {e.filename for e in entries.values()}!={META,*changed}:
            raise ValueError("Incremental entry inventory mismatch")
        for key in changed:
            if entries[key.casefold()].file_size!=new[key]["size"]:
                raise ValueError("Incremental entry size mismatch")
        total=len(new);last_percent=-1
        for i,(key,row) in enumerate(sorted(new.items()),1):
            dst=disk_path(payload,offer["commit"],key)
            dst.parent.mkdir(parents=True,exist_ok=True)
            if key in changed:
                with z.open(entries[key.casefold()]) as src,dst.open("xb") as out:
                    shutil.copyfileobj(src,out,1024*1024)
            else:
                source=disk_path(old_folder,base["commit"],key)
                regular(source,old_folder)
                if not source.is_file() or source.stat().st_size!=row["size"]:
                    raise ValueError("Incremental base file missing or changed")
                with source.open("rb") as src,dst.open("xb") as out:
                    shutil.copyfileobj(src,out,1024*1024)
            if dst.stat().st_size!=row["size"] or sha(dst)!=row["sha256"]:
                raise ValueError("Incremental target file checksum mismatch")
            percent=i*100//total
            if progress and percent!=last_percent:
                progress(f"Preparing verified update · {i:,} / {total:,} files",percent)
                last_percent=percent
    candidate=payload/"sidecar"/"versions"/offer["commit"]
    (candidate/SIDE_MANIFEST).write_text(json.dumps(renderer,sort_keys=True),encoding="utf-8")
    write_pointer(payload/"sidecar",{"schema":1,"active":offer["commit"],"previous":None})
    (payload/MANIFEST).write_text(json.dumps(hud,sort_keys=True),encoding="utf-8")
    (payload/RECEIPT).write_text(json.dumps({"commit":offer["commit"],
        "rendererManifestSHA256":sha(candidate/SIDE_MANIFEST),"packageSHA256":offer["sha256"]}),encoding="utf-8")
    check_installed(payload,offer["commit"],qualification=qualification)

def stage_delta(archive,root,offer,*,qualification=False,progress=None):
    """Stage while HUD is running; do not change active pointer or layout."""
    validate_offer(offer)
    d=delta_offer(offer)
    original_root=Path(root)
    root=filesystem_path(root)
    if pointer(root)["active"]!=d["baseCommit"]:
        raise ValueError("Incremental update requires the matching active build")
    versions=root/"versions"
    regular(versions,root)
    target=versions/offer["commit"]
    if target.exists() or target.is_symlink():
        regular(target,root)
        verify_archive(archive,offer)
        m=check_installed(target,offer["commit"],qualification=qualification)
        if (m["sequence"]!=offer["sequence"] or
                read_json(target/RECEIPT,4096)["packageSHA256"]!=offer["sha256"]):
            raise ValueError("Previously staged target does not match the offer")
        return original_root/"versions"/offer["commit"]
    work=Path(tempfile.mkdtemp(prefix=".incremental-",dir=versions))
    try:
        local=work/"update.zip"
        # Private bounded copy before verification guards against changes to
        # downloaded bytes between verification and extraction.
        with filesystem_path(archive).open("rb") as src,local.open("xb") as out:
            count=0
            while chunk:=src.read(1024*1024):
                count+=len(chunk)
                if count>d["size"] or count>MAX_BYTES:raise ValueError("Incremental archive size mismatch")
                out.write(chunk)
        verify_archive(local,offer)
        payload=work/"payload"
        payload.mkdir()
        reconstruct(local,versions/d["baseCommit"],payload,offer,qualification=qualification,progress=progress)
        if pointer(root)["active"]!=d["baseCommit"]:raise ValueError("Active build changed during staging")
        payload.rename(target)
    finally:
        shutil.rmtree(work,ignore_errors=True)
    return original_root/"versions"/offer["commit"]

def pack_delta(destination,old_archive,old_offer,new_archive,new_offer,*,qualification=False):
    """Release builder: use only independently verified full packages.

    Roundtrip every changed and reused file against the target manifest.
    Canonical ZIP metadata makes retrying a draft reproduce identical bytes.
    """
    destination=Path(destination)
    if destination.exists() or destination.is_symlink():raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(prefix="hud-delta-build-") as tmp:
        tmp=Path(tmp)
        old_install=tmp/"old";new_install=tmp/"new"
        old_folder=install_archive(old_archive,old_install,old_offer,qualification=qualification)
        new_folder=install_archive(new_archive,new_install,new_offer,qualification=qualification)
        old_hud,old_renderer=manifests(old_folder,old_offer["commit"],qualification=qualification)
        hud,renderer=manifests(new_folder,new_offer["commit"],qualification=qualification)
        old,new=file_map(old_hud,old_renderer),file_map(hud,renderer)
        base={"commit":old_offer["commit"],"sequence":old_offer["sequence"]}
        def entry(name):
            item=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            item.compress_type=zipfile.ZIP_DEFLATED
            item.external_attr=0o100644<<16
            return item
        try:
            with zipfile.ZipFile(destination,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
                z.writestr(entry(META),json.dumps({"schema":1,"base":base,"target":identity(new_offer),
                    "hud":hud,"renderer":renderer},sort_keys=True,separators=(",",":")))
                for key in sorted(changed_files(old,new)):
                    with disk_path(filesystem_path(new_folder),new_offer["commit"],key).open("rb") as src,z.open(entry(key),"w") as out:
                        shutil.copyfileobj(src,out,1024*1024)
            # A marginally smaller patch is not worth extra copy and hashing.
            if destination.stat().st_size>=new_offer["size"]*.8:
                destination.unlink()
                return None
            d={"name":asset_name(base),"url":"","size":destination.stat().st_size,
               "sha256":sha(destination),"baseSequence":base["sequence"],"baseCommit":base["commit"]}
            payload=tmp/"roundtrip";payload.mkdir()
            verify_archive(destination,{**new_offer,"delta":d})
            reconstruct(destination,old_folder,payload,{**new_offer,"delta":d},qualification=qualification)
            return d
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
