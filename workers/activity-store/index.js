import { marketStoreRequest } from './market-store.js';
import { reconcileActivityState } from '../../lib/frontier.js';
import { mergeMissionSync, MISSION_SYNC_MAX_AGE_MS } from '../../lib/scout-mission-sync.js';

// One SQLite-backed object per owner. Chunked snapshot storage avoids the
// per-value size limit while preserving the existing event ordering/metadata.
// No external I/O occurs inside the transaction; only deterministic hashes
// and local durable storage. No in-memory locks or optimistic acknowledgments.
const manifest=scope=>scope+':manifest';
const MISSION_INITIALIZED='mission:initialized';
const CHUNK_SIZE=16384;
const MAX_CHUNKS=2048;
function chunkKey(i,scope){return scope+':chunk:'+i;}
function json(value,status=200){return Response.json(value,{status,headers:{'Cache-Control':'no-store'}});}
export async function loadState(tx,scope='activity'){
  const n=await tx.get(manifest(scope));
  if(n===undefined)return null;
  if(!Number.isInteger(n)||n<1||n>MAX_CHUNKS)throw new Error('invalid_activity_manifest');
  const pieces=[];
  for(let start=0;start<n;start+=128){
    const keys=Array.from({length:Math.min(128,n-start)},(_,i)=>chunkKey(start+i,scope));
    const values=await tx.get(keys);
    for(const key of keys){
      const piece=values.get(key);
      if(typeof piece!=='string')throw new Error('activity_chunk_missing');
      pieces.push(piece);
    }
  }
  return JSON.parse(pieces.join(''));
}
export async function writeState(tx,state,scope='activity'){
  const raw=JSON.stringify(state);
  const n=Math.ceil(raw.length/CHUNK_SIZE);
  if(n<1||n>MAX_CHUNKS)throw new Error('activity_state_too_large');
  const old=await tx.get(manifest(scope))??0;
  for(let start=0;start<n;start+=128){
    const keys=Array.from({length:Math.min(128,n-start)},(_,i)=>chunkKey(start+i,scope));
    const values=await tx.get(keys);
    const changed={};
    for(let j=0;j<keys.length;j++){
      const i=start+j,key=keys[j],part=raw.slice(i*CHUNK_SIZE,(i+1)*CHUNK_SIZE);
      if(values.get(key)!==part)changed[key]=part;
    }
    if(Object.keys(changed).length)await tx.put(changed);
  }
  for(let start=n;start<old;start+=128){
    await tx.delete(Array.from({length:Math.min(128,old-start)},(_,i)=>chunkKey(start+i,scope)));
  }
  if(old!==n)await tx.put(manifest(scope),n);
}
async function clearMissionState(tx){
  const n=await tx.get(manifest('mission'));
  if(n===undefined)return;
  if(!Number.isInteger(n)||n<1||n>MAX_CHUNKS)throw new Error('invalid_mission_manifest');
  for(let start=0;start<n;start+=128){
    await tx.delete(Array.from({length:Math.min(128,n-start)},(_,i)=>chunkKey(start+i,'mission')));
  }
  await tx.delete(manifest('mission'));
}
export function validMissionSeed(state){
  if(!state||state.version!==1||!state.records||typeof state.records!=='object'||Array.isArray(state.records)
    ||!Number.isFinite(Date.parse(state.updatedAt))||Date.parse(state.updatedAt)>Date.now()+300000)return false;
  // Preserve existing legacy data exactly, including an invalid cargo row
  // that the existing projection hides. Reject invalid record identities or
  // dates rather than silently deleting anything in migration.
  return Object.entries(state.records).every(([key,row])=>
    row&&typeof row==='object'&&Number.isSafeInteger(row.missionId)&&row.missionId>0
    &&String(row.missionId)===key&&typeof row.closed==='boolean'&&Number.isFinite(Date.parse(row.updatedAt))
    &&(row.closed||row.mission&&row.mission.missionId===row.missionId));
}
function expiresAt(state){return Date.parse(state?.updatedAt||'')+MISSION_SYNC_MAX_AGE_MS;}
function liveMissionState(state,now){
  if(!state)return null;
  if(!Number.isFinite(expiresAt(state)))throw new Error('invalid_mission_expiry');
  return expiresAt(state)<=now?null:state;
}
async function scheduleMissionExpiry(storage,state){
  if(!state)return;
  const expiry=expiresAt(state);
  const alarm=await storage.getAlarm();
  // Avoid rewriting the alarm on every progress report. When the earlier
  // alarm fires it reevaluates the latest committed expiry in a transaction.
  if(alarm===null||alarm>expiry)await storage.setAlarm(expiry);
}
async function missionRequest(ctx,action,body){
  if(!['read','export','initialize','merge'].includes(action))return json({error:'not_found'},404);
  if(action==='initialize'&&!validMissionSeed(body?.state))return json({error:'invalid_seed'},400);
  if(action==='merge'&&(!Array.isArray(body?.operations)||body.operations.length>24))return json({error:'invalid_operations'},400);
  const outcome=await ctx.storage.transaction(async tx=>{
    const initialized=await tx.get(MISSION_INITIALIZED)===true;
    const raw=await loadState(tx,'mission');
    if(!initialized&&raw!==null)throw new Error('mission_state_without_marker');
    if(action==='initialize'){
      if(initialized){
        if(JSON.stringify(raw)===JSON.stringify(body.state))return {status:200,value:{initialized:false}};
        return {status:409,value:{error:'already_initialized'}};
      }
      await writeState(tx,body.state,'mission');
      await tx.put(MISSION_INITIALIZED,true);
      await scheduleMissionExpiry(ctx.storage,body.state);
      return {status:200,value:{initialized:true}};
    }
    // All active requests use one object per authenticated mission scope.
    // No KV, network calls or unconfirmed writes occur in this transaction.
    if(!initialized&&!(action==='merge'&&body.initializeIfMissing===true))
      return {status:409,value:{error:'migration_required'}};
    // Exact raw storage for controlled migration verification; the normal
    // read path sees the old 90-day TTL even if an alarm is delayed.
    if(action==='export')return {status:200,value:{state:raw}};
    const prior=liveMissionState(raw,Date.now());
    if(action==='read')return {status:200,value:{state:prior}};
    const result=mergeMissionSync(prior,body.operations);
    if(result.rejected)return {status:400,value:{error:'invalid_mission_operations',rejected:result.rejected}};
    if(result.changed){
      await writeState(tx,result.state,'mission');
      if(!initialized)await tx.put(MISSION_INITIALIZED,true);
      await scheduleMissionExpiry(ctx.storage,result.state);
    }
    return {status:200,value:{accepted:result.accepted,changed:result.changed,updatedAt:result.state.updatedAt}};
  });
  return json(outcome.value,outcome.status);
}

export function validState(state){
  return state&&typeof state==='object'&&!Array.isArray(state)&&Array.isArray(state.events)
    &&state.events.length<=1000&&state.events.every(e=>e&&typeof e==='object'&&!Array.isArray(e));
}
export class MemberActivityStore{
  constructor(ctx){this.ctx=ctx;}
  async fetch(request){
    if(request.method!=='POST')return json({error:'method_not_allowed'},405);
    const action=new URL(request.url).pathname;
    if(action.startsWith('/market/v2/')){
      let body;try{body=await request.json();}catch{return json({error:'invalid_json'},400);}
      return marketStoreRequest(this.ctx,action.slice('/market/v2/'.length),body);
    }
    if(action.startsWith('/mission/')){
      let body;try{body=await request.json();}catch{return json({error:'invalid_json'},400);}
      return missionRequest(this.ctx,action.slice('/mission/'.length),body);
    }
    if(!['/read','/merge','/initialize'].includes(action))return json({error:'not_found'},404);
    const body=await request.json();
    if(action==='/initialize'&&!validState(body.state))return json({error:'invalid_seed'},400);
    if(action==='/merge'&&(!Array.isArray(body.events)||!Array.isArray(body.excluded)
      ||!body.metadata||typeof body.metadata!=='object'))return json({error:'invalid_merge'},400);
    const outcome=await this.ctx.storage.transaction(async tx=>{
      const prior=await loadState(tx);
      if(action==='/initialize'){
        if(prior!==null){
          if(JSON.stringify(prior)===JSON.stringify(body.state))
            return {status:200,value:{initialized:false,eventCount:prior.events.length}};
          return {status:409,value:{error:'already_initialized'}};
        }
        await writeState(tx,body.state);
        return {status:200,value:{initialized:true,eventCount:body.state.events.length}};
      }
      if(prior===null)return {status:409,value:{error:'migration_required'}};
      if(action==='/read')return {status:200,value:prior};
      const {state,result}=await reconcileActivityState(prior,body.events,body.excluded,body.metadata);
      if(result.changed)await writeState(tx,state);
      return {status:200,value:result};
    });
    return json(outcome.value,outcome.status);
  }
  async alarm(){
    await this.ctx.storage.transaction(async tx=>{
      if(await tx.get(MISSION_INITIALIZED)!==true)return;
      const state=await loadState(tx,'mission');
      if(!state)return;
      if(liveMissionState(state,Date.now())===null){
        await clearMissionState(tx);
        // Retain only the tiny initialized marker, not the expired cargo
        // snapshots. An initialized empty scope never reads obsolete KV.
      }else await this.ctx.storage.setAlarm(expiresAt(state));
    });
  }
}
// Worker is namespace-only. No public migration or activity endpoint.
export default {fetch(){return new Response('Not found',{status:404});}};

