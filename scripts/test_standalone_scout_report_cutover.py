"""Explicit post-boundary journal capture and no historical reimport."""
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from journal_reader import JournalReader
from report_cutover import CutoverCapture

class Shadow:
    def reset(self,*args): pass
    def observe(self,*args): pass
    def snapshot(self): return {}

with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    def event(kind,second=0,**fields):
        return {"event":kind,"timestamp":f"2026-12-13T10:00:{second:02d}Z",**fields}
    def append(path,*entries):
        with path.open("ab") as stream:
            for entry in entries:
                stream.write((json.dumps(entry)+"\n").encode())
    append(path,event("Fileheader",part=1,gameversion="4.0"),event("LoadGame",Commander="Pilot"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42),
        event("RedeemVoucher",Type="bounty",Amount=100,Faction="Mongrels"))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    snap=reader.poll()
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    cap=CutoverCapture(root/"prefs",lambda:clock[0])
    cap.arm(reader,snap)
    assert cap.summary()["newReports"]==0
    second=CutoverCapture(root/"prefs",lambda:clock[0])
    try:
        second.arm(reader,snap)
        raise AssertionError("Concurrent local capture permitted")
    except ValueError:
        pass
    clock[0]=datetime(2026,12,13,10,0,10,tzinfo=timezone.utc)
    sale=event("RedeemVoucher",6,Type="bounty",Amount=100,Faction="Mongrels")
    append(path,event("RedeemVoucher",5,Type="bounty",Amount=100,Faction="Mongrels"),sale,sale)
    reader.poll()
    assert cap.summary()["newReports"]==2
    reader.poll()
    assert cap.summary()["newReports"]==2
    # Delayed sidecar belongs to the newly appended journal reference.
    market=event("Market",7,StarSystem="Diaba",StationName="Port",StationType="Coriolis",MarketID=42)
    append(path,market)
    reader.poll()
    (root/"Market.json").write_text(json.dumps({**market,"Items":[{"Name":"gold","MeanPrice":10,"BuyPrice":5,
        "SellPrice":15,"Stock":100,"Demand":50}]}),encoding="utf-8")
    reader.poll()
    assert cap.summary()["newReports"]==3
    reader.poll()
    assert cap.summary()["newReports"]==3
    # Verified same-session adjacent part is supported; reset is not.
    path2=root/"Journal.2026-12-13T100000.02.log"
    append(path2,event("Fileheader",8,part=2,gameversion="4.0"),event("RedeemVoucher",8,Type="bounty",Amount=100,Faction="Mongrels"))
    reader.poll()
    assert cap.active and cap.summary()["newReports"]==4
    append(path2,event("Shutdown",9))
    reader.poll()
    assert not cap.active and cap.reason=="session_ended"
    assert not cap.summary()["uploadEligible"]
    cap.close()
print("Explicit post-boundary capture, local exclusivity, sidecar, adjacent rotation and shutdown fixtures passed")


# Complete fresh-capture-to-receipt path uses an explicitly injected fixture.
from live_reporting import DeliveryCapture,WebsiteTransport
from unittest.mock import Mock
factory=Mock()
try:
    WebsiteTransport("mscout_"+"x"*43,"Pilot",handoff_confirmed=True,connection_factory=factory)
    raise AssertionError("Development release gate opened")
except PermissionError:
    pass
factory.assert_not_called()
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    path=root/"Journal.2026-12-13T100000.01.log"
    append(path,event("Fileheader",part=1,gameversion="4.0"),event("LoadGame",Commander="Pilot"),
        event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Port",
              StationType="Coriolis",StationFaction={"Name":"Mongrels"},MarketID=42),
        event("RedeemVoucher",Type="bounty",Amount=100,Faction="Mongrels"))
    reader=JournalReader(root,shadow_surveyor=Shadow())
    snap=reader.poll()
    clock=[datetime(2026,12,13,10,0,5,tzinfo=timezone.utc)]
    calls=[]
    def fixture(route,body):
        calls.append((route,json.loads(body)))
        if len(calls)==1:
            return 429,b'{"ok":false,"error":"scout_rate_limit_reached","retryAfterSeconds":30}'
        if len(calls)==2:
            return 200,b'{"ok":true,"accepted":true,"received":1,"normalized":1,"excluded":0,"rejected":0}'
        raise TimeoutError()
    cap=DeliveryCapture(root/"prefs",lambda:clock[0],transport=fixture)
    cap.arm(reader,snap)
    assert cap.tick_delivery()=="idle" and not calls
    clock[0]=datetime(2026,12,13,10,0,10,tzinfo=timezone.utc)
    append(path,event("RedeemVoucher",6,Type="bounty",Amount=200,Faction="Mongrels"),
        event("RedeemVoucher",7,Type="bounty",Amount=300,Faction="Mongrels"))
    reader.poll()
    assert cap.tick_delivery()=="deferred"
    assert cap.tick_delivery()=="paced"
    clock[0]=datetime(2026,12,13,10,0,45,tzinfo=timezone.utc)
    assert cap.tick_delivery()=="acknowledged"
    assert calls[0]==calls[1] and calls[0][1]["events"][0]["amount"]==200
    clock[0]=datetime(2026,12,13,10,1,20,tzinfo=timezone.utc)
    assert cap.tick_delivery()=="review"
    assert cap.tick_delivery()=="disabled"
    assert cap.summary()["receipts"]=={"acknowledged":1,"review":1}
    assert cap.summary()["uploadEligible"] is False
    cap.close()
    # A fresh run cannot claim old reports, even if review remains unresolved.
    reader=JournalReader(root,shadow_surveyor=Shadow())
    cap=DeliveryCapture(root/"prefs",lambda:clock[0],transport=fixture)
    cap.arm(reader,reader.poll())
    assert cap.tick_delivery()=="idle" and len(calls)==3
    cap.close()
print("Disabled release gate and fresh capture-to-delivery fixture passed")
