import assert from 'node:assert/strict';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {build} from 'esbuild';
import {Miniflare} from 'miniflare';
import {mergeEventsWithResult,getEvents,getEventStoreMeta} from '../lib/frontier.js';
import {durableActivityCall,readActivityState,ACTIVITY_PREFIX,ACTIVITY_NEW_OWNER_PREFIX} from '../lib/activity-storage.js';
import {onRequestPost} from '../functions/api/operations/scout-activity.js';

const dir=await mkdtemp(join(tmpdir(),'mongrel-activity-'));
const bundle=await build({entryPoints:['workers/activity-store/index.js'],bundle:true,format:'esm',platform:'browser',write:false});
const options={modules:true,script:bundle.outputFiles[0].text,compatibilityDate:'2025-12-01',
  durableObjects:{ACTIVITY_STORE:{className:'MemberActivityStore',useSQLite:true}},
  durableObjectsPersist:join(dir,'do'),kvNamespaces:['DAILY_ORDERS'],kvPersist:join(dir,'kv'),
  cf:false};
let mf;
async function open(){
  mf=new Miniflare(options);
  return {ACTIVITY_STORE:await mf.getDurableObjectNamespace('ACTIVITY_STORE'),
    DAILY_ORDERS:await mf.getKVNamespace('DAILY_ORDERS'),ACTIVITY_STORE_MODE:'freeze'};
}
const owner='synthetic-owner';
const event=i=>({type:'bounties_redeemed',sourceEvent:'RedeemVoucher',
  timestamp:new Date(Date.UTC(2026,11,16,10,0,i)).toISOString(),system:'Diaba',systemAddress:123,
  station:'Port',stationFaction:'Mongrels',amount:i+100});
const seed={version:3,events:[event(0)],lastScoutActivityAt:null,legacyMetadata:{preserve:true}};
try{
  let env=await open();
  await env.DAILY_ORDERS.put(ACTIVITY_PREFIX+owner,JSON.stringify(seed));
  assert.deepEqual(await getEvents(env,owner),seed.events);
  await assert.rejects(mergeEventsWithResult(env,owner,[event(1)]),/writes_frozen/);
  await durableActivityCall(env,owner,'initialize',{state:seed});
  await durableActivityCall(env,owner,'initialize',{state:seed});
  assert.deepEqual(await durableActivityCall(env,owner,'read'),seed);
  await assert.rejects(durableActivityCall(env,owner,'initialize',{state:{...seed,events:[]}}),/409/);
  env.ACTIVITY_STORE_MODE='durable';
  // Use actual Scout authentication and ingestion handler alongside the
  // Frontier shared merge path, overlapping the two independent requests.
  const token='mscout_'+'z'.repeat(43);
  const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(token)))].map(x=>x.toString(16).padStart(2,'0')).join('');
  await env.DAILY_ORDERS.put('wolf-bgs-scout-tokens-v1',JSON.stringify({tokens:{qa:{id:'qa',label:'fixture',hash,ownerId:owner,scope:'trusted'}}}));
  const live={event:'RedeemVoucher',timestamp:event(1).timestamp,system:'Diaba',systemAddress:123,
    station:'Port',stationType:'Coriolis',stationFaction:'Mongrels',voucherType:'bounty',amount:101};
  const request=()=>new Request('https://offline.invalid/api/operations/scout-activity',{method:'POST',
    headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
    body:JSON.stringify({kind:'activity_batch',events:[live]})});
  const [scout,frontier]=await Promise.all([onRequestPost({request:request(),env}),mergeEventsWithResult(env,owner,[event(2)])]);
  const receipt=await scout.json();
  assert.equal(scout.status,200);
  assert.equal(receipt.added,1);
  assert.equal(frontier.added,1);
  assert.deepEqual((await getEvents(env,owner)).map(e=>e.amount).sort((a,b)=>a-b),[100,101,102]);
  assert.equal((await getEventStoreMeta(env,owner)).lastScoutActivityAt,live.timestamp);
  // R3: confirm the exact authenticated voucher, then retry. Both
  // adapter modes share this reconciliation; compare confirmed flags after
  // restart below. A replay cannot reduce the verified contribution.
  for(const [i,type,voucherType] of [[1,'bounties_redeemed','bounty'],[2,'combat_bonds_redeemed','combatbond']]){
    const authoritative={...event(50+i),type,amount:10000000,stationType:'Coriolis',
      factions:[{faction:'Mongrels',amount:10000000}]};
    const provisional={...authoritative,provisional:true,ingestSource:'scout-realtime'};
    const id='qa-confirmed-'+i;
    for(const batch of [[provisional],[authoritative],[provisional],[authoritative]]){
      const result=await mergeEventsWithResult(env,id,batch);
      assert.equal(result.events.length,1);
    }
    const verified=await mergeEventsWithResult(env,id,[provisional]);
    assert.equal(verified.events[0].provisional,undefined);
    assert.equal(verified.events[0].amount,10000000);
    assert.equal(verified.changed,false);
  }
  // More parallel writes from independent callers, with retries.
  const results=await Promise.all(Array.from({length:12},(_,i)=>mergeEventsWithResult(env,owner,[event(i+3)])));
  assert.equal(results.reduce((n,r)=>n+r.added,0),12);
  assert.equal((await getEvents(env,owner)).length,15);
  assert.equal((await onRequestPost({request:request(),env})).status,200);
  assert.equal((await getEvents(env,owner)).length,15);
  assert.deepEqual(await env.DAILY_ORDERS.get(ACTIVITY_PREFIX+owner,{type:'json'}),seed,'Legacy backup must remain unchanged');
  assert.equal((await readActivityState(env,owner)).legacyMetadata.preserve,true);
  await env.DAILY_ORDERS.put(ACTIVITY_PREFIX+'not-migrated',JSON.stringify(seed));
  await assert.rejects(getEvents(env,'not-migrated'),/migration_required/);
  await assert.rejects(getEvents({...env,ACTIVITY_STORE:undefined},owner),/binding_missing/);
  await mergeEventsWithResult(env,'new-owner',[event(30)]);
  assert.equal((await getEvents(env,'new-owner')).length,1);
  assert.equal(await env.DAILY_ORDERS.get(ACTIVITY_NEW_OWNER_PREFIX+'new-owner'),'1');
  assert.equal((await getEvents(env,owner)).length,15);
  // Exact persisted snapshots survive a complete runtime restart.
  const prior=await readActivityState(env,owner);
  await mf.dispose();mf=null;
  env=await open();env.ACTIVITY_STORE_MODE='durable-readonly';
  assert.deepEqual(await readActivityState(env,owner),prior);
  assert.equal((await getEvents(env,'new-owner')).length,1);
  for(const i of [1,2]){
    const rows=await getEvents(env,'qa-confirmed-'+i);
    assert.equal(rows.length,1);
    assert.equal(rows[0].provisional,undefined);
    assert.equal(rows[0].amount,10000000);
  }
  await assert.rejects(mergeEventsWithResult(env,owner,[event(40)]),/writes_frozen/);
  // Cross multiple storage chunks, then shrink via authoritative exclusion.
  env.ACTIVITY_STORE_MODE='durable';
  const large=Array.from({length:50},(_,i)=>({...event(i),station:'Long station '+i,extra:'a'.repeat(2500)}));
  await mergeEventsWithResult(env,'large-owner',large);
  assert.equal((await getEvents(env,'large-owner')).length,50);
  await mergeEventsWithResult(env,'large-owner',[],large.slice(1));
  assert.equal((await getEvents(env,'large-owner')).length,1);
  assert.equal((await mf.dispatchFetch('https://offline.invalid/initialize',{method:'POST',body:'{}'})).status,404);
  console.log('QA-B: real local Durable Object overlap, idempotency, owner isolation, migration, restart, frozen writes and multi-chunk storage passed');
}finally{
  if(mf)await mf.dispose();
  await rm(dir,{recursive:true,force:true});
}
