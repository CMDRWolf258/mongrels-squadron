"""Personal sync through two persisted HUD instances and Scout's real loopback boundary."""
import json, sys, tempfile, threading, time, types
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
root=Path(__file__).resolve().parents[1]
sys.modules.setdefault("tkinter",types.ModuleType("tkinter"))
sys.path.insert(0,str(root/"downloads/mongrel-hud"))
sys.path.insert(0,str(root/"standalone/scout"))
import mongrel_hud as hud
import mining_archive,live_reporting
from hud_bridge import HudBridge

def row(kind="deposits",signal=1,lat=1.0,commander="Wolf258",**extra):
    r={"id":1000000000+signal,"systemName":"Icy Test","systemAddress":"18446744073709551614","body":"Icy Test 2 A",
       "scopeKey":"18446744073709551614:icy test 2 a","signal":signal,"latitude":lat,"longitude":2.0,
       "storage":"local_only","personalMiningCommander":commander}
    if kind=="deposits":r.update(commodity="Gold",rigs=3,notes="A deposit",sharedStatus="approved",sharedId=42)
    r.update(extra)
    return r

class PrivateVault:
    def __init__(self):self.rows={};self.sent=[];self.lost=False;self.owner="owner-a"
    def __call__(self,command):
        self.sent.append(command)
        assert command["expectedCommander"]=="Wolf258"
        if command["action"]=="identity":return {"ok":True,"ownerId":self.owner,"commander":"Wolf258"}
        assert command["expectedOwnerId"]==self.owner
        ack=[];conflicts=[]
        for entry in command["rows"]:
            assert not any(k in entry["row"] for k in ("sharedStatus","sharedId","archiveSyncState","personalMiningCommander","id","ownerId"))
            k=entry["key"];old=self.rows.setdefault(k,{"seq":len(self.rows)+1,**entry})
            if old["row"]!=entry["row"]:conflicts.append(k)
            ack.append(k)
        if self.lost:
            self.lost=False
            raise OSError("lost reply after committed upload")
        rows=[r for r in self.rows.values() if r["seq"]>command["cursor"]]
        return {"ok":True,"ownerId":self.owner,"commander":"Wolf258","acknowledged":ack,"conflicts":conflicts,
                "rows":rows[:12],"nextCursor":rows[:12][-1]["seq"] if rows else command["cursor"],"more":len(rows)>12,"capacity":False}

def create(path,vault,existing=(),centers=()):
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():path.write_text(json.dumps({"localMiningDeposits":list(existing),"localMiningCenters":list(centers),"activeMiningSiteId":1000000099}))
    app=hud.MongrelHudApp.__new__(hud.MongrelHudApp)
    app.store=hud.LocalStore(path);app.lock=threading.RLock()
    app.snapshot=hud.ScoutSnapshot({"sessionId":"s1","commander":"Wolf258","supportedCapabilities":["personalMiningSyncV1","personalMiningSyncV2"]},True,"")
    app.last_scout_success_monotonic=time.monotonic();app.personal_mining_wake=threading.Event()
    app.personal_mining_problem="";app._personal_mining_request=vault
    return app

with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    vault=PrivateVault()
    a=create(tmp/"serenity"/"state.json",vault,[row(),row(signal=2,commander="Alt"),row(signal=3,notes="secret mscout_"+"x"*43)],[row("centers",signal=7)])
    b=create(tmp/"laptop"/"state.json",vault,[row(signal=4)],[row("centers",signal=7,lat=10)])
    assert not a._personal_mining_step() and not vault.sent
    a.personal_mining_sync_control({"action":"enable"})
    assert a.store.personal_mining_status()["pending"]==3
    vault.lost=True
    try:a._personal_mining_step()
    except OSError:pass
    else:raise AssertionError("lost response acknowledged")
    assert a.store.personal_mining_status()["pending"]==3
    assert len(vault.rows)==3
    assert all("mscout_" not in json.dumps(e) for e in vault.rows.values())
    a=create(a.store.path,vault)
    assert a._personal_mining_step() is False
    assert a.store.personal_mining_status()["pending"]==0 and len(vault.rows)==3
    b.personal_mining_sync_control({"action":"enable"});b._personal_mining_step()
    assert len(vault.rows)==4 and len(b.store.data["localMiningDeposits"])==3
    assert b.store.data["localMiningCenters"][0]["latitude"]==10
    assert b.store.personal_mining_status()["conflicts"]==1
    imported=next(r for r in b.store.data["localMiningDeposits"] if r["signal"]==1)
    assert imported["archiveSyncState"]=="uncertain" and "sharedId" not in imported and "sharedStatus" not in imported
    assert b.store.data["activeMiningSiteId"]==1000000099
    # Changed commander cannot stage or send private data.
    a.snapshot.data["commander"]="Alt"
    before=len(vault.sent)
    a.store.stage_personal_mining("deposits",row(signal=5,commander="Alt"),"Alt")
    assert not a._personal_mining_step() and len(vault.sent)==before
    assert a.personal_mining_sync_status()["state"]=="paused"
    a.snapshot.data["commander"]="Wolf258"
    a.snapshot.connected=False
    assert not a._personal_mining_step()
    a.snapshot.connected=True
    a.store.stage_personal_mining("deposits",row(signal=6),"Wolf258")
    a.store.data["localMiningDeposits"].append(row(signal=6));a.store.save()
    a._personal_mining_step()
    # Cursor/queue and primary data must commit together.
    prior=b.store.personal_mining_config()["cursor"]
    with patch.object(b.store,"save",side_effect=OSError("disk full")):
        try:b._personal_mining_step()
        except OSError:pass
        else:raise AssertionError("failed save accepted")
    assert b.store.personal_mining_config()["cursor"]==prior
    assert not any(r["signal"]==6 for r in b.store.data["localMiningDeposits"])
    b._personal_mining_step()
    assert any(r["signal"]==6 for r in b.store.data["localMiningDeposits"])
    assert b.store.mining_recovery_status()["available"]
    b.personal_mining_sync_control({"action":"disable"})
    before=len(vault.sent);assert not b._personal_mining_step() and len(vault.sent)==before
    vault.owner="owner-b"
    try:b.personal_mining_sync_control({"action":"enable"})
    except ValueError as e:assert str(e)=="mining_sync_different_bound_account"
    else:raise AssertionError("silent account rebind")
    vault.owner="owner-a"
    # An untrusted page cannot advance the cursor or present a fabricated archive receipt.
    def malformed(command):
        r=vault(command)
        r["rows"]=[{"seq":command["cursor"]+1,"kind":"deposits","key":"0"*64,"row":row(signal=8)}]
        r["nextCursor"]=command["cursor"]+1
        return r
    a._personal_mining_request=malformed;prior=a.store.personal_mining_config()["cursor"]
    try:a._personal_mining_step()
    except ValueError:pass
    else:raise AssertionError("invalid remote page accepted")
    assert a.store.personal_mining_config()["cursor"]==prior
    # HUD's paired actual HTTP handler rejects unpaired and cross-origin requests.
    a._personal_mining_request=vault
    token=a.register_controller_device()
    server=ThreadingHTTPServer(("127.0.0.1",0),hud.make_handler(a))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    opener=build_opener(ProxyHandler({}))
    def post(url,body,headers):
        req=Request(url,data=json.dumps(body).encode(),headers={"Content-Type":"application/json",**headers})
        try:
            with opener.open(req,timeout=5) as r:return r.status,json.loads(r.read())
        except HTTPError as e:return e.code,json.loads(e.read())
    try:
        url="http://127.0.0.1:"+str(server.server_port)+"/api/mining-personal-sync"
        assert post(url,{"action":"disable"},{})[0]==401
        assert post(url,{"action":"disable"},{"Cookie":"mongrel_hud="+token,"Origin":"https://bad.invalid"})[0]==403
        assert post(url,{"action":"disable"},{"Cookie":"mongrel_hud="+token})[0]==200
    finally:server.shutdown();server.server_close();thread.join()
    # Scout loopback guard requires current live production session and trusted local client.
    bridge=HudBridge(0,preferences_root=tmp/"scout")
    bridge.state={"commander":"Wolf258"};bridge.published=bridge.clock()
    bridge.personal_mining_sync=lambda root,command,commander,guard: vault(command) if guard() else {"ok":False}
    endpoint=bridge.start()+"/v1/mining/personal-sync"
    try:
        command={"action":"identity","expectedCommander":"Wolf258"}
        with patch.object(live_reporting,"LIVE_RELEASE_ENABLED",True):
            assert post(endpoint,command,{})[0]==403
            headers={"X-Mongrel-HUD-Personal-Mining":"1"}
            assert post(endpoint,command,headers)[1]["ownerId"]=="owner-a"
            assert post(endpoint,command,{**headers,"Origin":"https://bad.invalid"})[0]==403
            bridge.state=None
            assert post(endpoint,command,headers)[1]["error"]=="mining_sync_context_changed"
    finally:bridge.close()
print("Personal mining: opt-in, two devices, idempotent lost-reply retry, account/session isolation, conflicts, durable merge, malformed pages and paired local HTTP passed")

# The actual Scout transport uses the fixed main website host, preserves
# ID64 strings, never transmits to the shared archive, and fences a changed token.
from website_identity import HOST
token="mscout_"+"a"*43
class Credentials:
    value=(token,"loaded")
    def __init__(self,root):pass
    def load(self):return self.value
class Response:
    status=200
    def getheader(self,*args):return "application/json"
    def read(self,limit):return json.dumps({"ok":True,"ownerId":"owner-a","commander":"Wolf258"}).encode()
class Connection:
    requests=[]
    def __init__(self,host,port,**kwargs):assert host==HOST and port==443
    def connect(self):pass
    def request(self,method,path,body,headers):
        assert method=="POST" and path=="/api/hud/mining-personal-sync" and headers["Authorization"]=="Bearer "+token
        self.requests.append(json.loads(body))
    def getresponse(self):return Response()
    def close(self):pass
cmd={"action":"identity","expectedCommander":"Wolf258"}
result=mining_archive.personal_sync(Path("."),cmd,"Wolf258",guard=lambda:True,store_factory=Credentials,connection_factory=Connection)
assert result["ownerId"]=="owner-a" and len(Connection.requests)==1
result=mining_archive.personal_sync(Path("."),cmd,"Alt",guard=lambda:True,store_factory=Credentials,connection_factory=Connection)
assert result["error"]=="mining_sync_identity_mismatch" and len(Connection.requests)==1
class Changed(Connection):
    def connect(self):Credentials.value=("mscout_"+"b"*43,"loaded")
result=mining_archive.personal_sync(Path("."),cmd,"Wolf258",guard=lambda:True,store_factory=Credentials,connection_factory=Changed)
assert result["error"]=="mining_sync_context_changed" and len(Connection.requests)==1
print("Scout personal sync: fixed HTTPS origin, scoped identity and credential replacement fence passed")

# A prior v1 opt-in doesn't silently widen to older personal receipts or new
# discoveries in the formerly excluded system. Re-enabling explicitly does.
with tempfile.TemporaryDirectory() as tmp:
    root2=Path(tmp);vault=PrivateVault()
    home=hud.TEN16_SYSTEM;address=hud.TEN16_ID64
    fields={"systemName":home,"systemAddress":address,"body":home+" 7 b","scopeKey":address+":"+home.casefold()+" 7 b"}
    own=row(signal=9,**fields);own.pop("sharedStatus");own.pop("sharedId")
    a=create(root2/"one"/"state.json",vault,[row(),own])
    a.personal_mining_sync_control({"action":"enable"})
    cfg=a.store.personal_mining_config()
    assert cfg["allSystemsConsent"] and any(e["row"]["systemAddress"]==address for e in cfg["pending"].values())
    a._personal_mining_step()
    assert vault.sent[-1]["allSystems"] is True
    b=create(root2/"two"/"state.json",vault)
    b.personal_mining_sync_control({"action":"enable"});b._personal_mining_step()
    assert any(r["systemAddress"]==address and r["signal"]==9 for r in b.store.data["localMiningDeposits"])
    # Simulate pre-update consent and a previously filtered cursor.
    old={**b.store.personal_mining_config(),"allSystemsConsent":False,"allSystems":False,"cursor":99,"pending":{}}
    b.store.set_personal_mining_config(old)
    b.store.stage_personal_mining("deposits",{**own,"signal":10},"Wolf258")
    assert not b.store.personal_mining_config()["pending"]
    b._personal_mining_step()
    assert "allSystems" not in vault.sent[-1]
    # Local original archive evidence is eligible only with new consent.
    b.store.data["deposits"]=[{"system":home,"systemAddress":address,"body":"7b","signal":11,"latitude":20.0,"longitude":2.0,
                               "commodity":"Gold","rigs":2,"notes":"original saved point","remoteStatus":"approved"}]
    b.store.save()
    b.personal_mining_sync_control({"action":"disable"})
    b.personal_mining_sync_control({"action":"enable"})
    assert b.store.personal_mining_config()["cursor"]==0
    assert any(e["row"]["systemAddress"]==address and e["row"]["signal"]==11 for e in b.store.personal_mining_config()["pending"].values())
    b._personal_mining_step()
    assert vault.sent[-1]["allSystems"] is True and vault.sent[-1]["cursor"]==0
    assert any(r["systemAddress"]==address and r["signal"]==11 for r in b.store.data["localMiningDeposits"])
print("All-system consent, legacy cursor isolation, recovered own archive receipts and two-PC home-system merge passed")
