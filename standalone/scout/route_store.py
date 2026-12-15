"""Local bounded Route Director checkpoint and completion attempt ledger.

Never contains credentials. Completion intent is committed before a request;
an interrupted intent is not retried automatically.
"""
from pathlib import Path
from contextlib import closing
import sqlite3
import json
from hashlib import sha256

def route_key(scope,route):
    return sha256(json.dumps([scope,route],sort_keys=True,ensure_ascii=True,
        separators=(",",":"),allow_nan=False).encode("ascii")).hexdigest()

class RouteStore:
    def __init__(self,root):
        self.path=Path(root)/"route-progress-v1.sqlite3"

    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=.25)
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("""CREATE TABLE IF NOT EXISTS checkpoint (
                key TEXT PRIMARY KEY,idx INTEGER NOT NULL,arrived TEXT NOT NULL,
                system TEXT NOT NULL,observed TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS completion (
                key TEXT PRIMARY KEY,state TEXT NOT NULL)""")
            db.commit()
            return db
        except BaseException:
            db.close()
            raise

    def load(self,key):
        try:
            if not self.path.is_file():
                return None
            with closing(self.connect()) as db:
                return db.execute("SELECT idx,arrived,system,observed FROM checkpoint WHERE key=?",(key,)).fetchone()
        except (OSError,sqlite3.Error):
            return None

    def save(self,key,index,arrived,system,observed):
        try:
            with closing(self.connect()) as db,db:
                # Only the most recent route progress is needed; completion
                # attempts have their own independent, non-evicting ledger.
                db.execute("DELETE FROM checkpoint WHERE key!=?",(key,))
                db.execute("INSERT OR REPLACE INTO checkpoint VALUES(?,?,?,?,?)",
                    (key,index,arrived,system,observed))
            return True
        except (OSError,sqlite3.Error):
            return False

    def completion(self,key):
        try:
            if not self.path.is_file():
                return None
            with closing(self.connect()) as db:
                row=db.execute("SELECT state FROM completion WHERE key=?",(key,)).fetchone()
                return row[0] if row else None
        except (OSError,sqlite3.Error):
            return "unavailable"

    def claim(self,key):
        try:
            with closing(self.connect()) as db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT COUNT(*) FROM completion").fetchone()[0]>=2048:
                    return False
                changed=db.execute("INSERT OR IGNORE INTO completion VALUES(?,'attempted')",(key,)).rowcount
                db.commit()
                return changed==1
        except (OSError,sqlite3.Error):
            return False

    def resolve(self,key,state):
        if state not in ("confirmed","review"):
            return
        try:
            with closing(self.connect()) as db,db:
                db.execute("UPDATE completion SET state=? WHERE key=? AND state='attempted'",(state,key))
        except (OSError,sqlite3.Error):
            pass
