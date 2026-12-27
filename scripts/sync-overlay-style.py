"""Maintain a single source of truth for offline overlay appearance."""
from pathlib import Path
import argparse
import sys
ROOT=Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"
START="/* MONGREL_SHARED_STYLE_START */"
END="/* MONGREL_SHARED_STYLE_END */"
STATUS_START="/* MONGREL_SHARED_STATUS_START */"
STATUS_END="/* MONGREL_SHARED_STATUS_END */"
TEMPLATES=("navigation.html","flagship-showcase.html","ship-combat-showcase.html",
           "carrier-showcase.html","logistics-showcase.html","cargo-mining-showcase.html",
           "operations-showcase.html","scout-intel-showcase.html","alerts-showcase.html","survey-instruments.html","target-loadout.html","utility-instruments.html","onfoot-backpack.html","onfoot-missions.html")

def sync(root=ROOT,write=False):
    css=(root/"shared-style.css").read_text(encoding="utf-8").strip()
    if "</style" in css.lower() or START in css or END in css:
        raise ValueError("invalid shared style source")
    block=START+"\n"+css+"\n"+END+"\n"
    status=(root/"shared-status.js").read_text(encoding="utf-8").strip()
    if "</script" in status.lower() or STATUS_START in status or STATUS_END in status:
        raise ValueError("invalid shared status source")
    status_block=STATUS_START+"\n"+status+"\n"+STATUS_END+"\n"
    changed=[]
    for name in TEMPLATES:
        path=root/name
        content=path.read_text(encoding="utf-8")
        if content.count("</style>")!=1:
            raise ValueError("ambiguous style element: "+name)
        if START in content or END in content:
            if content.count(START)!=1 or content.count(END)!=1:
                raise ValueError("ambiguous generated block: "+name)
            before,rest=content.split(START,1)
            _,after=rest.split(END,1)
            updated=before+block+after.lstrip("\n")
        else:
            updated=content.replace("</style>","\n"+block+"</style>")
        if updated.count("<script>")!=1 or updated.count("</script>")!=1:
            raise ValueError("ambiguous script element: "+name)
        if STATUS_START in updated or STATUS_END in updated:
            if updated.count(STATUS_START)!=1 or updated.count(STATUS_END)!=1:
                raise ValueError("ambiguous generated status block: "+name)
            before,rest=updated.split(STATUS_START,1)
            _,after=rest.split(STATUS_END,1)
            updated=before+status_block+after.lstrip("\n")
        else:
            before,after=updated.split("<script>",1)
            updated=before+"<script>\n"+status_block+after.lstrip("\n")
        if updated!=content:
            changed.append(name)
            if write: path.write_text(updated,encoding="utf-8")
    return changed

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    changes=sync(write=args.write)
    print(("Updated: " if args.write else "Stale styles: ")+", ".join(changes) if changes else
          f"Verified {len(TEMPLATES)} shared cockpit style and status blocks.")
    sys.exit(0 if args.write or not changes else 1)

