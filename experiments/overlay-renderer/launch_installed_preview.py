"""Internal source HUD integration with a verified installed sidecar.

No production startup change. Legacy overlays remain active unless explicitly opting into Route Director takeover.
"""
import argparse
from pathlib import Path
import sys

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sidecar-root",required=True,type=Path)
    parser.add_argument("--layout",required=True,type=Path)
    parser.add_argument("--studio",action="store_true")
    parser.add_argument("--route-director-takeover",action="store_true",help="Internal experiment: allow only verified active-route legacy replacement")
    args=parser.parse_args()
    if args.studio and args.route_director_takeover: parser.error("takeover requires HUD mode")
    from installed_preview import installed_supervisor,open_studio
    if args.studio:
        open_studio(args.sidecar_root,args.layout)
        return
    if getattr(sys,"frozen",False): raise SystemExit("Internal HUD source launcher only")
    root=Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(root/"downloads/mongrel-hud"))
    from mongrel_hud import main as hud_main
    def factory(app):
        supervisor=installed_supervisor(app,args.layout,args.sidecar_root)
        if args.route_director_takeover:
            from legacy_takeover import install_route_gate
            install_route_gate(app,supervisor)
        return supervisor
    hud_main(preview_factory=factory)

if __name__=="__main__": main()
