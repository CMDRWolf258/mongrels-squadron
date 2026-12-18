"""Verify and retain unmodified upstream Qt source archives, never binaries."""
import argparse
import hashlib
import json
import re
import ssl
import tarfile
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPSHandler, HTTPRedirectHandler, Request

LOCK=Path(__file__).with_name("advanced-hud-qt-sources.json")
HOSTS={"download.qt.io","qt.mirror.constant.com"}
LIMIT=2*1024**3-1

def safe_url(url,name):
    u=urlsplit(url)
    if (u.scheme!="https" or u.hostname not in HOSTS or u.port not in (None,443)
            or u.username or u.password or u.query or u.fragment
            or u.path.rsplit("/",1)[-1]!=name):
        raise ValueError("Unexpected upstream source URL")
    return url

def validate(row):
    name=row["name"]
    if (not re.fullmatch(r"[A-Za-z0-9_.-]+\.tar\.xz",name)
            or type(row["bytes"]) is not int or not 0<row["bytes"]<=LIMIT
            or not re.fullmatch(r"[0-9a-f]{64}",row["sha256"])
            or not isinstance(row["urls"],list) or not row["urls"]
            or not isinstance(row["contains"],list) or not row["contains"]
            or any(not isinstance(x,str) or not x.endswith("/") for x in row["contains"])):
        raise ValueError("Invalid source lock row")
    for url in row["urls"]:safe_url(url,name)
    return row

class Redirect(HTTPRedirectHandler):
    def __init__(self,name):
        self.name=name
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        safe_url(newurl,self.name)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def network(row,url):
    opener=build_opener(HTTPSHandler(context=ssl.create_default_context()),Redirect(row["name"]))
    return opener.open(Request(safe_url(url,row["name"]),headers={"User-Agent":"Mongrel-source-retention"}),timeout=60)

def verify(row,path):
    row=validate(row)
    path=Path(path)
    if path.stat().st_size!=row["bytes"]:raise ValueError("Source archive size mismatch")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=row["sha256"]:
            raise ValueError("Source archive checksum mismatch")
    # Inspect names in the verified archive; don't extract or execute upstream
    # files. Includes evidence of QtWebEngine/Chromium and PySide/Shiboken.
    markers=set(row["contains"])
    with tarfile.open(path,mode="r|xz") as archive:
        for item in archive:
            name=item.name.lstrip("./")
            relative=name.partition("/")[2]
            markers={m for m in markers if not (relative==m.rstrip("/") or relative.startswith(m))}
            if not markers:break
    if markers:raise ValueError("Required source tree missing: "+", ".join(sorted(markers)))

def retrieve(row,folder,*,opener=network):
    row=validate(row)
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/row["name"]
    if target.exists():
        verify(row,target)
        return target
    for url in row["urls"]:
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=folder,prefix=".source-",delete=False) as out:
                temp=Path(out.name)
                count=0
                digest=hashlib.sha256()
                with opener(row,url) as src:
                    while chunk:=src.read(1024*1024):
                        count+=len(chunk)
                        if count>row["bytes"]:raise ValueError("Source archive size limit")
                        digest.update(chunk);out.write(chunk)
            if count!=row["bytes"] or digest.hexdigest()!=row["sha256"]:
                raise ValueError("Source download does not match published upstream digest")
            verify(row,temp)
            temp.replace(target)
            print(f"Verified source: {row['name']} ({count} bytes)",flush=True)
            return target
        except (OSError,ValueError,tarfile.TarError) as exc:
            print(f"Source endpoint attempt failed ({type(exc).__name__})",flush=True)
        finally:
            if temp is not None:temp.unlink(missing_ok=True)
    raise RuntimeError("No verified source available for "+row["name"])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    lock=json.loads(LOCK.read_text(encoding="utf-8"))
    if lock.get("schema")!=1 or lock.get("tag")!="mongrel-hud-third-party-source-qt-6.8.3":
        raise ValueError("Unexpected source-retention lock")
    rows=lock["sources"]
    if len(rows)!=2 or len({x["name"] for x in rows})!=2:raise ValueError("Unexpected source set")
    for row in rows:retrieve(row,args.destination)
    # Evidence of source retention only. Never promoted to a public HUD release
    # approval, and never used as a sidecar package manifest.
    report={"schema":1,"tag":lock["tag"],"sourceRetentionOnly":True,
            "correspondenceConfirmed":False,"redistributionApproved":False,
            "sources":[{k:r[k] for k in ("name","version","bytes","sha256","upstreamMetadata","contains")} for r in rows]}
    (args.destination/"source-retention.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
if __name__=="__main__":main()
