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
from urllib.parse import urlsplit,parse_qs
from collections import deque
from hud_observation import dashboard_projection,MAX_EVENTS
from mission_observation import merged_requirements,cargo_needs

from dev_bridge import LocalServer,project
from inventory import stamp
from inventory_comparison import quantity,commodity_key
from navigation_observation import label
from hud_navigation import NavigationRuntime
from hud_exploration import exploration_state

PORT=43857
MAX_AGE=5
MAX_BODY=3*1024*1024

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
    hud=snapshot.get("hudObservation") or {}
    if isinstance(hud.get("station"),dict):
        station=dict(hud["station"])
    elif station:
        station["marketId"]=station.pop("market",None)
    status=dashboard_projection(snapshot,ship,cargo)
    if status is not None:
        ship["shieldsUp"]=status.get("shieldsUp")
        status["systemAddress"]=system["address"]
    return {"source":"standalone-scout-hud-compatibility","sessionId":session,
            "bridgeVersion":1,"pluginVersion":"","commander":dev["commander"],
            "updatedAt":dev["observedAt"],"system":{"name":system["name"],"address":system["address"],
            "starPos":system["coordinates"]},"ship":ship,"cargo":cargo,"station":station,
            "status":status,"siteFeed":None,"navigation":None,"exploration":exploration_state(snapshot,system),
            "missionIntelligence":snapshot.get("missionIntelligence"),
            "ownerCarrier":hud.get("ownerCarrier"),"docking":hud.get("docking"),
            "supercruise":hud.get("supercruise"),
            "siteFeedStatus":{"ok":False,"error":"not_implemented"},
            "reportingEnabled":False,"compatibilityPartial":True,
            "supportedCapabilities":["system","ship","cargo","station","events","dashboard"],
            "unsupportedCapabilities":["combatTarget","siteFeed","navigationControl","missionSync","raven","mining","explorationControl"]}

class ExclusiveServer(LocalServer):
    allow_reuse_address=False
    allow_reuse_port=False

    def server_bind(self):
        if sys.platform=="win32":
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

class HudBridge:
    def __init__(self,port=PORT,*,clock=time.monotonic,preferences_root=None,raven_enabled=False):
        self.port=port
        self.clock=clock
        self.session=secrets.token_hex(16)
        self.lock=threading.Lock()
        self.state=None
        self.published=None
        self.server=None
        self.thread=None
        self.reader_epoch=None
        self.reader_cursor=0
        self.event_base=0
        self.events=deque(maxlen=MAX_EVENTS)
        self.latest_seq=0
        self.navigation=NavigationRuntime()
        self.feed_worker=None
        self.mission_worker=None
        self.raven=None
        if raven_enabled and preferences_root is not None:
            from raven_runtime import RavenRuntime
            self.raven=RavenRuntime(preferences_root,clock=clock)
        if preferences_root is not None:
            from hud_website_feed import HudFeedWorker,fetch_mission_requirements,MISSION_REFRESH_SECONDS
            self.feed_worker=HudFeedWorker(preferences_root)
            self.mission_worker=HudFeedWorker(preferences_root,fetcher=fetch_mission_requirements,
                refresh_seconds=MISSION_REFRESH_SECONDS,expiry_seconds=600)

    def publish(self,snapshot):
        try:
            state=project_state(snapshot,self.session)
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
            state=None
        with self.lock:
            hud=(snapshot or {}).get("hudObservation") or {}
            epoch=hud.get("epoch")
            latest=hud.get("latest")
            if isinstance(epoch,str) and type(latest) is int and latest>=0:
                if self.reader_epoch!=epoch or latest<self.reader_cursor:
                    # Never replay observations made before enabling this bridge
                    # or from a different reader/commander session.
                    if self.reader_epoch is not None:
                        self.session=secrets.token_hex(16)
                    self.reader_epoch=epoch
                    self.reader_cursor=self.event_base=latest
                    self.events.clear()
                    self.latest_seq=0
                elif state is not None:
                    for event in hud.get("events",[]):
                        seq=event.get("readerSeq")
                        if type(seq) is int and self.reader_cursor<seq<=latest:
                            self.events.append({k:v for k,v in event.items() if k!="readerSeq"} |
                                {"seq":seq-self.event_base,"sessionId":self.session})
                            self.reader_cursor=seq
                    self.latest_seq=latest-self.event_base
                    self.reader_cursor=latest
            if state is not None:
                state["sessionId"]=self.session
                state["seq"]=self.latest_seq
                if self.events:
                    last=self.events[-1]
                    state["lastEvent"]={k:last[k] for k in ("type","journalEvent","timestamp","seq")}
            if self.feed_worker is not None:
                scope=(self.session,state["commander"]) if state is not None else None
                self.feed_worker.tick(scope)
                if state is not None:
                    state["siteFeed"],state["siteFeedStatus"]=self.feed_worker.view()
                    if state["siteFeed"] is not None:
                        state["supportedCapabilities"].append("siteFeed")
                        state["unsupportedCapabilities"].remove("siteFeed")
            local=(snapshot or {}).get("cargoMissions") or {}
            remote=[]
            mission_status={"ok":False,"error":"local_only"}
            if self.mission_worker is not None:
                # Remote requirements need a current, complete Frontier board.
                active=local.get("activeIds")
                scope=(self.session,state["commander"]) if state is not None and isinstance(active,list) and active else None
                self.mission_worker.tick(scope)
                if scope is not None:
                    cached,mission_status=self.mission_worker.view()
                    if cached is not None:
                        remote=cached["missions"]
            if state is not None:
                state["missionSyncStatus"]={**mission_status,"writeEnabled":False}
                if isinstance(local,dict):
                    state["supportedCapabilities"].append("missionIntelligence")
                    requirements=merged_requirements(local,remote)
                    if state["cargo"] is not None:
                        inventory=(snapshot.get("inventory") or {}).get("cargo") or {}
                        state["cargo"]["missionNeeds"]=cargo_needs(requirements,inventory.get("items",[]))
                if mission_status.get("ok"):
                    state["supportedCapabilities"].append("missionSyncRead")
            if state is not None:
                state["navigation"]=self.navigation.publish(state,snapshot)
                if state["navigation"] is not None:
                    state["supportedCapabilities"].append("navigationRead")
                if state["exploration"] is not None:
                    state["supportedCapabilities"].append("explorationRead")
                    state["explorationStatus"]={"ok":True,"historicalOnly":True,"coverage":"bounded_replay"}
                else:
                    state["explorationStatus"]={"ok":False,"error":"local_surveyor_unavailable"}
            else:
                # A missing reader snapshot can conceal an identity transition.
                # Require a fresh observed waypoint after recovery.
                self.navigation.clear()
            if self.raven is not None:
                scope=(self.session,state["commander"]) if state is not None else None
                raven=self.raven.publish(scope,snapshot,state)
                if state is not None:
                    state["colonization"]=raven
                    state["supportedCapabilities"].append("ravenRead")
            self.state=state
            self.published=self.clock()

    def activate_raven_reporting(self,key,*,confirmed=False):
        with self.lock:
            if self.raven is None or self.state is None or self.published is None or not 0<=self.clock()-self.published<=MAX_AGE:
                raise PermissionError("Raven or current journal unavailable")
            self.raven.activate_reporting(key,confirmed=confirmed)

    def stop_raven_reporting(self):
        with self.lock:
            if self.raven is not None:
                self.raven.stop_reporting()

    def mission_restore(self):
        # Called on the GUI thread; the journal worker receives a detached
        # owner/reader-scoped snapshot, never a live shared mission object.
        if self.mission_worker is None or self.state is None:
            return None
        cached,status=self.mission_worker.view()
        if cached is None or not status.get("ok"):
            return None
        return {"epoch":self.reader_epoch,"commander":self.state["commander"],
                "ownerKey":cached.get("ownerKey"),"missions":[dict(row) for row in cached["missions"]]}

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

            def local_client(self):
                return (self.headers.get_all("Host")==["127.0.0.1:"+str(self.server.server_port)]
                        and self.headers.get("Origin") is None
                        and self.headers.get("Sec-Fetch-Site") in (None,"none"))

            def do_GET(self):
                if not self.local_client():
                    return self.reply(403,{"ok":False,"error":"local_client_required"})
                path=urlsplit(self.path)
                if path.path not in ("/v1/state","/v1/events"):
                    return self.reply(501,{"ok":False,"error":"standalone_capability_unavailable"})
                with owner.lock:
                    state=owner.state
                    age=owner.clock()-owner.published if owner.published is not None else None
                    if path.path=="/v1/events" and state is not None:
                        try:
                            query=parse_qs(path.query,strict_parsing=True,max_num_fields=2)
                            raw=query.get("after",["0"])
                            if len(raw)!=1 or not re.fullmatch(r"[0-9]{1,15}",raw[0]):
                                raise ValueError("cursor")
                            after=int(raw[0])
                            if after>owner.latest_seq:
                                raise ValueError("cursor")
                            state={"sessionId":owner.session,"after":after,"latestSeq":owner.latest_seq,
                                   "events":[e for e in owner.events if e["seq"]>after]}
                        except ValueError:
                            return self.reply(400,{"ok":False,"error":"invalid_event_cursor"})
                if state is None or age is None or not 0<=age<=MAX_AGE:
                    return self.reply(503,{"ok":False,"error":"standalone_state_unavailable"})
                self.reply(200,state)

            def reject(self):
                self.reply(501,{"ok":False,"error":"standalone_capability_unavailable"})
            def do_POST(self):
                if self.path!="/v1/colonization/control" or owner.raven is None:
                    return self.reject()
                if not self.local_client() or self.headers.get_all("X-Mongrel-HUD-Raven-Action")!=["1"]:
                    return self.reply(403,{"ok":False,"error":"local_client_required"})
                try:
                    lengths=self.headers.get_all("Content-Length")
                    if (not lengths or len(lengths)!=1 or not re.fullmatch(r"[0-9]{1,5}",lengths[0])
                            or self.headers.get("Transfer-Encoding") is not None
                            or self.headers.get("Content-Type","").split(";")[0].strip().lower()!="application/json"):
                        raise ValueError("invalid request")
                    length=int(lengths[0])
                    if not 0<length<=16384:
                        raise ValueError("invalid request")
                    self.connection.settimeout(2)
                    body=json.loads(self.rfile.read(length))
                    with owner.lock:
                        if (owner.state is None or owner.published is None
                                or not 0<=owner.clock()-owner.published<=MAX_AGE):
                            return self.reply(503,{"ok":False,"error":"standalone_state_unavailable"})
                        result=owner.raven.control(body)
                    self.reply(200,result)
                except (ValueError,TypeError,UnicodeError,RecursionError,OSError):
                    self.reply(400,{"ok":False,"error":"invalid_raven_control"})

            do_PUT=do_PATCH=do_DELETE=do_OPTIONS=reject

        self.server=ExclusiveServer(("127.0.0.1",self.port),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,
            kwargs={"poll_interval":0.2},name="ScoutHudCompatibility",daemon=True)
        self.thread.start()
        return "http://127.0.0.1:"+str(self.server.server_port)

    def close(self):
        if self.raven is not None:
            self.raven.close()
            self.raven=None
        if self.mission_worker is not None:
            self.mission_worker.close()
            self.mission_worker=None
        if self.feed_worker is not None:
            self.feed_worker.close()
            self.feed_worker=None
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(3)
            self.server=self.thread=None
        with self.lock:
            self.state=self.published=None
