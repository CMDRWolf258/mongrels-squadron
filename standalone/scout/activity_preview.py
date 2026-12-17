"""Bounded historical activity recognition, not an upload payload or queue."""
from collections import Counter
from copy import deepcopy
from inventory import stamp
from inventory_comparison import commodity_key
from navigation_observation import address, label
from trade_provenance import TradeProvenance,quantity
from activity_contract import build as build_contract,SaleOrdinals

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
        self.pending_missions={}
        self.history_status="not_attempted"
        self.trade=TradeProvenance()
        self.known_systems={}
        self.commander=None
        self.rows=[]
        self.personal_rows=[]
        self.personal_omitted=0
        self.personal_loaded=False
        self.counts=Counter()
        self.omitted=0
        self.last=None
        self.gap=False
        self.ordinal=0
        self.sale_ordinals=SaleOrdinals()
        self.source_identity=None

    def invalidate(self):
        self.system=self.station=None
        self.trade.reset()
        self.known_systems.clear()
        self.missions.clear()
        self.pending_missions.clear()
        self.history_status="journal_gap"
        self.gap=True

    def context(self):
        return {"missions":deepcopy(self.missions),"carrier":self.trade.context()}

    def restore_context(self,seed):
        # In-memory evidence from validated previous journal files only.
        self.pending_missions=deepcopy(seed["missions"])
        self.trade.restore_context(seed["carrier"])

    def record(self,kind,event,status,**fields):
        self.counts[status]+=1
        self.ordinal+=1
        row={"event":kind,"timestamp":event["timestamp"],"ordinal":self.ordinal,
             "status":status,"system":self.system["name"] if self.system else "",
             "systemAddress":self.system["address"] if self.system else None,
             "station":self.station["name"] if self.station else "",**fields}
        occurrence=None
        if kind=="MarketSell":
            identity=build_contract(row,event,self.station,occurrence_only=True)
            if identity is not None:
                occurrence=self.sale_ordinals.assign(identity)
        payload=build_contract(row,event,self.station)
        if payload is not None:
            if kind=="MarketSell":
                payload={**payload,"saleOrdinal":occurrence["saleOrdinal"]} if occurrence else None
            else:
                payload=self.sale_ordinals.assign(payload)
        row["contractStatus"]="shape_ready_historical_only" if payload is not None else "not_shaped"
        if payload is not None:
            row["offlineContractRow"]=payload
            if self.source_identity is not None:
                row["sourceIdentity"]=deepcopy(self.source_identity)
        if len(self.rows)>=MAX_ROWS:
            self.rows.pop(0)
            self.omitted+=1
        self.rows.append(row)

    def observe_personal(self,kind,event):
        # Separate from reporting rows, ordinals, provenance and payloads.
        if not self.personal_loaded or kind not in ("MiningRefined","SellOrganicData"):
            return
        value=None
        detail=""
        base=bonus=None
        if self.system and self.same_system(event):
            if kind=="MiningRefined":
                key=commodity_key(event.get("Type"))
                qty=positive(event.get("Count",1),25000)
                if key and key not in ("drones","limpet","limpets") and qty is not None:
                    value=qty
                    detail=label(event.get("Type_Localised")) or key
            elif self.station_matches(event):
                entries=event.get("BioData")
                if isinstance(entries,list) and 0<len(entries)<=300:
                    parts=[(integer(x.get("Value")),integer(x.get("Bonus"))) if isinstance(x,dict) else (None,None) for x in entries]
                    if all(a is not None and b is not None for a,b in parts):
                        base=sum(a for a,b in parts)
                        bonus=sum(b for a,b in parts)
                        value=base+bonus
                        detail=str(len(entries))+" biological sale entries"
        row={"event":kind,"timestamp":event["timestamp"],"status":"observed_local" if value is not None else "personal_unverified",
             "system":self.system["name"] if self.system else "",
             "station":self.station["name"] if self.station else "",
             "personalValue":value,"detail":detail,"base":base,"bonus":bonus}
        if len(self.personal_rows)>=MAX_ROWS:
            self.personal_rows.pop(0)
            self.personal_omitted+=1
        self.personal_rows.append(row)

    def observe(self,commander,event,source_identity=None):
        kind=event.get("event")
        if not isinstance(kind,str) or not label(commander):
            return
        if self.commander!=commander:
            self.reset()
            self.commander=commander
        self.source_identity=source_identity
        when=stamp(event.get("timestamp"))
        if when is None or self.last is not None and when<self.last:
            self.invalidate()
            return
        self.last=when
        if kind in ("LoadGame","Shutdown","Died"):
            if kind in ("LoadGame","Shutdown"):
                self.personal_loaded=kind=="LoadGame"
            self.system=self.station=None
            self.trade.reset()
            self.known_systems.clear()
            self.missions.clear()
            self.pending_missions.clear()
            return
        if kind in ("Location","FSDJump","CarrierJump"):
            name,sid=label(event.get("StarSystem")),address(event.get("SystemAddress"))
            self.system={"name":name,"address":sid} if name and sid is not None else None
            self.station=None
            if self.system:
                self.known_systems[sid]=name
                if len(self.known_systems)>128:
                    self.known_systems.pop(next(iter(self.known_systems)))
        if kind=="Undocked":
            self.station=None
        if kind=="Docked" or kind=="Location" and event.get("Docked") is True:
            name,typ,fac,market=(label(event.get("StationName")),label(event.get("StationType")),
                                  faction(event.get("StationFaction")),address(event.get("MarketID")))
            if self.system and name and typ and fac and market is not None and self.same_system(event):
                self.station={"name":name,"type":typ,"faction":fac,"market":market}
            else:
                self.station=None
        if kind=="Missions":
            active=event.get("Active")
            if isinstance(active,list) and len(active)<=MAX_MISSIONS:
                ids={positive(row.get("MissionID"),2**64-1) for row in active if isinstance(row,dict)}
                if None not in ids and len(ids)==len(active):
                    self.missions.update({mid:row for mid,row in self.pending_missions.items() if mid in ids})
                    self.missions={mid:row for mid,row in self.missions.items() if mid in ids}
            self.pending_missions.clear()
        if kind=="MissionAccepted":
            mid=positive(event.get("MissionID"),2**64-1)
            self.pending_missions.pop(mid,None)
            if mid and self.system and self.station and self.same_system(event):
                self.missions[mid]={"system":self.system["name"],"address":self.system["address"],
                    "station":self.station["name"],"faction":label(event.get("Faction")),
                    "acceptedAt":event["timestamp"],"destinationSystem":label(event.get("DestinationSystem")),
                    "destinationStation":label(event.get("DestinationStation"))}
                if len(self.missions)>MAX_MISSIONS:
                    self.missions.pop(next(iter(self.missions)))
        if kind in ("MissionAbandoned","MissionFailed"):
            mid=positive(event.get("MissionID"),2**64-1)
            self.missions.pop(mid,None)
            self.pending_missions.pop(mid,None)
        if kind=="CarrierStats":
            cid=address(event.get("CarrierID"))
            usage=event.get("SpaceUsage")
            # Only an explicit empty cargo baseline; no assumption from ownership.
            cargo=quantity(usage.get("Cargo")) if isinstance(usage,dict) else None
            self.trade.owner(cid,cargo==0,cargo)
        if kind in ("CarrierBankTransfer","CarrierTradeOrder","CarrierBuy","CarrierDecommission"):
            self.trade.invalidate_storage()
        if kind=="Cargo":
            self.trade.inventory(event)
        if kind in ("MarketBuy","MarketSell","MiningRefined","CollectCargo","EjectCargo","CargoTransfer",
                    "CargoDepot","MissionCompleted","MissionAccepted","MissionAbandoned","MissionFailed",
                    "EngineerCraft","Synthesis","Died","ShipyardSwap","ShipyardBuy","ShipyardNew",
                    "SearchAndRescue","PowerplayCollect","PowerplayDeliver","ColonisationContribution"):
            if kind=="MarketBuy":
                self.trade.buy(event,self.station_matches(event),self.is_carrier())
                if self.is_carrier():
                    self.trade.invalidate_storage()
            elif kind=="MiningRefined":
                self.trade.mutate(event,"mined")
            elif kind=="CargoTransfer":
                market=self.station["market"] if self.station_matches(event) else None
                self.trade.transfer(event,market,self.is_carrier())
            elif kind!="MarketSell":
                self.trade.invalidate_ship()
        self.observe_personal(kind,event)
        if kind not in EVENTS:
            return
        if not self.system or not self.same_system(event):
            self.record(kind,event,"system_unverified")
            if kind=="MarketSell":
                self.trade.invalidate_ship()
            return
        if kind=="MarketSell":
            self.sell(event)
            return
        if kind=="MissionCompleted":
            mid=positive(event.get("MissionID"),2**64-1)
            origin=self.missions.pop(mid,None)
            self.pending_missions.pop(mid,None)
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
                    resolved=self.known_systems.get(sid)
                    if origin and sid==origin["address"]:
                        resolved=origin["system"]
                    role="source" if origin and sid==origin["address"] and label(row["Faction"]).casefold()==origin["faction"].casefold() else "secondary"
                    entries.append({"systemAddress":sid,"system":resolved,"ticks":len(ticks),"role":role})
                normalized.append({"faction":label(row["Faction"]),"influence":entries})
            unresolved=any(item["system"] is None for effect in normalized for item in effect["influence"])
            has_ticks=any(effect["influence"] for effect in normalized)
            status="mission_origin_unverified" if not origin or not origin["faction"] else "influence_unverified" if unresolved or not has_ticks else "candidate"
            self.record(kind,event,status,missionId=mid,origin=origin,effects=normalized)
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

    def sell(self,event):
        key=commodity_key(event.get("Type"))
        n=positive(event.get("Count"),25000)
        total=positive(event.get("TotalSale"))
        paid=positive(event.get("AvgPricePaid"))
        price=positive(event.get("SellPrice"))
        source=self.trade.sale(key,n if n is not None and n<=25000 else None)
        verified=source=="station_market"
        if self.is_carrier():
            self.trade.invalidate_storage()
        profit=total-paid*n if total is not None and paid is not None and n is not None else None
        status=("cargo_origin_unverified" if not verified else "station_unverified" if not self.station_matches(event)
                else "carrier_excluded" if self.is_carrier() else "illicit_sale_excluded" if event.get("BlackMarket") or event.get("StolenGoods")
                else "invalid_activity" if price is None or profit is None or profit<=0 or total!=price*n
                else "candidate")
        self.record("MarketSell",event,status,commodity=key,count=n,profit=profit,tradeSource=source,
                    stationFaction=self.station["faction"] if self.station else "")

    def snapshot(self,unread=False):
        return {"status":"recovering" if unread else "historical_preview",
                "historicalOnly":True,"reportingEnabled":False,"coverage":"bounded_current_journal_not_upload_eligible",
                "gapObserved":self.gap,"historyStatus":self.history_status,
                "pendingMissionOrigins":len(self.pending_missions) if not unread else None,
                "counts":dict(self.counts) if not unread else {},
                "omitted":self.omitted,"tradeProvenance":self.trade.summary() if not unread else None,
                "rows":deepcopy(self.rows) if not unread else [],
                "personalRows":deepcopy(self.personal_rows) if not unread else [],
                "personalOmitted":self.personal_omitted}
