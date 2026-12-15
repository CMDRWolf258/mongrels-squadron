"""One-click approved development update with verified installer handoff."""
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
        button.configure(state="disabled")
        text.set("Downloading and verifying the update… Scout will restart automatically.")
        phase="download"
        future=executor.submit(updater.download,offer,app.preferences_root/"updates")
        window.after(150,poll)

    def apply():
        nonlocal staged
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
                text.set("Development build "+str(offer["sequence"])+" is available.\nUnsigned, checksum-verified development update. Scout will restart; EDMC and HUD remain unchanged.")
                button.configure(text="Update and restart",command=download,state="normal")
        else:
            staged=result
            text.set("Package verified. Installing update…")
            apply()

    button=ttk.Button(window,text="Update and restart",state="disabled")
    button.pack(pady=6)
    ttk.Button(window,text="Close",command=close).pack(pady=6)
    window.protocol("WM_DELETE_WINDOW",close)
    window.after(150,poll)
