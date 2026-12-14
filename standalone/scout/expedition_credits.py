"""Persistent local cartographic *candidate* estimates, never production credits."""
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import tempfile

from expedition_session import scope
from exploration_diagnostics import body_id, bounded_integer
from inventory import stamp
from navigation_observation import address, label

MAX_BYTES = 2 * 1024 * 1024
MAX_CREDITS = 4000
MAX_EXCLUSIONS = 1000
KINDS = ("Scan","SAAScanComplete","PriorScan","BioComplete")


def candidate(row):
    if not isinstance(row,dict):
        return None
    sid,bid = address(row.get("address")),body_id(row.get("bodyId"))
    value,when = bounded_integer(row.get("amount")),stamp(row.get("observedAt"))
    kind = row.get("kind")
    if sid is None or bid is None or when is None or kind not in KINDS:
        return None
    result = {"address":sid,"bodyId":bid,"kind":kind,"amount":value,"observedAt":row["observedAt"]}
    if kind=="BioComplete":
        species = label(row.get("speciesId"))
        bonus = bounded_integer(row.get("possibleBonus"))
        if not species or (row.get("amount") is not None and (value is None or not 0<value<=10**12)):
            return None
        if row.get("possibleBonus") is not None and (value is None or bonus!=4*value):
            return None
        result.update(speciesId=species,possibleBonus=bonus)
    elif value is None or not 0<value<=10**12:
        return None
    return result


def key(row):
    return (row["address"],row["bodyId"],"Scan" if row["kind"]=="PriorScan" else row["kind"],row.get("speciesId",""))


def blank(status):
    return {"status":status,"historicalOnly":True,"coverage":"bounded_replay_not_complete",
            "estimate":None,"excludedEstimate":None,"scanCount":None,"mapCount":None,
            "currentSystemEstimate":None,"currentSystemExcluded":False,
            "priorScanCount":None,"bioCompleted":None,"bioBaseEstimate":None,"bioPossibleBonus":None,"bioUnknownValues":None}


def project_credits(value):
    value = value if isinstance(value,dict) else {}
    status = value.get("status")
    if status not in ("disabled","missing","scope_unverified","recovering","invalid","unavailable","limited","candidate_estimates"):
        status = "disabled"
    result = blank(status)
    if status=="candidate_estimates":
        fields = ("estimate","excludedEstimate","scanCount","mapCount","currentSystemEstimate")
        values = {k:bounded_integer(value.get(k)) for k in fields}
        if (any(v is None for v in values.values()) or values["scanCount"]+values["mapCount"]>MAX_CREDITS
                or values["currentSystemEstimate"]>values["estimate"]
                or type(value.get("currentSystemExcluded")) is not bool
                or value.get("historicalOnly") is not True
                or value.get("coverage")!="bounded_replay_not_complete"):
            return blank("invalid")
        extras = {k:bounded_integer(value.get(k,0)) for k in ("priorScanCount","bioCompleted","bioBaseEstimate","bioPossibleBonus","bioUnknownValues")}
        if (any(v is None for v in extras.values()) or extras["priorScanCount"]>values["scanCount"]
                or extras["bioUnknownValues"]>extras["bioCompleted"]
                or extras["bioCompleted"]+values["scanCount"]+values["mapCount"]>MAX_CREDITS
                or extras["bioPossibleBonus"]>4*extras["bioBaseEstimate"]):
            return blank("invalid")
        result.update(**values,**extras,currentSystemExcluded=value["currentSystemExcluded"])
    return result


class ExpeditionCredits:
    def __init__(self, session):
        self.session = session
        self.root = session.root/"expedition-candidates"

    def _record(self,snapshot,directory):
        record,status = self.session.load()
        if status!="loaded":
            return None,status
        identity = scope(snapshot,directory)
        if identity is None or any(record[k]!=identity[k] for k in ("commander","folder")):
            return None,"scope_unverified"
        return record,"loaded"

    def _load(self, record):
        path = self.root/(record["id"]+".json")
        empty = {"schema":1,"id":record["id"],"startedAt":record["startedAt"],"credits":[],"exclusions":{}}
        try:
            with path.open("rb") as stream:
                raw = stream.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:
                return None,"invalid"
            data = json.loads(raw)
            if (not isinstance(data,dict) or set(data)!=set(empty) or type(data["schema"]) is not int or data["schema"]!=1
                    or data["id"]!=record["id"] or data["startedAt"]!=record["startedAt"]
                    or not isinstance(data["credits"],list) or len(data["credits"])>MAX_CREDITS
                    or not isinstance(data["exclusions"],dict) or len(data["exclusions"])>MAX_EXCLUSIONS):
                return None,"invalid"
            rows = [candidate(x) for x in data["credits"]]
            start,end = stamp(record["startedAt"]),stamp(record["endedAt"])
            if (any(x is None for x in rows) or len({key(x) for x in rows})!=len(rows)
                    or any((not start-timedelta(days=1)<=stamp(x["observedAt"])<=start if x["kind"]=="PriorScan" else stamp(x["observedAt"])<=start)
                           or end is not None and stamp(x["observedAt"])>end for x in rows)
                    or any(address(k)!=k or stamp(v) is None or stamp(v)<start for k,v in data["exclusions"].items())):
                return None,"invalid"
            data["credits"]=rows
            return data,"loaded"
        except FileNotFoundError:
            return empty,"missing"
        except OSError:
            return None,"unavailable"
        except (ValueError,UnicodeError,RecursionError):
            return None,"invalid"

    def _save(self,data):
        raw = json.dumps(data,ensure_ascii=True,separators=(",",":")).encode("ascii")
        if len(raw)>MAX_BYTES:
            raise ValueError("Development credit store limit reached")
        self.root.mkdir(parents=True,exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.root,prefix="candidate-",suffix=".tmp",delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary,self.root/(data["id"]+".json"))
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def ingest(self,snapshot,directory,now=None):
        record,status = self._record(snapshot,directory)
        if record is None:
            return blank(status)
        data,status = self._load(record)
        if data is None:
            return blank(status)
        survey = snapshot.get("shadowSurveyor") or {}
        if survey.get("status") not in ("observed","no_observations"):
            return blank("limited" if survey.get("status")=="limited" else "recovering")
        rows = survey.get("creditCandidates",[])
        if not isinstance(rows,list) or len(rows)>2000:
            return blank("invalid")
        now = now or datetime.now(timezone.utc)
        last = stamp(snapshot["observation"]["timestamp"])
        start,end = stamp(record["startedAt"]),stamp(record["endedAt"])
        if now.tzinfo is None or last>now:
            return blank("invalid")
        known = {key(row) for row in data["credits"]}
        added = False
        for raw in rows:
            row = candidate(raw)
            if row is None:
                return blank("invalid")
            when = stamp(row["observedAt"])
            if row["kind"]=="PriorScan" or when<=start or when>last or when>now or (end is not None and when>end):
                continue
            if key(row) in known:
                continue
            if len(data["credits"])>=MAX_CREDITS:
                return blank("limited")
            data["credits"].append(row)
            known.add(key(row))
            added = True
        if added:
            try:
                self._save(data)
            except (OSError,ValueError):
                return blank("unavailable")
        return self._view(data,snapshot)

    def _view(self,data,snapshot):
        sid = address(((snapshot.get("navigationObservation") or {}).get("system") or {}).get("address"))
        included,excluded = [],[]
        for row in data["credits"]:
            cutoff = data["exclusions"].get(row["address"])
            (excluded if cutoff and stamp(row["observedAt"])<=stamp(cutoff) else included).append(row)
        carto = [x for x in included if x["kind"]!="BioComplete"]
        bio = [x for x in included if x["kind"]=="BioComplete"]
        return {**blank("candidate_estimates"),
                "estimate":sum(x["amount"] for x in carto),
                "excludedEstimate":sum(x["amount"] for x in excluded if x["kind"]!="BioComplete"),
                "scanCount":sum(x["kind"] in ("Scan","PriorScan") for x in carto),
                "mapCount":sum(x["kind"]=="SAAScanComplete" for x in carto),
                "currentSystemEstimate":sum(x["amount"] for x in carto if x["address"]==sid),
                "currentSystemExcluded":sid in data["exclusions"],
                "priorScanCount":sum(x["kind"]=="PriorScan" for x in carto),
                "bioCompleted":len(bio),"bioBaseEstimate":sum(x["amount"] or 0 for x in bio),
                "bioPossibleBonus":sum(x["possibleBonus"] or 0 for x in bio),
                "bioUnknownValues":sum(x["amount"] is None for x in bio)}

    def exclude(self,snapshot,directory,undo=False,now=None):
        record,status = self._record(snapshot,directory)
        if record is None or record["endedAt"] is not None:
            raise ValueError("Active matching development expedition required")
        sid = address(((snapshot.get("navigationObservation") or {}).get("system") or {}).get("address"))
        if sid is None:
            raise ValueError("Observed system address required")
        data,status = self._load(record)
        if data is None:
            raise ValueError("Existing candidate store unavailable; retained")
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None or now<stamp(record["startedAt"]) or now<stamp(snapshot["observation"]["timestamp"]):
            raise ValueError("Inconsistent clock")
        if undo:
            data["exclusions"].pop(sid,None)
        elif sid not in data["exclusions"]:
            if len(data["exclusions"])>=MAX_EXCLUSIONS:
                raise ValueError("Exclusion limit reached")
            data["exclusions"][sid]=now.isoformat()
        self._save(data)
        return self._view(data,snapshot)


    def prior_options(self,snapshot,directory):
        record,status = self._record(snapshot,directory)
        if record is None or record["endedAt"] is not None:
            return []
        data,status = self._load(record)
        if data is None:
            return []
        survey = snapshot.get("shadowSurveyor") or {}
        sid = address(((snapshot.get("navigationObservation") or {}).get("system") or {}).get("address"))
        context = survey.get("systemContext") or {}
        if survey.get("status")!="observed" or sid is None or sid!=address(context.get("address")) or sid in data["exclusions"]:
            return []
        evidence = survey.get("priorScanEvidence")
        if not isinstance(evidence,list) or len(evidence)>2000:
            return []
        start = stamp(record["startedAt"])
        known = {key(row) for row in data["credits"]}
        result = {}
        for item in evidence:
            row = candidate(item)
            if row is None or row["kind"]!="Scan" or row["address"]!=sid or key(row) in known:
                continue
            observed = stamp(row["observedAt"])
            if not start-timedelta(days=1)<=observed<=start:
                continue
            # Only a journal-observed scan value, with no observed sale after it.
            # Never automatically include mapping gain acquired before start.
            result[row["bodyId"]] = {**row,"kind":"PriorScan","name":label(item.get("name"))}
        return sorted(result.values(),key=lambda row:(-row["amount"],row["bodyId"]))[:80]

    def include_previous(self,snapshot,directory,body_ids,*,expected_marker,expected_rows):
        if (not isinstance(body_ids,list) or not 1<=len(body_ids)<=30
                or any(not isinstance(x,str) for x in body_ids) or len(set(body_ids))!=len(body_ids)):
            raise ValueError("Select 1–30 prior scan candidates")
        record,status = self._record(snapshot,directory)
        if record is None or record["id"]!=expected_marker or record["endedAt"] is not None:
            raise ValueError("Expedition changed; reopen the selection")
        options = {x["bodyId"]:x for x in self.prior_options(snapshot,directory)}
        if (not isinstance(expected_rows,dict) or any(x not in options or options[x]!=expected_rows.get(x) for x in body_ids)):
            raise ValueError("System or scan selection changed; reopen the selection")
        data,status = self._load(record)
        if data is None or len(data["credits"])+len(body_ids)>MAX_CREDITS:
            raise ValueError("Candidate store unavailable or full")
        data["credits"].extend(candidate(options[x]) for x in body_ids)
        self._save(data)
        return self._view(data,snapshot)

    def history(self,snapshot,directory):
        rows = []
        for marker in self.session.history(snapshot,directory):
            data,status = self._load(marker)
            view = self._view(data,{}) if data is not None else blank(status)
            rows.append({"startedAt":marker["startedAt"],"endedAt":marker["endedAt"],"credits":view})
        return rows
