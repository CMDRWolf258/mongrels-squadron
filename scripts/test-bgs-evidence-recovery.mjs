import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {mkdtempSync,rmSync,readFileSync,writeFileSync,copyFileSync,mkdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {prepareEvidenceCapture} from '../lib/bgs-evidence.js';
import {BgsEvidenceStore} from '../lib/bgs-evidence-store.js';
import {BgsEvidenceRecovery,TABLES,batchHash} from '../lib/bgs-evidence-recovery.js';
import {nativeStorage,buildRecoveryBundle,reconstructRecoveryBundle,readRecoveryBatches} from './bgs-evidence-recovery.mjs';
import {syntheticPair,ID,iso} from './bgs-evidence-fixture.mjs';

const dir=mkdtempSync(join(tmpdir(),'mongrel-recovery-'));
const source=join(dir,'original.sqlite'),bundleDir=join(dir,'bundle'),target=join(dir,'restored.sqlite');
const now=Date.parse('2026-12-27T22:00:00Z'),h=3600000;
const pair=(at,report,shift=0)=>syntheticPair({captureAt:at,reportAt:report,systems:135,shift});
const cap=(p,mode='live')=>prepareEvidenceCapture({pair:p,mode,sourceRef:mode==='archive'?'a'.repeat(40):null},iso(now));
const inventory=db=>TABLES.map(t=>db.prepare('SELECT * FROM '+t.name+' ORDER BY '+t.order).all());
let mf;
try{
  const db=new DatabaseSync(source),s=new BgsEvidenceStore(nativeStorage(db));
  const first=s.record(await cap(pair(now-5*h,now-6*h)));
  s.record(await cap(pair(now-4*h,now-6*h)));
  const second=s.record(await cap(pair(now-3*h,now-4*h,1)));
  const conflicting=s.record(await cap(pair(now-2*h,now-4*h,2)));
  assert(conflicting.entries.some(e=>e.reasons.includes('same-report-clock-conflict')));
  const legacy=pair(now-h,now-2*h,3),board=legacy.boards.systems['Synthetic 0'];
  board.identityEvidence={contract:'vault-board-identity-v1',status:'verified',systemId:board.systemId,name:board.name,systemAddress:board.systemAddress,nodeCount:board.factionCount};
  board.systemAddress=null;board.factionsObservedAt=null;board.observationEvidence={...board.observationEvidence,status:'held',reason:'observation-clock-unqualified'};
  legacy.boards.systems['Synthetic 1'].factions[0].influence=3;
  const last=s.record(await cap(legacy,'archive'));
  assert.equal(last.entries[0].status,'held');assert(last.totals.rejected>0);
  const expected=inventory(db),history=s.history({systemId:ID(0)}),receipt=s.receipt({captureId:first.captureId});
  db.close();
  const metadata={namespace:'synthetic-private',object:'synthetic-object',bookmark:'synthetic-bookmark',exportedAt:iso(now),incomplete:false,expectedCapture:{id:last.captureId,sequence:last.sequence}};
  await assert.rejects(buildRecoveryBundle({sourceFile:source,metadata:{...metadata,incomplete:true},bundleDir:join(dir,'bad')}),/export-metadata/);
  await assert.rejects(buildRecoveryBundle({sourceFile:source,metadata:{...metadata,expectedCapture:{id:first.captureId,sequence:first.sequence}},bundleDir:join(dir,'old')}),/export-not-at-expected-receipt/);
  await assert.rejects(buildRecoveryBundle({sourceFile:source,metadata:{...metadata,expectedFileSha256:'0'.repeat(64)},bundleDir:join(dir,'hash')}),/export-file-hash/);
  const bad=join(dir,'tampered.sqlite');copyFileSync(source,bad);
  const corrupt=new DatabaseSync(bad);
  corrupt.prepare("UPDATE evidence_report SET report_json=json_set(report_json,'$[5][0][1]',5,'$[5][1][1]',95) WHERE seq=1").run();corrupt.close();
  await assert.rejects(buildRecoveryBundle({sourceFile:bad,metadata,bundleDir:join(dir,'corrupt')}),/report-digest/);
  const original=readFileSync(source),manifest=await buildRecoveryBundle({sourceFile:source,metadata,bundleDir});
  assert.equal(manifest.lastCapture.id,last.captureId);
  const batches=[];for await(const b of readRecoveryBatches(bundleDir))batches.push(b);
  assert(batches.length>10);
  const result=await reconstructRecoveryBundle({bundleDir,targetFile:target});
  assert(result.sealed);assert.deepEqual(result.lastCapture,metadata.expectedCapture);
  const restoredDb=new DatabaseSync(target),restored=new BgsEvidenceRecovery(nativeStorage(restoredDb));
  assert.deepEqual(inventory(restoredDb),expected);
  assert.deepEqual(restored.history({systemId:ID(0)}),history);
  assert.deepEqual(restored.receipt({captureId:first.captureId}),receipt);
  assert((await restored.append(batches[0])).unchanged);
  restoredDb.close();
  await assert.rejects(reconstructRecoveryBundle({bundleDir,targetFile:target}),/EEXIST/);
  assert.deepEqual(readFileSync(source),original);

  const incompleteDir=join(dir,'incomplete');mkdirSync(incompleteDir);
  copyFileSync(join(bundleDir,'manifest.json'),join(incompleteDir,'manifest.json'));
  writeFileSync(join(incompleteDir,'batches.ndjson'),JSON.stringify(batches[0])+'\n');
  const interrupted=join(dir,'interrupted.sqlite');
  await assert.rejects(reconstructRecoveryBundle({bundleDir:incompleteDir,targetFile:interrupted}));
  const continued=new DatabaseSync(interrupted),r=new BgsEvidenceRecovery(nativeStorage(continued));
  assert.equal(r.inventory().sealed,false);assert.throws(()=>r.history({systemId:ID(0)}),/not-sealed/);
  assert.throws(()=>r.seal(),/incomplete/);
  assert((await r.begin(manifest)).unchanged);
  await assert.rejects(r.begin({...manifest,source:{...manifest.source,bookmark:'different'}}),/different-manifest/);
  await assert.rejects(r.append(batches.at(-1)),/batch-order/);
  const modified=structuredClone(batches[0]);modified.rows[0][1]='f'.repeat(64);
  await assert.rejects(r.append(modified),/batch-hash-mismatch/);
  modified.hash=await batchHash(modified);
  await assert.rejects(r.append(modified),/retry-conflict/);
  for(const b of batches)await r.append(b);
  assert(r.seal().sealed);assert.deepEqual(inventory(continued),expected);continued.close();
  console.log('✓ offline export and reconstruction: high-water, checksum, semantic digest, all five tables, original receipts, disputed history, no overwrite, interrupted restore and exact retry');

  // Replay the checked-in real archived pair without treating materialized
  // revisions as live observations. Exercise mixed historical metadata.
  const fallback={presence:JSON.parse(readFileSync(new URL('../data/live-bgs.json',import.meta.url))),boards:JSON.parse(readFileSync(new URL('../data/live-bgs-boards.json',import.meta.url)))};
  const archiveFile=join(dir,'archive.sqlite'),archiveDb=new DatabaseSync(archiveFile),archiveStore=new BgsEvidenceStore(nativeStorage(archiveDb));
  const archive=archiveStore.record(await cap(fallback,'archive')),archiveRows=inventory(archiveDb);archiveDb.close();
  assert.equal(archive.totals.admitted,0);
  const archiveBundle=join(dir,'archive-bundle'),archiveTarget=join(dir,'archive-restored.sqlite');
  await buildRecoveryBundle({sourceFile:archiveFile,metadata:{...metadata,expectedCapture:{id:archive.captureId,sequence:archive.sequence}},bundleDir:archiveBundle});
  await reconstructRecoveryBundle({bundleDir:archiveBundle,targetFile:archiveTarget});
  const archiveRestored=new DatabaseSync(archiveTarget);assert.deepEqual(inventory(archiveRestored),archiveRows);archiveRestored.close();
  console.log('✓ checked-in archived pair restored with '+archive.totals.systems+' systems; zero admitted observations');

  if(process.argv.includes('--runtime')){
    const {build}=await import('esbuild'),{Miniflare}=await import('miniflare');
    const code=await build({entryPoints:['workers/bgs-evidence-recovery/index.js'],bundle:true,format:'esm',platform:'browser',write:false});
    const options={modules:true,script:code.outputFiles[0].text,compatibilityDate:'2025-12-01',durableObjects:{RECOVERY:{className:'BgsEvidenceRecoveryNamespace',useSQLite:true}},durableObjectsPersist:join(dir,'do'),cf:false};
    let stub;
    async function open(){mf=new Miniflare(options);const ns=await mf.getDurableObjectNamespace('RECOVERY');stub=ns.get(ns.idFromName('synthetic-recovery'));}
    async function call(path,data,status=200){
      const response=await stub.fetch('https://recovery.internal/'+path,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(data)});
      const body=await response.json();assert.equal(response.status,status,JSON.stringify(body));return body;
    }
    await open();
    assert.equal((await mf.dispatchFetch('https://example.test/begin',{method:'POST',body:'{}'})).status,404);
    await call('capture',{},404);
    await call('begin',manifest);await call('append',batches[0]);await call('seal',{},422);await call('history',{systemId:ID(0)},422);
    await mf.dispose();mf=null;await open();
    assert((await call('begin',manifest)).result.unchanged);
    assert((await call('append',batches[0])).result.unchanged);
    await call('append',modified,422);
    for(const b of batches.slice(1))await call('append',b);
    assert.deepEqual((await call('seal',{})).result,result);
    assert.deepEqual((await call('history',{systemId:ID(0)})).result,history);
    assert.deepEqual((await call('receipt',{captureId:first.captureId})).result,receipt);
    console.log('✓ isolated local Durable Object restore: public routes denied, no capture endpoint, partial recovery persisted across restart, seal and receipts match native restore');
  }
}finally{if(mf)await mf.dispose();rmSync(dir,{recursive:true,force:true});}
