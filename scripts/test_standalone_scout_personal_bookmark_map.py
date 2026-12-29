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

# Squad pages reuse the existing authenticated list endpoint. The local request
# carries no ship geometry, token, identity, cursor or arbitrary write fields.
from squad_bookmark_map import SquadBookmarkMap,project as squad_project,LEASE_SECONDS
from squad_bookmarks import wire_key
from threading import Event

for request in (req("squad_search",query="Canyon"),req("squad_next"),req("squad_prev"),req("squad_clear")):
    assert decode_request(encode_request(request))==request
for request in (req("squad_search",query="x"*141),req("squad_search",query="x",coordinates=[1,2,3]),
                req("squad_next",cursor="a"*64),req("squad_clear",expectedOwnerId="1"*17)):
    try:encode_request(request)
    except ValueError:pass
    else:raise AssertionError("invalid squad map request accepted")

class FakeCredentials:
    rev=("protected",b"a")
    def __init__(self,root):pass
    def revision(self):return self.rev

def record(i):
    row={"system":f"Shared {i}","body":"","name":f"Canyon {i}","category":"Scenic",
         "notes":"never sent to renderer","address":str(1000+i),"bodyId":None,"coordinates":[i,0,1]}
    return {"key":wire_key(row),"revision":"c"*32,"contributor":"Another pilot",
            "canEdit":False,"row":row}

records=sorted((record(i) for i in range(14)),key=lambda r:r["key"])
commands=[]
started,release=Event(),Event()
block=[False]
def transport(root,command,guard):
    assert guard()
    commands.append(command)
    if block[0]:
        started.set()
        assert release.wait(2)
    found=[r for r in records if r["key"]>command["cursor"]]
    rows=found[:12]
    return {"ok":True,"protocol":1,"ownerId":"1"*17,"commander":"Pilot","role":"member",
            "rows":rows,"nextCursor":rows[-1]["key"] if rows else command["cursor"],"more":len(found)>12}

with TemporaryDirectory() as root:
    t=[0.]
    view=SquadBookmarkMap(root,lambda:t[0],transport=transport,credential_factory=FakeCredentials)
    scope="a"*32
    assert view.snapshot(scope)["status"]=="idle" and not commands
    def request(kind,query=""):
        assert view.request(scope,"Pilot",kind,query)=="ok"
        if kind!="squad_clear":
            view.thread.join(3)
            assert not view.thread.is_alive()
        return view.snapshot(scope)
    result=request("squad_search","Canyon")
    assert result["status"]=="ready" and len(result["rows"])==12 and result["more"]
    assert commands[-1]=={"action":"list","expectedCommander":"Pilot","cursor":"","query":"Canyon","category":"","kind":""}
    assert all(k not in json.dumps(squad_project(result)) for k in ("never sent","ownerId","revision","contributor","address"))
    assert request("squad_next")["page"]==1
    assert len(view.snapshot(scope)["rows"])==2 and not view.snapshot(scope)["more"]
    assert request("squad_prev")["page"]==0 and commands[-1]["cursor"]==""
    assert len(commands)==3
    t[0]+=LEASE_SECONDS
    assert view.snapshot(scope)["status"]=="expired" and not view.snapshot(scope)["rows"]
    assert request("squad_search")["status"]=="ready"
    view.credentials.rev=("protected",b"changed")
    assert view.snapshot(scope)["status"]=="unavailable"
    assert request("squad_search")["status"]=="ready"
    assert view.snapshot("b"*32)["status"]=="unavailable"
    block[0]=True
    assert view.request(scope,"Pilot","squad_search","Canyon")=="ok"
    assert started.wait(2) and view.snapshot(scope)["status"]=="loading"
    assert view.request(scope,"Pilot","squad_next")=="squad_busy"
    assert view.request(scope,"Pilot","squad_clear")=="ok"
    release.set()
    view.thread.join(3)
    assert view.snapshot(scope)["status"]=="idle" and not view.snapshot(scope)["rows"]
    # Old result cannot cross a scope/credential invalidation.
    assert not view.thread.is_alive()
print("Squad map: explicit requests, bounded pages, redaction, expiry, identity fences and cancellation passed")
