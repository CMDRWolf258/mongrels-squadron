"""Explicit opt-in, fixed-origin HTTPS and bounded background bookmark exchanges.
No reporting ownership, telemetry or HUD bridge permissions are changed.
"""
import http.client
import json
from queue import SimpleQueue
import sqlite3
from threading import Thread
from time import monotonic

from personal_bookmark_sync import SyncStore, PAGE
from website_credentials import CredentialStore
from website_identity import HOST, valid_token, website_tls_context

PATH="/api/hud/bookmarks-personal-sync"
LIMIT=128*1024
INTERVAL=60
ERRORS=(OSError,ValueError,TypeError,KeyError,sqlite3.Error,RecursionError,OverflowError,http.client.HTTPException)


def website_exchange(root,command,commander,guard,*,store_factory=CredentialStore,connection_factory=http.client.HTTPSConnection):
    """No redirects, plaintext fallback, credential logging or arbitrary URL."""
    if not guard() or command.get("expectedCommander")!=commander:
        raise ValueError("Bookmark sync context changed.")
    credentials=store_factory(root)
    token,status=credentials.load()
    if status!="loaded" or not valid_token(token):
        raise ValueError("Save a bound website token in Scout first.")
    connection=None
    try:
        raw=json.dumps(command,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")
        if len(raw)>LIMIT:
            raise ValueError("Bookmark sync request exceeds its size limit.")
        connection=connection_factory(HOST,443,timeout=8,context=website_tls_context())
        connection.connect()
        if not guard() or credentials.load()!=(token,"loaded"):
            raise ValueError("Bookmark sync context changed.")
        connection.request("POST",PATH,body=raw,headers={"Authorization":"Bearer "+token,
            "Accept":"application/json","Content-Type":"application/json","Cache-Control":"no-store","Connection":"close"})
        res=connection.getresponse()
        if res.status in (401,403):
            raise ValueError("Website token or enrolled commander/account does not match.")
        if res.status==409:
            raise ValueError("Website bookmark cursor unavailable. Local copies retained.")
        if res.status!=200 or res.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
            raise ValueError("Website bookmark sync unavailable. Local copies retained.")
        data=res.read(LIMIT+1)
        if len(data)>LIMIT or not guard() or credentials.load()!=(token,"loaded"):
            raise ValueError("Bookmark sync response exceeded its limit or context changed.")
        result=json.loads(data)
        if (not isinstance(result,dict) or result.get("ok") is not True or type(result.get("protocol")) is not int
                or result["protocol"]!=1 or not isinstance(result.get("ownerId"),str)
                or not 0<len(result["ownerId"])<=128 or not isinstance(result.get("commander"),str)
                or result["commander"].casefold()!=commander.casefold()):
            raise ValueError("Website bookmark identity unavailable.")
        if command.get("action")=="identity" and set(result)!={"ok","protocol","ownerId","commander"}:
            raise ValueError("Website bookmark identity unavailable.")
        if command.get("action")=="exchange" and result["ownerId"]!=command["expectedOwnerId"]:
            raise ValueError("Website enrolled account does not match.")
        return result
    finally:
        if connection is not None:
            connection.close()


class BookmarkSyncService:
    """Main-thread pump, one daemon network worker, no Tk in that worker.

    Its result is consumed and committed on the desktop thread after the
    commander scope, consent generation and protected token are rechecked.
    """
    def __init__(self,app,*,transport=website_exchange,clock=monotonic,credentials=CredentialStore,scope_reader=None):
        self.app=app;self.transport=transport;self.clock=clock;self.credentials=credentials
        self.scope_reader=scope_reader or self._scope
        self.scope=None;self.closed=False;self.epoch=0;self.pending=None
        self.results=SimpleQueue();self.next_due=0;self.enabled=False
        self.message="Cross-PC sync disabled";self.serial=0;self.conflict_count=0

    def _scope(self):
        from personal_bookmark_ui import scope_for
        return scope_for(self.app)

    def _store(self,scope):
        return SyncStore(self.app.preferences_root,scope[1])

    def _guard(self,scope,epoch):
        return not self.closed and self.epoch==epoch and self.scope_reader()==scope

    def _reset_scope(self,scope):
        if scope==self.scope:
            return
        self.epoch+=1;self.scope=scope;self.enabled=False;self.next_due=0;self.conflict_count=0
        self.message="Cross-PC sync waiting for commander" if scope is None else "Cross-PC sync disabled"
        if scope is not None:
            try:
                store=self._store(scope);cfg=store.config()
                self.enabled=bool(cfg and cfg["enabled"])
                if cfg:
                    self.conflict_count=len(store.conflicts())
                if self.enabled:self.message="Cross-PC sync waiting"
            except ERRORS:
                self.message="Bookmark sync settings unavailable; local copies retained."

    def _start(self,kind,scope):
        if self.pending is not None or self.closed or scope is None:
            return False
        epoch=self.epoch
        self.pending=(kind,scope,epoch)
        self.message="Verifying website account…" if kind=="enable" else "Synchronizing bookmarks…"
        def run():
            try:
                guard=lambda:self._guard(scope,epoch)
                if not guard():
                    raise ValueError("Bookmark sync context changed.")
                credential=self.credentials(self.app.preferences_root)
                revision=credential.revision()
                store=self._store(scope)
                plan=None if kind=="enable" else store.plan()
                if kind=="sync" and plan is None:
                    self.results.put((kind,scope,epoch,revision,None,None,None));return
                command={"action":"identity","expectedCommander":scope[1]} if kind=="enable" else plan.request()
                result=self.transport(self.app.preferences_root,command,scope[1],guard)
                if not guard() or credential.revision()!=revision:
                    raise ValueError("Bookmark sync context changed.")
                self.results.put((kind,scope,epoch,revision,plan,result,None))
            except Exception as exc:
                # Exception text can contain remote/local private content.
                # Display only known fixed local error messages.
                known={"Save a bound website token in Scout first.","Website token or enrolled commander/account does not match.",
                       "Website bookmark cursor unavailable. Local copies retained.","Website bookmark sync unavailable. Local copies retained.",
                       "Website enrolled account does not match.","Bookmark sync context changed."}
                msg=str(exc) if isinstance(exc,ValueError) and str(exc) in known else "Bookmark sync unavailable. Local copies and pending changes retained."
                self.results.put((kind,scope,epoch,None,None,None,msg))
        Thread(target=run,name="ScoutPersonalBookmarkSync",daemon=True).start()
        return True

    def enable(self,scope):
        """Caller must first display explicit, account-bound consent."""
        self._reset_scope(self.scope_reader())
        if scope is None or scope!=self.scope or self.enabled or self.pending is not None:
            return False
        return self._start("enable",scope)

    def disable(self,scope):
        self._reset_scope(self.scope_reader())
        if scope is None or scope!=self.scope:
            return False
        try:
            self._store(scope).disable()
            self.epoch+=1;self.enabled=False;self.message="Cross-PC sync disabled; saved copies retained."
            return True
        except ERRORS:
            self.message="Could not disable bookmark sync; review local storage."
            return False

    def wake(self,scope):
        self._reset_scope(self.scope_reader())
        if scope is not None and scope==self.scope and self.enabled:
            self.next_due=0
            self.tick()
            return True
        return False

    def tick(self):
        if self.closed:
            return
        self._reset_scope(self.scope_reader())
        if not self.results.empty():
            kind,scope,epoch,revision,plan,value,err=self.results.get_nowait()
            self.pending=None
            self.next_due=self.clock()+INTERVAL
            if self._guard(scope,epoch):
                try:
                    if err:
                        self.message=err
                    elif self.credentials(self.app.preferences_root).revision()!=revision:
                        self.message="Website credential changed. Sync paused until next verification."
                    elif kind=="enable":
                        self._store(scope).enroll(value["ownerId"])
                        self.enabled=True;self.next_due=0;self.message="Cross-PC sync enabled"
                    elif plan is None:
                        self.enabled=False;self.message="Cross-PC sync disabled"
                    else:
                        result=self._store(scope).apply(plan,value)
                        self.conflict_count=result["conflicts"]
                        if result["changed"]:
                            self.serial+=1
                        labels=[]
                        if result["conflicts"]:labels.append(f'{result["conflicts"]} need review')
                        if result["capacity"]:labels.append("website capacity reached; pending records retained")
                        if result["blocked"]:labels.append(f'{result["blocked"]} invalid/private-token text retained locally')
                        self.message="Cross-PC sync · "+(" · ".join(labels) if labels else "Up to date" if not result["more"] and not result["sent"] else "Continuing")
                        if result["more"] or result["sent"] and not result["capacity"]:
                            self.next_due=self.clock()+1
                except ERRORS as exc:
                    if kind=="enable" and str(exc)=="This library belongs to a different enrolled website account.":
                        self.message="Different enrolled website account; local library retained."
                    else:self.message="Bookmark sync paused. Local copies and pending changes retained."
        if self.scope is not None and self.enabled and self.pending is None and self.clock()>=self.next_due:
            self._start("sync",self.scope)

    def review(self,scope):
        if scope is None or scope!=self.scope_reader():
            return []
        return self._store(scope).conflicts()

    def resolve(self,scope,conflict,keep_local):
        if scope is None or scope!=self.scope_reader() or self.pending is not None:
            raise ValueError("Wait for the current synchronization, then refresh the conflict.")
        store=self._store(scope)
        store.resolve(conflict,keep_local=keep_local)
        self.conflict_count=len(store.conflicts());self.serial+=1;self.next_due=0

    def close(self):
        self.closed=True;self.epoch+=1
