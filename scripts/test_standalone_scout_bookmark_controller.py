"""Demand-only bookmark commands share Scout's private store; scope/revision fences."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
from bookmark_controller import BookmarkController
from personal_bookmarks import BookmarkStore

stamp=datetime.now(timezone.utc).isoformat()
def fixture(owner="Pilot"):
    snapshot={"status":"observed","unread":False,"observation":{"commander":owner,"system":"Diaba",
        "system_timestamp":stamp,"system_source":"FSDJump","timestamp":stamp},
        "navigationObservation":{"system":{"name":"Diaba","address":"9007199254740999",
        "coordinates":[1,2,3],"source":"FSDJump","observedAt":stamp}}}
    state={"commander":owner,"sessionId":"session"}
    return snapshot,state

def fields(**overrides):
    return {"system":"Diaba","body":"","name":"Home","category":"General","notes":"","favorite":False,**overrides}

with TemporaryDirectory() as root:
    service=BookmarkController(root)
    snap,state=fixture()
    token=service.publish(snap,state,"reader",root)
    assert token and service.publish(snap,state,"reader",root)==token
    assert not (Path(root)/"personal-bookmarks").exists()
    def call(action,scope=token,fresh=True,**kw):
        return service.control({"action":action,"scope":scope,**kw},fresh=fresh)
    def listing(scope=token,**kw):
        return call("list",scope=scope,**{"query":"","page":0,"kind":"","favorites":False,**kw})
    assert listing()["rows"]==[] and listing()["currentSystem"]=="Diaba"
    assert not (Path(root)/"personal-bookmarks").exists()
    created=call("create",fields=fields(body="Diaba A 1",notes="private field",favorite=True))["row"]
    assert created["address"]=="9007199254740999" and created["notes"]=="private field"
    store=BookmarkStore(root,"Pilot")
    assert store.list()[0]["id"]==created["id"] and store.list()[0]["coordinates"]==[1,2,3]
    assert not ({"coordinates","bodyId"} & created.keys())
    assert not call("create",fields=fields(body="diaba a 1"))["ok"]
    assert not call("create",fields=fields()|{"address":"1"})["ok"]
    for i in range(12):store.save(fields(system=f"Remote {i}",name=f"Site {i}"))
    assert listing()["total"]==13 and len(listing()["rows"])==8 and listing(page=1)["total"]==13
    assert listing(query="private",kind="Body",favorites=True)["rows"]==[created]
    assert not listing(page=True)["ok"] and not listing(page=250)["ok"]
    assert not call("list",query="",page=0,kind="",favorites=False,extra=1)["ok"]
    assert not call("create",scope="bad",fields=fields())["ok"]
    assert not call("create",fresh=False,fields=fields())["ok"]
    selector={k:created[k] for k in ("id","revision")}
    old_revision=created["revision"]
    edited=store.save(fields(body="Diaba A 1",name="Native edit"),ident=created["id"],revision=old_revision)
    assert call("resolve",**selector)["error"]=="bookmark_changed"
    assert not call("update",**selector,fields=fields())["ok"]
    assert not call("delete",**selector)["ok"]
    selector["revision"]=edited["revision"]
    assert call("resolve",**selector)["row"]["name"]=="Native edit"
    result=call("update",**selector,fields=fields(body="Diaba A 1",category="Mining",favorite=True))
    assert result["ok"] and store.list()[0]["category"]=="Mining"
    other_snap,other_state=fixture("Other")
    other=service.publish(other_snap,other_state,"reader",root)
    assert other!=token and not listing()["ok"] and listing(other)["rows"]==[]
    assert not call("delete",scope=other,**selector)["ok"]
    assert service.publish(None,None,None,None) is None
    assert not listing(other)["ok"]
    recovered=service.publish(snap,state,"reader",root)
    assert recovered not in (token,other) and listing(recovered)["total"]==13
    assert service.publish({**snap,"unread":True},state,"reader",root) is None
    recovered=service.publish(snap,state,"reader",root)
    assert service.publish({**snap,"journalClock":"ahead"},state,"reader",root) is None
    assert service.publish(snap,other_state,"reader",root) is None
    corrupt=BookmarkStore(root,"Corrupt")
    corrupt.path.write_bytes(b"not a db")
    cs,st=fixture("Corrupt")
    ct=service.publish(cs,st,"reader",root)
    assert listing(ct)["error"]=="bookmark_library_unavailable"
    assert corrupt.path.read_bytes()==b"not a db"
print("Bookmark Controller: paging, filters, shared SQLite, revision fences, owner invalidation and corruption passed")
