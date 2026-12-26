"""Synthetic install/upgrade/rollback and failure fixtures; no real executable."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from local_install import install,hash_file
from lifecycle import InstanceLock
from app_support import APP_VERSION

with TemporaryDirectory() as tmp:
    base=Path(tmp)
    root=base/"app"
    prefs=base/"prefs"
    one,two=base/"one.exe",base/"two.exe"
    one.write_bytes(b"qualified build one")
    two.write_bytes(b"qualified build two")
    def qualify(path,version):
        assert path.name=="MongrelScout.exe"
        return APP_VERSION
    def run(source,**kw):
        return install(source,hash_file(source),root=root,prefs=prefs,validator=qualify,**kw)
    result=run(one)
    active=root/"MongrelScout.exe"
    assert active.read_bytes()==one.read_bytes() and not result["rollbackAvailable"]
    same=run(one)
    assert same["rollbackAvailable"] and (root/"MongrelScout.previous.exe").read_bytes()==one.read_bytes()
    result=run(two)
    assert active.read_bytes()==two.read_bytes() and result["rollbackAvailable"]
    assert (root/"MongrelScout.previous.exe").read_bytes()==one.read_bytes()
    install(None,None,root=root,prefs=prefs,validator=qualify,rollback=True)
    assert active.read_bytes()==one.read_bytes()
    assert (root/"MongrelScout.previous.exe").read_bytes()==two.read_bytes()
    try:
        install(two,"0"*64,root=root,prefs=prefs,validator=qualify)
        raise AssertionError("Hash mismatch accepted")
    except ValueError:
        pass
    def reject(path,version):
        raise ValueError("synthetic qualification failure")
    try:
        install(two,hash_file(two),root=root,prefs=prefs,validator=reject)
        raise AssertionError("Unqualified executable installed")
    except ValueError:
        pass
    assert active.read_bytes()==one.read_bytes()
    lock=InstanceLock(prefs)
    assert lock.acquire()
    try:
        try:
            run(two)
            raise AssertionError("Running instance not protected")
        except RuntimeError:
            pass
    finally:
        lock.close()
    assert active.read_bytes()==one.read_bytes()
print("Local Windows installation, verified staging, rollback and instance-lock fixtures passed")

# Failure after the pending copy is durable must preserve the active and older
# rollback executable. Simulate process termination both before and after
# activation, not just an invalid download.
from unittest.mock import patch
import os
class Interrupted(BaseException): pass
with TemporaryDirectory() as tmp:
    base=Path(tmp)
    root,prefs=base/"app",base/"prefs"
    prefs.mkdir()
    sentinel={"settings.json":b'{"schema":1,"custom":"keep"}',
              "website-token.protected":b"opaque protected credential fixture",
              "mining-history.sqlite3":b"opaque ledger fixture"}
    for name,data in sentinel.items(): (prefs/name).write_bytes(data)
    one,two,three=[base/f"build-{n}.exe" for n in range(1,4)]
    for i,source in enumerate((one,two,three),1):source.write_bytes(f"qualified build {i}".encode())
    def run(source=None,**kw):
        return install(source,hash_file(source) if source else None,root=root,prefs=prefs,validator=qualify,**kw)
    active=root/"MongrelScout.exe"
    previous=root/"MongrelScout.previous.exe"
    pending=root/"MongrelScout.rollback-pending.exe"
    run(one);run(two)
    real_replace=os.replace
    def interrupt_before(src,dst):
        if Path(dst).name==active.name:raise Interrupted()
        return real_replace(src,dst)
    try:
        with patch("local_install.os.replace",side_effect=interrupt_before): run(three)
    except Interrupted:pass
    else:raise AssertionError("activation did not interrupt")
    assert active.read_bytes()==two.read_bytes()
    assert previous.read_bytes()==one.read_bytes()
    assert pending.read_bytes()==two.read_bytes()
    # A valid rollback remains available after a failed *new* update.
    run(rollback=True)
    assert active.read_bytes()==one.read_bytes() and previous.read_bytes()==two.read_bytes()
    assert not pending.exists()
    run(two)
    def interrupt_after(src,dst):
        if Path(src).name==pending.name and Path(dst).name==previous.name:raise Interrupted()
        return real_replace(src,dst)
    try:
        with patch("local_install.os.replace",side_effect=interrupt_after):run(three)
    except Interrupted:pass
    else:raise AssertionError("rollback promotion did not interrupt")
    assert active.read_bytes()==three.read_bytes()
    assert pending.read_bytes()==two.read_bytes()
    assert previous.read_bytes()==one.read_bytes()
    # Reconciliation chooses the immediately preceding version, not the
    # older previous file. Rollback then leaves the new build as previous.
    run(rollback=True)
    assert active.read_bytes()==two.read_bytes() and previous.read_bytes()==three.read_bytes()
    assert not pending.exists()
    # Ordinary promotion failure is a committed install with retained backup.
    def blocked_promotion(src,dst):
        if Path(src).name==pending.name and Path(dst).name==previous.name:raise PermissionError("fixture")
        return real_replace(src,dst)
    with patch("local_install.os.replace",side_effect=blocked_promotion):
        result=run(one)
    assert result["rollbackPending"] and result["rollbackAvailable"]
    assert active.read_bytes()==one.read_bytes() and pending.read_bytes()==two.read_bytes()
    # Retrying the same build must reconcile and retain the actual prior build.
    result=run(one)
    assert not result["rollbackPending"] and previous.read_bytes()==two.read_bytes()
    assert not pending.exists()
    assert {name:(prefs/name).read_bytes() for name in sentinel}==sentinel
print("Interrupted Scout activation and backup promotion preserve both rollback copies, exact preferences, protected credentials and ledger bytes")
