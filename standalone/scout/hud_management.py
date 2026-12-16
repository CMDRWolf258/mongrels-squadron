"""Native UI owns trusted executable selection and explicit HUD launch.

The renderer requests only that this dialog open. It never supplies paths,
starts a process directly, changes reporting ownership or stops applications.
"""
from pathlib import Path
import os
import sys
import subprocess
from threading import Thread
from queue import Queue,Empty

def launcher_script():
    if getattr(sys,"frozen",False):
        return Path(__file__).with_name("Start-Mongrel.ps1")
    return Path(__file__).resolve().parents[2]/"scripts"/"Start-Mongrel.ps1"

def trusted_path(value,name):
    path=Path(value)
    if not path.is_absolute() or path.name.casefold()!=name.casefold() or not path.is_file():
        raise ValueError("Select the trusted installed "+name)
    if path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&0x400:
        raise ValueError("Linked executable paths are not supported")
    return path.resolve(strict=True)

def launch_command(hud,*,scout=None,script=None,system_root=None):
    """No shell, arbitrary arguments, or execution-policy override."""
    scout=trusted_path(scout or sys.executable,"MongrelScout.exe")
    hud=trusted_path(hud,"MongrelHUD.exe")
    script=Path(script or launcher_script()).resolve(strict=True)
    if not script.is_file() or script.name!="Start-Mongrel.ps1":
        raise ValueError("HUD launcher resource unavailable")
    base=Path(system_root or os.environ.get("SystemRoot","C:/Windows"))
    powershell=base/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    if not powershell.is_file(): raise ValueError("Windows PowerShell unavailable")
    return [str(powershell),"-NoProfile","-NonInteractive","-File",str(script),
            "-ScoutExe",str(scout),"-HudExe",str(hud),"-HudOnly"]

def launch_hud(path):
    if os.name!="nt" or not getattr(sys,"frozen",False):
        raise RuntimeError("HUD management requires installed Windows Scout")
    command=launch_command(path)
    env=os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    # A frozen parent may set its own DLL search directory. PowerShell and
    # the independently packaged HUD must not use the Scout private runtime.
    import ctypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.SetDllDirectoryW.argtypes=[ctypes.c_wchar_p]
    kernel.SetDllDirectoryW.restype=ctypes.c_int
    # Restore immediately after process creation, not after its entire run.
    # The native loader setting is process-wide; do not load further modules
    # inside this short window.
    if not kernel.SetDllDirectoryW(None): raise OSError("Could not isolate child DLL search")
    try:
        proc=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,env=env,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    finally:
        kernel.SetDllDirectoryW(str(sys._MEIPASS))
    try:
        raw,_=proc.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        return "Launcher timed out. Inspect running apps before retrying."
    lines=raw.decode("utf-8",errors="replace").splitlines()
    if proc.returncode!=0:
        # Known conflict messages only; avoid exposing arbitrary process output.
        known=("EDMC is running","unverified owner","unverified Mongrel",
            "HUD-only mode requires","Another Mongrel launcher","Linked executable")
        for line in lines:
            if any(token in line for token in known):
                return "Launch blocked: "+line.strip()[:220]
        return "Launch blocked. Verify trusted executable, Windows PowerShell policy and existing processes."
    if "Started MongrelHUD.exe" in lines:
        return "HUD launch requested. Verify its Scout connection."
    if "Reusing MongrelHUD.exe" in lines:
        return "HUD already running. Verify its Scout connection."
    return "Launcher returned. Verify HUD status before retrying."

class HudManagement:
    def __init__(self,app):
        import tkinter as tk
        from tkinter import ttk,filedialog,messagebox
        from command_theme import BG,TEXT,MUTED
        from lifecycle import load_hud_executable,save_hud_executable
        self.app=app
        self.window=tk.Toplevel(app.root)
        self.window.title("Mongrel HUD · application management")
        self.window.configure(bg=BG)
        self.window.geometry("540x255")
        self.window.transient(app.root)
        self.window.protocol("WM_DELETE_WINDOW",self.close)
        self.closed=False
        self.busy=False
        self.results=Queue()
        self.path=tk.StringVar(master=self.window,value=load_hud_executable(app.preferences_root) or "")
        self.status=tk.StringVar(master=self.window,value="Choose the existing installed HUD. No reporting or update changes.")
        tk.Label(self.window,text="MONGREL HUD MANAGEMENT",bg=BG,fg=TEXT,font=("Segoe UI",13,"bold")).pack(anchor="w",padx=14,pady=(12,4))
        tk.Label(self.window,textvariable=self.path,bg=BG,fg=MUTED,wraplength=500,justify="left").pack(anchor="w",padx=14)
        def choose():
            selected=filedialog.askopenfilename(parent=self.window,title="Select trusted installed MongrelHUD.exe",
                filetypes=[("Mongrel HUD","MongrelHUD.exe")])
            if not selected: return
            try:
                resolved=trusted_path(selected,"MongrelHUD.exe")
                save_hud_executable(app.preferences_root,str(resolved))
                self.path.set(str(resolved))
                self.status.set("HUD path saved. Launch remains explicit.")
            except (OSError,ValueError):
                self.status.set("Path not saved. Select the existing trusted HUD executable.")
        self.choose=ttk.Button(self.window,text="Choose HUD executable",command=choose)
        self.choose.pack(anchor="w",padx=14,pady=5)
        def confirm():
            if self.busy: return
            path=self.path.get()
            if not path:
                self.status.set("Choose HUD first.");return
            if not messagebox.askyesno("Launch Mongrel HUD","Start or reuse the selected HUD? EDMC and unknown port owners block launch. This does not activate reporting.",parent=self.window):
                return
            self.busy=True
            self.choose.configure(state="disabled")
            self.launch.configure(state="disabled")
            self.status.set("Checking local processes and ports…")
            def worker():
                try: result=launch_hud(path)
                except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                    result="HUD launch unavailable. Use the existing HUD shortcut or check the selected path."
                self.results.put(result)
            Thread(target=worker,daemon=True,name="ScoutHudLaunch").start()
            self.poll()
        self.launch=ttk.Button(self.window,text="Start / reuse HUD",command=confirm)
        self.launch.pack(anchor="w",padx=14,pady=5)
        tk.Label(self.window,textvariable=self.status,bg=BG,fg=TEXT,wraplength=500,justify="left").pack(anchor="w",padx=14,pady=4)

    def poll(self):
        if self.closed: return
        try: result=self.results.get_nowait()
        except Empty:
            self.window.after(150,self.poll)
            return
        self.busy=False
        self.status.set(result)
        self.choose.configure(state="normal")
        self.launch.configure(state="normal")

    def close(self):
        if self.busy:
            self.status.set("Launch request in progress; wait for its result.")
            return
        self.closed=True
        self.window.destroy()
