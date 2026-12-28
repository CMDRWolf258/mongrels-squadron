import assert from 'node:assert/strict';
import '../js/carrier-staging.js';
const {calculate,normalizeBoard,normalizeSourcing,sourceLink,decodeSource}=globalThis.MongrelCarrierStaging;
const raw={target:10000,originStock:4000,aboard:1000,destinationStock:500,delivered:1500,free:3000,desired:'',phase:'origin',access:true,departure:true,finalAccess:false};
let p=calculate(raw);
assert.deepEqual([p.toAcquire,p.toLoad,p.carrierNeed,p.finalNeed,p.lift,p.later,p.loadNow,p.departureReview],[3000,7000,8000,8500,4000,4000,3000,false]);
assert.equal(calculate({...raw,free:''}).lift,null);
assert.equal(calculate({...raw,access:false}).loadNow,0);
assert.equal(calculate({...raw,desired:2000}).loadNow,1000);
assert.ok(calculate({...raw,desired:5000}).error);
assert.ok(calculate({...raw,desired:900}).error);
assert.ok(calculate({...raw,aboard:''}).error);
assert.ok(calculate({...raw,delivered:9999}).error);
p=calculate({...raw,originStock:1000,aboard:4000,free:0});
assert.equal(p.departureReview,true);
assert.equal(calculate({...raw,originStock:1000,aboard:4000,free:0,departure:false}).departureReview,false);
assert.equal(calculate({...raw,phase:'transit'}).unloadNow,0);
assert.equal(calculate({...raw,phase:'destination'}).unloadNow,1000);
assert.equal(calculate({...raw,phase:'destination',access:false}).unloadNow,0);
assert.equal(calculate({...raw,finalAccess:true}).deliverNow,500);
assert.equal(calculate({...raw,phase:'unknown'}).lift,null);
assert.equal(calculate({...raw,phase:'destination',aboard:0,destinationStock:1500,finalAccess:true}).toAcquire,3000);
assert.equal(normalizeBoard({carrier:'Carrier',commodity:'Steel',activity:'loading',remaining:3000}).remaining,3000);
assert.equal(normalizeBoard({carrier:'Carrier',commodity:'Steel',activity:'refuel_tritium',remaining:3000}),null);
assert.equal(normalizeBoard({carrier:'Carrier',commodity:'Steel',activity:'unloading',remaining:0}).remaining,null);
const proposal={v:1,commodity:'Steel',reference:'Diaba',fetchedAt:'2026-12-28T00:00:00Z',maxAge:60,target:5000,proposed:4000,short:1000,partial:true,markets:[
  {id:'1',system:'A',station:'Port A',tons:1000,observedAt:'2026-12-28T00:00:00Z'},
  {id:'2',system:'B',station:'Port B',tons:3000,observedAt:'2026-12-28T00:00:00Z'}]};
assert.deepEqual(decodeSource(sourceLink(proposal).split('#').slice(1).map(x=>'#'+x)[0]),normalizeSourcing(proposal));
assert.equal(normalizeSourcing({...proposal,proposed:3000}),null);
assert.equal(normalizeSourcing({...proposal,markets:[proposal.markets[0],{...proposal.markets[1],id:'1'}]}),null);
assert.equal(decodeSource('#carrier-staging=%ZZ'),null);
assert.equal(decodeSource('#carrier-staging='+('x'.repeat(19000))),null);
const suggestion={hub:'A',haulLy:42.25,loads:4,method:'Combined residual pickups',carrierLy:10,destination:'B',plannedTons:4000};
assert.deepEqual(normalizeSourcing({...proposal,suggestion}).suggestion,suggestion);
assert.deepEqual(decodeSource(sourceLink({...proposal,suggestion}).split('#').slice(1).map(x=>'#'+x)[0]),normalizeSourcing({...proposal,suggestion}));
for(const invalid of [{loads:0},{haulLy:-1},{plannedTons:1},{carrierLy:Infinity},{method:'unsupported'}]){
  assert.deepEqual(normalizeSourcing({...proposal,suggestion:{...suggestion,...invalid}}),normalizeSourcing(proposal));
}
let cases=0;
// Exhaustive small custody combinations; each physical move preserves acquired/delivered total.
for(let target=1;target<=9;target++)for(let origin=0;origin<=target;origin++)for(let aboard=0;aboard<=target-origin;aboard++)
for(let staged=0;staged<=target-origin-aboard;staged++)for(let delivered=0;delivered<=target-origin-aboard-staged;delivered++)for(let free=0;free<=4;free++){
 const x={target,originStock:origin,aboard,destinationStock:staged,delivered,free,phase:'origin',access:true,departure:true,finalAccess:true};
 const a=calculate(x);assert.ok(!a.error);
 assert.equal(a.toAcquire+origin+aboard+staged+delivered,target);
 assert.equal(a.lift+a.later,a.carrierNeed);assert.ok(a.loadNow<=origin&&a.loadNow<=free&&a.loadNow<=a.toLoadThisLift);
 const moved=calculate({...x,originStock:origin-a.loadNow,aboard:aboard+a.loadNow,free:free-a.loadNow});
 assert.equal(moved.toAcquire,a.toAcquire);assert.equal(moved.toLoad,a.toLoad-a.loadNow);assert.equal(moved.lift,a.lift);
 const unload=calculate({...x,phase:'destination'});assert.equal(unload.unloadNow,aboard);
 const arrived=calculate({...x,phase:'destination',aboard:0,destinationStock:staged+aboard});
 assert.equal(arrived.toAcquire,a.toAcquire);assert.equal(arrived.carrierNeed,a.carrierNeed-aboard);
 const done=calculate({...x,phase:'destination',destinationStock:0,delivered:delivered+staged});
 assert.equal(done.toAcquire,a.toAcquire);assert.equal(done.finalNeed,a.finalNeed-staged);
 cases++;
}
console.log('Carrier staging passed: conserved cargo across movements, lift and readiness bounds, distinct board/sourcing contexts, '+cases+' exhaustive custody cases.');
