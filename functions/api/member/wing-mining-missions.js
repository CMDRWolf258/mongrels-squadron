import { json, readSession } from '../../../lib/auth.js';
import { getAccount } from '../../../lib/frontier.js';
import { missionSyncKey, visibleMissionSyncRecords, normalizeMissionSyncOp } from '../../../lib/scout-mission-sync.js';

import { readMissionSyncState, validMissionSyncKey } from '../../../lib/mission-sync-storage.js';

const MEMBERS=new Set(['member','officer','site_admin']);
const reply=(body,status=200)=>json(body,{status,headers:{'Cache-Control':'private, no-store','Vary':'Cookie','X-Content-Type-Options':'nosniff'}});

// Only explicit wing mining journal templates; translated display names or
// unrelated cargo delivery missions are not enough to infer eligibility.
export function isWingMiningCandidate(m){
  return m?.wing===true&&typeof m.name==='string'&&/^\$?mission_mining(?:wing)?(?:[_;]|$)/i.test(m.name.trim());
}

export function projectWingMiningSnapshot(state,now=Date.now()){
  if(state===null||state===undefined)return {state:'not_found',snapshotUpdatedAt:null,missions:[]};
  if(state.version!==1||!state.records||typeof state.records!=='object'||Array.isArray(state.records))throw new Error('invalid_snapshot');
  const missions=[];
  for(const m of visibleMissionSyncRecords(state)){
    if(!isWingMiningCandidate(m))continue;
    const normalized=normalizeMissionSyncOp({kind:'upsert',missionId:m.missionId,occurredAt:m.updatedAt,mission:m},now);
    if(!normalized)continue;
    const row=normalized.mission;
    if(row.delivered>=row.count)continue;
    missions.push({
      missionId:row.missionId,name:row.localisedName||row.name,commodity:row.commodity,
      commodityName:row.commodityName||row.commodity,count:row.count,delivered:row.delivered,
      destinationSystem:row.destinationSystem,destinationStation:row.destinationStation,
      faction:row.faction,updatedAt:row.updatedAt,
    });
  }
  const at=Date.parse(state.updatedAt||'');
  return {state:'loaded',snapshotUpdatedAt:Number.isFinite(at)&&at<=now+300000?new Date(at).toISOString():null,missions};
}

export async function onRequestGet({request,env}){
  try{
    const session=await readSession(request,env);
    if(!session)return reply({ok:false,error:'authentication_required'},401);
    if(!MEMBERS.has(session.access))return reply({ok:false,error:'member_access_required'},403);
    if(!env?.DAILY_ORDERS||typeof env.DAILY_ORDERS.get!=='function'||typeof env.DAILY_ORDERS.put!=='function')return reply({ok:false,error:'mission_sync_unavailable'},503);
    // Never accept an owner ID, commander, Scout token or key from the URL.
    // Resolve the same verified Frontier identity used when Scout is paired.
    const account=await getAccount(env,session.sub);
    const commander=typeof account?.commander==='string'?account.commander.trim():'';
    const key=commander&&commander.toLowerCase()!=='unknown cmdr'?missionSyncKey(session.sub,commander):null;
    if(!validMissionSyncKey(key))return reply({ok:true,state:'unlinked',snapshotUpdatedAt:null,missions:[]});
    const data=await readMissionSyncState(env,key);
    return reply({ok:true,...projectWingMiningSnapshot(data)});
  }catch(error){
    console.error('Own wing mining mission snapshot unavailable',error);
    return reply({ok:false,error:'mission_sync_unavailable'},503);
  }
}
