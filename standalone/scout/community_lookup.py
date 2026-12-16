"""Opt-in exploration catalogue worker; only system name/address leave Scout.

The journal worker owns all ledger writes. Provider results are detached and
accepted only for the exact active reader/commander/system and permission.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from pathlib import Path
import importlib.util
import sys,time

def query(name,address):
    if getattr(sys,"frozen",False):
        import surveyor_intel
    else:
        path=Path(__file__).resolve().parents[2]/"downloads"/"mongrel-scout"/"surveyor_intel.py"
        spec=importlib.util.spec_from_file_location("mongrel_shared_surveyor_intel",path)
        surveyor_intel=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(surveyor_intel)
    return surveyor_intel.query(name,address)

ACTIONS=("intel_on","intel_off","intel_refresh")

class CommunityLookup:
    def __init__(self,fetch=query,clock=time.monotonic,wall=time.time):
        self.fetch,self.clock,self.wall=fetch,clock,wall
        self.lock=Lock()
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ScoutCommunity")
        self.identity=None
        self.scope=None
        self.future=None
        self.generation=0
        self.force=False
        self.last_request=float("-inf")
        self.retry_at=0
        self.closed=False

    def _clear(self):
        self.identity=self.scope=None
        self.force=False
        self.retry_at=0
        self.generation+=1

    def enabled(self,scope):
        with self.lock:
            return bool(not self.closed and scope and self.identity==scope[:2])

    def command(self,action,scope):
        with self.lock:
            if self.closed or not scope or action not in ACTIONS:
                raise PermissionError("community context unavailable")
            if action=="intel_off":
                self._clear()
                return False
            if action=="intel_refresh" and self.identity!=scope[:2]:
                raise PermissionError("enable community charts first")
            if self.identity!=scope[:2]:
                self._clear()
                self.identity=scope[:2]
            if action=="intel_refresh":
                self.generation+=1
                self.force=True
                self.retry_at=0
            return True

    def tick(self,scope,cached):
        """Return (details, TTL) once for a matching response; never write disk."""
        with self.lock:
            if self.closed:
                return None
            if not scope or self.identity!=scope[:2]:
                if self.identity is not None:
                    self._clear()
                return None
            if self.scope!=scope:
                self.scope=scope
                self.generation+=1
                self.retry_at=0
            now=self.clock()
            if self.future is not None:
                future,submitted,generation=self.future
                if not future.done():
                    return None
                self.future=None
                if submitted==scope and generation==self.generation:
                    try:
                        details,failed=future.result()
                    except Exception:
                        details={"status":"providers_unavailable","providers":[],"claimEvidence":False}
                        failed=True
                    self.force=False
                    ttl=900 if failed else 43200 if details.get("providers") else 3600
                    self.retry_at=now+ttl
                    if details.get("status")=="providers_unavailable" and isinstance(cached,dict) and cached.get("providers"):
                        return None
                    return details,ttl
            if not self.force and isinstance(cached,dict) and type(cached.get("expiresAt")) in (int,float) and cached["expiresAt"]>self.wall():
                return None
            if now<self.retry_at or now-self.last_request<3:
                return None
            self.last_request=now
            future=self.executor.submit(self.fetch,scope[2],scope[3])
            self.future=(future,scope,self.generation)
            return None

    def close(self):
        with self.lock:
            if self.closed: return
            self.closed=True
            self._clear()
            if self.future is not None:
                self.future[0].cancel()
        self.executor.shutdown(wait=False,cancel_futures=True)
