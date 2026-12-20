"""Explicit internal installed-sidecar integration, not shipped HUD startup."""
from pathlib import Path
import os
import sys
import subprocess
from uuid import uuid4
from functools import partial
from live_navigation_bridge import NavigationPreview
from studio_supervisor import StudioSupervisor
from sidecar_install import active_executable,EXE
from studio_layout import PROFILES

def user_runtime_executable(official_root, runtime):
    """User-selected code, never an official verified installation or update."""
    official=Path(official_root).resolve()
    directory=Path(runtime).resolve(strict=True)
    if not directory.is_dir() or directory==official or directory.is_relative_to(official) or official.is_relative_to(directory):
        raise ValueError("User runtime must be separate from official sidecar storage")
    exe=directory/EXE
    info=exe.lstat()
    if not exe.is_file() or exe.is_symlink() or getattr(info,"st_file_attributes",0)&0x400:
        raise ValueError("Select a local executable in the user runtime directory")
    return exe

def sidecar_command(root,mode,*,user_runtime=None,verify_progress=None):
    if sys.platform!="win32": raise RuntimeError("installed preview requires Windows")
    if mode not in ("--renderer","--studio"): raise ValueError("invalid sidecar mode")
    exe=(active_executable(Path(root),progress=verify_progress) if user_runtime is None
         else user_runtime_executable(root,user_runtime))
    if exe is None: raise ValueError("no active verified sidecar")
    exe=exe.resolve(strict=True)
    env=os.environ.copy()
    for key in ("PYTHONPATH","PYTHONHOME"): env.pop(key,None)
    env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    return [str(exe),mode],{"cwd":str(exe.parent),"env":env,
        "creationflags":getattr(subprocess,"CREATE_NO_WINDOW",0)}

class InstalledPreview(NavigationPreview):
    def __init__(self,app,*,sidecar_root,user_runtime=None,**kwargs):
        super().__init__(app,health=True,**kwargs)
        self.sidecar_root=Path(sidecar_root)
        self.user_runtime=user_runtime
        if not self.unified: raise ValueError("installed candidate requires unified Studio mode")

    def launch_spec(self):
        return sidecar_command(self.sidecar_root,"--renderer",user_runtime=self.user_runtime)

def installed_supervisor(app,layout,root):
    return StudioSupervisor(app,layout,mode="unified",
        factory=partial(InstalledPreview,sidecar_root=root))

def open_studio(root,layout,*,user_runtime=None,profile=None,progress=None):
    if profile is not None and profile not in PROFILES: raise ValueError("invalid HUD profile")
    def verified(done,total,files,all_files):
        if progress is not None: progress("verify",done,total,files,all_files)
    command,options=sidecar_command(root,"--studio",user_runtime=user_runtime,
        verify_progress=verified if progress is not None else None)
    if progress is not None: progress("launch",0,0,0,0)
    # Studio is an explicit user action and writes only the provided layout.
    args=[*command,"--layout",str(Path(layout).resolve())]
    if profile is not None: args.extend(("--profile",profile))
    # Only the official owner's individually launched Studio may receive
    # a save-and-close request. A random, local, per-launch path avoids
    # relying on stdin in Windows GUI executables.
    request=None
    if user_runtime is None:
        directory=Path(layout).resolve().parent
        directory.mkdir(parents=True,exist_ok=True)
        request=directory/(".studio-close-"+uuid4().hex)
        args.extend(("--save-close-request",str(request)))
    child=subprocess.Popen(args,
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**options)
    child.studio_save_request=request
    return child
