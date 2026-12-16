// Activity storage mode is an operator-controlled deployment setting. Never
// fall back to KV after cutover (including missing binding or network failure).
export const ACTIVITY_PREFIX='frontier-bgs-events:';
export const ACTIVITY_NEW_OWNER_PREFIX='frontier-activity-owner-v1:';
export function activityStoreMode(env){
  const mode=env?.ACTIVITY_STORE_MODE??'legacy';
  if(!['legacy','freeze','durable','durable-readonly'].includes(mode))
    throw new Error('invalid_activity_storage_mode');
  return mode;
}
export async function readLegacyActivityState(env,ownerId){
  return env.DAILY_ORDERS.get(ACTIVITY_PREFIX+ownerId,{type:'json'});
}
function objectStub(env,ownerId){
  if(typeof ownerId!=='string'||!ownerId||ownerId.length>120)throw new Error('invalid_activity_owner');
  const namespace=env?.ACTIVITY_STORE;
  if(!namespace||typeof namespace.idFromName!=='function'||typeof namespace.get!=='function')
    throw new Error('activity_store_binding_missing');
  return namespace.get(namespace.idFromName(ownerId));
}
export async function durableActivityCall(env,ownerId,action,body={}){
  const stub=objectStub(env,ownerId);
  const call=async (name,payload)=>stub.fetch('https://activity.internal/'+name,{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),
  });
  let response=await call(action,body);
  if(response.status===409&&(action==='read'||action==='merge')){
    // Every existing owner must be explicitly seeded during the frozen
    // migration. Only a genuinely new owner may bootstrap an empty store.
    const prior=await readLegacyActivityState(env,ownerId);
    if(prior!==null&&prior!==undefined)throw new Error('activity_owner_migration_required');
    if(activityStoreMode(env)!=='durable')throw new Error('activity_owner_migration_required');
    // A new owner's key is registered before creating its object, so frozen
    // rollback can enumerate it even when no legacy activity key exists.
    await env.DAILY_ORDERS.put(ACTIVITY_NEW_OWNER_PREFIX+ownerId,'1');
    const initialized=await call('initialize',{state:{version:3,events:[],lastScoutActivityAt:null}});
    if(!initialized.ok&&initialized.status!==409)throw new Error('activity_store_initialization_failed');
    response=await call(action,body);
  }
  if(!response.ok)throw new Error('activity_store_'+response.status);
  return response.json();
}
export async function readActivityState(env,ownerId){
  const mode=activityStoreMode(env);
  if(mode==='durable'||mode==='durable-readonly')return durableActivityCall(env,ownerId,'read');
  return readLegacyActivityState(env,ownerId);
}
