"""Display-only carrier director contract. Existing HUD owns timing and route progression."""
from frame_contract import mapping,label,fresh
from mining_frame import number

LIVE_PHASES=("plotted","lockdown","transit","estimated_cooldown","estimated_ready",
             "cooldown","ready","cancelled","unverified")
ROUTE_PHASES=("scheduled","jump_expected","estimated_cooldown","estimated_ready",
              "cooldown","ready","unverified")
TIMED=("plotted","lockdown","transit","estimated_cooldown","cooldown","scheduled","jump_expected")
ESTIMATED=("plotted","lockdown","transit","estimated_cooldown","estimated_ready","unverified","scheduled","jump_expected")

def whole(v,maximum):
    return v if type(v) is int and 0<=v<=maximum else None

def clean_route(value):
    row=mapping(value)
    status=row.get("status")
    if status not in ("active","completed"): return None
    done,total,left=(whole(row.get(k),511) for k in ("completedJumps","totalJumps","remainingJumps"))
    if None in (done,total,left) or not total or done+left!=total: return None
    if (status=="completed")!=(left==0): return None
    destination=label(row.get("destination"))
    next_system=label(row.get("nextSystem"))
    if not destination or (left and not next_system) or (not left and next_system): return None
    clean={"status":status,"paused":row.get("paused") is True and status=="active",
           "completedJumps":done,"totalJumps":total,"remainingJumps":left,"destination":destination}
    if next_system: clean["nextSystem"]=next_system
    for key,bound in (("remainingDistance",511*501),("estimatedTritiumRemaining",511*1000)):
        val=number(row.get(key),0,bound)
        if val is not None: clean[key]=val
    return clean

def clean_timing(value,source):
    row=mapping(value)
    phase=row.get("status")
    if phase not in (LIVE_PHASES if source=="owner" else ROUTE_PHASES): return None
    estimated=row.get("estimated")
    if type(estimated) is not bool: return None
    if phase in ESTIMATED and not estimated: return None
    if source=="owner" and phase in ("cooldown","ready","cancelled") and estimated: return None
    result={"status":phase,"estimated":estimated,"source":source}
    remaining=whole(row.get("remainingSeconds"),21600)
    if phase in TIMED:
        if remaining is None: return None
        result["remainingSeconds"]=remaining
    elif phase in ("ready","estimated_ready"):
        result["remainingSeconds"]=0
    if source=="owner":
        dest=label(row.get("destinationSystem"))
        if dest: result["destinationSystem"]=dest
        pad=row.get("padStatus")
        if phase=="plotted" and pad=="upcoming":
            seconds=whole(row.get("padRemainingSeconds"),21600)
            if seconds is not None and seconds<=remaining:
                result.update(padStatus=pad,padRemainingSeconds=seconds)
        elif phase in ("lockdown","transit") and pad=="locked":
            result["padStatus"]="locked"
        # An estimated open pad is never represented as verified docking clearance.
    return result

def sanitize_carrier(value,connected):
    row=mapping(value)
    if connected is not True or row.get("verifiedOwner") is not True: return None
    route=clean_route(row.get("route"))
    timing=mapping(row.get("timing"))
    source=timing.get("source")
    timing=clean_timing(timing,source) if source in ("owner","route") else None
    if source=="route" and not route: timing=None
    if not route and not timing: return None
    result={"verifiedOwner":True}
    if route: result["route"]=route
    if timing: result["timing"]=timing
    return result

def carrier_frame(*,connected,age,owner_id,live_id,journey_id,live,journey):
    """Use existing HUD computed snapshots, with explicit owner matching.

    No date math, event processing, route mutation or progress inference.
    IDs are checked at the source and are never sent to the renderer.
    """
    available=fresh(connected,age)
    frame={"schema":1,"connected":available}
    if not available or not isinstance(owner_id,str) or not owner_id.isascii() or not owner_id.isdigit() or not 4<=len(owner_id)<=24:
        return frame
    route=clean_route(journey) if owner_id==journey_id else None
    timing=clean_timing(live,"owner") if owner_id==live_id else None
    if not timing and route:
        timing=clean_timing(mapping(journey).get("cooldown"),"route")
    result=sanitize_carrier({"verifiedOwner":True,"route":route,"timing":timing},True)
    if result: frame["carrier"]=result
    return frame
