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

from command_theme import BG,TEXT,ACCENT,PANEL,BORDER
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
        self.checked_at=None
        self.feed=None
        self.feed_at=None
        self.feed_after=None
        self.checked_token=None
        self.checked_scope=None
        self.review_dialog=None
        self.window=tk.Toplevel(app.root)
        from command_ui import style_dialog
        style_dialog(self.window)
        self.window.title("Mongrel Scout — website identity")
        self.window.geometry("800x740")
        self.window.minsize(700,600)
        self.window.configure(bg=BG)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        tk.Label(self.window,text="MONGRELS WEBSITE CONNECTION",bg=BG,fg=ACCENT,
                 font=("Segoe UI",16,"bold")).pack(anchor="w",padx=15,pady=12)
        tk.Label(self.window,text="Use a separately issued owner-bound Scout token. Identity checks are read-only. "
                 "Reporting requires explicit handoff in a reporting-capable build. No EDMC credential import.",
                 bg=BG,fg=TEXT,wraplength=580,justify="left").pack(anchor="w",padx=15)
        ttk.Button(self.window,style="Scout.TButton",text="Open Scout Token Management (website)",
                   command=lambda: webbrowser.open("https://mongrels-squadron.pages.dev/wolf-bgs/")).pack(anchor="w",padx=15,pady=(8,0))
        ttk.Label(self.window,style="Scout.Dialog.TLabel",text="Wolf BGS Control → Scout Network. Leadership: issue a separate token bound to your commander.",
                  wraplength=580,justify="left").pack(anchor="w",padx=15,pady=(3,0))
        self.entry=ttk.Entry(self.window,style="Scout.Dialog.TEntry",width=64,show="*")
        self.entry.pack(fill="x",padx=15,pady=12)
        self.status=tk.StringVar(value="Enter the website Scout token, or load your saved credential. This is not your Raven API key.")
        tk.Label(self.window,textvariable=self.status,bg=BG,fg=TEXT,wraplength=580,
                 justify="left").pack(anchor="w",padx=15,pady=8)
        self.buttons=[]
        from live_reporting import LIVE_RELEASE_ENABLED
        self.reporting_available=LIVE_RELEASE_ENABLED
        self.reporting_status=tk.StringVar(value=getattr(app,"reporting_message","Reporting disabled"))
        tk.Label(self.window,textvariable=self.reporting_status,bg=BG,fg=ACCENT,
                 wraplength=580,justify="left").pack(anchor="w",padx=15,pady=5)
        if self.reporting_available:
            self.share_telemetry=tk.BooleanVar(value=False)
            ttk.Checkbutton(self.window,style="Scout.Dialog.TCheckbutton",text="Share current ship data for Route Director (owner only)",
                variable=self.share_telemetry).pack(anchor="w",padx=15)
            controls=ttk.Frame(self.window,style="Scout.Dialog.TFrame")
            controls.pack(anchor="w",padx=15,pady=5)
            ttk.Button(controls,style="Scout.TButton",text="Start independent reporting",command=self.start_reporting).pack(side="left")
            ttk.Button(controls,style="Scout.TButton",text="Stop reporting",command=self.stop_reporting).pack(side="left",padx=6)
        actions=ttk.Frame(self.window,style="Scout.Dialog.TFrame")
        actions.pack(fill="x",padx=15,pady=5)
        for col in range(2):
            actions.columnconfigure(col,weight=1)
        for index,(name,action) in enumerate((("Check website identity",self.check),("Load saved credential",self.load),
                            ("Save verified credential",self.save),("Remove saved credential",self.remove),
                            ("Refresh squadron data (manual)",self.refresh_feed),("Review outstanding reports",self.show_report_review))):
            button=ttk.Button(actions,style="Scout.TButton",text=name,command=action)
            button.grid(row=index//2,column=index%2,sticky="ew",padx=3,pady=3)
            self.buttons.append(button)
        self.section=tk.StringVar(value=SECTIONS[0])
        selector=ttk.Combobox(self.window,style="Scout.Dialog.TCombobox",textvariable=self.section,values=SECTIONS,state="readonly")
        selector.pack(anchor="w",padx=15,pady=(8,3))
        selector.bind("<<ComboboxSelected>>",lambda _:self.render_feed())
        self.output=tk.Text(self.window,height=12,wrap="word",bg=PANEL,fg=TEXT,state="disabled",relief="flat",padx=10,pady=8,highlightthickness=1,highlightbackground=BORDER)
        self.output.pack(fill="both",expand=True,padx=15,pady=(0,12))
        self.entry.bind("<KeyRelease>",lambda _:self.clear_verified())
        self.feed_after=self.window.after(1000,self.guard_feed)

    def show_report_review(self):
        from report_review_ui import ReportReviewDialog
        if self.review_dialog is not None and not self.review_dialog.closed:
            self.review_dialog.window.lift()
            return
        self.review_dialog=ReportReviewDialog(self.app)

    def start_reporting(self):
        if not self.reporting_available or self.closed or self.future is not None:
            return
        if not self.verified():
            self.status.set("Check website identity before starting independent reporting.")
            return
        if not messagebox.askyesno("Transfer reporting to Mongrel Scout",
            "Before continuing, close EDMC Scout, confirm its outgoing reports have finished, "
            "revoke its old Scout credential and use a separate standalone credential. "
            "Scout will capture new events and resume only definitely unsent reports belonging to this account. "
            "Uncertain submissions require review. Confirm that these handoff steps are complete.",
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
        self.render_feed()

    def load(self):
        self.clear_verified()
        token,state=self.store.load()
        self.entry.delete(0,"end")
        if token:
            self.entry.insert(0,token)
        self.status.set("Protected credential loaded. Check identity before use." if token else "Credential storage: "+state)

    def check(self):
        if self.closed or self.future is not None:
            return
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
                self.checked_at=self.feed_at
                self.status.set("Squadron snapshot retrieved. Reporting disabled; expires after two minutes.")
            else:
                self.clear_verified()
                self.status.set(MESSAGES.get(verification.get("status"),"Squadron feed unavailable or scope changed.")+" · Reporting disabled.")
            self.render_feed()
        else:
            matched=associate(verification,scope[1] if scope is not None and scope==self.pending_scope else None)
            state=matched["status"]
            if state=="commander_matched":
                self.checked_token=self.pending_token
                self.checked_scope=scope
                self.checked_at=monotonic()
            self.status.set(MESSAGES.get(state,"Identity unavailable.")+" · Reporting disabled.")
        self.pending_token=self.pending_scope=self.pending_kind=None
        for button in self.buttons:
            button.configure(state="normal")
        self.entry.configure(state="normal")

    def verified(self):
        return (self.checked_token is not None and self.checked_token==self.entry.get()
                and self.checked_scope is not None and self.scope()==self.checked_scope
                and self.checked_at is not None and monotonic()-self.checked_at<=300)

    def refresh_feed(self):
        if self.closed or self.future is not None:
            return
        if not self.verified():
            self.clear_verified()
            self.status.set("Check website identity before retrieving squadron data.")
            return
        self.feed=self.feed_at=None
        self.render_feed()
        self.pending_token=self.checked_token
        self.pending_scope=self.checked_scope
        self.pending_kind="feed"
        for button in self.buttons:
            button.configure(state="disabled")
        self.entry.configure(state="disabled")
        self.status.set("Checking identity and retrieving squadron snapshot…")
        self.future=self.worker.submit(fetch_feed,self.pending_token,self.pending_scope[1])
        self.after_id=self.window.after(100,self.poll)

    def render_feed(self):
        self.output.configure(state="normal")
        self.output.delete("1.0","end")
        if self.feed is not None:
            self.output.insert("1.0","\n".join(lines(self.feed,self.section.get())))
        self.output.configure(state="disabled")

    def guard_feed(self):
        if self.closed:
            return
        self.reporting_status.set(getattr(self.app,"reporting_message","Reporting disabled"))
        if self.future is None and self.checked_token is not None and not self.verified():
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
        self.status.set("Saved using Windows current-user protection. Recheck identity after restart.")

    def remove(self):
        if getattr(self.app,"reporting_owned",False) or getattr(self.app,"reporting_action",None) is not None:
            self.status.set("Stop reporting before removing the credential.")
            return
        if not messagebox.askyesno("Remove local credential","Remove the saved standalone token from this PC? Website revocation is separate.",parent=self.window):
            return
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
