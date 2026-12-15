"""Deterministic credential verification fixtures; no real credentials or network."""
from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from command_deck_credentials import SavedCredentialCheck

class Store:
    def __init__(self,path,token=None):
        self.path=path
        self.token=token
        self.state="loaded" if token else "missing"
        if token:
            path.touch()
    def load(self):
        return self.token,self.state

class Worker:
    def __init__(self):
        self.tasks=[]
        self.closed=False
    def submit(self,fn,token):
        future=Future()
        self.tasks.append(future)
        return future
    def shutdown(self,**kwargs):
        self.closed=True

with TemporaryDirectory() as tmp:
    root=Path(tmp)
    token="mscout_"+"A"*43
    store=Store(root/"test.dpapi",token)
    raven=Store(root/"raven.dpapi","synthetic")
    worker=Worker()
    clock=[0.]
    service=SavedCredentialCheck(root,store=store,raven=raven,executor=worker,clock=lambda:clock[0])
    assert not service.start(None)
    assert len(worker.tasks)==0
    scope=(1,"Wolf258")
    assert service.start(scope)
    assert not service.start(scope)
    assert service.view()["busy"]
    worker.tasks[-1].set_result({"status":"website_identity_verified","commander":"Wolf258","private":token})
    service.poll(scope)
    assert service.view()["websiteVerified"]
    assert service.view()["ravenStatus"]=="saved_unverified"
    assert token not in json.dumps(service.view())
    clock[0]=301
    service.poll(scope)
    assert service.view()["websiteStatus"]=="expired"
    assert service.start(scope)
    worker.tasks[-1].set_result({"status":"website_identity_verified","commander":"Other"})
    service.poll(scope)
    assert service.view()["websiteStatus"]=="commander_mismatch"
    assert not service.view()["websiteVerified"]
    assert service.start(scope)
    store.token="mscout_"+"B"*43
    worker.tasks[-1].set_result({"status":"website_identity_verified","commander":"Wolf258"})
    service.poll(scope)
    assert service.view()["websiteStatus"]=="scope_changed"
    assert service.start(scope)
    worker.tasks[-1].set_result({"status":"website_identity_verified","commander":"Wolf258"})
    service.poll((2,"Wolf258"))
    assert service.view()["websiteStatus"]=="scope_changed"
    assert service.start(scope)
    worker.tasks[-1].set_result({"status":"tls_failed"})
    service.poll(scope)
    assert service.view()["websiteStatus"]=="tls_failed"
    assert not service.view()["websiteVerified"]
    assert service.start(scope)
    service.close()
    assert worker.closed and not service.start(scope)
    assert not service.view()["websiteVerified"]
print("Saved website identity scope, expiry, rotation, failure and secret exclusion passed")
