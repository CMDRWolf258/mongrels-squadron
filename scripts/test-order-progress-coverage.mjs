import assert from 'node:assert/strict';
import {onRequestGet, readOrderProgressSnapshot, buildOrderProgressForHud, orderProgressFingerprint} from '../functions/api/operations/order-reports.js';
import {orderProgress} from '../functions/api/hud/feed.js';
import {createSession} from '../lib/auth.js';
import {listKeysCached} from '../lib/kv-list-cache.js';
const now=new Date(), stamp=now.toISOString(), since=new Date(+now-3600000).toISOString(), until=new Date(+now+3600000).toISOString();
const system='Fixture system', faction='Fixture faction';
const order={id:'target',system,faction,status:'active',task:'Influence',createdAt:since,reporting:{type:'inf',target:8},workCycle:{cycleId:'wc',cycleStartedAt:since,cycleEndsAt:until,acceptFromAt:since}};
const current={cycleId:'pub',updatedAt:since,orders:[order]};
const event=(id,infUnits)=>({version:3,events:[{id,type:'mission_inf',timestamp:stamp,system,effects:[{faction,system,infUnits}]}]});
function fixture({breakKeys=[],values={},empty=false,missingList=false}={}){
  const store=new Map(Object.entries(empty?{}:{
    'frontier-account:a':{commander:'A'},'frontier-account:b':{commander:'B'},
    'frontier-bgs-events:a':event('a',2),'frontier-bgs-events:b':event('b',5),
    ...values,
  }));
  let reads=0, writes=0;
  const faults=new Set(breakKeys);
  const env={DAILY_ORDERS:{
    async get(key){if(key.startsWith('frontier-bgs-events:'))reads++;if(faults.has(key))throw Error('fixture unavailable');return structuredClone(store.get(key)??null)},
    async put(k,v){writes++;store.set(k,JSON.parse(v));},
    async list({prefix}){return {keys:[...store.keys()].filter(k=>k.startsWith(prefix)).map(name=>({name})),list_complete:true}},
  }};
  if(missingList)delete env.DAILY_ORDERS.list;
  return {env,store,faults,reads:()=>reads,writes:()=>writes};
}
const cases=[];
const cacheKey='order-progress-cache-v1:pub';
const projection=(s)=>orderProgress(order,{summaries:{},verifiedSummaries:s.verifiedSummaries,progressCoverage:s.coverage});
const read=(f,t=now)=>readOrderProgressSnapshot(f.env,current,{now:t});
const record=(label,s)=>cases.push({label,progress:projection(s)});
let f=fixture();
let s=await read(f);assert.equal(s.coverage.verified.state,'complete');assert.equal(s.coverage.manual.state,'no_sources');assert.equal(projection(s).current,7);assert.equal(projection(s).percent,87.5);record('healthy',s);
const cached=await read(f,new Date(+now+590000));assert.equal(cached.cacheStatus,'hit');assert.equal(cached.coverage.observedAt,stamp);assert.equal(f.reads(),2);
assert.equal((await read(f,new Date(+now+601000))).cacheStatus,'miss');assert.equal(f.reads(),4);
f=fixture({breakKeys:['frontier-bgs-events:b']});s=await read(f);
assert.equal(s.coverage.verified.state,'partial');assert.equal(s.coverage.verified.read,1);assert.equal(s.coverage.verified.expected,2);
assert.equal(projection(s).current,null);assert.equal(projection(s).met,null);assert.equal(projection(s).percent,null);assert.equal(projection(s).recordedSubtotal,2);record('partial',s);
assert.equal(f.store.get(cacheKey).coverage.verified.state,'partial');
f.faults.clear();assert.equal((await read(f,new Date(+now+30000))).cacheStatus,'hit');assert.equal(f.reads(),2);
s=await read(f,new Date(+now+61000));assert.equal(projection(s).current,7);assert.equal(f.reads(),4);record('recovered',s);
f=fixture({breakKeys:['frontier-bgs-events:a','frontier-bgs-events:b']});s=await read(f);assert.equal(s.coverage.verified.state,'unavailable');assert.equal(projection(s).current,null);assert.equal(projection(s).recordedSubtotal,null);record('unavailable',s);
f=fixture({empty:true});s=await read(f);assert.equal(s.coverage.verified.state,'no_sources');assert.equal(projection(s).coverageState,'no_sources');assert.equal(projection(s).current,null);record('no linked sources',s);
f=fixture({values:{'frontier-bgs-events:a':{events:[]},'frontier-bgs-events:b':{events:[]}}});s=await read(f);assert.equal(projection(s).current,0);assert.equal(projection(s).percent,0);record('genuine zero',s);
f=fixture({values:{'frontier-bgs-events:a':{events:'invalid'}}});s=await read(f);assert.equal(s.coverage.verified.state,'partial');assert.equal(projection(s).recordedSubtotal,5);
f=fixture({breakKeys:['frontier-account:b']});s=await read(f);assert.equal(s.coverage.verified.state,'partial');assert.equal(s.coverage.verified.read,1);
f=fixture({missingList:true});s=await read(f);assert.equal(s.coverage.verified.state,'unavailable');assert.equal(s.coverage.manual.state,'unavailable');assert.equal(projection(s).current,null);
f=fixture();f.env.ACTIVITY_STORE_MODE='durable-readonly';s=await read(f);assert.equal(s.coverage.verified.state,'unavailable');assert.equal(f.reads(),0,'no legacy fallback');
f=fixture();f.store.set(cacheKey,{version:1,cycleId:'pub',fingerprint:orderProgressFingerprint(current),signalToken:'',generatedAt:stamp,records:[],verifiedSummaries:{}});
s=await read(f);assert.equal(s.cacheStatus,'miss');assert.equal(projection(s).current,7);
f=fixture();await read(f);f.store.set('hud-change-signal-v1:mission-progress',{token:'different'});assert.equal((await read(f,new Date(+now+1000))).cacheStatus,'miss');
f=fixture();const manualKey='order-submission:pub:manual';f.store.set(manualKey,{reportId:'manual',orderId:'target',workCycleId:'wc',reportType:'inf',counts:{inf2:1},ownerId:'a',createdAt:stamp});f.faults.add(manualKey);
s=await read(f);assert.equal(s.coverage.manual.state,'unavailable');assert.equal(projection(s).current,null);assert.equal(projection(s).recordedSubtotal,7);
const hud=await buildOrderProgressForHud(f.env,current,'a');assert.equal(orderProgress(order,hud).current,null);
let lstore=new Map(), listReads=0;
const lEnv={DAILY_ORDERS:{async get(k){return lstore.get(k)??null},async put(k,v){lstore.set(k,JSON.parse(v))},async list(){listReads++;return {keys:[{name:'a1'},{name:'a2'}],list_complete:false,cursor:'more'}}}};
for(let i=0;i<2;i++){const l=await listKeysCached(lEnv,{prefix:'a',cacheKey:'list',maxKeys:2,withCoverage:true});assert.deepEqual(l,{keys:['a1','a2'],complete:false});}
assert.equal(listReads,1,'truncated list remains qualified on cache hit');
assert.equal(orderProgress(order,{summaries:{target:{squad:{score:7}}},verifiedSummaries:{target:{contribution:2}}}).current,null,'old response without coverage is not trusted');
const negative=orderProgress({...order,reporting:{type:'cz',target:8}},{summaries:{target:{squad:{score:-2}}},verifiedSummaries:{target:{contribution:1}},progressCoverage:{manual:{state:'partial'},verified:{state:'complete'},observedAt:stamp}});
assert.equal(negative.recordedSubtotal,-1);assert.equal(negative.current,null);
// Real authenticated endpoint, legacy compatibility and manager isolation.
f=fixture({breakKeys:['frontier-bgs-events:b']});f.store.set('current',current);f.env.SESSION_SECRET='synthetic-test-secret';
const member=await createSession(f.env,{id:'a'},{access:'member',membershipVerified:true});
const officer=await createSession(f.env,{id:'o'},{access:'officer',membershipVerified:true});
async function request(query,token){
  return onRequestGet({env:f.env,request:new Request('https://fixture.invalid/api/operations/order-reports'+query,{headers:token?{Cookie:'mongrels_session='+token}:{}})});
}
assert.equal((await request('?coverage=1')).status,401);
const legacy=await request('',member);assert.equal(legacy.status,503);assert.equal((await legacy.json()).error,'progress_coverage_unavailable');
const modern=await request('?coverage=1',member);assert.equal(modern.status,200);assert.equal((await modern.json()).progressCoverage.verified.state,'partial');
const manager=await request('?admin=1',officer);assert.equal(manager.status,200);assert.equal((await manager.json()).canManageReports,true);
assert.equal((await request('?admin=1',member)).status,503,'member cannot bypass qualification with admin flag');
if(process.argv.includes('--json'))console.log(JSON.stringify(cases));
else console.log('Qualified progress: healthy/zero, partial/recovery pacing, missing source/binding, no sources, old cache, known-list cap, signal invalidation, manual failure and signed subtotal passed');
