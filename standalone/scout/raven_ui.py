"""Local Raven key setup and explicit guarded writer handoff."""
import tkinter as tk
from tkinter import ttk,messagebox
from website_credentials import RavenCredentialStore
from raven_runtime import RAVEN_WRITE_RELEASE_ENABLED

class RavenDialog:
    def __init__(self,app):
        self.app=app
        self.store=RavenCredentialStore(app.preferences_root)
        self.closed=False
        self.window=tk.Toplevel(app.root)
        if getattr(app,"deck_hidden",False):
            self.window.withdraw()
        from command_ui import style_dialog
        style_dialog(self.window)
        from command_theme import BG,PANEL,BORDER,ACCENT,TEXT,MUTED
        self.window.title("Mongrel Scout | Raven credentials")
        self.window.geometry("680x470")
        self.window.minsize(620,420)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        tk.Label(self.window,text="MONGREL SCOUT  //  CONNECTIONS",bg=BG,fg=ACCENT,font=("Segoe UI",9,"bold")).pack(anchor="w",padx=20,pady=(17,4))
        tk.Label(self.window,text="Raven Colonial",bg=BG,fg=TEXT,font=("Segoe UI",22,"bold")).pack(anchor="w",padx=20,pady=(0,10))
        credential=tk.Frame(self.window,bg=PANEL,highlightbackground=BORDER,highlightthickness=1,padx=14,pady=12)
        credential.pack(fill="x",padx=20,pady=(0,10))
        tk.Label(credential,text="DELIVERY API KEY",bg=PANEL,fg=ACCENT,font=("Segoe UI",9,"bold")).pack(anchor="w")
        tk.Label(credential,text="Reading project requirements does not require a key. Save your own key only for delivery reporting. Saving does not verify ownership or enable submissions.",
                 bg=PANEL,fg=MUTED,wraplength=570,justify="left").pack(anchor="w",pady=(3,8))
        self.entry=ttk.Entry(credential,style="Scout.Dialog.TEntry",width=60,show="*")
        self.entry.pack(fill="x")
        self.status=tk.StringVar(value="Enter a key or load your saved credential.")
        tk.Label(credential,textvariable=self.status,bg=PANEL,fg=TEXT,wraplength=570,justify="left").pack(anchor="w",pady=8)
        controls=ttk.Frame(credential,style="Scout.Card.TFrame")
        controls.pack(fill="x")
        for idx,(label,action) in enumerate((("Save key",self.save),("Load saved key",self.load),("Remove key",self.remove))):
            controls.columnconfigure(idx,weight=1)
            ttk.Button(controls,style="Scout.Primary.TButton" if idx==0 else "Scout.TButton",text=label,command=action).grid(row=0,column=idx,sticky="ew",padx=2)
        report=tk.Frame(self.window,bg=PANEL,highlightbackground=BORDER,highlightthickness=1,padx=14,pady=12)
        report.pack(fill="x",padx=20,pady=(0,16))
        tk.Label(report,text="RAVEN DELIVERY REPORTING",bg=PANEL,fg=ACCENT,font=("Segoe UI",9,"bold")).pack(anchor="w")
        if RAVEN_WRITE_RELEASE_ENABLED:
            tk.Label(report,text="Confirm the handoff once. Clean Elite restarts, normal Scout exits and verified updates can restore healthy, drained reporting automatically; stopping or delivery review keeps it paused.",bg=PANEL,fg=MUTED,wraplength=570,justify="left").pack(anchor="w",pady=(3,8))
            row=ttk.Frame(report,style="Scout.Card.TFrame")
            row.pack(fill="x")
            ttk.Button(row,style="Scout.TButton",text="Start Raven reporting",command=self.start).pack(side="left")
            ttk.Button(row,style="Scout.TButton",text="Stop and drain Raven reporting",command=self.stop).pack(side="left",padx=6)
        else:
            tk.Label(report,text="Delivery reporting is disabled in this build.",bg=PANEL,fg=MUTED,wraplength=570).pack(anchor="w",pady=6)

    def writer(self):
        bridge=getattr(self.app,"hud_bridge",None)
        return bridge.raven.writer if bridge is not None and bridge.raven is not None else None

    def load(self):
        key,status=self.store.load()
        self.entry.delete(0,"end")
        if key:
            self.entry.insert(0,key)
        self.status.set("Saved key loaded." if key else "Credential storage: "+status)

    def save(self):
        if self.writer() is not None:
            self.status.set("Stop Raven reporting before replacing the key.")
            return
        try:
            self.store.save(self.entry.get())
            self.entry.delete(0,"end")
            self.status.set("Protected key saved locally. Account ownership not verified.")
        except (OSError,ValueError):
            self.status.set("Key not saved. Check key format or Windows credential protection.")

    def remove(self):
        if self.writer() is not None:
            self.status.set("Stop Raven reporting before removing the key.")
            return
        if not messagebox.askyesno("Remove saved Raven key","Remove this local protected key? Your Raven account is unchanged.",parent=self.window):
            return
        try:
            self.store.remove()
            self.entry.delete(0,"end")
            self.status.set("Local Raven key removed.")
        except OSError:
            self.status.set("Credential could not be removed.")

    def start(self):
        bridge=getattr(self.app,"hud_bridge",None)
        if not RAVEN_WRITE_RELEASE_ENABLED or bridge is None:
            self.status.set("Connect HUD and use a reporting-enabled build first.")
            return
        key,state=self.store.load()
        if state!="loaded" or not key:
            self.status.set("Save your Raven key first.")
            return
        if not messagebox.askyesno("Transfer Raven delivery reporting",
                "Confirm EDMC Raven reporting is stopped and drained, this key belongs to the observed commander, "
                "and previous uncertain deliveries have been reviewed. Only new observations will be sent.",
                parent=self.window):
            return
        from update_ui import cancel_resume
        if not cancel_resume(self.app,"raven"):
            self.status.set("Could not clear the saved update restore receipt; check local storage.")
            return
        try:
            bridge.activate_raven_reporting(key,confirmed=True)
            self.app.raven_restore_status=None
            self.status.set("Raven reporting armed. Healthy, drained reporting can resume after a verified game restart, normal exit or update. Server acceptance is not yet verified.")
        except (ValueError,PermissionError):
            self.status.set("Raven reporting could not start. Check the current journal and handoff.")
        finally:
            self.entry.delete(0,"end")

    def stop(self):
        # A manual stop also cancels a not-yet-qualified update restoration.
        from update_ui import cancel_resume
        cancelled=cancel_resume(self.app,"raven")
        bridge=getattr(self.app,"hud_bridge",None)
        if bridge is not None:
            bridge.stop_raven_reporting()
        self.app.raven_restore_status=None if cancelled else "storage_failed"
        self.status.set("Raven reporting stopped and drained. Review any uncertain deliveries before changing owners." if cancelled
                        else "Raven stopped, but the update receipt could not be removed. Check local storage before restarting.")

    def close(self):
        if not self.closed:
            self.closed=True
            self.entry.delete(0,"end")
            self.window.destroy()
