// Private, dormant snapshot protocol. A trusted caller traverses the source
// before using an exported file; an inventory from that file alone is NOT proof.
import {digest,validDigest,evidenceClock} from './bgs-evidence.js';
import {LEDGER_MAX_BYTES} from './bgs-evidence-activity-ledger.js';
const fail=x=>{throw new TypeError('ledger-archive-'+x)};
const enc=new TextEncoder(),bytes=x=>enc.encode(JSON.stringify(x)).length;
const pos=x=>Number.isSafeInteger(x)&&x>0;
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const keys=(x,k)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join(',')===k;
const all=(s,q,...a)=>s.exec(q,...a).toArray();
export const ACTIVITY_TABLES=Object.freeze([
  {name:'ledger_owner',columns:['id','owner_key','last_seq','last_hash','receipt'],order:'id',key:r=>[r[0]]},
  {name:'ledger_event',columns:['owner_id','event_key','event_time','time_ms','event_type','evidence_rank','payload','group_key','proof_key','coded','retired','group_state','content_disputed','dispute_hash'],order:'owner_id,event_key',key:r=>r.slice(0,2)}
].map(t=>Object.freeze({...t,columns:Object.freeze(t.columns)})));
const PAGE_ROWS=16,PAGE_BYTES=1024*1024,MAX_OWNERS=256,MAX_PAGES=200000,MAX_LOGICAL=2*LEDGER_MAX_BYTES;
const zero='0'.repeat(64);
export function activityArchiveCheckpoint(sql){
  const raw=all(sql,'SELECT id,owner_key,last_seq,last_hash,receipt FROM ledger_owner ORDER BY id LIMIT ?',MAX_OWNERS+1);
  if(raw.length>MAX_OWNERS)fail('owner-limit');
  const owners=raw.map(r=>{
    const receipt=JSON.parse(r.receipt);
    if(!pos(r.id)||!validDigest(r.owner_key)||!pos(r.last_seq)||!validDigest(r.last_hash)||
      receipt.version!==1||receipt.ownerKey!==r.owner_key||receipt.sequence!==r.last_seq||receipt.batchHash!==r.last_hash||
      receipt.calibrationEligible!==false||receipt.tickConfirmed!==false)fail('receipt-invalid');
    return [r.id,r.owner_key,r.last_seq,r.last_hash];
  });
  return {version:1,owners,events:all(sql,'SELECT count(*) AS n FROM ledger_event')[0].n};
}
export function activityArchivePage(sql,{table,after=null}){
  if(table!==0&&table!==1)fail('table-invalid');
  if(after!==null&&(!Array.isArray(after)||after.length!==table+1||!pos(after[0])||(table===1&&!validDigest(after[1]))))fail('cursor-invalid');
  const t=ACTIVITY_TABLES[table],q='SELECT '+t.columns.join(',')+' FROM '+t.name;
  const where=after===null?'':table===0?' WHERE id>?':' WHERE (owner_id,event_key)>(?,?)';
  const entries=all(sql,q+where+' ORDER BY '+t.order+' LIMIT ?',...(after??[]),PAGE_ROWS+1);
  const rows=[];
  for(const entry of entries.slice(0,PAGE_ROWS)){
    const row=t.columns.map(c=>entry[c]);
    if(!pos(row[0])||!validDigest(row[1]))fail('row-key-invalid');
    if(bytes([...rows,row])>PAGE_BYTES){if(!rows.length)fail('row-too-large');break;}
    rows.push(row);
  }
  return {rows,nextAfter:entries.length>rows.length?t.key(rows.at(-1)):null};
}
function validateCheckpoint(c){
  if(!keys(c,'events,owners,version')||c.version!==1||!Array.isArray(c.owners)||c.owners.length>MAX_OWNERS||!Number.isSafeInteger(c.events)||c.events<0||
    c.owners.some((r,i)=>!Array.isArray(r)||r.length!==4||!pos(r[0])||!validDigest(r[1])||!pos(r[2])||!validDigest(r[3])||(i>0&&r[0]<=c.owners[i-1][0]))||
    new Set(c.owners.map(r=>r[1])).size!==c.owners.length)fail('checkpoint-invalid');
}
export function validateActivityArchiveManifest(m){
  if(!keys(m,'checkpoint,source,tables,version')||m.version!==1||!keys(m.source,'bookmark,exportedAt,incomplete,namespace,object')||!['namespace','object','bookmark'].every(k=>typeof m.source[k]==='string'&&m.source[k].length>0&&m.source[k].length<=300)||
    m.source.incomplete!==false||!evidenceClock(m.source.exportedAt)?.utc||
    !Array.isArray(m.tables)||m.tables.length!==2)fail('manifest-invalid');
  validateCheckpoint(m.checkpoint);
  for(const [i,t] of m.tables.entries()){
    const expected=i===0?m.checkpoint.owners.length:m.checkpoint.events;
    if(!keys(t,'bytes,hash,name,pages,rows')||t.name!==ACTIVITY_TABLES[i].name||t.rows!==expected||!Number.isSafeInteger(t.pages)||t.pages<0||t.pages>MAX_PAGES||
      t.rows<t.pages||t.rows>t.pages*PAGE_ROWS||!Number.isSafeInteger(t.bytes)||t.bytes<0||t.bytes>MAX_LOGICAL||
      !validDigest(t.hash)||(!t.rows&&(t.pages||t.bytes||t.hash!==zero)))fail('manifest-table-invalid');
  }
  return m;
}
// Source must be quiesced or a consistent snapshot. Start/end monotone
// owner checkpoints detect intervening approved ledger writes; no direct
// mutation or future compaction may run during this operation.
export async function collectActivityArchive({checkpoint,page,onPage=async()=>{}}){
  const before=await checkpoint();validateCheckpoint(before);
  const tables=[];
  for(let table=0;table<2;table++){
    let after=null,hash=zero,pages=0,count=0,totalBytes=0;
    const t=ACTIVITY_TABLES[table];
    for(;;){
      const p=await page({table,after});
      if(!p||!Array.isArray(p.rows)||p.rows.length>PAGE_ROWS||bytes(p.rows)>PAGE_BYTES||p.rows.some(r=>!Array.isArray(r)||r.length!==t.columns.length||!pos(r[0])||!validDigest(r[1])))fail('page-invalid');
      for(const r of p.rows){
        const key=t.key(r);
        if(after&&(key[0]<after[0]||key[0]===after[0]&&(table===0||key[1]<=after[1])))fail('page-order');
        after=key;
      }
      if(p.rows.length){
        if(++pages>MAX_PAGES)fail('page-limit');
        count+=p.rows.length;totalBytes+=bytes(p.rows);if(totalBytes>MAX_LOGICAL)fail('logical-size-limit');
        hash=await digest([1,table,pages,hash,p.rows]);await onPage(table,p.rows);
      }
      if(p.nextAfter===null)break;
      if(!p.rows.length||!same(p.nextAfter,after))fail('cursor-mismatch');
    }
    tables.push({name:t.name,rows:count,pages,bytes:totalBytes,hash});
  }
  const end=await checkpoint();validateCheckpoint(end);
  if(!same(before,end)||tables[0].rows!==before.owners.length||tables[1].rows!==before.events)fail('source-changed-or-incomplete');
  return {checkpoint:before,tables};
}
export const activityArchiveReader=sql=>({checkpoint:()=>activityArchiveCheckpoint(sql),page:q=>activityArchivePage(sql,q)});
export async function verifyActivityArchive(reader,manifest,onPage){
  validateActivityArchiveManifest(manifest);
  const actual=await collectActivityArchive({...reader,onPage});
  if(!same(actual.checkpoint,manifest.checkpoint)||!same(actual.tables,manifest.tables))fail('source-mismatch');
  return {verified:true,owners:actual.checkpoint.owners.length,events:actual.checkpoint.events,manifestHash:await digest(manifest)};
}
