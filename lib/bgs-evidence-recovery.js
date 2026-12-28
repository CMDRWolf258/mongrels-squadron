// Isolated logical reconstruction. Production BgsEvidenceNamespace does NOT
// import this module or expose any recovery operation.
import {BgsEvidenceStore,MAX_DATABASE_BYTES} from './bgs-evidence-store.js';
import {digest,validDigest,evidenceClock} from './bgs-evidence.js';
export const RECOVERY_VERSION=1;
export const ZERO_HASH='0'.repeat(64);
export const MAX_BATCH_ROWS=128;
export const MAX_BATCH_BYTES=1536*1024;
export const TABLES=Object.freeze([
  {name:'evidence_capture',columns:['seq','capture_id','mode','source_ref','received_at','presence_generated','boards_generated','receipt_json'],order:'seq'},
  {name:'evidence_report',columns:['seq','report_id','report_key','system_id','name_key','report_utc','first_capture','report_json'],order:'seq'},
  {name:'evidence_identity',columns:['system_id','name_key','first_capture'],order:'system_id,name_key'},
  {name:'evidence_address',columns:['system_id','system_address','first_capture'],order:'system_id,system_address'},
  {name:'evidence_admission',columns:['report_id','system_id','report_utc','capture_seq'],order:'report_id'}
].map(x=>Object.freeze({...x,columns:Object.freeze(x.columns)})));
const one=(sql,q,...args)=>sql.exec(q,...args).toArray()[0]??null;
const count=(sql,table)=>one(sql,'SELECT count(*) n FROM '+table)?.n;
const enc=new TextEncoder();
const safe=n=>Number.isSafeInteger(n)&&n>=0;
const fail=msg=>{throw new TypeError('recovery-'+msg)};
const label=v=>typeof v==='string'&&v.length>0&&v.length<=300&&!/[\u0000-\u001f\u007f]/.test(v);
const stableTime=v=>!!evidenceClock(v)?.utc;
const requiredManifestKeys=['version','source','sourceFileSha256','sourceBytes','lastCapture','tables'];
export function validateRecoveryManifest(m){
  if(!m||Object.keys(m).sort().join(',')!==requiredManifestKeys.sort().join(',')||
    m.version!==RECOVERY_VERSION||!validDigest(m.sourceFileSha256)||!safe(m.sourceBytes)||m.sourceBytes<1||m.sourceBytes>MAX_DATABASE_BYTES||
    !m.source||Object.keys(m.source).sort().join(',')!=='bookmark,exportedAt,incomplete,namespace,object'||
    !label(m.source.namespace)||!label(m.source.object)||!label(m.source.bookmark)||!stableTime(m.source.exportedAt)||m.source.incomplete!==false||
    !m.lastCapture||Object.keys(m.lastCapture).sort().join(',')!=='id,sequence'||!validDigest(m.lastCapture.id)||!safe(m.lastCapture.sequence)||m.lastCapture.sequence<1||
    !Array.isArray(m.tables)||m.tables.length!==TABLES.length)fail('manifest-invalid');
  for(let i=0;i<TABLES.length;i++){
    const t=m.tables[i];
    if(!t||Object.keys(t).sort().join(',')!=='batches,hash,name,rows'||t.name!==TABLES[i].name||!safe(t.rows)||!safe(t.batches)||
      !validDigest(t.hash)||t.batches>t.rows||t.rows>t.batches*MAX_BATCH_ROWS||(!t.rows&&(t.batches||t.hash!==ZERO_HASH)))fail('manifest-table-invalid');
  }
  if(m.tables[0].rows!==m.lastCapture.sequence)fail('manifest-receipt-count');
  return m;
}
export const batchHash=({table,index,previous,rows})=>digest([RECOVERY_VERSION,table,index,previous,rows]);
export function validateBatchShape(batch){
  if(!batch||!Number.isSafeInteger(batch.table)||batch.table<0||batch.table>=TABLES.length||
    !safe(batch.index)||!validDigest(batch.previous)||!validDigest(batch.hash)||!Array.isArray(batch.rows)||
    batch.rows.length<1||batch.rows.length>MAX_BATCH_ROWS||enc.encode(JSON.stringify(batch)).length>MAX_BATCH_BYTES)fail('batch-invalid');
  const fields=TABLES[batch.table].columns;
  for(const row of batch.rows){
    if(!Array.isArray(row)||row.length!==fields.length||row.some((v,i)=>{
      const c=fields[i];
      if(['seq','first_capture','capture_seq'].includes(c))return !Number.isSafeInteger(v)||v<1;
      if(['source_ref','report_utc'].includes(c)&&v===null)return false;
      return typeof v!=='string'||!v.length;
    }))fail('batch-row-invalid');
  }
}
export class BgsEvidenceRecovery {
  constructor(storage){
    this.storage=storage;this.sql=storage.sql;
    this.store=new BgsEvidenceStore(storage);
    storage.transactionSync(()=>{
      this.sql.exec('CREATE TABLE IF NOT EXISTS recovery_manifest (id INTEGER PRIMARY KEY CHECK(id=1), hash TEXT NOT NULL, manifest_json TEXT NOT NULL, state_json TEXT NOT NULL, sealed INTEGER NOT NULL)');
      this.sql.exec('CREATE TABLE IF NOT EXISTS recovery_batch (table_index INTEGER NOT NULL, batch_no INTEGER NOT NULL, hash TEXT NOT NULL, PRIMARY KEY(table_index,batch_no)) WITHOUT ROWID');
    });
  }
  state(){
    const row=one(this.sql,'SELECT * FROM recovery_manifest WHERE id=1');
    return row?{hash:row.hash,manifest:JSON.parse(row.manifest_json),progress:JSON.parse(row.state_json),sealed:row.sealed===1}:null;
  }
  async begin(manifest){
    validateRecoveryManifest(manifest);
    const hash=await digest(manifest);
    return this.storage.transactionSync(()=>{
      const old=this.state();
      if(old){if(old.hash!==hash)fail('different-manifest');return {hash,unchanged:true,sealed:old.sealed};}
      if(TABLES.some(t=>count(this.sql,t.name)!==0))fail('target-not-empty');
      const progress=manifest.tables.map(t=>({rows:0,batches:0,hash:ZERO_HASH}));
      this.sql.exec('INSERT INTO recovery_manifest VALUES(1,?,?,?,0)',hash,JSON.stringify(manifest),JSON.stringify(progress));
      return {hash,unchanged:false,sealed:false};
    });
  }
  async append(batch){
    validateBatchShape(batch);
    if(await batchHash(batch)!==batch.hash)fail('batch-hash-mismatch');
    return this.storage.transactionSync(()=>{
      const state=this.state();if(!state)fail('not-initialized');
      const prior=one(this.sql,'SELECT hash FROM recovery_batch WHERE table_index=? AND batch_no=?',batch.table,batch.index);
      if(prior){
        if(prior.hash!==batch.hash)fail('retry-conflict');
        return {hash:batch.hash,unchanged:true};
      }
      if(state.sealed)fail('already-sealed');
      const {manifest,progress}=state;
      const t=manifest.tables[batch.table],p=progress[batch.table];
      if(progress.slice(0,batch.table).some((x,i)=>x.rows!==manifest.tables[i].rows||x.batches!==manifest.tables[i].batches||x.hash!==manifest.tables[i].hash)||
        batch.index!==p.batches||batch.previous!==p.hash||p.batches>=t.batches||p.rows+batch.rows.length>t.rows)fail('batch-order');
      const next={rows:p.rows+batch.rows.length,batches:p.batches+1,hash:batch.hash};
      if((next.batches===t.batches||next.rows===t.rows)&&
        (next.batches!==t.batches||next.rows!==t.rows||next.hash!==t.hash))fail('table-final-mismatch');
      const table=TABLES[batch.table],q='INSERT INTO '+table.name+' ('+table.columns.join(',')+') VALUES ('+table.columns.map(()=>'?').join(',')+')';
      if(!Number.isFinite(this.sql.databaseSize)||this.sql.databaseSize>=MAX_DATABASE_BYTES)fail('capacity');
      for(const row of batch.rows)this.sql.exec(q,...row);
      if(this.sql.databaseSize>=MAX_DATABASE_BYTES)fail('capacity');
      progress[batch.table]=next;
      this.sql.exec('INSERT INTO recovery_batch VALUES(?,?,?)',batch.table,batch.index,batch.hash);
      this.sql.exec('UPDATE recovery_manifest SET state_json=? WHERE id=1',JSON.stringify(progress));
      return {hash:batch.hash,unchanged:false};
    });
  }
  seal(){
    return this.storage.transactionSync(()=>{
      const state=this.state();if(!state)fail('not-initialized');
      const {manifest,progress}=state;
      for(let i=0;i<TABLES.length;i++){
        const t=manifest.tables[i],p=progress[i];
        if(t.rows!==p.rows||t.batches!==p.batches||t.hash!==p.hash||count(this.sql,t.name)!==t.rows)fail('incomplete');
      }
      const last=one(this.sql,'SELECT seq,capture_id FROM evidence_capture ORDER BY seq DESC LIMIT 1');
      if(last?.seq!==manifest.lastCapture.sequence||last?.capture_id!==manifest.lastCapture.id)fail('receipt-mismatch');
      // Check the original cross-table relationships, independently of SQL
      // foreign-key enforcement settings in the remote destination.
      for(const q of [
        'SELECT 1 FROM evidence_report r LEFT JOIN evidence_capture c ON c.seq=r.first_capture WHERE c.seq IS NULL LIMIT 1',
        'SELECT 1 FROM evidence_identity r LEFT JOIN evidence_capture c ON c.seq=r.first_capture WHERE c.seq IS NULL LIMIT 1',
        'SELECT 1 FROM evidence_address r LEFT JOIN evidence_capture c ON c.seq=r.first_capture WHERE c.seq IS NULL LIMIT 1',
        'SELECT 1 FROM evidence_admission a LEFT JOIN evidence_report r ON r.report_id=a.report_id LEFT JOIN evidence_capture c ON c.seq=a.capture_seq WHERE c.seq IS NULL OR r.report_id IS NULL OR r.first_capture<>a.capture_seq OR r.system_id<>a.system_id OR r.report_utc IS NULL OR r.report_utc<>a.report_utc LIMIT 1'
      ])if(one(this.sql,q))fail('foreign-key-or-admission-mismatch');
      if(!state.sealed)this.sql.exec('UPDATE recovery_manifest SET sealed=1 WHERE id=1');
      return {sealed:true,manifestHash:state.hash,lastCapture:manifest.lastCapture,rows:progress.map(p=>p.rows)};
    });
  }
  inventory(){
    const state=this.state();if(!state)return {initialized:false};
    return {initialized:true,hash:state.hash,progress:state.progress,sealed:state.sealed};
  }
  history(query){if(!this.state()?.sealed)fail('not-sealed');return this.store.history(query);}
  receipt(query){if(!this.state()?.sealed)fail('not-sealed');return this.store.receipt(query);}
}
