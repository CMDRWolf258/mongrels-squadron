"""Explicit internal installed-sidecar integration, not shipped HUD startup."""
from pathlib import Path
import os
import sys
import subprocess
from functools import partial
from live_navigation_bridge import NavigationPreview
from studio_supervisor import StudioSupervisor
from sidecar_install import active_executable

def sidecar_command(root,mode):
    if sys.platform!="win32": raise RuntimeError("installed preview requires Windows")
    if mode not in ("--renderer","--studio"): raise ValueError("invalid sidecar mode")
    exe=active_executable(Path(root))
    if exe is None: raise ValueError("no active verified sidecar")
    exe=exe.resolve(strict=True)
    env=os.environ.copy()
    for key in ("PYTHONPATH","PYTHONHOME"): env.pop(key,None)
    env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    return [str(exe),mode],{"cwd":str(exe.parent),"env":env,
        "creationflags":getattr(subprocess,"CREATE_NO_WINDOW",0)}

class InstalledPreview(NavigationPreview):
    def __init__(self,app,*,sidecar_root,**kwargs):
        super().__init__(app,health=True,**kwargs)
        self.sidecar_root=Path(sidecar_root)
        if not self.unified: raise ValueError("installed candidate requires unified Studio mode")

    def launch_spec(self):
        return sidecar_command(self.sidecar_root,"--renderer")

def installed_supervisor(app,layout,root):
    return StudioSupervisor(app,layout,mode="unified",
        factory=partial(InstalledPreview,sidecar_root=root))

def open_studio(root,layout):
    command,options=sidecar_command(root,"--studio")
    # Studio is an explicit user action and writes only the provided layout.
    return subprocess.Popen([*command,"--layout",str(Path(layout).resolve())],
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**options)
