"""Local, read-only game plot briefing across exact observed arrivals."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone/scout"))
from journal_reader import JournalReader
from command_deck_model import frame,encode
from route_recovery import RouteRecovery,briefing_projection,route_summary,MAX_WAYPOINTS

base=datetime.now(timezone.utc).replace(microsecond=0)-timedelta(minutes=10)
def tick(s):return (base+timedelta(seconds=s)).isoformat()
def event(kind,s,**fields):return {"event":kind,"timestamp":tick(s),**fields}
def point(i,cls=""):
    return {"StarSystem":f"Test system {i}","SystemAddress":2**53+1+i,"StarPos":[float(10*i),0,0],"StarClass":cls}
def write(path,*rows):
    with path.open("ab") as f:f.write("".join(json.dumps(r)+"\n" for r in rows).encode())
def plan_file(root,rows,s):
    (root/"NavRoute.json").write_text(json.dumps(event("NavRoute",s,Route=rows)),encoding="utf-8")
def game_target(i,s,left):
    return event("FSDTarget",s,Name=point(i)["StarSystem"],SystemAddress=point(i)["SystemAddress"],RemainingJumpsInRoute=left)
def live(reader):
    snap=reader.poll()
    snap["hudCompatibilityReady"]=True
    view=frame(snap,None,age=1)
    return snap,view["flightBriefing"]
def check(view,status,done=None,left=None):
    assert view["status"]==status,view
    if done is not None:
        assert view["plan"]["completed"]==done and view["plan"]["remaining"]==left,view
    else:assert view["plan"] is None,view

with TemporaryDirectory() as folder:
    root=Path(folder)
    path=root/("Journal."+base.strftime("%Y-%m-%dT%H%M%S")+".01.log")
    rows=[point(0,"G"),point(1,"L"),point(2,"K"),point(3,"N")]
    write(path,event("Fileheader",0,gameversion="4.5.0.2",part=1),event("LoadGame",1,Commander="Synthetic",GameMode="Solo",Ship="type8",ShipID=42),
          event("Location",2,**rows[0]))
    reader=JournalReader(root)
    check(live(reader)[1],"not_observed")
    write(path,event("NavRoute",3),game_target(1,4,3))
    check(live(reader)[1],"awaiting_route")  # sidecar not yet present
    plan_file(root,rows,3)
    snap,v=live(reader)
    check(v,"tracked",0,3)
    assert v["plan"]["targetStatus"]=="matched" and v["plan"]["remainingLy"]==30
    assert v["plan"]["nextScoopClass"]=={"name":"Test system 2","starClass":"K","jumpsAhead":2}
    assert [r["scoopClass"] for r in v["plan"]["upcoming"]]==[False,True,False]
    assert v["plan"]["upcoming"][0]["legLy"]==10
    assert route_summary(snap["routeRecovery"])["route"]["jumpCount"]==3
    assert "currentAddress" not in v["plan"] and "coordinates" not in v["plan"]["upcoming"][0]
    assert b"9007199254740993" not in json.dumps(v).encode()
    assert frame(snap,None,age=6)["flightBriefing"]["plan"] is None
    assert frame({**snap,"unread":True},None,age=1)["flightBriefing"]["plan"] is None
    assert frame({**snap,"hudCompatibilityReady":False},None,age=1)["flightBriefing"]["plan"] is None
    # The historic recovery is intentionally origin-bound, independently of the
    # new local display that recognizes an exact consecutive jump.
    write(path,event("FSDJump",5,**rows[1]),game_target(2,6,2))
    snap,v=live(reader);check(v,"tracked",1,2)
    assert v["plan"]["remainingLy"]==20 and v["plan"]["nextScoopClass"]["jumpsAhead"]==1
    assert snap["routeRecovery"]["status"]=="not_observed" and route_summary(snap["routeRecovery"])["route"] is None
    write(path,game_target(3,7,1))
    _,v=live(reader);check(v,"tracked",1,2)
    assert v["plan"]["targetStatus"]=="different"
    write(path,game_target(2,8,1))
    _,v=live(reader);assert v["plan"]["targetStatus"]=="count_differs"
    write(path,event("Location",9,**rows[1]),event("FSDJump",10,**rows[2]))
    _,v=live(reader);check(v,"tracked",2,1)
    assert v["plan"]["targetStatus"]=="unobserved" and v["plan"]["nextScoopClass"] is None
    write(path,event("FSDJump",11,**rows[3]))
    snap,v=live(reader);check(v,"arrived",3,0)
    assert v["plan"]["remainingLy"]==0 and not v["plan"]["upcoming"]
    # Restart: replay only reconstructs an association when the exact old
    # sidecar and all consecutive arrivals remain available.
    _,v=live(JournalReader(root));check(v,"arrived",3,0)
    write(path,event("NavRouteClear",12))
    check(live(reader)[1],"cleared")
    # Replot and depart before polling: match delayed sidecar to original
    # origin, then verify every buffered arrival in order.
    new=[point(3,"N"),point(4,"A"),point(5,"B")]
    plan_file(root,new,13)
    write(path,event("NavRoute",13),event("FSDJump",14,**new[1]),game_target(5,15,1))
    _,v=live(reader);check(v,"tracked",1,1)
    assert v["plan"]["nextScoopClass"]["name"]=="Test system 5"
    # Off-plot skip or same name with wrong ID must never advance.
    wrong=deepcopy(new[2]);wrong["SystemAddress"]=point(9)["SystemAddress"]
    write(path,event("FSDJump",16,**wrong))
    check(live(reader)[1],"diverged")
    # Foreign/stale sidecar cannot populate a new plot.
    write(path,event("NavRoute",17))
    check(live(reader)[1],"awaiting_route")
    correct=[wrong,point(10,"A")]
    plan_file(root,correct,17)
    check(live(reader)[1],"tracked",0,1)
    # Carrier movement is not a ship hyperspace arrival.
    write(path,event("CarrierJump",18,**correct[1]))
    check(live(reader)[1],"diverged")
    route=[correct[1],point(11,"L"),point(12,"O")]
    plan_file(root,route,19)
    write(path,event("NavRoute",19))
    snap,v=live(reader);check(v,"tracked",0,2)
    source=deepcopy(snap["flightBriefing"]);source["plan"]["currentAddress"]="1"
    sysview=snap["navigationObservation"]["system"]
    assert briefing_projection(source,sysview,snap["observation"]["timestamp"])["plan"] is None
    source=deepcopy(snap["flightBriefing"]);source["plan"]["upcoming"][0]["legLy"]=999999
    assert briefing_projection(source,sysview,snap["observation"]["timestamp"])["plan"] is None
    source=deepcopy(snap["flightBriefing"]);source["plan"]["nextScoopClass"]["starClass"]=[]
    assert briefing_projection(source,sysview,snap["observation"]["timestamp"])["plan"] is None
    assert len(encode(frame(snap,None,age=1)))<65536
    # Partial replay clears data, and journal gaps prevent reconstruction.
    with path.open("ab") as f:f.write(b"{broken}\n")
    snap,_=live(reader);assert not (snap["flightBriefing"] or {}).get("plan")
    assert frame(snap,None,age=1)["flightBriefing"]["plan"] is None

with TemporaryDirectory() as folder:
    # Bounded upcoming legs, scoop-class candidate beyond the visible rows,
    # no false next target, old summary shape unchanged.
    root=Path(folder);r=RouteRecovery()
    origin={"name":"Test system 0","address":str(point(0)["SystemAddress"]),"coordinates":[0,0,0],"observedAt":tick(0)}
    rows=[point(i,"K" if i==20 else "L") for i in range(MAX_WAYPOINTS)]
    r.observe(event("NavRoute",1),"Pilot",origin);plan_file(root,rows,1);r.resolve(root)
    p=briefing_projection(r.briefing.view(),origin,tick(1))["plan"]
    assert len(p["upcoming"])==8 and p["remaining"]==MAX_WAYPOINTS-1 and p["nextScoopClass"]["jumpsAhead"]==20
    assert set(r.snapshot())=={"historicalOnly","status","route"}
    r.reset();assert r.briefing.view()["plan"] is None
print("Flight briefing: verified sidecar, consecutive arrivals, delayed matching, target conflict, divergence/clear/arrival, replay, scope, gap, long route cap and historical bridge isolation passed")
