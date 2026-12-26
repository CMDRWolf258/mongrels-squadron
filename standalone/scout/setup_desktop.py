"""Packaged current-user installer for a trusted Scout development archive."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import messagebox

from app_support import APP_VERSION
from local_install import install,hash_file,install_root
from lifecycle import settings_root

from release_policy import CHANNEL,REPORTING_CAPABLE
MAX_MANIFEST=8192


def package(directory):
    directory=Path(directory)
    manifest=directory/"Scout-build.json"
    with manifest.open("rb") as stream:
        raw=stream.read(MAX_MANIFEST+1)
    if len(raw)>MAX_MANIFEST:
        raise ValueError("Manifest too large")
    data=json.loads(raw)
    if (not isinstance(data,dict) or data.get("schema")!=1 or data.get("channel")!=CHANNEL
            or data.get("version")!=APP_VERSION or data.get("reportingEnabled") is not REPORTING_CAPABLE
            or not re.fullmatch(r"[a-f0-9]{40}",str(data.get("commit","")))
            or not re.fullmatch(r"[a-f0-9]{64}",str(data.get("sha256","")))
            or data.get("filename")!="MongrelScout.exe"):
        raise ValueError("Unexpected Scout build channel or manifest")
    exe=directory/"MongrelScout.exe"
    if hash_file(exe)!=data["sha256"]:
        raise ValueError("Executable integrity check failed")
    return exe,data


def install_package(directory,**kwargs):
    exe,manifest=package(directory)
    return install(exe,manifest["sha256"],**kwargs)


def launch(exe,*,resume_update=False):
    env=os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    args=[str(exe),"--show-window"] if REPORTING_CAPABLE else [str(exe),"--dev-bridge","--show-window"]
    if resume_update and REPORTING_CAPABLE:
        args.append("--resume-update")
    subprocess.Popen(args,env=env,close_fds=True)


def launch_updated(exe):
    launch(exe,resume_update=True)


def wait_for_previous(pid):
    """Wait for the approved caller to exit before replacing its executable."""
    import ctypes
    from ctypes import wintypes
    if type(pid) is not int or pid <= 0 or pid == os.getpid():
        raise ValueError("Invalid update caller")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.OpenProcess(0x00100000, False, pid)
    if not handle:
        if ctypes.get_last_error() == 87:  # Process already exited.
            return
        raise OSError("Could not verify previous Scout process exit")
    try:
        if kernel.WaitForSingleObject(handle, 30000) != 0:
            raise RuntimeError("Previous Scout process did not exit")
    finally:
        kernel.CloseHandle(handle)


def apply_approved_update(folder, pid, *, wait=wait_for_previous,
                          installer=install_package, launcher=launch_updated):
    wait(pid)
    result = installer(folder)
    launcher(Path(result["executable"]))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qualify-package",action="store_true",
                        help="Test the adjacent archive in disposable directories, then exit.")
    parser.add_argument("--apply-update",action="store_true")
    parser.add_argument("--previous-pid",type=int)
    args=parser.parse_args()
    if args.apply_update != (args.previous_pid is not None) or args.apply_update and args.qualify_package:
        parser.error("Approved update requires a previous process ID")
    folder=Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent
    if args.qualify_package:
        try:
            with TemporaryDirectory(prefix="scout-setup-qualification-") as tmp:
                base=Path(tmp)
                result=install_package(folder,root=base/"app",prefs=base/"prefs")
                return 0 if result["version"]==APP_VERSION else 1
        except Exception:
            return 1
    if os.name!="nt":
        return 1
    root=tk.Tk()
    root.withdraw()
    try:
        if args.apply_update:
            try:
                result=apply_approved_update(folder,args.previous_pid)
                if result.get("rollbackPending"):
                    messagebox.showwarning("Scout update","Scout updated successfully. The rollback backup was retained, but could not be finalized. Setup will retry it on the next install or rollback.",parent=root)
                return 0
            except (OSError,ValueError,TypeError,RuntimeError,subprocess.SubprocessError):
                messagebox.showerror("Scout update","Update could not finish. Open Scout from its installation folder. EDMC and HUD are unchanged.",parent=root)
                return 1
        try:
            _,manifest=package(folder)
        except (OSError,ValueError,TypeError,RecursionError):
            messagebox.showerror("Mongrel Scout Setup","Extract the entire official development ZIP and verify its contents before running Setup.",parent=root)
            return 1
        approved=messagebox.askyesno("Mongrel Scout Setup",
            f"Install {'reporting-capable candidate' if REPORTING_CAPABLE else 'development'} Scout {manifest['version']}?\n\n"+
            ("Reporting starts only after your explicit handoff. Installing alone does not activate reporting.\n" if REPORTING_CAPABLE else "Read-only gameplay qualification. EDMC and HUD remain unchanged.\n")+
            "Install only from the trusted Mongrels GitHub release.\n"
            "The unsigned build has a checksum, not a publisher signature.\n\n"
            "Exit any existing standalone Scout completely before continuing.",parent=root)
        if not approved:
            return 0
        try:
            result=install_package(folder)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
            messagebox.showerror("Mongrel Scout Setup","Installation did not complete. Exit standalone Scout and check the extracted build. Existing production applications are unchanged.",parent=root)
            return 1
        if result.get("rollbackPending"):
            messagebox.showwarning("Mongrel Scout Setup","Scout installed successfully. The rollback backup was retained, but could not be finalized. Setup will retry it on the next install or rollback.",parent=root)
        if messagebox.askyesno("Mongrel Scout Setup","Installation complete.\nLaunch standalone Scout now?" if REPORTING_CAPABLE else "Installation complete.\nLaunch standalone Scout in development comparison mode now?",parent=root):
            try:
                launch(Path(result["executable"]))
            except OSError:
                messagebox.showwarning("Mongrel Scout Setup","Installed successfully, but launch failed. Open MongrelScout.exe from the installation folder.",parent=root)
        else:
            messagebox.showinfo("Mongrel Scout Setup",result["executable"],parent=root)
        return 0
    finally:
        root.destroy()


if __name__=="__main__":
    raise SystemExit(main())
