"""Bounded earlier-session journal recovery for historical activity context.

Never imports old candidate rows, trusts a saved balance, or writes journals.
Only complete, same-commander sessions with a terminal Shutdown are considered.
File availability is not proof that all gameplay was captured.
"""
from datetime import timedelta
import json
import os
import re

from activity_preview import ActivityPreview
from inventory import stamp

NAME=re.compile(r"(Journal\.\d{4}-\d{2}-\d{2}T\d{6})\.(\d+)\.log\Z",re.I)
MAX_FILES=8
MAX_BYTES=16*1024*1024
MAX_LINE=256*1024
MAX_ENTRIES=4096
MAX_SESSIONS=3
MAX_AGE=timedelta(days=7)



CATEGORIES={"MissionCompleted":"Missions","MarketSell":"Trade","RedeemVoucher":"Combat",
            "SellExplorationData":"Exploration","MultiSellExplorationData":"Exploration",
            "ColonisationContribution":"Colonization","ColonisationConstructionDepot":"Colonization",
            "MiningRefined":"Mining","SellOrganicData":"Exobiology"}

def safe_text(value):
    return "".join(c for c in value[:180] if c.isprintable()) if isinstance(value,str) else ""

def amount(value,limit=10**13):
    return value if type(value) is int and 0<=value<=limit else None

def session_view(preview,session,*,closed=False):
    """Local-only projection of bounded retained activity observations, not a ledger."""
    rows=[]
    for raw in preview.get("rows",[])[-300:]+preview.get("personalRows",[])[-300:]:
        if not isinstance(raw,dict):
            continue
        category=CATEGORIES.get(raw.get("event"))
        when=stamp(raw.get("timestamp"))
        if not category or when is None:
            continue
        status=safe_text(raw.get("status"))
        value=None
        unit=""
        if status=="candidate":
            if category=="Trade":
                value=amount(raw.get("profit"))
                unit="profit Cr"
            elif category in ("Combat","Exploration"):
                value=amount(raw.get("amount"))
                unit="Cr"
            elif raw.get("event")=="ColonisationContribution":
                contributions=raw.get("contributions")
                if isinstance(contributions,list) and 0<len(contributions)<=64:
                    amounts=[amount(x.get("amount"),25000) if isinstance(x,dict) else None for x in contributions]
                    if all(n is not None for n in amounts):
                        value=sum(amounts)
                        unit="t delivered"
        if status=="observed_local" and category in ("Mining","Exobiology"):
            value=amount(raw.get("personalValue"),6*10**15)
            unit="t refined" if category=="Mining" else "Cr"
        rows.append({"time":when.isoformat(),"category":category,"event":safe_text(raw.get("event")),
                     "system":safe_text(raw.get("system")),"station":safe_text(raw.get("station")),
                     "status":status,"value":value,"unit":unit,"detail":safe_text(raw.get("detail")),
                     "base":amount(raw.get("base"),3*10**15) if category=="Exobiology" and value is not None else None,
                     "bonus":amount(raw.get("bonus"),3*10**15) if category=="Exobiology" and value is not None else None})
    rows.sort(key=lambda row:row["time"])
    totals={k:{"count":0,"qualifiedValue":None} for k in dict.fromkeys(CATEGORIES.values())}
    for row in rows:
        total=totals[row["category"]]
        total["count"]+=1
        if row["value"] is not None:
            total["qualifiedValue"]=(total["qualifiedValue"] or 0)+row["value"]
    return {"session":session,"closed":closed,"rows":rows,"totals":totals,
            "omitted":(amount(preview.get("omitted")) or 0)+(amount(preview.get("personalOmitted")) or 0),"gap":preview.get("gapObserved") is True}

def history_view(snapshot,session,archive):
    """Never show old commander data or unqualified partial reads."""
    if snapshot.get("status")!="observed" or snapshot.get("unread") is not False:
        return None
    preview=snapshot.get("activityPreview")
    if not isinstance(preview,dict) or preview.get("gapObserved") is True:
        return None
    obs=snapshot.get("observation") or {}
    commander=obs.get("commander")
    if not isinstance(commander,str) or not commander or not session:
        return None
    current=session_view(preview,session,closed=obs.get("shutdown_observed") is True)
    return {"commander":safe_text(commander),"sessions":[current]+list(reversed(archive[-MAX_SESSIONS:])),
            "coverage":"Current retained rows and up to three verified prior journal sessions; not lifetime history."}

def read_session(parts,commander,version,seed,current_time,*,archive=None,
                 preview_factory=ActivityPreview,max_age=MAX_AGE,on_verified=None,max_bytes=None,cancelled=None):
    """Return only an in-memory context from a stable complete session."""
    preview=preview_factory()
    bytes_read=0
    last=None
    loaded=False
    ended=False
    handoff=None
    for expected,path in enumerate(parts,1):
        with path.open("rb") as stream:
            before=os.fstat(stream.fileno())
            first=True
            while True:
                if cancelled is not None and cancelled():
                    return None
                line=stream.readline(MAX_LINE+1)
                if not line:
                    break
                bytes_read+=len(line)
                if max_bytes is not None and bytes_read>max_bytes:
                    return None
                if ended or len(line)>MAX_LINE or not line.endswith(b"\n"):
                    return None
                event=json.loads(line)
                if not isinstance(event,dict):
                    return None
                kind=event.get("event")
                when=stamp(event.get("timestamp"))
                if (not isinstance(kind,str) or when is None or when>=current_time
                        or current_time-when>max_age or last is not None and when<last):
                    return None
                last=when
                if first:
                    first=False
                    if (kind!="Fileheader" or type(event.get("part")) is not int
                            or event["part"]!=expected or event.get("gameversion")!=version):
                        return None
                    continue
                if kind in ("Commander","LoadGame"):
                    name=event.get("Name" if kind=="Commander" else "Commander")
                    if name!=commander:
                        return None
                if kind=="LoadGame":
                    if loaded:
                        return None
                    loaded=True
                    preview.observe(commander,event)
                    if seed is not None:
                        preview.restore_context(seed)
                    continue
                if not loaded:
                    # Pre-load inventory/location cannot establish provenance.
                    continue
                if kind=="Shutdown":
                    handoff=preview.context() if not preview.gap else None
                    ended=True
                else:
                    preview.observe(commander,event)
            after=os.fstat(stream.fileno())
            if first or (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)!=(
                    after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns):
                return None
            final=path.stat()
            if (final.st_dev,final.st_ino,final.st_size,final.st_mtime_ns)!=(
                    after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns):
                return None
    if loaded and ended and handoff is not None and on_verified is not None:
        on_verified(preview)
    if loaded and ended and handoff is not None and archive is not None:
        match=NAME.fullmatch(parts[0].name)
        if match:
            archive.append(session_view(preview.snapshot(),match[1],closed=True))
    return handoff if loaded and ended else None


def recover(directory,current,commander,version,current_time,*,archive=None):
    """Recover up to three recent complete filename sessions, at most 16 MiB."""
    current_match=NAME.fullmatch(current.name)
    if (current_match is None or int(current_match[2])!=1 or not commander
            or not version or current_time is None):
        return None,"not_eligible"
    groups={}
    try:
        for i,path in enumerate(directory.iterdir()):
            if i>=MAX_ENTRIES:
                return None,"directory_limit"
            match=NAME.fullmatch(path.name)
            if match is None or match[1]>=current_match[1] or not path.is_file():
                continue
            parts=groups.setdefault(match[1],{})
            part=int(match[2])
            parts[part]=path if part not in parts else None
        selected=[]
        files=0
        size=0
        for name in sorted(groups,reverse=True)[:MAX_SESSIONS]:
            group=groups[name]
            if not group or max(group)>MAX_FILES or set(group)!=set(range(1,max(group)+1)) or any(p is None for p in group.values()):
                if not selected:
                    return None,"history_incomplete"
                break
            paths=[group[i] for i in range(1,max(group)+1)]
            n=sum(p.stat().st_size for p in paths)
            if files+len(paths)>MAX_FILES or size+n>MAX_BYTES:
                if not selected:
                    return None,"history_limit"
                break
            files+=len(paths)
            size+=n
            selected.append(paths)
        if not selected:
            return None,"no_prior_session"
        seed=None
        # A rejected older session is a boundary. Newer complete observations
        # may establish their own baseline without inheriting older context.
        for parts in reversed(selected):
            seed=read_session(parts,commander,version,seed,current_time,archive=archive)
        return (seed,"recovered_pending_confirmation") if seed is not None else (None,"history_unverified")
    except (OSError,ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        return None,"history_unavailable"
