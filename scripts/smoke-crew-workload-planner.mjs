import assert from 'node:assert/strict';
import '../js/crew-workload-planner.js';
const {allocate,commander,normalizeSource}=globalThis.MongrelCrewPlanner;
const crew=[{name:'Wolf',ship:'Albatross',capacity:1234,maxLoads:3},{name:'Wingmate',ship:'Type-8',capacity:395,maxLoads:3}];
const rounds=allocate(3000,crew);
assert.deepEqual([rounds.assigned,rounds.unallocated,rounds.loads,rounds.rounds],[3000,0,4,2]);
assert.deepEqual(rounds.assignments.map(r=>[r.tons,r.loads,r.lastLoad]),[[2468,2,1234],[532,2,137]]);
const loads=allocate(3000,crew,'loads');
assert.deepEqual([loads.loads,loads.rounds,loads.assignments[0].lastLoad,loads.assignments[1].loads],[3,3,532,0]);
const short=allocate(7000,crew.map(row=>({...row,maxLoads:2})));
assert.deepEqual([short.assigned,short.unallocated,short.loads,short.rounds],[3258,3742,4,2]);
assert.equal(allocate(100,[]).unallocated,100);
assert.equal(allocate(100,crew).loads,1);
assert.equal(allocate(0,crew),null);
assert.equal(allocate('1.2',crew),null);
assert.equal(allocate(1,[crew[0],{...crew[0],name:' WOLF '}]),null);
assert.equal(commander({...crew[0],maxLoads:0}),null);
assert.equal(commander({...crew[0],capacity:-1}),null);
assert.equal(allocate(128000001,crew),null);
assert.equal(allocate(128000000,[{name:'Test',capacity:100000,maxLoads:10000}]).loads,1280);
assert.equal(normalizeSource({kind:'wing',stage:'carrier_loading',target:2,title:'Invalid'}),null);
assert.equal(normalizeSource({kind:'staging',stage:'destination_delivery',target:500,title:'Final delivery'}).target,500);
assert.equal(normalizeSource({kind:'staging',stage:'carrier_refuel',target:500,title:'Invalid stage'}),null);
assert.equal(normalizeSource({kind:'trades',stage:'acquisition',target:3000,title:'Invalid'}),null);
assert.equal(normalizeSource({kind:'carriers',stage:'carrier_loading',target:3000,title:'Carrier loading'}).target,3000);
assert.equal(normalizeSource({kind:'wing',stage:'acquisition',target:0,title:'Invalid'}),null);
assert.equal(normalizeSource({kind:'colonization',stage:'construction_delivery',target:100,title:'Steel delivery'}).stage,'construction_delivery');
// Exhaustively compare against all bounded load-count combinations for small heterogeneous crews.
let comparisons=0;
for(let a=1;a<=4;a++)for(let b=1;b<=4;b++)for(let c=1;c<=3;c++){
  const rows=[{name:'A',capacity:a,maxLoads:2},{name:'B',capacity:b,maxLoads:3},{name:'C',capacity:c,maxLoads:1}];
  for(let target=1;target<=2*a+3*b+c+2;target++){
    const goal=Math.min(target,2*a+3*b+c),possible=[];
    for(let x=0;x<=2;x++)for(let y=0;y<=3;y++)for(let z=0;z<=1;z++)if(a*x+b*y+c*z>=goal)possible.push({loads:x+y+z,rounds:Math.max(x,y,z)});
    const minRounds=Math.min(...possible.map(p=>p.rounds)),minLoads=Math.min(...possible.map(p=>p.loads));
    for(const mode of ['rounds','loads']){
      const p=allocate(target,rows,mode);
      assert.equal(p.assigned,goal);
      assert.equal(p.assigned+p.unallocated,target);
      assert.equal(p.assignments.reduce((sum,r)=>sum+r.tons,0),goal);
      if(mode==='rounds'){assert.equal(p.rounds,minRounds);assert.equal(p.loads,Math.min(...possible.filter(q=>q.rounds===minRounds).map(q=>q.loads)));}
      else assert.equal(p.loads,minLoads);
      for(const r of p.assignments){assert.ok(r.loads<=r.maxLoads&&r.tons<=r.capacity*r.loads);assert.ok(r.tons===0?r.lastLoad===0:r.lastLoad>0&&r.lastLoad<=r.capacity);}
      comparisons++;
    }
  }
}
console.log('Crew workload planner passed: exact tonnage, bounded availability, strategy optima ('+comparisons+' exhaustive comparisons), source boundaries.');
