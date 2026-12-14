"""Durable local-only reporting rehearsal. This database is NEVER a live outbox."""
from contextlib import closing,contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from datetime import datetime,timezone

from inventory import stamp
from navigation_observation import label

NAME=re.compile(r"Journal\.\d{4}-\d{2}-\d{2}T\d{6}\.\d+\.log\Z",re.I)
DIGEST=re.compile(r"[a-f0-9]{64}\Z")
MAX_ROWS=10000
MAX_BYTES=64*1024*1024
MAX_PAYLOAD=512*1024
KINDS={"activity","bgs","facility_visit","facility","market"}
SCHEMA=2


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode("ascii")).hexdigest()


def source_identity(value):
    if not isinstance(value,dict) or set(value)!={"file","offset","sha256"}:
        return None
    name,offset,h=value["file"],value["offset"],value["sha256"]
    if (not isinstance(name,str) or not NAME.fullmatch(name) or type(offset) is not int
            or not 0<=offset<2**63 or not isinstance(h,str) or not DIGEST.fullmatch(h)):
        return None
    return value


def scope_key(commander,directory):
    if not label(commander):
        raise ValueError("Commander missing")
    return digest([commander.strip().casefold(),str(Path(directory).resolve()).casefold()])


def records(snapshot):
    if (not isinstance(snapshot,dict) or snapshot.get("status")!="observed"
            or snapshot.get("unread") is not False or snapshot.get("historicalOnly") is not True):
        raise ValueError("Complete historical observation required")
    obs=snapshot.get("observation") or {}
    if not label(obs.get("commander")) or stamp(obs.get("timestamp")) is None:
        raise ValueError("Commander observation missing")
    activity=snapshot.get("activityPreview") or {}
    website=snapshot.get("websiteSnapshotPreview") or {}
    for value in (activity,website):
        if value and (value.get("historicalOnly") is not True or value.get("reportingEnabled") is not False
                or value.get("status")!="historical_preview"):
            raise ValueError("Unexpected preview contract")
    for row in activity.get("rows",[]):
        if row.get("contractStatus")=="shape_ready_historical_only":
            yield "activity",row.get("sourceIdentity"),row.get("offlineContractRow")
    for kind,payload in website.get("latest",{}).items():
        yield kind,website.get("sources",{}).get(kind),payload


class RehearsalQueue:
    def __init__(self,root):
        self.path=Path(root)/"report-rehearsal-v1.sqlite3"

    @contextmanager
    def transaction(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path,timeout=2,isolation_level=None)) as conn:
            conn.execute("PRAGMA busy_timeout=2000")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("BEGIN IMMEDIATE")
            try:
                version=conn.execute("PRAGMA user_version").fetchone()[0]
                if version==0:
                    if conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone():
                        raise ValueError("Unexpected rehearsal database schema")
                    conn.execute("""CREATE TABLE rehearsal (
                        id TEXT PRIMARY KEY, scope TEXT NOT NULL, kind TEXT NOT NULL,
                        source_hash TEXT NOT NULL, payload_hash TEXT NOT NULL, payload TEXT NOT NULL,
                        state TEXT NOT NULL CHECK(state IN ('pending','simulating','review','simulated')),
                        attempts INTEGER NOT NULL DEFAULT 0, conflict INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL)""")
                    conn.execute("CREATE INDEX rehearsal_scope_state ON rehearsal(scope,state)")
                    conn.execute("ALTER TABLE rehearsal ADD COLUMN next_attempt INTEGER NOT NULL DEFAULT 0")
                    conn.execute("ALTER TABLE rehearsal ADD COLUMN outcome TEXT NOT NULL DEFAULT ''")
                    conn.execute("PRAGMA user_version=2")
                elif version==1:
                    conn.execute("ALTER TABLE rehearsal ADD COLUMN next_attempt INTEGER NOT NULL DEFAULT 0")
                    conn.execute("ALTER TABLE rehearsal ADD COLUMN outcome TEXT NOT NULL DEFAULT ''")
                    conn.execute("PRAGMA user_version=2")
                elif version!=SCHEMA:
                    raise ValueError("Unsupported rehearsal database schema")
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise

    def stage(self,snapshot,directory):
        """Manual copy of bounded historical previews; never upload eligible."""
        rows=list(records(snapshot))
        if len(rows)>304:
            raise ValueError("Preview too large")
        scope=scope_key(snapshot["observation"]["commander"],directory)
        counts={"inserted":0,"duplicates":0,"conflicts":0,"skipped":0}
        with self.transaction() as conn:
            n,size=conn.execute("SELECT COUNT(*),COALESCE(SUM(length(payload)),0) FROM rehearsal").fetchone()
            for kind,source,payload in rows:
                source=source_identity(source)
                if kind not in KINDS or source is None or not isinstance(payload,dict) or stamp(payload.get("timestamp")) is None:
                    counts["skipped"]+=1
                    continue
                raw=canonical(payload)
                if len(raw)>MAX_PAYLOAD:
                    counts["skipped"]+=1
                    continue
                key=digest([scope,source["file"].casefold(),source["offset"],kind])
                ph=digest(payload)
                previous=conn.execute("SELECT source_hash,payload_hash,conflict FROM rehearsal WHERE id=?",(key,)).fetchone()
                if previous is not None:
                    if previous[:2]==(source["sha256"],ph) and not previous[2]:
                        counts["duplicates"]+=1
                    else:
                        conn.execute("UPDATE rehearsal SET conflict=1,state='review' WHERE id=?",(key,))
                        counts["conflicts"]+=1
                    continue
                if n>=MAX_ROWS or size+len(raw)>MAX_BYTES:
                    counts["skipped"]+=1
                    continue
                conn.execute("INSERT INTO rehearsal(id,scope,kind,source_hash,payload_hash,payload,state,created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (key,scope,kind,source["sha256"],ph,raw,"pending",datetime.now(timezone.utc).isoformat()))
                n+=1
                size+=len(raw)
                counts["inserted"]+=1
        return counts

    def recover(self,scope):
        """An interrupted simulated attempt is ambiguous; never auto-retry."""
        with self.transaction() as conn:
            return conn.execute("UPDATE rehearsal SET state='review' WHERE scope=? AND state='simulating'",(scope,)).rowcount

    def summary(self,scope):
        with self.transaction() as conn:
            counts=dict(conn.execute("SELECT state,COUNT(*) FROM rehearsal WHERE scope=? GROUP BY state",(scope,)))
            conflicts=conn.execute("SELECT COUNT(*) FROM rehearsal WHERE scope=? AND conflict=1",(scope,)).fetchone()[0]
        return {"historicalOnly":True,"reportingEnabled":False,"uploadEligible":False,
                "states":{k:counts.get(k,0) for k in ("pending","simulating","review","simulated")},
                "conflicts":conflicts}

    def begin_simulation(self,scope):
        # No production transport, token, or transferable live batch.
        with self.transaction() as conn:
            row=conn.execute("SELECT id FROM rehearsal WHERE scope=? AND state='pending' AND conflict=0 ORDER BY created_at,id LIMIT 1",(scope,)).fetchone()
            if row is None:
                return None
            conn.execute("UPDATE rehearsal SET state='simulating',attempts=attempts+1 WHERE id=?",(row[0],))
            return row[0]

    def finish_simulation(self,scope,key,outcome):
        if outcome not in ("simulated","not_attempted","uncertain"):
            raise ValueError("Invalid simulated outcome")
        state={"simulated":"simulated","not_attempted":"pending","uncertain":"review"}[outcome]
        with self.transaction() as conn:
            return conn.execute("UPDATE rehearsal SET state=? WHERE scope=? AND id=? AND state='simulating' AND conflict=0",
                                (state,scope,key)).rowcount==1


    def claim_delivery(self,scope,now):
        """Atomic claim of a single fixture report; attempt is a fencing value."""
        if type(now) is not int or now<0:
            raise ValueError("Invalid simulation clock")
        with self.transaction() as conn:
            row=conn.execute("SELECT id,kind,payload,payload_hash,attempts FROM rehearsal WHERE scope=? AND state='pending' AND conflict=0 AND next_attempt<=? ORDER BY created_at,id LIMIT 1",(scope,now)).fetchone()
            if row is None:
                return None
            key,kind,raw,ph,attempts=row
            try:
                payload=json.loads(raw)
                if digest(payload)!=ph or attempts>=5:
                    raise ValueError("Invalid stored payload or attempt cap")
            except (ValueError,TypeError,RecursionError):
                conn.execute("UPDATE rehearsal SET state='review',outcome='stored_report_unverified' WHERE id=?",(key,))
                return None
            conn.execute("UPDATE rehearsal SET state='simulating',attempts=attempts+1,outcome='' WHERE id=?",(key,))
            return {"id":key,"kind":kind,"payload":payload,"hash":ph,"attempt":attempts+1}

    def complete_delivery(self,scope,claim,decision,now):
        if type(now) is not int or now<0:
            raise ValueError("Invalid simulation clock")
        if decision.outcome not in ("review","simulated","deferred"):
            raise ValueError("Invalid delivery decision")
        deferred=decision.outcome=="deferred"
        if deferred and (type(decision.retry_after) is not int or not 5<=decision.retry_after<=3600 or claim["attempt"]>=5):
            raise ValueError("Invalid retry")
        state="pending" if deferred else decision.outcome
        next_attempt=now+decision.retry_after if deferred else 0
        with self.transaction() as conn:
            return conn.execute("""UPDATE rehearsal SET state=?,next_attempt=?,outcome=?
                WHERE scope=? AND id=? AND state='simulating' AND conflict=0 AND attempts=? AND payload_hash=?""",
                (state,next_attempt,decision.reason,scope,claim["id"],claim["attempt"],claim["hash"])).rowcount==1
