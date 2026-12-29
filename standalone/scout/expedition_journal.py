"""Read-only, commander-scoped expedition journal for the local Scout Deck.

Observed milestones are captured in the shared ledger. Older credited activity
and sales are reconstructed from existing rows, not from unverified alerts or
a replay of historical game files. Queries run only on an explicit UI request.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
from time import monotonic
from statistics import median

from inventory import stamp
from navigation_observation import label
from surveyor_migration import destination

PAGE_SIZE = 8
FILTERS = {
    "highlights": ("first_system","high_value","bio_signals","first_footfall","codex","bio_collection","carto_sale","bio_sale"),
    "all": (),
    "cartography": ("system","survey_complete","scan","map","prior_scan","first_system","first_body","high_value"),
    "biology": ("bio_signals","bio_collection","first_footfall"),
    "codex": ("codex",),
    "payouts": ("carto_sale","bio_sale"),
}
ACTIONS = ("journal_open","journal_refresh","journal_older","journal_newer","journal_prev","journal_next",
           *("journal_filter_"+key for key in FILTERS))
KINDS = set(FILTERS["cartography"]+FILTERS["biology"]+FILTERS["codex"]+FILTERS["payouts"])
MAX_PROJECT_BYTES = 12000

def scoped_commander(snapshot, generation, age):
    # Complete named historical observations remain useful after game shutdown.
    # Never use a former commander's data after a folder or identity change.
    if not isinstance(snapshot,dict) or snapshot.get("status")!="observed" or snapshot.get("unread") is not False:
        return None
    obs=snapshot.get("observation")
    if not isinstance(obs,dict) or type(age) not in (int,float) or not 0 <= age <= 5:
        return None
    commander,when=label(obs.get("commander")),stamp(obs.get("timestamp"))
    if not commander or when is None or when>datetime.now(timezone.utc):
        return None
    return generation,commander

def text(value, n=180):
    return value[:n] if isinstance(value,str) else ""

def amount(value):
    return value if type(value) is int and 0 <= value <= 10**15 else None

def empty(status="idle", revision=0):
    return {"status":status,"revision":revision}

# All columns are display evidence only. The existing accounting exclusion cutoffs
# are applied exactly; excluded observations remain visible in the chronology.
CREDIT_ROWS = """
SELECT CASE c.kind WHEN 'PriorScan' THEN 'prior_scan' WHEN 'SAAScanComplete' THEN 'map' ELSE 'scan' END AS kind,
       c.occurred_at, c.address, c.body_id, '' AS system_name, '' AS body_name,
       '' AS detail, c.amount, CASE WHEN x.address IS NOT NULL AND
          (c.rowid <= x.cutoff_rowid OR c.occurred_at < x.marked_at) THEN 1 ELSE 0 END AS excluded,
       c.digest AS ref, '' AS species_id
FROM expedition_credits c LEFT JOIN expedition_exclusions x
  ON x.expedition_id=c.expedition_id AND x.address=c.address
WHERE c.expedition_id=:eid
UNION ALL
SELECT 'bio_collection', c.occurred_at,c.address,c.body_id,'','','',c.base,
       CASE WHEN x.address IS NOT NULL AND (c.rowid<=x.cutoff_bio_rowid OR c.occurred_at<x.marked_at) THEN 1 ELSE 0 END,
       c.species_id,c.species_id
FROM expedition_bio_credits c LEFT JOIN expedition_exclusions x
 ON x.expedition_id=c.expedition_id AND x.address=c.address
WHERE c.expedition_id=:eid
UNION ALL
SELECT 'carto_sale',timestamp,'','','','','',total,0,digest,''
FROM sales WHERE commander=:cmdr AND timestamp>:start AND (:end IS NULL OR timestamp<=:end)
UNION ALL
SELECT 'bio_sale',timestamp,'','','','','',amount,0,digest,''
FROM expedition_bio_sales WHERE expedition_id=:eid
"""
OBS_ROWS = """
UNION ALL SELECT kind,occurred_at,address,body_id,system_name,body_name,detail,NULL,0,item_key,''
FROM expedition_log WHERE expedition_id=:eid
"""
SUMMARY = """
SELECT COUNT(DISTINCT NULLIF(address,'')) systems,
       SUM(CASE WHEN kind IN ('scan','prior_scan') THEN 1 ELSE 0 END) scans,
       SUM(CASE WHEN kind='map' THEN 1 ELSE 0 END) maps,
       SUM(CASE WHEN kind='bio_collection' THEN 1 ELSE 0 END) specimens,
       SUM(CASE WHEN kind IN ('scan','prior_scan','map') AND excluded=0 THEN COALESCE(amount,0) ELSE 0 END) cartoEstimate,
       SUM(CASE WHEN kind='bio_collection' AND excluded=0 THEN COALESCE(amount,0) ELSE 0 END) bioBase,
       SUM(CASE WHEN kind='bio_collection' AND excluded=0 AND amount IS NULL THEN 1 ELSE 0 END) unpricedBio,
       SUM(CASE WHEN kind='carto_sale' THEN COALESCE(amount,0) ELSE 0 END) cartoPaid,
       SUM(CASE WHEN kind='bio_sale' THEN COALESCE(amount,0) ELSE 0 END) bioPaid
FROM records
"""

def _read_info(db, table, commander, address, body=None):
    # Fixed internal table names; never interpolate user-selected identifiers.
    if table=="systems":
        row=db.execute("SELECT info FROM systems WHERE commander=? AND address=?",(commander,address)).fetchone()
    else:
        row=db.execute("SELECT info FROM bodies WHERE commander=? AND address=? AND body_id=?",(commander,address,body)).fetchone()
    value=json.loads(row[0]) if row else {}
    return value if isinstance(value,dict) else {}

def _latest_carto_audit(db, commander):
    """Read the newest locally observed sale group, independent of expedition.
    Earlier databases have no prospective audit evidence.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='carto_sale_audit'").fetchone():
        return None
    row=db.execute("SELECT * FROM carto_sale_audit WHERE commander=? ORDER BY timestamp DESC,rowid DESC LIMIT 1",
                   (commander,)).fetchone()
    if row is None:
        return None
    totals=db.execute(
        "SELECT COUNT(*) AS pages,COUNT(base) AS base_count,SUM(base) AS base,"
        "COUNT(bonus) AS bonus_count,SUM(bonus) AS bonus,COUNT(paid) AS paid_count,SUM(paid) AS paid "
        "FROM carto_sale_audit WHERE commander=? AND batch_key=?", (commander,row["batch_key"])).fetchone()
    out={"time":row["timestamp"],"scope":row["scope"],"estimate":row["estimate"],
         "pages":totals["pages"],"knownSystems":row["known_systems"],"reportedSystems":row["reported_systems"],
         "priorUnattributed":bool(row["prior_unattributed"]),
         "grouped":row["batch_key"].startswith("dock:")}
    for field in ("base","bonus","paid"):
        out[field]=totals[field] if totals[field+"_count"]==totals["pages"] else None
    return out

def _project_carto_audit(value):
    if not isinstance(value,dict) or stamp(value.get("time")) is None:
        return None
    scope=value.get("scope")
    if scope not in ("named","named_partial","portfolio"):
        return None
    pages,known,reported=(amount(value.get(k)) for k in ("pages","knownSystems","reportedSystems"))
    if not pages or known is None or reported is None:
        return None
    if scope=="named" and (not reported or known!=reported) or scope=="named_partial" and (not reported or known>=reported) or scope=="portfolio" and reported:
        return None
    out={"time":text(value["time"],40),"scope":scope,"pages":pages,"knownSystems":known,"reportedSystems":reported,
         "priorUnattributed":value.get("priorUnattributed") is not False,"grouped":value.get("grouped") is True}
    out.update({k:amount(value.get(k)) for k in ("estimate","base","bonus","paid")})
    return out

CARTO_QUALIFICATIONS=("baseline","coverage_gap","incomplete_receipts","unpriced_data","small_sample","no_activity","qualified")
CARTO_HISTORY=8
CARTO_MIN_SAMPLES=5

def _carto_learning(db, commander):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='carto_checkpoints'").fetchone():
        return None
    rows=db.execute("SELECT confirmed_at,model,estimate,base,bonus,paid,receipts,unpriced,qualification "
                    "FROM carto_checkpoints WHERE commander=? ORDER BY id DESC LIMIT ?", (commander,CARTO_HISTORY)).fetchall()
    if not rows:
        return None
    model=rows[0]["model"]
    samples=db.execute("SELECT estimate,base,bonus FROM carto_checkpoints WHERE commander=? AND model=? "
                       "AND qualification='qualified' ORDER BY id DESC LIMIT 10",(commander,model)).fetchall()
    ratios=[(r["base"]+r["bonus"])/r["estimate"] for r in samples if r["estimate"]>=1000000 and r["base"]+r["bonus"]>=1000000]
    mid=median(ratios) if ratios else None
    factor=None
    # Stable, persistent same-direction bias only. A wide spread, inconsistent
    # sign, or extreme regime implies a formula/scope review, not a multiplier.
    state="collecting"
    if len(ratios)>=CARTO_MIN_SAMPLES:
        consistent=all(.5<=r<=2 for r in ratios) and median(abs(r-mid) for r in ratios)<=.10
        if not consistent:
            state="variable"
        elif .90<=mid<=1.10:
            state="within_tolerance"
        elif sum(r<.90 if mid<.90 else r>1.10 for r in ratios)*5 < len(ratios)*4:
            state="variable"
        else:
            state="adjusted_preview"
            factor=round(max(.85,min(1.15,1+(mid-1)*.5)),4)
    return {"history":[{"at":r["confirmed_at"],"estimate":r["estimate"],"base":r["base"],"bonus":r["bonus"],
                         "paid":r["paid"],"receipts":r["receipts"],"unpriced":r["unpriced"],"qualification":r["qualification"]}
                        for r in rows],"model":model,"samples":len(ratios),"state":state,
            "medianRatio":round(mid,4) if mid is not None and 0<=mid<=100 else None,"factor":factor}

def _project_carto_learning(value):
    if not isinstance(value,dict) or not isinstance(value.get("history"),list):
        return None
    history=[]
    for row in value["history"][:CARTO_HISTORY]:
        if not isinstance(row,dict) or stamp(row.get("at")) is None or row.get("qualification") not in CARTO_QUALIFICATIONS:
            continue
        history.append({"at":text(row["at"],40),"qualification":row["qualification"],
                        **{k:amount(row.get(k)) for k in ("estimate","base","bonus","paid","receipts","unpriced")}})
    if not history:
        return None
    state=value.get("state")
    factor=value.get("factor")
    ratio=value.get("medianRatio")
    samples=amount(value.get("samples"))
    if state not in ("collecting","variable","within_tolerance","adjusted_preview") or samples is None or samples>10:
        return None
    factor=factor if state=="adjusted_preview" and samples>=CARTO_MIN_SAMPLES and type(factor) in (int,float) and .85<=factor<=1.15 else None
    ratio=ratio if type(ratio) in (int,float) and 0<=ratio<=100 else None
    return {"history":history,"model":text(value.get("model"),100),"samples":samples,"state":state,
            "medianRatio":ratio,"factor":factor}

def _project_carto_controls(value):
    if not isinstance(value,dict):
        return None
    status=value.get("status")
    return {"canConfirm":value.get("canConfirm") is True,
            "status":status if status in ("idle","pending","confirmed","cancelled","unavailable") else "idle",
            "rawForecast":amount(value.get("rawForecast")),"forecastModel":text(value.get("forecastModel"),100)}

def read_journal(root, commander, index=0, page=0, category="highlights"):
    if not isinstance(category,str) or category not in FILTERS or type(index) is not int or type(page) is not int or min(index,page)<0:
        return empty("unavailable")
    target=destination(root)
    if not target.is_file():
        return empty("no_ledger")
    deadline=monotonic()+2.5
    try:
        with closing(sqlite3.connect(target.resolve().as_uri()+"?mode=ro",uri=True,timeout=.5)) as db:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.set_progress_handler(lambda: int(monotonic()>deadline),1000)
            # A single consistent snapshot while the game continues logging.
            db.execute("BEGIN")
            audit=_latest_carto_audit(db,commander)
            learning=_carto_learning(db,commander)
            count=db.execute("SELECT COUNT(*) FROM expeditions WHERE commander=?",(commander,)).fetchone()[0]
            if not count:
                return {**empty("no_expeditions"),"cartoAudit":audit,"cartoLearning":learning}
            index=min(index,count-1)
            expedition=db.execute("SELECT id,started_at,ended_at FROM expeditions WHERE commander=? ORDER BY id DESC LIMIT 1 OFFSET ?",
                                  (commander,index)).fetchone()
            params={"eid":expedition["id"],"cmdr":commander,"start":expedition["started_at"],"end":expedition["ended_at"]}
            if stamp(params["start"]) is None or (params["end"] is not None and stamp(params["end"]) is None):
                return empty("unavailable")
            has_log=bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='expedition_log'").fetchone())
            # Old ledgers with the pre-biology schema can be viewed only after
            # the ordinary additive Surveyor migration runs; do not write here.
            cte="WITH records AS ("+CREDIT_ROWS+(OBS_ROWS if has_log else "")+") "
            report=dict(db.execute(cte+SUMMARY,params).fetchone())
            detail_count=db.execute("SELECT COUNT(*) FROM expedition_log WHERE expedition_id=:eid",params).fetchone()[0] if has_log else 0
            kinds=FILTERS[category]
            where=""
            if kinds:
                params.update({f"k{i}":k for i,k in enumerate(kinds)})
                where=" WHERE kind IN ("+",".join(f":k{i}" for i in range(len(kinds)))+")"
            total=db.execute(cte+"SELECT COUNT(*) FROM records"+where,params).fetchone()[0]
            page=min(page,max(0,(total-1)//PAGE_SIZE))
            params.update(limit=PAGE_SIZE,offset=page*PAGE_SIZE)
            rows=[]
            for row in db.execute(cte+"SELECT * FROM records"+where+
                    " ORDER BY occurred_at DESC,kind,ref,address,body_id LIMIT :limit OFFSET :offset",params):
                addr,bid=row["address"],row["body_id"]
                system=_read_info(db,"systems",commander,addr) if addr and not row["system_name"] else {}
                body=_read_info(db,"bodies",commander,addr,bid) if addr and bid and (not row["body_name"] or row["species_id"]) else {}
                detail=row["detail"]
                if row["species_id"]:
                    samples=body.get("bioSamples") or {}
                    specimen=samples.get(row["species_id"]) if isinstance(samples,dict) else {}
                    detail=(specimen.get("species") if isinstance(specimen,dict) else None) or row["species_id"]
                rows.append({"kind":row["kind"],"time":row["occurred_at"],
                             "system":row["system_name"] or system.get("name") or ("System "+addr if addr else ""),
                             "body":row["body_name"] or body.get("name") or ("Body "+bid if bid else ""),
                             "detail":detail,"amount":row["amount"],"excluded":bool(row["excluded"])})
            return {"status":"ready","index":index,"expeditionCount":count,"startedAt":params["start"],"endedAt":params["end"],
                    "category":category,"page":page,"total":total,"detailCount":detail_count,
                    "summary":{key:value or 0 for key,value in report.items()},"rows":rows,"cartoAudit":audit,"cartoLearning":learning}
    except (OSError,sqlite3.Error,ValueError,TypeError,OverflowError,RecursionError):
        return empty("unavailable")

def project(value):
    """Strict bounded detached projection; never pass ledger paths or identifiers."""
    if not isinstance(value,dict):
        return empty()
    revision=amount(value.get("revision")) or 0
    status=value.get("status")
    if status!="ready":
        out=empty(status if status in ("idle","loading","identity_unverified","no_ledger","no_expeditions","unavailable") else "unavailable",revision)
        if status=="no_expeditions":
            out["cartoAudit"]=_project_carto_audit(value.get("cartoAudit"))
            out["cartoLearning"]=_project_carto_learning(value.get("cartoLearning"))
            out["cartoControls"]=_project_carto_controls(value.get("cartoControls"))
        return out
    out={"status":"ready","revision":revision,"cartoAudit":_project_carto_audit(value.get("cartoAudit")),
         "cartoLearning":_project_carto_learning(value.get("cartoLearning")),
         "cartoControls":_project_carto_controls(value.get("cartoControls"))}
    for key in ("index","expeditionCount","page","total","detailCount"):
        number=amount(value.get(key))
        if number is None:
            return empty("unavailable",revision)
        out[key]=number
    for key in ("startedAt","endedAt"):
        v=value.get(key)
        if key=="endedAt" and v is None:
            out[key]=None
        elif stamp(v) is not None and isinstance(v,str):
            out[key]=v[:40]
        else:
            return empty("unavailable",revision)
    if not isinstance(value.get("category"),str) or value.get("category") not in FILTERS or not isinstance(value.get("rows"),list):
        return empty("unavailable",revision)
    out["category"]=value["category"]
    summary=value.get("summary")
    if not isinstance(summary,dict):
        return empty("unavailable",revision)
    out["summary"]={key:amount(summary.get(key)) for key in
       ("systems","scans","maps","specimens","cartoEstimate","bioBase","unpricedBio","cartoPaid","bioPaid")}
    out["rows"]=[]
    for row in value["rows"][:PAGE_SIZE]:
        if not isinstance(row,dict) or not isinstance(row.get("kind"),str) or row.get("kind") not in KINDS or stamp(row.get("time")) is None:
            continue
        out["rows"].append({"kind":row["kind"],"time":text(row["time"],40),
                            "system":text(row.get("system"),128),"body":text(row.get("body"),128),
                            "detail":text(row.get("detail"),128),"amount":amount(row.get("amount")),
                            "excluded":row.get("excluded") is True})
    # Bound even escaped non-ASCII input, without dropping page rows.
    while len(json.dumps(out,ensure_ascii=True).encode("ascii"))>MAX_PROJECT_BYTES:
        for row in out["rows"]:
            for key in ("system","body","detail"):
                row[key]=row[key][:max(24,len(row[key])//2)]
        if all(len(row[key])<=24 for row in out["rows"] for key in ("system","body","detail")):
            break
    return out

class JournalBrowser:
    """Owner-thread browser state; any SQLite query runs on a separate worker."""
    def __init__(self,root,worker=None):
        self.root=Path(root)
        self.worker=worker or ThreadPoolExecutor(max_workers=1,thread_name_prefix="ExpeditionJournal")
        self.future=None
        self.scope=None
        self.value=empty()
        self.revision=0
        self.closed=False

    def view(self, scope):
        if scope!=self.scope:
            self.scope=scope
            self.value=empty("identity_unverified" if scope is None else "idle",self.revision)
            if self.future is not None:
                self.future.cancel()
                self.future=None
        if self.future is not None and self.future.done():
            future,self.future=self.future,None
            try:
                self.value=project({**future.result(),"revision":self.revision})
            except Exception:
                self.value=empty("unavailable",self.revision)
        return self.value

    def request(self,action,scope):
        if self.closed or action not in ACTIONS:
            return False
        current=self.view(scope)
        if self.future is not None:
            return False
        self.revision+=1
        if scope is None:
            self.value=empty("identity_unverified",self.revision)
            return True
        index,page,category=current.get("index",0),current.get("page",0),current.get("category","highlights")
        if action=="journal_open":
            index,page,category=0,0,"highlights"
        elif action=="journal_older":
            index,page=index+1,0
        elif action=="journal_newer":
            index,page=max(0,index-1),0
        elif action=="journal_prev":
            page=max(0,page-1)
        elif action=="journal_next":
            page+=1
        elif action.startswith("journal_filter_"):
            page,category=0,action.removeprefix("journal_filter_")
        self.value=empty("loading",self.revision)
        self.future=self.worker.submit(read_journal,self.root,scope[1],index,page,category)
        return True

    def close(self):
        self.closed=True
        if self.future is not None:
            self.future.cancel()
        self.future=None
        self.value=empty()
        self.worker.shutdown(wait=False,cancel_futures=True)
