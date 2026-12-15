"""Offline release selection and strict extraction fixtures."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from development_updater import choose,unpack,hash_file,ARCHIVE,REPO
commit="a"*40
tag="mongrel-scout-dev-"+commit[:12]
url="https://github.com/"+REPO+"/releases/download/"+tag+"/"+ARCHIVE
release={"draft":False,"prerelease":True,"tag_name":tag,
         "body":"Scout build sequence: 42\nScout commit: "+commit,
         "assets":[{"name":ARCHIVE,"browser_download_url":url,"digest":"sha256:"+"b"*64,"size":100}]}
assert choose([release],41)["sequence"]==42
assert choose([release],42) is None
assert choose([{**release,"prerelease":False}],41) is None
assert choose([release,release],41) is None
assert choose([{**release,"assets":[{**release["assets"][0],"digest":None}]}],41) is None
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    archive=root/ARCHIVE
    exe=root/"test.exe"
    exe.write_bytes(b"fixture")
    manifest={"schema":1,"channel":"standalone-scout-development","commit":commit,
              "buildSequence":42,"reportingEnabled":False,"filename":"MongrelScout.exe",
              "sha256":hash_file(exe)}
    def create(extra=None):
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("MongrelScout.exe",b"fixture")
            z.writestr("MongrelScoutSetup.exe",b"setup fixture")
            z.writestr("Scout-build.json",json.dumps(manifest))
            z.writestr("SHA256.txt","fixture")
            if extra: z.writestr(extra,b"bad")
        return {"commit":commit,"sequence":42,"size":archive.stat().st_size,"sha256":hash_file(archive)}
    offer=create()
    dest=root/"out"
    dest.mkdir()
    assert unpack(archive,dest,offer).read_bytes()==b"setup fixture"
    for bad in ("../escape.exe","MongrelHUD.exe"):
        offer=create(bad)
        try:
            unpack(archive,dest,offer)
            raise AssertionError("Unsafe package accepted")
        except ValueError: pass
print("Development updater channel, sequence, digest and archive validation fixtures passed")
