"""Explicit developer-only HUD launch with advanced navigation preview.

Run instead of the normal HUD, never alongside another HUD instance.
Requires the repository checkout and existing HUD source dependencies.
"""
from pathlib import Path
import sys

def main():
    if sys.platform!="win32" or getattr(sys,"frozen",False):
        raise SystemExit("Advanced HUD preview requires Windows source checkout.")
    if sys.argv[1:] not in ([],["--combat"],["--carrier"],["--logistics"],["--inventory"],["--operations"],["--intel"],["--local-intel"],["--alerts"]):
        raise SystemExit("Usage: launch_hud_preview.py [--combat | --carrier | --logistics | --inventory | --operations | --intel | --local-intel | --alerts]")
    combat="--combat" in sys.argv[1:]
    carrier="--carrier" in sys.argv[1:]
    logistics="--logistics" in sys.argv[1:]
    inventory="--inventory" in sys.argv[1:]
    operations="--operations" in sys.argv[1:]
    intel="--intel" in sys.argv[1:]
    local_intel="--local-intel" in sys.argv[1:]
    alerts="--alerts" in sys.argv[1:]
    root=Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(root/"downloads/mongrel-hud"))
    from mongrel_hud import main as hud_main
    from live_navigation_bridge import NavigationPreview
    hud_main(preview_factory=lambda app:NavigationPreview(app,combat=combat,carrier=carrier,logistics=logistics,inventory=inventory,operations=operations,intel=intel,local_intel=local_intel,alerts=alerts))

if __name__=="__main__":
    main()
