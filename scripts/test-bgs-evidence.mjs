import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {prepareEvidenceCapture,evidenceClock,compareEvidenceReports,MAX_SYSTEMS,vaultBoardIdentity,vaultBoardObservation,vaultBoardCoverage} from '../lib/bgs-evidence.js';
import {BgsEvidenceStore,EvidenceCapacityError,DEFAULT_CAPTURE_BUDGET_BYTES,MAX_DATABASE_BYTES} from '../lib/bgs-evidence-store.js';
import {iso,ID,syntheticPair} from './bgs-evidence-fixture.mjs';

const now=Date.parse('2026-12-27T22:00:00Z'), hour=3600000;
const cap=(p,mode='live',when=now,ref=mode==='archive'?'a'.repeat(40):null)=>prepareEvidenceCapture({pair:p,mode,sourceRef:ref},iso(when));
const pair=(at,report,shift=0,systems=1)=>syntheticPair({captureAt:at,reportAt:report,shift,systems});
function storage(db=new DatabaseSync(':memory:')){
  db.exec('PRAGMA foreign_keys=ON');
  let fail=null;
  return {db,inject(fn){fail=fn;},sql:{
    get databaseSize(){return db.prepare('PRAGMA page_count').get().page_count*db.prepare('PRAGMA page_size').get().page_size;},
    exec(query,...args){if(fail?.(query,args))throw Error('injected SQL failure');return {toArray:()=>db.prepare(query).all(...args)};},
  },transactionSync(fn){db.exec('BEGIN IMMEDIATE');try{const r=fn();db.exec('COMMIT');return r;}catch(e){db.exec('ROLLBACK');throw e;}}};
}
// SQLite adapter must execute writes immediately even if consumers ignore
// the returned cursor; this models the real sql.exec API, not mock persistence.
function realStorage(db){
  const s=storage(db),orig=s.sql.exec;
  s.sql.exec=(q,...a)=>{const rows=orig(q,...a).toArray();return {toArray:()=>rows};};return s;
}
assert.equal(evidenceClock('2026-12-27T11:00:00.123456-06:00').utc,'2026-12-27T17:00:00.123456Z');
assert.equal(evidenceClock('2026-12-27T17:00:00.123456').utc,null);
assert.equal(evidenceClock('2026-12-27T17:00:00-00:00').utc,null);
for(const bad of ['2026-02-30T00:00:00Z','2026-12-27T25:00:00Z','2026-12-27T17:00:00+14:01','2026-12-27 17:00:00','2026-12-27T17:00:00.1234567Z'])assert.equal(evidenceClock(bad),null,bad);
const A=pair(now-4*hour,now-5*hour),B=pair(now-2*hour,now-3*hour,1);
const a=await cap(A),b=await cap(B);
assert.deepEqual(a.rows[0].baseReasons,[]);
const s=realStorage(),store=new BgsEvidenceStore(s);
assert.equal(store.maxBytes,512*1024**2);assert.equal(store.maxBytes,DEFAULT_CAPTURE_BUDGET_BYTES);
assert(MAX_DATABASE_BYTES>DEFAULT_CAPTURE_BUDGET_BYTES);
assert.throws(()=>new BgsEvidenceStore(realStorage(),{maxBytes:MAX_DATABASE_BYTES+1}),/invalid-evidence-capacity/);
const ra=store.record(a);
assert.equal(ra.totals.admitted,1);
const retry=await cap(A,'live',now+hour);assert.equal(retry.captureId,a.captureId);
assert.deepEqual(store.record(retry),{...ra,unchanged:true});
const reorder=structuredClone(A);
reorder.boards.systems['Synthetic 0'].factions.reverse();
for(const f of reorder.boards.systems['Synthetic 0'].factions)f.updatedAt=f.updatedAt.replace('.000Z','.000000+00:00');
assert.equal((await cap(reorder)).captureId,a.captureId);
const sameReport=pair(now-3*hour,now-5*hour);
const same=store.record(await cap(sameReport));assert.equal(same.totals.newReports,0);assert.equal(same.entries[0].status,'repeated');
assert.equal(store.record(b).totals.admitted,1);
let h=store.history({systemId:ID(0)}).observations;
assert.equal(h.length,2);assert(h.every(x=>x.comparisonEligible));
const delta=compareEvidenceReports(h[1],h[0]);assert(delta.comparable);assert.equal(delta.tickConfirmed,false);assert.equal(delta.calibrationEligible,false);
assert.equal(delta.differences.find(x=>x.faction.includes('Mongrels')).percentagePoints,1);
assert.equal(store.history({systemId:ID(0),limit:1}).nextBefore,h[0].sequence);
assert.equal(store.history({systemId:ID(0),limit:1,before:h[0].sequence}).observations[0].reportId,h[1].reportId);
const late=store.record(await cap(pair(now-hour,now-4*hour,2)));assert(late.entries[0].reasons.includes('late-source-observation'));assert.equal(late.totals.admitted,0);
const conflict=store.record(await cap(pair(now-0.5*hour,now-3*hour,3)));assert(conflict.entries[0].reasons.includes('same-report-clock-conflict'));
h=store.history({systemId:ID(0)}).observations;
assert.equal(h.filter(x=>x.issues.includes('same-report-clock-conflict')).length,2);
assert.equal(compareEvidenceReports(h.find(x=>x.reportId===a.rows[0].report.reportId),h.find(x=>x.reportId===b.rows[0].report.reportId)).comparable,false);
// Same generation but different payload in an independent database revokes
// prior comparability even if conflicting report time differs.
const s2=realStorage(),store2=new BgsEvidenceStore(s2);
store2.record(a);
const variant=store2.record(await cap(pair(now-4*hour,now-6*hour,4)));
assert(variant.generationConflict);assert(variant.lateCapture);
assert(store2.history({systemId:ID(0)}).observations.every(x=>x.issues.includes('capture-generation-conflict')));
assert.equal(store2.receipt({captureId:a.captureId}).totals.admitted,1); // immutable historical receipt
// Offline SQLite backup/restore qualification. This is not a live
// Cloudflare export or a test of its point-in-time recovery facilities.
const backupDir=mkdtempSync(join(tmpdir(),'bgs-evidence-backup-'));
try{
  const file=join(backupDir,'evidence.sqlite');
  s2.db.prepare('VACUUM INTO ?').run(file);
  const restored=realStorage(new DatabaseSync(file));
  try{
    assert.equal(restored.db.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
    assert.equal(restored.db.prepare('PRAGMA foreign_key_check').all().length,0);
    const restoredStore=new BgsEvidenceStore(restored);
    assert.deepEqual(restoredStore.history({systemId:ID(0)}),store2.history({systemId:ID(0)}));
    assert.deepEqual(restoredStore.receipt({captureId:a.captureId}),store2.receipt({captureId:a.captureId}));
    assert.equal(restoredStore.record(a).unchanged,true);
    assert.equal(restoredStore.record(b).totals.admitted,1);
    assert.equal(store2.receipt({captureId:b.captureId}),null);
  }finally{restored.db.close();}
}finally{rmSync(backupDir,{recursive:true,force:true})}
console.log('✓ local SQLite backup restored independently; integrity, foreign keys, disputed history, receipts and idempotency verified');
// Stable provider identity is not a numeric Frontier system address.
// Same normalized name on different IDs, or renamed ID, holds both.
const renamed=pair(now-hour,now-2*hour,5);
renamed.presence.systems[0].name='Other system';renamed.boards.systems['Other system']=renamed.boards.systems['Synthetic 0'];
delete renamed.boards.systems['Synthetic 0'];renamed.boards.systems['Other system'].name='Other system';
const rc=store2.record(await cap(renamed));assert(rc.entries[0].reasons.includes('cross-capture-identity-conflict'));
assert(store2.history({systemId:ID(0)}).observations.every(x=>!x.comparisonEligible));
const aliases=pair(now-1000,now-2000,0,2);aliases.boards.systems['Synthetic 1'].systemId=ID(0);
assert((await cap(aliases)).rows.every(r=>r.report===null));
const sameAddress=pair(now-1000,now-2000,0,2);
sameAddress.boards.systems['Synthetic 1'].systemAddress=sameAddress.boards.systems['Synthetic 0'].systemAddress;
assert((await cap(sameAddress)).rows.every(r=>r.report===null));
// Non-eligible data can be preserved, not admitted; structural corruption
// cannot become an observation.
for(const [name,mutate,reason,rejected] of [
  ['naive observation',p=>{const x=p.boards.systems['Synthetic 0'];x.factionsObservedAt=x.factionsObservedAt.replace('Z','');},'ambiguous-observation-clock',false],
  ['bare clock and address',p=>{delete p.boards.systems['Synthetic 0'].observationEvidence;},'provider-board-contract-unqualified',false],
  ['inconsistent proof count',p=>{p.boards.systems['Synthetic 0'].observationEvidence.totalCount=3;},'provider-board-contract-unqualified',false],
  ['revision-only',p=>{delete p.boards.systems['Synthetic 0'].factionsObservedAt;},'provider-observation-clock-unavailable',false],
  ['address rounded',p=>{p.boards.systems['Synthetic 0'].systemAddress=10000000000000000;},'frontier-address-unverified',false],
  ['future',p=>{const x=p.boards.systems['Synthetic 0'];x.factionsObservedAt=iso(now+1000);},'future-source-observation',false],
  ['old',p=>{const x=p.boards.systems['Synthetic 0'];x.factionsObservedAt=iso(now-37*hour);},'old-source-observation',false],
  ['sum',p=>{p.boards.systems['Synthetic 0'].factions[0].influence=1;},'influence-total-not-normalized',true],
  ['missing row',p=>{p.boards.systems['Synthetic 0'].factionCount=3;},'incomplete-board',true],
  ['bad source',p=>{p.boards.systems['Synthetic 0'].factions[0].source='Manual';},'invalid-or-duplicate-faction-row',true],
  ['stale',p=>{p.boards.systems['Synthetic 0'].stale=true;},'source-row-unqualified',true],
  ['id missing',p=>{p.boards.systems['Synthetic 0'].systemId=null;},'ambiguous-system-identity',true],
  ['invalid state',p=>{p.boards.systems['Synthetic 0'].factions[0].pendingStates='War';},'invalid-or-duplicate-faction-row',true],
]){
  const p=pair(now-10000,now-20000);mutate(p);const r=(await cap(p)).rows[0];
  assert(r.baseReasons.includes(reason),name+': '+r.baseReasons);assert.equal(r.report===null,rejected,name);
}
// Same-query board identity may qualify without a dedicated observation
// timestamp. Retain exact uint64 as text without admitting the report.
function identityOnly(board){
  const address=board.systemAddress;
  board.identityEvidence={contract:'vault-board-identity-v1',status:'verified',systemId:board.systemId,name:board.name,systemAddress:address,nodeCount:board.factionCount};
  board.systemAddress=null;board.factionsObservedAt=null;
  board.observationEvidence={...board.observationEvidence,status:'held',reason:'observation-clock-unqualified'};
}
const materialized=pair(now-1000,now-2000,0,2);
Object.values(materialized.boards.systems).forEach(identityOnly);
const legacy=materialized.boards.systems['Synthetic 0'];
assert.equal(vaultBoardIdentity(legacy),'10000000000000000');
assert(vaultBoardCoverage(legacy));
assert.equal(vaultBoardObservation(legacy).qualified,false);
assert.equal(vaultBoardObservation(legacy).clock,null);
const weakerCapture=await cap(materialized);
assert.equal(weakerCapture.rows[0].report.systemAddress,'10000000000000000');
assert.equal(weakerCapture.rows[0].report.clockBasis,'legacy-materialized-revision');
assert(weakerCapture.rows[0].baseReasons.includes('provider-observation-clock-unavailable'));
assert(!weakerCapture.rows[0].baseReasons.includes('frontier-address-unverified'));
assert(!weakerCapture.rows[0].baseReasons.includes('provider-connection-coverage-unverified'));
const weakerStore=new BgsEvidenceStore(realStorage());
const weakReceipt=weakerStore.record(weakerCapture);
assert.equal(weakReceipt.totals.held,2);assert.equal(weakReceipt.totals.admitted,0);
assert.equal(weakerStore.history({systemId:ID(0)}).observations[0].comparisonEligible,false);
assert.equal(weakerStore.history({systemId:ID(0)}).observations[0].systemAddress,'10000000000000000');
assert(weakerStore.record(weakerCapture).unchanged);
for(const mutate of [
    board=>board.identityEvidence.systemAddress=10000000000000000,
    board=>board.identityEvidence.nodeCount=3,
    board=>board.identityEvidence.name='Wrong',
    board=>board.identityEvidence.systemId=ID(1),
    board=>board.observationEvidence.connectionComplete=false,
    board=>board.observationEvidence.totalCount=3,
    board=>board.factionsObservedAt=iso(now-2000),
    board=>board.stale=true,
]){
  const invalid=structuredClone(materialized);const bad=invalid.boards.systems['Synthetic 0'];mutate(bad);
  assert.equal(vaultBoardIdentity(bad),null);
  assert.equal((await cap(invalid)).rows.find(r=>r.name==='Synthetic 0').report,null);
}
const duplicate=structuredClone(materialized);
duplicate.boards.systems['Synthetic 1'].identityEvidence.systemAddress=legacy.identityEvidence.systemAddress;
assert((await cap(duplicate)).rows.every(r=>r.report===null));
const mixedIdentity=pair(now-1000,now-2000,0,2);
identityOnly(mixedIdentity.boards.systems['Synthetic 0']);
mixedIdentity.boards.systems['Synthetic 0'].identityEvidence.systemAddress=mixedIdentity.boards.systems['Synthetic 1'].systemAddress;
assert((await cap(mixedIdentity)).rows.every(r=>r.report===null));
// Materialized revision clocks can legitimately be old, mixed or naive;
// only an explicit provider observation clock plus exact address qualifies.
const mixed=pair(now-10000,now-20000);
mixed.boards.systems['Synthetic 0'].factions[0].updatedAt='2026-11-01T11:22:33.123456';
assert.deepEqual((await cap(mixed)).rows[0].baseReasons,[]);
const capped=pair(now-10000,now-20000);
{
  const board=capped.boards.systems['Synthetic 0'],f=board.factions[1];
  board.factions=[board.factions[0],...Array.from({length:11},(_,i)=>({...f,name:'Faction '+i,influence:70/11}))];board.factionCount=12;
  assert((await cap(capped)).rows[0].baseReasons.includes('provider-board-limit-reached'));
  board.observationEvidence.nodeCount=12;board.observationEvidence.totalCount=12;
  assert.deepEqual((await cap(capped)).rows[0].baseReasons,[]);
}
const unknownAddress=pair(now-10000,now-20000);
unknownAddress.boards.systems['Synthetic 0'].systemAddress='18446744073709551616';
assert((await cap(unknownAddress)).rows[0].baseReasons.includes('frontier-address-unverified'));
const addressStore=new BgsEvidenceStore(realStorage());
addressStore.record(a);
const otherAddress=pair(now-10000,now-20000);
otherAddress.boards.systems['Synthetic 0'].systemAddress='18446744073709551615';
assert(addressStore.record(await cap(otherAddress)).entries[0].reasons.includes('cross-capture-identity-conflict'));
assert(addressStore.history({systemId:ID(0)}).observations.every(x=>!x.comparisonEligible));
const lab=pair(now-10000,now-20000);lab.presence.systems[0].name='Mandalore';
lab.boards.systems.Mandalore=lab.boards.systems['Synthetic 0'];delete lab.boards.systems['Synthetic 0'];lab.boards.systems.Mandalore.name='Mandalore';
assert.equal((await cap(lab)).rows[0].report,null);
const partial=structuredClone(A);partial.boards.syncOk=false;await assert.rejects(cap(partial),/invalid-published-pair/);
await assert.rejects(cap(pair(now+1000,now)),/invalid-capture-clock/);
await assert.rejects(cap(A,'archive',now,null),/invalid-capture-provenance/);
const overflow=pair(now-10000,now-20000,0,MAX_SYSTEMS+1);await assert.rejects(cap(overflow),/invalid-capture-clock/);
assert.throws(()=>store.history({systemId:'123'}),/invalid-history-query/);
assert.throws(()=>store.captures({limit:10000}),/invalid-capture-query/);
// Roll back a partial receipt and insertion, then retry the same batch.
const fault=realStorage(),faultStore=new BgsEvidenceStore(fault),multi=await cap(pair(now-1000,now-2000,0,3));
let n=0;fault.inject(q=>q.includes('INSERT INTO evidence_report')&&++n===2);
assert.throws(()=>faultStore.record(multi),/injected SQL failure/);
fault.inject(null);assert.equal(faultStore.captures().captures.length,0);
assert.equal(faultStore.history({systemId:ID(0)}).observations.length,0);
assert.equal(faultStore.record(multi).totals.admitted,3);
// Reopening on same database must not reinsert or change receipts.
assert(new BgsEvidenceStore(fault).record(multi).unchanged);
const capacity=new BgsEvidenceStore(fault,{maxBytes:1});
assert(capacity.record(multi).unchanged);assert.throws(()=>capacity.record(a),EvidenceCapacityError);
assert.equal(faultStore.captures().captures.length,1);
// The real checked-in fallback is replayed as archive evidence, never a
// current valid tick. Publication/source timestamps are kept distinct.
const fallback={presence:JSON.parse(readFileSync(new URL('../data/live-bgs.json',import.meta.url))),boards:JSON.parse(readFileSync(new URL('../data/live-bgs-boards.json',import.meta.url)))};
const archive=await cap(fallback,'archive',now);
const archiveStore=new BgsEvidenceStore(realStorage()),receipt=archiveStore.record(archive);
assert.equal(receipt.totals.systems,fallback.presence.requestedSystems);
assert.equal(receipt.totals.admitted,0);
assert.equal(receipt.totals.newReports+receipt.totals.rejected,receipt.totals.systems);
assert(archiveStore.record(archive).unchanged);
console.log('Archive replay: '+JSON.stringify(receipt.totals)+'; databaseBytes='+archiveStore.captures().databaseBytes);
// Upper-bound throughput/space sample for real schema: 269 fully changed
// synthetic complete boards per capture; 12 captures in a modeled day.
const loadStore=new BgsEvidenceStore(realStorage()),start=performance.now();
for(let i=0;i<12;i++){
  const time=now-(12-i)*300000;
  const modeled=pair(time,time-1000,(i%10),269);
  for(const board of Object.values(modeled.boards.systems)){
    const [own,other]=board.factions;
    board.factions=[own,...Array.from({length:3},(_,j)=>({...other,name:'Faction '+j,influence:other.influence/3}))];
    board.factionCount=4;board.observationEvidence.nodeCount=4;board.observationEvidence.totalCount=4;
  }
  const r=loadStore.record(await cap(modeled));
  assert.equal(r.totals.admitted,269);
}
const inventory=loadStore.captures({limit:10});assert.equal(inventory.captures.length,10);assert.equal(loadStore.captures({before:inventory.nextBefore}).captures.length,2);
assert.equal(loadStore.history({systemId:ID(268)}).observations.length,12);
console.log('Modeled day: 3228 new board reports, '+inventory.databaseBytes+' SQLite bytes; '+Math.round(performance.now()-start)+' ms local; not live Cloudflare usage.');
console.log('✓ evidence clock, admission, retries, conflicts, late reports, identity/lab isolation, atomic failure, bounded reads, archive and volume replay');
