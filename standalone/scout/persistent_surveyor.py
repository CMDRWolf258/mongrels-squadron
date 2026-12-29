"""Persistent local Surveyor runtime; existing ledger model, explicit handoff.

Only post-boundary, current Live journal appends enter the copied ledger.
A lost reader/session boundary pauses capture; no historical backfill or upload.
"""
from datetime import datetime,timezone
from inventory import stamp
from navigation_observation import address
from surveyor_migration import destination,legacy_path,migrate,validate
from contextlib import closing
import sqlite3
import json
import uuid
import hashlib

MAX_PENDING=512
MAX_VIEW=1024*1024
ACTIONS=("start","end","mark_existing","undo_existing","include_previous","record_quote")

class PersistentSurveyor:
    def __init__(self,root):
        self.root=root
        self.ledger=None
        self.scope=None
        self.pending=[]
        self.status="not_started"
        self.current=None
        self.cached=None
        self.dirty=True
        self.resume_version=None
        self.resume_identity=False
        self.carto_capture=uuid.uuid4().hex

    @staticmethod
    def context(reader):
        return (str(reader.directory.resolve()),reader.hud.epoch,
                reader.observation.commander,reader.observation.game_version)

    def arm(self,reader,snapshot,*,confirmed=False,allow_migration=True,allow_new=True):
        if confirmed is not True or not reader.reporting_evidence(snapshot):
            raise PermissionError("Explicit handoff and recent Live journal required")
        if reader.shadow_surveyor is None:
            raise ValueError("Shared Surveyor model unavailable")
        nav=reader.navigation.system or {}
        if not address(nav.get("address")):
            raise ValueError("Current system unavailable")
        target=destination(self.root)
        if not target.exists():
            if not allow_new:
                raise PermissionError("Remembered Surveyor ledger missing")
            if legacy_path(self.root).is_file():
                if not allow_migration:
                    raise PermissionError("Surveyor import requires explicit confirmation")
                migrate(self.root,confirmed=True)
        if target.exists():
            with closing(sqlite3.connect(target.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
                validate(db)
        self.ledger=reader.shadow_surveyor.ledger_type(target)
        self.carto_capture=uuid.uuid4().hex
        self.scope=self.context(reader)
        self.current=(nav["name"],nav["address"])
        self.pending=[]
        self.status="active"
        self.cached=None
        self.dirty=True
        # Set only the current local address. No historical arrival is replayed
        # or credited, even if it is already in the migrated event ledger.
        with self.ledger.lock,self.ledger._connect() as db:
            db.execute("INSERT INTO meta VALUES(?,?) ON CONFLICT(commander) DO UPDATE SET active_address=excluded.active_address",
                       (self.scope[2],self.current[1]))
        return self.view()

    def pause(self,reason="stopped"):
        self.status=reason
        self.pending=[]
        self.cached=None
        self.current=None

    def resume_clean_session(self,reader,header):
        if self.status!="session_ended":
            return False
        when=stamp(header.get("timestamp")) if isinstance(header,dict) else None
        if (when is None or not 0<=(datetime.now(timezone.utc)-when).total_seconds()<=120
                or str(reader.directory.resolve())!=self.scope[0]
                or reader.observation.commander!=self.scope[2]):
            self.pause("session_continuity_unverified")
            return False
        self.resume_version=header["gameversion"]
        self.resume_identity=False
        self.status="resuming"
        return True

    def observe(self,reader,event,*,live_append):
        kind=event.get("event")
        if self.status=="resuming":
            obs=reader.observation
            if (obs.game_version!=self.resume_version
                    or (obs.commander and obs.commander!=self.scope[2])
                    or kind=="Shutdown"):
                self.pause("session_identity_unverified")
                return
            if kind=="LoadGame":
                if not live_append or obs.commander!=self.scope[2] or obs.game_mode not in ("Open","Solo","Group"):
                    self.pause("session_identity_unverified")
                    return
                self.resume_identity=True
            if kind in ("Location","FSDJump","CarrierJump") and self.resume_identity:
                nav=reader.navigation.system or {}
                if not live_append or not address(nav.get("address")):
                    self.pause("session_location_unverified")
                    return
                self.scope=self.context(reader)
                self.current=(nav["name"],nav["address"])
                self.status="active"
                self.dirty=True
            elif kind in self.ledger.SURVEY_EVENTS:
                self.pause("session_location_unverified")
                return
            else:
                return
        if self.status!="active":
            return
        if kind=="Shutdown":
            # The HUD epoch resets at Shutdown. Finish may commit only the
            # pending rows from the same commander and journal folder.
            return
        if self.context(reader)!=self.scope:
            self.pause("journal_scope_changed")
            return
        if kind=="Died":
            # Death can destroy unsold exploration data. Never interpret that
            # loss as evidence the valuation model overestimated.
            self.carto_capture=uuid.uuid4().hex
            self.dirty=True
        if kind not in self.ledger.SURVEY_EVENTS:
            return
        when=stamp(event.get("timestamp"))
        nav=reader.navigation.system or {}
        if (not live_append or when is None or
                not 0<=(datetime.now(timezone.utc)-when).total_seconds()<=120
                or not address(nav.get("address"))
                or ("SystemAddress" in event and address(event["SystemAddress"])!=nav["address"])
                or len(self.pending)>=MAX_PENDING):
            self.pause("journal_coverage_unverified")
            return
        station=getattr(reader.hud,"station",None)
        dock=dict(station) if kind in ("SellExplorationData","MultiSellExplorationData") and isinstance(station,dict) else None
        self.pending.append((dict(event),nav["name"],nav["address"],dock))

    def finish(self,reader,snapshot):
        if self.status=="resuming":
            if (snapshot.get("status")!="observed" or reader.activity is None
                    or reader.activity.gap or reader.discarding
                    or reader.observation.shutdown_observed):
                self.pause("session_continuity_unverified")
            return self.view()
        if self.status!="active":
            return self.view()
        shutdown=reader.observation.shutdown_observed
        scope=self.context(reader)
        same=scope==self.scope or (shutdown and scope[0]==self.scope[0] and scope[2:]==self.scope[2:])
        if not same or snapshot.get("status")!="observed":
            self.pause("journal_scope_changed")
            return self.view()
        if snapshot.get("unread"):
            # A newer file can exist while the prior clean shutdown is drained.
            # Commit only when the old file is still identical and fully read.
            drained=False
            if shutdown and snapshot.get("replayingPriorPart") and reader.path is not None:
                try:
                    stat=reader.path.stat()
                    drained=(stat.st_dev,stat.st_ino)==reader.identity and stat.st_size==reader.offset
                except OSError:
                    pass
            if not drained:
                return {"status":"catching_up","data":None}
        if (reader.activity is None or reader.activity.gap or reader.partial_line
                or reader.discarding or (not shutdown and not reader.reporting_evidence(snapshot,require_recent=False))):
            self.pause("journal_coverage_unverified")
            return self.view()
        try:
            # The HUD publishes one state after this verified journal drain.
            # Do not recompute and discard a full exploration snapshot per event.
            for entry in self.pending:
                event,system,ident=entry[:3]
                dock=entry[3] if len(entry)>3 else None
                self.ledger.apply(self.scope[2],event,system,ident,historic=False,defer_snapshot=True,carto_dock=dock)
                self.dirty=True
            self.pending=[]
            if shutdown:
                self.pause("session_ended")
            else:
                nav=reader.navigation.system or {}
                if not address(nav.get("address")):
                    self.pause("current_system_unavailable")
                elif self.current!=(nav["name"],nav["address"]):
                    self.current=(nav["name"],nav["address"])
                    self.dirty=True
            return self.view()
        except Exception:
            self.pause("ledger_unavailable")
            return self.view()

    def control(self,reader,snapshot,action,value=None):
        if (self.status!="active" or action not in ACTIONS or self.context(reader)!=self.scope
                or not reader.reporting_evidence(snapshot,require_recent=False)
                or self.pending):
            raise PermissionError("Current Surveyor context unavailable")
        nav=reader.navigation.system or {}
        if self.current!=(nav.get("name"),nav.get("address")):
            raise PermissionError("Surveyor system changed")
        if action=="record_quote":
            if type(value) is not int or not 0<=value<=2000000000:
                raise ValueError("invalid_carto_quote")
            self.ledger.record_carto_reference(self.scope[2],value,self.current[0])
        else:
            self.ledger.control(self.scope[2],action,value)
        self.dirty=True
        return self.view()

    def confirm_carto_empty(self,reader,snapshot,expected_dock):
        # Separate native-only operation, NOT in HUD HTTP ACTIONS.
        if (self.status!="active" or self.context(reader)!=self.scope or self.pending
                or not reader.reporting_evidence(snapshot,require_recent=False)
                or not isinstance(expected_dock,dict)):
            raise PermissionError("Current Cartographics context unavailable")
        nav=reader.navigation.system or {}
        station=getattr(reader.hud,"station",None)
        if (self.current!=(nav.get("name"),nav.get("address")) or not isinstance(station,dict)
                or not address(station.get("marketId")) or stamp(station.get("timestamp")) is None
                or expected_dock!={k:station.get(k) for k in ("name","marketId","timestamp")}):
            raise PermissionError("Docking context changed")
        dock=hashlib.sha256(json.dumps([nav["address"],station["marketId"],station["timestamp"]]).encode()).hexdigest()
        self.ledger.confirm_carto_empty(self.scope[2],self.carto_capture,dock)
        self.dirty=True
        return self.view()

    def community_context(self,reader,snapshot):
        if (self.status!="active" or self.context(reader)!=self.scope or self.pending
                or not reader.reporting_evidence(snapshot,require_recent=False)):
            return None
        nav=reader.navigation.system or {}
        if self.current!=(nav.get("name"),nav.get("address")):
            return None
        return (reader.hud.epoch,self.scope[2],self.current[0],self.current[1])

    def community_tick(self,reader,snapshot,community):
        scope=self.community_context(reader,snapshot)
        view=self.view()
        cached=(view.get("data") or {}).get("intelligence")
        result=community.tick(scope,cached)
        if result is not None and community.enabled(scope) and self.community_context(reader,snapshot)==scope:
            details,ttl=result
            self.ledger.set_intelligence(self.scope[2],scope[3],details,ttl_seconds=ttl)
            self.dirty=True
            view=self.view()
        return view

    def view(self):
        if self.status!="active":
            return {"status":self.status,"data":None}
        try:
            if self.dirty:
                data=self.ledger.snapshot(self.scope[2])
                system=data.get("system") or {}
                if address(system.get("address"))!=self.current[1]:
                    return {"status":"current_system_unavailable","data":None}
                # Shared HUD schema, not raw database contents. Cap serialized size.
                keys=("schemaVersion","source","system","discoveryStatus","knownBodies",
                    "personallyScannedBodies","personallyMappedBodies","asteroidClusterScansExcluded",
                    "potentialFirstBodies","currentSystemKnownEstimates","currentSystemEstimate",
                    "currentSystemBaseEstimate","currentSystemEstimateMeaning","expedition",
                    "currentSystemValueCoverage","additionalMappingPotential","additionalMappingPotentialMin",
                    "additionalMappingPotentialMax","mappingAdvisor","targetDirector","confirmedSalesLifetime",
                    "confirmedSalesBasis","unsoldEstimate","unsoldValueCoverage","unsoldEstimateStatus",
                    "cartographicEstimateExcludes","valueModel","valuesAreEstimates","bodies",
                    "bodyCountTruncated","exobiology","explorationAlertSchema","explorationAlerts","explorationAlertCounts",
                    "cartographicsComparison","intelligence")
                data={k:data[k] for k in keys if k in data}
                data["system"]={k:system[k] for k in ("name","address","bodyCount","honked","fssComplete","lastObservedAt","explorationVisitStartedAt") if k in system}
                # Live corrected forecast is available only while the ledger
                # is continuously observed from the same empty checkpoint and
                # there are no later sales whose scope is unresolved.
                if data.get("unsoldEstimateStatus")=="estimated_from_confirmed_empty_checkpoint":
                    with self.ledger.lock,self.ledger._connect() as db:
                        checkpoint=self.ledger._carto_checkpoint(db,self.scope[2])
                    if checkpoint is not None and checkpoint["capture_id"]==self.carto_capture and checkpoint["model"]==data.get("valueModel"):
                        data["cartoForecastRaw"]=data.get("unsoldEstimate")
                data["persistentLedger"]=True
                data["historicalOnly"]=False
                data["estimateCoverage"]="migrated_and_observed_journal"
                raw=json.dumps(data,ensure_ascii=True,allow_nan=False).encode("ascii")
                if len(raw)>MAX_VIEW and "targetDirector" in data:
                    # The optional director must not crowd out the established
                    # current-system Surveyor feed in an unusually large system.
                    # Old clients and the legacy DSS director still work.
                    data.pop("targetDirector")
                    raw=json.dumps(data,ensure_ascii=True,allow_nan=False).encode("ascii")
                if len(raw)>MAX_VIEW:
                    raise ValueError("Surveyor state too large")
                self.cached=json.loads(raw)
                self.dirty=False
            return {"status":"active","data":self.cached}
        except Exception:
            self.pause("ledger_unavailable")
            return {"status":self.status,"data":None}
