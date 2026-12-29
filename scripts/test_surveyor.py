"""Offline journal replay and restart tests for the Surveyor local ledger.

Run: python scripts/test_surveyor.py
No EDMC installation, network, or Cloudflare account is required.
"""
from __future__ import annotations

import importlib.util
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "downloads" / "mongrel-scout" / "surveyor.py"
spec = importlib.util.spec_from_file_location("mongrel_surveyor_test", MODULE)
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
Surveyor = module.Surveyor


def fixture(event: str, timestamp: str, **kwargs):
    return {"event": event, "timestamp": timestamp, **kwargs}


with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / "exploration.sqlite3"
    ledger = Surveyor(path)
    name = "Test CMDR"
    address = 1234567890123456789  # Exercise safe string ID64 handling.
    arrival = fixture("FSDJump", "2026-10-08T10:00:00Z",
                      StarSystem="Test System", SystemAddress=address)
    assert ledger.apply(name, arrival, "Test System")["system"]["address"] == str(address)
    honk = fixture("FSSDiscoveryScan", "2026-10-08T10:01:00Z", BodyCount=3)
    assert ledger.apply(name, honk, "Test System")["system"]["bodyCount"] == 3

    star = fixture("Scan", "2026-10-08T10:02:00Z", SystemAddress=address,
                   BodyID=0, BodyName="Test System", StarType="G",
                   StellarMass=1.0, WasDiscovered=False, WasMapped=False,
                   ScanType="AutoScan")
    snap = ledger.apply(name, star)
    assert snap["discoveryStatus"] == "potential_first_arrival_star"
    assert snap["potentialFirstBodies"] == 1

    water = fixture("Scan", "2026-10-08T10:03:00Z", SystemAddress=address,
                    BodyID=2, BodyName="Test System 2", PlanetClass="Water world",
                    MassEM=0.9, TerraformState="", WasDiscovered=True,
                    WasMapped=True, ScanType="Detailed")
    snap = ledger.apply(name, water)
    before = snap["unsoldEstimate"]
    assert before > 0, snap
    target = next(b for b in snap["bodies"] if b["bodyId"] == "2")
    assert target["mappingStatus"] == "previously_mapped", target
    assert target["currentValue"] > 0 and target["mappedValue"] > target["currentValue"]
    assert target["mappingGain"] == target["mappedValue"] - target["currentValue"]
    # Identical journal replays must neither create entries nor increase projected credits.
    assert ledger.apply(name, water) is None
    assert ledger.snapshot(name)["unsoldEstimate"] == before

    mapped = fixture("SAAScanComplete", "2026-10-08T10:05:00Z",
                     SystemAddress=address, BodyID=2, BodyName="Test System 2",
                     ProbesUsed=6, EfficiencyTarget=8)
    snap = ledger.apply(name, mapped)
    target = next(b for b in snap["bodies"] if b["bodyId"] == "2")
    assert target["personallyMapped"] and target["mappingGain"] is None
    assert snap["unsoldEstimate"] > before
    mapped_total = snap["unsoldEstimate"]
    assert ledger.apply(name, mapped) is None
    assert ledger.snapshot(name)["unsoldEstimate"] == mapped_total

    # System switches cannot erase the expedition's accumulated estimates.
    second_address = 987654321098765432
    second = fixture("FSDJump", "2026-10-08T11:00:00Z",
                     StarSystem="Next System", SystemAddress=second_address)
    snap = ledger.apply(name, second)
    assert snap["system"]["name"] == "Next System"
    assert snap["unsoldEstimate"] == mapped_total
    next_star = fixture("Scan", "2026-10-08T11:01:00Z",
                        SystemAddress=second_address, BodyID=0,
                        BodyName="Next System", StarType="K",
                        StellarMass=0.7, WasDiscovered=True, ScanType="AutoScan")
    snap = ledger.apply(name, next_star)
    assert snap["discoveryStatus"] == "previously_discovered_arrival_star"
    assert snap["unsoldEstimate"] > mapped_total

    # Exact, known system sale clears its estimated unsold portion; actual sale is distinct.
    sale = fixture("SellExplorationData", "2026-10-08T12:00:00Z",
                   Systems=["Test System"], TotalEarnings=481002)
    snap = ledger.apply(name, sale)
    assert snap["confirmedSalesLifetime"] == 481002
    assert 0 < snap["unsoldEstimate"] < mapped_total
    assert snap["unsoldEstimateStatus"] == "incomplete_sale_reconciliation"
    assert ledger.apply(name, sale) is None
    assert ledger.snapshot(name)["confirmedSalesLifetime"] == 481002

    # Restart on the same SQLite store preserves all cross-system and sales totals.
    restarted = Surveyor(path)
    assert restarted.snapshot(name)["unsoldEstimate"] == snap["unsoldEstimate"]
    assert restarted.snapshot(name)["confirmedSalesLifetime"] == 481002

    # Catalog-only/NavBeaconDetail records must not accrue personal scan credits.
    beacon = fixture("Scan", "2026-10-08T12:05:00Z",
                     SystemAddress=second_address, BodyID=5,
                     BodyName="Next System 5", PlanetClass="Earthlike body",
                     MassEM=1.0, ScanType="NavBeaconDetail")
    ledger.apply(name, beacon)
    assert ledger.snapshot(name)["unsoldEstimate"] == snap["unsoldEstimate"]

    # Other commanders sharing the same PC must not inherit another person's balance.
    assert restarted.snapshot("Other CMDR")["unsoldEstimate"] is None
    assert restarted.snapshot("Other CMDR")["confirmedSalesLifetime"] == 0
print("Mongrel Surveyor journal replay tests PASSED (dedupe, mapping, sales, restart, commander isolation)")


# Prospective Cartographics receipts: compare pre-sale evidence, not estimates
# after reconciliation or fabricated baselines from historical replay.
import sys
import sqlite3
from contextlib import closing
sys.path.insert(0,str(ROOT/"standalone"/"scout"))
from expedition_journal import read_journal,project
from surveyor_migration import destination

with tempfile.TemporaryDirectory() as directory:
    target=destination(directory)
    ledger=Surveyor(target)
    def arrive_and_scan(cmdr, address, name, timestamp="2026-10-09T10:00:00Z"):
        ledger.apply(cmdr,fixture("FSDJump",timestamp,StarSystem=name,SystemAddress=address))
        ledger.apply(cmdr,fixture("Scan",timestamp,SystemAddress=address,BodyID=0,
                                  BodyName=name,StarType="G",StellarMass=1.0,WasDiscovered=False,ScanType="AutoScan"))
    def audit(cmdr):
        return project(read_journal(directory,cmdr)).get("cartoAudit")
    arrive_and_scan("Named",101,"First")
    estimate=ledger.snapshot("Named")["unsoldEstimate"]
    arrive_and_scan("Named",102,"Second")
    before=ledger.snapshot("Named")["unsoldEstimate"]
    sale=fixture("SellExplorationData","2026-10-09T11:00:00Z",Systems=["First"],
                 BaseValue=estimate//2,Bonus=estimate//3,TotalEarnings=estimate)
    ledger.apply("Named",sale)
    a=audit("Named")
    assert a["scope"]=="named" and a["estimate"]==estimate and a["base"]==estimate//2
    assert a["bonus"]==estimate//3 and a["paid"]==estimate and a["pages"]==1
    assert a["knownSystems"]==a["reportedSystems"]==1 and a["priorUnattributed"] is False
    assert project(read_journal(directory,"Named"))["status"]=="no_expeditions"
    assert ledger.snapshot("Named")["unsoldEstimate"]==before-estimate
    assert ledger.apply("Named",sale) is None and audit("Named")==a
    # MultiSell.Discovered is NOT the list of all systems sold. Freeze a single
    # portfolio estimate and accumulate every observed receipt, without clearing
    # systems or double-counting the frozen estimate.
    arrive_and_scan("Paged",201,"One")
    arrive_and_scan("Paged",202,"Two")
    start=ledger.snapshot("Paged")["unsoldEstimate"]
    dock={"marketId":"44","timestamp":"2026-10-09T10:30:00Z"}
    page1=fixture("MultiSellExplorationData","2026-10-09T11:00:00Z",
                  Discovered=["One"],BaseValue=37,Bonus=5,TotalEarnings=42)
    page2=fixture("MultiSellExplorationData","2026-10-09T11:00:01Z",
                  Discovered=[],BaseValue=73,Bonus=10,TotalEarnings=100)
    ledger.apply("Paged",page1,carto_dock=dock)
    ledger=Surveyor(target)
    ledger.apply("Paged",page2,carto_dock=dock)
    assert ledger.apply("Paged",page2,carto_dock=dock) is None
    a=audit("Paged")
    assert a["scope"]=="portfolio" and a["estimate"]==start and a["pages"]==2
    assert a["base"]==110 and a["bonus"]==15 and a["paid"]==142
    assert a["priorUnattributed"] is False and a["grouped"] is True
    assert ledger.snapshot("Paged")["unsoldEstimate"]==start
    assert ledger.snapshot("Paged")["confirmedSalesLifetime"]==142
    assert audit("Named")["scope"]=="named" and audit("Other") is None
    # Another market/dock must not extend the old group. Old unresolved sales
    # invalidate a correction claim against the new portfolio.
    later=fixture("MultiSellExplorationData","2026-10-09T13:00:00Z",BaseValue=80,TotalEarnings=90)
    ledger.apply("Paged",later,carto_dock={"marketId":"45","timestamp":"2026-10-09T12:00:00Z"})
    a=audit("Paged")
    assert a["pages"]==1 and a["base"]==80 and a["bonus"] is None and a["paid"]==90 and a["priorUnattributed"] is True
    # Unknown docking context stays individual. A partial named match keeps
    # its estimate separate from actual totals and cannot support calibration.
    ledger.apply("Paged",fixture("SellExplorationData","2026-10-09T14:00:00Z",
                                  Systems=["Two","Missing"],BaseValue=80,Bonus=0,TotalEarnings=80))
    a=audit("Paged")
    assert a["scope"]=="named_partial" and a["knownSystems"]==1 and a["reportedSystems"]==2 and not a["grouped"]
    # Historical events retain authoritative cash but never fabricate baselines.
    arrive_and_scan("Historic",301,"Old")
    ledger.apply("Historic",fixture("MultiSellExplorationData","2026-10-09T11:00:00Z",
                                    BaseValue=90,Bonus=7,TotalEarnings=97),historic=True)
    assert audit("Historic") is None and ledger.snapshot("Historic")["confirmedSalesLifetime"]==97
    ledger.apply("Historic",fixture("MultiSellExplorationData","2026-10-09T11:01:00Z",
                                    BaseValue=7,Bonus=0,TotalEarnings=7))
    assert audit("Historic")["priorUnattributed"] is True
    assert audit("Historic")["grouped"] is False
    # Incomplete amounts in any page cannot masquerade as known zeroes.
    arrive_and_scan("Missing",401,"Missing")
    ledger.apply("Missing",page1,carto_dock=dock)
    ledger.apply("Missing",fixture("MultiSellExplorationData","2026-10-09T11:00:02Z",BaseValue=1,Bonus=True),carto_dock=dock)
    a=audit("Missing")
    assert a["pages"]==2 and a["base"]==38 and a["bonus"] is None and a["paid"] is None
    # The read-only journal supports old ledger schemas without the audit table.
    with closing(sqlite3.connect(target)) as db,db:
        db.execute("DROP TABLE carto_sale_audit")
    assert audit("Named") is None and ledger.snapshot("Named")["confirmedSalesLifetime"]==estimate
    Surveyor(target)  # additive re-upgrade, not a replay.
    assert audit("Named") is None
print("Cartographics accuracy: capture before reconcile, named/unknown scope, paginated dock sessions, actual credits, deduplication, restart, missing data, historic isolation, legacy upgrade and commander isolation passed")
