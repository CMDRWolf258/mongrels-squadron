"""Local, manual HUD-source comparison dialog for development Scout.

No production HUD mutation, persistent token, recurring polling, or LAN UI.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import tkinter as tk
from tkinter import ttk

from hud_comparison import fetch_comparison

LABELS = (("system", "System"), ("systemAddress", "System address"), ("shipName", "Ship name"), ("shipType", "Ship type"),
          ("shipId", "Ship ID"), ("shipIdent", "Ship callsign"),
          ("maxJumpRange", "Max jump range (ly)"), ("unladenMass", "Unladen mass (t)"),
          ("fuelCapacity", "Main fuel tank (t)"), ("fuelReserveCapacity", "Reserve tank (t)"),
          ("fuelScoopInstalled", "Fuel scoop"), ("fuelMain", "Main fuel (t)"),
          ("fuelReserve", "Reserve fuel (t)"), ("currentMass", "Estimated mass (t)"),
          ("jumpFuelUsed", "Model jump fuel (t)"), ("currentJumpRange", "Estimated jump range (ly)"),
          ("cargoCapacity", "Cargo capacity"),
          ("cargoCount", "Cargo count"), ("cargoFree", "Cargo free"), ("cargoManifest", "Cargo types"))
STATUS = {
    "compared_historical": "Historical comparison complete",
    "no_publication": "Waiting for standalone publication",
    "stale_development": "Standalone publication is stale",
    "development_not_ready": "Standalone reader is recovering or unavailable",
    "commander_not_matched": "Commander identity does not match",
    "observation_times_not_aligned": "Snapshot times differ · available values shown; only independently aligned fields are compared",
    "production_unavailable": "EDMC Scout observation unavailable",
    "invalid_development_contract": "Incompatible standalone bridge",
    "connection_or_contract_error": "Connection or response unavailable",
}


def presentation(result):
    status = result.get("status") if isinstance(result, dict) else None
    fields = result.get("fields", {}) if status in ("compared_historical", "observation_times_not_aligned") else {}
    rows = []
    for key, label in LABELS:
        field = fields.get(key, {})
        def display(value):
            if type(value) is bool:
                return "Yes" if value else "No"
            return str(value) if value is not None and value != "" else "Unknown"
        state = field.get("status", "unknown")
        if state not in {"match", "difference", "unknown"}:
            state = "unknown"
        rows.append((label, display(field.get("production")),
                     display(field.get("standalone")), state.capitalize()))
    summary = STATUS.get(status, "Comparison not available")
    timing = result.get("observationTiming", {}) if isinstance(result, dict) else {}
    if status == "observation_times_not_aligned" and timing:
        a = timing.get("standaloneJournalAt") or "Unknown"
        b = timing.get("productionUpdatedAt") or "Unknown"
        skew = timing.get("skewSeconds")
        summary += f"\nStandalone journal: {a} · EDMC update: {b}"
        if type(skew) in (int,float):
            summary += f" · {skew:g}s apart"
    return summary, rows

EVIDENCE = {
    "snapshot_values_only": "Snapshot only",
    "snapshot_times_not_aligned": "Different sample times",
    "system_journal_times_aligned": "Same arrival journal time",
    "cargo_timestamps_aligned": "Cargo times aligned",
    "ship_identity_mismatch": "Different ship IDs",
    "value_unavailable": "Value unavailable",
    "standalone_provenance_missing": "Missing source evidence",
    "standalone_field_after_snapshot": "Field time inconsistent",
    "production_ship_hold_unverified": "Ship hold unverified",
    "cargo_time_missing": "Missing cargo time",
    "cargo_times_not_aligned": "Cargo times differ",
    "production_cargo_after_sample": "Future cargo time",
    "ship_identity_unverified": "Ship ID unverified",
    "cargo_manifest_unverified": "Inventory incomplete",
    "cargo_capacity_unverified": "Capacity unverified",
    "fuel_estimate_unavailable": "No qualified estimate",
    "fuel_identity_unverified": "Ship/cargo unverified",
    "fuel_samples_not_aligned": "Fuel samples differ",
    "fuel_historical_only": "Conditional estimate",
}


def evidence(result, key):
    if not isinstance(result, dict) or result.get("status") not in ("compared_historical","observation_times_not_aligned"):
        return ""
    field = result.get("fields", {}).get(key, {})
    return EVIDENCE.get(field.get("reason"), "Evidence unavailable")


class ComparisonDialog:
    def __init__(self, root, endpoint, token, *, fetcher=fetch_comparison):
        self.window = tk.Toplevel(root)
        self.window.title("Mongrel Scout — HUD-source comparison")
        self.window.geometry("970x640")
        self.window.configure(bg="#091017")
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.endpoint, self.token = endpoint, token
        self.fetcher = fetcher
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ScoutCompare")
        self.future = None
        self.closed = False
        self.after_id = None
        self.status = tk.StringVar(value="Press Compare to read both local sources.")
        tk.Label(self.window, text="SCOUT SOURCE COMPARISON", bg="#091017", fg="#56d7ef",
                 font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=15, pady=(14, 5))
        tk.Label(self.window, text="Historical observations only · Unknown = not verified · No production changes",
                 bg="#091017", fg="#8ca5b0").pack(anchor="w", padx=15)
        table_frame = tk.Frame(self.window, bg="#091017")
        table_frame.pack(fill="both", expand=True, padx=15, pady=10)
        self.table = ttk.Treeview(table_frame, columns=("field","production","standalone","status","evidence"),
                                  show="headings", height=14)
        for key, title, width in (("field","Observation",140), ("production","EDMC Scout",230),
                                  ("standalone","Standalone",200), ("status","Result",100),
                                  ("evidence","Evidence",190)):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=85)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.tag_configure("Match", foreground="#166534")
        self.table.tag_configure("Difference", foreground="#b45309")
        self.button = ttk.Button(self.window, text="Compare now", command=self.refresh)
        self.button.pack(anchor="w", padx=15)
        tk.Label(self.window, textvariable=self.status, bg="#091017", fg="#d9edf5",
                 wraplength=735, justify="left").pack(anchor="w", padx=15, pady=10)
        self.render(None)
        self.status.set("Press Compare to read both local sources.")

    def render(self, result):
        summary, rows = presentation(result)
        for row in self.table.get_children():
            self.table.delete(row)
        for (key, _), row in zip(LABELS, rows):
            self.table.insert("", "end", values=(*row, evidence(result, key)), tags=(row[-1],))
        if isinstance(result, dict) and result.get("status") in ("compared_historical","observation_times_not_aligned"):
            for item in result.get("cargoCommodities", []):
                state = item["status"].capitalize()
                self.table.insert("", "end", values=("Cargo: " + item["key"], item["production"],
                                  item["standalone"], state, "Cargo times aligned"), tags=(state,))
        if isinstance(result, dict) and result.get("status") in ("compared_historical","observation_times_not_aligned"):
            nav = result.get("navigationObservation") or {}
            location, target, signal = (nav.get(k) or {} for k in ("system", "target", "routeSignal"))
            for label, value in (
                    ("Star coordinates", location.get("coordinates")),
                    ("Game FSD target", target.get("name")),
                    ("FSD target address", target.get("address")),
                    ("Target star class", target.get("starClass")),
                    ("Reported jumps", target.get("remainingJumps")),
                    ("Route event", signal.get("event")),
                    ("Route recovery", (result.get("routeRecovery") or {}).get("status")),
                    ("Plotted destination", ((result.get("routeRecovery") or {}).get("route") or {}).get("destination")),
                    ("Plotted jumps", ((result.get("routeRecovery") or {}).get("route") or {}).get("jumpCount")),
                    ("Plotted distance (ly)", ((result.get("routeRecovery") or {}).get("route") or {}).get("distanceLy"))):
                self.table.insert("", "end", values=(label, "Not comparable",
                                  str(value) if value is not None and value != "" else "Unknown",
                                  "Unknown", "Historical only"))
        if isinstance(result, dict) and result.get("status") in ("compared_historical","observation_times_not_aligned"):
            survey = result.get("explorationDiagnostics") or {}
            counts, totals = survey.get("eventCounts") or {}, survey.get("totals") or {}
            for label, value in (
                    ("Surveyor replay", survey.get("status")),
                    ("Accepted survey events", survey.get("accepted")),
                    ("Arrival events", counts.get("arrivals")),
                    ("Discovery scan events", counts.get("discoveryScans")),
                    ("Body scan events", counts.get("bodyScans")),
                    ("Mapping events", counts.get("mappingEvents")),
                    ("Organic scan events", counts.get("organicEvents")),
                    ("Estimated unsold (Cr)", totals.get("estimatedUnsold")),
                    ("Bodies valued", totals.get("estimateCoverage")),
                    ("Replay carto sales (Cr)", totals.get("observedCartographicSales")),
                    ("Replay bio sales (Cr)", totals.get("observedBiologicalSales"))):
                self.table.insert("", "end", values=(label, "Not comparable",
                    f"{value:,}" if type(value) is int else str(value) if value is not None else "Unknown",
                    "Unknown", "Bounded historical replay"))
        if isinstance(result,dict) and result.get("status") in ("compared_historical","observation_times_not_aligned"):
            detail = (result.get("explorationDiagnostics") or {}).get("systemDetail")
            if detail:
                for label, value in (("Surveyed system",detail["name"]),
                    ("Reported bodies",detail["reportedBodyCount"]),("Known bodies",detail["knownBodies"]),
                    ("Personally scanned",detail["personallyScannedBodies"]),("Personally mapped",detail["personallyMappedBodies"]),
                    ("Potential first bodies",detail["potentialFirstBodies"]),("FSS complete",detail["fssComplete"]),
                    ("System estimate (Cr)",detail["currentSystemEstimate"]),("Body rows omitted",detail["bodyCountTruncated"])):
                    self.table.insert("","end",values=(label,"Not comparable",
                        str(value) if value is not None else "Unknown","Unknown","Historical system"))
                for body in detail["bodies"]:
                    name = body["name"] or ("Body " + body["bodyId"])
                    kind = body["planetClass"] or body["starType"] or "Unknown class"
                    state = "Mapped" if body["personallyMapped"] else "Scanned" if body["personallyScanned"] else "Not confirmed"
                    value = body["currentValue"]
                    self.table.insert("","end",values=(name,kind,
                        f"{value:,} Cr" if value is not None else "Unknown",state,"Historical estimate"))
                advisor = detail.get("mappingAdvisor") or {}
                for target in advisor.get("targets", []):
                    self.table.insert("","end",values=("DSS #" + str(target["rank"]) + " " + target["name"],
                        str(target["distanceLs"]) + " ls" if target["distanceLs"] is not None else "Distance unknown",
                        f'{target["dssGainMin"]:,}–{target["dssGainMax"]:,} Cr',
                        "Potential gain","Historical heuristic"))
                if advisor:
                    self.table.insert("","end",values=("DSS targets omitted","Not comparable",
                        advisor["targetsTruncated"],"Unknown","Bounded historical view"))
                bio = detail.get("exobiology") or {}
                if bio:
                    self.table.insert("","end",values=("Completed bio base (Cr)","Not comparable",
                        bio["currentSystemCompletedEstimate"] if bio["currentSystemCompletedEstimate"] is not None else "Unknown",
                        "Estimate","Not reconciled to sales"))
                    self.table.insert("","end",values=("Bio body rows omitted","Not comparable",
                        bio["biologicalBodiesTruncated"],"Unknown","Bounded historical view"))
                for body in bio.get("biologicalBodies", []):
                    name = body["bodyName"] or "Body " + body["bodyId"]
                    genera = ", ".join(g["name"] or g["id"] for g in body["confirmedGenuses"])
                    self.table.insert("","end",values=(name + " bio",
                        str(body["signals"]) + " signals" if body["signals"] is not None else "Signals unknown",
                        genera or "Genus unknown","Historical",body["footfallStatus"]))
                    for specimen in body["sampledSpecies"]:
                        value = specimen["estimatedBaseValue"]
                        bonus = specimen["firstLoggedBonusEstimate"]
                        self.table.insert("","end",values=(specimen["species"] or specimen["speciesId"],
                            f'{specimen["samples"]}/3 samples',
                            f"{value:,} Cr" if value is not None else "Value unknown",
                            "Completed" if specimen["completed"] else "In progress",
                            f"Possible bonus {bonus:,} Cr" if bonus is not None else "Bonus unverified"))
                    if body["genusesTruncated"] or body["speciesTruncated"]:
                        self.table.insert("","end",values=("Bio details omitted",body["genusesTruncated"],
                            body["speciesTruncated"],"Unknown","Genus / species rows"))
        if isinstance(result,dict) and result.get("status") in ("compared_historical","observation_times_not_aligned"):
            expedition = result.get("expeditionDevelopment") or {}
            for name,value in (("Development expedition",expedition.get("status")),
                               ("Started",expedition.get("startedAt")),("Ended",expedition.get("endedAt"))):
                self.table.insert("","end",values=(name,"Not comparable",value or "Unknown",
                    "Local marker","Accounting disabled"))
            credits = result.get("expeditionCredits") or {}
            for name,key in (("Candidate estimate (Cr)","estimate"),("Excluded estimate (Cr)","excludedEstimate"),
                             ("Candidate scans","scanCount"),("Candidate maps","mapCount"),
                             ("Current system estimate","currentSystemEstimate"),("System excluded","currentSystemExcluded"),
                             ("Included prior scans","priorScanCount"),("Completed bio species","bioCompleted"),
                             ("Bio base estimate (Cr)","bioBaseEstimate"),("Possible bio bonus (Cr)","bioPossibleBonus"),
                             ("Unvalued bio species","bioUnknownValues")):
                value = credits.get(key)
                self.table.insert("","end",values=(name,"Not comparable",
                    f"{value:,}" if type(value) is int else str(value) if value is not None else "Unknown",
                    "Development","Incomplete replay"))
        self.status.set(summary)

    def refresh(self):
        if self.closed or self.future is not None:
            return
        self.render(None)
        self.status.set("Reading both local sources…")
        self.button.configure(state="disabled")
        self.future = self.worker.submit(self.fetcher, self.endpoint, self.token)
        self.after_id = self.window.after(100, self.check)

    def check(self):
        self.after_id = None
        if self.closed:
            return
        if not self.future.done():
            self.after_id = self.window.after(100, self.check)
            return
        try:
            result = self.future.result()
        except Exception:
            result = {"status":"connection_or_contract_error"}
        self.future = None
        self.render(result)
        self.status.set(self.status.get() + " · sampled " +
                        datetime.now(timezone.utc).strftime("%H:%M:%S UTC") +
                        " · refresh for a new sample")
        self.button.configure(state="normal")

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.after_id is not None:
            self.window.after_cancel(self.after_id)
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.token = None
        self.endpoint = None
        self.window.destroy()
