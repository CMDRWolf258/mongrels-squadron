"""Build the internal HUD on its owner's Windows PC from a pinned source ZIP.

No binary publication and no modification of the stable application or Scout.
Invoked in an isolated Python 3.12 x64 environment by the PowerShell bootstrap.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "experiments" / "overlay-renderer"
sys.path.insert(0, str(LAB))
from sidecar_install import activate, active_executable, sha, stage, verify
from studio_layout import defaults, replace_panel, save
from qualify_overlay_sidecar import archive_bundle


def starter_layout():
    """A small, editable preview, not a replacement for the legacy layout."""
    layout = defaults()
    layout["enabled"] = True
    for profile in layout["profiles"]:
        layout = replace_panel(layout, profile, "logistics", {
            "visible": True, "x": .62, "y": .08, "width": .35,
            "height": .82, "scale": .85,
        })
    for profile, instrument in (
        ("combat", "own"), ("navigation", "navigation"),
        ("surface", "miningCompass"), ("exploration", "dss"),
    ):
        layout = replace_panel(layout, profile, instrument, {
            "visible": True, "x": .37, "y": .08, "width": .24,
            "height": .70, "scale": .85,
        })
    return layout


def run(*args):
    print(">", *map(str, args), flush=True)
    subprocess.run([sys.executable, *map(str, args)], check=True, cwd=ROOT)


def build(revision, install):
    if sys.platform != "win32" or sys.version_info[:2] != (3, 12) or sys.maxsize < 2**32:
        raise RuntimeError("Windows x64 Python 3.12 required")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("A full source commit is required")
    install.mkdir(parents=True, exist_ok=False)
    os.environ["GITHUB_SHA"] = revision
    os.environ.pop("PYTHONPATH", None)
    os.environ.pop("PYTHONHOME", None)
    print("[1/5] Installing the repository's candidate build dependencies", flush=True)
    run("-m", "pip", "--isolated", "install", "-r", LAB/"requirements-qt.txt",
        "pyinstaller==6.22.3", "pyinstaller-hooks-contrib==2026.11", "psutil==6.1.1")
    run("-m", "pip", "check")
    run("scripts/collect_overlay_package_notices.py")
    print("[2/5] Building the advanced renderer and Overlay Studio", flush=True)
    options = ["--noconfirm", "--clean", "--onedir", "--console", "--name", "MongrelOverlayCandidate"]
    for path in sorted(LAB.glob("*.html")):
        options.extend(("--add-data", f"{path};experiments/overlay-renderer"))
    options.extend(("--add-data", "shared/icons/mongrel.svg;shared/icons"))
    run("-m", "PyInstaller", *options, LAB/"package_entry.py")
    bundle = ROOT/"dist"/"MongrelOverlayCandidate"
    shutil.copytree(ROOT/"overlay-package-notices", bundle/"notices")
    print("[3/5] Building the separate HUD candidate", flush=True)
    run("-m", "pip", "--isolated", "install", "-r", "downloads/mongrel-hud/build-requirements-windows.txt")
    run("-m", "pip", "check")
    run("scripts/collect_overlay_package_notices.py", "--profile", "hud", "--output", "hud-package-notices")
    run("-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", "MongrelHUDCandidate", "--paths", "downloads/mongrel-hud", "--paths", "standalone/scout",
        "--exclude-module", "PySide6", "--collect-all", "rapidocr_onnxruntime",
        "--collect-all", "onnxruntime", "--collect-all", "zeroconf",
        "--collect-all", "certifi", "--collect-all", "truststore",
        "--add-data", "downloads/mongrel-hud/controller.html;.", LAB/"hud_candidate.py")
    exe = install/"MongrelHUDCandidate.exe"
    shutil.copyfile(ROOT/"dist"/exe.name, exe)
    shutil.copytree(ROOT/"hud-package-notices", install/"hud-notices")
    print("[4/5] Locally staging and verifying the entire renderer", flush=True)
    archive = ROOT/"local-overlay-candidate.zip"
    manifest = archive_bundle(bundle, archive, revision)
    digest = sha(archive)
    sidecar = install/"sidecar"
    installed = stage(archive, sidecar, digest, revision)
    activate(sidecar, revision)
    assert active_executable(sidecar) == installed/"MongrelOverlayCandidate.exe"
    if verify(installed, revision) != manifest:
        raise RuntimeError("Staged renderer differs from locally built inventory")
    save(install/"studio-layout.json", starter_layout())
    print("[5/5] Running the installed candidate's local synthetic control test", flush=True)
    print("Brief test windows are expected. This does not connect to Scout or launch the game.", flush=True)
    report = install/"qualification.json"
    launch_env = os.environ.copy()
    launch_env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    result = subprocess.run([str(exe), "--qualify", str(report), "--sidecar-root", str(sidecar)],
                            cwd=install, env=launch_env, timeout=240, check=False)
    evidence = json.loads(report.read_text(encoding="utf-8"))
    if result.returncode or not all(evidence.get(key) is True for key in (
        "ok", "packaged", "legacyDefault", "enabled", "retry", "disabled",
        "studioLaunch", "duplicateStudioPrevented", "legacyVisibilityTest",
    )) or evidence.get("userManagedRuntime") is not False:
        raise RuntimeError("Candidate qualification failed: "+str(evidence.get("error", "unexpected result")))
    if verify(installed, revision) != manifest:
        raise RuntimeError("Installed renderer changed during qualification")
    (install/"local-build.json").write_text(json.dumps({
        "commit": revision, "hudSHA256": sha(exe), "rendererArchiveSHA256": digest,
        "locallyBuilt": True, "distributionApproved": False,
        "qualification": evidence,
    }, indent=2), encoding="utf-8")
    print("LOCAL CANDIDATE READY", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--install", type=Path, required=True)
    args = parser.parse_args()
    build(args.revision, args.install.resolve())


if __name__ == "__main__":
    main()
