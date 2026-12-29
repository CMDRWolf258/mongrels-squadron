"""Two independent PC libraries against the real JS handler and SQLite D1 fixture."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic,sleep
from threading import Event
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone"/"scout"))
from personal_bookmarks import BookmarkStore
from personal_bookmark_sync import SyncStore, wire_key
from bookmark_sync_service import BookmarkSyncService, website_exchange, PATH, LIMIT

def fields(system="Diaba",**kw):
    return {"system":system,"body":"","name":"Bookmark","category":"General","notes":"","favorite":False,**kw}

def edit(store,old,**kw):
    f={k:old[k] for k in fields()}
    f.update(kw)
    return store.save(f,ident=old["id"],revision=old["revision"])

def expect_error(fn):
    try:fn()
    except ValueError:return
    raise AssertionError("Unsafe operation accepted")

with subprocess.Popen(["node",str(ROOT/"scripts/personal-bookmark-sync-fixture.mjs")],
                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf-8") as server, TemporaryDirectory() as root:
    def request(body):
        server.stdin.write(json.dumps(body,ensure_ascii=True)+"\n");server.stdin.flush()
        response=json.loads(server.stdout.readline())
        assert response["status"]==200,response
        return response["body"]
    def sync(s):
        plan=s.plan();assert plan is not None
        return s.apply(plan,request(plan.request()))
    def drain(s,limit=20):
        for _ in range(limit):
            result=sync(s)
            if not result["more"] and not result["sent"]:return result
        raise AssertionError("did not drain")
    def get(store,system):
        return next((r for r in store.list() if r["system"].casefold()==system.casefold()),None)
    pc1=Path(root)/"serenity";pc2=Path(root)/"laptop"
    a,b=SyncStore(pc1,"Pilot"),SyncStore(pc2,"Pilot")
    A,B=a.bookmarks,b.bookmarks
    assert a.plan() is None and a.config() is None
    old=A.save(fields(notes="First PC",favorite=True))
    assert a.plan() is None and not B.list()
    owner=request({"action":"identity","expectedCommander":"Pilot"})["ownerId"]
    a.enroll(owner);b.enroll(owner)
    drain(a);drain(b)
    assert get(B,"Diaba")["notes"]=="First PC"
    b_id=get(B,"Diaba")["id"]
    edited=edit(A,get(A,"Diaba"),name="Home base",notes="First edit")
    drain(a);drain(b)
    assert get(B,"Diaba")["name"]=="Home base" and get(B,"Diaba")["id"]==b_id
    # Simultaneous edits must not lose local or cloud notes.
    edit(A,get(A,"Diaba"),notes="Serenity edit")
    edit(B,get(B,"Diaba"),notes="Laptop edit")
    drain(a);result=drain(b)
    assert result["conflicts"]==1 and get(B,"Diaba")["notes"]=="Laptop edit"
    conflict=b.conflicts()[0]
    assert conflict["remote"]["notes"]=="Serenity edit"
    changed=edit(B,get(B,"Diaba"),notes="Laptop edit refined")
    expect_error(lambda:b.resolve(conflict,keep_local=True))
    b.resolve(b.conflicts()[0],keep_local=True);drain(b);drain(a)
    assert get(A,"Diaba")["notes"]=="Laptop edit refined"
    # Offline delete vs edit stays a conflict; explicit cloud selection restores.
    old=get(A,"Diaba");A.delete(old["id"],old["revision"])
    edit(B,get(B,"Diaba"),favorite=False)
    drain(b);drain(a)
    assert get(A,"Diaba") is None and a.conflicts()[0]["remote"]["favorite"] is False
    a.resolve(a.conflicts()[0],keep_local=False)
    assert get(A,"Diaba") is not None
    old=get(A,"Diaba");A.delete(old["id"],old["revision"])
    drain(a);drain(b)
    assert not get(B,"Diaba")
    # An old independent copy cannot resurrect a deletion.
    c=SyncStore(Path(root)/"offline","Pilot")
    c.bookmarks.save(fields(notes="Stale laptop import"))
    c.enroll(owner);drain(c)
    conflict=c.conflicts()[0];assert conflict["remote"] is None
    c.resolve(conflict,keep_local=False)
    assert not c.bookmarks.list() and not B.list()
    # Two independent location IDs and Unicode spelling collide by canonical key.
    A.save(fields("Straße Σ",notes="A"));B.save(fields("STRASSE σ",notes="B"))
    drain(a);drain(b)
    c=b.conflicts()[0];assert c["remote"]["notes"]=="A" and c["local"]["notes"]=="B"
    b.resolve(c,keep_local=False)
    assert len(B.list())==1 and B.list()[0]["system"]=="Straße Σ"
    # Lost first-create acknowledgement followed by deletion + restart: the
    # durable outbox prevents a later pull from resurrecting the deleted local row.
    x=A.save(fields("Lost acknowledgement",notes="Delete me"))
    p=a.plan();assert p.mutations
    request(p.request()) # deliberately discard network response
    A.delete(x["id"],x["revision"])
    a=SyncStore(pc1,"Pilot")
    replay=a.plan();assert replay.request()==p.request()
    drain(a);drain(b)
    assert get(B,"Lost acknowledgement") is None
    # Local edits between plan and reply survive, and the next CAS sends them.
    x=A.save(fields("In-flight",notes="Before"))
    p=a.plan();raw=request(p.request());edit(A,x,notes="After")
    a.apply(p,raw);assert get(A,"In-flight")["notes"]=="After"
    drain(a);drain(b);assert get(B,"In-flight")["notes"]=="After"
    # Disabled/re-enabled generation fences previously received results.
    p=b.plan();raw=request(p.request())
    b.disable();assert b.plan() is None
    expect_error(lambda:b.apply(p,raw));expect_error(lambda:b.enroll("other-owner"))
    b.enroll(owner);expect_error(lambda:b.apply(p,raw));drain(b)
    # Bad response does not acknowledge or advance a durable cursor.
    p=a.plan();raw=request(p.request());bad=deepcopy(raw);bad["nextCursor"]+=1
    expect_error(lambda:a.apply(p,bad));assert a.plan().request()==p.request()
    a.apply(p,raw)
    # More than one page, durable progress; exact numeric system identity.
    for i in range(21):
        A.save(fields("Page "+str(i)),capture={"system":"Page "+str(i),"address":str(2**64-1),"coordinates":[1,2,3],"bodies":{}})
    drain(a);drain(b)
    assert len(A.list())==len(B.list())==23
    assert get(B,"Page 20")["address"]==str(2**64-1)
    # A credential in a note remains local and cannot block unrelated edits.
    A.save(fields("Sensitive",notes="mscout_"+"z"*43));A.save(fields("Ordinary"))
    drain(a);drain(b);assert not get(B,"Sensitive") and get(B,"Ordinary")
    assert a.plan().blocked==1
    assert not BookmarkStore(pc1,"Other").list() and SyncStore(pc1,"Other").plan() is None
    # Real desktop scheduler: disabled by default, explicit enable, background
    # catch-up without reporting, reject stale-scope and disabled in-flight results.
    class Credentials:
        def __init__(self,root): pass
        def revision(self): return ("protected",b"fixture")
        def load(self): return ("mscout_"+"a"*43,"loaded")
    app=SimpleNamespace(preferences_root=Path(root)/"service")
    scope=[(1,"Pilot")]
    clock=[0.]
    shipped=[]
    hold=Event();hold.set();entered=Event()
    def transport(root,command,commander,guard):
        assert guard()
        shipped.append(command["action"]);entered.set();hold.wait(5)
        if not guard():raise ValueError("Bookmark sync context changed.")
        return request(command)
    service=BookmarkSyncService(app,transport=transport,clock=lambda:clock[0],credentials=Credentials,scope_reader=lambda:scope[0])
    service.tick();assert not shipped and not service.enabled
    local=BookmarkStore(app.preferences_root,"Pilot")
    local.save(fields("Service test"))
    service.tick();assert not shipped
    assert service.enable(scope[0])
    def wait_until(predicate):
        deadline=monotonic()+5
        while not predicate() and monotonic()<deadline:
            service.tick();sleep(.01)
        assert predicate(),service.message
    wait_until(lambda:service.enabled and service.pending is None)
    assert shipped[:2]==["identity","exchange"]
    assert service.conflict_count==0
    clock[0]+=2;wait_until(lambda:service.pending is None and service.next_due>clock[0])
    # Do not accept enrollment from a stale scope that changes during consent.
    hold.clear();entered.clear()
    scope[0]=(2,"Other");service.tick()
    assert not service.enabled and service.enable(scope[0])
    assert entered.wait(5);scope[0]=(3,"Pilot");service.tick();hold.set()
    wait_until(lambda:service.pending is None and service.enabled)
    assert SyncStore(app.preferences_root,"Other").config() is None
    # Disable during an active exchange: pending data and local files survive.
    hold.clear();entered.clear();clock[0]+=61;service.tick();assert entered.wait(5)
    assert service.disable(scope[0]);hold.set()
    wait_until(lambda:service.pending is None)
    assert not service.enabled and local.list()
    service.close()
    # Fixed host, path, bearer only in header, verified TLS, no redirect follow.
    calls=[]
    class FakeResponse:
        status=200
        def getheader(self,k,d=""): return "application/json"
        def read(self,n):
            assert n==LIMIT+1
            return json.dumps({"ok":True,"protocol":1,"ownerId":"owner-fixture","commander":"Pilot"}).encode()
    class Connection:
        def __init__(self,host,port,timeout,context):
            assert host=="mongrels-squadron.pages.dev" and port==443 and context.check_hostname
        def connect(self): calls.append("connect")
        def request(self,method,path,body,headers):
            assert method=="POST" and path==PATH and b"mscout_" not in body
            assert headers["Authorization"]==Credentials(None).load()[0].join(("Bearer ",""))
            calls.append("request")
        def getresponse(self): return FakeResponse()
        def close(self):calls.append("close")
    command={"action":"identity","expectedCommander":"Pilot"}
    assert website_exchange(pc1,command,"Pilot",lambda:True,store_factory=Credentials,connection_factory=Connection)["ownerId"]==owner
    assert calls==["connect","request","close"]
    expect_error(lambda:website_exchange(pc1,command,"Pilot",lambda:False,store_factory=Credentials,connection_factory=Connection))
    assert calls==["connect","request","close"]
    server.stdin.close()
    assert server.wait(timeout=10)==0
print("Two-PC bookmark sync, CRUD, conflicts, retry, opt-out, isolation and pagination passed.")
