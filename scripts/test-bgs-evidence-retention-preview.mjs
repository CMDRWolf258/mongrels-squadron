import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {nativeStorage} from './bgs-evidence-recovery.mjs';
import {buildRetentionPreview,replayAfterProspectiveFloor} from './bgs-evidence-retention-preview.mjs';
import {BgsActivityLedger,makeLedgerBatch} from '../lib/bgs-evidence-activity-ledger.js';
import {projectActivityLedgerDelta} from '../lib/bgs-evidence-activity.js';
import {BgsEvidenceStore} from '../lib/bgs-evidence-store.js';
import {prepareEvidenceCapture} from '../lib/bgs-evidence.js';
import {syntheticPair,MONGREL,iso} from './bgs-evidence-fixture.mjs';
const day=86400000,hour=3600000,from=Date.UTC(2026,8,1),to=from+2*day,now=Date.UTC(2026,11,28);
const activityDb=new DatabaseSync(':memory:'),historyDb=new DatabaseSync(':memory:');
try{
  const ledger=new BgsActivityLedger(nativeStorage(activityDb),{now:()=>from+3*day});
  const scope={owner:'private-archive-owner',secret:'private-archive-rehearsal-secret-only'},system='Synthetic 0',address='10000000000000000';
  const mission=(id,pips,overrides={})=>({type:'mission_inf',sourceEvent:'MissionCompleted',missionId:id,timestamp:iso(from+hour+id),
    system,systemAddress:address,station:'private-archive-station',effects:[{system,systemAddress:address,faction:MONGREL,infUnits:pips}],...overrides});
  const voucher=(i)=>({type:'bounties_redeemed',sourceEvent:'RedeemVoucher',timestamp:iso(from+2*hour+i),system,systemAddress:address,
    station:'private-archive-station',stationFaction:MONGREL,stationType:'Coriolis',amount:Number.MAX_SAFE_INTEGER-1,faction:MONGREL});
  const a=mission(1,3),b=mission(2,5),withdrawn=mission(3,4),disputed=mission(4,5),undated=mission(5,2),unassigned=mission(6,2,{effects:[{system,systemAddress:null,faction:MONGREL,infUnits:2}]});
  let sequence=0;
  const commit=async(events,excluded=[])=>{
    const p=(await projectActivityLedgerDelta({...scope,previous:null,events,excluded})).projection;
    return ledger.record(await makeLedgerBatch(p,++sequence));
  };
  await commit([a,b,withdrawn,disputed,unassigned,voucher(1),voucher(2),mission(7,3,{timestamp:iso(to+hour)})]);
  await commit([mission(4,7)],[withdrawn,undated]);
  // Current exact ledger has 8 dated rows including one outside the preview,
  // plus one undated tombstone. Existing events are not deleted by dry run.
  const history=new BgsEvidenceStore(nativeStorage(historyDb));
  const fixed=from+hour-5000;
  const pairs=[
    [syntheticPair({captureAt:from+hour,reportAt:fixed,systems:2}),'live',from+hour+1000],
    [syntheticPair({captureAt:from+2*hour,reportAt:fixed,systems:2}),'live',from+2*hour+1000],
    [syntheticPair({captureAt:from+3*hour,reportAt:fixed,systems:2,shift:2}),'live',from+3*hour+1000],
    [syntheticPair({captureAt:from+day+hour,reportAt:fixed,systems:2}),'archive',from+day+hour+1000],
    [syntheticPair({captureAt:to+hour,reportAt:to+hour-1000,systems:2}),'live',to+hour+1000]
  ];
  // Include one rejected board in a distinct capture so missing report is
  // represented as rejected evidence (not zero influence).
  const bad=syntheticPair({captureAt:from+day+2*hour,reportAt:from+day+2*hour-1000,systems:2});
  bad.boards.systems['Synthetic 1'].factions[0].influence=77;
  pairs.splice(4,0,[bad,'live',from+day+2*hour+1000]);
  for(const [pair,mode,received] of pairs){
    const prepared=await prepareEvidenceCapture({pair,mode,sourceRef:mode==='archive'?'a'.repeat(40):null},iso(received));
    history.record(prepared);
  }
  const priorActivity=activityDb.prepare('SELECT count(*) n FROM ledger_event').get().n;
  const priorCaptures=historyDb.prepare('SELECT count(*) n FROM evidence_capture').get().n;
  const priorReports=historyDb.prepare('SELECT count(*) n FROM evidence_report').get().n;
  // Prove the preview doesn't write even when both inputs reject all writes.
  activityDb.exec('PRAGMA query_only=ON');historyDb.exec('PRAGMA query_only=ON');
  const args={activityDb,historyDb,from,to,now,previousFloor:from};
  const preview=await buildRetentionPreview(args);
  assert(preview.verifiedArchiveRequired);assert.equal(preview.destructiveChangesAuthorized,false);
  assert.equal(preview.calibrationEligible,false);assert.equal(preview.tickConfirmed,false);
  assert.equal(preview.proposedReplayFloor,to);
  assert.equal(preview.activity.events,7);assert.equal(preview.activity.undatedRowsInSource,1);
  const pips=preview.activity.groups.find(g=>g.kind==='mission-inf'&&g.status==='reported');
  assert.equal(pips.sum,'8');assert.equal(pips.components,2);assert.equal(pips.unit,'pips');
  const credits=preview.activity.groups.find(g=>g.kind==='bounties-redeemed');
  assert.equal(credits.sum,(2n*BigInt(Number.MAX_SAFE_INTEGER-1)).toString());assert.equal(credits.unit,'credits');
  assert(preview.activity.groups.some(g=>g.state==='same-grade-content-review'&&g.status==='review'));
  assert(preview.activity.groups.some(g=>g.kind==='retracted-event'&&g.sum===null));
  assert(preview.activity.groups.some(g=>g.status==='unassigned'&&g.systemAddress===null));
  assert.equal(preview.history.captures,5);assert.equal(preview.history.entries,10);
  assert(preview.history.boards.some(g=>g.receiptStatus==='admitted'&&g.currentIssues.includes('same-report-clock-conflict')));
  assert(preview.history.boards.some(g=>g.receiptStatus==='repeated'&&g.repeats>0));
  assert(preview.history.boards.some(g=>g.receiptStatus==='rejected'&&g.newReports===0));
  assert(preview.history.factions.some(g=>g.mode==='archive'&&g.currentIssues.includes('same-report-clock-conflict')));
  assert(preview.history.factions.every(g=>g.min<=g.max&&g.samples>0&&g.firstStates.length===3&&g.lastStates.length===3));
  assert(!JSON.stringify(preview).includes('private-archive-owner'));assert(!JSON.stringify(preview).includes('private-archive-station'));
  assert.equal((await buildRetentionPreview(args)).previewHash,preview.previewHash);
  await assert.rejects(buildRetentionPreview({...args,previousFloor:from-day}),/floor-gap/);
  await assert.rejects(buildRetentionPreview({...args,from:now-day,to:now,previousFloor:null}),/invalid-window/);
  assert.equal(replayAfterProspectiveFloor({eventTime:iso(to-1)},to),'archive-review-required');
  assert.equal(replayAfterProspectiveFloor({eventTime:null,retired:true},to),'archive-review-required');
  assert.equal(replayAfterProspectiveFloor({eventTime:iso(to)},to),'detailed-window-candidate');
  assert.equal(activityDb.prepare('SELECT count(*) n FROM ledger_event').get().n,priorActivity);
  assert.equal(historyDb.prepare('SELECT count(*) n FROM evidence_capture').get().n,priorCaptures);
  assert.equal(historyDb.prepare('SELECT count(*) n FROM evidence_report').get().n,priorReports);
  console.log('✓ read-only 90-day retention preview: exact UTC boundary, per-type integer sums, unknown/unassigned/retracted/disputed activity, rejected/repeated and retroactively disputed faction history, no new tick claims, monotone proposed floor with late archive review, no source writes');
}finally{activityDb.close();historyDb.close();}
