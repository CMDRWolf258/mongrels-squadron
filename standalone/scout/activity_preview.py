"""Bounded historical activity recognition, not an upload payload or queue."""
from collections import Counter
from copy import deepcopy
from inventory import stamp
from inventory_comparison import commodity_key
from navigation_observation import address, label

EVENTS={"MissionCompleted","RedeemVoucher","MarketSell","SellExplorationData",
        "MultiSellExplorationData","ColonisationContribution","ColonisationConstructionDepot"}
MAX_ROWS=300
MAX_MISSIONS=160


def integer(value,maximum=10**13):
    return value if type(value) is int and 0<=value<=maximum else None


def positive(value,maximum=10**13):
    n=integer(value,maximum)
    return n if n else None


def faction(value):
    return label(value.get("Name") if isinstance(value,dict) else value)


class ActivityPreview:
    def __init__(self):
        self.reset()

    def reset(self):
        self.system=None
        self.station=None
        self.missions={}
        self.cargo=None
        self.rows=[]
        self.counts=Counter()
        self.omitted=0
        self.last=None
        self.gap=False
        self.ordinal=0

    def invalidate(self):
        self.system=self.station=self.cargo=None
        self.missions.clear()
        self.gap=True

    def record(self,kind,event,status,**fields):
        self.counts[status]+=1
        self.ordinal+=1
        row={"event":kind,"timestamp":event["timestamp"],"ordinal":self.ordinal,
             "status":status,"system":self.system["name"] if self.system else "",
             "systemAddress":self.system["address"] if self.system else None,
             "station":self.station["name"] if self.station else "",**fields}
        if len(self.rows)>=MAX_ROWS:
            self.rows.pop(0)
            self.omitted+=1
        self.rows.append(row)

    def observe(self,commander,event):
        kind=event.get("event")
        if not isinstance(kind,str) or not label(commander):
            return
        when=stamp(event.get("timestamp"))
        if when is None or self.last is not None and when<self.last:
            self.invalidate()
            return
        self.last=when
        if kind in ("LoadGame","Shutdown","Died"):
            self.system=self.station=self.cargo=None
            self.missions.clear()
            return
        if kind in ("Location","FSDJump","CarrierJump"):
            name,sid=label(event.get("StarSystem")),address(event.get("SystemAddress"))
            self.system={"name":name,"address":sid} if name and sid is not None else None
            self.station=None
        if kind=="Undocked":
            self.station=None
        if kind=="Docked" or kind=="Location" and event.get("Docked") is True:
            name,typ,fac,market=(label(event.get("StationName")),label(event.get("StationType")),
                                  faction(event.get("StationFaction")),address(event.get("MarketID")))
            if self.system and name and typ and fac and market is not None and self.same_system(event):
                self.station={"name":name,"type":typ,"faction":fac,"market":market}
            else:
                self.station=None
        if kind=="MissionAccepted":
            mid=positive(event.get("MissionID"),2**64-1)
            if mid and self.system and self.station and self.same_system(event):
                self.missions[mid]={"system":self.system["name"],"address":self.system["address"],
                    "station":self.station["name"],"faction":label(event.get("Faction"))}
                if len(self.missions)>MAX_MISSIONS:
                    self.missions.pop(next(iter(self.missions)))
        if kind in ("MissionAbandoned","MissionFailed"):
            self.missions.pop(positive(event.get("MissionID"),2**64-1),None)
        if kind=="Cargo":
            self.observe_cargo(event)
        if kind in ("MarketBuy","MarketSell","MiningRefined","CollectCargo","EjectCargo","CargoTransfer",
                    "CargoDepot","MissionCompleted","MissionAccepted","MissionAbandoned","MissionFailed",
                    "EngineerCraft","Synthesis","Died","ShipyardSwap","ShipyardBuy","ShipyardNew",
                    "SearchAndRescue","PowerplayCollect","PowerplayDeliver","ColonisationContribution"):
            if kind=="MarketBuy":
                self.buy(event)
            elif kind!="MarketSell":
                # Conservative until carrier/mission/SRV provenance parity:
                # any other mutation invalidates the all-purchased hold.
                self.cargo=None
        if kind not in EVENTS:
            return
        if not self.system or not self.same_system(event):
            self.record(kind,event,"system_unverified")
            if kind=="MarketSell":
                self.cargo=None
            return
        if kind=="MarketSell":
            self.sell(event)
            return
        if kind=="MissionCompleted":
            mid=positive(event.get("MissionID"),2**64-1)
            origin=self.missions.pop(mid,None)
            effects=event.get("FactionEffects")
            if not mid or not isinstance(effects,list) or not 1<=len(effects)<=16:
                self.record(kind,event,"invalid_activity")
                return
            normalized=[]
            for row in effects:
                if not isinstance(row,dict) or not label(row.get("Faction")):
                    self.record(kind,event,"invalid_activity")
                    return
                inf=row.get("Influence")
                if not isinstance(inf,list) or len(inf)>16:
                    self.record(kind,event,"invalid_activity")
                    return
                entries=[]
                for item in inf:
                    if not isinstance(item,dict):
                        self.record(kind,event,"invalid_activity")
                        return
                    sid=address(item.get("SystemAddress"))
                    ticks=item.get("Influence")
                    if sid is None or not isinstance(ticks,str) or not 1<=len(ticks)<=16 or set(ticks)!={"+"}:
                        self.record(kind,event,"influence_unverified")
                        return
                    entries.append({"systemAddress":sid,"ticks":len(ticks)})
                normalized.append({"faction":label(row["Faction"]),"influence":entries})
            self.record(kind,event,"candidate" if origin else "mission_origin_unverified",
                        origin=origin,effects=normalized)
            return
        if kind=="RedeemVoucher":
            typ=event.get("Type")
            if not isinstance(typ,str) or typ.casefold() not in ("bounty","combatbond"):
                self.record(kind,event,"unsupported_voucher")
                return
            total=positive(event.get("Amount"))
            rows=event.get("Factions",[])
            if total is None or not isinstance(rows,list) or len(rows)>20:
                self.record(kind,event,"invalid_activity")
                return
            factions=[]
            for row in rows:
                if not isinstance(row,dict) or not label(row.get("Faction")) or positive(row.get("Amount")) is None:
                    self.record(kind,event,"invalid_activity")
                    return
                factions.append({"faction":label(row["Faction"]),"amount":row["Amount"]})
            if not factions and label(event.get("Faction")):
                factions=[{"faction":label(event["Faction"]),"amount":total}]
            if not factions or sum(row["amount"] for row in factions)!=total:
                self.record(kind,event,"faction_amount_unverified")
                return
            self.record(kind,event,"candidate" if self.station_matches(event) else "station_unverified",
                        voucherType=typ.casefold(),amount=total,factions=factions)
            return
        if kind in ("SellExplorationData","MultiSellExplorationData"):
            amount=positive(event.get("TotalEarnings"))
            status=("invalid_activity" if amount is None else "station_unverified" if not self.station_matches(event)
                    else "carrier_excluded" if self.is_carrier() else "candidate")
            self.record(kind,event,status,amount=amount,
                        stationFaction=self.station["faction"] if self.station else "")
            return
        market=address(event.get("MarketID"))
        if market is None:
            self.record(kind,event,"market_unverified")
            return
        if kind=="ColonisationContribution":
            rows=event.get("Contributions")
            if not isinstance(rows,list) or not 1<=len(rows)<=64:
                self.record(kind,event,"invalid_activity")
                return
            if any(not isinstance(row,dict) or not label(row.get("Name")) or positive(row.get("Amount"),25000) is None for row in rows):
                self.record(kind,event,"invalid_activity")
                return
            self.record(kind,event,"candidate",marketId=market,
                        contributions=[{"commodity":label(x["Name"]),"amount":x["Amount"]} for x in rows])
        else:
            # Depot is an observation, not a delivery or a payout.
            self.record(kind,event,"depot_observation",marketId=market)

    def same_system(self,event):
        if self.system is None:
            return False
        if "SystemAddress" in event and address(event["SystemAddress"])!=self.system["address"]:
            return False
        if "StarSystem" in event and label(event["StarSystem"]).casefold()!=self.system["name"].casefold():
            return False
        return True

    def station_matches(self,event):
        return bool(self.station and self.same_system(event)
            and ("MarketID" not in event or address(event["MarketID"])==self.station["market"])
            and ("StationName" not in event or label(event["StationName"]).casefold()==self.station["name"].casefold()))

    def is_carrier(self):
        return bool(self.station and (self.station["type"].casefold()=="fleetcarrier"
                                     or self.station["faction"].casefold()=="fleetcarrier"))

    def observe_cargo(self,event):
        if event.get("Vessel","Ship").casefold()!="ship":
            self.cargo=None
            return
        total=integer(event.get("Count"),25000)
        if total==0:
            self.cargo={}
            return
        rows=event.get("Inventory")
        if not isinstance(rows,list):
            # Count-only cannot establish identity, but can detect a mismatch.
            if self.cargo is not None and total!=sum(self.cargo.values()):
                self.cargo=None
            return
        actual={}
        if len(rows)>128:
            self.cargo=None
            return
        for row in rows:
            if not isinstance(row,dict):
                self.cargo=None
                return
            key=commodity_key(row.get("Name"))
            n=integer(row.get("Count"),25000)
            if key is None or n is None or row.get("Stolen",0)!=0:
                self.cargo=None
                return
            if n:
                actual[key]=actual.get(key,0)+n
        if total!=sum(actual.values()) or self.cargo!=actual:
            self.cargo=None

    def buy(self,event):
        if self.cargo is None:
            return
        key=commodity_key(event.get("Type"))
        n=positive(event.get("Count"),25000)
        if (key is None or n is None or not self.station_matches(event) or self.is_carrier()
                or event.get("BlackMarket") or event.get("StolenGoods")
                or sum(self.cargo.values())+n>25000 or len(self.cargo)>=128):
            self.cargo=None
            return
        self.cargo[key]=self.cargo.get(key,0)+n

    def sell(self,event):
        key=commodity_key(event.get("Type"))
        n=positive(event.get("Count"),25000)
        total=positive(event.get("TotalSale"))
        paid=positive(event.get("AvgPricePaid"))
        price=positive(event.get("SellPrice"))
        verified=self.cargo is not None and key is not None and n is not None and self.cargo.get(key,0)>=n
        if verified:
            self.cargo[key]-=n
            if not self.cargo[key]:
                del self.cargo[key]
        else:
            self.cargo=None
        profit=total-paid*n if total is not None and paid is not None and n is not None else None
        status=("cargo_origin_unverified" if not verified else "station_unverified" if not self.station_matches(event)
                else "carrier_excluded" if self.is_carrier() else "illicit_sale_excluded" if event.get("BlackMarket") or event.get("StolenGoods")
                else "invalid_activity" if price is None or profit is None or profit<=0 or total!=price*n
                else "candidate")
        self.record("MarketSell",event,status,commodity=key,count=n,profit=profit,
                    stationFaction=self.station["faction"] if self.station else "")

    def snapshot(self,unread=False):
        return {"status":"recovering" if unread else "historical_preview",
                "historicalOnly":True,"reportingEnabled":False,"coverage":"bounded_current_journal_not_upload_eligible",
                "gapObserved":self.gap,"counts":dict(self.counts) if not unread else {},
                "omitted":self.omitted,"rows":deepcopy(self.rows) if not unread else []}
