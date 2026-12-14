"""Local development expedition boundaries, not an earnings ledger.

The desktop instance lock owns writes. No production DB, automatic starts,
journal-derived credits, or reporting. Unknown/corrupt files are retained.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import uuid

from inventory import stamp
from navigation_observation import label

MAX_BYTES = 16 * 1024
FILE_NAME = "expedition-dev.json"


def scope(snapshot, directory):
    if not isinstance(snapshot,dict) or snapshot.get("status") != "observed" or snapshot.get("unread"):
        return None
    obs = snapshot.get("observation") or {}
    commander = label(obs.get("commander"))
    if not commander or obs.get("shutdown_observed") or stamp(obs.get("timestamp")) is None:
        return None
    folder = os.path.normcase(str(Path(directory).resolve()))
    if not folder or len(folder)>4096:
        return None
    return {"commander":commander,"folder":folder}


def validate(value):
    if not isinstance(value,dict) or type(value.get("schema")) is not int or value["schema"]!=1:
        return False
    if set(value)!={"schema","id","commander","folder","startedAt","endedAt"}:
        return False
    try:
        if str(uuid.UUID(value["id"]))!=value["id"]:
            return False
    except (ValueError,TypeError,AttributeError):
        return False
    folder = value["folder"]
    start,end = stamp(value["startedAt"]),stamp(value["endedAt"])
    return bool(label(value["commander"]) and isinstance(folder,str) and 0<len(folder)<=4096
                and "\0" not in folder and Path(folder).is_absolute() and start
                and (value["endedAt"] is None or end is not None and end>=start))


class ExpeditionSession:
    """One current/most recent local development marker, never auto-created."""
    def __init__(self, root):
        self.root = Path(root)

    def load(self):
        try:
            with (self.root/FILE_NAME).open("rb") as stream:
                raw = stream.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:
                return None,"invalid"
            value = json.loads(raw)
            return (value,"loaded") if validate(value) else (None,"invalid")
        except FileNotFoundError:
            return None,"missing"
        except OSError:
            return None,"unavailable"
        except (ValueError,UnicodeError,RecursionError):
            return None,"invalid"

    def _save(self,value,target=None):
        if not validate(value):
            raise ValueError("Invalid expedition boundary")
        raw = json.dumps(value,ensure_ascii=True).encode("ascii")
        if len(raw)>MAX_BYTES:
            raise ValueError("Expedition record too large")
        target = target or self.root/FILE_NAME
        target.parent.mkdir(parents=True,exist_ok=True)
        path = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent,prefix="expedition-",suffix=".tmp",delete=False) as stream:
                path = Path(stream.name)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(path,target)
        finally:
            if path is not None:
                path.unlink(missing_ok=True)

    def start(self, snapshot, directory, now=None):
        existing,status = self.load()
        if status not in ("missing","loaded"):
            raise ValueError("Existing expedition record unavailable; retained")
        if existing and existing["endedAt"] is None:
            raise ValueError("End the existing development expedition first")
        identity = scope(snapshot,directory)
        if identity is None:
            raise ValueError("Wait for a complete named journal observation")
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None or stamp(snapshot["observation"]["timestamp"])>now:
            raise ValueError("Journal time inconsistent with local clock")
        if existing and now<stamp(existing["endedAt"]):
            raise ValueError("Local clock precedes previous expedition end")
        value = {"schema":1,"id":str(uuid.uuid4()),**identity,
                 "startedAt":now.isoformat(),"endedAt":None}
        if existing:
            self._archive(existing)
        self._save(value)
        return value

    def end(self, snapshot, directory, now=None):
        existing,status = self.load()
        if status!="loaded" or existing["endedAt"] is not None:
            raise ValueError("No active development expedition")
        identity = scope(snapshot,directory)
        if identity is None or any(existing[k]!=identity[k] for k in ("commander","folder")):
            raise ValueError("Original commander and journal folder must be observed")
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None or now<stamp(existing["startedAt"]):
            raise ValueError("Local clock precedes expedition start")
        value = {**existing,"endedAt":now.isoformat()}
        self._save(value)
        return value

    def _archive(self,value):
        if not validate(value) or value["endedAt"] is None:
            raise ValueError("Only ended expeditions can be archived")
        target = self.root/"expedition-history"/(value["id"]+".json")
        if target.exists():
            with target.open("rb") as stream:
                raw=stream.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES or json.loads(raw)!=value:
                raise ValueError("Existing expedition archive conflicts; retained")
            return
        self._save(value,target)

    def history(self,snapshot,directory):
        identity=scope(snapshot,directory)
        if identity is None:
            return []
        rows={}
        current,status=self.load()
        if status=="loaded" and current["endedAt"] is not None and all(current[k]==identity[k] for k in identity):
            rows[current["id"]]=current
        try:
            for i,path in enumerate((self.root/"expedition-history").iterdir()):
                if i>=1000:
                    break
                if path.suffix!=".json":
                    continue
                try:
                    with path.open("rb") as stream:
                        raw=stream.read(MAX_BYTES+1)
                    if len(raw)>MAX_BYTES:
                        continue
                    value=json.loads(raw)
                    if (validate(value) and value["endedAt"] is not None and path.stem==value["id"]
                            and all(value[k]==identity[k] for k in identity)):
                        rows[value["id"]]=value
                except (OSError,ValueError,UnicodeError,RecursionError):
                    continue
        except OSError:
            pass
        return sorted(rows.values(),key=lambda x:stamp(x["endedAt"]),reverse=True)[:50]

    def view(self,snapshot,directory):
        value,status = self.load()
        result = {"status":status,"startedAt":None,"endedAt":None,
                  "accountingEnabled":False,"historicalOnly":True}
        if value is None:
            return result
        identity = scope(snapshot,directory)
        if identity is None or any(value[k]!=identity[k] for k in ("commander","folder")):
            return {**result,"status":"scope_unverified"}
        return {**result,"status":"active" if value["endedAt"] is None else "ended",
                "startedAt":value["startedAt"],"endedAt":value["endedAt"]}


def project_session(value):
    value = value if isinstance(value,dict) else {}
    status = value.get("status")
    if status not in ("missing","invalid","unavailable","scope_unverified","active","ended"):
        status = "disabled"
    result = {"status":status,"startedAt":None,"endedAt":None,
              "accountingEnabled":False,"historicalOnly":True}
    if status in ("active","ended"):
        start,end = stamp(value.get("startedAt")),stamp(value.get("endedAt"))
        if (value.get("accountingEnabled") is not False or value.get("historicalOnly") is not True
                or start is None or (status=="active" and value.get("endedAt") is not None)
                or (status=="ended" and (end is None or end<start))):
            return {**result,"status":"invalid"}
        result.update(startedAt=value["startedAt"],endedAt=value.get("endedAt"))
    return result
