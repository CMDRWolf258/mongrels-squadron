import { json, readSession } from '../../../lib/auth.js';
import { sameOrigin } from '../../../lib/frontier.js';
import { MARKET_SEED_BATCH, scoutMarketStoreMode, readLegacyScoutMarkets, legacyMarketManifest,
  marketFingerprint, marketStoreCall } from '../../../lib/scout-market-storage.js';

const marker='mongrel-market-migration';
const reply=(data,status=200)=>json(data,{status,headers:{'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}});
async function authorize(request,env){
  const session=await readSession(request,env);
  if(!session)return reply({ok:false,error:'authentication_required'},401);
  if(session.access!=='site_admin')return reply({ok:false,error:'site_admin_access_required'},403);
  return null;
}
async function legacy(env){
  const rows=await readLegacyScoutMarkets(env);
  const manifest=await legacyMarketManifest(rows);
  return {rows,manifest,sha256:await marketFingerprint(manifest)};
}
export async function onRequestGet({request,env}){
  const denied=await authorize(request,env);if(denied)return denied;
  try{
    const mode=scoutMarketStoreMode(env);
    const prior=await legacy(env);
    const store=await marketStoreCall(env,'status').catch(()=>null);
    return reply({ok:true,mode,legacyCount:prior.rows.length,legacySha256:prior.sha256,store});
  }catch{return reply({ok:false,error:'market_migration_status_unavailable'},503);}
}
export async function onRequestPost({request,env}){
  const denied=await authorize(request,env);if(denied)return denied;
  if(!sameOrigin(request,marker))return reply({ok:false,error:'market_migration_not_authorized'},403);
  if(scoutMarketStoreMode(env)!=='freeze')return reply({ok:false,error:'market_migration_not_frozen'},409);
  let body;try{body=await request.json();}catch{return reply({ok:false,error:'invalid_json'},400);}
  if(!['migrate','reset-staging'].includes(body?.action)||!(/^[0-9a-f]{64}$/).test(body?.sha256||''))
    return reply({ok:false,error:'invalid_market_migration_request'},400);
  try{
    const prior=await legacy(env);
    if(prior.sha256!==body.sha256)return reply({ok:false,error:'legacy_market_changed'},409);
    if(body.action==='reset-staging'){
      const result=await marketStoreCall(env,'reset-staging');
      return reply({ok:true,count:result.count});
    }
    // Seed in bounded batches. A retry is idempotent; existing staging rows
    // must match byte-for-byte. No live record or the legacy key is deleted.
    for(let i=0;i<prior.rows.length;i+=MARKET_SEED_BATCH)
      await marketStoreCall(env,'seed',{markets:prior.rows.slice(i,i+MARKET_SEED_BATCH)});
    const after=await legacy(env);
    if(after.sha256!==prior.sha256)return reply({ok:false,error:'legacy_market_changed'},409);
    const verified=await marketStoreCall(env,'finalize',{manifest:prior.manifest});
    if(!verified.ready||verified.count!==prior.rows.length)
      return reply({ok:false,error:'market_migration_mismatch'},409);
    return reply({ok:true,ready:true,count:verified.count,sha256:prior.sha256});
  }catch(error){return reply({ok:false,error:'market_migration_failed'},503);}
}
