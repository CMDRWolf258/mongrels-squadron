"""Fixed-origin, owner-authorized Route Director controls.

Read-only and explicit carrier plan previews may use the protected standalone
credential after owner/commander/admin verification. Ship navigation actions
still require the armed reporting owner and telemetry gates. No automatic
activation, retries of writes, or credentials in local responses.
"""
import http.client
import json
import re
import ssl
from threading import Lock,Event
from urllib.parse import urlencode
from hashlib import sha256

from website_credentials import CredentialStore
from website_identity import HOST,PATH,MAX_RESPONSE,_get,identity_record,valid_token,website_tls_context
from hud_navigation import ROUTE_ID,number
from navigation_observation import label
from inventory import stamp

ENDPOINT="/api/hud/route"
LIMIT=512*1024

def fail(reason):
    return {"ok":False,"error":reason}

def normalize_request(value):
    if not isinstance(value,dict):
        return None
    action=value.get("action")
    ident=value.get("routeId","")
    if action not in ("read","plot","check","start","stop","copy","complete") or not isinstance(ident,str) or (ident and not ROUTE_ID.fullmatch(ident)):
        return None
    if action in ("check","start","complete") and not ident:
        return None
    result={"action":action,"routeId":ident}
    if action=="copy":
        expected=value.get("copyContext")
        if not isinstance(expected,dict) or set(expected)!={"sessionId","routeId","activatedAt","waypointIndex","nextSystem","commander","shipId","ship"}:
            return None
        if type(expected["waypointIndex"]) is not int or not 0<=expected["waypointIndex"]<512:
            return None
        if not all(isinstance(expected[k],str) and len(expected[k])<=180 for k in expected if k!="waypointIndex"):
            return None
        result["copyContext"]=expected
    if action=="complete":
        ship,system=label(value.get("ship")),label(value.get("system"))
        activated=value.get("activatedAt")
        if not ship or not system or stamp(activated) is None:
            return None
        result.update(ship=ship,system=system,activatedAt=activated)
    if action=="check":
        # The existing HUD sends the selected carrier system pair with CHECK;
        # ship job checks carry empty system fields. Do not change the HUD
        # contract or allow a bare ID to bypass the ship handoff.
        source=label(value.get("source"))
        destination=label(value.get("destination"))
        if source or destination:
            if not 2<=len(source)<=140 or not 2<=len(destination)<=140:
                return None
            result.update(mode="carrier",source=source,destination=destination)
    if action!="plot":
        return result
    mode=value.get("mode","neutron")
    destination=label(value.get("destination"))
    efficiency=value.get("efficiency",60)
    if mode not in ("neutron","galaxy","carrier") or not 2<=len(destination)<=140 or type(efficiency) is not int or not 25<=efficiency<=100:
        return None
    result.update(mode=mode,destination=destination,efficiency=efficiency)
    if mode=="carrier":
        source=label(value.get("source"))
        if not 2<=len(source)<=140 or type(value.get("determineTritium",True)) is not bool:
            return None
        result.update(source=source,determineTritium=value.get("determineTritium",True))
        for key,maximum in (("usedCapacity",25000),("tankFuel",1000),("storedTritium",25000)):
            n=value.get(key)
            if type(n) is not int or not 0<=n<=maximum:
                return None
            result[key]=n
    return result

def carrier_preview(command):
    return (command.get("mode")=="carrier" and command.get("action") in ("plot","check")
            and all(isinstance(command.get(k),str) and 2<=len(command[k])<=140 for k in ("source","destination")))


def response_projection(data,depth=0):
    """Existing route UI fields only; reject unknown nested objects and secrets."""
    if not isinstance(data,dict) or depth>2:
        raise ValueError("route response")
    out={}
    for key in ("id","routeId","status","routeType","ship","source","destination","createdAt","finishedAt","activatedAt","completedAt","system","id64","sourceId64","destinationId64"):
        val=data.get(key)
        if isinstance(val,str) and 0<len(val)<=150 and not any(ord(c)<32 for c in val) and "mscout_" not in val:
            out[key]=val
    for key in ("ok","active","completed","autoCopy","neutron","scoopable","fuelStop","mustRestock","hasIcyRing","pristine","determineTritium"):
        if type(data.get(key)) is bool:
            out[key]=data[key]
    for key in ("range","efficiency","superchargeMultiplier","departureCargo","departureFuel","fullFuel","usedCapacity","tankFuel","storedTritium",
                "waypointCount","navigationTargetCount","estimatedTotalJumps","fuelStops","totalTritiumUsed","totalDistance","restockStops","departureRestockTritium","plannedRestockTritium","spanshStartingFuel","spanshStoredTritium",
                "distance","distanceToArrival","distanceRemaining","estimatedJumpsFromPrevious","fuelInTank","fuelUsed","restockAmount","tritiumInMarket","ageSeconds"):
        if key in data and data[key] is None:
            out[key]=None
        elif number(data.get(key)) is not None:
            out[key]=data[key]
    for key in ("route","activeRoute","lastCompleted"):
        if key in data:
            out[key]=None if data[key] is None else response_projection(data[key],depth+1)
    if "waypoints" in data:
        rows=data["waypoints"]
        if not isinstance(rows,list) or not 2<=len(rows)<=512:
            raise ValueError("waypoints")
        out["waypoints"]=[response_projection(row,depth+1) for row in rows]
        if any(not row.get("system") for row in out["waypoints"]):
            raise ValueError("waypoints")
    return out

def route_request(root,commander,command,authority,*,guard,store_factory=CredentialStore,
                  connection_factory=http.client.HTTPSConnection):
    action=command["action"]
    token,state=store_factory(root).load()
    if state!="loaded" or not valid_token(token):
        return fail("scout_token_missing")
    status,data=_get(token,PATH,MAX_RESPONSE,connection_factory=connection_factory)
    identity=identity_record(data)
    if (status.get("status")!="ok" or not identity or identity[1].casefold()!=commander.casefold()
            or data.get("access")!="site_admin"):
        return fail("site_admin_required")
    from live_reporting import LIVE_RELEASE_ENABLED
    writes=action!="read"
    preview=carrier_preview(command)
    if writes and (not LIVE_RELEASE_ENABLED or (not preview and authority!=sha256(token.encode("ascii")).hexdigest())):
        return fail("route_reporting_handoff_required")
    # A manually specified carrier plan is an isolated server-side preview
    # job, not live ship navigation or reporting. Verify the same protected
    # owner credential around the request even when the live reporter is off.
    def current():
        if not guard():
            return False
        if preview:
            saved,saved_state=store_factory(root).load()
            return saved_state=="loaded" and saved==token
        return True
    if not current():
        return fail("route_context_changed")
    path=ENDPOINT
    body=None
    if action=="read":
        if command["routeId"]:
            path+="?"+urlencode({"routeId":command["routeId"]})
    else:
        body=json.dumps(command,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    conn=None
    attempted=False
    try:
        # Carrier plotting first resolves two systems (parallel, up to 12s)
        # then submits to Spansh (up to 15s). Checking may also spend time
        # waiting for Spansh and persisting the result. Do not time out the
        # inner layer before the website's bounded operation can finish.
        timeout=40 if action in ("plot","check") else 12
        conn=connection_factory(HOST,443,timeout=timeout,context=website_tls_context())
        conn.connect()
        if not current():
            return fail("route_context_changed")
        attempted=True
        conn.request("POST" if writes else "GET",path,body=body,headers={
            "Authorization":"Bearer "+token,"Accept":"application/json","Content-Type":"application/json",
            "Cache-Control":"no-store","Connection":"close"})
        reply=conn.getresponse()
        if reply.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
            return fail("route_outcome_unknown" if writes else "route_unavailable")
        raw=reply.read(LIMIT+1)
        if len(raw)>LIMIT:
            return fail("route_outcome_unknown" if writes else "route_unavailable")
        value=json.loads(raw)
        if not isinstance(value,dict):
            return fail("route_outcome_unknown" if writes else "route_unavailable")
        if not current():
            return fail("route_outcome_unknown" if writes else "route_context_changed")
        if reply.status>=500 and writes:
            return fail("route_outcome_unknown")
        if reply.status!=200 or value.get("ok") is not True:
            error=value.get("error")
            return fail(error if isinstance(error,str) and re.fullmatch(r"[a-z0-9_]{1,80}",error) else "route_unavailable")
        projected=response_projection(value)
        if preview and (projected.get("routeType")!="fleet_carrier"
                or any(str(projected.get(key,"")).strip().casefold()!=command[key].strip().casefold()
                       for key in ("source","destination"))
                or (action=="check" and projected.get("id")!=command["routeId"])):
            return fail("carrier_route_system_mismatch")
        return projected
    except ssl.SSLError:
        return fail("route_outcome_unknown" if writes and attempted else "route_tls_failed")
    except (OSError,http.client.HTTPException):
        return fail("route_outcome_unknown" if writes and attempted else "route_connection_unavailable")
    except (ValueError,TypeError,RecursionError):
        return fail("route_outcome_unknown" if writes and attempted else "route_unavailable")
    finally:
        if conn is not None:
            conn.close()

class RouteControls:
    def __init__(self,root,*,requester=route_request):
        self.root=root
        self.requester=requester
        self.lock=Lock()
        self.stop=Event()

    def request(self,commander,command,authority,guard):
        if self.stop.is_set() or not self.lock.acquire(blocking=False):
            return fail("route_command_busy")
        try:
            return self.requester(self.root,commander,command,authority,
                guard=lambda:not self.stop.is_set() and guard())
        finally:
            self.lock.release()

    def close(self):
        self.stop.set()
        with self.lock:
            pass
