"""Commander-isolated saved surface destinations; actual HUD service, no Windows or network."""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime,timezone
from copy import deepcopy
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"downloads/mongrel-hud"))
from mongrel_hud import SurfaceCoordinateNavigation, SurfaceDestinationStore

now=datetime(2026,12,29,12,tzinfo=timezone.utc).timestamp()
def state(commander="Wolf",session="S1",system="Test",address="123",body="Test A 1"):
    return {"commander":commander,"sessionId":session,"system":{"name":system,"address":address},
        "surfaceRead":{"state":"live","retainedFields":[]},"surfaceDisplay":{
        "systemAddress":address,"bodyName":body,"hasLatLong":True,"latitude":0,"longitude":0,
        "heading":0,"planetRadius":1000000,"surfaceObservedAt":datetime.fromtimestamp(now,timezone.utc).isoformat()}}

def view(nav,s,connected=True,age=0):
    return nav.view(s,connected,age,now,include_saved=True)

def call(nav,s,action,v=None,**fields):
    v=v or view(nav,s)
    request={"action":action,"ownerContext":v["ownerContext"]}
    if action!="refresh":request["savedRevision"]=v["savedRevision"]
    return nav.control({**request,**fields},s,True,0,now)

def reject(fn):
    try:fn()
    except ValueError:return
    raise AssertionError("Invalid action was accepted")

fields={"name":"Canyon entrance","latitude":1.25,"longitude":-2.75,"arrivalRadius":75,
        "category":"Canyon","notes":"Quiet site","favorite":True}
with TemporaryDirectory() as folder:
    root=Path(folder)/"destinations"
    s=state()
    nav=SurfaceCoordinateNavigation(root)
    initial=view(nav,s)
    assert initial["savedRevision"]=="empty" and not initial["savedDestinations"] and not root.exists()
    reject(lambda:call(nav,s,"save",context="stale",**fields))
    reject(lambda:call(nav,s,"save",context=initial["context"],**{**fields,"latitude":91}))
    reject(lambda:call(nav,s,"save",context=initial["context"],**{**fields,"category":"unknown"}))
    reject(lambda:call(nav,s,"save",context=initial["context"],**{**fields,"notes":"x"*501}))
    result=call(nav,s,"save",context=initial["context"],**fields)
    row=view(nav,s)["savedDestinations"][0]
    assert row=={"id":result["id"],"system":"Test","systemAddress":"123","body":"Test A 1",**fields}
    assert nav.target is None
    file=next(root.glob("*.json"))
    original=file.read_bytes()
    assert "Wolf" not in original.decode() and "S1" not in original.decode()
    assert len(list(root.glob("*.json")))==1
    # Stale clients cannot overwrite the library or mutate a second commander's files.
    reject(lambda:call(nav,s,"save",initial,context=initial["context"],**fields))
    assert file.read_bytes()==original
    library=view(nav,s)
    other=state("Other")
    assert view(nav,other)["savedDestinations"]==[]
    reject(lambda:call(nav,other,"delete",library,id=row["id"]))
    assert file.read_bytes()==original
    assert view(nav,s)["savedDestinations"]==[row]
    # No persistence read from the high-frequency guidance projection.
    read=nav.saved._read
    nav.saved._read=lambda path:(_ for _ in ()).throw(AssertionError("per-frame disk read"))
    for _ in range(100):nav.view(s,True,0,now)
    nav.saved._read=read
    # Same commander, new session can recover records, but not active target.
    nav=SurfaceCoordinateNavigation(root)
    remote=state(session="S2",system="Remote",address="456",body="Remote A 2")
    v=view(nav,remote)
    assert v["savedDestinations"]==[row] and v["target"] is None
    call(nav,remote,"select",id=row["id"])
    v=view(nav,remote)
    assert v["target"]["savedId"]==row["id"] and v["guidance"] is None
    same=state(session="S2")
    assert view(nav,same)["guidance"]["state"]=="active"
    assert view(nav,same)["target"]["body"]=="Test A 1"
    incorrect=state(session="S2",address="789")
    assert view(nav,incorrect)["guidance"] is None
    assert view(nav,same,False)["savedDestinations"]==[] and view(nav,same,age=6)["savedDestinations"]==[]
    assert "savedDestinations" not in nav.view(same,True,0,now)
    # Edits are saved but do not silently change a currently flown target.
    v=view(nav,same)
    call(nav,same,"update",id=row["id"],**{**fields,"name":"New name","favorite":False})
    assert view(nav,same)["target"]["name"]=="Canyon entrance"
    assert view(nav,same)["savedDestinations"][0]["name"]=="New name"
    reject(lambda:call(nav,same,"delete",v,id=row["id"]))
    call(nav,same,"select",id=row["id"])
    target=view(nav,same)["target"]
    assert target["name"]=="New name"
    reject(lambda:nav.control({"action":"clear","ownerContext":view(nav,same)["ownerContext"],"targetId":"stale"},same,True,0,now))
    assert view(nav,same)["target"]["id"]==target["id"]
    nav.control({"action":"clear","ownerContext":view(nav,same)["ownerContext"],"targetId":target["id"]},same,True,0,now)
    assert view(nav,same)["target"] is None
    call(nav,same,"select",id=row["id"])
    call(nav,same,"delete",id=row["id"])
    assert view(nav,same)["target"] is None and view(nav,same)["savedDestinations"]==[]
    # If a second process edits the file, a stale cached writer fails without overwriting.
    result=call(nav,same,"save",context=view(nav,same)["context"],**fields)
    stale=view(nav,same)
    second=SurfaceCoordinateNavigation(root)
    call(second,same,"update",id=result["id"],**{**fields,"notes":"Externally changed"})
    changed=file.read_bytes()
    reject(lambda:call(nav,same,"delete",stale,id=result["id"]))
    assert file.read_bytes()==changed
    assert view(nav,same)["savedDestinations"][0]["notes"]=="Externally changed"
    # Malformed files are preserved instead of silently replaced.
    file.write_text('{"schema":1,"destinations":[null]}',encoding="utf-8")
    damaged=file.read_bytes()
    reject(lambda:call(nav,same,"refresh"))
    v=view(nav,same)
    assert v["savedProblem"] and v["savedRevision"] is None
    reject(lambda:call(nav,same,"save",context=v["context"],**fields))
    assert file.read_bytes()==damaged
    # The commander switch clears a session target regardless of library state.
    nav.control({"action":"set","context":v["context"],"name":"Temporary","latitude":0,
                 "longitude":0,"arrivalRadius":25},same,True,0,now)
    assert view(nav,other)["target"] is None and view(nav,same)["target"] is None
print("Saved destinations: persistence, commander isolation, scope, stale-client and external-edit fences, corruption, no extra guidance reads and target lifecycle passed.")

# Actual native mailbox and HUD service; the paired controller uses the same app.
from types import SimpleNamespace
from threading import RLock
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone/scout"))
from hud_desktop import HudEndpoint,SurfaceClient,BOOLS,PROFILES
from mongrel_hud import MongrelHudApp

with TemporaryDirectory() as folder:
    root=Path(folder)
    app=MongrelHudApp.__new__(MongrelHudApp)
    app.lock=RLock()
    s=state()
    s["surfaceDisplay"]["surfaceObservedAt"]=datetime.now(timezone.utc).isoformat()
    app.snapshot=SimpleNamespace(data=s,connected=True)
    app.last_scout_success_monotonic=time.monotonic()
    app.coordinate_navigation=SurfaceCoordinateNavigation(root/"private")
    times=[100.]
    hud=HudEndpoint(root/"mailbox",clock=lambda:times[0],monotonic=lambda:times[0])
    scout=SurfaceClient(root/"mailbox",clock=lambda:times[0])
    status={"build":1,"profile":"surface","profileOptions":list(PROFILES),"renderer":"running",
            "surfaceNavigation":True,**{k:False for k in BOOLS}}
    calls=[]
    def apply(req):
        calls.append(req)
        return app.surface_local_request(req)
    def tick():
        times[0]+=1
        hud.tick(lambda:status,lambda action:True,apply)
    tick()
    assert not (root/"mailbox"/"surface-response.json").exists()
    owner=app.coordinate_navigation_view_locked(include_saved=True)["ownerContext"]
    assert scout.send({"action":"view"},owner)
    tick()
    v=scout.receive(owner)["view"]
    assert v["ownerContext"]==owner and v["savedDestinations"]==[]
    assert not (root/"mailbox"/"surface-response.json").exists()
    tick()
    assert len(calls)==1 # old request is not executed again
    assert scout.send({"action":"save","context":v["context"],"savedRevision":v["savedRevision"],**fields},owner)
    tick()
    v=scout.receive(owner)["view"]
    row=v["savedDestinations"][0]
    assert app.coordinate_navigation_view_locked(include_saved=True)["savedDestinations"][0]["id"]==row["id"]
    # Paired Controller explicitly selects the record. Scout reads the same target.
    app.coordinate_navigation_control({"action":"select","ownerContext":owner,"savedRevision":v["savedRevision"],"id":row["id"]})
    shared=app.coordinate_navigation_view_locked(include_saved=True)
    assert scout.send({"action":"view"},owner);tick()
    v=scout.receive(owner)["view"]
    assert v["target"]["id"]==shared["target"]["id"]
    # Controller updates the active target; a stale Scout clear cannot clear it.
    app.coordinate_navigation_control({"action":"set","context":shared["context"],"name":"Manual","latitude":0,"longitude":0,"arrivalRadius":25})
    assert scout.send({"action":"clear","targetId":v["target"]["id"]},owner);tick()
    assert scout.receive(owner)["ok"] is False
    assert app.coordinate_navigation_view_locked(include_saved=True)["target"]["name"]=="Manual"
    assert scout.send({"action":"view"},owner)
    app.snapshot.data={**s,"commander":"Different"}
    tick()
    assert scout.receive(owner)["ok"] is False
    # Old Scout/HUD builds don't claim this capability.
    status.pop("surfaceNavigation")
    tick()
    assert not scout.send({"action":"view"},owner)
    hud.close()
print("Scout mailbox and paired Controller share one HUD session target; old request, old target, wrong commander and old-build controls fail closed.")
