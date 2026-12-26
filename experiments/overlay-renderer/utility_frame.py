"""Bounded, read-only legacy-parity instruments. No network or game commands."""
from frame_contract import mapping,label,count
from mining_frame import target_projection,number
from commodity_labels import commodity_display

MINING_LIMIT=5
ROUTE_LIMIT=6

def mining_intel(snapshot,selection,sites,*,connected,age):
    # Reuse the exact verified-body / active-target geometry contract. Only
    # distances and display labels survive; never emit raw deposit coordinates.
    base=target_projection(snapshot,selection,connected=connected,age=age)
    body=mapping(base.get("mining"))
    if not body.get("verifiedBody"):
        return None
    signal=body.get("signal")
    selected=mapping(mapping(selection).get("deposit"))
    selected_id=str(selected.get("id")) if selected.get("id") is not None else None
    rows=[]
    if signal is not None:
        for raw in sites if isinstance(sites,list) else ():
            if not isinstance(raw,dict) or raw.get("signal")!=signal:continue
            candidate=target_projection(snapshot,{**selection,"center":None,"deposit":raw},connected=connected,age=age)
            deposit=mapping(mapping(candidate.get("mining")).get("deposit"))
            if "deposit" not in mapping(candidate.get("mining")):continue
            commodity=label(raw.get("commodity")) or "Mining spot"
            rigs=count(raw.get("rigs"))
            distance=number(mapping(deposit.get("nav")).get("distance"),0,1e10)
            row={"commodity":commodity,"selected":selected_id is not None and str(raw.get("id"))==selected_id,
                 "preferred":raw.get("preferred") is True}
            if rigs is not None:row["rigs"]=rigs
            if distance is not None:row["distance"]=round(distance)
            note=label(raw.get("notes"))
            if note:row["note"]=note
            rows.append(row)
    # Unknown fixes never pretend to be near. Preserve the old preferred /
    # rigs tiebreaker, and include a separate selected target if outside five.
    rows.sort(key=lambda r:(r.get("distance") is None,r.get("distance",0),not r["preferred"],-r.get("rigs",-1),r["commodity"].casefold()))
    chosen=rows[:MINING_LIMIT]
    extra=next((r for r in rows[MINING_LIMIT:] if r["selected"]),None)
    if extra is not None:chosen.append(extra)
    result={"body":body["body"],"total":len(rows),"rows":[{**r,"commodity":commodity_display(r["commodity"]) or r["commodity"]} for r in chosen]}
    if type(signal) is int:result["signal"]=signal
    return result

def sanitize_mining_intel(value,frame):
    value=mapping(value);body=label(value.get("body"));system=label(frame.get("currentSystem"))
    if frame.get("connected") is not True or not body or not system or not body.casefold().startswith((system+" ").casefold()):return None
    total=count(value.get("total"));rows=value.get("rows");signal=value.get("signal")
    if total is None or not isinstance(rows,list) or len(rows)>MINING_LIMIT+1 or len(rows)>total:return None
    if signal is None:
        if total or rows:return None
    elif type(signal) is not int or not 1<=signal<=999:return None
    clean=[]
    for row in rows:
        if not isinstance(row,dict):return None
        name=commodity_display(row.get("commodity"))
        if not name or any(type(row.get(k)) is not bool for k in ("selected","preferred")):return None
        r={"commodity":name,"selected":row["selected"],"preferred":row["preferred"]}
        if "distance" in row:
            d=number(row["distance"],0,1e10)
            if d is None:return None
            r["distance"]=d
        if "rigs" in row:
            rigs=count(row["rigs"])
            if rigs is None:return None
            r["rigs"]=rigs
        if label(row.get("note")):r["note"]=label(row["note"])
        clean.append(r)
    if len(clean)!=min(total,MINING_LIMIT) and not (total>MINING_LIMIT and len(clean)==MINING_LIMIT+1 and clean[-1]["selected"]):return None
    result={"body":body,"total":total,"rows":clean}
    if signal is not None:result["signal"]=signal
    return result

def route_itinerary(frame,route,index,cue,clock):
    nav=mapping(frame.get("navigation"))
    waypoints=mapping(route).get("waypoints")
    if not nav or not isinstance(waypoints,list) or type(index) is not int or not 0<=index<len(waypoints):return None
    active=nav.get("active") is True
    tail=waypoints[index+1:] if active else []
    exact=nav["routeType"]=="galaxy_exact_jumps"
    rows=[]
    for i,raw in enumerate(tail[:ROUTE_LIMIT],index+1):
        r=mapping(raw);name=label(r.get("system"))
        if not name:return None
        rows.append({"index":i,"system":name,"neutron":r.get("neutron") is True,"fuelStop":exact and r.get("fuelStop") is True})
    result={"destination":nav["destination"],"routeType":nav["routeType"],"remaining":len(tail),"index":index,"rows":rows,
            "refuelPending":nav.get("refuelPending") is True}
    if exact:
        for ahead,r in enumerate(tail,1):
            if mapping(r).get("fuelStop") is True:
                name=label(r.get("system"))
                if name:result["nextFuel"]={"system":name,"ahead":ahead}
                break
    cue=mapping(cue);at=cue.get("atMonotonic")
    if (cue.get("routeId")==route.get("id") and cue.get("index")==index
            and cue.get("system")==frame.get("currentSystem") and cue.get("kind") in ("fuel","neutron","waypoint")
            and type(at) in (int,float) and 0<=clock-at<9):
        result["arrival"]="destination" if nav.get("completed") else cue["kind"]
    return sanitize_itinerary(result,frame)

def sanitize_itinerary(value,frame):
    value=mapping(value);nav=mapping(frame.get("navigation"))
    if frame.get("connected") is not True or not nav or value.get("destination")!=nav.get("destination") or value.get("routeType")!=nav.get("routeType"):return None
    remaining,index=count(value.get("remaining")),count(value.get("index"));rows=value.get("rows")
    if remaining is None or index is None or not isinstance(rows,list) or len(rows)!=min(remaining,ROUTE_LIMIT) or index+remaining>1000000:return None
    if nav.get("active") is True:
        if not remaining or mapping(rows[0]).get("system")!=nav.get("nextSystem"):return None
    elif nav.get("completed") is not True or remaining:return None
    if ("remainingTargets" in nav and nav["remainingTargets"]!=remaining) or ("completedTargets" in nav and nav["completedTargets"]!=index):return None
    if type(value.get("refuelPending")) is not bool or value["refuelPending"]!=nav.get("refuelPending"):return None
    exact=nav["routeType"]=="galaxy_exact_jumps";clean=[]
    for i,r in enumerate(rows,index+1):
        if not isinstance(r,dict) or type(r.get("index")) is not int or r["index"]!=i or not label(r.get("system")):return None
        if any(type(r.get(k)) is not bool for k in ("neutron","fuelStop")) or (r["fuelStop"] and not exact):return None
        clean.append({"index":i,"system":label(r["system"]),"neutron":r["neutron"],"fuelStop":r["fuelStop"]})
    result={"destination":nav["destination"],"routeType":nav["routeType"],"remaining":remaining,"index":index,"rows":clean,"refuelPending":value["refuelPending"]}
    if "nextFuel" in value:
        f=mapping(value["nextFuel"]);ahead=f.get("ahead");name=label(f.get("system"))
        if not exact or not name or type(ahead) is not int or not 1<=ahead<=remaining:return None
        first=next((r for r in clean if r["fuelStop"]),None)
        if first is not None and (first["index"]!=index+ahead or first["system"]!=name):return None
        if ahead<=len(clean) and first is None:return None
        result["nextFuel"]={"system":name,"ahead":ahead}
    elif any(r["fuelStop"] for r in clean):return None
    arrival=value.get("arrival")
    if arrival in ("fuel","neutron","waypoint","destination") and ((arrival=="destination")==bool(nav.get("completed"))) and (arrival!="fuel" or exact):
        result["arrival"]=arrival
    return result

def sanitize_notes(value):
    """Only the explicitly selected local note text, never other settings."""
    if not isinstance(value,str) or len(value)>4000:return None
    # Newlines and tabs are ordinary note formatting; discard control chars.
    return "".join(c for c in value if c in "\n\t" or ord(c)>=32 and ord(c)!=127)
