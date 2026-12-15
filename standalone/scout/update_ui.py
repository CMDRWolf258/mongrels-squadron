"""Explicit async update check, download and installer handoff."""
from concurrent.futures import ThreadPoolExecutor
import shutil
import tkinter as tk
from tkinter import ttk,messagebox
import sys
import development_updater as updater

def show(app):
    if not getattr(sys,"frozen",False) or updater.BUILD_SEQUENCE<=0:
        messagebox.showinfo("Scout updates","Install a stamped development release to enable update checks.",parent=app.root)
        return
    if app.update_window is not None:
        app.update_window.lift()
        return
    window=tk.Toplevel(app.root)
    app.update_window=window
    window.title("Mongrel Scout development updates")
    text=tk.StringVar(value="Checking official development releases…")
    ttk.Label(window,textvariable=text,wraplength=420).pack(padx=20,pady=20)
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
        if not messagebox.askyesno("Scout update","Download the unsigned, checksum-verified development build?",parent=window):
            return
        button.configure(state="disabled")
        text.set("Downloading and verifying the package…")
        phase="download"
        future=executor.submit(updater.download,offer,app.preferences_root/"updates")
        window.after(150,poll)

    def apply():
        nonlocal staged
        if not messagebox.askyesno("Scout update","Exit standalone Scout and open the verified installer? EDMC and HUD stay running.",parent=window):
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
            return
        if phase=="check":
            offer=result
            if offer is None:
                text.set("No newer verified development build found.")
            else:
                text.set("Development build "+str(offer["sequence"])+" is available.")
                button.configure(text="Download update",command=download,state="normal")
        else:
            staged=result
            text.set("Package verified. Scout must exit before Setup replaces the executable.")
            button.configure(text="Install update",command=apply,state="normal")

    button=ttk.Button(window,text="Download update",state="disabled")
    button.pack(pady=6)
    ttk.Button(window,text="Close",command=close).pack(pady=6)
    window.protocol("WM_DELETE_WINDOW",close)
    window.after(150,poll)
