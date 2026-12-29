// Independent operator gate. Never implicitly change the activity/reward store,
// fall back to legacy after cutover, or copy a still-writable KV snapshot.
import {MISSION_SYNC_PREFIX,missionSyncKey,mergeMissionSync,MISSION_SYNC_MAX_AGE_MS} from './scout-mission-sync.js';
export const MISSION_SYNC_REGISTRY_PREFIX='scout-mission-durable-owner-v1:';
export function missionSyncMode(env){
  const mode=env?.MISSION_SYNC_STORE_MODE??'legacy';
  if(!['legacy','freeze','durable','durable-readonly'].includes(mode))throw new Error('invalid_mission_sync_mode');
  return mode;
}
export function validMissionSyncKey(key){
  if(typeof key!=='string'||key.length>512||!key.startsWith(MISSION_SYNC_PREFIX))return false;
  try{
    const parts=key.slice(MISSION_SYNC_PREFIX.length).split(':');
    if(parts.length!==2)return false;
    const owner=decodeURIComponent(parts[0]),commander=decodeURIComponent(parts[1]);
    return owner.length<=120&&missionSyncKey(owner,commander)===key;
  }catch{return false;}
}
function storage(env,key){
  if(!validMissionSyncKey(key))throw new Error('invalid_mission_sync_key');
  const kv=env?.DAILY_ORDERS;
  if(!kv||typeof kv.get!=='function'||typeof kv.put!=='function')throw new Error('mission_sync_storage_unavailable');
  return kv;
}
// The namespace is reused; mission objects have a domain-prefixed identity
// distinct from the existing Discord-owner activity objects.
function stubFor(env,key){
  storage(env,key);
  const ns=env?.ACTIVITY_STORE;
  if(!ns||typeof ns.idFromName!=='function'||typeof ns.get!=='function')throw new Error('mission_sync_binding_missing');
  return ns.get(ns.idFromName('mission-sync:'+key));
}
async function invoke(stub,action,body={}){
  const response=await stub.fetch('https://activity.internal/mission/'+action,{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),
  });
  const value=await response.json();
  if(!value||typeof value!=='object'||Array.isArray(value))throw new Error('invalid_mission_store_response');
  return {status:response.status,value};
}
async function requireNoLegacy(kv,key){
  const prior=await kv.get(key,{type:'json'});
  if(prior!==null&&prior!==undefined)throw new Error('mission_sync_migration_required');
}
function registryKey(key){return MISSION_SYNC_REGISTRY_PREFIX+key.slice(MISSION_SYNC_PREFIX.length);}
async function register(kv,key){
  // Before an initialization can commit, the scope must be enumerable for
  // frozen rollback, even if the original legacy key later expires.
  await kv.put(registryKey(key),'1');
}
export async function readLegacyMissionState(env,key){
  return storage(env,key).get(key,{type:'json'});
}
function currentMissionView(state,now){
  if(state===null)return null;
  // Do not advance a read timestamp or create terminal evidence by pruning.
  if(!state||state.version!==1||!state.records||typeof state.records!=='object'||Array.isArray(state.records))throw new Error('invalid_mission_state');
  return {...state,records:Object.fromEntries(Object.entries(state.records).filter(([,row])=>
    row&&Number.isFinite(Date.parse(row.updatedAt))&&Date.parse(row.updatedAt)>=now-MISSION_SYNC_MAX_AGE_MS))};
}
export async function readMissionSyncState(env,key){
  const mode=missionSyncMode(env),kv=storage(env,key);
  if(mode==='legacy'||mode==='freeze')return kv.get(key,{type:'json'});
  const result=await invoke(stubFor(env,key),'read');
  if(result.status===409&&result.value.error==='migration_required'){
    await requireNoLegacy(kv,key);
    // A registered but uninitialized scope could be a pending bootstrap.
    // Do not present a definitive empty list for that ambiguous state.
    if(await kv.get(registryKey(key))!==null)throw new Error('mission_sync_initialization_pending');
    return null; // No recorded state. GET does not register or initialize.
  }
  if(result.status!==200||!Object.hasOwn(result.value,'state'))throw new Error('mission_sync_read_failed');
  return currentMissionView(result.value.state,Date.now());
}
export async function mergeMissionSyncState(env,key,operations){
  const mode=missionSyncMode(env),kv=storage(env,key);
  if(mode==='freeze'||mode==='durable-readonly')throw new Error('mission_sync_frozen');
  if(mode==='legacy'){
    const prior=await kv.get(key,{type:'json'});
    const result=mergeMissionSync(prior,operations);
    if(!result.rejected&&result.changed)await kv.put(key,JSON.stringify(result.state),{expirationTtl:90*86400});
    return {rejected:result.rejected,accepted:result.accepted,changed:result.changed,updatedAt:result.state.updatedAt};
  }
  const stub=stubFor(env,key);
  let result=await invoke(stub,'merge',{operations});
  if(result.status===409&&result.value.error==='migration_required'){
    // Validate before registration/initialization; invalid/empty batches
    // must not allocate state. Legacy absence is checked only for bootstrap.
    const checked=mergeMissionSync(null,operations);
    if(checked.rejected)return {rejected:checked.rejected};
    await requireNoLegacy(kv,key);
    if(!operations.length)return {rejected:0,accepted:0,changed:false,updatedAt:null};
    await register(kv,key);
    // Atomic initialize+merge, not a snapshot overwrite. Concurrent new
    // clients and retries enter the same transaction.
    result=await invoke(stub,'merge',{operations,initializeIfMissing:true});
  }
  if(result.status===400&&Number.isSafeInteger(result.value.rejected)&&result.value.rejected>0)return result.value;
  if(result.status!==200||result.value.accepted!==operations.length||
    typeof result.value.changed!=='boolean'||!Object.hasOwn(result.value,'updatedAt'))throw new Error('mission_sync_merge_failed');
  return {...result.value,rejected:0};
}
// These helpers are deliberately inaccessible to normal Scout/member routes.
// A migration can initialize only in freeze; a retry cannot overwrite state.
export async function seedMissionSyncState(env,key,state){
  if(missionSyncMode(env)!=='freeze')throw new Error('mission_sync_migration_not_frozen');
  const kv=storage(env,key),stub=stubFor(env,key);
  await register(kv,key);
  const result=await invoke(stub,'initialize',{state});
  if(result.status!==200)throw new Error('mission_sync_seed_failed');
}
export async function exportMissionSyncState(env,key){
  if(!['freeze','durable-readonly'].includes(missionSyncMode(env)))throw new Error('mission_sync_migration_not_frozen');
  const result=await invoke(stubFor(env,key),'export');
  // Unknown/pending bootstrap is distinct from a known, expired snapshot.
  if(result.status===409&&result.value.error==='migration_required')return {initialized:false,state:null};
  if(result.status!==200||!Object.hasOwn(result.value,'state'))throw new Error('mission_sync_export_failed');
  return {initialized:true,state:result.value.state};
}
