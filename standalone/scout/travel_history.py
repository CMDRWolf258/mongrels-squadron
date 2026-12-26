"""Private, bounded visited-system catalogue for the Scout dashboard.

Only arrival observations qualify. No route waypoints, live authority,
telemetry exports, journal writes, or community/network lookups.
"""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import math
import sqlite3
import time

from activity_history import NAME, MAX_LINE, read_session
from mining_history import owner_key, folder_key
from navigation_observation import ARRIVALS, address, coordinates, label, timestamp
from route_recovery import instant, TACTICAL_NEARBY_LY, TACTICAL_NEARBY_LIMIT, TRAVEL_LIMIT

MAX_SYSTEMS=12000
MAX_TOTAL_SYSTEMS=48000
MAX_BACKFILL_SESSIONS=6
MAX_BACKFILL_FILES=12
MAX_BACKFILL_BYTES=12*1024*1024
MAX_DIRECTORY_ENTRIES=4096
MAX_BACKFILL_AGE=timedelta(days=90)
RETRY_SECONDS=30


def safe_visit(raw, cutoff):
    if not isinstance(raw,dict) or cutoff is None:
        return None
    sid=address(raw.get("address"))
    pos=coordinates(raw.get("coordinates"))
    name=label(raw.get("name"))
    at=instant(raw.get("observedAt"))
    if sid is None or pos is None or not name or at is None or at>cutoff or raw.get("arrival") not in ARRIVALS:
        return None
    # UTC-normalized ISO and epoch sort keys preserve exact temporal ordering.
    at=at.astimezone(timezone.utc)
    return {"address":sid,"name":name[:140],"coordinates":pos,"starClass":label(raw.get("starClass"))[:12],
            "observedAt":at.isoformat(),"arrival":raw["arrival"]}


class _VisitCollector:
    """Use the existing complete/stable historical journal verifier.
    Its context here is an independent collection of arrivals, never an activity baseline.
    """
    def __init__(self):
        self.gap=False
        self.eligible=False
        self.rows={}

    def observe(self,commander,event):
        kind=event.get("event")
        if kind=="LoadGame":
            self.eligible=event.get("GameMode") in ("Open","Solo","Group")
        if not self.eligible or kind not in ARRIVALS:
            return
        at=instant(event.get("timestamp"))
        row=safe_visit({"address":event.get("SystemAddress"),"name":event.get("StarSystem"),
            "coordinates":event.get("StarPos"),"starClass":event.get("StarClass"),
            "observedAt":event.get("timestamp"),"arrival":kind},at)
        if row is not None:
            prior=self.rows.pop(row["address"],None)
            if prior and not row["starClass"] and math.dist(prior["coordinates"],row["coordinates"])<=.05:
                row["starClass"]=prior["starClass"]
            self.rows[row["address"]]=row
            if len(self.rows)>MAX_SYSTEMS:
                del self.rows[next(iter(self.rows))]

    def context(self):
        return list(self.rows.values()) if self.eligible else None


def recover_visits(directory,current,commander,cutoff,previous,version_check):
    """At most six recent complete Live sessions, 12 files and 12 MiB;
    only a newer filename session triggers recovery, never a dashboard refresh.
    """
    match=NAME.fullmatch(current.name)
    if match is None or cutoff is None:
        return []
    groups={}
    try:
        for i,path in enumerate(directory.iterdir()):
            if i>=MAX_DIRECTORY_ENTRIES:
                return []
            m=NAME.fullmatch(path.name)
            if m is None or m[1]>=match[1] or (previous and m[1]<previous) or not path.is_file():
                continue
            part=int(m[2])
            group=groups.setdefault(m[1],{})
            group[part]=path if part not in group else None
    except OSError:
        return []
    rows={}
    remaining=MAX_BACKFILL_BYTES
    files=0
    for name in sorted(groups,reverse=True)[:MAX_BACKFILL_SESSIONS]:
        g=groups[name]
        if not g or max(g)>MAX_BACKFILL_FILES or set(g)!=set(range(1,max(g)+1)) or any(p is None for p in g.values()):
            continue
        parts=[g[j] for j in sorted(g)]
        if files+len(parts)>MAX_BACKFILL_FILES:
            continue
        try:
            size=sum(p.stat().st_size for p in parts)
            if size<=0 or size>remaining:
                continue
            # Count the attempted file budget even if the session is invalid.
            remaining-=size
            files+=len(parts)
            with parts[0].open("rb") as stream:
                line=stream.readline(MAX_LINE+1)
            if len(line)>MAX_LINE or not line.endswith(b"\n"):
                continue
            header=json.loads(line)
            version=header.get("gameversion") if isinstance(header,dict) else None
            if not version_check(version):
                continue
            # The same verifier as Activity History enforces exact commander,
            # contiguous parts, chronological records, stable files and Shutdown.
            recovered=read_session(parts,commander,version,None,cutoff,
                preview_factory=_VisitCollector,max_age=MAX_BACKFILL_AGE,max_bytes=size)
            if not isinstance(recovered,list):
                continue
            for row in recovered:
                old=rows.get(row["address"])
                if old is None or instant(row["observedAt"])>instant(old["observedAt"]):
                    rows[row["address"]]=row
        except (OSError,ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
            continue
    return sorted(rows.values(),key=lambda r:instant(r["observedAt"]),reverse=True)[:MAX_SYSTEMS]


class TravelHistory:
    def __init__(self,root,directory):
        self.path=Path(root)/"travel-history.sqlite3"
        self.directory=Path(directory)
        self.folder=folder_key(directory)
        self.cached_key=None
        self.cached_rows=[]
        self.write_key=None
        self.seed_key=None
        self.retry_at=0.0
        from map_browser import TravelBrowser
        self.browser=TravelBrowser(self)

    def _open(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        return sqlite3.connect(self.path,timeout=.15)

    @staticmethod
    def _schema(db):
        db.execute("""CREATE TABLE IF NOT EXISTS visits (
            owner TEXT NOT NULL, folder TEXT NOT NULL, address TEXT NOT NULL,
            name TEXT NOT NULL, x REAL NOT NULL, y REAL NOT NULL, z REAL NOT NULL,
            star_class TEXT NOT NULL, observed_at TEXT NOT NULL, seen REAL NOT NULL,
            PRIMARY KEY(owner,folder,address))""")
        db.execute("CREATE INDEX IF NOT EXISTS travel_scope_x ON visits(owner,folder,x)")
        db.execute("CREATE INDEX IF NOT EXISTS travel_seen ON visits(seen)")
        db.execute("CREATE INDEX IF NOT EXISTS travel_scope_seen ON visits(owner,folder,seen)")
        db.execute("""CREATE TABLE IF NOT EXISTS seed (
            owner TEXT NOT NULL, folder TEXT NOT NULL, session TEXT NOT NULL,
            PRIMARY KEY(owner,folder))""")
        db.execute("""CREATE TABLE IF NOT EXISTS map_bookmarks (
            owner TEXT NOT NULL, folder TEXT NOT NULL, kind TEXT NOT NULL,
            address TEXT NOT NULL, name TEXT NOT NULL, x REAL NOT NULL, y REAL NOT NULL, z REAL NOT NULL,
            star_class TEXT NOT NULL, observed_at TEXT NOT NULL, updated REAL NOT NULL,
            PRIMARY KEY(owner,folder,kind))""")

    @staticmethod
    def _save(db,owner,folder,rows):
        if not rows:
            return
        values=[(owner,folder,r["address"],r["name"],*r["coordinates"],r["starClass"],r["observedAt"],
                 instant(r["observedAt"]).timestamp()) for r in rows]
        # A replay can never replace a newer visit. Preserve a previously
        # observed class only at the same system identity and coordinates.
        db.executemany("""INSERT INTO visits VALUES (?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(owner,folder,address) DO UPDATE SET
                name=excluded.name,x=excluded.x,y=excluded.y,z=excluded.z,
                star_class=CASE WHEN excluded.star_class<>'' THEN excluded.star_class
                    WHEN lower(visits.name)=lower(excluded.name)
                    AND ((visits.x-excluded.x)*(visits.x-excluded.x)+(visits.y-excluded.y)*(visits.y-excluded.y)
                         +(visits.z-excluded.z)*(visits.z-excluded.z))<=.0025 THEN visits.star_class ELSE '' END,
                observed_at=excluded.observed_at,seen=excluded.seen
            WHERE excluded.seen>=visits.seen""",values)
        db.execute("""DELETE FROM visits WHERE rowid IN
            (SELECT rowid FROM visits WHERE owner=? AND folder=? ORDER BY seen DESC,rowid DESC LIMIT -1 OFFSET ?)""",
            (owner,folder,MAX_SYSTEMS))
        db.execute("""DELETE FROM visits WHERE rowid IN
            (SELECT rowid FROM visits ORDER BY seen DESC,rowid DESC LIMIT -1 OFFSET ?)""",(MAX_TOTAL_SYSTEMS,))

    def update(self,commander,current_path,system,visits,observed_at,version_check):
        """Called on the reader worker only, after complete qualified observation.
        Skip disk entirely on an unchanged sample. Fail closed on corrupt/locked storage.
        """
        empty={"status":"unavailable","nearby":[]}
        owner=owner_key(commander)
        session=NAME.fullmatch(current_path.name) if current_path is not None else None
        at=instant(observed_at)
        if not owner or session is None or at is None or not isinstance(system,dict) or not isinstance(visits,list) or not 0<len(visits)<=TRAVEL_LIMIT:
            return empty
        loc=instant(system.get("observedAt"))
        pos=coordinates(system.get("coordinates"))
        mid=address(system.get("address"))
        name=label(system.get("name"))
        if loc is None or loc>at or pos is None or mid is None or not name:
            return empty
        rows=[safe_visit(row,loc) for row in visits]
        if any(r is None for r in rows):
            return empty
        latest=rows[-1]
        if (latest["address"]!=mid or latest["name"].casefold()!=name[:140].casefold()
                or instant(latest["observedAt"])!=loc or math.dist(latest["coordinates"],pos)>.05):
            return empty
        scope=(owner,self.folder)
        seedkey=(*scope,session[1])
        writekey=(seedkey,tuple((r["address"],r["observedAt"],r["starClass"]) for r in rows))
        querykey=(seedkey,mid,tuple(pos),loc.isoformat(),writekey)
        if querykey==self.cached_key and self.seed_key==seedkey and self.write_key==writekey:
            return {"status":"ready","nearby":list(self.cached_rows)}
        if time.monotonic()<self.retry_at:
            return {"status":"storage_warning","nearby":[]}
        try:
            # Read the seed boundary before scanning; never hold a write
            # transaction open while inspecting older journal files.
            with closing(self._open()) as db,db:
                self._schema(db)
                previous=db.execute("SELECT session FROM seed WHERE owner=? AND folder=?",scope).fetchone()
            previous=previous[0] if previous else ""
            needs_seed=self.seed_key!=seedkey and (not previous or previous<session[1])
            recovered=recover_visits(self.directory,current_path,commander,loc,previous,version_check) if needs_seed else []
            with closing(self._open()) as db,db:
                if needs_seed:
                    self._save(db,*scope,recovered)
                    db.execute("""INSERT INTO seed VALUES(?,?,?) ON CONFLICT(owner,folder)
                        DO UPDATE SET session=excluded.session WHERE excluded.session>seed.session""",(*scope,session[1]))
                if self.write_key!=writekey:
                    self._save(db,*scope,rows)
                x,y,z=pos
                r=TACTICAL_NEARBY_LY
                # Query true 3D distance and cap before the render boundary.
                result=db.execute("""SELECT address,name,x,y,z,star_class,observed_at,
                    ((x-?)*(x-?)+(y-?)*(y-?)+(z-?)*(z-?)) AS distance2
                    FROM visits WHERE owner=? AND folder=? AND address<>? AND seen<=?
                    AND x BETWEEN ? AND ? AND y BETWEEN ? AND ? AND z BETWEEN ? AND ?
                    AND distance2<=? ORDER BY distance2,seen DESC,address LIMIT ?""",
                    (x,x,y,y,z,z,*scope,mid,loc.timestamp(),x-r,x+r,y-r,y+r,z-r,z+r,r*r,TACTICAL_NEARBY_LIMIT)).fetchall()
            nearby=[]
            for sid,n,a,b,c,cls,when,_ in result:
                row=safe_visit({"address":sid,"name":n,"coordinates":[a,b,c],"starClass":cls,
                    "observedAt":when,"arrival":"Location"},loc)
                if row is not None:
                    nearby.append(row)
            self.seed_key,self.write_key,self.cached_key,self.cached_rows=seedkey,writekey,querykey,nearby
            return {"status":"ready","nearby":list(nearby)}
        except (sqlite3.Error,OSError,ValueError,TypeError,OverflowError):
            self.retry_at=time.monotonic()+RETRY_SECONDS
            self.cached_key=None
            return {"status":"storage_warning","nearby":[]}
