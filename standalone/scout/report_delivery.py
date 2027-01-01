"""Production response contract, exercised only with injected offline fixtures.

No HTTP client, credentials, live endpoint or automatic delivery scheduler.
One report per request avoids ambiguous aggregate batch acknowledgements.
"""
from dataclasses import dataclass
from datetime import timezone
import json
import re

from inventory import stamp
from mission_observation import normalize_requirement,sync_id,commander_key
from report_rehearsal import canonical,digest,KINDS

LIMITS={"activity":96000,"snapshot":128000,"mission_sync":36000}
MAX_REPLY=32768
MAX_ATTEMPTS=5


@dataclass(frozen=True)
class Decision:
    outcome:str
    reason:str
    retry_after:int|None=None


def prepare(kind,payload):
    if kind=="mission_sync":
        if not isinstance(payload,dict) or set(payload)!={"timestamp","commander","operation"}:
            raise ValueError("Invalid mission envelope")
        commander=payload["commander"]
        op=payload["operation"]
        if (not isinstance(commander,str) or not 0<len(commander)<=80 or commander_key(commander)!=commander
                or not isinstance(op,dict) or sync_id(op.get("missionId")) is None
                or not same_stamp(op.get("occurredAt"),payload["timestamp"])):
            raise ValueError("Invalid mission operation")
        fields={"missionId","occurredAt","kind"}
        if op.get("kind")=="upsert":
            row=normalize_requirement(op.get("mission"))
            if (row is None or row["missionId"]!=op["missionId"]
                    or not same_stamp(row["updatedAt"],op["occurredAt"])
                    or set(op)!=fields|{"mission"} or row!=op["mission"]):
                raise ValueError("Invalid mission requirement")
        elif op.get("kind")!="closed" or set(op)!=fields:
            raise ValueError("Invalid mission closure")
        raw=canonical({"version":1,"commander":commander,"operations":[op]}).encode("ascii")
        if len(raw)>LIMITS["mission_sync"]:
            raise ValueError("Mission report exceeds size limit")
        return "mission_sync",raw
    if kind not in KINDS or not isinstance(payload,dict):
        raise ValueError("Unsupported report")
    if stamp(payload.get("timestamp")) is None:
        raise ValueError("Invalid report timestamp")
    if kind=="activity":
        body={"version":1,"kind":"activity_batch","events":[payload]}
        route="activity"
    else:
        if kind=="bgs":
            if payload.get("event") not in ("Location","FSDJump","CarrierJump") or "kind" in payload:
                raise ValueError("Invalid BGS report")
        elif payload.get("kind")!=kind:
            raise ValueError("Invalid snapshot kind")
        body=payload
        route="snapshot"
    encoded=canonical(body).encode("ascii")
    if len(encoded)>LIMITS[route]:
        raise ValueError("Report exceeds server size limit")
    return route,encoded


def parse_reply(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_REPLY:
        return None
    def pairs(items):
        result={}
        for k,v in items:
            if k in result:
                raise ValueError("Duplicate JSON field")
            result[k]=v
        return result
    def invalid(value):
        raise ValueError("Nonfinite response")
    try:
        data=json.loads(raw,object_pairs_hook=pairs,parse_constant=invalid)
        return data if isinstance(data,dict) else None
    except (ValueError,UnicodeError,RecursionError):
        return None


def count(value):
    return value if type(value) is int and 0<=value<=1 else None


def same_stamp(a,b):
    left,right=stamp(a),stamp(b)
    return left is not None and right is not None and left.astimezone(timezone.utc)==right.astimezone(timezone.utc)


def classify(kind,payload,status,raw,attempt=1,*,retry_known_unsent=False):
    """Do not equate an HTTP success with verified rewards or safe retry."""
    data=parse_reply(raw)
    if type(status) is not int or not 100<=status<=599:
        return Decision("review","transport_outcome_unknown")
    if status==429 and data and data.get("ok") is False and data.get("error")=="scout_rate_limit_reached":
        delay=data.get("retryAfterSeconds")
        # The activity and snapshot endpoints issue this exact receipt
        # before applying a report. The durable delivery lane can keep
        # waiting; offline rehearsal retains its original finite budget.
        if (type(delay) is int and 1<=delay<=3600 and
                (attempt<MAX_ATTEMPTS or (retry_known_unsent is True and kind in KINDS))):
            return Decision("deferred","rate_limited",max(5,delay))
        return Decision("review","rate_limit_needs_review")
    if status==403 and kind in ("bgs","facility","facility_visit") and data and data.get("ok") is False and data.get("error")=="system_not_authorized":
        # This token is valid but this particular system is outside its
        # authorized scouting scope. No mutation was made on the server.
        return Decision("simulated","snapshot_outside_authorized_scope")
    if status in (401,403) and data and data.get("ok") is False:
        return Decision("review","authorization_rejected")
    if kind=="market" and 500<=status<600 and attempt<MAX_ATTEMPTS:
        # A timestamped market snapshot is independently idempotent. Unlike
        # credit/mission activity, a transient ambiguous write can be retried.
        return Decision("deferred","market_server_retry",min(300,35*2**(attempt-1)))
    if status in (400,413,422) and data and data.get("ok") is False:
        return Decision("review","report_rejected")
    if kind=="mission_sync":
        if (200<=status<300 and data and data.get("ok") is True
                and type(data.get("accepted")) is int and data["accepted"]==1
                and type(data.get("changed")) is bool):
            return Decision("simulated","mission_operation_accepted")
        return Decision("review","mission_receipt_unconfirmed")
    if not 200<=status<300 or not data or data.get("ok") is not True or data.get("accepted") is not True:
        return Decision("review","unconfirmed_response")
    if kind=="activity":
        received,normalized,rejected=(count(data.get(k)) for k in ("received","normalized","rejected"))
        # Existing zero-normalized response omits excluded. A successful
        # normalized/excluded receipt includes it. Missing is never guessed
        # for a positive normalization.
        excluded=count(data.get("excluded",0 if normalized==0 and rejected==1 else None))
        if received!=1 or None in (normalized,rejected,excluded) or normalized+rejected+excluded!=1:
            return Decision("review","inconsistent_activity_receipt")
        if rejected:
            return Decision("review","activity_rejected")
        if excluded:
            # The server explicitly handled the observation and excluded it
            # from reward accounting (e.g. carrier trading). This is not a
            # failed delivery, and must not stop unrelated market reports.
            return Decision("simulated","activity_excluded_no_reward")
        # "changed:false" may be a duplicate already merged; accepted
        # normalization is not proof of a reward or durable server receipt.
        return Decision("simulated","activity_normalized")
    if kind not in KINDS or type(data.get("stored")) is not bool:
        return Decision("review","inconsistent_snapshot_receipt")
    if kind!="bgs" and data.get("kind")!=kind:
        return Decision("review","snapshot_kind_mismatch")
    if not isinstance(data.get("system"),str) or data["system"]!=payload.get("system") or not same_stamp(data.get("updatedAt"),payload.get("timestamp")):
        return Decision("review","snapshot_scope_mismatch")
    if kind!="bgs":
        expected=str(payload.get("marketId"))
        received=data.get("marketId")
        if type(received) not in (str,int) or not re.fullmatch(r"[0-9]{1,20}",str(received)) or str(received)!=expected:
            return Decision("review","snapshot_market_mismatch")
        if kind in ("market","facility_visit") and data.get("station")!=payload.get("stationName"):
            return Decision("review","snapshot_station_mismatch")
        if kind=="facility" and (data.get("facility")!=payload.get("facilityName") or data.get("bodyId")!=payload.get("bodyId")):
            return Decision("review","snapshot_facility_mismatch")
        if kind=="market" and (type(data.get("commodityCount")) is not int or data["commodityCount"]!=len(payload.get("commodities",[]))):
            return Decision("review","snapshot_commodity_count_mismatch")
    return Decision("simulated","snapshot_stored" if data["stored"] else "snapshot_accepted_not_stored")


def simulate_next(queue,scope,fixture,now):
    """Run exactly one offline fixture; no default transport or real send."""
    claim=queue.claim_delivery(scope,now)
    if claim is None:
        return {"status":"idle","reportingEnabled":False}
    try:
        route,body=prepare(claim["kind"],claim["payload"])
    except (ValueError,TypeError,KeyError):
        decision=Decision("review","invalid_local_report")
    else:
        try:
            status,raw=fixture(route,body)
            decision=classify(claim["kind"],claim["payload"],status,raw,claim["attempt"])
        except Exception:
            decision=Decision("review","transport_outcome_unknown")
    committed=queue.complete_delivery(scope,claim,decision,now)
    return {"status":decision.outcome if committed else "review","reason":decision.reason if committed else "claim_changed",
            "reportingEnabled":False,"uploadEligible":False}
