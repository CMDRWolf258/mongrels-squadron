"""Internal HUD candidate controls. No changes to stable source or settings."""
import tkinter as tk
from pathlib import Path
from threading import Event,Thread,Lock
from functools import partial
from installed_preview import InstalledPreview,open_studio
from studio_supervisor import StudioSupervisor
from studio_layout import PROFILES

class CandidateSupervisor(StudioSupervisor):
    def __init__(self,app,layout,sidecar,*,user_runtime=None,**kwargs):
        super().__init__(app,layout,mode="unified",
            factory=partial(InstalledPreview,sidecar_root=sidecar,user_runtime=user_runtime),**kwargs)
        self.enabled=Event()
        self.retry_requested=Event()
        self.hide_legacy_requested=Event()
        self.legacy_hide_available=user_runtime is None

    def desired(self):
        return super().desired() if self.enabled.is_set() else None

    def legacy_hidden(self):
        """Manual test-only visibility, never automatic instrument takeover.

        Restore legacy if startup, health, profile or master state is uncertain.
        The operator knowingly hides even instruments without a replacement.
        """
        try:
            if (not self.legacy_hide_available or not self.hide_legacy_requested.is_set()
                    or not self.enabled.is_set() or self.retry_requested.is_set()
                    or self.stop_event.is_set() or self.status!="running"):
                return False
            child=self.child
            generation=self.generation
            if (child is None or generation is None or child.proc is None
                    or child.proc.poll() is not None or child.watchdog is None):
                return False
            with self.app.store.lock:
                profile=self.app.store.data.get("profile","combat")
                layout=self.app.layout_snapshot()
            if (profile!=child.studio_profile or profile!=generation[0]
                    or layout.get("masterVisible") is not True or layout.get("locked") is not True):
                return False
            # Fresh health and at least one verified visible advanced panel.
            # This is not proof that every instrument has a replacement.
            rows=child.watchdog.lease.snapshot()
            if not any(row.get("loaded") is True and row.get("pending") is False
                    and row.get("visible") is True and row.get("verified") is True for row in rows.values()):
                return False
            return (self.child is child and self.generation==generation and child.proc.poll() is None
                    and self.enabled.is_set() and self.hide_legacy_requested.is_set()
                    and not self.retry_requested.is_set() and not self.stop_event.is_set())
        except Exception:
            return False

    def step(self):
        if self.retry_requested.is_set():
            self.retry_requested.clear()
            self.retire()
            self.failed=None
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
        self.closed=False
        self.frame=tk.LabelFrame(root,text="ADVANCED OVERLAYS · INTERNAL CANDIDATE",
            bg="#091017",fg="#7bdcff",padx=8,pady=6)
        self.frame.pack(fill="x",padx=18,pady=(8,0))
        self.status=tk.Label(self.frame,text="Legacy renderer active",bg="#091017",fg="#d9edf5")
        self.status.pack(anchor="w")
        row=tk.Frame(self.frame,bg="#091017");row.pack(fill="x")
        self.toggle=tk.Button(row,text="Enable advanced preview",command=self.toggle_renderer)
        self.toggle.pack(side="left",padx=(0,4))
        self.retry=tk.Button(row,text="Retry renderer",command=self.request_retry)
        self.retry.pack(side="left",padx=(0,4))
        self.editor=tk.Button(row,text="Overlay Studio",command=self.request_studio)
        self.editor.pack(side="left")
        self.legacy_toggle=tk.Button(self.frame,text="Hide legacy overlays",command=self.toggle_legacy)
        self.legacy_toggle.pack(anchor="w",pady=(5,0))
        self.note=tk.Label(self.frame,text="Legacy overlays remain available. Preview is session-only.",
            bg="#091017",fg="#8ca5b0",wraplength=420,justify="left")
        self.note.pack(anchor="w",pady=(4,0))
        self.timer=None
        self.refresh()

    def toggle_renderer(self):
        if self.supervisor.enabled.is_set():
            self.supervisor.hide_legacy_requested.clear()
            self.supervisor.enabled.clear()
        else:
            self.supervisor.retry_requested.set()
            self.supervisor.enabled.set()
        self.refresh_now()

    def toggle_legacy(self):
        if not self.supervisor.legacy_hide_available or not self.supervisor.enabled.is_set(): return
        if self.supervisor.hide_legacy_requested.is_set(): self.supervisor.hide_legacy_requested.clear()
        else: self.supervisor.hide_legacy_requested.set()
        self.refresh_now()

    def request_retry(self):
        if self.supervisor.enabled.is_set(): self.supervisor.retry_requested.set()

    def request_studio(self):
        with self.lock:
            if self.closed or (self.editor_worker and self.editor_worker.is_alive()): return
            if self.studio is not None and self.studio.poll() is None:
                self.editor_status="Studio already open";return
            self.editor_status="Verifying Studio package…"
            self.editor_worker=Thread(target=self.launch_editor,name="CandidateStudioLaunch",daemon=True)
            self.editor_worker.start()

    def active_profile(self):
        with self.supervisor.app.store.lock:
            profile=self.supervisor.app.store.data.get("profile","combat")
        return profile if profile in PROFILES else None

    def launch_editor(self):
        try:
            profile=self.active_profile()
            child=self.studio_launcher(self.sidecar,self.layout,profile=profile)
            with self.lock:
                self.studio=child
                self.editor_status="Studio opened for "+profile.title() if profile else "Studio opened"
        except Exception as exc:
            with self.lock: self.editor_status="Studio unavailable: "+type(exc).__name__

    def refresh_now(self):
        enabled=self.supervisor.enabled.is_set()
        status=self.supervisor.status
        self.toggle.config(text="Disable advanced preview" if enabled else "Enable advanced preview")
        self.retry.config(state="normal" if enabled else "disabled")
        profile=self.active_profile()
        self.status.config(text=("Advanced: "+status.replace("_"," ")+(" · "+profile.title() if profile else "") if enabled else "Legacy renderer active"))
        requested=self.supervisor.hide_legacy_requested.is_set()
        hidden=self.supervisor.legacy_hidden()
        self.legacy_toggle.config(text="Show legacy overlays" if requested else "Hide legacy overlays",
            state="normal" if enabled and self.supervisor.legacy_hide_available else "disabled")
        legacy_note=("Legacy hidden for test (including unmatched panels). " if hidden else
                     "Legacy shown until advanced preview is ready and layout locked. " if requested else
                     "Legacy overlays visible. ")
        with self.lock: note=self.editor_status
        self.note.config(text=self.runtime_note+(note+" · " if note else "")+legacy_note+"Edit advanced positions in Studio. Preview is session-only.")

    def refresh(self):
        if self.closed: return
        self.refresh_now()
        self.timer=self.root.after(250,self.refresh)

    def close(self):
        self.closed=True
        if self.timer is not None:
            try: self.root.after_cancel(self.timer)
            except tk.TclError: pass
        self.supervisor.hide_legacy_requested.clear()
        self.supervisor.enabled.clear()
        # Studio is a separately opened editor. Do not discard unsaved drafts
        # by terminating it; it remains open until the user closes it.
