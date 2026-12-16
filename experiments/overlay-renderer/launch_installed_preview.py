"""Internal source HUD integration with a verified installed sidecar.

No production startup change. Legacy overlays remain active.
"""
import argparse
from pathlib import Path
import sys

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sidecar-root",required=True,type=Path)
    parser.add_argument("--layout",required=True,type=Path)
    parser.add_argument("--studio",action="store_true")
    args=parser.parse_args()
    from installed_preview import installed_supervisor,open_studio
    if args.studio:
        open_studio(args.sidecar_root,args.layout)
        return
    if getattr(sys,"frozen",False): raise SystemExit("Internal HUD source launcher only")
    root=Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(root/"downloads/mongrel-hud"))
    from mongrel_hud import main as hud_main
    hud_main(preview_factory=lambda app:installed_supervisor(app,args.layout,args.sidecar_root))

if __name__=="__main__": main()
