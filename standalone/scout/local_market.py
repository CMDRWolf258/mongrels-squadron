"""Bounded same-session market observations; not live supply or a provider."""
import json,re,time
from pathlib import Path
from inventory import stamp
from navigation_observation import address
TYPES={"coriolis","coriolisstarport","orbis","orbisstarport","ocellus","ocellusstarport",
       "outpost","asteroidbase","planetaryport","planetaryoutpost","surfaceport","surfaceoutpost",
       "settlement","surfacesettlement","dockableplanetstation","dodec","dodecstarport"}

def commodity(value):
    if not isinstance(value,str): return ""
    return re.sub(r"[^a-z0-9]","",re.sub(r"_name$","",value.strip().strip("$;").casefold()))

def lookup(value):
    if (not isinstance(value,dict) or set(value)!={"system","keys"}
            or not isinstance(value["system"],str) or not 1<=len(value["system"])<=140
            or not isinstance(value["keys"],list) or not 1<=len(value["keys"])<=40
            or any(not isinstance(k,str) or not re.fullmatch(r"[a-z0-9]{1,80}",k) for k in value["keys"])):
        raise ValueError("invalid market lookup")
    return value["system"].casefold(),set(value["keys"])

class LocalMarket:
    def __init__(self,directory):
        self.directory=Path(directory)
        self.owner=""
        self.dock=None
        self.markets={}
    def observe(self,owner,event):
        kind=event.get("event")
        if self.owner!=owner or kind in ("LoadGame","Shutdown","Fileheader"):
            self.owner=owner
            self.dock=None
            self.markets.clear()
        if not owner: return
        if kind in ("Location","FSDJump","CarrierJump","Docked","Undocked","SupercruiseEntry","StartJump"):
            self.dock=None
        when=stamp(event.get("timestamp"))
        if when is None: return
        at=when.timestamp()
        if at>time.time()+300: return
        if kind=="Docked" or kind in ("Location","CarrierJump") and event.get("Docked") is True:
            system,station=event.get("StarSystem"),event.get("StationName")
            ident,market=address(event.get("SystemAddress")),address(event.get("MarketID"))
            station_type=event.get("StationType")
            pads=event.get("LandingPads")
            if (not isinstance(system,str) or not 1<=len(system.strip())<=140 or not isinstance(station,str)
                or not 1<=len(station.strip())<=180 or not ident or not market or not isinstance(station_type,str)
                or re.sub(r"[^a-z0-9]","",station_type.casefold()) not in TYPES or not isinstance(pads,dict)):
                return
            pad=max((n for n,key in ((1,"Small"),(2,"Medium"),(3,"Large"))
                     if type(pads.get(key)) is int and pads[key]>0),default=0)
            if pad:
                self.dock={"systemName":system.strip(),"systemAddress":ident,"stationName":station.strip(),
                           "stationType":station_type,"marketId":market,"maxLandingPadSize":pad,"_at":at}
        if kind!="Market" or self.dock is None: return
        dock=self.dock
        if address(event.get("MarketID"))!=dock["marketId"] or at<dock["_at"]: return
        data=event
        if not isinstance(data.get("Items"),list):
            try:
                with (self.directory/"Market.json").open("rb") as stream: raw=stream.read(2*1024*1024+1)
                if len(raw)>2*1024*1024: return
                data=json.loads(raw)
            except (OSError,ValueError,RecursionError): return
        if (not isinstance(data,dict) or data.get("event")!="Market" or data.get("timestamp")!=event.get("timestamp")
                or address(data.get("MarketID"))!=dock["marketId"] or not isinstance(data.get("Items"),list)): return
        for row in (event,data):
            for key,expected in (("StarSystem",dock["systemName"]),("StationName",dock["stationName"])):
                if key in row and (not isinstance(row[key],str) or row[key].strip().casefold()!=expected.casefold()): return
            if "SystemAddress" in row and address(row["SystemAddress"])!=dock["systemAddress"]: return
        old=self.markets.get(dock["marketId"])
        if old and at<=old["_at"]: return
        items={}
        for row in data["Items"][:250]:
            if not isinstance(row,dict): continue
            key,stock,price=commodity(row.get("Name")),row.get("Stock"),row.get("BuyPrice")
            if re.fullmatch(r"[a-z0-9]{1,80}",key) and type(stock) is int and stock>0 and type(price) is int and price>0:
                items[key]={"commodityName":key,"stock":stock,"buyPrice":price}
        self.markets.pop(dock["marketId"],None)
        self.markets[dock["marketId"]]={**dock,"_at":at,"updatedAt":event["timestamp"],"items":items}
        while len(self.markets)>12: self.markets.pop(next(iter(self.markets)))
    def rows(self,value):
        system,keys=lookup(value)
        return [{**{k:v for k,v in market.items() if k not in ("items","_at")},**item,
                 "distance":0,"_sourcingProvider":"Local Scout observation"}
                for market in self.markets.values() if market["systemName"].casefold()==system
                for key,item in market["items"].items() if key in keys]
