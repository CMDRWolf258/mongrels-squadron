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
    def submit(self,fn,*args):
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

from datetime import datetime,timezone,timedelta
from command_deck_credentials import bounded_feed,SECTIONS
from command_deck_model import frame,encode
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    token="mscout_"+"C"*43
    store=Store(root/"test.dpapi",token)
    raven=Store(root/"raven.dpapi")
    worker=Worker()
    clock=[0.]
    scope=(1,"Wolf258")
    service=SavedCredentialCheck(root,store=store,raven=raven,executor=worker,clock=lambda:clock[0])
    assert not service.refresh_feed(scope)
    assert not worker.tasks
    assert service.start(scope)
    worker.tasks[-1].set_result({"status":"website_identity_verified","commander":"Wolf258"})
    service.poll(scope)
    assert service.refresh_feed(scope)
    assert not service.refresh_feed(scope)
    raw={"status":"feed_ready","scope":"website_snapshot_not_live_game","commander":"Wolf258",
         "generatedAt":datetime.now(timezone.utc).isoformat(),
         "tabs":{name:[] for name in SECTIONS},"counts":{"Mission Control":10},
         "omitted":{"Mission Control":2},"private":token}
    raw["tabs"]["Mission Control"]=[{"system":"Diaba","task":"Trade","current":5,"target":10,"token":token}]*8
    worker.tasks[-1].set_result(raw)
    service.poll(scope)
    view=service.view()
    assert view["feedStatus"]=="feed_ready" and view["websiteVerified"]
    section=view["feed"]["sections"][0]
    assert len(section["rows"])==6 and section["omitted"]==4
    assert section["rows"][0]["current"]==5
    assert token not in json.dumps(view)
    rendered=frame(None,None,age=None,connections=view)
    assert rendered["connections"]["feed"]["sections"][0]["count"]==10
    assert token.encode() not in encode(rendered)
    clock[0]=121
    service.poll(scope)
    assert service.view()["feed"] is None and service.view()["feedStatus"]=="expired"
    assert service.view()["websiteVerified"]
    assert service.refresh_feed(scope)
    store.token="mscout_"+"D"*43
    worker.tasks[-1].set_result(raw)
    service.poll(scope)
    assert service.view()["feed"] is None and not service.view()["websiteVerified"]
    assert service.view()["feedStatus"]=="scope_changed"
    old={**raw,"generatedAt":(datetime.now(timezone.utc)-timedelta(minutes=10)).isoformat()}
    assert bounded_feed(old) is None
    service.close()
print("Read-only squadron feed verification, expiry, bounded rows and secret exclusion passed")

with TemporaryDirectory() as tmp:
    root=Path(tmp)
    token="mscout_"+"A"*43
    store=Store(root/"test.dpapi",token)
    worker=Worker()
    clock=[100.]
    scope=(1,"Wolf258")
    service=SavedCredentialCheck(root,store=store,raven=Store(root/"raven.dpapi"),executor=worker,clock=lambda:clock[0])
    assert not service.adopt_verified(scope,"mscout_"+"B"*43,99.)
    assert not service.adopt_verified(scope,token,-201.)
    assert not service.adopt_verified(None,token,99.)
    assert service.adopt_verified(scope,token,99.)
    assert service.view()["websiteVerified"]
    assert token not in json.dumps(service.view())
    assert not worker.tasks
    service.poll((2,"Wolf258"))
    assert not service.view()["websiteVerified"]
    service.close()
print("Native saved-token proof adoption, expiry, scope and secret exclusion passed")
