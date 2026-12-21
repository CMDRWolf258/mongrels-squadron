"""Verified download path for the separate, future advanced-HUD release channel.

No public package is created here. Selection rejects unpublished or unapproved
releases; download never executes anything and only returns verified bytes.
"""
import json
import ssl
import sys
import re
import tempfile
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPSHandler, HTTPRedirectHandler
from urllib.parse import urlsplit

from advanced_install import MAX_BYTES, validate_offer
from sidecar_install import sha
from advanced_delta import NAME,delta_offer

REPO="CMDRWolf258/mongrels-squadron"
API="https://api.github.com/repos/"+REPO+"/releases?per_page=100"
PAGE_SIZE=100
MAX_PAGES=30
PREFIX="mongrel-hud-advanced-"
ASSET="MongrelHUDAdvanced-Windows.zip"
MAX_INDEX=8*1024*1024

def tls_context():
    if sys.platform=="win32":
        import truststore
        context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.verify_mode=ssl.CERT_REQUIRED
        context.check_hostname=True
    else:
        context=ssl.create_default_context()
    if context.verify_mode!=ssl.CERT_REQUIRED or not context.check_hostname:
        raise ssl.SSLError("Certificate verification unavailable")
    return context

class VerifiedRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl)
        if (u.scheme!="https" or u.hostname not in {"github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"}
                or u.username or u.password or u.port not in (None,443)):
            raise ValueError("Untrusted advanced update redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def open_url(url):
    opener=build_opener(ProxyHandler({}),VerifiedRedirect(),HTTPSHandler(context=tls_context()))
    return opener.open(Request(url,headers={"User-Agent":"MongrelAdvancedHUDUpdater",
        "Accept":"application/json" if url.startswith(API) else "application/octet-stream"}),timeout=30)

def select(releases,current=0):
    if not isinstance(releases,list) or type(current) is not int or not 0<=current<=9999999999:
        raise ValueError("Invalid advanced release index")
    offers=[]; seen_newer=[]
    for item in releases:
        if not isinstance(item,dict) or item.get("draft") is not False or item.get("prerelease") is not True:
            continue
        tag,body=item.get("tag_name"),item.get("body")
        if not isinstance(tag,str) or not re.fullmatch(re.escape(PREFIX)+r"[a-f0-9]{12}",tag) or not isinstance(body,str):
            continue
        numbers=re.findall(r"(?m)^Advanced HUD build sequence: ([1-9][0-9]{0,9})[ \t\r]*$",body)
        commits=re.findall(r"(?m)^Advanced HUD commit: ([a-f0-9]{40})[ \t\r]*$",body)
        approved=re.findall(r"(?m)^Advanced HUD distribution: approved[ \t\r]*$",body)
        if len(numbers)!=1 or int(numbers[0])<=current:
            continue
        sequence=int(numbers[0])
        seen_newer.append(sequence)
        if len(commits)!=1 or len(approved)!=1 or not commits[0].startswith(tag[-12:]):
            continue
        assets=item.get("assets")
        if not isinstance(assets,list):
            continue
        candidate=[a for a in assets if isinstance(a,dict) and a.get("name")==ASSET]
        if len(candidate)!=1: continue
        asset=candidate[0]
        expected="https://github.com/"+REPO+"/releases/download/"+tag+"/"+ASSET
        digest=asset.get("digest")
        if asset.get("browser_download_url")!=expected or not isinstance(digest,str) or not digest.startswith("sha256:"):
            continue
        offer={"sequence":sequence,"commit":commits[0],"url":expected,"size":asset.get("size"),"sha256":digest[7:]}
        try: validate_offer(offer)
        except ValueError: continue
        # Optional asset: older clients ignore it; a skipped or unmatched base
        # always retains the verified full package.
        choices=[]
        for a in assets:
            if not isinstance(a,dict) or not isinstance(a.get("name"),str):continue
            match=NAME.fullmatch(a["name"])
            if match is None or int(match[1])!=current:continue
            url=expected.rsplit("/",1)[0]+"/"+a["name"]
            digest=a.get("digest")
            if (a.get("browser_download_url")!=url or a.get("state")!="uploaded"
                    or not isinstance(digest,str) or not digest.startswith("sha256:")):continue
            d={"name":a["name"],"url":url,"size":a.get("size"),"sha256":digest[7:],
                "baseSequence":current,"baseCommit":match[2]}
            try:delta_offer({**offer,"delta":d})
            except ValueError:continue
            choices.append(d)
        if len(choices)==1:offer["delta"]=choices[0]
        offers.append(offer)
    if not seen_newer:
        return None
    highest=max(seen_newer)
    rows=[x for x in offers if x["sequence"]==highest]
    if len(rows)!=1 or seen_newer.count(highest)!=1:
        raise ValueError("Newer advanced release is not verified and approved")
    return rows[0]

def check(current=0,*,progress=None):
    # Stable and source-retention releases share this repository; a single
    # recent page can silently hide the advanced channel. Scan all pages (or
    # fail explicitly rather than claim that an incomplete index is current).
    releases=[]
    for page in range(1,MAX_PAGES+1):
        if progress: progress(f"Checking official releases · page {page}…")
        with open_url(API+"&page="+str(page)) as response:
            raw=response.read(MAX_INDEX+1)
        if len(raw)>MAX_INDEX: raise ValueError("Advanced release index too large")
        rows=json.loads(raw)
        if not isinstance(rows,list) or len(rows)>PAGE_SIZE:
            raise ValueError("Invalid advanced release index page")
        releases.extend(rows)
        if len(rows)<PAGE_SIZE:return select(releases,current)
    raise ValueError("Advanced release discovery limit reached")

def download(offer,directory,current=0,*,progress=None):
    validate_offer(offer)
    expected="https://github.com/"+REPO+"/releases/download/"+PREFIX+offer["commit"][:12]+"/"+ASSET
    if offer.get("url")!=expected or offer["sequence"]<=current:
        raise ValueError("Invalid advanced update offer")
    return _download_asset(offer,directory,expected,progress=progress)

def download_incremental(offer,directory,current=0,*,progress=None):
    validate_offer(offer)
    d=delta_offer(offer)
    expected="https://github.com/"+REPO+"/releases/download/"+PREFIX+offer["commit"][:12]+"/"+d["name"]
    if d["url"]!=expected or d["baseSequence"]!=current or offer["sequence"]<=current:
        raise ValueError("Invalid incremental update offer")
    return _download_asset(d,directory,expected,progress=progress,incremental=True)

def _download_asset(offer,directory,expected,*,progress=None,incremental=False):
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    path=None
    try:
        with tempfile.NamedTemporaryFile(prefix="advanced-",suffix=".zip",dir=directory,delete=False) as dst:
            path=Path(dst.name)
            count=0
            def report():
                if progress:
                    percent=count*100//offer['size']
                    label="Downloading incremental update" if incremental else "Downloading update"
                    progress(f"{label} · {percent}% · {count/1024**2:.1f} / {offer['size']/1024**2:.1f} MiB",percent)
            report()
            with open_url(expected) as src:
                while chunk:=src.read(256*1024):
                    count+=len(chunk)
                    if count>offer["size"] or count>MAX_BYTES:
                        raise ValueError("Unexpected advanced download size")
                    dst.write(chunk)
                    report()
        if count!=offer["size"]:
            raise ValueError("Advanced download integrity failure")
        if progress: progress("Download complete · verifying package SHA-256…")
        if sha(path)!=offer["sha256"]:
            raise ValueError("Advanced download integrity failure")
        return path
    except BaseException:
        if path is not None: path.unlink(missing_ok=True)
        raise
