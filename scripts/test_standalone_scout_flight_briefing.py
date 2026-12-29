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
    intel_size=len(json.dumps(original["navigationMap"]["intelligence"],ensure_ascii=True,separators=(",",":")).encode("ascii"))-2
    with patch.object(command_deck_model,"MAX_FRAME",size-intel_size-100):
        reduced=frame(snap,None,age=1)
        assert reduced["navigationMap"]["overview"] is None
        assert reduced["navigationMap"]["route"]==tactical["route"] and reduced["flightBriefing"]==original["flightBriefing"]
        assert len(encode(reduced))<=size-intel_size-99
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

# Map intelligence: exact identities, per-field record dates, local journal
# fallback, nonblocking cached community reuse and bounded renderer projection.
from map_intelligence import read_cache,MapCache,candidates,project as map_project
from shadow_intelligence import load_core
from queue import Queue
from time import time

with TemporaryDirectory() as folder:
    root=Path(folder);core=load_core();store=core.Store(root,b"x"*32,90,64)
    try:
        ident={"address":str(point(1)["SystemAddress"]),"name":point(1)["StarSystem"],"coordinates":point(1)["StarPos"]}
        other={"address":str(point(2)["SystemAddress"]),"name":point(2)["StarSystem"],"coordinates":point(2)["StarPos"]}
        def z(s):return tick(s).replace("+00:00","Z")
        def row(kind,s,**kw):return {**event(kind,s,**kw),"timestamp":z(s)}
        # The fetched date is newer, but only individual provider record
        # dates can supersede the journal. An explicit zero is not missing.
        report={"address":ident["address"],"name":ident["name"],"source":"Spansh","updatedAt":z(5),
                "population":8000000000,"government":"Democracy","security":"High Security","economy":"Refinery",
                "controllingFaction":"Known faction","bgsFields":{"population":{"updatedAt":z(30),"source":"EliteHub Vault"},
                   "security":{"updatedAt":z(5),"source":"Spansh"},"government":{"updatedAt":z(99999),"source":"Spansh"}},
                "stations":[{"name":"Example Station","marketId":"101","type":"Coriolis Starport","updatedAt":z(10)},
                   {"name":"Moving Carrier","marketId":"102","type":"Fleet Carrier","updatedAt":z(10)},
                   {"name":"Construction Site: A","marketId":"103","type":"Outpost","updatedAt":z(10)}]}
        context={}
        with store.db:
            store.remember({"address":ident["address"],"name":ident["name"],"fetchedAt":time()-1,"data":report})
            store.remember({"address":other["address"],"name":other["name"],"fetchedAt":time()-1,
                "data":{**report,"name":"Wrong system","address":other["address"]}})
            store.record(row("Fileheader",0,gameversion="4.5.0.2"),context,False)
            store.record(row("LoadGame",1,Commander="Private Pilot"),context,False)
            store.record(row("Location",20,**point(1),Population=0,SystemGovernment_Localised="Dictatorship",
                SystemSecurity_Localised="Low Security",SystemSecondEconomy_Localised="Extraction"),context,False)
            store.record(row("Docked",21,**point(1),StationName="Local Outpost",MarketID=104,StationType="Outpost"),context,False)
            # Historical Legacy data must not overwrite the Live view.
            store.record(row("Fileheader",22,gameversion="3.8.0.1"),context,False)
            store.record(row("Location",40,**point(1),Population=123,SystemGovernment_Localised="Legacy government"),context,False)
        result=read_cache(store,[ident,other])
        item=next(x for x in result if x["address"]==ident["address"])
        values={k:v["value"] for k,v in item["fields"].items()}
        assert values=={"population":8000000000,"government":"Dictatorship","security":"Low Security",
            "economy":"Refinery","controllingFaction":"Known faction","secondaryEconomy":"Extraction"},values
        assert [r["name"] for r in item["stations"]]==["Example Station","Local Outpost"]
        assert not next(x for x in result if x["address"]==other["address"])["fields"]
        assert b"Private Pilot" not in json.dumps(result).encode()
    finally:
        store.db.close()
    # Queue requests are nonblocking, bounded and never associated to the
    # newly selected system just because an earlier reply arrived late.
    pending=[];clock=[0.]
    cache=MapCache(lambda batch,reply:pending.append((batch,reply)) or True,clock=lambda:clock[0])
    assert cache.view([ident])==[] and len(pending)==1
    assert cache.view([other])==[] and len(pending)==1
    pending[0][1].put_nowait(result)
    clock[0]=2.
    assert cache.view([other])==[] and len(pending)==2
    assert cache.view([ident])[0]["address"]==ident["address"]
    # No date/source/ID leaks into renderer fields; current journal can fill
    # missing cache records without granting any provider or writer access.
    system={"name":ident["name"],"address":ident["address"],"coordinates":ident["coordinates"],
        "observedAt":z(50),"source":"Location"}
    visits=[{"name":ident["name"],"address":ident["address"],"coordinates":ident["coordinates"],
        "observedAt":z(50),"arrival":"Location"}]
    raw={"visits":visits,"route":[],"cachedIntelligence":result}
    tactical=tactical_projection(raw,system,{},z(50))
    hud={"journalSystem":{"system":ident["name"],"address":ident["address"],"timestamp":z(50),
        "source":"Location","population":0,"controllingFaction":"Current faction"}}
    projected=map_project(raw,tactical,system,hud,z(50))
    assert len(projected)==1 and projected[0]["fields"]["population"]==0
    assert projected[0]["fields"]["controllingFaction"]=="Current faction"
    assert projected[0]["knownStations"]==2 and projected[0]["lastVisited"]
    assert "address" not in projected[0] and "source" not in json.dumps(projected)
    assert not map_project(raw,{"status":"unavailable"},system,hud,z(50))
    assert map_project({"visits":visits},tactical,system,hud,z(50))[0]["fields"]["population"]==0
print("Map intelligence: dated exact identities, cache fallback, Live-only observations, mobile facility exclusion, bounded nonblocking queue, zero population and private frame isolation passed")

# Search is independent of the tactical radius, owner- and folder-scoped,
# and a bookmark never grants access to a fabricated or unvisited position.
from map_browser import project as browser_project
from map_intelligence import candidates
with TemporaryDirectory() as folder:
    root=Path(folder);journals=root/"journals";state=root/"state";journals.mkdir()
    closed_session(journals,-5000,"Synthetic",[point(i,"K") for i in range(30,61)])
    closed_session(journals,-4000,"Other",[point(99,"G")])
    path=journal_at(journals,0)
    write(path,event("Fileheader",0,gameversion="4.5.0.2",part=1),
          event("LoadGame",1,Commander="Synthetic",GameMode="Solo",Ship="type8",ShipID=42),
          event("Location",2,**point(1,"G")))
    reader=JournalReader(journals,mining_history_root=state)
    snap,_=live(reader)
    raw=snap["navigationMap"];nav=reader.navigation.system
    browser=reader.travel_history.browser
    def browse(request=None):return browser.view("Synthetic",nav,raw["history"],request)
    initial=browse();scope=initial["scope"]
    assert scope and initial["rows"]==[] and initial["bookmarks"]=={}
    def req(kind,seq,**keys):return {"kind":kind,"scope":scope,"sequence":seq,**keys}
    matches=browse(req("search",1,query="TEST SYSTEM"))
    assert len(matches["rows"])==20 and matches["more"] and matches["sequence"]==1
    exact=browse(req("search",2,query="test system 60"))
    assert len(exact["rows"])==1 and exact["rows"][0]["coordinates"]==point(60)["StarPos"]
    assert browse(req("search",3,query="test system 99"))["rows"]==[]
    assert browse(req("search",4,query="' OR 1=1 --"))["rows"]==[]
    pin=req("set_home",5,name=point(60)["StarSystem"],coordinates=point(60)["StarPos"])
    result=browse(pin)
    assert result["result"]=="ok" and result["bookmarks"]["home"]["name"]==pin["name"]
    assert browse({**req("clear_home",6),"scope":"f"*32})["bookmarks"]["home"]["name"]==pin["name"]
    assert browse(req("set_hq",7,name=point(99)["StarSystem"],coordinates=point(99)["StarPos"]))["result"]=="not_visited"
    result=browse(req("search",8,query="test system 60"))
    raw["browser"]=result
    projected=browser_project(result,nav["observedAt"])
    assert projected["rows"][0]["name"]==pin["name"] and "address" not in json.dumps(projected)
    assert any(p["name"]==pin["name"] for p in candidates(raw,nav))
    chart=frame(snap,None,age=1)["navigationMap"]
    assert chart["browser"]["bookmarks"]["home"]["name"]==pin["name"]
    assert not frame(snap,None,age=6)["navigationMap"].get("browser")
    again=JournalReader(journals,mining_history_root=state)
    snap2,_=live(again)
    other=again.travel_history.browser
    persisted=other.view("Synthetic",again.navigation.system,snap2["navigationMap"]["history"])
    assert persisted["scope"]!=scope and persisted["bookmarks"]["home"]["name"]==pin["name"]
    assert not other.view("Other",again.navigation.system,snap2["navigationMap"]["history"])["scope"]
    assert not browser.view("Synthetic",nav,{"status":"unavailable"})["scope"]
    renewed=browse();assert renewed["scope"]!=scope and renewed["bookmarks"]["home"]["name"]==pin["name"]
    assert browse({**req("clear_home",9),"scope":renewed["scope"]})["bookmarks"]=={}
    from personal_bookmarks import BookmarkStore
    new_scope=renewed["scope"]
    def personal(kind,seq,**keys):return {"kind":kind,"scope":new_scope,"sequence":seq,**keys}
    store=BookmarkStore(state,"Synthetic")
    saved=browse(personal("personal_save",10,name=pin["name"],coordinates=pin["coordinates"]))
    assert saved["result"]=="saved_personal" and saved["personal"]["total"]==1
    assert saved["bookmarks"]=={} and store.list()[0]["address"] is not None
    assert browse(personal("personal_save",11,name=pin["name"],coordinates=pin["coordinates"]))["result"]=="already_saved"
    assert browse(personal("personal_save",12,name=point(99)["StarSystem"],coordinates=point(99)["StarPos"]))["result"]=="not_visited"
    assert len(store.list())==1
    assert browse(personal("personal_search",13,query="test system 60"))["personal"]["matched"]==1
    assert browse(personal("personal_search",12,query="bad replay"))["personal"]["query"]=="test system 60"
    assert browse({**personal("personal_save",14,name=point(30)["StarSystem"],coordinates=point(30)["StarPos"]),"scope":scope})["personal"]["total"]==1
    raw["browser"]=browse()
    private_chart=frame(snap,None,age=1)["navigationMap"]["browser"]["personal"]
    assert private_chart["total"]==1 and private_chart["rows"][0]["system"]==pin["name"]
    assert "address" not in json.dumps(private_chart) and "revision" not in json.dumps(private_chart)
    assert not frame(snap,None,age=6)["navigationMap"].get("browser")
    assert not browser.view("Other",nav,raw["history"])["scope"]
print("Travel search: remote catalogue, bounded results, literal match, bookmark persistence, exact identity, scope and stale isolation passed")
