// Offline owner-operated file exporter; closed databases only, no cloud access.
import {readFileSync,statSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {buildOutcomePreview} from './bgs-evidence-outcomes.mjs';
import {openActivityExport} from './bgs-evidence-activity-archive.mjs';
import {readOnly} from './bgs-evidence-retention-preview.mjs';
import {MAX_DATABASE_BYTES} from '../lib/bgs-evidence-store.js';
import {validProviderId,validDigest} from '../lib/bgs-evidence.js';
import '../js/wolf-bgs-intelligence-data.js';
const D=globalThis.WolfBgsIntelligenceData;
const fail=x=>{throw new Error('dashboard-'+x);};
function json(path,max){
  const f=statSync(path);if(!f.isFile()||f.size<1||f.size>max)fail('input-size');
  const raw=readFileSync(path);if(raw.length>max)fail('input-size');
  return JSON.parse(raw.toString('utf8'));
}
function measure(db){return db.prepare('PRAGMA page_count').get().page_count*db.prepare('PRAGMA page_size').get().page_size;}
export async function buildDashboardPacket({historyDb,activityDb,requests,reportingSnapshot=null,now=Date.now()}){
  if(!Array.isArray(requests)||requests.length<1||requests.length>D.MAX_QUERIES)fail('request-count');
  const seen=new Set(),outcomes=[],holds=[];
  for(const q of requests){
    if(!q||typeof q!=='object'||Object.keys(q).sort().join(',')!=='fromCaptureId,systemId,toCaptureId'||
       !validProviderId(q.systemId)||!validDigest(q.fromCaptureId)||!validDigest(q.toCaptureId)||q.fromCaptureId===q.toCaptureId)fail('request-format');
    const key=[q.systemId.toLowerCase(),q.fromCaptureId,q.toCaptureId].join('/');
    if(seen.has(key))fail('duplicate-request');seen.add(key);
    try{outcomes.push(await buildOutcomePreview({historyDb,activityDb,...q}));}
    catch(e){if(!(e instanceof TypeError)||!/^outcomes-[a-z-]+$/.test(e.message))throw e;holds.push({systemId:q.systemId.toLowerCase(),fromCaptureId:q.fromCaptureId,toCaptureId:q.toCaptureId,reason:e.message});}
  }
  const payload={kind:'mongrel-bgs-intelligence-file',schemaVersion:1,scope:'operator-local-files-not-live',createdAt:new Date(now).toISOString(),
    measurements:{historyBytes:measure(historyDb),activityBytes:measure(activityDb)},reporting:reportingSnapshot===null?null:D.projectReporting(reportingSnapshot),holds,outcomes};
  const packet={...payload,packetHash:await D.hash(payload)};
  await D.validatePacket(packet);
  if(Buffer.byteLength(JSON.stringify(packet)+'\n')>D.MAX_FILE)fail('output-size');
  return packet;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  let h,a;
  try{
    const [history,activity,requests,output,status,...extra]=process.argv.slice(2);
    if(!output||extra.length)fail('usage-history-ledger-requests-output-optional-status');
    h=readOnly(history,MAX_DATABASE_BYTES);a=openActivityExport(activity);
    const p=await buildDashboardPacket({historyDb:h,activityDb:a,requests:json(requests,65536),reportingSnapshot:status?json(status,65536):null});
    writeFileSync(output,JSON.stringify(p)+'\n',{flag:'wx',mode:0o600});
    console.log(JSON.stringify({outcomes:p.outcomes.length,holds:p.holds.length,packetHash:p.packetHash,measurement:'local-sqlite-pages'}));
  }catch(e){console.error('Dashboard export held:',/^(dashboard|intelligence|outcomes|ledger-archive|retention)-[a-z-]+$/.test(e.message)?e.message:e.name);process.exitCode=1;}
  finally{h?.close();a?.close();}
}
