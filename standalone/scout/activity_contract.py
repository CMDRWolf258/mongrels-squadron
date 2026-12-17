"""Offline production activity row shape. Never constructs or sends a batch."""
import re
from inventory import stamp
from navigation_observation import address

MAX_SAFE=2**53-1


def text(value,limit):
    return value.strip()[:limit] if isinstance(value,str) else ""


def safe_int(value,maximum=MAX_SAFE):
    return value if type(value) is int and 0<=value<=maximum else None


def safe_address(value):
    sid=address(value)
    return sid if sid is not None and int(sid)<=MAX_SAFE else None


def commodity_display(value,localized=None):
    local=" ".join(localized.split()) if isinstance(localized,str) else ""
    if local:
        return local
    raw=text(value,128)
    if raw.startswith("$") and raw.endswith(";"):
        raw=raw[1:-1]
    raw=re.sub(r"_name$","",raw,flags=re.I).replace("_"," ").strip()
    special={"drones":"Limpets","lowtemperaturediamond":"Low Temperature Diamonds",
             "voidopals":"Void Opals"}
    compact=re.sub(r"[^a-z0-9]+","",raw.casefold())
    return special.get(compact," ".join(word.capitalize() for word in raw.split()))


def build(row,event,station,*,occurrence_only=False):
    """Conservative shape compatible with the existing server normalizer.

    A successfully shaped row is still historical, not an authorization,
    verified contribution, or upload-eligible event.
    """
    kind=row["event"]
    if occurrence_only and kind!="MarketSell":
        return None
    if not occurrence_only and row["status"]!="candidate" and not (kind=="ColonisationConstructionDepot" and row["status"]=="depot_observation"):
        return None
    sid=safe_address(row.get("systemAddress"))
    system=text(row.get("system"),140)
    if not sid or not system or stamp(row.get("timestamp")) is None:
        return None
    station=station or {}
    base={"event":kind,"timestamp":row["timestamp"],"system":system,
          "systemAddress":sid,"station":text(row.get("station"),140),
          "stationType":text(station.get("type"),80),"stationFaction":text(station.get("faction"),120)}
    if kind=="MarketSell":
        n=safe_int(row.get("count"),25000)
        total,paid,price=(safe_int(event.get(k)) for k in ("TotalSale","AvgPricePaid","SellPrice"))
        commodity=commodity_display(event.get("Type"),event.get("Type_Localised"))
        raw=text(event.get("Type"),128)
        if not re.fullmatch(r"(?:\$[a-z0-9_-]+_name;|[a-z0-9_-]+)",raw,re.I):
            return None
        code=re.sub(r"[^a-z0-9]+","",re.sub(r"_name;?$","",raw,flags=re.I).casefold())
        code={"limpets":"drones","lowtemperaturediamonds":"lowtemperaturediamond"}.get(code,code)
        if occurrence_only:
            # Frontier numbers every arithmetically valid sale, including
            # illicit, zero-cost and unverified-origin occurrences.
            if not all((n,total,price,code,base["station"])) or total!=price*n:
                return None
            # A malformed non-null cost is rejected by Frontier too.
            if event.get("AvgPricePaid") is not None and (paid is None or paid*n>MAX_SAFE):
                return None
            return {**base,"commodityCode":code,"count":n,"total":total,"sellPrice":price}
        if not all((n,total,paid,price,commodity,base["station"],base["stationFaction"],base["stationType"])):
            return None
        if total!=price*n or total<=paid*n or row.get("tradeSource")!="station_market":
            return None
        return {**base,"commodity":commodity[:100],"commodityCode":code,"count":n,"sellPrice":price,"total":total,
                "avgPricePaid":paid,"tradeSource":"station_market","tradeSourceVerified":True,
                "blackMarket":False,"stolenGoods":False}
    if kind in ("SellExplorationData","MultiSellExplorationData"):
        amount=safe_int(row.get("amount"))
        return {**base,"amount":amount} if amount and all(base[k] for k in ("station","stationFaction","stationType")) else None
    if kind=="RedeemVoucher":
        amount=safe_int(row.get("amount"))
        if not amount or not all(base[k] for k in ("station","stationFaction","stationType")):
            return None
        return {**base,"voucherType":row["voucherType"],"amount":amount,
                "faction":text(event.get("Faction"),120),
                "factions":[{"Faction":text(x["faction"],120),"Amount":x["amount"]} for x in row["factions"]]}
    if kind=="MissionCompleted":
        mid=safe_int(row.get("missionId"))
        origin=row.get("origin") or {}
        osid=safe_address(origin.get("address"))
        if not mid or not osid or not origin.get("system") or not origin.get("faction"):
            return None
        known={}
        effects=[]
        raw_effects=event.get("FactionEffects",[])
        if len(raw_effects)!=len(row["effects"]):
            return None
        for raw,effect in zip(raw_effects,row["effects"]):
            entries=[]
            for item in effect["influence"]:
                eid=safe_address(item["systemAddress"])
                name=text(item.get("system"),140)
                if eid is None or not name or eid in known and known[eid]!=name:
                    return None
                known[eid]=name
                entries.append({"SystemAddress":eid,"Influence":"+"*item["ticks"]})
            effects.append({"Faction":text(effect["faction"],120),
                            "Reputation":text(raw.get("Reputation"),16),"Influence":entries})
        extra=[{"systemAddress":key,"system":value} for key,value in known.items() if key not in (sid,osid)]
        if len(extra)>8:
            return None
        return {**base,"missionId":mid,"faction":text(event.get("Faction"),120),
                "destinationSystem":text(event.get("DestinationSystem"),140),
                "missionOrigin":{"missionId":str(mid),"acceptedAt":origin.get("acceptedAt",""),
                    "originSystem":text(origin["system"],140),"originSystemAddress":osid,
                    "originStation":text(origin.get("station"),140),"sourceFaction":text(origin["faction"],120),
                    "destinationSystem":text(origin.get("destinationSystem"),140),
                    "destinationStation":text(origin.get("destinationStation"),140)},
                "knownSystems":extra,"factionEffects":effects}
    market=address(row.get("marketId"))
    if market is None:
        return None
    if kind=="ColonisationContribution":
        return {**base,"marketId":market,"contributions":[
            {"Name":text(x["Name"],120),"Name_Localised":text(x.get("Name_Localised"),120),"Amount":x["Amount"]}
            for x in event["Contributions"]]}
    if kind=="ColonisationConstructionDepot":
        resources=event.get("ResourcesRequired")
        progress=event.get("ConstructionProgress")
        if (not isinstance(resources,list) or len(resources)>96 or type(progress) not in (float,int)
                or not 0<=progress<=100 or type(event.get("ConstructionComplete")) is not bool
                or type(event.get("ConstructionFailed")) is not bool):
            return None
        rows=[]
        for item in resources:
            if not isinstance(item,dict) or not text(item.get("Name"),120):
                return None
            amounts={k:safe_int(item.get(k)) for k in ("RequiredAmount","ProvidedAmount","Payment")}
            if any(v is None for v in amounts.values()):
                return None
            rows.append({"Name":text(item["Name"],120),"Name_Localised":text(item.get("Name_Localised"),120),**amounts})
        return {**base,"marketId":market,"constructionProgress":progress,
                "constructionComplete":event["ConstructionComplete"],"constructionFailed":event["ConstructionFailed"],
                "resourcesRequired":rows}
    return None


class SaleOrdinals:
    """Keep otherwise identical sale occurrences distinct within a replay."""
    def __init__(self):
        self.time=None
        self.counts={}

    def assign(self,payload):
        event=payload["event"]
        if event not in ("MarketSell","SellExplorationData","MultiSellExplorationData","ColonisationContribution"):
            return payload
        timestamp=payload["timestamp"]
        if timestamp!=self.time:
            self.time=timestamp
            self.counts={}
        key=(event,payload["systemAddress"],payload["station"].casefold(),
             (payload.get("commodityCode") or payload.get("commodity","")).casefold(),payload.get("count"),payload.get("total"),
             payload.get("sellPrice"),payload.get("amount"))
        if event=="ColonisationContribution":
            key=(event,payload["systemAddress"],payload["station"].casefold(),payload["marketId"],
                 tuple(sorted((item["Name"].casefold(),item["Amount"]) for item in payload["contributions"])))
        if key not in self.counts and len(self.counts)>=256:
            return None
        ordinal=self.counts.get(key,0)+1
        self.counts[key]=ordinal
        if ordinal>128:
            return None
        return {**payload,("contributionOrdinal" if event=="ColonisationContribution" else "saleOrdinal"):ordinal}
