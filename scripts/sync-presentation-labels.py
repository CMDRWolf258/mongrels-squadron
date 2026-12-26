"""Synchronize the one presentation vocabulary into self-contained HTML."""
from pathlib import Path
import argparse
import sys
ROOT=Path(__file__).resolve().parents[1]
SOURCE="shared/presentation-labels.js"
OVERLAYS=("survey-instruments.html","flagship-showcase.html","scout-intel-showcase.html",
          "operations-showcase.html","logistics-showcase.html","cargo-mining-showcase.html","alerts-showcase.html")
TARGETS=tuple("experiments/overlay-renderer/"+name for name in OVERLAYS)+(
    "downloads/mongrel-hud/controller.html","standalone/scout/command_deck.html")
START="/* MONGREL_PRESENTATION_START */"
END="/* MONGREL_PRESENTATION_END */"
def sync(root=ROOT,write=False):
    src=(root/SOURCE).read_text(encoding="utf-8").strip()
    if "</script" in src.lower() or START in src or END in src:
        raise ValueError("Invalid shared presentation source")
    block=START+"\n"+src+"\n"+END+"\n"
    changed=[]
    for name in TARGETS:
        path=root/name
        content=path.read_text(encoding="utf-8")
        if content.count("<script>")!=1 or content.count("</script>")!=1:
            raise ValueError("Ambiguous script: "+name)
        if START in content or END in content:
            if content.count(START)!=1 or content.count(END)!=1:
                raise ValueError("Ambiguous presentation block: "+name)
            before,rest=content.split(START,1)
            _,after=rest.split(END,1)
            update=before+block+after.lstrip("\n")
        else:
            before,after=content.split("<script>",1)
            # Preserve the existing strict-mode directive and generated status
            # block order: insert after the strict directive when present.
            if after.lstrip().startswith('"use strict";'):
                i=after.index('"use strict";')+len('"use strict";')
                update=before+"<script>"+after[:i]+"\n"+block+after[i:].lstrip("\n")
            else:
                update=before+"<script>\n"+block+after.lstrip("\n")
        if update!=content:
            changed.append(name)
            if write:path.write_text(update,encoding="utf-8")
    return changed

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    changes=sync(write=args.write)
    print(("Updated: " if args.write else "Stale presentation: ")+", ".join(changes)
          if changes else f"Verified {len(TARGETS)} shared presentation blocks.")
    sys.exit(0 if args.write or not changes else 1)
