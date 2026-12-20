"""Local candidate installer core. No download, publication or automatic launch.

The expected SHA-256 must come from an independently trusted build record.
Version directories are immutable; activation is a separate atomic pointer.
Callers must stop the renderer and Studio before changing active versions.
"""
from pathlib import Path,PurePosixPath
from hashlib import file_digest
import json
import os
import ntpath
import re
import shutil
import stat
import tempfile
import zipfile

CHANNEL="overlay-internal-candidate"
EXE="MongrelOverlayCandidate.exe"
MANIFEST="overlay-build.json"
MAX_ARCHIVE=1024**3
MAX_EXPANDED=3*1024**3
MAX_FILES=12000
MAX_MANIFEST=4*1024**2
HEX=re.compile(r"[0-9a-f]{64}")
REV=re.compile(r"[0-9a-f]{40}")
DEVICE=re.compile(r"(?i)^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)")

def windows_extended_path(value):
    """Win32 extended-length spelling for an absolute DOS/UNC file path.

    Pure lexical conversion: do not resolve symlinks/junctions or change a
    user's LongPathsEnabled policy. Inherited internal extended paths stay
    extended; arbitrary device namespace paths are not accepted.
    """
    value=ntpath.normpath(os.fspath(value))
    prefix="\\\\?\\"
    if value.startswith(prefix):
        tail=value[len(prefix):]
        if tail.upper().startswith("UNC\\"):
            ordinary="\\\\"+tail[4:]
        else:
            ordinary=tail
    elif value.startswith("\\\\.\\"):
        raise ValueError("Unsupported Windows device path")
    else:
        ordinary=value
    drive,tail=ntpath.splitdrive(ordinary)
    if drive.startswith("\\\\"):
        if (tail and not tail.startswith("\\")) or len(drive.split("\\"))!=4 or not all(drive.split("\\")[2:]):
            raise ValueError("Absolute Windows share path required")
        return prefix+"UNC\\"+ordinary[2:]
    if not re.fullmatch(r"[A-Za-z]:",drive) or not tail.startswith("\\"):
        raise ValueError("Absolute Windows file path required")
    return prefix+ordinary

def filesystem_path(path):
    """Use extended Win32 paths only for filesystem I/O, not shortcut,
    process argument, public return-value or settings path spellings."""
    p=Path(path)
    return Path(windows_extended_path(str(p) if p.is_absolute() else os.path.abspath(p))) if os.name=="nt" else p

def sha(path):
    with filesystem_path(path).open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()

def safe_name(name):
    if not isinstance(name,str) or not 1<=len(name)<=240 or "\\" in name:
        raise ValueError("unsafe package path")
    parts=name.split("/")
    if any(not p or p in (".","..") or p.endswith((" ",".")) or DEVICE.match(p)
           or any(ord(c)<32 or c in '<>:"|?*' for c in p) for p in parts):
        raise ValueError("unsafe package path")
    return PurePosixPath(name)

def read_json(path,limit):
    with filesystem_path(path).open("rb") as stream: raw=stream.read(limit+1)
    if len(raw)>limit: raise ValueError("oversize metadata")
    return json.loads(raw)

def validate_manifest(m):
    if not isinstance(m,dict) or set(m)!={"schema","channel","commit","files"} or type(m["schema"]) is not int or m["schema"]!=1 or m["channel"]!=CHANNEL or not isinstance(m["commit"],str) or not REV.fullmatch(m["commit"]):
        raise ValueError("invalid candidate manifest")
    rows=m["files"]
    if not isinstance(rows,dict) or not 1<=len(rows)<=MAX_FILES or EXE not in rows:
        raise ValueError("invalid file inventory")
    seen=set()
    for name,row in rows.items():
        safe_name(name)
        if name.casefold() in seen or name.casefold()==MANIFEST.casefold():
            raise ValueError("duplicate file")
        seen.add(name.casefold())
        if not isinstance(row,dict) or set(row)!={"size","sha256"} or type(row["size"]) is not int or not 0<=row["size"]<=MAX_EXPANDED or not isinstance(row["sha256"],str) or not HEX.fullmatch(row["sha256"]):
            raise ValueError("invalid file digest")
    if sum(r["size"] for r in rows.values())>MAX_EXPANDED: raise ValueError("expanded size limit")
    return m

def verify(directory,expected_commit=None,*,progress=None):
    directory=filesystem_path(directory)
    info=directory.lstat()
    if directory.is_symlink() or getattr(info,"st_file_attributes",0)&0x400: raise ValueError("unsafe version directory")
    manifest_path=directory/MANIFEST
    info=manifest_path.lstat()
    if manifest_path.is_symlink() or getattr(info,"st_file_attributes",0)&0x400: raise ValueError("unsafe manifest")
    manifest=validate_manifest(read_json(manifest_path,MAX_MANIFEST))
    if expected_commit is not None and manifest["commit"]!=expected_commit:
        raise ValueError("candidate revision mismatch")
    actual=set()
    # Report completed digest work, not trust: the final exact-inventory check
    # below still has to succeed before any caller may launch the renderer.
    total_bytes=sum(row["size"] for row in manifest["files"].values())
    total_files=len(manifest["files"])
    checked_bytes=0
    if progress is not None: progress(0,total_bytes,0,total_files)
    for current,dirs,files in os.walk(directory,followlinks=False):
        for name in dirs+files:
            path=Path(current)/name
            info=path.lstat()
            if path.is_symlink() or getattr(info,"st_file_attributes",0)&0x400:
                raise ValueError("unexpected link or reparse point")
        for name in files:
            path=Path(current)/name
            rel=path.relative_to(directory).as_posix()
            if rel==MANIFEST: continue
            actual.add(rel)
            row=manifest["files"].get(rel)
            if row is None or path.stat().st_size!=row["size"] or sha(path)!=row["sha256"]:
                raise ValueError("candidate file mismatch")
            checked_bytes+=row["size"]
            if progress is not None: progress(checked_bytes,total_bytes,len(actual),total_files)
    if actual!=set(manifest["files"]): raise ValueError("missing candidate files")
    return manifest

def stage(archive,root,expected_sha256,expected_commit):
    original_root=Path(root)
    archive,root=filesystem_path(archive),filesystem_path(root)
    if not isinstance(expected_sha256,str) or not HEX.fullmatch(expected_sha256) or not isinstance(expected_commit,str) or not REV.fullmatch(expected_commit):
        raise ValueError("trusted digest and revision required")
    if not 0<archive.stat().st_size<=MAX_ARCHIVE: raise ValueError("archive size limit")
    versions=root/"versions"
    versions.mkdir(parents=True,exist_ok=True)
    target=versions/expected_commit
    if target.exists() or target.is_symlink(): raise FileExistsError("candidate already staged")
    temp=Path(tempfile.mkdtemp(prefix=".stage-",dir=versions))
    try:
        # Work from a private copy so an archive changed during extraction cannot
        # replace the bytes which were verified.
        local=temp/"candidate.zip"
        with archive.open("rb") as src,local.open("xb") as dst:
            count=0
            while chunk:=src.read(1024*1024):
                count+=len(chunk)
                if count>MAX_ARCHIVE: raise ValueError("archive size limit")
                dst.write(chunk)
        if sha(local)!=expected_sha256: raise ValueError("archive digest mismatch")
        payload=temp/"payload"
        payload.mkdir()
        with zipfile.ZipFile(local) as z:
            entries=z.infolist()
            names={}
            if not 1<=len(entries)<=MAX_FILES+1: raise ValueError("archive file limit")
            for e in entries:
                safe_name(e.filename)
                key=e.filename.casefold()
                mode=(e.external_attr>>16)&0xffff
                if key in names or e.is_dir() or stat.S_ISLNK(mode) or (mode and stat.S_IFMT(mode) not in (0,stat.S_IFREG)):
                    raise ValueError("unexpected archive entry")
                names[key]=e
            if MANIFEST.casefold() not in names or names[MANIFEST.casefold()].filename!=MANIFEST:
                raise ValueError("missing manifest")
            if sum(e.file_size for e in entries)>MAX_EXPANDED+MAX_MANIFEST: raise ValueError("expanded size limit")
            entry=names[MANIFEST.casefold()]
            if entry.file_size>MAX_MANIFEST: raise ValueError("oversize manifest")
            manifest=validate_manifest(json.loads(z.read(entry)))
            if manifest["commit"]!=expected_commit or set(e.filename for e in entries)!={MANIFEST,*manifest["files"]}:
                raise ValueError("archive inventory mismatch")
            for e in entries:
                if e.filename!=MANIFEST and e.file_size!=manifest["files"][e.filename]["size"]:
                    raise ValueError("archive file size mismatch")
                path=payload.joinpath(*safe_name(e.filename).parts)
                path.parent.mkdir(parents=True,exist_ok=True)
                with z.open(e) as src,path.open("xb") as dst:
                    shutil.copyfileobj(src,dst,1024*1024)
        verify(payload,expected_commit)
        payload.rename(target)
        return original_root/"versions"/expected_commit
    finally:
        shutil.rmtree(temp,ignore_errors=True)

def pointer(root):
    root=filesystem_path(root)
    path=root/"active.json"
    if not path.exists(): return {"schema":1,"active":None,"previous":None}
    p=read_json(path,4096)
    if not isinstance(p,dict) or set(p)!={"schema","active","previous"} or type(p["schema"]) is not int or p["schema"]!=1:
        raise ValueError("invalid active pointer")
    for k in ("active","previous"):
        if p[k] is not None and (not isinstance(p[k],str) or not REV.fullmatch(p[k])):
            raise ValueError("invalid active revision")
    return p

def write_pointer(root,p):
    root=filesystem_path(root)
    fd,name=tempfile.mkstemp(prefix=".active-",dir=root)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump(p,stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name,root/"active.json")
    finally:
        if os.path.exists(name): os.unlink(name)
    return p

def activate(root,commit):
    if not isinstance(commit,str) or not REV.fullmatch(commit): raise ValueError("invalid revision")
    root=Path(root)
    current=pointer(root)
    verify(root/"versions"/commit,commit)
    if current["active"]==commit: return current
    return write_pointer(root,{"schema":1,"active":commit,"previous":current["active"]})

def rollback(root):
    root=Path(root)
    p=pointer(root)
    if p["previous"] is None: raise ValueError("no rollback version")
    verify(root/"versions"/p["previous"],p["previous"])
    return write_pointer(root,{"schema":1,"active":p["previous"],"previous":p["active"]})

def active_executable(root,*,progress=None):
    root=Path(root)
    commit=pointer(root)["active"]
    if commit is None: return None
    directory=root/"versions"/commit
    verify(directory,commit,progress=progress)
    return directory/EXE
