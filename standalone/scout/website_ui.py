"""Explicit desktop-only authentication check; no startup requests."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from time import monotonic
import tkinter as tk
import webbrowser
from tkinter import ttk,messagebox

from website_credentials import CredentialStore
from website_identity import check_identity,journal_identity,associate,valid_token
from website_feed import fetch_feed,lines,SECTIONS

from command_theme import BG,TEXT,ACCENT,PANEL,BORDER,MUTED
MESSAGES={"invalid_token_format":"Invalid Scout token format.",
          "invalid_or_revoked":"Website rejected the token (invalid or revoked).",
          "owner_not_bound":"Token has no website owner association.",
          "rate_limited":"Website rate limit reached. No automatic retry.",
          "website_unavailable":"Website unavailable.",
          "invalid_response":"Website response not recognized.",
          "tls_failed":"TLS verification failed. No insecure fallback.",
          "connection_unavailable":"Website connection unavailable.",
          "journal_identity_unverified":"Complete named journal observation required.",
          "commander_mismatch":"Website commander does not match the observed journal.",
          "commander_matched":"Website identity matched the observed journal commander."}


class WebsiteDialog:
    def __init__(self,app):
        self.app=app
        self.store=CredentialStore(app.preferences_root)
        self.worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutWebsiteIdentity")
        self.future=None
        self.after_id=None
        self.closed=False
        self.pending_token=None
        self.pending_kind=None
        self.save_after_check=False
        self.start_after_check=False
        self.feed_error=""
        self.checked_at=None
        self.feed=None
        self.feed_at=None
        self.feed_after=None
        self.checked_token=None
        self.checked_scope=None
        self.review_dialog=None
        self.window=tk.Toplevel(app.root)
        if getattr(app,"deck_hidden",False):
            self.window.withdraw()
        from command_ui import style_dialog
        style_dialog(self.window)
        self.window.title("Mongrel Scout | Website credentials")
        self.window.geometry("800x760")
        self.window.minsize(700,660)
        self.window.configure(bg=BG)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        # Credentials never enter the Command Deck renderer. This dedicated
        # native control matches its hierarchy and opens independently.
        tk.Label(self.window,text="MONGREL SCOUT  //  CONNECTIONS",bg=BG,fg=ACCENT,
                 font=("Segoe UI",9,"bold")).pack(anchor="w",padx=20,pady=(17,4))
        tk.Label(self.window,text="Website credentials",bg=BG,fg=TEXT,
                 font=("Segoe UI",22,"bold")).pack(anchor="w",padx=20,pady=(0,10))
        credential=tk.Frame(self.window,bg=PANEL,highlightbackground=BORDER,highlightthickness=1,padx=14,pady=12)
        credential.pack(fill="x",padx=20,pady=(0,10))
        tk.Label(credential,text="SCOUT TOKEN",bg=PANEL,fg=ACCENT,font=("Segoe UI",9,"bold")).pack(anchor="w")
        tk.Label(credential,text="Use your owner-bound website Scout token, not your Raven key.",bg=PANEL,fg=MUTED,
                 wraplength=620,justify="left").pack(anchor="w",pady=(3,8))
        self.entry=ttk.Entry(credential,style="Scout.Dialog.TEntry",width=64,show="*")
        self.entry.pack(fill="x")
        self.status=tk.StringVar(value="Enter a token or load your saved credential.")
        tk.Label(credential,textvariable=self.status,bg=PANEL,fg=TEXT,wraplength=620,
                 justify="left").pack(anchor="w",pady=(8,7))
        self.buttons=[]
        actions=ttk.Frame(credential,style="Scout.Card.TFrame")
        actions.pack(fill="x")
        for col in range(3):
            actions.columnconfigure(col,weight=1)
        for index,(name,action) in enumerate((("Verify and save token",self.check_and_save),("Load saved token",self.load),("Remove saved token",self.remove))):
            button=ttk.Button(actions,style="Scout.Primary.TButton" if index==0 else "Scout.TButton",text=name,command=action)
            button.grid(row=0,column=index,sticky="ew",padx=2,pady=2)
            self.buttons.append(button)
        ttk.Button(credential,style="Scout.TButton",text="Manage tokens on website",
                   command=lambda: webbrowser.open("https://mongrels-squadron.pages.dev/wolf-bgs/")).pack(anchor="w",pady=(7,0))
        from live_reporting import LIVE_RELEASE_ENABLED
        self.reporting_available=LIVE_RELEASE_ENABLED
        self.reporting_status=tk.StringVar(value=getattr(app,"reporting_message","Reporting disabled"))
        report=tk.Frame(self.window,bg=PANEL,highlightbackground=BORDER,highlightthickness=1,padx=14,pady=10)
        report.pack(fill="x",padx=20,pady=(0,10))
        tk.Label(report,text="WEBSITE REPORTING",bg=PANEL,fg=ACCENT,font=("Segoe UI",9,"bold")).pack(anchor="w")
        tk.Label(report,textvariable=self.reporting_status,bg=PANEL,fg=TEXT,wraplength=620,justify="left").pack(anchor="w",pady=(4,2))
        if self.reporting_available:
            runtime=(getattr(app,"last_snapshot",None) or {}).get("reportingRuntime") or {}
            sharing=(runtime.get("shipTelemetry") or {}).get("enabled") is True
            self.share_telemetry=tk.BooleanVar(value=sharing if runtime else getattr(app,"website_share_telemetry_requested",False) is True)
            self.share_telemetry.trace_add("write",lambda *_:setattr(app,"website_share_telemetry_requested",bool(self.share_telemetry.get())))
            self.telemetry_control=ttk.Checkbutton(report,style="Scout.Card.TCheckbutton",text="Share current ship data for Route Director (owner only)",
                variable=self.share_telemetry)
            self.telemetry_control.pack(anchor="w")
            if getattr(app,"reporting_owned",False):
                self.telemetry_control.configure(state="disabled")
            controls=ttk.Frame(report,style="Scout.Card.TFrame")
            controls.pack(anchor="w",pady=(4,0))
            ttk.Button(controls,style="Scout.TButton",text="Start independent reporting",command=self.start_reporting).pack(side="left")
            ttk.Button(controls,style="Scout.TButton",text="Stop reporting",command=self.stop_reporting).pack(side="left",padx=6)
        data=tk.Frame(self.window,bg=PANEL,highlightbackground=BORDER,highlightthickness=1,padx=14,pady=10)
        data.pack(fill="both",expand=True,padx=20,pady=(0,16))
        tk.Label(data,text="SQUADRON DATA  /  READ-ONLY",bg=PANEL,fg=ACCENT,font=("Segoe UI",9,"bold")).pack(anchor="w")
        row=ttk.Frame(data,style="Scout.Card.TFrame")
        row.pack(fill="x",pady=5)
        self.section=tk.StringVar(value=SECTIONS[0])
        selector=ttk.Combobox(row,style="Scout.Dialog.TCombobox",textvariable=self.section,values=SECTIONS,state="readonly",width=18)
        selector.pack(side="left",padx=(0,6))
        selector.bind("<<ComboboxSelected>>",lambda _:self.render_feed())
        for name,action in (("Refresh data",self.refresh_feed),("Review outstanding reports",self.show_report_review)):
            button=ttk.Button(row,style="Scout.TButton",text=name,command=action)
            button.pack(side="left",padx=2)
            self.buttons.append(button)
        self.output=tk.Text(data,height=5,wrap="word",bg=BG,fg=TEXT,state="disabled",relief="flat",padx=8,pady=6,highlightthickness=1,highlightbackground=BORDER)
        self.output.pack(fill="both",expand=True)
        self.entry.bind("<KeyRelease>",lambda _:self.edited_token())
        self.feed_after=self.window.after(1000,self.guard_feed)
        # The protected token and active writer belong to Scout, not this dialog.
        self.load(refresh=True)

    def show_report_review(self):
        self.app.show_report_review()
        if getattr(self.app,"deck_hidden",False):
            from command_deck_dialogs import deck_work_area,present
            present(self.app.report_review_dialog.window,deck_work_area())

    def start_reporting(self):
        if not self.reporting_available or self.closed or self.future is not None:
            return
        if getattr(self.app,"reporting_owned",False) is True:
            self.status.set("Reporting is already owned by this Scout session. If paused, review outstanding reports before stopping and restarting.")
            return
        if not self.verified():
            token=self.entry.get()
            if self.store.load()==(token,"loaded"):
                self.check()
                self.start_after_check=self.future is not None
            else:
                self.status.set("Verify and save the credential before starting independent reporting.")
            return
        if not messagebox.askyesno("Transfer reporting to Mongrel Scout",
            "Before continuing, close EDMC Scout, confirm its outgoing reports have finished, "
            "revoke its old Scout credential and use a separate standalone credential. "
            "Scout will capture new events and resume only definitely unsent reports belonging to this account. "
            "Uncertain submissions require review. Healthy reporting and your Scout Link choice will be remembered after a normal Scout exit. Confirm that these handoff steps are complete.",
            parent=self.window):
            return
        # Other integrations use the saved protected credential. Require it
        # to match before beginning the reporting owner handoff.
        store=getattr(self,"store",None)
        if store is not None and store.load()!=(self.checked_token,"loaded"):
            self.status.set("Save the verified credential before starting independent reporting.")
            return
        options={"confirmed":True,"resume_pending":True}
        telemetry=getattr(self,"share_telemetry",None)
        if telemetry is not None and telemetry.get():
            options["share_telemetry"]=True
        if not self.verified() or not self.app.request_reporting_start(self.checked_token,**options):
            self.status.set("Reporting cannot start. Check the current journal and connection state.")
        else:
            self.app.website_share_telemetry_requested=options.get("share_telemetry",False)
        self.reporting_status.set(self.app.reporting_message)

    def stop_reporting(self):
        if self.app.request_reporting_stop():
            self.reporting_status.set(self.app.reporting_message)

    def scope(self):
        commander=journal_identity(self.app.last_snapshot)
        at=self.app.last_poll_at
        if at is None or not 0<=(datetime.now(timezone.utc)-at).total_seconds()<=5 or not commander:
            return None
        return (self.app.generation,commander)

    def clear_verified(self):
        self.checked_token=self.checked_scope=self.checked_at=None
        self.feed=self.feed_at=None
        self.feed_error=""
        self.render_feed()

    def edited_token(self):
        self.refresh_when_ready=False
        self.clear_verified()

    def load(self,*,refresh=False):
        if self.closed or self.future is not None:
            return
        token,state=self.store.load()
        if token and token==self.entry.get() and self.verified():
            self.status.set("Saved credential is already verified.")
            return
        self.clear_verified()
        self.entry.delete(0,"end")
        if token:
            self.entry.insert(0,token)
        if token:
            if refresh:
                if self.scope() is None:
                    self.status.set("Saved credential loaded. Waiting for current journal identity.")
                    self.refresh_when_ready=True
                else:
                    self.refresh_feed()
            else:
                self.check()
        else:
            self.status.set("Credential storage: "+state)

    def check_and_save(self):
        if self.closed or self.future is not None:
            return
        if getattr(self.app,"reporting_owned",False) or getattr(self.app,"reporting_action",None) is not None:
            self.status.set("Stop reporting before replacing the credential.")
            return
        self.check()
        self.save_after_check=self.future is not None

    def check(self):
        if self.closed or self.future is not None:
            return
        self.start_after_check=False
        self.clear_verified()
        token=self.entry.get()
        scope=self.scope()
        if not valid_token(token) or scope is None:
            self.status.set(MESSAGES["invalid_token_format" if not valid_token(token) else "journal_identity_unverified"])
            return
        self.pending_token=token
        self.pending_scope=scope
        self.pending_kind="identity"
        for button in self.buttons:
            button.configure(state="disabled")
        self.entry.configure(state="disabled")
        self.status.set("Checking website identity…")
        self.future=self.worker.submit(check_identity,token)
        self.after_id=self.window.after(100,self.poll)

    def poll(self):
        self.after_id=None
        if self.closed:
            return
        if not self.future.done():
            self.after_id=self.window.after(100,self.poll)
            return
        try:
            verification=self.future.result()
        except Exception:
            verification={"status":"connection_unavailable"}
        self.future=None
        scope=self.scope()
        if self.pending_kind=="feed":
            if (scope is not None and scope==self.pending_scope and verification.get("status")=="feed_ready"):
                self.feed=verification
                self.feed_at=monotonic()
                self.checked_token=self.pending_token
                self.checked_scope=scope
                self.checked_at=self.feed_at
                self.status.set("Squadron snapshot retrieved. Data expires after two minutes.")
                self.adopt_saved_verification()
            else:
                self.clear_verified()
                self.feed_error=MESSAGES.get(verification.get("status"),"Squadron feed unavailable or journal scope changed.")
                self.status.set(self.feed_error)
            self.render_feed()
        else:
            matched=associate(verification,scope[1] if scope is not None and scope==self.pending_scope else None)
            state=matched["status"]
            if state=="commander_matched":
                self.checked_token=self.pending_token
                self.checked_scope=scope
                self.checked_at=monotonic()
                self.adopt_saved_verification()
            self.status.set(MESSAGES.get(state,"Identity unavailable."))
        start=self.start_after_check and self.pending_kind=="identity" and self.checked_token is not None
        self.start_after_check=False
        save=self.save_after_check and self.pending_kind=="identity" and self.checked_token is not None
        self.save_after_check=False
        self.pending_token=self.pending_scope=self.pending_kind=None
        for button in self.buttons:
            button.configure(state="normal")
        self.entry.configure(state="normal")
        if save:
            self.save()
        if start:
            self.start_reporting()

    def adopt_saved_verification(self):
        adopt=getattr(self.app,"adopt_deck_website_verification",None)
        if callable(adopt) and self.store.load()==(self.checked_token,"loaded"):
            adopt(self.checked_token,self.checked_scope,self.checked_at)

    def verified(self):
        return (self.checked_token is not None and self.checked_token==self.entry.get()
                and self.checked_scope is not None and self.scope()==self.checked_scope
                and self.checked_at is not None and monotonic()-self.checked_at<=300)

    def refresh_feed(self):
        if self.closed or self.future is not None:
            return
        token=self.entry.get()
        scope=self.scope()
        self.clear_verified()
        if not valid_token(token) or scope is None:
            self.feed_error=MESSAGES["invalid_token_format" if not valid_token(token) else "journal_identity_unverified"]
            self.status.set(self.feed_error)
            self.render_feed()
            return
        # fetch_feed validates the token's owner and current commander itself.
        self.pending_token=token
        self.pending_scope=scope
        self.pending_kind="feed"
        for button in self.buttons:
            button.configure(state="disabled")
        self.entry.configure(state="disabled")
        self.status.set("Checking identity and retrieving squadron snapshot…")
        from navigation_observation import project_navigation
        snapshot=self.app.last_snapshot
        navigation=project_navigation(snapshot.get("navigationObservation")) if isinstance(snapshot,dict) else {}
        context=(navigation.get("system") or {}).get("name")
        self.future=self.worker.submit(fetch_feed,self.pending_token,self.pending_scope[1],
                                       **({"context_system":context} if context else {}))
        self.after_id=self.window.after(100,self.poll)

    def render_feed(self):
        self.output.configure(state="normal")
        self.output.delete("1.0","end")
        if self.feed is not None:
            self.output.insert("1.0","\n".join(lines(self.feed,self.section.get())))
        elif getattr(self,"feed_error",""):
            self.output.insert("1.0",self.feed_error)
        self.output.configure(state="disabled")

    def guard_feed(self):
        if self.closed:
            return
        self.reporting_status.set(getattr(self.app,"reporting_message","Reporting disabled"))
        telemetry_control=getattr(self,"telemetry_control",None)
        if telemetry_control is not None:
            owned=getattr(self.app,"reporting_owned",False)
            telemetry_control.configure(state="disabled" if owned else "normal")
            if owned:
                runtime=(self.app.last_snapshot or {}).get("reportingRuntime") or {}
                sharing=(runtime.get("shipTelemetry") or {}).get("enabled") is True
                if runtime and self.share_telemetry.get()!=sharing:
                    self.share_telemetry.set(sharing)
        if (getattr(self,"refresh_when_ready",False) and self.future is None
                and self.scope() is not None):
            self.refresh_when_ready=False
            if self.store.load()==(self.entry.get(),"loaded"):
                self.refresh_feed()
        snapshot=self.app.last_snapshot or {}
        obs=snapshot.get("observation") or {}
        at=self.app.last_poll_at
        same_append=(snapshot.get("liveAppendCatchup") is True
            and self.checked_scope==(self.app.generation,obs.get("commander"))
            and self.checked_token==self.entry.get() and self.checked_at is not None
            and monotonic()-self.checked_at<=300 and at is not None
            and 0<=(datetime.now(timezone.utc)-at).total_seconds()<=5)
        if self.future is None and self.checked_token is not None and not self.verified() and not same_append:
            self.clear_verified()
            self.status.set("Identity expired or journal scope changed. Recheck manually.")
        elif self.feed_at is not None and monotonic()-self.feed_at>120:
            self.feed=self.feed_at=None
            self.render_feed()
            self.status.set("Squadron snapshot expired. Refresh manually.")
        self.feed_after=self.window.after(1000,self.guard_feed)

    def save(self):
        if getattr(self.app,"reporting_owned",False) or getattr(self.app,"reporting_action",None) is not None:
            self.status.set("Stop reporting before replacing the credential.")
            return
        token=self.entry.get()
        if not self.verified():
            self.status.set("Verify this credential against the current journal first.")
            return
        try:
            self.store.save(token)
        except (OSError,ValueError):
            self.status.set("Protected storage failed; no plaintext fallback.")
            return
        adopt=getattr(self.app,"adopt_deck_website_verification",None)
        if callable(adopt):
            adopt(token,self.checked_scope,self.checked_at)
        self.status.set("Verified and saved securely for this Windows user. Reporting remains stopped.")

    def remove(self):
        if getattr(self.app,"reporting_owned",False) or getattr(self.app,"reporting_action",None) is not None:
            self.status.set("Stop reporting before removing the credential.")
            return
        if not messagebox.askyesno("Remove local credential","Remove the saved standalone token from this PC? Website revocation is separate.",parent=self.window):
            return
        self.refresh_when_ready=False
        self.clear_verified()
        self.entry.delete(0,"end")
        try:
            self.store.remove()
        except OSError:
            self.status.set("Could not remove protected credential.")
            return
        self.status.set("Local credential removed. Revoke the token on the website if required.")

    def close(self):
        if self.closed:
            return
        self.closed=True
        if getattr(self,"review_dialog",None) is not None:
            self.review_dialog.close()
        self.clear_verified()
        self.pending_token=None
        if self.after_id is not None:
            self.window.after_cancel(self.after_id)
        if self.feed_after is not None:
            self.window.after_cancel(self.feed_after)
        self.worker.shutdown(wait=False,cancel_futures=True)
        self.window.destroy()
