"""Manual, verified same-channel update staging. No unattended installs."""
from hashlib import file_digest
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler
import zipfile
import os
import subprocess

try:
    from build_revision import BUILD_SEQUENCE,BUILD_COMMIT
except ImportError:
    BUILD_SEQUENCE,BUILD_COMMIT=0,""

REPO="CMDRWolf258/mongrels-squadron"
API="https://api.github.com/repos/"+REPO+"/releases?per_page=50"
from release_policy import CHANNEL,REPORTING_CAPABLE,VERSION

ARCHIVE="MongrelScout-Candidate-Windows.zip" if REPORTING_CAPABLE else "MongrelScout-Development-Windows.zip"
TAG_PREFIX="mongrel-scout-rc-" if REPORTING_CAPABLE else "mongrel-scout-dev-"

def candidate_version(value):
    if not isinstance(value,str):
        return None
    match=re.fullmatch(r"(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})-rc\.([1-9][0-9]{0,5})",value)
    return tuple(map(int,match.groups())) if match else None
MAX_ZIP=256*1024*1024
MAX_JSON=2*1024*1024
FILES={"MongrelScout.exe","MongrelScoutSetup.exe","Scout-build.json","SHA256.txt",
       "README.md","LAPTOP-TEST.md","THIRD_PARTY_NOTICES.md","Apache-2.0.txt","qualification.json",
       "COMMAND-DECK-NOTICES.txt"}
REQUIRED={"MongrelScout.exe","MongrelScoutSetup.exe","Scout-build.json","SHA256.txt"}

class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl)
        if (u.scheme!="https" or u.hostname not in {"github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"}
                or u.username or u.password or u.port not in (None,443)):
            raise ValueError("Untrusted update redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def open_url(url):
    opener=build_opener(ProxyHandler({}),SafeRedirect())
    return opener.open(Request(url,headers={"User-Agent":"MongrelScoutUpdater","Accept":"application/json" if url==API else "application/octet-stream"}),timeout=15)

def choose(releases,current_sequence=BUILD_SEQUENCE):
    if type(current_sequence) is not int or current_sequence<=0 or not isinstance(releases,list):
        return None
    candidates=[]
    for release in releases[:50]:
        if not isinstance(release,dict) or release.get("draft") is not False or release.get("prerelease") is not True:
            continue
        tag=release.get("tag_name","")
        body=release.get("body","")
        if not isinstance(tag,str) or not re.fullmatch(re.escape(TAG_PREFIX)+r"[a-f0-9]{12}",tag) or not isinstance(body,str):
            continue
        seq=re.findall(r"(?m)^Scout build sequence: ([1-9][0-9]{0,9})[ \t\r]*$",body)
        commit=re.findall(r"(?m)^Scout commit: ([a-f0-9]{40})[ \t\r]*$",body)
        if len(seq)!=1 or len(commit)!=1 or int(seq[0])<=current_sequence or not commit[0].startswith(tag[-12:]):
            continue
        url="https://github.com/"+REPO+"/releases/download/"+tag+"/"+ARCHIVE
        assets=release.get("assets")
        if not isinstance(assets,list):
            continue
        matches=[a for a in assets if isinstance(a,dict) and a.get("name")==ARCHIVE]
        if len(matches)!=1:
            continue
        asset=matches[0]
        digest=asset.get("digest","")
        size=asset.get("size")
        if (asset.get("browser_download_url")!=url or not isinstance(digest,str)
                or not re.fullmatch(r"sha256:[a-f0-9]{64}",digest) or type(size) is not int or not 0<size<=MAX_ZIP):
            continue
        candidates.append({"sequence":int(seq[0]),"commit":commit[0],"url":url,"size":size,"sha256":digest[7:]})
    if not candidates:
        return None
    highest=max(x["sequence"] for x in candidates)
    rows=[x for x in candidates if x["sequence"]==highest]
    return rows[0] if len(rows)==1 else None

def check():
    if BUILD_SEQUENCE<=0:
        raise ValueError("This build has no update identity")
    with open_url(API) as response:
        raw=response.read(MAX_JSON+1)
    if len(raw)>MAX_JSON:
        raise ValueError("Release index too large")
    return choose(json.loads(raw))

def hash_file(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()

def unpack(archive,directory,offer):
    if archive.stat().st_size!=offer["size"] or hash_file(archive)!=offer["sha256"]:
        raise ValueError("Package digest mismatch")
    with zipfile.ZipFile(archive) as z:
        items=z.infolist()
        names=[x.filename for x in items]
        if len(items)>len(FILES) or len(names)!=len(set(names)) or not REQUIRED.issubset(names) or not set(names)<=FILES:
            raise ValueError("Unexpected archive contents")
        if sum(x.file_size for x in items)>2*MAX_ZIP or any(x.file_size>MAX_ZIP or x.is_dir() for x in items):
            raise ValueError("Archive size limit")
        for entry in items:
            with z.open(entry) as src,(directory/entry.filename).open("xb") as dst:
                shutil.copyfileobj(src,dst,1024*1024)
    manifest_path=directory/"Scout-build.json"
    if manifest_path.stat().st_size>8192:
        raise ValueError("Manifest too large")
    data=json.loads(manifest_path.read_text(encoding="utf-8"))
    if (not isinstance(data,dict) or data.get("schema")!=1 or data.get("channel")!=CHANNEL
            or data.get("commit")!=offer["commit"] or data.get("buildSequence")!=offer["sequence"]
            or data.get("reportingEnabled") is not REPORTING_CAPABLE or data.get("filename")!="MongrelScout.exe"
            or data.get("sha256")!=hash_file(directory/"MongrelScout.exe")):
        raise ValueError("Manifest mismatch")
    if REPORTING_CAPABLE:
        offered=candidate_version(data.get("version"))
        current=candidate_version(VERSION)
        if offered is None or current is None or offered<current:
            raise ValueError("Incompatible candidate version")
        report=directory/"qualification.json"
        if not report.is_file() or report.stat().st_size>32768:
            raise ValueError("Missing packaged qualification")
        proof=json.loads(report.read_text(encoding="utf-8"))
        if (not isinstance(proof,dict) or proof.get("ok") is not True or proof.get("packaged") is not True
                or proof.get("reportingCapable") is not True or proof.get("version")!=data["version"]):
            raise ValueError("Candidate qualification mismatch")
    return directory/"MongrelScoutSetup.exe"

def download(offer,root):
    tag=TAG_PREFIX+offer["commit"][:12]
    expected="https://github.com/"+REPO+"/releases/download/"+tag+"/"+ARCHIVE
    if offer["url"]!=expected or offer["sequence"]<=BUILD_SEQUENCE:
        raise ValueError("Invalid update offer")
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    directory=Path(tempfile.mkdtemp(prefix="scout-update-",dir=root))
    try:
        archive=directory/ARCHIVE
        written=0
        with open_url(expected) as response,archive.open("xb") as stream:
            while chunk:=response.read(1024*1024):
                written+=len(chunk)
                if written>offer["size"] or written>MAX_ZIP:
                    raise ValueError("Download size mismatch")
                stream.write(chunk)
        setup=unpack(archive,directory,offer)
        archive.unlink()
        return setup
    except BaseException:
        shutil.rmtree(directory,ignore_errors=True)
        raise

def launch_setup(path):
    env=os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    subprocess.Popen([str(path),"--apply-update","--previous-pid",str(os.getpid())],cwd=path.parent,env=env,close_fds=True)
