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
    initial,initial_brief=live(reader)
    check(initial_brief,"not_observed")
    local=frame(initial,None,age=1)["navigationMap"]
    assert local["status"]=="local" and local["current"]["coordinates"]==[0,0,0]
    assert len(local["trail"])==1 and not local["route"] and local["overview"] is None
    write(path,event("NavRoute",3),game_target(1,4,3))
    check(live(reader)[1],"awaiting_route")  # sidecar not yet present
    plan_file(root,rows,3)
    snap,v=live(reader)
    check(v,"tracked",0,3)
    assert v["plan"]["targetStatus"]=="matched" and v["plan"]["remainingLy"]==30
    assert v["plan"]["nextScoopClass"]=={"name":"Test system 2","starClass":"K","jumpsAhead":2}
    assert [r["scoopClass"] for r in v["plan"]["upcoming"]]==[False,True,False]
    assert v["plan"]["upcoming"][0]["legLy"]==10
    tactical=frame(snap,None,age=1)["navigationMap"]
    assert tactical["status"]=="route" and [r["coordinates"] for r in tactical["route"]]==[p["StarPos"] for p in rows]
    assert tactical["route"][1]["starClass"]=="L" and tactical["route"][1]["legLy"]==10
    overview=tactical["overview"]
    assert overview["points"]==[p["StarPos"] for p in rows] and overview["origin"]["name"]==rows[0]["StarSystem"]
    assert overview["destination"]["name"]==rows[-1]["StarSystem"]
    assert b"9007199254740993" not in json.dumps(overview).encode()
    # In a tight frame the additional overview yields before the existing map,
    # qualified briefing, or other pages are discarded.
    import command_deck_model
    from unittest.mock import patch
    original=frame(snap,None,age=1)
    size=len(encode(original))-1
    with patch.object(command_deck_model,"MAX_FRAME",size-100):
        reduced=frame(snap,None,age=1)
        assert reduced["navigationMap"]["overview"] is None
        assert reduced["navigationMap"]["route"]==tactical["route"] and reduced["flightBriefing"]==original["flightBriefing"]
        assert len(encode(reduced))<=size-99
    assert "address" not in tactical["current"] and all("address" not in r for r in tactical["route"])
    assert frame(snap,None,age=6)["navigationMap"]["status"]=="unavailable"
    assert frame({**snap,"unread":True},None,age=1)["navigationMap"]["status"]=="unavailable"
    bad=deepcopy(snap);bad["navigationMap"]["route"][1]["coordinates"]=[999,0,0]
    assert frame(bad,None,age=1)["navigationMap"]["route"]==[]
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
    tactical=frame(snap,None,age=1)["navigationMap"]
    assert tactical["current"]["name"]==rows[1]["StarSystem"] and tactical["current"]["arrival"]=="FSDJump"
    assert len(tactical["trail"])==2 and tactical["route"][0]["jump"]==1
    assert tactical["overview"]==overview  # original plot is unchanged after a jump
    assert tactical["nearby"][0]["coordinates"]==rows[0]["StarPos"]
    assert snap["routeRecovery"]["status"]=="not_observed" and route_summary(snap["routeRecovery"])["route"] is None
    write(path,game_target(3,7,1))
    snap,v=live(reader);check(v,"tracked",1,2)
    assert v["plan"]["targetStatus"]=="different"
    assert frame(snap,None,age=1)["navigationMap"]["status"]=="local"
    assert frame(snap,None,age=1)["navigationMap"]["overview"] is None
    write(path,game_target(2,8,1))
    _,v=live(reader);assert v["plan"]["targetStatus"]=="count_differs"
    write(path,event("Location",9,**rows[1]),event("FSDJump",10,**rows[2]))
    _,v=live(reader);check(v,"tracked",2,1)
    assert v["plan"]["targetStatus"]=="unobserved" and v["plan"]["nextScoopClass"] is None
    write(path,event("FSDJump",11,**rows[3]))
    snap,v=live(reader);check(v,"arrived",3,0)
    assert v["plan"]["remainingLy"]==0 and not v["plan"]["upcoming"]
    assert frame(snap,None,age=1)["navigationMap"]["overview"]==overview
    assert frame(snap,None,age=1)["navigationMap"]["status"]=="arrived"
    # Restart: replay only reconstructs an association when the exact old
    # sidecar and all consecutive arrivals remain available.
    _,v=live(JournalReader(root));check(v,"arrived",3,0)
    write(path,event("NavRouteClear",12))
    snap,v=live(reader);check(v,"cleared")
    cleared=frame(snap,None,age=1)["navigationMap"]
    assert cleared["status"]=="local" and not cleared["route"] and len(cleared["trail"])==4 and cleared["overview"] is None
    assert len(cleared["nearby"])==3
    # Replot and depart before polling: match delayed sidecar to original
    # origin, then verify every buffered arrival in order.
    new=[point(3,"N"),point(4,"A"),point(5,"B")]
    plan_file(root,new,13)
    write(path,event("NavRoute",13),event("FSDJump",14,**new[1]),game_target(5,15,1))
    snap,v=live(reader);check(v,"tracked",1,1)
    new_overview=frame(snap,None,age=1)["navigationMap"]["overview"]
    assert new_overview["points"]==[p["StarPos"] for p in new]
    assert new_overview["origin"]["name"]==new[0]["StarSystem"]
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
    snap,v=live(reader);check(v,"diverged")
    assert frame(snap,None,age=1)["navigationMap"]["current"]["arrival"]=="CarrierJump"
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
    assert frame(snap,None,age=1)["navigationMap"]["status"]=="unavailable"

with TemporaryDirectory() as folder:
    # Bounded upcoming legs, scoop-class candidate beyond the visible rows,
    # no false next target, old summary shape unchanged.
    root=Path(folder);r=RouteRecovery()
    origin={"name":"Test system 0","address":str(point(0)["SystemAddress"]),"coordinates":[0,0,0],"observedAt":tick(0)}
    rows=[point(i,"K" if i==20 else "L") for i in range(MAX_WAYPOINTS)]
    r.observe(event("NavRoute",1),"Pilot",origin);plan_file(root,rows,1);r.resolve(root)
    p=briefing_projection(r.briefing.view(),origin,tick(1))["plan"]
    assert len(p["upcoming"])==8 and p["remaining"]==MAX_WAYPOINTS-1 and p["nextScoopClass"]["jumpsAhead"]==20
    from route_recovery import tactical_projection,TACTICAL_ROUTE_LIMIT
    brief=briefing_projection(r.briefing.view(),origin,tick(1))
    projection=tactical_projection(r.map_view(),origin,brief,tick(1))
    assert len(projection["route"])==TACTICAL_ROUTE_LIMIT+1
    assert projection["routeOmitted"]==MAX_WAYPOINTS-1-TACTICAL_ROUTE_LIMIT
    assert projection["route"][-1]["jump"]==TACTICAL_ROUTE_LIMIT
    assert len(projection["overview"]["points"])==MAX_WAYPOINTS
    assert projection["overview"]["destination"]["name"]==rows[-1]["StarSystem"]
    for corrupt in ("truncated","repeated","wrong_current","wrong_destination","wrong_distance"):
        raw=r.map_view()
        if corrupt=="truncated":raw["fullRoute"].pop()
        elif corrupt=="repeated":raw["fullRoute"][450]=deepcopy(raw["fullRoute"][449])
        elif corrupt=="wrong_current":raw["fullRoute"][0]["coordinates"]=[0,1,0]
        elif corrupt=="wrong_destination":raw["fullRoute"][-1]["name"]="Unmatched"
        else:raw["fullRoute"][450]["coordinates"]=[1,9999,0]
        rejected=tactical_projection(raw,origin,brief,tick(1))
        assert rejected["overview"] is None and rejected["route"]==projection["route"],corrupt
    # A maximum-length valid route remains compact, even with long names.
    assert len(json.dumps(projection["overview"],separators=(",",":")))<24000
    assert set(r.snapshot())=={"historicalOnly","status","route"}
    r.reset();assert r.briefing.view()["plan"] is None
print("Flight briefing: verified sidecar, consecutive arrivals, delayed matching, target conflict, divergence/clear/arrival, replay, scope, gap, long route cap and historical bridge isolation passed")

# The private visited catalogue is independently persisted and scoped; it must
# never make a historical point part of the session's ordered travel line.
from unittest.mock import patch
from contextlib import closing
from travel_history import TravelHistory
from journal_reader import live_version
import sqlite3

def journal_at(root,seconds,part=1):
    return root/("Journal."+(base+timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H%M%S")+f".{part:02}.log")

def closed_session(root,seconds,commander,rows,version="4.5.0.2",complete=True):
    path=journal_at(root,seconds)
    entries=[event("Fileheader",seconds,gameversion=version,part=1),
             event("LoadGame",seconds+1,Commander=commander,GameMode="Solo",Ship="type8",ShipID=42)]
    entries.extend(event("Location" if i==0 else "FSDJump",seconds+2+i,**row) for i,row in enumerate(rows))
    if complete:entries.append(event("Shutdown",seconds+2+len(rows)))
    write(path,*entries)
    return path

with TemporaryDirectory() as folder:
    root=Path(folder);journals=root/"journals";state=root/"state";journals.mkdir()
    # Same-commander previous Live observations, including a different
    # release version, may seed the catalogue; not the ongoing flight trail.
    closed_session(journals,-5000,"Synthetic",[point(1,"K"),point(2,"A"),point(80,"G")],version="4.4.0")
    closed_session(journals,-4000,"Synthetic",[point(3,"L")],complete=False)
    closed_session(journals,-3000,"Other",[point(4,"O")])
    closed_session(journals,-2000,"Synthetic",[point(5,"M")],version="3.8.0")
    path=journal_at(journals,0)
    write(path,event("Fileheader",0,gameversion="4.5.0.2",part=1),
          event("LoadGame",1,Commander="Synthetic",GameMode="Solo",Ship="type8",ShipID=42),
          event("Location",2,**point(10,"G")))
    reader=JournalReader(journals,mining_history_root=state)
    snap,_=live(reader);chart=frame(snap,None,age=1)["navigationMap"]
    assert chart["historyStatus"]=="ready" and chart["status"]=="local"
    assert len(chart["trail"])==1 and chart["trail"][0]["name"]==point(10)["StarSystem"]
    assert {r["name"] for r in chart["nearby"]}=={point(1)["StarSystem"],point(2)["StarSystem"]},chart
    assert all(r["historical"] and r["lastVisited"] and "address" not in r for r in chart["nearby"])
    assert not chart["route"]
    assert "travel-history.sqlite3" not in encode(frame(snap,None,age=1)).decode()
    # Unchanged polls and app restarts within the same session don't rescan files.
    with patch("travel_history.recover_visits",side_effect=AssertionError("Repeated historical scan")):
        snap,_=live(reader)
        snap,_=live(JournalReader(journals,mining_history_root=state))
        assert len(frame(snap,None,age=1)["navigationMap"]["nearby"])==2
    write(path,event("FSDJump",5,**point(11,"N")))
    snap,_=live(reader);chart=frame(snap,None,age=1)["navigationMap"]
    assert len(chart["trail"])==2
    assert next(r for r in chart["nearby"] if r["name"]==point(10)["StarSystem"])["historical"] is False
    write(path,event("Shutdown",6));live(reader)
    later=journal_at(journals,10)
    write(later,event("Fileheader",10,gameversion="4.5.0.2",part=1),
          event("LoadGame",11,Commander="Synthetic",GameMode="Solo",Ship="type8",ShipID=42),
          event("Location",12,**point(9,"K")))
    snap,_=live(JournalReader(journals,mining_history_root=state));chart=frame(snap,None,age=1)["navigationMap"]
    assert len(chart["trail"])==1 and {r["name"] for r in chart["nearby"]}=={
        point(i)["StarSystem"] for i in (1,2,10,11)}
    assert all(r["historical"] for r in chart["nearby"])
    # No saved catalogue geometry if the current scope is stale.
    assert frame(snap,None,age=6)["navigationMap"]["nearby"]==[]
    # Different folder/commander cannot retrieve the other catalogue.
    other_dir=root/"other";other_dir.mkdir()
    same=journal_at(other_dir,10)
    write(same,event("Fileheader",10,gameversion="4.5.0.2",part=1),
          event("LoadGame",11,Commander="Synthetic",GameMode="Solo",Ship="type8",ShipID=42),
          event("Location",12,**point(9)))
    s,_=live(JournalReader(other_dir,mining_history_root=state))
    assert frame(s,None,age=1)["navigationMap"]["nearby"]==[]
    write(later,event("Shutdown",13))
    different=journal_at(journals,20)
    write(different,event("Fileheader",20,gameversion="4.5.0.2",part=1),
          event("LoadGame",21,Commander="Other",GameMode="Solo",Ship="type8",ShipID=42),
          event("Location",22,**point(9)))
    s,_=live(JournalReader(journals,mining_history_root=state))
    assert {r["name"] for r in frame(s,None,age=1)["navigationMap"]["nearby"]}=={point(4)["StarSystem"]}
    with closing(sqlite3.connect(state/"travel-history.sqlite3")) as db:
        assert db.execute("SELECT count(*) FROM visits WHERE owner='synthetic'").fetchone()[0]>=4
        # Replaying old journal records never rolls a newer last-visit backwards.
        seen=db.execute("SELECT max(seen) FROM visits WHERE owner='synthetic'").fetchone()[0]
    live(JournalReader(journals,mining_history_root=state))
    with closing(sqlite3.connect(state/"travel-history.sqlite3")) as db:
        assert db.execute("SELECT max(seen) FROM visits WHERE owner='synthetic'").fetchone()[0]==seen
    # A corrupt local database cannot knock out the live map or journal reader.
    badstate=root/"badstate";badstate.mkdir()
    (badstate/"travel-history.sqlite3").write_bytes(b"not SQLite")
    s,_=live(JournalReader(journals,mining_history_root=badstate))
    chart=frame(s,None,age=1)["navigationMap"]
    assert chart["historyStatus"]=="storage_warning" and chart["status"]=="local" and len(chart["trail"])==1
print("Persistent tactical catalogue: bounded historical recovery, local scope, replay, session restart, separate trail, unchanged polls, storage failure passed")
