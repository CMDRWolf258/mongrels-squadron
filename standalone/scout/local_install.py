"""Current-user standalone development executable installation and rollback.

Local trusted build only; not a network updater or signature verifier.
No EDMC files, settings, startup registration or production tokens are changed.
"""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from tempfile import TemporaryDirectory

from lifecycle import InstanceLock,settings_root
from app_support import APP_VERSION
from release_policy import REPORTING_CAPABLE

MAX_EXE=256*1024*1024
MAX_REPORT=32768
SHA=re.compile(r"[0-9a-f]{64}\Z")


def install_root():
    return settings_root().parent/"MongrelScoutStandaloneDevApp"


def hash_file(path):
    if not path.is_file() or not 0<path.stat().st_size<=MAX_EXE:
        raise ValueError("Invalid executable size")
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def qualify(exe,expected_version=None):
    # Self-test uses synthetic journals only and runs before replacement.
    with TemporaryDirectory(prefix="scout-install-check-") as tmp:
        work=Path(tmp)
        report=work/"qualification.json"
        env=os.environ.copy()
        env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
        result=subprocess.run([str(exe.resolve()),"--self-test",str(report)],cwd=work,
                              env=env,timeout=120,check=False)
        if result.returncode!=0 or not report.is_file() or report.stat().st_size>MAX_REPORT:
            raise ValueError("Executable qualification failed")
        data=json.loads(report.read_text(encoding="utf-8"))
        checks=data.get("checks")
        if (data.get("ok") is not True or data.get("packaged") is not True
                or not isinstance(data.get("version"),str) or not isinstance(checks,dict)
                or not {"journal","inventory","intelligence","surveyor","readOnly","preferences",
                         "instanceLock","trayBackend","tk"}.issubset(checks)
                or any(v is not True for v in checks.values())
                or expected_version is not None and (data["version"]!=expected_version
                    or data.get("reportingCapable",False) is not REPORTING_CAPABLE)):
            raise ValueError("Executable qualification report invalid")
        return data["version"]


def checked_copy(source,destination,expected):
    if not isinstance(expected,str) or not SHA.fullmatch(expected) or hash_file(source)!=expected:
        raise ValueError("Executable SHA-256 mismatch")
    shutil.copyfile(source,destination)
    if hash_file(destination)!=expected:
        raise ValueError("Staged executable SHA-256 mismatch")
    with destination.open("rb+") as stream:
        stream.flush()
        os.fsync(stream.fileno())


def reconcile_rollback(active,previous,pending):
    """Recover an interrupted two-file update without discarding the older rollback.

    The pending copy was durably staged before the atomic active replacement.
    Identical active/pending bytes mean activation never changed the build;
    otherwise the pending bytes are the immediately preceding executable.
    No executable is launched here. Explicit rollback still qualifies its copy.
    """
    if not pending.exists() and not pending.is_symlink():
        return
    if pending.is_symlink() or not active.is_file() or active.is_symlink():
        raise ValueError("Interrupted Scout update requires recovery; copies preserved")
    if hash_file(active)==hash_file(pending) and previous.is_file():
        # Keep the older useful rollback (including same-build reinstall).
        pending.unlink()
    else:
        # With no previous file, an identical local backup is still useful
        # and preserves the established repeat-install qualification contract.
        os.replace(pending,previous)


def install(source,expected,*,root=None,prefs=None,validator=qualify,rollback=False):
    root=Path(root or install_root()).resolve()
    prefs=Path(prefs or settings_root()).resolve()
    if root==prefs or root in prefs.parents or prefs in root.parents:
        raise ValueError("Separate app and settings directories required")
    root.mkdir(parents=True,exist_ok=True)
    lock=InstanceLock(prefs)
    if not lock.acquire():
        raise RuntimeError("Exit standalone Scout completely before installing")
    try:
        active=root/"MongrelScout.exe"
        previous=root/"MongrelScout.previous.exe"
        pending=root/"MongrelScout.rollback-pending.exe"
        # The instance lock also serializes recovery. An interrupted install
        # never requires deleting preferences or selecting arbitrary files.
        reconcile_rollback(active,previous,pending)
        if rollback:
            source=previous
            # Local rollback copy only; its digest is displayed, not a publisher signature.
            expected=hash_file(previous)
        else:
            source=Path(source).resolve()
        if source==active:
            raise ValueError("Use a separate trusted build")
        if not isinstance(expected,str) or not SHA.fullmatch(expected):
            raise ValueError("Expected SHA-256 required")
        with TemporaryDirectory(prefix="stage-",dir=root) as tmp:
            staged=Path(tmp)/"MongrelScout.exe"
            backup=Path(tmp)/"MongrelScout.previous.exe"
            checked_copy(source,staged,expected)
            version=validator(staged,None if rollback else APP_VERSION)
            if hash_file(staged)!=expected:
                raise ValueError("Qualified executable changed")
            if active.exists():
                prior=hash_file(active)
                if prior!=expected or not previous.is_file():
                    checked_copy(active,backup,prior)
                    # Preserve the existing rollback file until activation
                    # succeeds. This copy survives process termination.
                    os.replace(backup,pending)
            # Atomic same-volume replacement. Failure leaves active AND the
            # existing previous version untouched.
            # Windows may briefly retain the previous PyInstaller image
            # after its application process exits. Retry sharing violations
            # only; any other failure leaves the active executable intact.
            deadline=time.monotonic()+10
            while True:
                try:
                    os.replace(staged,active)
                    break
                except OSError as exc:
                    if getattr(exc,"winerror",None) not in (32,33) or time.monotonic()>=deadline:
                        raise
                    time.sleep(0.2)
            rollback_pending=False
            if pending.exists():
                try:
                    reconcile_rollback(active,previous,pending)
                except OSError:
                    # Activation itself committed. Keep the verified pending
                    # backup and the previous copy; retry promotion under the
                    # installer lock on the next install/explicit rollback.
                    rollback_pending=True
        return {"version":version,"sha256":expected,"executable":str(active),
                "rollbackAvailable":previous.is_file() or pending.is_file(),
                "rollbackPending":rollback_pending}
    finally:
        lock.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--rollback",action="store_true")
    args=parser.parse_args()
    if os.name!="nt":
        parser.error("Windows only")
    if args.rollback and (args.source or args.sha256) or not args.rollback and not (args.source and args.sha256):
        parser.error("Use --source and --sha256, or --rollback")
    try:
        print(json.dumps(install(args.source,args.sha256,rollback=args.rollback),indent=2))
        return 0
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        print("Installation not completed. Exit Scout and verify the trusted build and local disk.")
        return 1

if __name__=="__main__":
    raise SystemExit(main())
