"""Explicit developer-only HUD launch with advanced navigation preview.

Run instead of the normal HUD, never alongside another HUD instance.
Requires the repository checkout and existing HUD source dependencies.
"""
from pathlib import Path
import sys

def main():
    if sys.platform!="win32" or getattr(sys,"frozen",False):
        raise SystemExit("Advanced HUD preview requires Windows source checkout.")
    root=Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(root/"downloads/mongrel-hud"))
    from mongrel_hud import main as hud_main
    from live_navigation_bridge import NavigationPreview
    hud_main(preview_factory=NavigationPreview)

if __name__=="__main__":
    main()
