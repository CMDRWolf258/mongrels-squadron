"""Commander-local courses and revision-scoped practice records.

Course records are snapshots, never links to mutable navigation targets. This
module cannot move a ship, plot a route, or access the network.
"""
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
import json
import math
import sqlite3

from navigation_observation import address
from personal_bookmarks import clean, owner_key, ID

MAX_COURSES=100
MAX_CHECKPOINTS=64
AIRCRAFT=("Ship","Fighter")
VEHICLES=(*AIRCRAFT,"SRV")
LAYOUTS=("Point-to-point","Circuit")
DEFAULT_RADIUS=50
FIELDS={"name","vehicle","layout","laps","notes","checkpoints"}
IDENTITY={"system","systemAddress","body","planetRadius"}
CHECKPOINT={"id","name","latitude","longitude","radius"}
HEIGHT_FIELDS={"altitude","altitudeDatum"}
ALTITUDE_DATUMS=("terrain","radius")


def number(value,minimum,maximum):
    if type(value) not in (int,float) or not minimum<=value<=maximum or not math.isfinite(value):
        raise ValueError("Enter a finite number in the supported range.")
    return float(value)


def identity(value):
    if not isinstance(value,dict) or not IDENTITY<=set(value):
        raise ValueError("A verified body identity is required.")
    system=clean(value["system"],160,required=True)
    body=clean(value["body"],160,required=True)
    sid=address(value["systemAddress"])
    if sid is None or not body.casefold().startswith(system.casefold()+" "):
        raise ValueError("A full body name in the verified system is required.")
    radius=value["planetRadius"]
    if radius is not None:radius=number(radius,1,1e9)
    return {"system":system,"systemAddress":sid,"body":body,"planetRadius":radius}


def same_body(left,right):
    return (left["systemAddress"],left["system"].casefold(),left["body"].casefold())==(
        right["systemAddress"],right["system"].casefold(),right["body"].casefold())


def checkpoint(value):
    if not isinstance(value,dict) or set(value) not in (CHECKPOINT,CHECKPOINT|HEIGHT_FIELDS) or not isinstance(value["id"],str) or not ID.fullmatch(value["id"]):
        raise ValueError("Invalid course checkpoint.")
    lat=number(value["latitude"],-90,90)
    lon=number(value["longitude"],-180,180)
    result={"id":value["id"],"name":clean(value["name"],60),"latitude":lat or 0.,
            "longitude":(-180. if lon==180 else lon or 0.),"radius":number(value["radius"],1,10000)}
    if HEIGHT_FIELDS<=set(value):
        datum=value["altitudeDatum"]
        if datum not in ALTITUDE_DATUMS:raise ValueError("Choose an altitude reference.")
        result.update(altitude=number(value["altitude"],-1e9,1e9),altitudeDatum=datum)
    return result


def new_checkpoint(name,latitude,longitude,radius=DEFAULT_RADIUS,ident=None,*,altitude=None,datum=None):
    row={"id":ident if ident is not None else uuid4().hex,"name":name,
         "latitude":latitude,"longitude":longitude,"radius":radius}
    if altitude is not None or datum is not None:row.update(altitude=altitude,altitudeDatum=datum)
    return checkpoint(row)


def angular_distance(a,b):
    """Shortest great-circle angle, including pole/antimeridian crossings."""
    p1,p2=math.radians(a["latitude"]),math.radians(b["latitude"])
    dl=math.radians(math.remainder(b["longitude"]-a["longitude"],360))
    h=math.sin((p2-p1)/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*math.asin(math.sqrt(max(0.,min(1.,h))))


def normalize(fields):
    if not isinstance(fields,dict) or set(fields)!=FIELDS:
        raise ValueError("Invalid course fields.")
    name=clean(fields["name"],100,required=True)
    vehicle,layout=fields["vehicle"],fields["layout"]
    laps=fields["laps"]
    if vehicle not in VEHICLES or layout not in LAYOUTS or type(laps) is not int or not 1<=laps<=50 or layout=="Point-to-point" and laps!=1:
        raise ValueError("Choose a vehicle and layout; point-to-point has one lap.")
    raw=fields["checkpoints"]
    if not isinstance(raw,list) or len(raw)>MAX_CHECKPOINTS:
        raise ValueError("Courses support up to 64 checkpoints.")
    rows=[checkpoint(r) for r in raw]
    if len({r["id"] for r in rows})!=len(rows):
        raise ValueError("Duplicate checkpoint ID.")
    pairs=list(zip(rows,rows[1:]))
    if layout=="Circuit" and len(rows)>1:pairs.append((rows[-1],rows[0]))
    if any(angular_distance(a,b)<=1e-12 for a,b in pairs):
        raise ValueError("Consecutive checkpoints cannot occupy the same position. Circuit closure is automatic.")
    return {"name":name,"vehicle":vehicle,"layout":layout,"laps":laps,"notes":clean(fields["notes"],500,multiline=True),"checkpoints":rows}


def preview(course):
    rows=course["checkpoints"];radius=course["planetRadius"]
    legs=[(a,b) for a,b in zip(rows,rows[1:])]
    circuit=course["layout"]=="Circuit"
    if circuit and len(rows)>1:legs.append((rows[-1],rows[0]))
    distances=[angular_distance(a,b)*radius for a,b in legs] if radius is not None else None
    overlaps=[i+1 for i,(a,b) in enumerate(legs) if distances is not None and distances[i]<=a["radius"]+b["radius"]]
    needed=3 if circuit else 2
    return {"ready":len(rows)>=needed,"minimum":needed,"legs":distances,
            "lapDistance":sum(distances) if distances is not None else None,
            "totalDistance":sum(distances)*course["laps"] if distances is not None else None,
            "overlapLegs":overlaps}


def qualified_fix(state,age,commander,now=None):
    """Strict live race sample; never authorize a crossing from an old report."""
    return _surface_fix(state,age,commander,now,authoring=False)


def authoring_fix(state,age,commander,now=None):
    """Latest directly read report for explicit course authoring only.

    The bridge must independently prove the current journal/body fence.
    Status.json is change-driven; a stationary ship may not update it every
    five seconds. The editor surfaces observation age, not a live claim.
    """
    return _surface_fix(state,age,commander,now,authoring=True)


def _surface_fix(state,age,commander,now,*,authoring):
    """Accept only direct bridge data, never held display data.

    Do not infer a latitude, longitude, body, or radius from a bookmark, old
    fix, renderer, or journal body name. No altitude datum is asserted yet.
    """
    try:
        if (not isinstance(state,dict) or type(age) not in (int,float) or not 0<=age<=5
                or not isinstance(commander,str) or not commander or not isinstance(state.get("commander"),str)
                or state["commander"].casefold()!=commander.casefold()
                or not isinstance(state.get("sessionId"),str) or not state["sessionId"]
                or (state.get("surfaceRead") or {}).get("state")!="live"):
            return None
        raw=state.get("surfaceMining")
        system=state.get("system")
        if (not isinstance(raw,dict) or not isinstance(system,dict) or raw.get("hasLatLong") is not True
                or address(raw.get("systemAddress"))!=address(system.get("address"))):
            return None
        stamp=raw.get("surfaceObservedAt")
        if not isinstance(stamp,str) or len(stamp)>64:return None
        observed=datetime.fromisoformat(stamp.replace("Z","+00:00"))
        now=now or datetime.now(timezone.utc)
        if observed.tzinfo is None:return None
        reported_age=(now-observed).total_seconds()
        if reported_age<0 or (not authoring and reported_age>5):return None
        scope=identity({"system":system.get("name"),"systemAddress":system.get("address"),
                        "body":raw.get("bodyName"),"planetRadius":raw.get("planetRadius")})
        lat=number(raw.get("latitude"),-90,90);lon=number(raw.get("longitude"),-180,180)
        return {**scope,"latitude":lat,"longitude":lon}
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return None


def capture_checkpoint(course,fix,name,radius):
    if not fix or not same_body(identity(course),identity(fix)):
        raise ValueError("Capture requires a fresh fix on this exact course body.")
    prior,actual=course["planetRadius"],fix["planetRadius"]
    if prior is not None and actual is not None and abs(prior-actual)>max(1.,prior*1e-6):
        raise ValueError("Planet radius differs from the saved course.")
    return new_checkpoint(name,fix["latitude"],fix["longitude"],radius,
                          altitude=fix.get("altitude"),datum=fix.get("altitudeDatum"))


def serialize(record):
    return json.dumps(record,ensure_ascii=True,separators=(",",":"),allow_nan=False)


class RaceCourseStore:
    """Bounded SQLite library, separate from bookmarks and HUD destinations."""
    def __init__(self,root,commander):
        self.path=Path(root)/"race-courses"/(owner_key(commander)+".sqlite3")

    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=.25)
        try:
            version=db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0,1,2):raise ValueError("Unsupported race course library version.")
            if version<2:
                with db:
                    db.execute("CREATE TABLE IF NOT EXISTS courses (id TEXT PRIMARY KEY, revision TEXT NOT NULL, payload TEXT NOT NULL)")
                    db.execute("CREATE TABLE IF NOT EXISTS bests (id TEXT PRIMARY KEY, revision TEXT NOT NULL, seconds REAL NOT NULL)")
                    db.execute("PRAGMA user_version=2")
            return db
        except BaseException:
            db.close();raise

    @staticmethod
    def _row(raw):
        if raw is None:return None
        ident,revision,data=raw
        if not ID.fullmatch(ident) or not ID.fullmatch(revision):
            raise ValueError("Invalid course library record.")
        payload=json.loads(data)
        if not isinstance(payload,dict) or set(payload)!=IDENTITY|FIELDS:
            raise ValueError("Invalid course library record.")
        return {"id":ident,"revision":revision,**identity(payload),**normalize({k:payload[k] for k in FIELDS})}

    def list(self):
        if not self.path.exists():return []
        with closing(self.connect()) as db:
            rows=db.execute("SELECT id,revision,payload FROM courses LIMIT ?",(MAX_COURSES+1,)).fetchall()
        if len(rows)>MAX_COURSES:raise ValueError("Course library exceeds its supported size.")
        return sorted((self._row(r) for r in rows),key=lambda c:(c["name"].casefold(),c["body"].casefold(),c["id"]))

    def save(self,fields,*,body_fix=None,ident=None,revision=None,radius_evidence=None):
        values=normalize(fields)
        if ident is None and revision is not None:raise ValueError("Invalid course selection.")
        if ident is not None and (not isinstance(ident,str) or not ID.fullmatch(ident) or not isinstance(revision,str) or not ID.fullmatch(revision)):
            raise ValueError("Invalid course selection.")
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if ident is None:
                scope=identity(body_fix)
                if db.execute("SELECT count(*) FROM courses").fetchone()[0]>=MAX_COURSES:
                    raise ValueError("Course library is full.")
                ident=uuid4().hex
            else:
                old=self._row(db.execute("SELECT id,revision,payload FROM courses WHERE id=?",(ident,)).fetchone())
                if old is None or old["revision"]!=revision:
                    raise ValueError("Course changed. Reopen before saving.")
                scope=identity(old)
            if radius_evidence is not None:
                actual=identity(radius_evidence)
                if not same_body(scope,actual):raise ValueError("Radius evidence belongs to another body.")
                r=actual["planetRadius"]
                if r is not None:
                    prior=scope["planetRadius"]
                    if prior is not None and abs(r-prior)>max(1.,prior*1e-6):
                        raise ValueError("Planet radius differs from the saved course.")
                    if prior is None:scope["planetRadius"]=r
            if revision is not None and {**scope,**values}=={k:old[k] for k in IDENTITY|FIELDS}:return old
            token=uuid4().hex
            payload=serialize({**scope,**values})
            db.execute("INSERT INTO courses VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,payload=excluded.payload",
                       (ident,token,payload))
            db.execute("DELETE FROM bests WHERE id=?",(ident,))
        return self._row((ident,token,payload))

    def delete(self,ident,revision):
        if not isinstance(ident,str) or not ID.fullmatch(ident) or not isinstance(revision,str) or not ID.fullmatch(revision):
            raise ValueError("Invalid course selection.")
        with closing(self.connect()) as db,db:
            if db.execute("DELETE FROM courses WHERE id=? AND revision=?",(ident,revision)).rowcount!=1:
                raise ValueError("Course changed. Reopen before deleting.")
            db.execute("DELETE FROM bests WHERE id=?",(ident,))

    def best(self,ident,revision):
        if not self.path.exists():return None
        with closing(self.connect()) as db:
            row=db.execute("SELECT seconds FROM bests WHERE id=? AND revision=?",(ident,revision)).fetchone()
        return number(row[0],.000001,86400) if row else None

    def record_best(self,ident,revision,seconds):
        seconds=number(seconds,.000001,86400)
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM courses WHERE id=? AND revision=?",(ident,revision)).fetchone() is None:
                raise ValueError("Course changed; practice time not saved.")
            db.execute("INSERT INTO bests VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,seconds=MIN(seconds,excluded.seconds)",
                       (ident,revision,seconds))
            return db.execute("SELECT seconds FROM bests WHERE id=?",(ident,)).fetchone()[0]
