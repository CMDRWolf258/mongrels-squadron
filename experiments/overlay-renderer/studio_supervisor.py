"""Explicit development supervisor; replace only the renderer, never the HUD.

A single child at a time. Changes to validated saved layouts or HUD profile
retire the old child before starting a replacement. Invalid layouts and
master hide retire the child. Unexpected exits are not restarted in a loop.
"""
from pathlib import Path
from threading import Event,Thread,RLock
from tempfile import TemporaryDirectory
from studio_layout import save,PROFILES,PANELS
from studio_library import current as current_bundle
from studio_runtime import selected_keys
from studio_opacity import save as save_opacity
from live_navigation_bridge import NavigationPreview
from studio_activity import save as save_activity

MODE_KEYS={
    "unified":tuple(PANELS),
    "surface":("navigation","miningCompass","dss"),
    "combat":("navigation","own","target"),
    "carrier":("navigation","carrier"),
    "logistics":("navigation","logistics"),
    "inventory":("navigation","cargo","miningSession"),
    "operations":("navigation","mission","trade"),
    "intel":("navigation","scoutBoard","scoutNearby"),
    "local_intel":("navigation","localIntel"),
    "alerts":("navigation","factionAlerts","orderAlerts"),
}

class StudioSupervisor:
    def __init__(self,app,path,*,mode="surface",interval=.5,factory=NavigationPreview):
        if mode not in MODE_KEYS or not .25<=interval<=2: raise ValueError("invalid supervisor options")
        self.app,self.path,self.mode=app,Path(path),mode
        self.interval,self.factory=interval,factory
        self.stop_event=Event()
        self.config_lock=RLock()
        self.worker=None
        self.child=None
        self.snapshot_dir=None
        self.generation=None
        self.failed=None
        self.monitor_retried=None
        self.status="idle"

    def desired(self):
        with self.app.store.lock:
            profile=self.app.store.data.get("profile","combat")
            master=self.app.layout_snapshot().get("masterVisible") is True
        if not master or profile not in PROFILES: return None
        with self.config_lock:
            saved=current_bundle(self.path)
            layout=saved["layout"]
            if not layout["enabled"]: return None
            panels=layout["profiles"][profile]
            opacity=saved["opacity"]
            activity=saved["activity"]
            keys=selected_keys(layout,profile) if self.mode=="unified" else MODE_KEYS[self.mode]
            # Only changes affecting this mode/profile require a replacement.
            active=tuple((key,tuple(sorted(panels[key].items())),opacity[profile][key],activity[profile][key]) for key in keys
                         if panels[key]["visible"])
        if not active: return None
        return (profile,active),layout,opacity,activity

    def retire(self):
        if self.child is not None:
            # Keep the reference if stop fails: never overlap children.
            self.child.stop()
            if self.child.proc is not None and self.child.proc.poll() is None:
                raise RuntimeError("preview child did not stop")
            self.child=None
        if self.snapshot_dir is not None:
            self.snapshot_dir.cleanup()
            self.snapshot_dir=None
        self.generation=None

    def child_status(self):
        check=getattr(self.child,"health_status",None)
        return check() if check else "running"

    def step(self):
        try: snapshot=self.desired()
        except (OSError,ValueError,TypeError,KeyError):
            self.retire()
            self.failed=None
            self.status="invalid_layout"
            return
        desired=snapshot[0] if snapshot else None
        if desired!=self.generation:
            self.retire()
            if desired!=self.monitor_retried: self.monitor_retried=None
        if desired is None:
            self.failed=None
            self.status="hidden"
            return
        if self.child is not None:
            if self.child.proc.poll() is None:
                status=self.child_status()
                if status in ("starting","running","degraded"):
                    self.status=status
                    return
            else: status="child_exited"
            changed_monitor=self.child.proc.poll()==3 and self.monitor_retried!=desired
            self.retire()
            self.failed=None if changed_monitor else desired
            if changed_monitor: self.monitor_retried=desired
            self.status="monitor_changed" if changed_monitor else status
        if self.stop_event.is_set() or desired==self.failed: return
        self.failed=None
        flags={} if self.mode=="surface" else {self.mode:True}
        try:
            # Freeze the validated generation: parent and child cannot load
            # different versions of a file edited while startup is underway.
            self.snapshot_dir=TemporaryDirectory(prefix="mongrel-studio-generation-")
            snapshot_path=Path(self.snapshot_dir.name)/"layout.json"
            save(snapshot_path,snapshot[1])
            save_opacity(snapshot_path,snapshot[2])
            save_activity(snapshot_path,snapshot[3])
            child=self.factory(self.app,studio_path=str(snapshot_path),studio_profile=desired[0],**flags)
            self.child=child
            self.generation=desired
            child.start()
        except (OSError,RuntimeError,ValueError):
            self.retire()
            self.failed=desired
            self.status="start_failed"
            return
        # Configuration may have changed while the process was starting.
        try:
            latest=self.desired()
            still_current=latest is not None and latest[0]==desired
        except (OSError,ValueError,TypeError,KeyError): still_current=False
        if not still_current or self.stop_event.is_set():
            self.retire()
            self.status="changed_during_start"
        else: self.status=self.child_status()

    def run(self):
        try:
            while not self.stop_event.is_set():
                self.step()
                self.stop_event.wait(self.interval)
        finally:
            self.retire()

    def start(self):
        if self.worker is not None: raise RuntimeError("supervisor already started")
        self.worker=Thread(target=self.run,name="MongrelStudioSupervisor",daemon=True)
        self.worker.start()

    def stop(self):
        self.stop_event.set()
        if self.worker is not None:
            self.worker.join(timeout=8)
            if self.worker.is_alive(): raise RuntimeError("Studio supervisor did not stop")
        else: self.retire()
