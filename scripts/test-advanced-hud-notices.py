"""Offline notice and asset inventory checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from base64 import urlsafe_b64encode
from hashlib import sha256
from collect_overlay_package_notices import is_notice,asset_record,verify_models,OCR_MODELS

for path in ("onnxruntime/ThirdPartyNotices.txt","tqdm/dist/LICENCE",
             "numpy-1.dist-info/licenses/numpy/source.txt","foo/COPYING",
             "foo/COPYRIGHT.txt","foo/ATTRIBUTIONS.md"):
    assert is_notice(Path(path).parts),path
for path in ("packaging/licenses/__init__.py","foo/LICENSE.pyc","foo/code.py",
             "foo/__pycache__/LICENSE.txt"):
    assert not is_notice(Path(path).parts),path
with TemporaryDirectory() as d:
    p=Path(d)/"fixture.onnx";p.write_bytes(b"exact test model")
    digest=sha256(p.read_bytes()).digest()
    with_hash=SimpleNamespace(hash=SimpleNamespace(mode="sha256",value=urlsafe_b64encode(digest).decode().rstrip("=")))
    row=asset_record(with_hash,p,"fixture.onnx")
    assert row=={"path":"fixture.onnx","bytes":16,"sha256":digest.hex(),"recordSHA256Matched":True}
    p.write_bytes(b"not the original")
    try:asset_record(with_hash,p,"fixture.onnx")
    except ValueError:pass
    else:raise AssertionError("mismatch accepted")
    assert asset_record(SimpleNamespace(hash=None),p,"fixture.onnx")["recordSHA256Matched"] is None
print("Notice filename coverage and installed model RECORD verification passed")

models=[{"path":"rapidocr_onnxruntime/models/"+name,"sha256":digest} for name,digest in OCR_MODELS.items()]
verify_models(models)
for invalid in (models[:-1],models+[models[0]], [{**models[0],"sha256":"0"*64},*models[1:]]):
    try:verify_models(invalid)
    except ValueError:pass
    else:raise AssertionError("incorrect OCR model inventory accepted")
print("Upstream OCR model byte identity lock passed")

from collect_overlay_package_notices import copy_native_source_materials
with TemporaryDirectory() as d:
    output=Path(d)
    copy_native_source_materials(output)
    import json
    folder=output/"native-source-materials"
    manifest=json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    assert len(manifest)==16
    for row in manifest:
        assert sha256((folder/row["path"]).read_bytes()).hexdigest()==row["sha256"]
    assert (folder/"SOURCE-CORRESPONDENCE.txt").is_file()
print("Exact upstream native license and source material copy passed")
