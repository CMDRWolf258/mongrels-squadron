import { getAccount, requireMember, sameOrigin, privateHeaders } from '../../../lib/frontier.js';
import { dockMarketStatus, setDockMarkets } from '../../../lib/dock-markets.js';
import { json } from '../../../lib/auth.js';

export async function onRequestPost({request,env}){
  const auth=await requireMember(request,env);
  if(auth.response)return auth.response;
  const reply=(body,status=200)=>json(body,{status,headers:privateHeaders()});
  if(!sameOrigin(request)||!request.headers.get('Content-Type')?.startsWith('application/json'))
    return reply({ok:false,error:'request_validation_failed'},403);
  const body=await request.json().catch(()=>null);
  const service=body?.service===undefined?'prices':body.service;
  if(!['prices','equipment','public'].includes(service)||typeof body?.enabled!=='boolean'||typeof body.authorizedAt!=='string')
    return reply({ok:false,error:'invalid_preference'},400);
  try{
    const owner=auth.session.sub;
    const account=await getAccount(env,owner);
    if(!await setDockMarkets(env,owner,account,body.enabled,body.authorizedAt,service))
      return reply({ok:false,error:'account_changed'},409);
    const status=await dockMarketStatus(env,owner,account,service);
    if(status.enabled!==body.enabled)return reply({ok:false,error:'preference_unconfirmed'},503);
    return reply({ok:true,[service==='equipment'?'dockEquipment':service==='public'?'dockPublic':'dockMarkets']:status});
  }catch{return reply({ok:false,error:'preference_unavailable'},503);}
}
