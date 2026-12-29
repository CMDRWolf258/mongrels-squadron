"""Bounded, owner-local personal bookmark projection for the Scout galactic map.

The native bookmark store is the sole writer; there is no route or network
authority here. Coordinates are only shown when a saved record has an exact
journal system ID and captured coordinates.
"""
import json
import math
import sqlite3
from time import monotonic

from navigation_observation import address,coordinates
from personal_bookmarks import BookmarkStore,MAX_BOOKMARKS,clean,matches

PAGE_SIZE=10
NEARBY_LIMIT=32
NEARBY_LY=100.0
MAX_VIEW=16000
ERRORS=(OSError,sqlite3.Error,ValueError,TypeError,OverflowError,RecursionError)


def unavailable(status="unavailable"):
    return {"status":status,"query":"","page":0,"total":0,"matched":0,"mapped":0,
            "rows":[],"points":[],"moreNearby":False}


def _position(row):
    return coordinates(row.get("coordinates")) if address(row.get("address")) else None


def _key(name,pos):
    return name.casefold(),tuple(pos)


def _group(rows):
    points={}
    for row in rows:
        pos=_position(row)
        if pos is None:
            continue
        key=_key(row["system"],pos)
        point=points.setdefault(key,{"name":row["system"],"coordinates":pos,"count":0,"favorite":False})
        point["count"]+=1
        point["favorite"]=point["favorite"] or row["favorite"]
    return points


def _row(row):
    return {"name":row["name"],"system":row["system"],"body":row["body"],
            "category":row["category"],"favorite":row["favorite"],"coordinates":_position(row)}


class PersonalBookmarkMap:
    """Cache the existing bookmark DB on the journal worker, not in the WebView."""
    def __init__(self,root,clock=monotonic):
        self.root=root
        self.clock=clock
        self.invalidate()

    def invalidate(self):
        self.owner=None
        self.signature=None
        self.rows=None
        self.checked_at=None
        self.view_key=None
        self.cached_view=None
        self.retry_at=0.

    def _load(self,commander):
        store=BookmarkStore(self.root,commander)
        if self.owner!=store.path:
            self.invalidate()
            self.owner=store.path
        if self.clock()<self.retry_at:return None
        try:
            st=store.path.stat()
            signature=(st.st_mtime_ns,st.st_ctime_ns,st.st_size,st.st_ino)
        except FileNotFoundError:
            signature=()
        now=self.clock()
        if self.rows is None or signature!=self.signature or self.checked_at is None or now-self.checked_at>=10:
            self.rows=store.list()
            self.signature=signature
            self.checked_at=now
            self.view_key=None
        return self.rows

    def view(self,commander,system,query="",page=0):
        try:
            pos=coordinates(system.get("coordinates"))
            if pos is None or not address(system.get("address")):
                return unavailable()
            query=clean(query,140)
            if type(page) is not int or not 0<=page<=MAX_BOOKMARKS//PAGE_SIZE:
                return unavailable()
            rows=self._load(commander)
            if rows is None:return unavailable()
            key=(tuple(pos),query,page)
            if key==self.view_key and self.cached_view is not None:
                return self.cached_view
            filtered=[row for row in rows if matches(row,query)]
            page=min(page,max(0,(len(filtered)-1)//PAGE_SIZE))
            first=page*PAGE_SIZE
            grouped=_group(rows)
            nearby=sorted((p for p in grouped.values() if math.dist(pos,p["coordinates"])<=NEARBY_LY),
                          key=lambda p:(math.dist(pos,p["coordinates"]),not p["favorite"],p["name"].casefold()))
            # The page supports any bookmark (including distant or manual ones).
            # Independent nearby markers remain visible regardless of search.
            result={"status":"ready","query":query,"page":page,"total":len(rows),
                    "matched":len(filtered),"mapped":sum(_position(r) is not None for r in rows),
                    "rows":[_row(r) for r in filtered[first:first+PAGE_SIZE]],
                    "points":nearby[:NEARBY_LIMIT],"moreNearby":len(nearby)>NEARBY_LIMIT}
            self.view_key=key
            self.cached_view=result
            return result
        except ERRORS:
            # A corrupt or locked optional library never stops the map / journal.
            self.rows=None
            self.view_key=None
            self.cached_view=None
            self.retry_at=self.clock()+5
            return unavailable()

    def save_visited(self,commander,point):
        """The caller has resolved the exact visited identity in the travel DB."""
        try:
            name=clean(point.get("name"),160,required=True)
            sid=address(point.get("address"))
            pos=coordinates(point.get("coordinates"))
            if sid is None or pos is None:
                return "not_visited"
            store=BookmarkStore(self.root,commander)
            old=next((r for r in store.list() if r["system"].casefold()==name.casefold() and not r["body"]),None)
            if old and old["address"] is not None and old["address"]!=sid:
                return "identity_conflict"
            if old and old["address"]==sid and old["coordinates"]==pos:
                return "already_saved"
            fields=({k:old[k] for k in ("system","body","name","category","notes","favorite")} if old else
                    {"system":name,"body":"","name":name,"category":"General","notes":"","favorite":False})
            # Preserve the user's name/category/notes on an already saved
            # manual system; only attach the exact observed identity.
            fields["system"]=name
            store.save(fields,ident=old["id"] if old else None,
                       revision=old["revision"] if old else None,
                       capture={"system":name,"address":sid,"coordinates":pos,"bodies":{}})
            self.invalidate()
            return "saved_personal"
        except ERRORS:
            self.invalidate()
            return "personal_unavailable"


def project(raw):
    """Redact IDs, notes, revisions and paths at the renderer boundary."""
    if not isinstance(raw,dict) or raw.get("status")!="ready":
        return unavailable() if isinstance(raw,dict) else None
    try:
        query=clean(raw.get("query"),140)
        page,total,matched,mapped=(raw.get(k) for k in ("page","total","matched","mapped"))
        if not all(type(v) is int and 0<=v<=MAX_BOOKMARKS for v in (page,total,matched,mapped)):
            return unavailable()
        rows,points=raw.get("rows"),raw.get("points")
        if (matched>total or mapped>total or page>max(0,(matched-1)//PAGE_SIZE)
                or not isinstance(rows,list) or len(rows)!=min(PAGE_SIZE,max(0,matched-page*PAGE_SIZE))
                or not isinstance(points,list) or len(points)>NEARBY_LIMIT):
            return unavailable()
        shown=[]
        for row in rows:
            if not isinstance(row,dict) or type(row.get("favorite")) is not bool:
                return unavailable()
            p=coordinates(row.get("coordinates"))
            if row.get("coordinates") is not None and p is None:
                return unavailable()
            shown.append({"name":clean(row.get("name"),160,required=True),"system":clean(row.get("system"),160,required=True),
                "body":clean(row.get("body"),160),"category":clean(row.get("category"),40,required=True),
                "favorite":row["favorite"],"coordinates":p})
        markers=[]
        for point in points:
            if not isinstance(point,dict) or type(point.get("favorite")) is not bool:
                return unavailable()
            p=coordinates(point.get("coordinates"));count=point.get("count")
            if p is None or type(count) is not int or not 1<=count<=MAX_BOOKMARKS:
                return unavailable()
            markers.append({"name":clean(point.get("name"),160,required=True),
                "coordinates":p,"count":count,"favorite":point["favorite"]})
        result={"status":"ready","query":query,"page":page,"total":total,"matched":matched,"mapped":mapped,
                "rows":shown,"points":markers,"moreNearby":raw.get("moreNearby") is True}
        while len(json.dumps(result,ensure_ascii=True,separators=(",",":"),allow_nan=False).encode("ascii"))>MAX_VIEW:
            if not markers:
                return unavailable("frame_limit")
            markers.pop()
            result["moreNearby"]=True
        return result
    except ERRORS:
        return unavailable()
