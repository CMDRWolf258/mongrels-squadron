"""Windows setup/launcher for the approved advanced HUD channel.

Qualification mode is isolated; it cannot create a public release. Normal
installation accepts only a verified offer from the official download channel.
"""
import argparse
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import zipfile
from tkinter import filedialog, messagebox

from advanced_install import (check_installed, install_archive, launch_arguments, rollback, updater_arguments,
                              validate_offer, verified_updater, HELD_SETUP_SHA256, HELD_COMMIT, HELD_SEQUENCE, valid_release, MANIFEST, MAX_MANIFEST, UPDATER, is_held_release)
from advanced_update import check, download, download_incremental
from advanced_delta import delta_offer,stage_delta
from sidecar_install import pointer,sha,REV,read_json
from advanced_runtime_terms import TERMS,accepted,record_acceptance,require_accepted,ACCEPTANCE_FILE

LAUNCHER="MongrelHUDAdvanced.exe"
PROCESS_NAMES={"mongrelhud.exe","mongrelhudcandidate.exe","mongreloverlaycandidate.exe"}

def app_root():
    if sys.platform!="win32" or not os.environ.get("LOCALAPPDATA"):
        raise RuntimeError("Windows local application data is required")
    return Path(os.environ["LOCALAPPDATA"])/"MongrelHUD-Advanced"

def installed(root):
    commit=pointer(root)["active"]
    return check_installed(root/"versions"/commit,commit) if commit else None

def current_sequence(root):
    # Read the exact held pointer as an update-selection floor only. Launch,
    # rollback and updater delegation still require an intact, non-held build.
    if pointer(root)["active"] == HELD_COMMIT:
        return HELD_SEQUENCE
    m=installed(root)
    return m["sequence"] if m else 0

def ensure_closed():
    import psutil
    for proc in psutil.process_iter(["name"]):
        try:
            if (proc.info["name"] or "").casefold() in PROCESS_NAMES:
                raise RuntimeError("Close HUD and Overlay Studio, then try again. Leave Scout running.")
        except psutil.NoSuchProcess:
            continue

@contextmanager
def operation(root):
    import msvcrt
    root.mkdir(parents=True,exist_ok=True)
    with (root/"operation.lock").open("a+b") as lock:
        if lock.tell()==0:
            lock.write(b"0"); lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            raise RuntimeError("Another advanced HUD operation is running") from exc
        try: yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)

def stage_launcher(root,*,replace_uninstalled=False):
    if not getattr(sys,"frozen",False):
        raise RuntimeError("Use the packaged Windows setup")
    target=root/LAUNCHER
    if target.exists() or target.is_symlink():
        if (not target.is_file() or target.is_symlink() or getattr(target.lstat(),"st_file_attributes",0)&0x400):
            raise ValueError("Unsafe advanced HUD launcher path")
        # A failed first install may have copied an obsolete bootstrap before
        # activation. Refresh only that inactive product-owned launcher, not
        # an existing working installation or the currently running binary.
        if (not replace_uninstalled or pointer(root)["active"] is not None
                or target.resolve()==Path(sys.executable).resolve()):
            return target
    with tempfile.TemporaryDirectory(dir=root) as d:
        staged=Path(d)/LAUNCHER
        shutil.copyfile(sys.executable,staged)
        if sha(staged)!=sha(Path(sys.executable)):
            raise RuntimeError("Launcher copy verification failed")
        staged.replace(target)
    return target

def known_bootstrap_copy(root,digest,*,qualification=False):
    """Match only a product version's recorded and actual updater bytes."""
    for folder in (root/"versions").iterdir():
        if not REV.fullmatch(folder.name) or not folder.is_dir() or folder.is_symlink() or getattr(folder.lstat(),"st_file_attributes",0)&0x400:
            continue
        try:
            m=valid_release(read_json(folder/MANIFEST,MAX_MANIFEST),qualification=qualification)
            row=m["files"].get(UPDATER)
            updater=folder/UPDATER
            if (m["commit"]==folder.name and row and row["sha256"]==digest
                    and updater.is_file() and not updater.is_symlink() and
                    not getattr(updater.lstat(),"st_file_attributes",0)&0x400
                    and updater.stat().st_size==row["size"] and sha(updater)==digest):
                return True
        except (OSError,ValueError):continue
    return False

def install_verified_launcher(root,*,replace_uninstalled=False,qualification=False):
    """Create a missing launcher or replace a recognized/known held/inactive copy.

    Source is the verified, already activated package's versioned updater,
    not whichever downloaded executable happened to run the setup. Do not
    overwrite an unrecognized or currently running file. A recognized older
    bootstrap is refreshed so its old security policy cannot remain active.
    """
    root=Path(root)
    target=root/LAUNCHER
    source=Path(verified_updater(root,qualification=qualification)[0])
    expected=sha(source)
    if expected==HELD_SETUP_SHA256:
        raise ValueError("Held updater cannot be installed as launcher")
    if target.exists() or target.is_symlink():
        if not target.is_file() or target.is_symlink() or getattr(target.lstat(),"st_file_attributes",0)&0x400:
            raise ValueError("Unsafe advanced HUD launcher path")
        existing=sha(target)
        if existing==expected:return target
        if (not replace_uninstalled and existing!=HELD_SETUP_SHA256
                and not known_bootstrap_copy(root,existing,qualification=qualification)):
            raise ValueError("Unrecognized launcher at the product path; retained unchanged")
        if target.resolve()==Path(sys.executable).resolve():
            raise RuntimeError("Close the old HUD launcher before repairing it")
    with tempfile.TemporaryDirectory(dir=root) as d:
        staged=Path(d)/LAUNCHER
        shutil.copyfile(source,staged)
        if sha(staged)!=expected:
            raise ValueError("Verified launcher copy changed")
        # Windows/Defender may refuse this replacement. Never try to bypass
        # the error, alter protections or reattempt using a different path.
        staged.replace(target)
    if sha(target)!=expected:raise ValueError("Installed launcher verification failed")
    return target

def revalidate_offer(offer,sequence,*,progress=None):
    """Fail closed if approval, digest, identity or newest-offer status changed."""
    validate_offer(offer)
    if progress:progress("Rechecking official release approval…")
    if check(sequence)!=offer:
        raise ValueError("Advanced release approval or package identity changed; check for updates again")

# WScript.Shell uses Windows' native special-folder locations, including
# redirected/OneDrive desktops. No external developer tool is required.
# Paths are passed via the environment rather than interpolated as PowerShell.
SHORTCUT_SCRIPT=r"""
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$target = $env:MONGREL_SHORTCUT_TARGET
$desktop = $env:MONGREL_SHORTCUT_DESKTOP
$programs = $env:MONGREL_SHORTCUT_PROGRAMS
if (-not $desktop) { $desktop = $shell.SpecialFolders.Item('Desktop') }
if (-not $programs) { $programs = $shell.SpecialFolders.Item('Programs') }
if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { throw 'Launcher missing' }
$folder = Join-Path $programs 'Mongrel HUD Advanced'
$specs = @(
  @{path=(Join-Path $desktop 'Mongrel HUD Advanced.lnk'); args='--launch'},
  @{path=(Join-Path $folder 'Mongrel HUD Advanced.lnk'); args='--launch'},
  @{path=(Join-Path $folder 'Check for updates.lnk'); args='--updates'}
)
# Reject an existing unrelated shortcut before writing anything.
foreach ($spec in $specs) {
  if (Test-Path -LiteralPath $spec.path) {
    $existing=$shell.CreateShortcut($spec.path)
    if ($existing.TargetPath -ne $target) { throw 'Existing shortcut targets a different application' }
  }
}
foreach ($spec in $specs) {
  [void](New-Item -ItemType Directory -Path (Split-Path -Parent $spec.path) -Force)
  $link=$shell.CreateShortcut($spec.path)
  $link.TargetPath=$target
  $link.Arguments=$spec.args
  $link.WorkingDirectory=(Split-Path -Parent $target)
  $link.Description='Mongrel HUD Advanced'
  $link.Save()
  $actual=$shell.CreateShortcut($spec.path)
  if ($actual.TargetPath -ne $target -or $actual.Arguments -ne $spec.args -or
      $actual.WorkingDirectory -ne (Split-Path -Parent $target)) { throw 'Shortcut verification failed' }
}
"""

def create_shortcuts(launcher,*,qualification_root=None):
    """Create/verify per-user Windows shortcuts; qualification stays isolated."""
    if sys.platform!="win32":raise RuntimeError("Windows shortcuts require Windows")
    env=os.environ.copy()
    env["MONGREL_SHORTCUT_TARGET"]=str(Path(launcher).resolve())
    for suffix in ("DESKTOP","PROGRAMS"):
        key="MONGREL_SHORTCUT_"+suffix
        if qualification_root is None:env.pop(key,None)
        else:env[key]=str(Path(qualification_root).resolve()/suffix.lower())
    encoded=b64encode(SHORTCUT_SCRIPT.encode("utf-16le")).decode("ascii")
    powershell=Path(os.environ["SystemRoot"])/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
    subprocess.run([str(powershell),"-NoProfile","-NonInteractive","-EncodedCommand",encoded],
        env=env,check=True,timeout=30,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)

class InstallStepError(RuntimeError):
    """Actionable, privacy-preserving setup failure for the owner."""

@contextmanager
def install_step(phase):
    try:yield
    except ValueError as error:
        raise InstallStepError("Installation failed during "+phase+" (validation failed). Existing files and settings were retained; check for updates and retry.") from error
    except OSError as error:
        # Do not show/log the user's profile path or remote response URLs.
        parts=[type(error).__name__]
        if type(getattr(error,"winerror",None)) is int:parts.append("Windows error "+str(error.winerror))
        elif type(getattr(error,"code",None)) is int:parts.append("HTTP "+str(error.code))
        elif type(error.errno) is int:parts.append("error "+str(error.errno))
        lengths=[len(v) for v in (getattr(error,"filename",None),getattr(error,"filename2",None)) if isinstance(v,str)]
        if lengths:parts.append("path length "+str(max(lengths)))
        raise InstallStepError("Installation failed during "+phase+" ("+"; ".join(parts)+"). Check for updates and retry.") from error

def fetch_update(root,offer,folder,sequence,*,progress=None):
    """Attempt the small, verified transfer and stage it before HUD shutdown.
    A skipped build, unusable patch or failed reuse goes through the full path.
    """
    if sequence and sequence != HELD_SEQUENCE and "delta" in offer:
        archive=None
        try:
            d=delta_offer(offer)
            if pointer(root)["active"]==d["baseCommit"] and d["baseSequence"]==sequence:
                archive=download_incremental(offer,folder,sequence,progress=progress)
                if progress:progress("Incremental package verified · reusing installed files…")
                stage_delta(archive,root,offer,progress=progress)
                return archive
        except (OSError,ValueError,RuntimeError,zipfile.BadZipFile,EOFError):
            if archive is not None:archive.unlink(missing_ok=True)
            if progress:progress("Incremental update unavailable · downloading full verified package…")
    return download(offer,folder,sequence,progress=progress) if progress else download(offer,folder,sequence)

def apply(root,offer,import_layout,*,progress=None):
    with operation(root):
        require_accepted(root)
        ensure_closed()
        if progress: progress("Verifying current installation…")
        with install_step("existing installation verification"):
            sequence=current_sequence(root)
        with install_step("official release revalidation"):
            revalidate_offer(offer,sequence,progress=progress)
        with tempfile.TemporaryDirectory(prefix="mongrel-download-",dir=root) as d:
            with install_step("download and archive verification"):
                archive=fetch_update(root,offer,d,sequence,progress=progress)
            if progress: progress("Package verified · extracting and installing…")
            ensure_closed()
            with install_step("package extraction and verification"):
                install_archive(archive,root,offer,import_layout=import_layout,
                    authorize_activation=lambda:revalidate_offer(offer,sequence,progress=progress))
        # Refresh the root bootstrap only after the official replacement
        # package is verified and activated. A repair/shortcut failure must
        # not misrepresent the package state or direct the user to an old
        # potentially held launcher.
        try:
            launcher=install_verified_launcher(root,replace_uninstalled=not sequence)
            create_shortcuts(launcher)
            warning=None
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
            warning="Package installed, but launcher or shortcut repair failed. Do not use old shortcuts; reopen the qualified setup and select Repair launcher."
    return current_sequence(root),warning

def prepare_in_app(root,offer,*,progress=None):
    """Download/verify while the existing HUD stays visible. No activation."""
    root=Path(root)
    require_accepted(root)
    with operation(root):
        if progress: progress("Verifying current installation and updater…")
        # One full package verification provides both the sequence and updater identity.
        target,sequence=verified_updater(root)
        revalidate_offer(offer,sequence,progress=progress)
        folder=Path(tempfile.mkdtemp(prefix="in-app-update-",dir=root))
        try:
            archive=fetch_update(root,offer,folder,sequence,progress=progress)
            if progress: progress("Package verified · preparing restart…")
            request=folder/"request.json"
            request.write_text(json.dumps({"offer":offer,"archive":archive.name}),encoding="utf-8")
            return target,request
        except BaseException:
            shutil.rmtree(folder,ignore_errors=True)
            raise

def read_in_app_request(root,request):
    root,request=Path(root).resolve(),Path(request)
    folder=request.parent
    if (folder.parent.resolve()!=root or not folder.name.startswith("in-app-update-")
            or request.name!="request.json" or folder.is_symlink() or request.is_symlink()
            or request.stat().st_size>8192):
        raise ValueError("Invalid in-app update request")
    data=json.loads(request.read_text(encoding="utf-8"))
    if not isinstance(data,dict) or set(data)!={"offer","archive"}:
        raise ValueError("Invalid in-app update request")
    validate_offer(data["offer"])
    name=data["archive"]
    if not isinstance(name,str) or Path(name).name!=name or not name.startswith("advanced-") or not name.endswith(".zip"):
        raise ValueError("Invalid in-app update archive")
    archive=folder/name
    if archive.is_symlink() or not archive.is_file():
        raise ValueError("Invalid in-app update archive")
    return data["offer"],archive

def record_in_app_result(root,message,resume):
    root=Path(root)
    with tempfile.NamedTemporaryFile(dir=root,mode="w",encoding="utf-8",delete=False) as stream:
        temp=Path(stream.name)
        json.dump({"message":message,"resumeAdvanced":bool(resume)},stream)
    try:os.replace(temp,root/"in-app-update-result.json")
    finally:temp.unlink(missing_ok=True)

def take_in_app_result(root):
    path=Path(root)/"in-app-update-result.json"
    try:
        if path.is_symlink() or path.stat().st_size>2048:return None
        result=json.loads(path.read_text(encoding="utf-8"))
        path.unlink()
        if (isinstance(result,dict) and set(result)=={"message","resumeAdvanced"}
                and isinstance(result["message"],str) and type(result["resumeAdvanced"]) is bool):
            return result
    except (OSError,ValueError): pass
    return None

def apply_in_app(root,request,resume=False):
    """Headless, versioned updater. Wait for clean HUD shutdown, never kill
    Scout or Studio; recheck release provenance before atomic activation."""
    root=Path(root)
    folder=None
    closed=False
    warning=None
    try:
        # Only the verified active updater may perform a handoff.
        if Path(sys.executable).resolve()!=Path(updater_arguments(root)[0]).resolve():
            raise ValueError("Updater identity mismatch")
        with operation(root):
            deadline=time.monotonic()+45
            while True:
                try:
                    ensure_closed()
                    closed=True
                    break
                except RuntimeError:
                    if time.monotonic()>=deadline: raise
                    time.sleep(.25)
            require_accepted(root)
            offer,archive=read_in_app_request(root,request)
            folder=archive.parent
            sequence=current_sequence(root)
            revalidate_offer(offer,sequence)
            ensure_closed()
            with install_step("package extraction and verification"):
                install_archive(archive,root,offer,
                    authorize_activation=lambda:revalidate_offer(offer,sequence))
            try:create_shortcuts(install_verified_launcher(root))
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                warning="Package updated; launcher or shortcut repair failed. Do not use old shortcuts."
        message=warning or ("Updated to build "+str(offer["sequence"])+".")
        code=0
    except Exception as exc:
        message=str(exc) if isinstance(exc,InstallStepError) else "Update not completed ("+type(exc).__name__+"). Check for update again."
        code=1
    finally:
        if folder is not None: shutil.rmtree(folder,ignore_errors=True)
        # Report inside the next HUD, rather than opening a dialog.
        try:record_in_app_result(root,message,resume)
        except OSError:pass
    if closed:
        try:start_hud(root)
        except (OSError,RuntimeError,ValueError):
            try:record_in_app_result(root,"HUD could not restart; open it from the desktop shortcut.",resume)
            except OSError:pass
            return 1
    return code

def start_hud(root):
    with operation(root):
        require_accepted(root)
        ensure_closed()
        args=launch_arguments(root)
        environment=os.environ.copy()
        environment.pop("PYTHONHOME",None);environment.pop("PYTHONPATH",None)
        environment["PYINSTALLER_RESET_ENVIRONMENT"]="1"
        subprocess.Popen(args,cwd=str(root),env=environment)

def repair_launcher(root):
    with operation(root):
        require_accepted(root)
        ensure_closed()
        create_shortcuts(install_verified_launcher(root))

def recover(root):
    with operation(root):
        require_accepted(root)
        ensure_closed()
        rollback(root)
    return current_sequence(root)

def setup_ui(root):
    window=tk.Tk()
    window.title("Mongrel HUD Advanced")
    window.geometry("660x330")
    window.configure(bg="#0c1521")
    window.minsize(660,330)
    foreground="#e3eef5"
    panel=tk.Frame(window,bg="#0c1521",padx=24,pady=20)
    panel.pack(fill="both",expand=True)
    tk.Label(panel,text="MONGREL HUD  /  ADVANCED",font=("Segoe UI",17,"bold"),
             bg="#0c1521",fg="#73c9ef").pack(anchor="w")
    version=tk.StringVar(value="Checking installation…")
    status=tk.StringVar(value="Check for a prebuilt Windows release.")
    for variable in (version,status):
        tk.Label(panel,textvariable=variable,bg="#0c1521",fg=foreground,
            justify="left",wraplength=590,font=("Segoe UI",10)).pack(anchor="w",pady=(12,0))
    progress_bar=tk.Frame(panel,height=7,bg="#253b50")
    progress_bar.pack_propagate(False)
    progress_fill=tk.Frame(progress_bar,bg="#62c8ff")
    buttons=tk.Frame(panel,bg="#0c1521")
    buttons.pack(fill="x",pady=20)
    secondary=tk.Frame(panel,bg="#0c1521")
    secondary.pack(fill="x")
    def button(text,action,parent=buttons):
        return tk.Button(parent,text=text,command=action,relief="flat",bg="#20394f",
            fg=foreground,activebackground="#315675",activeforeground=foreground,
            padx=14,pady=8,font=("Segoe UI",10))
    executor=ThreadPoolExecutor(max_workers=1)
    offer=None
    import_layout=None
    busy=False
    sequence=0
    installation_unknown=False
    progress_lock=Lock()
    latest_progress=None
    def report(message,percent=None):
        nonlocal latest_progress
        with progress_lock: latest_progress=(message,percent)
    def refresh():
        version.set("Build 330 · SECURITY HOLD" if sequence==HELD_SEQUENCE else "Installed build "+str(sequence) if sequence else "Installation could not be verified" if installation_unknown else "Not installed")
        try:
            state=pointer(root) if sequence else {"active":None,"previous":None}
        except (ValueError,OSError):
            state={"active":None,"previous":None}
        active_held=is_held_release({"commit":state["active"],"sequence":sequence})
        launch_button.config(state="normal" if sequence and not busy and not active_held else "disabled")
        check_button.config(state="disabled" if busy else "normal")
        previous=state["previous"]
        rollback_button.config(state="normal" if previous and not busy and not active_held and not is_held_release({"commit":previous}) else "disabled")
        repair_button.config(state="normal" if sequence and not busy and not active_held else "disabled")
        import_button.config(state="normal" if not sequence and not busy else "disabled")
        if offer is not None and not busy:
            install_button.config(text="Update" if sequence else "Install",state="normal")
            install_button.pack(side="left",padx=(8,0))
        else: install_button.pack_forget()
    def task(work,done,what,*,verify_startup=False):
        nonlocal busy,latest_progress
        if busy:return
        with progress_lock: latest_progress=None
        busy=True;status.set(what);refresh()
        future=executor.submit(work)
        def poll():
            nonlocal busy,installation_unknown
            if not future.done():
                with progress_lock: progress=latest_progress
                if progress is not None:
                    message,percent=progress
                    if status.get()!=message:status.set(message)
                    if type(percent) is int and 0<=percent<=100:
                        progress_fill.place(relx=0,rely=0,relwidth=percent/100,relheight=1)
                        if not progress_bar.winfo_manager():progress_bar.pack(fill="x",pady=(8,0),before=buttons)
                    elif progress_bar.winfo_manager():progress_bar.pack_forget()
                window.after(100,poll);return
            busy=False
            progress_bar.pack_forget()
            try: done(future.result())
            except Exception as error:
                if verify_startup:
                    installation_unknown=True
                    status.set("Existing installation cannot be verified. Check for an approved update; no existing files were changed.")
                elif isinstance(error,RuntimeError):
                    status.set(str(error))
                else:
                    status.set("Operation failed ("+type(error).__name__+"). Check again or restore the previous build.")
            if window.winfo_exists(): refresh()
        window.after(100,poll)
    def on_check():
        nonlocal offer
        offer=None
        def done(result):
            nonlocal offer
            offer=result
            if offer:
                status.set("Build "+str(offer["sequence"])+" available ("+str(round(offer["size"]/1024**2))+" MB).")
            else:status.set("You're up to date." if sequence else "No approved advanced HUD release is available yet.")
        task(lambda:check(sequence,progress=report),done,"Checking for updates…")
    def confirm_runtime_terms():
        if accepted(root):return True
        # A single explicit acceptance dialog only on first use (or changed
        # terms), never an automatic or preselected acceptance.
        if not messagebox.askyesno("Windows runtime terms",TERMS,parent=window,default="no"):
            status.set("Windows runtime terms not accepted. No installation was performed.")
            return False
        try:
            record_acceptance(root,agreed=True)
            return True
        except (OSError,ValueError):
            status.set("Could not save runtime terms acceptance. No installation was performed.")
            return False
    def on_install():
        nonlocal offer
        if offer is None or not confirm_runtime_terms():return
        selected=offer
        def done(result):
            nonlocal sequence,offer,installation_unknown
            sequence,warning=result;offer=None;installation_unknown=False
            status.set(warning or "Installation complete. Launch HUD when ready.")
        task(lambda:apply(root,selected,import_layout,progress=report),done,
             "Downloading, verifying and installing. Close HUD and Studio; leave Scout running.")
    def choose_layout():
        nonlocal import_layout
        candidate=filedialog.askopenfilename(title="Select previous Studio layout",filetypes=[("JSON layout","*.json")])
        if candidate:
            import_layout=Path(candidate)
            status.set("Previous Studio layout selected for first install.")
    def on_rollback():
        nonlocal offer
        if not confirm_runtime_terms():return
        if not messagebox.askyesno("Previous version","Restore the verified previous HUD build? Your Studio layout will be retained.",parent=window):
            return
        offer=None
        def done(number):
            nonlocal sequence
            sequence=number;status.set("Previous build restored.")
        task(lambda:recover(root),done,"Restoring previous build…")
    def on_repair():
        if not confirm_runtime_terms():return
        task(lambda:repair_launcher(root),lambda _:status.set("Verified launcher and shortcuts repaired."),"Verifying and repairing launcher…")
    def on_launch():
        if not confirm_runtime_terms():return
        task(lambda:start_hud(root),lambda _:window.after_idle(window.destroy),"Starting HUD…")
    def on_close():
        if not busy:window.destroy()
    check_button=button("Check for updates",on_check)
    install_button=button("Install",on_install)
    launch_button=button("Launch HUD",on_launch)
    rollback_button=button("Previous version",on_rollback,secondary)
    repair_button=button("Repair launcher",on_repair,secondary)
    import_button=button("Import Studio layout",choose_layout,secondary)
    check_button.pack(side="left")
    launch_button.pack(side="right")
    rollback_button.pack(side="left",padx=(8,0))
    repair_button.pack(side="left",padx=(8,0))
    import_button.pack(side="left",padx=(8,0))
    window.protocol("WM_DELETE_WINDOW",on_close)
    def ready(number):
        nonlocal sequence
        sequence=number
        status.set("Build 330 is on security hold. Check for updates to install a verified full replacement; your layout will be retained." if
            is_held_release({"sequence":sequence}) else "Check for updates to install a verified build.")
    refresh()
    task(lambda:current_sequence(root),ready,"Verifying installation…",verify_startup=True)
    try:window.mainloop()
    finally:executor.shutdown(wait=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--updates",action="store_true")
    parser.add_argument("--apply-restart",type=Path)
    parser.add_argument("--resume-advanced",action="store_true")
    parser.add_argument("--launch",action="store_true")
    parser.add_argument("--qualify-package",type=Path)
    parser.add_argument("--qualify-updater",type=Path)
    parser.add_argument("--offer",type=Path)
    parser.add_argument("--root",type=Path)
    args=parser.parse_args()
    if args.apply_restart:
        if args.qualify_package or args.qualify_updater or args.offer or args.root or args.updates or args.launch:
            parser.error("invalid in-app update handoff")
        return apply_in_app(app_root(),args.apply_restart,args.resume_advanced)
    if args.resume_advanced:parser.error("resume requires in-app update")
    if args.qualify_updater:
        if not args.root or args.offer or args.qualify_package or args.updates or args.launch:
            parser.error("isolated updater qualification arguments required")
        expected=updater_arguments(args.root,qualification=True)[0]
        if Path(sys.executable).resolve()!=Path(expected).resolve():
            raise ValueError("Versioned updater qualification identity mismatch")
        args.qualify_updater.write_text(json.dumps({"ok":True,"versionedUpdater":True,
            "sha256":sha(Path(sys.executable))}),encoding="utf-8")
        return 0
    if args.qualify_package:
        if not args.offer or not args.root or args.updates or args.launch:
            parser.error("isolated qualification arguments required")
        offer=json.loads(args.offer.read_text(encoding="utf-8"))
        # Test acceptance separation within an isolated temporary folder only.
        # Never create acceptance for the local user's official installation.
        test_root=args.root/"runtime-acceptance-qualification"
        official=app_root().resolve()
        if args.root.resolve()==official or args.root.resolve().is_relative_to(official):
            raise ValueError("Qualification cannot use official installation storage")
        assert not accepted(test_root)
        try:require_accepted(test_root)
        except RuntimeError:pass
        else:raise AssertionError("Missing consent accepted")
        try:record_acceptance(test_root,agreed=False)
        except ValueError:pass
        else:raise AssertionError("Declined consent accepted")
        assert not (test_root/ACCEPTANCE_FILE).exists()
        record_acceptance(test_root,agreed=True)
        assert accepted(test_root)
        require_accepted(test_root)
        (test_root/"proof.json").write_text(json.dumps({"explicitAcceptance":True,
            "unchangedTermsReused":True,"syntheticOnly":True}),encoding="utf-8")
        launcher=stage_launcher(args.root,replace_uninstalled=True)
        install_archive(args.qualify_package,args.root,offer,qualification=True)
        if install_verified_launcher(args.root,qualification=True)!=launcher:raise RuntimeError("Verified launcher mismatch")
        shortcuts=args.root/"shortcut-qualification"
        create_shortcuts(launcher,qualification_root=shortcuts)
        # Running again exercises updating existing links without touching
        # the runner's actual desktop or Start menu.
        create_shortcuts(launcher,qualification_root=shortcuts)
        updater=updater_arguments(args.root,qualification=True)[0]
        report=args.root/"updater-qualification.json"
        env=os.environ.copy()
        env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
        subprocess.run([updater,"--qualify-updater",str(report),"--root",str(args.root)],
            env=env,check=True,timeout=90)
        proof=json.loads(report.read_text(encoding="utf-8"))
        if proof!={"ok":True,"versionedUpdater":True,"sha256":sha(Path(updater))}:
            raise RuntimeError("Versioned updater failed qualification")
        return 0
    if args.offer or args.root or args.updates and args.launch:
        parser.error("invalid setup arguments")
    root=app_root()
    try:
        is_launcher=Path(sys.executable).resolve()==(root/LAUNCHER).resolve()
        if args.launch or not args.updates and is_launcher:
            start_hud(root)
        elif args.updates and is_launcher:
            # The bootstrap only delegates to the updater in the verified
            # active version. That updater can install a successor while
            # remaining open itself; subsequent launches select the successor.
            with operation(root):
                target=updater_arguments(root)
                env=os.environ.copy()
                env.pop("PYTHONHOME",None);env.pop("PYTHONPATH",None)
                env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
                subprocess.Popen(target,cwd=str(root),env=env)
        else:setup_ui(root)
    except (ValueError,OSError,RuntimeError) as exc:
        messagebox.showerror("Mongrel HUD Advanced",str(exc))
        return 1
    return 0

if __name__=="__main__":raise SystemExit(main())
