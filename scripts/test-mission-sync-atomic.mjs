import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {MemberActivityStore} from '../workers/activity-store/index.js';
import {missionSyncKey,mergeMissionSync,MISSION_SYNC_PREFIX,MISSION_SYNC_MAX_AGE_MS} from '../lib/scout-mission-sync.js';
import {readMissionSyncState,mergeMissionSyncState,seedMissionSyncState,exportMissionSyncState,MISSION_SYNC_REGISTRY_PREFIX} from '../lib/mission-sync-storage.js';
import {onRequestGet,onRequestPost} from '../functions/api/operations/scout-mission-sync.js';
import {onRequestGet as getWing} from '../functions/api/member/wing-mining-missions.js';
import {onRequestGet as getMigration,onRequestPost as postMigration} from '../functions/api/operations/mission-sync-migration.js';
import {createSession} from '../lib/auth.js';
const real=process.argv.includes('--runtime');
let runtime,dir,options;
const maps=new Map(),kv=new Map();
let writes=0,registrations=0;
function memoryStorage(){
  // Transaction emulator for unit testing only. Real Miniflare integration
  // runs the identical scenarios with native SQLite and concurrent RPCs.
  let map=new Map(),tail=Promise.resolve(),alarm=null,working=null,workingAlarm=null;
  const storage={
    async get(k){const m=working??map;return Array.isArray(k)?new Map(k.filter(x=>m.has(x)).map(x=>[x,structuredClone(m.get(x))])):structuredClone(m.get(k))},
    async put(k,v){const m=working??map;if(typeof k==='string')m.set(k,structuredClone(v));else for(const [name,val] of Object.entries(k))m.set(name,structuredClone(val))},
    async delete(k){const m=working??map;for(const name of Array.isArray(k)?k:[k])m.delete(name)},
    async getAlarm(){return working!==null?workingAlarm:alarm},
    async setAlarm(t){if(working!==null)workingAlarm=t;else alarm=t},
    async transaction(fn){
      const task=tail.then(async()=>{working=structuredClone(map);workingAlarm=alarm;try{const out=await fn(storage);map=working;alarm=workingAlarm;return out}finally{working=null}});
      tail=task.catch(()=>{});return task;
    }
  };
  return storage;
}
function fakeNamespace(){
  return {idFromName:name=>name,get(name){
    if(!maps.has(name))maps.set(name,memoryStorage());
    const object=new MemberActivityStore({storage:maps.get(name)});
    return {fetch:(url,init)=>object.fetch(new Request(url,init))};
  }};
}
function fakeKV(){
  return {async get(k,opts){const s=kv.get(k);return s===undefined?null:opts?.type==='json'?JSON.parse(s):s;},
    async put(k,v){writes++;if(k.startsWith(MISSION_SYNC_REGISTRY_PREFIX))registrations++;kv.set(k,String(v));},
    async list({prefix='',limit=1000,cursor}){const keys=[...kv.keys()].filter(k=>k.startsWith(prefix)).sort();const start=Number(cursor)||0;return {keys:keys.slice(start,start+limit).map(name=>({name})),list_complete:start+limit>=keys.length,cursor:String(start+limit)};}
  };
}
async function open(){
  if(real){
    if(!options){
      const {build}=await import('esbuild');
      dir=await mkdtemp(join(tmpdir(),'mongrel-mission-sync-'));
      const bundle=await build({entryPoints:['workers/activity-store/index.js'],bundle:true,format:'esm',platform:'browser',write:false});
      options={modules:true,script:bundle.outputFiles[0].text,compatibilityDate:'2025-12-01',
        durableObjects:{ACTIVITY_STORE:{className:'MemberActivityStore',useSQLite:true}},durableObjectsPersist:join(dir,'do'),
        kvNamespaces:['DAILY_ORDERS'],kvPersist:join(dir,'kv'),cf:false};
    }
    const {Miniflare}=await import('miniflare');
    runtime=new Miniflare(options);
    return {ACTIVITY_STORE:await runtime.getDurableObjectNamespace('ACTIVITY_STORE'),DAILY_ORDERS:await runtime.getKVNamespace('DAILY_ORDERS'),SESSION_SECRET:'fixture-secret',MISSION_SYNC_STORE_MODE:'freeze'};
  }
  return {ACTIVITY_STORE:fakeNamespace(),DAILY_ORDERS:fakeKV(),SESSION_SECRET:'fixture-secret',MISSION_SYNC_STORE_MODE:'freeze'};
}
const now=Date.now(),time=offset=>new Date(now+offset).toISOString();
const owner='fixture-user-A',commander='Fixture Pilot',key=missionSyncKey(owner,commander);
const other='fixture-user-B',otherCmdr='Other Pilot',otherKey=missionSyncKey(other,otherCmdr);
const fresh='fixture-user-C',freshCmdr='New Pilot',freshKey=missionSyncKey(fresh,freshCmdr);
const tokens=[['mscout_serenity',owner,commander],['mscout_laptop',owner,commander],['mscout_other',other,otherCmdr],['mscout_fresh',fresh,freshCmdr],['mscout_fresh2',fresh,freshCmdr]];
const m=(id,delivered=0,offset=-6000,extra={})=>({missionId:id,name:'$Mission_MiningWing_name;',commodity:'gold',commodityName:'Gold',
  count:100,delivered,wing:true,faction:'Fixture Faction',destinationSystem:'Fixture System',destinationStation:'Fixture Port',
  acceptedAt:time(-10000),updatedAt:time(offset),...extra});
const up=mission=>({kind:'upsert',missionId:mission.missionId,occurredAt:mission.updatedAt,mission});
const close=(id,offset=-1000)=>({kind:'closed',missionId:id,occurredAt:time(offset)});
let env;
const request=(method,token,cmdr,ops=[])=>new Request('https://fixture.invalid/api/operations/scout-mission-sync'+(method==='GET'?'?commander='+encodeURIComponent(cmdr):''),{method,headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},...(method==='POST'?{body:JSON.stringify({version:1,commander:cmdr,operations:ops})}:{})});
async function call(method,token,cmdr,ops=[],overrides={}){
  const r=await (method==='GET'?onRequestGet:onRequestPost)({request:request(method,token,cmdr,ops),env:{...env,...overrides}});
  return {status:r.status,body:await r.json()};
}
const post=(token,ops,cmdr=commander,overrides={})=>call('POST',token,cmdr,ops,overrides);
const get=(token='mscout_serenity',cmdr=commander,overrides={})=>call('GET',token,cmdr,[],overrides);
const digest=s=>createHash('sha256').update(JSON.stringify(s)).digest('hex');
const migrationReq=(method,token,params='',body,marker=true)=>new Request('https://fixture.invalid/api/operations/mission-sync-migration'+params,{method,
  headers:{Cookie:'mongrels_session='+token,'Content-Type':'application/json',Origin:'https://fixture.invalid',...(marker?{'X-Mongrels-Request':'mongrel-mission-sync-migration'}:{})},...(method==='POST'?{body:JSON.stringify(body)}:{})});
async function migration(method,token,params='',body,marker=true){
  let r=await (method==='GET'?getMigration:postMigration)({request:migrationReq(method,token,params,body,marker),env});
  return {status:r.status,body:await r.json()};
}
async function wing(token,query=''){
  let r=await getWing({request:new Request('https://fixture.invalid/api/member/wing-mining-missions'+query,{headers:{Cookie:'mongrels_session='+token}}),env});
  return {status:r.status,body:await r.json()};
}
try{
  env=await open();
  const legacy=mergeMissionSync(null,[up(m(1)),up(m(2)),up(m(3)),close(99)],now).state;
  await env.DAILY_ORDERS.put(key,JSON.stringify(legacy));
  await env.DAILY_ORDERS.put(otherKey,JSON.stringify(mergeMissionSync(null,[up(m(900))],now).state));
  await env.DAILY_ORDERS.put('wolf-bgs-scout-tokens-v1',JSON.stringify({tokens:Object.fromEntries(tokens.map(([token,ownerId,ownerCommander],i)=>['fixture'+i,{id:'fixture'+i,hash:createHash('sha256').update(token).digest('hex'),ownerId,ownerCommander}]))}));
  await env.DAILY_ORDERS.put('frontier-account:'+owner,JSON.stringify({commander}));
  await env.DAILY_ORDERS.put('frontier-account:'+other,JSON.stringify({commander:otherCmdr}));
  const member=await createSession(env,{id:owner},{access:'member',membershipVerified:true});
  const admin=await createSession(env,{id:'fixture-admin'},{access:'site_admin',membershipVerified:true});
  // Default old path still reads legacy. Freeze prevents uploads but lets
  // the owner read while preparing exact legacy backup/fingerprint.
  assert.equal((await get('mscout_serenity',commander,{MISSION_SYNC_STORE_MODE:undefined})).body.missions.length,3);
  assert.equal((await post('mscout_laptop',[close(1)])).status,503);
  assert.equal((await get()).body.missions.length,3);
  assert.equal((await migration('GET',member)).status,403);
  assert.equal((await migration('GET',admin)).body.keys.includes(key),true);
  const q='?key='+encodeURIComponent(key);
  const snapshot=(await migration('GET',admin,q)).body;
  assert.deepEqual(snapshot.state,legacy);
  assert.equal(snapshot.sha256,digest(legacy));
  assert.equal((await migration('POST',admin,'',{key,sha256:snapshot.sha256},false)).status,403);
  assert.equal((await migration('POST',admin,'',{key,sha256:'0'.repeat(64)})).status,409);
  for(let i=0;i<2;i++)assert.equal((await migration('POST',admin,'',{key,sha256:snapshot.sha256})).status,200);
  assert.deepEqual((await migration('GET',admin,q+'&source=durable')).body.state,legacy);
  assert.ok((await migration('GET',admin,'?source=durable')).body.keys.includes(key));
  env.MISSION_SYNC_STORE_MODE='durable';
  assert.equal((await migration('GET',admin,q)).status,409);
  assert.equal((await get('mscout_other',commander)).status,403);
  assert.equal((await get('mscout_other',otherCmdr)).status,503,'unmigrated legacy must fail closed');
  assert.equal((await post('mscout_other',[close(900)],otherCmdr)).status,503);
  assert.equal((await get('mscout_serenity',commander,{ACTIVITY_STORE:undefined})).status,503);
  assert.equal((await post('mscout_serenity',[close(1)],commander,{ACTIVITY_STORE:undefined})).status,503);
  assert.equal((await wing(member)).body.missions.length,3);
  assert.equal((await wing(member,'?ownerId='+other+'&commander='+encodeURIComponent(otherCmdr))).body.missions.length,3,'session owns query');
  // Race both requests through the authenticated endpoints; never acknowledge
  // an operation before its durable transaction commits.
  const overlap=await Promise.all([post('mscout_serenity',[close(1)]),post('mscout_laptop',[up(m(1,40,-2000))])]);
  assert.deepEqual(overlap.map(x=>x.status),[200,200]);
  assert.deepEqual(overlap.map(x=>x.body.accepted),[1,1]);
  assert.ok(!(await get()).body.missions.some(x=>x.missionId===1));
  // More independent updates, including a stale high delivery and a newer
  // lower delivery of the same explicitly identified mission requirement.
  const batch=await Promise.all([
    post('mscout_serenity',[up(m(2,80,-4000))]),post('mscout_laptop',[up(m(2,20,-2000))]),
    ...Array.from({length:24},(_,i)=>post(tokens[i%2][0],[up(m(100+i))])),
    post('mscout_laptop',[close(3)]),post('mscout_serenity',[up(m(3,10,-3000))]),
  ]);
  assert.ok(batch.every(x=>x.status===200));
  const visible=(await get()).body.missions;
  assert.equal(visible.length,25);
  const two=visible.find(x=>x.missionId===2);
  assert.equal(two.delivered,80);assert.equal(two.updatedAt,time(-2000));
  assert.equal((await wing(member)).body.missions.length,25);
  assert.equal((await post('mscout_serenity',[up(m(500)),up(m(2,5,-1000,{commodity:'silver'}))])).status,400);
  assert.ok(!(await get()).body.missions.some(x=>x.missionId===500),'invalid mixed batch not partly committed');
  // Response lost after successful transaction; a replay is idempotent.
  const realNamespace=env.ACTIVITY_STORE;
  let lost=false;
  const loseOnce={idFromName:n=>realNamespace.idFromName(n),get:id=>{const stub=realNamespace.get(id);return {fetch:async(...args)=>{
    const response=await stub.fetch(...args);
    if(!lost&&String(args[0]).endsWith('/mission/merge')&&response.ok){lost=true;throw Error('fixture lost response after commit');}
    return response;
  }}}};
  assert.equal((await post('mscout_serenity',[close(2)],commander,{ACTIVITY_STORE:loseOnce})).status,503);
  assert.equal((await post('mscout_laptop',[close(2)])).body.changed,false);
  assert.equal((await post('mscout_serenity',[up(m(2,99,-500))])).body.changed,false);
  assert.ok(!(await get()).body.missions.some(x=>x.missionId===2));
  assert.deepEqual(await env.DAILY_ORDERS.get(key,{type:'json'}),legacy,'legacy backup is untouched');
  // New scopes: read-only GET not registered or initialized. Two first
  // writers may both request initialization; their batches must survive.
  assert.equal((await get('mscout_fresh',freshCmdr)).body.updatedAt,null);
  const newReg=MISSION_SYNC_REGISTRY_PREFIX+freshKey.slice(MISSION_SYNC_PREFIX.length);
  assert.equal(await env.DAILY_ORDERS.get(newReg),null);
  assert.equal((await post('mscout_fresh',[up(m(600,0,-3000,{commodity:'bad/' }))],freshCmdr)).status,400);
  assert.equal(await env.DAILY_ORDERS.get(newReg),null);
  const newWrites=await Promise.all([post('mscout_fresh',[up(m(601))],freshCmdr),post('mscout_fresh2',[up(m(602))],freshCmdr)]);
  assert.ok(newWrites.every(x=>x.status===200));
  assert.deepEqual((await get('mscout_fresh',freshCmdr)).body.missions.map(x=>x.missionId),[601,602]);
  assert.equal(await env.DAILY_ORDERS.get(newReg),'1');
  assert.equal(await env.DAILY_ORDERS.get(freshKey),null);
  // Native activity object must not share mission state or initialization.
  const activityStub=env.ACTIVITY_STORE.get(env.ACTIVITY_STORE.idFromName(owner));
  assert.equal((await activityStub.fetch('https://activity.internal/read',{method:'POST',body:'{}'})).status,409);
  const original=await readMissionSyncState(env,key);
  if(real){await runtime.dispose();runtime=null;}
  env=await open();env.MISSION_SYNC_STORE_MODE='durable-readonly';
  assert.deepEqual(await readMissionSyncState(env,key),original);
  assert.equal((await post('mscout_serenity',[close(100)])).status,503);
  assert.ok((await migration('GET',admin,'?source=durable')).body.keys.includes(freshKey));
  const exported=await migration('GET',admin,q);
  assert.equal(exported.status,200);assert.equal(exported.body.state.records['1'].closed,true);
  assert.equal(exported.body.state.records['2'].closed,true);
  assert.equal(exported.body.state.records['99'].closed,true);
  assert.equal((await migration('GET',admin,q+'&source=legacy')).status,409);
  assert.equal((await migration('POST',admin,'',{key,sha256:snapshot.sha256})).status,403);
  // Retention: seed a snapshot whose legacy TTL already elapsed, then
  // verify no old active mission is returned and no legacy fallback occurs.
  const expiredKey=missionSyncKey('expired-user','Expired Pilot');
  const longAgo=now-MISSION_SYNC_MAX_AGE_MS-5000;
  const ancient=new Date(longAgo).toISOString();
  const expired={version:1,updatedAt:ancient,records:{'700':{missionId:700,closed:false,updatedAt:ancient,mission:m(700,0,-6000,{acceptedAt:ancient,updatedAt:ancient})}}};
  env.MISSION_SYNC_STORE_MODE='freeze';await seedMissionSyncState(env,expiredKey,expired);
  env.MISSION_SYNC_STORE_MODE='durable-readonly';assert.equal(await readMissionSyncState(env,expiredKey),null);
  if(!real){
    const object=new MemberActivityStore({storage:maps.get('mission-sync:'+expiredKey)});
    await object.alarm();
    const expiredExport=await exportMissionSyncState(env,expiredKey);
    assert.deepEqual(expiredExport,{initialized:true,state:null});
    assert.equal(await maps.get('mission-sync:'+expiredKey).get('mission:manifest'),undefined);
  }else{
    // The production alarm fires asynchronously. Confirm physical cleanup in
    // the local runtime, then check the initialized marker remains.
    let expiredExport;
    for(let i=0;i<150;i++){
      expiredExport=await exportMissionSyncState(env,expiredKey);
      if(expiredExport.state===null)break;
      await new Promise(r=>setTimeout(r,100));
    }
    assert.deepEqual(expiredExport,{initialized:true,state:null});
    assert.equal((await runtime.dispatchFetch('https://fixture.invalid/mission/read',{method:'POST',body:'{}'})).status,404);
  }
  console.log((real?'Real local SQLite Durable Object':'Offline transaction fixture')+': concurrent closure/progress, 24 independent updates, lost reply, new scope races, freeze/migration, wing planner, owner isolation, restart, rollback inventory and expiry passed');
}finally{
  if(runtime)await runtime.dispose();
  if(dir)await rm(dir,{recursive:true,force:true});
}
