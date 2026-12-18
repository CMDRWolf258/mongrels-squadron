"""Explicit same-channel updates, with stopped reporting before candidate install."""
from concurrent.futures import ThreadPoolExecutor
import shutil
import sys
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

    def view(self):
        return {"phase":self.phase,"message":self.message,"revision":self.revision,
                "canCheck":self.available and not self.closed and self.future is None and self.staged is None,
                "canInstall":not self.closed and self.future is None and (self.offer is not None or self.staged is not None),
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
        blocker=update_blocker(self.app)
        if blocker:
            self.message=blocker+" Then select "+self.view()["installLabel"]+" again."
            return False
        if self.staged is not None:
            self.app.pending_update_setup=self.staged
            self.staged=None
            self.offer=None
            self.phase="installing"
            self.message="Package verified. Installing update…"
            self.app.close()
            return True
        self.phase="downloading"
        self.message="Downloading and verifying the update…"
        self.future=self.executor.submit(updater.download,self.offer,self.app.preferences_root/"updates")
        return True

    def poll(self):
        if self.closed or self.future is None or not self.future.done():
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
        self.offer=None
        self.executor.shutdown(wait=False,cancel_futures=True)
