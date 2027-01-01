import assert from 'node:assert/strict';
import '../js/commodity-sourcing.js';
import '../js/multi-commodity-operation.js';
import '../js/mixed-supplier-planner.js';
const {context,queryFor,readSearch,compare}=globalThis.MongrelMixedSuppliers;
const {calculate}=globalThis.MongrelMultiCommodityOperation;
const raw={mode:'direct',title:'Supply',origin:'Depot',destination:'Receiver',phase:'unknown',strategy:'ready',confirmed:true,near:'Diaba',pad:'3'};
const row=(commodity,target,marketAllowed=true,origin=0)=>({commodity,target,origin,aboard:0,staged:0,delivered:0,priority:'normal',marketAllowed});
const plan=calculate(raw,[row('Steel',700,true,100),row('Titanium',400),row('Gold',500,false)]);
const ctx=context(raw,plan,'1000',false,'100','1440');
assert.deepEqual(ctx.rows.map(r=>[r.commodity,r.target]),[['Steel',600],['Titanium',400]]);
assert.equal(ctx.excluded,500);
assert.ok(context({...raw,confirmed:false},plan,1000,false,100,1440).error);
assert.ok(context(raw,plan,'',false,100,1440).error);
assert.ok(context(raw,plan,1000,true,100,1440).error);
assert.ok(context(raw,calculate(raw,[row('Drones',1),row('Limpets',2)]),1000,false,100,1440).error);
const now=Date.parse('2027-01-01T16:00:00.000Z'),stamp=new Date(now-300000).toISOString();
const market=(commodity,id,station,supply,price,extra={})=>({commodity,marketId:id,stationName:station,systemName:'Test System',stationType:'Orbis Starport',carrier:false,qualifies:true,maxLandingPadSize:3,supply,buyPrice:price,distanceLy:12,distanceFromSystem:'Diaba',observedAt:stamp,source:'synthetic',...extra});
const payload=(c,r,results,extra={})=>({ok:true,query:{...queryFor(c,r),radiusLimited:true,rareCommodity:false,rareSourceSearch:false},fetchedAt:new Date(now).toISOString(),results,...extra});
const results=new Map([
  ['steel',{payload:payload(ctx,ctx.rows[0],[market('Steel','a','Steel Depot',1000,90),market('Steel','c','Both Depot',1000,100)])}],
  ['titanium',{payload:payload(ctx,ctx.rows[1],[market('Titanium','b','Titanium Depot',1000,80),market('Titanium','c','Both Depot',1000,100)])}]
]);
let r=compare(ctx,results,now);
assert.equal(r.cheapest.cost,86000n);assert.equal(r.consolidated.cost,100000n);
assert.equal(r.cheapest.suppliers.length,2);assert.equal(r.consolidated.suppliers.length,1);
assert.equal(r.cheapest.loads,2);assert.equal(r.consolidated.loads,1);
assert.equal(r.consolidated.assigned,1000);assert.equal(r.consolidated.unallocated,0);assert.ok(r.improved);
assert.deepEqual(r.consolidated.suppliers[0].items.map(i=>[i.commodity,i.tons]),[['Steel',600],['Titanium',400]]);
// Missing/failing/rare coverage cannot imply zero galactic supply.
const half=new Map([['steel',results.get('steel')],['titanium',{error:'Market source unavailable'}]]);
r=compare(ctx,half,now);assert.equal(r.cheapest.assigned,600);assert.equal(r.cheapest.unallocated,400);
assert.equal(r.readings.get('titanium').state,'Market source unavailable');
r=compare(ctx,new Map(),now);assert.equal(r.consolidated.assigned,0);
assert.equal(r.readings.get('steel').state,'Not searched');
const rare=structuredClone(results.get('steel').payload);rare.query.rareCommodity=rare.query.rareSourceSearch=true;rare.query.radiusLimited=false;
assert.match(readSearch(ctx,ctx.rows[0],rare,now).state,/Rare goods/);
const bad=structuredClone(results.get('steel').payload);bad.query.referenceSystem='Wrong';
assert.equal(readSearch(ctx,ctx.rows[0],bad,now).candidates.length,0);
const partial=structuredClone(results.get('steel').payload);partial.partial=true;
assert.ok(readSearch(ctx,ctx.rows[0],partial,now).limited);
assert.equal(compare(ctx,results,now+1440*60000).cheapest.assigned,0); // eligibility rechecked as data ages
// Conflicting IDs for the same named station, or one ID with a different name/pad.
for(const patch of [{stationName:'Other Depot'},{maxLandingPadSize:2},{marketId:'alias'}]){
  const modified=structuredClone(results.get('titanium').payload);Object.assign(modified.results[1],patch);
  const report=compare(ctx,new Map([...results,['titanium',{payload:modified}]]),now);
  assert.ok(report.consolidated.suppliers.length>=2);assert.equal(report.consolidated.assigned,1000);
}
// Newer zero stock invalidates earlier positives; invalid prices, small pads,
// carriers and stale observations cannot contribute to proposed quantities.
const invalid=payload(ctx,ctx.rows[0],[
  market('Steel','x','Invalid',999,1,{carrier:true}),
  market('Steel','y','Small',999,1,{maxLandingPadSize:1}),
  market('Steel','z','Empty',999,1),
  market('Steel','z','Empty',0,1,{observedAt:new Date(now-1000).toISOString()}),
  market('Steel','v','Old',999,1,{observedAt:new Date(now-1441*60000).toISOString()})
]);
assert.equal(readSearch(ctx,ctx.rows[0],invalid,now).candidates.length,0);
// Exhaustive small stock patterns: exact coverage, stock conservation and
// purchase cost; consolidated alternatives cannot worsen the primary metrics.
let cases=0;
for(let a=0;a<4;a++)for(let b=0;b<4;b++)for(let d=0;d<4;d++)for(let e=0;e<4;e++){
  const c={...ctx,hold:2,rows:[{id:'steel',commodity:'Steel',target:3,priority:'normal'},{id:'titanium',commodity:'Titanium',target:3,priority:'normal'}]};
  const s=new Map([
    ['steel',{payload:payload(c,c.rows[0],[market('Steel','a','A',a,1),market('Steel','b','B',b,2)])}],
    ['titanium',{payload:payload(c,c.rows[1],[market('Titanium','a','A',d,2),market('Titanium','b','B',e,1)])}]
  ]);
  const report=compare(c,s,now);
  const total=Math.min(3,a+b)+Math.min(3,d+e);
  for(const p of [report.cheapest,report.consolidated]){
    assert.equal(p.assigned,total);assert.equal(p.unallocated,6-total);
    assert.equal(p.cost,p.suppliers.flatMap(s=>s.items).reduce((n,i)=>n+BigInt(i.tons)*BigInt(i.price),0n));
    assert.equal(p.loads,p.suppliers.reduce((n,s)=>n+Math.ceil(s.tons/c.hold),0));
    assert.ok(p.suppliers.every(s=>s.items.every(i=>i.tons<=i.supply)));
  }
  assert.ok(report.consolidated.cost>=report.cheapest.cost);
  assert.ok(report.consolidated.suppliers.length<=report.cheapest.suppliers.length);
  cases++;
}
console.log('Combined sourcing: exact credit comparison, shared physical markets, no false coverage, price/pad/freshness/stock gates, '+cases+' allocation cases passed.');
