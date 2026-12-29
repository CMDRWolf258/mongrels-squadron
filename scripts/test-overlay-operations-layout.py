"""Execute the shipped operations/Scout templates against display-only fixtures."""
from pathlib import Path
import subprocess

LAB=Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"

DOM=r"""
const assert=require("node:assert/strict");
const nodes=new Map();
function node(){let text="";return {dataset:{},style:{},className:"",children:[],hidden:false,
 get textContent(){return text+this.children.map(c=>c.textContent).join("")},
 set textContent(v){text=String(v);this.children=[]},
 matches(){return false},append(...c){this.children.push(...c)},replaceChildren(...c){text="";this.children=c}}}
globalThis.document={getElementById(id){if(!nodes.has(id))nodes.set(id,node());return nodes.get(id)},createElement(){return node()}};
globalThis.window={};
const get=id=>document.getElementById(id);
const find=(n,c)=>[...(n.className.split(/\s+/).includes(c)?[n]:[]),...n.children.flatMap(v=>find(v,c))];
const texts=(n,c)=>find(n,c).map(v=>v.textContent);
"""
def check(name, code):
    src=(LAB/name).read_text(encoding="utf-8").split("<script>",1)[1].split("</script>",1)[0]
    subprocess.run(["node","-"],input=DOM+src+code,text=True,encoding="utf-8",check=True)

def run():
    check("operations-showcase.html",r"""
const fixture=window.operationsFixture, draw=f=>renderOperations(f);
assert.equal(get("routeCount").textContent,"1 ROUTE");
assert.equal(get("orderCount").textContent,"2 ORDERS");
assert.deepEqual(texts(get("routes"),"profit-label"),["Loop profit · est.","Profit / t · est.","Trip profit · est.","Trip profit · est."]);
assert.deepEqual(texts(get("routes"),"profit-value"),["16,500,000 Cr","13,371 Cr","8,250,000 Cr","8,250,000 Cr"]);
assert.deepEqual(texts(get("routes"),"place-label"),["FROM","TO","FROM","TO"]);
assert.deepEqual(texts(get("routes"),"place-system"),["Example A","Example B","Example B","Example A"]);
assert.deepEqual(texts(get("routes"),"place-station"),["Industrial port","Refinery port","Refinery port","Industrial port"]);
assert.deepEqual(texts(get("orders"),"progress-percent"),["60%","83.33%"]);
const mission={...fixture.mission,total:1,orders:[{...fixture.mission.orders[0],progress:{coverageState:"complete",current:30,target:30,percent:100,unit:"INF",met:true}}]};
const route={...fixture.trade.routes[0],loopProfit:-12345,profitPerTon:0,legs:[{...fixture.trade.routes[0].legs[0],tripProfit:null,buyPrice:0,sellPrice:null}]};
const trade={...fixture.trade,routes:[route]};
draw({...fixture,mission,trade});assert.equal(get("orderCount").textContent,"1 ORDER");
assert.deepEqual(texts(get("orders"),"progress-amount"),["30 / 30 INF"]);
assert.deepEqual(texts(get("orders"),"progress-percent"),["100%"]);
assert.deepEqual(texts(get("orders"),"progress-met"),["TARGET MET"]);
assert.deepEqual(texts(get("routes"),"profit-value"),["-12,345 Cr","0 Cr"]);
assert.deepEqual(texts(get("routes"),"loss"),["-12,345 Cr"]);
assert.deepEqual(texts(get("routes"),"quote-value"),["0 Cr/t","— Cr/t"]);
draw({...fixture,mission:{...mission,orders:[{...mission.orders[0],progress:{...mission.orders[0].progress,coverageState:"partial",recordedSubtotal:2}}]}});
assert.deepEqual(texts(get("orders"),"progress-coverage"),["INCOMPLETE PROGRESS"]);
assert.equal(find(get("orders"),"progress-figures").length,0);
assert.equal(find(get("orders"),"progress-met").length,0);
draw({...fixture,mission:{...mission,state:"STALE / UNVERIFIED"},trade:{...trade,state:"STALE / UNVERIFIED"}});
assert.equal(find(get("orders"),"progress-figures").length,0);
assert.equal(find(get("routes"),"profit-row").length,0);
assert.equal(find(get("routes"),"quote-row").length,0);
assert.match(get("tradeNote").textContent,/current state unverified/);
assert.deepEqual(texts(get("routes"),"place-label"),["FROM","TO"]);
draw({schema:1,connected:false,mission:{...mission,total:null,state:"SAVED / UNVERIFIED"}});
assert.equal(get("orderCount").textContent,"— ORDERS");
assert.equal(find(get("orders"),"progress-figures").length,0);
draw({...fixture,trade:{...trade,total:null,state:"STALE / UNVERIFIED"}});
assert.equal(get("routeCount").textContent,"— ROUTES");
draw({schema:1,connected:false});assert.equal(get("orders").children.length,0);assert.equal(get("routes").children.length,0);
""")
    check("scout-intel-showcase.html",r"""
const fixture=window.scoutIntelFixture, draw=f=>renderScoutIntel(f);
assert.deepEqual(texts(get("jobs"),"job-claim"),["Your claim"]);
assert.deepEqual(texts(get("jobs"),"job-status"),["Priority","Open"]);
assert.deepEqual(texts(get("jobs"),"job-bonus"),["Priority observation"]);
assert.deepEqual(texts(get("jobs"),"reward"),["8M Cr","4M Cr"]);
assert.deepEqual(texts(get("jobs"),"job-provenance"),["Last scout 2026-12-14 10:00:00 UTC"]);
assert.deepEqual(texts(get("nearby"),"distance"),["4.27 LY","12.8 LY"]);
assert.deepEqual(texts(get("nearby"),"job-reward"),["4M Cr","8M Cr"]);
assert.equal(get("population").textContent,"2,900,000,000");
const local={...fixture.localIntel,population:0,government:"democracy",controllingFaction:"custom LowerCase Name",factions:[{name:"custom LowerCase Name",influence:0,state:"civil_liberty"}]};
draw({...fixture,localIntel:local});assert.equal(get("population").textContent,"0");
assert.equal(get("controller").textContent,"custom LowerCase Name");
assert.equal(get("government").textContent,"Democracy");assert.deepEqual(texts(get("factions"),"detail"),["Civil Liberty"]);
draw({...fixture,scoutBoard:{...fixture.scoutBoard,state:"STALE / UNVERIFIED"},scoutNearby:{...fixture.scoutNearby,state:"STALE / UNVERIFIED"}});
assert.equal(get("available").textContent,"—");
assert.deepEqual(texts(get("jobs"),"reward"),["—","—"]);
assert.deepEqual(texts(get("nearby"),"distance"),["—","—"]);
for(const key of ["jobs","nearby"])for(const cls of ["job-claim","job-status","job-reward","job-bonus"])assert.deepEqual(texts(get(key),cls),[]);
assert.match(get("boardNote").textContent,/availability and rewards unverified/);
draw({schema:1,connected:false});
for(const key of ["jobs","nearby","factions"])assert.equal(get(key).children.length,0);
assert.equal(get("population").textContent,"—");
""")
    print("Operations and Scout display layout: directional endpoints, estimate units, singular counts, signs/zero/unknown, source dates, names and stale/offline clearing passed.")

if __name__=="__main__":
    run()
