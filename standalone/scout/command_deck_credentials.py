"""Explicit read-only saved credential verification for Command Deck.

Secrets stay inside the desktop engine. No renderer, credential entry, network
listener, reporting activation, persistence or automatic network requests.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from time import monotonic
from website_credentials import CredentialStore,RavenCredentialStore
from website_identity import check_identity,associate,valid_token
from website_feed import fetch_feed,SECTIONS,system_name
from inventory import stamp
from datetime import datetime,timezone
import json
import math

MESSAGES={
    "not_checked":"Saved token not checked in this session.",
    "missing":"No protected website token saved.",
    "unavailable":"Protected website token could not be read.",
    "invalid":"Saved website token is invalid.",
    "journal_identity_unverified":"Wait for a complete current journal observation.",
    "checking":"Checking saved website identity…",
    "journal_catchup":"Journal catching up; saved identity check retained. Live verification paused.",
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
FEED_TTL=120
FEED_MESSAGES={"not_checked":"Refresh squadron data to retrieve a read-only snapshot.",
    "checking":"Retrieving squadron snapshot…","feed_ready":"Verified squadron snapshot available.",
    "expired":"Squadron snapshot expired. Refresh manually.",
    "identity_required":"Verify saved website identity first.",
    "scope_changed":"Journal scope or saved credential changed.",
    "feed_identity_mismatch":"Squadron snapshot identity mismatch.",
    "feed_timestamp_unverified":"Squadron snapshot timestamp could not be verified.",
    **{k:v for k,v in MESSAGES.items() if k not in ("not_checked","checking","expired","scope_changed")}}
FEED_FIELDS={"Mission Control":("system","faction","task","priority","current","target","unit","remaining","coverage","recordedSubtotal","observedAt","revision","workCycleEndsAt"),
    "Trade":("title","commodity","origin","destination","profitPerTon","loopProfit","priority","updatedAt"),
    "Scout jobs":("system","status","rewardMillions","claimMine","latestScoutAt"),
    "Fleet carriers":("name","callsign","role","relationship"),
    "Alerts":("title","severity","type","detail","createdAt","acknowledged")}

def bounded_feed(data):
    if not isinstance(data,dict) or data.get("status")!="feed_ready" or data.get("scope")!="website_snapshot_not_live_game":
        return None
    when=stamp(data.get("generatedAt"))
    if when is None or not -5<=(datetime.now(timezone.utc)-when).total_seconds()<=300:
        return None
    tabs=data.get("tabs")
    if not isinstance(tabs,dict):
        return None
    result={"generatedAt":data["generatedAt"],"sections":[]}
    def clean(v):
        if isinstance(v,str):
            return v[:120]
        if type(v) is bool or v is None:
            return v
        if type(v) in (int,float) and -10**15<=v<=10**15 and math.isfinite(v):
            return v
        return None
    for name in SECTIONS:
        rows=tabs.get(name)
        if not isinstance(rows,list) or not all(isinstance(row,dict) for row in rows):
            return None
        count_data=data.get("counts")
        total=count_data.get(name) if isinstance(count_data,dict) else None
        omitted=data.get("omitted")
        extra=omitted.get(name,0) if isinstance(omitted,dict) else 0
        total=total if type(total) is int and 0<=total<=10**7 else None
        omitted_count=len(rows)-min(6,len(rows))+(extra if type(extra) is int and 0<=extra<=10**7 else 0)
        section={"name":name,"count":total,"omitted":omitted_count,
                 "rows":[{key:clean(row.get(key)) for key in FEED_FIELDS[name]} for row in rows[:6]]}
        if name=="Mission Control":
            # Total is authoritative even on older servers that omit rows.
            # Re-projection of the six-row frame is idempotent.
            for row in section["rows"]:
                end=stamp(row.get("workCycleEndsAt"))
                if end is not None and datetime.now(timezone.utc)>=end:
                    row.update(current=None,remaining=None,recordedSubtotal=None,coverage="Work cycle ended · refresh")
            section["count"]=total if total is not None and total>=len(rows) else None
            section["omitted"]=total-len(section["rows"]) if section["count"] is not None else None
            coverage=data.get("missionCoverage")
            if isinstance(coverage,dict):section["contextSystem"]=system_name(coverage.get("contextSystem")) or None
        result["sections"].append(section)
    while len(json.dumps(result,ensure_ascii=True).encode("ascii"))>18000:
        section=max(result["sections"],key=lambda s:len(s["rows"]))
        if not section["rows"]:
            return None
        section["rows"].pop()
        if section["omitted"] is not None:section["omitted"]+=1
    return result


def fingerprint(token):
    return sha256(token.encode("ascii")).digest() if valid_token(token) else None

def safe_scope(scope):
    return (isinstance(scope,tuple) and len(scope)==2 and type(scope[0]) is int
            and isinstance(scope[1],str) and 0<len(scope[1])<=128)

class SavedCredentialCheck:
    """Owned and polled by the main desktop thread; worker does HTTPS only."""
    def __init__(self,root,*,store=None,raven=None,check=check_identity,fetch=fetch_feed,clock=monotonic,executor=None):
        self.store=store if store is not None else CredentialStore(root)
        self.raven=raven if raven is not None else RavenCredentialStore(root)
        self.check=check
        self.fetch=fetch
        self.feed=None
        self.feed_at=None
        self.feed_status="not_checked"
        self.kind=None
        self.clock=clock
        self.executor=executor if executor is not None else ThreadPoolExecutor(max_workers=1,thread_name_prefix="DeckIdentity")
        self.future=None
        self.pending=None
        self.verified=None
        self.status="not_checked"
        self.sequence=0
        self.closed=False

    def set_status(self,status):
        self.status=status if isinstance(status,str) and status in MESSAGES else "invalid_response"
        self.sequence+=1

    def start(self,scope):
        if self.closed or self.future is not None:
            return False
        self.verified=None
        self.feed=self.feed_at=None
        self.feed_status="not_checked"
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
        self.kind="identity"
        try:
            self.future=self.executor.submit(self.check,token)
        except RuntimeError:
            self.pending=None
            self.set_status("connection_unavailable")
            return False
        self.set_status("checking")
        return True

    def adopt_verified(self,scope,token,checked_at):
        """Transfer an explicit native HTTPS check after its exact token is saved.

        Only engine code can call this; no renderer request supplies credentials,
        claimed identity or a timestamp. Preserve the original age and scope.
        """
        digest=fingerprint(token)
        if self.closed or self.future is not None or not safe_scope(scope) or digest is None:
            return False
        if type(checked_at) not in (int,float) or not 0<=self.clock()-checked_at<=VERIFY_TTL:
            return False
        if not self._matches((scope,digest),scope):
            return False
        self.verified=(scope,digest,checked_at)
        self.feed=self.feed_at=None
        self.feed_status="not_checked"
        self.set_status("commander_matched")
        return True

    def refresh_feed(self,scope,context_system=None):
        if self.closed or self.future is not None:
            return False
        self.poll(scope)
        if self.verified is None:
            self.feed_status="identity_required"
            return False
        try:
            token,state=self.store.load()
        except (OSError,ValueError):
            self.feed_status="unavailable"
            return False
        if state!="loaded" or fingerprint(token)!=self.verified[1]:
            self.verified=None
            self.feed=self.feed_at=None
            self.set_status("scope_changed")
            self.feed_status="scope_changed"
            return False
        self.feed=self.feed_at=None
        self.pending=(scope,fingerprint(token))
        self.kind="feed"
        try:
            self.future=self.executor.submit(self.fetch,token,scope[1],**({"context_system":system_name(context_system)} if system_name(context_system) else {}))
        except RuntimeError:
            self.pending=None
            self.kind=None
            self.feed_status="connection_unavailable"
            return False
        self.feed_status="checking"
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
            future,pending,kind=self.future,self.pending,self.kind
            self.future=self.pending=self.kind=None
            try:
                response=future.result()
            except Exception:
                response={"status":"connection_unavailable"}
            if not safe_scope(scope) or not self._matches(pending,scope):
                self.verified=None
                self.feed=self.feed_at=None
                self.feed_status="scope_changed"
                self.set_status("scope_changed")
                return
            if kind=="feed":
                owner=response.get("commander") if isinstance(response,dict) else None
                data=bounded_feed(response) if isinstance(owner,str) and owner.casefold()==scope[1].casefold() else None
                if data is not None:
                    self.feed=data
                    self.feed_at=self.clock()
                    self.feed_status="feed_ready"
                    self.verified=(*pending,self.clock())
                    self.set_status("commander_matched")
                else:
                    status=response.get("status") if isinstance(response,dict) else None
                    self.feed_status=status if isinstance(status,str) and status in FEED_MESSAGES and status!="feed_ready" else "invalid_response"
                    self.verified=None
                    self.set_status(status if isinstance(status,str) and status in MESSAGES else "invalid_response")
                return
            status=associate(response if isinstance(response,dict) else {},scope[1])["status"]
            self.set_status(status)
            if status=="commander_matched":
                self.verified=(*pending,self.clock())
        if self.verified is not None:
            if not safe_scope(scope) or not self._matches(self.verified,scope):
                self.verified=None
                self.feed=self.feed_at=None
                self.feed_status="scope_changed"
                self.set_status("scope_changed")
            elif not 0<=self.clock()-self.verified[2]<=VERIFY_TTL:
                self.verified=None
                self.feed=self.feed_at=None
                self.feed_status="expired"
                self.set_status("expired")
        if self.feed_at is not None and not 0<=self.clock()-self.feed_at<=FEED_TTL:
            self.feed=self.feed_at=None
            self.feed_status="expired"

    def can_pause(self,scope):
        """Only retain a check already bound to this exact local owner."""
        return safe_scope(scope) and any(record is not None and record[0]==scope
                                         for record in (self.verified,self.pending))

    def paused_view(self):
        return {**self.view(),"websiteStatus":"journal_catchup","websiteMessage":MESSAGES["journal_catchup"],
                "websiteVerified":False,"feedStatus":"journal_catchup",
                "feedMessage":FEED_MESSAGES["journal_catchup"],"feed":None}

    def view(self):
        # File presence is not DPAPI validity or ownership. The verified state
        # is separately derived from an explicit, current-scope HTTPS check.
        return {"websiteStatus":self.status,"websiteMessage":MESSAGES[self.status],
                "websiteVerified":self.verified is not None,"busy":self.future is not None,
                "sequence":self.sequence,"feedStatus":self.feed_status,
                "feedMessage":FEED_MESSAGES[self.feed_status],"feed":self.feed,
                "websiteSaved":self.store.path.is_file(),"ravenSaved":self.raven.path.is_file(),
                "ravenStatus":"saved_unverified" if self.raven.path.is_file() else "not_saved"}

    def close(self):
        if self.closed:
            return
        self.closed=True
        self.pending=self.verified=self.feed=self.feed_at=None
        if self.future is not None:
            self.future.cancel()
            self.future=None
        self.executor.shutdown(wait=False,cancel_futures=True)
