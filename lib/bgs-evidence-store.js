// SQLite-backed independent evidence namespace. Nothing imports this module
// from Pages, Scout, the publisher, the order writer or the activity store.
import { validProviderId, validDigest, evidenceClock, EVIDENCE_SOURCE } from './bgs-evidence.js';
export const MAX_DATABASE_BYTES=2*1024**3; // technical local export/recovery ceiling
export const DEFAULT_CAPTURE_BUDGET_BYTES=512*1024**2; // conservative dormant capture cap; no automatic deletion
export const MAX_PAGE=100;
export class EvidenceCapacityError extends Error{}
const schema=[
  `CREATE TABLE IF NOT EXISTS evidence_capture (
    seq INTEGER PRIMARY KEY, capture_id TEXT NOT NULL UNIQUE,
    mode TEXT NOT NULL CHECK(mode IN ('live','archive')), source_ref TEXT,
    received_at TEXT NOT NULL, presence_generated TEXT NOT NULL, boards_generated TEXT NOT NULL,
    receipt_json TEXT NOT NULL
  )`,
  'CREATE INDEX IF NOT EXISTS evidence_capture_generation ON evidence_capture(mode,presence_generated,boards_generated)',
  `CREATE TABLE IF NOT EXISTS evidence_report (
    seq INTEGER PRIMARY KEY, report_id TEXT NOT NULL UNIQUE, report_key TEXT NOT NULL,
    system_id TEXT NOT NULL, name_key TEXT NOT NULL, report_utc TEXT,
    first_capture INTEGER NOT NULL REFERENCES evidence_capture(seq),
    report_json TEXT NOT NULL
  )`,
  'CREATE INDEX IF NOT EXISTS evidence_report_by_system ON evidence_report(system_id,seq DESC)',
  'CREATE INDEX IF NOT EXISTS evidence_report_clock ON evidence_report(report_key)',
  `CREATE TABLE IF NOT EXISTS evidence_identity (
    system_id TEXT NOT NULL, name_key TEXT NOT NULL,
    first_capture INTEGER NOT NULL REFERENCES evidence_capture(seq),
    PRIMARY KEY(system_id,name_key)
  ) WITHOUT ROWID`,
  'CREATE INDEX IF NOT EXISTS evidence_identity_name ON evidence_identity(name_key,system_id)',
  `CREATE TABLE IF NOT EXISTS evidence_address (
    system_id TEXT NOT NULL, system_address TEXT NOT NULL,
    first_capture INTEGER NOT NULL REFERENCES evidence_capture(seq),
    PRIMARY KEY(system_id,system_address)
  ) WITHOUT ROWID`,
  'CREATE INDEX IF NOT EXISTS evidence_address_value ON evidence_address(system_address,system_id)',
  `CREATE TABLE IF NOT EXISTS evidence_admission (
    report_id TEXT PRIMARY KEY REFERENCES evidence_report(report_id),
    system_id TEXT NOT NULL, report_utc TEXT NOT NULL,
    capture_seq INTEGER NOT NULL REFERENCES evidence_capture(seq)
  )`,
  'CREATE INDEX IF NOT EXISTS evidence_admission_latest ON evidence_admission(system_id,report_utc DESC)',
];
const one=(sql,query,...args)=>sql.exec(query,...args).toArray()[0]??null;
const all=(sql,query,...args)=>sql.exec(query,...args).toArray();
const count=(sql,query,...args)=>one(sql,query,...args)?.n||0;
const dedup=a=>[...new Set(a)].sort();
const cap=n=>Number.isInteger(n)&&n>=1&&n<=MAX_PAGE?n:null;
const cursor=n=>n===undefined||n===null?Number.MAX_SAFE_INTEGER:Number.isSafeInteger(n)&&n>0?n:null;
// Keep the original provider clock strings and compact faction projection,
// not repeated derived UTC/ms/key values or redundant SQL index columns.
function encodeReport(r){
  return JSON.stringify([r.name,r.systemAddress,r.clockBasis,r.clock.raw,r.revisionClock.raw,r.rows.map(f=>[f.name,f.influence,f.active,f.pending,f.recovering,f.clock.raw])]);
}
function decodeReport(row,systemId){
  const [name,systemAddress,clockBasis,raw,revisionRaw,rows]=JSON.parse(row.report_json);
  return {source:EVIDENCE_SOURCE,systemId,systemAddress,name,clockBasis,nameKey:row.name_key,reportId:row.report_id,reportKey:row.report_key,
    clock:evidenceClock(raw),revisionClock:evidenceClock(revisionRaw),rows:rows.map(([name,influence,active,pending,recovering,raw])=>({name,key:name.trim().toLowerCase().replace(/\s+/g,' '),
      influence,active,pending,recovering,clock:evidenceClock(raw)}))};
}


function addressConflict(sql,id,address){
  return !!address&&(one(sql,'SELECT 1 found FROM evidence_address WHERE system_id=? AND system_address<>? LIMIT 1',id,address)
    ||one(sql,'SELECT 1 found FROM evidence_address WHERE system_address=? AND system_id<>? LIMIT 1',address,id));
}
export class BgsEvidenceStore{
  constructor(storage,{maxBytes=DEFAULT_CAPTURE_BUDGET_BYTES}={}){
    if(!Number.isSafeInteger(maxBytes)||maxBytes<1||maxBytes>MAX_DATABASE_BYTES)throw new TypeError('invalid-evidence-capacity');
    this.storage=storage;this.sql=storage.sql;this.maxBytes=maxBytes;
    storage.transactionSync(()=>{for(const statement of schema)this.sql.exec(statement);});
  }
  // No awaits within the storage transaction. The prepared content SHA and
  // original receiver clock are created outside it. Retry after lost ack
  // returns the first committed receipt, not a second observation.
  record(capture){
    return this.storage.transactionSync(()=>{
      const sql=this.sql;
      const existing=one(sql,'SELECT receipt_json FROM evidence_capture WHERE capture_id=?',capture.captureId);
      if(existing)return {...JSON.parse(existing.receipt_json),unchanged:true};
      if(!Number.isFinite(sql.databaseSize)||sql.databaseSize>=this.maxBytes)throw new EvidenceCapacityError('evidence-store-capacity-held');
      const generationConflict=count(sql,`SELECT count(*) n FROM evidence_capture WHERE mode=? AND presence_generated=? AND boards_generated=?`,capture.mode,capture.presenceGeneratedAt,capture.boardsGeneratedAt)>0;
      const liveClock=capture.mode==='live'?one(sql,`SELECT max(presence_generated) p,max(boards_generated) b FROM evidence_capture WHERE mode='live'`):null;
      const lateCapture=!!(liveClock?.p&&(capture.presenceGeneratedAt<=liveClock.p||capture.boardsGeneratedAt<=liveClock.b));
      const seq=one(sql,`INSERT INTO evidence_capture(capture_id,mode,source_ref,received_at,presence_generated,boards_generated,receipt_json)
        VALUES(?,?,?,?,?,?,?) RETURNING seq`,capture.captureId,capture.mode,capture.sourceRef,capture.receivedAt,
        capture.presenceGeneratedAt,capture.boardsGeneratedAt,'{}').seq;
      const entries=[],totals={systems:capture.rows.length,newReports:0,repeatedReports:0,rejected:0,held:0,admitted:0};
      for(const row of capture.rows){
        const reasons=[...row.baseReasons],r=row.report;
        if(!r){
          totals.rejected++;
          entries.push({systemId:row.systemId,name:row.name,status:'rejected',reasons});
          continue;
        }
        if(generationConflict)reasons.push('capture-generation-conflict');
        if(lateCapture)reasons.push('late-capture-generation');
        const already=one(sql,'SELECT seq FROM evidence_report WHERE report_id=?',r.reportId);
        const identityConflict=one(sql,'SELECT 1 AS found FROM evidence_identity WHERE system_id=? AND name_key<>? LIMIT 1',r.systemId,r.nameKey)
          ||one(sql,'SELECT 1 AS found FROM evidence_identity WHERE name_key=? AND system_id<>? LIMIT 1',r.nameKey,r.systemId);
        if(identityConflict||addressConflict(sql,r.systemId,r.systemAddress))reasons.push('cross-capture-identity-conflict');
        const clockConflict=one(sql,'SELECT 1 AS found FROM evidence_report WHERE report_key=? AND report_id<>? LIMIT 1',r.reportKey,r.reportId);
        if(clockConflict)reasons.push('same-report-clock-conflict');
        const latest=one(sql,'SELECT report_utc FROM evidence_admission WHERE system_id=? ORDER BY report_utc DESC LIMIT 1',r.systemId);
        if(r.clockBasis==='vault-faction-observation'&&r.clock.utc&&latest&&r.clock.utc<latest.report_utc)reasons.push('late-source-observation');
        if(!already){
          sql.exec(`INSERT INTO evidence_report(report_id,report_key,system_id,name_key,report_utc,first_capture,report_json) VALUES(?,?,?,?,?,?,?)`,
            r.reportId,r.reportKey,r.systemId,r.nameKey,r.clockBasis==='vault-faction-observation'?r.clock.utc:null,seq,encodeReport(r));
          if(!one(sql,'SELECT 1 found FROM evidence_identity WHERE system_id=? AND name_key=?',r.systemId,r.nameKey))sql.exec('INSERT INTO evidence_identity(system_id,name_key,first_capture) VALUES(?,?,?)',r.systemId,r.nameKey,seq);
          if(r.systemAddress&&!one(sql,'SELECT 1 found FROM evidence_address WHERE system_id=? AND system_address=?',r.systemId,r.systemAddress))sql.exec('INSERT INTO evidence_address(system_id,system_address,first_capture) VALUES(?,?,?)',r.systemId,r.systemAddress,seq);
          totals.newReports++;
        }else totals.repeatedReports++;
        let status='held';
        if(reasons.length)totals.held++;
        else if(already)status='repeated';
        else{
          sql.exec('INSERT INTO evidence_admission(report_id,system_id,report_utc,capture_seq) VALUES(?,?,?,?)',r.reportId,r.systemId,r.clock.utc,seq);
          totals.admitted++;status='admitted';
        }
        entries.push({systemId:r.systemId,name:r.name,reportId:r.reportId,status,newReport:!already,reasons:dedup(reasons),controller:{name:row.controller?.name??null,rawTime:row.controller?.clock?.raw??null,utc:row.controller?.clock?.utc??null}});
      }
      // Receipt is append-only once committed; this single UPDATE completes
      // the row inside the same transaction as its reports and admissions.
      const receipt={version:capture.version,captureId:capture.captureId,sequence:seq,mode:capture.mode,sourceRef:capture.sourceRef,
        receivedAt:capture.receivedAt,presenceGeneratedAt:capture.presenceGeneratedAt,boardsGeneratedAt:capture.boardsGeneratedAt,
        generationConflict,lateCapture,totals,entries,tickConfirmed:false,calibrationEligible:false};
      sql.exec('UPDATE evidence_capture SET receipt_json=? WHERE seq=?',JSON.stringify(receipt),seq);
      if(sql.databaseSize>=this.maxBytes)throw new EvidenceCapacityError('evidence-store-capacity-held');
      return {...receipt,unchanged:false};
    });
  }
  // Reports are ordered by arrival, NOT by presumed game tick. Retroactively
  // withdraw comparability when a contradictory report or identity arrives.
  // Capture receipts retain the original outcome for audit and replay.
  history({systemId,limit=50,before=null}){
    if(!validProviderId(systemId)||!cap(limit)||!cursor(before))throw new TypeError('invalid-history-query');
    const id=systemId.toLowerCase();
    return this.storage.transactionSync(()=>{
      const sql=this.sql;
      const records=all(sql,`SELECT r.seq,r.report_json,r.name_key,r.report_key,r.report_id,
        c.mode,c.received_at,c.capture_id,c.presence_generated,c.boards_generated,
        a.capture_seq AS admission_sequence
        FROM evidence_report r JOIN evidence_capture c ON c.seq=r.first_capture
        LEFT JOIN evidence_admission a ON a.report_id=r.report_id
        WHERE r.system_id=? AND r.seq<? ORDER BY r.seq DESC LIMIT ?`,id,cursor(before),limit+1);
      const more=records.length>limit,rows=records.slice(0,limit);
      const observations=rows.map(r=>{
        const report=decodeReport(r,id),issues=[];
        if(r.admission_sequence===null)issues.push('not-live-admitted');
        if(one(sql,'SELECT 1 found FROM evidence_report WHERE report_key=? AND report_id<>? LIMIT 1',r.report_key,r.report_id))issues.push('same-report-clock-conflict');
        if(one(sql,'SELECT 1 found FROM evidence_identity WHERE system_id=? AND name_key<>? LIMIT 1',id,r.name_key)
          ||one(sql,'SELECT 1 found FROM evidence_identity WHERE name_key=? AND system_id<>? LIMIT 1',r.name_key,id)||addressConflict(sql,id,report.systemAddress))issues.push('cross-capture-identity-conflict');
        if(count(sql,'SELECT count(*) n FROM evidence_capture WHERE mode=? AND presence_generated=? AND boards_generated=?',r.mode,r.presence_generated,r.boards_generated)>1)issues.push('capture-generation-conflict');
        return {...report,sequence:r.seq,firstCaptureId:r.capture_id,firstReceivedAt:r.received_at,firstMode:r.mode,
          admissionSequence:r.admission_sequence,comparisonEligible:issues.length===0,issues};
      });
      return {systemId:id,observations,nextBefore:more?rows.at(-1).seq:null,tickConfirmed:false,calibrationEligible:false};
    });
  }
  // Bounded keyset export/replay inventory; no deletion and no unbounded
  // history query. Receipts are the immutable ingest-time interpretation.
  captures({limit=10,before=null}={}){
    if(!Number.isInteger(limit)||limit<1||limit>10||!cursor(before))throw new TypeError('invalid-capture-query');
    const rows=all(this.sql,'SELECT seq,capture_id,mode,source_ref,received_at,presence_generated,boards_generated FROM evidence_capture WHERE seq<? ORDER BY seq DESC LIMIT ?',cursor(before),limit+1);
    return {captures:rows.slice(0,limit),nextBefore:rows.length>limit?rows[limit-1].seq:null,databaseBytes:this.sql.databaseSize};
  }
  receipt({captureId}){
    if(!validDigest(captureId))throw new TypeError('invalid-capture-id');
    const r=one(this.sql,'SELECT receipt_json FROM evidence_capture WHERE capture_id=?',captureId);
    return r?JSON.parse(r.receipt_json):null;
  }
}
