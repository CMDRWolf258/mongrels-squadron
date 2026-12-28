// Read-only offline dry run. No SQL DELETE/UPDATE, no archive upload, no new
// production stores, no permission to compact. Input SQLite exports must be
// obtained and verified separately before an eventual compaction operation.
import {DatabaseSync} from 'node:sqlite';
import {existsSync,statSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {decodeLedgerEvent,LEDGER_AGE_DAYS,LEDGER_MAX_BYTES} from '../lib/bgs-evidence-activity-ledger.js';
import {MAX_DATABASE_BYTES} from '../lib/bgs-evidence-store.js';
import {digest,evidenceClock,validDigest} from '../lib/bgs-evidence.js';
const DAY=86400000,MAX_DAYS=7,MAX_ITEMS=50000,MAX_GROUPS=20000;
const fail=x=>{throw new TypeError('retention-'+x)};
const utcDay=ms=>new Date(ms).toISOString().slice(0,10);
const midnight=ms=>Number.isSafeInteger(ms)&&ms>=0&&ms%DAY===0;
const floorDay=ms=>Math.floor(ms/DAY)*DAY;
const natural=n=>Number.isSafeInteger(n)&&n>=0;
const knownStatuses=['admitted','held','rejected','repeated'];
const sorted=arr=>arr.sort((a,b)=>JSON.stringify(a).localeCompare(JSON.stringify(b)));
const source=ms=>evidenceClock(new Date(ms).toISOString()).utc;
function group(map,key,create){
  const k=JSON.stringify(key);if(!map.has(k)){
    if(map.size>=MAX_GROUPS)fail('group-limit-narrow-window');
    map.set(k,create());
  }
  return map.get(k);
}
function checkWindow({from,to,now,previousFloor}){
  if(!Number.isSafeInteger(now)||now<LEDGER_AGE_DAYS*DAY||!midnight(from)||!midnight(to)||from>=to||to-from>MAX_DAYS*DAY||
    to>floorDay(now-LEDGER_AGE_DAYS*DAY)||previousFloor!==null&&(!midnight(previousFloor)||previousFloor!==from))fail('invalid-window-or-floor-gap');
}
export function replayAfterProspectiveFloor({eventTime,retired=false},floor){
  if(!midnight(floor))fail('invalid-floor');
  const clock=evidenceClock(eventTime);
  // Cannot silently discard or re-count late old corrections/retractions.
  return !clock?.utc||clock.ms<floor||retired===true&&eventTime==null?'archive-review-required':'detailed-window-candidate';
}
function activitySummary(db,from,to){
  const groups=new Map(),days=new Map();let selected=0;
  for(const row of db.prepare('SELECT * FROM ledger_event WHERE time_ms>=? AND time_ms<? ORDER BY time_ms,owner_id,event_key LIMIT ?').iterate(from,to,MAX_ITEMS+1)){
    if(++selected>MAX_ITEMS)fail('activity-limit-narrow-window');
    const event=decodeLedgerEvent(row),clock=evidenceClock(event.time);
    if(!clock?.utc||clock.ms!==row.time_ms||!event.type||!event.evidence||!validDigest(event.eventKey))fail('invalid-activity-row');
    const day=utcDay(clock.ms),byDay=group(days,[day],()=>({day,events:0,states:{}}));
    byDay.events++;byDay.states[event.state]=(byDay.states[event.state]||0)+1;
    // A known-time terminal retraction has no amount; unknown-time tombstones
    // are separately counted outside the calendar and must never be dated.
    const items=event.components.length?event.components:[{kind:'retracted-event',unit:'events',amount:null,systemAddress:null,system:null,faction:null,status:'excluded',reason:'retracted'}];
    if(!event.components.length&&event.state!=='retracted')fail('missing-activity-components');
    for(const c of items){
      if(!c.kind||!c.unit||!c.status||!(c.amount===null||Number.isSafeInteger(c.amount)))fail('invalid-activity-component');
      const basis={day,type:event.type,sourceGrade:event.evidence,state:event.state,systemAddress:c.systemAddress,system:c.system,faction:c.faction,
        kind:c.kind,unit:c.unit,status:c.status,reason:c.reason};
      const g=group(groups,basis,()=>({...basis,components:0,knownAmounts:0,unknownAmounts:0,sum:0n}));
      g.components++;if(c.amount===null)g.unknownAmounts++;else{g.knownAmounts++;g.sum+=BigInt(c.amount);}
    }
  }
  return {basis:'UTC-event-day-reported-activity-no-historical-roster-or-tick-qualification',events:selected,
    undatedRowsInSource:db.prepare('SELECT count(*) n FROM ledger_event WHERE time_ms IS NULL').get().n,
    days:sorted([...days.values()]),groups:sorted([...groups.values()].map(g=>({...g,sum:g.knownAmounts?g.sum.toString():null})))};
}
export function currentIssues(db,report,capture,address){
  const q=(sql,...p)=>!!db.prepare(sql).get(...p);
  const issues=[];
  if(!q('SELECT 1 FROM evidence_admission WHERE report_id=?',report.report_id))issues.push('not-live-admitted');
  if(q('SELECT 1 FROM evidence_report WHERE report_key=? AND report_id<>? LIMIT 1',report.report_key,report.report_id))issues.push('same-report-clock-conflict');
  if(q('SELECT 1 FROM evidence_identity WHERE system_id=? AND name_key<>? LIMIT 1',report.system_id,report.name_key)||
    q('SELECT 1 FROM evidence_identity WHERE name_key=? AND system_id<>? LIMIT 1',report.name_key,report.system_id)||
    address&&(q('SELECT 1 FROM evidence_address WHERE system_id=? AND system_address<>? LIMIT 1',report.system_id,address)||
    q('SELECT 1 FROM evidence_address WHERE system_address=? AND system_id<>? LIMIT 1',address,report.system_id)))issues.push('cross-capture-identity-conflict');
  if(q('SELECT 1 FROM evidence_capture WHERE mode=? AND presence_generated=? AND boards_generated=? AND seq<>? LIMIT 1',capture.mode,capture.presence_generated,capture.boards_generated,capture.seq))issues.push('capture-generation-conflict');
  return issues.sort();
}
function historySummary(db,from,to){
  const boards=new Map(),factions=new Map();let captures=0,entries=0;
  const lookup=db.prepare('SELECT * FROM evidence_report WHERE report_id=?'),firstCapture=db.prepare('SELECT seq,mode,presence_generated,boards_generated FROM evidence_capture WHERE seq=?');
  // Bounded cache avoids repeatedly decoding identical report bodies in a
  // capture-day rollup. No issue resolution from revision times or poll times.
  const cache=new Map();
  for(const c of db.prepare('SELECT * FROM evidence_capture WHERE received_at>=? AND received_at<? ORDER BY received_at,seq LIMIT ?').iterate(source(from),source(to),MAX_ITEMS+1)){
    if(++captures>MAX_ITEMS)fail('capture-limit-narrow-window');
    const clock=evidenceClock(c.received_at),receipt=JSON.parse(c.receipt_json);
    if(!clock?.utc||!['live','archive'].includes(c.mode)||receipt.captureId!==c.capture_id||receipt.sequence!==c.seq||
      receipt.receivedAt!==c.received_at||receipt.mode!==c.mode||!Array.isArray(receipt.entries)||receipt.entries.length>1024||
      receipt.tickConfirmed!==false||receipt.calibrationEligible!==false)fail('invalid-capture-receipt');
    const day=utcDay(clock.ms);
    for(const e of receipt.entries){
      if(++entries>MAX_ITEMS)fail('entry-limit-narrow-window');
      if(!knownStatuses.includes(e.status)||!Array.isArray(e.reasons)||!e.reasons.every(r=>typeof r==='string'))fail('invalid-receipt-entry');
      let stored=null;
      if(e.reportId){
        if(!validDigest(e.reportId))fail('invalid-report-id');
        stored=cache.get(e.reportId);
        if(!stored){
          const r=lookup.get(e.reportId);if(!r)fail('report-not-found');
          const payload=JSON.parse(r.report_json);
          if(!Array.isArray(payload)||payload.length!==6||!Array.isArray(payload[5])||!payload[5].length||payload[5].length>12)fail('invalid-report-body');
          const [name,address,basis,observed,revision,items]=payload;
          if(!['vault-faction-observation','legacy-materialized-revision'].includes(basis)||!evidenceClock(observed)||!evidenceClock(revision))fail('invalid-clock-basis');
          const first=firstCapture.get(r.first_capture);if(!first)fail('report-capture-not-found');
          stored={id:r.system_id,name,address,basis,items,issues:currentIssues(db,r,first,address)};
          if(cache.size>=2048)cache.clear();cache.set(e.reportId,stored);
        }
        if(e.status==='rejected'||e.systemId!==stored.id||typeof e.newReport!=='boolean')fail('invalid-report-link');
      }else if(e.status!=='rejected')fail('report-not-found');
      // Capture receipt status is an ingest-time claim. Current issues are
      // derived from the whole verified-source candidate, including outside
      // the summary window; even then never treat a retrieval as a tick.
      const descriptor={retrievalDay:day,mode:c.mode,systemId:e.systemId??null,system:e.name??null,
        systemAddress:stored?.address??null,clockBasis:stored?.basis??null,receiptStatus:e.status,
        receiptReasons:[...e.reasons].sort(),currentIssues:stored?.issues??['rejected-unqualified']};
      const g=group(boards,descriptor,()=>({...descriptor,retrievals:0,newReports:0,repeats:0,rejected:0}));
      g.retrievals++;if(!stored)g.rejected++;else if(e.newReport)g.newReports++;else g.repeats++;
      if(!stored)continue;
      for(const f of stored.items){
        if(!Array.isArray(f)||f.length!==6||typeof f[0]!=='string'||!Number.isFinite(f[1])||f[1]<0||f[1]>100||
          !f.slice(2,5).every(a=>Array.isArray(a)&&a.every(x=>typeof x==='string')))fail('invalid-faction-report');
        const desc={...descriptor,faction:f[0]},states=[f[2],f[3],f[4]];
        const row=group(factions,desc,()=>({...desc,samples:0,first:f[1],last:f[1],min:f[1],max:f[1],
          firstStates:states,lastStates:states,activeSeen:[],pendingSeen:[],recoveringSeen:[]}));
        row.samples++;row.last=f[1];row.min=Math.min(row.min,f[1]);row.max=Math.max(row.max,f[1]);row.lastStates=states;
        for(const [i,k] of ['activeSeen','pendingSeen','recoveringSeen'].entries())row[k]=[...new Set([...row[k],...states[i]])].sort();
      }
    }
  }
  return {basis:'UTC-retrieval-receipt-day-not-game-observation-day-or-tick',captures,entries,
    boards:sorted([...boards.values()]),factions:sorted([...factions.values()])};
}
export async function buildRetentionPreview({activityDb,historyDb,from,to,now=Date.now(),previousFloor=null}){
  checkWindow({from,to,now,previousFloor});
  const activity=activitySummary(activityDb,from,to),history=historySummary(historyDb,from,to);
  const preview={version:1,from,to,proposedReplayFloor:to,previousFloor,detailTargetDays:LEDGER_AGE_DAYS,
    activity,history,tickConfirmed:false,calibrationEligible:false,
    destructiveChangesAuthorized:false,verifiedArchiveRequired:true,lateCorrectionPolicy:'archive-review-required-after-floor'};
  return {...preview,previewHash:await digest(preview)};
}
export function readOnly(path,max){
  if(existsSync(path+'-wal')||existsSync(path+'-shm'))fail('live-sidecar-present');
  const f=statSync(path);if(!f.isFile()||!natural(f.size)||f.size<1||f.size>max)fail('invalid-input-size');
  const db=new DatabaseSync(path,{readOnly:true});
  try{
    db.exec('PRAGMA query_only=ON; PRAGMA trusted_schema=OFF');
    const ok=db.prepare('PRAGMA integrity_check').all();
    if(ok.length!==1||ok[0].integrity_check!=='ok'||db.prepare('PRAGMA foreign_key_check').all().length)fail('input-integrity');
    return db;
  }catch(e){db.close();throw e;}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  let activityDb,historyDb;
  try{
    const [activityPath,historyPath,fromText,toText,output,...extra]=process.argv.slice(2);
    if(!activityPath||!historyPath||!fromText||!toText||!output||extra.length)fail('usage-activity-history-from-to-output');
    activityDb=readOnly(activityPath,LEDGER_MAX_BYTES);historyDb=readOnly(historyPath,MAX_DATABASE_BYTES);
    const from=evidenceClock(fromText)?.ms,to=evidenceClock(toText)?.ms;
    const preview=await buildRetentionPreview({activityDb,historyDb,from,to});
    // Private offline output only, never replace existing file.
    writeFileSync(output,JSON.stringify(preview)+'\n',{flag:'wx',mode:0o600});
    console.log(JSON.stringify({previewHash:preview.previewHash,activityEvents:preview.activity.events,historyEntries:preview.history.entries,
      destructiveChangesAuthorized:false},null,2));
  }catch(e){console.error('Retention preview held:',/^retention-[a-z-]+$/.test(e.message)?e.message:e.name);process.exitCode=1;}
  finally{if(activityDb)activityDb.close();if(historyDb)historyDb.close();}
}
