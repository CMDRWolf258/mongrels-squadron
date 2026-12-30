"""Advanced HUD desktop controls. Stable desktop and legacy settings stay separate."""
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
from studio_layout import PROFILES,PROFILE_TITLES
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

DESKTOP_BG="#091017"
DESKTOP_CARD="#10212c"
DESKTOP_LINE="#2b4758"
DESKTOP_TEXT="#e2eff5"
DESKTOP_MUTED="#a3bdcb"
DESKTOP_ACCENT="#67d8ec"

def desktop_button(parent,text,command,*,primary=False):
    """Native, keyboard-focusable controls in the HUD palette."""
    return tk.Button(parent,text=text,command=command,
        font=("Segoe UI",10,"bold" if primary else "normal"),
        background=DESKTOP_ACCENT if primary else "#193340",
        foreground="#09212b" if primary else DESKTOP_TEXT,
        activebackground="#a1eff8" if primary else "#284c5c",
        activeforeground="#09212b" if primary else DESKTOP_TEXT,
        disabledforeground="#8299a7",relief="flat",borderwidth=0,
        highlightthickness=1,highlightbackground=DESKTOP_LINE,
        highlightcolor=DESKTOP_ACCENT,padx=10,pady=8,cursor="hand2")

def desktop_card(parent,heading):
    card=tk.Frame(parent,bg=DESKTOP_CARD,highlightthickness=1,highlightbackground=DESKTOP_LINE)
    card.pack(fill="x",padx=16,pady=(0,10))
    tk.Label(card,text=heading,bg=DESKTOP_CARD,fg=DESKTOP_ACCENT,
        font=("Segoe UI",10,"bold")).pack(anchor="w",padx=12,pady=(9,4))
    return card

def desktop_label(parent,text="",*,color=DESKTOP_TEXT,wraplength=450,**options):
    return tk.Label(parent,text=text,bg=parent.cget("bg"),fg=color,
        font=("Segoe UI",10),anchor="w",justify="left",wraplength=wraplength,**options)


class CandidateControls:
    """Tk-thread-only controls; expensive verification/launch on worker threads."""
    def __init__(self,root,supervisor,sidecar,layout,studio_launcher=open_studio,*,user_runtime=None,master_toggle=None):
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
        self.frame=desktop_card(root,"ADVANCED OVERLAYS")
        self.status=desktop_label(self.frame,"Advanced renderer off")
        self.status.pack(fill="x",padx=12,pady=(0,8))
        primary=tk.Frame(self.frame,bg=DESKTOP_CARD)
        primary.pack(fill="x",padx=12)
        primary.columnconfigure(0,weight=1,uniform="primary")
        primary.columnconfigure(1,weight=1,uniform="primary")
        self.toggle=desktop_button(primary,"Enable advanced overlays",self.toggle_renderer,primary=True)
        self.toggle.grid(row=0,column=0,sticky="ew",padx=(0,4))
        self.editor=desktop_button(primary,"Overlay Studio",self.request_studio)
        self.editor.grid(row=0,column=1,sticky="ew",padx=(4,0))
        secondary=tk.Frame(self.frame,bg=DESKTOP_CARD)
        secondary.pack(fill="x",padx=12,pady=(7,0))
        self.master=None
        if master_toggle is not None:
            self.master=desktop_button(secondary,"Show / hide all overlays",master_toggle)
            self.master.pack(side="left",padx=(0,6))
        self.retry=desktop_button(secondary,"Retry renderer",self.request_retry)
        self.retry.pack(side="left")
        self.note=desktop_label(self.frame,color=DESKTOP_MUTED)
        # Compatibility only: leave the control available even if both renderers
        # are disabled so the operator can explicitly restore the older overlays.
        legacy=self.legacy_row=tk.Frame(self.frame,bg=DESKTOP_CARD)
        legacy.pack(fill="x",padx=12,pady=(7,10))
        self.legacy_state=desktop_label(legacy,"Legacy overlays: enabled",color=DESKTOP_MUTED)
        self.legacy_state.pack(side="left",padx=(0,6))
        self.legacy_toggle=desktop_button(legacy,"Disable legacy overlays",self.toggle_legacy)
        self.legacy_toggle.pack(side="right")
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
        if getattr(self,"master",None) is not None:
            visible=self.supervisor.app.layout_snapshot().get("masterVisible") is True
            self.configure_changed(self.master,text="Hide all overlays" if visible else "Show all overlays")
        profile=self.active_profile()
        hidden=self.supervisor.legacy_hidden()
        if status=="degraded":
            child=self.supervisor.child
            rows=child.watchdog.lease.snapshot() if child is not None and child.watchdog is not None else {}
            failed=[key for key,row in rows.items() if row.get("fault") is True]
            status="degraded (retry renderer: "+", ".join(failed)+")" if failed else "degraded (retry renderer)"
        self.configure_changed(self.status,text=("Advanced: "+status.replace("_"," ")+(" · "+PROFILE_TITLES[profile] if profile else "") if enabled else
                                 "Advanced renderer off"))
        self.configure_changed(self.legacy_toggle,text="Enable legacy overlays" if hidden else "Disable legacy overlays",
            state="normal" if self.supervisor.legacy_hide_available else "disabled")
        if getattr(self,"legacy_state",None) is not None:
            self.configure_changed(self.legacy_state,text="Legacy overlays: disabled" if hidden else "Legacy overlays: enabled")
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
        message=" · ".join(part.strip() for part in (self.runtime_note,note,self.legacy_error) if part.strip())
        self.configure_changed(self.note,text=message)
        if getattr(self,"legacy_row",None) is not None:
            if message and not self.note.winfo_manager():
                self.note.pack(fill="x",padx=12,pady=(5,0),before=self.legacy_row)
            elif not message and self.note.winfo_manager():
                self.note.pack_forget()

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
