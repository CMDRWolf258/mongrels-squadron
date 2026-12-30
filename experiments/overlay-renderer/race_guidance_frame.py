"""Receiver-side allowlist, absolute source-age fence, display only."""
import math
import re
import time

MAX_AGE=2.
STATES=("live","waiting","heading","height","approach","finished")

def num(x,lo,hi):
    return float(x) if type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi else None

def bounded_int(x,lo,hi):
    return type(x) is int and lo<=x<=hi

def sanitize_race_guidance(row,frame,*,now=None):
    if frame.get("connected") is not True or not isinstance(row,dict):return None
    system,body=row.get("system"),row.get("body")
    if (not isinstance(system,str) or not 1<=len(system)<=160 or system!=frame.get("currentSystem")
            or not isinstance(body,str) or not 1<=len(body)<=160 or not body.casefold().startswith((system+" ").casefold())):return None
    run=row.get("runId");vehicle=row.get("vehicle");phase=row.get("phase");state=row.get("state")
    datum=row.get("datum")
    if (not isinstance(run,str) or not re.fullmatch(r"[0-9a-f]{32}",run)
            or vehicle not in ("Ship","Fighter","SRV") or phase not in ("armed","running","finished")
            or state not in STATES or (state=="finished")!=(phase=="finished")
            or datum not in (("radius","terrain") if vehicle in ("Ship","Fighter") else ("horizontal",))):return None
    lap,laps,index,count=(row.get(k) for k in ("lap","laps","index","count"))
    radius=num(row.get("gateRadius"),1,10000)
    if (not bounded_int(laps,1,50) or not bounded_int(lap,1,laps) or not bounded_int(count,2,64)
            or not bounded_int(index,1,count) or radius is None):return None
    elapsed=num(row.get("elapsed"),0,86400)
    clean=dict(runId=run,phase=phase,state=state,lap=lap,laps=laps,index=index,count=count,vehicle=vehicle,
               system=system,body=body,datum=datum,gateRadius=radius,elapsed=elapsed)
    if state in ("waiting","finished"):return clean
    observed=num(row.get("observedAt"),0,4e10)
    now=time.time() if now is None else now
    distance=num(row.get("distance"),0,math.pi*1e9)
    if observed is None or not 0<=now-observed<=MAX_AGE or distance is None:
        return {**clean,"state":"waiting"}
    bearing=num(row.get("bearing"),0,360)
    relative=num(row.get("relative"),-180,180) if bearing is not None and state!="heading" else None
    height=num(row.get("heightError"),-2e9,2e9) if datum!="horizontal" and state!="height" else None
    if datum!="horizontal" and height is None:state="height"
    elif relative is None:state="heading"
    if state=="live" and relative is None:state="heading"
    return {**clean,"state":state,"observedAt":observed,"distance":distance,"bearing":bearing,"relative":relative,"heightError":height}
