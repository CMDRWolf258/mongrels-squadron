"""Explicit same-channel updates, with stopped reporting before candidate install."""
from concurrent.futures import ThreadPoolExecutor
import shutil
import sys
import json
import os
import tempfile
import time
from hashlib import sha256
from pathlib import Path
from website_credentials import CredentialStore,RavenCredentialStore,dpapi
import development_updater as updater

def update_blocker(app):
    if not updater.REPORTING_CAPABLE:
        return None
    if (getattr(app,"reporting_owned",False) or getattr(app,"reporting_action",None) is not None
            or getattr(getattr(app,"reporting",None),"capture",None) is not None):
        return "Stop and drain website reporting before updating."
    bridge=getattr(app,"hud_bridge",None)
    if getattr(getattr(bridge,"raven",None),"writer",None) is not None:
        return "Stop and drain Raven reporting before updating."
    for attr in ("website_dialog","raven_dialog","report_review_dialog"):
        dialog=getattr(app,attr,None)
        if dialog is not None and not dialog.closed:
            return "Close credential and report review windows before updating."
    if getattr(app,"surveyor_action",None) is not None:
        return "Allow the current Surveyor operation to finish before updating."
    return None

# A short-lived, protected, single-use receipt from an explicit verified update.
# Normal restarts never re-arm a reporting writer. No token is stored here.
RESUME_NAME="update-resume-v1.bin"
RESUME_SECONDS=900


def credential_digest(token):
    return sha256(token.encode("ascii")).hexdigest() if isinstance(token,str) and token else None


def write_resume(root,offer,scope,website,raven,telemetry,*,codec=dpapi):
    path=Path(root)/RESUME_NAME
    if not (website or raven):
        path.unlink(missing_ok=True)
        return
    payload={"sequence":offer["sequence"],"commit":offer["commit"],"scope":scope,
             "website":website,"raven":raven,"telemetry":telemetry is True,"created":time.time()}
    raw=codec(json.dumps(payload,separators=(",",":")).encode("utf-8"),True)
    if not 0<len(raw)<=16384:
        raise OSError("Update receipt could not be protected")
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix="update-resume-",delete=False) as f:
            temp=Path(f.name)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def take_resume(root,approved,*,codec=dpapi):
    path=Path(root)/RESUME_NAME
    try:
        with path.open("rb") as f:
            raw=f.read(16385)
        path.unlink()
        if not (approved and updater.REPORTING_CAPABLE and 0<len(raw)<=16384):
            return None
        data=json.loads(codec(raw,False))
        if (data["sequence"]!=updater.BUILD_SEQUENCE or data["commit"]!=updater.BUILD_COMMIT
                or not 0<=time.time()-data["created"]<=RESUME_SECONDS
                or not isinstance(data["scope"],dict)
                or not (data["website"] or data["raven"])):
            return None
        return data
    except (OSError,ValueError,TypeError,KeyError,UnicodeError):
        return None


def matching_credential(root,store,digest):
    token,state=store(root).load()
    return token if state=="loaded" and digest and credential_digest(token)==digest else None


def restore_reporting(app,receipt):
    """Restore each healthy writer once, waiting for qualified bridge evidence."""
    if time.time()-receipt["created"]>RESUME_SECONDS:
        app.reporting_message="Update reporting restore expired; reconnect when ready."
        return True
    snap=app.last_snapshot or {}
    if (not snap.get("hudCompatibilityReady") or app.reader is None
            or app.reporting_action is not None or app.surveyor_action is not None):
        return False
    if app.integration_scope()!=receipt["scope"]:
        app.reporting_message="Update reporting restore skipped: commander or journal folder changed."
        return True
    if receipt["website"]:
        token=matching_credential(app.preferences_root,CredentialStore,receipt["website"])
        # Each writer is restored at most once, even while waiting for the
        # other bridge to qualify. A website action can complete asynchronously.
        receipt["website"]=None
        if not token or not app.request_reporting_start(token,confirmed=True,resume_pending=True,
                                              share_telemetry=receipt["telemetry"]):
            app.reporting_message="Update website reporting restore needs review."
    if receipt["raven"]:
        key=matching_credential(app.preferences_root,RavenCredentialStore,receipt["raven"])
        bridge=app.hud_bridge
        from raven_runtime import update_review_required
        commander=receipt["scope"]["commander"]
        if not key or update_review_required(app.preferences_root,commander):
            outcome="review"
        elif bridge is None and getattr(app,"restore_pending",False):
            return False
        elif bridge is None:
            outcome="unavailable"
        else:
            outcome=bridge.resume_raven_reporting(key,commander)
            if outcome=="waiting":
                return False
        receipt["raven"]=None
        if outcome!="restored":
            app.settings_text.set("Update Raven restore needs review. Saved key was retained.")
        else:
            app.settings_text.set("Raven reporting restored after update.")
    return True


class UpdateController:
    """Single engine-owned update state; native and Command Deck share it.

    No renderer-provided URL, asset, path or package is accepted. The existing
    updater chooses and verifies the same-channel offer before installation.
    All transitions except network/file work run on the desktop owner thread.
    """
    def __init__(self,app):
        self.app=app
        self.channel="reporting candidate" if updater.REPORTING_CAPABLE else "development"
        self.available=bool(getattr(sys,"frozen",False) and updater.BUILD_SEQUENCE>0)
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutUpdate")
        self.future=None
        self.phase="idle" if self.available else "unavailable"
        self.message="Check for verified updates." if self.available else "Install a stamped release to enable updates."
        self.offer=None
        self.staged=None
        self.closed=False
        self.revision=0
        self.handoff_prepared=False
        self.drain_deadline=None

    def view(self):
        return {"phase":self.phase,"message":self.message,"revision":self.revision,
                "canCheck":self.available and not self.closed and self.future is None and self.staged is None,
                "canInstall":not self.closed and self.future is None and self.phase not in ("draining","installing") and (self.offer is not None or self.staged is not None),
                "installLabel":"Install and restart" if self.staged is not None else "Update and restart"}

    def check(self):
        if not self.view()["canCheck"]:
            return False
        self.revision+=1
        self.offer=None
        self.phase="checking"
        self.message="Checking official "+self.channel+" releases…"
        self.future=self.executor.submit(updater.check)
        return True

    def install(self):
        if not self.view()["canInstall"]:
            return False
        self.revision+=1
        if self.staged is not None:
            self.phase="draining"
            self.message="Verified update. Finishing active reporting and saving connections…"
            self.drain_deadline=time.monotonic()+90
            self._advance_handoff()
            return True
        self.phase="downloading"
        self.message="Downloading and verifying the update…"
        self.future=self.executor.submit(updater.download,self.offer,self.app.preferences_root/"updates")
        return True

    def _handoff_blocked(self,message):
        self.phase="ready"
        self.message=message
        self.revision+=1
        return True

    def _advance_handoff(self):
        app=self.app
        if updater.REPORTING_CAPABLE:
            if time.monotonic()>=self.drain_deadline:
                return self._handoff_blocked("Reporting did not finish in time. Resolve outstanding operations, then retry.")
            if getattr(app,"reporting_action",None) is not None or getattr(app,"surveyor_action",None) is not None:
                return False
            bridge=getattr(app,"hud_bridge",None)
            reporting=getattr(app,"reporting",None)
            capture=getattr(reporting,"capture",None)
            if not self.handoff_prepared:
                website=None
                raven=None
                if getattr(app,"reporting_owned",False) or capture is not None:
                    if capture is None or not capture.active or capture.send_blocked:
                        return self._handoff_blocked("Website reporting needs review before this update.")
                    website=credential_digest(capture.transport._token)
                    if not matching_credential(app.preferences_root,CredentialStore,website):
                        return self._handoff_blocked("Save the active website credential before updating to restore the connection.")
                # Raven's queue is process-local. Let the journal/bridge worker
                # drain it normally; never clear queued/in-flight deliveries.
                if bridge is not None:
                    with bridge.lock:
                        runtime=bridge.raven
                        writer=runtime.writer if runtime is not None else None
                        if writer is not None:
                            # A blocked writer already stopped sending; let
                            # any in-flight operation finish, keep its original
                            # ledger and persist a scoped review notice. Update
                            # installation is independent of delivery review.
                            if writer.queue or writer.future is not None:
                                return False
                            if writer.blocked:
                                try:
                                    runtime.mark_update_review()
                                except (OSError,ValueError):
                                    return self._handoff_blocked("Could not preserve Raven review status. Current installation unchanged.")
                                self.message="Verified update. Raven reporting will remain paused for delivery review."
                            else:
                                raven=credential_digest(writer.key)
                                if not matching_credential(app.preferences_root,RavenCredentialStore,raven):
                                    return self._handoff_blocked("Save the active Raven credential before updating to restore the connection.")
                        try:
                            self._prepare_receipt(website,raven,reporting)
                        except (OSError,ValueError):
                            return self._handoff_blocked("Could not protect update connection settings. Current installation unchanged.")
                        if writer is not None:
                            runtime.stop_reporting()
                else:
                    try:
                        self._prepare_receipt(website,None,reporting)
                    except (OSError,ValueError):
                        return self._handoff_blocked("Could not protect update connection settings. Current installation unchanged.")
                self.handoff_prepared=True
                # Dialog close clears only unsubmitted input, never saved keys.
                for attr in ("website_dialog","raven_dialog","report_review_dialog"):
                    dialog=getattr(app,attr,None)
                    if dialog is not None and not dialog.closed:
                        dialog.close()
                if website:
                    if not app.request_reporting_stop():
                        return self._handoff_blocked("Website reporting could not stop safely. Check reporting status.")
                    return False
            if getattr(app,"reporting_owned",False) or getattr(getattr(app,"reporting",None),"capture",None) is not None:
                return False
            if bridge is not None:
                with bridge.lock:
                    if getattr(bridge.raven,"writer",None) is not None:
                        return self._handoff_blocked("Raven reporting was restarted during the update. Stop it and retry.")
        app.pending_update_setup=self.staged
        self.staged=None
        self.offer=None
        self.phase="installing"
        self.message="Package verified. Installing update…"
        app.close()
        return True

    def _prepare_receipt(self,website,raven,reporting):
        scope=self.app.integration_scope() if website or raven else None
        if (website or raven) and not scope:
            raise ValueError("Current reporting scope unavailable")
        write_resume(self.app.preferences_root,self.offer,scope,website,raven,
                     getattr(reporting,"telemetry",None) is not None)

    def poll(self):
        if self.closed:
            return False
        if self.phase=="draining":
            return self._advance_handoff()
        if self.future is None or not self.future.done():
            return False
        self.revision+=1
        future,self.future=self.future,None
        phase=self.phase
        try:
            result=future.result()
        except Exception as exc:
            downloading=phase=="downloading"
            self.phase="download_failed" if downloading else "check_failed"
            self.message=("Update download failed: " if downloading else "Update check failed: ")+updater.failure_reason(exc,downloading=downloading)+" Current installation unchanged."
            return True
        if phase=="checking":
            self.offer=result
            if result is None:
                self.phase="current"
                self.message="Up to date — no newer verified "+self.channel+" build found (installed build "+str(updater.BUILD_SEQUENCE)+")."
            else:
                self.phase="offered"
                self.message=self.channel.capitalize()+" build "+str(result["sequence"])+" · "+result["commit"][:12]+" is available. Unsigned, checksum-verified package."
        elif phase=="downloading":
            self.staged=result
            self.phase="ready"
            self.message="Package verified. Ready to install."
            # The user's explicit update action covers download and restart;
            # recheck all writer/dialog blockers immediately before applying.
            self.install()
        return True

    @staticmethod
    def _discard_download(future):
        try:
            setup=future.result()
            shutil.rmtree(setup.parent,ignore_errors=True)
        except Exception:
            pass

    def close(self):
        if self.closed:
            return
        self.closed=True
        future,self.future=self.future,None
        if future is not None:
            if self.phase=="downloading":
                future.add_done_callback(self._discard_download)
            future.cancel()
        if self.staged is not None:
            shutil.rmtree(self.staged.parent,ignore_errors=True)
            self.staged=None
        if not getattr(self.app,"pending_update_setup",None):
            try: (self.app.preferences_root/RESUME_NAME).unlink(missing_ok=True)
            except OSError: pass
        self.offer=None
        self.executor.shutdown(wait=False,cancel_futures=True)
