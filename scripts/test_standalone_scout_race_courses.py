"""Surface course storage, exact-body capture, distance preview and native UI."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import math
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
from race_courses import (RaceCourseStore,qualified_fix,new_checkpoint,capture_checkpoint,preview,
                          angular_distance,normalize,MAX_COURSES,MAX_CHECKPOINTS)

now=datetime(2026,12,29,12,tzinfo=timezone.utc)
state={"commander":"Pilot","sessionId":"session","system":{"name":"Test","address":"18446744073709551615"},
       "surfaceRead":{"state":"live","retainedFields":[]},
       "surfaceMining":{"bodyName":"Test 1 A","systemAddress":"18446744073709551615","hasLatLong":True,
                        "latitude":0,"longitude":179.9,"planetRadius":1e6,"surfaceObservedAt":now.isoformat()}}
fix=qualified_fix(state,0,"Pilot",now)
assert fix=={"system":"Test","systemAddress":"18446744073709551615","body":"Test 1 A","planetRadius":1e6,"latitude":0.,"longitude":179.9}
for change in ({"commander":"Other"},{"sessionId":""},{"surfaceRead":{"state":"brief_surface_gap"}},
               {"surfaceRead":{"state":"clock_lead_display_only"}},{"surfaceMining":None},
               {"system":{"name":"Other","address":"18446744073709551615"}}):
    assert qualified_fix({**state,**change},0,"Pilot",now) is None
for change in ({"bodyName":"Other A 1"},{"systemAddress":"5"},{"hasLatLong":False},{"latitude":91},
               {"longitude":True},{"planetRadius":0},{"surfaceObservedAt":(now-timedelta(seconds=6)).isoformat()},
               {"surfaceObservedAt":(now+timedelta(seconds=1)).isoformat()}):
    bad={**state,"surfaceMining":{**state["surfaceMining"],**change}}
    assert qualified_fix(bad,0,"Pilot",now) is None,change
assert qualified_fix(state,5.1,"Pilot",now) is None
assert qualified_fix(state,0,"Other",now) is None
assert qualified_fix({**state,"surfaceMining":{**state["surfaceMining"],"planetRadius":None}},0,"Pilot",now)["planetRadius"] is None

def rejects(fn):
    try:fn()
    except ValueError:return
    raise AssertionError("Invalid action accepted")

def fields(**kw):
    return {"name":"Canyon Sprint","vehicle":"Ship","layout":"Point-to-point","laps":1,"notes":"","checkpoints":[],**kw}

a=capture_checkpoint(fix,fix,"Start",25)
b=new_checkpoint("Finish",0,-179.9,25)
c=new_checkpoint("Turn",.2,-179.9,25)
assert abs(angular_distance(a,b)-math.radians(.2))<1e-12
assert abs(angular_distance(new_checkpoint("",90,0),new_checkpoint("",90,180)))<1e-12
assert new_checkpoint("",0,180)["longitude"]==-180
rejects(lambda:capture_checkpoint(fix,{**fix,"body":"Test 1 B"},"Wrong",25))
rejects(lambda:capture_checkpoint(fix,{**fix,"systemAddress":"2"},"Wrong",25))
rejects(lambda:capture_checkpoint(fix,{**fix,"planetRadius":2e6},"Wrong",25))
for bad in ((float("nan"),0,1),(0,float("inf"),1),(True,0,1),(0,181,1),(0,0,0),(0,0,10001)):
    rejects(lambda:new_checkpoint("",*bad))
for f in (fields(vehicle="Unknown"),fields(laps=2),fields(layout="Circuit",laps=True),fields(name=""),
          fields(checkpoints=[a,a]),fields(checkpoints=[a,{**b,"id":a["id"]}]),
          fields(checkpoints=[a,new_checkpoint("Duplicate",0,179.9)]),
          fields(layout="Circuit",checkpoints=[a,b,new_checkpoint("Same start",0,179.9)]),
          fields(checkpoints=[new_checkpoint("",i,0) for i in range(MAX_CHECKPOINTS+1)])):
    rejects(lambda:normalize(f))
model=preview({**fix,**fields(checkpoints=[a,b])})
assert model["ready"] and abs(model["totalDistance"]-math.radians(.2)*1e6)<.01
model=preview({**fix,**fields(layout="Circuit",laps=3,checkpoints=[a,b,c])})
assert model["ready"] and len(model["legs"])==3 and abs(model["totalDistance"]-model["lapDistance"]*3)<.01
assert not preview({**fix,**fields(layout="Circuit",checkpoints=[a,b])})["ready"]
assert preview({**fix,**fields(checkpoints=[a,new_checkpoint("",0,179.90001,25)])})["overlapLegs"]==[1]
assert preview({**fix,"planetRadius":None,**fields(checkpoints=[a,b])})["totalDistance"] is None

with TemporaryDirectory() as root:
    store=RaceCourseStore(root,"Pilot")
    assert store.list()==[] and not store.path.exists()
    course=store.save(fields(checkpoints=[a,b]),body_fix=fix)
    assert course["systemAddress"]==fix["systemAddress"] and course["checkpoints"]==[a,b]
    assert RaceCourseStore(root,"PILOT").list()==[course] and RaceCourseStore(root,"Other").list()==[]
    edited=store.save(fields(name="Canyon Grand Prix",layout="Circuit",vehicle="SRV",laps=5,checkpoints=[a,c,b]),
                      ident=course["id"],revision=course["revision"],body_fix={**fix,"body":"Test 2"})
    assert edited["body"]==course["body"] and edited["revision"]!=course["revision"]
    assert edited["checkpoints"]==[a,c,b]
    rejects(lambda:store.save(fields(),ident=course["id"],revision=course["revision"]))
    rejects(lambda:store.delete(course["id"],course["revision"]))
    rejects(lambda:store.save(fields(),ident=edited["id"],revision=edited["revision"],radius_evidence={**fix,"body":"Test 2"}))
    rejects(lambda:store.save(fields(),ident=edited["id"],revision=edited["revision"],radius_evidence={**fix,"planetRadius":2e6}))
    unknown=store.save(fields(name="Draft"),body_fix={**fix,"planetRadius":None})
    known=store.save(fields(name="Draft",checkpoints=[a]),ident=unknown["id"],revision=unknown["revision"],radius_evidence=fix)
    assert known["planetRadius"]==1e6 and not preview(known)["ready"]
    for i in range(MAX_COURSES-2):store.save(fields(name=f"Course {i}"),body_fix=fix)
    rejects(lambda:store.save(fields(name="Overflow"),body_fix=fix))
    assert len(store.list())==MAX_COURSES
    store.delete(edited["id"],edited["revision"])
    assert len(store.list())==MAX_COURSES-1
    corrupt=RaceCourseStore(root,"Corrupt");corrupt.path.write_bytes(b"broken course database")
    try:corrupt.list()
    except Exception:pass
    else:raise AssertionError("Corrupt storage accepted")
    assert corrupt.path.read_bytes()==b"broken course database"
    assert store.path.parent.name=="race-courses" and "Pilot" not in store.path.name

deck=(ROOT/"standalone/scout/command_deck.html").read_text(encoding="utf-8")
actions=(ROOT/"standalone/scout/command_deck_actions.py").read_text(encoding="utf-8")
assert '["Race courses","race_courses"]' in deck and '"race_courses":None' in actions
assert '"surface_destinations","personal_bookmarks","exit_scout","race_courses"' in actions
print("Race courses: exact-body capture, revision fences, geometry, draft and capacity checks passed.")

# These checks require no Tk window or active Elite game.
from types import SimpleNamespace
from unittest.mock import patch
from race_course_ui import current_fix,capture_unavailable
class App:
    closed=False;deck_hidden=False;generation=0
    last_snapshot={"status":"observed","unread":False,
        "observation":{"commander":"Pilot","system":"Test","system_timestamp":now.isoformat(),
                       "system_source":"FSDJump","shutdown_observed":False},
        "navigationObservation":{"system":{"name":"Test","address":"18446744073709551615",
                "coordinates":[1,2,3],"observedAt":now.isoformat(),"source":"FSDJump"}}}
    def deck_journal_scope(self):
        return (self.generation,self.last_snapshot["observation"]["commander"]) if self.last_snapshot else None
app=App()
app.last_snapshot=deepcopy(app.last_snapshot)
live=deepcopy(state)
live["surfaceMining"]["surfaceObservedAt"]=datetime.now(timezone.utc).isoformat()
app.hud_bridge=SimpleNamespace(read_state=lambda:(live,0))
scope=app.deck_journal_scope()
# No motion or change in coordinates is required for a fresh capture.
for _ in range(3):
    capture,reason=current_fix(app,scope)
    assert capture==fix and reason is None
app.last_snapshot["dashboard"]={"status":"observed","Flags":1<<25,"timestamp":datetime.now(timezone.utc).isoformat()}
capture,reason=current_fix(app,scope)
assert capture is None and "fighter" in reason
del app.last_snapshot["dashboard"]
live["surfaceMining"]["surfaceObservedAt"]=(datetime.now(timezone.utc)-timedelta(seconds=10)).isoformat()
capture,reason=current_fix(app,scope)
assert capture is None and "over 5 seconds old" in reason
live["surfaceMining"]=None
for detail,phrase in (("status_read_gap","unreadable"),("body_not_current","does not match"),
                      ("surface_fields_missing","latitude/longitude"),("small_clock_lead","ahead"),
                      ("journal_scope_unavailable","journal context")):
    live["surfaceRead"]={"state":"scope_unavailable","reason":detail}
    capture,reason=current_fix(app,scope)
    assert capture is None and phrase in reason,(capture,reason)
app.last_snapshot=None
assert "commander journal" in capture_unavailable(app,scope)
print("Race capture: stationary fresh fix, fighter rejection, stale timestamp and specific rejection diagnostics passed.")

if "--ui" in sys.argv:
    import tkinter as tk
    from race_course_ui import RaceCourseDialog
    with TemporaryDirectory() as root:
        app=App();app.preferences_root=Path(root);app.root=tk.Tk();app.root.withdraw()
        live=deepcopy(state);live["surfaceMining"]["surfaceObservedAt"]=datetime.now(timezone.utc).isoformat()
        app.hud_bridge=SimpleNamespace(read_state=lambda:(live,0))
        dialog=RaceCourseDialog(app)
        try:
            app.root.update_idletasks()
            assert dialog.store is not None
            dialog.new();assert dialog.course["body"]=="Test 1 A"
            dialog.vars["name"].set("Race course")
            dialog.capture();assert len(dialog.points)==1
            # A transient unverified journal must hide, not discard, the
            # private in-memory edit. Preserve un-applied point text too.
            app.root.update_idletasks()
            dialog.vars["notes"].set("Unfinished test")
            dialog.point_vars["name"].set("Unapplied checkpoint text")
            dialog.point_vars["radius"].set("500")
            old_snapshot=app.last_snapshot
            captured=deepcopy(dialog.points)
            app.last_snapshot=None;dialog.poll()
            assert dialog.course is None and not dialog.points and not dialog.courses
            assert dialog.vars["name"].get()=="" and dialog.point_vars["name"].get()==""
            assert dialog.paused_edit is not None and str(dialog.controls["capture"].cget("state"))=="disabled"
            dialog.poll();assert dialog.paused_edit is not None
            app.last_snapshot=old_snapshot;dialog.poll();app.root.update_idletasks()
            assert dialog.paused_edit is None and dialog.points==captured
            assert dialog.vars["name"].get()=="Race course" and dialog.vars["notes"].get()=="Unfinished test"
            assert dialog.point_vars["name"].get()=="Unapplied checkpoint text" and dialog.point_vars["radius"].get()=="500"
            assert "Course restored" in dialog.status.get()
            dialog.point_vars["name"].set("Finish");dialog.point_vars["latitude"].set("0");dialog.point_vars["longitude"].set("-179.9")
            dialog.add_manual();assert len(dialog.points)==2
            dialog.move(-1);assert dialog.points[0]["name"]=="Finish"
            dialog.save();assert len(dialog.courses)==1 and not dialog.dirty()
            # Wrong body does not capture a new checkpoint.
            live["surfaceMining"]["bodyName"]="Test 2"
            dialog.capture();assert len(dialog.points)==2
            # Native practice arm, crossing and persisted revision-scoped best.
            from time import monotonic
            radius=1e6
            degrees=lambda metres:math.degrees(metres/radius)
            sprint=dialog.store.save(fields(name="Sprint",checkpoints=[
                new_checkpoint("Start",0,0,30,altitude=100,datum="radius"),
                new_checkpoint("Finish",0,degrees(100),30,altitude=100,datum="radius")]),body_fix=fix)
            dialog.load_course(sprint)
            at=monotonic()
            sample={**fix,"commander":"Pilot","latitude":0.,"longitude":degrees(-100),"vehicle":"Ship","eligible":True,
                    "altitude":100,"altitudeDatum":"radius","scopeToken":"race","sourceTime":1000.,"sampleTime":at}
            app.hud_bridge=SimpleNamespace(race_observation=lambda:dict(sample),read_state=lambda:(live,0))
            dialog.arm();assert dialog.run.active and str(dialog.controls["save"].cget("state"))=="disabled"
            assert "waiting for a new observable fix" in dialog.quality.get()
            app.last_snapshot=None;dialog.poll()
            assert dialog.run is None and dialog.paused_edit["aborted"] is True
            app.last_snapshot=old_snapshot;dialog.poll()
            assert dialog.course["id"]==sprint["id"] and dialog.run is None
            assert "Practice stopped" in dialog.status.get()
            dialog.arm();assert dialog.run.active
            sample.update(longitude=degrees(200),sourceTime=1001.,sampleTime=at+1)
            with patch("race_course_ui.time.monotonic",return_value=at+1):dialog.poll()
            assert dialog.run.phase=="finished" and dialog.best is not None and abs(dialog.best-1/3)<.001
            assert "1 fix interval ·" in dialog.quality.get() and "Gate crossings 2" in dialog.quality.get()
            assert "2 wider than gate diameter" in dialog.quality.get()
            assert dialog.store.best(sprint["id"],sprint["revision"])==dialog.best
            # Explicit capture includes the first-class signed datum, not a display lease.
            sample.update(altitude=-20)
            dialog.capture();assert dialog.points[-1]["altitude"]==-20 and dialog.points[-1]["altitudeDatum"]=="radius"
            dialog.load_course(dialog.courses[0])
            assert dialog.quality.get()==""
            # Edit draft cleared on commander transition; old course retained.
            dialog.vars["name"].set("Unsaved")
            app.last_snapshot=None;dialog.poll()
            assert dialog.paused_edit is not None
            app.generation+=1;app.last_snapshot={"status":"observed","unread":False,"observation":{"commander":"Other"}}
            dialog.poll()
            assert dialog.course is None and not dialog.points and not dialog.courses and dialog.vars["name"].get()=="" and dialog.paused_edit is None
            assert RaceCourseStore(root,"Pilot").list()[0]["name"]=="Race course"
            # Even returning to the former owner after a real generation
            # change cannot expose the old in-memory draft.
            app.last_snapshot=old_snapshot;dialog.poll()
            assert dialog.course is None and dialog.paused_edit is None
            app.last_snapshot=None;dialog.poll();assert dialog.store is None
        finally:
            # A failed test must not block CI on a native confirmation modal.
            with patch("race_course_ui.messagebox.askyesno",return_value=True):
                dialog.close()
            app.root.destroy()
    print("Native Windows race course builder and commander transition smoke passed.")
