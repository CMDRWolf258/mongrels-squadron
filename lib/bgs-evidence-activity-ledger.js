// Dormant squad-wide activity intelligence candidate; no production binding.
// Compact records, one current row per opaque event, bounded ingress/reads,
// monotone source sequence, no reward or order authority.
import {digest,evidenceClock,validDigest} from './bgs-evidence.js';
export const LEDGER_MAX_BYTES=128*1024*1024;
export const OUTBOX_MAX_BYTES=16*1024*1024;
export const LEDGER_AGE_DAYS=90;
export const MAX_LEDGER_ROWS=1500;
export const MAX_LEDGER_BATCH_BYTES=2*1024*1024;
const DAY=86400000;
const MAX_GROUP=128;
const enc=new TextEncoder();
const types=['mission_inf','market_sell','bounties_redeemed','combat_bonds_redeemed','exploration_sale','cz_bond_awarded'];
const kinds=['mission-inf','trade-profit','trade-result','bounties-redeemed','combat-bonds-redeemed','exploration-sale','combat-award'];
const statuses=['reported','review','unassigned','excluded','informational'];
const evidence=['scout-provisional','reconciled-source'];
const allowedKinds=[[0],[1,2],[3],[4],[5],[6]];
const fail=name=>{throw new TypeError('ledger-'+name)};
const sameKeys=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join(',')===k;
const pos=n=>Number.isSafeInteger(n)&&n>0;
const nonneg=n=>Number.isSafeInteger(n)&&n>=0;
const nullableText=(v,n)=>v===null||typeof v==='string'&&v.trim()===v&&v.length>0&&v.length<=n&&!/[\u0000-\u001f\u007f]/.test(v);
const address=v=>v===null||typeof v==='string'&&/^[1-9][0-9]{0,19}$/.test(v)&&BigInt(v)<=18446744073709551615n;
const one=(s,q,...a)=>s.exec(q,...a).toArray()[0]??null;
const rows=(s,q,...a)=>s.exec(q,...a).toArray();
const size=(s,max)=>{if(!Number.isFinite(s.databaseSize)||s.databaseSize>=max)fail('capacity-held');};
const bytes=v=>enc.encode(JSON.stringify(v)).length;
const uniqSorted=a=>a.every((v,i)=>validDigest(v)&&(i===0||a[i-1]<v));
const maxSetting=(v,ceiling)=>{if(!pos(v)||v>ceiling)fail('invalid-budget');return v;};

function validateComponent(c,t,clock){
  if(!sameKeys(c,'amount,faction,kind,reason,status,system,systemAddress,unit')||!nullableText(c.system,140)||!nullableText(c.faction,120)||
    !address(c.systemAddress)||!nullableText(c.reason,100)||!allowedKinds[t].includes(kinds.indexOf(c.kind))||!statuses.includes(c.status)||
    c.unit!==(t===0?'pips':'credits')||!(c.amount===null||Number.isSafeInteger(c.amount)))fail('component-invalid');
  if(c.status==='reported'&&(!clock||!c.systemAddress||!c.system||!c.faction||!pos(c.amount)||c.reason!==null))fail('reported-component-invalid');
  if(c.kind==='mission-inf'&&c.amount!==null&&(!pos(c.amount)||c.amount>10))fail('mission-pips-invalid');
}
export function validateLedgerProjection(p){
  if(!sameKeys(p,'ownerKey,rows,tombstones,version')||p.version!==2||!validDigest(p.ownerKey)||
    !Array.isArray(p.rows)||!Array.isArray(p.tombstones)||p.rows.length+p.tombstones.length>MAX_LEDGER_ROWS||
    !uniqSorted(p.tombstones)||!uniqSorted(p.rows.map(r=>r?.eventKey))||bytes(p)>MAX_LEDGER_BATCH_BYTES-1024)fail('projection-invalid');
  const retired=new Set(p.tombstones);
  for(const r of p.rows){
    const t=types.indexOf(r.type),clock=r.time===null?null:evidenceClock(r.time);
    if(!sameKeys(r,'components,eventKey,evidence,time,trade,type')||t<0||!evidence.includes(r.evidence)||
      (r.time!==null&&(!clock?.utc||clock.utc!==r.time))||retired.has(r.eventKey)||
      !Array.isArray(r.components)||!r.components.length||r.components.length>128)fail('event-invalid');
    if(r.trade!==null&&(t!==1||!sameKeys(r.trade,'coded,group,proof')||!validDigest(r.trade.group)||!validDigest(r.trade.proof)||typeof r.trade.coded!=='boolean'))fail('trade-proof-invalid');
    if(t===1&&!r.trade&&r.components.some(c=>c.status==='reported'))fail('trade-proof-required');
    for(const c of r.components)validateComponent(c,t,clock?.utc);
  }
  return p;
}
const identity=(p,seq)=>digest([1,seq,p]);
export async function makeLedgerBatch(p,sequence){
  validateLedgerProjection(p);if(!pos(sequence)||(!p.rows.length&&!p.tombstones.length))fail('batch-invalid');
  return {version:1,sequence,projection:p,batchHash:await identity(p,sequence)};
}
export async function validateLedgerBatch(b){
  if(!sameKeys(b,'batchHash,projection,sequence,version')||b.version!==1||!pos(b.sequence)||!validDigest(b.batchHash)||bytes(b)>MAX_LEDGER_BATCH_BYTES)fail('batch-invalid');
  const expected=await makeLedgerBatch(b.projection,b.sequence);
  if(expected.batchHash!==b.batchHash)fail('batch-hash-mismatch');
  return b;
}
// Array encoding avoids repeating JSON property names for every event. Keep
// explicit null/unknown, units and distinction between reported and qualified.
const encode=r=>JSON.stringify(r.components.map(c=>[kinds.indexOf(c.kind),c.amount,c.systemAddress,c.system,c.faction,statuses.indexOf(c.status),c.reason]));
export function decodeLedgerEvent(r){
  return {eventKey:r.event_key,time:r.event_time,type:types[r.event_type],evidence:evidence[r.evidence_rank],
    state:r.retired?'retracted':r.content_disputed?'same-grade-content-review':r.group_state===1?'alias-suppressed':r.group_state===2?'trade-identity-review':'reported-evidence',
    components:r.payload?JSON.parse(r.payload).map(([kind,amount,systemAddress,system,faction,status,reason])=>({
      kind:kinds[kind],unit:r.event_type===0?'pips':'credits',amount,systemAddress,system,faction,
      status:r.retired?'excluded':r.content_disputed||r.group_state===2?'review':r.group_state===1?'excluded':statuses[status],
      reason:r.retired?'retracted':r.content_disputed?'same-grade-content-disagreement':r.group_state===1?'legacy-alias-suppressed':r.group_state===2?'ambiguous-cross-retention-trade':reason
    })):[],calibrationEligible:false};
}
const ledgerSchema=[
  'CREATE TABLE IF NOT EXISTS ledger_owner (id INTEGER PRIMARY KEY, owner_key TEXT NOT NULL UNIQUE, last_seq INTEGER NOT NULL, last_hash TEXT, receipt TEXT)',
  `CREATE TABLE IF NOT EXISTS ledger_event (
    owner_id INTEGER NOT NULL REFERENCES ledger_owner(id), event_key TEXT NOT NULL,
    event_time TEXT, time_ms INTEGER, event_type INTEGER, evidence_rank INTEGER, payload TEXT,
    group_key TEXT, proof_key TEXT, coded INTEGER, retired INTEGER NOT NULL DEFAULT 0,
    group_state INTEGER NOT NULL DEFAULT 0, content_disputed INTEGER NOT NULL DEFAULT 0, dispute_hash TEXT, PRIMARY KEY(owner_id,event_key)
  ) WITHOUT ROWID`,
  'CREATE INDEX IF NOT EXISTS ledger_time ON ledger_event(owner_id,time_ms,event_key)',
  'CREATE INDEX IF NOT EXISTS ledger_trade ON ledger_event(owner_id,group_key) WHERE group_key IS NOT NULL'
];
function updateTradeGroup(sql,id,key){
  if(!key)return;
  const list=rows(sql,'SELECT event_key,proof_key,coded,evidence_rank,content_disputed FROM ledger_event WHERE owner_id=? AND group_key=? AND retired=0 LIMIT ?',id,key,MAX_GROUP+1);
  if(list.length>MAX_GROUP)fail('trade-group-capacity-held');
  const old=list.filter(r=>r.coded===0),coded=list.filter(r=>r.coded===1);
  // Different coded commodities can be real distinct sales. Mixed coded and
  // legacy claims require unique local proof; otherwise hold every member.
  const alias=old.length===1&&coded.length===1&&coded[0].evidence_rank===1&&!coded[0].content_disputed&&!old[0].content_disputed&&old[0].proof_key===coded[0].proof_key;
  const disputed=old.length>0&&coded.length>0&&!alias;
  for(const r of list){
    const state=disputed?2:alias&&r.coded===0?1:0;
    sql.exec('UPDATE ledger_event SET group_state=? WHERE owner_id=? AND event_key=? AND group_state<>?',state,id,r.event_key,state);
  }
}
export class BgsActivityLedger {
  constructor(storage,{maxBytes=LEDGER_MAX_BYTES,now=Date.now}={}){
    this.storage=storage;this.sql=storage.sql;this.maxBytes=maxSetting(maxBytes,LEDGER_MAX_BYTES);this.now=now;
    storage.transactionSync(()=>{for(const q of ledgerSchema)this.sql.exec(q);});
  }
  async record(batch){
    await validateLedgerBatch(batch);
    const {projection:p,sequence,batchHash}=batch,now=this.now();
    const fingerprints=new Map(await Promise.all(p.rows.map(async r=>[r.eventKey,await digest(r)])));
    if(!Number.isSafeInteger(now)||now<DAY*LEDGER_AGE_DAYS)fail('receiver-clock-invalid');
    return this.storage.transactionSync(()=>{
      const s=this.sql;
      let owner=one(s,'SELECT * FROM ledger_owner WHERE owner_key=?',p.ownerKey);
      if(owner&&sequence===owner.last_seq){
        if(owner.last_hash!==batchHash)fail('sequence-conflict');
        return {...JSON.parse(owner.receipt),unchanged:true};
      }
      if(sequence!==(owner?.last_seq??0)+1)fail('sequence-gap-or-stale');
      size(s,this.maxBytes);
      if(!owner)owner=one(s,'INSERT INTO ledger_owner(owner_key,last_seq) VALUES(?,0) RETURNING *',p.ownerKey);
      const id=owner.id,groups=new Set();
      const totals={inserted:0,updated:0,duplicates:0,retracted:0,ignoredRetired:0,ignoredLowerEvidence:0,heldClockOrAge:0,disputed:0};
      for(const key of p.tombstones){
        const prior=one(s,'SELECT retired,group_key FROM ledger_event WHERE owner_id=? AND event_key=?',id,key);
        if(prior?.retired){totals.duplicates++;continue;}
        if(prior){
          groups.add(prior.group_key);
          s.exec('UPDATE ledger_event SET retired=1,payload=NULL,group_state=0 WHERE owner_id=? AND event_key=?',id,key);
        }else s.exec('INSERT INTO ledger_event(owner_id,event_key,retired) VALUES(?,?,1)',id,key);
        totals.retracted++;
      }
      for(const r of p.rows){
        const prior=one(s,'SELECT * FROM ledger_event WHERE owner_id=? AND event_key=?',id,r.eventKey);
        if(prior?.retired){totals.ignoredRetired++;continue;}
        const rank=evidence.indexOf(r.evidence),t=types.indexOf(r.type),ms=r.time===null?null:evidenceClock(r.time).ms;
        if(prior&&rank<prior.evidence_rank){totals.ignoredLowerEvidence++;continue;}
        // Accept recent first arrivals only. Corrections to already retained
        // dated events remain possible; never promote missing/future clocks.
        if(ms===null||ms>now+300000||(!prior&&ms<now-LEDGER_AGE_DAYS*DAY)){totals.heldClockOrAge++;continue;}
        if(prior&&prior.event_type!==t)fail('event-type-conflict');
        const payload=encode(r),group=r.trade?.group??null,proof=r.trade?.proof??null,coded=r.trade===null?null:Number(r.trade.coded);
        if(prior&&prior.event_time===r.time&&prior.evidence_rank===rank&&prior.payload===payload&&
          prior.group_key===group&&prior.proof_key===proof&&prior.coded===coded){totals.duplicates++;continue;}
        // A language-independent code may refine the same canonical sale
        // without changing any economic component or occurrence proof.
        if(prior&&t===1&&rank===1&&prior.evidence_rank===1&&prior.event_time===r.time&&prior.payload===payload&&
          group!==null&&prior.group_key===group&&prior.proof_key===proof&&!prior.content_disputed){
          if(prior.coded===1&&coded===0){totals.duplicates++;continue;}
          if(prior.coded===0&&coded===1){
            s.exec('UPDATE ledger_event SET coded=1 WHERE owner_id=? AND event_key=?',id,r.eventKey);
            groups.add(group);totals.updated++;continue;
          }
        }
        // Arrival sequence is not proof that equal-grade content is a
        // correction. Hold conflicting claims rather than last-write-wins;
        // a higher-grade replacement can resolve a provisional dispute.
        if(prior&&rank===prior.evidence_rank){
          const hash=fingerprints.get(r.eventKey);
          if(!prior.content_disputed||prior.dispute_hash!==hash){
            s.exec('UPDATE ledger_event SET content_disputed=1,dispute_hash=? WHERE owner_id=? AND event_key=?',hash,id,r.eventKey);
            groups.add(prior.group_key);
          }
          totals.disputed++;
          continue;
        }
        if(prior){groups.add(prior.group_key);totals.updated++;}
        else totals.inserted++;
        groups.add(group);
        s.exec(`INSERT INTO ledger_event(owner_id,event_key,event_time,time_ms,event_type,evidence_rank,payload,group_key,proof_key,coded)
          VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(owner_id,event_key) DO UPDATE SET event_time=excluded.event_time,time_ms=excluded.time_ms,
          event_type=excluded.event_type,evidence_rank=excluded.evidence_rank,payload=excluded.payload,group_key=excluded.group_key,
          proof_key=excluded.proof_key,coded=excluded.coded,group_state=0,content_disputed=0,dispute_hash=NULL`,id,r.eventKey,r.time,ms,t,rank,payload,group,proof,coded);
      }
      for(const g of groups)updateTradeGroup(s,id,g);
      const receipt={version:1,ownerKey:p.ownerKey,sequence,batchHash,totals,calibrationEligible:false,tickConfirmed:false};
      s.exec('UPDATE ledger_owner SET last_seq=?,last_hash=?,receipt=? WHERE id=?',sequence,batchHash,JSON.stringify(receipt),id);
      size(s,this.maxBytes); // rolls back the receipt and all rows on budget failure
      return {...receipt,unchanged:false};
    });
  }
  // Bounded read by owner and actual event time. No all-members/full-history
  // dump; future aggregate/owner authorization is a separate release gate.
  history({ownerKey,from,to,limit=100,after=null}){
    if(!validDigest(ownerKey)||!nonneg(from)||!nonneg(to)||to<=from||to-from>DAY*LEDGER_AGE_DAYS||
      !pos(limit)||limit>100||after!==null&&(!sameKeys(after,'eventKey,timeMs')||!nonneg(after.timeMs)||!validDigest(after.eventKey)||after.timeMs<from||after.timeMs>=to))fail('history-query-invalid');
    const start=after?.timeMs??from,key=after?.eventKey??'';
    const r=rows(this.sql,`SELECT e.* FROM ledger_event e JOIN ledger_owner o ON o.id=e.owner_id
      WHERE o.owner_key=? AND e.time_ms>=? AND e.time_ms<? AND (e.time_ms>? OR (e.time_ms=? AND e.event_key>?))
      ORDER BY e.time_ms,e.event_key LIMIT ?`,ownerKey,from,to,start,start,key,limit+1);
    const page=r.slice(0,limit),last=page.at(-1);
    return {rows:page.map(decodeLedgerEvent),nextAfter:r.length>limit?{timeMs:last.time_ms,eventKey:last.event_key}:null,
      databaseBytes:this.sql.databaseSize,budgetBytes:this.maxBytes,calibrationEligible:false,tickConfirmed:false};
  }
  inventory(){
    return {owners:one(this.sql,'SELECT count(*) n FROM ledger_owner').n,events:one(this.sql,'SELECT count(*) n FROM ledger_event').n,
      databaseBytes:this.sql.databaseSize,budgetBytes:this.maxBytes,retention:'no-automatic-deletion',newArrivalDays:LEDGER_AGE_DAYS};
  }
}

// Private source-side single outstanding batch per owner. The actual member
// activity transaction is NOT wired yet; before activation it must commit the
// activity state and outbox atomically, not call a remote service in a tx.
export class BgsActivityOutbox {
  constructor(storage,{maxBytes=OUTBOX_MAX_BYTES}={}){
    this.storage=storage;this.sql=storage.sql;this.maxBytes=maxSetting(maxBytes,OUTBOX_MAX_BYTES);
    storage.transactionSync(()=>this.sql.exec(`CREATE TABLE IF NOT EXISTS ledger_outbox (
      owner_key TEXT PRIMARY KEY,last_seq INTEGER NOT NULL,last_hash TEXT,pending_json TEXT
    ) WITHOUT ROWID`));
  }
  pending(ownerKey){
    if(!validDigest(ownerKey))fail('owner-key-invalid');
    const row=one(this.sql,'SELECT pending_json FROM ledger_outbox WHERE owner_key=?',ownerKey);
    return row?.pending_json?JSON.parse(row.pending_json):null;
  }
  async stage(projection){
    validateLedgerProjection(projection);
    const key=projection.ownerKey,old=one(this.sql,'SELECT * FROM ledger_outbox WHERE owner_key=?',key);
    if(!projection.rows.length&&!projection.tombstones.length){
      if(old?.pending_json)fail('outbox-pending');return null;
    }
    const batch=await makeLedgerBatch(projection,(old?.last_seq??0)+1);
    return this.storage.transactionSync(()=>{
      const s=this.sql,previous=one(s,'SELECT * FROM ledger_outbox WHERE owner_key=?',key);
      if(previous?.pending_json){
        const pending=JSON.parse(previous.pending_json);
        if(pending.batchHash!==batch.batchHash)fail('outbox-pending');
        return pending;
      }
      if((previous?.last_seq??0)+1!==batch.sequence)fail('outbox-sequence-moved');
      size(s,this.maxBytes);
      s.exec('INSERT INTO ledger_outbox(owner_key,last_seq,pending_json) VALUES(?,0,?) ON CONFLICT(owner_key) DO UPDATE SET pending_json=excluded.pending_json',key,JSON.stringify(batch));
      size(s,this.maxBytes);
      return batch;
    });
  }
  acknowledge(receipt){
    if(!receipt||receipt.version!==1||!validDigest(receipt.ownerKey)||!validDigest(receipt.batchHash)||!pos(receipt.sequence))fail('receipt-invalid');
    return this.storage.transactionSync(()=>{
      const s=this.sql,row=one(s,'SELECT * FROM ledger_outbox WHERE owner_key=?',receipt.ownerKey);
      if(row?.last_seq===receipt.sequence&&row.last_hash===receipt.batchHash)return {unchanged:true};
      const pending=row?.pending_json?JSON.parse(row.pending_json):null;
      if(!pending||pending.sequence!==receipt.sequence||pending.batchHash!==receipt.batchHash)fail('receipt-mismatch');
      s.exec('UPDATE ledger_outbox SET last_seq=?,last_hash=?,pending_json=NULL WHERE owner_key=?',receipt.sequence,receipt.batchHash,receipt.ownerKey);
      return {unchanged:false};
    });
  }
}
