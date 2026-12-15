"""Explicit read-only saved credential verification for Command Deck.

Secrets stay inside the desktop engine. No renderer, credential entry, network
listener, reporting activation, persistence or automatic network requests.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from time import monotonic
from website_credentials import CredentialStore,RavenCredentialStore
from website_identity import check_identity,associate,valid_token

MESSAGES={
    "not_checked":"Saved token not checked in this session.",
    "missing":"No protected website token saved.",
    "unavailable":"Protected website token could not be read.",
    "invalid":"Saved website token is invalid.",
    "journal_identity_unverified":"Wait for a complete current journal observation.",
    "checking":"Checking saved website identity…",
    "commander_matched":"Saved website token matches the current commander.",
    "commander_mismatch":"Website identity does not match the current commander.",
    "invalid_or_revoked":"Website rejected the saved token.",
    "owner_not_bound":"Token is not bound to a website owner.",
    "rate_limited":"Website rate limit reached. Retry manually later.",
    "website_unavailable":"Website unavailable. Retry manually.",
    "invalid_response":"Website response could not be verified.",
    "tls_failed":"TLS verification failed; no insecure fallback.",
    "connection_unavailable":"Website connection unavailable.",
    "scope_changed":"Journal scope or saved token changed. Check again.",
    "expired":"Identity check expired. Check again.",
    "busy":"Identity check already in progress.",
}
VERIFY_TTL=300

def fingerprint(token):
    return sha256(token.encode("ascii")).digest() if valid_token(token) else None

def safe_scope(scope):
    return (isinstance(scope,tuple) and len(scope)==2 and type(scope[0]) is int
            and isinstance(scope[1],str) and 0<len(scope[1])<=128)

class SavedCredentialCheck:
    """Owned and polled by the main desktop thread; worker does HTTPS only."""
    def __init__(self,root,*,store=None,raven=None,check=check_identity,clock=monotonic,executor=None):
        self.store=store if store is not None else CredentialStore(root)
        self.raven=raven if raven is not None else RavenCredentialStore(root)
        self.check=check
        self.clock=clock
        self.executor=executor if executor is not None else ThreadPoolExecutor(max_workers=1,thread_name_prefix="DeckIdentity")
        self.future=None
        self.pending=None
        self.verified=None
        self.status="not_checked"
        self.sequence=0
        self.closed=False

    def set_status(self,status):
        self.status=status if status in MESSAGES else "invalid_response"
        self.sequence+=1

    def start(self,scope):
        if self.closed or self.future is not None:
            return False
        self.verified=None
        if not safe_scope(scope):
            self.set_status("journal_identity_unverified")
            return False
        try:
            token,state=self.store.load()
        except (OSError,ValueError):
            self.set_status("unavailable")
            return False
        digest=fingerprint(token)
        if state!="loaded" or digest is None:
            self.set_status(state if state in ("missing","invalid","unavailable") else "invalid")
            return False
        self.pending=(scope,digest)
        try:
            self.future=self.executor.submit(self.check,token)
        except RuntimeError:
            self.pending=None
            self.set_status("connection_unavailable")
            return False
        self.set_status("checking")
        return True

    def _matches(self,record,scope):
        if record[0]!=scope:
            return False
        try:
            token,state=self.store.load()
            return state=="loaded" and fingerprint(token)==record[1]
        except (ValueError,OSError):
            return False

    def poll(self,scope):
        if self.closed:
            return
        if self.future is not None and self.future.done():
            future,pending=self.future,self.pending
            self.future=self.pending=None
            try:
                response=future.result()
            except Exception:
                response={"status":"connection_unavailable"}
            if not safe_scope(scope) or not self._matches(pending,scope):
                self.set_status("scope_changed")
                return
            status=associate(response if isinstance(response,dict) else {},scope[1])["status"]
            self.set_status(status)
            if status=="commander_matched":
                self.verified=(*pending,self.clock())
        if self.verified is not None:
            if not safe_scope(scope) or not self._matches(self.verified,scope):
                self.verified=None
                self.set_status("scope_changed")
            elif not 0<=self.clock()-self.verified[2]<=VERIFY_TTL:
                self.verified=None
                self.set_status("expired")

    def view(self):
        # File presence is not DPAPI validity or ownership. The verified state
        # is separately derived from an explicit, current-scope HTTPS check.
        return {"websiteStatus":self.status,"websiteMessage":MESSAGES[self.status],
                "websiteVerified":self.verified is not None,"busy":self.future is not None,
                "sequence":self.sequence,
                "websiteSaved":self.store.path.is_file(),"ravenSaved":self.raven.path.is_file(),
                "ravenStatus":"saved_unverified" if self.raven.path.is_file() else "not_saved"}

    def close(self):
        if self.closed:
            return
        self.closed=True
        self.pending=self.verified=None
        if self.future is not None:
            self.future.cancel()
            self.future=None
        self.executor.shutdown(wait=False,cancel_futures=True)
