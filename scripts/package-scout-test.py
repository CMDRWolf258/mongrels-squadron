"""Build and verify the private Scout ZIP from the member download manifests."""
import argparse
from pathlib import Path
import re
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ROUTES = (
    "functions/downloads/mongrel-scout.zip.js",
    "functions/api/downloads/mongrel-scout.js",
)
PATTERN = re.compile(r"\{\s*source:\s*'/downloads/mongrel-scout/([^']+)'\s*,\s*path:\s*'([^']+)'\s*\}")
REQUIRED = {
    "load.py", "mission_sync.py", "surveyor.py", "surveyor_intel.py",
    "surveyor_history.py", "surveyor_edd_bridge.py", "intelligence.py",
    "raven_colonization.py",
}
EXTRAS = ("SURVEYOR_BIO_PREDICTIONS.md", "EXOBIOLOGY_TESTING.md")


def manifest():
    pairs = [PATTERN.findall((ROOT / route).read_text(encoding="utf-8")) for route in ROUTES]
    if not pairs[0] or len(pairs[0]) != len(set(pairs[0])) or set(pairs[0]) != set(pairs[1]) or len(pairs[1]) != len(pairs[0]):
        raise ValueError("Scout member ZIP manifests differ or cannot be parsed")
    expected = {("README.md", "README.md"),
                ("THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md"),
                ("licenses/Apache-2.0.txt", "licenses/Apache-2.0.txt")}
    expected.update((name, "MongrelScout/" + name) for name in REQUIRED)
    if not expected.issubset(set(pairs[0])):
        raise ValueError("Scout member ZIP missing required files")
    entries = pairs[0] + [(name, name) for name in EXTRAS]
    targets = set()
    src = ROOT / "downloads/mongrel-scout"
    for source, target in entries:
        for value in (source, target):
            p = Path(value)
            if p.is_absolute() or ".." in p.parts or "\\" in value or ":" in value:
                raise ValueError("Invalid package path")
        if target.casefold() in targets or not (src / source).is_file():
            raise ValueError("Duplicate destination or missing source: " + target)
        targets.add(target.casefold())
    return entries


def build(path):
    src = ROOT / "downloads/mongrel-scout"
    entries = manifest()
    version = re.search(r'^PLUGIN_VERSION = "(\d+\.\d+\.\d+)"$', (src / "load.py").read_text(encoding="utf-8"), re.M)
    if not version:
        raise ValueError("Scout runtime version missing")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for source, target in entries:
            archive.write(src / source, target)
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None or sorted(archive.namelist()) != sorted(target for _, target in entries):
            raise ValueError("Scout archive integrity or file list mismatch")
        for source, target in entries:
            if archive.read(target) != (src / source).read_bytes():
                raise ValueError("Scout archive content mismatch: " + target)
    print("Verified Scout", version.group(1), "private ZIP:", len(entries), "files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the verified ZIP; otherwise verify in a temporary directory.")
    args = parser.parse_args()
    if args.output:
        build(args.output)
    else:
        with tempfile.TemporaryDirectory() as directory:
            build(Path(directory) / "Scout.zip")
