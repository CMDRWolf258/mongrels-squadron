"""Offline journal-derived website snapshot shapes; no transport or queue."""
from copy import deepcopy
import json
import math
import os
import re
from inventory import stamp
from navigation_observation import address, coordinates, label

MONGREL="Regiment of Imperial Mongrels"
ARRIVALS=("Location","FSDJump","CarrierJump")
MAX_BYTES=512*1024
MAX_ROWS=250
KINDS=("bgs","facility_visit","facility","market")


def text(value):
    return value.strip()[:256] if isinstance(value,str) else ""


def station_type(value):
    key=re.sub(r"[^a-z0-9]","",text(value).casefold())
    return "odysseysettlement" if key in ("onfootsettlement","odysseysettlement","settlement") else key


def integer(value):
    return value if type(value) is int and 0<=value<=2**53-1 else None


def number(value,lo=0,hi=1e15):
    return value if type(value) in (float,int) and lo<=value<=hi and math.isfinite(value) else None


def names(value):
    return [text(x.get("State") if isinstance(x,dict) else x) for x in value
            if text(x.get("State") if isinstance(x,dict) else x)] if isinstance(value,list) and len(value)<=32 else []


def side(row):
    if not isinstance(row,dict) or not text(row.get("Name")):
        return None
    days=integer(row.get("WonDays",0))
    return {"name":text(row["Name"]),"stake":text(row.get("Stake")),"wonDays":days} if days is not None else None


def bgs(entry):
    name=text(entry.get("StarSystem"))
    sid=address(entry.get("SystemAddress"))
    pos=coordinates(entry.get("StarPos"))
    factions=entry.get("Factions")
    if (not name or not sid or int(sid)>2**53-1 or pos is None or not isinstance(factions,list)
            or not 1<=len(factions)<=64 or not all(isinstance(x,dict) for x in factions)
            or not any(text(x.get("Name")).casefold()==MONGREL.casefold() for x in factions)):
        return None
    rows=[]
    for row in factions:
        influence=number(row.get("Influence"),0,1)
        if not text(row.get("Name")) or influence is None:
            return None
        rows.append({"name":text(row["Name"]),"influence":influence,"state":text(row.get("FactionState")) or "None",
            "activeStates":names(row.get("ActiveStates")),"pendingStates":names(row.get("PendingStates")),
            "recoveringStates":names(row.get("RecoveringStates")),"happiness":text(row.get("Happiness")),
            "government":text(row.get("Government"))})
    conflicts=entry.get("Conflicts",[])
    if not isinstance(conflicts,list) or len(conflicts)>32:
        return None
    clean=[]
    for row in conflicts:
        if not isinstance(row,dict):
            return None
        one,two=side(row.get("Faction1")),side(row.get("Faction2"))
        if one is None or two is None:
            return None
        clean.append({"type":text(row.get("WarType")),"status":text(row.get("Status")),"faction1":one,"faction2":two})
    faction=entry.get("SystemFaction") or {}
    if not isinstance(faction,dict):
        return None
    population=integer(entry.get("Population"))
    if population is None:
        return None
    return {"version":1,"event":entry["event"],"timestamp":entry["timestamp"],"system":name,
        "systemAddress":int(sid),"starPos":pos,"systemFaction":{"name":text(faction.get("Name")),"state":text(faction.get("FactionState"))},
        "security":text(entry.get("SystemSecurity")),"securityLocalized":text(entry.get("SystemSecurity_Localised")),
        "government":text(entry.get("SystemGovernment")),"governmentLocalized":text(entry.get("SystemGovernment_Localised")),
        "population":population,"factions":rows,"conflicts":clean}


class SnapshotPreview:
    def __init__(self):
        self.reset()

    def reset(self):
        self.commander=None
        self.system=None
        self.dock=None
        self.market_ref=None
        self.market_status={"state":"waiting"}
        self.latest={}
        self.sources={}
        self.source_identity=None
        self.counts={}
        self.last=None

    def invalidate(self):
        self.system=self.dock=self.market_ref=None
        self.market_status={"state":"scope_unverified"}
        self.latest.clear()
        self.sources.clear()

    def retain(self,kind,payload):
        if payload is not None and len(json.dumps(payload,ensure_ascii=True).encode("ascii"))<=MAX_BYTES:
            self.latest[kind]=payload
            if self.source_identity is None:
                self.sources.pop(kind,None)
            else:
                self.sources[kind]=deepcopy(self.source_identity)
            self.counts[kind]=self.counts.get(kind,0)+1

    def matches(self,entry):
        return bool(self.system and ("SystemAddress" not in entry or address(entry["SystemAddress"])==self.system["address"])
            and ("StarSystem" not in entry or text(entry["StarSystem"]).casefold()==self.system["name"].casefold()))

    def observe(self,commander,entry,source_identity=None):
        if not label(commander):
            return
        if self.commander!=commander:
            self.reset()
            self.commander=commander
        self.source_identity=source_identity
        kind=entry.get("event")
        when=stamp(entry.get("timestamp"))
        if when is None or self.last is not None and when<self.last:
            self.invalidate()
            return
        self.last=when
        if kind in ("LoadGame","Shutdown","Died"):
            self.invalidate()
            return
        if kind in ARRIVALS:
            name,sid=text(entry.get("StarSystem")),address(entry.get("SystemAddress"))
            self.system={"name":name,"address":sid,"pos":coordinates(entry.get("StarPos"))} if name and sid else None
            self.dock=self.market_ref=None
            self.retain("bgs",bgs(entry))
        if kind in ("Undocked","SupercruiseEntry","Docked"):
            if self.market_ref is not None:
                self.market_status={**self.market_status,"state":"sidecar_not_captured"}
            self.dock=self.market_ref=None
        # Docked itself carries authoritative system identity. If a reader
        # lost older arrival context, recover it here, but never overwrite
        # conflicting known scope or invent coordinates.
        if kind=="Docked" and self.system is None:
            name,sid=text(entry.get("StarSystem")),address(entry.get("SystemAddress"))
            if name and sid:
                self.system={"name":name,"address":sid,"pos":coordinates(entry.get("StarPos"))}
        if not self.matches(entry):
            if kind=="Market":
                self.market_status={"state":"scope_unverified","station":text(entry.get("StationName")),"observedAt":entry["timestamp"]}
            return
        if kind=="Docked" or kind in ("Location","CarrierJump") and entry.get("Docked") is True:
            name,market,typ=text(entry.get("StationName")),address(entry.get("MarketID")),text(entry.get("StationType"))
            if name and market and typ:
                self.dock={"name":name,"market":market,"type":typ}
                pads=entry.get("LandingPads")
                if isinstance(pads,dict):
                    pad=max((n for n,k in ((1,"Small"),(2,"Medium"),(3,"Large"))
                        if type(pads.get(k)) is int and pads[k]>0),default=0)
                    if pad: self.dock["maxLandingPadSize"]=pad
                faction=entry.get("StationFaction")
                if isinstance(faction,dict) and text(faction.get("Name")):
                    self.dock["stationControllingFaction"]=text(faction["Name"])
                distance=number(entry.get("DistFromStarLS"))
                if distance is not None:
                    self.dock["distanceToArrivalLs"]=distance
        if kind in ("Docked","DockingRequested"):
            name,market,typ=text(entry.get("StationName")),address(entry.get("MarketID")),text(entry.get("StationType"))
            if name and market and typ:
                # Keep the same pad and system evidence available when the pilot
                # never opens the market. Never carry it across a docking request.
                location={}
                if kind=="Docked" and self.dock:
                    if self.system["pos"] is not None:
                        location["starPos"]=self.system["pos"]
                    if "maxLandingPadSize" in self.dock:
                        location["maxLandingPadSize"]=self.dock["maxLandingPadSize"]
                self.retain("facility_visit",{"version":1,"kind":"facility_visit","event":kind,**location,
                    "timestamp":entry["timestamp"],"system":self.system["name"],"systemName":self.system["name"],
                    "systemAddress":self.system["address"],"stationName":name,"stationType":typ,"marketId":market,
                    "distanceToArrivalLs":number(entry.get("DistFromStarLS")),
                    "currentBody":{},"journalBody":{"name":text(entry.get("BodyName") or entry.get("Body")),
                        "bodyId":integer(entry.get("BodyID")),"bodyType":text(entry.get("BodyType"))},
                    "dashboard":{},"context":{}})
        if kind=="ApproachSettlement":
            name=text(entry.get("Name_Localised") or entry.get("Name"))
            market=address(entry.get("MarketID"))
            body=integer(entry.get("BodyID"))
            lat,lon=number(entry.get("Latitude"),-90,90),number(entry.get("Longitude"),-180,180)
            if name and market and body is not None and lat is not None and lon is not None:
                self.retain("facility",{"version":1,"kind":"facility","event":kind,"timestamp":entry["timestamp"],
                    "system":self.system["name"],"systemName":self.system["name"],"systemAddress":self.system["address"],
                    "facilityName":name,"marketId":market,"bodyId":body,"bodyName":text(entry.get("BodyName")),
                    "latitude":lat,"longitude":lon})
        if kind=="Market":
            self.market_ref=None
            self.market_status={"state":"dock_unverified","station":text(entry.get("StationName")),"observedAt":entry["timestamp"]}
            if (self.dock and address(entry.get("MarketID"))==self.dock["market"]
                    and ("StationName" not in entry or text(entry.get("StationName")).casefold()==self.dock["name"].casefold())
                    and ("StationType" not in entry or station_type(entry.get("StationType"))==station_type(self.dock["type"]))):
                self.market_ref={"timestamp":entry["timestamp"],"system":deepcopy(self.system),"dock":deepcopy(self.dock),"source":deepcopy(self.source_identity)}
                self.market_status={"state":"waiting_sidecar","station":self.dock["name"],"observedAt":entry["timestamp"]}
                if "Items" in entry:
                    self.resolve_market(entry)

    def resolve_market(self,entry):
        ref=self.market_ref
        if not ref or entry.get("event")!="Market" or stamp(entry.get("timestamp"))!=stamp(ref["timestamp"]):
            return
        dock,system=ref["dock"],ref["system"]
        if (address(entry.get("MarketID"))!=dock["market"]
                or any(key in entry and text(entry.get(key)).casefold()!=expected.casefold()
                       for key,expected in (("StationName",dock["name"]),("StarSystem",system["name"])))
                or "StationType" in entry and station_type(entry.get("StationType"))!=station_type(dock["type"])
                or "SystemAddress" in entry and address(entry["SystemAddress"])!=system["address"]):
            return
        items=entry.get("Items")
        if not isinstance(items,list) or not 1<=len(items)<=MAX_ROWS:
            self.market_status={**self.market_status,"state":"invalid_commodity_list"}
            return
        rows=[]
        for item in items:
            if not isinstance(item,dict) or not text(item.get("Name") or item.get("Name_Localised")):
                self.market_status={**self.market_status,"state":"invalid_commodity_row"}
                return
            values={dest:integer(item.get(src)) for dest,src in (
                ("meanPrice","MeanPrice"),("buyPrice","BuyPrice"),("sellPrice","SellPrice"),("supply","Stock"),("demand","Demand"))}
            if any(v is None for v in values.values()):
                self.market_status={**self.market_status,"state":"invalid_commodity_row"}
                return
            rows.append({"name":text(item.get("Name") or item.get("Name_Localised")),"nameLocalised":text(item.get("Name_Localised")),
                         "category":text(item.get("Category")),"categoryLocalised":text(item.get("Category_Localised")),**values})
        self.source_identity=ref["source"]
        self.retain("market",{"version":1,"kind":"market","event":"Market","timestamp":ref["timestamp"],
            "system":system["name"],"systemName":system["name"],"systemAddress":int(system["address"]),
            "starPos":system["pos"],"station":dock["name"],"stationName":dock["name"],"stationType":dock["type"],
            "marketId":int(dock["market"]),"carrierDockingAccess":text(entry.get("CarrierDockingAccess")),"commodities":rows,
            **{key:dock[key] for key in ("maxLandingPadSize","stationControllingFaction","distanceToArrivalLs") if key in dock}})
        self.market_status={"state":"captured","station":dock["name"],"observedAt":ref["timestamp"],"commodityCount":len(rows)}
        self.market_ref=None

    def resolve(self,directory):
        if self.market_ref is None:
            return
        try:
            with (directory/"Market.json").open("rb") as stream:
                before=os.fstat(stream.fileno())
                raw=stream.read(MAX_BYTES+1)
                after=os.fstat(stream.fileno())
            if len(raw)>MAX_BYTES or len(raw)!=after.st_size or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
                return
            data=json.loads(raw)
            if isinstance(data,dict):
                self.resolve_market(data)
        except (OSError,ValueError,UnicodeError,RecursionError):
            return

    def snapshot(self,unread):
        return {"historicalOnly":True,"reportingEnabled":False,"status":"recovering" if unread else "historical_preview",
                "latest":{} if unread else deepcopy(self.latest),"sources":{} if unread else deepcopy(self.sources),"counts":dict(self.counts),
                "marketStatus":{"state":"reader_catching_up"} if unread else deepcopy(self.market_status)}
