"""Local advisory website flight briefs with commander/folder-scoped checkpoints. No reporting or navigation.

Only an explicit native clipboard preview can create a pending brief. Applying a
preview binds it to a verified local commander/folder. Only accepted briefs and
confirmed gross pickup counts are saved; live journal cursors are never restored.
"""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic
import json
import os
import re
import unicodedata

from expedition_journal import scoped_commander
from inventory import stamp
from inventory_comparison import commodity_key, standalone_totals, quantity
from fuel_estimate import main_ship
from pickup_progress import PickupProgress

MAX_BYTES = 16384
MAX_STORE_BYTES = 65536
MAX_TOTAL = 128000000
MAX_HOLD = 100000
MAX_ROWS = 20
MAX_AGE = 24 * 3600
FUTURE_SKEW = 300
STATUS_AGE = 30
KIND = "mongrel-logistics-flight-brief"
STAGES = {"direct": ("acquisition", "direct", "delivery"),
          "carrier": ("acquisition", "loading", "unloading", "delivery")}
ACTIONS = ("logistics_preview", "logistics_apply", "logistics_cancel", "logistics_clear", "logistics_resume")
FIELDS = {"kind", "version", "copiedAt", "source", "mode", "stage", "title", "origin",
          "destination", "carrier", "plannedHold", "stageTotal", "loads", "rows", "firstLoad"}


def whole(value, low, high):
    return type(value) is int and low <= value <= high


def plain_label(value, limit, empty=False):
    if not isinstance(value, str) or (not empty and not value) or value != value.strip():
        return False
    if any(unicodedata.category(c).startswith("C") or unicodedata.category(c) in ("Zl", "Zp")
           or c in "<>\\" for c in value):
        return False
    return (len(value.encode("utf-16-le")) // 2 <= limit
            and not re.search(r"://|^/|^[a-z]:", value, re.I))


def brief_key(value):
    if not plain_label(value, 100) or not re.fullmatch(r"[-a-zA-Z0-9 $._'();+&]+", value):
        return None
    return commodity_key(value)


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate field")
        obj[key] = value
    return obj


def invalid_constant(_):
    raise ValueError("invalid number")


def parse_brief(raw, now=None, *, allow_expired=False):
    """Return an allowlisted v1 or selected-pickup v2 envelope or raise a fixed validation failure."""
    now = now or datetime.now(timezone.utc)
    if not isinstance(raw, str) or len(raw) > MAX_BYTES:
        raise ValueError("brief size")
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise ValueError("brief size")
    try:
        data = json.loads(raw, object_pairs_hook=unique_object, parse_constant=invalid_constant)
    except (ValueError, RecursionError, UnicodeError):
        raise ValueError("invalid brief") from None
    if not isinstance(data, dict) or type(data.get("version")) is not int:
        raise ValueError("unsupported brief")
    pickup = data["version"] == 2
    if (data["version"] not in (1, 2) or set(data) != (FIELDS | {"pickup"} if pickup else FIELDS)
            or data["kind"] != KIND
            or data["source"] != ("selected-pickup-plan" if pickup else "confirmed-local-plan")
            or not isinstance(data["mode"], str) or data["mode"] not in STAGES
            or not isinstance(data["stage"], str) or data["stage"] not in STAGES[data["mode"]]):
        raise ValueError("unsupported brief")
    for field, limit, empty in (("title",160,False), ("origin",320,True),
                                ("destination",320,True), ("carrier",160,True)):
        if not plain_label(data[field], limit, empty):
            raise ValueError("invalid label")
    if data["mode"] == "direct" and data["carrier"]:
        raise ValueError("invalid carrier")
    copied = data["copiedAt"]
    if not isinstance(copied, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z", copied):
        raise ValueError("invalid copy time")
    copied_at = stamp(copied)
    if copied_at is None or (copied_at-now).total_seconds() > FUTURE_SKEW:
        raise ValueError("invalid copy time")
    if not allow_expired and (now-copied_at).total_seconds() > MAX_AGE:
        raise ValueError("expired brief")
    hold, total, loads = data["plannedHold"], data["stageTotal"], data["loads"]
    if (not whole(hold,1,MAX_HOLD) or not whole(total,1,MAX_TOTAL)
            or not whole(loads,1,MAX_TOTAL) or loads != (total+hold-1)//hold):
        raise ValueError("invalid packing")
    stock = {}
    def rows(values, subset):
        if not isinstance(values,list) or not 1 <= len(values) <= MAX_ROWS:
            raise ValueError("invalid rows")
        seen = set()
        amount = 0
        for row in values:
            if not isinstance(row, dict) or set(row) != {"commodity", "tons"}:
                raise ValueError("invalid row")
            item, tons = row["commodity"], row["tons"]
            key = brief_key(item)
            if not key or key in seen or not whole(tons,1,MAX_TOTAL):
                raise ValueError("invalid commodity")
            if subset and (key not in stock or stock[key][0] != item or stock[key][1] < tons):
                raise ValueError("invalid first load")
            if not subset:
                stock[key] = (item,tons)
            seen.add(key)
            amount += tons
        return amount
    if rows(data["rows"],False) != total or rows(data["firstLoad"],True) != min(hold,total):
        raise ValueError("invalid totals")
    if pickup:
        validate_pickup(data, stock)
    return data


def validate_pickup(data, stock):
    """A single proposed shipload, never the entire repeated group."""
    p = data["pickup"]
    if (data["mode"] != "direct" or data["stage"] != "acquisition" or data["loads"] != 1
            or not isinstance(p, dict) or set(p) != {"first", "last", "operationLoads", "ordered", "stops"}
            or not whole(p["operationLoads"], 1, MAX_TOTAL)
            or not whole(p["first"], 1, p["operationLoads"])
            or not whole(p["last"], p["first"], p["operationLoads"])
            or type(p["ordered"]) is not bool or not plain_label(data["destination"], 160)
            or not isinstance(p["stops"], list) or not 1 <= len(p["stops"]) <= 100):
        raise ValueError("invalid pickup selection")
    seen, amounts = set(), {}
    for stop in p["stops"]:
        if (not isinstance(stop, dict) or set(stop) != {"station", "system", "rows"}
                or not plain_label(stop["station"], 160) or not plain_label(stop["system"], 160)
                or not isinstance(stop["rows"], list) or not 1 <= len(stop["rows"]) <= MAX_ROWS):
            raise ValueError("invalid stop")
        identity = tuple(" ".join(stop[k].lower().split()) for k in ("system", "station"))
        if identity in seen:
            raise ValueError("duplicate stop")
        seen.add(identity)
        local = set()
        for row in stop["rows"]:
            if not isinstance(row, dict) or set(row) != {"commodity", "tons"}:
                raise ValueError("invalid pickup row")
            k = brief_key(row["commodity"])
            if (not k or k in local or k not in stock or row["commodity"] != stock[k][0]
                    or not whole(row["tons"], 1, stock[k][1])):
                raise ValueError("invalid pickup commodity")
            local.add(k)
            amounts[k] = amounts.get(k, 0) + row["tons"]
    first = p["stops"][0]
    if (amounts != {k: v[1] for k, v in stock.items()}
            or data["origin"] != first["station"] + " / " + first["system"]):
        raise ValueError("pickup totals or origin mismatch")


def mapping(value):
    return value if isinstance(value,dict) else {}


def verified_scope(snapshot, generation, age):
    value = mapping(snapshot)
    obs = mapping(value.get("observation"))
    if value.get("hudCompatibilityReady") is not True or obs.get("shutdown_observed") is not False:
        return None
    return scoped_commander(snapshot,generation,age)


def observed_cargo(snapshot, brief, now):
    """Display-only complete hold comparison, fenced by current ship evidence.

    A fresh poll can read an old cargo manifest, legitimately unchanged. It must
    be complete in this session, not pending a cargo sidecar, and corroborated
    by fresh main-ship Status with the same physical count. Never use mothership
    or a retained dashboard. Stale/pending evidence is unknown, not zero.
    """
    snapshot = mapping(snapshot)
    inv = mapping(snapshot.get("inventory"))
    hud = mapping(snapshot.get("hudObservation"))
    dashboard = mapping(snapshot.get("dashboard"))
    obs = mapping(snapshot.get("observation"))
    if (snapshot.get("status")!="observed" or snapshot.get("unread") is not False
            or snapshot.get("hudCompatibilityReady") is not True or obs.get("shutdown_observed") is not False):
        return {"status":"waiting"}
    if inv.get("inSrv") is not False or hud.get("shipLinkContext") is not None:
        return {"status":"off_ship"}
    if inv.get("cargoAwaitingSidecar") is not False:
        return {"status":"manifest_pending"}
    ship, cargo = mapping(inv.get("ship")), mapping(inv.get("cargo"))
    loaded, invalidated, status_at, cargo_at, ship_at = (stamp(v) for v in (
        hud.get("loadAt"),hud.get("dashboardInvalidatedAt"),dashboard.get("timestamp"),
        cargo.get("timestamp"),ship.get("timestamp")))
    if (dashboard.get("status")!="observed" or None in (loaded,invalidated,status_at)
            or not max(loaded,invalidated)<=status_at<=now
            or (now-status_at).total_seconds()>STATUS_AGE):
        return {"status":"dashboard_waiting"}
    if not main_ship(dashboard.get("Flags"),dashboard.get("Flags2")):
        return {"status":"off_ship"}
    if (not whole(ship.get("shipId"),1,2**63-1) or ship.get("source") not in ("LoadGame","Loadout")
            or ship_at is None or not loaded<=ship_at<=status_at
            or cargo_at is None or not loaded<=cargo_at<=status_at
            or cargo.get("source") not in ("journal","matchedCargoSidecar")):
        return {"status":"manifest_waiting"}
    count,capacity = cargo.get("count"),ship.get("CargoCapacity")
    totals = standalone_totals(cargo)
    if (totals is None or not whole(capacity,0,MAX_HOLD) or not whole(count,0,capacity)
            or quantity(dashboard.get("cargo"))!=count):
        return {"status":"manifest_waiting"}
    # Separate overlapping commitments without exporting mission IDs. Untagged
    # legal cargo still may be expected by another plan, Raven, or a mission.
    counts = {}
    for row in cargo["items"]:
        k, physical = commodity_key(row.get("name")),row.get("count")
        tagged,stolen = row.get("missionId",0),row.get("stolen",0)
        if not k or not whole(tagged,0,2**63-1) or not whole(stolen,0,physical):
            return {"status":"manifest_waiting"}
        bucket = counts.setdefault(k,[0,0,0])
        bucket[0]+=physical
        bucket[1]+=physical-stolen if tagged else 0
        bucket[2]+=stolen
    comparison=[]
    for row in brief["rows"]:
        k=brief_key(row["commodity"])
        physical,tagged,stolen=counts.get(k,(0,0,0))
        comparison.append({"commodity":row["commodity"],"physical":physical,"missionTaggedLegal":tagged,
            "stolen":stolen,"legalUntagged":None if k=="drones" else physical-tagged-stolen})
    return {"status":"observed","used":count,"capacity":capacity,"free":capacity-count,
            "cargoAt":cargo_at.isoformat(),"statusAt":status_at.isoformat(),"rows":comparison}


def canonical_json(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":"),sort_keys=True).encode("utf-8")


def matching_load(a,b):
    # A refresh cannot carry progress to a different supplier, quantity, group,
    # destination, capacity, or operation. Copy time alone may change.
    return (a is not None and a.get("version")==2 and b.get("version")==2
            and {k:v for k,v in a.items() if k!="copiedAt"}=={k:v for k,v in b.items() if k!="copiedAt"})


class LogisticsStore:
    """Single atomic local checkpoint per exact journal-folder/commander scope."""

    def __init__(self, root, directory):
        self.root=Path(root)/"logistics-checkpoints"
        self.folder=None
        self.set_directory(directory)

    def set_directory(self,directory):
        # Compute once per actual folder selection, not on each journal poll.
        raw=os.fspath(directory) if directory is not None else None
        if raw==getattr(self,"raw_directory",None):
            return False
        folder=os.path.normcase(os.path.abspath(raw)) if raw else None
        self.raw_directory=raw
        if folder==self.folder:
            return False
        self.folder=folder
        return True

    def binding(self,commander):
        if self.folder is None or not isinstance(commander,str) or not commander:
            raise ValueError("missing checkpoint scope")
        return sha256(canonical_json([self.folder,commander])).hexdigest()

    def path(self,commander):
        return self.root/(self.binding(commander)+".json")

    def load(self,commander):
        try:
            with self.path(commander).open("rb") as f:
                raw=f.read(MAX_STORE_BYTES+1)
        except FileNotFoundError:
            return None
        if len(raw)>MAX_STORE_BYTES:
            raise ValueError("checkpoint too large")
        data=json.loads(raw,object_pairs_hook=unique_object,parse_constant=invalid_constant)
        if not isinstance(data,dict) or set(data)!={"payload","sha256"}:
            raise ValueError("invalid checkpoint")
        p=data["payload"]
        if (not isinstance(p,dict) or set(p)!={"version","binding","brief","progress","savedAt"}
                or type(p["version"]) is not int or p["version"]!=1 or p["binding"]!=self.binding(commander)
                or data["sha256"]!=sha256(canonical_json(p)).hexdigest()):
            raise ValueError("checkpoint integrity or scope")
        saved=stamp(p["savedAt"])
        if saved is None:
            raise ValueError("checkpoint time")
        # A Windows clock rollback must not destroy valid saved purchases. The
        # stored copy is structurally validated independently of current time.
        # Workspace.expired still fences both stale and future-dated copies.
        copied=stamp(mapping(p["brief"]).get("copiedAt"))
        if copied is None:
            raise ValueError("checkpoint copy time")
        brief=parse_brief(canonical_json(p["brief"]).decode("utf-8"),max(saved,copied),allow_expired=True)
        if brief["version"]==2:
            q=p["progress"]
            if not isinstance(q,dict) or set(q)!={"counts","ambiguous"}:
                raise ValueError("checkpoint pickup progress")
            progress=PickupProgress.restore(brief,q["counts"],q["ambiguous"])
        else:
            if p["progress"] is not None:
                raise ValueError("unexpected pickup progress")
            progress=None
        return brief,progress

    def save(self,commander,brief,progress,now):
        p={"version":1,"binding":self.binding(commander),"brief":brief,
           "progress":progress.checkpoint() if progress is not None else None,
           "savedAt":now.isoformat()}
        raw=canonical_json({"payload":p,"sha256":sha256(canonical_json(p)).hexdigest()})
        if len(raw)>MAX_STORE_BYTES:
            raise ValueError("checkpoint too large")
        path=self.path(commander)
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with NamedTemporaryFile(dir=path.parent,prefix=path.name+".",delete=False) as f:
                temp=Path(f.name)
                f.write(raw);f.flush();os.fsync(f.fileno())
            os.replace(temp,path)
        finally:
            if temp is not None:
                try:temp.unlink()
                except FileNotFoundError:pass

    def clear(self,commander):
        try:self.path(commander).unlink()
        except FileNotFoundError:pass


class LogisticsWorkspace:
    """Owner-scoped accepted load; clipboard previews remain process-memory only."""
    def __init__(self,clock=None,*,root=None,directory=None):
        self.clock=clock or (lambda: datetime.now(timezone.utc))
        self.scope=None
        self.active=None
        self.pending=None
        self.progress=None
        self.revision=0
        self.message=""
        self.store=LogisticsStore(root,directory) if root is not None and directory is not None else None
        self.loaded_scope=None
        self.storage_blocked=False
        self.dirty=False
        self.retry_at=0

    def set_directory(self,directory):
        if self.store is not None and self.store.set_directory(directory):
            self._detach()
            self.result("Journal folder changed. Waiting for a verified commander.",True)

    def _detach(self):
        # Never clear another scope's checkpoint on a journal/commander change.
        self.scope=self.active=self.pending=self.progress=self.loaded_scope=None
        self.storage_blocked=self.dirty=False
        self.retry_at=0

    def _restore(self,scope):
        self.loaded_scope=self.scope=scope
        try:
            value=self.store.load(scope[1])
        except (OSError,ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
            self.storage_blocked=True
            self.result("Saved checkpoint could not be read. Clear it explicitly before replacing it.",False)
            return
        if value is not None:
            self.active,self.progress=value
            self.result("Saved flight brief restored. Review recorded purchases before resuming tracking.",True)

    def _checkpoint(self):
        if not self.dirty or self.store is None or self.storage_blocked or monotonic()<self.retry_at:
            return
        try:
            self.store.save(self.scope[1],self.active,self.progress,self.clock())
        except (OSError,ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
            self.retry_at=monotonic()+5
        else:
            self.dirty=False
            self.retry_at=0

    def result(self,message,ok):
        self.revision+=1
        self.message=message
        return ok

    def sync(self,snapshot,generation,age):
        scope=verified_scope(snapshot,generation,age)
        obs=mapping(mapping(snapshot).get("observation"))
        name=obs.get("commander") if mapping(snapshot).get("status")=="observed" else None
        # Even when the new commander's telemetry is not qualified, never keep
        # a prior commander's plan after an observed identity/folder switch.
        if self.scope is not None and (self.scope[0]!=generation
                or (isinstance(name,str) and name.strip() and name.strip()!=self.scope[1])
                or (scope is not None and scope!=self.scope)):
            self._detach()
            self.result("Previous brief hidden after journal or commander change.",True)
        if self.store is not None and scope is not None and scope!=self.loaded_scope:
            self._restore(scope)
        if (scope is not None and scope==self.scope and self.progress is not None
                and self.active is not None and not self.expired(self.active)):
            changed=self.progress.update(snapshot)
            if self.store is not None and changed:
                self.dirty=True
        if scope is not None and scope==self.scope:
            self._checkpoint()
        return scope

    def request(self,action,snapshot,generation,age,clipboard):
        if action not in ACTIONS:
            return False
        scope=self.sync(snapshot,generation,age)
        if action=="logistics_clear":
            if self.store is not None:
                if scope is None or scope!=self.scope:
                    return self.result("Verify the local commander before clearing its saved brief.",False)
                try:self.store.clear(scope[1])
                except (OSError,ValueError):
                    return self.result("Saved brief could not be cleared. Nothing was removed.",False)
            self._detach()
            return self.result("Flight briefs cleared.",True)
        if action=="logistics_cancel":
            self.pending=None
            if self.active is None and self.store is None:self.scope=None
            return self.result("Preview cancelled. Active brief unchanged.",True)
        if scope is None:
            return self.result("Waiting for a verified local commander session.",False)
        if action=="logistics_resume":
            if (self.scope!=scope or self.pending is not None or self.active is None
                    or self.expired(self.active) or self.progress is None
                    or not self.progress.view(snapshot)["canResume"]):
                return self.result("No paused pickup tracking to resume.",False)
            if not self.progress.resume(snapshot,self.clock()):
                return self.result("Waiting for a qualified journal observation.",False)
            return self.result("Pickup tracking resumed from now. Earlier purchases were not inferred.",True)
        if action=="logistics_preview":
            try:
                candidate=parse_brief(clipboard(),self.clock())
            except (ValueError,UnicodeError,RecursionError):
                # Invalid clipboard never replaces an already active brief.
                self.pending=None
                return self.result("Clipboard brief invalid, expired or unavailable. Copy a new Scout flight brief from the website.",False)
            self.scope=scope
            self.pending=candidate
            return self.result("Preview ready. Review and explicitly use the brief.",True)
        if self.scope!=scope or self.pending is None:
            return self.result("No verified preview to apply.",False)
        if self.expired(self.pending):
            self.pending=None
            return self.result("Preview expired. Copy a fresh flight brief.",False)
        candidate=self.pending
        now=self.clock()
        keep=matching_load(self.active,candidate) and self.progress is not None
        if keep:
            p=self.progress.checkpoint()
            progress=PickupProgress.restore(candidate,p["counts"],p["ambiguous"])
            if not progress.resume(snapshot,now):
                progress.state="review"
        else:
            progress=PickupProgress(candidate,snapshot,now) if candidate["version"]==2 else None
        if self.store is not None:
            if self.storage_blocked:
                return self.result("Clear the unreadable saved checkpoint before replacing it.",False)
            try:self.store.save(scope[1],candidate,progress,now)
            except (OSError,ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
                return self.result("Could not save the brief. Existing active load is unchanged.",False)
        self.active,self.pending,self.progress=candidate,None,progress
        self.dirty=False
        self.retry_at=0
        return self.result("Matching load refreshed; recorded purchases retained." if keep else
                           "Flight brief active. No cargo or route changed.",True)

    def expired(self,brief):
        copied=stamp(brief["copiedAt"])
        age=(self.clock()-copied).total_seconds()
        return not -FUTURE_SKEW<=age<=MAX_AGE

    def hud_view(self,snapshot,generation,age):
        """The accepted first load only; a replacement preview never leaks.
        
        Called once on Scout's existing publish cadence. No clipboard, new
        network call, custody change or stored account information.
        """
        return self.hud_views(snapshot,generation,age)[0]

    def hud_views(self,snapshot,generation,age):
        """One qualified observation for the legacy cargo frame and paired Controller."""
        scope=self.sync(snapshot,generation,age)
        brief=self.active
        if scope is None or scope!=self.scope or brief is None or self.expired(brief):
            return None,None
        pickup=None
        obs=observed_cargo(snapshot,brief,self.clock())
        # A small and stable ASCII JSON budget, including multi-byte labels.
        def compact(value):
            if len(json.dumps(value,ensure_ascii=True))<=180:return value
            while len(json.dumps(value+"…",ensure_ascii=True))>180:value=value[:-1]
            return value+"…"
        data={"version":1,"copiedAt":brief["copiedAt"],"stage":brief["stage"],
              **{k:compact(brief[k]) for k in ("title","origin","destination","carrier")},
              "stageTotal":brief["stageTotal"],"firstLoadTotal":sum(r["tons"] for r in brief["firstLoad"]),
              "rows":[dict(r) for r in brief["firstLoad"]],"observation":None}
        compare=True
        if brief["version"] == 2:
            data["origin"] = compact("First pickup: " + brief["origin"])
            progress=self.progress.view(snapshot) if self.progress is not None else None
            if progress is not None:
                plan=brief["pickup"]
                # Keep stop allocations separate from the aggregate cargo frame.
                # Never forward the journal stream, ship, owner or a pending preview.
                pickup={"version":1,"copiedAt":brief["copiedAt"],"returnSystem":brief["destination"],
                        "plannedHold":brief["plannedHold"],"total":brief["stageTotal"],
                        **{k:plan[k] for k in ("first","last","operationLoads","ordered")},
                        **{k:progress[k] for k in ("status","at","acceptanceAmbiguous")},
                        "stops":[{"station":stop["station"],"system":stop["system"],
                                  "rows":[{**row,"bought":count} for row,count in zip(stop["rows"],counts)]}
                                 for stop,counts in zip(plan["stops"],progress["counts"])]}
                if len(json.dumps(pickup,ensure_ascii=True,separators=(",",":")))>65536:
                    pickup=None
            if progress is not None and progress["status"]=="tracking":
                stop=brief["pickup"]["stops"][progress["next"]]
                data["origin"]=compact("Outstanding pickup: "+stop["station"]+" / "+stop["system"])
                if progress["purchased"]:
                    amounts={}
                    for stop, counts in zip(brief["pickup"]["stops"],progress["counts"]):
                        for row,n in zip(stop["rows"],counts):
                            amounts[row["commodity"]]=amounts.get(row["commodity"],0)+row["tons"]-n
                    data["rows"]=[{"commodity":r["commodity"],"tons":amounts[r["commodity"]]}
                                  for r in brief["firstLoad"] if amounts[r["commodity"]]>0]
                    data["firstLoadTotal"]=progress["remaining"]
                    data["title"]=compact("Outstanding "+str(progress["remaining"])+" t · "+brief["title"])
            elif progress is not None and progress["status"]=="complete":
                data["origin"]=compact("Purchases recorded; verify cargo and return")
                data["title"]=compact("Pickups recorded · "+brief["title"])
                compare=False
            elif progress is not None and progress["status"] in ("review","waiting"):
                data["origin"]=compact("Pickup tracking paused — see Scout")
                compare=False
        if compare and obs["status"]=="observed":
            physical={r["commodity"]:r["physical"] for r in obs["rows"]}
            data["observation"]={k:obs[k] for k in ("used","capacity","free","statusAt")}
            for row in data["rows"]:row["aboard"]=physical[row["commodity"]]
        flight=data if len(json.dumps(data,ensure_ascii=True,separators=(",",":")))<=4096 else None
        return flight,pickup

    def view(self,snapshot,generation,age):
        scope=self.sync(snapshot,generation,age)
        value={"status":"ready" if scope else "waiting","canImport":scope is not None,
               "hasActive":self.active is not None,"hasPreview":self.pending is not None,
               "revision":self.revision,"message":self.message}
        if scope is not None and scope==self.scope:
            value["storageStatus"]=("blocked" if self.storage_blocked else "pending" if self.dirty else
                                     "saved" if self.store is not None and self.active is not None else
                                     "ready" if self.store is not None else "memory")
            value["matchingRefresh"]=bool(self.pending is not None and matching_load(self.active,self.pending)
                                          and self.progress is not None)
        if scope is None or self.scope!=scope:
            return value
        brief=self.pending if self.pending is not None else self.active
        if brief is None:
            return value
        stale=self.expired(brief)
        value.update(brief=brief,preview=self.pending is not None,stale=stale,
                     observation={"status":"preview" if self.pending is not None else "brief_expired" if stale else "waiting"})
        if self.pending is None:
            if not stale:
                value["observation"]=observed_cargo(snapshot,brief,self.clock())
            if self.progress is not None and (not stale or self.store is not None):
                value["progress"]=self.progress.view(snapshot)
                if stale:
                    value["progress"].update(status="expired",canResume=False,at=None)
        return value
