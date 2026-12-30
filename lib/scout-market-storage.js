// The old KV snapshot remains untouched by the new store. Cutover is explicit;
// never silently fall back to the non-transactional writer after activation.
export const LEGACY_SCOUT_MARKETS_KEY='trade-market-scout-snapshots-v1';
export const MARKET_OBJECT_NAME='__mongrel_global_scout_markets_v2__';
export const MARKET_QUERY_LIMIT=300;
export const MARKET_CAPACITY=3000;
export const MARKET_READ_LIMIT_BYTES=8*1024*1024;
export const MARKET_SEED_BATCH=20;
export const MARKET_ROW_LIMIT_BYTES=256*1024;

export function scoutMarketStoreMode(env){
  const mode=env?.SCOUT_MARKET_STORE_MODE??'legacy';
  if(!['legacy','freeze','durable-readonly','durable'].includes(mode))throw Error('invalid_scout_market_store_mode');
  return mode;
}
export const marketSystemKey=value=>typeof value==='string'?value.trim().replace(/\s+/g,' ').toLowerCase():'';
export const validMarketId=value=>typeof value==='string'&&/^\d{1,20}$/.test(value);
export const marketCoord=value=>typeof value==='number'&&Number.isFinite(value)?value:null;
export function validStoredMarket(row){
  return row&&typeof row==='object'&&validMarketId(row.marketId)&&marketSystemKey(row.systemName)
    &&typeof row.stationName==='string'&&row.stationName.trim()&&Number.isFinite(Date.parse(row.observedAt))
    &&Array.isArray(row.commodities)&&row.commodities.length>0&&row.commodities.length<=250
    &&row.commodities.every(x=>x&&typeof x==='object'&&typeof x.name==='string')
    &&new TextEncoder().encode(JSON.stringify(row)).length<=MARKET_ROW_LIMIT_BYTES;
}
export async function marketFingerprint(value){
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(value))))]
    .map(x=>x.toString(16).padStart(2,'0')).join('');
}
export async function readLegacyScoutMarkets(env){
  if(typeof env?.TRADES?.get!=='function')throw Error('trade_storage_not_configured');
  const state=await env.TRADES.get(LEGACY_SCOUT_MARKETS_KEY,{type:'json'});
  if(state===null||state===undefined)return [];
  if(state.version!==1||!state.markets||typeof state.markets!=='object'||Array.isArray(state.markets))
    throw Error('scout_market_legacy_invalid');
  const entries=Object.entries(state.markets);
  if(entries.length>300||entries.some(([id,row])=>id!==row?.marketId||!validStoredMarket(row)))
    throw Error('scout_market_legacy_invalid');
  return entries.map(([,row])=>row);
}
export async function legacyMarketManifest(rows){
  return Promise.all([...rows].sort((a,b)=>a.marketId<b.marketId?-1:a.marketId>b.marketId?1:0).map(async row=>({
    marketId:row.marketId,sha256:await marketFingerprint(row),
  })));
}
export async function marketStoreCall(env,action,body={}){
  const namespace=env?.ACTIVITY_STORE;
  if(typeof namespace?.idFromName!=='function'||typeof namespace?.get!=='function')throw Error('scout_market_binding_missing');
  const response=await namespace.get(namespace.idFromName(MARKET_OBJECT_NAME)).fetch('https://activity.internal/market/v2/'+action,{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),
  });
  if(!response.ok){
    const error=await response.json().catch(()=>({}));
    throw Error(error.error==='market_capacity_reached'?'scout_market_capacity_reached':'scout_market_store_'+response.status);
  }
  return response.json();
}

// Keep all stations returned by an external provider eligible for an exact-ID
// refresh, including records without coordinates. Nearby/direct-only records
// are selected from the same system or a verified reference position.
export function marketReadSelection({referenceSystem='',rareSystem='',radiusLy=0,referenceCoords=null,candidates=[]}={}){
  const ref=marketSystemKey(referenceSystem);
  const coords=Array.isArray(referenceCoords)?referenceCoords:
    candidates.filter(row=>marketSystemKey(row.systemName)===ref)
      .map(row=>[row.systemX,row.systemY,row.systemZ]).find(p=>p.every(x=>marketCoord(x)!==null));
  const ids=[...new Set(candidates.map(x=>String(x.marketId||'')).filter(validMarketId))];
  return {
    systems:[...new Set([ref,marketSystemKey(rareSystem)].filter(Boolean))],
    marketIds:ids.slice(0,MARKET_QUERY_LIMIT),
    candidateLimit:ids.length>MARKET_QUERY_LIMIT,
    referenceSystem:ref,
    referenceCoords:coords?.length===3&&coords.every(x=>marketCoord(x)!==null)?coords:null,
    radiusLy:Math.min(500,Math.max(0,Number(radiusLy)||0)),
  };
}
export async function readScoutMarketRecords(env,selection=null){
  if(['legacy','freeze'].includes(scoutMarketStoreMode(env)))return{markets:await readLegacyScoutMarkets(env),partial:false};
  const data=await marketStoreCall(env,'read',{selection});
  if(!Array.isArray(data.markets)||data.markets.length>MARKET_QUERY_LIMIT||typeof data.partial!=='boolean')
    throw Error('scout_market_store_invalid_response');
  return data;
}
