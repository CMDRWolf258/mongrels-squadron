"""Packaged qualification with synthetic journals and disposable state only."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from app_support import APP_VERSION, diagnostics, build_identity, build_label
from release_policy import REPORTING_CAPABLE
from journal_reader import JournalReader
from lifecycle import InstanceLock, load_preferences, save_preferences
from shadow_surveyor import ShadowSurveyor
from tray import windows_icon


def qualify(output: Path) -> int:
    checks = {}
    stage = 'setup'
    try:
        with TemporaryDirectory(prefix="mongrel-scout-qualification-") as directory:
            root = Path(directory)
            journals = root / "journals"
            journals.mkdir()
            def event(kind, **fields):
                return {"event": kind, "timestamp": "2026-12-13T00:00:00Z", **fields}
            records = [
                event("Fileheader", gameversion="4.0", part=1),
                event("LoadGame", Commander="Synthetic", Ship="Type8", ShipID=8),
                event("Loadout", Ship="Type8", ShipID=8, CargoCapacity=395),
                event("Location", StarSystem="Synthetic System", SystemAddress=123),
                event("Docked", StationName="Synthetic Port", StationType="Coriolis", MarketID=42,
                      StationFaction={"Name":"Synthetic Faction"}),
                event("RedeemVoucher", Type="bounty", Amount=100, Faction="Synthetic Faction"),
                event("MiningRefined", Type="platinum"),
                event("SellOrganicData", BioData=[{"Value":1000,"Bonus":4000}]),
                event("Cargo", Vessel="Ship", Count=2, Inventory=[{"Name":"steel","Count":2}]),
                event("Scan", SystemAddress=123, BodyID=2, BodyName="Synthetic System 2",
                      PlanetClass="Water world", MassEM=0.9, WasDiscovered=False,
                      WasMapped=False, ScanType="Detailed"),
            ]
            (journals / "Journal.2026-12-13T000000.01.log").write_text(
                "".join(json.dumps(row)+"\n" for row in records), encoding="utf-8")
            stage = 'surveyor_replay'
            surveyor = ShadowSurveyor()
            try:
                reader = JournalReader(journals, shadow_surveyor=surveyor)
                snapshot = reader.poll()
                checks["journal"] = (snapshot["observation"]["commander"] == "Synthetic"
                                     and snapshot["observation"]["system"] == "Synthetic System"
                                     and not snapshot["unread"])
                stage = "inventory"
                checks["inventory"] = (snapshot["inventory"].get("cargo") or {}).get("count") == 2
                checks["intelligence"] = snapshot["shadowIntelligence"]["counts"].get("system") == 1
                survey = snapshot["shadowSurveyor"]
                checks["surveyor"] = (survey["status"] == "observed" and
                                      (survey["totals"]["estimatedUnsold"] or 0) > 0)
                checks["activityPreview"] = (snapshot["activityPreview"]["reportingEnabled"] is False and
                    any(row.get("offlineContractRow",{}).get("event")=="RedeemVoucher"
                        for row in snapshot["activityPreview"]["rows"]))
                stage = "loopback_bridge"
                from dev_bridge import Bridge
                from urllib.request import Request, build_opener, ProxyHandler
                bridge = Bridge()
                try:
                    url = bridge.start()
                    bridge.publish(snapshot)
                    opener = build_opener(ProxyHandler({}))
                    req = Request(url+"/dev/v1/state",headers={"Authorization":"Bearer "+bridge.token})
                    with opener.open(req,timeout=4) as response:
                        state=json.load(response)
                    checks["loopbackBridge"] = (state.get("commander")=="Synthetic" and
                        state.get("historicalOnly") is True and state.get("reportingEnabled") is False)
                finally:
                    bridge.close()
                report = diagnostics(snapshot)
                identity=build_identity()
                checks["releaseIdentity"]=(all(report.get(k)==v for k,v in identity.items())
                    and ((identity["buildSequence"] is None and identity["buildCommit"] is None)
                         or (type(identity["buildSequence"]) is int and identity["buildSequence"]>0
                             and len(identity["buildCommit"] or "")==40)))
                checks["readOnly"] = (not report["liveGalaxyVerified"] and
                                      report["hudConnection"] == report["websiteReporting"] == "disabled")
            finally:
                surveyor.close()
            stage = "station_inventory_catalogue"
            from station_inventory import catalogue, read_inventory, export_inventory_csv
            reference = ("2026-12-13T00:00:00Z", "Synthetic System", 123, "Synthetic Port", 42)
            payload = {"timestamp": reference[0], "event": "Shipyard", "StarSystem": reference[1],
                       "SystemAddress": reference[2], "StationName": reference[3], "MarketID": reference[4],
                       "PriceList": [{"ShipType": "panthermkii", "ShipPrice": 100000000, "id": 1}]}
            (journals/"Shipyard.json").write_text(json.dumps(payload), encoding="utf-8")
            found = read_inventory(journals, reference, "Shipyard")
            checks["stationInventoryCatalogue"] = (len(found) == 1 and found[0].label == "Panther Clipper Mk II"
                and found[0].price == 100000000 and catalogue()["modules"].get("int_hyperdrive_size5_class5") == "5A Frame Shift Drive"
                and "Synthetic Port" in export_inventory_csv(reference, "Shipyard", found))
            stage = "historical_statistics"
            from activity_statistics import scan,summarize
            from datetime import datetime,timezone
            history_root=root/"historical"
            history_root.mkdir()
            history_records=[{**row,"timestamp":"2026-12-12T00:00:00Z"} for row in records]
            history_records.append({"event":"Shutdown","timestamp":"2026-12-12T00:00:00Z"})
            (history_root/"Journal.2026-12-12T000000.01.log").write_text("".join(json.dumps(row)+"\n" for row in history_records),encoding="utf-8")
            statistics=scan(history_root,"Journal.2026-12-13T000000","Synthetic","4.0",now=datetime(2026,12,13,tzinfo=timezone.utc))
            totals=summarize(statistics,7)
            checks["historicalStatistics"]=(statistics["sessions"]==1 and totals["Mining"]["qualifiedValue"]==1
                and totals["Exobiology"]["qualifiedValue"]==5000 and totals["Combat"]["qualifiedValue"]==100)
            stage = "release_policy"
            from live_reporting import LIVE_RELEASE_ENABLED,ReportingWorker
            from raven_runtime import RAVEN_WRITE_RELEASE_ENABLED
            worker=ReportingWorker(root/"never-activate")
            try:
                worker.start(None,"mscout_"+"x"*43,handoff_confirmed=False)
                checks["explicitHandoff"]=False
            except PermissionError:
                checks["explicitHandoff"]=not (root/"never-activate").exists()
            checks["releasePolicy"]=(LIVE_RELEASE_ENABLED is REPORTING_CAPABLE and RAVEN_WRITE_RELEASE_ENABLED is REPORTING_CAPABLE)
            stage = "preferences"
            prefs = root / "preferences"
            save_preferences(prefs, journals)
            checks["preferences"] = load_preferences(prefs) == (journals, "loaded")
            stage = 'instance_lock'
            lock = InstanceLock(prefs)
            try:
                checks["instanceLock"] = lock.acquire()
            finally:
                lock.close()
            if sys.platform == "win32":
                stage = "website_tls_policy"
                import ssl,truststore
                from website_identity import website_tls_context
                context=website_tls_context()
                checks["websiteTlsPolicy"]=(isinstance(context,truststore.SSLContext)
                    and context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname is True)
                stage = "tray_backend"
                icon = windows_icon(lambda: None, lambda: None)
                checks["trayBackend"] = icon.icon.size == (64, 64)
                import tkinter as tk
                from tkinter import ttk
                stage = "credential_protection"
                from website_credentials import CredentialStore
                store=CredentialStore(prefs)
                synthetic_token="mscout_"+"x"*43
                store.save(synthetic_token)
                checks["credentialProtection"]=(store.load()==(synthetic_token,"loaded") and
                    synthetic_token.encode() not in store.path.read_bytes())
                store.remove()
                stage = "tk"
                window = tk.Tk()
                try:
                    window.withdraw()
                    ttk.Label(window, text="Synthetic qualification").pack()
                    window.update_idletasks()
                    checks["tk"] = True
                    stage="command_shell"
                    from types import SimpleNamespace
                    from command_ui import CommandShell
                    from command_theme import BG,PANEL,ACCENT,HOVER,SURFACE,toggle,scale
                    actions=("toggle_hud_bridge","show_website","show_raven_connection","show_report_review","toggle_persistent_surveyor")
                    invoked=[]
                    fake=SimpleNamespace(root=window,restore_pending=False,hud_bridge=None,reporting_action=None,
                        **{action:(lambda a=action:invoked.append(a)) for action in actions})
                    shell=CommandShell(fake,APP_VERSION,REPORTING_CAPABLE)
                    shell.bind_page_wheel()
                    shell.show("Dashboard")
                    shell.paint_nav("Connections",True)
                    checks["modernNavigation"]=(shell.nav["Connections"].cget("bg")==HOVER
                        and shell.nav_indicators["Dashboard"].cget("bg")==ACCENT)
                    shell.paint_nav("Connections",False)
                    variable=tk.BooleanVar(master=window,value=False)
                    calls=[]
                    switch=toggle(shell.pages["Settings"],"Synthetic switch",variable,lambda:calls.append(variable.get()))
                    switch.invoke()
                    selected=variable.get() is True and calls==[True]
                    switch.configure(state="disabled")
                    switch.invoke()
                    checks["modernSwitch"]=(selected and variable.get() is True and calls==[True])
                    style=ttk.Style(window)
                    checks["modernControls"]=(int(style.lookup("Scout.Dialog.TCombobox","arrowsize"))>=18
                        and style.lookup("Scout.TButton","background",("active",))==HOVER
                        and style.lookup("Scout.TButton","bordercolor",("focus",))==ACCENT
                        and scale(window,20)>=20)
                    shell.refresh(None,None,None)
                    checks["commandBuildLabel"]=shell.build_label.cget("text")==build_label()
                    checks["commandShellUnknown"]=shell.values["pending"][0].get()=="—"
                    shell.refresh({"status":"observed","unread":False,"hudCompatibilityReady":True,
                        "observation":{"commander":"Synthetic","system":"Diaba"},
                        "dashboardOutbox":{"status":"review_required","states":{"pending":2,"review":1,"acknowledged":3}}},None,1)
                    for page in shell.pages:
                        shell.show(page)
                        window.update_idletasks()
                    fake.hud_button.invoke()
                    checks["commandShell"]=(len(shell.pages)==8 and shell.values["commander"][0].get()=="Synthetic"
                        and shell.values["pending"][0].get()=="2" and shell.values["review"][0].get()=="1"
                        and invoked==["toggle_hud_bridge"])
                    shell.refresh(snapshot,None,1)
                    shell.show("Activity")
                    checks["commandActivity"]=(shell.values["activityCombat"][0].get()=="100 Cr"
                        and shell.activity_list.size()==3
                        and shell.values["activityMining"][0].get()=="1 t"
                        and shell.values["activityExobiology"][0].get()=="5,000 Cr")
                    shell.layout_for_width(640)
                    three=next(cards for grid,cards,preferred in shell.metric_grids if preferred==3 and len(cards)>=3)
                    narrow=three[2].grid_info()
                    shell.layout_for_width(1000)
                    wide=three[2].grid_info()
                    checks["commandResponsive"]=(int(narrow["row"])==1 and int(narrow["column"])==0
                        and int(wide["row"])==0 and int(wide["column"])==2
                        and not shell.activity_list.bind("<MouseWheel>"))
                    shell.activity_list.selection_set(0)
                    shell.activity_selection()
                    selected=shell.activity_rows[0]
                    from copy import deepcopy
                    updated=deepcopy(snapshot)
                    updated["commanderActivity"]["sessions"][0]["omitted"]+=1
                    shell.refresh(updated,None,1)
                    checks["commandActivitySelection"]=(shell.activity_list.curselection()==(0,)
                        and shell.activity_rows[0]==selected)
                    shell.activity_category.set("Trade")
                    shell.render_activity()
                    checks["commandActivityFilter"]=shell.activity_list.size()==0
                    shell.refresh(None,None,10)
                    checks["commandActivityStale"]=(shell.activity_list.size()==0
                        and shell.values["activityCount"][0].get()=="—")
                    checks["commandShellStale"]=shell.values["commander"][0].get()=="Commander not observed" and shell.values["pending"][0].get()=="—"
                    checks["commandRecovery"]=(len(shell.values["recovery:Journal"])==1
                        and "No action if Elite is closed" in shell.values["recovery:Journal"][0].get()
                        and shell.values["evidence:Squadron feed"][0].get()=="—")
                    stage="command_dialogs"
                    from website_ui import WebsiteDialog
                    from raven_ui import RavenDialog
                    from report_review_ui import ReportReviewDialog
                    fake.preferences_root=prefs
                    dialogs=[]
                    try:
                        for dialog_type in (WebsiteDialog,RavenDialog,ReportReviewDialog):
                            dialog=dialog_type(fake)
                            dialogs.append(dialog)
                            dialog.window.withdraw()
                            window.update_idletasks()
                        website,raven,review=dialogs
                        checks["commandDialogs"]=(all(d.window.cget("bg")==BG for d in dialogs)
                            and website.entry.cget("style")=="Scout.Dialog.TEntry"
                            and raven.entry.cget("style")=="Scout.Dialog.TEntry"
                            and website.entry.cget("show")=="*" and raven.entry.cget("show")=="*"
                            and len(website.buttons)==5 and len(review.buttons)==3
                            and review.list.cget("bg")==PANEL
                            and bool(review.list.cget("yscrollcommand")))
                        from command_deck_dialogs import present,deck_work_area
                        fake.deck_hidden=True
                        present(website.window,deck_work_area())
                        window.update_idletasks()
                        checks["protectedDialogIsolation"]=(window.state()=="withdrawn" and website.window.state()=="normal")
                        website.window.withdraw()
                    finally:
                        for dialog in reversed(dialogs):
                            dialog.close()
                finally:
                    window.destroy()
    except Exception as exc:
        checks["exception"] = type(exc).__name__
        checks["failedStage"] = stage
    if getattr(sys,"frozen",False):
        from hud_application import launcher_path
        try:
            script=launcher_path().read_text(encoding="utf-8")
            checks["suiteLaunchResource"] = all(marker in script for marker in (
                "[switch]$HudOnly", "[int]$ScoutPid", "[switch]$AdvancedHud", "function Get-SuitePlan", "function Resolve-AdvancedHud",
                "Invoke-SuiteLaunch $ScoutExe $HudExe ([bool]$PlanOnly) ([bool]$HudOnly) $ScoutPid ([bool]$AdvancedHud)"))
        except OSError:
            checks["suiteLaunchResource"] = False
    required = {"journal", "inventory", "intelligence", "surveyor", "readOnly", "preferences",
                "instanceLock", "trayBackend", "tk", "activityPreview", "loopbackBridge", "credentialProtection","explicitHandoff","releasePolicy","commandShellUnknown","commandShell","commandShellStale","commandDialogs","protectedDialogIsolation","commandRecovery","commandActivity","commandActivityFilter","commandActivityStale","historicalStatistics","commandResponsive","commandActivitySelection","releaseIdentity","commandBuildLabel","modernNavigation","modernSwitch","modernControls","websiteTlsPolicy","stationInventoryCatalogue"}
    if getattr(sys,"frozen",False):
        required.add("suiteLaunchResource")
    ok = required.issubset(checks) and all(value is True for value in checks.values())
    output.write_text(json.dumps({"version": APP_VERSION, **build_identity(), "packaged": bool(getattr(sys, "frozen", False)),
                                  "ok": ok, "reportingCapable": REPORTING_CAPABLE, "checks": checks}, indent=2), encoding="utf-8")
    return 0 if ok else 1
