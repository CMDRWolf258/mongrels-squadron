import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {BgsActivitySourceBridge} from '../lib/bgs-evidence-source-bridge.js';
import {BgsActivityLedger} from '../lib/bgs-evidence-activity-ledger.js';
import {nativeStorage} from './bgs-evidence-recovery.mjs';
import {reconcileActivityState} from '../lib/frontier.js';
import {writeState} from '../workers/activity-store/index.js';
import {iso,MONGREL} from './bgs-evidence-fixture.mjs';

const now=Date.now(),scope={secret:'rehearsal-only-activity-intelligence-secret',owner:'synthetic-owner-bridge'},system='Synthetic 0',address='10000000000000000';
const mission=(n,overrides={})=>({type:'mission_inf',sourceEvent:'MissionCompleted',missionId:n,timestamp:iso(now-300000+n),system,systemAddress:address,station:'Private fixture station',
  effects:[{system,systemAddress:address,faction:MONGREL,infUnits:3}],...overrides});
const empty={version:3,events:[],lastScoutActivityAt:null};
const request=events=>({events,excluded:[],metadata:{}});
const day=86400000;
// Atomic native mock: staged KV mutations are not visible unless callback
// completes. Runtime below additionally exercises actual SQLite-backed DO KV
// transactions and independent namespace delivery, including restart.
class Kv {
  constructor(){this.map=new Map();this.failure=null;this.tail=Promise.resolve();}
  async transaction(callback){
    const prev=this.tail;let unlock;this.tail=new Promise(r=>unlock=r);await prev;
    const working=structuredClone(this.map);
    const set=(k,v)=>{if(this.failure?.(k,v))throw Error('injected-source-write-failure');working.set(k,structuredClone(v));};
    const tx={async get(k){return Array.isArray(k)?new Map(k.filter(x=>working.has(x)).map(x=>[x,structuredClone(working.get(x))])):structuredClone(working.get(k));},
      async put(k,v){if(typeof k==='string')set(k,v);else for(const [a,b] of Object.entries(k))set(a,b);},
      async delete(k){for(const x of Array.isArray(k)?k:[k])working.delete(x);}};
    try{const result=await callback(tx);this.map=working;return result;}finally{unlock();}
  }
}
const kv=new Kv(),db=new DatabaseSync(':memory:'),ledger=new BgsActivityLedger(nativeStorage(db),{now:()=>now});
const dir=mkdtempSync(join(tmpdir(),'mongrel-source-bridge-'));
let mf;
try{
  const bridge=new BgsActivitySourceBridge(kv,scope),seed=await reconcileActivityState(empty,[mission(10001)],[],{});
  assert.equal((await bridge.initialize(seed.state)).initialized,true);
  assert.equal((await bridge.initialize(seed.state)).initialized,false);
  let state=await bridge.status();assert.equal(state.pendingBatches,1);
  assert.equal(ledger.inventory().events,0);
  // A response lost AFTER the independent ledger committed must leave source
  // head pending. Reopen a new bridge instance on the same durable mock.
  await assert.rejects(bridge.drainOne(async b=>{await ledger.record(b);throw Error('delivery-ack-lost');}),/delivery-ack-lost/);
  const reopened=new BgsActivitySourceBridge(kv,scope);
  assert.equal((await reopened.status()).pendingBatches,1);assert.equal(ledger.inventory().events,1);
  await assert.rejects(reopened.drainOne(async b=>({...await ledger.record(b),batchHash:'f'.repeat(64)})),/destination-receipt-unconfirmed/);
  const ack=await reopened.drainOne(b=>ledger.record(b));assert.equal(ack.totals.inserted,1);
  assert.equal((await reopened.status()).pendingBatches,0);
  assert.equal(ledger.inventory().events,1);
  assert.equal((await reopened.drainOne(b=>ledger.record(b))).empty,true);
  const many=Array.from({length:1205},(_,i)=>mission(i+1));
  const expected=await reconcileActivityState(seed.state,many,[],{});
  const result=await reopened.merge(request(many));assert.deepEqual(result,expected.result);
  assert.deepEqual(await reopened.read(),expected.state);assert.equal(result.events.length,1000);
  state=await reopened.status();assert(state.pendingBatches>1);
  const queued=state.pendingBatches,bytes=state.pendingBytes;
  assert(bytes<=state.pendingBudgetBytes);
  const keys=[...kv.map.keys()].filter(k=>k.startsWith('bgs:source-batch:'));
  assert.equal(keys.length,queued);
  const projectedRows=keys.flatMap(k=>JSON.parse(kv.map.get(k)).projection.rows);
  assert.equal(projectedRows.length,1205);
  assert(!JSON.stringify(projectedRows).includes('Private fixture station'));
  assert(!JSON.stringify(projectedRows).includes(scope.owner));
  const replayNormal=await reconcileActivityState(expected.state,many,[],{});
  assert.deepEqual(await reopened.merge(request(many)),replayNormal.result);
  assert.equal((await reopened.status()).pendingBatches,queued);assert.equal((await reopened.status()).pendingBytes,bytes);
  // A mid-source state write failure must roll back both queue and source state.
  const before=structuredClone(kv.map);
  kv.failure=k=>k.startsWith('activity:chunk:');
  const updated=mission(1205,{effects:[{system,systemAddress:address,faction:MONGREL,infUnits:5}]});
  await assert.rejects(reopened.merge(request([updated])),/injected-source-write-failure/);
  kv.failure=null;assert.deepEqual(kv.map,before);
  // No acknowledgement from user-controlled or malformed destination response.
  await assert.rejects(reopened.drainOne(async()=>({version:1,ownerKey:state.ownerKey,sequence:1})),/destination-receipt-unconfirmed/);
  for(let i=0;i<queued;i++)assert((await reopened.drainOne(b=>ledger.record(b))).delivered);
  assert.equal(ledger.inventory().events,1206);
  assert.equal((await reopened.status()).pendingBytes,0);
  assert.equal([...kv.map.keys()].filter(k=>k.startsWith('bgs:source-batch:')).length,0);
  // Field update after prior event has rolled out: durable replay does not duplicate.
  const old=mission(1);
  await reopened.merge(request([old]));
  await reopened.drainOne(b=>ledger.record(b));assert.equal(ledger.inventory().events,1206);
  const wrongScope=new BgsActivitySourceBridge(kv,{...scope,secret:'different-rehearsal-activity-secret'});
  await assert.rejects(wrongScope.status(),/manifest-invalid-or-scope-changed/);

  // Existing normal state (before bridge introduction) is seeded exactly once
  // in the first atomic merge, without changing ordinary reconciliation.
  const oldKv=new Kv();await oldKv.transaction(tx=>writeState(tx,seed.state));
  const oldBridge=new BgsActivitySourceBridge(oldKv,{...scope,owner:'preexisting-owner'});
  const migrated=await oldBridge.merge(request([mission(20001)]));
  assert.deepEqual(migrated,(await reconcileActivityState(seed.state,[mission(20001)],[],{})).result);
  const migratedHead=JSON.parse(oldKv.map.get('bgs:source-batch:1'));assert.equal(migratedHead.projection.rows.length,2);
  await oldBridge.drainOne(b=>ledger.record(b));
  // Backpressure never acknowledges data that did not fit, and does not
  // change the source rolling snapshot. A smaller retry can succeed.
  const limitedKv=new Kv(),limited=new BgsActivitySourceBridge(limitedKv,{...scope,owner:'limited-owner',pendingBytes:16000,batchBytes:8192,batchRows:20});
  await limited.initialize(empty);const baseline=structuredClone(limitedKv.map);
  await assert.rejects(limited.merge(request(many.slice(0,100))),/queue-capacity-held/);
  assert.deepEqual(limitedKv.map,baseline);
  assert.equal((await limited.merge(request(many.slice(0,5)))).events.length,5);
  assert((await limited.drainOne(b=>ledger.record(b))).delivered);
  assert.equal((await limited.status()).pendingBytes,0);
  console.log('✓ source transaction bridge: exact seed and ordinary parity, 1,205 eligible before retention in ordered bounded chunks, exact source retry, restart/lost-destination-ack, malformed receipt, atomic state/queue rollback, bounded backpressure and owner/secret scope');
  if(process.argv.includes('--runtime')){
    const {build}=await import('esbuild'),{Miniflare}=await import('miniflare');
    const code=await build({entryPoints:['workers/bgs-activity-source-bridge/index.js'],bundle:true,format:'esm',platform:'browser',write:false});
    const options={modules:true,script:code.outputFiles[0].text,compatibilityDate:'2026-04-30',bindings:{BGS_ACTIVITY_PROJECTION_SECRET:scope.secret},
      durableObjects:{SOURCE:{className:'BgsActivitySourceBridgeNamespace',useSQLite:true},NORMAL:{className:'MemberActivityStore',useSQLite:true},
        BGS_ACTIVITY_LEDGER:{className:'BgsActivityLedgerNamespace',useSQLite:true}},durableObjectsPersist:join(dir,'do'),cf:false};
    let s,n,l,ns;
    async function open(){
      mf=new Miniflare(options);ns=await mf.getDurableObjectNamespace('SOURCE');
      const normal=await mf.getDurableObjectNamespace('NORMAL'),dest=await mf.getDurableObjectNamespace('BGS_ACTIVITY_LEDGER');
      s=ns.get(ns.idFromName(scope.owner));n=normal.get(normal.idFromName(scope.owner));l=dest.get(dest.idFromName('mongrel-activity-intelligence-rehearsal-v1'));
    }
    async function call(stub,path,data,status=200){
      const r=await stub.fetch('https://test.internal/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
      const v=await r.json();assert.equal(r.status,status,JSON.stringify(v));return v;
    }
    await open();
    assert.equal((await mf.dispatchFetch('https://public.test/merge',{method:'POST',body:'{}'})).status,404);
    // Public/wrong-owner paths absent; source uses ctx.id.name, not request body.
    assert.deepEqual(await call(s,'initialize',{state:empty}),await call(n,'initialize',{state:empty}));
    const liveEvents=many.slice(0,1050),payload=request(liveEvents);
    assert.deepEqual(await call(s,'merge',payload),await call(n,'merge',payload));
    assert.deepEqual(await call(s,'read',{}),await call(n,'read',{}));
    const status=await call(s,'status',{});assert(status.pendingBatches>=4);
    assert.equal((await call(l,'inventory',{})).result.events,0);
    const drained=await call(s,'drain',{});assert(drained.delivered);
    // Real runtime restart with remaining chunks still committed by source.
    await mf.dispose();mf=null;await open();
    assert.equal((await call(s,'status',{})).pendingBatches,status.pendingBatches-1);
    assert.deepEqual(await call(s,'read',{}),await call(n,'read',{}));
    assert.deepEqual(await call(s,'merge',payload),await call(n,'merge',payload));
    assert.equal((await call(s,'status',{})).pendingBatches,status.pendingBatches-1);
    while((await call(s,'status',{})).pendingBatches)await call(s,'drain',{});
    const dest=(await call(l,'inventory',{})).result;assert.equal(dest.events,1050);
    // Real source capacity hold does not mutate the ordinary snapshot.
    const beforeHold=await call(s,'read',{});
    const tooMany=Array.from({length:4200},(_,i)=>mission(30000+i));
    await call(s,'merge',request(tooMany),503);
    assert.deepEqual(await call(s,'read',{}),beforeHold);
    assert.equal((await call(s,'status',{})).pendingBatches,0);
    // Concurrent independent reports for the same named owner must both
    // commit their source deltas and then reach the destination.
    const x=request([mission(60001)]),y=request([mission(60002)]);
    await Promise.all([call(s,'merge',x),call(s,'merge',y)]);
    await call(n,'merge',x);await call(n,'merge',y);
    assert.deepEqual(await call(s,'read',{}),await call(n,'read',{}));
    while((await call(s,'status',{})).pendingBatches)await call(s,'drain',{});
    assert.equal((await call(l,'inventory',{})).result.events,1052);
    const other=ns.get(ns.idFromName('other-private-owner'));
    await call(other,'initialize',{state:empty});assert.notEqual((await call(other,'status',{})).ownerKey,status.ownerKey);
    await call(s,'ack',{ownerKey:status.ownerKey,sequence:99},404);
    console.log('✓ real local SQLite Durable Object transaction bridge: normal Worker parity, 1,050 durable rows vs 1,000 rolling, ordered delivery across restart, owner namespace isolation and no public/ack route');
  }
}finally{if(mf)await mf.dispose();db.close();rmSync(dir,{recursive:true,force:true});}
