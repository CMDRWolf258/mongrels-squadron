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
from hud_observation import dashboard_projection

INTERVAL=60
FAILURE_INTERVAL=120

def number(value,low,high):
    return value if type(value) in (int,float) and low<=value<=high and math.isfinite(value) else None

# These messages contain no raw journal values or credentials.
WAIT_REASONS={
    "journal":"Waiting for the qualified current journal.",
    "ship":"Waiting for the current ship's Loadout and system.",
    "cargo":"Waiting for the current ship's cargo manifest.",
    "status":"Waiting for fresh main-ship fuel and cargo status.",
    "range":"Waiting for a verified current jump range and fuel capacity.",
    "model":"Waiting for verified FSD and fuel-scoop loadout details.",
}

def evaluate(snapshot,commander,now=None):
    now=now or datetime.now(timezone.utc)
    if (not isinstance(snapshot,dict) or snapshot.get("hudCompatibilityReady") is not True
            or snapshot.get("status")!="observed" or snapshot.get("unread") is not False):
        return None,"journal"
    dev=project(snapshot)
    if dev["shutdownObserved"] or dev["commander"].casefold()!=commander.casefold():
        return None,"journal"
    ship=dict(dev["ship"])
    inv=snapshot.get("inventory") or {}
    raw=inv.get("ship") or {}
    nav=dev["navigationObservation"]["system"]
    if (not nav or not nav.get("name") or not ship["name"] or ship["shipId"] is None
            or raw.get("source")!="Loadout"):
        return None,"ship"
    if inv.get("cargoAwaitingSidecar"):
        return None,"cargo"
    if dev["cargoCount"] is not None:
        cargo={"used":dev["cargoCount"],"updatedAt":dev["cargoObservedAt"]}
    elif type(raw.get("CargoCapacity")) is int and raw["CargoCapacity"]==0 and inv.get("cargo") is None:
        # A Loadout with no cargo racks can legitimately have no Cargo event
        # after ShipyardSwap. Zero capacity proves an empty hold only when
        # the same current Status independently reports zero. This projection
        # is private to owner telemetry; don't invent a journal manifest.
        cargo={"used":0,"updatedAt":raw.get("timestamp")}
    else:
        return None,"cargo"
    status=dashboard_projection(snapshot,ship,cargo,now=now)
    if not status or status.get("cargo")!=cargo["used"]:
        return None,"status"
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
        self.closed=False

    def tick(self,snapshot):
        if self.closed or self.stop.is_set():
            return
        now=self.clock()
        if self.future is not None:
            if not self.future.done():
                return
            try:
                self.status=self.future.result()
            except Exception:
                self.status="telemetry_unavailable"
            self.future=None
            self.confirmed=self.pending if self.status=="stored" else None
            self.pending=None
            self.next_at=now+(INTERVAL if self.status in ("stored","older_observation") else FAILURE_INTERVAL)
        if now<self.next_at:
            return
        data,self.waiting_reason=evaluate(snapshot,self.transport.commander)
        if data is None:
            self.status="waiting_for_current_ship"
            return
        if data["observedAt"]==self.last_observed:
            return
        self.last_observed=data["observedAt"]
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
            self.status="stopped"
