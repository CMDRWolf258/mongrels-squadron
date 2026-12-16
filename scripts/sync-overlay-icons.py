"""Sync self-contained overlay icon subsets from the reviewed local sprite.

Default is a non-mutating verification; --write updates only generated blocks.
Standalone HTML remains offline-capable, including file:// browser tests.
"""
from pathlib import Path
import argparse
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
START="<!-- MONGREL_ICON_SUBSET_START -->"
END="<!-- MONGREL_ICON_SUBSET_END -->"
TEMPLATES={
    "flagship-showcase.html":(),
    "ship-combat-showcase.html":(),
    "carrier-showcase.html":(),
    "logistics-showcase.html":("commodity-metals","commodity-minerals","commodity-technology",
        "commodity-machinery","commodity-chemicals","commodity-food","commodity-medicine",
        "commodity-textiles","commodity-other"),
    "cargo-mining-showcase.html":(),
    "operations-showcase.html":(),
    "scout-intel-showcase.html":(),
    "alerts-showcase.html":("status-acknowledged","status-warning","status-unknown","status-information"),
}

def sync(root=ROOT,write=False):
    sprite=(root/"shared/icons/mongrel.svg").read_text(encoding="utf-8")
    symbols={key:line for line,key in re.findall(r'(  <symbol id="(mongrel-[a-z0-9-]+)"[^\n]+</symbol>)',sprite)}
    changed=[]
    for name,dynamic in TEMPLATES.items():
        path=root/"experiments/overlay-renderer"/name
        original=path.read_text(encoding="utf-8")
        if original.count(START)!=1 or original.count(END)!=1:
            raise ValueError("missing generated icon block: "+name)
        before,rest=original.split(START,1)
        _,after=rest.split(END,1)
        content=before+after
        refs=set(re.findall(r'<use href="#(mongrel-[a-z0-9-]+)"\s*/>',content))
        refs.update("mongrel-"+key for key in dynamic)
        if not refs or not refs<=symbols.keys():
            raise ValueError("unknown icon reference in "+name)
        block=START+'\n<svg xmlns="http://www.w3.org/2000/svg" width="0" height="0" aria-hidden="true" style="position:absolute;overflow:hidden">\n'
        block+="\n".join(symbols[key] for key in sorted(refs))+"\n</svg>\n"+END
        updated=before+block+after
        if original!=updated:
            changed.append(name)
            if write: path.write_text(updated,encoding="utf-8")
    return changed

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    changes=sync(write=args.write)
    if changes:
        print(("Updated " if args.write else "Stale icon subsets: ")+", ".join(changes))
    else:
        print(f"Verified {len(TEMPLATES)} self-contained overlay icon subsets.")
    sys.exit(0 if args.write or not changes else 1)
