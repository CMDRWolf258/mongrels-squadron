// Maintenance-only migration. No normal member/Scout access or cloud writes
// unless an operator has separately selected the frozen migration mode.
import {json,readSession} from '../../../lib/auth.js';
import {sameOrigin} from '../../../lib/frontier.js';
import {MISSION_SYNC_PREFIX} from '../../../lib/scout-mission-sync.js';
import {MISSION_SYNC_REGISTRY_PREFIX,missionSyncMode,validMissionSyncKey,readLegacyMissionState,
  seedMissionSyncState,exportMissionSyncState} from '../../../lib/mission-sync-storage.js';
const reply=(value,status=200)=>json(value,{status,headers:{'Cache-Control':'private, no-store','Vary':'Cookie','X-Content-Type-Options':'nosniff'}});
async function digest(state){
  const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(state)));
  return Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,'0')).join('');
}
async function authorize(request,env){
  const session=await readSession(request,env);
  if(!session)return reply({ok:false,error:'authentication_required'},401);
  if(session.access!=='site_admin')return reply({ok:false,error:'site_admin_access_required'},403);
  if(!['freeze','durable-readonly'].includes(missionSyncMode(env)))return reply({ok:false,error:'mission_sync_migration_not_frozen'},409);
  return null;
}
export async function onRequestGet({request,env}){
  try{
    const denied=await authorize(request,env);if(denied)return denied;
    const params=new URL(request.url).searchParams;
    const key=params.get('key');
    // Legacy backups are only obtained while frozen. Read-only durable
    // exports are authoritative for rollback; null initialized state is
    // distinct from an uninitialized registry entry.
    const source=params.get('source')||(missionSyncMode(env)==='freeze'?'legacy':'durable');
    if(!['legacy','durable'].includes(source))return reply({ok:false,error:'invalid_source'},400);
    if(source==='legacy'&&missionSyncMode(env)!=='freeze')return reply({ok:false,error:'legacy_not_authoritative'},409);
    if(key!==null){
      if(!validMissionSyncKey(key))return reply({ok:false,error:'invalid_scope'},400);
      if(source==='legacy'){
        const state=await readLegacyMissionState(env,key);
        if(!state)return reply({ok:false,error:'mission_sync_scope_not_found'},404);
        return reply({ok:true,key,source,state,sha256:await digest(state)});
      }
      const snapshot=await exportMissionSyncState(env,key);
      if(!snapshot.initialized)return reply({ok:false,error:'mission_sync_scope_not_initialized'},409);
      return reply({ok:true,key,source,state:snapshot.state,sha256:await digest(snapshot.state)});
    }
    const prefix=source==='legacy'?MISSION_SYNC_PREFIX:MISSION_SYNC_REGISTRY_PREFIX;
    const cursor=params.get('cursor')||undefined;
    const page=await env.DAILY_ORDERS.list({prefix,limit:200,...(cursor?{cursor}:{})});
    if(!Array.isArray(page.keys)||typeof page.list_complete!=='boolean'||(!page.list_complete&&!page.cursor))throw new Error('invalid_inventory_page');
    const keys=page.keys.map(row=>MISSION_SYNC_PREFIX+row.name.slice(prefix.length));
    if(!keys.every(validMissionSyncKey))throw new Error('invalid_inventory_key');
    return reply({ok:true,source,keys,complete:page.list_complete,cursor:page.list_complete?null:page.cursor});
  }catch{return reply({ok:false,error:'mission_sync_migration_read_failed'},503);}
}
export async function onRequestPost({request,env}){
  try{
    const denied=await authorize(request,env);if(denied)return denied;
    if(missionSyncMode(env)!=='freeze'||!sameOrigin(request,'mongrel-mission-sync-migration'))
      return reply({ok:false,error:'mission_sync_migration_not_authorized'},403);
    let body;try{body=await request.json();}catch{return reply({ok:false,error:'invalid_json'},400);}
    if(!validMissionSyncKey(body?.key)||!(/^[a-f0-9]{64}$/).test(body?.sha256||''))
      return reply({ok:false,error:'invalid_mission_sync_seed'},400);
    const state=await readLegacyMissionState(env,body.key);
    if(!state)return reply({ok:false,error:'mission_sync_scope_not_found'},404);
    const sha256=await digest(state);
    if(sha256!==body.sha256)return reply({ok:false,error:'legacy_mission_sync_changed'},409);
    await seedMissionSyncState(env,body.key,state);
    const stored=await exportMissionSyncState(env,body.key);
    if(!stored.initialized||await digest(stored.state)!==sha256)
      return reply({ok:false,error:'mission_sync_migration_mismatch'},409);
    return reply({ok:true,key:body.key,sha256});
  }catch{return reply({ok:false,error:'mission_sync_migration_seed_failed'},503);}
}
