import {requireMember,privateHeaders} from '../../../lib/frontier.js';
import {json} from '../../../lib/auth.js';
import {findInventory} from '../../../lib/station-stock.js';

export async function onRequestGet({request,env}){
  const auth=await requireMember(request,env);
  if(auth.response)return auth.response;
  const reply=(body,status=200)=>json(body,{status,headers:privateHeaders()});
  try{
    const stock=await findInventory(env.SCOUT_AUTH_DB,new URL(request.url).searchParams);
    return stock?reply({ok:true,...stock}):reply({ok:false,error:'invalid_stock_query'},400);
  }catch{return reply({ok:false,error:'stock_unavailable'},503);}
}
