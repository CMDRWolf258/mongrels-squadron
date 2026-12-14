"""Manual read-only website identity check. No ingest, polling or OAuth reuse."""
import http.client
import json
import re
import ssl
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


def check_identity(token,*,connection_factory=http.client.HTTPSConnection):
    if not valid_token(token):
        return result("invalid_token_format")
    connection=None
    try:
        connection=connection_factory(HOST,443,timeout=5,context=ssl.create_default_context())
        connection.request("GET",PATH,headers={"Authorization":"Bearer "+token,
            "Accept":"application/json","Cache-Control":"no-store","Connection":"close"})
        response=connection.getresponse()
        if response.status==401:
            return result("invalid_or_revoked")
        if response.status==403:
            return result("owner_not_bound")
        if response.status==429:
            return result("rate_limited")
        if response.status!=200:
            return result("website_unavailable")
        if response.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
            return result("invalid_response")
        raw=response.read(MAX_RESPONSE+1)
        if len(raw)>MAX_RESPONSE:
            return result("invalid_response")
        data=json.loads(raw)
        if not isinstance(data,dict) or data.get("ok") is not True:
            return result("invalid_response")
        # Never expose owner ID, access role or arbitrary response fields.
        commander=label(data.get("commander"))
        owner=data.get("ownerId")
        if not commander or not isinstance(owner,str) or not owner.strip() or len(owner)>128:
            return result("invalid_response")
        return result("website_identity_verified",commander=commander)
    except ssl.SSLError:
        return result("tls_failed")
    except (OSError,http.client.HTTPException):
        return result("connection_unavailable")
    except (ValueError,UnicodeError,RecursionError):
        return result("invalid_response")
    finally:
        if connection is not None:
            connection.close()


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
