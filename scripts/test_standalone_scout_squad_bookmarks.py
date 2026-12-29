"""Synthetic squad library transport, private boundary, local copy and native UI."""
import json
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from personal_bookmarks import BookmarkStore
from squad_bookmarks import make_share,save_copy,wire_key,validate_result,exchange,PATH

owner="100000000000000001"
private={"system":"Straße","body":"Straße A 1","name":"Test site","category":"Mining","notes":"PRIVATE SECRET","favorite":True,
         "address":"18446744073709551615","bodyId":"0","coordinates":[1,2,3],"id":"a"*32,"revision":"b"*32}
row=make_share(private,"Public notes")
assert row["notes"]=="Public notes" and row["address"]==private["address"]
assert not any(k in row for k in ("favorite","id","revision")) and "PRIVATE SECRET" not in str(row)
assert make_share(private)["notes"]==""
assert make_share(private,include_identity=False)["coordinates"] is None
record={"key":wire_key(row),"revision":"c"*32,"contributor":"Wolf","canEdit":True,"row":row}
base={"ok":True,"protocol":1,"ownerId":owner,"commander":"Wolf","role":"member"}
command={"action":"list","expectedCommander":"Wolf","cursor":"","query":"","category":"","kind":""}
result={**base,"rows":[record],"nextCursor":record["key"],"more":False}
assert validate_result(result,command)==result
for bad in ({**result,"ownerId":"bad"},{**result,"commander":"Peer"},{**result,"rows":[record,record]},
            {**result,"rows":[{**record,"row":{**row,"favorite":True}}]},{**result,"nextCursor":""},
            {**result,"rows":[{**record,"key":"0"*64}]},{**result,"more":True}):
    try:validate_result(bad,command)
    except (ValueError,TypeError,KeyError):pass
    else:raise AssertionError("Invalid response accepted")
with TemporaryDirectory() as root:
    store=BookmarkStore(root,"Wolf")
    saved=save_copy(store,record)
    assert saved["address"] is None and saved["coordinates"] is None and saved["bodyId"] is None
    assert saved["notes"]=="Public notes" and not saved["favorite"]
    try:save_copy(store,record)
    except ValueError:pass
    else:raise AssertionError("A squad copy overwrote local entries")
    assert store.list()==[saved] and BookmarkStore(root,"Peer").list()==[]

TOKEN="mscout_"+"a"*43
class Credentials:
    token=TOKEN
    def __init__(self,root):pass
    def load(self):return self.token,"loaded"
class Response:
    status=200
    def getheader(self,*a):return "application/json"
    def read(self,limit):return json.dumps(result).encode()
class Connection:
    sent=[]
    def __init__(self,host,port,**kw):assert host and port==443 and kw["context"].check_hostname
    def connect(self):pass
    def request(self,method,path,body,headers):
        assert method=="POST" and path==PATH and headers["Authorization"]=="Bearer "+TOKEN
        self.sent.append(json.loads(body))
    def getresponse(self):return Response()
    def close(self):pass
assert exchange(".",command,lambda:True,store_factory=Credentials,connection_factory=Connection)==result
assert Connection.sent==[command]
try:exchange(".",command,lambda:False,store_factory=Credentials,connection_factory=Connection)
except ValueError:pass
else:raise AssertionError("Stale context sent")
assert Connection.sent==[command]
print("Squad bookmark transport, validation, explicit fields, owner isolation and copy checks passed")

if "--ui" in sys.argv:
    import tkinter as tk
    from personal_bookmark_ui import BookmarkDialog
    from squad_bookmark_ui import SquadBookmarkDialog
    class App:
        closed=False;deck_hidden=False;last_snapshot={};generation=0
        def deck_journal_scope(self):return self.generation,"Wolf"
        def copy_route_system(self,name):self.copied=name
    with TemporaryDirectory() as root:
        app=App();app.preferences_root=Path(root);app.root=tk.Tk();app.root.withdraw()
        dialog=BookmarkDialog(app)
        requests=[]
        def transport(root,cmd,guard):
            assert guard()
            requests.append(cmd)
            return result
        def settle():
            deadline=time.monotonic()+3
            while child.pending and time.monotonic()<deadline:
                app.root.update();time.sleep(.02)
            assert not child.pending
        try:
            with patch("squad_bookmark_ui.exchange",side_effect=transport):
                personal=dialog.store.save({k:private[k] for k in ("system","body","name","category","notes","favorite")})
                dialog.refresh();dialog.tree.selection_set(personal["id"]);dialog.selected()
                dialog.open_squad(share=True);child=dialog.squad_window;settle()
                assert [x["action"] for x in requests]==["list"] and child.editor is not None
                child.close_editor()
                child.tree.selection_set(record["key"]);child.selected();child.copy()
                assert app.copied==row["system"]
                app.generation+=1;dialog.sync()
                assert child.closed and dialog.squad_window is None
                assert len(dialog.store.list())==1
        finally:
            dialog.close();app.root.destroy()
    print("Native squad bookmark dialog, no automatic share and context-change smoke passed")
