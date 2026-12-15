"""On-demand mining archive compatibility for the existing HUD.

The archive is a separate, established HTTPS origin. Public reads never carry
Scout credentials. Owner health checks use the same verified owner credential
as legacy Scout; they do not enable shared writes or assert backup readiness.
"""
import http.client
import json
import math
import re
import ssl
from urllib.parse import parse_qs,urlencode,urlsplit

from website_credentials import CredentialStore
from website_identity import PATH,MAX_RESPONSE,_get,identity_record,valid_token

HOST="ten16-archive.pages.dev"
TEN16="560820275507"
PATHS={"/v1/mining/systems":"/api/mining-systems",
       "/v1/mining/data":"/api/mining",
       "/v1/mining/centers":"/api/mining-centers",
       "/v1/mining/health":"/api/hud/mining-multi-health"}
LIMIT=2*1024*1024

def fail(error):
    return {"ok":False,"error":error}

def address(value):
    if type(value) is int:
        value=str(value)
    if isinstance(value,str) and re.fullmatch(r"[0-9]{1,20}",value) and 0<int(value)<2**64:
        return str(int(value))
    return None

def request_path(value):
    if not isinstance(value,str) or len(value)>300:
        return None
    path=urlsplit(value)
    if path.scheme or path.netloc or path.fragment or path.path not in PATHS:
        return None
    try:
        query=parse_qs(path.query,strict_parsing=True,max_num_fields=1)
    except ValueError:
        return None
    if not query:
        return path.path,PATHS[path.path],TEN16
    if path.path not in ("/v1/mining/data","/v1/mining/centers") or set(query)!={"systemAddress"}:
        return None
    values=query["systemAddress"]
    ident=address(values[0]) if len(values)==1 else None
    if ident is None:
        return None
    return path.path,PATHS[path.path]+"?"+urlencode({"systemAddress":ident}),ident

def strings(row,keys):
    result={}
    for key,limit in keys:
        value=row.get(key)
        if isinstance(value,str) and len(value)<=limit and not any(ord(c)<32 for c in value) and "mscout_" not in value:
            result[key]=value
    return result

def coord(value,limit):
    return type(value) in (int,float) and math.isfinite(value) and abs(value)<=limit

def project(kind,data,ident):
    if kind=="/v1/mining/health":
        if not isinstance(data,dict) or data.get("ok") is not True:
            return fail("invalid_mining_health_response")
        return {"ok":True,**{k:data.get(k) is True for k in
            ("dbBound","legacyReady","multiSchemaReady","sharedOffSystemReady")},
            "backupVerified":None,**strings(data,(("checkedAt",80),))}
    if kind=="/v1/mining/systems":
        rows=data.get("systems") if isinstance(data,dict) and data.get("ok") is True else None
        if not isinstance(rows,list) or len(rows)>1000:
            return fail("invalid_mining_directory")
        result=[]
        for row in rows:
            if not isinstance(row,dict):
                continue
            aid=address(row.get("systemAddress"))
            clean=strings(row,(("systemName",160),("updatedAt",80)))
            if not aid or not clean.get("systemName"):
                continue
            for key in ("depositCount","centerCount","bodyCount","count"):
                n=row.get(key)
                if type(n) is int and 0<=n<=10**7:
                    clean[key]=n
            result.append({**clean,"systemAddress":aid})
        return {"ok":True,"systems":result}
    if not isinstance(data,list) or len(data)>5000:
        return fail("invalid_mining_payload")
    result=[]
    for row in data:
        if not isinstance(row,dict):
            continue
        # Legacy 10-16 rows may omit system identity; never accept an omitted
        # or mismatching identity for another requested system.
        aid=address(row.get("systemAddress")) if "systemAddress" in row else TEN16
        if aid!=ident:
            continue
        clean=strings(row,(("systemName",160),("body",200),("bodyType",60),
            ("commodity",100),("notes",1000),("updatedAt",80),("createdAt",80),("source",60)))
        n,signal=row.get("id"),row.get("signal")
        lat,lon=row.get("latitude"),row.get("longitude")
        if (type(n) is not int or not 0<n<2**53 or type(signal) is not int or not 1<=signal<=999
                or not clean.get("body") or not coord(lat,90) or not coord(lon,180)):
            continue
        if ident!=TEN16 and (not clean.get("systemName") or not clean["body"].casefold().startswith((clean["systemName"]+" ").casefold())):
            continue
        if kind=="/v1/mining/data" and not clean.get("commodity"):
            continue
        clean.update(id=n,signal=signal,latitude=lat,longitude=lon,systemAddress=aid)
        rigs=row.get("rigs")
        if type(rigs) is int and 0<=rigs<=100:
            clean["rigs"]=rigs
        result.append(clean)
    return {"ok":True,"data":result}

def read_archive(root,value,commander=None,*,guard=lambda:True,store_factory=CredentialStore,
                 connection_factory=http.client.HTTPSConnection):
    request=request_path(value)
    if request is None:
        return fail("invalid_mining_request")
    kind,path,ident=request
    headers={"Accept":"application/json","Cache-Control":"no-cache",
             "User-Agent":"MongrelScout/standalone-mining","Connection":"close"}
    if kind=="/v1/mining/health":
        if not commander or root is None:
            return fail("site_admin_required")
        token,state=store_factory(root).load()
        if state!="loaded" or not valid_token(token):
            return fail("scout_token_missing")
        status,data=_get(token,PATH,MAX_RESPONSE,connection_factory=connection_factory)
        owner=identity_record(data)
        if status.get("status")!="ok" or not owner or owner[1].casefold()!=commander.casefold() or data.get("access")!="site_admin":
            return fail("site_admin_required")
        headers["Authorization"]="Bearer "+token
    if not guard():
        return fail("mining_context_changed")
    conn=None
    try:
        conn=connection_factory(HOST,443,timeout=8,context=ssl.create_default_context())
        conn.connect()
        if not guard():
            return fail("mining_context_changed")
        conn.request("GET",path,headers=headers)
        response=conn.getresponse()
        if response.status!=200:
            return fail("mining_archive_unavailable")
        if response.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
            return fail("invalid_mining_response")
        raw=response.read(LIMIT+1)
        if len(raw)>LIMIT:
            return fail("mining_response_too_large")
        result=project(kind,json.loads(raw),ident)
        return result if guard() else fail("mining_context_changed")
    except ssl.SSLError:
        return fail("tls_failed")
    except (OSError,http.client.HTTPException,ValueError,TypeError,RecursionError,OverflowError):
        return fail("mining_archive_unavailable")
    finally:
        if conn is not None:
            conn.close()
