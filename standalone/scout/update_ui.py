"""Explicit same-channel updates, with stopped reporting before candidate install."""
from concurrent.futures import ThreadPoolExecutor
import shutil
import tkinter as tk
from tkinter import ttk,messagebox
import sys
import development_updater as updater
from app_support import build_label

def update_blocker(app):
    if not updater.REPORTING_CAPABLE:
        return None
    if (getattr(app,"reporting_owned",False) or getattr(app,"reporting_action",None) is not None
            or getattr(getattr(app,"reporting",None),"capture",None) is not None):
        return "Stop and drain website reporting before updating."
    bridge=getattr(app,"hud_bridge",None)
    if getattr(getattr(bridge,"raven",None),"writer",None) is not None:
        return "Stop and drain Raven reporting before updating."
    for attr in ("website_dialog","raven_dialog"):
        dialog=getattr(app,attr,None)
        if dialog is not None and not dialog.closed:
            return "Close credential and report review windows before updating."
    if getattr(app,"surveyor_action",None) is not None:
        return "Allow the current Surveyor operation to finish before updating."
    return None

def show(app):
    channel="reporting candidate" if updater.REPORTING_CAPABLE else "development"
    if not getattr(sys,"frozen",False) or updater.BUILD_SEQUENCE<=0:
        messagebox.showinfo("Scout updates","Install a stamped "+channel+" release to enable update checks.",parent=app.root)
        return
    if app.update_window is not None:
        app.update_window.lift()
        return
    window=tk.Toplevel(app.root)
    app.update_window=window
    from command_ui import style_dialog
    style_dialog(window)
    window.title("Mongrel Scout "+channel+" updates")
    ttk.Label(window,text="Installed: "+build_label(),style="Scout.Dialog.TLabel").pack(anchor="w",padx=20,pady=(12,0))
    text=tk.StringVar(value="Checking official "+channel+" releases…")
    ttk.Label(window,textvariable=text,style="Scout.Dialog.TLabel",wraplength=440,justify="left").pack(padx=20,pady=20)
    executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutUpdate")
    future=executor.submit(updater.check)
    phase="check"
    offer=None
    staged=None

    def close():
        nonlocal staged
        if not future.done():
            text.set("Update operation in progress.")
            return
        if staged is not None:
            shutil.rmtree(staged.parent,ignore_errors=True)
            staged=None
        executor.shutdown(wait=False,cancel_futures=True)
        app.update_window=None
        window.destroy()

    def download():
        nonlocal phase,future
        blocker=update_blocker(app)
        if blocker:
            text.set(blocker+" Then select Update and restart again.")
            return
        button.configure(state="disabled")
        text.set("Downloading and verifying the update…")
        phase="download"
        future=executor.submit(updater.download,offer,app.preferences_root/"updates")
        window.after(150,poll)

    def apply():
        nonlocal staged
        if staged is None:
            return
        blocker=update_blocker(app)
        if blocker:
            text.set(blocker+" Package is verified; select Install and restart when ready.")
            button.configure(text="Install and restart",command=apply,state="normal")
            return
        app.pending_update_setup=staged
        staged=None
        close()
        app.close()

    def poll():
        nonlocal offer,staged
        if not future.done():
            window.after(150,poll)
            return
        try:
            result=future.result()
        except Exception:
            text.set("Update check or download failed. Current installation unchanged.")
            if phase=="download" and offer is not None:
                button.configure(text="Retry download",command=download,state="normal")
            return
        if phase=="check":
            offer=result
            if offer is None:
                text.set("No newer verified "+channel+" build found.")
            else:
                note=("Stop website and Raven reporting first. After restart, reporting requires a new explicit handoff."
                      if updater.REPORTING_CAPABLE else "EDMC and HUD remain unchanged.")
                text.set(channel.capitalize()+" build "+str(offer["sequence"])+" · "+offer["commit"][:12]+" is available.\nUnsigned, checksum-verified update. "+note)
                button.configure(text="Update and restart",command=download,state="normal")
        else:
            staged=result
            text.set("Package verified. Installing update…")
            apply()

    button=ttk.Button(window,text="Update and restart",style="Scout.TButton",state="disabled")
    button.pack(pady=6)
    ttk.Button(window,text="Close",style="Scout.TButton",command=close).pack(pady=6)
    window.protocol("WM_DELETE_WINDOW",close)
    window.after(150,poll)
