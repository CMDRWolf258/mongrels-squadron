"""Display-only bounded on-foot backpack. No locker, mission IDs or capacity guesses."""
from datetime import datetime,timezone
from frame_contract import mapping,label
from survey_frame import observed_time
from combat_frame import project_foot

CATEGORIES=("asset","good","data","consumable")
TITLES={"asset":"Assets","good":"Goods","data":"Data","consumable":"Consumables"}
MAX_ROWS=12
MAX_STOCK=10**9
MAX_TYPES=384

def count(value):
    return value if type(value) is int and 0<=value<=MAX_STOCK else None

def sanitize_backpack(value,connected):
    row=mapping(value)
    if connected is not True or row.get("mode")!="FOOT":return None
    state=row.get("state")
    if state=="WAITING":return {"mode":"FOOT","state":"WAITING"}
    if state!="OBSERVED" or observed_time(row.get("observedAt")) is None:return None
    totals=row.get("totals");items=row.get("items");omitted=count(row.get("itemsOmitted"))
    if not isinstance(totals,list) or len(totals)!=len(CATEGORIES) or not isinstance(items,list) or len(items)>MAX_ROWS:
        return None
    if omitted is None or len(items)+omitted>MAX_TYPES or omitted and len(items)!=MAX_ROWS:return None
    grouped={}
    def amount(raw):
        qty,mission=count(raw.get("count")),count(raw.get("missionCount"))
        return (qty,mission) if qty is not None and mission is not None and mission<=qty else (None,None)
    for raw in totals:
        raw=mapping(raw);category=raw.get("category");qty,mission=amount(raw)
        if category not in CATEGORIES or category in grouped or qty is None:return None
        grouped[category]={"category":category,"count":qty,"missionCount":mission}
    if sum(x["count"] for x in grouped.values())>MAX_STOCK:return None
    observed={c:[0,0] for c in CATEGORIES};clean=[]
    for raw in items:
        raw=mapping(raw);kind=raw.get("category");name=label(raw.get("name"));qty,mission=amount(raw)
        if kind not in CATEGORIES or not name or not qty:return None
        observed[kind][0]+=qty;observed[kind][1]+=mission
        clean.append({"category":kind,"name":name,"count":qty,"missionCount":mission})
    missing=0
    for category,agg in grouped.items():
        qty,mission=observed[category]
        # Compare free and reserved independently; neither can be fabricated
        # by moving inventory between categories or mission classifications.
        if mission>agg["missionCount"] or qty-mission>agg["count"]-agg["missionCount"]:return None
        missing+=agg["count"]-qty
    if missing<omitted or (not omitted and missing):return None
    return {"mode":"FOOT","state":"OBSERVED","observedAt":row["observedAt"],
            "totals":[grouped[c] for c in CATEGORIES],"items":clean,"itemsOmitted":omitted}

def project_foot_backpack(snapshot,now=None):
    now=now or datetime.now(timezone.utc)
    source=mapping(snapshot);supported=source.get("supportedCapabilities")
    if not isinstance(supported,list) or "footBackpack" not in supported or "footBackpack" in (source.get("unsupportedCapabilities") or ()):
        return None
    if project_foot(source,now) is None:return None
    data=mapping(source.get("footBackpack"));at=observed_time(data.get("observedAt"))
    if at is None or at>now:return None
    return sanitize_backpack({**data,"mode":"FOOT","state":"OBSERVED"},True)
