"""Explicit local-only bridge for the existing HUD's core state contract.

This is not the full EDMC plugin replacement. Unsupported routes fail closed.
The old bridge port is exclusively owned; no forwarding to EDMC or website.
"""
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler
import json
import re
import secrets
import socket
import sys
import threading
import time

from dev_bridge import LocalServer,project
from inventory import stamp
from inventory_comparison import quantity,commodity_key
from navigation_observation import label

PORT=43857
MAX_AGE=5
MAX_BODY=256*1024

def ship_type(value):
    value=label(value)
    if value.casefold()=="mediumsmuggler01":
        return "Copperhead"
    if re.sub(r"[^a-z0-9]","",value.casefold())=="anacondamkii":
        return "Anaconda Mk II"
    return value

def project_state(snapshot,session):
    if (not isinstance(snapshot,dict) or snapshot.get("status")!="observed"
            or snapshot.get("unread") is not False or snapshot.get("hudCompatibilityReady") is not True):
        return None
    dev=project(snapshot)
    nav=dev["navigationObservation"]
    system=nav["system"]
    if not dev["commander"] or dev["shutdownObserved"] or not system:
        return None
    observed=stamp(dev["observedAt"])
    if observed is None or observed>datetime.now(timezone.utc):
        return None
    ship=dict(dev["ship"])
    ship["type"]=ship_type(ship["type"])
    ship["timestamp"]=ship.pop("observedAt")
    ship.pop("source",None)
    # Dashboard identity is not independently verified. Do not advertise
    # conditional fuel estimates as current flight or route authority.
    inventory=snapshot.get("inventory") or {}
    raw=inventory.get("cargo")
    cargo=None
    if isinstance(raw,dict) and not inventory.get("cargoAwaitingSidecar"):
        totals=dev["cargoTotals"]
        used=dev["cargoCount"]
        capacity=ship["cargoCapacity"]
        if totals is not None and used is not None:
            # Preserve explicit stolen counts. Unknown breakdowns remain absent.
            items=[]
            stolen=[]
            limpets=0
            valid=True
            for row in raw.get("items",[]):
                name=label(row.get("name"))
                count=quantity(row.get("count"))
                theft=quantity(row.get("stolen",0))
                if not name or count is None or theft is None or theft>count:
                    valid=False
                    break
                key=commodity_key(name)
                if theft:
                    stolen.append({"name":name,"key":key,"count":theft})
                clean=count-theft
                if key=="drones":
                    limpets+=clean
                elif clean:
                    items.append({"name":name,"key":key,"count":clean})
            if valid:
                cargo={"vessel":"Ship","used":used,"capacity":capacity,
                    "free":capacity-used if capacity is not None and capacity>=used else None,
                    "items":items,"stolenItems":stolen,"limpets":limpets,
                    "updatedAt":dev["cargoObservedAt"]}
    station=snapshot.get("hudObservedStation")
    if not isinstance(station,dict):
        station=None
    else:
        station={k:station[k] for k in ("name","type","faction","market") if k in station}
        if not label(station.get("name")):
            station=None
    return {"source":"standalone-scout-hud-compatibility","sessionId":session,
            "bridgeVersion":1,"pluginVersion":"","commander":dev["commander"],
            "updatedAt":dev["observedAt"],"system":{"name":system["name"],"address":system["address"],
            "starPos":system["coordinates"]},"ship":ship,"cargo":cargo,"station":station,
            "status":None,"siteFeed":None,"navigation":None,"exploration":None,
            "siteFeedStatus":{"ok":False,"error":"not_implemented"},
            "reportingEnabled":False,"compatibilityPartial":True,
            "supportedCapabilities":["system","ship","cargo","station"],
            "unsupportedCapabilities":["events","dashboard","siteFeed","navigationControl","missionSync","raven","mining","explorationControl"]}

class ExclusiveServer(LocalServer):
    allow_reuse_address=False
    allow_reuse_port=False

    def server_bind(self):
        if sys.platform=="win32":
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

class HudBridge:
    def __init__(self,port=PORT,*,clock=time.monotonic):
        self.port=port
        self.clock=clock
        self.session=secrets.token_hex(16)
        self.lock=threading.Lock()
        self.state=None
        self.published=None
        self.server=None
        self.thread=None

    def publish(self,snapshot):
        try:
            state=project_state(snapshot,self.session)
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
            state=None
        with self.lock:
            self.state=state
            self.published=self.clock()

    def start(self):
        if self.server is not None:
            raise RuntimeError("HUD compatibility already started")
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def reply(self,code,data):
                raw=json.dumps(data,ensure_ascii=True,allow_nan=False).encode("ascii")
                if len(raw)>MAX_BODY:
                    code,raw=503,b'{"ok":false,"error":"state_too_large"}'
                self.send_response(code)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(raw)))
                self.send_header("Cache-Control","no-store")
                self.send_header("Connection","close")
                self.end_headers()
                self.wfile.write(raw)
                self.close_connection=True

            def do_GET(self):
                if (self.headers.get_all("Host")!=["127.0.0.1:"+str(self.server.server_port)]
                        or self.headers.get("Origin") is not None
                        or self.headers.get("Sec-Fetch-Site") not in (None,"none")):
                    return self.reply(403,{"ok":False,"error":"local_client_required"})
                if self.path!="/v1/state":
                    return self.reply(501,{"ok":False,"error":"standalone_capability_unavailable"})
                with owner.lock:
                    state=owner.state
                    age=owner.clock()-owner.published if owner.published is not None else None
                if state is None or age is None or not 0<=age<=MAX_AGE:
                    return self.reply(503,{"ok":False,"error":"standalone_state_unavailable"})
                self.reply(200,state)

            def reject(self):
                self.reply(501,{"ok":False,"error":"standalone_capability_unavailable"})
            do_POST=do_PUT=do_PATCH=do_DELETE=do_OPTIONS=reject

        self.server=ExclusiveServer(("127.0.0.1",self.port),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,
            kwargs={"poll_interval":0.2},name="ScoutHudCompatibility",daemon=True)
        self.thread.start()
        return "http://127.0.0.1:"+str(self.server.server_port)

    def close(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(3)
            self.server=self.thread=None
        with self.lock:
            self.state=self.published=None
