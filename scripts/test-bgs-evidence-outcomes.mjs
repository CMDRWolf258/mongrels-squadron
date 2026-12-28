import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {mkdtempSync,rmSync,copyFileSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {nativeStorage} from './bgs-evidence-recovery.mjs';
import {BgsActivityLedger,makeLedgerBatch} from '../lib/bgs-evidence-activity-ledger.js';
import {activityArchiveReader,collectActivityArchive} from '../lib/bgs-evidence-activity-archive.js';
import {snapshotActivitySource,verifyActivityExport,restoreActivityExport} from './bgs-evidence-activity-archive.mjs';
import {BgsEvidenceStore} from '../lib/bgs-evidence-store.js';
import {prepareEvidenceCapture,digest,evidenceClock} from '../lib/bgs-evidence.js';
import {buildOutcomePreview} from './bgs-evidence-outcomes.mjs';
import {iso,ID,MONGREL,syntheticPair} from './bgs-evidence-fixture.mjs';
const dir=mkdtempSync(join(tmpdir(),'bgs-outcomes-')),from=Date.parse('2026-12-27T10:00:00Z'),to=from+8*3600000,now=to+3600000;
const source=join(dir,'source.sqlite'),backup=join(dir,'export.sqlite'),dest=join(dir,'restored.sqlite'),damaged=join(dir,'tampered.sqlite');
const owner=await digest('owner-a'),owner2=await digest('owner-b'),address='10000000000000000',system='Synthetic 0';
let a,h,restored,mf;
const mission=async(i,amount,time,overrides={})=>({eventKey:await digest('event-'+i),type:'mission_inf',evidence:'reconciled-source',time:evidenceClock(iso(time)).utc,trade:null,
  components:[{kind:'mission-inf',unit:'pips',amount,systemAddress:address,system,faction:MONGREL,status:'reported',reason:null,...overrides}]});
const insert=async(ledger,ownerKey,sequence,rows,tombstones=[])=>ledger.record(await makeLedgerBatch({version:2,ownerKey,rows:rows.sort((a,b)=>a.eventKey.localeCompare(b.eventKey)),tombstones:tombstones.sort()},sequence));
const meta={namespace:'synthetic-ledger',object:'local-test',bookmark:'synthetic-source-checkpoint',exportedAt:iso(now),incomplete:false};
try{
  a=new DatabaseSync(source);const storage=nativeStorage(a),ledger=new BgsActivityLedger(storage,{now:()=>now});
  const atStart=await mission(1,9,from),first=await mission(2,3,from+1000),atEnd=await mission(3,5,to),
    after=await mission(4,7,to+1000),wrong=await mission(5,4,from+2000,{systemAddress:'10000000000000001'}),
    unassigned=await mission(6,4,from+2000,{faction:null,status:'unassigned',reason:'unknown-faction'}),
    wrongName=await mission(7,4,from+2000,{system:'Other name'}),disputed=await mission(8,7,from+3000),
    retired=await mission(9,8,from+4000),otherFaction=await mission(10,2,from+5000,{faction:'Faction B'});
  await insert(ledger,owner,1,[atStart,first,atEnd,after,wrong,unassigned,wrongName,disputed,retired,otherFaction]);
  // Include both an authentic retraction and a same-grade content dispute.
  const correction={...disputed,components:[{...disputed.components[0],amount:6}]};
  const b2=await makeLedgerBatch({version:2,ownerKey:owner,rows:[correction],tombstones:[retired.eventKey]},2);
  assert.equal((await ledger.record(b2)).totals.disputed,1);
  await insert(ledger,owner2,1,await Promise.all(Array.from({length:33},(_,i)=>mission(100+i,1,from-10000-i))));
  const before=await snapshotActivitySource(a,meta);assert.equal(before.checkpoint.owners.length,2);assert.equal(before.checkpoint.events,43);assert(before.tables[1].pages>1);
  // A concurrent source record, even one not changing row count, invalidates
  // an in-progress source traversal.
  let changed=false;
  const reader=activityArchiveReader(storage.sql);
  await assert.rejects(collectActivityArchive({...reader,onPage:async()=>{if(!changed){changed=true;await insert(ledger,owner,3,[first]);}}}),/source-changed-or-incomplete/);
  const manifest=await snapshotActivitySource(a,meta);a.close();a=null;copyFileSync(source,backup);
  assert.equal((await verifyActivityExport(backup,manifest)).events,43);
  await assert.rejects(verifyActivityExport(backup,before),/source-mismatch/);
  copyFileSync(backup,damaged);let corrupt=new DatabaseSync(damaged);
  // Same owner sequence, receipt and row count but altered older payload.
  corrupt.prepare('UPDATE ledger_event SET payload=replace(payload,?,?) WHERE event_key=?').run('[0,3,','[0,9,',first.eventKey);corrupt.close();
  await assert.rejects(verifyActivityExport(damaged,manifest),/source-mismatch/);
  await assert.rejects(restoreActivityExport(damaged,manifest,dest),/source-mismatch/);assert(!existsSync(dest));
  await assert.rejects(restoreActivityExport(backup,{...manifest,source:{...meta,incomplete:true}},dest),/manifest-invalid/);
  assert((await restoreActivityExport(backup,manifest,dest)).restored);
  await assert.rejects(restoreActivityExport(backup,manifest,dest),/target-exists/);
  assert.equal((await verifyActivityExport(dest,manifest)).manifestHash,(await verifyActivityExport(backup,manifest)).manifestHash);
  restored=new DatabaseSync(dest);const restoredLedger=new BgsActivityLedger(nativeStorage(restored),{now:()=>now});
  assert.equal(restoredLedger.history({ownerKey:owner,from:from-1,to:now}).rows.find(x=>x.eventKey===disputed.eventKey).state,'same-grade-content-review');
  assert.equal(restoredLedger.history({ownerKey:owner,from:from-1,to:now}).rows.find(x=>x.eventKey===retired.eventKey).state,'retracted');
  const last=await makeLedgerBatch({version:2,ownerKey:owner,rows:[first],tombstones:[]},3);
  assert((await restoredLedger.record(last)).unchanged);await assert.rejects(restoredLedger.record(b2),/sequence-gap-or-stale/);
  assert.equal((await restoredLedger.record(await makeLedgerBatch({version:2,ownerKey:owner,rows:[retired],tombstones:[]},4))).totals.ignoredRetired,1);
  console.log('✓ activity archive: independent page hashes, 43 rows / multiple owners, changed source, payload tamper, incomplete export, exclusive reconstruction, preserved disputes, tombstones and retry sequence');
  h=new DatabaseSync(':memory:');let history=new BgsEvidenceStore(nativeStorage(h));
  async function capture(at,observation,shift,{legacy=false,mode='live',coverage=true}={}){
    const pair=syntheticPair({captureAt:at,reportAt:observation,shift});
    if(legacy){
      const board=pair.boards.systems[system];
      board.identityEvidence={contract:'vault-board-identity-v1',status:'verified',name:system,systemId:board.systemId,systemAddress:board.systemAddress,nodeCount:board.factionCount};
      delete board.factionsObservedAt;delete board.systemAddress;
      board.observationEvidence={...board.observationEvidence,status:'held',reason:'observation-clock-unqualified'};
    }
    if(!coverage)delete pair.boards.systems[system].observationEvidence;
    return history.record(await prepareEvidenceCapture({pair,mode,sourceRef:mode==='archive'?'a'.repeat(40):null},iso(at+1000)));
  }
  let start=await capture(from+1000,from,0),end=await capture(to+1000,to,1.4);
  const preview=(start,end)=>buildOutcomePreview({historyDb:h,activityDb:restored,systemId:ID(0),fromCaptureId:start.captureId,toCaptureId:end.captureId});
  let p=await preview(start,end);
  assert.equal(p.grade,'qualified-observation-window');assert.equal(p.differences.find(x=>x.faction===MONGREL).percentagePoints,1.4);
  assert.equal(p.activity.groups.find(x=>x.faction===MONGREL&&x.status==='reported').amount,'8');
  assert.equal(p.activity.groups.find(x=>x.faction==='Faction B').amount,'2');
  assert(p.activity.groups.some(x=>x.status==='review'&&x.amount===null));assert(p.activity.groups.some(x=>x.status==='historical-roster-review'));
  assert(p.activity.groups.some(x=>x.status==='identity-review'));assert.equal(p.activity.withdrawnInWindowAllSystems,1);
  // Cross a microsecond boundary within the same millisecond; SQL must
  // use full canonical event_time rather than rounded time_ms alone.
  const micro=await mission(500,1,from);
  micro.time='2026-12-27T10:00:00.000001Z';
  await insert(restoredLedger,owner,5,[micro]);
  const microPreview=await preview(start,end);
  assert.equal(microPreview.activity.groups.find(x=>x.faction===MONGREL&&x.status==='reported').amount,'9');
  assert.equal(p.calibrationEligible,false);assert.equal(p.tickConfirmed,false);assert.equal(p.automaticOrdersAuthorized,false);
  console.log('✓ qualified outcome: +1.4 influence points alongside 8 Mongrel mission INF pips; overlap, not causation; exact event time boundaries and attribution holds');
  // Archived materialized boards, unknown actual observation clock, and
  // repeated board retrievals. Separate DB avoids cross-generation issues.
  h.close();h=new DatabaseSync(':memory:');history=new BgsEvidenceStore(nativeStorage(h));
  start=await capture(from,from-3600000,0,{legacy:true,mode:'archive'});
  end=await capture(to,to-3600000,1.4,{legacy:true,mode:'archive'});
  p=await preview(start,end);assert.equal(p.grade,'retrieval-window-only');assert(p.uncertainty.includes('retrieval-times-not-observation-times'));
  const repeated=await capture(to+60000,to-3600000,1.4,{legacy:true,mode:'archive'});
  p=await preview(end,repeated);assert.equal(p.grade,'repeated-materialized-report');assert(p.uncertainty.includes('unchanged-report-does-not-establish-no-influence-change'));
  await capture(to+120000,to-3600000,3,{legacy:true,mode:'archive'});
  await assert.rejects(preview(start,end),/current-dispute/);
  console.log('✓ retrieval-only and repeated reports remain uncertain; later same-clock contradiction withdraws comparison');
  if(process.argv.includes('--runtime')){
    const {build}=await import('esbuild'),{Miniflare}=await import('miniflare');
    const code=await build({entryPoints:['workers/bgs-activity-ledger/index.js'],bundle:true,format:'esm',platform:'browser',write:false});
    const opts={modules:true,script:code.outputFiles[0].text,compatibilityDate:'2025-12-01',durableObjects:{LEDGER:{className:'BgsActivityLedgerNamespace',useSQLite:true}},durableObjectsPersist:join(dir,'do'),cf:false};
    async function open(){mf=new Miniflare(opts);const ns=await mf.getDurableObjectNamespace('LEDGER');const stub=ns.get(ns.idFromName('local-archive'));
      return async(path,data)=>{const response=await stub.fetch('https://internal/'+path,{method:'POST',body:JSON.stringify(data)});const result=await response.json();assert.equal(response.status,200,JSON.stringify(result));return result.result;};}
    let call=await open();
    const row=await mission(1000,4,Date.now()-1000);
    await call('record',await makeLedgerBatch({version:2,ownerKey:owner,rows:[row],tombstones:[]},1));
    const snap=()=>collectActivityArchive({checkpoint:()=>call('archive-checkpoint',{}),page:q=>call('archive-page',q)});
    const original=await snap();assert.equal(original.checkpoint.events,1);
    await mf.dispose();mf=null;call=await open();assert.deepEqual(await snap(),original);
    assert.equal((await mf.dispatchFetch('https://example.test/archive-page',{method:'POST',body:'{}'})).status,404);
    console.log('✓ actual local Durable Object: private bounded source traversal; exact hashes survive runtime restart; no public archive route');
  }
}finally{await mf?.dispose();a?.close();h?.close();restored?.close();rmSync(dir,{recursive:true,force:true});}
