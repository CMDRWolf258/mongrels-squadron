import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {createHash} from 'node:crypto';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {digest} from '../lib/bgs-evidence.js';
import {BgsReportingDirectory,qualifyScoutReport,REPORTING_COORDINATOR,REPORTING_RESERVED_BYTES,REPORTING_MAX_OWNERS} from '../lib/bgs-evidence-reporting.js';
import {SOURCE_PHYSICAL_MAX_BYTES} from '../lib/bgs-evidence-source-bridge.js';
import {nativeStorage} from './bgs-evidence-recovery.mjs';
import {MONGREL} from './bgs-evidence-fixture.mjs';
const H=3600000,DAY=24*H,base=Date.UTC(2026,11,28),system='Synthetic 0',address=1234567890123;
const auth={ownerId:'synthetic-owner-a',id:'synthetic-token-a',scope:'trusted'};
const secret='synthetic-projection-key-very-private-0',admin='synthetic-operator-capability-secret-1',internal='synthetic-internal-capability-secret-2';
const mission=(id,now=base)=>({event:'MissionCompleted',timestamp:new Date(now-1000).toISOString(),system,systemAddress:address,
  missionId:id,station:'Synthetic private station',factionEffects:[{Faction:MONGREL,Influence:[{SystemAddress:address,Influence:'+++'}]}]});
const batch=events=>({kind:'activity_batch',events});
const seed={version:3,events:[],lastScoutActivityAt:null};
const dir=mkdtempSync(join(tmpdir(),'mongrel-reporting-pilot-'));
let mf,db=new DatabaseSync(':memory:');
try{
  const good=mission(1);
  const p=qualifyScoutReport(batch([good]),auth,base);
  assert.equal(p.normalized.events[0].effects[0].infUnits,3);
  assert.equal(p.summary.lastEventAt,'2026-12-27T23:59:59.000000Z');assert.equal(p.summary.coverageComplete,false);
  assert.equal(qualifyScoutReport(batch([]),auth,base).summary.received,0);
  for(const timestamp of ['2026-12-27T23:59:59','2026-12-27T23:59:59.000001Z','2026-12-27T23:59:59-00:00','2026-12-29T00:00:00Z'])
    assert.throws(()=>qualifyScoutReport(batch([{...good,timestamp}]),auth,base),/clock-unqualified/);
  assert.throws(()=>qualifyScoutReport(batch([{...good,systemAddress:'9007199254740993'}]),auth,base),/address-unqualified/);
  const unknown=structuredClone(good);unknown.factionEffects[0].Influence[0].SystemAddress=address+1;
  assert.throws(()=>qualifyScoutReport(batch([unknown]),auth,base),/mission-target-unqualified/);
  const known={...unknown,knownSystems:[{system:'Synthetic 1',systemAddress:address+1}]};
  assert.equal(qualifyScoutReport(batch([known]),auth,base).normalized.events[0].effects[0].system,'Synthetic 1');
  assert.throws(()=>qualifyScoutReport(batch([{...good,knownSystems:[{system:'Conflicting name',systemAddress:address}]}]),auth,base),/identity-conflict/);
  assert.throws(()=>qualifyScoutReport(batch([known]),{...auth,scope:'restricted',allowedSystems:[system]},base),/mission-target-unqualified/);
  assert.throws(()=>qualifyScoutReport(batch(Array.from({length:25},()=>good)),auth,base),/input-unqualified/);
  assert.throws(()=>qualifyScoutReport(batch([good,{...good,event:'Unknown'}]),auth,base),/normalization-held/);
  console.log('✓ actual Scout normalizer with strict candidate raw clock and exact mission recipient crosswalk: no naive clocks, sub-ms truncation, unsafe uint64, unknown-address fallback, unauthorized or silently truncated batches');
  let now=base+1000;
  let directory=new BgsReportingDirectory(nativeStorage(db),{now:()=>now});
  const key=await digest('source-a'),seedHash=await digest(seed);
  const reservation={ownerKey:key,...auth,tokenId:auth.id,seedHash};
  assert.equal(directory.reserve(reservation).slot,1);
  assert.equal(directory.reserve(reservation).unchanged,true);
  assert.throws(()=>directory.claim(key,'ingest',auth),/not-enrolled-or-paused/);
  directory.activate(key);
  assert.throws(()=>directory.claim(key,'ingest',{...auth,id:'wrong'}),/not-enrolled-or-paused/);
  let claim=directory.claim(key,'ingest',auth);assert(claim.allowed);assert.equal(claim.slot,1);
  assert.equal(directory.claim(key,'ingest',auth).reason,'busy');
  assert.throws(()=>directory.phase(key,'paused'),/busy/);
  directory=new BgsReportingDirectory(nativeStorage(db),{now:()=>now}); // durable in-flight survives restart
  assert.equal(directory.claim(key,'drain').reason,'busy');
  now+=61000;
  const newer=directory.claim(key,'ingest',auth);assert(newer.allowed);
  assert.equal(directory.finish(key,claim.attempt,{ok:true,summary:p.summary}),false); // no late ack can clear newer uncertainty
  assert(directory.finish(key,newer.attempt,{ok:true,summary:p.summary}));
  assert(directory.status().owners[0].gapUnresolved);assert.equal(directory.status().owners[0].coverageComplete,false);
  assert.equal(directory.status().owners[0].confirmedNormalizedRows,1);
  directory.phase(key,'paused');assert.throws(()=>directory.claim(key,'ingest',auth),/not-enrolled-or-paused/);
  directory.phase(key,'active');
  // Two prior reservations count even though one was interrupted. Fixed durable
  // windows cannot be reset by retries, reconstruction or pause/resume.
  for(let i=0;i<118;i++){const c=directory.claim(key,'ingest',auth);assert(c.allowed);directory.finish(key,c.attempt,{ok:true,summary:p.summary});}
  assert.equal(directory.claim(key,'ingest',auth).reason,'operation-budget-held');
  now+=H;
  for(let h=0;h<3;h++){
    for(let i=0;i<120;i++){const c=directory.claim(key,'ingest',auth);assert(c.allowed);directory.finish(key,c.attempt,{ok:false,reason:'test-held'});}
    now+=H;
  }
  assert.equal(directory.claim(key,'ingest',auth).reason,'operation-budget-held');
  now+=DAY;claim=directory.claim(key,'ingest',auth);assert(claim.allowed);directory.finish(key,claim.attempt,{ok:false,reason:'test-held'});
  now-=DAY;assert.throws(()=>directory.claim(key,'ingest',auth),/receiver-clock-regression/);
  now+=DAY;
  for(let i=2;i<=REPORTING_MAX_OWNERS;i++)assert.equal(directory.reserve({ownerKey:await digest('source'+i),ownerId:'owner'+i,tokenId:'token'+i,seedHash}).slot,i);
  assert.throws(()=>directory.reserve({ownerKey:'f'.repeat(64),ownerId:'other',tokenId:'other',seedHash}),/enrollment-capacity-held/);
  assert.throws(()=>directory.reserve({...reservation,seedHash:'f'.repeat(64)}),/enrollment-conflict/);
  assert.equal(directory.status().maximumReservedDatabaseBytes,13*1024*1024);
  assert.equal(directory.status().reservedDatabaseBytes,REPORTING_RESERVED_BYTES);
  assert(!JSON.stringify(directory.status()).includes(auth.ownerId));assert(!JSON.stringify(directory.status()).includes(auth.id));
  console.log('✓ durable directory: fixed lifetime slots and 13 MiB aggregate page reservation, wrong owner/token/paused hold, preserved in-flight across restart, stale ack rejected, sticky gaps and hourly/daily quotas, no raw identities in status');
  if(process.argv.includes('--runtime')){
    const {build}=await import('esbuild'),{Miniflare}=await import('miniflare');
    const code=await build({entryPoints:['workers/bgs-activity-reporting/index.js'],bundle:true,format:'esm',platform:'browser',write:false});
    const opts={modules:true,script:code.outputFiles[0].text,compatibilityDate:'2026-04-30',
      bindings:{BGS_ACTIVITY_PROJECTION_SECRET:secret,BGS_REPORTING_ADMIN_SECRET:admin,BGS_REPORTING_INTERNAL_SECRET:internal},
      kvNamespaces:['DAILY_ORDERS'],kvPersist:join(dir,'kv'),durableObjects:{
        COORD:{className:'BgsReportingCoordinatorNamespace',useSQLite:true},
        BGS_ENROLLED_SOURCE:{className:'BgsEnrolledActivitySourceNamespace',useSQLite:true},
        BGS_ACTIVITY_LEDGER:{className:'BgsActivityLedgerNamespace',useSQLite:true}},durableObjectsPersist:join(dir,'do'),cf:false};
    let coordinator,sources,ledger,registry,coordNs;
    async function open(){mf=new Miniflare(opts);coordNs=await mf.getDurableObjectNamespace('COORD');coordinator=coordNs.get(coordNs.idFromName(REPORTING_COORDINATOR));
      sources=await mf.getDurableObjectNamespace('BGS_ENROLLED_SOURCE');
      const ns=await mf.getDurableObjectNamespace('BGS_ACTIVITY_LEDGER');ledger=ns.get(ns.idFromName('mongrel-activity-intelligence-rehearsal-v1'));
      registry=await mf.getKVNamespace('DAILY_ORDERS');}
    function bound(ns,id){return ns.get(ns.idFromName(id));}
    const token='mscout_synthetic_private_bearer',otherToken='mscout_synthetic_wrong_owner',wrongToken='mscout_synthetic_wrong_token';
    const hash=t=>createHash('sha256').update(t).digest('hex');
    const registryValue={tokens:{a:{hash:hash(token),id:auth.id,ownerId:auth.ownerId,label:'Synthetic',scope:'trusted'},
      b:{hash:hash(otherToken),id:'other-token',ownerId:'other-owner',scope:'trusted'},
      c:{hash:hash(wrongToken),id:'wrong-token',ownerId:auth.ownerId,scope:'trusted'}}};
    async function call(stub,path,data,status=200,headers={}){
      const r=await stub.fetch('https://test.internal/'+path,{method:'POST',headers:{'Content-Type':'application/json',...headers},body:JSON.stringify(data)});
      const v=await r.json();assert.equal(r.status,status,JSON.stringify(v));return v;
    }
    const op=(path,data,status=200)=>call(coordinator,path,data,status,{'X-BGS-Reporting-Capability':admin});
    const scout=(data,status=200,t=token)=>call(coordinator,'scout',data,status,{Authorization:'Bearer '+t});
    await open();await registry.put('wolf-bgs-scout-tokens-v1',JSON.stringify(registryValue));
    assert.equal((await mf.dispatchFetch('https://public.test/scout',{method:'POST',body:'{}'})).status,404);
    await call(coordinator,'enroll',{ownerId:auth.ownerId},403);
    await call(bound(coordNs,'unexpected-coordinator'),'status',{},404,{'X-BGS-Reporting-Capability':admin});
    await scout(batch([mission(2,Date.now())]),403);
    const e=await op('enroll',{ownerId:auth.ownerId,tokenId:auth.id,seed,seedHash});assert.equal(e.phase,'active');
    assert.equal((await op('enroll',{ownerId:auth.ownerId,tokenId:auth.id,seed,seedHash})).unchanged,true);
    const ownerKey=e.ownerKey;
    await scout(batch([mission(2,Date.now())]),403,otherToken);
    await scout(batch([mission(2,Date.now())]),403,wrongToken);
    await scout(batch([mission(2,Date.now())]),401,'mscout_invalid');
    const report=batch([mission(2,Date.now())]);const ack=await scout(report);
    assert(ack.sourceCommitted);assert(!ack.deliveryConfirmed);assert(!ack.coverageComplete);
    assert.equal((await call(ledger,'inventory',{})).result.events,0);
    let status=(await op('status',{ownerKey})).result;
    assert.equal(status.source.pendingBatches,1);assert(status.source.databaseBytes>0&&status.source.databaseBytes<SOURCE_PHYSICAL_MAX_BYTES);
    await mf.dispose();mf=null;await open();
    assert.equal((await op('status',{ownerKey})).result.source.pendingBatches,1);
    assert((await op('drain',{ownerKey})).result.delivered);
    assert.equal((await call(ledger,'inventory',{})).result.events,1);
    await scout(report);assert.equal((await op('status',{ownerKey})).result.source.pendingBatches,0);
    assert.equal((await call(ledger,'inventory',{})).result.events,1);
    const bad=batch([{...mission(3,Date.now()),timestamp:'2026-12-28T00:00:00'}]);assert.equal((await scout(bad,422)).error,'report-clock-unqualified');
    status=(await op('status',{ownerKey})).result;assert(status.owners[0].gapUnresolved);assert.equal(status.owners[0].lastFailure.reason,'report-clock-unqualified');
    await op('pause',{ownerKey});await scout(report,403);await op('drain',{ownerKey},403);
    await op('resume',{ownerKey});assert((await scout(batch([]))).accepted);
    await call(bound(sources,'bgs-source-slot-1'),'status',{ownerId:auth.ownerId,data:{}},403);
    await call(bound(sources,'unknown-slot'),'initialize',{ownerId:'extra',data:{state:seed,seedHash}},404,{'X-BGS-Reporting-Capability':internal});
    const oversized={...seed,padding:'x'.repeat(SOURCE_PHYSICAL_MAX_BYTES+256*1024)};
    const held=await op('enroll',{ownerId:'large-private-owner',tokenId:'large-token',seed:oversized,seedHash:await digest(oversized)},503);
    assert.equal(held.error,'bridge-physical-capacity-held');
    const heldStatus=(await op('status',{})).result;assert.equal(heldStatus.allocatedSlots,2);
    assert(heldStatus.owners.some(r=>r.phase==='reserved'));
    const largeSource=await call(bound(sources,'bgs-source-slot-2'),'status',{ownerId:'large-private-owner',data:{}},200,{'X-BGS-Reporting-Capability':internal});
    assert(!largeSource.result.initialized);assert.equal(largeSource.result.pendingBatches,0);
    assert(largeSource.result.databaseBytes<SOURCE_PHYSICAL_MAX_BYTES);
    await op('enroll',{ownerId:'third-private-owner',tokenId:'third-token',seed,seedHash});
    assert.equal((await op('enroll',{ownerId:'fourth-private-owner',tokenId:'fourth-token',seed,seedHash},503)).error,'report-enrollment-capacity-held');
    assert.equal((await op('status',{})).result.reservedDatabaseBytes,REPORTING_RESERVED_BYTES);
    assert.deepEqual(JSON.parse(await registry.get('wolf-bgs-scout-tokens-v1')),registryValue);
    assert.equal((await registry.list()).keys.length,1); // no production rate/counter/activity keys written
    console.log('✓ actual local Durable Objects + real Scout token auth: fixed slot enrollment/access isolation, durable report vs ledger acknowledgement across restart, retry dedupe and gap/pause; oversized ordinary source SQLite write rolled back, reserved capacity retained; registry read-only, no public route');
  }
}finally{await mf?.dispose();db.close();rmSync(dir,{recursive:true,force:true});}
