"""Standalone read-only Raven logistics using the existing shared adapter."""
from datetime import datetime,timezone
from pathlib import Path
import importlib.util
import json
import os
import re
import sys
import tempfile
import time
from threading import Event
from concurrent.futures import ThreadPoolExecutor
from collections import deque

from hud_website_feed import HudFeedWorker
from inventory import stamp
from report_rehearsal import digest
from inventory_comparison import commodity_key

CORE_PATH=Path(__file__).resolve().parents[2]/"downloads"/"mongrel-scout"/"raven_colonization.py"
MAX_SETTINGS=65536
REFRESH_SECONDS=45
MAX_REQUESTS=24
PREVIEW_SECONDS=120  # journal observation eligibility
CONFIRM_SECONDS=60
CONFIRM_QUIET_SECONDS=5
CONFIRM_TIMEOUT_MESSAGE="Raven progress unverified; check authoritative requirements."
from release_policy import REPORTING_CAPABLE
RAVEN_WRITE_RELEASE_ENABLED=REPORTING_CAPABLE
MAX_QUEUE=64

def core_module():
    if getattr(sys,"frozen",False):
        import raven_colonization
        return raven_colonization
    spec=importlib.util.spec_from_file_location("mongrel_shared_raven",CORE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("Raven adapter unavailable")
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def _read_error(exc,module):
    """Expose only bounded, known diagnostics; never arbitrary exception text."""
    if isinstance(exc,module.RavenSyncError):
        detail=str(exc)
        if re.fullmatch(
                r"(?:Active projects|Primary project|Hidden projects): "
                r"(?:HTTP [1-5][0-9]{2}|Network or TLS connection failed|Invalid response format|"
                r"Read budget exhausted|unexpected response format|invalid project data|duplicate project IDs)",
                detail):
            return "Raven unavailable: "+detail
    if isinstance(exc,ValueError):
        reasons={
            "invalid_offline_snapshot":"invalid requirements timestamp",
            "invalid_offline_label":"invalid project metadata",
            "invalid_offline_projects":"project count or format outside supported bounds",
            "invalid_offline_project":"invalid project record",
            "invalid_offline_need":"invalid material quantities or identifiers",
            "duplicate_offline_project":"duplicate project identifiers",
            "invalid_offline_selection":"invalid project selection",
        }
        detail=reasons.get(str(exc))
        if detail:
            return "Raven unavailable: requirements validation — "+detail
    return "Raven unavailable: unexpected read failure"


def construction_progress(project):
    """Use Raven's actual project requirement denominator, never delivery stats."""
    total=project.get("maxNeed")
    remaining=sum(project["need"].values())
    if type(total) is int and 0<total<=10**9 and 0<=remaining<=total:
        return 100*(total-remaining)//total
    return None


def construction_target_projects(snapshot, current):
    """Bounded, individual confirmed requirements; never the aggregate cart."""
    rows=[]
    for project in snapshot["projects"][:100]:
        if project.get("complete") is True or not project.get("system"):
            continue
        needs=project["need"]
        materials=sorted(((k,v) for k,v in needs.items() if v>0),key=lambda pair:(-pair[1],pair[0]))
        row={key:str(project.get(key) or "")[:256] for key in ("id","name","system","buildType","marketId")}
        row.update(remaining=sum(needs.values()),materials=[{"key":key,"need":qty} for key,qty in materials[:40]],
                   omittedMaterials=max(0,len(materials)-40))
        if current:
            progress=construction_progress(project)
            if progress is not None:
                row["completionPct"]=progress
        rows.append(row)
    return rows


def fetch(root,commander,*,module=None,stop=None,completion_targets=()):
    module=module or core_module()
    started=time.monotonic()
    class ReadOnlyClient(module.RavenClient):
        remaining=MAX_REQUESTS
        def request(self,path,method="GET",body=None,missing=None):
            if (method!="GET" or body is not None or self.remaining<=0
                    or time.monotonic()-started>35 or stop is not None and stop.is_set()):
                raise module.RavenSyncError("Read budget exhausted")
            self.remaining-=1
            return super().request(path,method=method,body=body,missing=missing)
    cache=Path(root)/"raven-requirements.json"
    try:
        client=ReadOnlyClient()
        snapshot=client.snapshot(commander)
        verified=[]
        for target in completion_targets[:8]:
            try:
                if target[0]=="completion" and module.verify_completion(client,target):
                    verified.append(target)
            except Exception:
                pass
        if verified:
            snapshot["_verifiedCompletions"]=verified
        # The shared validator also bounds project metadata and quantities.
        module._offline_requirements(snapshot)
        if stop is None or not stop.is_set():
            module.save_offline_requirements(commander,snapshot,path=cache)
        return "ok",{"generatedAt":snapshot["updatedAt"],"snapshot":snapshot,"offline":False}
    except Exception as exc:
        error=_read_error(exc,module)
        saved=module.load_offline_requirements(commander,path=cache)
        if saved is not None:
            return "ok",{"generatedAt":datetime.now(timezone.utc).isoformat(),"snapshot":saved,"offline":True,
                         "readError":error}
        return error,None

def default_settings():
    return {"mode":"continuous","source":"raven","selected":[]}

def settings_path(root,commander):
    return Path(root)/("raven-settings-"+digest([commander.casefold()])[:24]+".json")

UPDATE_REVIEW_MESSAGE="Raven reporting paused; review outstanding deliveries before restarting. No automatic replay."


def update_review_path(root,commander):
    return Path(root)/("raven-update-review-"+digest([commander.casefold()])[:24]+".flag")


def update_review_required(root,commander):
    # The marker contains no key, delivery payload, or authorization to resend.
    return update_review_path(root,commander).exists()


def read_settings(root,commander):
    try:
        with settings_path(root,commander).open("rb") as stream:
            raw=stream.read(MAX_SETTINGS+1)
        data=json.loads(raw)
        if len(raw)>MAX_SETTINGS or not isinstance(data,dict):
            raise ValueError("invalid settings")
        mode=data.get("mode")
        source=data.get("source")
        selected=data.get("selected")
        if (mode not in ("continuous","automatic","off") or source not in ("raven","manual")
                or not isinstance(selected,list) or len(selected)>100
                or any(not isinstance(x,str) or not 0<len(x)<=180 for x in selected)):
            raise ValueError("invalid settings")
        return {"mode":mode,"source":source,"selected":selected}
    except (OSError,ValueError,TypeError,RecursionError):
        return default_settings()

def save_settings(root,commander,data):
    path=settings_path(root,commander)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix="raven-settings-",delete=False) as stream:
            temp=Path(stream.name)
            stream.write(json.dumps(data,separators=(",",":")).encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

def market_view(snapshot,state):
    """Only a matched currently docked market may supply availability."""
    latest=((snapshot.get("websiteSnapshotPreview") or {}).get("latest") or {}).get("market")
    station=state.get("station") or {}
    system=state.get("system") or {}
    if not isinstance(latest,dict) or not station.get("marketId"):
        return None
    if str(latest.get("marketId"))!=str(station["marketId"]) or str(latest.get("systemAddress"))!=str(system.get("address")):
        return None
    when=stamp(latest.get("timestamp"))
    docked=stamp(station.get("timestamp"))
    now=datetime.now(timezone.utc)
    if when is None or docked is None or not docked<=when<=now or (now-when).total_seconds()>900:
        return None
    result={}
    for order,row in enumerate(latest.get("commodities",[])):
        key=commodity_key(row.get("name"))
        if key:
            result[key]={"name":row.get("nameLocalised") or row.get("name"),
                "category":row.get("categoryLocalised") or row.get("category"),
                "supply":row.get("supply",0),"order":order}
    return result

class RavenRuntime:
    """All public methods are serialized by the HUD bridge lock."""
    def __init__(self,root,*,module=None,fetcher=None,clock=time.monotonic):
        self.root=Path(root)
        self.module=module or core_module()
        self.stop=Event()
        self.clock=clock
        self.worker=HudFeedWorker(root,fetcher=fetcher or (lambda root,commander:fetch(
            root,commander,module=self.module,stop=self.stop,
            completion_targets=self.completion_targets(commander))),clock=clock,refresh_seconds=REFRESH_SECONDS,
            expiry_seconds=300)
        self.scope=None
        self.settings=default_settings()
        self.last_manual=None
        self.snapshot=None
        self.state=None
        self.cursor=None
        self.epoch=None
        self.preview=None
        self.targets=[]
        self.preview_started=None
        self.preview_changed_at=None
        self.preview_error=""
        self.preview_base=None
        self.seen=set()
        self.refresh_needed=False
        self.writer=None
        self.game_restart=None
        self.game_restart_problem=None

    def completion_targets(self,commander):
        # Snapshot only bounded public project IDs from the current owner.
        scope=self.scope
        targets=tuple(self.targets)
        return tuple(t for t in targets if t[0]=="completion") if scope and scope[1]==commander else ()

    def activate_reporting(self,key,*,confirmed=False,resume=False):
        if not RAVEN_WRITE_RELEASE_ENABLED or confirmed is not True or self.scope is None or self.cursor is None:
            raise PermissionError("Raven reporting release gate is closed or handoff not confirmed")
        if not isinstance(key,str) or not 1<=len(key)<=512 or any(not 33<=ord(c)<=126 for c in key):
            raise ValueError("Invalid Raven credential")
        if self.writer is not None:
            raise ValueError("Raven reporting already started")
        if self.state is None or not self.state.get("commander"):
            raise PermissionError("Current Raven commander unavailable")
        # Manual activation already requires explicit confirmation that prior
        # uncertain deliveries were reviewed. Clearing this advisory marker
        # never edits the shared fingerprint ledger or replays any delivery.
        if resume:
            if update_review_required(self.root,self.scope[1]) or self._game_review(self.scope[1]):
                raise PermissionError("Raven delivery review required")
        else:
            try:
                update_review_path(self.root,self.scope[1]).unlink(missing_ok=True)
            except OSError:
                raise PermissionError("Could not clear the local review marker") from None
        self.game_restart_problem=None
        self.writer=RavenWriter(self.module,self.scope,key)

    def mark_update_review(self):
        if self.scope is None or self.writer is None or not self.writer.blocked:
            raise ValueError("No blocked Raven scope")
        if self.writer.future is not None or self.writer.queue:
            raise ValueError("Raven reporting is not drained")
        self._mark_review(self.scope[1])

    def _mark_review(self,commander):
        path=update_review_path(self.root,commander)
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("ab") as stream:
            stream.flush()
            os.fsync(stream.fileno())

    def stop_reporting(self):
        self.game_restart=None
        if self.writer is not None:
            writer,self.writer=self.writer,None
            unsettled=writer.blocked or bool(writer.queue) or writer.future is not None
            writer.close()
            if unsettled:
                self.preview_error="Raven reporting stopped; verify any outstanding deliveries."

    def _reset_preview(self):
        self.cursor=self.epoch=None
        self.preview=None
        self.targets=[]
        self.preview_started=None
        self.preview_changed_at=None
        self.preview_base=None
        self.preview_error=""
        self.seen.clear()
        self.refresh_needed=False

    def _observe_deliveries(self,snapshot,old_cache):
        hud=(snapshot or {}).get("hudObservation") or {}
        epoch=hud.get("epoch")
        latest=hud.get("ravenLatest")
        if not isinstance(epoch,str) or type(latest) is not int or latest<0:
            return False
        if self.cursor is None or self.epoch!=epoch or latest<self.cursor:
            self._reset_preview()
            self.epoch,self.cursor=epoch,latest
            return False
        if latest==self.cursor:
            return False
        rows=[row for row in hud.get("ravenEvents",[]) if isinstance(row,dict)
              and type(row.get("seq")) is int and self.cursor<row["seq"]<=latest]
        previous=self.cursor
        self.cursor=latest
        if len(rows)!=latest-previous or any(row["seq"]!=previous+i+1 for i,row in enumerate(rows)):
            if self.writer is not None:
                self.writer.block("Construction event coverage interrupted; verify Raven.")
            self.preview=None
            self.targets=[]
            self.preview_error="Construction event coverage interrupted; verify Raven."
            return True
        if self.writer is not None:
            for row in rows:
                if row.get("commander")==self.scope[1]:
                    self.writer.enqueue(row)
        # Only use a server snapshot already known before the local event.
        # Do not subtract a delta from a refresh that might already include it.
        base=self.preview or (old_cache or {}).get("snapshot")
        if not isinstance(base,dict) or (old_cache or {}).get("offline") is True:
            # No projection can be justified yet. The existing read status
            # and any genuine writer failure already describe the situation.
            # An initial read or offline cache alone is not delivery ambiguity.
            return True
        base_time=stamp(base.get("updatedAt"))
        for row in rows:
            entry=row.get("entry")
            if not isinstance(entry,dict) or row.get("commander")!=self.scope[1]:
                continue
            when=stamp(entry.get("timestamp"))
            if when is None or base_time is None or when<=base_time:
                continue
            if not 0<=(datetime.now(timezone.utc)-when).total_seconds()<=PREVIEW_SECONDS:
                continue
            try:
                market,system=row["market"],row["system"]
                request=self.module.reporting_request(base.get("projects",[]),self.scope[1],market,system,entry,
                                                      require_system=True)
                if request is None:
                    continue
                if self.module.depot_requirements_match(base.get("projects",[]),request):
                    # An unchanged depot menu must not start/restart a
                    # confirmation or extend its deadline, even when the
                    # current view is a pending preview. Retain its absolute
                    # observation time to avoid double-subtracting a related
                    # contribution. The writer independently checks Raven.
                    base=self.module.preview_live_event(base,self.scope[1],market,system,entry,require_system=True)
                    if self.preview is not None:
                        self.preview=base
                    continue
                fingerprint=digest([self.scope[1].casefold(),market,entry])
                if fingerprint in self.seen:
                    continue
                if len(self.seen)>=512:
                    self.preview_error="Construction preview limit reached; refresh Raven."
                    return True
                self.seen.add(fingerprint)
                # Exact absolute depot observations can replace need. Delta
                # previews remain explicitly provisional until a later read.
                changed=self.module.preview_live_event(base,self.scope[1],market,system,entry,require_system=True)
                target=self.module.report_verification_target(base,changed,self.scope[1],market,system,entry,
                                                              require_system=True)
                if target:
                    # Preserve earlier commodity expectations for the same
                    # project/carrier when a later delivery affects another item.
                    merged=dict(target[2])
                    if target[0]!="completion":
                        for prior in self.targets:
                            if prior[:2]==target[:2]:
                                merged={**prior[2],**merged}
                    self.targets=[t for t in self.targets if t[:2]!=target[:2]]
                    self.targets.append((target[0],target[1],merged))
                    if self.preview_started is None:
                        self.preview_started=self.clock()
                    self.preview_changed_at=self.clock()
                    self.preview_base=old_cache
                if changed is not base:
                    self.preview=changed
                    base=changed
            except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,RecursionError):
                self.preview_error="Construction event could not be reconciled."
        return True

    def _reconcile_preview(self,cached):
        # Expiring a provisional display does not expire its verification
        # targets. A later authoritative read can still confirm the delivery.
        # No write, retry, or writer review marker is affected.
        if not self.targets:
            return
        # A contribution and its absolute depot update can arrive in separate
        # polls. Keep a calm confirming state across the short event burst, and
        # never accept a read as final while the ordered writer is still busy.
        writer_busy=bool(self.writer and (self.writer.future is not None or self.writer.queue))
        quiet=self.preview_changed_at is None or self.clock()-self.preview_changed_at>=CONFIRM_QUIET_SECONDS
        if (quiet and not writer_busy and isinstance(cached,dict) and cached is not self.preview_base
                and not cached.get("offline")
                and all(self.module.report_target_verified(cached["snapshot"],t) for t in self.targets)):
            self.preview=None
            self.targets=[]
            self.preview_started=None
            self.preview_changed_at=None
            self.preview_base=None
            self.preview_error=""
        elif self.preview_started is not None and self.clock()-(self.preview_changed_at if self.preview_changed_at is not None else self.preview_started)>=CONFIRM_SECONDS:
            self.preview=None
            self.preview_started=None
            self.preview_error=CONFIRM_TIMEOUT_MESSAGE

    def _game_review(self,commander):
        return (self.game_restart_problem[1] if self.game_restart_problem is not None
                and self.game_restart_problem[0]==commander else "")

    def _restart_wait(self):
        self.snapshot=self.state=None
        self.worker.tick(None)
        return self.view()

    def _restart_failed(self):
        # Keep an owner-scoped durable review marker even after the old
        # runtime scope disappears. Never authorize a replay across sessions.
        commander=self.scope[1]
        reason=(self.writer.error or
                "Raven game session changed without a verified clean reporting restart; review outstanding deliveries. No automatic replay.")
        self.game_restart_problem=(commander,reason)
        try:
            self._mark_review(commander)
        except OSError:
            self.game_restart_problem=(commander,reason+" Local review marker could not be saved.")
        self.stop_reporting()

    def publish(self,scope,snapshot,state):
        changed=scope!=self.scope
        resumed=False
        sample=snapshot or {}
        obs=sample.get("observation") or {}
        hud=sample.get("hudObservation") or {}
        if self.writer is not None and self.game_restart is not None:
            proof=self.game_restart
            restart=sample.get("ravenCleanRestart") or {}
            same_restart=all(restart.get(k)==v for k,v in proof.items())
            same_shutdown=sample.get("ravenShutdown")==proof
            if scope is None and (same_shutdown or (same_restart and obs.get("commander") in ("",proof["commander"]))):
                return self._restart_wait()
            from website_credentials import RavenCredentialStore
            if (changed and scope is not None and same_restart and scope[1]==proof["commander"]
                    and restart.get("toEpoch")==hud.get("epoch") and hud.get("ravenLatest")==0
                    and RAVEN_WRITE_RELEASE_ENABLED and not self.writer.blocked
                    and not self.writer.stop.is_set()
                    and not update_review_required(self.root,scope[1])
                    and RavenCredentialStore(self.root).load()==(self.writer.key,"loaded")):
                self.writer.scope=scope
                self.game_restart=None
                self.game_restart_problem=None
                resumed=True
            else:
                self._restart_failed()
        elif changed and self.writer is not None:
            proof=sample.get("ravenShutdown") or {}
            # A completed future can be settled, but do not dispatch any
            # queued write after the qualified game scope has gone away.
            if self.writer.future is not None and self.writer.future.done() and not self.writer.queue:
                self.writer.tick()
            if (scope is None and RAVEN_WRITE_RELEASE_ENABLED
                    and sample.get("status")=="observed"
                    # A private reader shutdown proof can also be emitted when
                    # the old file is fully drained but a new journal exists.
                    and (sample.get("unread") is False or sample.get("replayingPriorPart") is True)
                    and obs.get("shutdown_observed") is True
                    and proof.get("commander")==self.scope[1] and proof.get("epoch")==self.epoch
                    and self.cursor is not None and proof.get("latest")==self.cursor
                    and proof.get("shutdownEpoch")==hud.get("epoch")
                    and not self.writer.blocked and not self.writer.stop.is_set()
                    and not self.writer.queue and self.writer.future is None
                    and not self.preview_error and not self.targets
                    and not update_review_required(self.root,self.scope[1])):
                self.game_restart=dict(proof)
                return self._restart_wait()
            self._restart_failed()
        if changed:
            if not resumed:
                self.stop_reporting()
            self.scope=scope
            self.settings=read_settings(self.root,scope[1]) if scope else default_settings()
            self.last_manual=None
            self._reset_preview()
        self.snapshot=snapshot if scope else None
        self.state=state if scope else None
        old_cache=None if changed else self.worker.view()[0]
        observed=self._observe_deliveries(snapshot,old_cache) if scope else False
        # Do not race the existing in-flight refresh. Request a follow-up
        # after it finishes; only a read can confirm a preview.
        if observed:
            self.refresh_needed=True
        if self.refresh_needed and self.worker.future is None:
            self.worker.next_at=min(self.worker.next_at,self.clock())
            self.refresh_needed=False
        self.worker.tick(scope)
        if scope:
            if self.writer is not None and self.writer.tick():
                self.refresh_needed=True
            cached,_=self.worker.view()
            self._reconcile_preview(cached)
            if self.preview_started is not None and self.worker.future is None and cached is not None and not cached.get("offline"):
                self.worker.next_at=min(self.worker.next_at,self.clock()+10)
        return self.view()

    def view(self):
        writer=self.writer
        result={"enabled":self.scope is not None,**self.settings,"connected":False,
                "refreshing":self.worker.future is not None,"reportingEnabled":bool(writer and not writer.blocked),
                "offlineSnapshot":False,"stale":False,"error":"","rows":[],"projects":[],"availableProjects":[]}
        if self.game_restart is not None:
            result.update(enabled=False,reportingEnabled=False,reportingRestoring=True)
            return result
        if self.scope is None:
            return result
        review=UPDATE_REVIEW_MESSAGE if update_review_required(self.root,self.scope[1]) else ""
        writer_error=(writer.error if writer else "") or self._game_review(self.scope[1]) or review
        result["reportError"]=writer_error or self.preview_error
        result["deliveryConfirmationExpired"]=not writer_error and self.preview_error==CONFIRM_TIMEOUT_MESSAGE
        if writer is not None:
            result["reportQueue"]=len(writer.queue)+(1 if writer.future is not None else 0)
        cached,status=self.worker.view()
        if cached is None:
            result["error"]=status.get("error") or "Raven refresh pending"
            return result
        data=cached["snapshot"]
        offline=cached.get("offline") is True
        pending=self.preview_started is not None
        if self.preview is not None and not offline:
            data=self.preview
        result["deliveryPending"]=pending
        result["pendingCommodityKeys"]=sorted({key for values in data.get("_deliveryPending",{}).values() for key in values})
        result["localPreviewOnly"]=pending
        cargo=self.state.get("cargo")
        # The shared cart excludes mission-reserved tonnes. Preserve exact
        # legal tagged amounts rather than using a server inventory.
        if isinstance(cargo,dict):
            cargo=dict(cargo)
            items=[]
            for row in ((self.snapshot.get("inventory") or {}).get("cargo") or {}).get("items",[]):
                key=commodity_key(row.get("name"))
                if not key or key=="drones":
                    continue
                count=max(0,row["count"]-row.get("stolen",0))
                items.append({"key":key,"count":count,"missionCount":count if row.get("missionId") else 0})
            cargo["items"]=items
        args={"source":self.settings["source"],"selected":self.settings["selected"]}
        try:
            if offline:
                if not self.module.offline_fresh(data):
                    raise ValueError("saved requirements expired")
                result.update(self.module.offline_cart_view(data,cargo,**args))
                result.update(offlineSnapshot=True,stale=True,
                              error="Saved Raven requirements; progress unverified"+
                                    (" · "+cached["readError"] if cached.get("readError") else ""),
                              autoVisible=False)
            else:
                market=market_view(self.snapshot,self.state)
                dock=(self.state.get("station") or {}).get("marketId")
                system=(self.state.get("system") or {}).get("name")
                construction=self.module.matches_construction_dock(data["projects"],dock,system)
                result.update(self.module.cart_view(data,cargo,market,construction=construction,**args))
                focus=(self.state.get("status") or {}).get("guiFocus")
                result.update(connected=True,autoVisible=construction or (market is not None and focus in (None,5)),
                              requirementsObservedAt=cached["snapshot"].get("updatedAt"))
                # A fresh read with an explicitly marked local delivery
                # estimate is not stale. HUD can show DELIVERY ESTIMATE
                # while retaining its quantities and distinguishing errors.
                if not pending and not result.get("reportError") and not status.get("error"):
                    by_id={p["id"]:p for p in data["projects"]}
                    for project in result["projects"]:
                        progress=construction_progress(by_id[project["id"]])
                        if progress is not None:
                            project["completionPct"]=progress
            confirmed=cached["snapshot"]
            observed=stamp(confirmed.get("updatedAt"))
            current=(not offline and not pending and not result.get("reportError") and not status.get("error")
                     and observed is not None and 0<=(datetime.now(timezone.utc)-observed).total_seconds()<=120)
            result.update(targetProjects=construction_target_projects(confirmed,current),
                          targetRequirementsState="current" if current else "saved" if offline else "last_reported")
        except (ValueError,TypeError,KeyError,ArithmeticError,AttributeError):
            result.update(error="Raven logistics unavailable",stale=True,connected=False)
        return result

    def control(self,body):
        if self.scope is None or not isinstance(body,dict):
            raise ValueError("raven_not_enabled")
        action=body.get("action")
        if action=="refresh" and set(body)=={"action"}:
            now=self.clock()
            if self.last_manual is None or now-self.last_manual>=5:
                self.last_manual=now
                if self.worker.future is None:
                    self.worker.next_at=now
                    self.worker.tick(self.scope)
        elif action=="settings" and set(body)<= {"action","mode","source","selected"}:
            current=dict(self.settings)
            if "mode" in body:
                if body["mode"] not in ("continuous","automatic","off"):
                    raise ValueError("invalid_raven_visibility")
                current["mode"]=body["mode"]
            if "source" in body:
                if body["source"] not in ("raven","manual"):
                    raise ValueError("invalid_raven_selection_source")
                current["source"]=body["source"]
            if "selected" in body:
                known={p["id"] for p in self.view().get("availableProjects",[])}
                selected=body["selected"]
                if not isinstance(selected,list) or len(selected)>100 or any(not isinstance(p,str) or p not in known for p in selected):
                    raise ValueError("invalid_raven_projects")
                current["selected"]=list(dict.fromkeys(selected))
            save_settings(self.root,self.scope[1],current)
            self.settings=current
        else:
            raise ValueError("invalid_raven_action")
        return {"ok":True,"colonization":self.view()}

    def close(self):
        self.stop_reporting()
        self.stop.set()
        self.worker.close()
        self.scope=self.state=self.snapshot=None
        self._reset_preview()


class RavenWriter:
    """Single live writer, using the legacy adapter's shared durable fingerprint ledger.

    A one-shot receipt from a clean deliberate exit or verified update may
    restore the same healthy, drained scope and protected credential. No historical import or
    automatic retry on uncertain outcomes; stopping invalidates queued work.
    The credential stays in process memory only for the explicitly armed run.
    """
    def __init__(self,module,scope,key):
        self.module=module
        self.scope=scope
        self.key=key
        self.stop=Event()
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutRavenWrite")
        self.queue=deque()
        self.future=None
        self.blocked=False
        self.error=""

    def block(self,reason):
        self.blocked=True
        self.error=reason
        self.stop.set()
        self.queue.clear()

    def enqueue(self,row):
        if self.blocked or self.stop.is_set() or not RAVEN_WRITE_RELEASE_ENABLED:
            return
        if len(self.queue)>=MAX_QUEUE:
            self.block("Raven report queue full; verify outstanding deliveries.")
            return
        self.queue.append(row)

    def _send(self,row,key):
        if not RAVEN_WRITE_RELEASE_ENABLED or self.stop.is_set():
            return "stopped"
        entry=row.get("entry") or {}
        when=stamp(entry.get("timestamp"))
        if when is None or not 0<=(datetime.now(timezone.utc)-when).total_seconds()<=120:
            return "expired"
        if row.get("commander")!=self.scope[1]:
            return "scope_changed"
        # The legacy adapter records its fingerprint BEFORE the write.
        # Keep the same ledger path as EDMC for a safe local handoff.
        module=self.module
        stop=self.stop
        mutation_attempted=False
        class GuardedClient(module.RavenClient):
            def request(self,path,method="GET",body=None,missing=None):
                if stop.is_set() or not RAVEN_WRITE_RELEASE_ENABLED:
                    raise module.RavenSyncError("Reporting stopped")
                nonlocal mutation_attempted
                if method!="GET": mutation_attempted=True
                # Retry only safe preflight reads, never a report or a read
                # following a mutation. Handle intermittent Raven 429/5xx and
                # TLS/network errors without disarming after a single hiccup.
                for delay in (.5, 2, 5, None):
                    try:
                        return super().request(path,method=method,body=body,missing=missing)
                    except module.RavenSyncError as exc:
                        transient=str(exc)=="Network or TLS connection failed" or bool(re.fullmatch(r"HTTP (?:408|429|5\d\d)",str(exc)))
                        if (method!="GET" or mutation_attempted or not transient or delay is None
                                or stop.wait(delay)):
                            raise
                raise AssertionError("unreachable Raven retry")
        try:
            client=GuardedClient(key)
            return module.report_live_event(client,row["commander"],row["market"],row["system"],entry,
                                            require_system=True,distinguish_duplicate=True)
        except Exception as exc:
            # A completion verification can describe an earlier pending write.
            if isinstance(exc,getattr(module,"RavenCompletionUncertain",())):
                return "uncertain"
            # The guarded request can prove no mutation was attempted in this run.
            # Unexpected adapter failures can follow an earlier pending reservation.
            if not mutation_attempted and isinstance(exc,module.RavenSyncError):
                detail=str(exc)
                if detail=="Network or TLS connection failed":
                    return "preflight_network"
                if detail in ("HTTP 401","HTTP 403"):
                    return "preflight_auth"
                if re.fullmatch(r"HTTP (?:408|429|5\d\d)",detail):
                    return "preflight_busy"
                if detail=="Invalid response format":
                    return "preflight_format"
                return "preflight_failed"
            return "uncertain"

    def tick(self):
        refresh=False
        if self.future is not None and self.future.done():
            try:
                outcome=self.future.result()
            except Exception:
                outcome="uncertain"
            self.future=None
            if outcome in ("sent","already_sent"):
                refresh=True
            elif outcome!="ignored":
                messages={
                    "preflight_failed":"Raven connection check failed before sending; reporting paused. Check connection, then review and restart reporting.",
                    "preflight_network":"Raven network/TLS check still failed after retries; no report sent. Check connection and restart reporting after reviewing deliveries.",
                    "preflight_busy":"Raven service still unavailable or rate-limited after retries; no report sent. Review deliveries before restarting.",
                    "preflight_auth":"Raven denied the connection check; no report sent. Check Raven credentials before reviewing and restarting.",
                    "preflight_format":"Raven returned an invalid connection response; no report sent. Review deliveries before restarting.",
                    "expired":"Raven observation expired before sending; reporting paused. Check delivery progress before restarting.",
                    "scope_changed":"Raven commander scope changed; reporting paused.",
                    "stopped":"Raven reporting stopped before sending.",
                    "pending_duplicate":"Raven has a previously unconfirmed delivery; review inventory and progress before restarting. No automatic replay."
                }
                self.block(messages.get(outcome,"Raven delivery acceptance uncertain; verify inventory and progress before restarting. No automatic replay."))
                refresh=True
        if not self.blocked and self.future is None and self.queue:
            row=self.queue.popleft()
            self.future=self.executor.submit(self._send,row,self.key)
        return refresh

    def close(self):
        self.stop.set()
        self.queue.clear()
        self.key=""
        # The writer never acquires the HUD lock. Wait for its last bounded
        # request before allowing another owner to take over this ledger.
        self.executor.shutdown(wait=True,cancel_futures=True)
        self.future=None
