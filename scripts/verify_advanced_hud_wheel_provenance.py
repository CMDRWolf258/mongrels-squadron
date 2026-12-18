"""Verify actual qualified native SHA-256s against independent official PyPI wheels.

No binaries are retained or published. This is component identity evidence,
not a claim that a wheel was reproduced from source or a legal approval.
"""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import tempfile
import zipfile

from retain_advanced_hud_python_sources import request

LOCK=Path(__file__).with_name("advanced-hud-wheel-provenance.json")
LIMIT=256*1024**2

def sha(path):
    with path.open("rb") as stream:return file_digest(stream,"sha256").hexdigest()

def wheel_metadata(row):
    url=f"https://pypi.org/pypi/{row['project']}/{row['version']}/json"
    with request(url,"pypi.org") as stream:meta=json.loads(stream.read(8*1024**2))
    found=[x for x in meta["urls"] if x["filename"]==row["filename"] and x["packagetype"]=="bdist_wheel"]
    if len(found)!=1:raise ValueError("Exact official wheel not found")
    asset=found[0]
    if asset["digests"]["sha256"]!=row["sha256"] or asset["yanked"] is not False or not 0<asset["size"]<=LIMIT:
        raise ValueError("Official wheel no longer matches the pinned identity")
    return asset

def download_wheel(row,directory):
    asset=wheel_metadata(row)
    path=directory/row["filename"]
    with request(asset["url"],"files.pythonhosted.org",row["filename"]) as src,path.open("xb") as dst:
        count=0
        while block:=src.read(1024**2):
            count+=len(block)
            if count>asset["size"]:raise ValueError("Wheel exceeded expected size")
            dst.write(block)
    if count!=asset["size"] or sha(path)!=row["sha256"]:raise ValueError("Wheel archive digest mismatch")
    return path

def member_results(path,rows):
    found=[]
    with zipfile.ZipFile(path) as z:
        names={}
        for i in z.infolist():
            name=i.filename.casefold()
            if name in names:raise ValueError("Duplicate wheel ZIP entry")
            names[name]=i
        for row in rows:
            if row["member"] is not None:
                matched=names.get(row["member"].casefold())
            else:
                matches=[i for n,i in names.items() if n.rsplit("/",1)[-1].startswith(row["basenamePrefix"].casefold())
                         and n.endswith(".dll")]
                if len(matches)!=1:raise ValueError("Unexpected upstream OpenBLAS wheel DLL set")
                matched=matches[0]
            if matched is None or matched.is_dir():
                found.append({"packagedPath":row["packagedPath"],"expectedSHA256":row["sha256"],"matched":False,"reason":"missing"})
                continue
            with z.open(matched) as stream:digest=file_digest(stream,"sha256").hexdigest()
            found.append({"packagedPath":row["packagedPath"],"wheelMember":matched.filename,
                          "expectedSHA256":row["sha256"],"wheelSHA256":digest,"matched":digest==row["sha256"]})
    return found

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt",type=Path)
    args=p.parse_args()
    lock=json.loads(LOCK.read_text(encoding="utf-8"))
    report={"schema":1,"qualificationArtifact":lock["qualificationArtifact"],"sourceScopeSHA256":lock["sourceScopeSHA256"],
            "sourceReferences":lock["sourceReferences"],"wheels":[],"redistributionApproved":False}
    with tempfile.TemporaryDirectory() as temp:
        for row in lock["wheels"]:
            path=download_wheel(row,Path(temp))
            results=member_results(path,row["members"])
            report["wheels"].append({"filename":row["filename"],"archiveSHA256":row["sha256"],
                         "members":results,"publishingCommit":row.get("publishingCommit")})
            print(row["filename"],sum(r["matched"] for r in results),"/",len(results),"packaged native hashes matched",flush=True)
            path.unlink()
    all_matched=all(x["matched"] for item in report["wheels"] for x in item["members"])
    report["allNativeMembersMatched"]=all_matched
    args.receipt.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    if not all_matched:raise RuntimeError("At least one native identity is not an exact upstream wheel match; inspect receipt")
if __name__=="__main__":main()
