"""Paired squad controller: explicit intent, remote guard and never locally trust peer identity."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import threading

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
from personal_bookmarks import BookmarkStore
from squad_bookmarks import wire_key, validate_result
from squad_bookmark_controller import SquadBookmarkController

class Credentials:
    def __init__(self,root):self.rev=1
    def revision(self):return self.rev

def fields(**kw):
    return {"system":"Diaba","body":"Diaba 1","name":"Private canyon","category":"Canyon",
            "notes":"PRIVATE NOTES","favorite":True,**kw}

class WebFixture:
    def __init__(self):
        self.calls=[];self.rows={};self.hook=None;self.owner="100000000000000001";self.role="member"
        self.add({"system":"Remote","body":"","name":"Remote site","category":"Mining","notes":"Shared notes",
                  "address":"123","bodyId":None,"coordinates":[1,2,3]},contributor="Peer",canEdit=False)
    def add(self,row,contributor="Pilot",canEdit=True):
        key=wire_key(row)
        record={"key":key,"revision":"1"*32,"row":row,"contributor":contributor,"canEdit":canEdit}
        self.rows[key]=record;return record
    def __call__(self,root,cmd,guard):
        assert guard()
        self.calls.append(cmd)
        base={"ok":True,"protocol":1,"ownerId":self.owner,"commander":cmd["expectedCommander"],"role":self.role}
        action=cmd["action"]
        if action=="list":
            records=sorted(self.rows.values(),key=lambda x:x["key"])
            value={**base,"rows":records,"more":False,"nextCursor":records[-1]["key"] if records else cmd["cursor"]}
        else:
            assert cmd["expectedOwnerId"]==self.owner
            if action=="share":
                r=self.add(cmd["row"]);value={**base,"status":"shared","record":r}
            else:
                r=self.rows[cmd["key"]];assert r["revision"]==cmd["revision"]
                if action=="resolve":value={**base,"status":"resolved","record":r}
                elif action=="edit":
                    r={**r,"row":{**r["row"],**cmd["metadata"]},"revision":"2"*32};self.rows[r["key"]]=r
                    value={**base,"status":"updated","record":r}
                elif action=="delete":
                    del self.rows[r["key"]];value={**base,"status":"deleted"}
                else:raise AssertionError(cmd)
        if self.hook:self.hook()
        return validate_result(value,cmd)

def run():
    with TemporaryDirectory() as root:
        fixture=WebFixture()
        context=["a"*32,"Pilot"];now=[10]
        def current():return tuple(context)
        def local(expected,fn):
            if current()!=expected:raise ValueError("context changed")
            return fn()
        service=SquadBookmarkController(root,transport=fixture,credential_factory=Credentials,clock=lambda:now[0])
        store=BookmarkStore(root,"Pilot");private=store.save(fields(),capture={"system":"Diaba","address":"456","coordinates":[1,2,3],"bodies":{}})
        def call(action,**kw):return service.control({"action":action,"scope":context[0],**kw},current,local)
        def listing():return call("list",cursor="",query="",category="",kind="")
        def selection(row):return {k:row[k] for k in ("key","revision")}
        assert not call("share",id=private["id"])["ok"] and not fixture.calls
        ls=listing();assert ls["ok"] and "ownerId" not in ls and "commander" not in ls
        lease=ls["lease"];shared=ls["rows"][0]
        assert not service.control({"action":"list","scope":"wrong"},current,local)["ok"]
        req={"id":private["id"],"revision":private["revision"],"includeIdentity":False,"name":"Shared canyon","category":"Canyon","notes":"Public"}
        assert not call("share",lease=lease,**(req|{"revision":"0"*32}))["ok"]
        lease=listing()["lease"]
        result=call("share",lease=lease,**req);assert result["ok"]
        row=fixture.calls[-1]["row"]
        assert row["notes"]=="Public" and row["address"] is None and row["coordinates"] is None
        assert not any(k in row for k in ("favorite","id","revision")) and "PRIVATE NOTES" not in str(row)
        assert store.list()==[private]
        own=result["record"]
        assert call("resolve",lease=lease,**selection(shared))["record"]==shared
        assert call("save_copy",lease=lease,**selection(shared))["status"]=="saved"
        copy=next(r for r in store.list() if r["system"]=="Remote")
        assert copy["address"] is None and copy["coordinates"] is None and copy["notes"]=="Shared notes"
        assert not call("save_copy",lease=lease,**selection(shared))["ok"]
        lease=listing()["lease"]
        edit=call("edit",lease=lease,**selection(own),metadata={"name":"Updated","category":"Mining","notes":""})
        assert edit["ok"] and call("delete",lease=lease,**selection(edit["record"]))["ok"]
        before=len(fixture.calls);service.credentials.rev+=1
        assert not call("resolve",lease=lease,**selection(shared))["ok"] and len(fixture.calls)==before
        lease=listing()["lease"];now[0]+=121
        assert not call("resolve",lease=lease,**selection(shared))["ok"]
        lease=listing()["lease"];fixture.hook=lambda:context.__setitem__(0,"b"*32)
        assert not call("resolve",lease=lease,**selection(shared))["ok"]
        fixture.hook=None;assert not call("save_copy",lease=lease,**selection(shared))["ok"]
        lease=listing()["lease"]
        entered=threading.Event();release=threading.Event()
        fixture.hook=lambda:(entered.set(),release.wait(2))
        t=threading.Thread(target=listing);t.start();assert entered.wait(1)
        assert call("list",cursor="",query="",kind="",category="")["error"]=="squad_bookmarks_busy"
        release.set();t.join(2)
        assert not t.is_alive()
    print("Paired squad bookmark controller: explicit share, no credential export, private copy, edit/delete, expiry, scope and concurrency passed")

if __name__=="__main__":run()
