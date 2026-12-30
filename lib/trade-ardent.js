// Ardent Insight v2, an independent EDDN-derived market source.
// Contract: https://github.com/iaincollins/ardent-api/blob/main/README.md
// Source controller returns flat, individually timestamped commodity rows.
const BASE='https://api.ardent-insight.com/v2';
export const ARDENT_SOURCE='Ardent Insight';
const MAX_ROWS=12000;
const MAX_RESPONSE_BYTES=6*1024*1024;
export const marketSymbol=value=>String(value??'').trim().replace(/^\$(.+)_name;$/i,'$1').toLowerCase().replace(/[^a-z0-9]/g,'');
const nonempty=value=>typeof value==='string'&&value.trim().length>0;
const qty=value=>Number.isSafeInteger(value)&&value>=0;
const finite=value=>typeof value==='number'&&Number.isFinite(value);
const same=(a,b)=>String(a??'').trim().toLowerCase()===String(b??'').trim().toLowerCase();

export function validArdentRow(row,now=Date.now()){
  return Boolean(row&&typeof row==='object'&&(typeof row.marketId==='string'&&/^\d+$/.test(row.marketId)||Number.isSafeInteger(row.marketId)&&row.marketId>0)
    &&nonempty(row.stationName)&&nonempty(row.systemName)&&nonempty(row.stationType)&&marketSymbol(row.commodityName)
    &&['buyPrice','sellPrice','stock','demand'].every(k=>qty(row[k]))
    &&Number.isFinite(Date.parse(row.updatedAt))&&Date.parse(row.updatedAt)<=now);
}
async function getRows(url,{fetchImpl=fetch,timeoutMs=6000}={}){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),Math.max(1,Math.min(timeoutMs,6500)));
  try{
    const response=await fetchImpl(url,{headers:{Accept:'application/json','User-Agent':'Mongrels-Trader-Outpost/1.0'},signal:controller.signal});
    if(!response.ok)throw new Error('ardent_http_'+response.status);
    if(Number(response.headers?.get('content-length'))>MAX_RESPONSE_BYTES)throw new Error('ardent_response_too_large');
    // Stream cap also covers chunked and compressed responses.
    let raw;
    if(response.body?.getReader){
      const reader=response.body.getReader();const decoder=new TextDecoder();let bytes=0;const chunks=[];
      try{
        while(true){const {done,value}=await reader.read();if(done)break;
          bytes+=value.byteLength;if(bytes>MAX_RESPONSE_BYTES){await reader.cancel();throw new Error('ardent_response_too_large');}
          chunks.push(decoder.decode(value,{stream:true}));
        }
        chunks.push(decoder.decode());raw=JSON.parse(chunks.join(''));
      }finally{reader.releaseLock();}
    }else raw=await response.json();
    if(!Array.isArray(raw)||raw.length>MAX_ROWS)throw new Error('ardent_invalid_response');
    // Null left-join records (known locations without market data) are not orders.
    const rows=raw.filter(valid=>validArdentRow(valid));
    if(raw.length&&!rows.length&&raw.some(r=>r?.commodityName!=null))throw new Error('ardent_invalid_rows');
    return rows;
  }finally{clearTimeout(timer);}
}

export async function fetchArdentSystemRows(system,options){
  const rows=await getRows(BASE+'/system/name/'+encodeURIComponent(system)+'/commodities',options);
  return rows.filter(row=>same(row.systemName,system));
}

export async function fetchArdentCommodityRows(query,options){
  // Own system endpoint includes explicit zeros; nearby endpoint excludes own
  // system. For global price searches use reference+distance on price endpoint.
  const commodity=encodeURIComponent(query.commodityKey);
  const action=query.direction==='buy'?'exports':'imports';
  const params=new URLSearchParams({maxDaysAgo:String(Math.max(1,Math.ceil(query.maxAgeMinutes/1440)+1)),minVolume:'1'});
  if(query.carrierMode==='exclude')params.set('fleetCarriers','false');
  if(query.carrierMode==='only')params.set('fleetCarriers','true');
  const local=fetchArdentSystemRows(query.referenceSystem,options).then(rows=>rows
    .filter(row=>marketSymbol(row.commodityName)===query.commodityKey).map(row=>({...row,distance:0})));
  params.set('maxDistance',String(query.radiusLy));
  let path;
  if(query.sort==='price'){
    params.set('systemName',query.referenceSystem);
    path='/commodity/name/'+commodity+'/'+action;
  }else{
    params.set('sort',query.sort==='distance'?'distance':'price');
    path='/system/name/'+encodeURIComponent(query.referenceSystem)+'/commodity/name/'+commodity+'/nearby/'+action;
  }
  const nearby=getRows(BASE+path+'?'+params,options).then(rows=>rows.filter(row=>marketSymbol(row.commodityName)===query.commodityKey
    &&finite(row.distance)&&row.distance>=0&&row.distance<=query.radiusLy));
  const results=await Promise.allSettled([nearby,local]);
  return {rows:results.flatMap(r=>r.status==='fulfilled'?r.value:[]),available:results.some(r=>r.status==='fulfilled'),partial:results.some(r=>r.status==='rejected')};
}

// Ardent station metadata is not a BGS snapshot. Metadata from Spansh will be
// retained only for the same location, never attached to a moved carrier.
export function ardentStationMetadata(row){
  return {marketId:String(row.marketId),stationName:row.stationName,systemName:row.systemName,
    stationType:row.stationType,carrier:/carrier/i.test(row.stationType),
    maxLandingPadSize:({L:3,M:2,S:1,LARGE:3,MEDIUM:2,SMALL:1})[String(row.maxLandingPadSize).toUpperCase()]||([1,2,3].includes(Number(row.maxLandingPadSize))?Number(row.maxLandingPadSize):0),
    systemX:finite(row.systemX)?row.systemX:null,systemY:finite(row.systemY)?row.systemY:null,systemZ:finite(row.systemZ)?row.systemZ:null,
    distanceToArrivalLs:finite(row.distanceToArrival)?row.distanceToArrival:null};
}
