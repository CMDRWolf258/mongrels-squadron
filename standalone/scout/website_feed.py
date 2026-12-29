"""Manual, bounded, owner-matched squadron feed projection.

Never use carrier update query parameters, acknowledge alerts, activate a
route, submit reports or retain the raw feed. No persistence or polling.
"""
from datetime import datetime, timezone
import http.client
import math
import re

from website_identity import _get, identity_record, result, PATH, MAX_RESPONSE
from inventory import stamp

FEED="/api/hud/feed"
FEED_LIMIT=2*1024*1024
SECTIONS=("Mission Control","Trade","Scout jobs","Fleet carriers","Alerts")
CAPS={"Mission Control":24,"Trade":8,"Scout jobs":40,"Fleet carriers":40,"Alerts":40}


def text(value,limit=140):
    if not isinstance(value,str):
        return ""
    return " ".join(value.split())[:limit]


def number(value,maximum=10**15):
    return value if type(value) in (int,float) and math.isfinite(value) and 0<=value<=maximum else None


def profit(value):
    # Signed credits are distinct from non-negative counts and rewards.
    return value if type(value) in (int,float) and abs(value)<=9007199254740991 and math.isfinite(value) else None


def count(value):
    return value if type(value) is int and 0<=value<=10**7 else None


def date(value):
    return value if isinstance(value,str) and len(value)<=64 and stamp(value) is not None else None


def mapping(value):
    return value if isinstance(value,dict) else {}


PROGRESS_STATES={"complete","partial","unavailable","no_sources","stale"}
PROGRESS_LABELS={"complete":"Known stores read","partial":"Incomplete source coverage",
                 "unavailable":"Progress unavailable","no_sources":"No linked Scout sources","stale":"Progress read expired"}

def progress_fields(raw,now=None):
    """Explicit coverage is required; fresh feed time does not qualify an older read."""
    p=mapping(raw)
    state=p.get("coverageState")
    state=state if isinstance(state,str) and state in PROGRESS_STATES else "unavailable"
    at=date(p.get("observedAt"))
    if at is None:
        state="unavailable"
    elif now is not None and not -5<=(now-stamp(at)).total_seconds()<=600:
        state="stale"
    known=p.get("recordedSubtotal")
    if type(known) not in (int,float) or not math.isfinite(known) or abs(known)>10**15:
        known=None
    return {"coverageState":state,"observedAt":at,
            "recordedSubtotal":known if state in ("partial","no_sources") else None,
            "current":number(p.get("current")) if state=="complete" else None,
            "percent":number(p.get("percent"),100) if state=="complete" else None,
            "met":p.get("met") if state=="complete" and type(p.get("met")) is bool else None}


def project(data,owner,commander,now=None):
    now=now or datetime.now(timezone.utc)
    viewer=mapping(data.get("viewer"))
    if (viewer.get("userId")!=owner or not isinstance(viewer.get("commander"),str)
            or viewer["commander"].strip().casefold()!=commander.casefold()):
        return result("feed_identity_mismatch")
    generated=date(data.get("generatedAt"))
    if generated is None or not -5<=(now-stamp(generated)).total_seconds()<=300:
        return result("feed_timestamp_unverified")
    mission,trade,scout=(mapping(data.get(key)) for key in ("mission","trade","scout"))
    sources={
        "Mission Control":mission.get("orders"),"Trade":trade.get("routes"),
        "Scout jobs":scout.get("jobs"),"Fleet carriers":data.get("carriers"),"Alerts":data.get("alerts")}
    limits={"Mission Control":24,"Trade":8,"Scout jobs":250,"Fleet carriers":300,"Alerts":40}
    if any(not isinstance(rows,list) or len(rows)>limits[name] for name,rows in sources.items()):
        return result("invalid_response")
    tabs={}
    omitted={}
    for name,rows in sources.items():
        clean=[]
        for raw in rows[:CAPS[name]]:
            if not isinstance(raw,dict):
                return result("invalid_response")
            if name=="Mission Control":
                progress=mapping(raw.get("progress"))
                qualified=progress_fields(progress,now)
                clean.append({"system":text(raw.get("system")),"faction":text(raw.get("faction")),
                    "task":text(raw.get("task")),"priority":text(raw.get("priority"),40),
                    "status":text(raw.get("status"),40),"current":qualified["current"],
                    "target":number(progress.get("target")),"unit":text(progress.get("unit"),20),
                    "coverage":PROGRESS_LABELS[qualified["coverageState"]]+(" · cached read" if progress.get("cacheStatus")=="hit" else ""),
                    "recordedSubtotal":qualified["recordedSubtotal"],"observedAt":qualified["observedAt"]})
            elif name=="Trade":
                clean.append({"title":text(raw.get("title")),"commodity":text(raw.get("commodity")),
                    "origin":text(raw.get("originSystem")),"destination":text(raw.get("destinationSystem")),
                    "profitPerTon":profit(raw.get("profitPerTon")),"loopProfit":profit(raw.get("loopProfit")),
                    "priority":text(raw.get("priority"),40),"updatedAt":date(raw.get("updatedAt"))})
            elif name=="Scout jobs":
                clean.append({"system":text(raw.get("system")),"status":text(raw.get("status"),40),
                    "rewardMillions":number(raw.get("rewardMillions")),"claimMine":raw.get("claimMine") is True,
                    "latestScoutAt":date(raw.get("latestScoutAt"))})
            elif name=="Fleet carriers":
                clean.append({"name":text(raw.get("name")),"callsign":text(raw.get("callsign"),20),
                    "role":text(raw.get("role")),"relationship":text(raw.get("relationship"),40)})
            else:
                clean.append({"title":text(raw.get("title")),"severity":text(raw.get("severity"),40),
                    "type":text(raw.get("type"),40),"detail":text(raw.get("detail"),240),
                    "createdAt":date(raw.get("createdAt")),"acknowledged":raw.get("acknowledged") is True})
        tabs[name]=clean
        omitted[name]=len(rows)-len(clean)
    summary=mapping(scout.get("summary"))
    return result("feed_ready",commander=commander,generatedAt=generated,tabs=tabs,omitted=omitted,
        counts={"Mission Control":count(mission.get("orderCount")),"Trade":count(trade.get("activeCount")),
                "Scout jobs":count(summary.get("available")),"Fleet carriers":len(sources["Fleet carriers"]),
                "Alerts":count(data.get("unacknowledgedCount"))},
        countLabels={"Mission Control":"Active orders","Trade":"Active routes","Scout jobs":"Available jobs",
                     "Fleet carriers":"Returned carriers","Alerts":"Unacknowledged alerts"},
        scope="website_snapshot_not_live_game")


def fetch_feed(token,expected_commander,*,connection_factory=http.client.HTTPSConnection):
    # Recheck identity once per deliberate feed request. Owner ID stays local
    # to this function; neither the raw feed nor the identity record is retained.
    if not isinstance(expected_commander,str) or not expected_commander.strip():
        return result("journal_identity_unverified")
    status,identity=_get(token,PATH,MAX_RESPONSE,connection_factory=connection_factory)
    if identity is None:
        return status
    record=identity_record(identity)
    if record is None:
        return result("invalid_response")
    owner,commander=record
    if commander.casefold()!=expected_commander.strip().casefold():
        return result("commander_mismatch")
    status,data=_get(token,FEED,FEED_LIMIT,connection_factory=connection_factory)
    if data is None:
        return status
    return project(data,owner,commander)


def display(value):
    if value is None or value=="":
        return "—"
    if type(value) is bool:
        return "Yes" if value else "No"
    if type(value) is int:
        return f"{value:,}"
    if type(value) is float:
        return f"{value:,.2f}".rstrip("0").rstrip(".") if math.isfinite(value) else "—"
    return str(value)


FIELD_LABELS={"profitPerTon":"Profit (Cr/t, est.)","loopProfit":"Loop Profit (Cr, est.)",
              "rewardMillions":"Reward (M Cr)","claimMine":"Assigned to Me","current":"Progress",
              "target":"Target","recordedSubtotal":"Recorded subtotal (not total)","observedAt":"Progress read at","updatedAt":"Updated","latestScoutAt":"Last Scouted",
              "createdAt":"Created","callsign":"Callsign"}


def field_label(key):
    label=re.sub(r"([A-Z])",r" \1",key)
    return FIELD_LABELS.get(key,label[:1].upper()+label[1:])


def display_time(value):
    when=stamp(value)
    if when:
        try:
            return when.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        except (ValueError,OverflowError):
            pass
    return display(value)


def lines(feed,section):
    if feed.get("status")!="feed_ready" or section not in SECTIONS:
        return []
    rows=feed["tabs"][section]
    output=[feed["countLabels"][section]+": "+display(feed["counts"][section]),
            "Returned rows displayed: "+display(len(rows))+" · Additional returned rows omitted: "+display(feed["omitted"][section]),
            "Website snapshot: "+display_time(feed["generatedAt"]),""]
    for row in rows:
        output.extend(f"{field_label(key)}: {display_time(value) if key in ('updatedAt','latestScoutAt','createdAt','observedAt') else display(value)}" for key,value in row.items())
        output.append("")
    return output
