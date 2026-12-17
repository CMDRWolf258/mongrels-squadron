"""Prepare a qualified, commit-bound development archive (no credentials)."""
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import shutil
import sys
import zipfile
from tempfile import TemporaryDirectory
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"standalone"/"scout"))
from app_support import APP_VERSION
from release_policy import CHANNEL,REPORTING_CAPABLE,command_deck_available

def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()

def main():
    commit=os.environ.get("GITHUB_SHA","")
    if not re.fullmatch(r"[a-f0-9]{40}",commit):
        raise ValueError("Full source revision required")
    sequence=int(os.environ["GITHUB_RUN_NUMBER"])
    if sequence<=0:
        raise ValueError("Positive release sequence required")
    report=Path(sys.argv[1])
    data=json.loads(report.read_text(encoding="utf-8"))
    if data.get("version")!=APP_VERSION or data.get("ok") is not True or data.get("packaged") is not True or data.get("reportingCapable",False) is not REPORTING_CAPABLE:
        raise ValueError("Packaged qualification required")
    if (data.get("channel")!=CHANNEL or data.get("buildCommit")!=commit
            or type(data.get("buildSequence")) is not int or data["buildSequence"]!=sequence):
        raise ValueError("Qualified executable identity does not match this release")
    dest=root/"scout-release-package"
    dest.mkdir(exist_ok=False)
    files={"MongrelScout.exe":root/"dist/MongrelScout.exe",
           "MongrelScoutSetup.exe":root/"dist/MongrelScoutSetup.exe",
           "README.md":root/"standalone/scout"/("CANDIDATE-README.md" if REPORTING_CAPABLE else "DEVELOPMENT-README.md"),
           "LAPTOP-TEST.md":root/"docs"/("standalone-scout-candidate-handoff.md" if REPORTING_CAPABLE else "standalone-scout-laptop-qualification.md"),
           "THIRD_PARTY_NOTICES.md":root/"downloads/mongrel-scout/THIRD_PARTY_NOTICES.md",
           "Apache-2.0.txt":root/"downloads/mongrel-scout/licenses/Apache-2.0.txt",
           "qualification.json":report}
    notices=root/"dist-deck-notices/COMMAND-DECK-NOTICES.txt"
    if command_deck_available():
        if not notices.is_file(): raise ValueError("Command Deck notices required for qualified package")
        files["COMMAND-DECK-NOTICES.txt"]=notices
    for name,path in files.items():
        shutil.copyfile(path,dest/name)
    manifest={"schema":1,"channel":CHANNEL,"version":APP_VERSION,
              "buildSequence":sequence,
              "commit":commit,"reportingEnabled":REPORTING_CAPABLE,"filename":"MongrelScout.exe",
              "sha256":sha(dest/"MongrelScout.exe")}
    (dest/"Scout-build.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    (dest/"SHA256.txt").write_text("".join(f"{sha(dest/name)}  {name}\n" for name in
        ("MongrelScout.exe","MongrelScoutSetup.exe","Scout-build.json")),encoding="ascii")
    # The workflow qualifies Setup from this exact folder before publication.
    archive=root/("MongrelScout-Candidate-Windows.zip" if REPORTING_CAPABLE else "MongrelScout-Development-Windows.zip")
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in sorted(dest.iterdir()):
            z.write(path,path.name)
    (root/(archive.name+".sha256")).write_text(
        f"{sha(archive)}  {archive.name}\n",encoding="ascii")
    # Run the actual consumer against the exact produced archive, not a
    # synthetic subset of the producer's file list. Applies to both stamped
    # channels before the workflow can publish or upload a qualified package.
    from development_updater import unpack
    offer={"commit":commit,"sequence":sequence,"size":archive.stat().st_size,
           "sha256":sha(archive)}
    with TemporaryDirectory(prefix="scout-updater-roundtrip-") as tmp:
        extracted=Path(tmp)
        setup=unpack(archive,extracted,offer)
        if setup.name!="MongrelScoutSetup.exe" or sha(setup)!=sha(dest/setup.name):
            raise ValueError("Updater round-trip setup mismatch")
        if sha(extracted/"MongrelScout.exe")!=manifest["sha256"]:
            raise ValueError("Updater round-trip executable mismatch")
        if command_deck_available() and sha(extracted/"COMMAND-DECK-NOTICES.txt")!=sha(notices):
            raise ValueError("Updater round-trip notice mismatch")
    print("Exact produced archive passed same-channel updater validation")
    print(json.dumps(manifest,indent=2))

if __name__=="__main__":
    main()
