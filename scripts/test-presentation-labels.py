"""Checks for shared display-only formatting and actual Scout feed fields."""
from pathlib import Path
import runpy
import subprocess
import json
import sys
ROOT=Path(__file__).resolve().parents[1]

def run():
    sync=runpy.run_path(str(ROOT/"scripts/sync-presentation-labels.py"))
    assert not sync["sync"](), "Regenerate presentation labels"
    for name in sync["TARGETS"]:
        html=(ROOT/name).read_text(encoding="utf-8")
        script=html.split("<script>",1)[1].split("</script>",1)[0]
        subprocess.run(["node","--check","-"],input=script,text=True,encoding="utf-8",check=True)
    src=(ROOT/sync["SOURCE"]).read_text(encoding="utf-8")
    deck=(ROOT/"standalone/scout/command_deck.html").read_text(encoding="utf-8")
    feed=deck[deck.index("function squadronFeedValue("):deck.index("function drawFeed(){")]
    subprocess.run(["node","-"],input=src+feed+"""
const assert=require('node:assert/strict');
const fmt=n=>n.toLocaleString('en-US',{maximumFractionDigits:2});
for(const [field,original,expected] of [
  ["ship","orca","Orca"],
  ["ship","$federation_corvette_name;","Federal Corvette"],
  ["ship","anacondamkii","Anaconda Mk II"],
  ["ship","mediumsmuggler01","Copperhead"],
  ["design","aphrodite","Aphrodite"],
  ["design","no_truss (primary)","No Truss (Primary)"],
  ["design","unknown facility code","unknown facility code"],
  ["commodity","$ComputerComponents_Name;","Computer Components"],
  ["commodity","lowtemperaturediamond","Low Temperature Diamonds"],
  ["commodity","tritium","Tritium"],
  ["ship","nom de vaisseau localisé","nom de vaisseau localisé"],
  ["ship","unknown prototype","unknown prototype"],
  ["government","$government_anarchy;","Criminal"],
  ["rank","mostly harmless","Mostly Harmless"],
  ["material","yttrium","Yttrium"],
  ["volcanism","minor water geysers","Minor Water Geysers"],
  ["body","High metal content body","High Metal Content Body"],
  ["body","earthlike body","Earth-like Body"],
  ["body","class iii gas giant","Class III Gas Giant"],
  ["atmosphere","thin carbon dioxide atmosphere","Thin Carbon Dioxide Atmosphere"],
  ["atmosphere","thinCarbonDioxide","Thin Carbon Dioxide Atmosphere"],
  ["atmosphere","carbonDioxideRich","Carbon Dioxide-Rich Atmosphere"],
  ["atmosphere","hot thick sulfur dioxide atmosphere","Hot Thick Sulphur Dioxide Atmosphere"],
  ["atmosphere","metallicVapor","Metallic Vapour Atmosphere"],
  ["atmosphere","none","No Atmosphere"],
  ["atmosphere","ammonia and oxygen","Ammonia and Oxygen Atmosphere"],
  ["weapon","Humanoid_EmptyHands","Unarmed"],
  ["weapon","Humanoid","Unarmed"],
  ["weapon","HumanoidUnarmed","Unarmed"],
  ["weapon","$wpn_m_assaultrifle_laser_fauto_class3_name;","TK Aphelion"],
  ["weapon","wpn_m_assaultrifle_kinetic_fauto","Karma AR-50"],
  ["weapon","wpn_s_pistol_plasma_charged","Manticore Tormentor"],
  ["weapon","wpn_unknown_equipment","Unknown Weapon / Tool"],
  ["weapon","custom local display name","custom local display name"],
  ["state","$FactionState_CivilLiberty;","Civil Liberty"],
  ["station","fleet carrier","Fleet Carrier"],
  ["service","blackmarket","Black Market"],
  ["service","universalcartographics","Universal Cartographics"],
  ["signal","$PlanetaryMiningLocation_Name;","Mining Locations"],
  ["economy","$economy_HighTech;","High Tech"],
  ["state","guerre civile","guerre civile"],
  ["body","Roche glacée","Roche glacée"],
  ["body","Custom body #7","Custom body #7"],
  ["unknown","boom","boom"],
  ["status","<script>alert(1)</script>","<script>alert(1)</script>"]
])assert.equal(mongrelDisplayLabel(field,original),expected);
assert.equal(mongrelDisplayLabel("body",null),null);
assert.equal(mongrelDisplayLabel("body",0),0);
for(const [raw,expected] of [
  ["2026-12-25T22:42:09Z","2026-12-25 22:42:09 UTC"],
  ["2026-12-25T16:42:09.123456-06:00","2026-12-25 22:42:09 UTC"],
  ["2024-02-29T00:12:01+01:00","2024-02-28 23:12:01 UTC"],
  ["2026-02-29T10:00:00Z","2026-02-29T10:00:00Z"],
  ["2026-12-25T16:42:09","2026-12-25T16:42:09"],
  ["unknown","unknown"],[null,null]
])assert.equal(mongrelDisplayTime(raw),expected);
assert.equal(squadronFeedValue("Trade","profitPerTon",-12345),"-12,345");
assert.equal(squadronFeedValue("Trade","loopProfit",0),"0");
assert.equal(squadronFeedValue("Scout jobs","claimMine",false),"No");
assert.equal(squadronFeedValue("Scout jobs","rewardMillions",null),"—");
assert.equal(squadronFeedValue("Alerts","severity","critical"),"Critical");
assert.equal(squadronFeedValue("Alerts","type","colonization"),"Colonization");
assert.equal(squadronFeedValue("Trade","type","colonization"),"colonization");
assert.equal(squadronFeedValue("Trade","commodity","tritium"),"Tritium");
assert.equal(squadronFeedValue("Trade","name","tritium"),"tritium");
assert.equal(squadronFeedValue("Fleet carriers","name","wolf's little ship"),"wolf's little ship");
assert.equal(squadronFeedValue("Mission Control","task","my custom task"),"my custom task");
assert.equal(squadronFeedValue("Scout jobs","rewardMillions",0),"0");
assert.equal(squadronFeedValue("Scout jobs","rewardMillions",1234.567),"1,234.57");
assert.equal(squadronFeedValue("Scout jobs","rewardMillions",NaN),"—");
assert.equal(squadronFeedMeta({name:"Scout jobs",count:12345,rows:[{},{}],omitted:1234}),"Available jobs: 12,345 · 2 displayed · 1,234 additional rows omitted");
assert.equal(squadronFeedMeta({name:"Alerts",count:0,rows:[{}]}),"Unacknowledged alerts: 0 · 1 displayed");
assert.equal(squadronFeedMeta({name:"Mission Control",count:null,rows:[]}),"Active orders: — · 0 displayed");
assert.equal(squadronFeedMeta({name:"Trade",count:0,rows:[]}),"Active routes: 0 · 0 displayed");
assert.equal(squadronFeedMeta({name:"Fleet carriers",count:2,rows:[{},{}]}),"Returned carriers: 2 · 2 displayed");
assert.equal(squadronFeedFieldName("profitPerTon"),"Profit (Cr/t, est.)");
assert.equal(squadronFeedFieldName("loopProfit"),"Loop Profit (Cr, est.)");
assert.equal(squadronFeedFieldName("rewardMillions"),"Reward (M Cr)");
""",text=True,encoding="utf-8",check=True)
    # Check the native verifier against every known label and spelling variant;
    # the exact-match renderer guard remains active and independent.
    sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
    from presentation_labels import BODY,ATMOSPHERE,WEAPON,WEAPON_TYPES,display_label
    native={"body":BODY,"atmosphere":ATMOSPHERE,"weapon":WEAPON}
    probe=subprocess.run(["node","-"],input=src+"""
const groups=mongrelPresentationCatalog.groups;
const cases=[];
for(const kind of ["body","atmosphere","weapon"]){
 for(const [key,canonical] of groups[kind]){
  for(const raw of [canonical,canonical.toLowerCase(),canonical.toUpperCase(),key,"$"+key+";"])
    cases.push([kind,raw,mongrelDisplayLabel(kind,raw)]);
 }
 for(const raw of ["Roche glacée","custom unknown class","  ","",null])
   cases.push([kind,raw,mongrelDisplayLabel(kind,raw)]);
}
console.log(JSON.stringify({body:Object.fromEntries(groups.body),atmosphere:Object.fromEntries(groups.atmosphere),weapon:Object.fromEntries(groups.weapon),cases}));
""",text=True,encoding="utf-8",check=True,capture_output=True)
    result=json.loads(probe.stdout)
    assert all(result[k]==native[k] for k in native), "Native and template label catalogs diverged"
    assert all(display_label(kind,raw)==expected for kind,raw,expected in result["cases"])
    # Exact labels for every real weapon in the existing engineering catalogue.
    sys.path.insert(0,str(ROOT/"standalone/scout"))
    from engineering_catalogue import DATA
    equipment={k:v["name"] for k,v in DATA["equipment"].items() if v["kind"]=="weapon"}
    assert equipment=={k:v for k,v in WEAPON_TYPES.items() if k.startswith("wpn_")}
    assert all(display_label("weapon",f"${k}_class5_name;")==v for k,v in equipment.items())
    print("Native body, atmosphere, weapon catalogue, aliases and all engineering weapon names passed.")
    # Exact alias agreement across packages, not a special case for the
    # reported examples. Execute only the pure generated native blocks.
    from game_labels import SHIP_LABELS,GOVERNMENTS
    from commodity_labels import LABELS
    catalogs=sync["game_catalogs"](ROOT)
    assert catalogs["ship"]==SHIP_LABELS and catalogs["commodity"]==LABELS
    assert catalogs["body"]==BODY and catalogs["government"]==GOVERNMENTS
    scopes={}
    for path in (sync["HUD_PY"],sync["SCOUT_PY"]):
        block=(ROOT/path).read_text(encoding="utf-8").split(sync["PY_START"],1)[1].split(sync["PY_END"],1)[0]
        scope={}
        exec(compile(block,path,"exec"),scope)
        scopes[path]=scope
    probe=subprocess.run(["node","-"],input=src+"""
const kinds=["ship","commodity","design","body","government","weapon"];
const cases=[];
for(const kind of kinds){
 for(const [key,expected] of mongrelPresentationCatalog.groups[kind]){
  for(const raw of [key,key.toUpperCase(),expected,expected.toLowerCase(),expected.toUpperCase(),...(kind==="ship"||kind==="commodity"?["$"+key+"_name;"]:[]),...(kind==="design"?[key+" (primary)"]:[])]){
    const result=mongrelDisplayLabel(kind,raw);
    if(result!==expected+(kind==="design"&&raw.endsWith(" (primary)")?" (Primary)":""))throw new Error(kind+" "+raw+" "+result);
    cases.push([kind,raw,result]);
  }
 }
 for(const raw of ["unrecognized local text", "Étrange", "", null])
  cases.push([kind,raw,mongrelDisplayLabel(kind,raw)]);
}
console.log(JSON.stringify({catalogs:Object.fromEntries(kinds.map(k=>[k,Object.fromEntries(mongrelPresentationCatalog.groups[k])])),cases}));
""",text=True,encoding="utf-8",check=True,capture_output=True)
    exact=json.loads(probe.stdout)
    assert exact["catalogs"]==catalogs
    for scope in scopes.values():
        for kind,raw,shown in exact["cases"]:
            if kind in scope["DISPLAY_GAME_CATALOG"]:
                assert scope["display_game_label"](kind,raw)==shown,(kind,raw,shown)
    print(f"All {sum(len(c) for c in catalogs.values())} recognized catalog aliases match every shared/native display implementation.")
    print(f"Shared presentation checks passed for {len(sync['TARGETS'])} inline copies; names, localization, unknowns and timestamps preserved.")

if __name__=="__main__":run()
