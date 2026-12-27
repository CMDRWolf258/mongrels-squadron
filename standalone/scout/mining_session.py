"""Local mining statistics using the established Scout session model.

The standalone reader only supplies live journal occurrences; historical
replay never becomes a mining session. No market requests or shared writes.
"""
from datetime import datetime, timezone
from uuid import uuid4
from collections.abc import Mapping
from typing import Any
import re
from inventory_comparison import commodity_key as _commodity_key

def _cmdr_cache_key(value):
    return value.strip().casefold() if isinstance(value,str) else ""

def _commodity_display(value: Any, localized: Any = None) -> str:
    local = " ".join(str(localized or "").split())
    if local:
        return local
    text = str(value or "").strip()
    if text.startswith("$") and text.endswith(";"):
        text = text[1:-1]
    text = re.sub(r"_name$", "", text, flags=re.IGNORECASE)
    text = text.replace("_", " ").strip()
    special = {
        "drones": "Limpets",
        "lowtemperaturediamond": "Low Temperature Diamonds",
        "voidopals": "Void Opals",
        "alexandrite": "Alexandrite",
        "grandidierite": "Grandidierite",
        "rhodplumsite": "Rhodplumsite",
        "serendibite": "Serendibite",
        "bertrandite": "Bertrandite",
        "indite": "Indite",
        "gallite": "Gallite",
        "osmium": "Osmium",
        "platinum": "Platinum",
        "palladium": "Palladium",
        "gold": "Gold",
        "silver": "Silver",
        "tritium": "Tritium",
        "painite": "Painite",
    }
    compact = re.sub(r"[^a-z0-9]+", "", text.casefold())
    if compact in special:
        return special[compact]
    return " ".join(word.capitalize() for word in text.split()) or "Unknown Cargo"


class MiningSession:
    """Bounded, process-local journal observations; no reward or inventory mutations."""
    def __init__(self, on_archive=None):
        self.on_archive=on_archive
        self.commander = ""
        self.session = None
        self.quote = None

    @staticmethod
    def stamp(value):
        try:
            t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return t.timestamp() if t.tzinfo is not None else None
        except (ValueError, TypeError, OverflowError, OSError):
            return None

    @staticmethod
    def count(value):
        return value if type(value) is int and 0 < value <= 25000 else None

    def observe(self, cmdr, entry, system="", address="", ship="", in_srv=False, station="", srv_type=None, source_id=None):
        owner = _cmdr_cache_key(cmdr)
        if owner != self.commander:
            self.retire("Commander changed")
            self.commander, self.session, self.quote = owner, None, None
        kind = entry.get("event")
        at = self.stamp(entry.get("timestamp"))
        if at is None:
            return
        if kind == "Market" and isinstance(entry.get("Items"), list):
            market = str(entry.get("StationName") or station or "")[:140]
            if market and system and entry.get("MarketID") is not None and (not self.quote or at >= self.quote["at"]):
                prices = {}
                for row in entry["Items"][:250]:
                    if not isinstance(row, Mapping):
                        continue
                    key = _commodity_key(row.get("Name"))
                    price, demand = row.get("SellPrice"), row.get("Demand")
                    if key and type(price) is int and 0 < price <= 10**9 and type(demand) is int and demand > 0:
                        prices[key] = (price, demand)
                self.quote = {"at":at,"timestamp":entry["timestamp"],"system":str(system)[:140],"station":market,"prices":prices}
        s = self.session
        if s and at < s["last"]:
            return
        if s and s["active"]:
            changed_system = bool(address and s["address"] and str(address) != s["address"])
            changed_ship = bool(ship and s["ship"] and str(ship) != s["ship"])
            if changed_system or changed_ship or kind in {"Docked","FSDJump","CarrierJump","SupercruiseEntry","LoadGame","Shutdown","Died","ShipyardSwap","ShipyardNew","ShipyardBuy"}:
                s["active"] = False
                s["ended"] = at
                s["reason"] = "Scope changed" if changed_system or changed_ship else str(kind)
                s["frozenArchive"]=self.archive()
        if s and kind in {"CargoTransfer","DockSRV","LaunchSRV","Embark","Disembark","Market","MarketBuy","MarketSell"}:
            s["previousRefinery"]=None
        # MiningRefined represents production in the ship or an SRV refinery.
        # Transfers and raw material collection are never refinery output.
        refined = kind == "MiningRefined"
        pickup = kind == "CollectCargo" and in_srv
        if not (refined or pickup) or not owner or not system or not address or not ship:
            return
        raw = entry.get("Type")
        key = _commodity_key(raw)
        qty = self.count(entry.get("Count", 1))
        if not key or key in {"drones","limpet","limpets"} or qty is None:
            return
        if not self.session or not self.session["active"]:
            self.retire()
            self.session = {"id":source_id or uuid4().hex,"productionSeconds":0.0,"previousRefinery":None,"rhinoRefinedTons":0,"active":True,"start":at,"last":at,"startedAt":entry["timestamp"],"lastAt":entry["timestamp"],"ended":None,"reason":"","system":str(system)[:140],"address":str(address or ""),"ship":str(ship or ""),"refined":{},"surface":{},"shipRefinedTons":0,"surfaceRefinedTons":0}
        s = self.session
        group = s["refined"] if refined else s["surface"]
        if key not in group and len(group) >= 128:
            return
        item = group.setdefault(key, {"key":key,"name":_commodity_display(raw,entry.get("Type_Localised"))[:100],"count":0})
        # Identical timestamp/type/count can be distinct legitimate journal events.
        if item["count"]+qty>2**31-1:
            s["active"]=False
            s["ended"]=at
            s["reason"]="Observation limit reached"
            s["frozenArchive"]=self.archive()
            return
        item["count"] += qty
        if refined:
            s["surfaceRefinedTons" if in_srv else "shipRefinedTons"] += qty
            if in_srv and srv_type=="mev_rhino": s["rhinoRefinedTons"]+=qty
            previous=s["previousRefinery"]
            if previous is not None and previous[1]==in_srv and 0<=at-previous[0]<=120:
                s["productionSeconds"]+=at-previous[0]
            s["previousRefinery"]=(at,in_srv)
        s["last"], s["lastAt"] = at, entry["timestamp"]

    def adopt_mothership(self,srv_id,ship_id):
        """Bridge an explicitly matched Rhino dock into its actual mothership."""
        s=self.session
        if s and s["active"] and s["ship"]==str(srv_id):
            s["ship"]=str(ship_id)
            s["previousRefinery"]=None

    def archive(self, interrupted=None):
        s=self.session
        if not s:return None
        if s.get("frozenArchive") is not None:return s["frozenArchive"]
        endpoint=s["last"] if s["active"] else s["ended"]
        view=self.snapshot(None,endpoint)
        return {"id":s["id"],"status":"interrupted" if interrupted and s["active"] else view["status"],
                "startedAt":s["startedAt"],"lastAt":s["lastAt"],
                "endedAt":datetime.fromtimestamp(endpoint,timezone.utc).isoformat() if interrupted or not s["active"] else None,
                "endReason":interrupted if interrupted and s["active"] else s["reason"],"system":s["system"],
                "refined":view["refined"],"surfacePickups":view["surfacePickups"],"refinedTons":view["refinedTons"],
                "shipRefinedTons":s["shipRefinedTons"],"surfaceRefinedTons":s["surfaceRefinedTons"],
                "rhinoRefinedTons":s["rhinoRefinedTons"],"productionSeconds":int(s["productionSeconds"]),
                "outputValue":view["outputValue"],"priceSource":view["priceSource"]}

    def retire(self, interrupted=None):
        if self.on_archive is not None and self.session is not None:
            self.on_archive(self.commander,self.archive(interrupted))

    def market_snapshot(self, data, now):
        # Only SnapshotPreview's verified station/MarketID/timestamp projection.
        # A quote may predate the session; it never changes session statistics.
        if not isinstance(data,dict):
            return
        at=self.stamp(data.get("timestamp"))
        system,station=data.get("system"),data.get("station")
        if (at is None or not 0<=now-at<=21600 or not system or not station
                or (self.quote and at<=self.quote["at"])):
            return
        prices={}
        for row in data.get("commodities",[])[:250]:
            key=_commodity_key(row.get("name"))
            price,demand=row.get("sellPrice"),row.get("demand")
            if key and type(price) is int and 0<price<=10**9 and type(demand) is int and demand>0:
                prices[key]=(price,demand)
        self.quote={"at":at,"timestamp":data["timestamp"],"system":system,"station":station,"prices":prices}

    def snapshot(self, cargo, now):
        s = self.session
        if not s:
            return {"status":"waiting"}
        rows = sorted((dict(v) for v in s["refined"].values()),key=lambda v:(-v["count"],v["key"]))
        surface = sorted((dict(v) for v in s["surface"].values()),key=lambda v:(-v["count"],v["key"]))
        total = sum(v["count"] for v in rows)
        elapsed = max(0, int((max(s["last"],now) if s["active"] else s["ended"]) - s["start"]))
        rate = round(total * 3600 / elapsed, 1) if total and elapsed >= 60 else None
        result = {"status":"active" if s["active"] else "ended","startedAt":s["startedAt"],"lastAt":s["lastAt"],"endReason":s["reason"],"system":s["system"],"elapsedSeconds":elapsed,"refined":rows,"surfacePickups":surface,"refinedTons":total,"shipRefinedTons":s["shipRefinedTons"],"surfaceRefinedTons":s["surfaceRefinedTons"],"rhinoRefinedTons":s["rhinoRefinedTons"],"refinedPerHour":rate,"hold":None,"fillSeconds":None,"holdValue":None,"outputValue":None,"revenuePerHour":None,"priceSource":None}
        # Current ship inventory is not the session's mined output.
        cargo_at = self.stamp(cargo.get("updatedAt")) if isinstance(cargo, Mapping) else None
        if cargo_at is not None and s["last"] <= cargo_at <= now and s["active"] and cargo.get("vessel") == "Ship":
            used, capacity, free, limpets = (cargo.get(k) for k in ("used","capacity","free","limpets"))
            if all(type(v) is int and v >= 0 for v in (used,capacity,free,limpets)) and used <= capacity and free == capacity-used and limpets <= used:
                result["hold"] = {"used":used,"capacity":capacity,"free":free,"limpets":limpets,"at":cargo["updatedAt"]}
                if rate and not surface and not s["surfaceRefinedTons"]:
                    result["fillSeconds"] = round(free / rate * 3600)
        q = self.quote
        if q and 0 <= now-q["at"] <= 21600:
            def value(items):
                if not items:
                    return None
                totals = {}
                for row in items:
                    if not isinstance(row, Mapping):
                        return None
                    key, count = row.get("key"), row.get("count")
                    if not key or type(count) is not int or count <= 0:
                        return None
                    totals[key] = totals.get(key,0)+count
                if any(k not in q["prices"] or q["prices"][k][1] < n for k,n in totals.items()):
                    return None
                return sum(q["prices"][k][0]*n for k,n in totals.items())
            result["outputValue"] = value(rows)
            hold = result["hold"]
            inventory = cargo.get("items") if hold else None
            if isinstance(inventory,list) and not cargo.get("stolenItems") and all(isinstance(v,Mapping) and type(v.get("count")) is int and v["count"]>0 for v in inventory) and sum(v["count"] for v in inventory)+hold["limpets"]==hold["used"]:
                # Only unrestricted, legally saleable cargo contributes to
                # the hold estimate. Mission cargo still occupies capacity.
                if all(type(v.get("missionCount",0)) is int and 0<=v.get("missionCount",0)<=v["count"] for v in inventory):
                    saleable=[{**v,"count":v["count"]-v.get("missionCount",0)} for v in inventory
                              if v["count"]>v.get("missionCount",0)]
                    result["holdValue"] = value(saleable)
            if result["outputValue"] is not None and rate:
                result["revenuePerHour"] = round(result["outputValue"]*3600/elapsed)
            if result["outputValue"] is not None or result["holdValue"] is not None:
                result["priceSource"] = {k:q[k] for k in ("timestamp","system","station")}
        return result



def hold_from_inventory(inv):
    ship=inv.get("ship") or {}
    raw=inv.get("cargo")
    if not isinstance(raw,dict) or inv.get("cargoAwaitingSidecar"):
        return None
    used,capacity=raw.get("count"),ship.get("CargoCapacity")
    if type(used) is not int or type(capacity) is not int or not 0<=used<=capacity:
        return None
    items,stolen,limpets=[],[],0
    for row in raw.get("items",[]):
        key=_commodity_key(row.get("name"))
        count,theft=row.get("count"),row.get("stolen",0)
        if not key or type(count) is not int or type(theft) is not int or not 0<=theft<=count:
            return None
        if theft:
            stolen.append({"key":key,"count":theft})
        clean=count-theft
        if key=="drones":
            limpets+=clean
        elif clean:
            items.append({"key":key,"count":clean,"missionCount":clean if row.get("missionId") is not None else 0})
    if sum(r["count"] for r in items+stolen)+limpets!=used:
        return None
    return {"vessel":"Ship","used":used,"capacity":capacity,"free":capacity-used,"limpets":limpets,
        "items":items,"stolenItems":stolen,"updatedAt":raw.get("timestamp")}
