"""Race geometry, altitude references, session fences, timing and privacy."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from contextlib import closing
import math
import sys
import sqlite3

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
from race_courses import RaceCourseStore,new_checkpoint,normalize,capture_checkpoint
from race_runtime import RaceRun,intersection,gates,vector,angle
from race_guidance import target_for,project

R=1e6
BODY={"system":"Canyon","systemAddress":"42","body":"Canyon 1","planetRadius":R}
def deg(m):return math.degrees(m/R)
def p(x,y=0,alt=100,datum="radius",radius=30):
    return new_checkpoint("",deg(y),deg(x),radius,altitude=alt,datum=datum)
def course(*points,vehicle="Ship",layout="Point-to-point",laps=1):
    return {**BODY,"name":"Practice","vehicle":vehicle,"layout":layout,"laps":laps,"notes":"","checkpoints":list(points)}
def fix(x,y=0,t=0,alt=100,datum="radius",vehicle="Ship",**kw):
    sample={**BODY,"latitude":deg(y),"longitude":deg(x),"vehicle":vehicle,
            "sampleTime":t,"sourceTime":1000+t,"scopeToken":"scope","eligible":True,**kw}
    if datum is not None:sample.update(altitude=alt,altitudeDatum=datum)
    return sample
def reject(fn):
    try:fn()
    except ValueError:return
    raise AssertionError("Invalid input accepted")

c=course(p(0),p(500),p(1000))
r=RaceRun(c,fix(-250))
r.update(fix(250,t=1),1)
assert r.phase=="running" and r.next_index==1 and abs(r.started-.5)<1e-8
r.update(fix(1250,t=3),3)
assert r.phase=="finished" and abs(r.elapsed-2)<1e-8
# Diagnostics observe accepted receipts separately from position changes;
# a segment crossing multiple consecutive gates counts only once for cadence.
q=r.telemetry_quality()
assert (q["segments"],q["movingSegments"],q["crossings"],q["wideCrossings"])==(2,2,3,3)
assert q["meanFixGap"]==1.5 and q["maxFixGap"]==2 and q["maxCrossingGap"]==2
assert abs(q["maxPositionSpan"]-1000.1)<.001 and q["maxCrossingSpan"]==q["maxPositionSpan"]
assert not set(q)&{"latitude","longitude","altitude","system","body","scopeToken"}
before=q.copy();r.update(fix(1500,t=4),4);assert r.telemetry_quality()==before
r=RaceRun(c,fix(-250))
assert r.telemetry_quality()["meanFixGap"] is None
r.update(fix(-250),.1) # duplicate polled frame
r.update(fix(-250,t=.5),.5) # new timestamp but unchanged coordinates
r.update(fix(-250,t=1),1)
r.update(fix(250,t=1.25),1.25)
q=r.telemetry_quality()
assert q["segments"]==3 and q["movingSegments"]==1 and q["crossings"]==1
assert q["maxFixGap"]==.5 and q["maxMotionGap"]==1.25 and q["maxCrossingGap"]==.25
r.update(fix(25000,t=1.5),1.5)
assert r.phase=="aborted" and r.telemetry_quality()==q # rejected jump is not a sample
r=RaceRun(c,fix(-250))
r.update(None,10);r.update(fix(-200,t=10),10)
assert r.telemetry_quality()["reacquisitions"]==1 and r.telemetry_quality()["segments"]==0
r.update(fix(200,t=10.5),10.5)
assert r.telemetry_quality()["maxMotionGap"]==.5 and r.phase=="running"
# Small, densely sampled gate crossings are reported without a wider-span warning.
r=RaceRun(c,fix(-10));r.update(fix(10,t=.25),.25)
assert r.telemetry_quality()["crossings"]==1 and r.telemetry_quality()["wideCrossings"]==0
# AGL altitude can change with stable coordinates; the span is horizontal.
r=RaceRun(course(p(0,datum="terrain"),p(100,datum="terrain")),fix(-15,datum="terrain"))
r.update(fix(-15,t=.2,alt=120,datum="terrain"),.2)
assert r.telemetry_quality()["movingSegments"]==1 and r.telemetry_quality()["maxPositionSpan"]==0
print("Run-local telemetry measurements: receipt cadence, motion cadence, crossing span, rejection and privacy passed.")
# Fast segment may cross start and finish, but no reverse or stationary credit.
r=RaceRun(course(p(0),p(100)),fix(-100));r.update(fix(200,t=1),1)
assert r.phase=="finished" and abs(r.elapsed-1/3)<1e-8
r=RaceRun(c,fix(80));r.update(fix(-80,t=1),1);assert r.phase=="armed"
r.update(fix(-80,t=2),2);assert r.phase=="armed"
r.update(fix(80,t=3),3);assert r.phase=="running"
r.update(fix(1250,120,t=4),4);assert r.next_index==1
# No skipping a missed checkpoint. Travel backward and re-cross it.
r.update(fix(400,t=5),5);assert r.next_index==1
r.update(fix(600,t=6),6);assert r.next_index==2
r.update(fix(1200,t=7),7);assert r.phase=="finished"
# Altitude and across-track misses; signed heights and two references.
for y,alt,datum in ((0,145,"radius"),(40,100,"radius"),(22,122,"radius"),(0,100,"terrain"),(0,None,None)):
    r=RaceRun(c,fix(-200,y,alt=alt,datum=datum))
    r.update(fix(200,y,t=1,alt=alt,datum=datum),1)
    assert r.phase=="armed",(y,alt,datum)
r=RaceRun(c,fix(-200,alt=20))
r.update(fix(200,t=1,alt=180),1);assert r.phase=="running"
terrain=course(p(0,alt=-10,datum="terrain"),p(100,alt=200,datum="terrain"))
r=RaceRun(terrain,fix(-100,alt=-10,datum="terrain"))
r.update(fix(20,t=1,alt=-10,datum="terrain"),1);assert r.phase=="running"
r.update(fix(180,t=2,alt=200,datum="radius"),2);assert r.next_index==1
# No conversion on a DATUM change inside a segment.
r.update(fix(50,t=3,alt=200,datum="terrain"),3);assert r.next_index==1
r.update(fix(180,t=4,alt=200,datum="terrain"),4);assert r.phase=="finished"
# Ward against spurious altitude jumps, session/vehicle/body change and missing samples.
r=RaceRun(c,fix(-100,alt=0));r.update(fix(100,t=1,alt=100000),1);assert r.phase=="aborted"
for kw in ({"vehicle":"SRV"},{"scopeToken":"other"},{"body":"Canyon 2"},{"planetRadius":R*2},{"eligible":False}):
    # vehicle is explicit in fix() as well
    r=RaceRun(c,fix(-200));r.update(fix(200,t=1,**kw),1);assert r.phase=="aborted",kw
r=RaceRun(c,fix(-200));r.update(fix(200,t=1),1);r.update(None,6.1);assert r.phase=="aborted"
r=RaceRun(c,fix(-200));r.update(None,10);assert r.phase=="armed"
r.update(fix(200,t=10),10);assert r.phase=="armed" # no start across long gap
r.update(fix(-100,t=11),11);r.update(fix(100,t=12),12);assert r.phase=="running"
r=RaceRun(c,fix(-100));r.update(fix(20000,t=1),1);assert r.phase=="aborted"
r=RaceRun(c,fix(-100));r.update(fix(100,t=1,sourceTime=999),1);assert r.phase=="aborted"
# Coarse same-second source timestamps, distinct coordinates.
r=RaceRun(c,fix(-100));r.update(fix(100,t=.2,sourceTime=1000),.2);assert r.phase=="running"
r.update(fix(100,t=.4,sourceTime=1000),.4);assert r.next_index==1
# SRV uses horizontal gate range only.
srv=course(p(0,alt=None,datum=None),p(70,alt=None,datum=None),vehicle="SRV")
r=RaceRun(srv,fix(-30,vehicle="SRV",datum=None))
r.update(fix(30,t=1,vehicle="SRV",datum=None),1);assert r.phase=="running"
r.update(fix(100,t=2,vehicle="SRV",alt=900),2);assert r.phase=="finished"
# Two laps on a rectangular circuit: start lies on incoming north-to-south leg.
circuit=course(p(0,0),p(100,0),p(100,100),p(0,100),layout="Circuit",laps=2)
r=RaceRun(circuit,fix(0,25))
samples=[(0,-10),(90,0),(110,0),(100,90),(100,110),(10,100),(-10,100),(0,10),(0,-10)]
for i,(x,y) in enumerate(samples,1):r.update(fix(x,y,t=i),i)
assert r.phase=="running" and r.lap==2 and len(r.laps)==1 and r.next_index==1,(r.phase,r.lap,r.next_index)
for i,(x,y) in enumerate(samples[1:],len(samples)+1):r.update(fix(x,y,t=i),i)
assert r.phase=="finished" and len(r.laps)==2 and abs(sum(r.laps)-r.elapsed)<1e-8
# Antimeridian and pole legs are qualified by vectors rather than local lon subtraction.
dateline=course(new_checkpoint("Start",0,179.99,30,altitude=100,datum="radius"),
                new_checkpoint("Finish",0,-179.99,30,altitude=100,datum="radius"))
a=fix(0,longitude=179.98);b=fix(0,t=2,longitude=-179.98)
r=RaceRun(dateline,a);r.update(b,2);assert r.phase=="finished"
pole=course(new_checkpoint("Pole",90,0,30,altitude=100,datum="radius"),
            new_checkpoint("Exit",89.99,180,30,altitude=100,datum="radius"))
r=RaceRun(pole,fix(0,latitude=89.985,longitude=0))
r.update(fix(0,t=2,latitude=89.985,longitude=180),2);assert r.phase=="finished"
ambiguous=course(p(0),new_checkpoint("Antipode",0,180,30,altitude=100,datum="radius"))
reject(lambda:RaceRun(ambiguous,fix(-100)))
reject(lambda:RaceRun(course(p(0,alt=None,datum=None),p(100)),fix(-100)))
reject(lambda:RaceRun(course(p(0,alt=-R,datum="radius"),p(100)),fix(-100)))
reject(lambda:new_checkpoint("",0,0,30,altitude=10))
reject(lambda:new_checkpoint("",0,0,30,altitude=10,datum="unknown"))
assert capture_checkpoint(c,fix(0,alt=-230,datum="radius"),"",30)["altitude"]==-230
# Migration, bounded best, exact revision and commander isolation.
with TemporaryDirectory() as root:
    store=RaceCourseStore(root,"Pilot");store.path.parent.mkdir()
    with closing(sqlite3.connect(store.path)) as db,db:
        db.execute("CREATE TABLE courses (id TEXT PRIMARY KEY, revision TEXT NOT NULL, payload TEXT NOT NULL)")
        db.execute("PRAGMA user_version=1")
    saved=store.save({k:c[k] for k in ("name","vehicle","layout","laps","notes","checkpoints")},body_fix=BODY)
    ident,rev=saved["id"],saved["revision"]
    assert store.best(ident,rev) is None
    assert store.record_best(ident,rev,10)==10
    assert store.record_best(ident,rev,11)==10
    assert store.record_best(ident,rev,9)==9
    assert RaceCourseStore(root,"Other").best(ident,rev) is None
    unchanged=store.save({k:c[k] for k in ("name","vehicle","layout","laps","notes","checkpoints")},ident=ident,revision=rev)
    assert unchanged["revision"]==rev and store.best(ident,rev)==9
    edited=store.save({k:{**c,"name":"Edited"}[k] for k in ("name","vehicle","layout","laps","notes","checkpoints")},ident=ident,revision=rev)
    assert store.best(ident,rev) is None and store.best(ident,edited["revision"]) is None
    reject(lambda:store.record_best(ident,rev,1))
    assert store.list()==[edited]
# The flight director is read-only, scoped to the frozen practice target.
r=RaceRun(course(p(0),p(500)),fix(-200,alt=70,heading=350))
target=target_for(r)
before=(r.phase,r.next_index,r.lap,r.elapsed)
g=project(target,fix(-200,alt=70,heading=350),"scope",1000.4)
assert g["state"]=="live" and abs(g["distance"]-200)<1e-6 and abs(g["relative"]-100)<1e-6
assert g["heightError"]==30 and g["datum"]=="radius" and "gate" not in g and "scopeToken" not in g
assert (r.phase,r.next_index,r.lap,r.elapsed)==before
assert project(target,fix(-200,alt=70,heading=90),"scope",1002.01)["state"]=="waiting"
assert project(target,fix(-200,alt=70,heading=90),"wrong",1000) is None
assert project(target,fix(-200,alt=70), "scope",1000)["state"]=="heading"
assert project(target,fix(200,alt=70,heading=270),"scope",1000)["state"]=="approach"
assert project(target,fix(-200,alt=70,datum="terrain",heading=90),"scope",1000)["state"]=="height"
assert project(target,fix(-200,vehicle="SRV",heading=90),"scope",1000)["state"]=="waiting"
r.update(fix(200,t=1,heading=90),1)
assert target_for(r)["index"]==2 and target_for(r)["runId"]==target["runId"]
r.update(fix(600,t=2,heading=90),2)
assert project(target_for(r),None,"scope",1002)["state"]=="finished"
r=RaceRun(srv,fix(-30,vehicle="SRV",datum=None,heading=90))
g=project(target_for(r),fix(-30,vehicle="SRV",datum=None,heading=90),"scope",1000)
assert g["datum"]=="horizontal" and g["state"]=="live" and "heightError" not in g
# Pending arm uses an authoring scope as a fence, not a timing sample.
parked=fix(-300,scopeToken=(3,7,"body"))
r=RaceRun(c,None,approach=parked)
assert r.active and r.last is None and r.started is None and target_for(r) is None
r.update(None,100);assert r.active and r.elapsed is None
r.update(fix(10,t=101,scopeToken=(3,7,"body")),101)
assert r.active and r.phase=="armed" and r.started is None and r.telemetry_quality()["crossings"]==0
r.update(fix(-200,t=102,scopeToken=(3,7,"body")),102)
r.update(fix(200,t=103,scopeToken=(3,7,"body")),103)
assert r.phase=="running"
r=RaceRun(c,None,approach=parked)
r.update(fix(-300,t=1,scopeToken=(4,7,"body")),1);assert r.phase=="aborted"
r=RaceRun(c,None,approach=parked)
r.update(fix(-300,t=1,scopeToken=(3,8,"body")),1);assert r.phase=="aborted"
reject(lambda:RaceRun(c,None,approach={**parked,"eligible":False}))
reject(lambda:RaceRun(c,None,approach={**parked,"vehicle":"SRV"}))
# A long source gap before the start must reacquire, not interpolate or abort.
r=RaceRun(c,fix(-300,t=0,sourceTime=1000))
r.update(fix(200,t=1,sourceTime=1008),1)
assert r.phase=="armed" and r.started is None and r.telemetry_quality()["reacquisitions"]==1
r.update(fix(-200,t=2,sourceTime=1009),2)
r.update(fix(200,t=3,sourceTime=1010),3)
assert r.phase=="running"
r.update(fix(600,t=4,sourceTime=1018),4)
assert r.phase=="aborted"

print("Race runtime: altitude, direction, swept segments, laps, discontinuities, poles, antimeridian, migration and private PB passed.")

if "--bridge" in sys.argv:
    from hud_bridge import HudBridge,ALTITUDE_FROM_RADIUS
    import json
    with TemporaryDirectory() as temp:
        directory=Path(temp)
        now=datetime.now(timezone.utc)
        clock=100.
        bridge=HudBridge(port=0,clock=lambda:clock)
        bridge.state={"commander":"Pilot","sessionId":bridge.session,"system":{"name":"Canyon","address":"42"},"status":None}
        bridge.surface_scope=(directory,bridge.session,"Pilot","epoch","42","canyon 1",1,now-timedelta(seconds=1))
        bridge.published=clock
        flags=(1<<21)|(1<<24)
        raw={"event":"Status","timestamp":now.isoformat(),"Flags":flags|ALTITUDE_FROM_RADIUS,"Flags2":0,
             "BodyName":"Canyon 1","Latitude":0,"Longitude":0,"Altitude":-45,"PlanetRadius":R}
        def write(**changes):
            (directory/"Status.json").write_text(json.dumps({**raw,**changes}),encoding="utf-8")
        write()
        public,_=bridge.read_state()
        radial=bridge.race_observation()
        assert radial["altitude"]==-45 and radial["altitudeDatum"]=="radius" and radial["eligible"]
        assert "scopeToken" not in str(public) and "altitudeDatum" not in public["surfaceMining"]
        assert bridge.race_observation()==radial # shared recent read
        # Publish a private session target; each direct read solves a fresh
        # heading without replacing the ordinary coordinate-navigation target.
        run=RaceRun(course(p(100,alt=0),p(500)),radial)
        assert bridge.publish_race_guidance(target_for(run))
        write(Heading=80);clock+=.1
        public,_=bridge.read_state();g=public["raceGuidance"]
        assert g["state"]=="live" and abs(g["relative"]-10)<1e-6 and g["heightError"]==45
        assert "gate" not in g and "longitude" not in g and "scopeToken" not in g
        write(Heading=100);clock+=.1
        public,_=bridge.read_state();assert public["raceGuidance"]["relative"]<0
        # Missing direct heading cannot be recovered from the visual hold.
        write();clock+=.1
        public,_=bridge.read_state();assert public["raceGuidance"]["state"]=="heading"
        assert public["surfaceDisplay"]["heading"]==100
        bridge.publish_race_guidance(target_for(run))
        (directory/"Status.json").write_text("{",encoding="utf-8");clock+=.1
        public,_=bridge.read_state();assert public["raceGuidance"]["state"]=="waiting"
        assert public["surfaceDisplay"] is not None and "distance" not in public["raceGuidance"]
        clock+=.85;write();public,_=bridge.read_state()
        assert "raceGuidance" not in public
        assert bridge.publish_race_guidance(target_for(run))
        bridge.publish_race_guidance(None)
        public,_=bridge.read_state();assert "raceGuidance" not in public

        write(Flags=flags,Altitude=110);clock+=.3
        terrain=bridge.race_observation()
        assert terrain["altitudeDatum"]=="terrain" and terrain["altitude"]==110 and terrain["scopeToken"]==radial["scopeToken"]
        # The display can retain altitude, the race sample cannot.
        no_alt={k:v for k,v in raw.items() if k!="Altitude"}
        (directory/"Status.json").write_text(json.dumps(no_alt),encoding="utf-8");clock+=.3
        public,_=bridge.read_state()
        assert public["surfaceDisplay"]["altitude"]==110
        assert "altitude" not in bridge.race_observation()
        (directory/"Status.json").write_text("{",encoding="utf-8");clock+=.3
        public,_=bridge.read_state()
        assert public["surfaceDisplay"] is not None and bridge.race_observation() is None
        write(Flags=flags|(1<<1));clock+=.3
        landed=bridge.race_observation()
        assert landed and not landed["eligible"]
        write(Flags=flags);clock+=.3
        flying=bridge.race_observation()
        assert flying["eligible"] and flying["scopeToken"]!=radial["scopeToken"]
        write(Flags=flags,Flags2=1<<12);clock+=.3
        assert bridge.race_observation()["eligible"] is False
        write(Flags=(1<<21)|(1<<26));clock+=.3
        srv=bridge.race_observation();assert srv["vehicle"]=="SRV" and srv["scopeToken"]!=flying["scopeToken"]
        write(BodyName="Canyon 2");clock+=.3
        assert bridge.race_observation() is None
        write();clock+=.3
        assert bridge.race_observation()["scopeToken"]!=radial["scopeToken"]
        write(timestamp=(now+timedelta(seconds=10)).isoformat());clock+=.3
        assert bridge.race_observation() is None
        write(timestamp=(now-timedelta(seconds=10)).isoformat());clock+=.3
        assert bridge.race_observation() is None
        # Neither stale publication nor direct mode transition permits progression.
        clock+=6;write();assert bridge.race_observation() is None
    print("Race bridge: real Status.json altitude datum, no held fields, vehicle/clock/body fences and private projection passed.")


    # End-to-end exercise: separate simulated journal liveness from an old
    # stationary Status timestamp. Create two gates, reopen the saved course,
    # queue arm, acquire a fresh approach, cross both gates and preserve PB.
    # Verify the actual HUD receiver accepts guidance and clears on abort.
    from unittest.mock import patch
    sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
    from race_guidance_frame import sanitize_race_guidance
    for vehicle,vehicle_flags in (("Ship",18939912),("Fighter",(1<<21)|(1<<25))):
        with TemporaryDirectory() as temp:
            directory=Path(temp)
            wall=datetime.now(timezone.utc);clock=100.
            bridge=HudBridge(port=0,clock=lambda:clock)
            bridge.state={"commander":"Pilot","sessionId":bridge.session,"system":{"name":"Canyon","address":"42"},"status":None}
            bridge.surface_scope=(directory,bridge.session,"Pilot","epoch","42","canyon 1",1,wall-timedelta(minutes=5))
            bridge.published=clock
            raw={"event":"Status","Flags":vehicle_flags,"Flags2":0,"BodyName":"Canyon 1","Latitude":0.,
                 "Altitude":36,"PlanetRadius":R,"Heading":90}
            def write_at(x,age=0):
                payload={**raw,"Longitude":deg(x),"timestamp":(wall-timedelta(seconds=age)).isoformat()}
                (directory/"Status.json").write_text(json.dumps(payload),encoding="utf-8")
            def advance(x,seconds,age=0):
                global wall,clock
                wall+=timedelta(seconds=seconds);clock+=seconds;bridge.published=clock;write_at(x,age)
            with patch("hud_bridge.datetime") as dt:
                dt.now.side_effect=lambda *_:wall
                write_at(0,20)
                start=bridge.race_capture_observation()
                assert start["reportedAgeSeconds"]==20 and start["altitude"]==36 and start["vehicle"]==vehicle
                advance(1500,8,age=6)
                end=bridge.race_capture_observation()
                fields={"name":"Stationary acceptance course","vehicle":vehicle,"layout":"Point-to-point","laps":1,"notes":"",
                        "checkpoints":[capture_checkpoint(start,start,"Start",500),capture_checkpoint(start,end,"Finish",500)]}
                store=RaceCourseStore(directory,"Pilot")
                saved=store.save(fields,body_fix=start)
                reopened=store.list()[0];assert reopened==saved
                advance(-450,10,age=8)
                assert bridge.race_observation() is None
                run=RaceRun(reopened,None,approach=bridge.race_capture_observation())
                assert run.active and target_for(run) is None
                advance(-450,1)
                fresh=bridge.race_observation();run.update(fresh,clock)
                assert run.phase=="armed" and run.started is None
                assert bridge.publish_race_guidance(target_for(run))
                public,_=bridge.read_state()
                frame={"connected":True,"currentSystem":"Canyon"}
                hud=sanitize_race_guidance(public["raceGuidance"],frame,now=wall.timestamp())
                assert hud["vehicle"]==vehicle and hud["state"]=="live" and hud["index"]==1 and hud["heightError"]==0
                advance(300,2);run.update(bridge.race_observation(),clock)
                assert run.phase=="running" and run.next_index==1
                assert bridge.publish_race_guidance(target_for(run))
                public,_=bridge.read_state()
                hud=sanitize_race_guidance(public["raceGuidance"],frame,now=wall.timestamp())
                assert hud["index"]==2 and hud["state"]=="live"
                advance(1800,3);run.update(bridge.race_observation(),clock)
                assert run.phase=="finished" and run.elapsed>0
                assert store.record_best(saved["id"],saved["revision"],run.elapsed)==run.elapsed
                assert RaceCourseStore(directory,"Pilot").best(saved["id"],saved["revision"])==run.elapsed
                assert bridge.publish_race_guidance(target_for(run))
                public,_=bridge.read_state()
                assert sanitize_race_guidance(public["raceGuidance"],frame,now=wall.timestamp())["state"]=="finished"
                bridge.publish_race_guidance(None)
                public,_=bridge.read_state();assert "raceGuidance" not in public
    print("Race acceptance (Ship and Fighter): stationary authoring to persisted PB, delayed arm, two crossings, HUD handoff and clear passed.")

    # Actual journal reader + bridge publication. A fighter/mothership
    # round-trip between direct reads must invalidate the queued start and
    # HUD lease, even if the current vehicle name is again Fighter.
    from journal_reader import JournalReader
    with TemporaryDirectory() as temp:
        directory=Path(temp)
        epoch=datetime.now(timezone.utc)-timedelta(seconds=40)
        journal=directory/("Journal."+epoch.strftime("%Y-%m-%dT%H%M%S")+".01.log")
        def event(sec,kind,**fields):
            with journal.open("a",encoding="utf-8") as stream:
                stream.write(json.dumps({"timestamp":(epoch+timedelta(seconds=sec)).isoformat(),"event":kind,**fields})+"\n")
        def status(sec,flags,**fields):
            (directory/"Status.json").write_text(json.dumps({
                "event":"Status","timestamp":(epoch+timedelta(seconds=sec)).isoformat(),
                "Flags":flags,"Flags2":0,"BodyName":"Canyon 1","Latitude":0.,
                "Longitude":deg(-450),"Altitude":36,"PlanetRadius":R,"Heading":90,**fields}),encoding="utf-8")
        ship_flags=(1<<21)|(1<<24)
        fighter_flags=(1<<21)|(1<<25)
        event(0,"Fileheader",gameversion="4.5.0.2",part=1)
        event(1,"LoadGame",Commander="Pilot",GameMode="Solo",Ship="Type8",ShipID=42)
        event(2,"Location",StarSystem="Canyon",SystemAddress=42,StarPos=[0,0,0])
        event(3,"ApproachBody",StarSystem="Canyon",SystemAddress=42,Body="Canyon 1",BodyID=1)
        event(4,"LaunchFighter",PlayerControlled=False)
        status(35,ship_flags)
        class ContinuityShadow:
            def reset(self,*args):pass
            def observe(self,*args):pass
            def snapshot(self):return {}
        reader=JournalReader(directory,shadow_surveyor=ContinuityShadow())
        reader.poll() # initial historical catch-up
        event(34,"Progress",Combat=1) # fresh append qualifies HUD compatibility
        bridge=HudBridge(port=0,preferences_root=directory)
        def publish():
            snapshot=reader.poll()
            snapshot["hudCompatibilityReady"]=reader.reporting_evidence(snapshot,require_recent=False)
            assert snapshot["hudCompatibilityReady"]
            bridge.publish(snapshot,surface_directory=directory)
            return snapshot["hudObservation"]
        initial=publish()
        assert initial["raceVehicleTransition"] is None
        assert bridge.race_capture_observation()["vehicle"]=="Ship"
        event(36,"LaunchFighter",PlayerControlled=True)
        transition=publish()["raceVehicleTransition"]
        assert transition[1]=="fighter"
        assert bridge.race_capture_observation() is None # old ship report
        status(37,fighter_flags)
        fighter=bridge.race_capture_observation()
        assert fighter["vehicle"]=="Fighter"
        model=course(p(0,alt=36,datum="terrain"),p(1500,alt=36,datum="terrain"),vehicle="Fighter")
        run=RaceRun(model,None,approach=fighter)
        event(38,"VehicleSwitch",To="Mothership")
        event(38,"VehicleSwitch",To="Fighter")
        switched=publish()["raceVehicleTransition"]
        assert switched[1]=="fighter" and switched[2]==transition[2]+2
        assert bridge.race_capture_observation() is None # same vehicle, old report
        assert bridge.race_context_token()!=run.pending_scope
        status(39,fighter_flags)
        fix=bridge.race_observation()
        assert fix is not None and fix["vehicle"]=="Fighter"
        run.update(fix,fix["sampleTime"])
        assert run.phase=="aborted"
        run=RaceRun(model,fix)
        assert bridge.publish_race_guidance(target_for(run))
        event(39,"FighterDestroyed")
        publish()
        assert bridge.race_capture_observation() is None and bridge.race_observation() is None
        assert bridge.race_context_token()!=run.token
        assert "raceGuidance" not in bridge.read_state()[0]
        status(40,ship_flags)
        # This synthetic frame may be marginally future on a fast runner;
        # the explicit capture remains subject to the regular clock check.
        assert bridge.race_capture_observation()["vehicle"]=="Ship"
    print("Fighter transitions: NPC launch, player launch, stale Status, round-trip vehicle switch and destruction passed through the real journal reader.")
