"""Launch source HUD with automatic Studio layout/profile transitions.

Never run alongside another HUD instance. No installed startup changes.
The existing qualified mode limits remain in effect.
"""
import argparse
from pathlib import Path
import sys

def main():
    if sys.platform!="win32" or getattr(sys,"frozen",False):
        raise SystemExit("Studio-managed HUD preview requires Windows source checkout.")
    from studio_supervisor import StudioSupervisor,MODE_KEYS
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout",required=True,type=Path)
    parser.add_argument("--mode",choices=MODE_KEYS,default="surface")
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(root/"downloads/mongrel-hud"))
    from mongrel_hud import main as hud_main
    hud_main(preview_factory=lambda app:StudioSupervisor(app,args.layout,mode=args.mode))

if __name__=="__main__":
    main()
