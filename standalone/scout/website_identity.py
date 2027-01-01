"""Manual read-only website identity check. No ingest, polling or OAuth reuse."""
import http.client
import json
import math
from email.utils import parsedate_to_datetime
import re
import ssl
import sys
from urllib.parse import urlsplit,parse_qs
from datetime import datetime, timezone

from inventory import stamp
from navigation_observation import label

HOST="mongrels-squadron.pages.dev"
PATH="/api/hud/auth"
MAX_RESPONSE=8192
TOKEN=re.compile(r"mscout_[A-Za-z0-9_-]{43}\Z")


def valid_token(token):
    return isinstance(token,str) and TOKEN.fullmatch(token) is not None


def result(status,**fields):
    return {"status":status,"reportingEnabled":False,**fields}


def website_tls_context():
    """Single verified TLS policy for website identity, reads and submissions.

    Windows uses its native trust engine, including chain handling. Never
    retry after a certificate refusal with a less restrictive context.
    """
    if sys.platform == "win32":
        try:
            import truststore
            context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.verify_mode=ssl.CERT_REQUIRED
            context.check_hostname=True
        except (ImportError,OSError,RuntimeError,ValueError) as exc:
            raise ssl.SSLError("Windows certificate verification unavailable") from exc
    else:
        context=ssl.create_default_context()
    if context.verify_mode!=ssl.CERT_REQUIRED or not context.check_hostname:
        raise ssl.SSLError("Required website certificate verification unavailable")
    return context


def probe_website_tls(*,connection_factory=http.client.HTTPSConnection):
    """Credential-free fixed-host handshake. No HTTP request or reporting."""
    connection=None
    try:
        context=website_tls_context()
        connection=connection_factory(HOST,443,timeout=8,context=context)
        connection.connect()
        return {"ok":True,"status":"verified","hostnameVerification":True,
                "certificateVerification":True,"windowsNativeTrust":sys.platform=="win32"}
    except ssl.SSLError as exc:
        code=getattr(exc,"verify_code",None)
        return {"ok":False,"status":"tls_failed","verifyCode":code if type(code) is int else None}
    except (OSError,http.client.HTTPException):
        return {"ok":False,"status":"connection_unavailable"}
    finally:
        if connection is not None:
            connection.close()


def retry_after_seconds(value,now=None):
    """Bound parsing, not the server's requested delay; absent means no hint."""
    if not isinstance(value,str) or len(value)>128:
        return None
    value=value.strip()
    if re.fullmatch(r"[0-9]{1,12}",value):
        return int(value)
    try:
        when=parsedate_to_datetime(value)
        if when.tzinfo is not None:
            return max(0,math.ceil((when-(now or datetime.now(timezone.utc))).total_seconds()))
    except (ValueError,TypeError,OverflowError):
        pass
    return None


def _get(token,path,limit,*,connection_factory=http.client.HTTPSConnection):
    mission_read=False
    context_read=False
    if isinstance(path,str) and len(path)<=2048:
        parsed=urlsplit(path)
        if parsed.path=="/api/hud/feed" and not parsed.scheme and not parsed.netloc and not parsed.fragment:
            try:
                query=parse_qs(parsed.query,strict_parsing=True,max_num_fields=1)
                names=query.get("missionSystem",[])
                context_read=(set(query)=={"missionSystem"} and len(names)==1 and
                              0<len(names[0])<=140 and not any(ord(c)<32 or ord(c)==127 for c in names[0]))
            except ValueError:
                pass
        if parsed.path=="/api/operations/scout-mission-sync" and len(path)<=1024 and not parsed.scheme and not parsed.netloc and not parsed.fragment:
            try:
                query=parse_qs(parsed.query,strict_parsing=True,max_num_fields=1)
                names=query.get("commander",[])
                mission_read=set(query)=={"commander"} and len(names)==1 and 0<len(names[0])<=128
            except ValueError:
                pass
    if path not in (PATH,"/api/hud/feed") and not mission_read and not context_read:
        return result("invalid_request"),None
    if not valid_token(token):
        return result("invalid_token_format"),None
    connection=None
    try:
        connection=connection_factory(HOST,443,timeout=5,context=website_tls_context())
        connection.request("GET",path,headers={"Authorization":"Bearer "+token,
            "Accept":"application/json","Cache-Control":"no-store","Connection":"close"})
        response=connection.getresponse()
        if response.status==401:
            return result("invalid_or_revoked"),None
        if response.status==403:
            return result("owner_not_bound"),None
        if response.status==429:
            return result("rate_limited",retryAfterSeconds=retry_after_seconds(response.getheader("Retry-After"))),None
        if response.status!=200:
            # The restore worker may retry only actual server unavailability,
            # not redirect, route, authentication or protocol failures.
            return result("website_unavailable",httpStatus=response.status,
                          retryAfterSeconds=retry_after_seconds(response.getheader("Retry-After"))),None
        if response.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
            return result("invalid_response"),None
        raw=response.read(limit+1)
        if len(raw)>limit:
            return result("invalid_response"),None
        data=json.loads(raw)
        if not isinstance(data,dict) or data.get("ok") is not True:
            return result("invalid_response"),None
        return result("ok"),data
    except ssl.SSLError:
        return result("tls_failed"),None
    except (OSError,http.client.HTTPException):
        return result("connection_unavailable"),None
    except (ValueError,UnicodeError,RecursionError):
        return result("invalid_response"),None
    finally:
        if connection is not None:
            connection.close()


def identity_record(data):
    if not isinstance(data,dict):
        return None
    commander=data.get("commander")
    owner=data.get("ownerId")
    if (not isinstance(commander,str) or not 0<len(commander.strip())<=128
            or not isinstance(owner,str) or not 0<len(owner.strip())<=128):
        return None
    return owner,commander.strip()


def check_identity(token,*,connection_factory=http.client.HTTPSConnection):
    status,data=_get(token,PATH,MAX_RESPONSE,connection_factory=connection_factory)
    if data is None:
        return status
    record=identity_record(data)
    if record is None:
        return result("invalid_response")
    return result("website_identity_verified",commander=record[1])


def journal_identity(snapshot,now=None):
    now=now or datetime.now(timezone.utc)
    if not isinstance(snapshot,dict) or snapshot.get("status")!="observed" or snapshot.get("unread"):
        return None
    obs=snapshot.get("observation") or {}
    observed=stamp(obs.get("timestamp"))
    commander=label(obs.get("commander"))
    if not commander or obs.get("shutdown_observed") or observed is None or observed>now:
        return None
    return commander


def associate(verification,commander):
    if verification.get("status")!="website_identity_verified":
        return result(verification.get("status","invalid_response"))
    remote=label(verification.get("commander"))
    if not remote or not commander:
        return result("journal_identity_unverified")
    if remote.casefold()!=commander.casefold():
        return result("commander_mismatch",commander=remote)
    return result("commander_matched",commander=remote)
