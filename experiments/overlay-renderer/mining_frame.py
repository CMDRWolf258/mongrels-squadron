"""Read-only compass projection from a single current Scout snapshot.

Selected record coordinates stay in the producer; only display values leave it.
No settings writes, remote reads, or dependency on legacy canvas rendering.
"""
import math
import re
import hashlib
import secrets
from frame_contract import mapping, label, fresh
from commodity_labels import commodity_display

CENTRAL_ADDRESS = "560820275507"
CENTRAL_SYSTEM = "NGC 2546 Sector UZ-G d10-16"
_MOTION_KEY = secrets.token_bytes(16)

def number(v, low, high):
    return v if type(v) in (int, float) and low <= v <= high and math.isfinite(v) else None

def sanitize_mining_navigation(value,connected):
    row=mapping(value)
    if connected is not True or row.get("status") not in ("queued","active"): return None
    system=label(row.get("systemName"))
    body=label(row.get("body"))
    signal=row.get("signal")
    if not system or not body or type(signal) is not int or not 1<=signal<=999: return None
    if not body.casefold().startswith((system+" ").casefold()):
        if system.casefold()!=CENTRAL_SYSTEM.casefold() or not re.fullmatch(r"[a-z]?\s*\d+(?:\s*[a-z]+)?",body,re.I): return None
        body=system+" "+body
    result={"status":row["status"],"systemName":system,"body":body,"signal":signal}
    commodity=commodity_display(row.get("commodity"))
    if commodity: result["commodity"]=commodity
    return result

def mining_frame(snapshot, *, connected, age, signal=None, location_nav=None, deposit_nav=None):
    available = fresh(connected, age)
    frame = {"schema": 1, "connected": available}
    if not available:
        return frame
    snapshot = mapping(snapshot)
    system = mapping(snapshot.get("system"))
    status = mapping(snapshot.get("surfaceDisplay") if "surfaceDisplay" in snapshot else snapshot.get("status"))
    address = str(system.get("address") or "")
    name = label(system.get("name"))
    body = label(status.get("bodyName"))
    if not re.fullmatch(r"[0-9]{1,20}", address) or int(address) == 0 or not name or not body:
        return frame
    if not body.casefold().startswith((name + " ").casefold()):
        return frame
    central = address == CENTRAL_ADDRESS
    if (str(status.get("systemAddress") or address)!=address
            or central != (name.casefold() == CENTRAL_SYSTEM.casefold())):
        return frame
    mining = {"verifiedBody": True, "body": body, "localOnly": not central}
    frame["mining"] = mining
    if type(signal) is not int or not 1 <= signal <= 1000000:
        return frame
    mining["signal"] = signal
    position = (status.get("hasLatLong") is not False
                and number(status.get("latitude"), -90, 90) is not None
                and number(status.get("longitude"), -180, 180) is not None)
    radius_known=number(status.get("planetRadius"),1,1e10) is not None
    for kind, raw in (("center", location_nav), ("deposit", deposit_nav)):
        nav = mapping(raw)
        target = mapping(nav.get("target"))
        target_name = label(target.get("systemName"))
        target_body = label(target.get("body"))
        target_address = str(target.get("systemAddress") or "")
        if (nav.get("targetType") != kind or type(target.get("signal")) is not int
                or target["signal"] != signal or not target_name or not target_body
                or target_name.casefold() != name.casefold()):
            continue
        if central:
            match = re.fullmatch(r"(\d+)\s*([a-z]*)", body[len(name):].strip(), re.I)
            short = "".join(match.groups()).casefold() if match else None
            if target_address not in ("", address) or target_body.casefold() not in (body.casefold(), short):
                continue
        elif target_address != address or target_body.casefold() != body.casefold():
            continue
        if number(target.get("latitude"), -90, 90) is None or number(target.get("longitude"), -180, 180) is None:
            continue
        result = {}
        mining[kind] = result
        if kind == "deposit" and (commodity:=commodity_display(target.get("commodity"))):
            result["commodity"] = commodity
        if not position:
            continue
        values = {}
        distance = number(nav.get("distance"), 0, 1e10)
        bearing = number(nav.get("bearing"), 0, 360)
        relative = number(nav.get("relative"), -180, 180)
        if distance is not None and radius_known:
            values["distance"] = distance
        if bearing is not None and bearing < 360:
            values["bearing"] = bearing
            if number(status.get("heading"), 0, 360) is not None and relative is not None:
                values["relative"] = relative
        if values:
            result["nav"] = values
    return frame


def body_key(body,system,central):
    """Central archive uses short labels, including 9a vs 9 A."""
    body=label(body)
    if not body or not system:
        return None
    if central:
        suffix=body[len(system):].strip() if body.casefold().startswith((system+" ").casefold()) else body
        match=re.fullmatch(r"(\d+)\s*([a-z]*)",suffix,re.I)
        return "".join(match.groups()).casefold() if match else None
    return body.casefold() if body.casefold().startswith((system+" ").casefold()) else None


def mining_activity(frame,equipment,mode):
    """Manual permission is checked by the caller. Never promote a missing fix."""
    if frame.get("connected") is not True:
        return frame,False
    mining=mapping(frame.get("mining"))
    intent=mapping(frame.get("miningNavigation"))
    has_target=bool(intent or any(isinstance(mining.get(k),dict) for k in ("center","deposit")))
    if has_target:
        frame["miningPresentation"]="active" if any(mapping(mining.get(k)).get("nav") for k in ("center","deposit")) else "waiting"
        return frame,True
    frame.pop("mining",None)
    frame.pop("miningNavigation",None)
    if mode=="automatic" and equipment=="no_hangar":
        return frame,False
    frame["miningPresentation"]="standby"
    return frame,True


def target_projection(snapshot,selection,*,connected,age,browser=False):
    """Calculate both pointers from the same live status, not an earlier draw.

    Browser records are validated/pinned by the HUD; their public rows omit
    systemName/address. Use the scoped envelope, rejecting contradictory
    record metadata. Never calculate a bearing for a different body/system.
    """
    frame={"schema":1,"connected":fresh(connected,age)}
    if not frame["connected"]:
        return frame
    selection=mapping(selection)
    system=mapping(snapshot.get("system"))
    status=mapping(snapshot.get("surfaceDisplay") if "surfaceDisplay" in snapshot else snapshot.get("status"))
    name=label(system.get("name"))
    addr=str(system.get("address") or "")
    wanted_name=label(selection.get("systemName"))
    wanted_addr=str(selection.get("systemAddress") or "")
    signal=selection.get("signal")
    central=addr==CENTRAL_ADDRESS
    wanted_body=body_key(selection.get("body"),wanted_name,wanted_addr==CENTRAL_ADDRESS)
    current_body=body_key(status.get("bodyName"),name,central)
    matched=bool(
        name and wanted_name and name.casefold()==wanted_name.casefold()
        and addr==wanted_addr and re.fullmatch(r"[0-9]{1,20}",addr) and int(addr)>0
        and central==(name.casefold()==CENTRAL_SYSTEM.casefold())
        and str(status.get("systemAddress") or addr)==addr
        and label(status.get("bodyName"))
        and status["bodyName"].casefold().startswith((name+" ").casefold())
        and wanted_body and wanted_body==current_body
        and type(signal) is int and 1<=signal<=999)
    if browser:
        intent=sanitize_mining_navigation({
            **selection,"status":"active" if matched else "queued",
            "commodity":mapping(selection.get("deposit")).get("commodity")},True)
        if intent:
            frame["miningNavigation"]=intent
    if not matched:
        # A pinned selection never borrows another body's pointers.
        if not browser and not selection:
            frame.update(mining_frame(snapshot,connected=connected,age=age))
        return frame
    lat=number(status.get("latitude"),-90,90)
    lon=number(status.get("longitude"),-180,180)
    radius=number(status.get("planetRadius"),1,1e10)
    heading=number(status.get("heading"),0,360)
    navs={}
    for kind in ("center","deposit"):
        row=mapping(selection.get(kind))
        if not row or type(row.get("signal")) is not int or row["signal"]!=signal:
            continue
        if ((row.get("systemName") and (label(row["systemName"]) or "").casefold()!=name.casefold())
                or (row.get("systemAddress") and str(row["systemAddress"])!=addr)
                or body_key(row.get("body"),name,central)!=current_body):
            continue
        target_lat=number(row.get("latitude"),-90,90)
        target_lon=number(row.get("longitude"),-180,180)
        if target_lat is None or target_lon is None:
            continue
        target={"systemName":name,"systemAddress":addr,"body":status["bodyName"],
                "signal":signal,"latitude":target_lat,"longitude":target_lon,
                "commodity":row.get("commodity")}
        nav={"targetType":kind,"target":target}
        if lat is not None and lon is not None and status.get("hasLatLong") is not False:
            p1,p2=math.radians(lat),math.radians(target_lat)
            dlat=p2-p1
            dlon=math.radians(target_lon-lon)
            a=math.sin(dlat/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dlon/2)**2
            central_angle=2*math.asin(math.sqrt(max(0.,min(1.,a))))
            y=math.sin(dlon)*math.cos(p2)
            x=math.cos(p1)*math.sin(p2)-math.sin(p1)*math.cos(p2)*math.cos(dlon)
            bearing=(math.degrees(math.atan2(y,x))+360.)%360.
            nav["bearing"]=bearing
            if radius is not None:
                nav["distance"]=radius*central_angle
            if heading is not None:
                nav["relative"]=(bearing-heading+540.)%360.-180.
        navs[kind]=nav
    frame.update(mining_frame(snapshot,connected=connected,age=age,signal=signal,
                             location_nav=navs.get("center"),deposit_nav=navs.get("deposit")))
    # A distinct deposit can have the same signal and commodity. An opaque
    # per-process tag lets the renderer snap on selection/session changes,
    # without passing target coordinates or a private record to another process.
    for kind,nav in navs.items():
        item=frame.get("mining",{}).get(kind)
        if item is not None:
            target=nav["target"]
            identity=(snapshot.get("sessionId"),addr,current_body,signal,kind,
                      float(target["latitude"]),float(target["longitude"]),
                      target.get("commodity"))
            item["motionScope"]=hashlib.blake2s(repr(identity).encode("utf-8"),
                                   key=_MOTION_KEY,digest_size=8).hexdigest()
    return frame
