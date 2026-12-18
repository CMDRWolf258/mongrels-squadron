"""Collect actual candidate notices and installed native/asset fingerprints.

This inventory is not a redistribution clearance or a complete source offer.
"""
from importlib.metadata import distribution
from pathlib import Path
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
import argparse,sys,platform,os,json,shutil
from hashlib import file_digest
from base64 import urlsafe_b64encode

ASSETS={".dll",".pyd",".exe",".onnx",".ttf",".otf"}
NOTICE_PREFIXES=("license","licence","copying","notice","thirdparty",
                 "third-party","third_party","credits","copyright","attribution")
ROOT=Path(__file__).resolve().parents[1]
# Upstream model files are Apache-2.0 in the RapidOCR maintainer's model
# repository. These exact digests were confirmed against the actual frozen
# Windows HUD inventory (run 50393046169, artifact 17270380038).
OCR_MODELS={
    "ch_PP-OCRv4_det_infer.onnx":"d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9",
    "ch_PP-OCRv4_rec_infer.onnx":"48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b",
    "ch_ppocr_mobile_v2.0_cls_infer.onnx":"e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c"
}

def verify_models(assets):
    models=[row for row in assets if row["path"].lower().endswith(".onnx")]
    found={Path(row["path"]).name:row["sha256"] for row in models}
    if len(models)!=len(OCR_MODELS) or found!=OCR_MODELS:
        raise ValueError("OCR model bytes do not match upstream model inventory")


def is_notice(parts):
    # A package's Python implementation of e.g. SPDX license parsing is not
    # a notice. Recognize LICENSE files and nested dist-info license trees.
    name=parts[-1].lower()
    if name.endswith((".py",".pyc",".pyd")) or "__pycache__" in parts:
        return False
    return name.startswith(NOTICE_PREFIXES) or any(
        part.lower().endswith(".dist-info") and i+1<len(parts)
        and parts[i+1].lower()=="licenses" for i,part in enumerate(parts))

def sha(path):
    with path.open("rb") as f:return file_digest(f,"sha256").hexdigest()

def copy_notice(source,dest):
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,dest)

def copy_native_source_materials(output):
    """Copy exact upstream native license, source and build-patch material."""
    root=ROOT/"scripts/third-party/advanced-native"
    manifest=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    expected={row["path"]:row["sha256"] for row in manifest}
    actual={p.relative_to(root).as_posix():sha(p) for p in root.rglob("*")
            if p.is_file() and p.name not in (".gitattributes","manifest.json","SOURCE-CORRESPONDENCE.txt")}
    if len(expected)!=len(manifest) or actual!=expected:
        raise ValueError("Native upstream notice/source material differs from reviewed Git blobs")
    dest=output/"native-source-materials"
    for path in sorted(expected):
        copy_notice(root/path,dest/path)
    for name in ("manifest.json","SOURCE-CORRESPONDENCE.txt"):
        copy_notice(root/name,dest/name)

def asset_record(item,source,dest_name):
    digest=sha(source)
    record=getattr(item,"hash",None)
    record_valid=None
    if record and record.mode=="sha256":
        record_valid=urlsafe_b64encode(bytes.fromhex(digest)).decode().rstrip("=")==record.value
        if not record_valid:raise ValueError("Installed asset differs from distribution RECORD: "+dest_name)
    return {"path":dest_name,"bytes":source.stat().st_size,"sha256":digest,
            "recordSHA256Matched":record_valid}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile",choices=("renderer","hud"),default="renderer")
    parser.add_argument("--output",type=Path,default=Path("overlay-package-notices"))
    args=parser.parse_args()
    output=args.output
    output.mkdir(exist_ok=True)
    pending=["PySide6","PyInstaller","pyinstaller-hooks-contrib","psutil"] if args.profile=="renderer" else [
        Requirement(line.strip()).name for line in (ROOT/"downloads/mongrel-hud/build-requirements-windows.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")]
    seen=set()
    records=[]
    native=[]
    while pending:
        name=pending.pop()
        key=canonicalize_name(name)
        if key in seen: continue
        seen.add(key)
        d=distribution(name)
        files=[]
        assets=[]
        for item in d.files or ():
            if ".." in item.parts or item.is_absolute():continue
            source=Path(d.locate_file(item))
            if not source.is_file():continue
            item_name=Path(str(item)).as_posix()
            if source.suffix.lower() in ASSETS:
                assets.append(asset_record(item,source,item_name))
            if not is_notice(item.parts) or source.stat().st_size>20*1024*1024:continue
            dest=output/key/Path(str(item))
            copy_notice(source,dest)
            files.append(dest.relative_to(output).as_posix())
        if key=="rapidocr-onnxruntime" and d.version=="1.4.4":
            verify_models(assets)
            for source in sorted((ROOT/"scripts/third-party/rapidocr-1.4.4").iterdir()):
                dest=output/key/"upstream-v1.4.4"/source.name
                copy_notice(source,dest)
                files.append(dest.relative_to(output).as_posix())
        records.append({"name":d.metadata["Name"],"version":d.version,
            "license":d.metadata.get("License-Expression") or d.metadata.get("License"),
            "notices":sorted(files),
            "projectURLs":d.metadata.get_all("Project-URL") or [],
            "homePage":d.metadata.get("Home-page")})
        native.extend({**row,"distribution":d.metadata["Name"],"version":d.version} for row in assets)
        for raw in d.requires or ():
            req=Requirement(raw)
            if req.marker is None or req.marker.evaluate({"extra":""}): pending.append(req.name)
    # Capture the runtime's own license from the exact interpreter used to
    # freeze the executable, not a similarly named package on PyPI.
    python_notice=Path(sys.base_prefix)/"LICENSE.txt"
    if python_notice.is_file():copy_notice(python_notice,output/"python-runtime"/"LICENSE.txt")
    copy_native_source_materials(output)
    (output/"inventory.json").write_text(json.dumps(sorted(records,key=lambda x:x["name"].lower()),indent=2),encoding="utf-8")
    (output/"installed-native-assets.json").write_text(json.dumps(sorted(native,key=lambda x:(x["distribution"],x["path"])),indent=2),encoding="utf-8")
    (output/"READ-ME.txt").write_text("Internal qualification only. Inventory and supplied notices do not establish redistribution clearance. Review Qt/PySide6, Qt WebEngine/Chromium and all bundled dependencies, source availability and relinking obligations before any public distribution. Installed asset hashes identify build inputs, not source equivalence.\n",encoding="utf-8")

    notice_hashes={p.relative_to(output).as_posix():sha(p) for p in sorted(output.rglob("*")) if p.is_file() and p.name!="build-evidence.json"}
    (output/"build-evidence.json").write_text(json.dumps({"profile":args.profile,
        "commit":os.environ.get("GITHUB_SHA"),"python":sys.version,"platform":platform.platform(),
        "noticeSHA256":notice_hashes,"redistributionApproved":False,"correspondingSourceVerified":False,
        "nativeInventoryRequiresReview":True},indent=2),encoding="utf-8")

if __name__=="__main__":main()
