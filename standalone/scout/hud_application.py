"""Native, explicit installed HUD launch; no reporting or bridge authority."""
from pathlib import Path
import base64
import os
import subprocess
import sys
import time

STATUS_MESSAGES={
    "idle":"Ready for explicit launch / reuse",
    "unavailable":"Packaged Windows launcher unavailable",
    "selecting":"Choose a trusted installed HUD in the native window",
    "launching":"Checking process and port ownership…",
    "requested":"Launch or reuse requested; verify HUD is running",
    "awaiting_confirmation":"Launch or reuse requested; waiting for Advanced HUD confirmation…",
    "responding":"Advanced HUD management is responding",
    "unconfirmed":"Launch requested; no HUD management response yet. Check the HUD before retrying.",
    "waiting_busy":"Waiting for another HUD launch or update to finish…",
    "blocked_busy":"HUD launcher or updater is still busy; retry when it finishes",
    "blocked":"Launch not confirmed; inspect the HUD installation and retry",
    "blocked_edmc":"EDMC is running; close it after completing the reporting handoff",
    "blocked_port":"A local port has an unverified owner; no application was displaced",
    "blocked_conflict":"Another HUD or update operation is running; close it or wait",
    "blocked_scout":"The requesting Scout is no longer verified; restart Scout and retry",
    "uncertain":"Launch timed out; inspect running applications before retrying",
}

def launcher_path():
    return Path(__file__).with_name("Start-Mongrel.ps1")

def available():
    return sys.platform=="win32" and bool(getattr(sys,"frozen",False)) and launcher_path().is_file()

def advanced_launcher():
    # The official per-user installation has a fixed shortcut target. Never
    # execute arbitrary paths received from the browser or scan other drives.
    root=os.environ.get("LOCALAPPDATA")
    if not root:
        return None
    path=Path(root)/"MongrelHUD-Advanced"/"MongrelHUDAdvanced.exe"
    return path if os.path.lexists(path) else None

def launch_channel():
    return "advanced" if advanced_launcher() is not None else "stable"

EXIT_STATUS={0:"requested",2:"blocked_edmc",3:"blocked_port",4:"blocked_conflict",5:"blocked_scout",6:"blocked_busy"}
STARTUP_RETRY_SECONDS=90
STARTUP_RETRY_DELAY_MS=5000
MANAGEMENT_CONFIRM_SECONDS=30


def command_for(powershell,script,scout,hud,pid,*,advanced=False):
    # The script is bundled trusted code. User paths are data in environment
    # variables, never interpolated into PowerShell source or shell arguments.
    env=os.environ.copy()
    env.update(MONGREL_SUITE_SCOUT_EXE=str(scout),MONGREL_SUITE_HUD_EXE=str(hud),
               MONGREL_SUITE_SCOUT_PID=str(pid),PYINSTALLER_RESET_ENVIRONMENT="1")
    command=("$ErrorActionPreference='Stop'; try { & {\n"+script+
             "\n} -ScoutExe $env:MONGREL_SUITE_SCOUT_EXE -HudExe $env:MONGREL_SUITE_HUD_EXE"
             " -HudOnly -ScoutPid ([int]$env:MONGREL_SUITE_SCOUT_PID)"+
             (" -AdvancedHud" if advanced else "")+
             "; exit 0 } catch { $m=$_.Exception.Message;"
             " if ($m -like '*EDMC is running*') { exit 2 }"
             " if ($m -like '*unverified owner*') { exit 3 }"
             " if ($m -eq 'Another Mongrel launcher is already running.'"
             " -or $m -eq 'An Advanced HUD launcher, updater or renderer is busy. Wait or close it before retrying.'"
             " -or $m -eq 'Advanced HUD installation changed during launch. Try again.') { exit 6 }"
             " if ($m -like '*is running*' -or $m -like '*is busy*' -or $m -like '*already running*') { exit 4 }"
             " if ($m -like '*requesting Scout*') { exit 5 }; exit 1 }")
    encoded=base64.b64encode(command.encode("utf-16-le")).decode("ascii")
    return [str(powershell),"-NoProfile","-NonInteractive","-EncodedCommand",encoded],env

def startup_available():
    from release_policy import REPORTING_CAPABLE
    launcher=advanced_launcher()
    return REPORTING_CAPABLE is True and available() and launcher is not None and launcher.is_file()


def _automatic_enabled(app):
    from lifecycle import load_hud_startup
    return not app.closed and startup_available() and load_hud_startup(app.preferences_root)


def schedule_startup(app):
    """One bounded, opt-in startup handoff; no stable picker or writer changes."""
    if not _automatic_enabled(app) or getattr(app,"_hud_startup_scheduled",False) is True:
        return False
    app._hud_startup_scheduled=True
    def launch():
        if _automatic_enabled(app) and getattr(app,"_hud_launch_status","idle")=="idle":
            request_launch(app,automatic=True)
    app.root.after(1000,launch)
    return True


def observed_launch_status(app):
    """Report the local HUD management heartbeat, not process/bridge authority."""
    if not available():
        return "unavailable"
    status=getattr(app,"_hud_launch_status","idle")
    if launch_channel()=="advanced" and status in ("idle","requested"):
        from hud_desktop import status_at,management_root
        if status_at(management_root(),time.time()) is not None:
            return "responding"
        started=getattr(app,"_hud_launch_requested_at",None)
        if status=="requested" and type(started) in (int,float):
            return "unconfirmed" if time.monotonic()-started>=MANAGEMENT_CONFIRM_SECONDS else "awaiting_confirmation"
    return status


def request_launch(app,*,automatic=False):
    from tkinter import filedialog,messagebox
    if app.closed or not available() or getattr(app,"_hud_launch_status","idle") in ("selecting","launching"):
        return False
    if automatic and not _automatic_enabled(app):
        return False
    app._hud_launch_status="selecting"
    try:
        hud=advanced_launcher()
        advanced=hud is not None
        if advanced:
            # The user's click is the explicit launch request. The bundled
            # coordinator validates the standard path and active process,
            # then invokes the official launcher with its own package checks.
            # A damaged advanced installation is not a silent stable fallback.
            if not hud.is_file():
                app._hud_launch_status="blocked"
                return False
        else:
            if automatic:
                app._hud_launch_status="idle"
                return False
            app.show_window()
            selected=filedialog.askopenfilename(parent=app.root,title="Select your trusted installed MongrelHUD.exe",
                                               filetypes=[("Mongrel HUD","MongrelHUD.exe"),("Executable","*.exe")])
            if not selected or app.closed:
                app._hud_launch_status="idle"
                return False
            hud=Path(selected)
            if hud.name.casefold()!="mongrelhud.exe" or not hud.is_file():
                app._hud_launch_status="blocked"
                messagebox.showwarning("HUD application","Select the existing stable MongrelHUD.exe.",parent=app.root)
                return False
            if not messagebox.askyesno("HUD application","Launch or reuse this trusted installed HUD?\n"+str(hud)+
                    "\n\nEDMC and other HUD instances must be closed. Reporting and HUD data connection are unchanged.",
                    parent=app.root) or app.closed:
                app._hud_launch_status="idle"
                return False
        if app.closed:
            app._hud_launch_status="idle"
            return False
        # All callbacks carry the same generation. A manual request may
        # replace a pending automatic retry, but not an active coordinator.
        token=object()
        app._hud_launch_token=token
        retry_until=time.monotonic()+STARTUP_RETRY_SECONDS
        retrying=False

        def set_status(value):
            app._hud_launch_status=value
            app.settings_text.set(STATUS_MESSAGES[value])

        def active():
            return not app.closed and getattr(app,"_hud_launch_token",None) is token

        def attempt():
            nonlocal retrying
            if not active():
                return False
            if automatic and not _automatic_enabled(app):
                set_status("idle")
                return False
            if retrying and time.monotonic()>=retry_until:
                set_status("blocked_busy")
                return False
            # Recheck the installed shortcut target, and let the coordinator
            # reobserve all process/port ownership on each attempt. Never
            # retry a stable picker, foreign owner, EDMC, or unknown outcome.
            if advanced and (advanced_launcher()!=hud or not hud.is_file()):
                set_status("blocked")
                return False
            try:
                powershell=Path(os.environ["SystemRoot"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
                args,env=command_for(powershell,launcher_path().read_text(encoding="utf-8"),Path(sys.executable),hud,os.getpid(),advanced=advanced)
                process=subprocess.Popen(args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            except (OSError,KeyError,RuntimeError):
                set_status("blocked")
                return False
            set_status("launching")
            deadline=time.monotonic()+30
            if automatic:deadline=min(deadline,retry_until)

            def poll():
                nonlocal retrying
                if not active():
                    return
                code=process.poll()
                if code is not None:
                    if code==6 and automatic and _automatic_enabled(app) and time.monotonic()+STARTUP_RETRY_DELAY_MS/1000<retry_until:
                        retrying=True
                        set_status("waiting_busy")
                        app.root.after(STARTUP_RETRY_DELAY_MS,attempt)
                        return
                    if code==0:
                        app._hud_launch_requested_at=time.monotonic()
                    set_status(EXIT_STATUS.get(code,"blocked"))
                elif time.monotonic()>=deadline:
                    # Only stop our own coordinator; timeout is ambiguous
                    # and must never trigger an automatic second launch.
                    try: process.terminate()
                    except OSError: pass
                    set_status("uncertain")
                else:
                    app.root.after(250,poll)
            app.root.after(250,poll)
            return True

        return attempt()
    except (OSError,KeyError,RuntimeError):
        app._hud_launch_status="blocked"
        return False
