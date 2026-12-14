"""Exercise actual packaged install, update and rollback in disposable CI folders."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from local_install import install,hash_file,qualify
from app_support import APP_VERSION

source=Path(sys.argv[1]).resolve()
expected=hash_file(source)
with TemporaryDirectory(prefix="scout-install-ci-") as tmp:
    root=Path(tmp)/"app"
    prefs=Path(tmp)/"prefs"
    result=install(source,expected,root=root,prefs=prefs)
    active=root/"MongrelScout.exe"
    assert result["version"]==APP_VERSION and hash_file(active)==expected
    assert not result["rollbackAvailable"]
    result=install(source,expected,root=root,prefs=prefs)
    assert result["rollbackAvailable"] and hash_file(root/"MongrelScout.previous.exe")==expected
    result=install(None,None,root=root,prefs=prefs,rollback=True)
    assert result["version"]==APP_VERSION and hash_file(active)==expected
    # Launch the installed binary, not the original build output.
    assert qualify(active,APP_VERSION)==APP_VERSION
print("Actual packaged Windows install, repeat install, rollback and installed self-test passed")
