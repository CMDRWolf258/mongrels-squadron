import { json, readSession } from '../../../lib/auth.js';
import { sameOrigin } from '../../../lib/frontier.js';
import { ACTIVITY_PREFIX, ACTIVITY_NEW_OWNER_PREFIX, activityStoreMode, readLegacyActivityState, durableActivityCall } from '../../../lib/activity-storage.js';

function reply(value,status=200){return json(value,{status,headers:{'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}});}
async function fingerprint(state){
  const raw=new TextEncoder().encode(JSON.stringify(state));
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256',raw))].map(x=>x.toString(16).padStart(2,'0')).join('');
}
async function authorize(request,env){
  const session=await readSession(request,env);
  if(!session)return reply({ok:false,error:'authentication_required'},401);
  if(session.access!=='site_admin')return reply({ok:false,error:'site_admin_access_required'},403);
  if(!['freeze','durable-readonly'].includes(activityStoreMode(env)))return reply({ok:false,error:'activity_migration_not_frozen'},409);
  return null;
}
function owner(value){return typeof value==='string'&&value.length>0&&value.length<=120?value:null;}
export async function onRequestGet({request,env}){
  const denied=await authorize(request,env);if(denied)return denied;
  const params=new URL(request.url).searchParams;
  const id=owner(params.get('ownerId'));
  const mode=activityStoreMode(env);
  try{
    if(id){
      const state=mode==='freeze'?await readLegacyActivityState(env,id):await durableActivityCall(env,id,'read');
      if(!state)return reply({ok:false,error:'activity_owner_not_found'},404);
      return reply({ok:true,ownerId:id,state,sha256:await fingerprint(state)});
    }
    const prefix=params.get('inventory')==='new'?ACTIVITY_NEW_OWNER_PREFIX:ACTIVITY_PREFIX;
    const cursor=params.get('cursor')||undefined;
    const page=await env.DAILY_ORDERS.list({prefix,limit:200,...(cursor?{cursor}:{})});
    return reply({ok:true,owners:page.keys.map(k=>k.name.slice(prefix.length)),complete:page.list_complete,cursor:page.list_complete?null:page.cursor});
  }catch(error){return reply({ok:false,error:'activity_migration_read_failed'},503);}
}
export async function onRequestPost({request,env}){
  const denied=await authorize(request,env);if(denied)return denied;
  if(activityStoreMode(env)!=='freeze'||!sameOrigin(request,'mongrel-activity-migration'))return reply({ok:false,error:'activity_migration_not_authorized'},403);
  let body;try{body=await request.json();}catch{return reply({ok:false,error:'invalid_json'},400);}
  const id=owner(body?.ownerId);
  if(!id||!(/^[0-9a-f]{64}$/).test(body?.sha256||''))return reply({ok:false,error:'invalid_activity_seed'},400);
  try{
    const state=await readLegacyActivityState(env,id);
    if(!state)return reply({ok:false,error:'activity_owner_not_found'},404);
    const sha256=await fingerprint(state);
    if(sha256!==body.sha256)return reply({ok:false,error:'legacy_activity_changed'},409);
    await durableActivityCall(env,id,'initialize',{state});
    const stored=await durableActivityCall(env,id,'read');
    if(await fingerprint(stored)!==sha256)return reply({ok:false,error:'activity_migration_mismatch'},409);
    return reply({ok:true,ownerId:id,eventCount:state.events.length,sha256});
  }catch(error){return reply({ok:false,error:'activity_migration_seed_failed'},503);}
}
