"""Explicit append-only reporting qualification boundary.

Separate from the historical rehearsal database. No credential or transport.
A local capture lock is NOT exclusive website reporting ownership.
"""
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
import sqlite3
import uuid
from hashlib import sha256

from inventory import stamp
from report_rehearsal import canonical,digest,scope_key,source_identity,MAX_PAYLOAD,MAX_ROWS,MAX_BYTES
from report_delivery import prepare
from lifecycle import InstanceLock


class CutoverCapture:
    def __init__(self,root,clock=None):
        self.root=Path(root)/"report-qualification"
        self.lock=InstanceLock(self.root)
        self.clock=clock or (lambda:datetime.now(timezone.utc))
        self.connection=None
        self.active=False
        self.run=None
        self.reason="not_armed"

    def arm(self,reader,snapshot):
        obs=snapshot.get("observation") or {}
        if (self.connection is not None or reader.activity is None
                or reader.activity.gap or snapshot.get("status")!="observed"
                or snapshot.get("unread") is not False or obs.get("shutdown_observed")
                or not obs.get("commander") or not obs.get("game_version")
                or reader.path is None or reader.partial_line or reader.discarding):
            raise ValueError("Complete named journal required")
        when=self.clock()
        observed=stamp(obs.get("timestamp"))
        if observed is None or observed>when:
            raise ValueError("Journal clock not verified")
        stat=reader.path.stat()
        if (stat.st_dev,stat.st_ino)!=reader.identity or stat.st_size!=reader.offset:
            raise ValueError("Journal changed; catch up again")
        if not self.lock.acquire():
            raise ValueError("Another qualification capture owns this local folder")
        try:
            self.connection=sqlite3.connect(self.root/"capture-v1.sqlite3",timeout=2,isolation_level=None)
            db=self.connection
            db.execute("PRAGMA synchronous=FULL")
            version=db.execute("PRAGMA user_version").fetchone()[0]
            if version==0:
                if db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone():
                    raise ValueError("Unknown capture schema")
                db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE runs (id TEXT PRIMARY KEY, scope TEXT NOT NULL,
                      boundary TEXT NOT NULL, initial_file TEXT NOT NULL, initial_offset INTEGER NOT NULL,
                      cursor_file TEXT NOT NULL,cursor_offset INTEGER NOT NULL,status TEXT NOT NULL);
                    CREATE TABLE reports (id TEXT PRIMARY KEY,run TEXT NOT NULL,kind TEXT NOT NULL,
                      file TEXT NOT NULL,offset INTEGER NOT NULL,source_hash TEXT NOT NULL,
                      payload_hash TEXT NOT NULL,payload TEXT NOT NULL);
                    PRAGMA user_version=1;
                    COMMIT;
                """)
            elif version!=1:
                raise ValueError("Unsupported capture schema")
            # An old process may have died; never silently resume its authority.
            db.execute("UPDATE runs SET status='interrupted_review' WHERE status='capturing'")
            self.scope=scope_key(obs["commander"],reader.directory)
            self._before_new_run(db)
            self.run=str(uuid.uuid4())
            self.commander=obs["commander"]
            self.boundary=when
            self.initial_file=self.file=reader.path.name
            self.initial_offset=self.offset=reader.offset
            self.identity=reader.identity
            self.segments={self.file:self.offset}
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?)",(self.run,self.scope,
                    when.isoformat(),self.file,self.offset,self.file,self.offset,"capturing"))
                self._record_new_run(db)
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
            self.active=True
            self.reason="capturing"
            reader.report_capture=self
        except BaseException:
            self.close()
            raise

    def _before_new_run(self,db):
        """Subclass may initialize/validate its separate storage while locked."""
        pass

    def _record_new_run(self,db):
        """Subclass may bind ownership atomically with the new capture boundary."""
        pass

    def halt(self,reason):
        if self.active:
            self.active=False
            self.reason=reason
            if self.connection is not None:
                self.connection.execute("UPDATE runs SET status=? WHERE id=?",(reason,self.run))

    def rotate(self,previous,offset,new,identity,continuous):
        if not self.active:
            return
        if not continuous or previous!=self.file or offset!=self.offset or len(self.segments)>=16:
            self.halt("journal_continuity_lost")
            return
        self.file,self.identity,self.offset=new,identity,0
        self.segments[new]=0
        self.connection.execute("UPDATE runs SET cursor_file=?,cursor_offset=0 WHERE id=?",(new,self.run))

    def _insert(self,kind,source,payload):
        source=source_identity(source)
        if source is None or source["file"] not in self.segments:
            raise ValueError("Source outside qualification boundary")
        if source["offset"]<self.segments[source["file"]]:
            return
        when=stamp(payload.get("timestamp"))
        if when is None or when<=self.boundary:
            return
        if when>self.clock():
            raise ValueError("Future report")
        # Verify existing endpoint size/shape, not delivery authorization.
        prepare(kind,payload)
        raw=canonical(payload)
        if len(raw)>MAX_PAYLOAD:
            raise ValueError("Capture payload limit")
        key=digest([self.scope,source["file"].casefold(),source["offset"],kind])
        ph=digest(payload)
        old=self.connection.execute("SELECT source_hash,payload_hash FROM reports WHERE id=?",(key,)).fetchone()
        if old:
            if old!=(source["sha256"],ph):
                raise ValueError("Conflicting occurrence")
            return
        self._ensure_capacity(len(raw))
        self.connection.execute("INSERT INTO reports VALUES(?,?,?,?,?,?,?,?)",
            (key,self.run,kind,source["file"],source["offset"],source["sha256"],ph,raw))

    def _capture_usage(self):
        return self.connection.execute("SELECT COUNT(*),COALESCE(SUM(length(payload)),0) FROM reports").fetchone()

    def _ensure_capacity(self,payload_size):
        n,size=self._capture_usage()
        if n>=MAX_ROWS or size+payload_size>MAX_BYTES:
            raise ValueError("Capture storage limit")

    def accept(self,commander,identity,source,end,event,shapes):
        if not self.active:
            return
        when=stamp(event.get("timestamp"))
        if commander!=self.commander:
            self.halt("journal_commander_changed")
            return
        if identity!=self.identity or source["file"]!=self.file or source["offset"]!=self.offset or end<=self.offset:
            self.halt("journal_cursor_changed")
            return
        if when is None:
            self.halt("journal_timestamp_invalid")
            return
        if when>self.clock():
            self.halt("journal_clock_ahead")
            return
        db=self.connection
        db.execute("BEGIN IMMEDIATE")
        try:
            for kind,origin,payload in shapes:
                if origin!=source:
                    raise ValueError("Unexpected report source")
                self._insert(kind,origin,payload)
            db.execute("UPDATE runs SET cursor_offset=? WHERE id=?",(end,self.run))
            db.execute("COMMIT")
            self.offset=end
        except (ValueError,TypeError,KeyError,sqlite3.Error):
            db.execute("ROLLBACK")
            self.halt("capture_review_required")
            return
        if event.get("event")=="Shutdown":
            self.halt("session_ended")

    def delayed_market(self,source,payload):
        if not self.active or source is None or source.get("file")!=self.file:
            return
        if source.get("offset",-1)>=self.offset:
            self.halt("market_scope_changed")
            return
        db=self.connection
        db.execute("BEGIN IMMEDIATE")
        try:
            self._insert("market",source,payload)
            db.execute("COMMIT")
        except (ValueError,TypeError,KeyError,sqlite3.Error):
            db.execute("ROLLBACK")
            self.halt("capture_review_required")

    def summary(self):
        count=0
        if self.connection is not None and self.run is not None:
            count=self.connection.execute("SELECT COUNT(*) FROM reports WHERE run=?",(self.run,)).fetchone()[0]
        return {"status":self.reason,"newReports":count,"reportingEnabled":False,
                "uploadEligible":False,"websiteOwnershipVerified":False}

    def close(self):
        try:
            self.halt("closed")
        finally:
            if self.connection is not None:
                self.connection.close()
                self.connection=None
            self.lock.close()
