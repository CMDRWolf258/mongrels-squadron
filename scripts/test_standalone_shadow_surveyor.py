"""Verify standalone historical Surveyor isolation and replay."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
import shadow_surveyor as ss
from journal_reader import JournalReader

with TemporaryDirectory() as directory:
    root = Path(directory)
    production = root / "MongrelScout" / "surveyor.sqlite3"
    production.parent.mkdir()
    production.write_bytes(b"production sentinel")
    def event(kind, **fields):
        return {"event": kind, "timestamp": "2026-12-13T08:00:00Z", **fields}
    arrival = event("FSDJump", StarSystem="Diaba", SystemAddress=123)
    scan = event("Scan", SystemAddress=123, BodyID=2, BodyName="Diaba 2",
                 PlanetClass="Water world", MassEM=0.9, WasDiscovered=False,
                 WasMapped=False, ScanType="Detailed")
    with patch.dict(os.environ, {"LOCALAPPDATA": str(root)}):
        shadow = ss.ShadowSurveyor()
        try:
            shadow.observe("Pilot", scan)
            assert shadow.snapshot()["accepted"] == 0
            shadow.observe("Pilot", arrival)
            shadow.observe("Pilot", scan)
            result = shadow.snapshot()
            assert result["historicalOnly"] and not result["liveGalaxyVerified"]
            assert result["accepted"] == 2 and result["totals"]["estimatedUnsold"] > 0
            assert result["eventCounts"]["arrivals"] == 1 and result["eventCounts"]["bodyScans"] == 1
            detail = result["systemDetail"]
            assert detail["address"] == "123" and detail["knownBodies"] == 1
            assert detail["bodies"][0]["name"] == "Diaba 2"
            assert detail["bodies"][0]["personallyScanned"] is True
            assert detail["bodies"][0]["currentValue"] > 0
            candidates = result["creditCandidates"]
            assert len(candidates)==1 and candidates[0]["kind"]=="Scan"
            assert candidates[0]["amount"]==detail["bodies"][0]["currentValue"]
            advisor = detail["mappingAdvisor"]
            assert advisor["eligibleCount"] == 1 and advisor["targets"][0]["dssGainMin"] > 0
            assert advisor["targets"][0]["firstMappingCandidate"] is True
            detail["bodies"][0]["name"] = "tampered"
            assert shadow.snapshot()["systemDetail"]["bodies"][0]["name"] == "Diaba 2"
            assert shadow.ledger.path != production
            actual = shadow.ledger.snapshot("Pilot")
            assert actual["system"] is None, "historical replay must not activate a live system"
            assert shadow.ledger.path.is_file()
            shadow.observe("Pilot", scan)
            assert shadow.snapshot()["accepted"] == 2
            assert len(shadow.snapshot()["creditCandidates"])==1
            shadow.observe("Pilot", {**scan, "SystemAddress": 456})
            assert shadow.snapshot()["accepted"] == 2
            shadow.observe("Pilot", event("FSDJump", StarSystem="Unknown"))
            shadow.observe("Pilot", scan)
            assert shadow.snapshot()["systemContext"] is None
            assert shadow.snapshot()["systemDetail"] is None
            assert shadow.snapshot()["accepted"] == 2
            shadow.observe("Pilot", arrival)
            with patch.object(ss, "MAX_EVENTS", shadow.attempts):
                shadow.observe("Pilot", event("FSSDiscoveryScan", BodyCount=2))
                assert shadow.snapshot()["status"] == "limited"
                from exploration_diagnostics import project_exploration
                assert project_exploration(shadow.snapshot())["totals"] is None
            previous = shadow.ledger.path
            shadow.reset("Other")
            assert not previous.exists() and shadow.snapshot()["totals"] is None
            journal = root / "Journal.2026-12-13T080000.01.log"
            events = [event("Fileheader", gameversion="4.0", part=1),
                      event("Commander", Name="Pilot"), arrival, scan]
            journal.write_text("".join(json.dumps(row)+"\n" for row in events), encoding="utf-8")
            assert JournalReader(root).poll()["shadowSurveyor"] is None
            reader = JournalReader(root, shadow_surveyor=shadow)
            result = reader.poll()["shadowSurveyor"]
            assert result["accepted"] == 2 and result["totals"]["estimatedUnsold"] > 0
            part = root / "Journal.2026-12-13T080000.02.log"
            part.write_text(json.dumps(event("Fileheader",gameversion="4.0",part=2))+"\n"+
                            json.dumps(event("FSSDiscoveryScan",BodyCount=2))+"\n", encoding="utf-8")
            assert reader.poll()["shadowSurveyor"]["accepted"] == 3
            with part.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(event("Commander", Name="Other"))+"\n")
            assert reader.poll()["shadowSurveyor"]["totals"] is None
        finally:
            shadow.close()
    assert production.read_bytes() == b"production sentinel"
print("Standalone Surveyor historical replay and storage isolation fixtures passed")


# Organic completion candidates use journal identity and shared price model.
shadow=ss.ShadowSurveyor()
try:
    shadow.observe("Pilot",event("Location",StarSystem="Diaba",SystemAddress=123))
    shadow.observe("Pilot",event("Scan",SystemAddress=123,BodyID=2,BodyName="Diaba 2",
        PlanetClass="High metal content body",MassEM=0.2,WasDiscovered=False,ScanType="Detailed"))
    organic=event("ScanOrganic",SystemAddress=123,Body=2,ScanType="Analyse",
        Genus="$Codex_Ent_Stratum_Genus_Name;",Genus_Localised="Stratum",
        Species="$Codex_Ent_Stratum_07_Name;",Species_Localised="Stratum Tectonicas")
    shadow.observe("Pilot",organic)
    shadow.observe("Pilot",organic)
    rows=[x for x in shadow.snapshot()["creditCandidates"] if x["kind"]=="BioComplete"]
    assert len(rows)==1 and rows[0]["amount"]==19010800
    assert rows[0]["possibleBonus"] is None
    assert len(shadow.snapshot()["priorScanEvidence"])==1
finally:
    shadow.close()
print("Standalone organic completion candidate fixtures passed")


# Migrate the actual shared Surveyor schema, preserving exploration and
# expedition records, including committed WAL data, without editing EDMC.
from surveyor_migration import migrate,inspect,destination,legacy_path
from contextlib import closing
import sqlite3
with TemporaryDirectory() as tmp:
    root=Path(tmp)/"MongrelScoutStandaloneDev"
    source=legacy_path(root)
    shadow=ss.ShadowSurveyor()
    try:
        ledger=shadow.ledger_type(source)
        ledger.apply("Pilot",event("Location",StarSystem="Diaba",SystemAddress=123))
        ledger.apply("Pilot",scan)
        ledger.control("Pilot","start")
        with closing(sqlite3.connect(source)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("INSERT INTO sales VALUES(?,?,?,?)",("Pilot","fixture-sale",12345,"2026-12-13T08:00:00Z"))
            db.commit()
            before=db.execute("SELECT COUNT(*) FROM events").fetchone()
            assert inspect(root)["migrationRequired"]
            try:
                migrate(root)
                raise AssertionError("Unconfirmed migration accepted")
            except PermissionError:
                pass
            assert not destination(root).exists()
            copied=migrate(root,confirmed=True)
            assert copied==destination(root) and copied!=source
            assert inspect(root)["standaloneExists"]
            with closing(sqlite3.connect(copied)) as copied_db:
                assert copied_db.execute("SELECT total FROM sales WHERE digest='fixture-sale'").fetchone()==(12345,)
                assert copied_db.execute("SELECT COUNT(*) FROM events").fetchone()==before
                assert copied_db.execute("SELECT COUNT(*) FROM expeditions WHERE ended_at IS NULL").fetchone()==(1,)
            new=shadow.ledger_type(copied)
            assert new.snapshot("Pilot")["confirmedSalesLifetime"]==12345
            new.control("Pilot","end")
            assert db.execute("SELECT COUNT(*) FROM expeditions WHERE ended_at IS NULL").fetchone()==(1,)
            try:
                migrate(root,confirmed=True)
                raise AssertionError("Existing standalone ledger overwritten")
            except FileExistsError:
                pass
        # Invalid data must not leave a destination or a partial snapshot.
        invalid=Path(tmp)/"invalid.sqlite3"
        with closing(sqlite3.connect(invalid)) as db:
            db.execute("CREATE TABLE unrelated(value TEXT)")
            db.commit()
        alternate=Path(tmp)/"other"
        try:
            migrate(alternate,confirmed=True,source=invalid)
            raise AssertionError("Unrelated database accepted")
        except ValueError:
            pass
        assert not destination(alternate).exists()
    finally:
        shadow.close()
print("Non-destructive Surveyor database migration, WAL history and expedition isolation fixtures passed")
