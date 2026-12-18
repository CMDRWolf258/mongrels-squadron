"""Publish only locked, verified third-party *source* archives on main.

This deliberately cannot publish any advanced HUD installer or binary.
Never overwrite a published asset; partial drafts may resume missing uploads.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from retain_advanced_hud_sources import LOCK,verify

REPO="CMDRWolf258/mongrels-squadron"
TAG="mongrel-hud-third-party-source-qt-6.8.3"
MARKER="Mongrel HUD third-party upstream source retention only."

def gh(*args,check=True):
    return subprocess.run(["gh",*args],check=check,capture_output=True,text=True)

def sha(path):
    with path.open("rb") as file:return hashlib.file_digest(file,"sha256").hexdigest()

def expected_files(folder):
    lock=json.loads(LOCK.read_text(encoding="utf-8"))
    if lock["tag"]!=TAG:raise ValueError("Unexpected source tag")
    wanted={row["name"]:{"size":row["bytes"],"digest":"sha256:"+row["sha256"]} for row in lock["sources"]}
    for row in lock["sources"]:
        verify(row,folder/row["name"])
    receipt=folder/"source-retention.json"
    report=json.loads(receipt.read_text(encoding="utf-8"))
    if (not report.get("sourceRetentionOnly") is True or report.get("tag")!=TAG
            or report.get("redistributionApproved") is not False or report.get("correspondenceConfirmed") is not False
            or report.get("sources")!=[{k:r[k] for k in ("name","version","bytes","sha256","upstreamMetadata","contains")} for r in lock["sources"]]):
        raise ValueError("Unexpected source receipt")
    wanted[receipt.name]={"size":receipt.stat().st_size,"digest":"sha256:"+sha(receipt)}
    if set(p.name for p in folder.iterdir())!=set(wanted):raise ValueError("Unexpected staged source files")
    return wanted

def verified_subset(assets,wanted):
    found=set()
    for asset in assets:
        name=asset.get("name")
        if (name not in wanted or name in found or asset.get("state")!="uploaded"
                or any(asset.get(k)!=v for k,v in wanted[name].items())):
            raise ValueError("Unexpected or unverified source release asset: "+str(name))
        found.add(name)
    return found

def current_release():
    result=gh("release","view",TAG,"--repo",REPO,"--json","databaseId,isDraft,isPrerelease,tagName,body",check=False)
    if result.returncode:return None
    meta=json.loads(result.stdout)
    if meta["tagName"]!=TAG or meta["isPrerelease"] is not True or MARKER not in meta["body"]:
        raise ValueError("Unrecognized source release; refusing edits")
    return meta

def assets(meta):
    return json.loads(gh("api",f"repos/{REPO}/releases/{int(meta['databaseId'])}/assets?per_page=100").stdout)

def main():
    if (os.environ.get("GITHUB_REPOSITORY")!=REPO or os.environ.get("GITHUB_REF")!="refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in {"push","workflow_dispatch"}):
        raise RuntimeError("Source retention publishing is restricted to the official main branch")
    folder=Path(sys.argv[1]).resolve()
    wanted=expected_files(folder)
    meta=current_release()
    if meta is None:
        gh("release","create",TAG,"--repo",REPO,"--target",os.environ["GITHUB_SHA"],"--draft","--prerelease","--latest=false",
           "--title","Third-party source retention: Qt and PySide 6.8.3",
           "--notes",MARKER+"\n\nUnmodified upstream source archives, verified against the upstream release checksums. Not an installer or HUD update. This source retention does not assert binary correspondence or redistribution clearance.")
        meta=current_release()
        if meta is None:raise RuntimeError("Draft source release not found")
    found=verified_subset(assets(meta),wanted)
    missing=set(wanted)-found
    if missing and not meta["isDraft"]:
        raise RuntimeError("Published source release is incomplete; refusing to overwrite")
    for name in sorted(missing):
        gh("release","upload",TAG,str(folder/name),"--repo",REPO)
    # GitHub exposes release asset digests; allow bounded time for their
    # appearance, but never accept absent/mismatched digests.
    for attempt in range(5):
        try:
            if verified_subset(assets(meta),wanted)==set(wanted):break
        except ValueError:
            if attempt==4:raise
        if attempt==4:raise RuntimeError("Source release assets not verified")
        time.sleep(5)
    if meta["isDraft"]:
        gh("release","edit",TAG,"--repo",REPO,"--draft=false","--prerelease","--latest=false")
    confirmed=current_release()
    if not confirmed or confirmed["isDraft"] or verified_subset(assets(confirmed),wanted)!=set(wanted):
        raise RuntimeError("Source-only release publication could not be confirmed")
    print("Verified public source-only release: https://github.com/"+REPO+"/releases/tag/"+TAG)
if __name__=="__main__":main()
