"""Private travel-catalogue browser. No game commands, network or raw IDs."""
from contextlib import closing
from copy import deepcopy
from datetime import datetime,timezone
import json
import re
import secrets
import sqlite3
from time import monotonic

from navigation_observation import address,coordinates,label
from route_recovery import instant
from mining_history import owner_key

MAX_WIRE=2048
MAX_RESULTS=20
SCOPE=re.compile(r"[0-9a-f]{32}\Z")
KINDS=("search","set_home","set_hq","clear_home","clear_hq")

def clean_text(v,limit=140):
    if not isinstance(v,str) or len(v)>limit or any(ord(c)<32 or ord(c)==127 for c in v):return None
    return v.strip()

def validate_request(value):
    if not isinstance(value,dict):raise ValueError("invalid map request")
    kind=value.get("kind");scope=value.get("scope");seq=value.get("sequence")
    if (kind not in KINDS or not isinstance(scope,str) or not SCOPE.fullmatch(scope)
            or type(seq) is not int or not 0<seq<=9007199254740991):
        raise ValueError("invalid map request")
    common={"kind":kind,"scope":scope,"sequence":seq}
    if kind=="search":
        query=clean_text(value.get("query"))
        if set(value)!=set(common)|{"query"} or query is None or 0<len(query)<2:raise ValueError("invalid map search")
        return {**common,"query":query}
    if kind.startswith("set_"):
        name=clean_text(value.get("name"));pos=coordinates(value.get("coordinates"))
        if set(value)!=set(common)|{"name","coordinates"} or not name or pos is None:raise ValueError("invalid map bookmark")
        return {**common,"name":name,"coordinates":pos}
    if set(value)!=set(common):raise ValueError("invalid map clear")
    return common

def encode_request(value):
    raw=b"map:"+json.dumps(validate_request(value),ensure_ascii=True,separators=(",",":"),allow_nan=False).encode("ascii")+b"\n"
    if len(raw)>MAX_WIRE:raise ValueError("map request too large")
    return raw

def decode_request(raw):
    if len(raw)>MAX_WIRE or not raw.startswith(b"map:") or not raw.endswith(b"\n"):raise ValueError("invalid map framing")
    return validate_request(json.loads(raw[4:-1].decode("ascii")))

class MapGate:
    def __init__(self,clock=monotonic):
        self.clock,self.last=clock,None
    def accept(self,request):
        validate_request(request)
        now=self.clock()
        if self.last is not None and now-self.last<.4:return False
        self.last=now
        return True

def empty():
    return {"status":"unavailable","scope":None,"sequence":0,"query":"","rows":[],"more":False,"bookmarks":{},"result":None}

def record(row,cutoff):
    from travel_history import safe_visit
    if not isinstance(row,(list,tuple)) or len(row)!=7:return None
    a,n,x,y,z,cls,seen=row
    return safe_visit({"address":a,"name":n,"coordinates":[x,y,z],"starClass":cls,"observedAt":seen,"arrival":"Location"},cutoff)

class TravelBrowser:
    def __init__(self,history,clock=monotonic):
        self.history=history
        self.clock=clock
        self.identity=None
        self.key=None
        self.state=empty()
        self.retry_at=0.
    def invalidate(self):
        self.identity=self.key=None
        self.state=empty()
    def _bookmarks(self,db,scope,cutoff):
        rows=db.execute("""SELECT b.kind,b.address,
            COALESCE(v.name,b.name),COALESCE(v.x,b.x),COALESCE(v.y,b.y),COALESCE(v.z,b.z),
            COALESCE(v.star_class,b.star_class),COALESCE(v.observed_at,b.observed_at)
            FROM map_bookmarks b LEFT JOIN visits v ON
            v.owner=b.owner AND v.folder=b.folder AND v.address=b.address AND v.seen<=?
            WHERE b.owner=? AND b.folder=?""",(cutoff.timestamp(),*scope)).fetchall()
        return {r[0]:point for r in rows if r[0] in ("home","hq") and (point:=record(r[1:],cutoff))}

    def _search(self,db,scope,query,cutoff):
        if not query:return [],False
        db.create_function("map_casefold",1,lambda s:s.casefold() if isinstance(s,str) else "")
        q=query.casefold()
        rows=db.execute("""SELECT address,name,x,y,z,star_class,observed_at FROM visits
            WHERE owner=? AND folder=? AND seen<=? AND instr(map_casefold(name),?)>0
            ORDER BY (map_casefold(name)=?) DESC,(instr(map_casefold(name),?)=1) DESC,seen DESC,address LIMIT ?""",
            (*scope,cutoff.timestamp(),q,q,q,MAX_RESULTS+1)).fetchall()
        return [p for r in rows[:MAX_RESULTS] if (p:=record(r,cutoff))],len(rows)>MAX_RESULTS

    def _set(self,db,scope,request,cutoff):
        # Names and coordinates are supplied by the read-only map. Resolve to
        # exactly one already-observed catalogue identity, never arbitrary IDs.
        pos=request["coordinates"];name=request["name"]
        rows=db.execute("""SELECT address,name,x,y,z,star_class,observed_at FROM visits
             WHERE owner=? AND folder=? AND x=? AND y=? AND z=? AND seen<=? AND name=? COLLATE NOCASE LIMIT 2""",
             (*scope,*pos,cutoff.timestamp(),name)).fetchall()
        if len(rows)!=1 or record(rows[0],cutoff) is None or rows[0][1].casefold()!=name.casefold():return False
        point=record(rows[0],cutoff)
        db.execute("""INSERT INTO map_bookmarks VALUES(?,?,?,?,?,?,?,?,?,?,?)
             ON CONFLICT(owner,folder,kind) DO UPDATE SET address=excluded.address,name=excluded.name,
             x=excluded.x,y=excluded.y,z=excluded.z,star_class=excluded.star_class,observed_at=excluded.observed_at,updated=excluded.updated""",
             (*scope,request["kind"][4:],point["address"],point["name"],*point["coordinates"],point["starClass"],point["observedAt"],datetime.now(timezone.utc).timestamp()))
        db.execute("""DELETE FROM map_bookmarks WHERE rowid IN
             (SELECT rowid FROM map_bookmarks ORDER BY updated DESC,rowid DESC LIMIT -1 OFFSET 4096)""")
        return True

    def view(self,commander,system,history,request=None):
        owner=owner_key(commander)
        loc=instant(system.get("observedAt")) if isinstance(system,dict) else None
        if not owner or loc is None or not isinstance(history,dict) or history.get("status")!="ready" or self.history.seed_key is None:
            self.invalidate();return deepcopy(self.state)
        scope=(owner,self.history.folder);identity=(*scope,self.history.seed_key)
        if self.history.seed_key[:2]!=scope:
            self.invalidate();return deepcopy(self.state)
        if identity!=self.identity:
            self.invalidate();self.identity=identity
            self.state={**empty(),"status":"ready","scope":secrets.token_hex(16)}
        if self.clock()<self.retry_at:return empty()
        if request is not None:
            try:request=validate_request(request)
            except (ValueError,TypeError):request=None
            if request is not None and request["scope"]!=self.state["scope"]:request=None
        key=self.history.cached_key
        if key==self.key and request is None:return deepcopy(self.state)
        try:
            with closing(self.history._open()) as db,db:
                self.history._schema(db)
                if request:
                    kind=request["kind"]
                    ok=True
                    if kind=="search":self.state["query"]=request["query"]
                    elif kind.startswith("set_"):ok=self._set(db,scope,request,loc)
                    else:db.execute("DELETE FROM map_bookmarks WHERE owner=? AND folder=? AND kind=?",(*scope,kind[6:]))
                    self.state["sequence"]=request["sequence"]
                    self.state["result"]="ok" if ok else "not_visited"
                self.state["bookmarks"]=self._bookmarks(db,scope,loc)
                self.state["rows"],self.state["more"]=self._search(db,scope,self.state["query"],loc)
            self.key=key
            return deepcopy(self.state)
        except (sqlite3.Error,OSError,ValueError,TypeError,OverflowError):
            self.invalidate();self.retry_at=self.clock()+30.
            return deepcopy(self.state)

def project(value,observed_at):
    """Only compact marker geometry, visit dates and an opaque session token."""
    from travel_history import safe_visit
    if not isinstance(value,dict) or value.get("status")!="ready":return None
    scope=value.get("scope");seq=value.get("sequence");query=clean_text(value.get("query"))
    cutoff=instant(observed_at)
    if not isinstance(scope,str) or not SCOPE.fullmatch(scope) or type(seq) is not int or not 0<=seq<=9007199254740991 or query is None or cutoff is None:return None
    rows=value.get("rows");bookmarks=value.get("bookmarks")
    if not isinstance(rows,list) or len(rows)>MAX_RESULTS or not isinstance(bookmarks,dict) or set(bookmarks)-{"home","hq"}:return None
    def point(raw):
        row=safe_visit(raw,cutoff)
        if row is None:return None
        return {"name":row["name"],"coordinates":row["coordinates"],"starClass":row["starClass"],
                "lastVisited":row["observedAt"],"historical":True,"arrival":"Location"}
    return {"scope":scope,"sequence":seq,"query":query,"rows":[p for r in rows if (p:=point(r))],
        "more":value.get("more") is True,"bookmarks":{k:p for k,r in bookmarks.items() if (p:=point(r))},
        "result":value.get("result") if value.get("result") in ("ok","not_visited") else None}
