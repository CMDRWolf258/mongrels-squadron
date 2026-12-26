"""Read-only logistics instrument. Scout/Raven remains the quantity authority."""
import json
from frame_contract import mapping,label

MAX_ROWS=24
MAX_PROJECTS=4
MAX_TONNES=10**9
STATES=("CURRENT","CONFIRMING","DELIVERY ESTIMATE","CONFIRM WITH RAVEN","REPORT UNCERTAIN","STALE","SAVED / UNVERIFIED","OFFLINE")
def display_label(v):
    text=label(v)
    if text is None: return None
    if len(json.dumps(text,ensure_ascii=True))<=96: return text
    while len(json.dumps(text+"…",ensure_ascii=True))>96: text=text[:-1]
    return text+"…"

def quantity(v):
    return v if type(v) is int and 0<=v<=MAX_TONNES else None

def project_logistics(data,connected):
    data=mapping(data)
    if data.get("enabled") is not True: return None
    raw_projects=data.get("projects")
    raw_rows=data.get("rows")
    if not isinstance(raw_projects,list) or not isinstance(raw_rows,list): return None
    if not raw_projects: return None
    projects=[]
    for raw in raw_projects[:MAX_PROJECTS]:
        p=mapping(raw)
        name=display_label(p.get("name"))
        if not name: return None
        result={"name":name}
        for key in ("buildType","system"):
            val=display_label(p.get(key))
            if val: result[key]=val
        estimate=quantity(p.get("completionPct"))
        if estimate is not None and estimate<=100: result["completionPct"]=estimate
        projects.append(result)
    if data.get("offlineSnapshot") is True: state="SAVED / UNVERIFIED"
    elif connected is not True: state="OFFLINE"
    elif data.get("deliveryConfirmationExpired") is True and data.get("reportError"): state="CONFIRM WITH RAVEN"
    elif data.get("reportError"): state="REPORT UNCERTAIN"
    elif data.get("stale") or data.get("error"): state="STALE"
    elif data.get("deliveryPending") is True: state="CONFIRMING"
    else: state="CURRENT"
    if state=="OFFLINE": return None
    show_ship=data.get("showShip") is True
    show_carrier=data.get("showCarrier") is True
    pending=data.get("pendingCommodityKeys")
    pending=set(x for x in pending if isinstance(x,str)) if isinstance(pending,list) else set()
    from commodity_labels import commodity_display
    rows=[]
    for raw in raw_rows[:MAX_ROWS]:
        row=mapping(raw)
        name=commodity_display(row.get("name"),row.get("key"))
        need=quantity(row.get("need"))
        if not name or need is None or need==0: return None
        clean={"name":name,"category":display_label(row.get("category")) or "Other","need":need,
               "pending":isinstance(row.get("key"),str) and row["key"] in pending}
        if show_ship: clean["ship"]=quantity(row.get("ship"))
        if show_carrier: clean["carrier"]=quantity(row.get("carrier"))
        if state in ("CURRENT","CONFIRMING","DELIVERY ESTIMATE"):
            clean["fulfilled"]=row.get("fulfilled") is True and quantity(row.get("ship")) is not None and row["ship"]>=need
            clean["available"]=row.get("available") if type(row.get("available")) is bool else None
        else:
            clean.update(fulfilled=False,available=None)
        rows.append(clean)
    result={"state":state,"projects":projects,"projectsOmitted":max(0,len(raw_projects)-len(projects)),
            "rows":rows,"rowsOmitted":max(0,len(raw_rows)-len(rows)),
            "showShip":show_ship,"showCarrier":show_carrier,"construction":data.get("construction") is True}
    for key in ("remaining","collectionTrips","deliveryTrips"):
        result[key]=quantity(data.get(key))
    if state not in ("CURRENT","CONFIRMING","DELIVERY ESTIMATE"):
        result["collectionTrips"]=result["deliveryTrips"]=None
    # Raven cart_view publishes the same capacity used for both trip counts.
    result["capacity"]=quantity(data.get("capacity"))
    stamp=display_label(data.get("updatedAt"))
    if stamp: result["updatedAt"]=stamp
    return sanitize_logistics(result,connected)

def sanitize_logistics(value,connected):
    row=mapping(value)
    state=row.get("state")
    if state not in STATES or state=="OFFLINE" or (connected is not True and state!="SAVED / UNVERIFIED"): return None
    projects=row.get("projects")
    rows=row.get("rows")
    if not isinstance(projects,list) or not 1<=len(projects)<=MAX_PROJECTS or not isinstance(rows,list) or len(rows)>MAX_ROWS: return None
    po,ro=(quantity(row.get(k)) for k in ("projectsOmitted","rowsOmitted"))
    if po is None or ro is None or po and len(projects)!=MAX_PROJECTS or ro and len(rows)!=MAX_ROWS: return None
    clean_projects=[]
    for raw in projects:
        p=mapping(raw)
        name=display_label(p.get("name"))
        if not name: return None
        item={"name":name}
        for key in ("buildType","system"):
            val=display_label(p.get(key))
            if val: item[key]=val
        estimate=quantity(p.get("completionPct"))
        if state=="CURRENT" and estimate is not None and estimate<=100:
            item["completionPct"]=estimate
        clean_projects.append(item)
    show_ship=row.get("showShip") is True
    show_carrier=row.get("showCarrier") is True
    from commodity_labels import commodity_display
    clean_rows=[]
    for raw in rows:
        r=mapping(raw)
        name=commodity_display(r.get("name"))
        need=quantity(r.get("need"))
        if not name or not need: return None
        item={"name":name,"category":display_label(r.get("category")) or "Other","need":need,"pending":r.get("pending") is True}
        if show_ship: item["ship"]=quantity(r.get("ship"))
        if show_carrier: item["carrier"]=quantity(r.get("carrier"))
        live=state in ("CURRENT","CONFIRMING","DELIVERY ESTIMATE")
        item["fulfilled"]=live and r.get("fulfilled") is True and item.get("ship") is not None and item["ship"]>=need
        item["available"]=r.get("available") if live and type(r.get("available")) is bool else None
        clean_rows.append(item)
    result={"state":state,"projects":clean_projects,"projectsOmitted":po,"rows":clean_rows,"rowsOmitted":ro,
            "showShip":show_ship,"showCarrier":show_carrier,"construction":row.get("construction") is True}
    remaining=quantity(row.get("remaining"))
    displayed=sum(r["need"] for r in clean_rows)
    if remaining is not None and (remaining<displayed or not ro and remaining!=displayed): remaining=None
    result["remaining"]=remaining
    for key in ("collectionTrips","deliveryTrips"):
        result[key]=quantity(row.get(key)) if state in ("CURRENT","CONFIRMING","DELIVERY ESTIMATE") and remaining is not None else None
    # Do not show a load basis for stale, offline or unknown trip estimates.
    capacity=quantity(row.get("capacity"))
    if capacity and any(result[k] is not None for k in ("collectionTrips","deliveryTrips")):
        result["capacity"]=capacity
    stamp=display_label(row.get("updatedAt"))
    if stamp: result["updatedAt"]=stamp
    return result
