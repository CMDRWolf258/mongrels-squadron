"""Advanced HUD controls. No changes to stable source or settings."""
import tkinter as tk
import json
import os
import tempfile
import time
from pathlib import Path
from threading import Event,Thread,Lock
from functools import partial
from installed_preview import InstalledPreview,open_studio
from studio_supervisor import StudioSupervisor
from studio_layout import PROFILES
from studio_startup import consume_ready,ready_path

def legacy_preference_path(layout):
    # Adjacent to the shared Studio layout, not inside a version directory.
    # A verified update or rollback leaves this file untouched.
    return Path(layout).parent/"legacy-overlays.json"

def load_legacy_disabled(path):
    try:
        with Path(path).open("rb") as stream:
            raw=stream.read(1025)
        if len(raw)>1024: return False
        value=json.loads(raw)
        return (isinstance(value,dict) and set(value)=={"schema","disabled"} and
                type(value["schema"]) is int and value["schema"]==1 and value["disabled"] is True)
    except (OSError,ValueError,TypeError,RecursionError):
        # A missing/invalid setting must never silently disable overlays.
        return False

def save_legacy_disabled(path,disabled):
    if type(disabled) is not bool: raise ValueError("invalid legacy overlay preference")
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=".legacy-overlays-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump({"schema":1,"disabled":disabled},stream)
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)

class CandidateSupervisor(StudioSupervisor):
    def __init__(self,app,layout,sidecar,*,user_runtime=None,**kwargs):
        super().__init__(app,layout,mode="unified",
            factory=partial(InstalledPreview,sidecar_root=sidecar,user_runtime=user_runtime),**kwargs)
        self.enabled=Event()
        self.retry_requested=Event()
        self.hide_legacy_requested=Event()
        self.legacy_hide_available=user_runtime is None
        self.legacy_preference=legacy_preference_path(layout)
        if self.legacy_hide_available and load_legacy_disabled(self.legacy_preference):
            self.hide_legacy_requested.set()

    def desired(self):
        return super().desired() if self.enabled.is_set() else None

    def legacy_hidden(self):
        """Explicit legacy-off preference, independent of renderer health.

        Never allow an unverified user-managed runtime to suppress legacy.
        Advanced observations retain all existing visibility/freshness gates.
        """
        return self.legacy_hide_available and self.hide_legacy_requested.is_set()

    def set_legacy_disabled(self,disabled):
        if not self.legacy_hide_available: return False
        save_legacy_disabled(self.legacy_preference,disabled)
        if disabled: self.hide_legacy_requested.set()
        else: self.hide_legacy_requested.clear()
        return True

    def step(self):
        if self.retry_requested.is_set():
            self.retry_requested.clear()
            self.retire()
            self.failed=None
            self.monitor_retried=None
        super().step()

class CandidateControls:
    """Tk-thread-only controls; expensive verification/launch on worker threads."""
    def __init__(self,root,supervisor,sidecar,layout,studio_launcher=open_studio,*,user_runtime=None):
        self.root,self.supervisor=root,supervisor
        self.sidecar,self.layout=Path(sidecar),Path(layout)
        self.studio_launcher=studio_launcher if user_runtime is None else partial(studio_launcher,user_runtime=user_runtime)
        self.runtime_note=("USER-MANAGED RUNTIME — not verified by Mongrel. " if user_runtime is not None else "")
        self.lock=Lock()
        self.studio=None
        self.editor_worker=None
        self.editor_status=""
        self.editor_progress=None
        self.editor_verified_files=0
        self.editor_started=None
        self.editor_verify_ms=None
        self.editor_ready_ms=None
        self._widget_values={}
        self.legacy_error=""
        self.closed=False
        self.frame=tk.LabelFrame(root,text="ADVANCED OVERLAYS",
            bg="#091017",fg="#7bdcff",padx=8,pady=6)
        self.frame.pack(fill="x",padx=18,pady=(8,0))
        self.status=tk.Label(self.frame,text="Legacy renderer active",bg="#091017",fg="#d9edf5")
        self.status.pack(anchor="w")
        row=tk.Frame(self.frame,bg="#091017");row.pack(fill="x")
        self.toggle=tk.Button(row,text="Enable advanced overlays",command=self.toggle_renderer)
        self.toggle.pack(side="left",padx=(0,4))
        self.retry=tk.Button(row,text="Retry renderer",command=self.request_retry)
        self.retry.pack(side="left",padx=(0,4))
        self.editor=tk.Button(row,text="Overlay Studio",command=self.request_studio)
        self.editor.pack(side="left")
        self.legacy_toggle=tk.Button(self.frame,text="Disable legacy overlays",command=self.toggle_legacy)
        self.legacy_toggle.pack(anchor="w",pady=(5,0))
        self.note=tk.Label(self.frame,text="Legacy overlays can be disabled independently.",
            bg="#091017",fg="#8ca5b0",wraplength=420,justify="left")
        self.note.pack(anchor="w",pady=(4,0))
        self.timer=None
        self.refresh()

    def toggle_renderer(self):
        if self.supervisor.enabled.is_set():
            self.supervisor.enabled.clear()
        else:
            self.supervisor.retry_requested.set()
            self.supervisor.enabled.set()
        self.refresh_now()

    def toggle_legacy(self):
        if not self.supervisor.legacy_hide_available: return
        try:
            self.supervisor.set_legacy_disabled(not self.supervisor.legacy_hidden())
            self.legacy_error=""
        except (OSError,ValueError):
            self.legacy_error="Legacy setting could not be saved; visibility unchanged."
        self.refresh_now()

    def request_retry(self):
        if self.supervisor.enabled.is_set(): self.supervisor.retry_requested.set()

    def request_studio(self):
        with self.lock:
            if self.closed or (self.editor_worker and self.editor_worker.is_alive()): return
            if self.studio is not None and self.studio.poll() is None:
                self.editor_status="Studio already open";return
            self.editor_status="Starting user-managed Studio…" if self.runtime_note else "Verifying Studio package…"
            self.editor_progress=None
            self.editor_verified_files=0
            self.editor_started=time.monotonic()
            self.editor_verify_ms=self.editor_ready_ms=None
            self.editor_worker=Thread(target=self.launch_editor,name="CandidateStudioLaunch",daemon=True)
            self.editor_worker.start()
        # This request originates on the Tk owner thread; acknowledge the click
        # immediately, before the worker finishes reading the installed files.
        self.configure_changed(self.editor,text="Opening Studio…",state="disabled")

    def active_profile(self):
        with self.supervisor.app.store.lock:
            profile=self.supervisor.app.store.data.get("profile","combat")
        return profile if profile in PROFILES else None

    def editor_launch_progress(self,phase,done,total,files,all_files):
        # Worker thread only. Tk sees a detached status at its usual tick.
        with self.lock:
            if phase=="verify":
                percent=min(99,int(100*done/total) if total else int(100*files/max(1,all_files)))
                self.editor_progress=percent
                self.editor_verified_files=files
                self.editor_status=f"Verifying Studio package · {percent}% · {files:,}/{all_files:,} files"
            elif phase=="launch":
                self.editor_progress=None
                if self.editor_verified_files and self.editor_started is not None:
                    self.editor_verify_ms=round((time.monotonic()-self.editor_started)*1000)
                self.editor_status="Opening Studio window…"

    def launch_editor(self):
        try:
            profile=self.active_profile()
            child=self.studio_launcher(self.sidecar,self.layout,profile=profile,progress=self.editor_launch_progress)
            request=getattr(child,"studio_save_request",None)
            with self.lock:
                self.studio=child
                self.editor_progress=None
                self.editor_status="Studio process started · waiting for editor window…" if ready_path(request) else "Studio process started"
            # Old/rollback renderers may have no readiness receipt; keep the
            # editor available and report the distinction instead of killing it.
            if ready_path(request) is not None:
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    if self.closed or child.poll() is not None:return
                    if consume_ready(request):
                        with self.lock:
                            self.editor_ready_ms=round((time.monotonic()-self.editor_started)*1000)
                            total=self.editor_ready_ms/1000
                            if self.editor_verify_ms is not None:
                                checks=self.editor_verify_ms/1000
                                self.editor_status=f"Studio ready · {total:.1f}s total · {checks:.1f}s verification"
                            else:
                                self.editor_status=f"Studio ready · {total:.1f}s total"
                        return
                    time.sleep(.1)
                with self.lock:
                    self.editor_status="Studio process running · window readiness not confirmed"
        except Exception as exc:
            with self.lock:
                self.editor_progress=None
                self.editor_status="Studio unavailable: "+type(exc).__name__

    def configure_changed(self,widget,**values):
        # Tk's config call crosses into the GUI toolkit. Avoid invalidating
        # unchanged labels/buttons four times per second during idle periods.
        if self._widget_values.get(widget)!=values:
            widget.config(**values)
            self._widget_values[widget]=dict(values)

    def refresh_now(self):
        enabled=self.supervisor.enabled.is_set()
        status=self.supervisor.status
        self.configure_changed(self.toggle,text="Disable advanced overlays" if enabled else "Enable advanced overlays")
        self.configure_changed(self.retry,state="normal" if enabled else "disabled")
        profile=self.active_profile()
        hidden=self.supervisor.legacy_hidden()
        self.configure_changed(self.status,text=("Advanced: "+status.replace("_"," ")+(" · "+profile.title() if profile else "") if enabled else
                                 "Advanced renderer off · Legacy disabled" if hidden else "Legacy renderer active"))
        self.configure_changed(self.legacy_toggle,text="Enable legacy overlays" if hidden else "Disable legacy overlays",
            state="normal" if self.supervisor.legacy_hide_available else "disabled")
        legacy_note=("Legacy disabled (including unmatched panels). Select Enable legacy overlays to restore. " if hidden else
                     "Legacy overlays enabled. ")
        with self.lock:
            launching=bool(self.editor_worker and self.editor_worker.is_alive())
            exit_code=self.studio.poll() if self.studio is not None else None
            running=self.studio is not None and exit_code is None
            if not launching and self.studio is not None and not running:
                self.editor_status="Studio closed" if exit_code==0 else "Studio exited · retry opening"
                self.editor_progress=None
                self.studio=None
            note=self.editor_status
        self.configure_changed(self.editor,text="Opening Studio…" if launching else "Studio running" if running else "Overlay Studio",
                           state="disabled" if launching or running else "normal")
        self.configure_changed(self.note,text=self.runtime_note+(note+" · " if note else "")+
                         (self.legacy_error+" " if self.legacy_error else "")+legacy_note+
                         "Edit advanced positions in Studio.")

    def refresh(self):
        if self.closed: return
        self.refresh_now()
        self.timer=self.root.after(250,self.refresh)

    def close(self):
        self.closed=True
        if self.timer is not None:
            try: self.root.after_cancel(self.timer)
            except tk.TclError: pass
        self.supervisor.enabled.clear()
        # Studio is a separately opened editor. Do not discard unsaved drafts
        # by terminating it; it remains open until the user closes it.
