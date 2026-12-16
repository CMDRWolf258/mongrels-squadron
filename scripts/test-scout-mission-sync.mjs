import assert from 'node:assert/strict';
import {createHash,webcrypto} from 'node:crypto';
import {missionSyncKey,mergeMissionSync,visibleMissionSyncRecords} from '../lib/scout-mission-sync.js';
import {onRequestGet,onRequestPost} from '../functions/api/operations/scout-mission-sync.js';
if(!globalThis.crypto)globalThis.crypto=webcrypto;

const now=Date.parse('2026-10-13T14:00:00Z');
const stamp=(minute)=>new Date(now+minute*60000).toISOString();
function mission(id,delivered=0,updatedAt=stamp(0)){
  return {missionId:id,name:'Mission_Collect',localisedName:'Collect Cargo',
    commodity:'gold',commodityName:'Gold',faction:'The Consortium',
    count:120,delivered,wing:false,destinationSystem:'Diaba',
    destinationStation:'Niijima Station',acceptedAt:stamp(0),updatedAt};
}
function upsert(m,when=m.updatedAt){return{kind:'upsert',missionId:m.missionId,occurredAt:when,mission:m};}
function closed(id,when){return{kind:'closed',missionId:id,occurredAt:when};}
assert.equal(missionSyncKey('user:A',' CMDR  Wolf '),
  'scout-mission-cargo-v1:user%3AA:cmdr%20wolf');
let state=mergeMissionSync(null,[upsert(mission(12345))],now+360000);
assert.equal(state.changed,true);
assert.equal(visibleMissionSyncRecords(state.state).length,1);
state=mergeMissionSync(state.state,[upsert(mission(12345,40,stamp(1)))],now+360000);
assert.equal(visibleMissionSyncRecords(state.state)[0].delivered,40);
state=mergeMissionSync(state.state,[upsert(mission(12345,0,stamp(0)))],now+360000);
assert.equal(visibleMissionSyncRecords(state.state)[0].delivered,40,'Old laptop cannot reduce delivered cargo');
state=mergeMissionSync(state.state,[closed(12345,stamp(3))],now+360000);
assert.equal(visibleMissionSyncRecords(state.state).length,0);
state=mergeMissionSync(state.state,[upsert(mission(12345,60,stamp(4)))],now+360000);
assert.equal(visibleMissionSyncRecords(state.state).length,0,'Closed mission must never resurrect');
assert.equal(state.state.records['12345'].closed,true);
assert.equal(mergeMissionSync(null,[{kind:'upsert',missionId:99,occurredAt:stamp(0),
  mission:{...mission(99),commodity:''}}],now+360000).rejected,1);

// Exercise the real Pages Function with two distinct Scout tokens for one owner.
// Verify that a different authenticated Commander cannot inspect or mutate it.
const kv=new Map();
const ownerId='shared-user',otherId='another-user';
const keys=[['mscout_Serenity',ownerId,'Wolf258'],['mscout_Laptop',ownerId,'Wolf258'],['mscout_Other',otherId,'Other CMDR']];
kv.set('wolf-bgs-scout-tokens-v1',{tokens:Object.fromEntries(keys.map(([token,ownerId,ownerCommander],i)=>[
  'id-'+i,{id:'id-'+i,hash:createHash('sha256').update(token).digest('hex'),ownerId,ownerCommander}
]))});
const env={DAILY_ORDERS:{
  async get(key){return structuredClone(kv.get(key)??null);},
  async put(key,value){kv.set(key,JSON.parse(value));},
}};
function request(method,token,commander,operations=[]){
  const url='https://mongrels-squadron.pages.dev/api/operations/scout-mission-sync'+
    (method==='GET'?'?commander='+encodeURIComponent(commander):'');
  return new Request(url,{
    method,headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
    ...(method==='POST'?{body:JSON.stringify({version:1,commander,operations})}:{}),
  });
}
async function call(method,token,commander,ops=[]){
 const requestObject=request(method,token,commander,ops);
 const response=await (method==='GET'?onRequestGet({request:requestObject,env}):
   onRequestPost({request:requestObject,env}));
 return{status:response.status,body:await response.json()};
}
const liveStamp=new Date().toISOString();
const gold=mission(877,0,liveStamp);
gold.acceptedAt=liveStamp;
assert.equal((await call('POST','mscout_Laptop','Wolf258',[upsert(gold,liveStamp)])).status,200);
let remote=await call('GET','mscout_Serenity','Wolf258');
assert.equal(remote.status,200);
assert.equal(remote.body.missions[0].count,120);
assert.equal(remote.body.missions[0].faction,'The Consortium');
assert.equal(remote.body.missions[0].delivered,0);
assert.equal((await call('GET','mscout_Other','Wolf258')).status,403);
assert.equal((await call('GET','mscout_Other','Other CMDR')).body.missions.length,0);
assert.equal((await call('POST','mscout_Other','Wolf258',[upsert(gold,liveStamp)])).status,403);
assert.equal((await call('POST','mscout_Laptop','Wolf258',[{kind:'closed',missionId:877,occurredAt:liveStamp}])).status,200);
assert.equal((await call('GET','mscout_Serenity','Wolf258')).body.missions.length,0);
assert.equal((await call('POST','mscout_Serenity','Wolf258',[upsert(gold,liveStamp)])).status,200);
assert.equal((await call('GET','mscout_Laptop','Wolf258')).body.missions.length,0);
assert.equal((await call('POST','mscout_Laptop','Wolf258',[upsert({...gold,commodity:'invalid/payload'},liveStamp)])).status,400);
console.log('✓ Private per-Commander Scout mission sync: bootstrap, progress, tombstone and auth isolation');


// QA-009: both individual operations are valid, but merging a newer smaller
// requirement with prior progress can construct an invalid combined record.
const priorTime=new Date(Date.now()-60000).toISOString();
const nextTime=new Date().toISOString();
const oldMission={...mission(878,100,priorTime),acceptedAt:priorTime};
const newMission={...oldMission,count:80,delivered:40,updatedAt:nextTime};
assert.equal((await call('POST','mscout_Laptop','Wolf258',[upsert(oldMission)])).status,200);
const conflict=await call('POST','mscout_Serenity','Wolf258',[upsert(newMission)]);
const afterConflict=await call('GET','mscout_Laptop','Wolf258');
const observed=afterConflict.body.missions.find(m=>m.missionId===878);
assert.ok(observed,'Conflicting operation must not erase the known mission');
const invalid=observed.delivered>observed.count;
console.log('QA-009 mission sync count/progress diagnostic: '+JSON.stringify({status:conflict.status,count:observed.count,delivered:observed.delivered,invalid}));
assert.equal(conflict.status,400);
assert.equal(invalid,false);
assert.equal(observed.count,120);
assert.equal(observed.delivered,100);
const lower={...oldMission,updatedAt:nextTime,delivered:40};
assert.equal((await call('POST','mscout_Serenity','Wolf258',[upsert(lower)])).status,200);
assert.equal((await call('GET','mscout_Laptop','Wolf258')).body.missions.find(m=>m.missionId===878).delivered,100);
const mixed=await call('POST','mscout_Laptop','Wolf258',[upsert({...oldMission,missionId:879,updatedAt:nextTime}),upsert({...lower,commodity:'silver'})]);
assert.equal(mixed.status,400);
assert.equal((await call('GET','mscout_Laptop','Wolf258')).body.missions.some(m=>m.missionId===879),false,'Reject whole invalid batch');
const key878=missionSyncKey(ownerId,'Wolf258');
const corrupted=kv.get(key878);
corrupted.records['878'].mission.count=80;
kv.set(key878,corrupted);
assert.equal((await call('GET','mscout_Laptop','Wolf258')).body.missions.some(m=>m.missionId===878),false,'Invalid historic row hidden');
assert.equal((await call('POST','mscout_Laptop','Wolf258',[upsert({...oldMission,updatedAt:nextTime})])).status,200);
assert.equal((await call('GET','mscout_Laptop','Wolf258')).body.missions.find(m=>m.missionId===878).count,120);
console.log('QA-009 mandatory regression: contradictory quantities rejected, progress retained, legacy repair and atomic validation passed');

// Post-audit QA-F: unrelated terminal history cannot evict live cargo or a
// still-replayable tombstone. Simulate multiple requests and persistence.
{
  const at=now+360000;
  let data=mergeMissionSync(null,[upsert(mission(1001,40)),closed(1002,stamp(0))],at).state;
  for(let i=0;i<264;i+=24){
    const ops=Array.from({length:24},(_,j)=>closed(2000+i+j,stamp(1)));
    data=JSON.parse(JSON.stringify(mergeMissionSync(data,ops,at).state));
  }
  assert.equal(visibleMissionSyncRecords(data).length,1);
  assert.equal(visibleMissionSyncRecords(data)[0].missionId,1001);
  assert.equal(visibleMissionSyncRecords(data)[0].delivered,40);
  assert.equal(data.records['1002'].closed,true);
  data=mergeMissionSync(data,[upsert(mission(1002,0,stamp(2)))],at).state;
  assert.equal(visibleMissionSyncRecords(data).some(m=>m.missionId===1002),false);
  data=mergeMissionSync(data,[closed(1001,stamp(3))],at).state;
  assert.equal(visibleMissionSyncRecords(data).length,0);
  const future=at+91*86400000;
  const expired=mergeMissionSync(data,[upsert(mission(1002,0,stamp(2)))],future);
  assert.equal(expired.rejected,1,'Expired historical operation cannot restore a terminal mission');
  assert.equal(visibleMissionSyncRecords(expired.state).length,0);
}
console.log('Post-audit QA-F: active recovery and terminal history survive 264 closures and restart');
