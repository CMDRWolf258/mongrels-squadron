"""Actual local store + paired HTTP recovery contract; no live network."""
import json
import sys
import tempfile
import threading
import types
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from unittest.mock import patch

sys.modules.setdefault("tkinter", types.ModuleType("tkinter"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downloads/mongrel-hud"))
import mongrel_hud as hud

def point(kind="deposit", address="12345678901234567", signal=1, **kwargs):
    system = "Icy Test"
    body = system + " A 2 a"
    row = dict(id=1000000000+signal, systemAddress=address, systemName=system, body=body,
               scopeKey=address+":"+body.casefold(), signal=signal, latitude=12.3,
               longitude=-44.2, storage="local_only", updatedAt="2026-12-20T00:00:00Z")
    if kind == "deposit":
        row.update(commodity="Gold", rigs=3, notes="Three rigs", archiveSyncState="queued",
                   archiveCommander="Private commander")
    row.update(kwargs)
    return row

def make_store(root):
    path = Path(root) / "state.json"
    path.write_text(json.dumps({
        "localMiningDeposits": [point(), point(signal=2, archiveSyncState="acknowledged", sharedStatus="approved", sharedId=42)],
        "localMiningCenters": [point("center", signal=3)],
        "deposits":[dict(system=hud.TEN16_SYSTEM, systemAddress=hud.TEN16_ID64, body="3a", signal=3,
                         latitude=1.2, longitude=2.3, commodity="Gold", rigs=1, remoteStatus="saved")],
        "scoutToken":"DO-NOT-COPY", "notes":"DO-NOT-COPY", "controllerAuth":{"tokenHashes":["a"*64]}
    }))
    return hud.LocalStore(path)

with tempfile.TemporaryDirectory() as tmp:
    store=make_store(tmp)
    rec=store.mining_recovery
    st=store.mining_recovery_status()
    assert (st["state"], st["deposits"], st["centers"], st["receipts"]) == ("protected",2,1,1), st
    assert rec.path.is_file() and rec.previous.is_file()
    assert all(x not in rec.path.read_bytes() for x in (b"DO-NOT-COPY", b"Private commander", b"controllerAuth"))
    assert hud.MiningRecovery._read(rec.path)==rec.archive
    stamp=rec.path.stat().st_mtime_ns
    store.data["notes"]="changed";store.save()
    assert rec.path.stat().st_mtime_ns==stamp
    store.data["localMiningDeposits"].append(point(address="12345678901234568", id=1000000010, signal=1))
    store.data["localMiningCenters"][0].update(latitude=18.0, updatedAt="2026-12-25T00:00:00Z")
    store.save()
    assert rec.status()["deposits"]==3
    # Older state cannot overwrite a newer center in the backup.
    store.data["localMiningCenters"]=[point("center",signal=3)]
    store.save()
    assert next(iter(rec.archive["centers"].values()))["latitude"]==18.0
    # Backup write errors do not undo primary state or advertise success.
    with patch.object(rec,"_write",side_effect=OSError("disk full")):
        store.data["localMiningDeposits"].append(point(signal=5))
        store.save()
        assert rec.status()["problem"]=="write_failed"
        assert len(json.loads(store.path.read_text())["localMiningDeposits"])==4
    rec.last_attempt=0;store.save()
    assert rec.status()["state"]=="protected" and rec.status()["deposits"]==4
    store.data["localMiningDeposits"].append(point(signal=8, latitude=999))
    store.save()
    assert rec.status()["problem"]=="invalid_rows" and rec.status()["deposits"]==4
    store.data["localMiningDeposits"].pop();store.save()
    assert rec.status()["state"]=="protected"
    # Empty/reset live state cannot empty the independent ledger.
    store.path.write_text(json.dumps({"localMiningDeposits":[point(signal=1, notes="live revision")],
       "localMiningSelections":{"12345678901234567:icy test a 2 a":{"siteId":1000000020,"signal":4}},
       "miningBrowserPendingNavigation":{"deposit":{"id":1000000030}},
       "activeMiningSiteId":1000000040}))
    store=hud.LocalStore(store.path); rec=store.mining_recovery
    st=rec.status(); assert (st["recoverableDeposits"],st["recoverableCenters"])==(3,1),st
    with patch.object(threading.Thread,"start"),patch.multiple(hud.MongrelHudApp,
        _restore_scheduled_voice=lambda self:None,_refresh_voice_pack_status=lambda self:None,_ensure_voice_worker=lambda self:None):
        app=hud.MongrelHudApp(store,"<html></html>")
    token=app.register_controller_device()
    server=ThreadingHTTPServer(("127.0.0.1",0),hud.make_handler(app))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base="http://127.0.0.1:"+str(server.server_port)
    opener=build_opener(ProxyHandler({}))
    def request(path, body=None, authorized=True, origin=None):
        headers={"Content-Type":"application/json"}
        if authorized:headers["Cookie"]="mongrel_hud="+token
        if origin:headers["Origin"]=origin
        req=Request(base+path, data=None if body is None else json.dumps(body).encode(),headers=headers)
        try:
            with opener.open(req,timeout=5) as r:return r.status,r.headers,json.loads(r.read())
        except HTTPError as e:return e.code,e.headers,json.loads(e.read())
    try:
        download="/api/mining-recovery/download"; restore="/api/mining-recovery/restore"
        assert request(download,authorized=False)[0]==401
        status,headers,data=request(download)
        assert status==200 and "attachment" in headers["Content-Disposition"] and headers["Cache-Control"]=="no-store"
        assert len(data["deposits"])==4
        revision=rec.status()["revision"]
        assert request(restore,{"revision":revision},authorized=False)[0]==401
        assert request(restore,{"revision":revision},origin="http://untrusted.invalid")[0]==403
        assert request(restore,{"revision":revision,"replace":True})[0]==400
        assert request(restore,{"revision":"bad"})[0]==400
        with patch.object(hud,"request_scout_json",side_effect=AssertionError("no outbound calls allowed")):
            code,_,result=request(restore,{"revision":revision})
            assert code==200 and result["restoredDeposits"]==3 and result["restoredCenters"]==1,result
            rows=store.data["localMiningDeposits"]
            assert len(rows)==4 and rows[0]["notes"]=="live revision"
            restored=rows[1:]
            assert all(row["id"]>1000000040 for row in restored)
            assert all(row["archiveSyncState"] in ("uncertain","acknowledged") for row in restored)
            assert len([row for row in restored if row.get("sharedId")==42])==1
            center=store.data["localMiningCenters"][0]
            assert center["latitude"]==18.0 and center["recoveredVerifyArchive"] is True
            try:app.publish_local_mining_record("center",str(center["id"]))
            except ValueError as e:assert str(e)=="mining_recovered_record_verify_archive"
            else:raise AssertionError("restored center was publishable")
            assert store.data["activeMiningSiteId"]==1000000040
            assert store.data["miningBrowserPendingNavigation"]["deposit"]["id"]==1000000030
            assert store.data["localMiningSelections"]["12345678901234567:icy test a 2 a"]["siteId"]==1000000020
            assert app.mining_publish_status()["confirmed"]==1
            assert app.mining_publish_status()["uncertain"]==2
            assert request(restore,{"revision":revision})[0]==400
            code,_,result=request(restore,{"revision":rec.status()["revision"]})
            assert code==200 and result["restoredDeposits"]==result["restoredCenters"]==0
    finally:
        server.shutdown();server.server_close();thread.join()
    # Primary corruption: fallback restores and quarantines invalid primary.
    rec.path.write_text("not-json")
    store=hud.LocalStore(store.path)
    assert store.mining_recovery.status()["state"]=="protected"
    assert list(Path(tmp).glob("*.damaged-*"))
    # Both malformed: no destructive overwrite or false green.
    store.mining_recovery.path.write_bytes(b"broken-primary")
    store.mining_recovery.previous.write_bytes(b"broken-previous")
    store=hud.LocalStore(store.path)
    assert store.mining_recovery_status()["problem"]=="unreadable"
    store.save()
    assert store.mining_recovery.path.read_bytes()==b"broken-primary"
    assert store.mining_recovery.previous.read_bytes()==b"broken-previous"
print("Mining recovery: migration, cumulative backup, failures, private export, paired merge, navigation and archive safety passed")

# Portable source -> destination import is a separate, strictly local merge.
# The file itself is untrusted even when its shape and location hashes are valid.
with tempfile.TemporaryDirectory() as tmp:
    source_root=Path(tmp)/"source";source_root.mkdir()
    target_root=Path(tmp)/"target";target_root.mkdir()
    source=make_store(source_root)
    source.data["localMiningDeposits"] += [
        point(signal=6, notes="Older copy of backed-up record"),
        point(signal=7, archiveSyncState="acknowledged", sharedStatus="approved", sharedId=987654321,
              sharedReportId="foreign-receipt", sharedAcknowledgedAt="2026-12-25T00:00:00Z"),
    ]
    source.data["localMiningCenters"][0]["latitude"]=89.0
    source.data["localMiningCenters"].append(point("center",signal=8,sharedStatus="approved",sharedId=97654321))
    source.save()
    raw=source.mining_recovery_export()
    target=make_store(target_root)
    target.data["localMiningDeposits"].append(point(signal=6, notes="Destination backup wins"))
    target.save()
    target.data["localMiningDeposits"].pop()
    target.data["activeMiningSiteId"]=1000000050
    target.data["miningBrowserPendingNavigation"]={"center":{"id":1000000060}}
    target.save()
    rec=target.mining_recovery
    with patch.object(threading.Thread,"start"),patch.multiple(hud.MongrelHudApp,
        _restore_scheduled_voice=lambda self:None,_refresh_voice_pack_status=lambda self:None,_ensure_voice_worker=lambda self:None):
        app=hud.MongrelHudApp(target,"<html></html>")
    token=app.register_controller_device()
    server=ThreadingHTTPServer(("127.0.0.1",0),hud.make_handler(app))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base="http://127.0.0.1:"+str(server.server_port)
    opener=build_opener(ProxyHandler({}))
    preview="/api/mining-recovery/import-preview"; apply="/api/mining-recovery/import"
    def upload(path, payload=raw, revision=None, authorized=True, origin=None, content_type="application/json"):
        headers={"Content-Type":content_type}
        if authorized:headers["Cookie"]="mongrel_hud="+token
        if origin:headers["Origin"]=origin
        if revision is not None:headers["X-Mining-Recovery-Revision"]=revision
        req=Request(base+path,data=payload,headers=headers)
        try:
            with opener.open(req,timeout=5) as res:return res.status,json.loads(res.read())
        except HTTPError as e:return e.code,json.loads(e.read())
    try:
        before=[p.read_bytes() for p in (target.path,rec.path,rec.previous)]
        assert upload(preview,authorized=False)[0]==401
        assert upload(apply,authorized=False)[0]==401
        assert upload(preview,origin="https://hostile.invalid")[0]==403
        assert upload(preview,content_type="text/plain")[0]==400
        assert upload(preview,b'{"schema":1,"schema":1}')[0]==400
        assert upload(preview,b'{"secret":"never import configuration"}')[0]==400
        with patch.object(hud,"MINING_RECOVERY_LIMIT",100):
            assert upload(preview)[0]==400
        malformed=json.loads(raw)
        malformed["deposits"]["0"*64]=next(iter(malformed["deposits"].values()))
        assert upload(preview,json.dumps(malformed).encode())[0]==400
        code,plan=upload(preview)
        assert code==200 and plan["ok"]
        assert {key:plan[key] for key in ("addDeposits","addCenters","existingDeposits","existingCenters",
            "backupOnlyDeposits","conflictingCenters","ignoredReceipts")}=={
                "addDeposits":1,"addCenters":1,"existingDeposits":3,"existingCenters":1,
                "backupOnlyDeposits":1,"conflictingCenters":1,"ignoredReceipts":1},plan
        assert [p.read_bytes() for p in (target.path,rec.path,rec.previous)]==before
        assert upload(apply)[0]==400
        assert upload(apply,raw+b" ",revision=plan["revision"])[0]==400
        # A competing new local record invalidates an earlier preview.
        target.data["localMiningDeposits"].append(point(signal=9))
        target.save()
        assert upload(apply,revision=plan["revision"])[0]==400
        code,plan=upload(preview);assert code==200
        with patch.object(hud,"request_scout_json",side_effect=AssertionError("import must not publish")):
            code,result=upload(apply,revision=plan["revision"])
            assert code==200 and result["importedDeposits"]==result["importedCenters"]==1,result
            assert result["miningRecovery"]["state"]=="protected"
            dep=next(row for row in target.data["localMiningDeposits"] if row["signal"]==7)
            cen=next(row for row in target.data["localMiningCenters"] if row["signal"]==8)
            assert dep["archiveSyncState"]=="uncertain" and cen["recoveredVerifyArchive"] is True
            assert all(k not in row for row in (dep,cen) for k in ("sharedStatus","sharedId","sharedReportId","archiveCommander"))
            assert dep["id"]>1000000060 and cen["id"]>dep["id"]
            assert target.data["activeMiningSiteId"]==1000000050
            assert target.data["miningBrowserPendingNavigation"]=={"center":{"id":1000000060}}
            assert next(row for row in target.data["localMiningCenters"] if row["signal"]==3)["latitude"]==12.3
            for kind,row in (("deposit",dep),("center",cen)):
                try:app.publish_local_mining_record(kind,str(row["id"]))
                except ValueError:pass
                else:raise AssertionError("imported location could be submitted")
            assert app.mining_publish_status()["confirmed"]==1
            assert b"foreign-receipt" not in target.mining_recovery_export()
            assert upload(apply,revision=plan["revision"])[0]==400
            code,again=upload(preview)
            assert code==200 and again["addDeposits"]==again["addCenters"]==0
            code,result=upload(apply,revision=again["revision"])
            assert code==200 and result["importedDeposits"]==result["importedCenters"]==0
        # A failed primary state save rolls the merge back without claiming success.
        source.data["localMiningDeposits"].append(point(signal=11));source.save()
        next_raw=source.mining_recovery_export()
        code,plan=upload(preview,next_raw);assert code==200 and plan["addDeposits"]==1
        with patch.object(target,"save",side_effect=OSError("disk full")):
            assert upload(apply,next_raw,revision=plan["revision"])[0]==503
        assert not any(row["signal"]==11 for row in target.data["localMiningDeposits"])
        # A failed secondary backup is reported truthfully; primary location persists.
        with patch.object(rec,"_write",side_effect=OSError("disk full")):
            code,result=upload(apply,next_raw,revision=plan["revision"])
            assert code==200 and result["miningRecovery"]["problem"]=="write_failed"
        assert any(row["signal"]==11 for row in json.loads(target.path.read_text())["localMiningDeposits"])
        code,again=upload(preview,next_raw)
        assert code==200 and again["addDeposits"]==0
        rec.last_attempt=0;target.save()
        restarted=hud.LocalStore(target.path)
        assert restarted.mining_recovery_status()["state"]=="protected"
        assert next(r for r in restarted.data["localMiningDeposits"] if r["signal"]==11)["archiveSyncState"]=="uncertain"
        assert next(r for r in restarted.mining_recovery.archive["deposits"].values() if r["signal"]==6)["notes"]=="Destination backup wins"
    finally:
        server.shutdown();server.server_close();thread.join()
print("Portable mining import: paired raw-file preview, merge fence, conflicts, no receipt trust, no publication, storage failures and restart passed")
