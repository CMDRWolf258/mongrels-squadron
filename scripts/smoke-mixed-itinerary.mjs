import assert from 'node:assert/strict';
import '../js/logistics-route-planner.js';
import '../js/multi-commodity-operation.js';
import '../js/mixed-pickup-itinerary.js';
const {plan,positions,optimize,pickupBrief}=globalThis.MongrelMixedPickupItinerary;
const g=(x,y=0,z=0,address='')=>({x,y,z,address,source:'spansh'});
const item=(id,tons,price=10,priority='normal',geometry=null)=>({rowId:id,commodity:id,tons,supply:tons,price,priority,geometry});
const supplier=(id,system,items)=>({id,system,station:id+' Depot',items,tons:items.reduce((n,i)=>n+i.tons,0)});
const proposal=(suppliers,unallocated=0)=>({suppliers,unallocated,assigned:suppliers.reduce((n,s)=>n+s.tons,0),cost:suppliers.flatMap(s=>s.items).reduce((n,i)=>n+BigInt(i.tons)*BigInt(i.price),0n)});
const hub={name:'Hub',x:'0',y:'0',z:'0'};
const p=proposal([supplier('a','A',[item('Steel',600,90,'high',g(10))]),supplier('b','B',[item('Titanium',400,80,'normal',g(11))])],60);
let r=plan(p,1000,hub,'loads');
assert.equal(r.error,undefined);assert.equal(r.geometry,true);assert.equal(r.total,1000);assert.equal(r.unallocated,60);assert.equal(r.cost,86000n);
assert.equal(r.separate.loads,2);assert.equal(r.separate.distance,42);assert.equal(r.combined.loads,1);assert.equal(r.combined.distance,22);assert.equal(r.chosen.visits,2);
assert.deepEqual(r.chosen.batches[0].stops.flatMap(s=>s.items.map(i=>[i.id,i.tons])),[['Steel',600],['Titanium',400]]);
assert.equal(r.chosen.batches[0].first,1);assert.equal(r.chosen.batches[0].last,1);
const brief=pickupBrief(r,r.chosen.batches[0]);
assert.equal(brief.version,2);assert.equal(brief.stageTotal,1000);assert.equal(brief.loads,1);
assert.equal(brief.destination,'Hub');assert.equal(brief.origin,'a Depot / A');
assert.deepEqual(brief.pickup.stops.map(s=>[s.station,s.system,s.rows]),[['a Depot','A',[{commodity:'Steel',tons:600}]],['b Depot','B',[{commodity:'Titanium',tons:400}]]]);
assert.deepEqual(brief.firstLoad,brief.rows);assert.equal(brief.pickup.ordered,true);
assert.equal(pickupBrief(r,{...r.chosen.batches[0]}),null);
assert.equal(plan(p,1000,{name:'A'},'loads').chosen.distance,2);
assert.equal(plan(p,1000,{name:'A',x:0,y:0,z:0},'loads').geometry,false);
assert.match(plan(p,1000,{name:'Unknown'},'distance').geometryReason,/coordinates/);
assert.ok(plan(p,1000,{name:''},'loads').error);
assert.ok(plan(p,0,hub,'loads').error);
assert.ok(plan({...p,cost:0n},1000,hub,'loads').error);
assert.ok(plan(proposal([p.suppliers[0],p.suppliers[0]]),1000,hub,'loads').error);
const noGeom=proposal([supplier('a','A',[item('Steel',600)]),supplier('b','B',[item('Titanium',400)])]);
r=plan(noGeom,1000,hub,'distance');
assert.equal(r.geometry,false);assert.equal(r.chosen.distance,null);assert.equal(r.chosen.loads,1);
assert.match(r.geometryReason,/Missing reliable system coordinates/);
assert.equal(pickupBrief(r,r.chosen.batches[0]).pickup.ordered,false);
// A known location for the same physical system can supply a complete triple.
const shared=proposal([supplier('a','A',[item('Steel',600,90,'normal',g(10)),item('Gold',300)]),supplier('b','B',[item('Titanium',400)])]);
const evidence=positions([...shared.suppliers,supplier('other','B',[item('Gold',1,1,'normal',g(11))])]);
assert.ok(plan(shared,1000,hub,'loads',evidence).geometry);
const conflict=positions([...shared.suppliers,supplier('other','B',[item('Gold',1,1,'normal',g(11))]),supplier('x','B',[item('Copper',1,1,'normal',g(13))])]);
assert.match(plan(shared,1000,hub,'loads',conflict).geometryReason,/Conflicting system coordinates/);
const ambiguous=proposal([supplier('a','A',[item('Steel',600,90,'normal',g(10,0,0,'same'))]),supplier('b','B',[item('Gold',400,80,'normal',g(11,0,0,'same'))])]);
assert.match(plan(ambiguous,1000,hub,'loads').geometryReason,/Ambiguous system identity/);
const cases=[
  proposal([supplier('a','A',[item('Steel',1200,90,'high',g(10)),item('Gold',500,30,'low',g(10))]),supplier('b','B',[item('Titanium',600,80,'normal',g(13))])]),
  proposal([supplier('a','A',[item('Steel',800,90,'high',g(10)),item('Gold',500,30,'low',g(10))]),supplier('b','B',[item('Steel',300,80,'normal',g(-13)),item('Copper',1400,20,'high',g(-13))])])
];
function verify(p,hold,r){
  assert.ok(!r.error,r.error);
  for(const method of [r.separate,r.combined,r.chosen]){
    assert.equal(method.tons,p.assigned);
    const expected=new Map(p.suppliers.flatMap(s=>s.items.map(i=>[s.id+'|'+i.rowId,i.tons]))),actual=new Map();
    let loads=0,visits=0,cost=0n,distance=0;
    for(const b of method.batches){
      assert.ok(b.repeat>=1&&b.tons>=1&&b.tons<=hold);
      assert.equal(b.first,loads+1);loads+=b.repeat;assert.equal(b.last,loads);
      assert.equal(b.stops.reduce((n,s)=>n+s.tons,0),b.tons);
      assert.equal(new Set(b.stops.map(s=>s.id)).size,b.stops.length);
      visits+=b.repeat*b.stops.length;
      if(b.distance!==null)distance+=b.distance*b.repeat;
      for(const s of b.stops){
        assert.equal(s.items.reduce((n,i)=>n+i.tons,0),s.tons);
        for(const i of s.items){
          const k=s.id+'|'+i.id,tons=b.repeat*i.tons;assert.ok(tons>0);
          actual.set(k,(actual.get(k)||0)+tons);cost+=BigInt(tons)*BigInt(i.price);
        }
      }
    }
    assert.deepEqual(actual,expected);assert.equal(cost,p.cost);assert.equal(loads,method.loads);assert.equal(visits,method.visits);
    if(r.geometry)assert.ok(Math.abs(distance-method.distance)<1e-8);else assert.equal(method.distance,null);
  }
  assert.equal(r.combined.loads,Math.ceil(p.assigned/hold));
  if(r.priority==='loads')assert.ok(r.chosen.loads<=r.separate.loads);
  if(r.priority==='distance'&&r.geometry)assert.ok(r.chosen.distance<=r.separate.distance+1e-8);
}
for(const p of cases)for(const priority of ['loads','distance'])verify(p,1000,plan(p,1000,hub,priority));
let count=0;
for(let a=1;a<=5;a++)for(let b=1;b<=5;b++)for(let c=1;c<=5;c++)for(let hold=1;hold<=6;hold++){
  const p=proposal([supplier('a','A',[item('Steel',a,11,'high',g(10)),item('Gold',b,7,'low',g(10))]),supplier('b','B',[item('Steel',c,12,'normal',g(-5))])]);
  for(const priority of ['loads','distance']){verify(p,hold,plan(p,hold,hub,priority));count++;}
}
const huge=proposal([supplier('big','Big',[item('Steel',128000000,2000000000,'high',g(10))])]);
r=plan(huge,1,hub,'loads');verify(huge,1,r);assert.equal(r.chosen.loads,128000000);assert.equal(r.chosen.batches.length,1);
const repeat=pickupBrief(r,r.chosen.batches[0]);assert.equal(repeat.stageTotal,1);assert.equal(repeat.pickup.last,128000000);assert.equal(repeat.loads,1);
const many=proposal(Array.from({length:100},(_,i)=>supplier('s'+i,'System '+i,[item('Steel',1,10,'normal',g(i+1))])));
r=plan(many,100,hub,'loads');verify(many,100,r);assert.equal(r.chosen.loads,1);assert.equal(r.chosen.visits,100);
assert.equal(pickupBrief(r,r.chosen.batches[0]).pickup.stops.length,100);
assert.equal(pickupBrief({...r,hubName:'https://example.com'},r.chosen.batches[0]),null);
assert.ok(plan(proposal([...many.suppliers,supplier('extra','Extra',[item('Steel',1)])]),100,hub,'loads').error);
const points=[{id:'a',point:g(9,0)},{id:'b',point:g(1,9)},{id:'c',point:g(9,9)},{id:'d',point:g(1,0)}];
const origin=g(0);const d=stops=>[origin,...stops.map(s=>s.point),origin].slice(1).reduce((n,p,i)=>n+Math.hypot(p.x-[origin,...stops.map(s=>s.point)][i].x,p.y-[origin,...stops.map(s=>s.point)][i].y),0);
assert.ok(d(optimize(origin,points))<=d(points));
console.log('Mixed pickup itineraries: '+count+' capacity/route cases, exact per-market commodity and credit conservation, 100-station and 128-million-load compression, geometry and conflict gates passed.');
