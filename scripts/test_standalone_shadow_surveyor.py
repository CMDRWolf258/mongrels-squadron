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
            assert "Potential first mapping" in advisor["targets"][0]["reasons"]
            assert advisor["targets"][0]["distanceStatus"]=="unknown"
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


# Current-session persistent ledger: copy historical data, then process fresh
# journal appends through the actual reader and shared exploration model.
from persistent_surveyor import PersistentSurveyor
from hud_exploration import exploration_state
from datetime import datetime,timezone,timedelta

with TemporaryDirectory() as tmp:
    root=Path(tmp)/"MongrelScoutStandaloneDev"
    directory=Path(tmp)/"journals"
    directory.mkdir()
    journal=directory/"Journal.2026-12-13T080000.01.log"
    now=datetime.now(timezone.utc)-timedelta(seconds=5)
    def append_event(kind,when=None,**fields):
        row={"event":kind,"timestamp":(when or datetime.now(timezone.utc)).isoformat(),**fields}
        with journal.open("a",encoding="utf-8") as stream:
            stream.write(json.dumps(row)+"\n")
        return row
    shadow=ss.ShadowSurveyor()
    try:
        source=legacy_path(root)
        legacy=shadow.ledger_type(source)
        legacy.apply("Pilot",event("Location",StarSystem="Diaba",SystemAddress=123))
        legacy.apply("Pilot",scan)
        before=source.read_bytes()
        append_event("Fileheader",now,part=1,gameversion="4.0")
        append_event("LoadGame",now,Commander="Pilot",GameMode="Solo")
        append_event("Location",now,StarSystem="Diaba",SystemAddress=123)
        # Historical replay must never appear in the copied ledger.
        append_event("Scan",now,BodyID=3,BodyName="Diaba 3",SystemAddress=123,
            PlanetClass="Water world",MassEM=.7,WasDiscovered=False,WasMapped=False,ScanType="Detailed")
        reader=JournalReader(directory,shadow_surveyor=shadow)
        runtime=PersistentSurveyor(root)
        snap=reader.poll()
        try:
            runtime.arm(reader,snap,confirmed=True)
            raise AssertionError("Historical session activated persistent Surveyor")
        except PermissionError:
            pass
        append_event("Cargo",Vessel="Ship",Count=0)
        snap=reader.poll()
        assert reader.reporting_evidence(snap)
        view=runtime.arm(reader,snap,confirmed=True)
        reader.persistent_surveyor=runtime
        assert view["status"]=="active" and view["data"]["knownBodies"]==1
        runtime.control(reader,snap,"start")
        fresh=append_event("Scan",BodyID=4,BodyName="Diaba 4",SystemAddress=123,
            PlanetClass="Earthlike body",MassEM=1,WasDiscovered=False,WasMapped=False,ScanType="Detailed")
        snap=reader.poll()
        view=snap["persistentSurveyor"]
        assert view["status"]=="active" and view["data"]["knownBodies"]==2
        assert view["data"]["persistentLedger"] and not view["data"]["historicalOnly"]
        assert exploration_state(snap,{"name":"Diaba","address":"123"})["persistentLedger"]
        live=exploration_state(snap,{"name":"Diaba","address":"123"})
        director=live["targetDirector"]
        assert director["mappingTotal"]==2 and {row["name"] for row in director["mappingTargets"]}=={"Diaba 2","Diaba 4"}
        assert director["bioTotal"]==0
        from expedition_journal import read_journal
        timeline=read_journal(root,"Pilot",category="highlights")
        # The real copied ledger observes only the post-boundary body. The
        # replayed historical body must never be promoted to a new discovery.
        assert timeline["status"]=="ready",timeline
        assert any(row["body"]=="Diaba 4" and row["kind"]=="high_value" for row in timeline["rows"])
        assert not any(row["body"]=="Diaba 3" for row in timeline["rows"])
        assert "expeditionJournal" not in live and "expedition_log" not in live
        # Exercise the real Scout-to-HUD projection, not a hand-authored
        # director envelope. Also protect the old feed from optional oversize.
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
        from survey_frame import survey_frame
        projected=survey_frame({"system":{"name":"Diaba","address":"123"},"exploration":live},connected=True,age=0)
        assert projected["survey"]["director"]["mappingTotal"]==2
        assert projected["survey"]["director"]["mappingTargets"]==director["mappingTargets"]
        base_bytes=len(json.dumps({k:v for k,v in live.items() if k!="targetDirector"},ensure_ascii=True,allow_nan=False).encode("ascii"))
        with patch("persistent_surveyor.MAX_VIEW",base_bytes+30):
            runtime.dirty=True
            bounded=runtime.view()
            assert bounded["status"]=="active" and "targetDirector" not in bounded["data"]
            assert bounded["data"]["mappingAdvisor"]==live["mappingAdvisor"]
        runtime.dirty=True
        assert runtime.view()["data"]["targetDirector"]==director
        sys.path.pop(0)

        assert exploration_state(snap,{"name":"Other","address":"456"}) is None
        # Exercise the actual persistent projection without a historical fallback.
        persistent={"persistentSurveyor":view}
        matching={"name":"Diaba","address":"123"}
        assert exploration_state(persistent,matching)["persistentLedger"]
        assert exploration_state(persistent,{"name":"diaba","address":123})["persistentLedger"]
        for invalid in (None,{},{"name":"Diaba","address":None},{"name":None,"address":"123"},
                        {"name":"Diaba","address":True},{"name":"Other","address":"123"}):
            assert exploration_state(persistent,invalid) is None
        data=view["data"]
        current=data["system"]
        for invalid in (None,"not a timestamp",(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()):
            bad={"persistentSurveyor":{"status":"active","data":{**data,"system":{**current,"lastObservedAt":invalid}}}}
            assert exploration_state(bad,matching) is None
        for flag,value in (("persistentLedger",False),("historicalOnly",True)):
            bad={"persistentSurveyor":{"status":"active","data":{**data,flag:value}}}
            assert exploration_state(bad,matching) is None
        # A separately verified historical fallback remains historical, not live.
        bad={**snap,"persistentSurveyor":{"status":"active","data":{**data,"historicalOnly":True}}}
        fallback=exploration_state(bad,matching)
        assert fallback is None or fallback["historicalOnly"] is True
        # Verify fallback field aliases consumed by the existing HUD.
        from unittest.mock import patch as project_patch
        marker={"status":"active","startedAt":"2026-12-13T08:00:00Z","endedAt":None}
        credits={"status":"candidate_estimates","estimate":500,"excludedEstimate":100,
                 "currentSystemExcluded":True,"currentSystemEstimate":300,"scanCount":2,"mapCount":1,
                 "bioBaseEstimate":1000,"bioPossibleBonus":4000,"coverage":"bounded_replay_not_complete"}
        with project_patch("hud_exploration.project_session",return_value=marker), project_patch("hud_exploration.project_credits",return_value=credits):
            historical=exploration_state(bad,matching)
            assert historical is not None and historical["historicalOnly"] is True
            if historical["exobiology"] is not None:
                assert "confirmedSalesLifetime" in historical["exobiology"]
            exp=historical["expedition"]
            assert exp["currentSystemGain"]==300 and exp["existingDataExcluded"] is True
            assert exp["countedScans"]==2 and exp["countedMaps"]==1 and exp["historicalOnly"] is True
        with journal.open("a",encoding="utf-8") as stream:
            stream.write(json.dumps(fresh)+"\n")
        assert reader.poll()["persistentSurveyor"]["data"]["knownBodies"]==2
        runtime.control(reader,reader.poll(),"end")
        assert source.read_bytes()==before
        runtime.pause()
        assert reader.poll()["persistentSurveyor"]["status"]=="stopped"
        # Reopening the persistent ledger retains the new scan, with no replay.
        append_event("Cargo",Vessel="Ship",Count=0)
        runtime=PersistentSurveyor(root)
        snap=reader.poll()
        assert runtime.arm(reader,snap,confirmed=True)["data"]["knownBodies"]==2
        reader.persistent_surveyor=runtime
        with journal.open("a",encoding="utf-8") as stream:
            stream.write("malformed\n")
        assert reader.poll()["persistentSurveyor"]["status"]!="active"
        assert source.read_bytes()==before
    finally:
        shadow.close()
print("Persistent Surveyor live journal, preserved migration, expedition control and coverage safeguards passed")


# Exercise HUD's existing local expedition action path against the persistent
# journal-worker ledger, not the disposable replay estimate.
# Use the same headless Tk shim as the desktop regression suite.
import types
tk=types.ModuleType("tkinter")
tk.filedialog=tk.ttk=tk.messagebox=types.SimpleNamespace()
sys.modules.setdefault("tkinter",tk)
from desktop import Desktop
from hud_bridge import HudBridge
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from time import sleep
with TemporaryDirectory() as tmp:
    root=Path(tmp)/"MongrelScoutStandaloneDev"
    directory=Path(tmp)/"journals"
    directory.mkdir()
    journal=directory/"Journal.2026-12-13T080000.01.log"
    shadow=ss.ShadowSurveyor()
    bridge=HudBridge(port=0)
    try:
        legacy=shadow.ledger_type(legacy_path(root))
        legacy.apply("Pilot",event("Location",StarSystem="Diaba",SystemAddress=123))
        legacy.apply("Pilot",scan)
        now=datetime.now(timezone.utc)-timedelta(seconds=5)
        append_event("Fileheader",now,part=1,gameversion="4.0")
        append_event("LoadGame",now,Commander="Pilot",GameMode="Solo",Ship="sidewinder",ShipID=42)
        append_event("Location",now,StarSystem="Diaba",SystemAddress=123)
        reader=JournalReader(directory,shadow_surveyor=shadow)
        reader.poll()
        append_event("Cargo",Vessel="Ship",Count=0,Inventory=[])
        snap=reader.poll()
        runtime=PersistentSurveyor(root)
        runtime.arm(reader,snap,confirmed=True)
        reader.persistent_surveyor=runtime
        _,snap=Desktop.read(reader,directory)
        bridge.surveyor_enabled=True
        bridge.publish(snap)
        url=bridge.start()
        def post(body,header=True):
            headers={"Content-Type":"application/json"}
            if header:
                headers["X-Mongrel-HUD-Surveyor-Action"]="1"
            try:
                with urlopen(Request(url+"/v1/exploration/control",data=json.dumps(body).encode(),
                                     headers=headers,method="POST"),timeout=6) as r:
                    return r.status,json.load(r)
            except HTTPError as e:
                with e:
                    return e.code,json.load(e)
        assert post({"action":"start","system":"Diaba"},False)[0]==403
        assert not post({"action":"start","system":"Other"})[1]["ok"]
        assert not post({"action":"include_previous","system":"Diaba","value":{"systemAddress":"456","bodyIds":["2"]}})[1]["ok"]
        def dispatch(body,move=False):
            with ThreadPoolExecutor(max_workers=1) as worker:
                result=worker.submit(post,body)
                pending=None
                for _ in range(150):
                    pending=bridge.take_surveyor_command()
                    if pending:
                        break
                    sleep(.01)
                assert pending is not None, result.result(timeout=6) if result.done() else body
                if move:
                    append_event("FSDJump",StarSystem="Other",SystemAddress=456)
                _,snap=Desktop.read(reader,directory,surveyor_command=pending,community=bridge.community)
                bridge.publish(snap)
                return result.result(timeout=6)[1]
        assert not post({"action":"record_quote","system":"Diaba","value":True})[1]["ok"]
        assert not post({"action":"record_quote","system":"Other","value":1000})[1]["ok"]
        quote=dispatch({"action":"record_quote","system":"Diaba","value":1000})
        assert quote["ok"],quote
        provider_calls=[]
        def catalogue(name,address):
            provider_calls.append((name,address))
            return {"status":"community_cataloged","providers":["Spansh"],"catalogedBodies":1,"claimEvidence":False},False
        bridge.community.fetch=catalogue
        assert not provider_calls
        assert not post({"action":"intel_on"})[1]["ok"]  # malformed native request
        assert dispatch({"action":"intel_on","system":""})["communityEnabled"]
        for _ in range(100):
            _,snap=Desktop.read(reader,directory,community=bridge.community)
            bridge.publish(snap)
            cached=runtime.ledger.cached_intelligence("Pilot","123")
            if cached and cached.get("catalogedBodies")==1: break
            sleep(.02)
        assert cached and cached["claimEvidence"] is False and provider_calls==[("Diaba","123")]
        assert snap["explorationCommunityEnabled"] is True
        assert not dispatch({"action":"intel_off","system":""})["communityEnabled"]
        assert dispatch({"action":"start","system":"Diaba"})["ok"]
        assert dispatch({"action":"mark_existing","system":"Diaba"})["ok"]
        assert dispatch({"action":"undo_existing","system":"Diaba"})["ok"]
        assert not dispatch({"action":"end","system":"Diaba"},move=True)["ok"]
    finally:
        bridge.close()
        shadow.close()
print("HUD persistent expedition controls, local headers and stale-context rejection passed")


# Current-game mining: recovered quantities are display-only; the durable
# tracker excludes replay, cargo/pickups remain distinct, quotes are qualified.
from mining_session import MiningSession,hold_from_inventory
from hud_bridge import project_state
with TemporaryDirectory() as tmp:
    directory=Path(tmp)
    journal=directory/"Journal.2026-12-13T080000.01.log"
    now=datetime.now(timezone.utc)-timedelta(seconds=5)
    append_event("Fileheader",now,part=1,gameversion="4.0")
    append_event("LoadGame",now,Commander="Pilot",GameMode="Solo",Ship="sidewinder",ShipID=42)
    append_event("Location",now,StarSystem="Diaba",SystemAddress=123)
    append_event("Loadout",now,Ship="sidewinder",ShipID=42,CargoCapacity=100)
    append_event("MiningRefined",now,Type="platinum",Count=90)
    shadow=ss.ShadowSurveyor()
    try:
        reader=JournalReader(directory,shadow_surveyor=shadow)
        initial=reader.poll()["miningSession"]
        assert initial["refinedTons"]==90 and initial["recoveredFromJournal"] and reader.mining.session is None
        append_event("MiningRefined",Type="platinum",Count=2)
        append_event("Cargo",Vessel="Ship",Count=12,Inventory=[{"Name":"platinum","Count":2},{"Name":"drones","Count":10}])
        _,snap=Desktop.read(reader,directory)
        m=snap["miningSession"]
        assert m["refinedTons"]==92 and m["hold"]["free"]==88 and m["hold"]["limpets"]==10
        assert project_state(snap,"fixture")["miningSession"]["refinedTons"]==92
        assert reader.poll()["miningSession"]["refinedTons"]==92
        assert reader.mining.snapshot(None,datetime.now(timezone.utc).timestamp())["refinedTons"]==2
        # Loadout shows the actual large-hangar family, not a claimed exact SRV.
        loadout={"Ship":"sidewinder","ShipID":42,"CargoCapacity":100}
        append_event("Loadout",**loadout,Modules=[{"Slot":"Slot08_Size4","Item":"int_mkiilargebuggybay_size4_class3_free","On":True}])
        _,snap=Desktop.read(reader,directory)
        assert snap["inventory"]["ship"]["surfaceMiningEquipment"]=="large_hangar"
        assert project_state(snap,"fixture")["ship"]["surfaceMiningEquipment"]=="large_hangar"
        append_event("LaunchSRV",SRVType="mev_rhino",PlayerControlled=True)
        assert project_state(Desktop.read(reader,directory)[1],"fixture")["ship"]["surfaceMiningEquipment"]=="rhino_observed"
        append_event("CollectCargo",Type="gold",Count=1)
        m=reader.poll()["miningSession"]
        assert m["refinedTons"]==92 and m["surfacePickups"][0]["count"]==1
        append_event("DockSRV")
        assert project_state(Desktop.read(reader,directory)[1],"fixture")["ship"]["surfaceMiningEquipment"]=="rhino_observed"
        append_event("Loadout",**loadout,Modules=[{"Item":"int_buggybay_size2_class2"}])
        assert project_state(Desktop.read(reader,directory)[1],"fixture")["ship"]["surfaceMiningEquipment"]=="other_hangar"
        append_event("Loadout",**loadout,Modules=[{"Item":"int_cargorack_size2_class1"}])
        assert project_state(Desktop.read(reader,directory)[1],"fixture")["ship"]["surfaceMiningEquipment"]=="no_hangar"
        append_event("Loadout",**loadout,Modules=[{"Item":None}])
        assert "surfaceMiningEquipment" not in project_state(Desktop.read(reader,directory)[1],"fixture")["ship"]
        append_event("FSDJump",StarSystem="Other",SystemAddress=456)
        assert reader.poll()["miningSession"]["status"]=="ended"
    finally:
        shadow.close()
m=MiningSession()
t=datetime.now(timezone.utc)-timedelta(seconds=90)
m.observe("Pilot",{"event":"MiningRefined","timestamp":t.isoformat(),"Type":"platinum","Count":2},
          "Diaba","123",42)
hold=hold_from_inventory({"ship":{"CargoCapacity":100},"cargo":{"timestamp":t.isoformat(),
    "count":12,"items":[{"name":"platinum","count":2},{"name":"drones","count":10}]}})
at=t.timestamp()+90
assert m.snapshot(hold,at)["holdValue"] is None
m.market_snapshot({"timestamp":t.isoformat(),"system":"Diaba","station":"Port One",
                   "commodities":[{"name":"platinum","sellPrice":50000,"demand":50}]},at)
view=m.snapshot(hold,at)
assert view["refinedPerHour"]==80 and view["outputValue"]==100000 and view["holdValue"]==100000
assert view["fillSeconds"]==3960
assert m.snapshot(hold,at+21601)["outputValue"] is None
# Both adapters must qualify mining identity and cargo timestamps.
from datetime import datetime as MiningDateTime, timezone as MiningTimezone, timedelta as MiningDelta
def check_mining_context(model):
    t=MiningDateTime(2026,12,15,12,0,tzinfo=MiningTimezone.utc)
    entry={"event":"MiningRefined","timestamp":t.isoformat(),"Type":"platinum","Count":2}
    for owner,system,address,ship in (("","Diaba","123",42),("Pilot","","123",42),("Pilot","Diaba","",42),("Pilot","Diaba","123",None)):
        m=model()
        m.observe(owner,entry,system,address,ship)
        assert m.snapshot(None,t.timestamp())["status"]=="waiting"
    for kind in ("ShipyardBuy","ShipyardNew","ShipyardSwap"):
        m=model()
        m.observe("Pilot",entry,"Diaba","123",42)
        at=t.timestamp()+90
        hold={"vessel":"Ship","used":12,"capacity":100,"free":88,"limpets":10,"updatedAt":t.isoformat()}
        assert m.snapshot(hold,at)["fillSeconds"]==3960
        future={**hold,"updatedAt":(t+MiningDelta(seconds=91)).isoformat()}
        assert m.snapshot(future,at)["hold"] is None
        assert m.snapshot(future,at)["fillSeconds"] is None
        m.observe("Pilot",{"event":kind,"timestamp":(t+MiningDelta(seconds=90)).isoformat()},"Diaba","123",42)
        assert m.snapshot(hold,at)["status"]=="ended"
        assert m.snapshot(hold,at)["hold"] is None
    m=model()
    m.observe("Pilot",entry,"Diaba","123",42)
    m.session["refined"]["platinum"]["count"]=2**31-1
    m.observe("Pilot",entry,"Diaba","123",42)
    assert m.snapshot(None,t.timestamp())["endReason"]=="Observation limit reached"
    assert m.snapshot(None,t.timestamp())["refinedTons"]==2**31-1
    # Mission-reserved cargo occupies hold space but is not available to sell.
    m=model()
    m.observe("Pilot",entry,"Diaba","123",42)
    m.observe("Pilot",{"event":"Market","timestamp":t.isoformat(),"StationName":"Port One","MarketID":42,
                       "Items":[{"Name":"platinum","SellPrice":50000,"Demand":50}]},"Diaba","123",42)
    cargo={"vessel":"Ship","used":12,"capacity":100,"free":88,"limpets":0,"updatedAt":t.isoformat(),
           "items":[{"key":"platinum","count":12,"missionCount":10}]}
    view=m.snapshot(cargo,t.timestamp()+90)
    assert view["holdValue"]==100000 and view["outputValue"]==100000
    assert m.snapshot({**cargo,"items":[{"key":"platinum","count":12,"missionCount":12}]},t.timestamp()+90)["holdValue"] is None
    assert m.snapshot({**cargo,"items":[{"key":"platinum","count":12,"missionCount":13}]},t.timestamp()+90)["holdValue"] is None

check_mining_context(MiningSession)
tagged=hold_from_inventory({"ship":{"CargoCapacity":100},"cargo":{"timestamp":t.isoformat(),"count":12,
    "items":[{"name":"platinum","count":2},{"name":"platinum","count":10,"missionId":7}]}})
assert sum(row["missionCount"] for row in tagged["items"])==10
assert m.snapshot(tagged,at)["holdValue"]==100000
m.market_snapshot({"timestamp":(t+timedelta(seconds=1)).isoformat(),"system":"Diaba","station":"Port One",
                   "commodities":[]},at)
assert m.snapshot(tagged,at)["holdValue"] is None
print("Standalone live mining statistics, verified cargo hold, SRV separation and quote expiry passed")


# Clean game restart without restarting Scout: reuse the same persistent
# ledger only after a verified header, matching LoadGame and location.
for next_commander,header_mode in (("Pilot","complete"),("Other","complete"),
        ("Pilot","split"),("Pilot","invalid"),("Pilot","replaced"),("Pilot","timeout"),("Pilot","future")):
    with TemporaryDirectory() as tmp:
        root=Path(tmp)/"MongrelScoutStandaloneDev"
        directory=Path(tmp)/"journals"
        directory.mkdir()
        journal=directory/"Journal.2026-12-13T080000.01.log"
        shadow=ss.ShadowSurveyor()
        try:
            source=legacy_path(root)
            legacy=shadow.ledger_type(source)
            legacy.apply("Pilot",event("Location",StarSystem="Diaba",SystemAddress=123))
            legacy.apply("Pilot",scan)
            now=datetime.now(timezone.utc)-timedelta(seconds=10)
            append_event("Fileheader",now,part=1,gameversion="4.0")
            append_event("LoadGame",now,Commander="Pilot",GameMode="Solo")
            append_event("Location",now,StarSystem="Diaba",SystemAddress=123)
            reader=JournalReader(directory,shadow_surveyor=shadow)
            reader.poll()
            append_event("Cargo",Vessel="Ship",Count=0)
            snap=reader.poll()
            runtime=PersistentSurveyor(root)
            runtime.arm(reader,snap,confirmed=True)
            reader.persistent_surveyor=runtime
            runtime.control(reader,snap,"start")
            append_event("Scan",BodyID=4,BodyName="Diaba 4",SystemAddress=123,
                PlanetClass="Earthlike body",MassEM=1,WasDiscovered=False,WasMapped=False,ScanType="Detailed")
            append_event("Shutdown")
            assert reader.poll()["persistentSurveyor"]["status"]=="session_ended"
            journal=directory/"Journal.2026-12-13T080100.01.log"
            if header_mode=="complete":
                append_event("Fileheader",part=1,gameversion="4.0")
            else:
                journal.touch()
                prior_path=reader.path
                assert reader.poll()["persistentSurveyor"]["status"]=="session_ended"
                assert reader.path==prior_path
                header_at=datetime.now(timezone.utc)
                if header_mode=="future":header_at+=timedelta(seconds=1)
                header=(json.dumps({"event":"Fileheader","timestamp":header_at.isoformat(),
                    "part":1,"gameversion":"4.0"})+"\n").encode()
                journal.write_bytes(header[:15])
                assert reader.poll()["persistentSurveyor"]["status"]=="session_ended"
                if header_mode=="invalid":
                    with journal.open("ab") as stream:stream.write(b"invalid\n")
                elif header_mode=="replaced":
                    replacement=journal.with_suffix(".tmp")
                    replacement.write_bytes(header)
                    replacement.replace(journal)
                else:
                    with journal.open("ab") as stream:stream.write(header[15:])
                    if header_mode=="future":
                        assert reader.poll()["persistentSurveyor"]["status"]=="session_ended"
                        sleep(max(0,(header_at-datetime.now(timezone.utc)).total_seconds())+0.05)
                    elif header_mode=="timeout":
                        with patch("journal_reader.monotonic",return_value=reader._restart_header_wait[1]+121):
                            assert reader.poll()["persistentSurveyor"]["status"]=="session_continuity_unverified"
            append_event("LoadGame",Commander=next_commander,GameMode="Solo")
            append_event("Location",StarSystem="Diaba",SystemAddress=123)
            append_event("Scan",BodyID=5,BodyName="Diaba 5",SystemAddress=123,
                PlanetClass="Water world",MassEM=.9,WasDiscovered=False,WasMapped=False,ScanType="Detailed")
            view=reader.poll()["persistentSurveyor"]
            if header_mode in ("invalid","replaced","timeout"):
                assert view["status"]=="session_continuity_unverified"
                assert runtime.ledger.snapshot("Pilot")["knownBodies"]==2
            elif next_commander=="Pilot":
                assert view["status"]=="active" and view["data"]["knownBodies"]==3
                assert reader.persistent_surveyor is runtime
                assert view["data"]["persistentLedger"]
            else:
                assert view["status"]=="session_identity_unverified"
                assert runtime.ledger.snapshot("Pilot")["knownBodies"]==2
        finally:
            shadow.close()
print("Persistent Surveyor clean/split/future-header game restart, invalid/replaced/timed-out header and mismatched commander fixtures passed")

# Community lookup: no network, no ledger writes, no stale result applied
# after a jump, opt-out, or reader/commander change. Fake clock avoids sleeps
# for the provider pacing and cache expiry policy.
from community_lookup import CommunityLookup
from threading import Event
from time import sleep
def wait_catalogue(worker):
    for _ in range(200):
        if worker.future and worker.future[0].done(): return
        sleep(.005)
    raise AssertionError("fixture worker did not finish")

calls=[]
release=Event()
def blocked_catalogue(name,address):
    calls.append((name,address))
    assert release.wait(3)
    return {"status":"community_cataloged","providers":["Spansh"],"claimEvidence":False,"catalogedBodies":2},False

clock=[10.]
a=("epoch","Pilot","Diaba","123")
b=("epoch","Pilot","Other","456")
other=("other-epoch","OtherPilot","Other","456")
worker=CommunityLookup(fetch=blocked_catalogue,clock=lambda:clock[0],wall=lambda:100.)
try:
    assert worker.tick(a,None) is None and worker.future is None
    worker.command("intel_on",a)
    assert worker.tick(a,None) is None
    assert worker.tick(b,None) is None
    release.set()
    wait_catalogue(worker)
    assert worker.tick(b,None) is None  # old result discarded, still paced
    assert calls==[("Diaba","123")]
    clock[0]+=4
    assert worker.tick(b,None) is None
    wait_catalogue(worker)
    details,ttl=worker.tick(b,None)
    assert details["claimEvidence"] is False and ttl==43200
    assert calls==[("Diaba","123"),("Other","456")]
    assert worker.tick(b,{"expiresAt":200}) is None
    worker.command("intel_refresh",b)
    clock[0]+=4
    assert worker.tick(b,{"expiresAt":200}) is None
    wait_catalogue(worker)
    worker.command("intel_off",b)
    assert worker.tick(b,None) is None and not worker.enabled(b)
    worker.command("intel_on",b)
    clock[0]+=4
    assert worker.tick(b,None) is None
    wait_catalogue(worker)
    assert worker.tick(other,None) is None and not worker.enabled(other)
finally:
    release.set()
    worker.close()
print("Community lookup opt-in, scoped response, pacing, refresh and invalidation passed")
