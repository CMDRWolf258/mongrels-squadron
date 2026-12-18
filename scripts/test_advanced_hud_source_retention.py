"""Offline fixture for exact-byte and source-content validation."""
import hashlib
import io
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
from retain_advanced_hud_sources import retrieve, verify, safe_url

def reject(action):
    try:action()
    except (OSError,ValueError,RuntimeError):return
    raise AssertionError("Invalid source accepted")

with TemporaryDirectory() as d:
    root=Path(d)
    fixture=root/"fixture.tar.xz"
    with tarfile.open(fixture,"w:xz") as z:
        data=b"source contents"
        info=tarfile.TarInfo("fixture/qtbase/src/corelib/example.cpp")
        info.size=len(data)
        z.addfile(info,io.BytesIO(data))
    content=fixture.read_bytes()
    url="https://download.qt.io/archive/fixture.tar.xz"
    row={"name":"fixture.tar.xz","bytes":len(content),"sha256":hashlib.sha256(content).hexdigest(),
         "urls":[url],"contains":["qtbase/src/corelib/"]}
    assert retrieve(row,root/"out",opener=lambda *_:io.BytesIO(content)).read_bytes()==content
    reject(lambda:verify({**row,"sha256":"0"*64},fixture))
    reject(lambda:verify({**row,"contains":["missing/"]},fixture))
    reject(lambda:retrieve(row,root/"bad",opener=lambda *_:io.BytesIO(content+b"extra")))
    assert not list((root/"bad").iterdir())
    reject(lambda:safe_url("http://download.qt.io/archive/fixture.tar.xz",row["name"]))
    reject(lambda:safe_url("https://example.com/archive/fixture.tar.xz",row["name"]))
print("Source digest, size, source-tree markers and HTTPS restrictions passed")

from publish_advanced_hud_sources import verified_subset
want={"source.tar.xz":{"size":15,"digest":"sha256:"+"a"*64}}
asset={"name":"source.tar.xz","state":"uploaded",**want["source.tar.xz"]}
assert verified_subset([asset],want)=={"source.tar.xz"}
assert verified_subset([],want)==set()
reject(lambda:verified_subset([asset,asset],want))
reject(lambda:verified_subset([{**asset,"name":"MongrelHUDAdvancedSetup.exe"}],want))
reject(lambda:verified_subset([{**asset,"digest":None}],want))
reject(lambda:verified_subset([{**asset,"size":16}],want))
print("Public source-only asset verification passed")
