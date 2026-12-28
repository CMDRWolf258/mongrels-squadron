import assert from 'node:assert/strict';
import '../js/commodity-sourcing.js';
const {prepare,allocate,validPayload}=globalThis.MongrelCommoditySourcing;
const now=Date.parse('2026-12-28T12:00:00Z');
const query={commodity:'Gold',direction:'buy',referenceSystem:'Diaba',radiusLimited:true,rareCommodity:false,rareSourceSearch:false,minPad:0,minVolume:1,price:0,radiusLy:100,maxAgeMinutes:60,limit:100};
const row=(id,supply,price,distance,minutes=5,extra={})=>({marketId:String(id),commodity:'Gold',stationName:'Port '+id,stationType:'Orbis Starport',systemName:'System '+id,carrier:false,qualifies:true,maxLandingPadSize:3,supply,buyPrice:price,distanceLy:distance,distanceFromSystem:'Diaba',observedAt:new Date(now-minutes*60000).toISOString(),source:'Synthetic',...extra});
const payload=results=>({ok:true,query,fetchedAt:new Date(now).toISOString(),results});
const rows=[row(1,800,100,10),row(2,3000,120,20),row(3,1000,110,3),row(1,5000,1,10,20),row(4,10000,1,2,70),row(5,10000,1,2,1,{maxLandingPadSize:2}),row(6,10000,1,2,1,{carrier:true}),row(7,10000,1,null),row(8,10000,1,0)];
const prepared=prepare(payload(rows),3,now);
assert.equal(prepared.candidates.length,3);assert.equal(prepared.duplicateRows,1);
const c=prepared.candidates;
const a=allocate(c,2500,1234,'price');
assert.deepEqual([a.assigned,a.remaining,a.cost,a.markets,a.minLoads,a.stationPickups],[2500,0,274000n,3,3,3]);
assert.deepEqual(a.purchases.map(r=>r.tons),[800,1000,700]);
assert.deepEqual(allocate(c,2500,1234,'markets').purchases.map(r=>[r.id,r.tons]),[['2',2500]]);
assert.deepEqual(allocate(c,1500,1234,'distance').purchases.map(r=>[r.id,r.tons]),[['3',1000],['1',500]]);
assert.equal(allocate(c,6000,1234).remaining,1200);
assert.equal(allocate([],100,100).remaining,100);
assert.equal(allocate(c,0,100),null);
assert.equal(allocate([c[0],c[0]],100,100),null);
assert.equal(allocate(c,100,null).minLoads,null);
assert.equal(prepare(payload(rows),3,now+61*60000).candidates.length,0);
assert.equal(prepare(payload([row(1,200,100,10,10),row(1,0,100,10,5)]),3,now).candidates.length,0);
assert.equal(prepare(payload([row(1,200,100,10),row(1,201,100,10)]),3,now).candidates.length,0);
assert.equal(prepare(payload([row(1,200,100,10),row(2,200,100,10,5,{stationName:'Port 1',systemName:'System 1'})]),3,now).candidates.length,0);
assert.equal(prepare(payload([row(1,200,100,10,5,{commodity:'Silver'})]),3,now).candidates.length,0);
assert.equal(prepare(payload([row(1,200,100,10,5,{distanceFromSystem:'Other'})]),3,now).candidates.length,0);
assert.equal(prepare(payload([row(1,200,100,10,-2)]),3,now).candidates.length,0);
assert.equal(prepare(payload([row(1,200,100,10,5,{stationType:''})]),3,now).candidates.length,0);
assert.equal(prepare({...payload(rows),query:{...query,minPad:3}},1,now).candidates.length,3);
assert.equal(validPayload({...payload(rows),query:{...query,rareSourceSearch:true}},now),false);
assert.equal(validPayload({...payload(rows),query:{...query,direction:'sell'}},now),false);
assert.equal(allocate([{...c[0],supply:128000000,price:2000000000}],128000000,100000).cost,256000000000000000n);
// Verify cheapest feasible allocation and fewest unique markets over a bounded exhaustive domain.
let comparisons=0;
for(let s1=1;s1<=4;s1++)for(let s2=1;s2<=4;s2++)for(let s3=1;s3<=3;s3++){
  const stations=[{...c[0],supply:s1},{...c[1],supply:s2},{...c[2],supply:s3}];
  for(let t=1;t<=s1+s2+s3+1;t++){
    const goal=Math.min(t,s1+s2+s3),options=[];
    for(let x=0;x<=s1;x++)for(let y=0;y<=s2;y++)for(let z=0;z<=s3;z++)if(x+y+z===goal)options.push({cost:x*100+y*120+z*110,markets:Number(x>0)+Number(y>0)+Number(z>0)});
    const price=allocate(stations,t,2,'price'),markets=allocate(stations,t,2,'markets');
    assert.equal(price.cost,BigInt(Math.min(...options.map(o=>o.cost))));
    assert.equal(markets.markets,Math.min(...options.map(o=>o.markets)));
    for(const plan of [price,markets]){assert.equal(plan.assigned+plan.remaining,t);assert.ok(plan.purchases.every(r=>r.tons<=r.supply));}
    comparisons++;
  }
}
console.log('Commodity sourcing passed: deduplicated market evidence, age/pad/distance, partial stock, exact credit estimates, '+comparisons+' exhaustive price and market-count scenarios.');
