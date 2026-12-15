"""Versioned, display-only contract for the local Command Deck preview."""
import json
import math
from operations_view import project

MAX_FRAME=65536
SCHEMA=1

def label(value):
    return value[:180] if isinstance(value,str) else "—"

def numeric(value):
    return value if type(value) in (int,float) and math.isfinite(value) and 0<=value<=1e9 else None

def mapping(value):
    return value if isinstance(value,dict) else {}

def frame(snapshot,bridge,*,age,bridge_open=False,reporting_capable=False,reporting_action=None,restore_pending=False,preferences=None):
    view=project(snapshot,bridge,age=age,bridge_open=bridge_open,reporting_capable=reporting_capable,
                 reporting_action=reporting_action,restore_pending=restore_pending)
    current=(type(age) in (int,float) and 0<=age<=5 and mapping(snapshot).get("status")=="observed"
             and mapping(snapshot).get("unread") is False and mapping(snapshot).get("hudCompatibilityReady") is True)
    display=mapping(mapping(bridge).get("shipDisplay")) if current else {}
    ship=mapping(mapping(bridge).get("ship")) if display else {}
    fields={key:numeric(display.get(key)) for key in ("fuelMain","fuelReserve","cargo","currentMass","currentJumpRange")}
    fields["fuelCapacity"]=numeric(ship.get("fuelCapacity"))
    fields["fuelReserveCapacity"]=numeric(ship.get("fuelReserveCapacity"))
    fields["cargoCapacity"]=numeric(ship.get("cargoCapacity"))
    fields["maxJumpRange"]=numeric(ship.get("maxJumpRange"))
    pips=display.get("pips")
    fields["pips"]=[numeric(x) for x in pips] if isinstance(pips,list) and len(pips)==3 and all(numeric(x) is not None and x<=4 for x in pips) else None
    fields["shieldsUp"]=display.get("shieldsUp") if type(display.get("shieldsUp")) is bool else None
    prefs=mapping(preferences)
    settings={k:prefs[k] for k in ("closeToTray","launchMinimized","startWithWindows","startupAvailable","trayAvailable","animations","compact") if type(prefs.get(k)) is bool}
    if prefs.get("theme") in ("imperial","arctic"):
        settings["theme"]=prefs["theme"]
    result=mapping(prefs.get("result"))
    if type(result.get("sequence")) is int and result["sequence"]>=0 and type(result.get("ok")) is bool:
        settings["result"]={"sequence":result["sequence"],"key":label(result.get("key")),"ok":result["ok"],"message":label(result.get("message"))}
    # Explicit field allowlist. Never forward raw events, credentials, writer
    # authority, arbitrary URLs, local paths, or serialized backend objects.
    return {"schema":SCHEMA,"mode":"read-only-preview",
            "commander":label(view["commander"]),"ship":label(view["ship"]),"system":label(view["system"]),
            "health":label(view["health"][0]),"tone":label(view["health"][1]),
            "event":label(view["event"]),"eventTime":label(view["eventTime"]),
            "services":[{k:label(s[k]) for k in ("label","state","tone","detail")} for s in view["services"]],
            "queue":{key:label(view[key]) for key in ("pending","review","acknowledged")},
            "telemetry":fields,"settings":settings,
            "navigation":[label(x) for x in view["navigation"]],
            "mining":[label(x) for x in view["mining"]],
            "exploration":[label(x) for x in view["exploration"]]}

def encode(value):
    raw=json.dumps(value,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    if len(raw)>MAX_FRAME:
        raise ValueError("frame too large")
    return raw+b"\n"

def decode(raw):
    if len(raw)>MAX_FRAME+1 or not raw.endswith(b"\n"):
        raise ValueError("invalid frame")
    value=json.loads(raw)
    if not isinstance(value,dict) or value.get("schema")!=SCHEMA or value.get("mode")!="read-only-preview":
        raise ValueError("invalid frame schema")
    return value
