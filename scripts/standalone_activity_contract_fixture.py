"""Synthetic journal events for offline comparison; emits no credentials or real activity."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from activity_preview import ActivityPreview

p=ActivityPreview()
stamp="2026-12-13T10:00:00Z"
def event(kind,**fields):
    p.observe("Synthetic Pilot",{"event":kind,"timestamp":stamp,**fields})
def dock(typ="Coriolis"):
    event("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,StationName="Test Port",
          StationType=typ,StationFaction={"Name":"Mongrels"},MarketID=42)
dock()
event("Cargo",Count=0)
event("MarketBuy",Type="gold",Count=4)
for label in ("Gold","Or"):
    event("MarketSell",Type="$Gold_Name;",Type_Localised=label,Count=2,TotalSale=200,
          AvgPricePaid=50,SellPrice=100)
event("MiningRefined",Type="gold")
event("MarketSell",Type="gold",Count=1,TotalSale=100,AvgPricePaid=50,SellPrice=100)
event("MissionAccepted",MissionID=7,Faction="Mongrels",DestinationSystem="Other")
event("FSDJump",StarSystem="Other",SystemAddress=456)
event("Docked",StationName="Other Port",StationType="Orbis",StationFaction={"Name":"Other Faction"},MarketID=43)
event("MissionCompleted",MissionID=7,Faction="Mongrels",FactionEffects=[
    {"Faction":"Mongrels","Reputation":"++","Influence":[{"SystemAddress":123,"Influence":"+++"}]},
    {"Faction":"Other Faction","Reputation":"+","Influence":[{"SystemAddress":456,"Influence":"++"}]}])
dock()
event("RedeemVoucher",Type="bounty",Amount=1000,Faction="Mongrels")
event("RedeemVoucher",Type="combatbond",Amount=3000,Factions=[{"Faction":"Mongrels","Amount":3000}])
for _ in range(2):
    event("SellExplorationData",TotalEarnings=1000,Systems=["DO NOT COPY"])
event("ColonisationContribution",MarketID=42,Contributions=[{"Name":"$Steel_Name;","Name_Localised":"Steel","Amount":50}])
event("ColonisationConstructionDepot",MarketID=42,ConstructionProgress=0.5,ConstructionComplete=False,
      ConstructionFailed=False,ResourcesRequired=[{"Name":"$Steel_Name;","Name_Localised":"Steel",
      "RequiredAmount":100,"ProvidedAmount":50,"Payment":1}])
dock("FleetCarrier")
event("RedeemVoucher",Type="bounty",Amount=1000,Faction="Mongrels")
event("MultiSellExplorationData",TotalEarnings=1000)
from activity_contract import SaleOrdinals
allocator=SaleOrdinals()
contribution=next(row["offlineContractRow"] for row in p.snapshot()["rows"] if row.get("offlineContractRow",{}).get("event")=="ColonisationContribution")
assert contribution["contributionOrdinal"]==1
assert allocator.assign(contribution)["contributionOrdinal"]==1
assert allocator.assign(contribution)["contributionOrdinal"]==2
assert allocator.assign({**contribution,"marketId":"43"})["contributionOrdinal"]==1
if __name__=="__main__":
    print(json.dumps(p.snapshot(),ensure_ascii=True))
