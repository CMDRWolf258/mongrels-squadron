"""Collect candidate dependency metadata and available original notices.

This inventory is not a redistribution clearance or a complete source offer.
"""
from importlib.metadata import distribution
from pathlib import Path
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
import argparse,sys,platform,os,json,shutil
from hashlib import file_digest

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--profile",choices=("renderer","hud"),default="renderer")
parser.add_argument("--output",type=Path,default=Path("overlay-package-notices"))
args=parser.parse_args()
output=args.output
output.mkdir(exist_ok=True)
pending=["PySide6","PyInstaller","pyinstaller-hooks-contrib","psutil"] if args.profile=="renderer" else [
    Requirement(line.strip()).name for line in Path("downloads/mongrel-hud/build-requirements-windows.txt").read_text(encoding="utf-8").splitlines()
    if line.strip() and not line.lstrip().startswith("#")]
seen=set()
records=[]
while pending:
    name=pending.pop()
    key=canonicalize_name(name)
    if key in seen: continue
    seen.add(key)
    d=distribution(name)
    files=[]
    for item in d.files or ():
        if not any(part.lower().startswith(("license","copying","notice","third-party","third_party","credits")) for part in item.parts): continue
        source=Path(d.locate_file(item))
        if not source.is_file() or source.stat().st_size>20*1024*1024: continue
        # Preserve source relative filenames within each distribution.
        if ".." in item.parts or item.is_absolute(): continue
        dest=output/key/Path(str(item))
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,dest)
        files.append(str(dest.relative_to(output)))
    records.append({"name":d.metadata["Name"],"version":d.version,
        "license":d.metadata.get("License-Expression") or d.metadata.get("License"),
        "notices":sorted(files),
        "projectURLs":d.metadata.get_all("Project-URL") or [],
        "homePage":d.metadata.get("Home-page")})
    for raw in d.requires or ():
        req=Requirement(raw)
        if req.marker is None or req.marker.evaluate({"extra":""}): pending.append(req.name)
(output/"inventory.json").write_text(json.dumps(sorted(records,key=lambda x:x["name"].lower()),indent=2),encoding="utf-8")
(output/"READ-ME.txt").write_text("Internal qualification only. Inventory and supplied notices do not establish redistribution clearance. Review Qt/PySide6, Qt WebEngine/Chromium and all bundled dependencies, source availability and relinking obligations before any public distribution.\n",encoding="utf-8")

# Source URLs from package metadata are discovery hints, not verified offers.
# Python and native libraries bundled by hooks still need separate review.
notice_hashes={}
for path in sorted(output.rglob("*")):
    if path.is_file() and path.name!="build-evidence.json":
        with path.open("rb") as stream:
            notice_hashes[path.relative_to(output).as_posix()]=file_digest(stream,"sha256").hexdigest()
(output/"build-evidence.json").write_text(json.dumps({"profile":args.profile,
    "commit":os.environ.get("GITHUB_SHA"),"python":sys.version,"platform":platform.platform(),
    "noticeSHA256":notice_hashes,"redistributionApproved":False,"correspondingSourceVerified":False,
    "nativeInventoryRequiresReview":True},indent=2),encoding="utf-8")
