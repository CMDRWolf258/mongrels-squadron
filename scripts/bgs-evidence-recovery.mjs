// Offline operator tooling. Does not contact Cloudflare, upload files or
// modify an existing database. Input/export and bundle remain private.
import {DatabaseSync} from 'node:sqlite';
import {createHash} from 'node:crypto';
import {createReadStream,readFileSync,writeFileSync,openSync,closeSync,mkdirSync,statSync,existsSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createInterface} from 'node:readline';
import {BgsEvidenceStore,MAX_DATABASE_BYTES} from '../lib/bgs-evidence-store.js';
import {digest,evidenceClock,validDigest,validProviderId,EVIDENCE_SOURCE} from '../lib/bgs-evidence.js';
import {BgsEvidenceRecovery,TABLES,ZERO_HASH,MAX_BATCH_BYTES,MAX_BATCH_ROWS,RECOVERY_VERSION,batchHash,validateRecoveryManifest} from '../lib/bgs-evidence-recovery.js';

const fail=s=>{throw Error('archive-'+s)};
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const lower=v=>typeof v==='string'?v.trim().toLowerCase().replace(/\s+/g,' '):'';
const addr=v=>v===null||typeof v==='string'&&/^[1-9][0-9]{0,19}$/.test(v)&&BigInt(v)<=18446744073709551615n;
const clock=v=>evidenceClock(v);
const canonical=v=>clock(v)?.utc;
const validSeq=v=>Number.isSafeInteger(v)&&v>0;
const safeCount=v=>Number.isSafeInteger(v)&&v>=0;
const uniqueSorted=a=>Array.isArray(a)&&a.every(v=>typeof v==='string')&&same(a,[...new Set(a)].sort());
export function nativeStorage(db){
  db.exec('PRAGMA foreign_keys=ON');
  return {sql:{
    get databaseSize(){return db.prepare('PRAGMA page_count').get().page_count*db.prepare('PRAGMA page_size').get().page_size;},
    exec(q,...args){const rows=db.prepare(q).all(...args);return {toArray:()=>rows};}
  },transactionSync(fn){db.exec('BEGIN IMMEDIATE');try{const r=fn();db.exec('COMMIT');return r;}catch(e){db.exec('ROLLBACK');throw e;}}};
}
async function shaFile(path){const hash=createHash('sha256');for await(const bytes of createReadStream(path))hash.update(bytes);return hash.digest('hex');}
function schema(db){
  const rows=db.prepare('SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY type,name').all();
  const names=new Set(TABLES.map(t=>t.name));
  return rows.filter(r=>names.has(r.tbl_name)).map(r=>[r.type,r.name,r.tbl_name,r.sql.replace(/\s+/g,' ').trim()]);
}
function checkSchema(db){
  const expected=new DatabaseSync(':memory:');
  try{new BgsEvidenceStore(nativeStorage(expected));if(!same(schema(db),schema(expected)))fail('schema-mismatch');}
  finally{expected.close();}
}
function checkIntegrity(db){
  if(!same(db.prepare('PRAGMA integrity_check').all().map(r=>r.integrity_check),['ok']))fail('integrity-check');
  if(db.prepare('PRAGMA foreign_key_check').all().length)fail('foreign-key-check');
}
async function checkReport(row){
  const r=JSON.parse(row.report_json);
  if(!Array.isArray(r)||r.length!==6||!validProviderId(row.system_id)||row.system_id!==row.system_id.toLowerCase()||!validSeq(row.seq)||!validSeq(row.first_capture)||
    !validDigest(row.report_id)||!validDigest(row.report_key))fail('report-shape');
  const [name,systemAddress,basis,raw,revisionRaw,factions]=r;
  const observed=clock(raw),revision=clock(revisionRaw);
  if(typeof name!=='string'||!lower(name)||lower(name)!==row.name_key||!addr(systemAddress)||
    !['vault-faction-observation','legacy-materialized-revision'].includes(basis)||!observed||!revision||
    row.report_utc!==(basis==='vault-faction-observation'?observed.utc:null)||
    !Array.isArray(factions)||!factions.length||factions.length>12)fail('report-metadata');
  const rows=[];
  for(const f of factions){
    if(!Array.isArray(f)||f.length!==6||typeof f[0]!=='string'||!lower(f[0])||typeof f[1]!=='number'||!Number.isFinite(f[1])||f[1]<0||f[1]>100||
      ![f[2],f[3],f[4]].every(uniqueSorted)||!clock(f[5]))fail('report-faction');
    rows.push([lower(f[0]),f[1],f[2],f[3],f[4],clock(f[5]).key]);
  }
  if(!uniqueSorted(rows.map(f=>f[0]))||Math.abs(rows.reduce((s,f)=>s+f[1],0)-100)>0.15000001)fail('report-influence');
  const id=await digest([1,EVIDENCE_SOURCE,row.system_id,systemAddress,row.name_key,basis,observed.key,revision.key,rows]);
  const key=await digest([1,EVIDENCE_SOURCE,row.system_id,basis,observed.key,basis==='legacy-materialized-revision'?rows.map(f=>[f[0],f[5]]):null]);
  if(id!==row.report_id||key!==row.report_key)fail('report-digest');
}
async function checkReceipts(db,expected){
  const report=db.prepare('SELECT system_id,name_key,first_capture FROM evidence_report WHERE report_id=?');
  const admitted=db.prepare('SELECT capture_seq FROM evidence_admission WHERE report_id=?');
  const counts={newReports:0,admitted:0};let previous=0,last=null;
  for(const c of db.prepare('SELECT * FROM evidence_capture ORDER BY seq').iterate()){
    const r=JSON.parse(c.receipt_json),p=clock(c.presence_generated),b=clock(c.boards_generated);
    if(c.seq!==++previous||!validDigest(c.capture_id)||!p?.utc||!b?.utc||!canonical(c.received_at)||
      !r||r.version!==1||r.captureId!==c.capture_id||r.sequence!==c.seq||r.mode!==c.mode||r.sourceRef!==c.source_ref||
      r.receivedAt!==c.received_at||r.presenceGeneratedAt!==c.presence_generated||r.boardsGeneratedAt!==c.boards_generated||
      r.tickConfirmed!==false||r.calibrationEligible!==false||!Array.isArray(r.entries)||r.entries.length>1024)fail('receipt-shape');
    const totals={systems:r.entries.length,newReports:0,repeatedReports:0,rejected:0,held:0,admitted:0};
    const identity=[],set=new Set();
    for(const e of r.entries){
      if(!e||!['rejected','held','admitted','repeated'].includes(e.status)||!uniqueSorted(e.reasons))fail('receipt-entry');
      if(e.status==='rejected'){totals.rejected++;identity.push([e.name?lower(e.name):null,e.systemId,null,e.reasons,null,null]);continue}
      const checked=report.get(e.reportId),a=admitted.get(e.reportId);
      if(!validDigest(e.reportId)||set.has(e.reportId)||!checked||checked.system_id!==e.systemId||checked.name_key!==lower(e.name)||
        typeof e.newReport!=='boolean'||e.newReport!==(checked.first_capture===c.seq)||checked.first_capture>c.seq)fail('receipt-report-link');
      set.add(e.reportId);
      if(e.newReport)totals.newReports++;else totals.repeatedReports++;
      if(e.status==='held'){if(!e.reasons.length||a?.capture_seq===c.seq)fail('receipt-held');totals.held++;}
      if(e.status==='admitted'){if(e.reasons.length||!e.newReport||a?.capture_seq!==c.seq)fail('receipt-admission');totals.admitted++;}
      if(e.status==='repeated'&&(e.newReport||e.reasons.length))fail('receipt-repeat');
      const ctrl=e.controller,cc=clock(ctrl?.rawTime);
      if(!ctrl||ctrl.utc!==(cc?.utc??null))fail('receipt-controller');
      identity.push([e.name?lower(e.name):null,e.systemId,e.reportId,null,ctrl.name?lower(ctrl.name):null,cc?.key||null]);
    }
    if(Object.keys(totals).some(k=>!safeCount(r.totals?.[k])||r.totals[k]!==totals[k]))fail('receipt-totals');
    if(await digest([1,c.mode,c.source_ref,p.key,b.key,identity])!==c.capture_id)fail('receipt-digest');
    counts.newReports+=totals.newReports;counts.admitted+=totals.admitted;last={id:c.capture_id,sequence:c.seq};
  }
  if(!last||last.id!==expected.id||last.sequence!==expected.sequence)fail('export-not-at-expected-receipt');
  if(counts.newReports!==db.prepare('SELECT count(*) n FROM evidence_report').get().n||
    counts.admitted!==db.prepare('SELECT count(*) n FROM evidence_admission').get().n)fail('receipt-inventory-totals');
  // Identity/address indexes are immutable projections of original reports.
  // Enforce exact first capture and no missing or spurious logical rows.
  for(const q of [
    'SELECT 1 FROM evidence_identity i WHERE i.first_capture IS NOT (SELECT min(r.first_capture) FROM evidence_report r WHERE r.system_id=i.system_id AND r.name_key=i.name_key) LIMIT 1',
    'SELECT 1 FROM evidence_report r WHERE NOT EXISTS(SELECT 1 FROM evidence_identity i WHERE i.system_id=r.system_id AND i.name_key=r.name_key) LIMIT 1',
    "SELECT 1 FROM evidence_address a WHERE a.first_capture IS NOT (SELECT min(r.first_capture) FROM evidence_report r WHERE r.system_id=a.system_id AND json_extract(r.report_json,'$[1]')=a.system_address) LIMIT 1",
    "SELECT 1 FROM evidence_report r WHERE json_extract(r.report_json,'$[1]') IS NOT NULL AND NOT EXISTS(SELECT 1 FROM evidence_address a WHERE a.system_id=r.system_id AND a.system_address=json_extract(r.report_json,'$[1]')) LIMIT 1",
    'SELECT 1 FROM evidence_admission a JOIN evidence_report r ON r.report_id=a.report_id WHERE a.capture_seq<>r.first_capture OR a.system_id<>r.system_id OR r.report_utc IS NULL OR a.report_utc<>r.report_utc LIMIT 1'
  ])if(db.prepare(q).get())fail('projection-link');
  return last;
}
export async function buildRecoveryBundle({sourceFile,metadata,bundleDir}){
  if(!metadata||metadata.incomplete!==false||!metadata.expectedCapture||!validDigest(metadata.expectedCapture.id)||!validSeq(metadata.expectedCapture.sequence)||
    typeof metadata.namespace!=='string'||typeof metadata.object!=='string'||typeof metadata.bookmark!=='string'||!canonical(metadata.exportedAt))fail('export-metadata');
  if(existsSync(sourceFile+'-wal')||existsSync(sourceFile+'-shm'))fail('export-sidecar-present');
  const stat=statSync(sourceFile);if(!stat.isFile()||!validSeq(stat.size)||stat.size>MAX_DATABASE_BYTES)fail('export-file-size');
  const fileHash=await shaFile(sourceFile);
  if(metadata.expectedFileSha256!=null&&fileHash!==metadata.expectedFileSha256)fail('export-file-hash');
  const db=new DatabaseSync(sourceFile,{readOnly:true});
  let fd;
  try{
    db.exec('PRAGMA query_only=ON; PRAGMA trusted_schema=OFF');
    checkSchema(db);checkIntegrity(db);
    for(const r of db.prepare('SELECT * FROM evidence_report ORDER BY seq').iterate())await checkReport(r);
    const last=await checkReceipts(db,metadata.expectedCapture);
    mkdirSync(bundleDir,{recursive:false,mode:0o700});
    fd=openSync(join(bundleDir,'batches.ndjson'),'wx',0o600);
    const tables=[];
    for(const [table,t] of TABLES.entries()){
      let rows=[],index=0,total=0,previous=ZERO_HASH;
      const flush=async()=>{
        if(!rows.length)return;
        const batch={table,index,previous,rows};batch.hash=await batchHash(batch);
        const line=JSON.stringify(batch);
        if(Buffer.byteLength(line)>MAX_BATCH_BYTES)fail('export-batch-size');
        writeFileSync(fd,line+'\n');total+=rows.length;index++;previous=batch.hash;rows=[];
      };
      for(const row of db.prepare('SELECT '+t.columns.join(',')+' FROM '+t.name+' ORDER BY '+t.order).iterate()){
        const values=t.columns.map(c=>row[c]);
        // Byte budget includes fixed batch envelope and escaped row strings.
        if(rows.length&&(rows.length>=MAX_BATCH_ROWS||Buffer.byteLength(JSON.stringify([...rows,values]))>MAX_BATCH_BYTES-1024))await flush();
        rows.push(values);
      }
      await flush();tables.push({name:t.name,rows:total,batches:index,hash:previous});
    }
    const manifest={version:RECOVERY_VERSION,source:{namespace:metadata.namespace,object:metadata.object,bookmark:metadata.bookmark,exportedAt:metadata.exportedAt,incomplete:false},sourceFileSha256:fileHash,sourceBytes:stat.size,lastCapture:last,tables};
    validateRecoveryManifest(manifest);
    // Fail closed if the source file changed while being read and hashed.
    const end=statSync(sourceFile);
    if(end.size!==stat.size||end.mtimeMs!==stat.mtimeMs||await shaFile(sourceFile)!==fileHash)fail('export-changed-during-read');
    closeSync(fd);fd=undefined;
    writeFileSync(join(bundleDir,'manifest.json'),JSON.stringify(manifest,null,2)+'\n',{flag:'wx',mode:0o600});
    return manifest;
  }finally{if(fd!==undefined)closeSync(fd);db.close();}
}
export async function* readRecoveryBatches(bundleDir){
  const lines=createInterface({input:createReadStream(join(bundleDir,'batches.ndjson')),crlfDelay:Infinity});
  for await(const line of lines){if(!line||Buffer.byteLength(line)>MAX_BATCH_BYTES)fail('invalid-bundle-line');yield JSON.parse(line);}
}
export function readRecoveryManifest(dir){
  const file=join(dir,'manifest.json');if(statSync(file).size>128*1024)fail('manifest-size');
  return validateRecoveryManifest(JSON.parse(readFileSync(file,'utf8')));
}
export async function reconstructRecoveryBundle({bundleDir,targetFile}){
  const manifest=readRecoveryManifest(bundleDir);
  closeSync(openSync(targetFile,'wx',0o600)); // Never overwrite any file.
  const db=new DatabaseSync(targetFile);
  try{
    const recovery=new BgsEvidenceRecovery(nativeStorage(db));
    await recovery.begin(manifest);
    for await(const b of readRecoveryBatches(bundleDir))await recovery.append(b);
    checkIntegrity(db);
    // Recheck the recovered application reports and immutable receipts.
    for(const r of db.prepare('SELECT * FROM evidence_report ORDER BY seq').iterate())await checkReport(r);
    await checkReceipts(db,manifest.lastCapture);
    return recovery.seal();
  }finally{db.close();}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  try{
    const [action,a,b,c]=process.argv.slice(2);
    const result=action==='export'&&a&&b&&c?await buildRecoveryBundle({sourceFile:a,metadata:JSON.parse(readFileSync(b,'utf8')),bundleDir:c}):
      action==='reconstruct'&&a&&b&&!c?await reconstructRecoveryBundle({bundleDir:a,targetFile:b}):fail('usage');
    console.log(JSON.stringify(result,null,2));
  }catch(e){console.error('Archive verification/recovery failed:',/^archive-[a-z-]+$|^recovery-[a-z-]+$/.test(e.message)?e.message:e.name);process.exitCode=1;}
}
