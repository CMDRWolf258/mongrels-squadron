"""Versioned, local acceptance for the proprietary Microsoft runtime only.

Normal setup requires explicit acceptance before installing or updating.
No network submission, credentials, or telemetry are associated with it.
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile

TERMS = """Mongrel HUD Advanced — Windows runtime terms

This Windows application includes Microsoft Distributable Code (Microsoft
Visual C++ runtime and related Windows runtime components). The Python
Windows distribution requires downstream recipients to agree to applicable
Microsoft runtime protections.

By accepting, you agree to the applicable Microsoft runtime license terms:
https://visualstudio.microsoft.com/license-terms/vs2022-cruntime/
Additional redistribution information:
https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution

For Microsoft Distributable Code only: preserve all copyright, trademark and
patent notices; do not represent the program as endorsed by Microsoft;
use and distribute the included runtime only for permitted Microsoft
operating systems, runtime technologies or application platforms; do not
include it in malicious, deceptive or unlawful programs. Do not separately
redistribute or modify proprietary Microsoft code except as its applicable
license or law permits. If redistributing that code where permitted, comply
with the relevant Microsoft conditions and require recipients to agree to
equivalent protections.

This acceptance does NOT add restrictions to Python, Qt, PySide, Chromium,
GEOS, FFmpeg, or any other third-party open-source software. Their own
licenses govern use, modification, reverse engineering to debug modifications,
and redistribution. Source locations and notices accompany the installation.
Normal installation needs no development tools.

Acceptance is stored only on this Windows account. Updates do not ask again
unless the text changes.
"""
TERMS_FILE="WINDOWS-RUNTIME-TERMS.txt"
ACCEPTANCE_FILE="windows-runtime-acceptance.json"
TERMS_SHA256=hashlib.sha256(TERMS.encode("utf-8")).hexdigest()

def write_terms(path):
    Path(path).write_bytes(TERMS.encode("utf-8"))

def _record():
    return {"schema":1,"termsSHA256":TERMS_SHA256}

def accepted(root):
    path=Path(root)/ACCEPTANCE_FILE
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size>1024:
            return False
        return json.loads(path.read_text(encoding="utf-8"))==_record()
    except (OSError,ValueError):return False

def require_accepted(root):
    if not accepted(root):raise RuntimeError("Accept the Windows runtime terms in setup before installing or launching.")

def record_acceptance(root,*,agreed):
    if agreed is not True:raise ValueError("Explicit Windows runtime acceptance required")
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=root,delete=False,mode="w",encoding="utf-8") as stream:
        temp=Path(stream.name)
        json.dump(_record(),stream,sort_keys=True)
    try:os.replace(temp,root/ACCEPTANCE_FILE)
    finally:temp.unlink(missing_ok=True)
