"""Display-only flight director from the *same* qualified Status sample.
Never sequences gates, infers camera pose, or exposes private course geometry.
"""
import math
from race_runtime import vector,angle,dot
from race_courses import same_body,AIRCRAFT

TARGET_LEASE=.8
FINISH_LEASE=3.
GUIDANCE_AGE=2.

def target_for(run):
    if run is None or run.phase not in ("armed","running","finished") or run.token is None:return None
    course=run.course
    p,_,normal=run.gates[run.next_index]
    return {"scopeToken":run.token,"runId":run.run_id,"phase":run.phase,"lap":run.lap,"laps":course["laps"],
            "index":run.next_index+1,"count":len(run.gates),"vehicle":course["vehicle"],
            "system":course["system"],"systemAddress":course["systemAddress"],"body":course["body"],
            "planetRadius":run.radius,"gate":dict(p),"normal":normal,"elapsed":run.elapsed}

def project(target,fix,scope,now):
    if not target or target["scopeToken"]!=scope:return None
    result={k:target[k] for k in ("runId","phase","lap","laps","index","count","vehicle","system","body","elapsed")}
    p=target["gate"]
    result.update(state="waiting",datum=p.get("altitudeDatum") if target["vehicle"] in AIRCRAFT else "horizontal",
                  gateRadius=p["radius"])
    if target["phase"]=="finished":
        result["state"]="finished";return result
    if (not fix or fix.get("scopeToken")!=scope or not fix.get("eligible")
            or fix["vehicle"]!=target["vehicle"] or not same_body(target,fix)
            or fix["planetRadius"] is None or abs(target["planetRadius"]-fix["planetRadius"])>max(1.,target["planetRadius"]*1e-6)
            or not 0<=now-fix["sourceTime"]<=GUIDANCE_AGE):
        return result
    u,c=vector(fix),vector(p)
    d=angle(u,c)*target["planetRadius"]
    # Local east and north relative to the reported longitude, even at a
    # pole; the direction to coincident/antipodal points is undefined.
    lat,lon=math.radians(fix["latitude"]),math.radians(fix["longitude"])
    east=(-math.sin(lon),math.cos(lon),0)
    north=(-math.sin(lat)*math.cos(lon),-math.sin(lat)*math.sin(lon),math.cos(lat))
    x,y=dot(c,east),dot(c,north)
    bearing=(math.degrees(math.atan2(x,y))%360) if math.hypot(x,y)>1e-10 else None
    heading=fix.get("heading")
    relative=((bearing-heading+180)%360)-180 if bearing is not None and heading is not None else None
    result.update(distance=d,bearing=bearing,relative=relative,observedAt=fix["sourceTime"])
    if result["datum"]!="horizontal":
        if fix.get("altitudeDatum")!=result["datum"] or "altitude" not in fix:
            result["state"]="height";return result
        if result["datum"]=="radius" and target["planetRadius"]+fix["altitude"]<=0:
            result["state"]="height";return result
        result["heightError"]=p["altitude"]-fix["altitude"]
    result["state"]="heading" if relative is None else "approach" if dot(u,target["normal"])>=0 else "live"
    return result
