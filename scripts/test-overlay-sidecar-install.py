"""Local inert archive tests; never execute package content."""
from pathlib import Path
import sys,json,tempfile,zipfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from sidecar_install import *

def rejects(fn):
    try: fn()
    except (ValueError,OSError,zipfile.BadZipFile): return
    raise AssertionError("invalid operation accepted")

with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    root=base/"overlay"
    a="a"*40;b="b"*40
    def archive(commit,content=b"synthetic",extra=None):
        path=base/(commit+".zip")
        files={EXE:content,"_internal/test.dll":b"fixture"}
        import hashlib
        manifest={"schema":1,"channel":CHANNEL,"commit":commit,"files":{
            k:{"size":len(v),"sha256":hashlib.sha256(v).hexdigest()} for k,v in files.items()}}
        with zipfile.ZipFile(path,"w") as z:
            for k,v in files.items(): z.writestr(k,v)
            z.writestr(MANIFEST,json.dumps(manifest))
            if extra: z.writestr(*extra)
        return path
    first=archive(a)
    rejects(lambda:stage(first,root,"0"*64,a))
    rejects(lambda:stage(first,root,sha(first),b))
    assert active_executable(root) is None
    d=stage(first,root,sha(first),a)
    assert verify(d,a)["commit"]==a and active_executable(root) is None
    rejects(lambda:stage(first,root,sha(first),a))
    assert activate(root,a)["previous"] is None
    assert active_executable(root)==d/EXE
    completed=[]
    assert active_executable(root,progress=lambda *row:completed.append(row))==d/EXE
    assert completed[0]==(0,16,0,2) and completed[-1]==(16,16,2,2)
    assert all(a[0]<=b[0] and a[2]<b[2] for a,b in zip(completed,completed[1:]))
    assert all(row[1]==16 and row[3]==2 for row in completed)
    (d/EXE).write_bytes(b"tampering")
    rejects(lambda:verify(d,a,progress=lambda *row:None))
    (d/EXE).write_bytes(b"synthetic")
    # The per-launch receipt is a bounded presentation hint, not an authorization.
    from studio_startup import ready_path,announce_ready,consume_ready
    request=base/(".studio-close-"+"1"*32)
    marker=ready_path(request)
    assert marker==base/(".studio-ready-"+"1"*32)
    assert ready_path(None) is None and ready_path(base/"other") is None
    assert not consume_ready(request)
    marker.write_bytes(b"not ready")
    assert not consume_ready(request) and not announce_ready(request)
    assert marker.read_bytes()==b"not ready"
    marker.unlink()
    assert announce_ready(request) and not announce_ready(request)
    assert consume_ready(request) and not consume_ready(request)
    second=archive(b,b"second")
    e=stage(second,root,sha(second),b)
    before=(root/"active.json").read_bytes()
    with patch("sidecar_install.os.replace",side_effect=OSError("simulated failure")):
        rejects(lambda:activate(root,b))
    assert (root/"active.json").read_bytes()==before
    assert active_executable(root)==d/EXE
    assert activate(root,b)["previous"]==a
    assert active_executable(root)==e/EXE
    (d/EXE).write_bytes(b"corrupted")
    rejects(lambda:rollback(root))
    assert active_executable(root)==e/EXE
    (d/EXE).write_bytes(b"synthetic")
    assert rollback(root)["active"]==a
    assert active_executable(root)==d/EXE
    (e/"unexpected.dll").write_bytes(b"x")
    rejects(lambda:activate(root,b))
    assert active_executable(root)==d/EXE
    for n in ("../escape","/absolute","C:/absolute","_internal/CON.txt","_internal/abc.","_internal/TEST.dll"):
        c="c"*40
        bad=archive(c,extra=(n,b"x"))
        rejects(lambda:stage(bad,root,sha(bad),c))
        assert not (root/"versions"/c).exists()
    assert not list((root/"versions").glob(".stage-*"))
    assert not list(root.glob(".active-*"))
    assert not (base/"escape").exists()
print("Sidecar staging: trusted digest, exact inventory, safe paths, version isolation, atomic activation and rollback passed")


# The Windows conversion is deterministic even on a non-Windows test runner.
# In particular, extended and UNC spelling is idempotent and device paths
# cannot be passed through as trusted filesystem paths.
assert windows_extended_path(r"C:\Users\Test User\AppData\Local\MongrelHUD-Advanced")==r"\\?\C:\Users\Test User\AppData\Local\MongrelHUD-Advanced"
assert windows_extended_path(r"\\?\C:\Users\Test User\AppData\Local")==r"\\?\C:\Users\Test User\AppData\Local"
assert windows_extended_path(r"\\server\share\folder")==r"\\?\UNC\server\share\folder"
assert windows_extended_path(r"\\?\UNC\server\share\folder")==r"\\?\UNC\server\share\folder"
for bad in (r"C:relative",r"\relative",r"\\.\PhysicalDrive0",r"\\?\GLOBALROOT\Device\HarddiskVolume1"):
    rejects(lambda:windows_extended_path(bad))
print("Win32 extended local/UNC file path conversion passed")
