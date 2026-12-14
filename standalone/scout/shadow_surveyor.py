"""Opt-in historical Surveyor adapter using disposable, isolated storage."""
from __future__ import annotations

import importlib.util
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from inventory import stamp
from copy import deepcopy
from exploration_diagnostics import COUNTS, EVENT_GROUP, from_ledger_snapshot, body_id
from expedition_credits import candidate

CORE_PATH = Path(__file__).resolve().parents[2] / "downloads" / "mongrel-scout" / "surveyor.py"
MAX_EVENTS = 2000
ARRIVALS = {"Location", "FSDJump", "CarrierJump"}


class ShadowSurveyor:
    def __init__(self):
        if getattr(sys, "frozen", False):
            import surveyor
            self.core = surveyor
        else:
            spec = importlib.util.spec_from_file_location("mongrel_shared_surveyor", CORE_PATH)
            if spec is None or spec.loader is None:
                raise RuntimeError("shared_surveyor_unavailable")
            self.core = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.core)
        class DisposableLedger(self.core.Surveyor):
            @contextmanager
            def _connect(self):
                # SQLite's connection context commits/rolls back but does not
                # close. Windows cannot remove the database with open handles.
                conn = super()._connect()
                try:
                    with conn:
                        yield conn
                finally:
                    conn.close()

        self.ledger_type = DisposableLedger
        self.directory = None
        self.reset()

    def close(self):
        self.ledger = None
        if self.directory is not None:
            self.directory.cleanup()
            self.directory = None

    def reset(self, commander=""):
        self.close()
        self.commander = commander
        self.address = None
        self.system = ""
        self.accepted = 0
        self.event_counts = dict.fromkeys(COUNTS, 0)
        self.credit_candidates = []
        self.attempts = 0
        self.limited = False
        self.failed = False
        self.latest = None
        self.latest_system = None
        self.prior_scan_evidence = []

    def observe(self, commander, event):
        if commander != self.commander:
            self.reset(commander)
        if not commander or self.failed or not isinstance(event, dict):
            return
        kind = event.get("event")
        if not isinstance(kind, str) or kind not in self.core.SURVEY_EVENTS:
            return
        address = event.get("SystemAddress")
        if type(address) is not int or not 0 < address < 2**64:
            address = None
        if kind in ARRIVALS:
            self.latest = self.latest_system = None
        if stamp(event.get("timestamp")) is None:
            if kind in ARRIVALS:
                self.address = None
                self.system = ""
            return
        if kind in ARRIVALS:
            # An arrival without a valid address invalidates the fallback.
            self.address = address
            self.system = event.get("StarSystem") if isinstance(event.get("StarSystem"), str) else ""
        if self.address is None:
            return
        if "SystemAddress" in event and address != self.address:
            return
        if self.attempts >= MAX_EVENTS:
            self.limited = True
            return
        self.attempts += 1
        try:
            if self.ledger is None:
                self.directory = TemporaryDirectory(prefix="mongrel-shadow-surveyor-")
                self.ledger = self.ledger_type(Path(self.directory.name) / "shadow.sqlite3")
            ident = body_id(event.get("Body") if kind=="ScanOrganic" else event.get("BodyID")) if kind in ("Scan","SAAScanComplete","ScanOrganic") else None
            before = None
            if ident is not None:
                with self.ledger.lock, self.ledger._connect() as conn:
                    before = self.core._body_view(self.ledger._load(conn,'bodies',commander,str(self.address),ident))
            result = self.ledger.apply(commander, event, self.system,
                                       self.address, historic=True)
            if result is not None:
                self.accepted += 1
                if before is not None:
                    with self.ledger.lock, self.ledger._connect() as conn:
                        after = self.core._body_view(self.ledger._load(conn,'bodies',commander,str(self.address),ident))
                    amount = None
                    if kind=='Scan' and not before.get('personallyScanned') and not before.get('personallyMapped') and after.get('personallyScanned'):
                        amount = after.get('currentValue')
                    elif kind=='SAAScanComplete' and before.get('personallyScanned') and not before.get('personallyMapped') and after.get('personallyMapped'):
                        if type(before.get('currentValue')) is int and type(after.get('currentValue')) is int:
                            amount = after['currentValue']-before['currentValue']
                    row = candidate({'address':str(self.address),'bodyId':ident,'kind':kind,'amount':amount,'observedAt':event['timestamp']})
                    if row is not None:
                        self.credit_candidates.append(row)
                    if kind=="ScanOrganic" and str(event.get("ScanType","")).casefold()=="analyse":
                        prior = before.get("bioSamples") or {}
                        for sid,specimen in (after.get("bioSamples") or {}).items():
                            if not specimen.get("completed") or (prior.get(sid) or {}).get("completed"):
                                continue
                            base = self.core.BIO_REFERENCE_VALUES.get(specimen.get("species"))
                            organic = candidate({"address":str(self.address),"bodyId":ident,"kind":"BioComplete",
                                "amount":base,"speciesId":sid,"possibleBonus":4*base if base is not None and after.get("ourFirstFootfall") is True else None,
                                "observedAt":event["timestamp"]})
                            if organic is not None:
                                self.credit_candidates.append(organic)
                group = EVENT_GROUP.get(kind)
                if group is not None:
                    self.event_counts[group] += 1
                self.latest = None
        except Exception:
            # A malformed event or storage failure must not break the reader.
            # Suppress the partial result instead of reporting it as complete.
            self.failed = True
            self.latest = None

    def snapshot(self):
        if not self.failed and self.accepted and self.latest is None:
            try:
                # Explicit historical address; never set the live meta pointer.
                with self.ledger.lock, self.ledger._connect() as conn:
                    result = self.ledger._snapshot(conn, self.commander, str(self.address) if self.address is not None else "")
                    self.prior_scan_evidence = []
                    if self.address is not None:
                        system = self.ledger._load(conn,"systems",self.commander,str(self.address))
                        sale = stamp(system.get("lastKnownSaleAt"))
                        for row in self.credit_candidates:
                            if row["kind"]!="Scan" or row["address"]!=str(self.address) or (sale is not None and stamp(row["observedAt"])<=sale):
                                continue
                            body = self.ledger._load(conn,"bodies",self.commander,str(self.address),row["bodyId"])
                            self.prior_scan_evidence.append({**row,"name":body.get("name")})
                self.latest_system = from_ledger_snapshot(result, {"name":self.system,"address":str(self.address)})
                bio = result.get("exobiology") or {}
                self.latest = {
                    "estimatedUnsold": result.get("unsoldEstimate"),
                    "estimateCoverage": result.get("unsoldValueCoverage"),
                    "observedCartographicSales": result.get("confirmedSalesLifetime"),
                    "observedBiologicalSales": bio.get("confirmedSalesLifetime"),
                }
            except Exception:
                self.failed = True
                self.latest = None
        return {"historicalOnly": True, "liveGalaxyVerified": False,
                "status": "failed" if self.failed else "limited" if self.limited else
                "observed" if self.latest is not None else "no_observations",
                "accepted": self.accepted, "eventCounts": dict(self.event_counts),
                "creditCandidates": deepcopy(self.credit_candidates) if not self.failed and not self.limited else [],
                "priorScanEvidence": deepcopy(self.prior_scan_evidence) if not self.failed and not self.limited else [],
                "totals": dict(self.latest) if self.latest is not None else None,
                "systemDetail": deepcopy(self.latest_system) if not self.failed and not self.limited else None,
                "systemContext": {"name": self.system, "address": str(self.address)}
                if self.address is not None else None}
