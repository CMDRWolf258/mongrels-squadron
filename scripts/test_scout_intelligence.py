"""Synthetic local records, plus public 4.5 service/security tokens. No game or network."""
import json
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downloads/mongrel-scout"))
import intelligence as intel


def event(name, second=1, **data):
    return dict(timestamp=f"2026-12-11T00:00:{second:02}Z", event=name, **data)


HEADER = event("Fileheader", 0, gameversion="4.5.0.0")
LOGIN = event("LoadGame", Commander="PrivatePlayer", ShipID=8012, FID="private-fid")
SYSTEM = event("Location", 2, SystemAddress=5067927332257, StarSystem="LP 45-128",
               SystemSecurity="$GALAXY_MAP_SECURITY_high_criminal;", SystemSecurity_Localised="High Criminal",
               SystemGovernment="$government_Anarchy;", MarketID=3226924032, Docked=True,
               StationServices=["UnderworldContact", "ExampleNewService"],
               StationEconomies=[{"Name": "Mining", "Proportion": 1.125}])
CRIME = event("CrimeVictim", 3, Fine=0, Bounty=None, Offender="HiddenOffender", Victim="HiddenVictim",
              UnknownField="never-share", Token="credential",
              Jurisdictions=[dict(Name="Public faction", Confirmed=False, CrimeTier=0, PilotName="PrivateNPC")])
SAMPLE = [HEADER, LOGIN, SYSTEM, CRIME]


def lines(items):
    return b"".join((json.dumps(r) + "\n").encode() for r in items)


def until(check):
    end = time.monotonic() + 6
    while not check():
        if time.monotonic() > end:
            raise AssertionError("worker timed out")
        time.sleep(.02)


class Cases(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "Journal.01.log"

    def store(self):
        store = intel.Store(self.root, b"synthetic", 7, 8)
        self.addCleanup(store.db.close)
        return store

    def test_live_history_identity_and_safe_export(self):
        s, ctx = self.store(), {}
        sample = SAMPLE + [
            event("ShipTargeted", 4, PilotName="pilot secret", GlobalFine=0, TargetLocked=False),
            event("UnseenJournalEvent", 5, Novel="arbitrary-private-text", Commander="Hidden"),
            event("Loadout", 6, ShipID=8012, ShipName="private ship", Modules=[
                dict(Slot="Slot01", Item="int_powerplant_size5_class5", On=False, Extra="secret")]),
            event("MarketSell", 7, BlackMarket=False, TotalSale=0),
            event("RedeemVoucher", 8, Type="bounty", Amount=0),
            event("Scan", 9, BodyID=0, Materials=[dict(Name="iron", Percent=15.3)]),
        ]
        self.path.write_bytes(lines(sample))
        with s.db:
            for row in sample + [sample[-1]]:
                s.record(row, ctx, True)
        list(intel.replay(s, self.root, False, {}, lambda: False))
        summary = s.summary()
        self.assertEqual((summary["count"], summary["systems"], summary["stations"], summary["bodies"]), (8,1,1,1))
        self.assertEqual(summary["counts"]["services"], 1)
        s.export("1.0.0", "2.0.0")
        raw = (self.root / "evidence.json").read_text()
        for excluded in ["PrivatePlayer", "private-fid", "Hidden", "credential", "secret", "8012,", "private ship", "never-share", "arbitrary-private-text"]:
            self.assertNotIn(excluded, raw)
        report = json.loads(raw)
        self.assertEqual(report["schemaVersion"], 1)
        data = report["observations"]
        self.assertTrue(all(r["sources"] == ["live", "history"] for r in data))
        self.assertTrue(all(r["gameVersion"] == "4.5.0.0" for r in data))
        self.assertEqual(data[0]["fields"]["StationServices"], SYSTEM["StationServices"])
        self.assertEqual(data[0]["fields"]["StationEconomies"][0]["Proportion"], 1.125)
        self.assertEqual(data[1]["unmappedFields"], ["UnknownField"])
        self.assertEqual(data[3]["unmappedFields"], ["Novel"])
        crime = data[1]["fields"]
        self.assertIsNone(crime["Bounty"])
        self.assertIs(crime["Jurisdictions"][0]["Confirmed"], False)
        self.assertEqual(crime["Fine"], 0)
        self.assertNotIn("WasGlobalPayoff", crime)
        self.assertEqual(data[6]["scope"]["MarketID"], 3226924032)
        self.assertNotIn("MERC", str(data[4]["fields"]))
        with s.db:
            for r in [dict(HEADER,gameversion="4.4.0.0"),LOGIN,SYSTEM, event("LoadGame", 11), SYSTEM]:
                s.record(r, ctx, False)
        self.assertEqual(s.summary()["count"], 10)

    def test_activity_projection_and_search(self):
        s,ctx=self.store(),{}
        records=SAMPLE+[event("MarketSell",4,Type="Gold",Count=5,TotalSale=50000,Token="secret"),
                        event("MiningRefined",5,Type="Platinum"),
                        event("CollectCargo",6,Type="Gold",Count=2),
                        event("MissionAccepted",7,Name="private mission",MissionID=123,Reward=1000),
                        event("ScanOrganic",8,Species="Stratum",Commander="Hidden"),
                        event("ReceiveText",9,Message="secret")]
        with s.db:
            for row in records:
                s.record(row,ctx,True)
        result=s.activity({"category":"all","query":""})
        self.assertEqual(result["scope"],"retained_local_all_profiles")
        self.assertEqual(len(result["rows"]),7)
        raw=json.dumps(result)
        for secret in ("PrivatePlayer","Hidden","private mission","secret","MissionID","shipRef","session"):
            self.assertNotIn(secret,raw)
        self.assertEqual([v["event"] for v in s.activity({"category":"mining","query":"gold"})["rows"]],["CollectCargo"])
        self.assertEqual(s.activity({"category":"trade","query":"gold"})["rows"][0]["details"]["TotalSale"],50000)
        self.assertEqual(s.activity({"category":"travel","query":"LP 45"})["rows"][0]["event"],"Location")
        for invalid in ({"category":"bad"},{"query":"x"*81},{"path":"private"}):
            with self.assertRaises(ValueError):
                s.activity(invalid)

    def test_incremental_partial_rotation_resume(self):
        s = self.store()
        self.path.write_bytes(lines(SAMPLE)+b"bad\n[]\n"+lines([event("Docked", 5)])[:-1])
        progress = {}
        def run(full=False):
            list(intel.replay(s, self.root, full, progress, lambda: False))
        run()
        self.assertEqual(progress["skipped"], 2)
        self.assertEqual(s.summary()["count"], 2)
        run()
        self.assertEqual(progress["lines"], 0)
        with self.path.open("ab") as f:
            f.write(b"\n")
        run()
        self.assertEqual(progress["lines"], 1)
        self.path.write_bytes(lines([HEADER, LOGIN, event("CrimeConfirm", 6)]))
        run()
        self.assertEqual(s.summary()["count"], 4)
        other = self.root / "Journal.02.log"
        original = lines([HEADER, LOGIN] + [dict(CRIME, Fine=i) for i in range(160)])
        other.write_bytes(original)
        gen = intel.replay(s, self.root, False, progress, lambda: False)
        next(gen)
        next(gen)
        gen.close()
        run()
        self.assertEqual(progress["lines"], 98)
        run(True)
        self.assertEqual(progress["lines"], 165)
        self.assertEqual(other.read_bytes(), original)
        list(intel.replay(s, self.root, True, progress, lambda: True))
        self.assertEqual(progress["state"], "cancelled")

    def test_provider_conflicts_and_retention(self):
        s = self.store()
        now = time.time()
        for stamp, price, fetched in [(9,0,now-3), (3,30,now-1), (9,2,now-2)]:
            with s.db:
                s.remember(dict(address="123",name="A",fetchedAt=fetched,
                                data=dict(updatedAt=event("Location",stamp)["timestamp"],value=price)))
        self.assertEqual(s.summary()["reports"], 3)
        self.assertEqual(s.recall("123","a")["data"]["value"], 2)
        self.assertIsNone(s.recall("123","b"))
        with s.db:
            s.record(SYSTEM, {}, True)
        with patch.object(intel.time, "time", return_value=now+10*86400):
            s.trim()
        self.assertEqual((s.summary()["count"],s.summary()["reports"]), (0,0))
        for i in range(12):
            with s.db:
                s.remember(dict(address="123",name="A",fetchedAt=now-30+i,data={"test":"a"*800000}))
            s.trim()
        self.assertLessEqual(s.used(), 8*intel.MIB)
        self.assertLess(s.summary()["reports"], 12)

    def test_database_recovery(self):
        path = self.root / "intelligence.sqlite3"
        path.write_bytes(b"broken synthetic database")
        s = self.store()
        self.assertTrue(s.recovered)
        self.assertEqual(len(list(self.root.glob("*.damaged-*"))), 1)
        with s.db:
            s.record(CRIME, {}, True)
            s.db.execute("DROP TABLE reports")
            s.db.execute("PRAGMA user_version=1")
        s.db.close()
        s = self.store()
        self.assertEqual(s.summary()["count"], 1)
        s.db.execute("PRAGMA user_version=42")
        s.db.close()
        with self.assertRaisesRegex(RuntimeError, "newer_schema"):
            self.store()
        with sqlite3.connect(path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 42)

    def test_worker_and_sidecars(self):
        self.path.write_bytes(lines(SAMPLE))
        market = event("Outfitting", 10, MarketID=42)
        sidecar = self.root / "Outfitting.json"
        sidecar.write_text(json.dumps(dict(market, MarketID=53, Items=[{}])))
        self.assertIsNone(intel.supplemental(self.root, market))
        sidecar.write_text(json.dumps(dict(market, Items=[dict(id=129055874, BuyMercCoinsPrice=300)])))
        service = intel.Collector("1.0.0", self.root, False, 7, 8, self.root)
        self.addCleanup(service.close)
        self.assertTrue(service.ready.wait(3))
        service.observe("PrivatePlayer", CRIME)
        self.assertEqual(service.status()["count"], 0)
        service.request("configure", (True, 7, 8, self.root))
        until(lambda: service.status()["scan"]["state"] == "complete")
        for row in SAMPLE + [market]:
            service.observe("PrivatePlayer", row)
        service.request("export", "2.0.0")
        until(lambda: service.status()["exported"])
        data = (self.root / "evidence.json").read_text()
        self.assertIn("129055874", data)
        self.assertNotIn("PrivatePlayer", data)
        service.request("clear")
        until(lambda: not service.enabled and not (self.root / "evidence.json").exists())
        self.assertEqual(self.path.read_bytes(), lines(SAMPLE))
        self.assertFalse(service.error)
        service.close()
        self.assertFalse(service.thread.is_alive())


if __name__ == "__main__":
    unittest.main()
