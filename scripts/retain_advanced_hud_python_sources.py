"""Retain exact-version source distributions from actual Windows inventory.

No wheel or HUD binary publication; this is not a claim of corresponding
source completeness for the final frozen binaries or bundled native libraries.
"""
import argparse
from email.parser import BytesParser
from hashlib import file_digest,sha256
import json
import os
from pathlib import Path
import re
import ssl
import tarfile
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import build_opener,HTTPSHandler,HTTPRedirectHandler,Request

from publish_advanced_hud_sources import gh,verified_subset

REPO="CMDRWolf258/mongrels-squadron"
TAG="mongrel-hud-third-party-source-python-deps-v1"
MARKER="Mongrel HUD exact-version Python dependency source retention only."
LOCK=Path(__file__).with_name("advanced-hud-python-sources.json")
LIMIT=200*1024**2

def canonical(name):return re.sub(r"[-_.]+","-",name).lower()

def validate(row):
    if (not re.fullmatch(r"[a-z0-9-]+",row["project"])
            or not re.fullmatch(r"[0-9.]+",row["version"])
            or not re.fullmatch(r"[A-Za-z0-9_.-]+\.tar\.gz",row["name"])
            or not re.fullmatch(r"[0-9a-f]{64}",row["sha256"])):
        raise ValueError("Invalid locked source")
    if canonical(row["name"].removesuffix(".tar.gz"))!=canonical(row["project"]+"-"+row["version"]):
        raise ValueError("Unexpected source filename")
    return row

def safe_url(url,host,name=None):
    u=urlsplit(url)
    if (u.scheme!="https" or u.hostname!=host or u.port not in (None,443)
            or u.username or u.password or u.query or u.fragment
            or (name is not None and u.path.rsplit("/",1)[-1]!=name)):
        raise ValueError("Unexpected source URL")
    return url

class Redirect(HTTPRedirectHandler):
    def __init__(self,host,name):self.host,self.name=host,name
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        safe_url(newurl,self.host,self.name)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def request(url,host,name=None):
    opener=build_opener(HTTPSHandler(context=ssl.create_default_context()),Redirect(host,name))
    return opener.open(Request(safe_url(url,host,name),headers={"User-Agent":"Mongrel-source-retention"}),timeout=60)

def metadata_url(row):return "https://pypi.org/pypi/"+row["project"]+"/"+row["version"]+"/json"

def select(row,meta):
    validate(row)
    if (canonical(meta["info"]["name"])!=canonical(row["project"])
            or meta["info"]["version"]!=row["version"]):raise ValueError("PyPI release mismatch")
    assets=[a for a in meta["urls"] if a.get("filename")==row["name"] and a.get("packagetype")=="sdist"]
    if len(assets)!=1:raise ValueError("Source archive not found")
    a=assets[0]
    if (a.get("digests",{}).get("sha256")!=row["sha256"] or a.get("yanked") is not False
            or type(a.get("size")) is not int or not 0<a["size"]<=LIMIT):
        raise ValueError("PyPI source asset does not match locked digest or size bounds")
    safe_url(a["url"],"files.pythonhosted.org",row["name"])
    return a

def verify(row,path):
    validate(row)
    if not 0<path.stat().st_size<=LIMIT:raise ValueError("Source size limit")
    with path.open("rb") as f:
        if file_digest(f,"sha256").hexdigest()!=row["sha256"]:raise ValueError("Source digest mismatch")
    # Inspect only the archive, never execute a build script or extract paths.
    with tarfile.open(path,"r|gz") as archive:
        for member in archive:
            if member.name.count("/")==1 and member.name.endswith("/PKG-INFO") and member.isfile():
                if not 0<member.size<=2*1024**2:raise ValueError("Source metadata size")
                meta=BytesParser().parsebytes(archive.extractfile(member).read())
                if canonical(meta["Name"])!=canonical(row["project"]) or meta["Version"]!=row["version"]:
                    raise ValueError("Source metadata mismatch")
                return
    raise ValueError("Source package identity missing")

def retrieve(row,folder,opener=request):
    row=validate(row)
    with opener(metadata_url(row),"pypi.org") as response:raw=response.read(8*1024**2+1)
    if len(raw)>8*1024**2:raise ValueError("PyPI metadata size limit")
    asset=select(row,json.loads(raw))
    path=folder/row["name"]
    if path.exists():
        verify(row,path)
        if path.stat().st_size!=asset["size"]:raise ValueError("Retained source size mismatch")
        return
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as out:
            temporary=Path(out.name)
            digest=sha256();count=0
            with opener(asset["url"],"files.pythonhosted.org",row["name"]) as src:
                while chunk:=src.read(1024**2):
                    count+=len(chunk)
                    if count>asset["size"]:raise ValueError("Source length exceeded")
                    digest.update(chunk);out.write(chunk)
        if count!=asset["size"] or digest.hexdigest()!=row["sha256"]:raise ValueError("Source failed integrity check")
        verify(row,temporary)
        temporary.replace(path)
        print(f"Verified source: {row['name']} ({count} bytes)",flush=True)
    finally:
        if temporary:temporary.unlink(missing_ok=True)

def rows():
    data=json.loads(LOCK.read_text(encoding="utf-8"))
    if data["schema"]!=1 or data["tag"]!=TAG or data["qualificationArtifact"]!=17265599180:
        raise ValueError("Unexpected source lock")
    result=[validate(r) for r in data["sources"]]
    if len(result)!=7 or len({r["name"] for r in result})!=7:raise ValueError("Unexpected source set")
    return result

def report(folder):
    sources=[]
    for row in rows():
        path=folder/row["name"]
        verify(row,path)
        sources.append({**row,"bytes":path.stat().st_size,"upstreamMetadata":metadata_url(row)})
    return {"schema":1,"tag":TAG,"qualificationArtifact":17265599180,
            "sourceRetentionOnly":True,"correspondenceConfirmed":False,
            "redistributionApproved":False,"sources":sources}

def expected(folder):
    receipt=folder/"source-retention.json"
    evidence=report(folder)
    if json.loads(receipt.read_text(encoding="utf-8"))!=evidence:raise ValueError("Source receipt mismatch")
    wanted={r["name"]:{"size":r["bytes"],"digest":"sha256:"+r["sha256"]} for r in evidence["sources"]}
    wanted[receipt.name]={"size":receipt.stat().st_size,"digest":"sha256:"+sha256(receipt.read_bytes()).hexdigest()}
    if {p.name for p in folder.iterdir()}!=set(wanted):raise ValueError("Unexpected source file")
    return wanted

def current_release():
    result=gh("release","view",TAG,"--repo",REPO,"--json","databaseId,isDraft,isPrerelease,tagName,body",check=False)
    if result.returncode:return None
    meta=json.loads(result.stdout)
    if meta["tagName"]!=TAG or meta["isPrerelease"] is not True or MARKER not in meta["body"]:
        raise ValueError("Unexpected source release")
    return meta

def assets(meta):
    return json.loads(gh("api",f"repos/{REPO}/releases/{int(meta['databaseId'])}/assets?per_page=100").stdout)

def publish(folder):
    if (os.environ.get("GITHUB_REPOSITORY")!=REPO or os.environ.get("GITHUB_REF")!="refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in {"push","workflow_dispatch"}):
        raise RuntimeError("Publication restricted to official main")
    wanted=expected(folder)
    meta=current_release()
    if meta is None:
        gh("release","create",TAG,"--repo",REPO,"--target",os.environ["GITHUB_SHA"],
           "--draft","--prerelease","--latest=false","--title","Third-party source retention: Python dependency sources (v1)",
           "--notes",MARKER+"\n\nUnmodified source distributions from the exact Windows qualification inventory. These do not establish correspondence to frozen wheel binaries or the separately linked GEOS, FFmpeg, OpenBLAS and other native libraries. Not a HUD installer or approval.")
        meta=current_release()
        if meta is None:raise RuntimeError("Draft source release missing")
    missing=set(wanted)-verified_subset(assets(meta),wanted)
    if missing and not meta["isDraft"]:raise RuntimeError("Cannot overwrite published source release")
    for name in sorted(missing):gh("release","upload",TAG,str(folder/name),"--repo",REPO)
    for attempt in range(5):
        try:
            if verified_subset(assets(meta),wanted)==set(wanted):break
        except ValueError:
            if attempt==4:raise
        if attempt==4:raise RuntimeError("Source asset digest check failed")
        time.sleep(5)
    if meta["isDraft"]:gh("release","edit",TAG,"--repo",REPO,"--draft=false","--prerelease","--latest=false")
    confirmed=current_release()
    if not confirmed or confirmed["isDraft"] or verified_subset(assets(confirmed),wanted)!=set(wanted):
        raise RuntimeError("Source publication unconfirmed")
    print("Verified source-only release: https://github.com/"+REPO+"/releases/tag/"+TAG)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination",type=Path)
    p.add_argument("--publish",action="store_true")
    args=p.parse_args()
    args.destination.mkdir(parents=True,exist_ok=True)
    for row in rows():retrieve(row,args.destination)
    (args.destination/"source-retention.json").write_text(json.dumps(report(args.destination),indent=2)+"\n",encoding="utf-8")
    if args.publish:publish(args.destination)

if __name__=="__main__":main()
