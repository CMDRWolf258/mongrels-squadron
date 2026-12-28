// First read-only outcome investigation. Observed board changes and reported
// squad activity are two different kinds of evidence, not a BGS response model.
import {writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {digest,evidenceClock,validDigest,validProviderId,compareEvidenceReports,EVIDENCE_SOURCE} from '../lib/bgs-evidence.js';
import {MAX_DATABASE_BYTES} from '../lib/bgs-evidence-store.js';
import {decodeLedgerEvent} from '../lib/bgs-evidence-activity-ledger.js';
import {openActivityExport} from './bgs-evidence-activity-archive.mjs';
import {readOnly,currentIssues} from './bgs-evidence-retention-preview.mjs';
const fail=x=>{throw new TypeError('outcomes-'+x)};
const MAX_EVENTS=50000,MAX_GROUPS=2000,MAX_WINDOW=48*3600000;
const lower=x=>typeof x==='string'?x.trim().toLowerCase().replace(/\s+/g,' '):null;
const uncertaintyReasons=new Set(['provider-observation-clock-unavailable','provider-board-contract-unqualified','provider-connection-coverage-unverified','archive-not-live']);
const safeClock=t=>evidenceClock(t)?.utc;
function load(db,id,systemId){
  const c=db.prepare('SELECT * FROM evidence_capture WHERE capture_id=?').get(id);
  if(!c)fail('capture-not-found');
  const receipt=JSON.parse(c.receipt_json),entries=receipt.entries?.filter(e=>e.systemId===systemId);
  if(receipt.captureId!==id||receipt.sequence!==c.seq||receipt.mode!==c.mode||receipt.boardsGeneratedAt!==c.boards_generated||
     receipt.presenceGeneratedAt!==c.presence_generated||receipt.receivedAt!==c.received_at||receipt.generationConflict||receipt.lateCapture||
     !safeClock(c.boards_generated)||!safeClock(c.presence_generated)||!safeClock(c.received_at)||!['live','archive'].includes(c.mode))fail('capture-unqualified');
  if(entries?.length!==1)fail('board-not-found-or-ambiguous');
  const e=entries[0];
  if(!validDigest(e.reportId)||!['held','admitted','repeated'].includes(e.status)||!Array.isArray(e.reasons)||
     e.reasons.some(r=>!uncertaintyReasons.has(r)))fail('board-held-for-review');
  const r=db.prepare('SELECT * FROM evidence_report WHERE report_id=?').get(e.reportId);
  if(!r||r.system_id!==systemId||r.first_capture>c.seq)fail('report-link-invalid');
  const first=db.prepare('SELECT * FROM evidence_capture WHERE seq=?').get(r.first_capture);
  if(!first)fail('report-link-invalid');
  const [name,systemAddress,clockBasis,raw,revision,items]=JSON.parse(r.report_json);
  if(!systemAddress||!/^[1-9][0-9]{0,19}$/.test(systemAddress)||BigInt(systemAddress)>18446744073709551615n||
     lower(name)!==r.name_key||lower(e.name)!==r.name_key||!safeClock(raw)||!safeClock(revision)||
     !['vault-faction-observation','legacy-materialized-revision'].includes(clockBasis)||
     !Array.isArray(items)||items.length<1||items.length>12)fail('identity-or-clock-unqualified');
  const issues=currentIssues(db,r,first,systemAddress);
  if(issues.some(x=>x!=='not-live-admitted')||
    db.prepare('SELECT 1 FROM evidence_capture WHERE mode=? AND presence_generated=? AND boards_generated=? AND seq<>? LIMIT 1').get(c.mode,c.presence_generated,c.boards_generated,c.seq))fail('current-dispute');
  const rows=items.map(([name,influence,active,pending,recovering,clock])=>{
    if(!lower(name)||!Number.isFinite(influence)||influence<0||influence>100||![active,pending,recovering].every(a=>Array.isArray(a)&&a.every(x=>typeof x==='string'))||!evidenceClock(clock))fail('faction-invalid');
    return {name,key:lower(name),influence,active,pending,recovering};
  });
  if(new Set(rows.map(x=>x.key)).size!==rows.length||Math.abs(rows.reduce((n,x)=>n+x.influence,0)-100)>0.15000001)fail('faction-roster-invalid');
  const admission=db.prepare('SELECT capture_seq FROM evidence_admission WHERE report_id=?').get(r.report_id);
  return {source:EVIDENCE_SOURCE,systemId,systemAddress,name,nameKey:r.name_key,clockBasis,clock:evidenceClock(raw),revisionClock:evidenceClock(revision),
    rows,comparisonEligible:issues.length===0&&e.reasons.length===0&&c.mode==='live'&&first.mode==='live',
    admissionSequence:admission?.capture_seq??null,reportId:r.report_id,captureId:id,sequence:c.seq,mode:c.mode,
    generatedAt:c.boards_generated,receivedAt:c.received_at,receiptStatus:e.status,reasons:e.reasons};
}
function attributions(db,a,from,to){
  const roster=new Map(a.rows.map(x=>[x.key,x.name])),groups=new Map();let scanned=0,undated=0,withdrawnInWindow=0,unlocated=0;
  // The candidate stores opaque owner keys; no commander identity is returned.
  const q=db.prepare('SELECT * FROM ledger_event WHERE time_ms>=? AND time_ms<=? AND event_time>? AND event_time<=? ORDER BY owner_id,event_key LIMIT ?');
  for(const raw of q.iterate(evidenceClock(from).ms,evidenceClock(to).ms,from,to,MAX_EVENTS+1)){
    if(++scanned>MAX_EVENTS)fail('activity-limit-narrow-window');
    const e=decodeLedgerEvent(raw);
    if(!e.type||!e.evidence||evidenceClock(e.time)?.ms!==raw.time_ms)fail('activity-clock-invalid');
    if(e.state==='retracted'){withdrawnInWindow++;continue;}
    for(const c of e.components){
      if(c.systemAddress!==a.systemAddress){
        if(!c.systemAddress)unlocated++;
        continue; // No name-only joining or other-system amount leakage.
      }
      const exactName=lower(c.system)===a.nameKey,faction=roster.get(lower(c.faction))??null;
      const usable=exactName&&!!faction&&c.status==='reported'&&e.state==='reported-evidence';
      // Holds/exclusions are never summed as work; unknown faction remains
      // unattributed. Units/source grades are never collapsed to a score.
      const status=usable?'reported':!exactName?'identity-review':!faction?'historical-roster-review':c.status==='reported'?'review':c.status;
      const descriptor={faction:exactName?faction:null,kind:c.kind,unit:c.unit,sourceGrade:e.evidence,status};
      const k=JSON.stringify(descriptor);
      if(!groups.has(k)){if(groups.size>=MAX_GROUPS)fail('group-limit');groups.set(k,{...descriptor,components:0,amount:0n});}
      const g=groups.get(k);g.components++;
      if(usable){if(!Number.isSafeInteger(c.amount)||c.amount<=0)fail('activity-amount-invalid');g.amount+=BigInt(c.amount);}
    }
  }
  undated=db.prepare('SELECT count(*) n FROM ledger_event WHERE time_ms IS NULL').get().n;
  return {groups:[...groups.entries()].sort(([x],[y])=>x.localeCompare(y)).map(([,g])=>({...g,amount:g.status==='reported'?g.amount.toString():null})),
    withdrawnInWindowAllSystems:withdrawnInWindow,undatedRowsAllSystems:undated,unlocatedComponentsAllSystems:unlocated,
    coverage:'unverified',historicalRoster:'matching-endpoint-names-only-not-continuous-proof',noReportedWorkIsNotZeroActivity:true};
}
export async function buildOutcomePreview({historyDb,activityDb,systemId,fromCaptureId,toCaptureId}){
  if(!validProviderId(systemId)||!validDigest(fromCaptureId)||!validDigest(toCaptureId)||fromCaptureId===toCaptureId)fail('query-invalid');
  const a=load(historyDb,fromCaptureId,systemId.toLowerCase()),b=load(historyDb,toCaptureId,systemId.toLowerCase());
  if(a.mode!==b.mode||a.sequence>=b.sequence||a.generatedAt>=b.generatedAt||a.systemAddress!==b.systemAddress||a.nameKey!==b.nameKey)fail('pair-identity-or-generation');
  if(a.rows.length!==b.rows.length||a.rows.some((f,i)=>f.key!==b.rows[i].key))fail('roster-changed');
  const strict=compareEvidenceReports(a,b);
  const sameReport=a.reportId===b.reportId;
  // Different retrieval generations of the same materialized report never
  // prove a new observation. Any true-clock comparison that fails must not
  // be promoted to the same confidence through a retrieval fallback.
  const grade=strict.comparable?'qualified-observation-window':sameReport?'repeated-materialized-report':'retrieval-window-only';
  const from=strict.comparable?a.clock.utc:a.generatedAt,
    to=strict.comparable?b.clock.utc:b.generatedAt;
  if(to<=from||evidenceClock(to).ms-evidenceClock(from).ms>MAX_WINDOW)fail('window-gap');
  const differences=b.rows.map((f,i)=>({faction:f.name,startInfluence:a.rows[i].influence,endInfluence:f.influence,
    percentagePoints:Math.round((f.influence-a.rows[i].influence)*1e6)/1e6,startStates:a.rows[i].active,endStates:f.active}));
  const output={version:1,systemId:a.systemId,system:a.name,systemAddress:a.systemAddress,grade,mode:a.mode,
    from,to,boundary:'event time (start, end]',
    endpoints:[a,b].map(x=>({captureId:x.captureId,reportId:x.reportId,generatedAt:x.generatedAt,receivedAt:x.receivedAt,reportedClock:x.clock.raw,clockBasis:x.clockBasis,status:x.receiptStatus,reasons:x.reasons})),
    differences,activity:attributions(activityDb,a,from,to),uncertainty:['opposition-and-other-commanders-unknown','activity-coverage-unverified','endpoint-roster-only','no-causal-attribution',
      ...(strict.comparable?[]:['retrieval-times-not-observation-times',strict.reason]),...(sameReport?['unchanged-report-does-not-establish-no-influence-change']:[])],
    tickConfirmed:false,calibrationEligible:false,automaticOrdersAuthorized:false};
  return {...output,previewHash:await digest(output)};
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  let historyDb,activityDb;
  try{
    const [history,activity,systemId,fromCaptureId,toCaptureId,output,...extra]=process.argv.slice(2);
    if(!output||extra.length)fail('usage-history-activity-system-from-to-output');
    historyDb=readOnly(history,MAX_DATABASE_BYTES);activityDb=openActivityExport(activity);
    const result=await buildOutcomePreview({historyDb,activityDb,systemId,fromCaptureId,toCaptureId});
    writeFileSync(output,JSON.stringify(result)+'\n',{flag:'wx',mode:0o600});
    console.log(JSON.stringify({grade:result.grade,previewHash:result.previewHash,calibrationEligible:false}));
  }catch(e){console.error('Outcome preview held:',/^outcomes-[a-z-]+$/.test(e.message)?e.message:e.name);process.exitCode=1;}
  finally{historyDb?.close();activityDb?.close();}
}
