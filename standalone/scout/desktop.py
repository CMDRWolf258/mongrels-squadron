"""Read-only desktop prototype for Mongrel Scout; no production services."""
from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor,Future
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk, messagebox

from journal_reader import JournalReader, default_directory
from lifecycle import InstanceLock, load_preferences, save_preferences, settings_root
from tray import Tray
from lifecycle import load_background_preferences, save_background_preferences
from lifecycle import load_integration_restore,save_integration_restore,load_intelligence_preference,save_intelligence_preference
from lifecycle import load_surveyor_startup,save_surveyor_startup
from startup import Startup
import time
import json
from datetime import datetime, timezone
from app_support import APP_VERSION, diagnostics, launch_restart

from operations_view import display_game_label
from command_theme import BG,PANEL,TEXT,MUTED,ACCENT,toggle,enable_dpi_awareness
POLL_MS = 1000


def display_snapshot(snapshot):
    """Project only labeled historical observations; never imply live connectivity."""
    if not isinstance(snapshot, dict) or snapshot.get("status") != "observed":
        status = (snapshot or {}).get("status") if isinstance(snapshot, dict) else None
        return {
            "status": {"no_journal": "No journal files found", "unavailable": "Journal folder unavailable",
                       "failed": "Reader error — retrying"}.get(status, "Reading journal files…"),
            "commander": "Unknown", "ship": "Unknown", "system": "Unknown",
            "game": "Unknown", "cargo": "Unknown", "event": "Unknown",
            "dashboard": "Not associated",
        }
    obs = snapshot.get("observation") or {}
    inv = snapshot.get("inventory") or {}
    ship = inv.get("ship") or {}
    cargo = inv.get("cargo")
    pending = snapshot.get("unread")
    state = ("Journal ahead of Windows clock" if snapshot.get("journalClock")=="ahead" else
             "Waiting for journal clock to catch up…" if snapshot.get("journalClock")=="waiting" else
             "Finishing live journal append…" if pending and snapshot.get("liveAppendCatchup") is True else
             "Recovering historical journal…" if pending else
             "Shutdown recorded · historical" if obs.get("shutdown_observed") else
             "Journal read · live game unverified")
    ship_name = ship.get("ShipName") or display_game_label("ship",ship.get("type") or obs.get("ship")) or "Unknown"
    cargo_text = "Unknown"
    if cargo is not None:
        capacity = ship.get("CargoCapacity")
        cargo_text = f"{cargo['count']} / {capacity} t" if capacity is not None else f"{cargo['count']} t"
    elif inv.get("cargoAwaitingSidecar"):
        cargo_text = "Awaiting matching cargo file"
    game = " · ".join(str(obs[key]) for key in ("game_version", "expansion", "game_mode") if obs.get(key))
    event = " · ".join(str(obs[key]) for key in ("last_event", "timestamp") if obs.get(key))
    dashboard = snapshot.get("dashboard") or {}
    return {"status": state, "commander": obs.get("commander") or "Unknown",
            "ship": ship_name, "system": obs.get("system") or "Unknown",
            "game": game or "Unknown", "cargo": cargo_text, "event": event or "Unknown",
            "dashboard": ("Observed · identity unverified" if dashboard.get("status") == "observed"
                          else "Unavailable / not verified")}


class Desktop:
    def __init__(self, root, directory, preferences_root, preference_status, *, show_window=False,
                 dev_bridge=None, bridge_url=None):
        self.root = root
        self.dev_bridge = dev_bridge
        self.hud_bridge = None
        self.integration_restore,_=load_integration_restore(preferences_root)
        # Diagnostic comparison launches must not take over the EDMC port.
        self.restore_pending=bool(self.integration_restore["hud"] and dev_bridge is None)
        from release_policy import REPORTING_CAPABLE
        surveyor_startup=load_surveyor_startup(preferences_root)
        self.restore_surveyor_pending=None
        if dev_bridge is None and (REPORTING_CAPABLE or surveyor_startup["scope"] is not None) and surveyor_startup["enabled"]:
            # Empty scope means a new standalone ledger; never an unrestricted
            # restoration of an existing remembered ledger.
            self.restore_surveyor_pending=surveyor_startup["scope"] or {}
        self.surveyor_startup_issue=None
        self.surveyor_remember=False
        self.bridge_url = bridge_url
        self.comparison_dialog = None
        self.surveyor_dialog = None
        self.website_dialog = None
        self.directory = Path(directory)
        self.preferences_root = preferences_root
        self.reader = None
        from live_reporting import ReportingWorker,LIVE_RELEASE_ENABLED
        self.reporting = ReportingWorker(preferences_root)
        from inara_reporting import InaraReporter
        self.inara=InaraReporter(preferences_root,capable=LIVE_RELEASE_ENABLED and dev_bridge is None)
        from eddn_reporting import EddnReporter
        self.eddn=EddnReporter(preferences_root,capable=LIVE_RELEASE_ENABLED and dev_bridge is None)
        self.reporting_stop_future = None
        self.reporting_action = None
        self.reporting_owned = False
        self.reporting_message = "Reporting disabled in this build" if not LIVE_RELEASE_ENABLED else "Reporting not started"
        self.shadow_surveyor = None
        self.surveyor_action=None
        self.surveyor_active=False
        self.expedition = None
        self.expedition_credits = None
        if dev_bridge is not None:
            from expedition_session import ExpeditionSession
            self.expedition = ExpeditionSession(preferences_root)
            from expedition_credits import ExpeditionCredits
            self.expedition_credits = ExpeditionCredits(self.expedition)
        # Normal launches need the same journal qualification and local
        # Surveyor model as explicit development launches.
        from shadow_surveyor import ShadowSurveyor
        self.shadow_surveyor = ShadowSurveyor()
        self.generation = 0
        self.future = None
        self.closed = False
        self.restart_requested = False
        self.pending_update_setup = None
        from update_ui import UpdateController,WebsiteRestoreProbe
        self.update_controller=UpdateController(self)
        self.website_restore_probe=WebsiteRestoreProbe()
        self.update_resume=None
        self.raven_restore_status=None
        self.last_snapshot = None
        self.command_deck_preview = None
        from lifecycle import load_deck_preferences,primary_deck_on_launch
        self.deck_preferences=load_deck_preferences(preferences_root)
        self.deck_primary=primary_deck_on_launch(preferences_root,packaged=bool(getattr(sys,"frozen",False)))
        self.deck_hidden=False
        self.clean_restart_scope=None
        self.clean_restart_raven=None
        self.deck_focus_deadline=None
        self.deck_legacy_override=False
        self.deck_preference_result={"sequence":0,"key":"","ok":False,"message":""}
        self.statistics_dialog = None
        self.mining_history_page=0
        self.mining_history_scope=None
        self.map_request_pending=None
        self.last_poll_at = None
        self.hidden = False
        self.tray = Tray()
        self.startup = Startup()
        self.launch_deadline = time.monotonic() + 5
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ScoutJournal")
        from bookmark_sync_service import BookmarkSyncService
        self.bookmark_sync=BookmarkSyncService(self)
        root.title("Mongrel Scout — " + APP_VERSION)
        root.protocol("WM_DELETE_WINDOW", self.window_close)
        from command_ui import CommandShell
        self.command_shell=CommandShell(self,APP_VERSION,LIVE_RELEASE_ENABLED)
        self.labels={}
        frame=self.command_shell.pages["Settings"]
        self.command_shell.section(frame,"Journal and local preferences","Choose where Scout reads Elite Dangerous journals.")
        self.path_text=tk.StringVar(value=str(self.directory))
        tk.Label(frame,textvariable=self.path_text,bg=BG,fg=TEXT,wraplength=610,justify="left").pack(anchor="w")
        buttons=tk.Frame(frame,bg=BG)
        buttons.pack(fill="x",pady=(6,12))
        ttk.Button(buttons,text="Choose journal folder",style="Scout.TButton",command=self.choose).pack(side="left",padx=(0,8))
        ttk.Button(buttons,text="Use default",style="Scout.TButton",
                   command=lambda:self.change_directory(default_directory(),use_default=True)).pack(side="left")
        self.settings_text.set("Local preferences ready" if preference_status in {"loaded","missing"} else
                               "Settings unavailable or unsupported — retained without changes")
        self.command_shell.section(frame,"Windows and background behavior")
        close_pref,launch_pref=load_background_preferences(preferences_root)
        self.close_to_tray=tk.BooleanVar(value=close_pref)
        self.launch_minimized=tk.BooleanVar(value=launch_pref)
        self.pending_launch_hide=launch_pref and not show_window
        def check(text,variable,command,state="normal"):
            control=toggle(frame,text,variable,command,state)
            control.pack(anchor="w",pady=3)
            return control
        self.tray_checkbox=check("Close window to tray",self.close_to_tray,self.save_background,"disabled")
        check("Launch minimized to tray",self.launch_minimized,self.save_background)
        startup_status=self.startup.status()
        self.start_with_windows=tk.BooleanVar(value=startup_status=="enabled")
        self.startup_checkbox=check("Start with Windows",self.start_with_windows,self.toggle_startup,
            "normal" if startup_status in {"enabled","disabled"} else "disabled")
        self.startup_text=tk.StringVar(value="Windows startup: "+startup_status)
        self.tray_text=tk.StringVar(value="Initializing optional tray…")
        for var in (self.startup_text,self.tray_text):
            tk.Label(frame,textvariable=var,bg=BG,fg=MUTED,wraplength=600).pack(anchor="w")
        self.command_shell.section(frame,"Local intelligence","Optional retained local evidence and activity for the HUD/iPad. No upload. All profiles in the selected journal folder; 90-day / 64 MiB retention policy.")
        self.intelligence_enabled=tk.BooleanVar(value=load_intelligence_preference(preferences_root))
        check("Enable local intelligence while HUD is connected",self.intelligence_enabled,self.toggle_intelligence)
        self.command_shell.section(frame,"Application")
        from release_policy import command_deck_available
        if command_deck_available():
            ttk.Button(frame,text="Open Command Deck",style="Scout.Primary.TButton",
                       command=lambda:self.open_command_deck(primary=self.deck_primary)).pack(anchor="w",pady=4)
            tk.Label(frame,text="Command Deck · native controls remain available for recovery",bg=BG,fg=MUTED,
                     wraplength=600).pack(anchor="w")
        buttons=tk.Frame(frame,bg=BG)
        buttons.pack(fill="x",pady=4)
        self.hide_button=ttk.Button(buttons,text="Hide to tray",style="Scout.TButton",command=self.hide_to_tray,state="disabled")
        self.hide_button.pack(side="left",padx=(0,5))
        for label,command in (("Restart",self.restart),("Exit",self.close)):
            ttk.Button(buttons,text=label,style="Scout.TButton",command=command).pack(side="left",padx=5)
        self.command_shell.section(frame,"Scout updates")
        self.update_text=tk.StringVar(value="")
        tk.Label(frame,textvariable=self.update_text,bg=BG,fg=MUTED,wraplength=620,justify="left").pack(anchor="w",pady=4)
        self.update_progress=ttk.Progressbar(frame,mode="determinate",maximum=100)
        update_buttons=tk.Frame(frame,bg=BG)
        update_buttons.pack(anchor="w",pady=4)
        self.update_check_button=ttk.Button(update_buttons,text="Check for Scout updates",style="Scout.TButton",command=self.show_updates)
        self.update_check_button.pack(side="left")
        self.update_install_button=ttk.Button(update_buttons,text="Update and restart",style="Scout.Primary.TButton",command=self.install_update)
        self.refresh_update_controls()
        ttk.Button(frame,text="Diagnostics",style="Scout.TButton",command=self.show_diagnostics).pack(anchor="w",pady=4)
        if self.dev_bridge is not None:
            self.command_shell.section(frame,"Development tools","Comparison and synthetic diagnostics only.")
            for label,command in (("Development bridge connection",self.show_bridge),("Compare with EDMC Scout",self.show_comparison),
                ("Development Surveyor",self.show_surveyor),("Activity reporting preview",self.show_activity),
                ("Development expedition",self.show_expedition)):
                ttk.Button(frame,text=label,style="Scout.TButton",command=command).pack(anchor="w",pady=3)
        self.command_shell.bind_page_wheel()
        self.render(None)
        self.tray.start()
        self.root.after(0, self.tick)
        self.root.after(200, self.tray_tick)

    def render(self, snapshot):
        self.last_snapshot = snapshot
        # Restore and checkpoint accepted logistics even when the deck is closed.
        logistics=getattr(self,"logistics_workspace",None)
        if logistics is not None or (getattr(self,"preferences_root",None) is not None
                                     and getattr(self,"directory",None) is not None and hasattr(self,"generation")):
            logistics=Desktop.logistics_state(self)
            logistics.sync(snapshot,self.generation,0)
        if hasattr(self,"mining_history_page"):
            obs=(snapshot or {}).get("observation") or {}
            scope=(self.generation,obs.get("commander")) if (snapshot or {}).get("status")=="observed" and obs.get("commander") else None
            if scope!=self.mining_history_scope:
                self.mining_history_scope=scope
                self.mining_history_page=0
        if getattr(self,"persistent_surveyor_button",None) is not None:
            view=(snapshot or {}).get("persistentSurveyor") or {}
            status=view.get("status")
            self.surveyor_active=status in ("active","catching_up","current_system_unavailable","resuming","session_ended")
            self.persistent_surveyor_button.configure(text="Pause persistent Surveyor" if self.surveyor_active else
                "Pause automatic Surveyor" if getattr(self,"restore_surveyor_pending",None) is not None else
                "Import and enable Surveyor" if getattr(self,"surveyor_startup_issue",None)=="import_required" else "Enable persistent Surveyor")
        # Active engineering trips live independently of the visible planner.
        # A qualified poll records exact workshop docks and bound ship evidence.
        trip_view=None
        if hasattr(self,"preferences_root") and hasattr(self,"generation"):
            try:
                from expedition_journal import scoped_commander
                snap=snapshot or {}
                eligible=(snap.get("hudCompatibilityReady") is True or
                          any(isinstance(snap.get(k),dict) for k in ("materialInventory","odysseyInventory")))
                identity=scoped_commander(snapshot,self.generation,0) if eligible else None
                workspace=getattr(self,"engineering_workspace",None)
                if workspace is None and identity:
                    from engineering_planner import EngineeringWorkspace
                    workspace=self.engineering_workspace=EngineeringWorkspace(self.preferences_root)
                if workspace is not None:trip_view=workspace.trip_hud_view(identity,snapshot)
            except (ValueError,OSError,TypeError,RecursionError):
                trip_view=None
        if getattr(self,"hud_bridge",None) is not None or self.dev_bridge is not None:
            published = dict(snapshot) if isinstance(snapshot,dict) else {}
            published["engineeringTrip"]=trip_view
            published.pop("miningHistory",None)
            published.pop("flightBriefing",None)
            published.pop("navigationMap",None)
            published.pop("pickupJournal",None)
            ship_equipment=published.pop("shipEngineering",None)
            published.pop("personalEquipment",None)
            foot_equipment=published.pop("activeFootLoadout",None)
            if getattr(self,"expedition",None) is not None:
                published['expeditionDevelopment'] = self.expedition.view(snapshot,self.directory)
                published['expeditionCredits'] = self.expedition_credits.ingest(snapshot,self.directory)
            if getattr(self,"hud_bridge",None) is not None:
                reporting=getattr(self,"reporting",None)
                authority=reporting.route_authority() if reporting is not None else None
                self.hud_bridge.surveyor_enabled=bool(getattr(self,"surveyor_active",False))
                mining_authority=reporting.mining_authority() if reporting is not None else None
                flight,pickup=logistics.hud_views(snapshot,self.generation,0) if logistics is not None else (None,None)
                self.hud_bridge.publish({**published,"shipEngineering":ship_equipment,"activeFootLoadout":foot_equipment},route_authority=authority,mining_authority=mining_authority,
                    surface_directory=self.directory,logistics_flight=flight,logistics_pickup=pickup)
                self.hud_bridge.process_clipboard(self.copy_route_system)
            if self.dev_bridge is not None:
                self.dev_bridge.publish({k:v for k,v in published.items() if k not in ("materialInventory","odysseyInventory","engineerProgress","engineeringTrip")})
        self.last_poll_at = datetime.now(timezone.utc) if snapshot is not None else None
        for key,value in display_snapshot(snapshot).items():
            if key in self.labels:
                self.labels[key].set(value)
        self.refresh_command_shell()

    def open_command_deck(self,primary=False):
        from release_policy import command_deck_available
        if not command_deck_available():
            return
        deck=getattr(self,"command_deck_preview",None)
        if deck is not None and deck.process.poll() is None:
            self.settings_text.set("Command Deck already open")
            if primary:
                self.request_deck_focus()
            return
        if deck is not None:
            deck.close()
        try:
            from command_deck_pipe import DeckPublisher
            workspace=getattr(self,"engineering_workspace",None)
            if workspace is not None:workspace.invalidate()
            self.engineering_workspace=None
            self.command_deck_preview=DeckPublisher()
            self.settings_text.set("Opening Command Deck · native recovery available")
            if primary:
                self.request_deck_focus()
            self.refresh_command_shell()
        except (OSError,RuntimeError,ImportError):
            self.command_deck_preview=None
            self.show_window()
            messagebox.showwarning("Command Deck","New interface unavailable. Native recovery is ready.",parent=self.root)

    def request_deck_focus(self):
        deck=getattr(self,"command_deck_preview",None)
        if deck is None or deck.process.poll() is not None or deck.stop.is_set() or deck.channel_closed.is_set():
            return False
        # Native dialogs can stay open independently. Never hide their owner
        # implicitly while a native confirmation or credential dialog is open.
        if any(isinstance(child,tk.Toplevel) and child.winfo_exists() for child in self.root.winfo_children()):
            self.settings_text.set("Close the native dialogs before returning to Command Deck.")
            return False
        self.deck_focus_deadline=time.monotonic()+35
        self.advance_deck_focus()
        if deck.ready.is_set():
            from command_deck_dialogs import focus_deck
            focus_deck()
        return True

    def advance_deck_focus(self):
        deck=getattr(self,"command_deck_preview",None)
        from command_deck_lifecycle import transition
        available=(deck is not None and deck.process.poll() is None and not deck.stop.is_set()
                   and not deck.channel_closed.is_set())
        decision=transition(available=available,ready=available and deck.ready.is_set(),
            hidden=self.deck_hidden,deadline=self.deck_focus_deadline,now=time.monotonic(),
            dialog_open=any(isinstance(child,tk.Toplevel) and child.winfo_exists() for child in self.root.winfo_children()))
        if decision=="keep":
            return
        self.deck_focus_deadline=None
        if decision in ("recover","timeout"):
            self.show_window()
            self.settings_text.set("Command Deck unavailable · native recovery window")
        elif decision=="hide":
            self.pending_launch_hide=False
            hide_native_dashboard(self.root)
            self.hidden=False
            self.deck_hidden=True

    def open_deck_dialog(self,action):
        """Open only the requested protected control on the Command Deck display."""
        from command_deck_dialogs import deck_work_area,present,position_hidden_owner,prompt
        work=deck_work_area()
        window=None
        confirm=lambda title,message:prompt(self.root,work,title,message)
        warn=lambda title,message:prompt(self.root,work,title,message,confirm=False)
        if action=="eddn_toggle":
            return self.toggle_eddn(confirm=confirm,warn=warn)
        if action=="eddn_extra":
            return self.toggle_eddn_extra(confirm=confirm,warn=warn)
        if action=="eddn_codex":
            return self.toggle_eddn_codex(confirm=confirm,warn=warn)
        if action=="inara_dialog":
            from inara_ui import show
            window=show(self)
        elif action=="station_market":
            from market_export_ui import show
            window=show(self)
        elif action=="station_inventory":
            from station_inventory_ui import show
            window=show(self)
        elif action=="website_dialog":
            self.show_website()
            window=self.website_dialog.window
        elif action=="raven_dialog":
            self.show_raven_connection()
            window=self.raven_dialog.window
        elif action=="report_review":
            self.show_report_review()
            window=self.report_review_dialog.window
        elif action=="statistics":
            from statistics_ui import scope_for,show
            if scope_for(self) is None:
                warn("Historical statistics","Read a complete current commander journal first.")
                return True
            show(self)
            window=self.statistics_dialog.window
        elif action=="diagnostics":
            window=self.show_diagnostics()
        elif action=="journal_dialog":
            position_hidden_owner(self.root,work)
            # The system folder picker needs an owner on the Deck monitor but
            # never needs to reveal the old main window.
            self.root.attributes("-topmost",True)
            try:
                self.choose()
            finally:
                self.root.attributes("-topmost",False)
        elif action=="surface_destinations":
            from surface_destination_ui import show
            window=show(self)
        elif action=="race_courses":
            from race_course_ui import show
            window=show(self)
        elif action=="personal_bookmarks":
            from personal_bookmark_ui import show
            window=show(self)
        elif action=="hud_control":
            # The renderer requests a dialog, not a bridge ownership change.
            if self.hud_bridge is not None or self.restore_pending:
                if not confirm("HUD connection","Disconnect HUD or cancel its pending restore?"):
                    return True
            self.toggle_hud_bridge(confirm=confirm,warn=warn)
        elif action=="exit_scout":
            if confirm("Exit Mongrel Scout","Exit Scout and stop its local services?"):
                self.close()
        else:
            return False
        if window is not None:
            present(window,work)
        return True

    def request_deck_reporting(self,action):
        """Routine controls use saved credentials. First ownership transfer
        still requires the same protected native handoff confirmation."""
        from release_policy import command_deck_available
        from command_deck_dialogs import deck_work_area,prompt
        from website_credentials import CredentialStore,RavenCredentialStore
        from live_reporting import LIVE_RELEASE_ENABLED
        from raven_runtime import RAVEN_WRITE_RELEASE_ENABLED
        from update_ui import cancel_resume
        if (not command_deck_available() or self.closed
                or self.update_controller.phase in ("draining","installing")):
            return False
        if action=="reporting_stop":
            self.request_reporting_stop()
            return True
        if action in ("scout_link_on","scout_link_off"):
            if not self.reporting_owned or self.reporting_action is not None or self.reporting.capture is None:
                return False
            enabled=action=="scout_link_on"
            if not enabled:
                if self.reporting.telemetry is not None:
                    self.reporting.telemetry.stop.set()
                if self.hud_bridge is not None:
                    # Optional ship telemetry can stop without revoking the
                    # already qualified squadron mining/reporting writer.
                    self.hud_bridge.invalidate_route_authority(include_mining=False)
            self.reporting_action=("telemetry",self.executor.submit(self.reporting.set_ship_telemetry,enabled))
            return True
        if action in ("reporting_start","reporting_start_share"):
            if (not LIVE_RELEASE_ENABLED or self.reporting_owned or self.reporting_action is not None
                    or self.reader is None or self.surveyor_action is not None):
                return False
            token,status=CredentialStore(self.preferences_root).load()
            if status!="loaded" or not token:
                self.reporting_message="Save your website token first."
                return False
            if not prompt(self.root,deck_work_area(),"Transfer reporting to Mongrel Scout",
                    "Close EDMC Scout, finish its outgoing reports, revoke its old Scout credential and use a separate standalone credential. "
                    "Scout captures new observations and resumes only definitely unsent reports. Uncertain submissions require review. "
                    "Healthy reporting and your Scout Link choice will be remembered after a normal Scout exit. Confirm the handoff?"):
                return False
            if CredentialStore(self.preferences_root).load()!=(token,"loaded"):
                return False
            share=action=="reporting_start_share"
            return self.request_reporting_start(token,confirmed=True,resume_pending=True,share_telemetry=share)
        if action=="raven_stop":
            cancelled=cancel_resume(self,"raven")
            if self.hud_bridge is not None:
                self.hud_bridge.stop_raven_reporting()
            self.raven_restore_status=None if cancelled else "storage_failed"
            return cancelled
        if action!="raven_start" or not RAVEN_WRITE_RELEASE_ENABLED or self.hud_bridge is None:
            return False
        with self.hud_bridge.lock:
            if self.hud_bridge.raven is None or self.hud_bridge.raven.writer is not None:
                return False
        key,status=RavenCredentialStore(self.preferences_root).load()
        if status!="loaded" or not key:
            return False
        if not prompt(self.root,deck_work_area(),"Transfer Raven delivery reporting",
                "Confirm EDMC Raven reporting is stopped and drained, this key belongs to the observed commander, "
                "and previous uncertain deliveries have been reviewed. Only new observations will be sent. "
                "Healthy, drained reporting will be remembered on a normal Scout exit."):
            return False
        if RavenCredentialStore(self.preferences_root).load()!=(key,"loaded") or not cancel_resume(self,"raven"):
            return False
        try:
            self.hud_bridge.activate_raven_reporting(key,confirmed=True)
        except (ValueError,PermissionError):
            self.raven_restore_status="review"
            return False
        self.raven_restore_status=None
        return True

    def deck_identity_scope(self):
        from website_identity import journal_identity
        at=self.last_poll_at
        if at is None or not 0<=(datetime.now(timezone.utc)-at).total_seconds()<=5:
            return None
        commander=journal_identity(self.last_snapshot)
        return (self.generation,commander) if commander else None

    def check_deck_website(self):
        from release_policy import command_deck_available
        if not command_deck_available() or self.closed or getattr(self,"command_deck_preview",None) is None:
            return False
        service=getattr(self,"deck_credential_check",None)
        if service is None:
            from command_deck_credentials import SavedCredentialCheck
            service=self.deck_credential_check=SavedCredentialCheck(self.preferences_root)
        return service.start(self.deck_identity_scope())

    def adopt_deck_website_verification(self,token,scope,checked_at):
        if getattr(self,"command_deck_preview",None) is None or self.closed or scope!=self.deck_identity_scope():
            return False
        from command_deck_credentials import SavedCredentialCheck
        self.close_deck_identity()
        service=self.deck_credential_check=SavedCredentialCheck(self.preferences_root)
        return service.adopt_verified(scope,token,checked_at)

    def refresh_deck_squadron(self):
        from release_policy import command_deck_available
        service=getattr(self,"deck_credential_check",None)
        if not command_deck_available() or self.closed or service is None or getattr(self,"command_deck_preview",None) is None:
            return False
        scope=self.deck_identity_scope()
        from navigation_observation import project_navigation
        navigation=project_navigation(self.last_snapshot.get("navigationObservation")) if scope and isinstance(self.last_snapshot,dict) else {}
        context=(navigation.get("system") or {}).get("name")
        return service.refresh_feed(scope,**({"context_system":context} if context else {}))

    def close_deck_identity(self):
        service=getattr(self,"deck_credential_check",None)
        if service is not None:
            service.close()
            self.deck_credential_check=None

    def deck_connections_view(self):
        from hud_application import observed_launch_status,launch_channel
        hud_application=observed_launch_status(self)
        eddn=getattr(self,"eddn",None)
        public={"eddn":eddn.view()} if eddn is not None else {}
        if hasattr(self,"inara"):
            public["inara"]=self.inara.view()
        service=getattr(self,"deck_credential_check",None)
        if service is not None:
            scope=self.deck_identity_scope()
            bridge=getattr(self,"hud_bridge",None)
            gap=None
            if scope is None and bridge is not None:
                with bridge.lock:gap=bridge.catchup_scope_locked()
            # An incomplete same-owner append does not revoke the saved-token
            # verification or discard the read cache. Never present it as
            # current authority: explicit checks/refresh still require scope.
            if gap is not None and service.can_pause((self.generation,gap[1])):
                view=service.paused_view()
            else:
                service.poll(scope)
                view=service.view()
            return {**public,**view,"hudConnected":self.hud_bridge is not None,"hudRestoring":bool(self.restore_pending),"hudApplication":hud_application,"hudApplicationChannel":launch_channel()}
        # File presence only: do not decrypt credentials for dashboard rendering.
        from website_credentials import CredentialStore,RavenCredentialStore
        return {**public,"hudConnected":self.hud_bridge is not None,"hudRestoring":bool(self.restore_pending),"hudApplication":hud_application,"hudApplicationChannel":launch_channel(),
                "websiteSaved":CredentialStore(self.preferences_root).path.is_file(),
                "ravenSaved":RavenCredentialStore(self.preferences_root).path.is_file()}

    def desktop_hud_client(self):
        from hud_application import available,advanced_launcher
        from release_policy import REPORTING_CAPABLE
        from hud_desktop import ScoutClient,management_root
        if self.closed or REPORTING_CAPABLE is not True or not available() or advanced_launcher() is None:
            return None
        client=getattr(self,"_desktop_hud_client",None)
        if client is None:
            client=self._desktop_hud_client=ScoutClient(management_root())
        return client

    def desktop_hud_view(self):
        client=self.desktop_hud_client()
        return client.view() if client else {}

    def desktop_hud_request(self,action):
        client=self.desktop_hud_client()
        return client.request(action) if client else False

    def deck_preferences_view(self):
        from lifecycle import load_hud_startup
        from hud_application import startup_available
        startup=self.startup.status()
        return {"launchAdvancedHud":load_hud_startup(self.preferences_root),"hudStartupAvailable":startup_available(),
                **self.deck_preferences,"primaryDeck":self.deck_primary,"closeToTray":bool(self.close_to_tray.get()),
                "launchMinimized":bool(self.launch_minimized.get()),
                "startWithWindows":startup=="enabled","startupAvailable":startup in ("enabled","disabled"),
                "trayAvailable":bool(self.tray.available()),"result":dict(self.deck_preference_result)}

    def apply_deck_preference(self,key,value):
        """Validate desired state, persist before acknowledging, never start reporting."""
        from release_policy import command_deck_available
        from lifecycle import save_deck_preferences,save_deck_primary,save_hud_startup
        if not command_deck_available() or self.closed:
            return False
        ok=False
        message="Preference unavailable"
        try:
            if key in ("closeToTray","launchMinimized") and type(value) is bool:
                if key=="closeToTray" and value and not self.tray.available():
                    raise ValueError("System tray unavailable")
                close=bool(self.close_to_tray.get()) if key!="closeToTray" else value
                minimized=bool(self.launch_minimized.get()) if key!="launchMinimized" else value
                save_background_preferences(self.preferences_root,close,minimized)
                self.close_to_tray.set(close)
                self.launch_minimized.set(minimized)
                ok=True
            elif key=="startWithWindows" and type(value) is bool:
                status=self.startup.set_enabled(value)
                self.start_with_windows.set(status=="enabled")
                self.startup_checkbox.configure(state="normal" if status in ("enabled","disabled") else "disabled")
                self.startup_text.set("Windows startup: "+status)
                ok=status==("enabled" if value else "disabled")
            elif key=="launchAdvancedHud" and type(value) is bool:
                from hud_application import startup_available
                if value and not startup_available():
                    raise ValueError("Advanced HUD installation unavailable")
                save_hud_startup(self.preferences_root,value)
                ok=True
            elif key=="primaryDeck" and type(value) is bool:
                save_deck_primary(self.preferences_root,value)
                self.deck_primary=value
                ok=True
                if value:
                    self.request_deck_focus()
                else:
                    self.show_window()
            elif key in ("theme","animations","compact"):
                candidate={**self.deck_preferences,key:value}
                save_deck_preferences(self.preferences_root,candidate["theme"],candidate["animations"],candidate["compact"])
                self.deck_preferences=candidate
                ok=True
            message="Preference saved" if ok else "Preference not changed"
        except (OSError,ValueError,tk.TclError):
            message="Preference could not be saved"
        self.deck_preference_result={"sequence":self.deck_preference_result["sequence"]+1,
                                     "key":key,"ok":ok,"message":message}
        self.settings_text.set(message)
        return ok

    def deck_journal_scope(self):
        from expedition_journal import scoped_commander
        age=(datetime.now(timezone.utc)-self.last_poll_at).total_seconds() if self.last_poll_at else None
        return scoped_commander(self.last_snapshot,self.generation,age)

    def open_community_link(self,action):
        # Renderer requests are fixed verbs, and the latest detached journal
        # snapshot is rechecked on the native owner thread.
        from community_links import destination
        import webbrowser
        if self.closed:
            return False
        age=(datetime.now(timezone.utc)-self.last_poll_at).total_seconds() if self.last_poll_at else None
        url=destination(action,self.last_snapshot,age)
        if url is None:
            self.settings_text.set("Current system or station is unavailable")
            return False
        try:
            if webbrowser.open_new_tab(url):
                return True
        except (OSError,webbrowser.Error):
            pass
        self.settings_text.set("Could not open the public reference page")
        return False

    def engineering_scope(self):
        snap=self.last_snapshot or {}
        # Inventory projections exist only for qualified live-game evidence.
        if snap.get("hudCompatibilityReady") is not True and not any(isinstance(snap.get(k),dict) for k in ("materialInventory","odysseyInventory")):
            return None
        return self.deck_journal_scope()

    def request_engineering(self,request):
        if self.closed or getattr(self,"command_deck_preview",None) is None:return False
        workspace=getattr(self,"engineering_workspace",None)
        if workspace is None:
            from engineering_planner import EngineeringWorkspace
            workspace=self.engineering_workspace=EngineeringWorkspace(self.preferences_root)
        def copy_next(system):
            try:self.copy_route_system(system)
            except tk.TclError as exc:raise ValueError("clipboard unavailable") from exc
        def read_build_clipboard():
            try:return self.root.clipboard_get()
            except tk.TclError as exc:raise ValueError("Copy one ship build link or JSON export first") from exc
        active_journal=getattr(getattr(self,"reader",None),"path",None)
        source=(self.directory,active_journal) if active_journal is not None else None
        def export_build(identity,token,target):
            reader=self.reader
            if not reader or self.engineering_scope()!=identity:
                raise ValueError("Ship unavailable")
            ship=reader.inventory.ship_engineering
            value=ship.export(identity[1],token,target)
            if reader is not self.reader or ship is not reader.inventory.ship_engineering or not ship.can_export(identity[1],token):
                raise ValueError("Ship changed")
            copy_next(value)
        return workspace.request(request,self.engineering_scope(),self.last_snapshot,copy_next,read_build_clipboard,source,
                                 export_build=export_build)

    def engineering_view(self):
        workspace=getattr(self,"engineering_workspace",None)
        return workspace.view(self.engineering_scope(),self.last_snapshot) if workspace is not None else None

    def logistics_state(self):
        workspace=getattr(self,"logistics_workspace",None)
        if workspace is None:
            from logistics_brief import LogisticsWorkspace
            workspace=self.logistics_workspace=LogisticsWorkspace(
                root=getattr(self,"preferences_root",None),directory=getattr(self,"directory",None))
        workspace.set_directory(getattr(self,"directory",None))
        return workspace

    def request_logistics_brief(self,action):
        # No arbitrary payload crosses the renderer pipe. Clipboard is read
        # only by the native owner on the explicit preview action.
        if self.closed or getattr(self,"command_deck_preview",None) is None:
            return False
        def clipboard():
            try:return self.root.clipboard_get()
            except tk.TclError:raise ValueError("clipboard unavailable") from None
        age=(datetime.now(timezone.utc)-self.last_poll_at).total_seconds() if self.last_poll_at else None
        return self.logistics_state().request(action,self.last_snapshot,self.generation,age,clipboard)

    def logistics_view(self):
        age=(datetime.now(timezone.utc)-self.last_poll_at).total_seconds() if self.last_poll_at else None
        return self.logistics_state().view(self.last_snapshot,self.generation,age)

    def request_expedition_journal(self,action):
        # Display-only cursor requests; never mutate or start an expedition.
        if self.closed or getattr(self,"command_deck_preview",None) is None:
            return False
        browser=getattr(self,"journal_browser",None)
        if browser is None:
            from expedition_journal import JournalBrowser
            browser=self.journal_browser=JournalBrowser(self.preferences_root)
        return browser.request(action,self.deck_journal_scope())

    def _carto_confirmation_context(self):
        from navigation_observation import address
        from inventory import stamp
        scope=self.deck_journal_scope()
        snap=self.last_snapshot or {}
        hud=snap.get("hudObservation") or {}
        station=hud.get("station")
        runtime=snap.get("persistentSurveyor") or {}
        system=(runtime.get("data") or {}).get("system") or {}
        if (scope is None or snap.get("hudCompatibilityReady") is not True or runtime.get("status")!="active"
                or not hud.get("epoch") or not address(system.get("address")) or not system.get("name")
                or not isinstance(station,dict) or not address(station.get("marketId"))
                or stamp(station.get("timestamp")) is None or not station.get("name")):
            return None
        return scope,(hud["epoch"],scope[1],system["name"],system["address"]),{k:station.get(k) for k in ("name","marketId","timestamp")}

    def request_carto_checkpoint(self):
        # The webview only asks to show an owner-controlled native prompt.
        # It cannot choose a commander, checkpoint time, or receipt scope.
        if (self.closed or getattr(self,"command_deck_preview",None) is None or self.surveyor_action is not None
                or self.reporting_action is not None or getattr(self,"carto_prompt_active",False)
                or getattr(self,"carto_attempt",None) is not None):
            return False
        context=self._carto_confirmation_context()
        if context is None:
            return False
        from command_deck_dialogs import deck_work_area,prompt
        scope,identity,dock=context
        self.carto_prompt_active=True
        try:
            accepted=prompt(self.root,deck_work_area(),"Confirm all Cartographics data sold",
                "Commander "+scope[1]+" · "+dock["name"]+"\n\n"
                "Confirm ONLY if Universal Cartographics in Elite now shows no remaining exploration data to sell. "
                "Sell every page first. This starts a new local empty-portfolio checkpoint and resets Scout's estimated unsold exploration balance. "
                "Discovery history, expedition earnings, confirmed payouts and Vista Genomics are retained. "
                "The first checkpoint or a journal coverage break is not used to calibrate. Do not confirm if data remains.")
        finally:
            self.carto_prompt_active=False
        if not accepted:
            self.carto_notice=(scope,"cancelled")
            return False
        if self.closed or self._carto_confirmation_context()!=context or self.surveyor_action is not None or self.reporting_action is not None:
            self.carto_notice=(scope,"unavailable")
            return False
        response=Future()
        self.carto_pending=(scope,(identity,"carto_checkpoint",dock,response))
        self.carto_attempt=(scope,response)
        self.carto_notice=(scope,"pending")
        return True

    def expedition_journal_view(self):
        browser=getattr(self,"journal_browser",None)
        if browser is None:
            return None
        scope=self.deck_journal_scope()
        attempt=getattr(self,"carto_attempt",None)
        if attempt is not None and attempt[1].done():
            owner,response=attempt
            self.carto_attempt=None
            result=response.result() if not response.cancelled() else {"ok":False}
            self.carto_notice=(owner,"confirmed" if result.get("ok") else "unavailable")
            if owner==scope and result.get("ok"):
                browser.request("journal_refresh",scope)
        value=browser.view(scope)
        notice=getattr(self,"carto_notice",None)
        snap=(self.last_snapshot or {}).get("persistentSurveyor") or {}
        data=snap.get("data") or {}
        return {**value,"cartoControls":{
            "canConfirm":self._carto_confirmation_context() is not None and self.surveyor_action is None and self.reporting_action is None
                          and not getattr(self,"carto_prompt_active",False) and getattr(self,"carto_attempt",None) is None,
            "status":notice[1] if notice and notice[0]==scope else "idle",
            "rawForecast":data.get("cartoForecastRaw") if scope is not None and snap.get("status")=="active" else None,
            "forecastModel":data.get("valueModel") if scope is not None else None}}


    def request_mining_history(self,action):
        if self.closed or self.command_deck_preview is None or not self.deck_journal_scope():
            return False
        view=(self.last_snapshot or {}).get("miningHistory") or {}
        page=view.get("page",0)
        if type(page) is not int:return False
        if action=="mining_history_older" and view.get("more") is True:
            self.mining_history_page=page+1
        elif action=="mining_history_newer" and page>0:
            self.mining_history_page=page-1
        elif action=="mining_history_refresh":
            self.mining_history_page=0
        else:return False
        return True

    def refresh_command_shell(self):
        shell=getattr(self,"command_shell",None)
        if shell is None:
            return
        # Both journal completion and the tray heartbeat call this method.
        # Count either as a refresh, so their timers do not repeatedly run
        # the same projections, registry reads and mailbox checks back to back.
        self._dashboard_refresh_at=time.monotonic()
        bridge=getattr(self,"hud_bridge",None)
        state=None
        preview_state={}
        raven_owned=False
        raven_game_restore=None
        if bridge is not None:
            # Only detached display fields; never hand a widget a credential,
            # route authority or the raw event journal.
            with bridge.lock:
                raven_owned=bool(bridge.raven and bridge.raven.writer is not None)
                if bridge.raven is not None:
                    if bridge.raven.game_restart is not None:
                        raven_game_restore="waiting"
                    elif bridge.raven.game_restart_problem is not None:
                        owner=(self.last_snapshot or {}).get("observation") or {}
                        if owner.get("commander") in (None,"",bridge.raven.game_restart_problem[0]):
                            raven_game_restore="review"
                if bridge.state is not None and bridge.published is not None and 0<=bridge.clock()-bridge.published<=5:
                    from operations_view import dashboard_bridge_view
                    state=dashboard_bridge_view(bridge.state,bridge.receipt_confirmed_locked())
                    preview_state={**state,**{k:bridge.state.get(k) for k in ("shipDisplay","ship")}}
                elif bridge.catchup_scope_locked() is not None:
                    state=preview_state={"journalCatchup":True}
                # Bounded process-local counters, not raw journals or telemetry.
                state={**(state or {}),"connectionGaps":dict(bridge.connection_gaps)}
                preview_state={**preview_state,"connectionGaps":dict(bridge.connection_gaps)}
        age=(datetime.now(timezone.utc)-self.last_poll_at).total_seconds() if self.last_poll_at else None
        dialog=getattr(self,"statistics_dialog",None)
        if dialog is not None and not dialog.closed:
            from statistics_ui import scope_for
            if age is None or age>5 or scope_for(self)!=dialog.scope:
                dialog.close()
        snapshot=self.last_snapshot
        if raven_game_restore:
            snapshot={**(snapshot or {}),"ravenGameRestore":raven_game_restore}
        restore_status=getattr(self,"raven_restore_status",None)
        if restore_status is not None:
            snapshot={**(snapshot or {}),"ravenUpdateRestore":restore_status}
        pending=getattr(self,"update_resume",None)
        website_restore=getattr(getattr(self,"website_restore_probe",None),"state","waiting")
        if pending and pending.get("website"):
            snapshot={**(snapshot or {}),"websiteRestorePending":True,"scoutLinkRestorePending":pending.get("telemetry") is True,
                      "websiteRestoreStatus":website_restore}
        elif website_restore=="review":
            snapshot={**(snapshot or {}),"websiteRestoreStatus":"review"}
        if getattr(self,"restore_surveyor_pending",None) is not None:
            snapshot={**(snapshot or {}),"surveyorRestorePending":True}
        if getattr(self,"surveyor_startup_issue",None):
            snapshot={**(snapshot or {}),"surveyorStartupIssue":self.surveyor_startup_issue}
        shell.refresh(snapshot,state,age)
        if hasattr(self,"inara_status"):
            self.inara_status.set(self.inara.view()["status"])
        if hasattr(self,"eddn_status"):
            public=self.eddn.view()
            self.eddn_status.set(public["status"]+(" · Last accepted "+public["lastSuccess"] if public["lastSuccess"] else ""))
            self.eddn_button.configure(text="Disable EDDN sharing" if public["enabled"] else "Enable EDDN sharing",state="normal" if public["available"] else "disabled")
            if hasattr(self,"eddn_extra_button"):
                self.eddn_extra_button.configure(text="Disable extra observations" if public["extra"] else "Enable extra observations",
                    state="normal" if public["enabled"] else "disabled")
                receipts=[]
                if public["enabled"]:
                    for key,title in (("market","Commodity market"),("shipyard","Shipyard"),("outfitting","Outfitting")):
                        status=public[key+"Status"]
                        station=public[key+"Station"]
                        receipts.append(title+(" · "+station if station else "")+" · "+
                            (status+" · Observed "+public[key+"Observed"] if status else "Waiting for game panel"))
                self.eddn_market.set("\n".join(receipts))
            if hasattr(self,"eddn_codex_button"):
                self.eddn_codex_button.configure(text="Disable Codex sharing" if public["codex"] else "Enable Codex sharing",
                    state="normal" if public["enabled"] else "disabled")
                self.eddn_codex.set(("Codex · "+public["codexStatus"]+" · "+public["codexObserved"])
                    if public["codexStatus"] else "Waiting for a new Codex entry" if public["codex"] else
                    "Share new Codex discoveries publicly, including verified surface coordinates when available.")
        deck=getattr(self,"command_deck_preview",None)
        # Consume a genuine Deck close before treating EOF as a renderer crash.
        if deck is not None and getattr(deck,"close_requested",None) is not None and deck.close_requested.is_set():
            primary=self.deck_hidden and self.deck_primary and not self.deck_legacy_override
            self.command_deck_preview=None
            workspace=getattr(self,"engineering_workspace",None)
            if workspace is not None:workspace.invalidate()
            self.engineering_workspace=None
            self.deck_hidden=False
            self.deck_focus_deadline=None
            deck.close()
            self.close_deck_identity()
            if primary:
                self.root.after(0,self.window_close)
            return
        self.advance_deck_focus()
        if deck is not None and (deck.process.poll() is not None or deck.channel_closed.is_set() or deck.stop.is_set()):
            deck.close()
            self.command_deck_preview=None
            workspace=getattr(self,"engineering_workspace",None)
            if workspace is not None:workspace.invalidate()
            self.engineering_workspace=None
            self.close_deck_identity()
            self.settings_text.set("Command Deck preview closed or unavailable")
            deck=None
        if deck is not None:
            from command_deck_model import frame
            from live_reporting import LIVE_RELEASE_ENABLED
            # Same detached bridge publication as the native summary; avoid mixing revisions.
            action=getattr(self,"reporting_action",None)
            capture=self.reporting.capture
            try:
                deck.publish(frame(snapshot,preview_state,age=age,bridge_open=bridge is not None,
                    reporting_capable=LIVE_RELEASE_ENABLED,reporting_action=action[0] if action else None,
                    restore_pending=getattr(self,"restore_pending",False),preferences=self.deck_preferences_view(),connections=self.deck_connections_view(),
                    updates=self.update_controller.view(),hud_desktop=self.desktop_hud_view(),
                    expedition_journal=self.expedition_journal_view(),engineering=self.engineering_view(),logistics=self.logistics_view(),controls={
                        "surveyorActive":bool(self.surveyor_active),
                        "surveyorBusy":self.surveyor_action is not None,
                        "surveyorAvailable":self.reader is not None and self.reporting_action is None,
                        "surveyorRestoring":self.restore_surveyor_pending is not None,
                        "surveyorImportRequired":getattr(self,"surveyor_startup_issue",None)=="import_required",
                        "websiteOwned":bool(self.reporting_owned),
                        "websiteBusy":self.reporting_action is not None,
                        "websiteCapable":LIVE_RELEASE_ENABLED,
                        "websiteRestoring":bool(self.update_resume and self.update_resume.get("website")),
                        "scoutLinkEnabled":self.reporting.telemetry is not None,
                        "scoutLinkAvailable":bool(capture and capture.transport.admin),
                        "ravenOwned":raven_owned,
                        "ravenCapable":LIVE_RELEASE_ENABLED and bridge is not None}))
            except (ValueError,OSError):
                pass

    def copy_route_system(self,system):
        self.root.clipboard_clear()
        self.root.clipboard_append(system)
        self.root.update_idletasks()

    def choose(self):
        chosen = filedialog.askdirectory(parent=self.root, initialdir=str(self.directory))
        if chosen:
            self.change_directory(Path(chosen))

    def change_directory(self, directory, *, use_default=False):
        if (getattr(self,"reporting_owned",False) or getattr(self,"reporting_action",None) is not None
                or getattr(self,"surveyor_active",False) or getattr(self,"surveyor_action",None) is not None):
            self.settings_text.set("Stop reporting and persistent Surveyor before changing the journal folder.")
            return
        from update_ui import cancel_resume
        cancel_resume(self,"website")
        cancel_resume(self,"raven")
        if self.dev_bridge is not None:
            self.dev_bridge.commands.disable()
        if hasattr(self,"inara"):
            self.inara.change_directory()
        self.directory = Path(directory).absolute()
        if getattr(self,"hud_bridge",None) is not None and getattr(self,"intelligence_enabled",None) is not None:
            self.hud_bridge.configure_intelligence(self.directory,bool(self.intelligence_enabled.get()),APP_VERSION)
        self.restore_pending=False
        # Keep fresh-install auto-start when choosing the initial journal
        # directory; a remembered ledger must never silently change scope.
        if getattr(self,"restore_surveyor_pending",None):
            self.restore_surveyor_pending=None
            self.remember_surveyor(False)
        self.surveyor_startup_issue=None
        if getattr(self,"hud_button",None) is not None and self.hud_bridge is None:
            self.hud_button.configure(text="Connect HUD")
        if getattr(self,"integration_restore",{}).get("surveyor") is not None:
            self.remember_integrations(bool(self.integration_restore["hud"]))
        try:
            save_preferences(self.preferences_root, None if use_default else self.directory)
            self.settings_text.set("Local preference saved")
        except (OSError, ValueError):
            self.settings_text.set("Using folder for this run only — preference not saved")
        self.generation += 1
        self.map_request_pending=None
        self.reader = None
        self.path_text.set(str(self.directory))
        self.render(None)

    @staticmethod
    def read(reader, directory, shadow_surveyor=None, reporting=None, mission_restore=None, surveyor_command=None, intelligence=None, community=None, mining_history_root=None, mining_page=0, map_request=None, eddn=None, inara=None):
        if reporting is not None:
            reporting.before_poll(reader)
        try:
            if reader is None:
                if shadow_surveyor is not None:
                    shadow_surveyor.reset()
                reader = JournalReader(directory, shadow_surveyor=shadow_surveyor, **({"mining_history_root":mining_history_root} if mining_history_root is not None else {}))
            if mission_restore is not None and reporting is not None and reporting.capture is not None:
                capture=reporting.capture
                if capture.active:
                    if (reporting.reader is reader and reader.hud.epoch==mission_restore.get("epoch")
                            and reader.observation.commander==mission_restore.get("commander")
                            and capture.transport.owner_key==mission_restore.get("ownerKey")):
                        reader.cargo_missions.restore(mission_restore.get("missions",[]))
            if eddn is not None:
                reader.eddn_reporter=eddn
            if inara is not None:
                reader.inara_collector.attach(*inara)
            reader.local_intelligence=intelligence
            snapshot = reader.poll(mining_page if mining_history_root is not None else 0,settle_live_append=True)
            if surveyor_command is not None:
                context,action,value,response=surveyor_command
                if response.set_running_or_notify_cancel():
                    try:
                        nav=reader.navigation.system or {}
                        current=(reader.hud.epoch,reader.observation.commander,nav.get("name"),nav.get("address"))
                        if current!=context or reader.persistent_surveyor is None:
                            raise PermissionError("Surveyor context changed")
                        runtime=reader.persistent_surveyor
                        if action in ("intel_on","intel_off","intel_refresh"):
                            if community is None or runtime.community_context(reader,snapshot)!=current:
                                raise PermissionError("Community context unavailable")
                            enabled=community.command(action,current)
                            response.set_result({"ok":True,"communityEnabled":enabled,"queued":enabled})
                        else:
                            view=(runtime.confirm_carto_empty(reader,snapshot,value) if action=="carto_checkpoint"
                                  else runtime.control(reader,snapshot,action,value))
                            snapshot["persistentSurveyor"]=view
                            response.set_result({"ok":True,"exploration":view["data"]})
                    except (ValueError,PermissionError):
                        response.set_result({"ok":False,"error":"surveyor_action_unavailable"})
                    except Exception:
                        response.set_result({"ok":False,"error":"surveyor_outcome_unknown"})
            if community is not None:
                runtime=reader.persistent_surveyor
                try:
                    if runtime is not None:
                        scope=runtime.community_context(reader,snapshot)
                        snapshot["persistentSurveyor"]=runtime.community_tick(reader,snapshot,community)
                        snapshot["explorationCommunityEnabled"]=community.enabled(scope)
                    else:
                        community.tick(None,None)
                except Exception:
                    # Catalogue/cache failures must not stop journal reading or reporting.
                    snapshot["explorationCommunityEnabled"]=False
            # Separate qualification from historical diagnostic and upload flags.
            snapshot["hudCompatibilityReady"]=reader.reporting_evidence(snapshot,require_recent=False)
            if snapshot["hudCompatibilityReady"] and reader.activity is not None:
                snapshot["hudObservedStation"]=dict(reader.activity.station) if reader.activity.station else None
            travel=getattr(reader,"travel_history",None)
            if travel is not None:
                try:
                    if snapshot["hudCompatibilityReady"] and isinstance(snapshot.get("navigationMap"),dict):
                        nav=reader.navigation.system or {}
                        raw=snapshot["navigationMap"]
                        raw["browser"]=travel.browser.view(reader.observation.commander,nav,raw.get("history"),map_request)
                    else:
                        travel.browser.invalidate()
                except Exception:
                    # Optional catalogue access cannot interrupt live telemetry.
                    pass
            if intelligence is not None and snapshot["hudCompatibilityReady"] and isinstance(snapshot.get("navigationMap"),dict):
                try:
                    from map_intelligence import candidates
                    nav=reader.navigation.system or {}
                    snapshot["navigationMap"]["cachedIntelligence"]=intelligence.map_observations(candidates(snapshot["navigationMap"],nav))
                except Exception:
                    # Optional cache work never interferes with journal capture.
                    pass
            if reporting is not None:
                reporting.after_poll(reader,{k:v for k,v in snapshot.items() if k not in ("miningHistory","flightBriefing","navigationMap","materialInventory","odysseyInventory","engineerProgress","engineeringTrip","shipEngineering","personalEquipment","activeFootLoadout")})
                if reporting.capture is not None:
                    snapshot["reportingRuntime"]=reporting.summary()
                else:
                    # Keep disk inspection off the UI thread, with bounded cadence.
                    now=time.monotonic()
                    cached=getattr(reporting,"_dashboard_outbox",None)
                    if not isinstance(cached,tuple) or len(cached)!=2 or now-cached[0]>=10:
                        cached=(now,reporting.summary())
                        reporting._dashboard_outbox=cached
                    snapshot["dashboardOutbox"]=cached[1]
            return reader,snapshot
        except BaseException:
            if reporting is not None:
                reporting.close()
            raise

    def close_surveyor(self):
        # Called only after the journal executor has joined.
        if self.shadow_surveyor is not None:
            self.shadow_surveyor.close()
            self.shadow_surveyor = None

    def tick(self):
        if self.closed:
            return
        if self.future is not None and self.future.done():
            generation, future = self.future_generation, self.future
            self.future = None
            if generation == self.generation:
                try:
                    self.reader, result = future.result()
                except Exception:
                    self.reader = None
                    result = {"status": "failed"}
                self.render(result)
                if getattr(self,"reporting",None) is not None:
                    runtime=result.get("reportingRuntime")
                    was_owned=self.reporting_owned
                    self.reporting_owned=runtime is not None
                    if runtime is not None:
                        self.reporting_message=("Reporting waiting for journal clock to catch up…"
                            if result.get("journalClock")=="waiting" and runtime.get("reportingEnabled")
                            else self.format_reporting(runtime))
                    elif was_owned:
                        self.reporting_message="Reporting stopped unexpectedly. Review outstanding reports."
                if getattr(self,"dev_bridge",None) is not None:
                    self.dev_bridge.commands.process(self)
        bookmark_sync=getattr(self,"bookmark_sync",None)
        if bookmark_sync is not None:bookmark_sync.tick()
        survey_action=getattr(self,"surveyor_action",None)
        if survey_action is not None:
            if not survey_action.done():
                self.root.after(POLL_MS,self.tick)
                return
            self.surveyor_action=None
            try:
                reader,result=survey_action.result()
                if reader is self.reader:
                    self.render(result)
                    view=result.get("persistentSurveyor") or {}
                    self.settings_text.set("Persistent Surveyor: "+str(view.get("status","unavailable")))
                    if getattr(self,"surveyor_remember",False):
                        self.surveyor_remember=False
                        if self.surveyor_active:
                            self.surveyor_startup_issue=None
                            self.remember_surveyor(True,self.integration_scope())
                            if self.hud_bridge is not None:
                                self.remember_integrations(True,self.integration_scope())
            except Exception:
                self.surveyor_remember=False
                self.surveyor_startup_issue="handoff_unavailable"
                self.settings_text.set("Surveyor handoff unavailable. Verify current journal and original ledger.")
            if getattr(self,"persistent_surveyor_button",None) is not None:
                self.persistent_surveyor_button.configure(state="normal")
        action=getattr(self,"reporting_action",None)
        if action is not None:
            kind,future=action
            if future.done():
                self.reporting_action=None
                try:
                    result=future.result()
                    if kind in ("start","telemetry"):
                        self.reporting_owned=True
                        self.reporting_message=self.format_reporting(result)
                        self.website_share_telemetry_requested=(result.get("shipTelemetry") or {}).get("enabled") is True
                        probe=getattr(self,"website_restore_probe",None)
                        if kind=="start" and probe is not None and probe.state=="handoff":probe.cancel()
                    else:
                        from live_reporting import ReportingWorker
                        self.reporting=ReportingWorker(self.preferences_root)
                        self.reporting_owned=False
                        self.reporting_message=("Reporting stopped for update. Outstanding reports retained." if kind=="update_stop"
                                                else "Reporting stopped. Check outstanding reports before returning to EDMC.")
                except Exception:
                    probe=getattr(self,"website_restore_probe",None)
                    if kind=="start" and probe is not None and probe.state=="handoff":probe.state="review"
                    self.reporting_message="Reporting action could not be completed. Check journal, identity and outstanding reports."
            else:
                self.root.after(POLL_MS,self.tick)
                return
        if getattr(self,"restore_pending",False) or getattr(self,"restore_surveyor_pending",None) is not None:
            self.restore_integrations()
        if getattr(self,"update_resume",None) is not None and getattr(getattr(self,"update_controller",None),"phase",None) not in ("draining","installing"):
            from update_ui import restore_reporting
            if restore_reporting(self,self.update_resume,persist=True):
                self.update_resume=None
        if getattr(self,"surveyor_action",None) is not None:
            self.root.after(POLL_MS,self.tick)
            return
        if self.future is None:
            self.future_generation = self.generation
            shadow = getattr(self, "shadow_surveyor", None)
            reporting = getattr(self,"reporting",None)
            bridge=getattr(self,"hud_bridge",None)
            restore=bridge.mission_restore() if bridge is not None else None
            pending=getattr(self,"carto_pending",None)
            command=None
            if pending is not None:
                self.carto_pending=None
                scope,request=pending
                # Same commander, directory generation and exact dock still
                # required by both native owner and serialized reader worker.
                if scope==self.deck_journal_scope():
                    command=request
                elif not request[3].done():
                    request[3].set_result({"ok":False,"error":"surveyor_context_changed"})
            if command is None:
                command=bridge.take_surveyor_command() if bridge is not None else None
            intelligence=getattr(bridge,"intelligence",None)
            community=getattr(bridge,"community",None)
            if hasattr(self,"mining_history_page"):
                map_request=getattr(self,"map_request_pending",None)
                self.map_request_pending=None
                self.future=self.executor.submit(self.read,self.reader,self.directory,shadow,reporting,restore,command,intelligence,community,
                                                 self.preferences_root,self.mining_history_page,map_request,
                                                 **({"eddn":self.eddn} if hasattr(self,"eddn") else {}),
                                                 **({"inara":(self.inara,self.inara.epoch)} if hasattr(self,"inara") else {}))
            elif intelligence is not None or community is not None:
                self.future=self.executor.submit(self.read,self.reader,self.directory,shadow,reporting,restore,command,intelligence,community)
            elif command is not None:
                self.future=self.executor.submit(self.read,self.reader,self.directory,shadow,reporting,restore,command)
            elif reporting is not None:
                if restore is not None:
                    self.future = self.executor.submit(self.read, self.reader, self.directory, shadow, reporting, restore)
                else:
                    self.future = self.executor.submit(self.read, self.reader, self.directory, shadow, reporting)
            elif shadow is not None:
                self.future = self.executor.submit(self.read, self.reader, self.directory, shadow)
            else:
                self.future = self.executor.submit(self.read, self.reader, self.directory)
        self.root.after(POLL_MS, self.tick)

    @staticmethod
    def format_reporting(runtime):
        market=runtime.get("marketMessage")
        suffix="\n"+market if isinstance(market,str) and market else ""
        if not runtime.get("reportingEnabled"):
            if runtime.get("marketReportingEnabled"):
                return "Activity reporting paused for review; direct market reporting active."+suffix
            reason=runtime.get("status","review required")
            friendly={"journal_clock_ahead":"Journal is ahead of the Windows clock. Sync Windows time, then review and restart reporting.",
                "journal_cursor_changed":"Journal file or read cursor changed; review required.",
                "journal_commander_changed":"Journal commander changed; review required.",
                "journal_timestamp_invalid":"Journal timestamp invalid; review required."}
            return "Reporting paused: "+friendly.get(reason,str(reason))+suffix
        receipts=runtime.get("receipts")
        deferred=receipts.get("deferred") if isinstance(receipts,dict) else None
        if type(deferred) is int and deferred>0:
            return "Reporting active · queued delivery will retry automatically."+suffix
        return "Reporting active · "+str(runtime.get("status","capturing"))+suffix

    @staticmethod
    def _start_reporting(reporting,reader,pending,token,resume_pending,share_telemetry=False,*,verified_transport=None):
        try:
            if pending is not None and pending.result()[0] is not reader:
                raise ValueError("Reader changed")
            verified={"verified_transport":verified_transport} if verified_transport is not None else {}
            return reporting.start(reader,token,handoff_confirmed=True,resume_pending=resume_pending,
                                   share_telemetry=share_telemetry,**verified)
        except BaseException:
            if verified_transport is not None:verified_transport.close()
            raise

    def request_reporting_start(self,token,*,confirmed=False,resume_pending=False,share_telemetry=False,verified_transport=None):
        from live_reporting import LIVE_RELEASE_ENABLED
        from website_identity import valid_token
        if (not LIVE_RELEASE_ENABLED or confirmed is not True or not valid_token(token)
                or self.closed or self.reader is None or self.reporting_owned or self.reporting_action is not None
                or getattr(getattr(self,"update_controller",None),"phase",None) in ("draining","installing")
                or getattr(self,"surveyor_action",None) is not None):
            return False
        from update_ui import cancel_resume
        if not cancel_resume(self,"website"):
            self.reporting_message="Could not clear the saved update restore receipt; check local storage."
            return False
        args=(self.reporting,self.reader,self.future,token,resume_pending is True)
        if share_telemetry is True:
            args+=(True,)
        verified={"verified_transport":verified_transport} if verified_transport is not None else {}
        self.reporting_action=("start",self.executor.submit(self._start_reporting,*args,**verified))
        if verified_transport is not None:
            probe=getattr(self,"website_restore_probe",None)
            if probe is not None:probe.state="handoff"
        self.reporting_message="Restoring verified reporting…" if verified_transport is not None else "Verifying reporting handoff…"
        return True

    def request_reporting_stop(self):
        from update_ui import cancel_resume
        was_pending=bool(getattr(self,"update_resume",None) and self.update_resume.get("website"))
        cancelled=cancel_resume(self,"website")
        if not cancelled:
            self.reporting_message="Could not clear the saved update restore receipt; check local storage."
        if self.closed or self.reporting_action is not None or not self.reporting_owned:
            if was_pending and cancelled:
                self.reporting_message="Remembered reporting restore cancelled."
                return True
            return False
        self.reporting.request_stop()
        bridge=getattr(self,"hud_bridge",None)
        if bridge is not None:
            bridge.invalidate_route_authority()
        self.reporting_action=("stop",self.executor.submit(self._finish_reporting_stop,self.reporting,bridge))
        self.reporting_message="Stopping reporting…"
        return True

    def request_update_reporting_stop(self,scope):
        """Run final eligibility/close on the existing journal executor.

        No resume receipt is written until this Future has settled and the
        previous writer has closed. Do not claim an old restore permission.
        """
        if self.closed or self.reporting_action is not None or (
                not self.reporting_owned and self.reporting.capture is None):
            return None
        self.reporting.begin_update_stop()
        bridge=getattr(self,"hud_bridge",None)
        if bridge is not None:
            bridge.invalidate_route_authority()
        future=self.executor.submit(self._finish_reporting_update,self.reporting,bridge,self.preferences_root,scope)
        self.reporting_action=("update_stop",future)
        self.reporting_message="Saving reporting state for update…"
        return future

    @staticmethod
    def _finish_reporting_update(reporting,bridge,root,scope):
        # Same lock boundary as a deliberate reporting stop, then inspect
        # final worker state and close without replaying or resolving rows.
        if bridge is not None and bridge.route_controls is not None:
            with bridge.route_controls.lock:pass
        if bridge is not None:
            with bridge.mining_lock:pass
        from update_ui import close_reporting_for_restart
        return close_reporting_for_restart(reporting,root,scope)

    @staticmethod
    def _finish_reporting_stop(reporting,bridge):
        if bridge is not None and bridge.route_controls is not None:
            # Wait for the bounded in-flight route request before releasing
            # reporting ownership. No new mutation can pass the authority guard.
            with bridge.route_controls.lock:
                pass
        if bridge is not None:
            with bridge.mining_lock:
                pass
        reporting.close()

    def save_background(self):
        try:
            save_background_preferences(self.preferences_root, bool(self.close_to_tray.get()),
                                        bool(self.launch_minimized.get()))
            self.settings_text.set("Background preferences saved")
        except (OSError, ValueError):
            self.settings_text.set("Background preferences apply for this run only — not saved")

    def toggle_startup(self):
        status = self.startup.set_enabled(bool(self.start_with_windows.get()))
        self.start_with_windows.set(status == "enabled")
        self.startup_checkbox.configure(state="normal" if status in {"enabled", "disabled"} else "disabled")
        self.startup_text.set("Windows startup: " + status)

    @staticmethod
    def _change_surveyor(reader,pending,root,enable,restore_scope=None,allow_new=False,allow_migration=False):
        from persistent_surveyor import PersistentSurveyor
        if pending is not None and pending.result()[0] is not reader:
            raise ValueError("Reader changed")
        snapshot=reader.poll()
        if enable:
            if restore_scope is not None:
                from surveyor_migration import destination
                if ((destination(root).exists() if allow_new else not destination(root).is_file()) or str(reader.directory.resolve())!=restore_scope["directory"]
                        or reader.observation.commander!=restore_scope["commander"]):
                    raise PermissionError("Remembered Surveyor context changed")
            runtime=PersistentSurveyor(root)
            view=runtime.arm(reader,snapshot,confirmed=True,allow_migration=restore_scope is None and allow_migration,
                             allow_new=restore_scope is None or allow_new)
            reader.persistent_surveyor=runtime
        else:
            if reader.persistent_surveyor is None:
                raise ValueError("Surveyor unavailable")
            reader.persistent_surveyor.pause()
            view=reader.persistent_surveyor.view()
        snapshot["persistentSurveyor"]=view
        snapshot["hudCompatibilityReady"]=reader.reporting_evidence(snapshot,require_recent=False)
        if snapshot["hudCompatibilityReady"] and reader.activity is not None:
            snapshot["hudObservedStation"]=dict(reader.activity.station) if reader.activity.station else None
        return reader,snapshot

    def request_deck_surveyor(self,enable):
        """Explicit desired state; retain existing native handoff and journal checks."""
        from release_policy import command_deck_available
        if not command_deck_available() or self.closed or type(enable) is not bool or self.surveyor_action is not None or self.reporting_action is not None:
            return False
        if not enable and self.restore_surveyor_pending is not None:
            self.restore_surveyor_pending=None
            self.surveyor_startup_issue=None
            self.remember_surveyor(False)
            self.remember_integrations(bool(self.integration_restore["hud"]))
            return True
        if self.reader is None:
            return False
        if bool(self.surveyor_active)==enable:
            return True
        from command_deck_dialogs import deck_work_area,prompt
        confirm=lambda title,message:prompt(self.root,deck_work_area(),title,message)
        if not enable and not confirm("Pause persistent Surveyor",
                "Pause local Surveyor observations? The saved ledger is retained."):
            return False
        self.toggle_persistent_surveyor(confirm=confirm)
        return self.surveyor_action is not None

    def toggle_persistent_surveyor(self,*,confirm=None):
        if not self.closed and getattr(self,"restore_surveyor_pending",None) is not None and self.surveyor_action is None:
            self.restore_surveyor_pending=None
            self.surveyor_startup_issue=None
            self.remember_surveyor(False)
            self.remember_integrations(bool(self.integration_restore["hud"]))
            self.persistent_surveyor_button.configure(text="Enable persistent Surveyor")
            return
        if (self.closed or self.reader is None or self.surveyor_action is not None
                or self.reporting_action is not None):
            return
        enable=not self.surveyor_active
        if confirm is None:
            confirm=lambda title,message:messagebox.askyesno(title,message,parent=self.root)
        from surveyor_migration import destination,legacy_path
        import_required=enable and not destination(self.preferences_root).exists() and legacy_path(self.preferences_root).is_file()
        if import_required and not confirm("Import existing Surveyor ledger",
                "Close EDMC Scout first. Copy its Surveyor ledger into standalone Scout? The original ledger is retained. "
                "Only new live observations will be recorded; missing periods will not be imported automatically."):
            return
        self.restore_surveyor_pending=None
        self.surveyor_startup_issue=None
        self.surveyor_remember=enable
        if not enable:
            self.remember_surveyor(False)
            if getattr(self,"integration_restore",{}).get("surveyor") is not None:
                self.remember_integrations(bool(self.integration_restore["hud"]))
        self.persistent_surveyor_button.configure(state="disabled")
        self.surveyor_action=self.executor.submit(self._change_surveyor,self.reader,self.future,self.preferences_root,enable,
                                                  None,False,import_required)

    def show_expedition(self):
        if self.expedition is None:
            return
        window = tk.Toplevel(self.root)
        window.title("Development expedition estimates")
        window.geometry("620x620")
        window.configure(bg=BG)
        tk.Label(window,text="LOCAL DEVELOPMENT ONLY",bg=BG,fg=ACCENT).pack(anchor="w",padx=12,pady=10)
        tk.Label(window,text="Bounded journal replay estimates only. Not confirmed earnings or full expedition history. EDMC is unchanged.",
                 bg=BG,fg=TEXT,wraplength=480,justify="left").pack(anchor="w",padx=12)
        status = tk.StringVar()
        tk.Label(window,textvariable=status,bg=BG,fg=TEXT,wraplength=480,justify="left").pack(anchor="w",padx=12,pady=12)
        def refresh():
            view = self.expedition.view(self.last_snapshot,self.directory)
            credits = self.expedition_credits.ingest(self.last_snapshot,self.directory)
            status.set("\n".join([view["status"],"Started: "+str(view["startedAt"] or "—"),
                                  "Ended: "+str(view["endedAt"] or "—"),
                                  "Candidate estimates: "+str(credits["estimate"] if credits["estimate"] is not None else "Unknown"),
                                  "Excluded: "+str(credits["excludedEstimate"] if credits["excludedEstimate"] is not None else "Unknown"),
                                  "Biological base estimate: "+str(credits["bioBaseEstimate"]),
                                  "Possible biological bonus: "+str(credits["bioPossibleBonus"]),
                                  "Completed species: "+str(credits["bioCompleted"]),
                                  "Accounting status: "+credits["status"]]))
        def change(action):
            self.dev_bridge.commands.invalidate()
            try:
                action(self.last_snapshot,self.directory)
            except (ValueError,OSError) as exc:
                messagebox.showwarning("Development expedition",str(exc),parent=window)
            refresh()
        ttk.Button(window,text="Start development expedition",command=lambda:change(self.expedition.start)).pack(anchor="w",padx=12)
        ttk.Button(window,text="End development expedition",command=lambda:change(self.expedition.end)).pack(anchor="w",padx=12)
        ttk.Button(window,text="Exclude existing system estimates",command=lambda:change(self.expedition_credits.exclude)).pack(anchor="w",padx=12)
        ttk.Button(window,text="Undo system exclusion",command=lambda:change(lambda snap,folder:self.expedition_credits.exclude(snap,folder,undo=True))).pack(anchor="w",padx=12)
        def previous():
            marker, marker_status=self.expedition.load()
            options=self.expedition_credits.prior_options(self.last_snapshot,self.directory)
            if marker_status!="loaded" or not options:
                messagebox.showinfo("Previous scans","No eligible observed prior scan candidates.",parent=window)
                return
            picker=tk.Toplevel(window)
            picker.title("Include previous scan estimates")
            tk.Label(picker,text="Select up to 30 recent scan estimates; unsold status is not guaranteed.").pack(padx=8,pady=8)
            listing=tk.Listbox(picker,selectmode="extended",width=75,height=12)
            listing.pack(padx=8,pady=8)
            for row in options:
                listing.insert("end",f'{row["name"] or row["bodyId"]} · {row["amount"]:,} Cr')
            def apply():
                self.dev_bridge.commands.invalidate()
                try:
                    self.expedition_credits.include_previous(self.last_snapshot,self.directory,
                        [options[i]["bodyId"] for i in listing.curselection()],
                        expected_marker=marker["id"],expected_rows={x["bodyId"]:x for x in options})
                except (ValueError,OSError) as exc:
                    messagebox.showwarning("Previous scans",str(exc),parent=picker)
                    return
                picker.destroy()
                refresh()
            ttk.Button(picker,text="Include selected scans",command=apply).pack(pady=8)
        def history():
            rows=self.expedition_credits.history(self.last_snapshot,self.directory)
            dialog=tk.Toplevel(window)
            dialog.title("Completed development expeditions")
            output=tk.Text(dialog,width=82,height=20)
            output.pack(padx=8,pady=8)
            for row in rows:
                view=row["credits"]
                output.insert("end",f'{row["startedAt"]} → {row["endedAt"]}\nCartographic candidates: {view["estimate"]} Cr; biological base: {view["bioBaseEstimate"]} Cr\n\n')
            if not rows:
                output.insert("end","No completed matching expedition records.")
            output.configure(state="disabled")
        ttk.Button(window,text="Include previous scans",command=previous).pack(anchor="w",padx=12)
        ttk.Button(window,text="Completed expedition history",command=history).pack(anchor="w",padx=12)
        ttk.Button(window,text="Refresh",command=refresh).pack(anchor="w",padx=12)
        refresh()

    def show_activity(self):
        window=tk.Toplevel(self.root)
        window.title("Local activity reporting preview — no submissions")
        window.geometry("800x570")
        window.configure(bg=BG)
        tk.Label(window,text="HISTORICAL DRY RUN · NOT UPLOAD ELIGIBLE",bg=BG,fg=ACCENT).pack(padx=12,pady=8)
        output=tk.Text(window,bg=PANEL,fg=TEXT,wrap="word",state="disabled")
        output.pack(fill="both",expand=True,padx=12,pady=8)
        def refresh():
            snap=self.last_snapshot or {}
            preview=snap.get("activityPreview") if snap.get("status")=="observed" and not snap.get("unread") else None
            output.configure(state="normal")
            output.delete("1.0","end")
            output.insert("end",json.dumps({"activity":preview,"websiteSnapshots":snap.get("websiteSnapshotPreview")},indent=2,ensure_ascii=True) if preview else "No complete historical preview available.")
            output.configure(state="disabled")
        ttk.Button(window,text="Refresh local preview",command=refresh).pack(pady=8)
        def stage():
            from report_rehearsal import RehearsalQueue,scope_key
            import sqlite3
            snap=self.last_snapshot or {}
            if not messagebox.askyesno("Local rehearsal only","Copy the current historical preview to a separate local rehearsal database? Nothing can be submitted to the website.",parent=window):
                return
            try:
                queue=RehearsalQueue(self.preferences_root)
                result=queue.stage(snap,self.directory)
                summary=queue.summary(scope_key(snap["observation"]["commander"],self.directory))
                messagebox.showinfo("Local rehearsal",json.dumps({"capture":result,"queue":summary},indent=2),parent=window)
            except (ValueError,OSError,sqlite3.Error,KeyError,TypeError):
                messagebox.showwarning("Local rehearsal","Could not stage a complete historical preview. No reports submitted.",parent=window)
        ttk.Button(window,text="Stage local rehearsal (never submit)",command=stage).pack(pady=4)
        refresh()

    def show_raven_connection(self):
        from raven_ui import RavenDialog
        existing=getattr(self,"raven_dialog",None)
        if existing is not None and not existing.closed:
            existing.window.lift()
            return
        self.raven_dialog=RavenDialog(self)

    def integration_scope(self):
        commander=((self.last_snapshot or {}).get("observation") or {}).get("commander")
        if not isinstance(commander,str) or not commander:
            return None
        return {"commander":commander,"directory":str(self.directory.resolve())}

    def remember_integrations(self,hud,surveyor=None):
        self.integration_restore={"hud":hud,"surveyor":surveyor}
        try:
            save_integration_restore(self.preferences_root,hud,surveyor)
        except (OSError,ValueError):
            self.settings_text.set("Integration preference not saved; applies to this run only.")

    def remember_surveyor(self,enabled,scope=None):
        try:
            save_surveyor_startup(self.preferences_root,enabled,scope)
        except (OSError,ValueError):
            self.settings_text.set("Surveyor preference not saved; applies to this run only.")

    def restore_integrations(self):
        # Start only after fresh named current-session evidence, never during
        # historical catch-up. Failed port ownership is a one-shot blocker.
        snap=self.last_snapshot or {}
        if not snap.get("hudCompatibilityReady") or self.future is not None:
            return
        if self.restore_pending:
            self.restore_pending=False
            if not self.connect_hud_bridge():
                if self.restore_surveyor_pending:
                    self.remember_surveyor(True,self.restore_surveyor_pending)
                self.restore_surveyor_pending=None
                self.surveyor_startup_issue="handoff_unavailable"
                self.remember_integrations(False)
                self.hud_button.configure(text="Connect HUD")
                self.settings_text.set("HUD restore blocked: port occupied or bridge unavailable. Disconnect EDMC before reconnecting.")
                return
        scope=self.restore_surveyor_pending
        if scope is None:
            return
        if scope and scope!=self.integration_scope():
            self.restore_surveyor_pending=None
            self.surveyor_startup_issue="scope_changed"
            self.settings_text.set("Surveyor restore skipped: commander or journal folder changed. Enable manually.")
            return
        # A fully observed snapshot may not yet have the recent append or
        # current system address required by the actual arm operation.
        from navigation_observation import address
        if (self.reader is None or self.surveyor_action is not None or self.reporting_action is not None
                or not self.reader.reporting_evidence(snap)
                or not address((self.reader.navigation.system or {}).get("address"))):
            return
        current_scope=self.integration_scope()
        if current_scope is None:
            return
        self.restore_surveyor_pending=None
        from surveyor_migration import destination,legacy_path
        target=destination(self.preferences_root)
        if not scope and target.exists():
            # A previously unscoped automatic start may create a new ledger
            # but must not silently claim an existing one.
            self.surveyor_startup_issue="handoff_unavailable"
            return
        if not target.exists() and legacy_path(self.preferences_root).is_file():
            self.surveyor_startup_issue="import_required" if not scope else "handoff_unavailable"
            return
        self.surveyor_remember=True
        self.persistent_surveyor_button.configure(state="disabled")
        if scope:
            self.surveyor_action=self.executor.submit(self._change_surveyor,self.reader,None,self.preferences_root,True,scope)
        else:
            self.surveyor_action=self.executor.submit(self._change_surveyor,self.reader,None,self.preferences_root,True,current_scope,True)

    def toggle_hud_bridge(self,*,confirm=None,warn=None):
        if confirm is None:
            confirm=lambda title,message:messagebox.askyesno(title,message,parent=self.root)
        if warn is None:
            warn=lambda title,message:messagebox.showwarning(title,message,parent=self.root)
        if getattr(self,"restore_pending",False) and self.hud_bridge is None:
            from update_ui import cancel_resume
            cancel_resume(self,"raven")
            self.restore_pending=False
            self.remember_integrations(False)
            self.hud_button.configure(text="Connect HUD")
            return
        self.restore_pending=False
        if self.hud_bridge is not None:
            from update_ui import cancel_resume
            cancel_resume(self,"raven")
            self.remember_integrations(False)
            self.close_hud_bridge()
            return
        if not confirm("Standalone HUD integration",
            "Close EDMC first. This preview supplies core flight, cargo, docking, bounty and carrier event data. "
            "Dashboard and fuel estimates depend on fresh matching observations. If a protected website credential is saved, read-only squadron information refreshes automatically while connected. Raven can read projects for your observed commander; no deliveries will be reported. Route planning and clipboard controls require the verified reporting handoff and owner ship sharing. "
            "Remember this HUD connection for future normal Scout launches. Website and Raven reporting still require separate activation. Before returning to EDMC, disconnect HUD and stop persistent Surveyor and reporting."):
            return
        if self.connect_hud_bridge():
            self.remember_integrations(True,self.integration_scope() if self.surveyor_active else None)
        else:
            warn("HUD connection","The Scout bridge port is occupied or unavailable. No connection was changed.")

    def toggle_intelligence(self):
        enabled=bool(self.intelligence_enabled.get())
        try:
            save_intelligence_preference(self.preferences_root,enabled)
        except (OSError,ValueError):
            self.intelligence_enabled.set(load_intelligence_preference(self.preferences_root))
            self.settings_text.set("Intelligence preference not saved; existing settings retained")
            return
        bridge=getattr(self,"hud_bridge",None)
        ok=bridge.configure_intelligence(self.directory,enabled,APP_VERSION) if bridge is not None else True
        self.settings_text.set("Local intelligence preference saved" if ok else "Local intelligence unavailable; reconnect HUD to retry")

    def connect_hud_bridge(self):
        if self.hud_bridge is not None:
            return True
        from hud_bridge import HudBridge
        bridge=None
        try:
            bridge=HudBridge(preferences_root=self.preferences_root,raven_enabled=True)
            bridge.start()
        except (OSError,RuntimeError,ImportError):
            if bridge is not None:
                bridge.close()
            return False
        self.hud_bridge=bridge
        if getattr(self,"intelligence_enabled",None) is not None and self.intelligence_enabled.get():
            if not bridge.configure_intelligence(self.directory,True,APP_VERSION):
                self.settings_text.set("HUD connected; local intelligence unavailable")
        reporting=getattr(self,"reporting",None)
        snapshot=self.last_snapshot
        if isinstance(snapshot,dict) and ("miningHistory" in snapshot or "flightBriefing" in snapshot):
            snapshot={k:v for k,v in snapshot.items() if k not in ("miningHistory","flightBriefing")}
        bridge.publish(snapshot,route_authority=reporting.route_authority() if reporting is not None else None,
            mining_authority=reporting.mining_authority() if reporting is not None else None,surface_directory=self.directory)
        self.hud_button.configure(text="Disconnect HUD")
        return True

    def close_hud_bridge(self):
        bridge=getattr(self,"hud_bridge",None)
        if bridge is not None:
            self.hud_bridge=None
            bridge.close()
            self.hud_button.configure(text="Connect HUD")

    def show_report_review(self):
        from report_review_ui import ReportReviewDialog
        existing=getattr(self,"report_review_dialog",None)
        if existing is not None and not existing.closed:
            existing.window.lift()
            return
        self.report_review_dialog=ReportReviewDialog(self)

    def toggle_eddn(self,*,confirm=None,warn=None):
        public=getattr(self,"eddn",None)
        if public is None or not public.capable or self.closed:
            return False
        confirm=confirm or (lambda title,message:messagebox.askyesno(title,message,parent=self.root))
        warn=warn or (lambda title,message:messagebox.showwarning(title,message,parent=self.root))
        enable=not public.view()["enabled"]
        if enable and not confirm("Enable public EDDN sharing?",
                "Share newly observed Live Elite commodity markets, shipyards, outfitting and public system, station and body observations for all commanders using this Scout installation. These records may reveal visited systems and stations. A random installation ID is used, not your commander name. No private squadron activity, balances or notes are sent. Disable any time in Connections."):
            return True
        try:
            public.set_enabled(enable)
        except (OSError,ValueError):
            warn("EDDN preferences","Could not save the sharing preference. Sharing is disabled for this run if you switched it off; check local storage before restarting.")
        self.refresh_command_shell()
        return True

    def toggle_eddn_extra(self,*,confirm=None,warn=None):
        feed=getattr(self,"eddn",None)
        if self.closed or feed is None or not feed.view()["enabled"]:
            return False
        confirm=confirm or (lambda title,message:messagebox.askyesno(title,message,parent=self.root))
        warn=warn or (lambda title,message:messagebox.showwarning(title,message,parent=self.root))
        enable=not feed.view()["extra"]
        if enable and not confirm("Share extra observations with EDDN?",
                "Share new public scanner signals, settlement names and coordinates, docking approvals and denial reasons, "
                "and fleet carrier bartender offers. These can reveal where you play and which carriers you visit. "
                "Applies to all commanders on this Scout installation. Mission targets and personal inventories are excluded. "
                "Switch this off separately at any time in Connections."):
            return True
        try:
            if not feed.set_extra(enable):
                return False
        except (OSError,ValueError):
            warn("EDDN preferences","Could not save the preference. Extra sharing stays off for this run. Check local storage before restarting.")
        self.refresh_command_shell()
        return True

    def toggle_eddn_codex(self,*,confirm=None,warn=None):
        feed=getattr(self,"eddn",None)
        if self.closed or feed is None or not feed.view()["enabled"]:
            return False
        confirm=confirm or (lambda title,message:messagebox.askyesno(title,message,parent=self.root))
        warn=warn or (lambda title,message:messagebox.showwarning(title,message,parent=self.root))
        enable=not feed.view()["codex"]
        if enable and not confirm("Share Codex discoveries with EDDN?",
                "Publish new Live Codex entries for all commanders on this Scout installation. "
                "Reports may reveal the time, system, body and exact surface coordinates of a discovery. "
                "Anyone listening to EDDN can receive them. Your commander name, progress, rewards and routes stay private. "
                "Turn this off separately in Connections. An upload already in progress may finish."):
            return True
        try:
            if not feed.set_codex(enable):
                return False
        except (OSError,ValueError):
            warn("EDDN preferences","Could not save the preference. Codex sharing stays off for this run. Check local storage before restarting.")
        self.refresh_command_shell()
        return True

    def show_website(self):
        if self.website_dialog is not None and not self.website_dialog.closed:
            self.website_dialog.window.lift()
            return
        from website_ui import WebsiteDialog
        self.website_dialog=WebsiteDialog(self)

    def show_surveyor(self):
        if self.dev_bridge is None:
            return
        if self.surveyor_dialog is not None and not self.surveyor_dialog.closed:
            self.surveyor_dialog.window.lift()
            return
        from surveyor_ui import SurveyorDialog
        self.surveyor_dialog = SurveyorDialog(self.root,self.bridge_url,self.dev_bridge.token)

    def show_comparison(self):
        if self.dev_bridge is None:
            return
        if self.comparison_dialog is not None and not self.comparison_dialog.closed:
            self.comparison_dialog.window.lift()
            return
        from comparison_ui import ComparisonDialog
        self.comparison_dialog = ComparisonDialog(self.root, self.bridge_url, self.dev_bridge.token)

    def show_bridge(self):
        if self.dev_bridge is None:
            return
        window = tk.Toplevel(self.root)
        window.title("Local development bridge")
        window.configure(bg=BG)
        tk.Label(window, text="Read-only loopback connection · session token",
                 bg=BG, fg=ACCENT).pack(anchor="w", padx=12, pady=12)
        for label, value in (("Endpoint", self.bridge_url), ("Bearer token", self.dev_bridge.token)):
            tk.Label(window, text=label, bg=BG, fg=MUTED).pack(anchor="w", padx=12)
            field = ttk.Entry(window, width=70)
            field.insert(0, value)
            field.configure(state="readonly")
            field.pack(fill="x", padx=12, pady=(0, 8))
        tk.Label(window, text="Do not share this token. It is not a production credential.",
                 bg=BG, fg=MUTED).pack(anchor="w", padx=12, pady=(0, 12))
        ttk.Button(window,text="Enable separate local expedition commands",command=self.enable_commands).pack(anchor="w",padx=12,pady=4)
        ttk.Button(window,text="Disable local expedition commands",command=self.dev_bridge.commands.disable).pack(anchor="w",padx=12,pady=4)

    def enable_commands(self):
        if self.dev_bridge is None or not messagebox.askyesno("Local development commands",
                "Enable separate PC-only expedition command authorization for this Scout process? Use only with the development client; no LAN forwarding or production reporting.",parent=self.root):
            return
        token=self.dev_bridge.commands.enable()
        window=tk.Toplevel(self.root)
        window.title("Separate local command token")
        tk.Label(window,text="PC-only command token. Do not enter it in the iPad controller.").pack(padx=12,pady=8)
        field=ttk.Entry(window,width=65)
        field.insert(0,token)
        field.configure(state="readonly")
        field.pack(padx=12,pady=8)
        ttk.Button(window,text="Disable commands",command=lambda:(self.dev_bridge.commands.disable(),window.destroy())).pack(pady=8)

    def refresh_update_controls(self):
        if self.closed:
            return
        view=self.update_controller.view()
        self.update_text.set(view["message"])
        bar=getattr(self,"update_progress",None)
        if bar is not None:
            percent=view.get("downloadPercent")
            if type(percent) is int and 0<=percent<=100:
                bar.configure(value=percent)
                if not bar.winfo_manager():bar.pack(fill="x",pady=(0,4),before=self.update_check_button.master)
            elif bar.winfo_manager():bar.pack_forget()
        self.update_check_button.configure(state="normal" if view["canCheck"] else "disabled")
        if view["canInstall"]:
            self.update_install_button.configure(text=view["installLabel"])
            if not self.update_install_button.winfo_manager():
                self.update_install_button.pack(side="left",padx=(8,0))
        else:
            self.update_install_button.pack_forget()

    def show_updates(self):
        started=self.update_controller.check()
        self.refresh_update_controls()
        return started

    def install_update(self):
        started=self.update_controller.install()
        self.refresh_update_controls()
        return started

    def show_diagnostics(self):
        window = tk.Toplevel(self.root)
        if self.deck_hidden:
            window.withdraw()
        window.title("Scout diagnostics — " + APP_VERSION)
        window.geometry("580x560")
        window.configure(bg=BG)
        tk.Label(window, text="Local diagnostics", bg=BG, fg=ACCENT,
                 font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=12, pady=12)
        output = tk.Text(window, bg=PANEL, fg=TEXT, wrap="word", font=("Consolas", 11))
        output.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        def refresh():
            report = diagnostics(self.last_snapshot, self.last_poll_at,
                                 tray_ready=self.tray.available(),
                                 worker_pending=self.future is not None and not self.future.done())
            from live_reporting import inspect_live_outbox
            report["productionOutbox"] = inspect_live_outbox(self.preferences_root)
            if self.hud_bridge is not None:
                report["hudConnection"]="standalone_core_preview"
                report["hudCoreReady"]=bool((self.last_snapshot or {}).get("hudCompatibilityReady"))
            output.configure(state="normal")
            output.delete("1.0", "end")
            output.insert("1.0", json.dumps(report, indent=2))
            output.configure(state="disabled")
        ttk.Button(window, text="Refresh", style="Scout.TButton", command=refresh).pack(pady=(0, 12))
        refresh()
        return window

    def restart(self):
        self.restart_requested = True
        self.close()

    def hide_to_tray(self):
        if not self.tray.available():
            return
        hide_native_dashboard(self.root)
        self.hidden = True

    def show_window(self):
        self.deck_focus_deadline=None
        self.deck_hidden=False
        self.pending_launch_hide = False
        # Only an explicit presentation or genuine recovery restores opacity.
        native_dashboard_opacity(self.root,1.)
        self.root.deiconify()
        self.root.lift()
        self.hidden = False

    def window_close(self):
        if self.close_to_tray.get() and self.tray.available():
            self.hide_to_tray()
        else:
            self.close()

    def tray_tick(self):
        if self.closed:
            return
        update_changed=self.update_controller.poll()
        if update_changed:
            if self.closed:
                return
            self.refresh_update_controls()
        action = self.tray.actions()
        if action == "exit":
            self.close()
            return
        if action == "open":
            self.hidden=False
            self.pending_launch_hide=False
            if self.deck_primary and not self.deck_legacy_override:
                self.deck_hidden=True
                self.open_command_deck(primary=True)
            else:
                self.show_window()
        ready = self.tray.available()
        if self.pending_launch_hide:
            if ready and time.monotonic() < self.launch_deadline:
                self.pending_launch_hide = False
                self.hide_to_tray()
            elif time.monotonic() >= self.launch_deadline:
                self.pending_launch_hide = False
                if self.deck_primary and not self.deck_legacy_override:
                    self.deck_hidden=True
                    self.open_command_deck(primary=True)
                else:
                    self.show_window()
        if self.hidden and not ready:
            self.hidden=False
            if self.deck_primary and not self.deck_legacy_override:
                self.deck_hidden=True
                self.open_command_deck(primary=True)
            else:
                self.show_window()
        if getattr(self,"_tray_display_ready",None)!=ready:
            self.hide_button.configure(state="normal" if ready else "disabled")
            self.tray_checkbox.configure(state="normal" if ready else "disabled")
            self.tray_text.set("Tray available" if ready else
                               "Tray unavailable — window remains accessible")
            self._tray_display_ready=ready
        deck=getattr(self,"command_deck_preview",None)
        deck_action=None
        engineering_requested=False
        if deck is not None:
            deck_action=deck.take_action()
            request=deck.take_map_request() if hasattr(deck,"take_map_request") else None
            if isinstance(request,dict) and self.deck_journal_scope():
                self.map_request_pending=request
            engineering_request=deck.take_engineering_request() if hasattr(deck,"take_engineering_request") else None
            if isinstance(engineering_request,dict):
                engineering_requested=True
                try:self.request_engineering(engineering_request)
                except (ValueError,TypeError,OSError,RecursionError):pass
            if deck_action is not None:
                from command_deck_actions import dispatch
                try:
                    dispatch(self,deck_action)
                except (ValueError,RuntimeError,OSError,tk.TclError):
                    self.settings_text.set("Command Deck action unavailable")
                if self.closed:
                    return
        # An explicit action or changed updater state should get feedback on
        # this 200ms tray tick, even if a routine refresh just occurred.
        if (deck_action is not None or engineering_requested or update_changed
                or time.monotonic()-getattr(self,"_dashboard_refresh_at",0)>=1):
            self.refresh_command_shell()
        self.root.after(200, self.tray_tick)

    def close(self):
        # A regular deliberate exit may remember healthy ownership, but not a
        # crash, diagnostic launch, in-progress handoff or installer restart.
        remember=(getattr(self,"dev_bridge",None) is None and not self.pending_update_setup
                  and self.reporting_action is None
                  and self.update_controller.phase not in ("draining","installing"))
        if remember:
            self.clean_restart_scope=self.integration_scope()
        self.closed = True
        public=getattr(self,"eddn",None)
        if public is not None:public.close()
        if hasattr(self,"inara"):self.inara.close()
        bookmark_sync=getattr(self,"bookmark_sync",None)
        if bookmark_sync is not None:bookmark_sync.close()
        workspace=getattr(self,"engineering_workspace",None)
        if workspace is not None:workspace.invalidate()
        probe=getattr(self,"website_restore_probe",None)
        if probe is not None:probe.close()
        self.update_controller.close()
        browser=getattr(self,"journal_browser",None)
        if browser is not None:
            browser.close()
            self.journal_browser=None
        self.close_deck_identity()
        dialog=getattr(self,"statistics_dialog",None)
        if dialog is not None and not dialog.closed:
            dialog.close()
        if getattr(self,"dev_bridge",None) is not None:
            self.dev_bridge.commands.disable()
        if self.comparison_dialog is not None:
            self.comparison_dialog.close()
        if getattr(self,"surveyor_dialog",None) is not None:
            self.surveyor_dialog.close()
        if getattr(self,"report_review_dialog",None) is not None:
            self.report_review_dialog.close()
        if getattr(self,"website_dialog",None) is not None:
            self.website_dialog.close()
        if getattr(self,"raven_dialog",None) is not None:
            self.raven_dialog.close()
        self.tray.close()
        if self.clean_restart_scope:
            from update_ui import stop_raven_for_restart,close_reporting_for_restart
            try:
                self.clean_restart_raven=stop_raven_for_restart(self.hud_bridge,self.preferences_root,self.clean_restart_scope)
            except (OSError,ValueError,RuntimeError):
                self.clean_restart_raven=None
            self.close_hud_bridge()
            self.reporting_stop_future=self.executor.submit(close_reporting_for_restart,self.reporting,self.preferences_root,self.clean_restart_scope)
        else:
            self.close_hud_bridge()
            self.stop_reporting()
        self.root.destroy()

    def stop_reporting(self):
        # Schedule closure on the journal thread, including its SQLite handle.
        # The main entry point joins the executor before releasing the app lock.
        if getattr(self,"reporting",None) is not None and self.reporting_stop_future is None:
            self.reporting.request_stop()
            self.reporting_stop_future = self.executor.submit(self.reporting.close)


def native_dashboard_opacity(root,opacity):
    # Tk can briefly create/map its native HWND during initialization or a
    # theme/layout refresh. Keep recovery pixels invisible until deliberately
    # presenting the native interface, independently of mapping state.
    if sys.platform=="win32":
        try:root.attributes("-alpha",opacity)
        except tk.TclError:pass

def hide_native_dashboard(root):
    root.withdraw()
    native_dashboard_opacity(root,0.)

def show_initial_presentation(app,*,legacy=False,preview=False):
    """Native root is already withdrawn. Map it only for explicit recovery
    or when no primary Deck is requested; a minimized launch waits for tray."""
    if legacy:
        app.show_window()
    elif app.deck_primary and (not app.pending_launch_hide or preview):
        app.deck_hidden=True
        app.open_command_deck(primary=True)
    elif not app.pending_launch_hide or preview:
        app.show_window()
        if preview:
            app.open_command_deck(primary=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal-dir", type=Path, help="Override saved folder for this run only.")
    parser.add_argument("--show-window", action="store_true", help="Override launch-minimized for this run.")
    parser.add_argument("--self-test", type=Path, help="Write isolated synthetic qualification report and exit.")
    parser.add_argument("--website-tls-probe", type=Path, help="Check the website TLS handshake without credentials or HTTP requests, write result and exit.")
    parser.add_argument("--dev-bridge", action="store_true", help="Explicitly enable isolated local development bridge for this launch.")
    parser.add_argument("--command-deck-preview",action="store_true",help="Open the optional WebView2 interface.")
    parser.add_argument("--resume-update",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--legacy-ui",action="store_true",help="Use native recovery window for this launch, regardless of preference.")
    parser.add_argument("--command-deck-renderer",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--command-deck-renderer-test",type=Path,help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.command_deck_renderer or args.command_deck_renderer_test is not None:
        from release_policy import command_deck_available
        if not command_deck_available():
            return 1
        from command_deck_host import main as render_deck
        return render_deck(["--pipe-test",str(args.command_deck_renderer_test)] if args.command_deck_renderer_test else [])
    if args.website_tls_probe is not None:
        from website_identity import probe_website_tls
        result=probe_website_tls()
        result["packaged"]=bool(getattr(sys,"frozen",False))
        args.website_tls_probe.write_text(json.dumps(result,indent=2),encoding="utf-8")
        return 0 if result["ok"] else 1
    if args.self_test is not None:
        from qualification import qualify
        return qualify(args.self_test)
    enable_dpi_awareness()
    preferences_root = settings_root()
    lock = InstanceLock(preferences_root)
    app = None
    dev_bridge = None
    bridge_url = None
    try:
        try:
            acquired = lock.acquire()
        except OSError:
            acquired = False
        if not acquired:
            root = tk.Tk()
            root.withdraw()
            messagebox.showwarning("Mongrel Scout", "Standalone Scout is already running or its local lock is unavailable.", parent=root)
            root.destroy()
            return 1
        saved, status = load_preferences(preferences_root)
        root = tk.Tk()
        hide_native_dashboard(root)  # Withdraw AND suppress any early native pixels.
        if args.dev_bridge:
            from dev_bridge import Bridge
            try:
                dev_bridge = Bridge()
                bridge_url = dev_bridge.start()
            except OSError:
                dev_bridge = None
                messagebox.showwarning("Mongrel Scout", "Development bridge unavailable; continuing without it.", parent=root)
        app = Desktop(root, args.journal_dir or saved or default_directory(), preferences_root, status,
                      show_window=args.show_window, dev_bridge=dev_bridge, bridge_url=bridge_url)
        from update_ui import take_resume
        # Retain unclaimed portions until their current writer scope is ready;
        # a restart during initial journal catch-up must not lose consent.
        app.update_resume=take_resume(preferences_root,True,retain=True) if not args.dev_bridge else None
        if app.update_resume:
            app.reporting_message="Restoring previous connections when the current journal is verified…"
            if app.update_resume.get("raven"):
                app.raven_restore_status="waiting"
        if args.resume_update and app.raven_restore_status is None:
            app.raven_restore_status="not_carried"
        app.deck_legacy_override=args.legacy_ui
        show_initial_presentation(app,legacy=args.legacy_ui,preview=args.command_deck_preview)
        if not args.dev_bridge and not args.legacy_ui and not args.command_deck_preview:
            from hud_application import schedule_startup
            schedule_startup(app)
        root.mainloop()
    finally:
        # Keep the instance lock until the background journal worker has stopped.
        if app is not None:
            app.closed = True
            app.update_controller.close()
            app.close_deck_identity()
            deck=getattr(app,"command_deck_preview",None)
            if deck is not None:
                deck.close()
            app.tray.close()
            app.tray.join()
            app.stop_reporting()
            app.executor.shutdown(wait=True, cancel_futures=False)
            app.close_surveyor()
            bridge=getattr(app,"hud_bridge",None)
            if bridge is not None:
                bridge.close()
            if app.clean_restart_scope and app.reporting_stop_future is not None:
                from update_ui import save_clean_restart
                try:
                    website,telemetry=app.reporting_stop_future.result()
                    save_clean_restart(app.preferences_root,app.clean_restart_scope,website,app.clean_restart_raven,telemetry)
                except (OSError,ValueError,RuntimeError,TypeError):
                    # Nothing is armed unless the protected receipt was saved
                    # after successful closure. Existing update consent remains.
                    pass
        if dev_bridge is not None:
            dev_bridge.close()
        lock.close()
    if app is not None and isinstance(getattr(app,"pending_update_setup",None),Path):
        try:
            from development_updater import launch_setup
            launch_setup(app.pending_update_setup)
        except OSError:
            root=tk.Tk()
            root.withdraw()
            messagebox.showerror("Scout update","Could not open Setup. Current installation unchanged.",parent=root)
            root.destroy()
            return 1
        return 0
    if app is not None and app.restart_requested:
        try:
            launch_restart(app.directory)
        except OSError:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("Mongrel Scout", "Restart could not launch Scout. Please open it manually.", parent=root)
            root.destroy()
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
