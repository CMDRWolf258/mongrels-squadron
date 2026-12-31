"""Build-only check on the official main-branch hosted Windows runner.

Never executes, signs, uploads, publishes, or retains the resulting executable.
Static source/native comparisons are corroborating provenance, not AV clearance.
"""
import argparse
import hashlib
import importlib.metadata
import json
import marshal
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import struct
import subprocess
import sys
import tempfile
import types

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "experiments/overlay-renderer"
LOCK = ROOT / "scripts/advanced-hud-setup-build-requirements.txt"
BASELINE = ROOT / "docs/advanced-hud-build-330-native-inventory.json"
MODULES = ("advanced_setup", "advanced_delta", "advanced_install",
           "advanced_runtime_terms", "advanced_update", "sidecar_install",
           "studio_layout")
CODE_FIELDS = ("co_argcount", "co_posonlyargcount", "co_kwonlyargcount",
               "co_nlocals", "co_stacksize", "co_flags", "co_code",
               "co_names", "co_varnames", "co_freevars", "co_cellvars",
               "co_name", "co_qualname", "co_firstlineno", "co_linetable",
               "co_exceptiontable")
MAX_MEMBER = 32 * 1024**2
MAX_ARCHIVE = 128 * 1024**2

def digest(data):
    return hashlib.sha256(data).hexdigest()

def match_code(left, right):
    # Only co_filename is intentionally ignored (freezer rewrites paths).
    if type(left) is not type(right):
        return False
    if isinstance(left, types.CodeType):
        return (all(getattr(left, name) == getattr(right, name)
                    for name in CODE_FIELDS)
                and match_code(left.co_consts, right.co_consts))
    if isinstance(left, tuple):
        return len(left) == len(right) and all(match_code(a, b) for a, b in zip(left, right))
    if isinstance(left, frozenset):
        return (len(left) == len(right)
                and all(any(match_code(a, b) for b in right) for a in left))
    if isinstance(left, (float, complex)):
        # Bitwise compare signed zeros and complex constants as well.
        return marshal.dumps(left) == marshal.dumps(right)
    return left == right

def native_name(name):
    name = name.replace("\\", "/")
    path = PurePosixPath(name)
    if (not name or name.startswith("/") or ":" in name or
            any(part in ("", ".", "..") for part in name.split("/"))):
        raise ValueError(f"Unexpected archive member name: {name!r}")
    return name

def locked_versions():
    versions = {}
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([a-z0-9-]+)==([0-9.]+) --hash=sha256:([0-9a-f]{64})", line)
        if not match or match[1] in versions:
            raise ValueError("Every dependency must have a unique version and exact wheel hash")
        versions[match[1]] = match[2]
    if set(versions) != {"pyinstaller", "pyinstaller-hooks-contrib", "psutil",
                         "truststore", "altgraph", "packaging", "pefile",
                         "pywin32-ctypes", "setuptools", "colorama"}:
        raise ValueError("Unexpected setup dependency set")
    return versions

def official_environment(env):
    return (env.get("GITHUB_ACTIONS") == "true"
            and env.get("GITHUB_REPOSITORY") == "CMDRWolf258/mongrels-squadron"
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_EVENT_NAME") in ("push", "workflow_dispatch")
            and env.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and env.get("RUNNER_OS") == "Windows"
            and env.get("RUNNER_ARCH") == "X64")

def audit_setup(setup, *, source_commit):
    # Use the pinned upstream parser to read our own fresh build, never import
    # or execute modules stored inside it. No extraction to executable files.
    import PyInstaller
    from PyInstaller.archive.readers import CArchiveReader
    data = setup.read_bytes()
    if not 0 < len(data) <= MAX_ARCHIVE:
        raise ValueError("Unexpected executable size")
    pe_sections = runpy.run_path(str(ROOT / "scripts/audit-advanced-hud-setup-provenance.py"))["pe_sections"]
    bootloader = Path(PyInstaller.__file__).parent / "bootloader/Windows-64bit-intel/runw.exe"
    official_text = pe_sections(bootloader.read_bytes())[".text"]
    if pe_sections(data)[".text"] != official_text:
        raise ValueError("Native PyInstaller bootloader .text differs from pinned wheel")
    reader = CArchiveReader(str(setup))
    if not 0 < len(reader.toc) <= 2000:
        raise ValueError("Unexpected archive size")
    expanded = sum(entry[2] for entry in reader.toc.values())
    if expanded > MAX_ARCHIVE or any(not 0 <= row[2] <= MAX_MEMBER for row in reader.toc.values()):
        raise ValueError("Unexpected expanded archive size")
    if reader.toc["advanced_setup"][-1] != "s" or reader.toc["PYZ.pyz"][-1] != "z":
        raise ValueError("Missing installer script or PYZ archive")
    pyz = reader.open_embedded_archive("PYZ.pyz")
    matched = []
    for name in MODULES:
        source = SOURCE / (name + ".py")
        expected = compile(source.read_bytes(), str(source), "exec", dont_inherit=True, optimize=0)
        actual = (marshal.loads(reader.extract(name)) if name == "advanced_setup"
                  else pyz.extract(name))
        if not match_code(expected, actual):
            raise ValueError(f"Frozen module does not match reviewed source: {name}")
        matched.append(name)
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    previous = {row["path"]: (row["bytes"], row["sha256"]) for row in baseline}
    if len(previous) != len(baseline) or len(previous) != 68:
        raise ValueError("Unexpected reviewed native baseline")
    actual_native = {}
    for raw_name, entry in reader.toc.items():
        if not raw_name.lower().endswith((".dll", ".pyd", ".exe")):
            continue
        name = native_name(raw_name)
        if name in actual_native:
            raise ValueError("Duplicate native member")
        member = reader.extract(raw_name)
        if len(member) != entry[2]:
            raise ValueError("Native member size mismatch")
        actual_native[name] = (len(member), digest(member))
    native_rows = [
        {"path": name, "bytes": size, "sha256": sha,
         "matchesReviewed330NativeMember": previous.get(name) == (size, sha)}
        for name, (size, sha) in sorted(actual_native.items())
    ]
    changes = sorted(name for name in previous.keys() | actual_native.keys()
                     if previous.get(name) != actual_native.get(name))
    result = {
        "scope": "unsigned-build-only; not malware or runtime qualification",
        "commit": source_commit,
        "runId": os.environ["GITHUB_RUN_ID"],
        "setup": {"bytes": len(data), "sha256": digest(data)},
        "archiveEntries": len(reader.toc),
        "bootloaderTextMatchesPinnedWheel": True,
        "firstPartyCodeMatches": matched,
        "nativeMatchesReviewed330": sum(row["matchesReviewed330NativeMember"] for row in native_rows),
        "nativeMemberCount": len(native_rows),
        "nativeNamesRequiringReview": changes,
        "nativeInventory": native_rows,
        "executed": False,
        "uploaded": False,
        "retainedForRelease": False,
    }
    # Public logs include only metadata/digests, never the executable or its
    # contents. Native changes require explicit independent review; do not
    # silently treat future runner/runtime changes as already qualified.
    print("BUILD_CHECK_RESULT " + json.dumps(result, separators=(",", ":")), flush=True)
    if changes:
        raise ValueError("Native inventory differs from reviewed baseline; provenance review required")
    return result

def require_unsigned_status(status):
    if status.strip() != "NotSigned":
        raise ValueError("Expected explicit NotSigned Authenticode status; no retention authorized")

def confirm_unsigned(setup):
    """Inspect the signature in the same PowerShell 7 family as the runner.

    This reads the file, never launches it or modifies its signature. A command
    failure, missing module, ambiguous result or other status fails closed.
    """
    pwsh = Path(os.environ["ProgramFiles"]) / "PowerShell" / "7" / "pwsh.exe"
    if not pwsh.is_file() or not setup.is_file():
        raise ValueError("Missing PowerShell 7 or setup for signature inspection")
    env = dict(os.environ, MONGREL_UNSIGNED_SETUP_PATH=str(setup.resolve()))
    command = [
        str(pwsh), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
        "$ErrorActionPreference = 'Stop'; "
        "Import-Module Microsoft.PowerShell.Security -ErrorAction Stop; "
        "$signature = Get-AuthenticodeSignature -LiteralPath $env:MONGREL_UNSIGNED_SETUP_PATH -ErrorAction Stop; "
        "if (@($signature).Count -ne 1) { throw 'Expected one Authenticode result' }; "
        "[Console]::WriteLine($signature.Status.ToString())"
    ]
    status = subprocess.check_output(command, env=env, text=True, timeout=30)
    require_unsigned_status(status)
    print("SETUP_AUTHENTICODE_STATUS NotSigned (signature inspection only; not malware clearance)", flush=True)

def freeze_setup(work):
    # Keep the existing supported freezer format/flags. No packing
    # experiments, obfuscation or antivirus exclusions.
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm",
               "--onefile", "--windowed", "--name", "MongrelHUDAdvancedSetup",
               "--distpath", str(work / "setup-dist"),
               "--workpath", str(work / "setup-build"), "--specpath", str(work),
               "--paths", str(SOURCE), "--collect-all", "truststore",
               "--exclude-module", "PySide6", str(SOURCE / "advanced_setup.py")]
    subprocess.run(command, check=True, timeout=300, cwd=work, stdin=subprocess.DEVNULL)
    return work / "setup-dist/MongrelHUDAdvancedSetup.exe"


def build():
    from advanced_hud_release_hold import COMMIT, require_publication_permitted
    if (not official_environment(os.environ) or sys.platform != "win32"
            or sys.version_info[:3] != (3, 12, 10) or struct.calcsize("P") != 8
            or sys.prefix == sys.base_prefix):
        raise RuntimeError("Only the official main hosted Windows x64 isolated venv may build")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if commit != os.environ["GITHUB_SHA"] or commit == COMMIT:
        raise RuntimeError("Incorrect or held source commit")
    try:
        require_publication_permitted()
    except RuntimeError as error:
        if "public release paused for security review" not in str(error):
            raise
    else:
        raise RuntimeError("Incident hold has changed; review workflow before reuse")
    for package, version in locked_versions().items():
        if importlib.metadata.version(package) != version:
            raise RuntimeError(f"Unexpected package version: {package}")
    with tempfile.TemporaryDirectory(prefix="mongrel-setup-build-", dir=os.environ["RUNNER_TEMP"]) as directory:
        work = Path(directory)
        setup = freeze_setup(work)
        audit_setup(setup, source_commit=commit)
        confirm_unsigned(setup)
    print("Build-only temporary directory removed; no installer retained or published.")

def self_test():
    locked_versions()
    require_unsigned_status("NotSigned\n")
    for invalid in ("", "Valid", "UnknownError", "NotTrusted", "NotSupportedFileFormat", "NotSigned\nValid"):
        try:
            require_unsigned_status(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("Unexpected signature status accepted: " + repr(invalid))
    def code(text, path):
        return compile(text, path, "exec", dont_inherit=True, optimize=0)
    assert match_code(code("def f(): return (1, 2)", "a"), code("def f(): return (1, 2)", "b"))
    assert not match_code(code("def f(): return (1, 2)", "a"), code("def f(): return (1, 3)", "a"))
    assert not match_code(code("x = 0.0", "a"), code("x = -0.0", "a"))
    assert not match_code((False,), (0,))
    assert native_name(r"psutil\_psutil_windows.pyd") == "psutil/_psutil_windows.pyd"
    for bad in ("a/../b.dll", "/b.dll", "C:/b.dll", "a//b.dll"):
        try:
            native_name(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Unsafe name accepted: {bad}")
    env = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": "CMDRWolf258/mongrels-squadron",
           "GITHUB_REF": "refs/heads/main", "GITHUB_EVENT_NAME": "push",
           "RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_OS": "Windows", "RUNNER_ARCH": "X64"}
    assert official_environment(env)
    assert not official_environment(dict(env, GITHUB_EVENT_NAME="pull_request"))
    assert not official_environment(dict(env, RUNNER_ENVIRONMENT="self-hosted"))
    assert not official_environment(dict(env, GITHUB_REPOSITORY="elsewhere/mongrels-squadron"))
    assert not official_environment(dict(env, GITHUB_REF="refs/heads/other"))
    print("Build-check source fixtures passed. No installer built or executed.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    self_test() if args.self_test else build()
