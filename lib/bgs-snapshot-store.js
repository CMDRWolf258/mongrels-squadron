// BGS data is one coherent KV value, separate from the protected code branch.
// The existing static assets are a read-only fallback during migration.
import { json } from './auth.js';
export const SNAPSHOT_KEY='public-bgs-snapshot-pair-v1';
export const MAX_BYTES=4*1024*1024;
export const PRESENCE_PATH='/data/live-bgs.json';
export const BOARDS_PATH='/data/live-bgs-boards.json';
const FACTION='Regiment of Imperial Mongrels';
const DOMAIN='mongrel-bgs-publish-v1\n';
const headers=source=>({'Cache-Control':'no-store','X-BGS-Snapshot-Source':source,'X-Content-Type-Options':'nosniff'});
function stamp(value){
  if(typeof value!=='string'||!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/.test(value))throw Error('invalid_timestamp');
  const n=Date.parse(value);if(!Number.isFinite(n))throw Error('invalid_timestamp');return n;
}
export function validatePair(pair){
  const p=pair?.presence,b=pair?.boards;
  for(const d of [p,b]){
    if(!d||d.faction!==FACTION||d.syncOk!==true||!Number.isSafeInteger(d.requestedSystems)||d.requestedSystems<=0||d.successfulSystems!==d.requestedSystems)throw Error('incomplete_snapshot');
    stamp(d.generatedAt);
  }
  if(p.requestedSystems!==b.requestedSystems||stamp(b.sourcePresenceGeneratedAt)!==stamp(p.generatedAt)||stamp(b.generatedAt)<stamp(p.generatedAt))throw Error('incoherent_pair');
  if(!Array.isArray(p.systems)||!b.systems||typeof b.systems!=='object'||Array.isArray(b.systems))throw Error('invalid_systems');
  const names=p.systems.filter(r=>r?.present!==false&&r?.formerPresence!==true).map(r=>String(r?.name||'').trim().toLowerCase());
  const boardNames=Object.entries(b.systems).filter(([k,v])=>v&&Array.isArray(v.factions)&&v.factions.length>0).map(([k])=>k.trim().toLowerCase());
  const active=new Set(names),boards=new Set(boardNames);
  if(active.has('')||active.size!==names.length||active.size!==p.requestedSystems||boards.size!==active.size||names.some(n=>!boards.has(n)))throw Error('incomplete_system_boards');
  return pair;
}
async function staticPair(env,request){
  const get=async path=>{
    const r=await env.ASSETS.fetch(new URL(path,request.url).toString());
    if(!r.ok)throw Error('fallback_unavailable');return r.json();
  };
  const [presence,boards]=await Promise.all([get(PRESENCE_PATH),get(BOARDS_PATH)]);
  return {presence,boards};
}
export async function readPair(env,request){
  // On storage errors fail closed, not silently return older data. Missing
  // binding/key is allowed for the initial read-only migration fallback.
  const raw=env?.DAILY_ORDERS?.get?await env.DAILY_ORDERS.get(SNAPSHOT_KEY):null;
  if(raw!==null&&raw!==undefined){
    return {pair:validatePair(JSON.parse(raw)),source:'cloudflare-kv'};
  }
  return {pair:validatePair(await staticPair(env,request)),source:'bundled-fallback'};
}
export async function serveSnapshot({request,env},which){
  try{
    const {pair,source}=await readPair(env,request);
    return json(which?pair[which]:pair,{headers:headers(source)});
  }catch{
    return json({ok:false,error:'bgs_snapshot_unavailable'},{status:503,headers:headers('unavailable')});
  }
}
async function authenticated(request,env,body){
  // Domain-separated HMAC: existing scheduler secret stays private and is
  // never sent as a bearer credential to this new data-only endpoint.
  const secret=String(env?.BGS_PUBLISH_TOKEN||env?.SCOUT_DISCORD_CRON_TOKEN||'').trim();
  const sig=request.headers.get('X-BGS-Signature')||'';
  if(secret.length<24||!/^v1=[0-9a-f]{64}$/.test(sig))return false;
  const key=await crypto.subtle.importKey('raw',new TextEncoder().encode(secret),{name:'HMAC',hash:'SHA-256'},false,['verify']);
  const prefix=new TextEncoder().encode(DOMAIN),message=new Uint8Array(prefix.length+body.length);
  message.set(prefix);message.set(body,prefix.length);
  const signature=Uint8Array.from(sig.slice(3).match(/../g),h=>parseInt(h,16));
  return crypto.subtle.verify('HMAC',key,signature,message);
}
export async function publishSnapshot({request,env}){
  const reply=(body,status=200)=>json(body,{status,headers:headers('cloudflare-kv')});
  if(!env?.DAILY_ORDERS?.get||!env?.DAILY_ORDERS?.put)return reply({ok:false,error:'bgs_storage_not_configured'},503);
  if(!/^v1=[0-9a-f]{64}$/.test(request.headers.get('X-BGS-Signature')||''))return reply({ok:false,error:'invalid_signature'},401);
  if(Number(request.headers.get('Content-Length'))>MAX_BYTES)return reply({ok:false,error:'snapshot_too_large'},413);
  let body;
  try{
    const reader=request.body?.getReader();if(!reader)return reply({ok:false,error:'empty_snapshot'},400);
    let total=0;const chunks=[];
    for(;;){const {done,value}=await reader.read();if(done)break;total+=value.byteLength;if(total>MAX_BYTES){await reader.cancel();return reply({ok:false,error:'snapshot_too_large'},413)}chunks.push(value)}
    body=new Uint8Array(total);let offset=0;for(const chunk of chunks){body.set(chunk,offset);offset+=chunk.length}
    if(!await authenticated(request,env,body))return reply({ok:false,error:'invalid_signature'},401);
  }catch{return reply({ok:false,error:'invalid_request'},400)}
  let incoming;
  try{
    incoming=validatePair(JSON.parse(new TextDecoder().decode(body)));
    const now=Date.now(),p=stamp(incoming.presence.generatedAt),b=stamp(incoming.boards.generatedAt);
    if(p<now-6*3600000||b>now+300000)throw Error('snapshot_outside_publish_window');
  }catch(error){return reply({ok:false,error:String(error.message||'invalid_snapshot')},422)}
  try{
    const {pair:current,source}=await readPair(env,request);
    const p=stamp(incoming.presence.generatedAt),b=stamp(incoming.boards.generatedAt);
    const oldP=stamp(current.presence.generatedAt),oldB=stamp(current.boards.generatedAt);
    if(p===oldP&&b===oldB&&source==='cloudflare-kv'&&JSON.stringify(incoming)===JSON.stringify(current)){
      return reply({ok:true,unchanged:true,presenceGeneratedAt:incoming.presence.generatedAt,boardsGeneratedAt:incoming.boards.generatedAt});
    }
    if(p<=oldP||b<=oldB)return reply({ok:false,error:'snapshot_not_newer'},409);
    // Only the serialized GitHub refresh workflow writes this key; one put
    // switches both datasets together. KV propagation remains eventual.
    await env.DAILY_ORDERS.put(SNAPSHOT_KEY,JSON.stringify(incoming));
    return reply({ok:true,presenceGeneratedAt:incoming.presence.generatedAt,boardsGeneratedAt:incoming.boards.generatedAt});
  }catch{return reply({ok:false,error:'bgs_snapshot_storage_failed'},503)}
}
