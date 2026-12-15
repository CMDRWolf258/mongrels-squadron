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

MAX_PENDING=512
MAX_VIEW=1024*1024
ACTIONS=("start","end","mark_existing","undo_existing","include_previous")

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

    @staticmethod
    def context(reader):
        return (str(reader.directory.resolve()),reader.hud.epoch,
                reader.observation.commander,reader.observation.game_version)

    def arm(self,reader,snapshot,*,confirmed=False):
        if confirmed is not True or not reader.reporting_evidence(snapshot):
            raise PermissionError("Explicit handoff and recent Live journal required")
        if reader.shadow_surveyor is None:
            raise ValueError("Shared Surveyor model unavailable")
        nav=reader.navigation.system or {}
        if not address(nav.get("address")):
            raise ValueError("Current system unavailable")
        target=destination(self.root)
        if not target.exists() and legacy_path(self.root).is_file():
            migrate(self.root,confirmed=True)
        if target.exists():
            with closing(sqlite3.connect(target.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
                validate(db)
        self.ledger=reader.shadow_surveyor.ledger_type(target)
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

    def observe(self,reader,event,*,live_append):
        if self.status!="active":
            return
        kind=event.get("event")
        if kind=="Shutdown":
            # The HUD epoch resets at Shutdown. Finish may commit only the
            # pending rows from the same commander and journal folder.
            return
        if self.context(reader)!=self.scope:
            self.pause("journal_scope_changed")
            return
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
        self.pending.append((dict(event),nav["name"],nav["address"]))

    def finish(self,reader,snapshot):
        if self.status!="active":
            return self.view()
        shutdown=reader.observation.shutdown_observed
        scope=self.context(reader)
        same=scope==self.scope or (shutdown and scope[0]==self.scope[0] and scope[2:]==self.scope[2:])
        if not same or snapshot.get("status")!="observed":
            self.pause("journal_scope_changed")
            return self.view()
        if snapshot.get("unread"):
            # Wait for the next poll, but do not commit a partial journal batch.
            return {"status":"catching_up","data":None}
        if (reader.activity is None or reader.activity.gap or reader.partial_line
                or reader.discarding or (not shutdown and not reader.reporting_evidence(snapshot,require_recent=False))):
            self.pause("journal_coverage_unverified")
            return self.view()
        try:
            for event,system,ident in self.pending:
                self.ledger.apply(self.scope[2],event,system,ident,historic=False)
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
        self.ledger.control(self.scope[2],action,value)
        self.dirty=True
        return self.view()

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
                    "additionalMappingPotentialMax","mappingAdvisor","confirmedSalesLifetime",
                    "confirmedSalesBasis","unsoldEstimate","unsoldValueCoverage","unsoldEstimateStatus",
                    "cartographicEstimateExcludes","valueModel","valuesAreEstimates","bodies",
                    "bodyCountTruncated","exobiology","explorationAlerts","explorationAlertCounts",
                    "cartographicsComparison")
                data={k:data[k] for k in keys if k in data}
                data["system"]={k:system[k] for k in ("name","address","bodyCount","honked","fssComplete","lastObservedAt") if k in system}
                data["persistentLedger"]=True
                data["historicalOnly"]=False
                data["estimateCoverage"]="migrated_and_observed_journal"
                raw=json.dumps(data,ensure_ascii=True,allow_nan=False).encode("ascii")
                if len(raw)>MAX_VIEW:
                    raise ValueError("Surveyor state too large")
                self.cached=json.loads(raw)
                self.dirty=False
            return {"status":"active","data":self.cached}
        except Exception:
            self.pause("ledger_unavailable")
            return {"status":self.status,"data":None}
