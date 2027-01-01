"""Explicit same-channel updates, with stopped reporting before candidate install."""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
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
# A clean user-initiated exit can also carry previously qualified ownership.
# Neither credential presence nor an unexpected process exit grants authority.
# No token is stored here.
RESUME_NAME="update-resume-v1.bin"
RESUME_SECONDS=900
RESTART_SECONDS=30*24*60*60

def receipt_lifetime(receipt):
    return RESTART_SECONDS if receipt.get("kind")=="restart" else RESUME_SECONDS


def credential_digest(token):
    return sha256(token.encode("ascii")).hexdigest() if isinstance(token,str) and token else None


def write_resume(root,offer,scope,website,raven,telemetry,*,codec=dpapi,wait_for_game=False):
    payload={"sequence":offer["sequence"],"commit":offer["commit"],"scope":scope,
             "website":website,"raven":raven,"telemetry":telemetry is True,"created":time.time()}
    if wait_for_game:
        # A deliberate clean update may be done while Elite is closed.
        # Use the existing scoped ordinary-restart lifetime, with its
        # additional fresh-journal qualification before granting authority.
        payload["kind"]="restart"
    save_resume(root,payload,codec=codec)


def save_resume(root,payload,*,codec=dpapi):
    """Atomically retain only unclaimed services, without extending consent."""
    path=Path(root)/RESUME_NAME
    if not (payload["website"] or payload["raven"]):
        path.unlink(missing_ok=True)
        return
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


def take_resume(root,approved,*,codec=dpapi,retain=False):
    path=Path(root)/RESUME_NAME
    try:
        with path.open("rb") as f:
            raw=f.read(16385)
    except OSError:
        return None
    data=None
    try:
        if approved and updater.REPORTING_CAPABLE and 0<len(raw)<=16384:
            candidate=json.loads(codec(raw,False))
            if (candidate["sequence"]==updater.BUILD_SEQUENCE and candidate["commit"]==updater.BUILD_COMMIT
                    and 0<=time.time()-candidate["created"]<=receipt_lifetime(candidate)
                    and candidate.get("kind","update") in ("update","restart")
                    and isinstance(candidate["scope"],dict)
                    and (candidate["website"] or candidate["raven"])):
                data=candidate
        # An interrupted initial startup must not discard the still-valid
        # receipt. The desktop instance lock prevents concurrent consumers.
        # Each service claims its portion durably immediately before arming.
        if data is None or not retain:
            path.unlink(missing_ok=True)
        return data
    except (OSError,ValueError,TypeError,KeyError,UnicodeError):
        try: path.unlink(missing_ok=True)
        except OSError: pass
        return None


def claim_resume(root,receipt,service,*,persist,codec=dpapi):
    """Clear a service before granting authority, not after an external write."""
    if receipt.get(service) is None:
        return True
    remaining={**receipt,service:None}
    if persist:
        try:
            save_resume(root,remaining,codec=codec)
        except (OSError,ValueError):
            return False
    receipt[service]=None
    return True


def cancel_resume(app,service,*,codec=dpapi):
    if service=="website":
        probe=getattr(app,"website_restore_probe",None)
        if probe is not None:probe.cancel()
    receipt=getattr(app,"update_resume",None)
    if receipt is None or not receipt.get(service):
        return True
    if claim_resume(app.preferences_root,receipt,service,persist=True,codec=codec):
        if service=="raven":
            app.raven_restore_status="cancelled"
        return True
    # A failed durable cancellation must never grant authority in this run.
    receipt[service]=None
    try:
        (app.preferences_root/RESUME_NAME).unlink(missing_ok=True)
        receipt["website"]=receipt["raven"]=None
        return True
    except OSError:
        receipt["invalidated"]="cancelled"
        if service=="raven":
            app.raven_restore_status="storage_failed"
        return False

def matching_credential(root,store,digest):
    token,state=store(root).load()
    return token if state=="loaded" and digest and credential_digest(token)==digest else None


def close_reporting_for_restart(reporting,root,scope):
    """Run on the journal executor after its final poll, then close ownership.
    Only an already qualified writer with the same saved credential may be
    carried into the next ordinary launch. A proven market-only lane can
    resume, but the durable outbox must independently revalidate its scope
    and keep rejected ordered reports in review.
    """
    website=None
    telemetry=False
    try:
        capture=reporting.capture
        reader=reporting.reader
        if capture is not None:
            # Recording the final in-flight outcome must precede the health
            # decision: an ambiguous send cannot grant an updater resume.
            capture.delivery_stop.set()
            capture.finish_delivery(wait=True)
        if (scope and capture is not None and reader is not None
                and capture.commander==scope["commander"]
                and str(reader.directory.resolve())==scope["directory"]
                and capture._delivery_allowed()
                and (not capture.send_blocked or getattr(capture,"market_only",False) is True)
                and not reporting.stopping.is_set()
                and (not getattr(reporting,"update_stopping",None) or not reporting.update_stopping.is_set()
                     or (reader._caught_up and not reader.partial_line and not reader.discarding
                         and not (reader.activity and reader.activity.gap)))):
            digest=credential_digest(capture.transport._token)
            if matching_credential(root,CredentialStore,digest):
                website=digest
                telemetry=reporting.telemetry is not None and not capture.send_blocked
    finally:
        reporting.request_stop()
        reporting.close()
    return website,telemetry


def stop_raven_for_restart(bridge,root,scope):
    """Go read-only under the existing bridge ownership lock. Never remember
    a blocked, queued, in-flight or different-scope delivery writer."""
    if bridge is None or not scope:
        return None
    with bridge.lock:
        runtime=bridge.raven
        writer=runtime.writer if runtime is not None else None
        if writer is None:
            return None
        digest=None
        if (runtime.scope is not None and runtime.scope[1]==scope["commander"]
                and not writer.blocked and not writer.queue and writer.future is None):
            candidate=credential_digest(writer.key)
            if matching_credential(root,RavenCredentialStore,candidate):
                digest=candidate
        runtime.stop_reporting()
        return digest


def save_clean_restart(root,scope,website,raven,telemetry,*,codec=dpapi):
    """After both old writers have closed, save a one-shot protected receipt.
    Preserve any unclaimed update/restart receipt in the same scope without
    extending its lifetime. A crash does not create or refresh a receipt."""
    if not updater.REPORTING_CAPABLE or not scope or not (website or raven):
        return
    current=take_resume(root,True,codec=codec,retain=True)
    if current and current["scope"]==scope:
        # Preserve unclaimed permission; use current healthy writer when present.
        payload={**current,"website":website or current["website"],
                 "raven":raven or current["raven"],
                 "telemetry":telemetry is True if website else current["telemetry"]}
    else:
        payload={"kind":"restart","sequence":updater.BUILD_SEQUENCE,"commit":updater.BUILD_COMMIT,
                 "scope":scope,"website":website,"raven":raven,"telemetry":telemetry is True,"created":time.time()}
    save_resume(root,payload,codec=codec)


class WebsiteRestoreProbe:
    """Single read-only startup identity probe; never owns a journal or outbox.

    A successful result is transferred once to the journal owner after the
    protected restore receipt is consumed. Network waits cannot block polling.
    """
    def __init__(self,*,clock=time.monotonic,wall=time.time,verify=None):
        self.clock=clock
        self.wall=wall
        self.verify=verify
        self.executor=None
        self.future=None
        self.key=None
        self.failures=0
        self.retry_at=0
        self.retry_deadline=None
        self.state="waiting"
        self.closed=False

    @staticmethod
    def _discard(future):
        try:
            transport=future.result()
            transport.close()
        except Exception:
            pass

    def cancel(self):
        future,self.future=self.future,None
        if future is not None:
            if not future.cancel():
                future.add_done_callback(self._discard)
        self.key=None
        self.failures=0
        self.retry_at=0
        self.retry_deadline=None
        self.state="waiting"

    def close(self):
        self.closed=True
        self.cancel()
        if self.executor is not None:
            self.executor.shutdown(wait=False,cancel_futures=True)
            self.executor=None

    def advance(self,key,token,commander,not_before=None):
        from live_reporting import WebsiteTransport,WebsiteIdentityUnavailable
        if self.closed:
            return "review",None
        now=self.clock()
        if key!=self.key:
            self.cancel()
            self.key=key
            # Preserve a valid server-directed cooldown through a restart,
            # without extending the original protected receipt lifetime.
            if type(not_before) in (int,float) and 0<not_before-self.wall()<=10**12:
                self.retry_deadline=not_before
                self.retry_at=now+(not_before-self.wall())
        if self.state=="review":
            return self.state,None
        if self.future is not None:
            if not self.future.done():
                return "checking",None
            future,self.future=self.future,None
            try:
                transport=future.result()
            except WebsiteIdentityUnavailable as exc:
                self.failures+=1
                delay=min(300,60*2**min(self.failures-1,3))
                if type(exc.retry_after) is int and exc.retry_after>=0:
                    delay=max(delay,exc.retry_after)
                self.retry_at=now+delay
                self.retry_deadline=self.wall()+delay
                self.state="retry_scheduled"
                return self.state,None
            except Exception:
                # Auth, TLS, invalid identity, unexpected HTTP or local
                # error is not a transient network retry.
                self.state="review"
                return self.state,None
            if not isinstance(transport,WebsiteTransport):
                self.state="review"
                return self.state,None
            if transport.fresh_for(token,commander):
                self.state="ready"
                self.retry_deadline=None
                return self.state,transport
            # A result delayed behind journal qualification is not reusable.
            transport.close()
            self.state="waiting"
        if now<self.retry_at:
            self.state="retry_scheduled"
            return self.state,None
        try:
            if self.executor is None:
                self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutRestoreIdentity")
            verify=self.verify or WebsiteTransport
            self.future=self.executor.submit(verify,token,commander,handoff_confirmed=True)
        except Exception:
            self.state="review"
            return self.state,None
        self.state="checking"
        return self.state,None


def restore_reporting(app,receipt,*,persist=False,codec=dpapi):
    """Restore each healthy writer once after a settled, scoped journal read."""
    def claim(service):
        return claim_resume(app.preferences_root,receipt,service,persist=persist,codec=codec)

    def finish(reason):
        probe=getattr(app,"website_restore_probe",None)
        if probe is not None:probe.cancel()
        if receipt.get("raven"):
            app.raven_restore_status=reason
        if persist:
            try:
                (app.preferences_root/RESUME_NAME).unlink(missing_ok=True)
            except OSError:
                receipt["invalidated"]=reason
                app.raven_restore_status="storage_failed"
                return False
        receipt["website"]=receipt["raven"]=None
        return True

    if receipt.get("invalidated"):
        return finish(receipt["invalidated"])
    if not 0<=time.time()-receipt["created"]<=receipt_lifetime(receipt):
        app.reporting_message="Reporting restore expired; reconnect when ready."
        return finish("expired")
    if not (receipt.get("website") or receipt.get("raven")):
        return True
    if receipt.get("raven"):
        app.raven_restore_status="waiting"
    snap=app.last_snapshot or {}
    if (not snap.get("hudCompatibilityReady") or app.reader is None
            or app.reporting_action is not None or app.surveyor_action is not None
            or getattr(app,"future",None) is not None):
        return False
    if receipt.get("kind")=="restart" and not app.reader.reporting_evidence(snap):
        return False
    if app.integration_scope()!=receipt["scope"]:
        app.reporting_message="Reporting restore skipped: commander or journal folder changed."
        return finish("scope_changed")
    if receipt["website"]:
        token=matching_credential(app.preferences_root,CredentialStore,receipt["website"])
        probe=app.website_restore_probe
        if not token:
            probe.cancel()
            if not claim("website"):
                app.reporting_message="Waiting to protect update reporting restore."
                return False
            probe.state="review"
            app.reporting_message="Website reporting restore needs review: saved credential changed."
        else:
            key=(receipt["created"],receipt["website"],receipt["scope"]["commander"],
                 receipt["scope"]["directory"],getattr(app,"generation",None))
            state,transport=probe.advance(key,token,receipt["scope"]["commander"],receipt.get("websiteRetryAt"))
            if state=="retry_scheduled":
                app.reporting_message="Website unavailable · reporting restore will retry automatically."
                deadline=probe.retry_deadline
                if type(deadline) in (int,float) and receipt.get("websiteRetryAt")!=deadline:
                    # Persist the cooldown, not new consent. The receipt's
                    # original creation time and build scope stay unchanged.
                    if persist:
                        try:save_resume(app.preferences_root,{**receipt,"websiteRetryAt":deadline},codec=codec)
                        except (OSError,ValueError):pass
                        else:receipt["websiteRetryAt"]=deadline
                    else:receipt["websiteRetryAt"]=deadline
            elif state=="checking":
                app.reporting_message="Verifying remembered website identity…"
            elif state=="ready":
                if not claim("website"):
                    transport.close()
                    probe.state="review"
                    app.reporting_message="Waiting to protect update reporting restore."
                    return False
                try:
                    started=app.request_reporting_start(token,confirmed=True,resume_pending=True,
                        share_telemetry=receipt["telemetry"],verified_transport=transport)
                except Exception:
                    started=False
                if not started:
                    transport.close()
                    probe.state="review"
                    app.reporting_message="Website reporting restore needs review."
                # Do not arm Raven during an actual journal-owner transition.
                if app.reporting_action is not None:
                    return False
            elif state=="review":
                if not claim("website"):
                    app.reporting_message="Waiting to protect update reporting restore."
                    return False
                # No receipt remains; retain a process-local review status
                # for Command Deck until an explicit stop or new handoff.
                app.reporting_message="Website reporting restore needs review: identity or connection security not verified."
    # Raven has independent authorization. A read-only website wait does not
    # consume or block its separate protected receipt.
    if receipt["raven"]:
        key=matching_credential(app.preferences_root,RavenCredentialStore,receipt["raven"])
        bridge=app.hud_bridge
        from raven_runtime import update_review_required
        commander=receipt["scope"]["commander"]
        if not key:
            outcome="credential_changed"
        elif update_review_required(app.preferences_root,commander):
            outcome="review"
        elif bridge is None and getattr(app,"restore_pending",False):
            return False
        elif bridge is None:
            outcome="unavailable"
        else:
            # Claim only when the bridge has verified the current session and
            # cursor. Do not consume the protected permission on a wait.
            if persist:
                outcome=bridge.resume_raven_reporting(key,commander,claim=lambda:claim("raven"))
            else:
                outcome=bridge.resume_raven_reporting(key,commander)
            if outcome=="waiting":
                return False
            if outcome=="storage_failed":
                app.raven_restore_status=outcome
                return False
        if not claim("raven"):
            app.raven_restore_status="storage_failed"
            return False
        app.raven_restore_status=outcome
        if outcome!="restored":
            app.settings_text.set("Raven restore needs review. Saved key was retained.")
        else:
            app.settings_text.set("Raven reporting restored.")
    return not (receipt.get("website") or receipt.get("raven"))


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
        self.handoff_scope=None
        self.handoff_raven=None
        self.handoff_website_future=None
        self.drain_deadline=None
        self._progress_lock=Lock()
        self._progress_message=None
        self.download_percent=None

    def _download_progress(self,message,percent=None):
        # Workers must never mutate Tk/WebView or the owner-thread state.
        with self._progress_lock:self._progress_message=(message,percent)

    def view(self):
        return {"phase":self.phase,"message":self.message,"revision":self.revision,
                "downloadPercent":self.download_percent if self.phase=="downloading" else None,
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
        self.message="Preparing verified update…"
        with self._progress_lock:self._progress_message=None
        self.download_percent=None
        self.future=self.executor.submit(updater.download,self.offer,self.app.preferences_root/"updates",progress=self._download_progress)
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
            website_owned=bool(getattr(app,"reporting_owned",False) or capture is not None)
            if not self.handoff_prepared:
                scope=getattr(app,"integration_scope",lambda:None)()
                if scope!=self.handoff_scope:
                    self.handoff_scope=scope
                    self.handoff_raven=None
                    self.handoff_website_future=None
                # Raven's process-local queue must settle; a blocked writer
                # keeps its original ledger and scoped review marker.
                if bridge is not None:
                    with bridge.lock:
                        runtime=bridge.raven
                        writer=runtime.writer if runtime is not None else None
                        if writer is not None:
                            if writer.queue or writer.future is not None:return False
                            self.handoff_raven=None
                            if writer.blocked:
                                try:
                                    runtime.mark_update_review()
                                except (OSError,ValueError):
                                    return self._handoff_blocked("Could not preserve Raven review status. Current installation unchanged.")
                            else:
                                raven=credential_digest(writer.key)
                                if not matching_credential(app.preferences_root,RavenCredentialStore,raven):
                                    return self._handoff_blocked("Save the active Raven credential before updating to restore the connection.")
                                if not scope:
                                    # A healthy writer suspended for Elite restart has no
                                    # qualified current game scope. Allow installation,
                                    # but do not create an unscoped restore receipt.
                                    if getattr(runtime,"game_restart",None) is None:
                                        return self._handoff_blocked("Wait for the Raven commander scope before updating.")
                                else:
                                    self.handoff_raven=raven
                            runtime.stop_reporting()
                # A clean session end or a stopped/blocked website capture must
                # not prevent installing the update. Final receipt eligibility
                # is decided on the journal executor *after* its last poll.
                if website_owned:
                    try:
                        self.handoff_website_future=app.request_update_reporting_stop(scope)
                    except (OSError,RuntimeError,ValueError):
                        self.handoff_website_future=None
                    if self.handoff_website_future is None:
                        return self._handoff_blocked("Website reporting could not stop safely. Check reporting status and retry.")
                self.handoff_prepared=True
                for attr in ("website_dialog","raven_dialog","report_review_dialog"):
                    dialog=getattr(app,attr,None)
                    if dialog is not None and not dialog.closed:
                        dialog.close()
                if website_owned:
                    self.message="Verified update. Safely closing website reporting; outstanding reports are retained…"
                    self.revision+=1
                    return False
            if website_owned:
                if self.handoff_website_future is None or self.handoff_website_future.done():
                    self.handoff_prepared=False
                    self.handoff_website_future=None
                    return self._handoff_blocked("Website reporting is still owned. Retry after it stops.")
                return False
            if bridge is not None:
                with bridge.lock:
                    if getattr(bridge.raven,"writer",None) is not None:
                        self.handoff_prepared=False
                        self.handoff_website_future=None
                        return self._handoff_blocked("Raven reporting was restarted during the update. Stop it and retry.")
            website,telemetry=None,False
            if self.handoff_website_future is not None:
                if not self.handoff_website_future.done():return False
                try:
                    website,telemetry=self.handoff_website_future.result()
                except Exception:
                    self.handoff_prepared=False
                    self.handoff_website_future=None
                    return self._handoff_blocked("Website reporting could not be closed safely. Current installation unchanged; retry after review.")
            scope=getattr(app,"integration_scope",lambda:None)()
            if scope!=self.handoff_scope:
                # A commander/folder change never inherits a writer receipt.
                website,telemetry=None,False
                self.handoff_raven=None
            try:
                self._prepare_receipt(scope,website,self.handoff_raven,telemetry)
            except (OSError,ValueError):
                return self._handoff_blocked("Could not protect update connection settings. Current installation unchanged.")
        app.pending_update_setup=self.staged
        self.staged=None
        self.offer=None
        self.phase="installing"
        self.message="Package verified. Installing update…"
        app.close()
        return True

    def _prepare_receipt(self,scope,website,raven,telemetry):
        if (website or raven) and not scope:
            raise ValueError("Current reporting scope unavailable")
        write_resume(self.app.preferences_root,self.offer,scope if website or raven else None,website,raven,telemetry,wait_for_game=True)
        # The new on-disk receipt supersedes any unclaimed old-build receipt.
        # Do not let a queued old restore consume or overwrite it.
        self.app.update_resume=None

    def poll(self):
        if self.closed:
            return False
        if self.phase=="draining":
            return self._advance_handoff()
        if self.future is None:
            return False
        if not self.future.done():
            if self.phase=="downloading":
                with self._progress_lock: progress=self._progress_message
                if progress is not None and progress!=(self.message,self.download_percent):
                    self.message,self.download_percent=progress
                    self.revision+=1
                    return True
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
        pending=getattr(self.app,"update_resume",None)
        if not getattr(self.app,"pending_update_setup",None) and not (pending and (pending.get("website") or pending.get("raven"))):
            try: (self.app.preferences_root/RESUME_NAME).unlink(missing_ok=True)
            except OSError: pass
        self.offer=None
        self.executor.shutdown(wait=False,cancel_futures=True)
