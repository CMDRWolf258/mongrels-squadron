"""Extract inspectable upstream license/attribution texts from retained sources.

This is a conservative source-notice superset for the retained Qt module
families, not a binary applicability determination or a redistribution approval.
No compiled files or executable installer are output.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path,PurePosixPath
import subprocess
import tarfile
import time
import zipfile

from publish_advanced_hud_sources import gh,verified_subset
from retain_advanced_hud_sources import LOCK,verify

REPO="CMDRWolf258/mongrels-squadron"
SOURCE_TAG="mongrel-hud-third-party-source-qt-6.8.3"
TAG="mongrel-hud-third-party-notices-qt-6.8.3"
ASSET="Qt-PySide-6.8.3-source-notices.zip"
RECEIPT="source-notices-receipt.json"
MARKER="Mongrel HUD exact-version Qt/PySide source notices only."
# Retained module families in the actual pruned renderer inventory. Include
# each family's source notice superset, including Chromium's third-party
# metadata and license files. Do not imply that all files were linked.
MODULES={"qtbase","qtdeclarative","qt3d","qt5compat","qtimageformats","qtlocation",
    "qtmultimedia","qtpositioning","qtremoteobjects","qtscxml","qtsensors","qtserialport",
    "qtshadertools","qtsvg","qttools","qttranslations","qtspeech","qtwebchannel",
    "qtwebengine","qtwebsockets","qtwebview"}
MAX_FILE=8*1024**2
MAX_TOTAL=256*1024**2
MAX_FILES=40000

def is_notice(name,*,qt):
    p=PurePosixPath(name)
    if p.is_absolute() or len(p.parts)<2 or ".." in p.parts:return False
    parts=p.parts[1:]
    if qt and parts[0] not in MODULES and parts[0].lower() not in ("licenses","license","copying"):
        return False
    leaf=p.name.lower()
    if leaf.endswith((".cpp",".c",".cc",".h",".hpp",".py",".pyc",".qml",".js",".ts",".exe",".dll",".so",".png",".svg",".jpg",".o",".a")):
        return False
    return (leaf=="qt_attribution.json" or leaf=="readme.chromium" or
            leaf.startswith(("license","licence","copying","notice","copyright","credits","third-party","third_party","thirdparty")) or
            "LICENSES" in parts[:-1])

def extract_archive(source,output,*,qt,records,skipped=None):
    total=sum(x["bytes"] for x in records)
    seen={r["path"] for r in records}
    if skipped is None:skipped=[]
    with tarfile.open(source,"r|xz") as stream:
        for member in stream:
            name=member.name.removeprefix("./")
            if not member.isfile() or not is_notice(name,qt=qt):continue
            if not 0<member.size<=MAX_FILE:
                skipped.append({"path":name,"reason":"zero-length or oversized source notice candidate"})
                continue
            if len(records)>=MAX_FILES or total+member.size>MAX_TOTAL:raise ValueError("Source notice extraction limit")
            data=stream.extractfile(member).read()
            if len(data)!=member.size:raise ValueError("Source notice truncated")
            # Notice data must be text: no executable artifacts are emitted.
            if b"\x00" in data:
                skipped.append({"path":name,"reason":"non-text source notice candidate"})
                continue
            if name in seen:raise ValueError("Duplicate source notice path")
            seen.add(name)
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            output.writestr(info,data)
            records.append({"path":name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()})
            total+=len(data)

def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--publish",action="store_true")
    args=parser.parse_args()
    if (os.environ.get("GITHUB_REPOSITORY")!=REPO or os.environ.get("GITHUB_REF")!="refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in {"push","workflow_dispatch"}):
        raise RuntimeError("Only the official main branch extracts retained source notices")
    root=args.destination;root.mkdir(parents=True,exist_ok=False)
    upstream=root/"retained";upstream.mkdir()
    lock=json.loads(LOCK.read_text(encoding="utf-8"))
    if lock["tag"]!=SOURCE_TAG:raise ValueError("Unexpected source archive lock")
    rows=lock["sources"]
    for row in rows:
        gh("release","download",SOURCE_TAG,"--repo",REPO,"--pattern",row["name"],"--dir",str(upstream))
        verify(row,upstream/row["name"])
    records=[];skipped=[]
    with zipfile.ZipFile(root/ASSET,"x",compression=zipfile.ZIP_DEFLATED) as z:
        for row in rows:extract_archive(upstream/row["name"],z,qt=row["name"].startswith("qt-everywhere"),records=records,skipped=skipped)
    if not records or not any("qtwebengine/" in r["path"] and "chromium/" in r["path"] for r in records):
        raise ValueError("Chromium source notice material missing")
    if not any("pyside-setup" in r["path"] for r in records):
        raise ValueError("PySide source notice material missing")
    receipt={"schema":1,"sourceRetentionTag":SOURCE_TAG,"sourceNoticeSuperset":True,
        "correspondenceConfirmed":False,"redistributionApproved":False,"retainedModules":sorted(MODULES),
        "sources":[{k:r[k] for k in ("name","sha256","bytes")} for r in rows],
        "noticeArchiveSHA256":sha(root/ASSET),"notices":records,"skippedCandidates":skipped}
    (root/RECEIPT).write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    if not args.publish:return
    wanted={name:{"size":(root/name).stat().st_size,"digest":"sha256:"+sha(root/name)} for name in (ASSET,RECEIPT)}
    # This is not an updater release and may never overwrite anything.
    def current():
        response=gh("release","view",TAG,"--repo",REPO,"--json","databaseId,isDraft,isPrerelease,tagName,body",check=False)
        if response.returncode:return None
        meta=json.loads(response.stdout)
        if meta["tagName"]!=TAG or meta["isPrerelease"] is not True or MARKER not in meta["body"]:
            raise ValueError("Unexpected source notice release")
        return meta
    meta=current()
    if meta is None:
        gh("release","create",TAG,"--repo",REPO,"--target",os.environ["GITHUB_SHA"],"--draft","--prerelease","--latest=false",
            "--title","Qt and PySide 6.8.3 source notices",
            "--notes",MARKER+"\n\nSource notice superset extracted from the exact verified retained source archives, including Qt WebEngine/Chromium. Not an installer, a claim of binary applicability, or redistribution approval.")
        meta=current()
    if meta is None:raise RuntimeError("Source notice draft missing")
    def assets():return json.loads(gh("api",f"repos/{REPO}/releases/{int(meta['databaseId'])}/assets?per_page=100").stdout)
    missing=set(wanted)-verified_subset(assets(),wanted)
    if missing and not meta["isDraft"]:raise RuntimeError("Refusing to overwrite published notice release")
    for name in sorted(missing):gh("release","upload",TAG,str(root/name),"--repo",REPO)
    for attempt in range(5):
        try:
            if verified_subset(assets(),wanted)==set(wanted):break
        except ValueError:
            if attempt==4:raise
        if attempt==4:raise RuntimeError("Notice asset verification failed")
        time.sleep(5)
    if meta["isDraft"]:gh("release","edit",TAG,"--repo",REPO,"--draft=false","--prerelease","--latest=false")
    confirmed=current()
    if not confirmed or confirmed["isDraft"] or verified_subset(assets(),wanted)!=set(wanted):
        raise RuntimeError("Notice-only publication not verified")
    print(f"Verified source notice release: https://github.com/{REPO}/releases/tag/{TAG}")

if __name__=="__main__":main()
