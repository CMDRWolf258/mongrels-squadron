"""Pure offline check of data-qualified mining source graphics and instrument markup."""
from pathlib import Path
from html.parser import HTMLParser
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
LAB=ROOT/"experiments/overlay-renderer"

def run():
    src=(LAB/"cargo-mining-showcase.html").read_text(encoding="utf-8")
    script=src.split("<script>",1)[1].split("</script>",1)[0]
    # Run the real renderer under a small DOM test double. No fake rate or source
    # calculation: the actual verified split produces the text and graphic.
    subprocess.run(["node","-"],input="""
const assert=require("node:assert/strict");
const nodes=new Map();
function node(){return {dataset:{},style:{},children:[],hidden:false,
 textContent:"",matches(){return false},append(...c){this.children.push(...c)},
 replaceChildren(...c){this.children=c}}}
globalThis.document={getElementById(id){if(!nodes.has(id))nodes.set(id,node());return nodes.get(id)},createElement(){return node()}};
globalThis.window={};
"""+script+"""
const get=id=>nodes.get(id), fixture=window.cargoMiningFixture;
const draw=(data,connected=true)=>renderCargoMining({...fixture,connected,miningSession:{...fixture.miningSession,...data}});
const check=(data,hidden,percent,label)=>{
 draw(data);assert.equal(get("refinedBreakdown").hidden,hidden);assert.equal(get("refinedShipBar").style.width,percent);
 assert.equal(get("refinedSource").textContent,label);assert.equal(get("refinedSource").hidden,hidden);
};
check({refinedTons:220,shipRefinedTons:165,surfaceRefinedTons:55},false,"75%","SHIP 165 t · SURFACE 55 t");
check({refinedTons:220,shipRefinedTons:220,surfaceRefinedTons:0},false,"100%","SHIP 220 t");
check({refinedTons:220,shipRefinedTons:0,surfaceRefinedTons:220},false,"0%","SURFACE 220 t");
check({refinedTons:220,shipRefinedTons:150,surfaceRefinedTons:55},true,"0%","");
check({refinedTons:0,shipRefinedTons:0,surfaceRefinedTons:0},true,"0%","");
check({refinedTons:220,shipRefinedTons:null,surfaceRefinedTons:220},true,"0%","");
draw({refinedTons:220,shipRefinedTons:165,surfaceRefinedTons:55});draw({},false);
assert.equal(get("refinedBreakdown").hidden,true);
assert.equal(get("refinedShipBar").style.width,"0%");
assert.equal(get("refinedSource").textContent,"");
assert.equal(get("rate").textContent,"—");
""",text=True,encoding="utf-8",check=True)
    sys.path.insert(0,str(LAB))
    from studio_preview import preview_html,TEMPLATES
    from studio_layout import default_panel
    class Structure(HTMLParser):
        def __init__(self):
            super().__init__();self.ids=[];self.visible=[]
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if "id" in a:self.ids.append(a["id"])
            if tag=="section" and "hidden" not in a:self.visible.append(a.get("aria-label"))
    for key in ("exobiology","bodyIntelligence","miningSession","carrier"):
        parser=Structure();parser.feed(preview_html(ROOT,key,default_panel()))
        assert len(set(parser.ids))==len(parser.ids),key
        assert parser.visible==[TEMPLATES[key][1]],(key,parser.visible)
    print("Qualified source split, offline clearing and four isolated preview structures passed.")

if __name__=="__main__":run()
