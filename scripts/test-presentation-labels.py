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
  ["body","High metal content body","High Metal Content Body"],
  ["body","earthlike body","Earth-like Body"],
  ["body","class iii gas giant","Class III Gas Giant"],
  ["atmosphere","thin carbon dioxide atmosphere","Thin Carbon Dioxide Atmosphere"],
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
assert.equal(squadronFeedValue("Fleet carriers","name","wolf's little ship"),"wolf's little ship");
assert.equal(squadronFeedValue("Mission Control","task","my custom task"),"my custom task");
""",text=True,encoding="utf-8",check=True)
    # Check the native verifier against every known label and spelling variant;
    # the exact-match renderer guard remains active and independent.
    sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
    from presentation_labels import BODY,ATMOSPHERE,display_label
    native={"body":BODY,"atmosphere":ATMOSPHERE}
    probe=subprocess.run(["node","-"],input=src+"""
const groups=mongrelPresentationCatalog.groups;
const cases=[];
for(const kind of ["body","atmosphere"]){
 for(const [key,canonical] of groups[kind]){
  for(const raw of [canonical,canonical.toLowerCase(),canonical.toUpperCase(),key,"$"+key+";"])
    cases.push([kind,raw,mongrelDisplayLabel(kind,raw)]);
 }
 for(const raw of ["Roche glacée","custom unknown class","  ","",null])
   cases.push([kind,raw,mongrelDisplayLabel(kind,raw)]);
}
console.log(JSON.stringify({body:Object.fromEntries(groups.body),atmosphere:Object.fromEntries(groups.atmosphere),cases}));
""",text=True,encoding="utf-8",check=True,capture_output=True)
    result=json.loads(probe.stdout)
    assert all(result[k]==native[k] for k in native), "Native and template label catalogs diverged"
    assert all(display_label(kind,raw)==expected for kind,raw,expected in result["cases"])
    print("Native independent body/atmosphere catalog and every known JS spelling passed.")
    print("Shared presentation vocabulary, nine inline copies, timestamp and Scout feed formatting passed.")

if __name__=="__main__":run()
