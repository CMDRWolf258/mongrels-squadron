"""Commander isolation, identity capture, persistence and Windows dialog regressions."""
import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone"/"scout"))
from personal_bookmarks import BookmarkStore,observed_location,matches,category_choices

def rejects(call):
    try:call()
    except ValueError:return
    raise AssertionError("invalid action accepted")

stamp="2026-12-28T12:00:00Z"
snapshot={"status":"observed","unread":False,"observation":{"commander":"Pilot","system":"Diaba",
    "system_timestamp":stamp,"system_source":"FSDJump","shutdown_observed":False},
    "navigationObservation":{"system":{"name":"Diaba","address":"9007199254740999","coordinates":[1,2,3],
                                     "source":"FSDJump","observedAt":stamp}},
    "persistentSurveyor":{"status":"active","data":{"system":{"name":"Diaba","address":"9007199254740999"},
        "bodies":[{"name":"Diaba A 1","bodyId":"0"},{"name":"Diaba A 2","bodyId":2}]}}}
capture=observed_location(snapshot)
assert capture=={"system":"Diaba","address":"9007199254740999","coordinates":[1,2,3],
                 "bodies":{"Diaba A 1":"0","Diaba A 2":"2"}}
for changed in ({"unread":True},{"journalClock":"ahead"},{"status":"failed"},{"replayingPriorPart":True},
                {"observation":{**snapshot["observation"],"shutdown_observed":True}},
                {"observation":{**snapshot["observation"],"system":"Wrong"}},
                {"observation":{**snapshot["observation"],"system_timestamp":"2026-12-28T13:00:00Z"}}):
    assert observed_location({**snapshot,**changed}) is None
other=deepcopy(snapshot)
other["persistentSurveyor"]["data"]["system"]["address"]="3"
assert observed_location(other)["bodies"]=={}
other=deepcopy(snapshot)
other["persistentSurveyor"]["data"]["bodies"].append({"name":"Diaba A 1","bodyId":"2"})
assert "Diaba A 1" not in observed_location(other)["bodies"]

def fields(**overrides):
    return {"system":"Diaba","body":"","name":"Home","category":"General","notes":"","favorite":False,**overrides}

with TemporaryDirectory() as root:
    alice=BookmarkStore(root,"Pilot")
    assert alice.list()==[] and not alice.path.exists()
    system=alice.save(fields(),capture=capture)
    assert system["address"]=="9007199254740999" and system["coordinates"]==[1,2,3] and system["bodyId"] is None
    body=alice.save(fields(body="Diaba A 1",name="",category="Mining",notes="Platinum\nGood scouting",favorite=True),capture=capture)
    assert body["name"]=="Diaba A 1" and body["bodyId"]=="0"
    manual=alice.save(fields(system="Sol",body="Earth",name="Visit Earth",category="Scenic"),capture=capture)
    assert manual["address"] is None and manual["bodyId"] is None
    other_body=alice.save(fields(body="Diaba B 1",name="Unscanned"),capture=capture)
    assert other_body["address"]==system["address"] and other_body["bodyId"] is None
    assert BookmarkStore(root,"PILOT").list()[0]==body
    assert BookmarkStore(root,"Other pilot").list()==[]
    assert BookmarkStore(root,"../../odd pilot").path.parent==alice.path.parent
    assert matches(body,"platinum","Mining","Body",True)
    assert not matches(body,kind="System") and not matches(manual,favorites=True)
    rejects(lambda:alice.save(fields(system=" diaba ",name="Duplicate")))
    rejects(lambda:alice.save(fields(system="DIAba",body="diaba a 1")))
    for invalid in (fields(system=""),fields(system="bad\x00name"),fields(category="All categories"),fields(category="x"*41),fields(favorite=1),fields(notes="x"*1001),fields(body="a"*161)):
        rejects(lambda:alice.save(invalid))
    edited=alice.save(fields(body="Diaba A 1",name="Mining site",category="Mining",favorite=True),
                      ident=body["id"],revision=body["revision"])
    assert edited["id"]==body["id"] and edited["revision"]!=body["revision"] and edited["bodyId"]=="0"
    rejects(lambda:alice.save(fields(body="Diaba A 1"),ident=body["id"],revision=body["revision"]))
    rejects(lambda:alice.delete(body["id"],body["revision"]))
    rejects(lambda:alice.save(fields(body="Diaba A 1"),ident=edited["id"],revision=edited["revision"],
                              capture={**capture,"address":"3"}))
    moved=alice.save(fields(system="New system",body="New system 3"),ident=edited["id"],revision=edited["revision"])
    assert moved["address"] is None and moved["bodyId"] is None and moved["coordinates"] is None
    alice.delete(moved["id"],moved["revision"])
    assert len(alice.list())==3
    # Explicitly different owner, same location, independent data.
    bob=BookmarkStore(root,"Other pilot")
    bob.save(fields())
    assert len(bob.list())==1 and len(alice.list())==3
    custom=bob.save(fields(system="Sol",category="Return for photos"))
    assert custom["category"]=="Return for photos"
    assert matches(custom,category="RETURN FOR PHOTOS")
    assert "Return for photos" in category_choices(bob.list())
    assert "Return for photos" not in category_choices(alice.list())
    # Corrupt storage must not be silently rewritten.
    bad=BookmarkStore(root,"Corrupt")
    bad.path.write_bytes(b"not a database")
    try:bad.list()
    except Exception:pass
    else:raise AssertionError("corrupt library accepted")
    assert bad.path.read_bytes()==b"not a database"

deck=(ROOT/"standalone/scout/command_deck.html").read_text(encoding="utf-8")
actions=(ROOT/"standalone/scout/command_deck_actions.py").read_text(encoding="utf-8")
assert 'Navigation:[["Personal bookmarks","personal_bookmarks"]' in deck
assert '"personal_bookmarks":None' in actions
assert '"surface_destinations","personal_bookmarks","exit_scout"' in actions
print("Personal bookmark storage, filters, owner isolation and identity checks passed")

# Native control smoke on the actual Windows runner; local headless tests
# intentionally do not claim to have rendered this window.
if "--ui" in sys.argv:
    import tkinter as tk
    from personal_bookmark_ui import BookmarkDialog
    from unittest.mock import patch
    class App:
        closed=False
        deck_hidden=False
        generation=0
        last_snapshot=deepcopy(snapshot)
        def deck_journal_scope(self):
            return (self.generation,self.last_snapshot["observation"]["commander"]) if self.last_snapshot is not None else None
        def copy_route_system(self,text):
            self.copied.append(text)
    with TemporaryDirectory() as root:
        app=App();app.preferences_root=Path(root);app.copied=[]
        app.root=tk.Tk();app.root.withdraw()
        from types import SimpleNamespace
        class FakeSync:
            def __init__(self):
                self.scope=app.deck_journal_scope();self.enabled=False;self.pending=None;self.serial=0
                self.conflict_count=0;self.message="Cross-PC sync disabled";self.enrollments=0
            def enable(self,scope):
                assert scope==self.scope;self.enrollments+=1;self.enabled=True;return True
            def disable(self,scope):
                assert scope==self.scope;self.enabled=False;return True
        app.bookmark_sync=FakeSync()
        dialog=BookmarkDialog(app)
        try:
            app.root.update_idletasks()
            assert dialog.store is not None
            with patch("personal_bookmark_ui.messagebox.askyesno",return_value=False):
                dialog.toggle_sync()
            assert app.bookmark_sync.enrollments==0 and not app.bookmark_sync.enabled
            with patch("personal_bookmark_ui.messagebox.askyesno",return_value=True):
                dialog.toggle_sync()
            assert app.bookmark_sync.enrollments==1 and app.bookmark_sync.enabled
            with patch("personal_bookmark_ui.messagebox.askyesno",return_value=True):
                dialog.toggle_sync()
            assert not app.bookmark_sync.enabled
            dialog.use_current()
            assert dialog.vars["system"].get()=="Diaba"
            dialog.vars["body"].set("Diaba A 1")
            dialog.vars["name"].set("Test site")
            dialog.vars["category"].set("Custom mining spots")
            dialog.favorite.set(True);dialog.save()
            assert len(dialog.rows)==1 and "Custom mining spots" in dialog.category_filter["values"]
            dialog.tree.selection_set(dialog.rows[0]["id"]);dialog.selected()
            dialog.copy("system");dialog.copy("body")
            assert app.copied==["Diaba","Diaba A 1"]
            dialog.edit();assert dialog.vars["name"].get()=="Test site"
            # A journal switch hides private rows, clears unsaved notes, and
            # refuses any stale copy/save or delayed confirmation.
            app.generation+=1;app.last_snapshot=deepcopy(snapshot)
            app.last_snapshot["observation"]["commander"]="Other pilot"
            dialog.copy("system")
            assert app.copied==["Diaba","Diaba A 1"] and not dialog.rows and not dialog.vars["name"].get()
            assert "Custom mining spots" not in dialog.category_filter["values"]
            assert len(BookmarkStore(root,"Pilot").list())==1
            app.generation+=1;app.last_snapshot=deepcopy(snapshot);dialog.sync()
            assert len(dialog.rows)==1
            dialog.tree.selection_set(dialog.rows[0]["id"])
            with patch("personal_bookmark_ui.messagebox.askyesno",return_value=True):
                dialog.delete()
            assert not BookmarkStore(root,"Pilot").list()
            app.last_snapshot=None;dialog.sync()
            assert dialog.store is None and not dialog.rows
        finally:
            dialog.close();app.root.destroy()
    print("Native Windows bookmark dialog and commander-transition smoke passed")
