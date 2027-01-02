"""Offline wire, owner, observation and optional Chromium clipboard/UI qualification."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from hashlib import sha256

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
from logistics_brief import LogisticsWorkspace,parse_brief,MAX_TOTAL,MAX_BYTES,MAX_AGE
from logistics_brief import observed_cargo,canonical_json
from command_deck_actions import dispatch,encode_action,decode_action
from command_deck_model import frame,encode
from desktop import Desktop
from journal_reader import JournalReader
from pickup_progress import PickupJournal,MAX_EVENTS

NOW=datetime.now(timezone.utc)
def iso(value):
    return value.isoformat(timespec="milliseconds").replace("+00:00","Z")

def example():
    return {"kind":"mongrel-logistics-flight-brief","version":1,"source":"confirmed-local-plan",
            "copiedAt":iso(NOW),"mode":"direct","stage":"acquisition","title":"Example supply plan",
            "origin":"Diaba / market","destination":"Synthetic destination","carrier":"",
            "plannedHold":150,"stageTotal":350,"loads":3,
            "rows":[{"commodity":"Platinum","tons":250},{"commodity":"Gold","tons":100}],
            "firstLoad":[{"commodity":"Platinum","tons":150}]}

def pickup_example():
    rows=[{"commodity":"Platinum","tons":90},{"commodity":"Gold","tons":60}]
    return {**example(),"version":2,"source":"selected-pickup-plan","title":"Pickup loads 2–4 of 5 (one per trip)",
            "origin":"Alpha / A","destination":"Hub","stageTotal":150,"loads":1,"rows":rows,"firstLoad":rows,
            "pickup":{"first":2,"last":4,"operationLoads":5,"ordered":True,"stops":[
                {"station":"Alpha","system":"A","rows":[{"commodity":"Platinum","tons":40},{"commodity":"Gold","tons":60}]},
                {"station":"Beta","system":"B","rows":[{"commodity":"Platinum","tons":50}]}]}}

def snapshot(now=NOW):
    return {"status":"observed","unread":False,"hudCompatibilityReady":True,
            "observation":{"commander":"Synthetic Commander","system":"Synthetic System","timestamp":iso(now),
                           "shutdown_observed":False,"game_version":"4.0","game_mode":"Open"},
            "dashboard":{"status":"observed","timestamp":iso(now),"Flags":1<<24,"Flags2":0,"cargo":230},
            "hudObservation":{"loadAt":iso(now-timedelta(minutes=10)),"dashboardInvalidatedAt":iso(now-timedelta(minutes=10)),
                              "shipLinkContext":None},
            "inventory":{"ship":{"shipId":1,"source":"Loadout","timestamp":iso(now-timedelta(minutes=9)),"CargoCapacity":300},
                         "cargo":{"source":"journal","timestamp":iso(now-timedelta(minutes=2)),"count":230,"items":[
                             {"name":"$Platinum_Name;","count":80,"stolen":0},
                             {"name":"platinum","count":20,"missionId":123,"stolen":0},
                             {"name":"platinum","count":20,"stolen":10},
                             {"name":"gold","count":100,"stolen":40},
                             {"name":"drones","count":10,"stolen":0}]},
                         "cargoAwaitingSidecar":False,"inSrv":False}}

class FlightBriefTests(unittest.TestCase):
    def test_wire(self):
        good=example(); self.assertEqual(parse_brief(json.dumps(good),NOW),good)
        many={**good,"plannedHold":1,"stageTotal":MAX_TOTAL,"loads":MAX_TOTAL,
              "rows":[{"commodity":"Gold","tons":MAX_TOTAL}],"firstLoad":[{"commodity":"Gold","tons":1}]}
        self.assertEqual(parse_brief(json.dumps(many),NOW),many)
        for change in [
            {"version":True},{"version":2},{"stage":"loading"},{"mode":[]},{"copiedAt":"2026-02-30T00:00:00.000Z"},
            {"source":"journal"},{"plannedHold":1.5},{"plannedHold":True},{"plannedHold":0},{"stageTotal":351},
            {"loads":2},{"carrier":"Unexpected"},{"title":"a\x00b"},{"origin":"https://example.com"},
            {"destination":"C:\\Private"},{"title":"a\u202eb"},{"title":"<b>unsafe</b>"},{"token":"PRIVATE"},
            {"copiedAt":iso(NOW+timedelta(minutes=6))},{"copiedAt":iso(NOW-timedelta(seconds=MAX_AGE+1))},
            {"firstLoad":[{"commodity":"Platinum","tons":149}]},
            {"firstLoad":[{"commodity":"Other","tons":150}]},
            {"firstLoad":[{"commodity":"Platinum","tons":101},{"commodity":"Platinum","tons":49}]},
            {"rows":[{"commodity":"Limpets","tons":250},{"commodity":"Drones","tons":100}]},
            {"rows":[{"commodity":"Platinum","tons":250,"missionId":123},{"commodity":"Gold","tons":100}]},
            {"rows":[{"commodity":"Platínüm","tons":250},{"commodity":"Gold","tons":100}]},
            {"rows":[{"commodity":"Platinum","tons":True},{"commodity":"Gold","tons":100}]},
            {"rows":[{"commodity":str(i),"tons":1} for i in range(21)]}
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                parse_brief(json.dumps({**good,**change}),NOW)
        for raw in ['{"version":1,"version":1}',json.dumps(good).replace('"commodity": "Platinum"','"commodity":"Platinum","commodity":"Platinum"',1),
                    " "*MAX_BYTES+"{}", "["*1200+"]"*1200, "NaN", "\ud800", "not JSON"]:
            with self.assertRaises(ValueError):parse_brief(raw,NOW)

    def test_pickup_load(self):
        good=pickup_example()
        self.assertEqual(parse_brief(json.dumps(good),NOW),good)
        for mutate in [
            lambda d:d.update(version=1), lambda d:d.update(source="confirmed-local-plan"),
            lambda d:d.update(origin="Another supplier"),lambda d:d.update(destination=""),
            lambda d:d["pickup"].update(last=6),lambda d:d["pickup"].update(ordered=1),
            lambda d:d["pickup"]["stops"][1].update(station="Alpha",system="A"),
            lambda d:d["pickup"]["stops"][1]["rows"][0].update(tons=49),
            lambda d:d["pickup"]["stops"][1]["rows"][0].update(commodity="platinum"),
            lambda d:d["pickup"]["stops"][1]["rows"][0].update(tons=True),
            lambda d:d["pickup"]["stops"][1].update(station="https://example.com"),
            lambda d:d["pickup"]["stops"][0]["rows"][0].update(price=5),
            lambda d:d["pickup"].update(stops=[]),
        ]:
            trial=deepcopy(good);mutate(trial)
            with self.assertRaises(ValueError):parse_brief(json.dumps(trial),NOW)
        ws=LogisticsWorkspace(lambda:NOW);s=snapshot()
        self.assertTrue(ws.request("logistics_preview",s,1,1,lambda:json.dumps(good)))
        self.assertEqual(ws.hud_views(s,1,1),(None,None))
        self.assertTrue(ws.request("logistics_apply",s,1,1,lambda:None))
        projected,pickup=ws.hud_views(s,1,1)
        self.assertEqual(set(pickup),{"version","copiedAt","status","at","first","last","operationLoads",
                                      "ordered","returnSystem","plannedHold","total","stops","acceptanceAmbiguous"})
        self.assertEqual((pickup["status"],pickup["at"],pickup["returnSystem"]),("awaiting",None,"Hub"))
        self.assertEqual(pickup["stops"][0]["rows"][0],{"commodity":"Platinum","tons":40,"bought":0})
        self.assertTrue(ws.request("logistics_preview",s,1,1,lambda:json.dumps({**good,"destination":"Private"})))
        self.assertEqual(ws.hud_views(s,1,1)[1],pickup)
        self.assertEqual(ws.hud_views(None,1,None),(None,None))
        self.assertEqual(ws.hud_views(s,1,7),(None,None))
        self.assertEqual(projected["version"],1)
        self.assertEqual(projected["origin"],"First pickup: Alpha / A")
        self.assertEqual(projected["firstLoadTotal"],150)
        self.assertEqual(projected["stageTotal"],150)
        self.assertNotIn("pickup",projected)
        self.assertEqual(ws.view(s,1,1)["brief"]["pickup"],good["pickup"])
        self.assertIsNone(ws.hud_view(None,1,None))

    def test_saved_pickup_recovery(self):
        # Use a past clock to exercise a multi-day break without a future journal.
        now=[NOW-timedelta(days=3)]
        brief=pickup_example();brief["copiedAt"]=iso(now[0])
        s=snapshot(now[0])
        s["pickupJournal"]={"epoch":"old","seq":0,"ship":1,"events":[],
                             "dock":{"station":"alpha","system":"a"}}
        with TemporaryDirectory() as directory:
            root=Path(directory)/"preferences";journal=Path(directory)/"journal"
            def workspace(folder=journal):return LogisticsWorkspace(lambda:now[0],root=root,directory=folder)
            ws=workspace()
            self.assertTrue(ws.request("logistics_preview",s,1,1,lambda:json.dumps(brief)))
            path=ws.store.path("Synthetic Commander")
            self.assertFalse(path.exists()) # clipboard preview never writes
            self.assertTrue(ws.request("logistics_apply",s,1,1,lambda:None))
            self.assertTrue(path.is_file())
            now[0]+=timedelta(seconds=2)
            s["pickupJournal"].update(seq=1,events=[{"seq":1,"station":"alpha","system":"a",
                "commodity":"platinum","tons":25,"at":iso(now[0])}])
            v=ws.view(s,1,1)
            self.assertEqual((v["progress"]["purchased"],v["storageStatus"]),(25,"saved"))
            recorded=path.read_bytes()
            self.assertNotIn(b'"epoch"',recorded);self.assertNotIn(b'"ship"',recorded)
            self.assertNotIn(str(journal).encode(),recorded)
            now[0]+=timedelta(seconds=1)
            s["pickupJournal"].update(seq=2,events=[*s["pickupJournal"]["events"],{"seq":2,"station":"other","system":"a",
                "commodity":"platinum","tons":20,"at":iso(now[0])}])
            self.assertEqual(ws.view(s,1,1)["progress"]["purchased"],25)
            self.assertEqual(path.read_bytes(),recorded) # unrelated purchase doesn't write
            reopened=workspace()
            self.assertNotIn("brief",reopened.view(None,1,None))
            self.assertIsNone(reopened.hud_view(None,1,None))
            q=deepcopy(s)
            q["pickupJournal"].update(epoch="new",seq=7,events=[{"seq":7,"station":"alpha","system":"a",
                "commodity":"platinum","tons":10,"at":iso(now[0])}])
            r=reopened.view(q,1,1)
            self.assertEqual((r["progress"]["status"],r["progress"]["purchased"],r["storageStatus"]),("review",25,"saved"))
            self.assertIn("paused",reopened.hud_view(q,1,1)["origin"])
            restored=reopened.hud_views(q,1,1)[1]
            self.assertEqual((restored["status"],restored["at"],restored["stops"][0]["rows"][0]["bought"]),("review",None,25))
            self.assertTrue(r["progress"]["canResume"])
            self.assertEqual(path.read_bytes(),recorded)
            self.assertFalse(reopened.request("logistics_clear",None,1,None,lambda:None))
            self.assertTrue(path.exists())
            # Another commander or journal folder cannot see or overwrite it.
            other=deepcopy(q);other["observation"]["commander"]="Other Commander"
            self.assertNotIn("brief",reopened.view(other,1,1))
            self.assertEqual(reopened.hud_views(other,1,1),(None,None))
            reopened.set_directory(Path(directory)/"different")
            self.assertNotIn("brief",reopened.view(q,2,1))
            reopened.set_directory(journal)
            self.assertEqual(reopened.view(q,3,1)["progress"]["purchased"],25)
            self.assertTrue(reopened.request("logistics_resume",q,3,1,lambda:None))
            now[0]+=timedelta(seconds=2)
            q["pickupJournal"].update(seq=8,events=[{"seq":8,"station":"alpha","system":"a",
                 "commodity":"platinum","tons":10,"at":iso(now[0])}])
            self.assertEqual(reopened.view(q,3,1)["progress"]["purchased"],35)
            # The original market copy ages out; confirmed progress survives.
            now[0]=NOW
            expired=workspace()
            v=expired.view(q,1,1)
            self.assertTrue(v["stale"]);self.assertEqual(v["progress"]["status"],"expired")
            self.assertEqual(v["progress"]["purchased"],35)
            self.assertEqual(expired.hud_views(q,1,1),(None,None))
            self.assertFalse(expired.request("logistics_resume",q,1,1,lambda:None))
            self.assertFalse(expired.request("logistics_preview",q,1,1,lambda:json.dumps(brief)))
            refreshed={**brief,"copiedAt":iso(now[0])}
            self.assertTrue(expired.request("logistics_preview",q,1,1,lambda:json.dumps(refreshed)))
            self.assertTrue(expired.view(q,1,1)["matchingRefresh"])
            self.assertTrue(expired.request("logistics_apply",q,1,1,lambda:None))
            self.assertEqual(expired.view(q,1,1)["progress"]["purchased"],35)
            self.assertEqual(expired.view(q,1,1)["progress"]["status"],"tracking")
            self.assertFalse(expired.view(q,1,1)["stale"])
            # A local clock rollback makes the copy stale, not the stored
            # purchases invalid or eligible for replay.
            now[0]=NOW-timedelta(days=1)
            skewed=workspace();v=skewed.view(q,1,1)
            self.assertTrue(v["stale"]);self.assertEqual(v["progress"]["purchased"],35)
            self.assertIsNone(skewed.hud_view(q,1,1))
            now[0]=NOW
            # A different return system represents a new plan, not a refresh.
            different={**refreshed,"destination":"Other Hub"}
            self.assertTrue(expired.request("logistics_preview",q,1,1,lambda:json.dumps(different)))
            self.assertFalse(expired.view(q,1,1)["matchingRefresh"])
            self.assertTrue(expired.request("logistics_apply",q,1,1,lambda:None))
            self.assertEqual(expired.view(q,1,1)["progress"]["purchased"],0)
            self.assertTrue(expired.request("logistics_clear",q,1,1,lambda:None))
            self.assertFalse(path.exists())
            self.assertNotIn("brief",workspace().view(q,1,1))

    def test_checkpoint_failure_and_corruption(self):
        s=snapshot()
        s["pickupJournal"]={"epoch":"test","seq":0,"ship":1,"events":[],"dock":None}
        brief=pickup_example();now=[NOW]
        with TemporaryDirectory() as directory:
            root=Path(directory)/"prefs";journal=Path(directory)/"journal"
            def workspace():return LogisticsWorkspace(lambda:now[0],root=root,directory=journal)
            ws=workspace()
            self.assertTrue(ws.request("logistics_preview",s,1,1,lambda:json.dumps(brief)))
            self.assertTrue(ws.request("logistics_apply",s,1,1,lambda:None))
            path=ws.store.path("Synthetic Commander");original=path.read_bytes()
            now[0]+=timedelta(seconds=2)
            s["pickupJournal"].update(seq=1,events=[{"seq":1,"station":"alpha","system":"a",
                "commodity":"platinum","tons":20,"at":iso(now[0])}])
            # Replace failure leaves the last good checkpoint intact, retains
            # the in-memory quantities, and can retry without replaying the buy.
            with patch("logistics_brief.os.replace",side_effect=OSError("disk unavailable")):
                v=ws.view(s,1,1)
                self.assertEqual((v["progress"]["purchased"],v["storageStatus"]),(20,"pending"))
                self.assertEqual(path.read_bytes(),original)
                self.assertEqual(list(path.parent.iterdir()),[path])
                self.assertTrue(ws.request("logistics_preview",s,1,1,lambda:json.dumps({**brief,"destination":"Different"})))
                self.assertFalse(ws.request("logistics_apply",s,1,1,lambda:None))
                self.assertEqual(ws.active,brief)
                self.assertIsNotNone(ws.pending)
            self.assertTrue(ws.request("logistics_cancel",s,1,1,lambda:None))
            ws.retry_at=0
            self.assertEqual(ws.view(s,1,1)["storageStatus"],"saved")
            self.assertEqual(workspace().view(s,1,1)["progress"]["purchased"],20)
            good=path.read_bytes()
            # Even correctly hashed records must satisfy schema and per-row bounds.
            for mutate in [
                lambda d:d["payload"]["progress"]["counts"][0].__setitem__(0,41),
                lambda d:d["payload"]["progress"]["counts"][0].__setitem__(0,True),
                lambda d:d["payload"]["progress"].update(ambiguous="yes"),
                lambda d:d["payload"].update(binding="0"*64),
                lambda d:d["payload"].update(brief={**brief,"destination":"https://example.com"}),
            ]:
                bad=json.loads(good);mutate(bad);bad["sha256"]=sha256(canonical_json(bad["payload"])).hexdigest()
                path.write_bytes(canonical_json(bad))
                self.assertEqual(workspace().view(s,1,1)["storageStatus"],"blocked")
            for invalid in [b'{"payload":{},"sha256":"bad"}',b"x"*70000,b'not json',good.replace(b'"counts":',b'"counts":[],"counts":')]:
                path.write_bytes(invalid)
                bad=workspace()
                self.assertEqual(bad.view(s,1,1)["storageStatus"],"blocked")
                self.assertNotIn("brief",bad.view(s,1,1))
                self.assertTrue(bad.request("logistics_preview",s,1,1,lambda:json.dumps(brief)))
                self.assertFalse(bad.request("logistics_apply",s,1,1,lambda:None))
                self.assertEqual(path.read_bytes(),invalid)
            self.assertTrue(bad.request("logistics_clear",s,1,1,lambda:None))
            self.assertFalse(path.exists())

    def test_live_pickup_journal(self):
        # Real journal reader and its same-session append cursor, not an
        # invented cargo count. Pin all events to the past for repeatability.
        now=NOW.replace(microsecond=500000)-timedelta(seconds=30)
        brief=pickup_example();brief["copiedAt"]=iso(now-timedelta(seconds=5))
        def line(kind,delta,**fields):
            return (json.dumps({"event":kind,"timestamp":iso(now+timedelta(seconds=delta)),**fields})+"\n").encode()
        def dock(station,system,market,delta):
            return line("Docked",delta,StarSystem=system,StationName=station,MarketID=market,SystemAddress=market+100)
        def buy(commodity,count,market,delta):
            return line("MarketBuy",delta,Type=commodity,Count=count,MarketID=market)
        with TemporaryDirectory() as directory:
            path=Path(directory)/"Journal.2026-12-13T000000.01.log"
            path.write_bytes(line("Fileheader",-20,gameversion="4.0.0")+
                line("LoadGame",-19,Commander="Synthetic Commander",Ship="Cutter",ShipID=1,GameMode="Solo")+
                line("Location",-18,StarSystem="A",Docked=True,StationName="Alpha",MarketID=55,SystemAddress=155)+
                buy("platinum",99,55,-17))
            reader=JournalReader(Path(directory))
            def poll():
                s=reader.poll()
                # Exercise the workspace's qualified-owner boundary separately
                # from the existing reporting proof setup in Desktop.
                s["hudCompatibilityReady"]=True
                return s
            def append(*lines):
                with path.open("ab") as f:
                    for item in lines:f.write(item)
                return poll()
            initial=poll()
            self.assertEqual(initial["pickupJournal"]["seq"],0)
            clock=[now];ws=LogisticsWorkspace(lambda:clock[0])
            self.assertTrue(ws.request("logistics_preview",initial,1,1,lambda:json.dumps(brief)))
            self.assertTrue(ws.request("logistics_apply",initial,1,1,lambda:None))
            # Previous transaction and same-time record don't count.
            s=append(buy("platinum",10,55,0),buy("$Platinum_Name;",25,55,1))
            v=ws.view(s,1,1)["progress"];self.assertEqual((v["purchased"],v["remaining"],v["at"]),(25,125,0));self.assertTrue(v["acceptanceAmbiguous"])
            self.assertEqual(ws.view(poll(),1,1)["progress"],v)
            # A partial journal line cannot progress; finish exactly once.
            entry=buy("gold",60,55,2)
            partial=append(entry[:-3])
            self.assertTrue(partial["unread"])
            s=append(entry[-3:]);self.assertEqual(ws.view(s,1,1)["progress"]["purchased"],85)
            # Purchases at an unrelated dock, and cargo jumps/sales, do not count.
            s=append(line("Undocked",3),dock("Other","A",56,4),buy("platinum",100,56,5),
                     line("MarketSell",6,Type="Platinum",Count=10,MarketID=56))
            self.assertEqual(ws.view(s,1,1)["progress"]["purchased"],85)
            s=append(line("Undocked",7),dock("Beta","B",57,8),buy("platinum",200,57,9))
            self.assertEqual(ws.view(s,1,1)["progress"]["counts"],[[25,60],[50]])
            projection,pickup=ws.hud_views(s,1,1)
            self.assertEqual((pickup["status"],pickup["at"],pickup["acceptanceAmbiguous"]),("tracking",1,True))
            self.assertEqual([[r["bought"] for r in stop["rows"]] for stop in pickup["stops"]],[[25,60],[50]])
            self.assertNotIn("Synthetic Commander",json.dumps(pickup))
            self.assertEqual(projection["firstLoadTotal"],15)
            self.assertEqual(projection["rows"],[{"commodity":"Platinum","tons":15}])
            self.assertIn("Alpha",projection["origin"])
            # A malformed record forces review, without losing prior purchases.
            s=append(b"invalid json\n",dock("Alpha","A",55,10))
            v=ws.view(s,1,1)["progress"]
            self.assertEqual((v["status"],v["purchased"],v["canResume"]),("review",135,True))
            clock[0]=now+timedelta(seconds=11)
            self.assertTrue(ws.request("logistics_resume",s,1,1,lambda:None))
            s=append(buy("platinum",20,55,12))
            v=ws.view(s,1,1)["progress"]
            self.assertEqual((v["status"],v["purchased"],v["remaining"]),("complete",150,0))
            self.assertIn("return",ws.hud_view(s,1,1)["origin"])
            self.assertEqual(ws.hud_views(s,1,1)[1]["status"],"complete")
            self.assertEqual(pickup["stops"][0]["rows"][0]["bought"],25) # earlier frame detached
            self.assertIsNone(ws.hud_view(s,1,1)["observation"])
            self.assertTrue(ws.request("logistics_clear",s,1,1,lambda:None))
            self.assertNotIn("progress",ws.view(s,1,1))
            self.assertEqual(ws.hud_views(s,1,1),(None,None))

    def test_pickup_stream_bounds(self):
        now=NOW-timedelta(seconds=10)
        brief=pickup_example()
        collector=PickupJournal()
        initial=snapshot()
        def event(kind,**fields):
            return {"event":kind,"timestamp":iso(now+timedelta(seconds=1)),**fields}
        collector.observe(event("Docked",StarSystem="A",StationName="Alpha",MarketID=55,SystemAddress=155),
                          "Synthetic Commander",1,True,False,NOW)
        initial["pickupJournal"]=collector.view(True)
        ws=LogisticsWorkspace(lambda:now)
        self.assertTrue(ws.request("logistics_preview",initial,1,1,lambda:json.dumps(brief)))
        self.assertTrue(ws.request("logistics_apply",initial,1,1,lambda:None))
        for _ in range(MAX_EVENTS+1):
            collector.observe(event("MarketBuy",Type="platinum",Count=1,MarketID=55),
                              "Synthetic Commander",1,True,True,NOW)
        initial["pickupJournal"]=collector.view(True)
        v=ws.view(initial,1,1)["progress"]
        self.assertEqual((v["status"],v["purchased"]),("review",0))
        self.assertEqual(len(initial["pickupJournal"]["events"]),MAX_EVENTS)
        self.assertTrue(ws.request("logistics_resume",initial,1,1,lambda:None))
        epoch=collector.epoch
        collector.observe(event("MarketBuy",Type="platinum",Count=20,MarketID=99),
                          "Synthetic Commander",1,True,True,NOW)
        self.assertNotEqual(collector.epoch,epoch)
        initial["pickupJournal"]=collector.view(True)
        self.assertEqual(ws.view(initial,1,1)["progress"]["status"],"review")
        # Replay, changes of identity, missing ship and an unknown dock must
        # never create counted evidence.
        for owner,ship,main,append,market in [("Other",1,True,True,55),("Other",2,True,True,55),
                ("Other",2,True,False,55),("Other",2,False,True,55)]:
            collector.observe(event("MarketBuy",Type="platinum",Count=10,MarketID=market),owner,ship,main,append,NOW)
            self.assertEqual(collector.sequence,0)

    def test_cargo_observation(self):
        s=snapshot(); brief=example()
        actual=observed_cargo(s,brief,NOW)
        self.assertEqual((actual["used"],actual["capacity"],actual["free"]),(230,300,70))
        self.assertEqual(actual["rows"][0],{"commodity":"Platinum","physical":120,"missionTaggedLegal":20,"stolen":10,"legalUntagged":90})
        self.assertEqual(actual["rows"][1]["legalUntagged"],60)
        self.assertNotIn("missionId",json.dumps(actual))
        for mutate in [
            lambda a:a["inventory"].update(cargoAwaitingSidecar=True),
            lambda a:a["inventory"].update(inSrv=True),
            lambda a:a["hudObservation"].update(shipLinkContext="on_foot"),
            lambda a:a["dashboard"].update(Flags=(1<<26)),
            lambda a:a["dashboard"].update(Flags2=2),
            lambda a:a["dashboard"].update(Flags2=None),
            lambda a:a["dashboard"].update(status="changing"),
            lambda a:a["dashboard"].update(timestamp=iso(NOW-timedelta(seconds=31))),
            lambda a:a["dashboard"].update(cargo=229),
            lambda a:a["inventory"]["cargo"].update(count=229),
            lambda a:a["inventory"]["ship"].update(shipId=None),
            lambda a:a["inventory"]["cargo"].update(timestamp=iso(NOW-timedelta(minutes=11))),
            lambda a:a["inventory"]["cargo"]["items"][0].update(stolen=81),
            lambda a:a["inventory"]["cargo"]["items"][0].update(missionId=True),
            lambda a:a["observation"].update(shutdown_observed=True),
            lambda a:a.update(unread=True),lambda a:a.update(hudCompatibilityReady=False),
            lambda a:a["inventory"].update(cargo=None)
        ]:
            trial=deepcopy(s);mutate(trial)
            result=observed_cargo(trial,brief,NOW)
            self.assertNotEqual(result["status"],"observed");self.assertNotIn("rows",result)
        empty=deepcopy(s);empty["inventory"]["cargo"].update(count=0,items=[]);empty["dashboard"]["cargo"]=0
        result=observed_cargo(empty,brief,NOW)
        self.assertEqual(result["status"],"observed");self.assertEqual(result["rows"][0]["physical"],0)
        self.assertEqual(result["free"],300)

    def test_workspace(self):
        clock=[NOW]; ws=LogisticsWorkspace(lambda:clock[0]); s=snapshot()
        calls=[]
        def clipboard():
            calls.append(1);return json.dumps(example())
        self.assertTrue(ws.view(s,1,1)["canImport"]);self.assertEqual(calls,[])
        self.assertFalse(ws.request("logistics_apply",s,1,1,clipboard));self.assertEqual(calls,[])
        self.assertFalse(ws.request("logistics_preview",None,1,None,clipboard));self.assertEqual(calls,[])
        self.assertTrue(ws.request("logistics_preview",s,1,1,clipboard));self.assertEqual(calls,[1])
        v=ws.view(s,1,1);self.assertTrue(v["preview"]);self.assertFalse(v["hasActive"]);self.assertEqual(v["observation"]["status"],"preview")
        self.assertTrue(ws.request("logistics_apply",s,1,1,clipboard));self.assertEqual(calls,[1])
        v=ws.view(s,1,1);self.assertTrue(v["hasActive"]);self.assertEqual(v["observation"]["status"],"observed")
        # Rejected or cancelled replacements do not alter the active plan.
        self.assertFalse(ws.request("logistics_preview",s,1,1,lambda:"not JSON"));self.assertEqual(ws.active,example())
        self.assertTrue(ws.request("logistics_preview",s,1,1,clipboard))
        self.assertTrue(ws.request("logistics_cancel",s,1,1,clipboard));self.assertEqual(ws.active,example())
        self.assertNotIn("brief",ws.view(None,1,None));self.assertTrue(ws.view(s,1,1)["hasActive"])
        self.assertNotIn("brief",ws.view(s,1,7));self.assertEqual(ws.view(s,1,1)["brief"],example())
        clock[0]=NOW+timedelta(seconds=MAX_AGE+1)
        self.assertTrue(ws.view(s,1,1)["stale"]);self.assertNotIn("rows",ws.view(s,1,1)["observation"])
        clock[0]=NOW
        other=deepcopy(s);other["observation"]["commander"]="Different";other["unread"]=True
        self.assertFalse(ws.view(other,1,1)["hasActive"]);self.assertNotIn("brief",ws.view(s,1,1))
        self.assertTrue(ws.request("logistics_preview",s,1,1,clipboard));self.assertTrue(ws.request("logistics_apply",s,1,1,clipboard))
        self.assertFalse(ws.view(None,2,None)["hasActive"])
        self.assertTrue(ws.request("logistics_preview",s,2,1,clipboard))
        self.assertTrue(ws.request("logistics_clear",None,2,None,clipboard));self.assertFalse(ws.view(s,2,1)["hasPreview"])
        self.assertEqual(len(calls),4) # only explicit qualified previews

    def test_native_action_and_frame(self):
        s=snapshot();clip=[]
        fake=SimpleNamespace(closed=False,command_deck_preview=object(),generation=1,last_snapshot=s,last_poll_at=NOW,
              root=SimpleNamespace(clipboard_get=lambda:(clip.append("read"),json.dumps(example()))[1]))
        fake.logistics_state=lambda:Desktop.logistics_state(fake)
        fake.request_logistics_brief=lambda action:Desktop.request_logistics_brief(fake,action)
        for action in ("logistics_preview","logistics_apply","logistics_cancel","logistics_clear"):
            self.assertEqual(decode_action(encode_action(action)),action)
        self.assertTrue(dispatch(fake,"logistics_preview"));self.assertTrue(dispatch(fake,"logistics_apply"))
        self.assertEqual(clip,["read"])
        v=Desktop.logistics_view(fake);self.assertTrue(v["hasActive"])
        result=frame(s,None,age=1,logistics=v)
        encoded=encode(result)
        self.assertIn(b'Example supply plan',encoded);self.assertNotIn(b'"missionId"',encoded)
        old=frame(s,None,age=7,logistics=v)
        self.assertNotIn("brief",old["logistics"])
        limited=frame(s,None,age=1,logistics={**v,"test":"x"*70000})
        self.assertEqual(limited["logistics"]["status"],"frame_limit");self.assertNotIn("test",limited["logistics"])
        self.assertTrue(dispatch(fake,"logistics_clear"));self.assertEqual(clip,["read"])
        # Verify the native Desktop factory actually binds persistent storage,
        # including accepted v1 plans without pickup counts.
        with TemporaryDirectory() as directory:
            fake.preferences_root=Path(directory)/"preferences"
            fake.directory=Path(directory)/"journal"
            fake.logistics_workspace=None
            fake.last_poll_at=datetime.now(timezone.utc)
            self.assertTrue(dispatch(fake,"logistics_preview"));self.assertTrue(dispatch(fake,"logistics_apply"))
            self.assertEqual(Desktop.logistics_view(fake)["storageStatus"],"saved")
            fake.logistics_workspace=None
            restored=Desktop.logistics_view(fake)
            self.assertTrue(restored["hasActive"]);self.assertEqual(restored["brief"],example())
            self.assertNotIn("progress",restored)
            self.assertTrue(dispatch(fake,"logistics_clear"))

def browser_test():
    from playwright.sync_api import sync_playwright,expect
    with sync_playwright() as pw:
        executable=os.environ.get("MONGREL_CHROMIUM")
        opts={"executable_path":executable} if executable else {}
        browser=pw.chromium.launch(**opts)
        web=browser.new_page(viewport={"width":1100,"height":900})
        errors=[]
        web.on("pageerror",lambda e:errors.append(str(e)))
        markup=(ROOT/"member/index.html").read_text(encoding="utf-8")
        start=markup.index('<details class="wmm-workspace" id="multi-commodity-operation"')
        end=markup.index("</details>",start)+len("</details>")
        actual_form=markup[start:end].replace("<details ","<details open ",1)
        web.set_content('<div id="logistics-command-center"><input data-hauling-capacity value="150"></div>'+actual_form)
        web.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text}}})")
        web.add_script_tag(path=str(ROOT/"js/multi-commodity-operation.js"))
        web.evaluate("MongrelMultiCommodityOperation.connect(document.getElementById('multi-commodity-operation'))")
        row=web.locator("[data-operation-row-form]")
        for commodity,target,origin,prio in [("Platinum",300,50,"high"),("Gold",100,0,"normal")]:
            for field,value in [("commodity",commodity),("target",str(target)),("origin",str(origin)),("aboard","0"),("staged","0"),("delivered","0")]:
                row.locator('[name="'+field+'"]').fill(value)
            row.locator('[name=priority]').select_option(prio)
            row.locator('[data-operation-save]').click()
        web.locator("#operation-context-form [name=title]").fill("Example supply plan")
        web.locator("#operation-context-form [name=origin]").fill("Diaba / market")
        web.locator("#operation-context-form [name=destination]").fill("Synthetic destination")
        expect(web.locator("[data-operation-copy-brief]")).to_be_hidden()
        web.locator('[name=confirmed]').check()
        expect(web.locator("[data-operation-copy-brief]")).to_be_visible()
        web.locator("[data-operation-copy]").click()
        expect(web.locator("[data-operation-copy-status]")).to_have_text("Stage manifest copied.")
        assert web.evaluate("window.copied").startswith("Multi-commodity operation")
        web.locator("[data-operation-copy-brief]").click()
        expect(web.locator("[data-operation-copy-status]")).to_contain_text("Scout flight brief copied")
        copied=web.evaluate("window.copied");brief=parse_brief(copied)
        assert brief["stageTotal"]==350 and brief["firstLoad"]==[{"commodity":"Platinum","tons":150}]
        web.locator('[name=confirmed]').uncheck()
        expect(web.locator("[data-operation-copy-brief]")).to_be_hidden()
        assert not errors,errors
        web.add_script_tag(path=str(ROOT/"js/mixed-pickup-itinerary.js"))
        pickup=web.evaluate("""() => {
          const items=(commodity,tons)=>[{rowId:commodity,commodity,tons,supply:tons,price:1,priority:'normal'}];
          const p={assigned:150,cost:150n,suppliers:[
            {id:'a',station:'Alpha',system:'A',tons:100,items:items('Platinum',100)},
            {id:'b',station:'Beta',system:'B',tons:50,items:items('Gold',50)}]};
          const r=MongrelMixedPickupItinerary.plan(p,150,{name:'Hub'},'loads');
          return JSON.stringify(MongrelMixedPickupItinerary.pickupBrief(r,r.chosen.batches[0]));
        }""")
        assert parse_brief(pickup)["stageTotal"]==150
        web.close()
        # Actual Command Deck HTML, owner-generated frames and fixed request
        # actions; no cloud or external process. Only preview reads clipboard.
        for width in (1300,780,550):
            deck=browser.new_page(viewport={"width":width,"height":800},reduced_motion="reduce")
            deck.on("pageerror",lambda e:errors.append(str(e)))
            deck.goto((ROOT/"standalone/scout/command_deck.html").resolve().as_uri())
            s=snapshot(datetime.now(timezone.utc));temp=TemporaryDirectory()
            root=Path(temp.name)/"prefs";journal=Path(temp.name)/"journal"
            workspace=LogisticsWorkspace(root=root,directory=journal)
            deck.evaluate("window.actions=[];window.pywebview={api:{request:async a=>{window.actions.push(a);return true},ready:async()=>true}}")
            def send(snap=s,age=1):
                data=frame(snap,None,age=age,logistics=workspace.view(snap,1,age))
                deck.evaluate("(data)=>window.renderScout(data)",data)
            def action(button,name):
                deck.locator("#logistics-"+button).click()
                assert deck.evaluate("window.actions.at(-1)")==name
                workspace.request(name,s,1,1,lambda:copied)
                send()
            send();deck.get_by_role("button",name="Logistics",exact=True).click()
            expect(deck.locator("#deck-protected-note")).to_be_hidden()
            expect(deck.locator("#logistics-state")).to_have_text("Ready to preview")
            action("preview","logistics_preview")
            expect(deck.locator("#logistics-plan-status")).to_have_text("Preview only")
            expect(deck.locator("#logistics-hold-status")).to_have_text("Apply to compare")
            action("apply","logistics_apply")
            expect(deck.locator("#logistics-plan-status")).to_have_text("Active advisory plan")
            expect(deck.locator("#logistics-hold-status")).to_have_text("Matching ship observation")
            expect(deck.locator("#logistics-rows tr").first).to_contain_text("120")
            expect(deck.locator("#logistics-hold-note")).to_contain_text("80 t")
            assert deck.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+2")
            out=os.environ.get("MONGREL_LOGISTICS_SCREENSHOTS")
            if out:Path(out).mkdir(parents=True,exist_ok=True);deck.screenshot(path=str(Path(out)/f"logistics-{width}.png"),full_page=True)
            trial=deepcopy(s);trial["inventory"]["cargoAwaitingSidecar"]=True
            send(trial);expect(deck.locator("#logistics-hold-status")).to_have_text("Waiting for cargo sidecar")
            expect(deck.locator("#logistics-rows tr").first.locator("td").nth(3)).to_have_text("—")
            send(None,None);expect(deck.locator("#logistics-plan")).to_be_hidden()
            send();expect(deck.locator("#logistics-plan")).to_be_visible()
            # Previewing a second plan does not replace the active HUD projection.
            assert workspace.request("logistics_preview",s,1,1,lambda:pickup)
            send();expect(deck.locator("#logistics-pickup-stops")).to_contain_text("Alpha")
            expect(deck.locator("#logistics-pickup-stops")).to_contain_text("Gold · 50 t")
            expect(deck.locator("#logistics-pickup-heading")).to_have_text("Pickup grouping — order not optimized")
            action("apply","logistics_apply")
            expect(deck.locator("#logistics-plan-metrics")).to_contain_text("Quantity per trip")
            expect(deck.locator("#logistics-pickup-status")).to_have_text("Tracking not armed")
            s["pickupJournal"]={"epoch":"synthetic","seq":0,"ship":1,"events":[],"dock":{"station":"alpha","system":"a"}}
            send();expect(deck.locator("#logistics-resume")).to_be_visible()
            workspace.clock=lambda:datetime.now(timezone.utc)-timedelta(seconds=2)
            action("resume","logistics_resume")
            expect(deck.locator("#logistics-pickup-status")).to_have_text("Tracking journal purchases")
            expect(deck.locator("#logistics-pickup-stops")).to_contain_text("Docked here")
            s["pickupJournal"]["seq"]=1
            s["pickupJournal"]["events"]=[{"seq":1,"station":"alpha","system":"a","commodity":"platinum","tons":40,
                                              "at":iso(datetime.now(timezone.utc))}]
            send();expect(deck.locator("#logistics-pickup-note")).to_contain_text("40 t recorded")
            expect(deck.locator("#logistics-pickup-stops")).to_contain_text("40 / 100 t")
            expect(deck.locator("#logistics-path")).to_contain_text("Return / unload system")
            expect(deck.locator("#logistics-feedback")).to_contain_text("Checkpoint saved")
            workspace=LogisticsWorkspace(root=root,directory=journal)
            send();expect(deck.locator("#logistics-pickup-status")).to_have_text("Tracking needs review")
            expect(deck.locator("#logistics-pickup-note")).to_contain_text("40 t recorded")
            expect(deck.locator("#logistics-resume")).to_be_visible()
            assert workspace.request("logistics_preview",s,1,1,lambda:pickup)
            send();expect(deck.locator("#logistics-apply")).to_have_text("Refresh matching load (keep purchases)")
            action("apply","logistics_apply")
            expect(deck.locator("#logistics-pickup-note")).to_contain_text("40 t recorded")
            assert deck.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+2")
            action("clear","logistics_clear");expect(deck.locator("#logistics-plan")).to_be_hidden()
            expect(deck.locator("#logistics-pickups")).to_be_hidden()
            assert deck.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+2")
            deck.close();temp.cleanup()
        browser.close()
        assert not errors,errors
    print("PASS: actual website export + Scout clipboard preview, acceptance, observation, stale and responsive UI.")

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--browser",action="store_true");args=parser.parse_args()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(FlightBriefTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():sys.exit(1)
    if args.browser:browser_test()
