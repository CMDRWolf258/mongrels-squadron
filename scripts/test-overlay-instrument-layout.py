"""Pure offline check of data-qualified mining source graphics and instrument markup."""
from pathlib import Path
from html.parser import HTMLParser
import subprocess
import ast
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
LAB=ROOT/"experiments/overlay-renderer"

def check_fuel():
    src=(LAB/"ship-combat-showcase.html").read_text(encoding="utf-8")
    numeric=src[src.index("const number="):src.index("let lastTargetAlert=")]
    # Isolate the actual display and motion functions, not an imitation.
    motion=src[src.index("let lastOwn=null;"):src.index("function renderShipCombat(")]
    cases=[
        ([10,.5,16],["63%","10.0/16.0 t","10.5 t","0.5 t"]),
        ([15.99,0,16],["99%","≈16.0/16.0 t","16.0 t","0.0 t"]),
        ([16,None,16],["100%","16.0/16.0 t","—","—"]),
        ([10,0,None],["—","10.0 t","10.0 t","0.0 t"]),
        ([None,.5,16],["—","—/16.0 t","—","0.5 t"]),
        ([0,0,16],["0%","0.0/16.0 t","0.0 t","0.0 t"]),
        ([18,.5,16],["—","18.0 t","18.5 t","0.5 t"]),
        ([-1,-1,0],["—","—","—","—"]),
        (["10",False,16],["—","—/16.0 t","—","—"]),
        ([None,None,None],["—","—","—","—"]),
    ]
    code="""
const assert=require("node:assert/strict");
const nodes=new Map();
const $=id=>{
 if(!nodes.has(id))nodes.set(id,{id,dataset:{},style:{setProperty(){}},animations:[],
  getAnimations(){return this.animations.slice()},querySelectorAll(){return []},
  animate(frames,options){const a={frames,options,cancel:()=>{this.animations=this.animations.filter(x=>x!==a)}};this.animations.push(a)}});
 return nodes.get(id);
};
let enabled=true;
const alertMotionAllowed=()=>enabled;
"""+numeric+motion+"""
for(const [args,expected] of CASES){
 const f=fuelDisplay(...args);
 assert.deepEqual([f.percentText,f.tank,f.total,f.reserve],expected);
}
assert.equal(fuelDisplay(15.999,0,16).full,false);
assert.equal(fuelDisplay(16,0,16).full,true);
const ship={name:'Triad',type:'Corsair',fuelCapacity:16};
const draw=(v,mode='OBSERVED',s=ship,low=false)=>{
 const f=fuelDisplay(v,.5,s.fuelCapacity);
 ownMotion({},s,{lowFuel:low},mode,f.percent,'up',[2,2,2],f.full);
};
const sweep=$('fuelFullSweep'),active=()=>sweep.getAnimations()[0];
draw(16);assert.equal(active(),undefined);
draw(15.99);draw(16);assert.equal(active(),undefined);
draw(15.2);draw(15.99);draw(16);const first=active();
assert.equal(first.options.duration,2200);assert.equal(first.frames.length,4);
draw(16);assert.equal(active(),first);
draw(15.99);draw(16);assert.equal(active(),undefined);
draw(14);draw(16);assert.ok(active());
draw(16,'MOTHERSHIP');assert.equal(active(),undefined);
draw(16);assert.equal(active(),undefined);
draw(8);draw(null);draw(16);assert.equal(active(),undefined);
draw(8);draw(16,'OBSERVED',{...ship,name:'Other'});assert.equal(active(),undefined);
draw(8);enabled=false;draw(16);enabled=true;draw(16);assert.equal(active(),undefined);
draw(8);draw(16,'OBSERVED',ship,true);draw(16);assert.equal(active(),undefined);
draw(8);draw(16,'OBSERVED',{...ship,name:''});assert.equal(active(),undefined);
// 128 t exploration tank: typical short jump is well above 95%.
// Small sensor jitter must still not rearm a completed sweep.
const explorer={name:'Synthetic explorer',type:'Explorer',fuelCapacity:128};
draw(128,'OBSERVED',explorer);assert.equal(active(),undefined);
draw(124,'OBSERVED',explorer);draw(128,'OBSERVED',explorer);assert.ok(active());
draw(127.99,'OBSERVED',explorer);draw(128,'OBSERVED',explorer);assert.equal(active(),undefined);
draw(127.75,'OBSERVED',explorer);draw(128,'OBSERVED',explorer);assert.ok(active());


// The warning bar uses a single red alert animation per observed edge.
const warning=$('silentWarning'),lock=$('massLockWarning');
const warn=(silent,mode='OBSERVED',mass=true,craft=ship)=>shipWarnings({},craft,{silentRunning:silent,massLocked:mass},mode);
warn(true);assert.equal(warning.hidden,false);assert.equal(lock.hidden,false);assert.equal(warning.getAnimations().length,0);
warn(false);assert.equal(warning.hidden,true);assert.equal(lock.hidden,false);
warn(true);const pulse=warning.getAnimations()[0];assert.equal(pulse.options.duration,2000);
warn(true);assert.equal(warning.getAnimations()[0],pulse);
warn(false);assert.equal(warning.getAnimations().length,0);
warn(true);assert.notEqual(warning.getAnimations()[0],pulse);
warn(true,'LAST OBSERVED');assert.equal(warning.hidden,true);assert.equal(lock.hidden,true);assert.equal(warning.getAnimations().length,0);
warn(true);assert.equal(warning.getAnimations().length,0);
warn(false);warn(undefined);warn(true);assert.equal(warning.getAnimations().length,0);
warn(false);warn(true,'OBSERVED',true,{...ship,name:'Other'});assert.equal(warning.getAnimations().length,0);
warn(false);enabled=false;warn(true);assert.equal(warning.hidden,false);assert.equal(warning.getAnimations().length,0);
enabled=true;warn(true);assert.equal(warning.getAnimations().length,0);
"""
    subprocess.run(["node","-"],input=code.replace("CASES",json.dumps(cases,ensure_ascii=False)),text=True,encoding="utf-8",check=True)
    # Import the pure independent native expectation without requiring Qt.
    tree=ast.parse((LAB/"qt_live_combat.py").read_text(encoding="utf-8"))
    func=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="expected_fuel")
    ns={}
    exec(compile(ast.Module(body=[func],type_ignores=[]),"<expected_fuel>","exec"),ns)
    keys=("fuelPercent","fuelTank","fuelTotal","fuelReserve")
    for (main,reserve,cap),expected in cases:
        result=ns["expected_fuel"]({"fuelCapacity":cap},{"fuelMain":main,"fuelReserve":reserve})
        assert [result[k] for k in keys]==expected,result
    print("Fuel quantity agreement and one-shot full-tank scope/hysteresis passed.")

def check_motion_preferences():
    from tempfile import TemporaryDirectory
    import studio_layout as layout, studio_library as library, studio_opacity, studio_activity
    with TemporaryDirectory() as directory:
        path=Path(directory)/"studio.json"
        before=library.bundle(layout.defaults(),studio_opacity.defaults(),studio_activity.defaults())
        config=layout.replace_panel(before["layout"],"exploration","own",{"motion":"on"})
        config=layout.replace_panel(config,"exploration","explorationSummary",{"motion":"on"})
        config=layout.replace_panel(config,"ax","own",{"motion":"on"})
        after=library.bundle(config,before["opacity"],before["activity"])
        assert library.commit(path,before,after)==after
        assert library.current(path)==after and library.transaction(path)["bundle"]==after
        # Older installers and their recovery records see only accepted original
        # system/off values. The independent companion preserves the overrides.
        assert json.loads(path.read_text())["profiles"]["exploration"]["own"]["motion"]=="system"
        assert json.loads(layout.survey_layout_path(path).read_text())["profiles"]["exploration"]["panels"]["explorationSummary"]["motion"]=="system"
        assert json.loads(layout.new_profiles_path(path).read_text())["profiles"]["ax"]["own"]["motion"]=="system"
        assert json.loads(library.transaction_path(path).read_text())["bundle"]["layout"]["profiles"]["exploration"]["own"]["motion"]=="system"
        library._write_transaction(path,after,pending=True)
        assert library.current_with_status(path)==(after,True)
        assert library.recover(path)==after and library.current(path)==after
        # A later explicit reduced-motion choice written by an earlier build
        # must not get silently overridden on upgrade.
        old=json.loads(path.read_text());old["profiles"]["exploration"]["own"]["motion"]="off"
        path.write_text(json.dumps(old))
        assert layout.load(path)["profiles"]["exploration"]["own"]["motion"]=="off"
    print("Milestone motion overrides and rollback-safe recovery passed.")

def run():
    sys.path.insert(0,str(LAB))
    check_fuel()
    check_motion_preferences()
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
