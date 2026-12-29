"""Internal HUD candidate entry point; never publish as the stable HUD.

Live execution is explicit, with separate candidate state and the existing HUD
port. The qualification mode uses synthetic telemetry and starts no services.
"""
import argparse
import http.client
import re
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import time
import threading
import tkinter as tk
from types import SimpleNamespace
# Source-only runner and the Windows packager share the Scout mailbox contract.
if not getattr(sys,"frozen",False):
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"standalone"/"scout"))
from hud_desktop import HudEndpoint,management_root,PROFILES as DESKTOP_PROFILES
import mongrel_hud as hud
from hud_candidate_controls import (CandidateControls,CandidateSupervisor,desktop_card,desktop_button,desktop_label,
    DESKTOP_BG,DESKTOP_CARD,DESKTOP_MUTED,DESKTOP_ACCENT)
from studio_layout import defaults,replace_panel,save
from advanced_controller import view as advanced_controller_view,apply as advanced_controller_apply,attach_profile_dashboard
from legacy_takeover import gate_window

def stable_voice_root(store):
    # Use only the established sibling install for the same Windows user.
    parent=store.path.parent
    return parent.parent/"MongrelHUD" if parent.name=="MongrelHUD-Candidate" else None


def import_stable_voice_settings(store):
    root=stable_voice_root(store)
    if root is None or store.data.get("advancedVoiceImportV1"):
        return
    try:
        with (root/"state.json").open("rb") as source:
            raw=source.read(16*1024*1024+1)
        if len(raw)>16*1024*1024:
            return
        old=json.loads(raw)
        if not isinstance(old,dict):
            return
        profiles=dict(store.data.get("voiceProfiles") or {}) if isinstance(store.data.get("voiceProfiles"),dict) else {}
        prior=old.get("voiceProfiles")
        if isinstance(prior,dict):
            for key,settings in prior.items():
                if isinstance(key,str) and len(key)<=110 and isinstance(settings,dict) and key not in profiles:
                    profiles[key]=hud.normalized_voice_settings(settings)
        voice=store.data.get("voice")
        if voice==hud.normalized_voice_settings(hud.default_voice_settings()) and isinstance(old.get("voice"),dict):
            voice=hud.normalized_voice_settings(old["voice"])
        # Only configuration, never speech schedules, events, auth or layout.
        with store.lock:
            store.data.update(voice=voice,voiceProfiles=profiles,advancedVoiceImportV1=True)
            store.save()
    except (OSError,ValueError,TypeError,OverflowError,RecursionError):
        # A bad or absent stable state must not prevent advanced HUD starting.
        return


class CandidateHud(hud.MongrelHudApp):
    def poll_scout_events(self,state):
        # The parent stores a successfully parsed snapshot before calling here.
        # A bounded, loopback-only acknowledgement does not alter reporting,
        # journal cursors, or source state. Older Scouts do not advertise it.
        self.confirm_scout_receipt(state)
        return super().poll_scout_events(state)

    def confirm_scout_receipt(self,state):
        capabilities=state.get("supportedCapabilities")
        session=state.get("sessionId")
        if (not isinstance(capabilities,list) or "hudStateReceipt" not in capabilities
                or not isinstance(session,str) or not re.fullmatch(r"[0-9a-f]{32}",session)):
            return
        now=time.monotonic()
        previous=getattr(self,"_scout_receipt_attempt",None)
        if previous is not None and previous[0]==session and 0<=now-previous[1]<3:
            return
        self._scout_receipt_attempt=(session,now)
        connection=http.client.HTTPConnection("127.0.0.1",43857,timeout=0.25)
        try:
            connection.request("GET","/v1/state-receipt",headers={"X-Mongrel-HUD-Session":session})
            connection.getresponse()
        except (OSError,http.client.HTTPException):
            pass
        finally:
            connection.close()

    def _kokoro_read_root(self):
        root=self._kokoro_install_root()
        if root.exists() or self.store.data.get("advancedKokoroReuseDisabled"):
            return root
        stable=stable_voice_root(self.store)
        return stable/"voices"/"kokoro" if stable is not None else root

    def _kokoro_paths(self):
        return self._find_kokoro_paths(self._kokoro_read_root())

    def _refresh_voice_pack_status(self):
        super()._refresh_voice_pack_status()
        root=self._kokoro_read_root()
        if root!=self._kokoro_install_root():
            size=self._directory_size(root)
            with self.voice_pack_lock:
                if not self.voice_pack_status.get("active") and self.voice_pack_status.get("installed"):
                    self.voice_pack_status.update(message="Using existing Stable HUD Kokoro voice pack.",
                        installedBytes=size)

    def remove_voice_pack(self):
        with self.voice_pack_lock:
            if self.voice_pack_status.get("active"):
                raise ValueError("voice_pack_busy")
        # Opt out of reuse; inherited removal affects advanced files only.
        with self.store.lock:
            self.store.data["advancedKokoroReuseDisabled"]=True
            self.store.save()
        return super().remove_voice_pack()

    def __init__(self,store,controller,sidecar,layout,takeover=False,*,user_runtime=None):
        channel=self._installed_channel_launcher()
        self._advanced_launcher,self._advanced_sequence=channel or (None,0)
        self._advanced_update_lock=threading.Lock()
        self._advanced_offer=None
        self._advanced_ready=None
        self._advanced_busy=False
        self._advanced_update_text=f"Installed advanced build {self._advanced_sequence}"
        self._advanced_download_percent=None
        self._advanced_progress_bar=None
        self._advanced_auto_restart=False
        self._studio_close_deadline=None
        self._controller_studio_requested=threading.Event()
        self._advanced_result=None
        if self._advanced_launcher:
            from advanced_setup import take_in_app_result
            self._advanced_result=take_in_app_result(self._advanced_launcher.parent)
            if self._advanced_result:self._advanced_update_text=self._advanced_result["message"]
        import_stable_voice_settings(store)
        super().__init__(store,controller)
        if user_runtime is not None and takeover:
            raise ValueError("User-managed runtime cannot suppress legacy instruments")
        self.candidate_supervisor=CandidateSupervisor(self,layout,sidecar,user_runtime=user_runtime)
        self.user_runtime=user_runtime
        self.candidate_sidecar=sidecar
        self.candidate_layout=layout
        self.candidate_controls=None
        self.desktop_management=HudEndpoint(management_root()) if self._advanced_launcher and user_runtime is None else None
        if self._advanced_result and self._advanced_result["resumeAdvanced"] and user_runtime is None:
            self.candidate_supervisor.enabled.set()
        self.legacy_hidden_for_refresh=self.candidate_supervisor.legacy_hidden()
        if takeover:
            from legacy_takeover import install_route_gate
            install_route_gate(self,self.candidate_supervisor)

    @staticmethod
    def _installed_channel_launcher():
        # Only the official prebuilt channel may activate this updater.
        if not getattr(sys,"frozen",False) or not os.environ.get("LOCALAPPDATA"):
            return None
        from advanced_install import valid_release,MANIFEST,MAX_MANIFEST,HUD
        from sidecar_install import pointer,read_json
        root=Path(os.environ["LOCALAPPDATA"])/"MongrelHUD-Advanced"
        try:
            commit=pointer(root)["active"]
            if commit is None: return None
            directory=root/"versions"/commit
            if Path(sys.executable).resolve()!=(directory/HUD).resolve():
                return None
            manifest=valid_release(read_json(directory/MANIFEST,MAX_MANIFEST))
            launcher=root/"MongrelHUDAdvanced.exe"
            if manifest["commit"]==commit and launcher.is_file():
                return launcher,manifest["sequence"]
        except (OSError,ValueError):
            pass
        return None

    def _update_progress(self,message,percent=None):
        # Worker publishes text only. The Tk owner renders it on its normal tick.
        with self._advanced_update_lock:
            if self._advanced_busy:
                self._advanced_update_text=message
                self._advanced_download_percent=percent

    def _update_finished(self,text,*,offer=None,ready=None):
        with self._advanced_update_lock:
            self._advanced_update_text=text
            self._advanced_download_percent=None
            self._advanced_offer=offer
            self._advanced_ready=ready
            self._advanced_auto_restart=ready is not None
            self._advanced_busy=False

    def check_for_update(self,manual=True):
        # Never consult the stable rolling channel or open another window.
        if not manual or not self._advanced_launcher:return
        with self._advanced_update_lock:
            if self._advanced_busy or self._advanced_ready:return
            self._advanced_busy=True
            self._advanced_offer=None
            self._advanced_update_text="Checking for advanced updates…"
            self._advanced_download_percent=None
        self._apply_update_status_ui()
        def check_worker():
            try:
                from advanced_setup import current_sequence
                from advanced_update import check
                sequence=current_sequence(self._advanced_launcher.parent)
                offer=check(sequence,progress=self._update_progress)
                message=(f"Build {offer['sequence']} available ({round(offer['size']/1024**2)} MB)."
                         if offer else f"Build {sequence} · up to date")
                self._update_finished(message,offer=offer)
            except Exception as exc:
                self._update_finished("Update check failed ("+type(exc).__name__+").")
        threading.Thread(target=check_worker,name="AdvancedUpdateCheck",daemon=True).start()

    def controller_state(self):
        state=super().controller_state()
        if getattr(self,"candidate_controls",None) is not None:
            state["advancedLayout"]=advanced_controller_view(self,pending=self._controller_studio_requested)
        return attach_profile_dashboard(state)

    def advanced_overlay_action(self,body):
        if getattr(self,"candidate_controls",None) is None:
            raise ValueError("advanced_controls_not_ready")
        return advanced_controller_apply(self,body,pending=self._controller_studio_requested)

    def _studio_open(self):
        controls=self.candidate_controls
        if controls is None:return False
        with controls.lock:
            return bool(controls.editor_worker and controls.editor_worker.is_alive()
                        or controls.studio is not None and controls.studio.poll() is None)

    def install_available_update(self):
        if not self._advanced_launcher:return
        with self._advanced_update_lock:
            if self._advanced_busy:return
            offer=self._advanced_offer
            ready=self._advanced_ready
        if ready:
            self._studio_close_deadline=None
            with self._advanced_update_lock:
                self._advanced_auto_restart=True
            self._apply_update_status_ui()
            return
        if not offer:
            self.check_for_update(True)
            return
        with self._advanced_update_lock:
            self._advanced_busy=True
            self._advanced_update_text="Preparing verified update…"
            self._advanced_download_percent=None
        self._apply_update_status_ui()
        def prepare_worker():
            try:
                from advanced_setup import prepare_in_app
                ready=prepare_in_app(self._advanced_launcher.parent,offer,progress=self._update_progress)
                self._update_finished("Verified update ready. Restart HUD to apply.",ready=ready)
            except Exception as exc:
                self._update_finished("Update download failed ("+type(exc).__name__+").",offer=offer)
        threading.Thread(target=prepare_worker,name="AdvancedUpdateDownload",daemon=True).start()

    def _restart_with_update(self,ready):
        # Only the main Tk thread invokes this method. The separate
        # versioned updater is headless and waits for graceful shutdown.
        if self._studio_open():return
        with self._advanced_update_lock:self._advanced_auto_restart=False
        target,request=ready
        env=os.environ.copy()
        env.pop("PYTHONHOME",None);env.pop("PYTHONPATH",None)
        env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
        args=[str(target),"--apply-restart",str(request)]
        if self.candidate_supervisor.enabled.is_set():args.append("--resume-advanced")
        try:
            subprocess.Popen(args,cwd=str(self._advanced_launcher.parent),env=env)
        except OSError:
            self._update_finished("Could not start verified updater. Try again.",ready=ready)
            with self._advanced_update_lock:self._advanced_auto_restart=False
            return
        with self._advanced_update_lock:
            self._advanced_ready=None
            self._advanced_offer=None
            self._advanced_busy=True
            self._advanced_update_text="Restarting HUD…"
        self.root.after_idle(self.root.destroy)

    def _apply_update_status_ui(self):
        with self._advanced_update_lock:
            busy=self._advanced_busy
            offer=self._advanced_offer
            ready=self._advanced_ready
            message=self._advanced_update_text
            percent=self._advanced_download_percent
            auto=self._advanced_auto_restart
        if auto and ready and not busy:
            if not self._studio_open():
                self._restart_with_update(ready)
                return
            if self._studio_close_deadline is None:
                controls=self.candidate_controls
                with controls.lock:
                    child=controls.studio
                    request=getattr(child,"studio_save_request",None)
                    launching=bool(controls.editor_worker and controls.editor_worker.is_alive())
                if launching:
                    message="Waiting for Overlay Studio to finish opening…"
                elif request is not None:
                    try:
                        request.write_bytes(b"save-close")
                        self._studio_close_deadline=time.monotonic()+20
                    except OSError:
                        self._studio_close_deadline=0
                    message="Saving Overlay Studio and restarting…"
                else:
                    self._studio_close_deadline=0
            elif time.monotonic()<self._studio_close_deadline:
                message="Saving Overlay Studio and restarting…"
            if self._studio_close_deadline is not None and time.monotonic()>=self._studio_close_deadline:
                message="Studio did not finish saving. Resolve its save dialog, then retry."
                with self._advanced_update_lock:
                    self._advanced_auto_restart=False
                    self._advanced_update_text=message
        if self.update_label:
            self.update_label.config(text=message if self._advanced_launcher
                else "Local candidate · no downloadable update channel",wraplength=275,justify="left")
        if self.update_label and self._advanced_launcher:
            bar=self._advanced_progress_bar
            if busy and type(percent) is int and 0<=percent<=100:
                if bar is None:
                    update_box=self.update_label.master
                    bar=self._advanced_progress_bar=tk.Frame(update_box.master,height=7,bg="#253b50")
                    bar.pack_propagate(False)
                    bar.fill_bar=tk.Frame(bar,bg="#62c8ff")
                bar.fill_bar.place(relx=0,rely=0,relwidth=percent/100,relheight=1)
                if not bar.winfo_manager():bar.pack(fill="x",padx=18,pady=(3,0),after=self.update_label.master)
            elif bar is not None and bar.winfo_manager():bar.pack_forget()
        if self.update_button:
            text="Working…" if busy else "Restart to update" if ready else f"Update & restart ({offer['sequence']})" if offer else "Check for Update"
            self.update_button.config(text=text,state="normal" if self._advanced_launcher and not busy else "disabled",
                command=self.install_available_update)

    def _build_desktop_window(self,root):
        """Build only the Advanced dashboard; do not inherit legacy-only layout controls."""
        self.root=root
        root.title("Mongrel HUD · Advanced" if self._advanced_launcher else "Mongrel HUD · Internal Advanced Candidate")
        root.configure(bg=DESKTOP_BG)
        # Let Tk request the height required by actual fonts, DPI and status
        # messages rather than clipping the footer in a fixed-size window.
        root.minsize(500,1)
        header=tk.Frame(root,bg=DESKTOP_BG)
        header.pack(fill="x",padx=18,pady=(14,10))
        tk.Label(header,text="MONGREL HUD",bg=DESKTOP_BG,fg=DESKTOP_ACCENT,
            font=("Segoe UI",18,"bold")).pack(anchor="w")
        desktop_label(header,f"Advanced HUD · Build {self._advanced_sequence}" if self._advanced_launcher
            else "Advanced HUD · Local candidate",color=DESKTOP_MUTED).pack(anchor="w",pady=(1,6))
        self.status_label=desktop_label(header,"Scout: WAITING")
        self.status_label.pack(anchor="w")
        self.profile_label=desktop_label(header,"Profile: COMBAT")
        self.profile_label.pack(anchor="w",pady=(2,0))

        self.candidate_controls=CandidateControls(root,self.candidate_supervisor,
            self.candidate_sidecar,self.candidate_layout,user_runtime=self.user_runtime,
            master_toggle=self.toggle_overlay)

        controller=desktop_card(root,"IPAD CONTROLLER")
        desktop_label(controller,hud.CONTROLLER_STABLE_URL,color=DESKTOP_MUTED).pack(anchor="w",padx=12)
        self.pin_label=tk.Label(controller,text=f"Pairing PIN: {self.pin}",bg=DESKTOP_CARD,
            fg=DESKTOP_ACCENT,font=("Segoe UI",12,"bold"))
        self.pin_label.pack(anchor="w",padx=12,pady=(4,0))
        self.paired_label=desktop_label(controller,color=DESKTOP_MUTED)
        self.paired_label.pack(anchor="w",padx=12,pady=(0,5))
        self._refresh_pairing_label()
        desktop_button(controller,"Connect / Reconnect Controller",self.show_controller_connection).pack(fill="x",padx=12)
        pairing=tk.Frame(controller,bg=DESKTOP_CARD)
        pairing.pack(fill="x",padx=12,pady=(6,10))
        desktop_button(pairing,"Pair New Device",self.regenerate_pin).pack(side="left",padx=(0,6))
        desktop_button(pairing,"Forget Paired Devices",self.forget_paired_devices).pack(side="right")

        updates=desktop_card(root,"UPDATES")
        update_box=tk.Frame(updates,bg=DESKTOP_CARD)
        update_box.pack(fill="x",padx=12,pady=(0,10))
        update_box.columnconfigure(0,weight=1)
        self.update_label=desktop_label(update_box,self._advanced_update_text,color=DESKTOP_MUTED,wraplength=275)
        self.update_label.grid(row=0,column=0,sticky="w",padx=(0,8))
        self.update_button=desktop_button(update_box,"Check for Update",self.install_available_update)
        self.update_button.grid(row=0,column=1,sticky="e")

    def _create_panel_window(self,panel_id):
        super()._create_panel_window(panel_id)
        # Gate only candidate-owned Tk show operations, while keeping the
        # logical HUD layout and advanced renderer source visibility intact.
        if panel_id in self.panel_windows:
            window=self.panel_windows[panel_id]["window"]
            gate_window(window,lambda:self.legacy_hidden_for_refresh)
            if self.legacy_hidden_for_refresh: window.withdraw()

    def desktop_management_state(self):
        controls=self.candidate_controls
        if controls is None:return None
        with self.store.lock:
            profile=self.store.data.get("profile","combat")
        layout=self.layout_snapshot()
        with self.lock:
            connected=self.snapshot.connected
        with self._advanced_update_lock:
            busy=self._advanced_busy
            offer=self._advanced_offer
            ready=self._advanced_ready
            message=self._advanced_update_text
            percent=self._advanced_download_percent
        supervisor=self.candidate_supervisor
        with controls.lock:
            studio_launching=bool(controls.editor_worker and controls.editor_worker.is_alive())
            studio_message=controls.editor_status[:180]
            studio_percent=controls.editor_progress if studio_launching else None
        return {"build":self._advanced_sequence,"profile":profile,"profileOptions":list(DESKTOP_PROFILES),
            "advanced":supervisor.enabled.is_set(),"renderer":supervisor.status,
            "legacyDisabled":supervisor.legacy_hidden(),"legacyAvailable":supervisor.legacy_hide_available,
            "masterVisible":layout.get("masterVisible") is True,"locked":layout.get("locked") is True,
            "studioOpen":self._studio_open(),"studioLaunching":studio_launching,"studioMessage":studio_message,"studioPercent":studio_percent,"scoutConnected":connected is True,
            "updateBusy":busy,"updateOffered":offer is not None,"updateReady":ready is not None,
            "updateMessage":message[:180],"downloadPercent":percent if busy else None,
            "surfaceNavigation":True}

    def desktop_management_action(self,action):
        # Tk owner dispatch only. Existing methods retain all their validation,
        # settings preservation, and update/Studio coordination.
        controls=self.candidate_controls
        supervisor=self.candidate_supervisor
        if controls is None:return False
        if action=="window":
            self.root.deiconify()
            self.root.lift()
        elif action=="studio":controls.request_studio()
        elif action=="retry":controls.request_retry()
        elif action in ("advanced_on","advanced_off"):
            if supervisor.enabled.is_set()!=(action=="advanced_on"):
                controls.toggle_renderer()
        elif action in ("legacy_on","legacy_off"):
            if not supervisor.set_legacy_disabled(action=="legacy_off"):return False
            controls.refresh_now()
        elif action in ("show","hide"):self.set_master_overlay(action=="show")
        elif action in ("lock","unlock"):self.set_layout_locked(action=="lock")
        elif action.startswith("profile_"):self.set_profile(action.removeprefix("profile_"))
        elif action=="check_update":self.check_for_update(True)
        elif action=="install_update":self.install_available_update()
        else:return False
        return True

    def refresh_ui(self):
        if self._controller_studio_requested.is_set() and self.candidate_controls is not None:
            # Publish a busy state through the Studio worker before removing
            # the request flag, so no HTTP edit can race the editor startup.
            self.candidate_controls.request_studio()
            self._controller_studio_requested.clear()
        management=getattr(self,"desktop_management",None)
        if management is not None:
            management.tick(self.desktop_management_state,self.desktop_management_action,self.surface_local_request)
        self.legacy_hidden_for_refresh=self.candidate_supervisor.legacy_hidden()
        super().refresh_ui()
        # Withdraw windows that were already visible before the explicit
        # setting changed, including legacy panels whose normal refresh
        # would skip deiconify because the window is already mapped.
        if self.legacy_hidden_for_refresh:
            for panel in self.panel_windows.values():
                window=panel["window"]
                try:
                    if window.state()!="withdrawn": window.withdraw()
                except tk.TclError: pass

    def start_gui(self):
        self.candidate_supervisor.start()
        try:
            root=tk.Tk()
            self._build_desktop_window(root)
            for panel_id in hud.PANEL_IDS:
                self._create_panel_window(panel_id)
            root.after(1200,lambda:self.check_for_update(False))
            root.after(200,self.refresh_ui)
            root.mainloop()
        finally:
            try:
                if self.desktop_management:self.desktop_management.close()
                if self.candidate_controls: self.candidate_controls.close()
            finally:
                self.candidate_supervisor.stop()

class BackgroundMdns:
    """LAN discovery is optional and must never delay the usable HUD window."""
    def __init__(self,start,stop):
        self.stop_service=stop
        self.lock=threading.Lock()
        self.closed=False
        self.handle=None
        def run():
            handle=start()
            with self.lock:
                if not self.closed:
                    self.handle=handle
                    return
            stop(handle)
        self.thread=threading.Thread(target=run,name="CandidateHudMdns",daemon=True)
        self.thread.start()

    def close(self):
        with self.lock:
            self.closed=True
            handle,self.handle=self.handle,None
        if handle is not None:self.stop_service(handle)

def run_live(sidecar,layout,takeover,*,user_runtime=None):
    # Reserve the existing controller port BEFORE creating a HUD instance,
    # which starts background workers. Never run alongside the stable HUD.
    server=hud.HudControllerServer((hud.CONTROLLER_HOST,hud.CONTROLLER_PORT),hud.BaseHTTPRequestHandler)
    mdns=None
    serving=False
    try:
        data=Path(os.environ.get("LOCALAPPDATA") or Path.home())/"MongrelHUD-Candidate"
        controller=hud.resource_path("controller.html").read_text(encoding="utf-8")
        store=hud.open_local_store(data/"state.json")
        try:
            from studio_library import protect_existing
            protect_existing(layout)
        except (OSError,ValueError,TypeError,KeyError,RecursionError):
            # Do not alter an unreadable layout or stop Scout connectivity.
            print("Advanced saved layout recovery checkpoint unavailable",file=sys.stderr)
        app=CandidateHud(store,controller,sidecar,layout,takeover,user_runtime=user_runtime)
        server.RequestHandlerClass=hud.make_handler(app)
        threading.Thread(target=app.poll_scout,name="CandidateHudScoutPoll",daemon=True).start()
        threading.Thread(target=server.serve_forever,name="CandidateHudController",daemon=True).start()
        serving=True
        mdns=BackgroundMdns(hud._start_mdns_service,hud._stop_mdns_service)
        app.start_gui()
    finally:
        if mdns is not None:mdns.close()
        if serving: server.shutdown()
        server.server_close()

def _loaded_windows_module(pid,expected):
    """Qualification only: prove a native module was loaded from its local copy."""
    import ctypes
    from ctypes import wintypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    psapi=ctypes.WinDLL("psapi",use_last_error=True)
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    psapi.EnumProcessModulesEx.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.HMODULE),
        wintypes.DWORD,ctypes.POINTER(wintypes.DWORD),wintypes.DWORD]
    psapi.EnumProcessModulesEx.restype=wintypes.BOOL
    psapi.GetModuleFileNameExW.argtypes=[wintypes.HANDLE,wintypes.HMODULE,wintypes.LPWSTR,wintypes.DWORD]
    psapi.GetModuleFileNameExW.restype=wintypes.DWORD
    handle=kernel.OpenProcess(0x410,False,pid)  # query information + VM read
    if not handle:raise OSError("Unable to inspect synthetic qualification process")
    try:
        modules=(wintypes.HMODULE*2048)()
        size=wintypes.DWORD()
        if not psapi.EnumProcessModulesEx(handle,modules,ctypes.sizeof(modules),ctypes.byref(size),3):
            raise OSError("Unable to inspect loaded qualification libraries")
        if size.value>ctypes.sizeof(modules):raise ValueError("Library enumeration limit")
        expected=Path(expected).resolve()
        for module in modules[:size.value//ctypes.sizeof(wintypes.HMODULE)]:
            path=ctypes.create_unicode_buffer(32768)
            written=psapi.GetModuleFileNameExW(handle,module,path,len(path))
            if written and written<len(path) and Path(path.value).resolve()==expected:
                from sidecar_install import sha
                return sha(expected)
        raise ValueError("Expected local library not loaded: "+expected.name)
    finally:kernel.CloseHandle(handle)

def qualify(report,sidecar,*,user_runtime=None):
    result={"ok":False,"packaged":bool(getattr(sys,"frozen",False))}
    try:
        assert result["packaged"]
        assert "Mongrel" in hud.resource_path("controller.html").read_text(encoding="utf-8")
        # Exercise GEOS through the same frozen Python extension shipped with OCR.
        # No game journals, accounts or production services are touched.
        from shapely.geometry import Point
        assert 3.0<Point(0,0).buffer(1).area<3.2
        runtime=Path(sys.executable).parent/"_internal"
        geos=list(runtime.rglob("geos-*.dll"))
        assert len(geos)==1
        result["geosLoadedSHA256"]=_loaded_windows_module(os.getpid(),geos[0])
        with tempfile.TemporaryDirectory(prefix="hud-candidate-controls-") as tmp:
            layout=Path(tmp)/"studio.json"
            config=defaults();config["enabled"]=True
            config=replace_panel(config,"combat","navigation",{"visible":True,"width":.6,"height":.9,"scale":.75})
            save(layout,config)
            app=SimpleNamespace(lock=threading.RLock(),store=SimpleNamespace(lock=threading.RLock(),data={"profile":"combat"}),
                layout_snapshot=lambda:{"masterVisible":True,"locked":True},
                snapshot=SimpleNamespace(data={"system":{"name":"Synthetic system"}},connected=True),
                last_scout_success_monotonic=time.monotonic(),target_scan_status={})
            supervisor=CandidateSupervisor(app,layout,sidecar,user_runtime=user_runtime)
            root=tk.Tk()
            # Build the exact main Advanced desktop, not an isolated set of
            # renderer buttons. Synthetic callbacks keep pairing and settings inert.
            actions=[]
            visibility={"masterVisible":True,"locked":True}
            app.layout_snapshot=lambda:dict(visibility)
            app.toggle_overlay=lambda:visibility.update(masterVisible=not visibility["masterVisible"])
            app.candidate_supervisor=supervisor
            app.candidate_sidecar,app.candidate_layout=sidecar,layout
            app._advanced_launcher=True if user_runtime is None else None
            app._advanced_sequence=142
            app._advanced_update_text="Installed advanced build 142"
            app.user_runtime=user_runtime
            app.pin="012345"
            app._refresh_pairing_label=lambda:app.paired_label.config(text="Trusted devices: 2")
            app.show_controller_connection=lambda:actions.append("connect")
            app.regenerate_pin=lambda:actions.append("pair")
            app.forget_paired_devices=lambda:actions.append("forget")
            app.install_available_update=lambda:actions.append("update")
            CandidateHud._build_desktop_window(app,root)
            controls=app.candidate_controls
            root.update()
            def desktop_buttons(widget):
                for child in widget.winfo_children():
                    if isinstance(child,tk.Button):yield child
                    yield from desktop_buttons(child)
            buttons={str(w.cget("text")):w for w in desktop_buttons(root)}
            assert not any(t in buttons for t in ("Lock / Unlock Layout","Reset Position","Recover Off-Screen Overlays"))
            assert controls.toggle.winfo_ismapped() and controls.editor.winfo_ismapped()
            assert controls.toggle.winfo_rooty()==controls.editor.winfo_rooty()
            assert controls.toggle.winfo_rooty()<buttons["Connect / Reconnect Controller"].winfo_rooty()<app.update_button.winfo_rooty()
            for widget in buttons.values():
                assert widget.winfo_rootx()+widget.winfo_width()<=root.winfo_rootx()+root.winfo_width()+1
                assert widget.winfo_rooty()+widget.winfo_height()<=root.winfo_rooty()+root.winfo_height()+1
            assert not actions and visibility["masterVisible"] is True
            controls.master.invoke();controls.refresh_now()
            assert not visibility["masterVisible"] and controls.master.cget("text")=="Show all overlays"
            controls.master.invoke();controls.refresh_now()
            assert visibility["masterVisible"] and controls.master.cget("text")=="Hide all overlays"
            for text in ("Connect / Reconnect Controller","Pair New Device","Forget Paired Devices","Check for Update"):
                buttons[text].invoke()
            assert actions==["connect","pair","forget","update"]
            result["desktopPrimaryLayout"]=True
            # Exercise the actual update control on Tk's owner thread without
            # network access, installation, or any game data.
            label,button=app.update_label,app.update_button
            update_ui=SimpleNamespace(_advanced_update_lock=threading.Lock(),_advanced_busy=True,
                _advanced_offer=None,_advanced_ready=None,_advanced_update_text="Downloading · 42%",
                _advanced_download_percent=42,_advanced_auto_restart=False,_advanced_launcher=True,
                _advanced_progress_bar=None,update_label=label,update_button=button,install_available_update=lambda:None)
            CandidateHud._apply_update_status_ui(update_ui)
            assert update_ui._advanced_progress_bar.winfo_manager()=="pack"
            assert abs(float(update_ui._advanced_progress_bar.fill_bar.place_info()["relwidth"])-.42)<.001
            assert "42%" in label.cget("text")
            update_ui._advanced_download_percent=None
            update_ui._advanced_update_text="Verifying package SHA-256…"
            CandidateHud._apply_update_status_ui(update_ui)
            assert not update_ui._advanced_progress_bar.winfo_manager()
            update_ui._advanced_progress_bar.destroy()
            update_ui._advanced_progress_bar=None
            update_ui._advanced_busy=False
            update_ui._advanced_offer={"sequence":143}
            update_ui._advanced_update_text="Build 143 available (298 MB)."
            CandidateHud._apply_update_status_ui(update_ui)
            root.update()
            assert button.cget("text")=="Update & restart (143)" and str(button.cget("state"))=="normal"
            assert button.winfo_rootx()+button.winfo_width()<=root.winfo_rootx()+root.winfo_width()+1
            assert button.winfo_rooty()+button.winfo_height()<=root.winfo_rooty()+root.winfo_height()+1
            def wait(predicate,timeout=40):
                deadline=time.monotonic()+timeout
                while time.monotonic()<deadline:
                    with app.lock: app.last_scout_success_monotonic=time.monotonic()
                    root.update()
                    if predicate(): return
                    time.sleep(.05)
                raise RuntimeError("candidate control qualification timed out: "+supervisor.status)
            # Verify the actual Tk recovery panel and decode the exact image
            # that it displays. All addresses are synthetic local fixtures.
            import cv2
            qr_app=SimpleNamespace(root=root)
            actual_ipv4=hud.local_ipv4
            try:
                hud.local_ipv4=lambda:"192.168.10.24"
                hud.MongrelHudApp.show_controller_connection(qr_app)
                qr_window=qr_app._controller_connection_window
                def descendants(widget):
                    for child in widget.winfo_children():
                        yield child
                        yield from descendants(child)
                def qr_labels():
                    return [w for w in descendants(qr_window) if getattr(w,"qr_photo",None) is not None]
                def decode_codes():
                    decoded=[]
                    for index,label in enumerate(qr_labels()):
                        path=Path(tmp)/f"controller-qr-{index}.ppm"
                        label.qr_photo.write(str(path),format="ppm")
                        value,_,_=cv2.QRCodeDetector().detectAndDecode(cv2.imread(str(path)))
                        decoded.append(value)
                    return decoded
                wait(lambda:len(qr_labels())==2)
                assert decode_codes()==[hud.CONTROLLER_STABLE_URL,"http://192.168.10.24:43858"]
                hud.MongrelHudApp.show_controller_connection(qr_app)
                assert qr_app._controller_connection_window is qr_window
                refresh=next(w for w in descendants(qr_window) if isinstance(w,tk.Button)
                             and w.cget("text")=="Refresh network address")
                hud.local_ipv4=lambda:"10.2.0.15"
                refresh.invoke()
                wait(lambda:len(qr_labels())==2)
                assert decode_codes()==[hud.CONTROLLER_STABLE_URL,"http://10.2.0.15:43858"]
                hud.local_ipv4=lambda:"127.0.0.1"
                refresh.invoke()
                wait(lambda:str(refresh.cget("state"))=="normal")
                assert decode_codes()==[hud.CONTROLLER_STABLE_URL]
                assert any(isinstance(w,tk.Label) and w.cget("text")=="No usable LAN address"
                           for w in descendants(qr_window))
                result["controllerConnectionQR"]=True
            finally:
                hud.local_ipv4=actual_ipv4
                if getattr(qr_app,"_controller_connection_window",None) is not None:
                    qr_app._controller_connection_window.destroy()
            def nav_evidence():
                child=supervisor.child
                return (child.watchdog.lease.snapshot().get("navigation",{})
                        if child is not None and supervisor.status=="running" and child.watchdog is not None else {})
            def ready():
                row=nav_evidence()
                return row.get("verified") is True and bool(row.get("proof"))
            def standby():
                row=nav_evidence()
                return row.get("visible") is True and row.get("pending") is False and row.get("verified") is False
            try:
                supervisor.start()
                root.update()
                assert not supervisor.enabled.is_set()
                assert controls.status.cget("text")=="Advanced renderer off"
                assert controls.legacy_state.cget("text")=="Legacy overlays: enabled"
                assert ("USER-MANAGED RUNTIME" in controls.note.cget("text"))==(user_runtime is not None)
                controls.toggle.invoke()
                wait(standby)
                # Confirm the ghost is unverified, then exercise real route
                # evidence before proceeding with the installed-control tests.
                from datetime import datetime,timezone
                with app.lock:
                    app.snapshot.data.update(updatedAt=datetime.now(timezone.utc).isoformat(),
                        navigation={"active":True,"completed":False,"routeId":"synthetic-route",
                            "routeType":"galaxy_exact_jumps","currentSystem":"Synthetic system",
                            "destination":"Synthetic destination","nextSystem":"Synthetic destination",
                            "waypointIndex":0,"navigationTargetCount":1,"completedTargets":0,
                            "remainingTargets":1,"estimatedRemainingJumps":1},
                        siteFeed={"navigationRoute":{"id":"synthetic-route","routeType":"galaxy_exact_jumps",
                            "destination":"Synthetic destination","waypoints":[{"system":"Synthetic system"},
                                {"system":"Synthetic destination"}]}})
                wait(ready)
                # The health-verified Qt child must use its own local native
                # QtCore DLL, including when a separate user runtime is selected.
                from installed_preview import user_runtime_executable
                from sidecar_install import active_executable
                renderer_dir=(user_runtime_executable(sidecar,user_runtime).parent if user_runtime is not None
                    else active_executable(sidecar).parent)
                qt=list(renderer_dir.rglob("Qt6Core.dll"))
                assert len(qt)==1
                result["qtCoreLoadedSHA256"]=_loaded_windows_module(supervisor.child.proc.pid,qt[0])
                # Exercise actual Tk visibility without changing saved gates.
                legacy=tk.Toplevel(root)
                gate_window(legacy,supervisor.legacy_hidden)
                assert not supervisor.hide_legacy_requested.is_set()
                controls.legacy_toggle.invoke()
                if user_runtime is None:
                    wait(supervisor.legacy_hidden)
                    legacy.deiconify();root.update_idletasks()
                    assert legacy.state()=="withdrawn" and app.layout_snapshot()["masterVisible"] is True
                    controls.legacy_toggle.invoke()
                    legacy.deiconify();root.update_idletasks()
                    assert legacy.state()=="normal" and not supervisor.legacy_hidden()
                    assert not supervisor.hide_legacy_requested.is_set()
                    controls.legacy_toggle.invoke()
                    wait(supervisor.legacy_hidden)
                else:
                    assert controls.legacy_toggle.cget("state")=="disabled"
                    assert not supervisor.legacy_hidden()
                first=supervisor.child
                if user_runtime is None:
                    from hud_candidate_controls import load_legacy_disabled
                    assert load_legacy_disabled(supervisor.legacy_preference)
                    # A fresh supervisor sees the same explicit setting and
                    # keeps legacy off even before the advanced child starts.
                    fresh=CandidateSupervisor(app,layout,sidecar)
                    assert fresh.legacy_hidden() and not fresh.enabled.is_set()
                    app.layout_snapshot=lambda:{"masterVisible":False,"locked":False}
                    assert supervisor.legacy_hidden()
                    app.layout_snapshot=lambda:{"masterVisible":True,"locked":True}
                controls.retry.invoke()
                # A pending retry must not briefly reveal legacy windows.
                if user_runtime is None:
                    legacy.deiconify();root.update_idletasks()
                    assert legacy.state()=="withdrawn"
                wait(lambda: ready() and supervisor.child is not first)
                assert first.proc.poll() is not None
                second=supervisor.child
                controls.toggle.invoke()
                wait(lambda: supervisor.child is None and second.proc.poll() is not None)
                legacy.deiconify();root.update_idletasks()
                if user_runtime is None:
                    assert supervisor.legacy_hidden() and legacy.state()=="withdrawn"
                    assert controls.legacy_toggle.cget("state")=="normal"
                    assert controls.status.cget("text")=="Advanced renderer off"
                    assert controls.legacy_state.cget("text")=="Legacy overlays: disabled"
                    controls.legacy_toggle.invoke()
                    legacy.deiconify();root.update_idletasks()
                    assert not load_legacy_disabled(supervisor.legacy_preference)
                assert controls.status.cget("text")=="Advanced renderer off"
                assert controls.legacy_state.cget("text")=="Legacy overlays: enabled"
                assert legacy.state()=="normal" and not supervisor.legacy_hidden()
                assert not supervisor.hide_legacy_requested.is_set()
                legacy.destroy()
                # The official desktop mailbox invokes the same verified Studio
                # action from its Tk owner; the user-managed runtime remains separate.
                if user_runtime is None:
                    from hud_desktop import ScoutClient,BOOLS
                    mailbox=Path(tmp)/"desktop-management"
                    endpoint=HudEndpoint(mailbox)
                    client=ScoutClient(mailbox)
                    target=SimpleNamespace(root=root,candidate_controls=controls,candidate_supervisor=supervisor,profile="combat")
                    target.set_profile=lambda profile:setattr(target,"profile",profile)
                    def management_state():
                        return {**{key:False for key in BOOLS},"build":1,"profile":target.profile,"profileOptions":list(DESKTOP_PROFILES),
                                "renderer":supervisor.status,"legacyAvailable":True,"masterVisible":True}
                    endpoint.tick(management_state,lambda action:CandidateHud.desktop_management_action(target,action))
                    assert client.view()["available"]
                    for profile in ("ax","onfoot","combat"):
                        assert client.request("profile_"+profile)
                        endpoint.next_tick=0
                        endpoint.tick(management_state,lambda action:CandidateHud.desktop_management_action(target,action))
                        assert client.view()["available"] and client.view()["state"]["profile"]==profile and not client.view()["pending"]
                    assert client.request("studio")
                    endpoint.next_tick=0
                    endpoint.tick(management_state,lambda action:CandidateHud.desktop_management_action(target,action))
                    assert not client.view()["pending"] and client.view()["message"]=="Request accepted by Advanced HUD."
                    endpoint.close()
                    assert not client.view()["available"]
                    result["desktopManagementTest"]=True
                else:
                    controls.editor.invoke()
                    result["desktopManagementTest"]=False
                assert str(controls.editor.cget("state"))=="disabled"
                assert controls.editor.cget("text")=="Opening Studio…"
                wait(lambda: controls.studio is not None or controls.editor_status.startswith("Studio unavailable"))
                assert controls.studio is not None and controls.studio.poll() is None
                editor=controls.studio
                controls.editor.invoke()
                assert controls.studio is editor
                if user_runtime is None:
                    wait(lambda:controls.editor_ready_ms is not None)
                    assert "Studio ready" in controls.editor_status
                    assert controls.editor_verified_files>0 and controls.editor_verify_ms is not None
                    assert controls.editor_ready_ms>=controls.editor_verify_ms
                    result.update(studioReadyReceipt=True,studioVerificationProgress=True,
                        studioVerifyMs=controls.editor_verify_ms,studioReadyMs=controls.editor_ready_ms)
                result.update(ok=True,legacyDefault=True,enabled=True,retry=True,disabled=True,
                    studioLaunch=True,duplicateStudioPrevented=True,legacyVisibilityTest=True,stableVersion=hud.APP_VERSION,
                    userManagedRuntime=user_runtime is not None)
            finally:
                controls.close()
                try: supervisor.stop()
                finally:
                    # Only the synthetic test-owned editor, with no saved edits.
                    if controls.editor_worker: controls.editor_worker.join(timeout=10)
                    if controls.studio is not None and controls.studio.poll() is None:
                        controls.studio.terminate();controls.studio.wait(timeout=10)
                    root.destroy()
    except Exception as exc:
        result["ok"]=False
        result["error"]=type(exc).__name__+": "+str(exc)
    Path(report).write_text(json.dumps(result,indent=2),encoding="utf-8")
    return 0 if result["ok"] else 1

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--run",action="store_true")
    modes.add_argument("--qualify",type=Path)
    parser.add_argument("--sidecar-root",required=True,type=Path)
    parser.add_argument("--layout",type=Path)
    parser.add_argument("--user-runtime",type=Path,help="Explicit user-managed executable directory; no official integrity or update status")
    parser.add_argument("--route-director-takeover",action="store_true")
    args=parser.parse_args()
    runtime=args.user_runtime
    if runtime is not None:
        if args.route_director_takeover: parser.error("user runtime cannot suppress legacy overlays")
        from installed_preview import user_runtime_executable
        try: runtime=user_runtime_executable(args.sidecar_root,runtime).parent
        except (OSError,ValueError): parser.error("user runtime must be a separate local executable directory")
    if args.qualify is not None:
        if args.layout or args.route_director_takeover: parser.error("qualification is isolated")
        return qualify(args.qualify,args.sidecar_root,user_runtime=runtime)
    if args.layout is None: parser.error("explicit candidate layout required")
    run_live(args.sidecar_root.resolve(),args.layout.resolve(),args.route_director_takeover,user_runtime=runtime)
    return 0

if __name__=="__main__": raise SystemExit(main())


