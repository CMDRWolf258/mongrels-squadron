"""Local, commander-scoped bookmarks. No reporting, routes or network writes."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import json
import re
import sqlite3
from uuid import uuid4

from navigation_observation import address, coordinates, project_navigation

CATEGORIES=("General","Mining","Exploration","Exobiology","Colonization","Scenic","Canyon","Racing","Engineering","Other")
MAX_BOOKMARKS=2000
ID=re.compile(r"[0-9a-f]{32}\Z")


def clean(value,limit,*,required=False,multiline=False):
    if not isinstance(value,str):
        raise ValueError("Enter valid text.")
    if multiline:
        value=value.replace("\r\n","\n")
    value=value.strip()
    if len(value)>limit or (required and not value) or any(not (c.isprintable() or multiline and c=="\n") for c in value):
        raise ValueError(f"Use {'1–' if required else 'up to '}{limit} printable characters.")
    return value


def owner_key(commander):
    return sha256(clean(commander,160,required=True).casefold().encode("utf-8")).hexdigest()


def location_key(system,body):
    # Exact normalized names, not guesses based on nearby systems or short body names.
    return json.dumps([system.casefold(),body.casefold()],ensure_ascii=True,separators=(",",":"))


def body_id(value):
    if isinstance(value,str) and re.fullmatch(r"[0-9]{1,10}",value):
        value=int(value)
    return str(value) if type(value) is int and 0<=value<2**31 else None


def observed_location(snapshot):
    """Only use a matching complete current journal arrival; no Status.json guesses."""
    if (not isinstance(snapshot,dict) or snapshot.get("status")!="observed"
            or snapshot.get("unread") is not False or snapshot.get("journalClock")
            or snapshot.get("replayingPriorPart")):
        return None
    obs=snapshot.get("observation") or {}
    if not isinstance(obs,dict) or obs.get("shutdown_observed") or not obs.get("commander"):
        return None
    nav=project_navigation(snapshot.get("navigationObservation"))["system"]
    if (not nav or not nav["address"] or nav["name"]!=obs.get("system")
            or nav["observedAt"]!=obs.get("system_timestamp") or nav["source"]!=obs.get("system_source")):
        return None
    try:
        name=clean(nav["name"],160,required=True)
    except ValueError:
        return None
    # Surveyor supplies body IDs only for this exact system. If unavailable,
    # users can still enter any full body name manually without an invented ID.
    bodies={}
    survey=snapshot.get("persistentSurveyor") or {}
    data=survey.get("data") if isinstance(survey,dict) and survey.get("status")=="active" else None
    if isinstance(data,dict) and isinstance(data.get("system"),dict) and address(data["system"].get("address"))==nav["address"] and data["system"].get("name")==name:
        rows=data.get("bodies")
        if isinstance(rows,list):
            for row in rows[:1000]:
                if not isinstance(row,dict):
                    continue
                try:
                    bn=clean(row.get("name"),160,required=True)
                except ValueError:
                    continue
                bid=body_id(row.get("bodyId"))
                if bid is not None:
                    if bn in bodies and bodies[bn]!=bid:
                        bodies[bn]=None
                    else:
                        bodies[bn]=bid
    return {"system":name,"address":nav["address"],"coordinates":nav["coordinates"],
            "bodies":{n:i for n,i in bodies.items() if i is not None}}


def normalize(fields):
    if not isinstance(fields,dict) or set(fields)!={"system","body","name","category","notes","favorite"}:
        raise ValueError("Invalid bookmark fields.")
    system=clean(fields["system"],160,required=True)
    body=clean(fields["body"],160)
    name=clean(fields["name"],160) or body or system
    category=clean(fields["category"],40,required=True)
    if category.casefold()=="all categories" or type(fields["favorite"]) is not bool:
        raise ValueError("Choose a valid category and favorite state.")
    category=next((c for c in CATEGORIES if c.casefold()==category.casefold()),category)
    return {"system":system,"body":body,"name":name,"category":category,
            "notes":clean(fields["notes"],1000,multiline=True),"favorite":fields["favorite"]}


def matches(row,query="",category="",kind="",favorites=False):
    query=query.strip().casefold()
    return ((not query or any(query in row[k].casefold() for k in ("system","body","name","notes","category")))
            and (not category or row["category"].casefold()==category.casefold())
            and (not kind or kind==("Body" if row["body"] else "System"))
            and (not favorites or row["favorite"]))


def category_choices(rows):
    by_key={c.casefold():c for c in CATEGORIES}
    for row in rows:
        c=row["category"]
        by_key.setdefault(c.casefold(),c)
    return (*CATEGORIES,*sorted((v for v in by_key.values() if v not in CATEGORIES),key=str.casefold))


class BookmarkStore:
    """One SQLite file per locally identified commander; transactional bounded edits.

    Records carry revision tokens so an old dialog cannot overwrite a newer edit.
    Corrupt/inaccessible databases raise an error rather than replacing saved data.
    """
    def __init__(self,root,commander):
        self.path=Path(root)/"personal-bookmarks"/(owner_key(commander)+".sqlite3")

    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=.25)
        try:
            version=db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0,1):
                raise ValueError("Unsupported bookmark library version.")
            if version==0:
                with db:
                    db.execute("CREATE TABLE IF NOT EXISTS bookmarks (id TEXT PRIMARY KEY,location TEXT NOT NULL UNIQUE,revision TEXT NOT NULL,payload TEXT NOT NULL)")
                    db.execute("PRAGMA user_version=1")
            return db
        except BaseException:
            db.close()
            raise

    @staticmethod
    def _row(raw):
        if raw is None:
            return None
        ident,revision,payload=raw
        if not ID.fullmatch(ident) or not ID.fullmatch(revision):
            raise ValueError("Invalid bookmark library record.")
        row=json.loads(payload)
        if not isinstance(row,dict):
            raise ValueError("Invalid bookmark library record.")
        fields=normalize({k:row.get(k) for k in ("system","body","name","category","notes","favorite")})
        sid=address(row.get("address"))
        bid=body_id(row.get("bodyId"))
        pos=coordinates(row.get("coordinates"))
        if (row.get("address") is not None and sid is None or
                row.get("bodyId") is not None and (bid is None or sid is None or not fields["body"]) or
                row.get("coordinates") is not None and (pos is None or sid is None)):
            raise ValueError("Invalid saved location identity.")
        return {**fields,"address":sid,"bodyId":bid,"coordinates":pos,"id":ident,"revision":revision}

    def list(self):
        if not self.path.exists():
            return []
        with closing(self.connect()) as db:
            rows=db.execute("SELECT id,revision,payload FROM bookmarks LIMIT ?",(MAX_BOOKMARKS+1,)).fetchall()
        if len(rows)>MAX_BOOKMARKS:
            raise ValueError("Bookmark library exceeds its supported size.")
        return sorted((self._row(r) for r in rows),key=lambda r:(not r["favorite"],r["name"].casefold(),r["system"].casefold(),r["body"].casefold()))

    def save(self,fields,*,ident=None,revision=None,capture=None):
        field=normalize(fields)
        if ident is not None and (not isinstance(ident,str) or not ID.fullmatch(ident) or not isinstance(revision,str) or not ID.fullmatch(revision)):
            raise ValueError("Invalid bookmark selection.")
        key=location_key(field["system"],field["body"])
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if ident is not None:
                old=self._row(db.execute("SELECT id,revision,payload FROM bookmarks WHERE id=?",(ident,)).fetchone())
                if old is None or old["revision"]!=revision:
                    raise ValueError("Bookmark changed. Refresh before editing.")
            else:
                old=None
                if db.execute("SELECT COUNT(*) FROM bookmarks").fetchone()[0]>=MAX_BOOKMARKS:
                    raise ValueError("Bookmark library is full.")
                ident=uuid4().hex
            sid=bid=pos=None
            if old and old["system"].casefold()==field["system"].casefold():
                sid,pos=old["address"],old["coordinates"]
                if old["body"].casefold()==field["body"].casefold():
                    bid=old["bodyId"]
            if isinstance(capture,dict) and capture.get("system")==field["system"] and address(capture.get("address")):
                new_sid=address(capture["address"])
                if sid is not None and sid!=new_sid:
                    # Identity changed, even with the same name: do not silently rebind.
                    raise ValueError("System identity differs from the saved bookmark.")
                sid,pos=new_sid,coordinates(capture.get("coordinates"))
                new_bid=body_id((capture.get("bodies") or {}).get(field["body"]))
                if bid is not None and new_bid is not None and bid!=new_bid:
                    raise ValueError("Body identity differs from the saved bookmark.")
                bid=new_bid if new_bid is not None else bid
            payload=json.dumps({**field,"address":sid,"bodyId":bid,"coordinates":pos},
                               ensure_ascii=True,separators=(",",":"),allow_nan=False)
            new_revision=uuid4().hex
            try:
                if old is None:
                    db.execute("INSERT INTO bookmarks VALUES(?,?,?,?)",(ident,key,new_revision,payload))
                else:
                    db.execute("UPDATE bookmarks SET location=?,revision=?,payload=? WHERE id=?",(key,new_revision,payload,ident))
            except sqlite3.IntegrityError:
                raise ValueError("That system or body is already bookmarked. Edit the existing entry.") from None
        return self._row((ident,new_revision,payload))

    def delete(self,ident,revision):
        if not isinstance(ident,str) or not ID.fullmatch(ident) or not isinstance(revision,str) or not ID.fullmatch(revision):
            raise ValueError("Invalid bookmark selection.")
        with closing(self.connect()) as db,db:
            if db.execute("DELETE FROM bookmarks WHERE id=? AND revision=?",(ident,revision)).rowcount!=1:
                raise ValueError("Bookmark changed. Refresh before deleting.")
