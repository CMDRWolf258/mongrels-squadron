"""Local mission observations ported from the existing Scout mission ledger.
No EDMC imports. Full-width IDs remain strings in HUD display.
"""
from datetime import datetime,timezone
from inventory import stamp
from inventory_comparison import commodity_key
import re

def seconds(value):
    when=stamp(value)
    return when.timestamp() if when is not None else None

def commander_key(value):
    return " ".join(value.split()).casefold() if isinstance(value,str) else ""

def commodity_display(value,localized=None):
    if isinstance(localized,str) and localized.strip():
        return localized.strip()[:240]
    key=commodity_key(value)
    if key=="drones":
        return "Limpets"
    return re.sub(r"_name$","",str(value or "").strip("$;"),flags=re.I).replace("_"," ").title()[:240]

class MissionIntelligence:
    """Session-local journal display ledger. Not used by sync, allocation or rewards."""
    LIMIT = 128
    def __init__(self):
        self.owner = ""
        self.rows = {}
        self.outcomes = {}
        self.full = False
        self.truncated = False
        self.updated = ""
        self.board_at = ""
        self.last_at = None

    @staticmethod
    def mid(value):
        # Preserve full-width Frontier IDs without a JavaScript number roundtrip.
        return str(value) if type(value) is int and 0 < value < 2**64 else None

    @staticmethod
    def text(value, limit=160):
        return value.strip()[:limit] if isinstance(value,str) else ""

    @staticmethod
    def number(value):
        return value if type(value) is int and 0 <= value <= 10**15 else None

    def observe(self, commander, e, system="", station=""):
        owner = commander_key(commander)
        if owner != self.owner:
            self.__init__()
            self.owner = owner
        kind = e.get("event")
        if kind not in {"LoadGame","Shutdown","Missions","MissionAccepted","MissionRedirected","CargoDepot","MissionCompleted","MissionFailed","MissionAbandoned"}:
            return
        stamp = e.get("timestamp")
        at = seconds(stamp)
        if at is None or (self.last_at is not None and at < self.last_at):
            return
        if kind in {"LoadGame","Shutdown"}:
            self.__init__()
            self.owner = owner
            self.last_at = at
            return
        if kind == "Missions":
            active = e.get("Active")
            if not isinstance(active,list) or any(not isinstance(row,dict) or not self.mid(row.get("MissionID")) for row in active):
                # Membership remains useful but is no longer a verified full board.
                self.full = False
                return
            ids = {self.mid(row["MissionID"]) for row in active}
            self.rows = {k:v for k,v in self.rows.items() if k in ids}
            self.outcomes = {k:v for k,v in self.outcomes.items() if k not in ids}
            self.full = True
            self.truncated = len(ids) > self.LIMIT
            for row in active:
                mid = self.mid(row["MissionID"])
                if mid not in self.rows and len(self.rows) >= self.LIMIT:
                    continue
                dest = self.rows.setdefault(mid,{"id":mid})
                self._details(dest,row)
                dest["observedAt"] = stamp
            self.board_at = stamp
        else:
            mid = self.mid(e.get("MissionID"))
            if not mid:
                return
            if kind in {"MissionCompleted","MissionFailed","MissionAbandoned"}:
                old = self.rows.pop(mid,{})
                if mid not in self.outcomes and len(self.outcomes) >= 20:
                    self.outcomes.pop(next(iter(self.outcomes)))
                self.outcomes[mid] = {"id":mid,"name":old.get("name") or self.text(e.get("Name")) or "Mission","outcome":kind,"observedAt":stamp}
                if old.get("onFootMission") is True or self.on_foot(e):
                    self.outcomes[mid]["onFootMission"] = True
                if kind == "MissionCompleted" and self.number(e.get("Reward")) is not None:
                    self.outcomes[mid]["reportedReward"] = e["Reward"]
            elif mid not in self.outcomes:
                # Depot/redirect alone do not establish that an unseen mission is active.
                if mid not in self.rows and kind != "MissionAccepted":
                    return
                if mid not in self.rows and len(self.rows) >= self.LIMIT:
                    self.truncated = True
                    self.full = False
                    return
                row = self.rows.setdefault(mid,{"id":mid})
                if kind == "MissionAccepted":
                    self._details(row,e)
                    row["acceptedAt"] = stamp
                    if system:
                        row["originSystem"] = self.text(system)
                    if station:
                        row["originStation"] = self.text(station)
                elif kind == "MissionRedirected":
                    self._redirect(row,e)
                    if self.on_foot(e):
                        row["onFootMission"] = True
                    row["redirectedAt"] = stamp
                elif kind == "CargoDepot":
                    total,done = self.number(e.get("TotalItemsToDeliver")),self.number(e.get("ItemsDelivered"))
                    if total is not None and total > 0:
                        row["required"] = total
                    if done is not None:
                        row["delivered"] = done
                    if self.text(e.get("CargoType")):
                        row["commodity"] = commodity_display(e["CargoType"],e.get("CargoType_Localised"))
                    row["progressAt"] = stamp
                row["observedAt"] = stamp
        self.updated,self.last_at = stamp,at

    @classmethod
    def on_foot(cls,e):
        # Frontier's explicit DestinationSettlement is evidence of an on-foot
        # mission. A machine token is also accepted if present, never a title
        # substring, a current vehicle, or a station name inferred to be a settlement.
        machine=cls.text(e.get("Name"),240).strip("$;")
        return bool(cls.text(e.get("DestinationSettlement")) or cls.text(e.get("NewDestinationSettlement"))
                    or re.fullmatch(r"Mission_(?:[A-Za-z0-9]+_)*(?:OnFoot|Odyssey)(?:_[A-Za-z0-9]+)*",machine,re.I))

    def _redirect(self,row,e):
        fields=(("NewDestinationSystem","destinationSystem"),("NewDestinationStation","destinationStation"),
                ("NewDestinationSettlement","destinationSettlement"))
        if any(src in e and isinstance(e[src],str) for src,_ in fields):
            for src,dst in fields:
                if src in e and isinstance(e[src],str):
                    if value:=self.text(e[src],180):row[dst]=value
                    else:row.pop(dst,None)
            if "NewDestinationSystem" in e or "NewDestinationStation" in e or "NewDestinationSettlement" in e:
                for src,dst in fields[1:]:
                    if src not in e:row.pop(dst,None)

    def _details(self, row, e):
        if self.on_foot(e):row["onFootMission"]=True
        localized=self.text(e.get("LocalisedName"),240)
        if localized:
            row["name"]=localized;row["_nameLocalized"]=True
        elif not row.get("_nameLocalized") and self.text(e.get("Name"),240):
            row["name"]=self.text(e["Name"],240)
        for src,dst in (("Faction","faction"),("DestinationSystem","destinationSystem"),("DestinationStation","destinationStation"),("DestinationSettlement","destinationSettlement"),("Target","target"),("TargetType","targetType"),("TargetType_Localised","targetType")):
            value = self.text(e.get(src),240)
            if value:
                row[dst] = value
        self._redirect(row,e)
        expiry = e.get("Expiry")
        if seconds(expiry) is not None:
            row["expiry"] = expiry
        reward = self.number(e.get("Reward"))
        if reward is not None:
            row["reward"] = reward
        if type(e.get("Wing")) is bool:
            row["wing"] = e["Wing"]
        if self.text(e.get("Commodity")):
            row["commodity"] = commodity_display(e["Commodity"],e.get("Commodity_Localised"))
            count = self.number(e.get("Count"))
            if count is not None and count > 0:
                row["required"] = count
        kills = self.number(e.get("KillCount"))
        if kills is not None:
            row["targetCount"] = kills

    def snapshot(self, now):
        rows = []
        for value in self.rows.values():
            row = {k:v for k,v in value.items() if not k.startswith("_")}
            expiry = seconds(row.get("expiry"))
            row["expirySeconds"] = int(expiry-now) if expiry is not None else None
            total,done = row.get("required"),row.get("delivered")
            row["remaining"] = total-done if type(total) is int and type(done) is int and 0 <= done <= total else None
            rows.append(row)
        rows.sort(key=lambda v:(v["expirySeconds"] is None,v["expirySeconds"] or 0,v["id"]))
        return {"status":"observed" if self.updated else "waiting","fullBoard":self.full and not self.truncated,"truncated":self.truncated,"boardAt":self.board_at,"updatedAt":self.updated,"active":rows,"recentOutcomes":list(reversed(list(self.outcomes.values())))}


    def foot_view(self, now, system, *, backpack=None, load_at=None):
        """Display-only mission subset. Match mission-tagged stock privately by
        exact 64-bit ID, never export IDs or conflate held items with completion."""
        if not self.updated or load_at is None or not load_at<=seconds(self.updated)<=now:
            return {"state":"WAITING"}
        coverage=self.full and not self.truncated
        current=self.text(system,180)
        if not current:return {"state":"WAITING"}
        stock=None;backpack_at=None
        if backpack is not None and backpack.status=="ready":
            at=seconds(backpack.updated)
            if at is not None and load_at<=at<=now and len(backpack.rows)<=384:
                stock={}
                for (_,_,mid),(qty,_) in backpack.rows.items():
                    if mid:
                        key=str(mid);stock[key]=stock.get(key,0)+qty
                if any(type(n) is not int or not 0<=n<=10**9 for n in stock.values()):
                    stock=None
                else:backpack_at=backpack.updated
        def clean(value):
            text=self.text(value,180)
            return text if text and all(ord(c)>=32 and ord(c)!=127 for c in text) else None
        rows=[]
        for mid,value in self.rows.items():
            if value.get("onFootMission") is not True:continue
            row={"name":clean(value.get("name")) or "On-foot mission"}
            for key in ("faction","destinationSystem","destinationStation","destinationSettlement","target","targetType"):
                if v:=clean(value.get(key)):row[key]=v
            if (expiry:=seconds(value.get("expiry"))) is not None:
                row["expiry"]=value["expiry"]
            if type(value.get("targetCount")) is int and 0<=value["targetCount"]<=10**9:row["targetCount"]=value["targetCount"]
            if (type(value.get("required")) is int and type(value.get("delivered")) is int
                    and 0<=value["delivered"]<=value["required"]<=10**9 and value["required"]>0 and value.get("progressAt")):
                row["delivery"]={"required":value["required"],"delivered":value["delivered"]}
            if stock is not None:row["taggedCarried"]=stock.get(mid,0)
            rows.append(row)
        rows.sort(key=lambda r:(str(r.get("destinationSystem","")).casefold()!=current.casefold(),
                                seconds(r.get("expiry")) is None,seconds(r.get("expiry")) or 0,r["name"].casefold()))
        result={"state":"OBSERVED","observedAt":self.updated,"currentSystem":current,
            "fullBoard":coverage,"activeCount":len(rows),"otherCount":len(self.rows)-len(rows),
            "rows":rows[:6],"rowsOmitted":max(0,len(rows)-6)}
        if backpack_at:result["backpackObservedAt"]=backpack_at
        for outcome in reversed(list(self.outcomes.values())):
            if outcome.get("onFootMission") is True:
                result["latestOutcome"]={"name":clean(outcome.get("name")) or "On-foot mission",
                    "outcome":outcome["outcome"],"observedAt":outcome["observedAt"]}
                break
        return result


def sync_id(value):
    return value if type(value) is int and 1<=value<=9007199254740991 else None

def normalize_requirement(row):
    if not isinstance(row,dict):
        return None
    mid=sync_id(row.get("missionId"))
    total,done=row.get("count"),row.get("delivered")
    key=commodity_key(row.get("commodity"))
    accepted,updated=stamp(row.get("acceptedAt")),stamp(row.get("updatedAt"))
    if (mid is None or type(total) is not int or type(done) is not int or not 0<=done<=total<=1000000
            or not total or not key or accepted is None or updated is None or updated<accepted):
        return None
    result={"missionId":mid,"commodity":key,"count":total,"delivered":done,
            "acceptedAt":accepted.isoformat(),"updatedAt":updated.isoformat(),"wing":row.get("wing") is True}
    for field,limit in (("name",180),("localisedName",240),("commodityName",120),("faction",160),
                         ("destinationSystem",160),("destinationStation",160)):
        value=row.get(field)
        result[field]=value.strip()[:limit] if isinstance(value,str) else ""
    return result


def merge_requirement(previous,incoming):
    """Mirror the website's monotonic, bounded mission requirement merge."""
    old=normalize_requirement(previous)
    row=normalize_requirement(incoming)
    if row is None:
        return old
    if old is None:
        return row
    if row["missionId"]!=old["missionId"] or stamp(row["updatedAt"])<stamp(old["updatedAt"]):
        return old
    if row["commodity"]!=old["commodity"] or old["delivered"]>row["count"]:
        return old
    if stamp(row["updatedAt"])==stamp(old["updatedAt"]) and old["delivered"]>=row["delivered"]:
        return old
    return {**row,"delivered":max(old["delivered"],row["delivered"])}


class CargoMissions:
    """Current journal membership and requirement state, independent of rewards."""
    def __init__(self):
        self.active=None
        self.rows={}
        self.progress={}
        self.closed=set()
        self.last_at=None
        self.overflow=False

    def observe(self,event):
        kind=event.get("event")
        if kind not in ("LoadGame","Shutdown","Missions","MissionAccepted","CargoDepot",
                        "MissionCompleted","MissionFailed","MissionAbandoned"):
            return
        at=stamp(event.get("timestamp"))
        if at is None or self.last_at is not None and at<self.last_at:
            return
        if kind in ("LoadGame","Shutdown"):
            self.__init__()
            self.last_at=at
            return
        if kind=="Missions":
            active=event.get("Active")
            if not isinstance(active,list) or len(active)>128 or any(not isinstance(r,dict) or
                    type(r.get("MissionID")) is not int or not 0<r["MissionID"]<2**64 for r in active):
                self.active=None
                return
            self.active={str(r["MissionID"]) for r in active}
            self.rows={k:v for k,v in self.rows.items() if k in self.active}
            self.progress={k:v for k,v in self.progress.items() if k in self.active}
            self.closed.difference_update(self.active)
            self.last_at=at
            return
        mid=event.get("MissionID")
        if type(mid) is not int or not 0<mid<2**64:
            return
        key=str(mid)
        if kind in ("MissionCompleted","MissionFailed","MissionAbandoned"):
            self.rows.pop(key,None)
            self.progress.pop(key,None)
            if self.active is not None:
                self.active.discard(key)
            if len(self.closed)>=256:
                self.overflow=True
            else:
                self.closed.add(key)
            self.last_at=at
            return
        if key in self.closed or self.overflow:
            return
        if kind=="MissionAccepted":
            if self.active is not None:
                if len(self.active)>=128 and key not in self.active:
                    self.overflow=True
                    return
                self.active.add(key)
            row=normalize_requirement({"missionId":mid,"name":event.get("Name"),
                 "localisedName":event.get("LocalisedName"),"commodity":event.get("Commodity"),
                 "commodityName":commodity_display(event.get("Commodity"),event.get("Commodity_Localised")),
                 "faction":event.get("Faction"),"count":event.get("Count"),"delivered":0,
                 "wing":event.get("Wing"),"destinationSystem":event.get("DestinationSystem"),
                 "destinationStation":event.get("DestinationStation"),
                 "acceptedAt":event["timestamp"],"updatedAt":event["timestamp"]})
            if row and (key in self.rows or len(self.rows)<128):
                self.rows[key]=merge_requirement(self.rows.get(key),row)
        elif kind=="CargoDepot" and (key in self.rows or self.active is not None and key in self.active):
            total,done=event.get("TotalItemsToDeliver"),event.get("ItemsDelivered")
            if type(total) is int and type(done) is int and 0<=done<=total<=1000000 and total:
                prior=self.progress.get(key,{})
                old=self.rows.get(key,{})
                maximum=max(prior.get("delivered",0),old.get("delivered",0),done)
                if maximum<=total:
                    self.progress[key]={"count":total,"delivered":maximum,"updatedAt":at.isoformat()}
                    if key in self.rows:
                        self.rows[key]=merge_requirement(old,{**old,**self.progress[key]})
        self.last_at=at

    def restore(self,remote):
        if self.active is None or self.overflow:
            return
        for row in merged_requirements(self.view(),remote):
            key=str(row["missionId"])
            if key in self.active and key not in self.closed:
                self.rows[key]=row

    def operation(self,event,commander):
        """Only an actual accepted, progress or terminal journal event yields a write."""
        kind=event.get("event")
        mid=sync_id(event.get("MissionID"))
        at=stamp(event.get("timestamp"))
        if mid is None or at is None or not commander_key(commander):
            return None
        op={"missionId":mid,"occurredAt":at.isoformat()}
        if kind in ("MissionCompleted","MissionFailed","MissionAbandoned"):
            if str(mid) not in self.closed:
                return None
            op["kind"]="closed"
        elif kind in ("MissionAccepted","CargoDepot"):
            row=normalize_requirement(self.rows.get(str(mid)))
            if row is None or stamp(row["updatedAt"])!=at:
                return None
            op.update(kind="upsert",mission=row)
        else:
            return None
        return {"timestamp":at.isoformat(),"commander":commander_key(commander),"operation":op}

    def view(self):
        return {"activeIds":sorted(self.active) if self.active is not None and not self.overflow else None,
                "rows":[dict(v) for v in self.rows.values()],"progress":{k:dict(v) for k,v in self.progress.items()}}

def merged_requirements(local,remote):
    local=local if isinstance(local,dict) else {}
    active=local.get("activeIds")
    allowed=set(active) if isinstance(active,list) else None
    rows={}
    for source in (local.get("rows",[]),remote if allowed is not None else []):
        for raw in source:
            row=normalize_requirement(raw)
            if row is None:
                continue
            mid=str(row["missionId"])
            if allowed is not None and mid not in allowed:
                continue
            old=rows.get(mid)
            rows[mid]=merge_requirement(old,row)
    for mid,row in rows.items():
        progress=local.get("progress",{}).get(mid)
        if isinstance(progress,dict) and stamp(progress.get("updatedAt")) is not None and stamp(progress["updatedAt"])>=stamp(row["updatedAt"]):
            rows[mid]=merge_requirement(row,{**row,**progress})
    return sorted(rows.values(),key=lambda row:(stamp(row["acceptedAt"]),row["missionId"]))

def cargo_needs(requirements,inventory,priority=""):
    """Allocate tagged cargo only to its mission; shared legal cargo once, oldest first."""
    shared,tagged={},{}
    for row in inventory:
        key=commodity_key(row.get("name"))
        total,stolen=row.get("count"),row.get("stolen",0)
        if not key or key=="drones" or type(total) is not int or type(stolen) is not int or not 0<=stolen<=total:
            continue
        n=total-stolen
        mid=row.get("missionId")
        if type(mid) is int and mid>0:
            k=(str(mid),key)
            tagged[k]=tagged.get(k,0)+n
        else:
            shared[key]=shared.get(key,0)+n
    groups={}
    # Priority affects only interchangeable legal cargo. Mission-specific
    # inventory is still reserved to its own mission, regardless of priority.
    selected=priority.casefold()
    ordered=sorted(requirements,key=lambda m:(
        0 if selected and m["faction"].casefold()==selected else 1,
        stamp(m["acceptedAt"]),m["missionId"]))
    for m in ordered:
        key=m["commodity"]
        remaining=m["count"]-m["delivered"]
        if remaining<=0:
            continue
        faction=m["faction"] or "Faction Unknown"
        k=(faction.casefold(),key)
        group=groups.setdefault(k,{"key":key,"name":m["commodityName"] or commodity_display(key),
              "faction":faction,"required":0,"delivered":0,"remaining":0,"inHold":0,"stillNeeded":0,
              "missionCount":0,"missions":[],"missionReservedInHold":0,"sharedInHold":0,
              "firstAcceptedAt":m["acceptedAt"]})
        assigned=min(remaining,tagged.get((str(m["missionId"]),key),0))
        extra=min(remaining-assigned,shared.get(key,0))
        shared[key]=shared.get(key,0)-extra
        held=assigned+extra
        for field,value in (("required",m["count"]),("delivered",m["delivered"]),("remaining",remaining),
                            ("inHold",held),("stillNeeded",remaining-held),("missionCount",1)):
            group[field]+=value
        group["missionReservedInHold"]+=assigned
        group["sharedInHold"]+=extra
        group["missions"].append({"missionId":m["missionId"],"required":m["count"],
            "delivered":m["delivered"],"remaining":remaining,"inHold":held,"stillNeeded":remaining-held,
            "wing":m["wing"],"faction":faction,"destinationSystem":m["destinationSystem"],
            "destinationStation":m["destinationStation"],"name":m["localisedName"] or m["name"]})
    for row in groups.values():
        row["ready"]=row["stillNeeded"]==0
        row["nextRun"]=bool(selected and row["faction"].casefold()==selected)
    return sorted(groups.values(),key=lambda row:(not row["nextRun"],row["faction"].casefold(),row["name"].casefold()))

def cargo_priority_view(requirements,inventory,requested=""):
    """Derive current choices from outstanding requirements, never stale UI input."""
    choices={}
    for m in requirements:
        faction=m["faction"]
        if faction and faction.casefold() not in ("faction unknown","auto") and m["count"]>m["delivered"]:
            choices.setdefault(faction.casefold(),faction)
    selected=choices.get(requested.casefold(),"")
    return {"missionNeeds":cargo_needs(requirements,inventory,selected),
            "availableFactions":sorted(choices.values(),key=str.casefold),
            "priorityFaction":selected,"priorityMode":"faction" if selected else "auto"}
