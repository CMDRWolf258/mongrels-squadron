import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {nativeStorage} from './bgs-evidence-recovery.mjs';
import {projectActivityLedgerDelta} from '../lib/bgs-evidence-activity.js';
import {BgsActivityLedger,BgsActivityOutbox,makeLedgerBatch,LEDGER_MAX_BYTES,LEDGER_AGE_DAYS} from '../lib/bgs-evidence-activity-ledger.js';
import {ID,iso,MONGREL,syntheticPair} from './bgs-evidence-fixture.mjs';
import {prepareEvidenceCapture} from '../lib/bgs-evidence.js';
import {BgsEvidenceStore} from '../lib/bgs-evidence-store.js';

const now=Date.now(),day=86400000,t=iso(now-60000),dir=mkdtempSync(join(tmpdir(),'mongrel-bgs-ledger-'));
const scope={secret:'synthetic-activity-intelligence-scope-secret',owner:'synthetic-private-owner'},address='10000000000000000',system='Synthetic 0';
const mission=(id,overrides={})=>({type:'mission_inf',sourceEvent:'MissionCompleted',missionId:id,timestamp:t,
  system,systemAddress:address,station:'private-station',effects:[{system,systemAddress:address,faction:MONGREL,infUnits:3}],...overrides});
const scout=mission(10,{provisional:true,ingestSource:'scout-realtime'});
const confirmed=mission(10,{effects:[{system,systemAddress:address,faction:MONGREL,infUnits:5}]});
const legacyState=await projectActivityLedgerDelta({...scope,previous:null,events:[scout],includeExisting:true});
assert.equal(legacyState.projection.rows.length,1);
const ownerKey=legacyState.projection.ownerKey,key=legacyState.projection.rows[0].eventKey;
assert(!JSON.stringify(legacyState.projection).includes('private-station'));
assert(!JSON.stringify(legacyState.projection).includes('synthetic-private-owner'));
const unchanged=await projectActivityLedgerDelta({...scope,previous:legacyState.state,events:[scout]});
assert.equal(unchanged.projection.rows.length,0);
assert.deepEqual(unchanged.projection.tombstones,[]);
assert((await projectActivityLedgerDelta({...scope,previous:legacyState.state,events:[],includeExisting:true})).projection.rows.length===1);
const dbPath=join(dir,'ledger.sqlite'),outPath=join(dir,'outbox.sqlite');
let db,source,mf;
function open(){db=new DatabaseSync(dbPath);source=new DatabaseSync(outPath);return [new BgsActivityLedger(nativeStorage(db),{now:()=>now}),new BgsActivityOutbox(nativeStorage(source))];}
function close(){db.close();source.close();db=source=null;}
const window={ownerKey,from:now-day,to:now+300001,limit:100};
const allHistory=ledger=>{
  let after=null,result=[];
  do{const page=ledger.history({...window,after});result.push(...page.rows);after=page.nextAfter;}while(after);
  return result;
};
try{
  let [ledger,outbox]=open();
  const batch=await outbox.stage(legacyState.projection);
  assert.equal(await outbox.stage(legacyState.projection).then(b=>b.batchHash),batch.batchHash);
  const receipt=await ledger.record(batch);
  assert.equal(receipt.totals.inserted,1);
  assert.equal(ledger.history(window).rows[0].components[0].amount,3);
  const confirmedDelta=(await projectActivityLedgerDelta({...scope,previous:null,events:[confirmed]})).projection;
  assert.equal(confirmedDelta.rows[0].eventKey,key); // confirmation after rolling eviction
  await assert.rejects(outbox.stage(confirmedDelta),/outbox-pending/);
  assert.throws(()=>outbox.acknowledge({...receipt,batchHash:'f'.repeat(64)}),/receipt-mismatch/);
  close();[ledger,outbox]=open(); // delivery success, ack lost, both objects restart
  assert.equal(outbox.pending(ownerKey).batchHash,batch.batchHash);
  const replay=await ledger.record(outbox.pending(ownerKey));
  assert(replay.unchanged);assert.deepEqual({...replay,unchanged:false},receipt);
  outbox.acknowledge(replay);assert.equal(outbox.pending(ownerKey),null);assert(outbox.acknowledge(replay).unchanged);
  assert.equal(await outbox.stage(unchanged.projection),null);
  async function send(p){
    const b=await outbox.stage(p);assert(b);const r=await ledger.record(b);outbox.acknowledge(r);return r;
  }
  assert.equal((await send(confirmedDelta)).totals.updated,1);
  assert.equal(ledger.history(window).rows[0].components[0].amount,5);
  assert.equal((await send(legacyState.projection)).totals.ignoredLowerEvidence,1);
  assert.equal(ledger.history(window).rows[0].components[0].amount,5);
  assert.equal((await send(confirmedDelta)).totals.duplicates,1);
  const conflict=(await projectActivityLedgerDelta({...scope,previous:null,events:[mission(10,{effects:[{system,systemAddress:address,faction:MONGREL,infUnits:7}]})]})).projection;
  assert.equal((await send(conflict)).totals.disputed,1);
  assert.equal(ledger.history(window).rows[0].state,'same-grade-content-review');
  assert.equal(ledger.history(window).rows[0].components[0].status,'review');
  assert.equal((await send(confirmedDelta)).totals.duplicates,1);
  assert.equal(ledger.history(window).rows[0].state,'same-grade-content-review');
  const withdrawn=(await projectActivityLedgerDelta({...scope,previous:null,events:[],excluded:[confirmed]})).projection;
  assert.deepEqual(withdrawn.tombstones,[key]);
  assert.equal((await send(withdrawn)).totals.retracted,1);
  assert.equal((await send(confirmedDelta)).totals.ignoredRetired,1);
  assert.equal(ledger.history(window).rows[0].state,'retracted');
  const unseen=mission(11);
  await send((await projectActivityLedgerDelta({...scope,previous:null,events:[],excluded:[unseen]})).projection);
  assert.equal((await send((await projectActivityLedgerDelta({...scope,previous:null,events:[unseen]})).projection)).totals.ignoredRetired,1);
  const old=mission(12,{timestamp:iso(now-(LEDGER_AGE_DAYS+1)*day)});
  const future=mission(13,{timestamp:iso(now+day)});
  const unknown=mission(14,{timestamp:'unknown'});
  assert.equal((await send((await projectActivityLedgerDelta({...scope,previous:null,events:[old,future,unknown]})).projection)).totals.heldClockOrAge,3);
  assert.equal(ledger.inventory().events,2);

  // Cross-retention localized sale: no raw condition fields leave projection;
  // distinct commodity code and display-only IDs get the same occurrence/proof.
  const trade={type:'market_sell',sourceEvent:'MarketSell',timestamp:t,system,systemAddress:address,station:'Private Trade Port',
    stationFaction:MONGREL,stationType:'Coriolis',commodity:'Or localisé',count:10,total:10000,sellPrice:1000,
    avgPricePaid:500,costBasis:5000,profit:5000,profitKnown:true,tradeSource:'station_market',
    tradeSourceVerified:true,bgsTradeEligible:true,blackMarket:false,stolenGoods:false,saleOrdinal:1};
  const toProjection=async event=>(await projectActivityLedgerDelta({...scope,previous:null,events:[event]})).projection;
  const a=await toProjection({...trade,count:'10',total:'10000',sellPrice:'1000',provisional:true,ingestSource:'scout-realtime'}),b=await toProjection({...trade,commodityCode:'gold'});
  assert.notEqual(a.rows[0].eventKey,b.rows[0].eventKey);assert.deepEqual(a.rows[0].trade.group,b.rows[0].trade.group);
  assert.equal(a.rows[0].trade.proof,b.rows[0].trade.proof);assert(!JSON.stringify(a).includes(trade.commodity));assert(!JSON.stringify(a).includes(trade.station));
  await send(a);await send(b);await send(a);
  let trades=allHistory(ledger).filter(r=>r.type==='market_sell');
  assert.equal(trades.filter(r=>r.state==='alias-suppressed').length,1);
  assert.equal(trades.filter(r=>r.components[0].status==='reported').length,1);
  // A valid, different ordinal is a separate sale, not an alias.
  await send(await toProjection({...trade,commodityCode:'gold',saleOrdinal:2}));
  trades=allHistory(ledger).filter(r=>r.type==='market_sell');
  assert.equal(trades.filter(r=>r.components[0].status==='reported').length,2);
  // New contradictory coded claim in the same occurrence makes the mix held.
  await send(await toProjection({...trade,commodityCode:'silver',commodity:'Argent'}));
  trades=allHistory(ledger).filter(r=>r.type==='market_sell');
  assert.equal(trades.filter(r=>r.state==='trade-identity-review').length,3);
  assert.equal(trades.filter(r=>r.components[0].status==='reported').length,1);
  // A code enrichment that preserves the exact canonical ID, proof and
  // economic payload should not create a same-grade conflict. A later
  // display-only repeat must not discard the proved code.
  const codeDb=new DatabaseSync(':memory:'),codeStore=new BgsActivityLedger(nativeStorage(codeDb),{now:()=>now});
  const beforeCode=await toProjection({...trade,commodity:'Gold',saleOrdinal:4});
  const afterCode=await toProjection({...trade,commodity:'Gold',commodityCode:'gold',saleOrdinal:4});
  assert.equal(beforeCode.rows[0].eventKey,afterCode.rows[0].eventKey);
  await codeStore.record(await makeLedgerBatch(beforeCode,1));
  assert.equal((await codeStore.record(await makeLedgerBatch(afterCode,2))).totals.updated,1);
  assert.equal((await codeStore.record(await makeLedgerBatch(beforeCode,3))).totals.duplicates,1);
  assert.equal(codeStore.history(window).rows[0].components[0].status,'reported');codeDb.close();
  // Source delta is bounded before ordinary 1,000 event retention.
  const many=Array.from({length:1005},(_,i)=>mission(1000+i,{timestamp:iso(now-500000+i*300)}));
  const projected=await projectActivityLedgerDelta({...scope,previous:null,events:many});
  assert.equal(projected.state.events.length,1000);assert.equal(projected.projection.rows.length,1005);
  const saved=await send(projected.projection);assert.equal(saved.totals.inserted,1005);
  const priorRecordCount=ledger.inventory().events;
  assert.equal((await send((await projectActivityLedgerDelta({...scope,previous:null,events:[many[0]]})).projection)).totals.duplicates,1);
  assert.equal(ledger.inventory().events,priorRecordCount);
  assert.equal((await projectActivityLedgerDelta({...scope,previous:projected.state,events:[]})).projection.rows.length,0);
  assert.equal(allHistory(ledger).length,1010); // unknown tombstone has no event time
  const other=(await projectActivityLedgerDelta({...scope,owner:'other-owner',previous:null,events:[many[0]]})).projection;
  assert.notEqual(other.ownerKey,ownerKey);
  await send(other);assert.equal(ledger.history({...window,ownerKey:other.ownerKey}).rows.length,1);
  // Payload corruption, missing sequence and older replay are refused.
  const extra=structuredClone(confirmedDelta);extra.rows[0].rawJournal='must not persist';
  await assert.rejects(makeLedgerBatch(extra,1),/event-invalid/);
  const forged=structuredClone(await makeLedgerBatch(confirmedDelta,saved.sequence+100));
  forged.projection.rows[0].components[0].amount=4;
  await assert.rejects(ledger.record(forged),/batch-hash-mismatch/);
  await assert.rejects(ledger.record(await makeLedgerBatch(confirmedDelta,saved.sequence+100)),/sequence-gap-or-stale/);
  await assert.rejects(ledger.record(batch),/sequence-gap-or-stale/);
  // Deliberately small byte budget: all row writes and sequence roll back.
  const tiny=new DatabaseSync(':memory:'),small=new BgsActivityLedger(nativeStorage(tiny),{maxBytes:128*1024,now:()=>now});
  const first=await makeLedgerBatch(projected.projection,1);
  await assert.rejects(small.record(first),/capacity-held/);
  assert.equal(small.inventory().events,0);assert.equal(small.inventory().owners,0);
  const tinyGood=await makeLedgerBatch(legacyState.projection,1);assert.equal((await small.record(tinyGood)).totals.inserted,1);tiny.close();
  const outTinyDb=new DatabaseSync(':memory:'),outTiny=new BgsActivityOutbox(nativeStorage(outTinyDb),{maxBytes:64*1024});
  await assert.rejects(outTiny.stage(projected.projection),/capacity-held/);assert.equal(outTiny.pending(ownerKey),null);
  assert.equal((await outTiny.stage(legacyState.projection)).sequence,1);outTinyDb.close();
  // Same receipt after physical restart, account scope, data cap, no partial delivery.
  console.log('✓ durable source outbox and ledger: exact retry after lost ack/restart, monotone sequence, no duplicate or lower-grade overwrite, same-grade disputes, terminal retractions, 1,005 pre-retention events, cross-retention trade aliases, distinct ordinals, budget rollback, owner scope');
  console.log('Ledger inventory sample: '+JSON.stringify(ledger.inventory()));
  close();

  // Measured synthetic SQLite space. 30 owners, 1,000 distinct events each,
  // two compact mission effects per event, real indexes and owner receipts.
  // Cost sample only: not live squad count/usage or observed activity rate.
  const scaleDb=new DatabaseSync(join(dir,'volume.sqlite')),scale=new BgsActivityLedger(nativeStorage(scaleDb),{now:()=>now});
  const startBytes=scale.inventory().databaseBytes,started=performance.now();
  for(let i=0;i<30;i++){
    const events=Array.from({length:1000},(_,j)=>mission(100000+j,{timestamp:iso(now-day/2+j*100),effects:[
      {system:'Synthetic '+(j%291),systemAddress:String(10000000000000000n+BigInt(j%291)),faction:MONGREL,infUnits:3},
      {system:'Synthetic '+((j+1)%291),systemAddress:String(10000000000000000n+BigInt((j+1)%291)),faction:'Secondary faction',infUnits:2}
    ]}));
    const p=(await projectActivityLedgerDelta({...scope,owner:'synthetic-owner-'+i,previous:null,events})).projection;
    const r=await scale.record(await makeLedgerBatch(p,1));assert.equal(r.totals.inserted,1000);
  }
  const inventory=scale.inventory(),delta=inventory.databaseBytes-startBytes;
  assert.equal(inventory.events,30000);assert(delta<30000*650);
  const perEvent=delta/30000;
  console.log('Activity volume: '+JSON.stringify({events:inventory.events,owners:inventory.owners,databaseBytes:inventory.databaseBytes,incrementalBytesPerEvent:Math.round(perEvent),candidateCapBytes:LEDGER_MAX_BYTES,modeled90Days1000PerDayBytes:Math.ceil(perEvent*90000),elapsedMs:Math.round(performance.now()-started)}));
  scaleDb.close();

  // Measure 291 complete four-faction boards, 12 captures: completely
  // changed vs identical provider reports re-retrieved. Immutable receipts
  // are still retained, even if the report is already stored.
  for(const variant of ['changed','unchanged']){
    const d=new DatabaseSync(':memory:'),store=new BgsEvidenceStore(nativeStorage(d));
    const baseBytes=store.captures().databaseBytes;let newReports=0,repeatedReports=0;
    for(let i=0;i<12;i++){
      const captureAt=now-(12-i)*360000,reportAt=variant==='changed'?captureAt-1000:now-12*360000-1000;
      const pair=syntheticPair({captureAt,reportAt,systems:291,shift:variant==='changed'?i%10:0});
      for(const board of Object.values(pair.boards.systems)){
        const [own,other]=board.factions;
        board.factions=[own,...Array.from({length:3},(_,j)=>({...other,name:'Faction '+j,influence:other.influence/3}))];
        board.factionCount=4;board.observationEvidence.nodeCount=4;board.observationEvidence.totalCount=4;
      }
      const r=store.record(await prepareEvidenceCapture({pair,mode:'live',sourceRef:null},iso(now)));
      newReports+=r.totals.newReports;repeatedReports+=r.totals.repeatedReports;
    }
    const growth=store.captures().databaseBytes-baseBytes;
    console.log('History volume: '+JSON.stringify({variant,systems:291,captures:12,newReports,repeatedReports,modeledDayBytes:growth,modeled90DaysBytes:growth*90}));
    assert(variant==='changed'?newReports===3492:newReports===291);d.close();
  }

  if(process.argv.includes('--runtime')){
    const {build}=await import('esbuild'),{Miniflare}=await import('miniflare');
    const code=await build({entryPoints:['workers/bgs-activity-ledger/index.js'],bundle:true,format:'esm',platform:'browser',write:false});
    const options={modules:true,script:code.outputFiles[0].text,compatibilityDate:'2025-12-01',durableObjects:{
      LEDGER:{className:'BgsActivityLedgerNamespace',useSQLite:true},OUTBOX:{className:'BgsActivityOutboxNamespace',useSQLite:true}},durableObjectsPersist:join(dir,'do'),cf:false};
    let l,o;
    async function openRuntime(){mf=new Miniflare(options);const ln=await mf.getDurableObjectNamespace('LEDGER'),on=await mf.getDurableObjectNamespace('OUTBOX');
      l=ln.get(ln.idFromName('synthetic-squad'));o=on.get(on.idFromName('synthetic-source'));}
    async function call(stub,path,data,status=200){const r=await stub.fetch('https://ledger.internal/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
      const body=await r.json();assert.equal(r.status,status,JSON.stringify(body));return body.result;}
    await openRuntime();
    assert.equal((await mf.dispatchFetch('https://example.test/stage',{method:'POST',body:'{}'})).status,404);
    const pending=await call(o,'stage',legacyState.projection),firstReceipt=await call(l,'record',pending);assert.equal(firstReceipt.totals.inserted,1);
    await mf.dispose();mf=null;await openRuntime();
    const retry=await call(l,'record',await call(o,'pending',{ownerKey}));assert(retry.unchanged);
    await call(o,'ack',retry);assert.equal(await call(o,'pending',{ownerKey}),null);
    const b2=await call(o,'stage',confirmedDelta),r2=await call(l,'record',b2);assert.equal(r2.totals.updated,1);
    await call(o,'ack',r2);
    assert.equal((await call(l,'history',window)).rows[0].components[0].amount,5);
    assert.equal((await call(l,'inventory',{})).events,1);
    console.log('✓ actual local SQLite Durable Objects: separated private outbox/ledger, persisted pending batch and original commit across runtime restart, exact retry then confirmation, no public route');
  }
}finally{if(mf)await mf.dispose();if(db)db.close();if(source)source.close();rmSync(dir,{recursive:true,force:true});}
