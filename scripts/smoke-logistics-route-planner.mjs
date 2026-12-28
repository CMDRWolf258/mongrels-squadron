import assert from 'node:assert/strict';
import '../js/logistics-route-planner.js';
const {observationGeometry,systemGeometry,compare}=globalThis.MongrelLogisticsRoutes;
const observed={systemX:0,systemY:0,systemZ:0,systemCoordsSource:'spansh',systemAddress:'10'};
assert.deepEqual(observationGeometry(observed),{x:0,y:0,z:0,source:'spansh',address:'10'});
for(const bad of [{systemCoordsSource:null},{systemX:null},{systemY:''},{systemZ:Infinity},{systemX:false}]){
  assert.equal(observationGeometry({...observed,...bad}),null);
}
const row=(id,x,tons,extra={})=>({id,station:'Port '+id,system:'System '+id,tons,geometry:{x,y:0,z:0,source:'spansh',address:id},...extra});
const sample=[row('A',0,2500),row('B',10,600),row('C',20,400)];
const check=(plan,rows)=>{
  assert.ok(!plan.error,plan.error);
  for(const c of plan.choices)for(const p of [c.shuttle,c.combined,c.chosen]){
    const delivered=new Map();
    let count=0,tons=0,distance=0;
    for(const b of p.batches){
      assert.ok(b.tons>0&&b.tons<=plan.hold);assert.ok(b.repeat>=1);
      assert.equal(b.tons,b.stops.reduce((n,s)=>n+s.tons,0));
      count+=b.repeat;tons+=b.tons*b.repeat;distance+=b.distance*b.repeat;
      for(const s of b.stops)delivered.set(s.id,(delivered.get(s.id)||0)+s.tons*b.repeat);
    }
    assert.equal(count,p.loads);assert.equal(tons,plan.total);assert.equal(p.tons,plan.total);assert.equal(distance,p.distance);
    for(const row of rows)assert.equal(delivered.get(row.id),row.tons);
  }
};
let p=compare(sample,1000,'loads');check(p,sample);
assert.equal(p.choices[0].chosen.loads,4);
assert.equal(p.choices[0].shuttle.loads,5);
assert.equal(p.choices[0].combined.loads,4);
assert.equal(p.choices[0].hub.name,'System A');
assert.equal(p.choices[0].combined.batches[0].repeat,2);
p=compare(sample,1000,'carrier',{name:'Destination',x:'40',y:'0',z:'0'});
check(p,sample);assert.equal(p.choices[0].hub.name,'Destination');assert.equal(p.choices[0].carrierLy,0);
assert.ok(compare(sample,1000,'carrier').error);
assert.ok(compare(sample,0).error);
assert.ok(compare(sample,1000,'haul',{name:'unknown'}).error);
assert.ok(compare(sample,1000,'haul',{name:'System A',x:'2',y:'0',z:'0'}).error);
assert.ok(compare(sample,1000,'haul',{name:'New',x:'0',y:'0',z:'0'}).error);
assert.equal(compare(sample,1000,'haul',{name:'System A'}).destination.name,'System A');
assert.equal(compare(sample,1000,'haul',{}, {name:'Extra',x:5,y:0,z:0}).choices.length,4);
assert.ok(systemGeometry([sample[0],row('B',0,1)]).error);
assert.ok(systemGeometry([sample[0],row('B',5,1,{system:'System A'})]).error);
assert.ok(systemGeometry([sample[0],row('B',5,1,{geometry:null})]).error);
assert.ok(systemGeometry([sample[0],sample[0]]).error);
assert.ok(systemGeometry(Array.from({length:21},(_,i)=>row(String(i),i,1))).error);
assert.equal(compare([row('A',0,128000000)],1).choices[0].chosen.batches.length,1);
let cases=0;
for(let a=1;a<=8;a++)for(let b=1;b<=8;b++)for(let c=1;c<=8;c++)for(let hold=1;hold<=7;hold++){
  const rows=[row('1',0,a),row('2',7,b),row('3',15,c)];
  const haul=compare(rows,hold,'haul'),loads=compare(rows,hold,'loads');check(haul,rows);check(loads,rows);
  for(const h of haul.choices){assert.ok(h.chosen.distance<=h.shuttle.distance&&h.chosen.distance<=h.combined.distance);assert.equal(h.combined.loads,Math.ceil(haul.total/hold));}
  assert.equal(loads.choices[0].chosen.loads,Math.ceil(loads.total/hold));
  cases++;
}
console.log('Logistics routes: '+cases+' cargo/hold combinations, atomic coordinates, candidate hubs and bounded large-count circuits passed.');
