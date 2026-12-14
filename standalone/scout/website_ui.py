"""Explicit desktop-only authentication check; no startup requests."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import tkinter as tk
from tkinter import ttk,messagebox

from website_credentials import CredentialStore
from website_identity import check_identity,journal_identity,associate,valid_token

BG="#091017"
TEXT="#d9edf5"
ACCENT="#56d7ef"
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
        self.checked_token=None
        self.checked_scope=None
        self.window=tk.Toplevel(app.root)
        self.window.title("Mongrel Scout — website identity")
        self.window.geometry("630x410")
        self.window.configure(bg=BG)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        tk.Label(self.window,text="MONGRELS WEBSITE CONNECTION",bg=BG,fg=ACCENT,
                 font=("Segoe UI",16,"bold")).pack(anchor="w",padx=15,pady=12)
        tk.Label(self.window,text="Read-only identity check. Use a separately issued owner-bound Scout token. "
                 "No activity reporting, no automatic website requests, no EDMC credential import.",
                 bg=BG,fg=TEXT,wraplength=580,justify="left").pack(anchor="w",padx=15)
        self.entry=ttk.Entry(self.window,width=64,show="*")
        self.entry.pack(anchor="w",padx=15,pady=12)
        self.status=tk.StringVar(value="Enter a token or explicitly load the saved protected credential.")
        tk.Label(self.window,textvariable=self.status,bg=BG,fg=TEXT,wraplength=580,
                 justify="left").pack(anchor="w",padx=15,pady=8)
        self.buttons=[]
        for name,action in (("Check website identity",self.check),("Load saved credential",self.load),
                            ("Save verified credential",self.save),("Remove saved credential",self.remove)):
            button=ttk.Button(self.window,text=name,command=action)
            button.pack(anchor="w",padx=15,pady=3)
            self.buttons.append(button)

    def scope(self):
        commander=journal_identity(self.app.last_snapshot)
        at=self.app.last_poll_at
        if at is None or not 0<=(datetime.now(timezone.utc)-at).total_seconds()<=5 or not commander:
            return None
        return (self.app.generation,commander)

    def clear_verified(self):
        self.checked_token=self.checked_scope=None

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
        matched=associate(verification,scope[1] if scope is not None and scope==self.pending_scope else None)
        state=matched["status"]
        if state=="commander_matched":
            self.checked_token=self.pending_token
            self.checked_scope=scope
        self.pending_token=self.pending_scope=None
        self.status.set(MESSAGES.get(state,"Identity unavailable.")+" · Reporting disabled.")
        for button in self.buttons:
            button.configure(state="normal")
        self.entry.configure(state="normal")

    def save(self):
        token=self.entry.get()
        if self.checked_token!=token or self.checked_scope is None or self.scope()!=self.checked_scope:
            self.status.set("Verify this credential against the current journal first.")
            return
        try:
            self.store.save(token)
        except (OSError,ValueError):
            self.status.set("Protected storage failed; no plaintext fallback.")
            return
        self.status.set("Saved using Windows current-user protection. Recheck identity after restart.")

    def remove(self):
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
        self.clear_verified()
        self.pending_token=None
        if self.after_id is not None:
            self.window.after_cancel(self.after_id)
        self.worker.shutdown(wait=False,cancel_futures=True)
        self.window.destroy()
