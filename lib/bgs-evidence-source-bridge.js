// Rehearsal only: atomic source state + compact intelligence queue in the
// exact same async KV transaction used by the existing member activity store.
// No external calls inside that transaction, and no production caller.
import {loadState,writeState,validState} from '../workers/activity-store/index.js';
import {reconcileActivityState} from './frontier.js';
import {projectActivityLedgerDelta,activityLedgerOwnerKey} from './bgs-evidence-activity.js';
import {makeLedgerBatch,validateLedgerBatch,MAX_LEDGER_ROWS,MAX_LEDGER_BATCH_BYTES} from './bgs-evidence-activity-ledger.js';
import {digest,validDigest} from './bgs-evidence.js';
const META='bgs:source-bridge:v1', PREFIX='bgs:source-batch:';
const key=seq=>PREFIX+seq;
const enc=new TextEncoder();
const length=v=>enc.encode(v).length;
const natural=n=>Number.isSafeInteger(n)&&n>=0;
const positive=n=>Number.isSafeInteger(n)&&n>0;
const fail=x=>{throw new TypeError('bridge-'+x)};
export const SOURCE_PENDING_BYTES=1024*1024; // logical queued JSON per named owner; not a total CF storage allocation
export const SOURCE_PHYSICAL_MAX_BYTES=4*1024*1024; // pilot source SQLite pages, including ordinary retained state
export const SOURCE_BATCH_BYTES=256*1024;
export const SOURCE_BATCH_ROWS=300;
const SOURCE_PENDING_BATCHES=16;
const MAX_SOURCE_INPUT=9000; // + ordinary retained 1000 stays within projection hard bound
const empty=ownerKey=>({version:1,ownerKey,acked:0,lastAckHash:null,next:1,pendingBytes:0,lastRequestHash:null});
const checked=(m,ownerKey)=>{
  if(m===undefined)return null;
  if(!m||m.version!==1||m.ownerKey!==ownerKey||!natural(m.acked)||!positive(m.next)||m.next<=m.acked||
    m.next-m.acked-1>SOURCE_PENDING_BATCHES||!natural(m.pendingBytes)||m.pendingBytes>SOURCE_PENDING_BYTES||
    ((m.next===m.acked+1)!==(m.pendingBytes===0))||
    (m.acked===0?m.lastAckHash!==null:!validDigest(m.lastAckHash))||
    !(m.lastRequestHash===null||validDigest(m.lastRequestHash)))fail('manifest-invalid-or-scope-changed');
  return m;
};
const newProjection=ownerKey=>({version:2,ownerKey,rows:[],tombstones:[]});
async function split(p,first,limits){
  const parts=[];let current=newProjection(p.ownerKey),currentBytes=length(JSON.stringify(current));
  const flush=async()=>{
    if(!current.rows.length&&!current.tombstones.length)return;
    const batch=await makeLedgerBatch(current,first+parts.length),raw=JSON.stringify(batch),bytes=length(raw);
    if(bytes>limits.batchBytes||bytes>MAX_LEDGER_BATCH_BYTES)fail('single-batch-too-large');
    parts.push({batch,raw,bytes});current=newProjection(p.ownerKey);currentBytes=length(JSON.stringify(current));
    if(parts.length>SOURCE_PENDING_BATCHES)fail('queue-capacity-held');
  };
  // Retractions precede new claims if a source commit needs multiple batches.
  // Destination chunks are independently committed; consumers must check the
  // pending high-water before regarding a source's coverage as complete.
  for(const [field,items] of [['tombstones',p.tombstones],['rows',p.rows]]){
    for(const item of items){
      const itemBytes=length(JSON.stringify(item))+1;
      if(current.rows.length+current.tombstones.length>=limits.batchRows||currentBytes+itemBytes>limits.batchBytes-512)await flush();
      if(itemBytes>limits.batchBytes-512)fail('single-event-too-large');
      current[field].push(item);currentBytes+=itemBytes;
    }
  }
  await flush();return parts;
}
function receiptValid(r,b){
  const counts=['inserted','updated','duplicates','retracted','ignoredRetired','ignoredLowerEvidence','heldClockOrAge','disputed'];
  return r?.version===1&&r.ownerKey===b.projection.ownerKey&&r.sequence===b.sequence&&r.batchHash===b.batchHash&&
    r.calibrationEligible===false&&r.tickConfirmed===false&&typeof r.unchanged==='boolean'&&
    r.totals&&Object.keys(r.totals).sort().join(',')===counts.sort().join(',')&&counts.every(k=>natural(r.totals[k]))&&
    Object.values(r.totals).reduce((sum,n)=>sum+n,0)===b.projection.rows.length+b.projection.tombstones.length;
}
export class BgsActivitySourceBridge {
  constructor(storage,{secret,owner,pendingBytes=SOURCE_PENDING_BYTES,batchBytes=SOURCE_BATCH_BYTES,batchRows=SOURCE_BATCH_ROWS,physicalBytes=null}={}){
    if(!positive(pendingBytes)||pendingBytes>SOURCE_PENDING_BYTES||!positive(batchBytes)||batchBytes>SOURCE_BATCH_BYTES||
      batchBytes<2048||!positive(batchRows)||batchRows>Math.min(SOURCE_BATCH_ROWS,MAX_LEDGER_ROWS))fail('invalid-budget');
    if(physicalBytes!==null&&(!positive(physicalBytes)||physicalBytes>SOURCE_PHYSICAL_MAX_BYTES))fail('invalid-physical-budget');
    this.storage=storage;this.scope={secret,owner};this.limits={pendingBytes,batchBytes,batchRows,physicalBytes};
  }
  physicalCheck(){
    if(this.limits.physicalBytes===null)return;
    const size=this.storage.sql?.databaseSize;
    if(!natural(size)||size>=this.limits.physicalBytes)fail('physical-capacity-held');
  }
  async ownerKey(){return activityLedgerOwnerKey(this.scope);}
  async stage(tx,m,projection,requestHash=null){
    if(projection.ownerKey!==m.ownerKey)fail('scope-mismatch');
    const parts=await split(projection,m.next,this.limits);
    const bytes=parts.reduce((n,b)=>n+b.bytes,0);
    if(m.pendingBytes+bytes>this.limits.pendingBytes||m.next-m.acked-1+parts.length>SOURCE_PENDING_BATCHES)fail('queue-capacity-held');
    if(parts.length){
      const values={};for(const p of parts)values[key(p.batch.sequence)]=p.raw;
      await tx.put(values);
    }
    const revised={...m,next:m.next+parts.length,pendingBytes:m.pendingBytes+bytes,
      lastRequestHash:parts.length&&requestHash?requestHash:m.lastRequestHash};
    await tx.put(META,revised);
    return revised;
  }
  async initialize(state){
    if(!validState(state))fail('invalid-seed');
    const ownerKey=await this.ownerKey();
    return this.storage.transaction(async tx=>{
      const prior=await loadState(tx),saved=checked(await tx.get(META),ownerKey);
      if(prior!==null&&JSON.stringify(prior)!==JSON.stringify(state))fail('already-initialized');
      if(saved&&prior===null)fail('source-state-missing');
      if(saved)return {initialized:false,eventCount:prior.events.length};
      const {projection}=await projectActivityLedgerDelta({...this.scope,previous:prior??state,events:[],includeExisting:true});
      await this.stage(tx,empty(ownerKey),projection);
      if(prior===null)await writeState(tx,state); // retain the exact ordinary seed
      this.physicalCheck();
      return {initialized:prior===null,eventCount:(prior??state).events.length};
    });
  }
  async merge({events,excluded,metadata}){
    if(!Array.isArray(events)||!Array.isArray(excluded)||events.length+excluded.length>MAX_SOURCE_INPUT||
      !metadata||typeof metadata!=='object'||Array.isArray(metadata))fail('invalid-merge');
    const ownerKey=await this.ownerKey(),requestHash=await digest([1,ownerKey,events,excluded,metadata]);
    return this.storage.transaction(async tx=>{
      const prior=await loadState(tx);if(prior===null)fail('migration-required');
      const saved=checked(await tx.get(META),ownerKey);
      let next;
      // A committed exact reporting retry after a lost source acknowledgement
      // can contain events no longer in the ordinary rolling window. Do not
      // queue the same wave again; still compute the ordinary merge result.
      if(saved?.lastRequestHash===requestHash){
        next=await reconcileActivityState(prior,events,excluded,metadata);
      }else{
        next=await projectActivityLedgerDelta({...this.scope,previous:prior,events,excluded,metadata,includeExisting:!saved});
        const p=next.projection;
        if(!saved||p.rows.length||p.tombstones.length)await this.stage(tx,saved??empty(ownerKey),p,requestHash);
      }
      if(next.result.changed)await writeState(tx,next.state);
      this.physicalCheck();
      return next.result;
    });
  }
  async read(){return this.storage.transaction(async tx=>{const state=await loadState(tx);if(!state)fail('migration-required');return state;});}
  async status(){
    const ownerKey=await this.ownerKey();
    return this.storage.transaction(async tx=>{
      const m=checked(await tx.get(META),ownerKey);
      return {initialized:!!m,ownerKey,acknowledged:m?.acked??0,stagedThrough:(m?.next??1)-1,
        pendingBatches:m?m.next-m.acked-1:0,pendingBytes:m?.pendingBytes??0,pendingBudgetBytes:this.limits.pendingBytes,
        drained:!!m&&m.pendingBytes===0,coverageComplete:false,
        ...(this.limits.physicalBytes===null?{}:{databaseBytes:this.storage.sql?.databaseSize??null,databaseBudgetBytes:this.limits.physicalBytes,lastAckHash:m?.lastAckHash??null})};
    });
  }
  async drainOne(deliver){
    if(typeof deliver!=='function')fail('destination-unavailable');
    const ownerKey=await this.ownerKey();
    const head=await this.storage.transaction(async tx=>{
      const m=checked(await tx.get(META),ownerKey);if(!m)fail('migration-required');
      if(m.next===m.acked+1)return null;
      const raw=await tx.get(key(m.acked+1));if(typeof raw!=='string'||length(raw)>this.limits.batchBytes)fail('pending-batch-missing');
      const batch=JSON.parse(raw);await validateLedgerBatch(batch);
      if(batch.sequence!==m.acked+1||batch.projection.ownerKey!==ownerKey)fail('pending-batch-invalid');
      return {batch,raw,bytes:length(raw)};
    });
    if(head===null)return {delivered:false,empty:true};
    // External delivery deliberately NOT in the atomic source transaction.
    // If the response is lost, the same durable batch remains queued.
    const receipt=await deliver(head.batch);
    if(!receiptValid(receipt,head.batch))fail('destination-receipt-unconfirmed');
    return this.storage.transaction(async tx=>{
      const m=checked(await tx.get(META),ownerKey);if(!m)fail('manifest-missing');
      const seq=head.batch.sequence,hash=head.batch.batchHash;
      if(m.acked===seq&&m.lastAckHash===hash)return {delivered:true,sequence:seq,unchanged:true};
      if(m.acked>=seq)return {delivered:false,sequence:seq,alreadyAdvanced:true};
      if(m.acked+1!==seq||await tx.get(key(seq))!==head.raw||m.pendingBytes<head.bytes)fail('ack-head-mismatch');
      await tx.delete(key(seq));
      await tx.put(META,{...m,acked:seq,lastAckHash:hash,pendingBytes:m.pendingBytes-head.bytes});
      this.physicalCheck();
      return {delivered:true,sequence:seq,unchanged:false,totals:receipt.totals};
    });
  }
}
