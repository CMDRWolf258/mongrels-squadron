"""Offline HUD updater failure fixtures, plus real Windows rollback of inert files."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import types
from unittest.mock import patch
import warnings
import zipfile

sys.modules.setdefault("tkinter", types.ModuleType("tkinter"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downloads" / "mongrel-hud"))
import mongrel_hud as hud


def test():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        target = root / "HUD.exe"
        original = b"inert original executable fixture"
        target.write_bytes(original)
        work = root / "state" / "update"
        work.mkdir(parents=True)
        settings = work.parent / "settings.json"
        settings.write_text('{"retained":true}', encoding="utf-8")
        app = types.SimpleNamespace(store=types.SimpleNamespace(path=settings),
                                    exit_for_update=threading.Event(), status={})
        app._set_update_status = lambda **kwargs: app.status.update(kwargs)
        fixture = root / "fixture.zip"
        url = hud.UPDATE_DOWNLOAD_PREFIX + "mongrel-hud-latest/" + hud.UPDATE_ASSET_NAME
        dummy = b"inert replacement fixture".ljust(1_000_000, b"\0")

        def package(entries):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                with zipfile.ZipFile(fixture, "w", zipfile.ZIP_DEFLATED) as archive:
                    for name, value in entries:
                        archive.writestr(name, value)

        def attempt(error=None, *, digest=None, size=None, fail_download=False, fail_launch=False):
            app.status.clear()
            app.exit_for_update.clear()
            (work / hud.UPDATE_ASSET_NAME).write_bytes(b"stale")
            (work / "MongrelHUD.new.exe").write_bytes(b"stale")
            release = {"url": url, "digest": digest or "sha256:" + hashlib.sha256(fixture.read_bytes()).hexdigest(),
                       "size": fixture.stat().st_size if size is None else size}
            def download(_url, dest):
                assert not dest.exists()
                assert not (work / "MongrelHUD.new.exe").exists()
                if fail_download:
                    raise RuntimeError("update_download_failed")
                dest.write_bytes(fixture.read_bytes())
            with patch.object(hud.sys, "executable", str(target)), \
                 patch.object(hud, "_powershell_download", side_effect=download), \
                 patch.object(hud.subprocess, "Popen", side_effect=OSError("launch failed") if fail_launch else None) as launch:
                hud.MongrelHudApp._install_update_worker(app, release)
                if error:
                    assert app.status == {"installing": False, "error": error}, app.status
                    assert not app.exit_for_update.is_set()
                    assert launch.call_count == int(fail_launch)
                else:
                    assert app.exit_for_update.is_set() and app.status["installing"]
                    assert launch.call_count == 1
                    assert launch.call_args.args[0][-2] == hashlib.sha256(dummy).hexdigest()
            assert target.read_bytes() == original
            assert settings.read_text(encoding="utf-8") == '{"retained":true}'

        package([("MongrelHUD.exe", dummy)])
        attempt("update_download_failed", fail_download=True)
        attempt("update_digest_mismatch", digest="sha256:" + "0" * 64)
        attempt("update_size_mismatch", size=fixture.stat().st_size + 1)
        package([("README.md", b"no executable")])
        attempt("update_exe_missing")
        package([("MongrelHUD.exe", dummy), ("nested/MongrelHUD.exe", dummy)])
        attempt("update_exe_ambiguous")
        package([("nested/MongrelHUD.exe", dummy)])
        attempt("update_exe_ambiguous")
        package([("MongrelHUD.exe", b"too small")])
        attempt("update_exe_invalid")
        package([("MongrelHUD.exe", dummy), ("README.md", b"test")])
        attempt("launch failed", fail_launch=True)
        attempt()
        script = work / "apply-update.ps1"
        script_source = script.read_text(encoding="utf-8")
        assert script_source.index("$backupVerified=$true") < script_source.index("$targetTouched=$true")
        assert "parent_exit_timeout" in script_source and "rollback_backup_hash_mismatch" in script_source
        assert "rollback_target_hash_mismatch" in script_source and "fallback launch suppressed" in script_source

        if os.name == "nt":
            # Non-executable data deliberately fails Start-Process. No game,
            # network, real installed executable or user settings are involved.
            stale_backup = target.with_suffix(".exe.old")
            stale_backup.write_bytes(b"unrelated previous backup")
            staged = work / "MongrelHUD.new.exe"
            log = work / "apply-update.log"
            def apply(expected_hash):
                # Use a real, already exited child rather than an invented PID.
                child = subprocess.Popen([sys.executable, "-c", "pass"])
                assert child.wait(timeout=15) == 0
                result = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                     "-File", str(script), str(child.pid), str(target), str(staged), expected_hash, str(log)],
                    timeout=120, check=False, capture_output=True, text=True)
                trace = log.read_text(encoding="utf-8-sig") if log.exists() else "(no updater log)"
                print(trace, result.stdout, result.stderr, flush=True)
                return result, trace
            result, trace = apply("a" * 64)
            assert result.returncode != 0
            assert "staged_hash_mismatch" in trace, trace
            assert target.read_bytes() == original
            assert not list(root.glob("HUD.exe.old.*"))
            result, trace = apply(hashlib.sha256(dummy).hexdigest())
            assert result.returncode != 0
            assert "rollback restored previous executable" in trace, trace
            assert target.read_bytes() == original
            assert stale_backup.read_bytes() == b"unrelated previous backup"
            backups = list(root.glob("HUD.exe.old.*"))
            assert len(backups) == 1 and backups[0].read_bytes() == original
            assert settings.read_text(encoding="utf-8") == '{"retained":true}'
    print("HUD update download, archive, handoff and recovery fixtures passed")


if __name__ == "__main__":
    test()
