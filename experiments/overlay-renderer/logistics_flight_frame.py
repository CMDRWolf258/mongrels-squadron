"""Bounded advisory flight-brief display; never a cargo allocation or route."""
import json
from datetime import datetime, timezone
from frame_contract import mapping, fresh, label
from survey_frame import observed_time

STAGES=("acquisition","loading","unloading","direct","delivery")
MAX_TOTAL=128000000
MAX_HOLD=100000
MAX_BYTES=4096

def whole(v,low,high):
    return type(v) is int and low<=v<=high

def safe_label(v,limit,empty=False):
    if empty and v=="":return ""
    if not label(v) or len(v)>limit or any(c in v for c in ("<",">","\\","\u202e")):return None
    if "://" in v:return None
    return v if len(json.dumps(v,ensure_ascii=True))<=180 else None

def sanitize_flight(value,connected,now=None):
    """Recheck the distinct, small display envelope on both renderer boundaries."""
    if connected is not True or not isinstance(value,dict) or type(value.get("version")) is not int or value["version"]!=1:return None
    now=now or datetime.now(timezone.utc)
    copied=observed_time(value.get("copiedAt"))
    stage=value.get("stage")
    if copied is None or not -300<=(now-copied).total_seconds()<=86400 or stage not in STAGES:return None
    labels={k:safe_label(value.get(k),180,k!="title") for k in ("title","origin","destination","carrier")}
    if any(v is None for v in labels.values()):return None
    total,first=value.get("stageTotal"),value.get("firstLoadTotal")
    if not whole(total,1,MAX_TOTAL) or not whole(first,1,min(total,MAX_HOLD)):return None
    raw=value.get("rows")
    if not isinstance(raw,list) or not 1<=len(raw)<=20:return None
    rows=[];names=set()
    for r in raw:
        r=mapping(r)
        name=safe_label(r.get("commodity"),100)
        amount=r.get("tons")
        if not name or name.casefold() in names or not whole(amount,1,first):return None
        names.add(name.casefold());rows.append({"commodity":name,"tons":amount})
    if sum(r["tons"] for r in rows)!=first:return None
    clean={"version":1,"copiedAt":value["copiedAt"],"stage":stage,**labels,"stageTotal":total,"firstLoadTotal":first,"rows":rows,"observation":None}
    obs=mapping(value.get("observation"))
    at=observed_time(obs.get("statusAt"))
    used,cap,free=(obs.get(k) for k in ("used","capacity","free"))
    if (at is not None and 0<=(now-at).total_seconds()<=30
            and whole(cap,0,MAX_HOLD) and whole(used,0,cap) and whole(free,0,cap) and free==cap-used
            and all(whole(r.get("aboard"),0,used) for r in raw)
            and sum(r["aboard"] for r in raw)<=used):
        clean["observation"]={"used":used,"capacity":cap,"free":free,"statusAt":obs["statusAt"]}
        for row,r in zip(rows,raw):row["aboard"]=r["aboard"]
    # No credential, mission ID, raw journal, or arbitrary field crosses the pipe.
    return clean if len(json.dumps(clean,ensure_ascii=True,separators=(",",":")))<=MAX_BYTES else None

def project_flight(snapshot,connected,age,now=None):
    s=mapping(snapshot);caps=s.get("supportedCapabilities")
    if (not fresh(connected,age) or s.get("source")!="standalone-scout-hud-compatibility"
            or not isinstance(caps,list) or "logisticsFlightV1" not in caps
            or "logisticsFlightV1" in (s.get("unsupportedCapabilities") or ())):
        return None
    result=sanitize_flight(s.get("logisticsFlight"),True,now)
    if result and result["observation"] is not None:
        # A later local cockpit reading can invalidate the cargo comparison
        # before the next full Scout publish. Never elevate a stale manifest.
        status=mapping(s.get("status"))
        flags,flags2=status.get("flags"),status.get("flags2")
        if (status.get("association")!="current_journal_session"
                or type(flags) is not int or not 0<=flags<2**64 or not flags&(1<<24)
                or flags&((1<<25)|(1<<26)) or type(flags2) is not int or not 0<=flags2<2**64
                or flags2&7 or not whole(status.get("cargo"),0,MAX_HOLD)
                or status["cargo"]!=result["observation"]["used"]):
            result["observation"]=None
            for row in result["rows"]:row.pop("aboard",None)
    return result
