"""Explicit, owner-matched acknowledgement through the existing website endpoint.

No automatic sends or retries. Acknowledgements are not activity reports.
"""
from hashlib import sha256
import http.client
import json
import ssl
from inventory import stamp
from website_credentials import CredentialStore
from website_identity import HOST,PATH,MAX_RESPONSE,_get,identity_record,valid_token
from website_feed import FEED,FEED_LIMIT
from hud_website_feed import project_hud_feed

def fail(error):
    return {"ok":False,"error":error}

def normalize(body):
    if not isinstance(body,dict):
        return None
    action=body.get("action")
    if action=="ack" and set(body)=={"action","alertId"}:
        ids=[body["alertId"]]
    elif action=="ack-all" and set(body)=={"action","alertIds"}:
        ids=body["alertIds"]
    else:
        return None
    if not isinstance(ids,list) or not 1<=len(ids)<=40 or any(
            not isinstance(v,str) or not 1<=len(v)<=500 or v!=v.strip() or
            any(ord(c)<32 for c in v) for v in ids):
        return None
    return list(dict.fromkeys(ids))

def known_ids(feed):
    return {row["id"] for row in (feed or {}).get("alerts",[])
            if isinstance(row,dict) and isinstance(row.get("id"),str)
            and row.get("acknowledged") is False}

def acknowledge(root,ids,commander,authority,*,guard,store_factory=CredentialStore,
                connection_factory=http.client.HTTPSConnection):
    from live_reporting import LIVE_RELEASE_ENABLED
    if not LIVE_RELEASE_ENABLED or not root or not authority or not commander:
        return fail("alert_reporting_handoff_required")
    token,status=store_factory(root).load()
    if status!="loaded" or not valid_token(token) or sha256(token.encode("ascii")).hexdigest()!=authority:
        return fail("alert_reporting_handoff_required")
    if not guard():
        return fail("alert_context_changed")
    status,data=_get(token,PATH,MAX_RESPONSE,connection_factory=connection_factory)
    owner=identity_record(data)
    if status.get("status")!="ok" or not owner or owner[1].casefold()!=commander.casefold():
        return fail("alert_identity_unavailable")
    # Revalidate membership with the same authenticated token; local feed may
    # have been produced using a different credential or an older snapshot.
    status,data=_get(token,FEED,FEED_LIMIT,connection_factory=connection_factory)
    status,feed=project_hud_feed(data,owner[0],commander)
    if status!="ok" or not set(ids)<=known_ids(feed):
        return fail("alert_not_current")
    if not guard():
        return fail("alert_context_changed")
    command={"action":"ack","alertId":ids[0]} if len(ids)==1 else {"action":"ack-all","alertIds":ids}
    conn=None
    attempted=False
    try:
        conn=connection_factory(HOST,443,timeout=5,context=ssl.create_default_context())
        conn.connect()
        if not guard() or not LIVE_RELEASE_ENABLED:
            return fail("alert_context_changed")
        attempted=True
        conn.request("POST",FEED,body=json.dumps(command,ensure_ascii=True,separators=(",",":")).encode("ascii"),
            headers={"Authorization":"Bearer "+token,"Accept":"application/json","Content-Type":"application/json",
                     "Cache-Control":"no-store","Connection":"close"})
        response=conn.getresponse()
        if response.status!=200 or response.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
            return fail("alert_outcome_unknown")
        raw=response.read(32769)
        if len(raw)>32768 or not guard():
            return fail("alert_outcome_unknown")
        data=json.loads(raw)
        if not isinstance(data,dict) or data.get("ok") is not True or data.get("acknowledged")!=ids or stamp(data.get("acknowledgedAt")) is None:
            return fail("alert_outcome_unknown")
        return {"ok":True,"acknowledged":ids,"acknowledgedAt":data["acknowledgedAt"]}
    except (OSError,http.client.HTTPException,ValueError,TypeError,RecursionError):
        return fail("alert_outcome_unknown" if attempted else "alert_connection_unavailable")
    finally:
        if conn is not None:
            conn.close()
