// Local-only private pilot. No public API, production bindings, alarms or
// Cloudflare deploy configuration. One coordinator owns lifetime reservations.
import {authenticateScoutActivity} from '../../lib/scout-activity.js';
import {activityLedgerOwnerKey} from '../../lib/bgs-evidence-activity.js';
import {BgsActivitySourceBridge,SOURCE_PHYSICAL_MAX_BYTES} from '../../lib/bgs-evidence-source-bridge.js';
import {BgsReportingDirectory,qualifyScoutReport,REPORTING_COORDINATOR,REPORTING_MAX_OWNERS} from '../../lib/bgs-evidence-reporting.js';
import {digest,validDigest} from '../../lib/bgs-evidence.js';
import {validState} from '../activity-store/index.js';
export {BgsActivityLedgerNamespace} from '../bgs-activity-ledger/index.js';
const json=(o,status=200,headers={})=>Response.json(o,{status,headers:{'Cache-Control':'no-store',...headers}});
const fail=x=>{throw new TypeError('report-'+x)};
const name=(x,n)=>typeof x==='string'&&x.length>0&&x.length<=n&&x.trim()===x&&!/[\u0000-\u001f\u007f]/.test(x);
function secret(request,expected){
  const received=request.headers.get('X-BGS-Reporting-Capability');
  if(typeof expected!=='string'||expected.length<32||expected.length>1024||typeof received!=='string'||received.length!==expected.length)return false;
  let diff=0;for(let i=0;i<expected.length;i++)diff|=received.charCodeAt(i)^expected.charCodeAt(i);return diff===0;
}
async function body(request,max){
  const reader=request.body?.getReader();if(!reader)fail('body-required');
  const chunks=[];let size=0;
  for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>max){await reader.cancel();fail('body-limit');}chunks.push(value);}
  const data=new Uint8Array(size);let offset=0;for(const chunk of chunks){data.set(chunk,offset);offset+=chunk.byteLength;}
  try{return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(data));}catch{fail('body-invalid');}
}
const err=e=>e instanceof TypeError&&/^(report|bridge|ledger)-[a-z-]+$/.test(e.message)?e.message:'report-operation-unconfirmed';
function failure(reason){
  const status=reason==='report-body-limit'?413:reason==='report-not-enrolled-or-paused'||reason==='report-not-enrolled'?403:
    reason.includes('capacity-held')||reason.includes('unconfirmed')||reason.includes('superseded')||reason.includes('unavailable')||reason.includes('operation-failed')?503:
    reason==='report-busy'||reason.includes('conflict')||reason.includes('migration-required')?409:422;
  return json({ok:false,error:reason,coverageComplete:false},status);
}
function privateConfig(env){
  const required=[env.BGS_ACTIVITY_PROJECTION_SECRET,env.BGS_REPORTING_ADMIN_SECRET,env.BGS_REPORTING_INTERNAL_SECRET];
  return required.every(x=>typeof x==='string'&&x.length>=32&&x.length<=1024)&&new Set(required).size===required.length;
}
const stub=(namespace,id)=>namespace.get(namespace.idFromName(id));
async function requestSource(env,slot,ownerId,path,data={}){
  if(!env.BGS_ENROLLED_SOURCE||!Number.isInteger(slot)||slot<1||slot>REPORTING_MAX_OWNERS)fail('source-unavailable');
  let response;
  try{response=await stub(env.BGS_ENROLLED_SOURCE,'bgs-source-slot-'+slot).fetch('https://bgs-source.internal/'+path,{method:'POST',
    headers:{'Content-Type':'application/json','X-BGS-Reporting-Capability':env.BGS_REPORTING_INTERNAL_SECRET},body:JSON.stringify({ownerId,data})});}
  catch{fail('source-unconfirmed');}
  let value;try{value=await response.json();}catch{fail('source-unconfirmed');}
  if(!response.ok||value.ok!==true){
    if(typeof value.error==='string'&&/^(bridge|ledger|report)-[a-z-]+$/.test(value.error))throw new TypeError(value.error);
    fail('source-unconfirmed');
  }
  return value.result;
}
export class BgsEnrolledActivitySourceNamespace{
  constructor(ctx,env){this.ctx=ctx;this.env=env;}
  async fetch(request){
    if(request.method!=='POST')return json({error:'method-not-allowed'},405);
    const action=new URL(request.url).pathname;
    if(!['/initialize','/merge','/status','/drain'].includes(action))return json({error:'not-found'},404);
    if(!privateConfig(this.env)||!secret(request,this.env.BGS_REPORTING_INTERNAL_SECRET))return json({error:'forbidden'},403);
    try{
      const slot=this.ctx.id.name;if(!Array.from({length:REPORTING_MAX_OWNERS},(_,i)=>'bgs-source-slot-'+(i+1)).includes(slot))return json({error:'not-found'},404);
      const envelope=await body(request,8*1024*1024),owner=envelope.ownerId,data=envelope.data;if(!name(owner,120)||!data||typeof data!=='object')fail('scope-unavailable');
      const bridge=new BgsActivitySourceBridge(this.ctx.storage,{owner,secret:this.env.BGS_ACTIVITY_PROJECTION_SECRET,physicalBytes:SOURCE_PHYSICAL_MAX_BYTES});
      const ownerKey=await bridge.ownerKey();
      if(action==='/initialize'){
        if(!validState(data.state)||!validDigest(data.seedHash)||await digest(data.state)!==data.seedHash)fail('seed-invalid');
        const result=await bridge.initialize(data.state);
        // A successful exact trusted seed receipt, not proof of original source completeness.
        return json({ok:true,result:{ownerKey,seedHash:data.seedHash,...result,committed:true}});
      }
      if(action==='/status')return json({ok:true,result:await bridge.status()});
      if(action==='/merge'){
        const requestHash=await digest(data),r=await bridge.merge(data);
        // Receipt deliberately omits the ordinary retained raw state.
        return json({ok:true,result:{ownerKey,requestHash,committed:true,changed:r.changed,eventChanged:r.eventChanged,
          added:r.added,updated:r.updated,removed:r.removed,lastScoutActivityAt:r.lastScoutActivityAt}});
      }
      const ns=this.env.BGS_ACTIVITY_LEDGER;if(!ns)fail('destination-unavailable');
      const result=await bridge.drainOne(async batch=>{
        let r;try{r=await stub(ns,'mongrel-activity-intelligence-rehearsal-v1').fetch('https://ledger.internal/record',
          {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(batch)});}catch{fail('destination-unconfirmed');}
        const v=await r.json();if(!r.ok||v.ok!==true){
          if(v.error==='ledger-capacity-held')throw new TypeError(v.error);
          fail('destination-unconfirmed');
        }
        return v.result;
      });
      return json({ok:true,result:{ownerKey,...result}});
    }catch(e){return failure(err(e));}
  }
}
export class BgsReportingCoordinatorNamespace{
  constructor(ctx,env){this.ctx=ctx;this.env=env;}
  async fetch(request){
    if(request.method!=='POST')return json({error:'method-not-allowed'},405);
    if(this.ctx.id.name!==REPORTING_COORDINATOR||!privateConfig(this.env))return json({error:'not-found'},404);
    const path=new URL(request.url).pathname,env=this.env;
    if(!['/enroll','/pause','/resume','/status','/drain','/scout'].includes(path))return json({error:'not-found'},404);
    // Admin/operator control is distinct from the per-commander Scout token.
    if(path!=='/scout'&&!secret(request,env.BGS_REPORTING_ADMIN_SECRET))return json({error:'forbidden'},403);
    let directory,claim,key;
    try{
      if(path==='/scout'){
        const auth=await authenticateScoutActivity(request,env);
        if(!auth||!name(auth.ownerId,120)||!name(auth.id,80))return json({ok:false,error:'invalid-scout-token-or-owner'},401);
        key=await activityLedgerOwnerKey({secret:env.BGS_ACTIVITY_PROJECTION_SECRET,owner:auth.ownerId});
        directory=new BgsReportingDirectory(this.ctx.storage);
        claim=directory.claim(key,'ingest',auth);
        if(!claim.allowed)return json({ok:false,error:claim.reason,coverageComplete:false},429,{'Retry-After':String(claim.retryAfterSeconds)});
        // Authenticate and reserve budget before reading candidate payload;
        // existing Scout token registry is read-only. Do not write live rate KV.
        const received=Date.now(),input=await body(request,96000),{normalized,summary}=qualifyScoutReport(input,auth,received);
        let receipt=null;
        if(summary.received){
          const payload={events:normalized.events,excluded:normalized.excluded,metadata:{lastScoutActivityAt:normalized.lastActivityAt}};
          const requestHash=await digest(payload);
          receipt=await requestSource(env,claim.slot,claim.ownerId,'merge',payload);
          if(receipt.ownerKey!==key||receipt.requestHash!==requestHash||receipt.committed!==true||typeof receipt.changed!=='boolean'||typeof receipt.eventChanged!=='boolean'||
            ![receipt.added,receipt.updated,receipt.removed].every(n=>Number.isSafeInteger(n)&&n>=0))fail('source-receipt-unconfirmed');
        }
        if(!directory.finish(key,claim.attempt,{ok:true,summary}))fail('source-receipt-superseded');
        return json({ok:true,accepted:true,sourceCommitted:!!receipt,received:summary.received,normalized:summary.normalized,excluded:summary.excluded,
          changed:receipt?.changed??false,eventChanged:receipt?.eventChanged??false,added:receipt?.added??0,updated:receipt?.updated??0,removed:receipt?.removed??0,
          rejected:0,lastScoutActivityAt:receipt?.lastScoutActivityAt??null,sourceReceiptHash:receipt?.requestHash??null,scout:auth.label,
          firstEventAt:summary.firstEventAt,lastEventAt:summary.lastEventAt,receivedAt:new Date(received).toISOString(),
          deliveryConfirmed:false,coverageComplete:false,clientCoverage:summary.clientCoverage});
      }
      const input=await body(request,path==='/enroll'?8*1024*1024:4096);
      directory=new BgsReportingDirectory(this.ctx.storage);
      if(path==='/enroll'){
        const {ownerId,tokenId,seed,seedHash}=input;
        if(!name(ownerId,120)||!name(tokenId,80)||!validState(seed)||!validDigest(seedHash)||await digest(seed)!==seedHash)fail('seed-invalid');
        key=await activityLedgerOwnerKey({secret:env.BGS_ACTIVITY_PROJECTION_SECRET,owner:ownerId});
        const p=directory.reserve({ownerKey:key,ownerId,tokenId,seedHash});
        if(p.phase!=='reserved')return json({ok:true,ownerKey:key,phase:p.phase,unchanged:true});
        const receipt=await requestSource(env,p.slot,ownerId,'initialize',{state:seed,seedHash});
        if(receipt.ownerKey!==key||receipt.seedHash!==seedHash||receipt.committed!==true||receipt.eventCount!==seed.events.length)fail('source-seed-unconfirmed');
        return json({ok:true,ownerKey:key,phase:directory.activate(key),unchanged:p.unchanged});
      }
      if(path==='/pause'||path==='/resume')return json({ok:true,phase:directory.phase(input.ownerKey,path==='/pause'?'paused':'active')});
      if(path==='/status'){
        const result=directory.status();
        if(input.ownerKey!==undefined){
          if(!validDigest(input.ownerKey))fail('owner-key-invalid');
          const row=directory.row(input.ownerKey);if(!row)fail('not-enrolled');
          if(row.phase==='reserved')result.source={state:'seed-unconfirmed'};
          else try{const v=await requestSource(env,row.slot,row.owner_id,'status');
            result.source=v.ownerKey===input.ownerKey?v:{state:'source-scope-unconfirmed'};
          }catch{result.source={state:'source-status-unconfirmed'};}
        }
        return json({ok:true,result});
      }
      key=input.ownerKey;claim=directory.claim(key,'drain');
      if(!claim.allowed)return json({ok:false,error:claim.reason,coverageComplete:false},429,{'Retry-After':String(claim.retryAfterSeconds)});
      const result=await requestSource(env,claim.slot,claim.ownerId,'drain');
      if(result.ownerKey!==key||typeof result.delivered!=='boolean')fail('destination-receipt-unconfirmed');
      if(!directory.finish(key,claim.attempt,{ok:true,delivered:result.delivered,sequence:result.sequence,heldClockOrAge:result.totals?.heldClockOrAge??0,disputed:result.totals?.disputed??0}))fail('destination-receipt-superseded');
      return json({ok:true,result:{...result,coverageComplete:false}});
    }catch(e){
      const reason=err(e);
      if(path==='/enroll'&&directory&&key)try{directory.seedHold(key,reason);}catch{/* reservation still persists */}
      if(claim?.allowed&&directory&&key)try{directory.finish(key,claim.attempt,{ok:false,reason});}catch{/* durable claim remains uncertain */}
      return failure(reason);
    }
  }
}
export default {fetch(){return new Response('Not found',{status:404});}};
