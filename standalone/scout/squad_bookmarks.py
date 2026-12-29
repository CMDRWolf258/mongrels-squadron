"""Explicit squadron sharing; no automatic upload, polling or private-note export."""
import hashlib
import http.client
import json
import re
from personal_bookmarks import normalize, clean, body_id
from navigation_observation import address, coordinates
from website_credentials import CredentialStore
from website_identity import HOST, valid_token, website_tls_context

PATH="/api/hud/bookmarks-squad"
SHARED_FIELDS=("system","body","name","category","notes","address","bodyId","coordinates")
LIMIT=128*1024
PAGE=12
ERROR_MESSAGES={
    "location_exists":"This location is already in the squad library. Refresh to view it.",
    "capacity":"The squad library is full.",
    "stale_revision":"That shared bookmark changed. Refresh before editing.",
    "invalid_request":"The shared bookmark or search fields were invalid.",
}
UNAVAILABLE="Squad bookmarks unavailable. No local bookmarks were changed."
CONTEXT="Commander or website credential changed. Reopen squad bookmarks."

def wire_key(row):
    return hashlib.sha256(json.dumps([row["system"].casefold(),row["body"].casefold()],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def shared_row(row):
    if not isinstance(row,dict) or set(row)!=set(SHARED_FIELDS):
        raise ValueError("Invalid shared bookmark.")
    fields=normalize({k:row[k] for k in SHARED_FIELDS[:5]}|{"favorite":False})
    if any(fields[k]!=row[k] for k in SHARED_FIELDS[:5]) or not row["name"] or any(re.search(r"mscout_[A-Za-z0-9_-]{43}",row[k]) for k in SHARED_FIELDS[:5]):
        raise ValueError("Invalid shared bookmark.")
    sid,bid,pos=row["address"],row["bodyId"],row["coordinates"]
    if (sid is not None and (not isinstance(sid,str) or address(sid)!=sid)
            or bid is not None and (not isinstance(bid,str) or body_id(bid)!=bid or sid is None or not row["body"])
            or pos is not None and (not isinstance(pos,list) or coordinates(pos) is None or sid is None)):
        raise ValueError("Invalid shared location identity.")
    return row

def make_share(personal,shared_notes="",*,name=None,category=None,include_identity=True):
    # Positive whitelist. Personal notes, favorites, local IDs and revisions
    # never cross the squad boundary, even when private sync is enabled.
    value=normalize({"system":personal["system"],"body":personal["body"],
        "name":personal["name"] if name is None else name,"category":personal["category"] if category is None else category,
        "notes":shared_notes,"favorite":False})
    value.pop("favorite")
    value.update({k:personal[k] if include_identity else None for k in SHARED_FIELDS[5:]})
    return shared_row(value)

def save_copy(store,record):
    # Peer-supplied addresses/coordinates are not a local journal observation.
    # Copy the name and shared notes only; later journal capture can verify identity.
    r=shared_row(record["row"])
    return store.save({k:r[k] for k in SHARED_FIELDS[:5]}|{"favorite":False})

def record_ok(r):
    return (isinstance(r,dict) and set(r)=={"key","revision","contributor","canEdit","row"}
        and re.fullmatch(r"[a-f0-9]{32}",r["revision"]) is not None
        and type(r["canEdit"]) is bool and clean(r["contributor"],160,required=True)==r["contributor"]
        and shared_row(r["row"]) and r["key"]==wire_key(r["row"]))

def validate_result(value,command):
    if (not isinstance(value,dict) or value.get("ok") is not True or type(value.get("protocol")) is not int
            or value["protocol"]!=1 or not re.fullmatch(r"[0-9]{15,22}",value.get("ownerId",""))
            or not isinstance(value.get("commander"),str) or value["commander"].casefold()!=command["expectedCommander"].casefold()
            or value.get("role") not in ("member","officer","site_admin")):
        raise ValueError(UNAVAILABLE)
    base={"ok","protocol","ownerId","commander","role"}
    if command["action"]=="list":
        rows=value.get("rows")
        if (set(value)!=base|{"rows","nextCursor","more"} or not isinstance(rows,list) or len(rows)>PAGE
                or type(value["more"]) is not bool or not all(record_ok(r) for r in rows)):
            raise ValueError(UNAVAILABLE)
        keys=[r["key"] for r in rows]
        if (keys!=sorted(set(keys)) or any(k<=command["cursor"] for k in keys)
                or value["nextCursor"]!=(keys[-1] if keys else command["cursor"]) or value["more"] and len(keys)!=PAGE):
            raise ValueError(UNAVAILABLE)
    else:
        if value["ownerId"]!=command["expectedOwnerId"]:raise ValueError(CONTEXT)
        action=command["action"]
        if action=="delete":
            if set(value)!=base|{"status"} or value["status"]!="deleted":raise ValueError(UNAVAILABLE)
        elif (set(value)!=base|{"status","record"} or value["status"] not in (("shared","already_shared") if action=="share" else ("resolved",) if action=="resolve" else ("updated",))
              or not record_ok(value["record"]) or value["record"]["key"]!=(wire_key(command["row"]) if action=="share" else command["key"])):
            raise ValueError(UNAVAILABLE)
        if action=="resolve" and value["record"]["revision"]!=command["revision"]:raise ValueError(UNAVAILABLE)
    return value

def exchange(root,command,guard,*,store_factory=CredentialStore,connection_factory=http.client.HTTPSConnection):
    if not guard():raise ValueError(CONTEXT)
    credentials=store_factory(root);token,status=credentials.load()
    if status!="loaded" or not valid_token(token):raise ValueError("Save a bound website token in Scout first.")
    connection=None
    try:
        raw=json.dumps(command,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
        if len(raw)>16*1024:raise ValueError("Shared bookmark request is too large.")
        connection=connection_factory(HOST,443,timeout=8,context=website_tls_context())
        connection.connect()
        if not guard() or credentials.load()!=(token,"loaded"):raise ValueError(CONTEXT)
        connection.request("POST",PATH,body=raw,headers={"Authorization":"Bearer "+token,"Accept":"application/json",
            "Content-Type":"application/json","Cache-Control":"no-store","Connection":"close"})
        res=connection.getresponse()
        if res.status in (401,403):raise ValueError("Current squad membership and a matching website token are required.")
        if res.status not in (200,400,409) or res.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
            raise ValueError(UNAVAILABLE)
        data=res.read(LIMIT+1)
        if len(data)>LIMIT or not guard() or credentials.load()!=(token,"loaded"):raise ValueError(CONTEXT)
        value=json.loads(data)
        if res.status!=200:
            raise ValueError(ERROR_MESSAGES.get(value.get("error"),UNAVAILABLE) if isinstance(value,dict) and isinstance(value.get("error"),str) else UNAVAILABLE)
        return validate_result(value,command)
    finally:
        if connection is not None:connection.close()
