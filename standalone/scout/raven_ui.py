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
        from command_ui import style_dialog
        style_dialog(self.window)
        self.window.title("Mongrel Scout — Raven connection")
        self.window.geometry("660x430")
        self.window.minsize(620,400)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        ttk.Label(self.window,style="Scout.Dialog.TLabel",text="Raven Colonial",font=("Segoe UI",16,"bold")).pack(anchor="w",padx=16,pady=10)
        ttk.Label(self.window,style="Scout.Dialog.TLabel",text="Construction requirements can be read without a key. Save your own Raven API key for delivery reporting. "
                  "It is encrypted for this Windows user and never imported from EDMC. Saving does not verify account ownership or enable submissions.",
                  wraplength=570,justify="left").pack(anchor="w",padx=16)
        self.entry=ttk.Entry(self.window,style="Scout.Dialog.TEntry",width=60,show="*")
        self.entry.pack(fill="x",padx=16,pady=12)
        self.status=tk.StringVar(value="Credential not checked.")
        ttk.Label(self.window,style="Scout.Dialog.TLabel",textvariable=self.status,wraplength=570).pack(anchor="w",padx=16)
        controls=ttk.Frame(self.window,style="Scout.Dialog.TFrame")
        controls.pack(anchor="w",padx=16,pady=8)
        for label,action in (("Load saved key",self.load),("Save key",self.save),("Remove key",self.remove)):
            ttk.Button(controls,style="Scout.TButton",text=label,command=action).pack(side="left",padx=(0,5))
        if RAVEN_WRITE_RELEASE_ENABLED:
            ttk.Button(self.window,style="Scout.TButton",text="Start Raven reporting",command=self.start).pack(anchor="w",padx=16,pady=4)
            ttk.Button(self.window,style="Scout.TButton",text="Stop and drain Raven reporting",command=self.stop).pack(anchor="w",padx=16,pady=4)
        else:
            ttk.Label(self.window,style="Scout.Dialog.TLabel",text="Delivery reporting is disabled in this build.",wraplength=570).pack(anchor="w",padx=16,pady=10)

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
        try:
            bridge.activate_raven_reporting(key,confirmed=True)
            self.status.set("Raven reporting armed for the current session. Server acceptance is not yet verified.")
        except (ValueError,PermissionError):
            self.status.set("Raven reporting could not start. Check the current journal and handoff.")
        finally:
            self.entry.delete(0,"end")

    def stop(self):
        bridge=getattr(self.app,"hud_bridge",None)
        if bridge is not None:
            bridge.stop_raven_reporting()
        self.status.set("Raven reporting stopped and drained. Review any uncertain deliveries before changing owners.")

    def close(self):
        if not self.closed:
            self.closed=True
            self.entry.delete(0,"end")
            self.window.destroy()
