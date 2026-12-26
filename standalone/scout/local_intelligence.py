"""Explicit local-only intelligence collector using the existing Scout core.

Separate store/key from EDMC. No reporting, provider calls or legacy mutation.
"""
from pathlib import Path
import math
import re
import secrets
from threading import Lock
from lifecycle import InstanceLock
from shadow_intelligence import load_core
from local_market import LocalMarket,lookup
from map_intelligence import MapCache,read_cache

MAX_REQUEST=2200000
ROOT_NAME="intelligence-live"

class LocalIntelligence:
    def __init__(self,root,directory,version):
        self.root=Path(root)/ROOT_NAME
        self.directory=Path(directory).resolve()
        self.core=load_core()
        self.lock=Lock()
        self.closed=False
        self.market=LocalMarket(self.directory)
        lease=InstanceLock(self.root)
        if not lease.acquire():
            raise RuntimeError("local intelligence store already owned")
        # Keep the store lease until the worker actually exits, including after
        # a bounded close timeout. Never reopen a busy SQLite store.
        class OwnedCollector(self.core.Collector):
            read_map_cache=staticmethod(read_cache)
            def run(self,days,size):
                try: super().run(days,size)
                finally: lease.close()
        try:
            self.collector=OwnedCollector(version,str(self.directory),True,90,64,root=self.root)
            self.map_cache=MapCache(self.submit_map_cache)
        except BaseException:
            lease.close()
            raise

    def observe(self,directory,commander,event,version):
        with self.lock:
            if not self.closed and Path(directory).resolve()==self.directory:
                self.collector.observe(commander,event,version)
                self.market.observe(commander,event)

    def submit_map_cache(self,batch,reply):
        # No lock or blocking request on the journal polling thread.
        c=self.collector
        if self.closed or not c.enabled or c.stop.is_set() or not c.ready.is_set() or not c.thread.is_alive():
            return False
        c.jobs.put_nowait(("_map_read",batch,reply))
        return True

    def map_observations(self,rows):
        return self.map_cache.view(rows) if not self.closed else []

    def authorized(self,supplied):
        secret=self.collector.secret
        return (not self.closed and isinstance(supplied,str)
                and re.fullmatch(r"[0-9a-f]{64}",supplied) is not None
                and bool(secret) and secrets.compare_digest(supplied.encode("ascii"),secret))

    def request(self,body):
        if not isinstance(body,dict) or set(body)!={"action","value"}:
            raise ValueError("invalid request")
        action,value=body["action"],body["value"]
        if action in ("status","incremental","full","cancel"):
            if value is not None: raise ValueError("invalid action value")
        elif action=="export":
            if not isinstance(value,str) or not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}",value):
                raise ValueError("invalid version")
        elif action=="activity":
            self.core.activity_filter(value)
        elif action=="local_market":
            lookup(value)
        elif action in ("remember","recall"):
            if not isinstance(value,dict): raise ValueError("invalid directory")
            address,name=value.get("address"),value.get("name")
            if (not isinstance(address,str) or not re.fullmatch(r"[0-9]{1,20}",address)
                    or not 0<int(address)<2**64 or not isinstance(name,str) or not 1<=len(name)<=128):
                raise ValueError("invalid directory identity")
            if action=="recall":
                if set(value)!={"address","name"}: raise ValueError("invalid recall")
            else:
                data=value.get("data")
                fetched=value.get("fetchedAt")
                if (not isinstance(data,dict) or str(data.get("address"))!=address
                        or not isinstance(data.get("name"),str) or data["name"].casefold()!=name.casefold()
                        or type(fetched) not in (int,float) or not math.isfinite(fetched)):
                    raise ValueError("directory scope mismatch")
                value={"address":address,"name":name,"fetchedAt":fetched,"data":data}
        else:
            raise ValueError("unsupported intelligence action")
        with self.lock:
            if self.closed: raise RuntimeError("local intelligence stopped")
            if action=="local_market": return self.market.rows(value)
            return self.collector.request(action,value,wait=action in ("activity","remember","recall"))

    def close(self):
        with self.lock:
            if self.closed: return
            self.closed=True
            self.collector.close()
