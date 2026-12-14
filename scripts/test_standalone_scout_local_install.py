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
