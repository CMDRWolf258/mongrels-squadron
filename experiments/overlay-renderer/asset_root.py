"""Resolve only the packaged asset tree, never the working directory."""
from pathlib import Path
import sys

def asset_root():
    if getattr(sys,"frozen",False):
        return Path(sys._MEIPASS).resolve()
    return Path(__file__).resolve().parents[2]
