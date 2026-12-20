"""Local presentation-only receipt for the individually launched Studio.

The random existing save-close request identifies a launch. The derived
receipt grants no control, trust, navigation, settings or reporting authority.
Older Studio binaries can open without producing a receipt.
"""
from pathlib import Path
import re

MARKER=b"studio-window-ready-v1"
def ready_path(request):
    if request is None: return None
    path=Path(request)
    match=re.fullmatch(r"\.studio-close-([0-9a-f]{32})",path.name)
    return path.with_name(".studio-ready-"+match[1]) if match else None

def announce_ready(request):
    path=ready_path(request)
    if path is None:return False
    created=False
    try:
        with path.open("xb") as stream:
            created=True
            stream.write(MARKER)
        return True
    except OSError:
        if created:
            try:path.unlink(missing_ok=True)
            except OSError:pass
        return False

def consume_ready(request):
    path=ready_path(request)
    if path is None:return False
    try:
        if path.is_symlink():return False
        with path.open("rb") as stream:
            if stream.read(len(MARKER)+1)!=MARKER:return False
        path.unlink()
        return True
    except OSError:
        return False
