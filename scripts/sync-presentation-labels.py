"""Synchronize the one presentation vocabulary into self-contained HTML."""
from pathlib import Path
import argparse
import ast
import json
import pprint
import re
import sys
ROOT=Path(__file__).resolve().parents[1]
SOURCE="shared/presentation-labels.js"
OVERLAYS=("survey-instruments.html","flagship-showcase.html","scout-intel-showcase.html",
          "operations-showcase.html","logistics-showcase.html","cargo-mining-showcase.html","alerts-showcase.html",
          "ship-combat-showcase.html","target-loadout.html","onfoot-backpack.html")
TARGETS=tuple("experiments/overlay-renderer/"+name for name in OVERLAYS)+(
    "downloads/mongrel-hud/controller.html","standalone/scout/command_deck.html")
START="/* MONGREL_PRESENTATION_START */"
END="/* MONGREL_PRESENTATION_END */"
GAME_START="/* MONGREL_GAME_CATALOG_START */"
GAME_END="/* MONGREL_GAME_CATALOG_END */"
PY_START="# MONGREL_GAME_CATALOG_START"
PY_END="# MONGREL_GAME_CATALOG_END"
HUD_PY="downloads/mongrel-hud/mongrel_hud.py"
SCOUT_PY="standalone/scout/operations_view.py"

def _tree(root,path):
    return ast.parse((root/path).read_text(encoding="utf-8"))

def _literal(tree,name):
    for n in tree.body:
        if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets):
            return ast.literal_eval(n.value)
    raise ValueError("Missing catalog: "+name)

def catalog_key(value):
    return re.sub(r"[^a-z0-9]","",value.lower())

def _catalog_values(tree,name,*,list_arg=False):
    for n in tree.body:
        if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets) and isinstance(n.value,ast.Call):
            return ast.literal_eval(n.value.args[0]) if list_arg else [ast.literal_eval(a) for a in n.value.args]
    raise ValueError("Missing presentation catalog: "+name)

def game_catalogs(root):
    # The actual existing native catalogs are authoritative. Read literals,
    # never import the HUD, initialize Qt, or execute Scout journal logic.
    labels_tree=_tree(root,"experiments/overlay-renderer/game_labels.py")
    ship=_literal(labels_tree,"SHIP_TYPES")
    presentation_tree=_tree(root,"experiments/overlay-renderer/presentation_labels.py")
    bodies=_catalog_values(presentation_tree,"BODY",list_arg=True)
    weapons=_literal(presentation_tree,"WEAPON_TYPES")
    governments=_catalog_values(labels_tree,"GOVERNMENTS")
    cargo_tree=_tree(root,"experiments/overlay-renderer/commodity_labels.py")
    cargo=dict(_literal(cargo_tree,"REFERENCE"))
    for n in cargo_tree.body:
        if (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and
            isinstance(n.value.func,ast.Attribute) and isinstance(n.value.func.value,ast.Name) and
            n.value.func.value.id=="LABELS" and n.value.func.attr=="update"):
            cargo.update({k.arg:ast.literal_eval(k.value) for k in n.value.keywords})
    designs=_literal(_tree(root,HUD_PY),"RAVEN_FACILITY_IMAGES")
    def catalog(entries):
        return dict(sorted({**{catalog_key(k):v for k,v in entries.items()},
            **{catalog_key(v):v for v in entries.values()}}.items()))
    return {"ship":catalog(ship),"commodity":catalog(cargo),"body":catalog({v:v for v in bodies}),
            "government":catalog({**{v:v for v in governments},"anarchy":"Criminal"}),"weapon":catalog(weapons),
            "design":dict(sorted((catalog_key(k),k.replace("_"," ").title()) for k in designs))}

def _block(content,start,end,body,path):
    if content.count(start)!=1 or content.count(end)!=1:
        raise ValueError("Missing or ambiguous generated catalog: "+path)
    a,tail=content.split(start,1)
    _,b=tail.split(end,1)
    return a+start+"\n"+body+"\n"+end+b

def _native_block(catalogs):
    return "DISPLAY_GAME_CATALOG = "+pprint.pformat(catalogs,width=110,sort_dicts=True)+"""
def display_game_label(kind,value):
    # Only type/name fields at presentation boundaries; preserve custom text.
    import re
    if not isinstance(value,str) or not re.fullmatch(r"[\x20-\x7e]+",value) or "<" in value or ">" in value:
        return value
    raw=value.strip().strip("$;")
    primary=kind=="design" and raw.lower().endswith(" (primary)")
    if primary:
        raw=raw[:-10]
    if kind in ("ship","commodity"):
        raw=re.sub(r"_name$","",raw,flags=re.I)
    result=DISPLAY_GAME_CATALOG.get(kind,{}).get(re.sub(r"[^a-z0-9]","",raw.lower()))
    return result+(" (Primary)" if primary else "") if result else value
""".rstrip()

def sync(root=ROOT,write=False):
    catalogs=game_catalogs(root)
    changed=[]
    source=root/SOURCE
    raw=source.read_text(encoding="utf-8")
    js="const mongrelGameCatalog = {\n"+",\n".join("  "+json.dumps(k)+": "+json.dumps(v,ensure_ascii=True,separators=(",",":")) for k,v in catalogs.items())+"\n};"
    updated=_block(raw,GAME_START,GAME_END,js,SOURCE)
    if updated!=raw:
        changed.append(SOURCE)
        if write:source.write_text(updated,encoding="utf-8")
    for path,subset in ((HUD_PY,{k:v for k,v in catalogs.items() if k not in ("government","weapon")}),(SCOUT_PY,{"ship":catalogs["ship"]})):
        native=root/path
        old=native.read_text(encoding="utf-8")
        new=_block(old,PY_START,PY_END,_native_block(subset),path)
        if old!=new:
            changed.append(path)
            if write:native.write_text(new,encoding="utf-8")
    src=updated.strip()
    if "</script" in src.lower() or START in src or END in src:
        raise ValueError("Invalid shared presentation source")
    block=START+"\n"+src+"\n"+END+"\n"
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
          if changes else f"Verified {len(TARGETS)} shared presentation blocks and both native catalog copies.")
    sys.exit(0 if args.write or not changes else 1)
