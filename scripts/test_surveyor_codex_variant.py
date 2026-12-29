"""Frontier Codex biological variants and unified status-roster acceptance."""
from __future__ import annotations
import importlib.util
import tempfile
from pathlib import Path

source=Path(__file__).resolve().parents[1]/"downloads"/"mongrel-scout"/"surveyor.py"
spec=importlib.util.spec_from_file_location("codex_variant_surveyor",source)
assert spec and spec.loader
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
ADDR=130094812
SYS="NGC 2546 Sector LX-S c17-3"
BODY=SYS+" B 18 a"
def evt(event,n,**k):
    return {"event":event,"timestamp":f"2026-10-14T00:{n:02}:00Z",**k}
base={"event":"CodexEntry","timestamp":"2026-10-14T00:12:00Z",
      "SystemAddress":ADDR,"BodyID":3,"EntryID":1900019,
      "Category":"$Codex_Category_Biology;",
      "SubCategory":"$Codex_SubCategory_Organic_Structures;",
      "Name":"$Codex_Ent_Bacterial_004_01_Name;",
      "Name_Localised":"Bacterium Bullaris - Gold"}
assert module._bio_codex_identity(base)==("Bacterium Bullaris","Gold")
assert module._bio_codex_identity(dict(base,Name_Localised="Bacterium Bullaris – Gold"))==("Bacterium Bullaris","Gold")
assert module._bio_codex_identity(dict(base,Name_Localised="Bacterium Bullaris"))==("Bacterium Bullaris","")
assert module._bio_codex_identity(dict(base,Name_Localised="Bacterium BullarisDoppel - Gold")) is None
assert module._bio_codex_identity(dict(base,Name_Localised="Unidentified organic colony - Gold")) is None
assert module._bio_codex_identity(dict(base,Category="$Codex_Category_Geology;")) is None
with tempfile.TemporaryDirectory() as tmp:
    survey=module.Surveyor(Path(tmp)/"db.sqlite")
    survey.apply("Wolf",evt("FSDJump",0,SystemAddress=ADDR,StarSystem=SYS))
    survey.apply("Wolf",evt("Scan",1,SystemAddress=ADDR,BodyID=3,BodyName=BODY,
        PlanetClass="Icy body",Atmosphere="thin Methane atmosphere",
        Landable=True,WasFootfalled=False))
    signal=[{"Type":"$SAA_SignalType_Biological;","Type_Localised":"Biological","Count":2}]
    snap=survey.apply("Wolf",evt("SAASignalsFound",2,SystemAddress=ADDR,BodyID=3,BodyName=BODY,
        Signals=signal,
        Genuses=[{"Genus":"$Codex_Ent_Bacterial_Genus_Name;","Genus_Localised":"Bacterium"},
                 {"Genus":"$Codex_Ent_Fonticulua_Genus_Name;","Genus_Localised":"Fonticulua"}]))
    original=snap["exobiology"]["biologicalBodies"][0]["genusOverview"]
    assert len(original)==2
    assert next(row for row in original if row["genus"]=="Bacterium")["exact"] is False
    badbody=dict(base,BodyID=7,Name_Localised="Bacterium Bullaris - Gold",timestamp="2026-10-14T00:09:00Z")
    survey.apply("Wolf",badbody)
    assert next(row for row in survey.snapshot("Wolf")["exobiology"]["biologicalBodies"] if row["bodyId"]=="3")["genusOverview"][0]["exact"] is False

    snap=survey.apply("Wolf",base)
    body=next(row for row in snap["exobiology"]["biologicalBodies"] if row["bodyId"]=="3")
    bacterial=next(row for row in body["genusOverview"] if row["genus"]=="Bacterium")
    assert bacterial["species"]=="Bacterium Bullaris"
    assert bacterial["variant"]=="Gold"
    assert bacterial["sampleStatus"]=="identified"
    assert bacterial["sampleComplete"] is False
    assert bacterial["minBase"]==bacterial["maxBase"]==1152500
    assert len(body["genusOverview"])==2
    font=next(row for row in body["genusOverview"] if row["genus"]=="Fonticulua")
    assert font["exact"] is False

    # Old Scout recorded this Codex digest but skipped the non-exact name.
    # Replaying that Codex journal line must restore the same species safely.
    with survey.lock,survey._connect() as conn:
        state=survey._load(conn,"bodies","Wolf",str(ADDR),"3")
        state.pop("bioIdentified",None)
        survey._save(conn,"bodies","Wolf",str(ADDR),state,"3")
    fixed=survey.apply("Wolf",base,historic=True)
    assert fixed is not None
    restored=next(x for x in survey.snapshot("Wolf")["exobiology"]["biologicalBodies"] if x["bodyId"]=="3")
    assert next(x for x in restored["genusOverview"] if x["genus"]=="Bacterium")["species"]=="Bacterium Bullaris"

    def organic(stage,n):
        return evt("ScanOrganic",n,SystemAddress=ADDR,Body=3,ScanType=stage,
            Genus="$Codex_Ent_Bacterial_Genus_Name;",Genus_Localised="Bacterium",
            Species="$Codex_Ent_Bacterial_Bullaris_Name;",Species_Localised="Bacterium Bullaris")
    for stage,n in (("Log",15),("Sample",16),("Analyse",17)):
        snap=survey.apply("Wolf",organic(stage,n))
    body=next(x for x in snap["exobiology"]["biologicalBodies"] if x["bodyId"]=="3")
    rows=body["genusOverview"]
    assert len(rows)==2 and len(body["sampledSpecies"])==1
    complete=next(x for x in rows if x["genus"]=="Bacterium")
    assert complete["exact"] and complete["sampleStatus"]=="completed"
    assert complete["sampleComplete"] is True
    assert complete["minBase"]==1152500
    assert survey.snapshot("Wolf")["expedition"]["exobiology"]["completedSpecies"]==0
print("Bacterium Bullaris - Gold Codex, stored replay, body-specific identification, and completed-roster state PASSED")

# Standalone live drain: use the actual PersistentSurveyor and HUD projection,
# while providing a verified reader boundary without a game/Windows process.
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import sys
import time
import sqlite3
from contextlib import closing
from unittest.mock import patch

root=source.parents[2]
sys.path.insert(0,str(root/"standalone"/"scout"))
sys.path.insert(0,str(root/"experiments"/"overlay-renderer"))
from persistent_surveyor import PersistentSurveyor
from survey_frame import survey_frame

now=datetime.now(timezone.utc).replace(microsecond=0)
def live(kind,offset,**fields):
    return {"event":kind,"timestamp":(now+timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%SZ"),**fields}

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)
    reference=module.Surveyor(path/"reference.sqlite")
    # Existing unsold exploration history, including a prior-scanned body
    # in a different system that must stay selectable on arrival.
    other=ADDR+1
    other_name=SYS+" prior"
    for event in [
        live("Location",-60,StarSystem=SYS,SystemAddress=ADDR),
        live("Scan",-59,SystemAddress=ADDR,BodyID=3,BodyName=BODY,PlanetClass="Icy body",
             MassEM=0.5,Atmosphere="thin Methane atmosphere",Landable=True,WasDiscovered=False),
        live("SAASignalsFound",-58,SystemAddress=ADDR,BodyID=3,BodyName=BODY,Signals=signal,
             Genuses=[{"Genus":"$Codex_Ent_Bacterial_Genus_Name;","Genus_Localised":"Bacterium"},
                      {"Genus":"$Codex_Ent_Fonticulua_Genus_Name;","Genus_Localised":"Fonticulua"}]),
        live("Scan",-57,SystemAddress=other,BodyID=4,BodyName=other_name+" 4",
             PlanetClass="Water world",MassEM=1.0,WasDiscovered=False),
    ]:
        reference.apply("Wolf",event)
    with reference.lock,reference._connect() as conn:
        for index in range(1500):
            ident=str(200000000+index)
            reference._save(conn,"systems","Wolf",ident,{"name":f"History {index}","address":ident,
                  "estimatedOutstanding":100+index,"valueCoverage":1})
    for ident in range(10,34):
        reference.apply("Wolf",live("Scan",-56,SystemAddress=ADDR,BodyID=ident,
             BodyName=f"{SYS} {ident}",PlanetClass="Icy body",Landable=True,
             Atmosphere="thin Methane atmosphere",MassEM=0.5),historic=True)
        reference.apply("Wolf",live("SAASignalsFound",-55,SystemAddress=ADDR,BodyID=ident,
             BodyName=f"{SYS} {ident}",Signals=signal,
             Genuses=[{"Genus_Localised":"Fonticulua"},{"Genus_Localised":"Bacterium"}]),historic=True)
    with patch.object(reference,"_utc_now",return_value=live("Location",-40)["timestamp"]):
        reference.control("Wolf","start")
    target=path/"deferred.sqlite"
    with closing(sqlite3.connect(reference.path)) as a,closing(sqlite3.connect(target)) as b:
        a.backup(b)
    ledger=module.Surveyor(target)
    runtime=PersistentSurveyor(path)
    reader=SimpleNamespace(directory=path,hud=SimpleNamespace(epoch=1),
        observation=SimpleNamespace(commander="Wolf",game_version="Live",shutdown_observed=False),
        navigation=SimpleNamespace(system={"name":SYS,"address":str(ADDR)}),
        activity=SimpleNamespace(gap=False),discarding=False,partial_line=False,
        reporting_evidence=lambda *args,**kwargs:True)
    runtime.ledger=ledger
    runtime.scope=runtime.context(reader)
    runtime.current=(SYS,str(ADDR))
    runtime.status="active"
    before=runtime.view()
    def hud(view,system=SYS,addr=ADDR,body=BODY):
        return survey_frame({"system":{"name":system,"address":str(addr)},
           "exploration":view["data"],"status":{"timestamp":now.isoformat(),
              "bodyName":body,"systemAddress":str(addr),"inSrv":True}},
             connected=True,age=0,now=now)["survey"]["biology"]["roster"]
    assert not any(r.get("species")=="Fonticulua Campestris" for r in hud(before))
    events=[
        dict(base,timestamp=live("CodexEntry",-20)["timestamp"],
             Name_Localised="Fonticulua Campestris - Emerald",EntryID=1900020),
        dict(base,timestamp=live("CodexEntry",-19)["timestamp"]),
        live("FSSAllBodiesFound",-18,SystemAddress=ADDR,Count=25),
    ]
    # A burst shares one published full snapshot; no added polling, no
    # intermediate HUD clears. Both identifications appear on this first view.
    with patch.object(reference,"_snapshot",wraps=reference._snapshot) as old_snapshot:
        start=time.perf_counter()
        for event in events:
            reference.apply("Wolf",event,SYS,ADDR)
        expected=reference.snapshot("Wolf")
        old_elapsed=time.perf_counter()-start
        assert old_snapshot.call_count==len(events)+1
    with patch.object(ledger,"_snapshot",wraps=ledger._snapshot) as new_snapshot:
        start=time.perf_counter()
        for event in events:
            runtime.observe(reader,event,live_append=True)
        result=runtime.finish(reader,{"status":"observed"})
        elapsed=time.perf_counter()-start
        assert new_snapshot.call_count==1
        assert runtime.view()==result and new_snapshot.call_count==1
    assert result["status"]=="active" and not runtime.pending
    assert ledger.snapshot("Wolf")==expected
    roster=hud(result)
    assert any(r.get("species")=="Fonticulua Campestris" and r["status"]=="identified" for r in roster),roster
    assert any(r.get("species")=="Bacterium Bullaris" and r["status"]=="identified" for r in roster),roster
    assert expected["expedition"]["exobiology"]["completedSpecies"]==0
    assert expected["system"]["fssComplete"] is True
    # A live arrival followed by DSS in the same drain must capture the
    # prior-scan estimate at the arrival boundary, not after mapping.
    arrival=live("FSDJump",-16,StarSystem=other_name,SystemAddress=other)
    mapped=live("SAAScanComplete",-15,SystemAddress=other,BodyID=4,BodyName=other_name+" 4",
                ProbesUsed=4,EfficiencyTarget=5)
    reader.navigation.system={"name":other_name,"address":str(other)}
    for event in [arrival,mapped]:
        reference.apply("Wolf",event,other_name,other)
        runtime.observe(reader,event,live_append=True)
    view=runtime.finish(reader,{"status":"observed"})
    assert view["status"]=="active"
    expected=reference.snapshot("Wolf")
    assert expected["expedition"]["prestartCandidates"],expected["expedition"]
    assert ledger.snapshot("Wolf")==expected
    with closing(sqlite3.connect(reference.path)) as a,closing(sqlite3.connect(ledger.path)) as b:
        assert list(a.iterdump())==list(b.iterdump()),"Deferred snapshots changed durable state"
    print(f"Live Fonticulua/Bacterium + prestart freeze PASSED; {len(events)+1} -> 1 snapshot; "
          f"synthetic 1500-system/25-body burst {old_elapsed*1000:.1f} -> {elapsed*1000:.1f} ms")
