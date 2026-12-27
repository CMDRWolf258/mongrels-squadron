"""Opt-in live ship telemetry for the existing owner-only Scout Link endpoint.

Unlike activity events, telemetry is a replaceable, expiring observation.
Never queue historical samples, never submit without the live reporting owner.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from threading import Event
import json
import math
import time

from inventory import stamp
from navigation_observation import label
from dev_bridge import project
from hud_observation import dashboard_projection,SRV_HULLS,mapping,off_ship_status_context

INTERVAL=60
FAILURE_INTERVAL=120

def number(value,low,high):
    return value if type(value) in (int,float) and low<=value<=high and math.isfinite(value) else None

# These messages contain no raw journal values or credentials.
WAIT_REASONS={
    "journal":"Waiting for the qualified current journal.",
    "ship":"Waiting for the current ship's Loadout and system.",
    "cargo":"Waiting for the current main ship's cargo weight.",
    "status":"Waiting for fresh main-ship fuel and cargo status.",
    "range":"Waiting for a verified current jump range and fuel capacity.",
    "model":"Waiting for verified FSD and fuel-scoop loadout details.",
    "srv":"Sharing enabled; main-ship readings paused during surface vehicle operations.",
    "on_foot":"Sharing enabled; main-ship readings paused during on-foot operations.",
    "other_vehicle":"Sharing enabled; main-ship readings paused while using another vehicle.",
}

VEHICLE_CONTEXTS=frozenset(("srv","on_foot","other_vehicle"))

def qualified(snapshot,commander):
    if (not isinstance(snapshot,dict) or snapshot.get("hudCompatibilityReady") is not True
            or snapshot.get("status")!="observed" or snapshot.get("unread") is not False):
        return False
    obs=mapping(snapshot.get("observation"))
    owner=obs.get("commander")
    return (isinstance(owner,str) and bool(owner) and isinstance(commander,str)
            and owner[:256].casefold()==commander.casefold() and not obs.get("shutdown_observed"))

def vehicle_context(snapshot,now):
    """Off-ship evidence is a hold, never authorization or fresh ship data.

    Journal transitions take precedence over transient UI/Status flags.
    A last observed off-ship Status may still block an upload after it ages;
    it must belong to the current session and follow its transition fence.
    It never authorizes publication, even if the system map omits vehicle bits.
    """
    hud=mapping(snapshot.get("hudObservation"))
    context=hud.get("shipLinkContext")
    if isinstance(context,str) and context in VEHICLE_CONTEXTS:return context
    inv=mapping(snapshot.get("inventory"))
    if str(mapping(inv.get("ship")).get("type") or "").casefold() in SRV_HULLS or inv.get("inSrv") is True:
        return "srv"
    return off_ship_status_context(snapshot.get("dashboard"),hud,now)

def evaluate(snapshot,commander,now=None):
    now=now or datetime.now(timezone.utc)
    if not qualified(snapshot,commander):
        return None,"journal"
    context=vehicle_context(snapshot,now)
    if context:return None,context
    dev=project(snapshot)
    ship=dict(dev["ship"])
    inv=snapshot.get("inventory") or {}
    raw=inv.get("ship") or {}
    nav=dev["navigationObservation"]["system"]
    if (not nav or not nav.get("name") or not ship["name"] or ship["shipId"] is None
            or raw.get("source")!="Loadout"):
        return None,"ship"
    # Status reports total ship cargo, even with an empty hold or no Cargo
    # event/commodity manifest. Keep this projection private to Scout Link.
    status=dashboard_projection(snapshot,ship,None,now=now)
    if not status or status.get("fuelMain") is None:
        return None,"status"
    weight=status.get("cargo")
    capacity=raw.get("CargoCapacity")
    if type(weight) is not int or type(capacity) is not int or not 0<=weight<=capacity<=100000:
        return None,"cargo"
    cargo={"used":weight,"updatedAt":status["timestamp"]}
    status=dashboard_projection(snapshot,ship,cargo,now=now)
    observed=stamp(status.get("timestamp"))
    arrival=stamp(nav.get("observedAt"))
    if (observed is None or arrival is None or arrival>observed
            or not 0<=(now-observed).total_seconds()<=30):
        return None,"status"
    fields={"currentJumpRange":number(ship.get("currentJumpRange"),0.001,1000),
        "fuel":number(status.get("fuelMain"),0,2000),
        "fuelCapacity":number(ship.get("fuelCapacity"),0.001,2000),
        "fuelReserveCapacity":number(ship.get("fuelReserveCapacity"),0,2000),
        "cargo":number(cargo["used"],0,100000),
        "unladenMass":number(ship.get("unladenMass"),0.001,100000)}
    if any(v is None for v in fields.values()) or type(fields["cargo"]) is not int:
        return None,"range"
    model=raw.get("jumpModel") or {}
    kind=model.get("kind")
    if kind not in ("standard","sco","mkii"):
        return None,"model"
    model_fields={k:number(model.get(k),a,b) for k,a,b in (
        ("optimalMass",1,1000000),("maxFuelPerJump",.01,1000),("ratingConstant",.001,1000),
        ("powerConstant",.001,10),("guardianBoost",0,50))}
    if any(v is None for v in model_fields.values()):
        return None,"model"
    scoop=ship.get("fuelScoopInstalled")
    if type(scoop) is not bool:
        return None,"model"
    return {"version":1,"observedAt":observed.isoformat(),"system":label(nav["name"]),
            "ship":label(ship["name"]),"shipType":label(ship["type"]),**fields,
            "fuelScoopInstalled":scoop,"jumpModel":{"kind":kind,**model_fields}},None

def payload(snapshot,commander,now=None):
    return evaluate(snapshot,commander,now)[0]

class TelemetryPublisher:
    """Single in-flight current snapshot; shutdown joins before owner release."""
    def __init__(self,transport,*,clock=time.monotonic):
        self.transport=transport
        self.clock=clock
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutShipLink")
        self.future=None
        self.stop=Event()
        self.next_at=0
        self.last_observed=None
        self.pending=None
        self.confirmed=None
        self.status="waiting_for_current_ship"
        self.waiting_reason="journal"
        self.vehicle_context=None
        self.resume_pending=False
        self.last_stored_at=None
        self.closed=False

    def tick(self,snapshot):
        if self.closed or self.stop.is_set():
            return
        now=self.clock()
        wall=datetime.now(timezone.utc)
        # Track mode every poll, independently of the upload cadence or an
        # in-flight network request. Never make surface sharing depend on it.
        self.vehicle_context=vehicle_context(snapshot,wall) if qualified(snapshot,self.transport.commander) else None
        if self.vehicle_context:self.resume_pending=True
        if self.future is not None:
            if not self.future.done():
                return
            try:
                self.status=self.future.result()
            except Exception:
                self.status="telemetry_unavailable"
            self.future=None
            self.confirmed=self.pending if self.status=="stored" else None
            if self.confirmed:self.last_stored_at=self.confirmed["observedAt"]
            self.pending=None
            self.next_at=now+(INTERVAL if self.status in ("stored","older_observation") else FAILURE_INTERVAL)
        if self.vehicle_context or now<self.next_at:
            return
        data,self.waiting_reason=evaluate(snapshot,self.transport.commander,wall)
        if data is None:
            self.status="waiting_for_current_ship"
            return
        if data["observedAt"]==self.last_observed:
            return
        self.last_observed=data["observedAt"]
        self.resume_pending=False
        self.status="sending"
        self.pending=data
        self.future=self.executor.submit(self._send,data)

    def _send(self,data):
        if self.stop.is_set():
            return "stopped"
        return self.transport.ship_snapshot(json.dumps(data,ensure_ascii=True,allow_nan=False,
            separators=(",",":")).encode("ascii"),stop=self.stop)

    def close(self):
        if not self.closed:
            self.closed=True
            self.stop.set()
            self.executor.shutdown(wait=True,cancel_futures=True)
            self.future=None
            self.pending=self.confirmed=None
            self.vehicle_context=self.last_stored_at=None
            self.resume_pending=False
            self.status="stopped"
