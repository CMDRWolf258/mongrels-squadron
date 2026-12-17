"""Exercise Scout's real purchase-origin tracker without importing the EDMC runtime."""
from __future__ import annotations
import ast
import json
import math
import re
from datetime import datetime
import threading
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any, Optional

path = Path(__file__).resolve().parents[1] / "downloads/mongrel-scout/load.py"
tree = ast.parse(path.read_text(encoding="utf-8"))
want = {
    "_restore_activity_trade_provenance", "_save_activity_trade_provenance",
    "_restore_activity_carrier_trade_provenance", "_save_activity_carrier_trade_provenance",
    "_trade_move_lots",
    "_trade_inventory_count", "_trade_lot_total", "_trade_reconcile_quantity",
    "_trade_add_lot", "_trade_consume_lots", "_observe_activity_trade",
    "_build_realtime_activity_payload", "_station_faction_name",
    "_cmdr_cache_key", "_commodity_key", "_commodity_display",
    "_optional_int", "_decimal_text",
    "_recover_trade_lots_from_recent_journals", "_restore_trade_origin_for_sale",
    "_next_trade_sale_ordinal", "_next_contribution_ordinal",
    "_hud_srv_active",
    "_next_exploration_sale_ordinal", "_build_payload", "_state_names", "_conflict_side",
}
functions = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in want]
missing = want - {n.name for n in functions}
assert not missing, f"Missing Scout functions: {missing}"

class Config:
    def __init__(self):
        self.values = {}
    def get_str(self, key):
        return self.values.get(key, "")
    def set(self, key, value):
        self.values[key] = value

def inventory(state):
    return "Ship", [
        {"key": re.sub(r"[^a-z0-9]+", "", str(key).casefold()), "count": count}
        for key, count in (state.get("Cargo") or {}).items()
    ]

config = Config()
scope = {
    "config": config, "Mapping": Mapping, "Any": Any, "Optional": Optional,
    "Path": Path, "monitor": SimpleNamespace(currentdir=None),
    "json": json, "math": math, "re": re, "threading": threading,
    "datetime": datetime,
    "_activity_lock": threading.RLock(), "_activity_trade_lots": {},
    "_activity_carrier_trade_lots": {},
    "_activity_trade_station": {}, "_activity_trade_commander": "",
    "_activity_trade_sale_ordinals": {},
    "_activity_trade_recent_sale": {},
    "_hud_condition": threading.Condition(),
    "_hud_srv_vehicle": {},
    "_hud_state": {"status": {"inSrv": False}},
    "_activity_exploration_sale_ordinals": {}, "_activity_contribution_ordinals": {},
    "_last_system_name": "Diaba", "_last_system_address": 12345,
    "KEY_ACTIVITY_TRADE_PROVENANCE": "test-trade-provenance",
    "KEY_ACTIVITY_CARRIER_TRADE_PROVENANCE": "test-carrier-stored-provenance",
    "_cargo_inventory_from_edmc_state": inventory,
}
exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), scope)
observe = scope["_observe_activity_trade"]
build = scope["_build_realtime_activity_payload"]
restore = scope["_restore_activity_trade_provenance"]
recover = scope["_recover_trade_lots_from_recent_journals"]
repair = scope["_restore_trade_origin_for_sale"]

def state(qty, *, station="Niijima Station", kind="Orbis"):
    return {"SystemName": "Diaba", "StationName": station, "StationType": kind,
            "StationFaction": {"Name": "Regiment of Imperial Mongrels"},
            "Cargo": {"gold": qty} if qty else {}}

def journal(event, count=None, **extra):
    out={"event":event, "timestamp":"2026-10-08T04:00:00Z",
         "Type":"$Gold_Name;", "StarSystem":"Diaba", "SystemAddress":12345}
    if count is not None: out["Count"]=count
    out.update(extra)
    return out

def track(event, cargo, cmdr="Wolf258", **extra):
    entry=journal(event, **extra)
    return observe(cmdr,entry,cargo,"Diaba",str(cargo.get("StationName") or ""))

def restart():
    scope["_activity_trade_lots"]={}
    scope["_activity_carrier_trade_lots"]={}
    scope["_activity_trade_station"]={}
    scope["_activity_trade_recent_sale"]={}
    scope["_activity_trade_commander"]=""
    restore()
    scope["_restore_activity_carrier_trade_provenance"]()

def reset():
    scope["_activity_trade_lots"]={}
    scope["_activity_carrier_trade_lots"]={}
    scope["_activity_trade_station"]={}
    scope["_activity_trade_recent_sale"]={}
    scope["_activity_trade_commander"]=""
    scope["_hud_state"]["ownerCarrier"]={"carrierId":"3700000123"}
    config.values.clear()

# Pure station-to-station trade, including an EDMC restart between buying and selling.
reset()
assert track("MarketBuy",state(200),Count=200) is None
assert config.values.get("test-trade-provenance"),"Origin lots must persist in local EDMC config"
restart()
sale=journal("MarketSell",Count=200,Type_Localised="Gold",
             TotalSale=32_000_000, SellPrice=160_000, AvgPricePaid=125_000)
result=observe("Wolf258",sale,state(0),"Diaba","Niijima Station")
assert result["verified"] is True and result["source"]=="station_market",result
payload=build(sale,state(0),"Diaba","Niijima Station",result)
assert payload is not None and payload["total"]-payload["avgPricePaid"]*payload["count"]==7_000_000,payload
assert payload["stationFaction"]=="Regiment of Imperial Mongrels"
assert "cmdr" not in payload and "cargo" not in payload
assert payload["commodityCode"]=="gold"
localized=build({**sale,"Type_Localised":"Or"},state(0),"Diaba","Niijima Station",result)
assert localized["commodityCode"]=="gold" and localized["commodity"]=="Or"
assert build({**sale,"TotalSale":33_000_000},state(0),"Diaba","Niijima Station",result) is None
ordinal=scope["_next_trade_sale_ordinal"]
assert ordinal("Wolf258",payload)==1
assert ordinal("Wolf258",localized)==2
scope["_activity_trade_sale_ordinals"].clear()

# Unknown cargo loaded before Scout observed the buy remains unknown, FIFO.
reset()
track("MarketBuy",state(200),Count=100)
partial=track("MarketSell",state(100),Count=100)
assert partial["verified"] is False,partial
assert build(sale,state(100),"Diaba","Niijima Station",partial) is None

# Mined and carrier-bought goods must never count as BGS trade.
reset()
track("MiningRefined",state(1))
mined=track("MarketSell",state(0),Count=1)
assert mined["source"]=="mined" and not mined["verified"]
reset()
track("MarketBuy",state(100,station="Pneuma",kind="FleetCarrier"),Count=100)
carrier=track("MarketSell",state(0),Count=100)
assert carrier["source"]=="carrier_market" and not carrier["verified"]

# Transferred/collected cargo invalidates prior provenance, not falsely credits it.
reset()
track("MarketBuy",state(100),Count=100)
track("CollectCargo",state(101),Count=1)
unknown=track("MarketSell",state(1),Count=100)
assert not unknown["verified"]
reset()
track("MarketBuy",state(100),Count=100)
track("CargoTransfer",state(100),Transfers=[{"Type":"$Gold_Name;","Count":10}])
transferred=track("MarketSell",state(0),Count=100)
assert not transferred["verified"]

# Personal carrier STORAGE is not a market transaction. A verified Saturn
# Ascending station purchase survives storage, a restart/days of inactivity,
# partial retrieval and a profitable sale at Eon Blue.
reset()
def hold(amount):
    return {**state(amount,station="Pneuma",kind="FleetCarrier"),"MarketID":3700000123}
track("Docked",state(0,station="Saturn Ascending",kind="Coriolis"),
      StationName="Saturn Ascending",StationType="Coriolis",MarketID=1280000123)
track("MarketBuy",state(150,station="Saturn Ascending",kind="Coriolis"),Count=150)
track("Docked",hold(150),StationName="Pneuma",StationType="FleetCarrier",MarketID=3700000123)
track("CargoTransfer",hold(30),Transfers=[{"Type":"$Gold_Name;","Count":120,"Direction":"tocarrier"}])
assert sum(lot["count"] for lot in scope["_activity_trade_lots"]["wolf258"]["gold"])==30
stored=scope["_activity_carrier_trade_lots"]["wolf258"]["3700000123"]["gold"]
assert stored==[{"source":"station_market","count":120}]
assert "test-carrier-stored-provenance" in config.values
restart()
assert scope["_activity_carrier_trade_lots"]["wolf258"]["3700000123"]["gold"]==stored
track("Docked",hold(30),StationName="Pneuma",StationType="FleetCarrier",MarketID=3700000123)
track("CargoTransfer",hold(110),Transfers=[{"Type":"$Gold_Name;","Count":80,"Direction":"toship"}])
assert scope["_activity_carrier_trade_lots"]["wolf258"]["3700000123"]["gold"]==[{"source":"station_market","count":40}]
track("Docked",state(110,station="Eon Blue Apocalypse",kind="Orbis"),
      StationName="Eon Blue Apocalypse",StationType="Orbis")
returned=track("MarketSell",state(0,station="Eon Blue Apocalypse",kind="Orbis"),Count=110)
assert returned["verified"] and returned["source"]=="station_market",returned
assert scope["_activity_trade_lots"].get("wolf258",{}).get("gold") is None
assert scope["_activity_carrier_trade_lots"]["wolf258"]["3700000123"]["gold"]==[{"source":"station_market","count":40}]
# The storage lot can be unloaded in multiple batches without duplicates.
track("Docked",hold(0),StationName="Pneuma",StationType="FleetCarrier",MarketID=3700000123)
track("CargoTransfer",hold(40),Transfers=[{"Type":"$Gold_Name;","Count":40,"Direction":"toship"}])
assert not scope["_activity_carrier_trade_lots"]["wolf258"]["3700000123"]
track("Docked",state(40,station="Eon Blue Apocalypse",kind="Orbis"),
      StationName="Eon Blue Apocalypse",StationType="Orbis")
last=track("MarketSell",state(0,station="Eon Blue Apocalypse",kind="Orbis"),Count=40)
assert last["verified"] is True

# Unknown stored stock, cargo from carrier MARKET purchases, and mismatched
# carrier identity are never treated as eligible station-market trade.
reset()
track("Docked",hold(0),StationName="Pneuma",StationType="FleetCarrier",MarketID=3700000123)
track("CargoTransfer",hold(20),Transfers=[{"Type":"$Gold_Name;","Count":20,"Direction":"toship"}])
unknown_stored=track("MarketSell",state(0),Count=20)
assert not unknown_stored["verified"]
reset()
track("Docked",state(0,station="Pneuma",kind="FleetCarrier"),StationType="FleetCarrier",MarketID=3700000123)
track("MarketBuy",hold(20),Count=20)
track("CargoTransfer",hold(0),Transfers=[{"Type":"$Gold_Name;","Count":20,"Direction":"tocarrier"}])
track("CargoTransfer",hold(20),Transfers=[{"Type":"$Gold_Name;","Count":20,"Direction":"toship"}])
market_buy=track("MarketSell",state(0),Count=20)
assert not market_buy["verified"] and market_buy["source"]=="carrier_market",market_buy
reset()
track("MarketBuy",state(20),Count=20)
track("Docked",hold(20),StationType="FleetCarrier",MarketID=3700000999)
track("CargoTransfer",hold(0),Transfers=[{"Type":"$Gold_Name;","Count":20,"Direction":"tocarrier"}])
assert not scope["_activity_carrier_trade_lots"].get("wolf258",{}).get("3700000999")
assert not scope["_activity_trade_lots"].get("wolf258",{}).get("gold")
# Never invent provenance for stock that appears on the ship without a
# tracked corresponding station buy, even with a known carrier MarketID.
reset()
track("Docked",hold(0),StationType="FleetCarrier",MarketID=3700000123)
track("CargoTransfer",hold(15),Transfers=[{"Type":"$Gold_Name;","Count":15,"Direction":"toship"}])
assert not track("MarketSell",state(0),Count=15)["verified"]

# Mixed origins remain ineligible even when the mixture visits the same
# personal hold. Only an exactly station-bought FIFO lot can qualify.
reset()
track("Docked",state(0),StationName="Niijima Station",StationType="Orbis")
track("MarketBuy",state(50),Count=50)
track("Docked",hold(50),StationName="Pneuma",StationType="FleetCarrier",MarketID=3700000123)
track("MarketBuy",hold(100),Count=50)
track("CargoTransfer",hold(0),Transfers=[{"Type":"$Gold_Name;","Count":100,"Direction":"tocarrier"}])
assert scope["_activity_carrier_trade_lots"]["wolf258"]["3700000123"]["gold"]==[
    {"source":"station_market","count":50},{"source":"carrier_market","count":50}]
restart()
track("Docked",hold(0),StationName="Pneuma",StationType="FleetCarrier",MarketID=3700000123)
track("CargoTransfer",hold(100),Transfers=[{"Type":"$Gold_Name;","Count":100,"Direction":"toship"}])
mixed=track("MarketSell",state(0),Count=100)
assert mixed["source"]=="mixed" and not mixed["verified"],mixed
# A new Commander must never inherit existing stored purchase history.
reset()
track("MarketBuy",state(20),Count=20)
track("Docked",hold(20),StationName="Pneuma",StationType="FleetCarrier",MarketID=3700000123)
track("CargoTransfer",hold(0),Transfers=[{"Type":"$Gold_Name;","Count":20,"Direction":"tocarrier"}])
foreign=track("CargoTransfer",hold(20),cmdr="Other Cmdr",
              Transfers=[{"Type":"$Gold_Name;","Count":20,"Direction":"toship"}])
assert foreign is None
assert not track("MarketSell",state(0),cmdr="Other Cmdr",Count=20)["verified"]
assert scope["_activity_carrier_trade_lots"]["wolf258"]["3700000123"]["gold"]==[
    {"source":"station_market","count":20}]
# A journal count-only Cargo event cannot overwrite correctly-traced lots
# with stale EDMC commodity totals after the transfer.
reset()
track("MarketBuy",state(20),Count=20)
track("Cargo",state(0),Count=20,Vessel="Ship")
assert scope["_activity_trade_lots"]["wolf258"]["gold"]==[
    {"source":"station_market","count":20}]

# A missing post-purchase cargo inventory must not create verified origin.
reset()
unseen={"SystemName":"Diaba","StationName":"Niijima Station","StationType":"Orbis",
        "StationFaction":{"Name":"Regiment of Imperial Mongrels"}}
track("MarketBuy",unseen,Count=100)
lost=track("MarketSell",unseen,Count=100)
assert lost["verified"] is False

# No cross-Commander attribution on a shared EDMC installation.
reset()
track("MarketBuy",state(100),Count=100,cmdr="Wolf258")
other=track("MarketSell",state(0),Count=100,cmdr="Other CMDR")
assert other["verified"] is False

# Bad purchase cost or black-market sales must never be uploaded.
reset()
track("MarketBuy",state(100),Count=100)
bad=track("MarketSell",state(0),Count=100)
for overrides in ({"AvgPricePaid":0}, {"BlackMarket":True}, {"StolenGoods":True}):
    assert build({**sale,**overrides},state(0),"Diaba","Niijima Station",bad) is None
# EDMC may supply the previous Cargo snapshot while processing a journal event.
# Both sale and purchase provenance must survive legitimate one-event lag.
reset()
track("MarketBuy", state(0), Count=100)  # pre-buy: cargo state still empty
assert scope["_activity_trade_lots"]["wolf258"]["gold"][0]["source"] == "station_market"
track("MarketBuy", state(100), Count=50)  # pre-buy: second purchase not yet reflected
stale_sale = track("MarketSell", state(150), Count=150)  # pre-sale inventory still 150
assert stale_sale["source"] == "station_market" and stale_sale["verified"] is True, stale_sale
assert build(sale, state(150), "Diaba", "Niijima Station", stale_sale) is not None

# Incorrect or unexplained cargo changes must *not* become verified sales.
reset()
track("MarketBuy", state(50), Count=50)
track("MarketBuy", state(150), Count=50)  # unmatched extra 50 t already aboard
unexpected = track("MarketSell", state(100), Count=50)
assert unexpected["verified"] is False, unexpected

# A new transfer explicitly invalidates provenance, even with stale snapshots.
reset()
track("MarketBuy", state(100), Count=100)
track("CargoTransfer", state(100), Transfers=[{"Type": "$Gold_Name;", "Count": 1}])
after_transfer = track("MarketSell", state(100), Count=100)
assert after_transfer["verified"] is False, after_transfer

# Regression: real journal batch with four Palladium sales, 300/300/300/334t.
# The final two MarketSell events are only 3 seconds apart, with no Cargo
# event between them. EDMC may still report the prior 634t snapshot during the
# final sale, even though our authoritative sale ledger contains just 334t.
# Preserve validated station-purchase origin in that narrow consecutive case.
def rapid_state(quantity, *, origin=False):
    return {
        "SystemName": "NGC 2546 Sector UZ-G d10-16",
        "StationName": "Saturn Ascending" if origin else "Eon Blue Apocalypse",
        "StationType": "Coriolis" if origin else "Orbis",
        "StationFaction": {"Name": "Regiment of Imperial Mongrels"},
        "MarketID": 4374632451 if origin else 4386105091,
        "Cargo": {"palladium": quantity} if quantity else {},
    }

rapid_purchase = {
    "event": "MarketBuy", "timestamp": "2026-10-12T05:51:43Z",
    "Type": "palladium", "Count": 1234, "MarketID": 4374632451,
}
rapid_sales = [
    {"event": "MarketSell", "timestamp": stamp, "Type": "palladium",
     "Count": quantity, "MarketID": 4386105091,
     "SellPrice": 53715, "AvgPricePaid": 47841,
     "TotalSale": quantity * 53715}
    for stamp, quantity in (
        ("2026-10-12T05:58:16Z", 300),
        ("2026-10-12T05:58:25Z", 300),
        ("2026-10-12T05:58:32Z", 300),
        ("2026-10-12T05:58:35Z", 334),
    )
]
def rapid_run(*, final_timestamp=None, authoritative_snapshot=False):
    reset()
    observe("Wolf258", rapid_purchase, rapid_state(1234, origin=True),
            "NGC 2546 Sector UZ-G d10-16", "Saturn Ascending")
    results = []
    for i, (sale, cached_qty) in enumerate(zip(rapid_sales, [934, 634, 634, 634])):
        if i == 3 and authoritative_snapshot:
            # An actual Cargo Inventory update invalidates stale-snapshot
            # leniency and reclassifies genuinely inconsistent stock.
            observe("Wolf258", {
                "event": "Cargo", "timestamp": "2026-10-12T05:58:34Z",
                "Vessel": "Ship", "Inventory": [{"Name": "palladium", "Count": 634}],
            }, rapid_state(634), "NGC 2546 Sector UZ-G d10-16", "Eon Blue Apocalypse")
        entry = {**sale, **({"timestamp":final_timestamp} if i == 3 and final_timestamp else {})}
        observed = observe("Wolf258", entry, rapid_state(cached_qty),
                           "NGC 2546 Sector UZ-G d10-16", "Eon Blue Apocalypse")
        results.append((observed, build(entry, rapid_state(cached_qty),
                                        "NGC 2546 Sector UZ-G d10-16",
                                        "Eon Blue Apocalypse", observed)))
    return results

rapid = rapid_run()
assert all(provenance["verified"] and payload for provenance, payload in rapid), rapid
assert sum(row["total"]-row["count"]*row["avgPricePaid"] for _, row in rapid) == 7_248_516
assert rapid[3][1]["count"] == 334, "The fourth legitimate sale must survive one stale EDMC snapshot"
assert rapid_run(final_timestamp="2026-10-12T05:59:03Z")[3][1] is None, (
    "Stale snapshots beyond 15 seconds must not bypass inventory reconciliation")
assert rapid_run(authoritative_snapshot=True)[3][1] is None, (
    "A real contradictory Ship Cargo inventory must still invalidate provenance")

print("Scout purchase-origin, restart, FIFO, mined/carrier/transfer, privacy and sale guards passed")

# Historical reconstruction when Scout starts AFTER the purchase. No sales are
# queued during replay; only the upcoming live sale is eligible for upload.
with TemporaryDirectory() as folder:
    scope["monitor"].currentdir = folder
    def write_history(rows, *, filename="Journal.2026-10-08T000000.01.log"):
        (Path(folder) / filename).write_text(
            "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8"
        )
    def e(kind, stamp, **kwargs):
        return {"event": kind, "timestamp": stamp, **kwargs}
    origin = [
        e("Fileheader", "2026-10-08T01:00:00Z"),
        e("LoadGame", "2026-10-08T01:00:01Z", Commander="Wolf258"),
        e("Cargo", "2026-10-08T01:00:02Z", Vessel="Ship", Count=0),
        e("Docked", "2026-10-08T01:10:00Z", StarSystem="Diaba",
          StationName="Niijima Station", StationType="Orbis", MarketID=9876),
        e("MarketBuy", "2026-10-08T01:10:10Z", Type="$Gold_Name;",
          Count=200, MarketID=9876, BuyPrice=125000, TotalCost=25000000),
        e("Undocked", "2026-10-08T01:11:00Z"),
        e("Docked", "2026-10-08T03:10:00Z", StarSystem="Diaba",
          StationName="Niijima Station", StationType="Orbis", MarketID=9876),
    ]
    current_sale = e("MarketSell", "2026-10-08T03:10:05Z",
        Type="$Gold_Name;", Count=200, MarketID=9876,
        TotalSale=32000000, SellPrice=160000, AvgPricePaid=125000)
    reset()
    write_history(origin + [current_sale])
    assert repair("Wolf258", current_sale, state(0)) is True
    lots = scope["_activity_trade_lots"]["wolf258"]["gold"]
    assert lots == [{"source": "station_market", "count": 200}]
    historical = observe("Wolf258", current_sale, state(0), "Diaba", "Niijima Station")
    assert historical["verified"] is True, historical
    live_payload = build(current_sale, state(0), "Diaba", "Niijima Station", historical)
    assert live_payload is not None and live_payload["count"] == 200
    assert live_payload["total"] - live_payload["avgPricePaid"] * live_payload["count"] == 7_000_000
    assert scope["_activity_trade_lots"]["wolf258"].get("gold") is None, "Sale must consume recovered lots"

    # The scan does NOT upload the purchase or sale and is read-only until a
    # matching live sale explicitly uses the recovered origin.
    reset()
    found = recover("Wolf258", current_sale, state(0))
    assert found == [{"source": "station_market", "count": 200}]
    assert not scope["_activity_trade_lots"].get("wolf258")
    # A replay callback will get the same sale identity, which the server's
    # existing stable-event-ID logic deduplicates. Locally don't create extra
    # purchased quantity from applying the same reconstructed history twice.
    assert repair("Wolf258", current_sale, state(0)) is True
    assert repair("Wolf258", current_sale, state(0)) is False

    # The sale's cargo count must match an exact pre OR post-sale snapshot.
    reset()
    assert recover("Wolf258", current_sale, state(100)) is None

    # No authoritative empty-hold checkpoint: never infer all cargo is purchased.
    reset()
    write_history([x for x in origin if x["event"] != "Cargo"] + [current_sale])
    assert recover("Wolf258", current_sale, state(0)) is None

    # Unknown collected cargo before a verified purchase must retain FIFO
    # priority and must not become "purchased" due to a matching amount.
    reset()
    write_history(origin[:3] + [
        e("CollectCargo", "2026-10-08T01:01:00Z", Type="$Gold_Name;", Count=200)
    ] + origin[3:] + [current_sale])
    assert recover("Wolf258", current_sale, state(200)) is None

    # Carrier, mined, mixed lots and nonstandard purchase origins remain barred.
    reset()
    on_carrier = [dict(x, StationType="FleetCarrier") if x["event"]=="Docked" else x for x in origin]
    write_history(on_carrier + [current_sale])
    assert recover("Wolf258", current_sale, state(0)) is None
    reset()
    write_history(origin[:3] + [
        e("MiningRefined", "2026-10-08T01:02:00Z", Type="$Gold_Name;", Count=1)
    ] + origin[3:] + [current_sale])
    assert recover("Wolf258", current_sale, state(1)) is None
    reset()
    write_history(origin[:3] + [
        e("CargoTransfer", "2026-10-08T01:02:00Z",
          Transfers=[{"Type":"$Gold_Name;","Count":5}])
    ] + origin[3:] + [current_sale])
    assert recover("Wolf258", current_sale, state(0)) is None

    # A second identical sale anchor is ambiguous: reconstruction refuses it.
    reset()
    write_history(origin + [current_sale, current_sale])
    assert recover("Wolf258", current_sale, state(0)) is None

    # Never recover purchases from a different CMDR's journal.
    reset()
    other = [dict(x, Commander="Other CMDR") if x["event"]=="LoadGame" else x for x in origin]
    write_history(other + [current_sale])
    assert recover("Wolf258", current_sale, state(0)) is None

    # Only an observed LIVE sale can trigger recovery, and all local purchase
    # provenance is isolated by Commander even on a shared gaming PC.
    reset()
    write_history(origin + [current_sale])
    assert repair("Other CMDR", current_sale, state(0)) is False
    assert repair("Wolf258", current_sale, state(0)) is True
    assert "other cmdr" not in scope["_activity_trade_lots"]
    scope["monitor"].currentdir = None

print("Scout historical purchase replay, same-CMDR guards, uniqueness, mixed cargo and FIFO safeguards passed")



# Distinct transactions with identical same-second Journal sale fields must
# survive the pending-batch fingerprinting through an explicit ordinal.
ordinal=scope["_next_trade_sale_ordinal"]
sale_payload={"event":"MarketSell","timestamp":"2026-10-08T03:55:00Z",
              "systemAddress":"12345","station":"Niijima Station",
              "commodity":"Gold","count":200,"total":32000000,"sellPrice":160000}
assert ordinal("Wolf258",sale_payload)==1
assert ordinal("Wolf258",sale_payload)==2
assert ordinal("Wolf258",{**sale_payload,"count":199})==1
assert ordinal("Other",sale_payload)==1

# Cartographics sales use only the current live journal transaction, never a
# scan/discovery list. The redemption station and faction determine BGS credit.
explore=journal("MultiSellExplorationData",Type=None,TotalEarnings=5_500_000,
                BaseValue=5_000_000,Bonus=500_000,Discovered=[
                    {"SystemName":"Private exploration discovery","NumBodies":23}])
payload=build(explore,state(0),"Diaba","Niijima Station")
assert payload is not None
assert payload["event"]=="MultiSellExplorationData"
assert payload["amount"]==5_500_000
assert payload["stationFaction"]=="Regiment of Imperial Mongrels"
assert "Discovered" not in payload and "BaseValue" not in payload
assert "Private exploration discovery" not in json.dumps(payload)
assert build({**explore,"event":"SellExplorationData","TotalEarnings":3_000_000},
             state(0),"Diaba","Niijima Station")["amount"]==3_000_000
assert build({**explore,"TotalEarnings":0},state(0),"Diaba","Niijima Station") is None
assert build({**explore,"TotalEarnings":-1},state(0),"Diaba","Niijima Station") is None
assert build(explore,state(0,kind="FleetCarrier"),"Diaba","Niijima Station") is None
assert build(explore,{"SystemName":"Diaba","StationName":"Niijima Station"},
             "Diaba","Niijima Station") is None
assert build({**explore,"event":"SellOrganicData"},state(0),"Diaba","Niijima Station") is None
ordinals=scope["_next_exploration_sale_ordinal"]
assert ordinals("Wolf258",payload)==1
assert ordinals("Wolf258",payload)==2
assert ordinals("Wolf258",{**payload,"amount":123})==1
assert ordinals("Other CMDR",payload)==1
print("Scout Universal Cartographics sale payload, privacy, carrier, and same-second tests passed")

# Synthetic evidence fixture: preserve unknown raw tokens and optional localized text.
security_entry = {"event": "FSDJump", "timestamp": "2026-12-10T00:00:00Z", "StarSystem": "Test", "SystemSecurity": "$synthetic_unknown;", "SystemSecurity_Localised": "Synthetic label"}
security_payload = scope["_build_payload"](security_entry, "")
assert security_payload["security"] == "$synthetic_unknown;"
assert security_payload["securityLocalized"] == "Synthetic label"
security_entry.pop("SystemSecurity_Localised")
assert scope["_build_payload"](security_entry, "")["securityLocalized"] == ""

# Local MiningSession is deliberately separate from activity provenance.
node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="MiningSession")
exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),"exec"),scope)
m=scope["MiningSession"]()
def mine(kind, stamp, **extra):
    m.observe("Wolf258",{"event":kind,"timestamp":stamp,**extra},"Diaba","123","ship",extra.get("srv",False),"Port")
start="2026-12-13T01:00:00Z"
mine("Market",start,MarketID=1,Items=[{"Name":"Platinum","SellPrice":250000,"Demand":10}])
mine("MiningRefined",start,Type="Platinum")
mine("MiningRefined",start,Type="Platinum") # Same-second events can be distinct.
mine("CollectCargo","2026-12-13T01:01:00Z",Type="Gold",Count=2,srv=True)
mine("CollectCargo","2026-12-13T01:01:00Z",Type="Gold",Count=9)
mine("CargoTransfer","2026-12-13T01:01:01Z",Type="Gold",Count=2)
now=m.stamp("2026-12-13T01:02:00Z")
cargo={"vessel":"Ship","used":5,"capacity":10,"free":5,"limpets":3,"items":[{"key":"platinum","count":2}],"updatedAt":"2026-12-13T01:01:01Z"}
v=m.snapshot(cargo,now)
assert v["refinedTons"]==2 and v["refinedPerHour"]==60
assert v["surfacePickups"][0]["count"]==2 and v["fillSeconds"] is None
assert v["hold"]["limpets"]==3 and v["holdValue"]==500000 and v["outputValue"]==500000
assert v["priceSource"]["station"]=="Port"
assert m.snapshot(cargo,now+21601)["holdValue"] is None
assert m.snapshot({**cargo,"updatedAt":start},now)["hold"] is None
assert m.snapshot({**cargo,"items":[{"key":"platinum","count":12}]},now)["holdValue"] is None
mine("Docked","2026-12-13T01:03:00Z")
assert m.snapshot(cargo,now+1000)["elapsedSeconds"]==180
assert m.snapshot(cargo,now+1000)["hold"] is None
mine("MiningRefined","2026-12-13T01:04:00Z",Type="Platinum",Count=3)
v=m.snapshot({**cargo,"updatedAt":"2026-12-13T01:04:00Z"},m.stamp("2026-12-13T01:05:00Z"))
assert v["refinedTons"]==3 and v["fillSeconds"]==100 and not v["surfacePickups"]
m.observe("Other",{"event":"Location","timestamp":start})
assert m.snapshot({},now)["status"]=="waiting"
print("Local mining session telemetry and conservative market estimates passed")

# Same-second construction deliveries are distinct for the same commander.
delivery={"timestamp":"2026-12-13T10:00:00Z","systemAddress":"123","station":"Test Port",
          "marketId":"42","contributions":[{"Name":"$Steel_Name;","Amount":50}]}
ordinal=scope["_next_contribution_ordinal"]
assert ordinal("Synthetic Pilot",delivery)==1
assert ordinal("Synthetic Pilot",delivery)==2
assert ordinal("Other Pilot",delivery)==1
assert ordinal("Synthetic Pilot",{**delivery,"marketId":"43"})==1
print("EDMC construction occurrence identities passed")

# Audit R2: excluded first occurrence still consumes the same identity ordinal.
reset()
track("MarketBuy",state(400),Count=400)
fixture=journal("MarketSell",Count=200,Type_Localised="Gold",SellPrice=160000,TotalSale=32000000,AvgPricePaid=125000)
build=scope["_build_realtime_activity_payload"]
ordinal=scope["_next_trade_sale_ordinal"]
first=build({**fixture,"BlackMarket":True},state(200),"Diaba","Niijima Station",None,occurrence_only=True)
second=build(fixture,state(0),"Diaba","Niijima Station",None,occurrence_only=True)
assert first and second and ordinal("Wolf258",first)==1 and ordinal("Wolf258",second)==2
assert build({**fixture,"TotalSale":36000000},state(0),"Diaba","Niijima Station",None,occurrence_only=True) is None
print("Legacy Scout counts excluded and eligible MarketSell occurrences on Frontier basis")
