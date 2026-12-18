from pathlib import Path
import hashlib,io,json,tarfile
from tempfile import TemporaryDirectory
from retain_advanced_hud_python_sources import rows,retrieve,verify,select,safe_url,publish

def reject(fn):
    try:fn()
    except (ValueError,RuntimeError,OSError):return
    raise AssertionError("Invalid source or publication accepted")

assert len(rows())==7
with TemporaryDirectory() as d:
    root=Path(d);fixture=root/"fixture.tar.gz"
    payload=b"Metadata-Version: 2.1\nName: fixture\nVersion: 1.0\n"
    with tarfile.open(fixture,"w:gz") as z:
        entry=tarfile.TarInfo("fixture-1.0/PKG-INFO");entry.size=len(payload)
        z.addfile(entry,io.BytesIO(payload))
    content=fixture.read_bytes()
    row={"project":"fixture","version":"1.0","name":"fixture-1.0.tar.gz","sha256":hashlib.sha256(content).hexdigest()}
    asset={"filename":row["name"],"packagetype":"sdist","yanked":False,"size":len(content),
           "digests":{"sha256":row["sha256"]},"url":"https://files.pythonhosted.org/packages/fixture-1.0.tar.gz"}
    metadata={"info":{"name":"fixture","version":"1.0"},"urls":[asset]}
    def opener(url,host,name=None):
        return io.BytesIO(json.dumps(metadata).encode() if host=="pypi.org" else content)
    retrieve(row,root,opener)
    assert (root/row["name"]).read_bytes()==content
    reject(lambda:select({**row,"sha256":"0"*64},metadata))
    reject(lambda:safe_url("https://elsewhere.example/source.tar.gz","files.pythonhosted.org"))
    reject(lambda:verify({**row,"name":"fixture-2.0.tar.gz","version":"2.0"},fixture))
    reject(lambda:publish(root))
print("Python source pins, metadata, digest and main-only publishing fixtures passed")
