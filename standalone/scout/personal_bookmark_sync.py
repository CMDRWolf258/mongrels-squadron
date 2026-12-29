"""Private bookmark reconciliation. A single local SQLite transaction commits
both the imported bookmark revisions and the matching sync cursor/baseline.

No timestamps, telemetry, reporting, automatic route actions or shared archive.
The network boundary and enrollment UI are deliberately separate from this store.
"""
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from uuid import uuid4

from personal_bookmarks import BookmarkStore, MAX_BOOKMARKS, ID, clean, location_key

PAGE = 8
MAX_KEYS = 10000
MAX_REVISION = 2**53-1
WIRE_FIELDS = {"system","body","name","category","notes","favorite","address","bodyId","coordinates"}
KEY = re.compile(r"[a-f0-9]{64}\Z")
SECRET = re.compile(r"mscout_[A-Za-z0-9_-]{43}")


def wire_key(row):
    names=[row["system"].casefold(),row["body"].casefold()]
    return sha256(json.dumps(names,ensure_ascii=False,separators=(",",":")).encode("utf-8")).hexdigest()


def pack(row):
    return None if row is None else json.dumps(row,ensure_ascii=True,sort_keys=True,separators=(",",":"),allow_nan=False)


def unpack(value):
    return None if value is None else json.loads(value)


def project(row):
    return {k:row[k] for k in WIRE_FIELDS}


def valid_wire(row):
    if row is None:
        return None
    if not isinstance(row,dict) or set(row)!=WIRE_FIELDS:
        raise ValueError("Invalid synchronized bookmark.")
    # Reuse the exact local validation and reject non-canonical/secret-bearing
    # payloads instead of silently normalizing a remotely supplied identity.
    normalized=project(BookmarkStore._row(("0"*32,"0"*32,pack(row))))
    if normalized!=row or any(SECRET.search(v) for v in row.values() if isinstance(v,str)):
        raise ValueError("Invalid synchronized bookmark or private credential in bookmark text.")
    return normalized


def key_ok(key):
    return isinstance(key,str) and KEY.fullmatch(key) is not None


def revision_ok(value):
    return type(value) is int and 0<=value<=MAX_REVISION


def record(value):
    if not isinstance(value,dict) or set(value)!={"key","revision","row"}:
        raise ValueError("Invalid bookmark sync record.")
    key,rev,row=value["key"],value["revision"],valid_wire(value["row"])
    if not key_ok(key) or not revision_ok(rev) or rev==0 or row is not None and wire_key(row)!=key:
        raise ValueError("Invalid synchronized location identity.")
    return {"key":key,"revision":rev,"row":row}


@dataclass(frozen=True)
class Plan:
    owner: str
    commander: str
    generation: str
    cursor: int
    mutations: tuple
    local_keys: frozenset
    blocked: int

    def request(self):
        return {"action":"exchange","expectedCommander":self.commander,
                "expectedOwnerId":self.owner,"cursor":self.cursor,"mutations":list(self.mutations)}


def response(plan,raw):
    if (not isinstance(raw,dict) or set(raw)!={"ok","ownerId","commander","protocol","outcomes","rows","nextCursor","more"}
            or raw["ok"] is not True or type(raw["protocol"]) is not int or raw["protocol"]!=1
            or raw["ownerId"]!=plan.owner or not isinstance(raw["commander"],str)
            or raw["commander"].casefold()!=plan.commander.casefold() or type(raw["more"]) is not bool
            or not isinstance(raw["rows"],list) or len(raw["rows"])>PAGE
            or not isinstance(raw["outcomes"],list) or len(raw["outcomes"])!=len(plan.mutations)):
        raise ValueError("Invalid or mismatched bookmark sync response.")
    rows=[record(r) for r in raw["rows"]]
    prev=plan.cursor
    keys=set()
    for r in rows:
        if r["revision"]<=prev or r["key"] in keys:
            raise ValueError("Invalid bookmark sync page order.")
        prev=r["revision"];keys.add(r["key"])
    if (not revision_ok(raw["nextCursor"]) or raw["nextCursor"]!=prev
            or raw["more"] and len(rows)!=PAGE):
        raise ValueError("Invalid bookmark sync cursor.")
    outcomes=[]
    for m,o in zip(plan.mutations,raw["outcomes"]):
        if (not isinstance(o,dict) or set(o)!={"key","status","record"} or o["key"]!=m["key"]
                or o["status"] not in ("applied","conflict","capacity")):
            raise ValueError("Invalid bookmark sync acknowledgement.")
        r=None if o["record"] is None else record(o["record"])
        if r is not None and r["key"]!=m["key"]:
            raise ValueError("Invalid bookmark sync acknowledgement identity.")
        if o["status"]=="applied" and (r is None or r["row"]!=m["row"] or r["revision"]<m["baseRevision"]):
            raise ValueError("Bookmark sync acknowledgement does not match the submitted data.")
        if o["status"]=="conflict" and r is None:
            # A previously acknowledged server row vanished. Never silently
            # reset or discard the old baseline; preserve both local and state.
            raise ValueError("Website bookmark history unavailable; sync paused.")
        if o["status"]=="capacity" and ((r is None and m["baseRevision"]!=0) or
                (r is not None and r["revision"]!=m["baseRevision"])):
            raise ValueError("Invalid bookmark capacity response.")
        outcomes.append((o["status"],r))
    return outcomes,rows,prev,raw["more"]


class SyncStore:
    def __init__(self,root,commander):
        self.commander=clean(commander,160,required=True)
        self.bookmarks=BookmarkStore(root,commander)

    @staticmethod
    def _tables(db):
        # Extra tables are additive; the v1 bookmark library remains readable
        # even by older Scout builds. All local mutation paths use that library.
        db.execute("CREATE TABLE IF NOT EXISTS bookmark_sync_config (singleton INTEGER PRIMARY KEY CHECK(singleton=1),owner TEXT NOT NULL,enabled INTEGER NOT NULL,generation TEXT NOT NULL,cursor INTEGER NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS bookmark_sync_rows (key TEXT PRIMARY KEY,base_revision INTEGER NOT NULL,base_payload TEXT,conflict_revision INTEGER,conflict_payload TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS bookmark_sync_outbox (singleton INTEGER PRIMARY KEY CHECK(singleton=1),payload TEXT NOT NULL)")

    @staticmethod
    def _config(db):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bookmark_sync_config'").fetchone():
            return None
        row=db.execute("SELECT owner,enabled,generation,cursor FROM bookmark_sync_config WHERE singleton=1").fetchone()
        if row is None:
            return None
        owner,enabled,generation,cursor=row
        if not isinstance(owner,str) or not 0<len(owner)<=128 or enabled not in (0,1) or not ID.fullmatch(generation) or not revision_ok(cursor):
            raise ValueError("Invalid saved bookmark sync settings.")
        return {"owner":owner,"enabled":bool(enabled),"generation":generation,"cursor":cursor}

    def config(self):
        if not self.bookmarks.path.exists():
            return None
        with closing(self.bookmarks.connect()) as db:
            return self._config(db)

    def enroll(self,owner):
        """Only call after explicit user consent and a verified bound identity."""
        if not isinstance(owner,str) or not 0<len(owner)<=128 or SECRET.search(owner):
            raise ValueError("Verified website owner required.")
        with closing(self.bookmarks.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            self._tables(db)
            prior=self._config(db)
            if prior and prior["owner"]!=owner:
                raise ValueError("This library belongs to a different enrolled website account.")
            db.execute("INSERT INTO bookmark_sync_config VALUES(1,?,1,?,0) ON CONFLICT(singleton) DO UPDATE SET enabled=1,generation=excluded.generation",
                       (owner,uuid4().hex))
            return self._config(db)

    def disable(self):
        if not self.bookmarks.path.exists():
            return
        with closing(self.bookmarks.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if self._config(db):
                db.execute("UPDATE bookmark_sync_config SET enabled=0,generation=? WHERE singleton=1",(uuid4().hex,))

    @staticmethod
    def _locals(db):
        rows=db.execute("SELECT id,revision,payload FROM bookmarks LIMIT ?",(MAX_BOOKMARKS+1,)).fetchall()
        if len(rows)>MAX_BOOKMARKS:
            raise ValueError("Bookmark library exceeds supported size.")
        result={}
        for raw in rows:
            row=BookmarkStore._row(raw)
            key=wire_key(row)
            if key in result:
                raise ValueError("Duplicate local location identity.")
            result[key]=row
        return result

    @staticmethod
    def _states(db):
        rows=db.execute("SELECT key,base_revision,base_payload,conflict_revision,conflict_payload FROM bookmark_sync_rows LIMIT ?",(MAX_KEYS+1,)).fetchall()
        if len(rows)>MAX_KEYS:
            raise ValueError("Bookmark sync ledger exceeds supported size.")
        states={}
        for key,br,bp,cr,cp in rows:
            base=valid_wire(unpack(bp));conflict=valid_wire(unpack(cp))
            if (not key_ok(key) or not revision_ok(br) or br==0 and base is not None
                    or cr is not None and (not revision_ok(cr) or not cr>br)
                    or cr is None and conflict is not None
                    or any(r is not None and wire_key(r)!=key for r in (base,conflict))):
                raise ValueError("Invalid local bookmark reconciliation ledger.")
            states[key]=(br,base,cr,conflict)
        return states

    @staticmethod
    def _pending(db):
        raw=db.execute("SELECT payload FROM bookmark_sync_outbox WHERE singleton=1").fetchone()
        if raw is None:
            return None
        p=json.loads(raw[0])
        if (not isinstance(p,dict) or set(p)!={"cursor","mutations","localKeys","blocked"}
                or not revision_ok(p["cursor"]) or not isinstance(p["mutations"],list) or len(p["mutations"])>PAGE
                or not isinstance(p["localKeys"],list) or len(p["localKeys"])>MAX_BOOKMARKS
                or not all(key_ok(k) for k in p["localKeys"]) or len(set(p["localKeys"]))!=len(p["localKeys"])
                or type(p["blocked"]) is not int or not 0<=p["blocked"]<=MAX_BOOKMARKS):
            raise ValueError("Invalid saved bookmark sync outbox.")
        seen=set()
        for m in p["mutations"]:
            if (not isinstance(m,dict) or set(m)!={"key","baseRevision","row"} or not key_ok(m["key"])
                    or m["key"] in seen or not revision_ok(m["baseRevision"])
                    or m["row"] is None and not m["baseRevision"]
                    or m["row"] is not None and wire_key(valid_wire(m["row"]))!=m["key"]):
                raise ValueError("Invalid saved bookmark sync mutation.")
            seen.add(m["key"])
        return p

    def plan(self):
        if not self.bookmarks.path.exists():
            return None
        with closing(self.bookmarks.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            config=self._config(db)
            if not config or not config["enabled"]:
                return None
            # Persist the exact attempted writes before sending. If the app
            # crashes or a response is lost, replay these versions rather than
            # accidentally treating a subsequent local deletion as a new pull.
            pending=self._pending(db)
            if pending is None:
                local=self._locals(db); states=self._states(db)
                dirty=[];blocked=0
                # Deletions then existing updates, then new records.
                for key in sorted(set(local)|set(states)):
                    base_rev,base,conflict_rev,_=states.get(key,(0,None,None,None))
                    current=project(local[key]) if key in local else None
                    if conflict_rev is not None or current==base:
                        continue
                    try:
                        valid_wire(current)
                    except ValueError:
                        blocked+=1
                        continue
                    dirty.append((0 if current is None else 1 if base is not None else 2,
                                  {"key":key,"baseRevision":base_rev,"row":current}))
                dirty.sort(key=lambda d:(d[0],d[1]["key"]))
                pending={"cursor":config["cursor"],"mutations":[d[1] for d in dirty[:PAGE]],
                         "localKeys":sorted(local),"blocked":blocked}
                db.execute("INSERT INTO bookmark_sync_outbox VALUES(1,?)",(pack(pending),))
            if pending["cursor"]!=config["cursor"]:
                raise ValueError("Saved bookmark sync cursor mismatch.")
            return Plan(config["owner"],self.commander,config["generation"],config["cursor"],
                        tuple(pending["mutations"]),frozenset(pending["localKeys"]),pending["blocked"])

    @staticmethod
    def _baseline(db,r):
        db.execute("INSERT INTO bookmark_sync_rows VALUES(?,?,?,NULL,NULL) ON CONFLICT(key) DO UPDATE SET base_revision=excluded.base_revision,base_payload=excluded.base_payload,conflict_revision=NULL,conflict_payload=NULL",
                   (r["key"],r["revision"],pack(r["row"])))

    @staticmethod
    def _conflict(db,r):
        db.execute("INSERT INTO bookmark_sync_rows VALUES(?,0,NULL,?,?) ON CONFLICT(key) DO UPDATE SET conflict_revision=excluded.conflict_revision,conflict_payload=excluded.conflict_payload",
                   (r["key"],r["revision"],pack(r["row"])))

    @staticmethod
    def _write_local(db,local,r):
        key,row=r["key"],r["row"]
        old=local.get(key)
        if row is None:
            if old:
                db.execute("DELETE FROM bookmarks WHERE id=?",(old["id"],))
                del local[key]
            return True
        if old is not None and row==project(old):
            return True
        if old is None and len(local)>=MAX_BOOKMARKS:
            return False
        ident=old["id"] if old else uuid4().hex
        rev=uuid4().hex; location=location_key(row["system"],row["body"])
        db.execute("INSERT INTO bookmarks(id,location,revision,payload) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET location=excluded.location,revision=excluded.revision,payload=excluded.payload",
                   (ident,location,rev,pack(row)))
        local[key]={**row,"id":ident,"revision":rev}
        return True

    def apply(self,plan,raw):
        outcomes,page,cursor,more=response(plan,raw)
        with closing(self.bookmarks.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            cfg=self._config(db)
            if (not cfg or not cfg["enabled"] or cfg["owner"]!=plan.owner
                    or cfg["generation"]!=plan.generation or cfg["cursor"]!=plan.cursor):
                raise ValueError("Bookmark synchronization context changed.")
            pending=self._pending(db)
            if pending is None or pending["cursor"]!=plan.cursor or tuple(pending["mutations"])!=plan.mutations or frozenset(pending["localKeys"])!=plan.local_keys:
                raise ValueError("Bookmark sync outbox changed.")
            local=self._locals(db); states=self._states(db)
            changed=0;capacity=False

            def absorb(r,*,rejected=False,applied=False):
                nonlocal changed
                key,rev,remote=r["key"],r["revision"],r["row"]
                br,base,cr,conflicting=states.get(key,(0,None,None,None))
                newest=cr if cr is not None else br
                if rev<newest:
                    return
                if rev==newest:
                    if remote!=(conflicting if cr is not None else base):
                        raise ValueError("Inconsistent website bookmark revision.")
                    return
                current=project(local[key]) if key in local else None
                # An acknowledgement certifies the submitted payload, not the
                # current local draft. A concurrent local edit stays dirty.
                if applied or current==remote or cr is None and remote==base and br>0:
                    self._baseline(db,r);states[key]=(rev,remote,None,None)
                    return
                # A locally deleted first-sync bookmark must not reappear
                # because a page arrived after its deletion.
                can_pull=(cr is None and not rejected and current==base and
                          (br>0 or key not in plan.local_keys))
                if can_pull and self._write_local(db,local,r):
                    self._baseline(db,r);states[key]=(rev,remote,None,None)
                    changed+=1
                else:
                    self._conflict(db,r);states[key]=(br,base,rev,remote)

            for status,r in outcomes:
                if status=="applied":
                    absorb(r,applied=True)
                elif status=="conflict":
                    absorb(r,rejected=True)
                else:
                    capacity=True
            for r in page:
                absorb(r)
            if len(states)>MAX_KEYS:
                raise ValueError("Bookmark sync ledger capacity exceeded.")
            db.execute("UPDATE bookmark_sync_config SET cursor=? WHERE singleton=1",(cursor,))
            db.execute("DELETE FROM bookmark_sync_outbox WHERE singleton=1")
            conflicts=sum(v[2] is not None for v in states.values())
            return {"changed":changed,"conflicts":conflicts,"capacity":capacity,"more":more,
                    "sent":sum(status=="applied" for status,_ in outcomes),"blocked":plan.blocked}

    def conflicts(self):
        if not self.bookmarks.path.exists():
            return []
        with closing(self.bookmarks.connect()) as db,db:
            db.execute("BEGIN")
            if not self._config(db):
                return []
            local=self._locals(db);states=self._states(db)
            return [{"key":key,"remoteRevision":cr,"remote":remote,"local":local.get(key)}
                    for key,(_,_,cr,remote) in states.items() if cr is not None]

    def resolve(self,conflict,*,keep_local):
        if not isinstance(conflict,dict) or type(keep_local) is not bool:
            raise ValueError("Select a current bookmark conflict.")
        key=conflict["key"]
        with closing(self.bookmarks.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            cfg=self._config(db)
            if not cfg or not cfg["enabled"]:
                raise ValueError("Enable synchronization before resolving conflicts.")
            local=self._locals(db); states=self._states(db)
            _,_,cr,remote=states.get(key,(0,None,None,None))
            if cr is None or cr!=conflict["remoteRevision"] or remote!=conflict["remote"] or local.get(key)!=conflict["local"]:
                raise ValueError("Bookmark conflict changed. Refresh before resolving.")
            r={"key":key,"revision":cr,"row":remote}
            if not keep_local and not self._write_local(db,local,r):
                raise ValueError("Local bookmark library is full. Free space before downloading.")
            # Keep local explicitly rebases the local edit/delete against the
            # reviewed remote revision. The next upload still uses CAS.
            self._baseline(db,r)
            db.execute("UPDATE bookmark_sync_config SET generation=? WHERE singleton=1",(uuid4().hex,))
