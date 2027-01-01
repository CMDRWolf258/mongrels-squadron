"""Internal CI only: create, install and qualify an actual frozen sidecar.

The inert alternate version is never executed; it exercises pointer rollback
to the real package. No installed user files or network endpoints are touched.
"""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
from sidecar_install import (CHANNEL,EXE,MANIFEST,MAX_ARCHIVE,MAX_MANIFEST,
    REV,activate,active_executable,pointer,rollback,sha,stage,validate_manifest,verify,filesystem_path)

from advanced_install import pack_qualification, launch_arguments, check_installed
from studio_layout import defaults,save

def archive_bundle(bundle,archive,commit):
    files={}
    for path in sorted(bundle.rglob("*")):
        if path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&0x400:
            raise ValueError("Unexpected link in build")
        if path.is_file():
            files[path.relative_to(bundle).as_posix()]={"size":path.stat().st_size,"sha256":sha(path)}
    manifest=validate_manifest({"schema":1,"channel":CHANNEL,"commit":commit,"files":files})
    raw=json.dumps(manifest,sort_keys=True,separators=(",",":")).encode("utf-8")
    if len(raw)>MAX_MANIFEST: raise ValueError("Manifest exceeds limit")
    with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for name in files:
            z.write(bundle/name,name)
        z.writestr(MANIFEST,raw)
    if archive.stat().st_size>MAX_ARCHIVE: raise ValueError("Archive exceeds limit")
    return manifest

def frozen_inventory(exe,evidence):
    """Record the actual embedded package contents without executing them."""
    out=subprocess.run(["pyi-archive_viewer","-l","-r",str(exe)],
        check=False,capture_output=True,timeout=60)
    if out.returncode:
        raise RuntimeError("Frozen inventory failed: "+out.stderr.decode("utf-8",errors="replace")[:2000])
    if not out.stdout or len(out.stdout)>16*1024*1024:
        raise ValueError("Missing or oversized frozen inventory")
    (evidence/(exe.stem+"-contents.txt")).write_bytes(out.stdout)
    # Examine the actual frozen payload. PyInstaller's archive viewer lists
    # names and sizes only; native/OCR fingerprints allow byte-level matching
    # against the installed dependency inventory without executing anything.
    from PyInstaller.archive.readers import CArchiveReader
    reader=CArchiveReader(str(exe))
    rows=[]
    for name in sorted(reader.toc):
        normalized=name.replace("\\","/")
        if Path(normalized).suffix.lower() not in {".dll",".pyd",".exe",".onnx",".ttf",".otf"}:
            continue
        blob=reader.extract(name)
        if not isinstance(blob,bytes):
            raise ValueError("Frozen asset could not be inspected: "+normalized)
        rows.append({"path":normalized,"bytes":len(blob),"sha256":hashlib.sha256(blob).hexdigest()})
    # The official HUD is an onedir build with loose Python modules and
    # native libraries; include that actual runtime, not an executable-only
    # archive view. Setup remains a one-file bootstrap.
    runtime=exe.parent/"_internal"
    if runtime.is_dir():
        for path in sorted(runtime.rglob("*")):
            if path.is_file() and path.suffix.lower() in {".dll",".pyd",".exe",".onnx",".ttf",".otf"}:
                rows.append({"path":path.relative_to(exe.parent).as_posix(),"bytes":path.stat().st_size,"sha256":sha(path)})
    if not rows:raise ValueError("No frozen native assets found")
    if exe.stem=="MongrelHUDCandidate":
        from collect_overlay_package_notices import verify_models
        verify_models([r for r in rows if "rapidocr_onnxruntime/models/" in r["path"]])
    native=evidence/(exe.stem+"-native-assets.json")
    native.write_text(json.dumps(rows,indent=2),encoding="utf-8")
    return {"path":exe.name,"bytes":exe.stat().st_size,"sha256":sha(exe),
            "nativeInventorySHA256":sha(native),
            "inventorySHA256":sha(evidence/(exe.stem+"-contents.txt"))}

def main():
    subprocess.run([sys.executable,str(ROOT/"scripts/test-advanced-hud-install.py")],check=True,timeout=60)
    bundle=Path(sys.argv[1]).resolve()
    commit=os.environ.get("GITHUB_SHA","")
    if not REV.fullmatch(commit): raise ValueError("Exact CI source revision required")
    with tempfile.TemporaryDirectory(prefix="mongrel-sidecar-ci-") as temp:
        work=Path(temp)
        root=work/"installed"
        archive=work/"candidate.zip"
        manifest=archive_bundle(bundle,archive,commit)
        digest=sha(archive)
        print(json.dumps({"commit":commit,"archiveBytes":archive.stat().st_size,
            "sha256":digest,"fileCount":len(manifest["files"])}),flush=True)
        path=stage(archive,root,digest,commit)
        assert active_executable(root) is None
        activate(root,commit)
        assert active_executable(root)==path/EXE
        # Simulate a different staged version with inert bytes only.
        alternate="0"*40 if commit!="0"*40 else "1"*40
        fixture=work/"inert.zip"
        content=b"Inert rollback fixture. Never execute."
        with zipfile.ZipFile(fixture,"x") as z:
            z.writestr(EXE,content)
            z.writestr(MANIFEST,json.dumps({"schema":1,"channel":CHANNEL,
                "commit":alternate,"files":{EXE:{"size":len(content),
                "sha256":hashlib.sha256(content).hexdigest()}}}))
        stage(fixture,root,sha(fixture),alternate)
        activate(root,alternate)
        assert pointer(root)["previous"]==commit
        rollback(root)
        exe=active_executable(root)
        assert exe==path/EXE
        # Run the exact installed executable, not a second copied bundle.
        subprocess.run([sys.executable,str(ROOT/"scripts/test-overlay-unified-preview.py"),
            "--installed-package",str(exe)],check=True,timeout=180,cwd=work)
        subprocess.run([sys.executable,str(ROOT/"scripts/qualify_installed_hud_bridge.py"),
            str(root)],check=True,timeout=120,cwd=work)
        if len(sys.argv)==3:
            import shutil
            original=Path(sys.argv[2]).resolve()
            candidate=work/"hud-build"/original.name
            # Copy the complete build rather than just the bootstrap exe.
            assert (original.parent/"_internal").is_dir()
            shutil.copytree(original.parent,candidate.parent)
            # Verify external runtime contents that need to be replaceable.
            runtime=candidate.parent/"_internal"
            assert list(runtime.rglob("zeroconf/*.pyc")) or list(runtime.rglob("zeroconf/*.pyd"))
            assert list(runtime.rglob("geos-*.dll"))
            assert list(runtime.rglob("opencv_videoio_ffmpeg*.dll"))
            report=work/"hud-controls.json"
            env=os.environ.copy()
            env.pop("PYTHONPATH",None);env.pop("PYTHONHOME",None)
            env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
            result=subprocess.run([str(candidate),"--qualify",str(report),"--sidecar-root",str(root)],
                cwd=work,env=env,timeout=180,check=False)
            proof=json.loads(report.read_text(encoding="utf-8"))
            print(json.dumps(proof),flush=True)
            assert result.returncode==0 and proof.get("ok") is True and proof.get("packaged") is True
            for key in ("legacyDefault","enabled","retry","disabled","studioLaunch","duplicateStudioPrevented","legacyVisibilityTest","controllerConnectionQR","desktopPrimaryLayout"):
                assert proof.get(key) is True
            assert proof.get("userManagedRuntime") is False
            # Freeze the real Windows setup and install the exact prebuilt
            # HUD/renderer files into an isolated temporary application root.
            # These qualification bytes must never be published.
            starter=work/"advanced-starter.json"
            save(starter,defaults())
            advanced=work/"advanced-qualification.zip"
            subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--onefile","--windowed",
                "--name","MongrelHUDAdvancedSetup","--distpath",str(work/"setup-dist"),
                "--workpath",str(work/"setup-build"),"--specpath",str(work),
                "--paths",str(ROOT/"experiments/overlay-renderer"),
                "--collect-all","truststore","--exclude-module","PySide6",
                str(ROOT/"experiments/overlay-renderer/advanced_setup.py")],
                check=True,timeout=300,cwd=work)
            setup=work/"setup-dist"/"MongrelHUDAdvancedSetup.exe"
            # Statically check fresh frozen code before executing the setup.
            routine=os.environ.get("MONGREL_HUD_PUBLIC_RELEASE")=="true"
            from advanced_hud_routine_release import setup_provenance, validate_provenance, sequence
            provenance=setup_provenance(setup,commit)
            validate_provenance(provenance,commit,sha(setup))
            offer=pack_qualification(advanced,hud=candidate,renderer=archive,
                layout=starter,proof=report,notices=ROOT/"hud-package-notices",
                commit=commit,sequence=sequence() if routine else int(os.environ.get("GITHUB_RUN_NUMBER","1")),updater=setup)
            offer_file=work/"advanced-offer.json"
            offer_file.write_text(json.dumps(offer),encoding="utf-8")
            advanced_root=work/"advanced-installed"
            advanced_root.mkdir()
            # Model the actual owner's failed first install: a copied but
            # obsolete launcher with no active build. It must be replaced.
            (advanced_root/"MongrelHUDAdvanced.exe").write_bytes(b"Inert previous first-install launcher fixture")
            subprocess.run([str(setup),"--qualify-package",str(advanced),"--offer",
                str(offer_file),"--root",str(advanced_root)],check=True,timeout=300,cwd=work,env=env)
            terms_proof=json.loads((advanced_root/"runtime-acceptance-qualification"/"proof.json").read_text(encoding="utf-8"))
            assert terms_proof=={"explicitAcceptance":True,"unchangedTermsReused":True,"syntheticOnly":True}
            shortcuts=advanced_root/"shortcut-qualification"
            assert (advanced_root/"MongrelHUDAdvanced.exe").is_file()
            assert sha(advanced_root/"MongrelHUDAdvanced.exe")==sha(setup)
            installed_sidecar=advanced_root/"versions"/commit/"sidecar"
            side_root=active_executable(installed_sidecar).parent
            side_manifest=verify(side_root,commit)
            longest=max((side_root/n for n in side_manifest["files"]),key=lambda p:len(str(p)))
            max_path_length=len(str(longest))
            if sys.platform=="win32":
                assert max_path_length>260
                assert str(filesystem_path(longest)).startswith("\\\\?\\")
            assert sha(longest)==side_manifest["files"][longest.relative_to(side_root).as_posix()]["sha256"]
            long_path_proof={"maxInstalledPath":max_path_length,"extendedFilesystemPaths":sys.platform=="win32",
                             "inactiveLauncherReplaced":True}
            print(json.dumps({"longPathQualification":long_path_proof}),flush=True)
            updater_proof=json.loads((advanced_root/"updater-qualification.json").read_text(encoding="utf-8"))
            assert updater_proof=={"ok":True,"versionedUpdater":True,"sha256":sha(setup)}
            assert (shortcuts/"desktop"/"Mongrel HUD Advanced.lnk").is_file()
            assert (shortcuts/"programs"/"Mongrel HUD Advanced"/"Mongrel HUD Advanced.lnk").is_file()
            assert (shortcuts/"programs"/"Mongrel HUD Advanced"/"Check for updates.lnk").is_file()
            args=launch_arguments(advanced_root,qualification=True)
            assert sha(Path(args[0]))==sha(candidate)
            installed_runtime=Path(args[0]).parent/"_internal"
            assert installed_runtime.is_dir()
            for runtime_file in runtime.rglob("*"):
                if runtime_file.is_file():
                    assert sha(runtime_file)==sha(installed_runtime/runtime_file.relative_to(runtime))
            installed_report=work/"advanced-installed-controls.json"
            subprocess.run([args[0],"--qualify",str(installed_report),"--sidecar-root",args[3]],
                cwd=work,env=env,timeout=180,check=True)
            installed_proof=json.loads(installed_report.read_text(encoding="utf-8"))
            assert installed_proof.get("ok") is True and installed_proof.get("legacyVisibilityTest") is True
            assert installed_proof.get("desktopManagementTest") is True and installed_proof.get("desktopPrimaryLayout") is True
            # Runtime must remain intact after the actual application's launch.
            check_installed(Path(args[0]).parent,commit,qualification=True)
            evidence=ROOT/"advanced-frozen-inventory"
            evidence.mkdir(exist_ok=True)
            (evidence/"routine-setup-provenance.json").write_text(json.dumps(provenance,indent=2),encoding="utf-8")
            (evidence/"build.json").write_text(json.dumps({
                "commit":commit,"redistributionApproved":False,
                "artifacts":[frozen_inventory(candidate,evidence),frozen_inventory(setup,evidence)],
                "qualificationOffer":offer,
                "shortcutQualification":True,
                "longPathQualification":long_path_proof,
                "runtimeAcceptanceQualification":terms_proof,
                "separateHudRuntimeQualification":True,
                "versionedUpdaterQualification":True,
                "qualificationProof":installed_proof},indent=2),encoding="utf-8")
            from advanced_hud_public_release import scope,digest,prepare,windows_trust_evidence,record_review_evidence
            trust=windows_trust_evidence(candidate,setup,bundle/EXE)
            (evidence/"windows-publisher-evidence.json").write_text(json.dumps(trust,indent=2),encoding="utf-8")
            (evidence/"distribution-record-evidence.json").write_text(json.dumps(
                record_review_evidence(runtime),indent=2),encoding="utf-8")
            scoped=scope(bundle,ROOT/"hud-package-notices",evidence,candidate)
            (evidence/"release-scope.json").write_text(json.dumps({"scopeSHA256":digest(scoped),
                "scope":scoped,"distributionApproved":False},indent=2),encoding="utf-8")
            print("Frozen Windows setup installed and qualified the actual prebuilt HUD and renderer",flush=True)
            # Real separate copies of both runtimes. A harmless trailing marker
            # changes the PE bytes without changing the DLL's ABI. This tests
            # replacement and actual load paths, not arbitrary rebuilt binaries.
            custom=work/"user-managed"
            shutil.copytree(path,custom)
            custom_hud=work/"user-managed-hud"/candidate.name
            shutil.copytree(candidate.parent,custom_hud.parent)
            qt=list(custom.rglob("Qt6Core.dll"))
            geos=list((custom_hud.parent/"_internal").rglob("geos-*.dll"))
            assert len(qt)==len(geos)==1
            marker=b"\nMongrel synthetic ABI-compatible replacement test only\n"
            old_qt,old_geos=sha(qt[0]),sha(geos[0])
            for library in (qt[0],geos[0]):
                with library.open("ab") as f:f.write(marker)
            assert sha(qt[0])!=old_qt and sha(geos[0])!=old_geos
            try: verify(custom,commit)
            except ValueError: pass
            else: raise AssertionError("modified package passed official verification")
            custom_report=work/"hud-user-runtime.json"
            result=subprocess.run([str(custom_hud),"--qualify",str(custom_report),"--sidecar-root",str(root),
                "--user-runtime",str(custom)],cwd=work,env=env,timeout=180,check=False)
            proof=json.loads(custom_report.read_text(encoding="utf-8"))
            print(json.dumps(proof),flush=True)
            assert result.returncode==0 and proof.get("ok") is True and proof.get("userManagedRuntime") is True
            assert proof.get("studioLaunch") is True and proof.get("disabled") is True and proof.get("legacyVisibilityTest") is True
            assert proof.get("desktopPrimaryLayout") is True
            assert proof.get("qtCoreLoadedSHA256")==sha(qt[0])
            assert proof.get("geosLoadedSHA256")==sha(geos[0])
            assert installed_proof.get("qtCoreLoadedSHA256")==old_qt
            assert installed_proof.get("geosLoadedSHA256")==old_geos
            # The official installed tree remains eligible for verified updates.
            assert pointer(root)["active"]==commit
            check_installed(Path(args[0]).parent,commit,qualification=True)
            (evidence/"user-managed-library-proof.json").write_text(json.dumps({
                "officialUnchanged":True,"separateCopy":True,
                "qtCore":{"originalSHA256":old_qt,"loadedModifiedSHA256":proof["qtCoreLoadedSHA256"]},
                "geos":{"originalSHA256":old_geos,"loadedModifiedSHA256":proof["geosLoadedSHA256"]},
                "syntheticOnly":True,"arbitraryRebuiltBinaryCompatibilityVerified":False
            },indent=2),encoding="utf-8")
        assert verify(path,commit)==manifest
        if os.environ.get("MONGREL_HUD_PUBLIC_RELEASE")=="true":
            if len(sys.argv)!=3:raise RuntimeError("Public release requires full Windows qualification")
            prepare(ROOT/"advanced-release-staging",bundle=bundle,hud=candidate,
                renderer=archive,layout=starter,proof=report,notices=ROOT/"hud-package-notices",
                evidence=evidence,updater=setup)
        print("Actual candidate archive, staging, activation, rollback to real executable and ten-window installed qualification passed",flush=True)

if __name__=="__main__": main()



