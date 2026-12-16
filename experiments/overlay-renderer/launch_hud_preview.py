"""Explicit developer-only HUD launch with advanced navigation preview.

Run instead of the normal HUD, never alongside another HUD instance.
Requires the repository checkout and existing HUD source dependencies.
"""
from pathlib import Path
import sys

def main():
    if sys.platform!="win32" or getattr(sys,"frozen",False):
        raise SystemExit("Advanced HUD preview requires Windows source checkout.")
    from studio_runtime import studio_args
    try: args,studio_path,studio_profile=studio_args(sys.argv[1:])
    except ValueError as exc: raise SystemExit(str(exc))
    if args not in ([],["--combat"],["--carrier"],["--logistics"],["--inventory"],["--operations"],["--intel"],["--local-intel"],["--alerts"]):
        raise SystemExit("Usage: launch_hud_preview.py [--combat | --carrier | --logistics | --inventory | --operations | --intel | --local-intel | --alerts] [--studio-layout PATH --studio-profile PROFILE]")
    combat="--combat" in args
    carrier="--carrier" in args
    logistics="--logistics" in args
    inventory="--inventory" in args
    operations="--operations" in args
    intel="--intel" in args
    local_intel="--local-intel" in args
    alerts="--alerts" in args
    root=Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(root/"downloads/mongrel-hud"))
    from mongrel_hud import main as hud_main
    from live_navigation_bridge import NavigationPreview
    hud_main(preview_factory=lambda app:NavigationPreview(app,combat=combat,carrier=carrier,logistics=logistics,inventory=inventory,operations=operations,intel=intel,local_intel=local_intel,alerts=alerts,studio_path=studio_path,studio_profile=studio_profile))

if __name__=="__main__":
    main()
