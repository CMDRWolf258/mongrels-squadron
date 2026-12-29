"""Personal bookmark map storage, projection and request-contract regressions."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
from personal_bookmarks import BookmarkStore
from personal_bookmark_map import PersonalBookmarkMap,project,PAGE_SIZE,NEARBY_LIMIT
from map_browser import encode_request,decode_request

def fields(system,**extra):
    return {"system":system,"body":"","name":system,"category":"Mining","notes":"Secret scouting note",
            "favorite":False,**extra}

def captured(system,sid,position,**bodies):
    return {"system":system,"address":str(sid),"coordinates":position,"bodies":bodies}

def req(kind,seq=1,**extra):
    return {"kind":kind,"scope":"a"*32,"sequence":seq,**extra}

for request in (req("personal_search",query="a"),req("personal_page",page=2),
                req("personal_save",name="Verified system",coordinates=[1,2,3])):
    assert decode_request(encode_request(request))==request
for request in (req("personal_page",page=True),req("personal_page",page=-1),req("personal_page",page=201),
                req("personal_search",query="x"*141),req("personal_search",query="\x00"),
                req("personal_save",name="Unknown",coordinates=[1,2,float("nan")]),
                req("personal_save",name="Unknown",coordinates=[1,2,3],address="1")):
    try:encode_request(request)
    except ValueError:pass
    else:raise AssertionError("invalid request accepted")

with TemporaryDirectory() as root:
    now=[0.]
    view=PersonalBookmarkMap(root,lambda:now[0])
    system={"name":"Origin","address":"101","coordinates":[0,0,0]}
    a=BookmarkStore(root,"Pilot")
    b=BookmarkStore(root,"Other")
    assert view.view("Pilot",system)["total"]==0
    manual=a.save(fields("Unvisited",name="Manual bookmark",category="Scenic"))
    a.save(fields("Origin",favorite=True),capture=captured("Origin",101,[0,0,0]))
    a.save(fields("Origin",body="Origin A 1",name="Scouting body",category="Scenic"),capture=captured("Origin",101,[0,0,0]))
    a.save(fields("Far away",category="Canyon"),capture=captured("Far away",102,[20000,1,2]))
    for i in range(NEARBY_LIMIT+2):
        name=f"System {i:02d}"
        a.save(fields(name),capture=captured(name,200+i,[i+1,0,0]))
    b.save(fields("Other private",name="Second commander"))
    raw=view.view("Pilot",system)
    assert raw["total"]==NEARBY_LIMIT+6 and raw["mapped"]==raw["total"]-1
    assert len(raw["rows"])==PAGE_SIZE and len(raw["points"])==NEARBY_LIMIT and raw["moreNearby"]
    origin=next(p for p in raw["points"] if p["name"]=="Origin")
    assert origin["count"]==2 and origin["favorite"] is True
    assert not any(p["name"]=="Far away" for p in raw["points"])
    assert view.view("Pilot",system,"Canyon")["rows"][0]["coordinates"]==[20000,1,2]
    assert view.view("Pilot",system,"Unvisited")["rows"][0]["coordinates"] is None
    assert view.view("Pilot",system,"ScEnIc")["matched"]==2
    assert view.view("Pilot",system,page=100)["page"]==(raw["total"]-1)//PAGE_SIZE
    assert len(view.view("Pilot",system,page=1)["rows"])==PAGE_SIZE
    public=project(raw)
    assert public["status"]=="ready" and public["mapped"]==raw["mapped"]
    assert not any(k in json.dumps(public) for k in ("Secret scouting note","revision","bodyId","address","Other private"))
    malformed=deepcopy(raw);malformed["rows"][0]["coordinates"]=[float("inf"),0,0]
    assert project(malformed)["status"]=="unavailable"
    # Scope changes invalidate the cache, even with identical coordinates.
    other=view.view("Other",system)
    assert other["total"]==1 and other["points"]==[] and other["rows"][0]["name"]=="Second commander"
    assert view.view("Pilot",system)["total"]==raw["total"]
    # Map quick-save is a conditional edit of the same native library.
    assert view.save_visited("Pilot",{"name":"Unvisited","address":"9007199254740999","coordinates":[10,0,0]})=="saved_personal"
    newer=next(r for r in a.list() if r["id"]==manual["id"])
    assert newer["name"]=="Manual bookmark" and newer["category"]=="Scenic" and newer["notes"]=="Secret scouting note"
    assert newer["address"]=="9007199254740999"
    assert view.save_visited("Pilot",{"name":"Unvisited","address":"9007199254740999","coordinates":[10,0,0]})=="already_saved"
    assert view.save_visited("Pilot",{"name":"Unvisited","address":"3","coordinates":[20,0,0]})=="identity_conflict"
    assert view.view("Pilot",system,"Unvisited")["rows"][0]["coordinates"]==[10,0,0]
    assert view.save_visited("Pilot",{"name":"Fresh system","address":"4","coordinates":[20,0,0]})=="saved_personal"
    assert view.view("Pilot",system,"Fresh system")["matched"]==1
    fresh=next(r for r in a.list() if r["system"]=="Fresh system")
    a.delete(fresh["id"],fresh["revision"])
    assert view.view("Pilot",system,"Fresh system")["matched"]==0
    # Corruption hides the optional map view and never replaces stored data.
    corrupt=BookmarkStore(root,"Corrupt");corrupt.path.write_bytes(b"not sqlite")
    assert view.view("Corrupt",system)["status"]=="unavailable"
    assert corrupt.path.read_bytes()==b"not sqlite"
    assert view.view("Other",system)["total"]==1
print("Personal map: grouped coordinates, remote paging, manual locations, safe saves, redaction, owner isolation and bounded requests passed")
