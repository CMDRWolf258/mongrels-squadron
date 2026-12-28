import assert from 'node:assert/strict';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {build} from 'esbuild';
import {Miniflare} from 'miniflare';
import {createHmac} from 'node:crypto';
import {capturePublishedEvidence} from '../lib/bgs-evidence-capture.js';
import {syntheticPair,ID} from './bgs-evidence-fixture.mjs';
const dir=await mkdtemp(join(tmpdir(),'mongrel-bgs-evidence-'));
const bundle=await build({entryPoints:['workers/bgs-evidence/index.js'],bundle:true,format:'esm',platform:'browser',write:false});
const options={modules:true,script:bundle.outputFiles[0].text,compatibilityDate:'2025-12-01',
  durableObjects:{EVIDENCE:{className:'BgsEvidenceNamespace',useSQLite:true}},durableObjectsPersist:join(dir,'do'),cf:false};
let mf,stub;
async function open(){
  mf=new Miniflare(options);
  const ns=await mf.getDurableObjectNamespace('EVIDENCE');
  stub=ns.get(ns.idFromName('synthetic-evidence'));
}
async function call(path,data){
  const r=await stub.fetch('https://evidence.internal/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  return {status:r.status,body:await r.json()};
}
const now=Date.now(), first=syntheticPair({captureAt:now-360000,reportAt:now-480000,systems:269}),
  second=syntheticPair({captureAt:now-120000,reportAt:now-180000,systems:269,shift:1});
try{
  await open();
  const publicResponse=await mf.dispatchFetch('https://example.test/capture',{method:'POST',body:'{}'});
  assert.equal(publicResponse.status,404);
  assert.equal((await stub.fetch('https://evidence.internal/history')).status,405);
  assert.equal((await call('invalid',{})).status,404);
  assert.equal((await call('capture',{mode:'live',pair:{}})).status,422);
  assert.equal((await call('history',{systemId:'bad'})).status,422);
  const [a,b]=await Promise.all([call('capture',{mode:'live',pair:first}),call('capture',{mode:'live',pair:first})]);
  assert.equal(a.status,200,JSON.stringify(a.body));assert.equal(b.status,200,JSON.stringify(b.body));
  assert.equal(a.body.captureId,b.body.captureId);assert.equal(a.body.sequence,b.body.sequence);
  assert.equal(Number(a.body.unchanged)+Number(b.body.unchanged),1);
  assert.equal(a.body.totals.admitted,269);
  assert.equal((await call('capture',{mode:'live',pair:second})).body.totals.admitted,269);
  const copy=structuredClone(second);copy.boards.systems['Synthetic 268'].factions[0].influence+=2;copy.boards.systems['Synthetic 268'].factions[1].influence-=2;
  const changed=await call('capture',{mode:'live',pair:copy});
  assert.equal(changed.status,200);assert.equal(changed.body.generationConflict,true);
  assert(changed.body.entries.find(x=>x.systemId===ID(268)).reasons.includes('same-report-clock-conflict'));
  const history=(await call('history',{systemId:ID(268),limit:1})).body;
  assert.equal(history.observations.length,1);assert(!history.observations[0].comparisonEligible);
  const previous=(await call('history',{systemId:ID(268),limit:100,before:history.nextBefore})).body;
  assert.equal(previous.observations.length,2);
  assert(previous.observations[0].issues.includes('same-report-clock-conflict'));
  assert.equal(previous.observations[1].comparisonEligible,true);
  assert.equal(previous.observations[1].systemAddress,String(10000000000000000n+268n));
  assert.equal((await call('receipt',{captureId:a.body.captureId})).body.totals.admitted,269);
  assert.equal((await call('captures',{limit:2})).body.captures.length,2);
  await mf.dispose();mf=null;
  await open(); // actual DO persisted state across runtime restart
  assert.equal((await call('capture',{mode:'live',pair:first})).body.unchanged,true);
  assert.equal((await call('history',{systemId:ID(268)})).body.observations.length,3);
  assert.equal((await call('captures',{})).body.captures.length,3);
  // Test the actual adapter against another private object in this runtime.
  // The Pages KV read is a mock; namespace SQL and transactions are real.
  const namespace=await mf.getDurableObjectNamespace('EVIDENCE');
  const secret='local-only-evidence-qualification-credential';
  let published=first,clonedFallback=false,gets=0,calls=0;
  const env={BGS_PUBLISH_TOKEN:secret,DAILY_ORDERS:{async get(){gets++;return clonedFallback?null:JSON.stringify(published)}},
    ASSETS:{async fetch(url){return Response.json(new URL(url).pathname.endsWith('live-bgs.json')?published.presence:published.boards)}},
    BGS_EVIDENCE:{idFromName(name){assert.equal(name,'mongrel-bgs-evidence-v1');return namespace.idFromName(name)},
      get(id){calls++;return namespace.get(id)}}};
  async function send(pair=published,domain='mongrel-bgs-evidence-capture-v1\n',signingKey=secret){
    const raw=JSON.stringify(pair);
    const sign='v1='+createHmac('sha256',signingKey).update(domain+raw).digest('hex');
    const response=await capturePublishedEvidence({request:new Request('https://test.invalid/api/internal/bgs-evidence-capture',{method:'POST',headers:{'X-BGS-Signature':sign},body:raw}),env});
    return {status:response.status,body:await response.json()};
  }
  assert.equal((await capturePublishedEvidence({request:new Request('https://test.invalid/capture'),env})).status,405);
  assert.equal((await send()).body.error,'evidence-capture-disabled');
  assert.equal((await send(first,'mongrel-bgs-publish-v1\n')).status,401);
  assert.equal((await send(first,undefined,'wrong-secret')).status,401);
  assert.equal(gets,0);assert.equal(calls,0);
  env.BGS_EVIDENCE_MODE='capture';
  const configured=env.BGS_EVIDENCE;delete env.BGS_EVIDENCE;
  assert.equal((await send()).body.error,'evidence-storage-unconfigured');assert.equal(gets,0);
  env.BGS_EVIDENCE=configured;
  assert.equal((await send(second)).status,409);
  clonedFallback=true;assert.equal((await send(first)).status,409);clonedFallback=false;
  assert.equal(calls,0);
  const ack=await send(first);assert.equal(ack.status,200,JSON.stringify(ack.body));assert.equal(ack.body.totals.admitted,269);
  const retryAck=await send(first);assert.equal(retryAck.body.unchanged,true);assert.equal(retryAck.body.captureId,ack.body.captureId);
  const repeated=syntheticPair({captureAt:now-300000,reportAt:now-480000,systems:269});
  published=repeated;const repeatedAck=await send();assert.equal(repeatedAck.status,200,JSON.stringify(repeatedAck.body));
  assert.equal(repeatedAck.body.totals.repeatedReports,269);assert.equal(repeatedAck.body.totals.admitted,0);
  // A successful HTTP response is not a valid commit receipt by itself.
  env.BGS_EVIDENCE={idFromName:()=>1,get:()=>({fetch:async()=>Response.json({ok:true})})};
  assert.equal((await send()).body.error,'evidence-receipt-invalid');
  env.BGS_EVIDENCE={idFromName:()=>1,get:()=>({fetch:async()=>{throw Error('storage unavailable')}})};
  assert.equal((await send()).body.error,'evidence-storage-unconfirmed');
  console.log('✓ signed adapter: disabled and wrong-domain no calls, wrong pair/fallback rejected, live capture, duplicate receipt, repeated reports, invalid receipt and outage');
  console.log('✓ real local SQLite Durable Object: namespace only, 269 systems, concurrent duplicate capture, conflicting generation, pagination and restart');
}finally{if(mf)await mf.dispose();await rm(dir,{recursive:true,force:true});}
