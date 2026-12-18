"""Remove reviewed surplus GPL-only Qt modules from the Windows candidate.

This is a package-content reduction, not a licensing clearance. The exact
reduced bytes must pass installed qualification before any distribution.
"""
import argparse
from pathlib import Path, PurePosixPath
import json
import re
from hashlib import file_digest

# These are the GPL-only module families in Qt 6.8 that the broad QML hook
# collected. https://doc.qt.io/qt-6.8/licensing.html
MODULES=("charts","coap","datavisualization","graphs","grpc","httpserver",
         "lottie","mqtt","networkauth","qmlcompiler","quick3d","quicktimeline",
         "virtualkeyboard","wayland")
QML_FAMILIES={"qt"+name for name in MODULES}
QML_QUICK={"timeline","virtualkeyboard","lottie","lottieanimation"}
NATIVE=re.compile(r"^qt6(?:"+"|".join(MODULES)+r")[a-z0-9_]*\.(?:dll|pyd)$",re.I)

def surplus(relative):
    """Only apply rules inside the frozen PySide6 runtime, never app data."""
    parts=PurePosixPath(str(relative).replace("\\","/")).parts
    p=tuple(x.casefold() for x in parts)
    if p[:2]!=("_internal","pyside6") or len(p)<3: return False
    local=p[2:]
    if local[0]=="qml" and len(local)>=3:
        if local[1] in QML_FAMILIES: return True
        if local[1]=="qtquick" and local[2] in QML_QUICK: return True
    if len(local)==1 and NATIVE.fullmatch(local[0]): return True
    if len(local)==3 and local[:2]==("plugins","platforminputcontexts"):
        return local[2]=="qtvirtualkeyboardplugin.dll"
    if len(local)==3 and local[:2]==("plugins","qmltooling"):
        return local[2]=="qmldbg_quick3dprofiler.dll"
    return False

def sha(path):
    with path.open("rb") as stream:return file_digest(stream,"sha256").hexdigest()

def native_imports(path):
    # pefile is a pinned Windows PyInstaller dependency. Check normal and
    # delay-load imports; this is not a substitute for live load testing.
    import pefile
    pe=pefile.PE(str(path),fast_load=True)
    try:
        pe.parse_data_directories(directories=[
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
        return {entry.dll.decode("ascii").casefold()
                for name in ("DIRECTORY_ENTRY_IMPORT","DIRECTORY_ENTRY_DELAY_IMPORT")
                for entry in getattr(pe,name,[])}
    finally:pe.close()

def prune(bundle,report):
    bundle=Path(bundle).resolve()
    if bundle.name!="MongrelOverlayCandidate" or not (bundle/"MongrelOverlayCandidate.exe").is_file():
        raise ValueError("Expected isolated Windows candidate build")
    if not (bundle/"_internal/PySide6/Qt6WebEngineCore.dll").is_file():
        raise ValueError("Expected Qt 6 Windows renderer runtime")
    all_files=[]
    for path in bundle.rglob("*"):
        if path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&0x400:
            raise ValueError("Unexpected link in candidate bundle")
        if path.is_file():all_files.append(path)
    removed=[p for p in all_files if surplus(p.relative_to(bundle))]
    if not removed:raise ValueError("Qt surplus selection did not match expected frozen layout")
    excluded=set(removed)
    native_names={p.name.casefold() for p in removed if p.suffix.casefold() in {".dll",".pyd",".exe"}}
    # Ensure no retained native binary imports a removed DLL (even if an unrelated
    # file elsewhere has the same basename). Fail rather than silently dropping dependencies.
    retained=[p for p in all_files if p not in excluded]
    unavailable=native_names
    blockers=[]
    for path in retained:
        if path.suffix.casefold() not in {".dll",".pyd",".exe"}:continue
        if path.relative_to(bundle).parts[0]=="notices":continue
        overlap=native_imports(path)&unavailable
        if overlap:blockers.append({"path":path.relative_to(bundle).as_posix(),"imports":sorted(overlap)})
    if blockers:
        raise ValueError("Retained binaries depend on surplus Qt modules: "+json.dumps(blockers))
    records=[{"path":p.relative_to(bundle).as_posix(),"bytes":p.stat().st_size,"sha256":sha(p)}
             for p in sorted(removed)]
    for path in removed:path.unlink()
    # Delete only empty affected directory ancestors (no broad recursive delete).
    parents={p.parent for p in removed}
    while parents:
        path=parents.pop()
        if path==bundle:continue
        if path.exists() and not any(path.iterdir()):
            path.rmdir();parents.add(path.parent)
    if any(surplus(p.relative_to(bundle)) for p in bundle.rglob("*") if p.is_file()):
        raise ValueError("Surplus Qt module remained in package")
    result={"schema":1,"redistributionApproved":False,"removed":records,
            "removedFiles":len(records),"removedBytes":sum(r["bytes"] for r in records),
            "retainedFiles":len(retained),"staticNativeImportCheckPassed":True}
    Path(report).write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(f"Removed {result['removedFiles']} surplus Qt files, {result['removedBytes']} bytes; remaining native imports verified",flush=True)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("bundle",type=Path);p.add_argument("report",type=Path)
    a=p.parse_args();prune(a.bundle,a.report)
if __name__=="__main__":main()
