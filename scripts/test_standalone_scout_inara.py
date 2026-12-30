"""Local journal, Windows-bound credentials and fake-only Inara transport checks."""
from datetime import timedelta
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch
import threading

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
import inara_reporting as api
from journal_reader import JournalReader
from command_deck_model import frame
from command_deck_actions import encode_action,decode_action

PILOT=("Fixture Pilot","F123")
KEY="SYNTHETIC_API_KEY_001"
GROUPS=("travel","progress")


def wait(check):
    limit=monotonic()+3
    while not check() and monotonic()<limit:
        sleep(.01)
    assert check()


def event(kind,delta=0,**data):
    return {"event":kind,"timestamp":(api.utc()+timedelta(seconds=delta)).isoformat().replace("+00:00","Z"),**data}


def receipt(who=PILOT[0],codes=(200,)):
    return {"header":{"eventStatus":200,"eventData":{"userID":77,"userName":"Inara Username"}},
            "events":[{"eventStatus":code,"eventCustomID":index,"eventData":{"userID":77,"commanderName":who},
                       "eventStatusText":"PRIVATE RESPONSE"} for index,code in reversed(list(enumerate(codes,1)))]}


def fake_store(root):
    # Only fixtures use a test codec. Exercise actual DPAPI separately on Windows.
    return api.InaraStore(root,codec=lambda data,encrypt:data[::-1])


def emit(feed,row):
    group,method,data=api.project(row)
    feed.offer(feed.epoch,PILOT,group,{"eventName":method,"eventTimestamp":row["timestamp"],"eventData":data},
               api.stamp(row["timestamp"]),api.utc())


def release_batch(feed):
    with feed.lock:
        feed.next_send=0
        feed.lock.notify_all()


def main():
    assert decode_action(encode_action("inara_dialog"))=="inara_dialog"
    for value in ("inara_dialog "+KEY,"inara_enable","inara_connect"):
        try:encode_action(value)
        except ValueError:pass
        else:raise AssertionError("Renderer accepted secret or activation")
    system={"StarSystem":"Fixture System","StarPos":[1,2.0,3],"SystemAddress":123}
    jump=event("FSDJump",**system,JumpDist=17.75,Private="PRIVATE",FuelLevel=91,Latitude=1,Longitude=2)
    dock=event("Docked",StarSystem="Fixture System",MarketID=42,StationName="Fixture Port",Balance=5000)
    location=event("Location",**system,Docked=True,StationName="Fixture Port",MarketID=42)
    rank=event("Rank",Trade=8,Combat=0,Empire=14,Exobiologist=2,InvalidRank=23)
    assert api.project(event("CarrierJump",**system,Docked=False)) is None
    assert api.project(event("CarrierJump",**system,Docked=True,StationName="Test",MarketID=66))[1]=="addCommanderTravelCarrierJump"
    assert api.project(event("Progress",Explore=45,Trade=101,Combat=True))[2]==[{"rankName":"explore","rankProgress":.45}]
    assert api.project(event("Reputation",Empire=87.5,Federation=-100,Alliance=999))[2][1]["majorfactionReputation"]==-1
    assert api.project(event("EngineerProgress",Engineers=[{"Engineer":"Farseer","Rank":5,"Progress":"Unlocked"},
       {"Engineer":"Private","Progress":"Unknown"}]))[2]==[{"engineerName":"Farseer","rankStage":"Unlocked","rankValue":5}]
    assert api.project(event("FSDJump",**system,JumpDist=float("nan"))) is None
    assert api.project(event("Docked",StarSystem="Here",MarketID=True,StationName="Port")) is None
    for kind in ("Market","MarketSell","Cargo","Materials","ShipyardSell","Loadout","SendText","Fileheader","Touchdown"):
        assert not api.project(event(kind))

    with TemporaryDirectory() as temp,patch.object(api.http.client,"HTTPSConnection",side_effect=AssertionError("Live network attempted")):
        root=Path(temp)
        calls=[]
        feed=api.InaraReporter(root,capable=False,transport=lambda p:calls.append(p))
        path=root/("Journal."+api.utc().strftime("%Y-%m-%dT%H%M%S")+".01.log")
        def append(*records):
            with path.open("a",encoding="utf-8") as out:
                for row in records:out.write(json.dumps(row)+"\n")
        start=[event("Fileheader",part=1,gameversion="4.0.12.3"),event("Commander",Name=PILOT[0],FID=PILOT[1]),
               event("LoadGame",Commander=PILOT[0],FID=PILOT[1],GameMode="Solo",Credits=45000)]
        append(*start,location,dock,rank)
        reader=JournalReader(root)
        reader.inara_collector.attach(feed,feed.epoch)
        reader.poll()
        assert feed.identity==PILOT and not calls and not feed.preview
        assert not feed.connect(PILOT,KEY,GROUPS) and not feed.store.path.exists()
        assert feed.start_preview(PILOT,("travel",))
        append(jump,jump,dock,rank,event("Location",-600,**system))
        reader.poll()
        events=feed.view(True)["events"]
        assert [e["eventName"] for e in events]==["addCommanderTravelFSDJump","addCommanderTravelDock"],events
        assert events[0]["eventData"]=={"starsystemName":"Fixture System","starsystemCoords":[1,2.0,3],"jumpDistance":17.75}
        assert not calls and "PRIVATE" not in json.dumps(events)
        view=feed.view()
        assert not any(k in view for k in ("events","groups","identity","bound","key","fid"))
        model=frame(None,{},age=0,connections={"inara":{**view,"key":KEY,"events":events,"identity":PILOT}})
        assert model["connections"]["inara"]["preview"]==2
        assert KEY not in json.dumps(model) and "Fixture System" not in json.dumps(model)
        assert feed.disconnect() and feed.start_preview(PILOT,("progress",))
        append(location,rank)
        reader.poll()
        assert len(feed.preview)==1 and feed.preview[0]["eventName"]=="setCommanderRankPilot"
        append(event("FSDJump",**system,JumpDist=42,FID="F999"))
        reader.poll()
        assert not feed.identity and not feed.preview
        assert feed.start_preview(None,("travel",))
        append(*start,jump)
        reader.poll()
        assert feed.preview_owner==PILOT and len(feed.preview)==1
        append(event("Commander",Name="Other",FID="F987"),event("LoadGame",Commander="Other",FID="F987",GameMode="Open"),jump)
        reader.poll()
        assert not feed.preview and not feed.preview_owner and not feed.start_preview(PILOT,GROUPS)
        with path.open("ab") as out:out.write(b"not-json\n")
        append(jump)
        reader.poll()
        assert not feed.identity
        for version,beta in (("3.8.0",False),("4.0.0-alpha",False),("4.0",True)):
            append(event("Fileheader",part=1,gameversion=version,beta=beta),*start[1:],jump)
            reader.poll()
            assert feed.identity is None
        feed.change_directory()
        feed.select(0,PILOT)
        assert not feed.identity and not calls
        feed.close()
        if not api.APPROVED:
            with patch.object(api,"REPORTING_CAPABLE",True):
                candidate=api.InaraReporter(root,capable=True)
                candidate.select(0,PILOT)
                assert not candidate.available and not candidate.connect(PILOT,KEY,GROUPS)
                try:api.send({})
                except PermissionError:pass
                else:raise AssertionError("Unapproved build transmitted")
        if sys.platform=="win32":
            import tkinter as tk
            from inara_ui import show
            ui=tk.Tk()
            ui.withdraw()
            test_feed=api.InaraReporter(root)
            test_feed.select(0,PILOT)
            test_win=show(SimpleNamespace(root=ui,inara=test_feed))
            ui.update()
            assert test_win.winfo_exists()
            assert not any(isinstance(c,tk.Entry) for c in test_win.winfo_children())
            test_win.destroy()
            ui.destroy()
            store=api.InaraStore(root)
            encoded=json.dumps(dict(name=PILOT[0],fid=PILOT[1],user=77,key=KEY,groups=GROUPS))
            store.save(encoded)
            assert KEY.encode() not in store.path.read_bytes() and store.load()==(encoded,"loaded")
            store.remove()

    with TemporaryDirectory() as temp,patch.object(api,"APPROVED",True),patch.object(api,"REPORTING_CAPABLE",True),\
            patch.object(api.http.client,"HTTPSConnection",side_effect=AssertionError("Live network attempted")):
        calls=[]
        replies=[receipt("Wrong"),receipt(),receipt(codes=(200,202)),receipt(codes=(200,400))]
        def transport(payload):
            calls.append(payload)
            return replies.pop(0)
        store=fake_store(temp)
        feed=api.InaraReporter(temp,capable=True,transport=transport,store=store)
        feed.select(0,PILOT)
        assert not feed.connect(("Wrong","F123"),KEY,GROUPS)
        assert feed.connect(PILOT,KEY,GROUPS)
        wait(lambda:not feed.verifying)
        assert not feed.bound and not store.path.exists()
        assert calls[0]["events"][0]["eventData"]=={} and calls[0]["events"][0]["eventName"]=="getCommanderProfile"
        assert not feed.connect(PILOT,KEY,GROUPS)
        feed.next_link=0
        assert feed.connect(PILOT,KEY,GROUPS)
        wait(lambda:not feed.verifying)
        assert feed.bound==PILOT and store.path.is_file()
        assert KEY not in json.dumps(feed.view(True))
        emit(feed,jump);emit(feed,rank);emit(feed,rank)
        assert len(calls)==2 and len(feed.queue)==2
        release_batch(feed)
        wait(lambda:feed.sent==2)
        assert feed.warnings==1 and feed.last
        assert calls[-1]["header"]=={"APIkey":KEY,"appName":"Mongrel Scout","appVersion":api.APP_VERSION,
            "isBeingDeveloped":True,"commanderName":PILOT[0],"commanderFrontierID":PILOT[1]}
        assert [r["eventCustomID"] for r in calls[-1]["events"]]==[1,2]
        assert "PRIVATE" not in json.dumps(calls)
        emit(feed,dock);emit(feed,location)
        release_batch(feed)
        wait(lambda:feed.paused)
        assert feed.sent==3 and feed.dropped==1 and len(calls)==4 and not feed.queue
        assert "PRIVATE" not in json.dumps(feed.view(True))
        emit(feed,event("Promotion",Combat=9))
        assert not feed.queue
        feed.close()
        saved=api.InaraReporter(temp,capable=True,transport=transport,store=store)
        saved.select(0,(PILOT[0],"F222"))
        assert not saved.view()["enabled"]
        saved.select(0,PILOT)
        emit(saved,rank)
        assert saved.disconnect() and not store.path.exists() and not saved.queue and not saved.bound
        saved.close()
        gate=threading.Event()
        def slow(_):
            gate.wait(2)
            return receipt()
        pending=api.InaraReporter(temp,capable=True,transport=slow,store=store)
        pending.select(0,PILOT)
        assert pending.connect(PILOT,KEY,GROUPS)
        pending.disconnect()
        gate.set()
        sleep(.05)
        assert not store.path.exists() and not pending.bound
        pending.close()

    with patch.object(api,"APPROVED",True),patch.object(api,"REPORTING_CAPABLE",True),\
         patch.object(api,"website_tls_context",return_value=object()),\
         patch.object(api.http.client,"HTTPSConnection") as https:
        conn=https.return_value
        conn.getresponse.return_value.status=200
        conn.getresponse.return_value.read.return_value=json.dumps(receipt()).encode()
        payload=api.request_for(PILOT,KEY,[{"eventName":"getCommanderProfile","eventData":{}}])
        assert api.send(payload)==receipt()
        assert https.call_args.args==("inara.cz",443)
        assert conn.request.call_args.args[:2]==("POST","/inapi/v1/")
        assert json.loads(conn.request.call_args.args[2])==payload
        conn.getresponse.return_value.status=307
        try:api.send(payload)
        except OSError:pass
        else:raise AssertionError("Redirect accepted")
        assert conn.request.call_count==2 and conn.close.call_count==2
    for bad in ({},{"header":{"eventStatus":400}},receipt(codes=(200,200)),receipt(codes=()),
                {**receipt(),"events":[{"eventCustomID":2,"eventStatus":200}]}):
        try:api.validate(bad,1)
        except ValueError:pass
        else:raise AssertionError("Unconfirmed receipt accepted")
    print("Inara: append-only projection, scope isolation, private preview, fake account link, revocation, batching and per-event receipts passed")


if __name__=="__main__":
    main()
