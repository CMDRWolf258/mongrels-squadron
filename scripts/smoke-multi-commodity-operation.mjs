import assert from 'node:assert/strict';
import '../js/multi-commodity-operation.js';
import '../js/crew-workload-planner.js';
const {normalizeRow,calculate,pack,normalizeDemand,sourceUrl}=globalThis.MongrelMultiCommodityOperation;
const {normalizeSource}=globalThis.MongrelCrewPlanner;
const row=(commodity,target,origin,aboard,staged,delivered,priority='normal',extra={})=>({commodity,target,origin,aboard,staged,delivered,priority,marketAllowed:true,...extra});
const raw={mode:'carrier',title:'Operation',origin:'A / port',destination:'B / port',carrier:'Carrier',phase:'origin',free:1000,desired:'',strategy:'ready',confirmed:true,transferAccess:true,finalAccess:true,departure:true};
const example=[row('Steel',2000,600,200,100,100,'high'),row('Titanium',1500,900,100,0,0,'normal'),row('Aluminium',500,300,0,0,0,'low')];
let p=calculate(raw,example);
assert.deepEqual([p.total,p.missing,p.origin,p.aboard,p.staged,p.delivered,p.lift,p.toLoadThisLift,p.later],[4000,1700,1800,300,100,100,1300,1000,2500]);
// Ready cargo first: Steel 600 and Titanium 400; same free hold across both.
assert.deepEqual(p.rows.map(r=>[r.commodity,r.loadNow,r.later]),[['Steel',600,1000],['Titanium',400,1000],['Aluminium',0,500]]);
assert.equal(p.departureReview,false);
assert.deepEqual(pack(p.stages.loading,1000).batches.map(b=>b.items.map(r=>[r.commodity,r.tons])),[[['Steel',600],['Titanium',400]]]);
assert.equal(pack(p.stages.loading,1000).separate,2);
p=calculate({...raw,strategy:'priority'},example);assert.deepEqual(p.rows.map(r=>r.lift),[1200,100,0]);assert.deepEqual(p.rows.map(r=>r.loadNow),[600,0,0]);
assert.equal(calculate({...raw,confirmed:false},example).lift,null);
assert.equal(calculate({...raw,transferAccess:false},example).stages.loading.reduce((n,r)=>n+r.tons,0),0);
assert.equal(calculate({...raw,phase:'transit'},example).stages.unloading.reduce((n,r)=>n+r.tons,0),0);
assert.equal(calculate({...raw,phase:'destination'},example).stages.unloading.reduce((n,r)=>n+r.tons,0),300);
assert.equal(calculate({...raw,phase:'origin'},example).stages.unloading.reduce((n,r)=>n+r.tons,0),0);
assert.equal(calculate({...raw,desired:300},example).departureReview,true);
assert.equal(calculate({...raw,desired:200},example).error!==undefined,true);
assert.equal(calculate({...raw,free:''},example).lift,null);
assert.ok(calculate({...raw,destination:'',mode:'direct'},example).error);
const direct=[row('Steel',1000,700,0,100,30,'high'),row('Gold',500,300,0,50,50)];
p=calculate({...raw,mode:'direct'},direct);
assert.equal(pack(p.stages.direct,1000).loads,1);assert.equal(pack(p.stages.delivery,1000).total,150);
assert.equal(calculate({...raw,mode:'direct',finalAccess:false},direct).stages.direct.reduce((n,r)=>n+r.tons,0),0);
assert.equal(calculate({...raw,mode:'direct',confirmed:false},direct).stages.direct.reduce((n,r)=>n+r.tons,0),0);
assert.ok(normalizeRow(row('Steel',100,40,40,40,0)).error);
assert.ok(normalizeRow(row('Steel',100,'',0,0,0)).error);
assert.ok(calculate(raw,[row('CMM Composite',100,0,0,0,0),row('cmm-composite',100,0,0,0,0)]).error);
assert.ok(calculate(raw,[row('Steel',100,0,0,0,0,'normal',{sourceDestination:'Different',source:'Board'})]).error);
assert.ok(calculate(raw,Array.from({length:21},(_,i)=>row('item '+i,1,0,0,0,0))).error);
const d=normalizeDemand({kind:'wing',commodity:'Gold',target:2500,destination:'Diaba / Port',snapshot:'Manual'});
assert.equal(d.target,2500);assert.equal(d.destination,'Diaba / Port');assert.equal(d.aboard,undefined);
assert.equal(normalizeDemand({kind:'carriers',commodity:'Gold',target:500,destination:'A'}),null);
const buy=sourceUrl({commodity:'Gold',missing:500,marketAllowed:true},'Diaba',3,1234,true);
assert.match(buy,/operation=1/);assert.match(buy,/minVolume=1/);assert.match(buy,/targetTons=500/);assert.match(buy,/cargoCapacity=1234/);
assert.equal(sourceUrl({commodity:'Gold',missing:500,marketAllowed:false},'Diaba',3,1234,true),null);
assert.equal(sourceUrl({commodity:'Gold',missing:500,marketAllowed:true},'Diaba',3,1234,false),null);
assert.equal(normalizeSource({kind:'operation',stage:'carrier_loading',target:1000,title:'Load'}).target,1000);
assert.equal(normalizeSource({kind:'operation',stage:'carrier_refuel',target:1000,title:'Load'}),null);
const huge=pack([{id:'a',commodity:'Steel',priority:'high',tons:128000000}],1);
assert.equal(huge.batches.length,1);assert.equal(huge.loads,128000000);
let cases=0;
for(let a=1;a<=8;a++)for(let b=1;b<=8;b++)for(let c=1;c<=8;c++)for(let hold=1;hold<=7;hold++){
  const rows=[{id:'a',commodity:'A',priority:'high',tons:a},{id:'b',commodity:'B',priority:'normal',tons:b},{id:'c',commodity:'C',priority:'low',tons:c}];
  const result=pack(rows,hold),got=new Map();
  assert.equal(result.total,a+b+c);assert.equal(result.loads,Math.ceil(result.total/hold));assert.ok(result.separate>=result.loads);
  for(const batch of result.batches){
    assert.ok(batch.tons<=hold);assert.equal(batch.items.reduce((n,x)=>n+x.tons,0),batch.tons);
    for(const item of batch.items)got.set(item.id,(got.get(item.id)||0)+item.tons*batch.repeat);
  }
  assert.deepEqual([...got.values()],[a,b,c]);cases++;
}
let custody=0;
// Verify shared free space, readiness, priority allocation, conservation and
// sequential stage gating across small combinations of all custody fields.
for(let t=1;t<=4;t++)for(let a=0;a<=t;a++)for(let b=0;b<=t-a;b++)for(let s=0;s<=t-a-b;s++)for(let d=0;d<=t-a-b-s;d++)for(let free=0;free<=5;free++)for(const strategy of ['ready','priority']){
  const rows=[row('A',t,a,b,s,d,'high'),row('B',4,2,1,0,0)];
  const plan=calculate({...raw,free,strategy},rows);assert.ok(!plan.error);
  assert.equal(plan.origin+plan.aboard+plan.staged+plan.delivered+plan.missing,plan.total);
  assert.ok(plan.lift<=plan.aboard+free&&plan.lift<=plan.carrierNeed);
  assert.equal(plan.rows.reduce((n,r)=>n+r.lift,0),plan.lift);
  assert.equal(plan.rows.reduce((n,r)=>n+r.later,0),plan.later);
  for(const r of plan.rows){assert.ok(r.loadNow<=r.origin&&r.loadNow<=r.lift-r.aboard);assert.equal(r.later+r.lift,r.carrierNeed);}
  const moved=plan.rows.map(r=>row(r.commodity,r.target,r.origin-r.loadNow,r.aboard+r.loadNow,r.staged,r.delivered,r.priority));
  const next=calculate({...raw,free:free-plan.rows.reduce((n,r)=>n+r.loadNow,0),strategy},moved);
  assert.equal(next.missing,plan.missing);assert.equal(next.remaining,plan.remaining);custody++;
}
console.log('Multi-commodity operations:',cases,'shared-hold packing cases,',custody,'shared carrier/custody cases, demand, purchase and crew boundaries passed.');

// One cross-application envelope from the actual calculator and compressed pack.
const {flightBrief}=globalThis.MongrelMultiCommodityOperation;
const copied=new Date('2026-12-28T12:00:00.000Z');
const handoff={...raw,stage:'loading'};
const loaded=calculate(handoff,example),packing=pack(loaded.stages.loading,1000);
const brief=flightBrief(handoff,loaded,packing,copied);
assert.equal(brief.kind,'mongrel-logistics-flight-brief');
assert.equal(brief.version,1);assert.equal(brief.copiedAt,copied.toISOString());
assert.equal(brief.stageTotal,1000);assert.equal(brief.plannedHold,1000);
assert.deepEqual(brief.firstLoad,[{commodity:'Steel',tons:600},{commodity:'Titanium',tons:400}]);
assert.equal(brief.loads,1);assert.equal(brief.source,'confirmed-local-plan');
assert.ok(!JSON.stringify(brief).includes('sourceDestination'));
assert.equal(flightBrief({...handoff,confirmed:false},loaded,packing,copied),null);
assert.equal(flightBrief({...handoff,stage:'direct'},loaded,packing,copied),null);
assert.equal(flightBrief({...handoff,title:'https://example.com'},loaded,packing,copied),null);
const acquisition={...raw,mode:'direct',stage:'acquisition'};
const aliases=calculate(acquisition,[row('Limpets',10,0,0,0,0),row('Drones',1,0,0,0,0)]);
assert.equal(flightBrief(acquisition,aliases,pack(aliases.stages.acquisition,10),copied),null);
const maxPlan=calculate(acquisition,[row('Steel',128000000,0,0,0,0)]);
const maxBrief=flightBrief(acquisition,maxPlan,pack(maxPlan.stages.acquisition,1),copied);
assert.equal(maxBrief.stageTotal,128000000);assert.equal(maxBrief.loads,128000000);
assert.deepEqual(maxBrief.firstLoad,[{commodity:'Steel',tons:1}]);
const many=calculate(acquisition,Array.from({length:20},(_,i)=>row('Commodity '+i,5,0,0,0,0)));
assert.equal(flightBrief(acquisition,many,pack(many.stages.acquisition,100),copied).rows.length,20);
console.log('Scout flight brief: confirmed stage, exact first load, aliases, size bounds and compressed maximum passed.');

// A portable draft preserves planning data, never old live confirmations.
const {readDraft,writeDraft}=globalThis.MongrelMultiCommodityOperation;
const draftContext={...handoff,near:'Diaba',pad:'3',desired:'1300'};
const sourced=example.map((r,i)=>({...r,source:i===0?'Construction board · Copied target':'',sourceDestination:i===0?raw.destination:'',marketAllowed:i!==2}));
const saved=writeDraft(draftContext,sourced,copied);
assert.ok(saved.text,saved.error);
const envelope=JSON.parse(saved.text);
assert.deepEqual(Object.keys(envelope.context).sort(),['carrier','desired','destination','mode','near','origin','pad','stage','strategy','title']);
assert.equal(envelope.savedAt,copied.toISOString());
const restored=readDraft(saved.text);
assert.equal(restored.total,4000);
assert.deepEqual(restored.rows,sourced.map(normalizeRow));
assert.equal(restored.context.stage,'loading');
assert.equal(restored.context.desired,'1300');
assert.equal(restored.context.phase,'unknown');
assert.equal(restored.context.free,'');
for(const k of ['confirmed','transferAccess','finalAccess','departure'])assert.equal(restored.context[k],false);
const unreviewed=calculate(restored.context,restored.rows);
assert.equal(unreviewed.lift,null);
assert.equal(unreviewed.departureReview,false);
for(const stage of ['loading','unloading','direct','delivery'])assert.ok(unreviewed.stages[stage].every(r=>r.tons===0));
assert.equal(sourceUrl(unreviewed.rows[0],'Diaba',3,1000,unreviewed.confirmed),null);
assert.equal(flightBrief(restored.context,unreviewed,pack(unreviewed.stages.loading,1000)),null);
const invalid=fn=>{const x=JSON.parse(saved.text);fn(x);assert.ok(readDraft(JSON.stringify(x)).error);};
invalid(x=>x.kind='other');invalid(x=>x.version=2);invalid(x=>x.savedAt='2026-02-30T00:00:00.000Z');
invalid(x=>x.confirmed=true);invalid(x=>x.context.confirmed=true);invalid(x=>x.context.free='1000');
invalid(x=>x.context.mode='direct');invalid(x=>x.context.stage='direct');invalid(x=>x.context.desired='-1');
invalid(x=>x.rows=[]);invalid(x=>x.rows.push({...x.rows[0],commodity:'steel'}));
invalid(x=>x.rows[0].target='2000');invalid(x=>x.rows[0].origin=2001);
invalid(x=>x.rows[0].target=Number.MAX_SAFE_INTEGER);invalid(x=>x.rows[0].priority=['high']);
invalid(x=>x.rows[0].marketAllowed='true');invalid(x=>x.rows[0].sourceDestination='Other');
invalid(x=>x.rows[0].source='');invalid(x=>x.rows[0].commodity='Steel\u0000');invalid(x=>x.rows[0].token='secret');
assert.ok(readDraft('{').error);assert.ok(readDraft('x'.repeat(65537)).error);
assert.ok(readDraft('é'.repeat(33000)).error);
assert.ok(writeDraft(draftContext,[],copied).error);
assert.ok(writeDraft({...draftContext,mode:'direct',stage:'direct'},sourced,copied).error);
const largeDraft=writeDraft({...draftContext,mode:'direct',stage:'acquisition'},Array.from({length:20},(_,i)=>({...row('Commodity '+i,1,0,0,0,0),source:'',sourceDestination:''})),copied);
assert.equal(readDraft(largeDraft.text).rows.length,20);
console.log('Portable operation drafts: round-trip, provenance, bounds, malformed files, strict fields and confirmation reset passed.');
