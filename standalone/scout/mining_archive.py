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
from website_identity import PATH,MAX_RESPONSE,_get,identity_record,valid_token,website_tls_context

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
        if rows and not result:
            return fail("invalid_mining_directory")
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
        # Preserve the existing HUD's explicit preferred-site flag.
        if type(row.get("preferred")) is bool:
            clean["preferred"]=row["preferred"]
        result.append(clean)
    # A successful empty list is authoritative, but a nonempty response
    # with no usable observations is not evidence of an empty archive.
    if data and not result:
        return fail("invalid_mining_payload")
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
        conn=connection_factory(HOST,443,timeout=8,context=website_tls_context())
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


# The existing archive accepts explicit reports from the HUD. Keep the old
# payload schema and distinguish legacy short body names from off-system IDs.
WRITE_PATHS={"/v1/mining/report":"/api/hud/mining-report",
             "/v1/mining/center":"/api/hud/mining-center"}

def normalize_write(kind,body):
    if kind not in WRITE_PATHS or not isinstance(body,dict):
        return None
    ident=address(body.get("systemAddress"))
    clean=strings(body,(("system",160),("body",200),("bodyType",60)))
    system,name=clean.get("system",""),clean.get("body","")
    signal,lat,lon=body.get("signal"),body.get("latitude"),body.get("longitude")
    if (not ident or not system or not name or type(signal) is not int
            or not 1<=signal<=999 or not coord(lat,90) or not coord(lon,180)):
        return None
    if ident==TEN16:
        if not re.fullmatch(r"[0-9]+[a-z]*",name.casefold()):
            return None
    elif not name.casefold().startswith((system+" ").casefold()):
        return None
    clean.update(systemAddress=ident,signal=signal,latitude=lat,longitude=lon)
    if kind.endswith("/report"):
        extra=strings(body,(("commodity",100),("notes",1000)))
        rigs=body.get("rigs")
        radius=body.get("planetRadius")
        if (not extra.get("commodity") or type(rigs) is not int or not 0<=rigs<=100
                or radius is not None and (not coord(radius,1e9) or radius<=0)):
            return None
        clean.update(extra,rigs=rigs,planetRadius=radius)
    return clean

def write_receipt(kind,data,command):
    if not isinstance(data,dict) or data.get("ok") is not True:
        return fail("mining_outcome_unknown")
    center=kind.endswith("/center")
    status=data.get("status")
    if status not in (("saved",) if center else ("approved","existing","pending","duplicate_review")):
        return fail("mining_outcome_unknown")
    result={"ok":True,"status":status,**strings(data,(("message",500),))}
    field="center" if center else "site"
    row=data.get(field)
    if status in ("saved","approved","existing"):
        if not isinstance(row,dict):
            return fail("mining_outcome_unknown")
        ident=command["systemAddress"]
        projected=project("/v1/mining/centers" if center else "/v1/mining/data",[row],ident)
        rows=projected.get("data",[])
        if (len(rows)!=1 or rows[0]["body"].casefold()!=command["body"].casefold()
                or rows[0]["signal"]!=command["signal"]):
            return fail("mining_outcome_unknown")
        result[field]=rows[0]
    if type(data.get("reportId")) is int and 0<data["reportId"]<2**53:
        result["reportId"]=data["reportId"]
    if isinstance(data.get("duplicate"),dict):
        result["duplicate"]=strings(data["duplicate"],(("body",200),("commodity",100),("reason",200)))
    elif type(data.get("duplicate")) is bool:
        result["duplicate"]=data["duplicate"]
    return result

def write_archive(root,kind,body,commander,authority,*,guard,store_factory=CredentialStore,
                  connection_factory=http.client.HTTPSConnection):
    """One explicit write. Never retry a response whose outcome is uncertain."""
    from hashlib import sha256
    from live_reporting import LIVE_RELEASE_ENABLED
    command=normalize_write(kind,body)
    if command is None:
        return fail("invalid_mining_report")
    if not LIVE_RELEASE_ENABLED or not commander or not authority or root is None:
        return fail("mining_reporting_handoff_required")
    token,state=store_factory(root).load()
    if state!="loaded" or not valid_token(token):
        return fail("scout_token_missing")
    if sha256(token.encode("ascii")).hexdigest()!=authority:
        return fail("mining_reporting_handoff_required")
    status,data=_get(token,PATH,MAX_RESPONSE,connection_factory=connection_factory)
    owner=identity_record(data)
    if status.get("status")!="ok" or not owner or owner[1].casefold()!=commander.casefold():
        return fail("mining_identity_unavailable")
    if not guard():
        return fail("mining_context_changed")
    conn=None
    attempted=False
    try:
        conn=connection_factory(HOST,443,timeout=8,context=website_tls_context())
        conn.connect()
        if not guard() or not LIVE_RELEASE_ENABLED:
            return fail("mining_context_changed")
        attempted=True
        conn.request("POST",WRITE_PATHS[kind],body=json.dumps(command,ensure_ascii=True,
            allow_nan=False,separators=(",",":")).encode("ascii"),headers={
                "Authorization":"Bearer "+token,"Accept":"application/json",
                "Content-Type":"application/json","Cache-Control":"no-store","Connection":"close"})
        reply=conn.getresponse()
        if not 200<=reply.status<300 or reply.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
            return fail("mining_outcome_unknown")
        raw=reply.read(LIMIT+1)
        if len(raw)>LIMIT or not guard():
            return fail("mining_outcome_unknown")
        return write_receipt(kind,json.loads(raw),command)
    except (OSError,http.client.HTTPException,ValueError,TypeError,RecursionError,OverflowError):
        return fail("mining_outcome_unknown" if attempted else "mining_archive_unavailable")
    finally:
        if conn is not None:
            conn.close()


# Personal vault: the main squadron origin only, never the shared 10-16 archive.
PERSONAL_SYNC_PATH="/api/hud/mining-personal-sync"
PERSONAL_SYNC_LIMIT=128*1024

def personal_sync(root,command,commander,*,guard,store_factory=CredentialStore,
                  connection_factory=http.client.HTTPSConnection):
    from website_identity import HOST
    if not isinstance(command,dict) or not isinstance(commander,str) or not commander:
        return fail("mining_sync_invalid_request")
    expected=command.get("expectedCommander")
    if not isinstance(expected,str) or expected.casefold()!=commander.casefold():
        return fail("mining_sync_identity_mismatch")
    action=command.get("action")
    if action=="identity":
        if set(command)!={"action","expectedCommander"}:
            return fail("mining_sync_invalid_request")
    elif action=="exchange":
        owner,cursor,rows=command.get("expectedOwnerId"),command.get("cursor"),command.get("rows")
        if (set(command) not in ({"action","expectedCommander","expectedOwnerId","cursor","rows"},{"action","expectedCommander","expectedOwnerId","cursor","rows","allSystems"})
                or ("allSystems" in command and command["allSystems"] is not True)
                or not isinstance(owner,str) or not 0<len(owner)<=128
                or type(cursor) is not int or not 0<=cursor<2**53
                or not isinstance(rows,list) or len(rows)>12):
            return fail("mining_sync_invalid_request")
        # Do not forward arbitrary nested data or local credentials.
        common={"systemName","systemAddress","body","signal","latitude","longitude","scopeKey","storage"}
        for e in rows:
            if not isinstance(e,dict) or set(e)!={"kind","key","row"} or e["kind"] not in ("deposits","centers"):
                return fail("mining_sync_invalid_request")
            fields=common|({"commodity","rigs","notes","planetRadius"} if e["kind"]=="deposits" else set())
            if not isinstance(e["row"],dict) or set(e["row"])!=fields or not isinstance(e["key"],str) or not re.fullmatch(r"[a-f0-9]{64}",e["key"]):
                return fail("mining_sync_invalid_request")
            if any(not isinstance(v,(str,int,float,type(None))) or type(v) is bool for v in e["row"].values()):
                return fail("mining_sync_invalid_request")
    else:
        return fail("mining_sync_invalid_request")
    if root is None or not guard():
        return fail("mining_sync_context_changed")
    token,state=store_factory(root).load()
    if state!="loaded" or not valid_token(token):
        return fail("scout_token_missing")
    conn=None
    try:
        raw=json.dumps(command,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")
        if len(raw)>PERSONAL_SYNC_LIMIT:
            return fail("mining_sync_invalid_request")
        conn=connection_factory(HOST,443,timeout=8,context=website_tls_context())
        conn.connect()
        # Do not send data after a session change or credential replacement.
        if not guard() or store_factory(root).load()!=(token,"loaded"):
            return fail("mining_sync_context_changed")
        conn.request("POST",PERSONAL_SYNC_PATH,body=raw,headers={
            "Authorization":"Bearer "+token,"Accept":"application/json","Content-Type":"application/json",
            "Cache-Control":"no-store","Connection":"close"})
        response=conn.getresponse()
        if response.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
            return fail("mining_sync_unavailable")
        raw=response.read(PERSONAL_SYNC_LIMIT+1)
        if len(raw)>PERSONAL_SYNC_LIMIT or not guard() or store_factory(root).load()!=(token,"loaded"):
            return fail("mining_sync_context_changed")
        value=json.loads(raw)
        if response.status!=200:
            error=value.get("error") if isinstance(value,dict) else None
            return fail(error if error in ("mining_sync_identity_required","mining_sync_identity_mismatch",
                "mining_sync_storage_unavailable","mining_sync_invalid_request","mining_sync_invalid_key") else "mining_sync_unavailable")
        if not isinstance(value,dict) or value.get("ok") is not True:
            return fail("mining_sync_unavailable")
        identity=identity_record(value)
        if not identity or identity[1].casefold()!=commander.casefold() or (action=="exchange" and identity[0]!=command["expectedOwnerId"]):
            return fail("mining_sync_identity_mismatch")
        if action=="identity":
            return {"ok":True,"ownerId":identity[0],"commander":identity[1]}
        # The HUD independently validates every page and recomputes keys.
        if set(value)!={"ok","ownerId","commander","acknowledged","conflicts","rows","nextCursor","more","capacity"}:
            return fail("mining_sync_unavailable")
        return value
    except (OSError,http.client.HTTPException,ValueError,TypeError,RecursionError,OverflowError):
        return fail("mining_sync_unavailable")
    finally:
        if conn is not None:
            conn.close()
