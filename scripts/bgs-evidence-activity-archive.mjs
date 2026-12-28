// Native, offline verification and recovery rehearsal. No production writes.
// An independently collected source manifest is mandatory for restore.
import {DatabaseSync} from 'node:sqlite';
import {existsSync,statSync,readFileSync,writeFileSync,mkdtempSync,rmSync,openSync,closeSync,linkSync} from 'node:fs';
import {resolve,dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {BgsActivityLedger,LEDGER_MAX_BYTES} from '../lib/bgs-evidence-activity-ledger.js';
import {nativeStorage} from './bgs-evidence-recovery.mjs';
import {ACTIVITY_TABLES,activityArchiveReader,collectActivityArchive,verifyActivityArchive,validateActivityArchiveManifest} from '../lib/bgs-evidence-activity-archive.js';
const fail=x=>{throw new TypeError('ledger-archive-'+x)};
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const schema=db=>db.prepare('SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY type,name').all().map(r=>[r.type,r.name,r.tbl_name,r.sql.replace(/\s+/g,' ').trim()]);
function integrity(db){
  if(!same(db.prepare('PRAGMA integrity_check').all().map(r=>r.integrity_check),['ok'])||db.prepare('PRAGMA foreign_key_check').all().length)fail('integrity');
  const ref=new DatabaseSync(':memory:');
  try{new BgsActivityLedger(nativeStorage(ref));if(!same(schema(db),schema(ref)))fail('schema-mismatch');}finally{ref.close();}
}
export function openActivityExport(path){
  if(existsSync(path+'-wal')||existsSync(path+'-shm')||existsSync(path+'-journal'))fail('live-sidecar');
  const f=statSync(path);if(!f.isFile()||f.size<1||f.size>=LEDGER_MAX_BYTES)fail('input-size');
  const db=new DatabaseSync(path,{readOnly:true});
  try{db.exec('PRAGMA query_only=ON; PRAGMA trusted_schema=OFF');integrity(db);return db;}catch(e){db.close();throw e;}
}
export async function snapshotActivitySource(db,source){
  const manifest={version:1,source,...await collectActivityArchive(activityArchiveReader(nativeStorage(db).sql))};
  return validateActivityArchiveManifest(manifest);
}
export async function verifyActivityExport(path,manifest){
  const db=openActivityExport(path);
  try{return await verifyActivityArchive(activityArchiveReader(nativeStorage(db).sql),manifest);}finally{db.close();}
}
export async function restoreActivityExport(path,manifest,destination){
  validateActivityArchiveManifest(manifest);
  if(existsSync(destination))fail('target-exists');
  const input=openActivityExport(path);
  let target,dir;
  try{
    dir=mkdtempSync(join(dirname(resolve(destination)),'.ledger-recovery-'));const temp=join(dir,'ledger.sqlite');
    closeSync(openSync(temp,'wx',0o600));target=new DatabaseSync(temp);
    const storage=nativeStorage(target);new BgsActivityLedger(storage);
    await verifyActivityArchive(activityArchiveReader(nativeStorage(input).sql),manifest,(i,rows)=>{
      const t=ACTIVITY_TABLES[i],insert=target.prepare('INSERT INTO '+t.name+' ('+t.columns.join(',')+') VALUES ('+t.columns.map(()=>'?').join(',')+')');
      storage.transactionSync(()=>{for(const row of rows)insert.run(...row);if(storage.sql.databaseSize>=LEDGER_MAX_BYTES)fail('restore-capacity');});
    });
    integrity(target);
    const result=await verifyActivityArchive(activityArchiveReader(storage.sql),manifest);
    target.close();target=null;
    // Publish only the fully verified closed file; link is exclusive and never
    // overwrites a pre-existing target. Intermediate files remain private.
    linkSync(temp,destination);
    return {...result,restored:true,productionAuthorized:false};
  }finally{input.close();if(target)target.close();if(dir)rmSync(dir,{recursive:true,force:true});}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  try{
    const [op,path,manifestPath,dest,...extra]=process.argv.slice(2);
    if(!path||!manifestPath||extra.length||!['checkpoint','verify','restore'].includes(op)||((op!=='verify')!==!!dest))fail('usage');
    // checkpoint is for an independently trusted/quiesced native SOURCE.
    // Do not derive the expected checkpoint from the backup being verified.
    if(op==='checkpoint'){
      const db=openActivityExport(path);
      try{const manifest=await snapshotActivitySource(db,JSON.parse(readFileSync(manifestPath,'utf8')));writeFileSync(dest,JSON.stringify(manifest)+'\n',{flag:'wx',mode:0o600});console.log('Trusted-source checkpoint written.');}finally{db.close();}
    }else{
      const manifest=JSON.parse(readFileSync(manifestPath,'utf8'));
      console.log(JSON.stringify(op==='verify'?await verifyActivityExport(path,manifest):await restoreActivityExport(path,manifest,dest)));
    }
  }catch(e){console.error('Activity recovery held:',/^ledger-archive-[a-z-]+$/.test(e.message)?e.message:e.name);process.exitCode=1;}
}
