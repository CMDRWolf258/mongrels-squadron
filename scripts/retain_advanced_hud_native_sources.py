"""Retain pinned upstream FFmpeg build materials and GEOS source, not DLLs."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tarfile
import time
import zipfile
from retain_advanced_hud_python_sources import request
from publish_advanced_hud_sources import gh, verified_subset

REPO="CMDRWolf258/mongrels-squadron"
TAG="mongrel-hud-third-party-source-native-v1"
MARKER="Mongrel HUD native dependency source retention only."
LOCK=Path(__file__).with_name("advanced-hud-native-sources.json")
GEOS="geos-3.14.1.tar.bz2"
FFMPEG="opencv-ffmpeg-5.1.0-source-materials.zip"
RECEIPT="native-source-retention.json"
RAW="https://raw.githubusercontent.com/opencv/opencv_3rdparty/"

def sha(data):return hashlib.sha256(data).hexdigest()
def git_blob(data):return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
def fetch(url,host,size,opener=request):
    if not 0<size<=64*1024**2:raise ValueError("Unexpected locked asset size")
    with opener(url,host) as stream:data=stream.read(size+1)
    if len(data)!=size:raise ValueError("Unexpected upstream asset length")
    return data

def check_blob(data,row):
    if len(data)!=row["bytes"] or git_blob(data)!=row["gitBlob"]:
        raise ValueError("Upstream Git blob mismatch: "+row["path"])
    return data

def validate_path(name):
    p=PurePosixPath(name)
    if (p.is_absolute() or any(k in ("",".","..") for k in name.split("/"))
            or "\\" in name or p.suffix.lower() in (".dll",".exe",".pyd")
            or not re.fullmatch(r"[A-Za-z0-9_./-]+",name)):
        raise ValueError("Unexpected source path")
    return name

def retain(folder,opener=request):
    lock=json.loads(LOCK.read_text(encoding="utf-8"))
    assert lock["tag"]==TAG and lock["qualificationArtifact"]==17268784374
    ff=lock["ffmpeg"];geos=lock["geos"]
    path=ff["binaryPath"]
    # Both the actual binary pin and the maintainer's source branch must have
    # the exact same Git blob and SHA-256 as the Windows qualification runtime.
    for revision in (ff["binaryCommit"],ff["sourceCommit"]):
        if not re.fullmatch(r"[a-f0-9]{40}",revision):raise ValueError("Invalid revision")
        binary=fetch(RAW+revision+"/"+path,"raw.githubusercontent.com",ff["binaryBytes"],opener)
        if sha(binary)!=ff["binarySHA256"] or git_blob(binary)!=ff["binaryGitBlob"]:
            raise ValueError("Packaged FFmpeg DLL does not match source branch")
    del binary
    entries={}; seen=set()
    for row in ff["sources"]:
        name=validate_path(row["path"])
        if name in seen:raise ValueError("Duplicate source path")
        seen.add(name)
        data=check_blob(fetch(RAW+ff["sourceCommit"]+"/"+name,"raw.githubusercontent.com",row["bytes"],opener),row)
        entries[name]=data
    # A source-only archive must contain the actual upstream recipe, notices
    # and the native source archives, never the matched DLLs.
    required={"license.txt","readme.txt","ffmpeg/make_mingw.sh","ffmpeg/docker/Dockerfile",
              "sources/build/ffmpeg/ffmpeg-src-n9.0.2.tar.xz",
              "sources/build/libvpx/libvpx-src-v1.17.0.tar.xz",
              "sources/build/aom/aom-src-v3.15.0.tar.xz",
              "sources/opencv/opencv-videoio-ffmpeg.tar.xz"}
    if not required<=set(entries):raise ValueError("Incomplete locked source materials")
    with zipfile.ZipFile(folder/FFMPEG,"w",compression=zipfile.ZIP_STORED) as z:
        for name,data in sorted(entries.items()):
            z.writestr(zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0)),data)
    g=fetch(geos["url"],"download.osgeo.org",geos["bytes"],opener)
    if sha(g)!=geos["sha256"]:raise ValueError("GEOS source digest mismatch")
    (folder/GEOS).write_bytes(g)
    with tarfile.open(folder/GEOS,"r:bz2") as t:
        names=set(t.getnames())
        if not {"geos-3.14.1/CMakeLists.txt","geos-3.14.1/COPYING"}<=names:
            raise ValueError("GEOS source markers missing")
    evidence={"qualificationArtifact":lock["qualificationArtifact"],"sourceRetentionOnly":True,
              "redistributionApproved":False,"ffmpegBinarySHA256Matched":True,
              "completeCorrespondingSourceVerified":False,"ffmpegBinarySHA256":ff["binarySHA256"],
              "ffmpegSourceCommit":ff["sourceCommit"],"ffmpegBinaryCommit":ff["binaryCommit"],
              "opencvPluginSourceCommit":ff["opencvCommit"],
              "ffmpegSourceFiles":[{"path":k,"sha256":sha(v),"bytes":len(v)} for k,v in sorted(entries.items())],
              "geos":geos,
              "remainingReview":["Check upstream OpenH264 API header archive and build environment completeness.",
                                 "Verify Shapely wheel GEOS source/build correspondence and replacement.",
                                 "Review other native dependencies and exact public build."]}
    (folder/RECEIPT).write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    print("Verified FFmpeg DLL hash against both pinned upstream branches; retained source materials and GEOS 3.14.1 source.",flush=True)

def assets(meta):
    return json.loads(gh("api",f"repos/{REPO}/releases/{int(meta['databaseId'])}/assets?per_page=100").stdout)

def release():
    result=gh("release","view",TAG,"--repo",REPO,"--json","databaseId,isDraft,isPrerelease,tagName,body",check=False)
    if result.returncode:return None
    meta=json.loads(result.stdout)
    if meta["tagName"]!=TAG or meta["isPrerelease"] is not True or MARKER not in meta["body"]:raise ValueError("Unexpected release")
    return meta

def publish(folder):
    if (os.environ.get("GITHUB_REPOSITORY")!=REPO or os.environ.get("GITHUB_REF")!="refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in {"push","workflow_dispatch"}):
        raise RuntimeError("Publication restricted to official main")
    if {p.name for p in folder.iterdir()}!={GEOS,FFMPEG,RECEIPT}:raise ValueError("Unexpected source assets")
    wanted={p.name:{"size":p.stat().st_size,"digest":"sha256:"+sha(p.read_bytes())} for p in folder.iterdir()}
    meta=release()
    if not meta:
        gh("release","create",TAG,"--repo",REPO,"--target",os.environ["GITHUB_SHA"],
           "--draft","--prerelease","--latest=false","--title","Third-party native source retention: FFmpeg and GEOS",
           "--notes",MARKER+"\n\nPinned upstream OpenCV FFmpeg source/build materials and GEOS 3.14.1 source. The exact qualification FFmpeg DLL was matched; no DLLs or application installer are published. Further complete corresponding-source and redistribution review remains necessary.")
        meta=release()
    if not meta:raise RuntimeError("Draft source release missing")
    missing=set(wanted)-verified_subset(assets(meta),wanted)
    if missing and not meta["isDraft"]:raise RuntimeError("Cannot overwrite publication")
    for name in sorted(missing):gh("release","upload",TAG,str(folder/name),"--repo",REPO)
    for attempt in range(5):
        try:
            if verified_subset(assets(meta),wanted)==set(wanted):break
        except ValueError:
            if attempt==4:raise
        if attempt==4:raise RuntimeError("Source asset digest check failed")
        time.sleep(5)
    if meta["isDraft"]:gh("release","edit",TAG,"--repo",REPO,"--draft=false","--prerelease","--latest=false")
    confirmed=release()
    if not confirmed or confirmed["isDraft"] or verified_subset(assets(confirmed),wanted)!=set(wanted):
        raise RuntimeError("Source publication unconfirmed")
    print("Verified source-only release: https://github.com/"+REPO+"/releases/tag/"+TAG)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination",type=Path)
    p.add_argument("--publish",action="store_true")
    args=p.parse_args()
    args.destination.mkdir(parents=True,exist_ok=True)
    retain(args.destination)
    if args.publish:publish(args.destination)

if __name__=="__main__":main()
