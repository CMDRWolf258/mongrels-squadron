// Keep page numbers, filters and the observation window stable for one search.
const SEARCH='https://spansh.co.uk/api/stations/search';
const PAGE_LIMIT=3;
const EXTRA_TIME_MS=4000;
const key=value=>String(value??'').trim().toLowerCase().replace(/\s+/g,' ');

async function readPage(body,page,fetchImpl,timeoutMs,kind){
  const controller=new AbortController();
  let timer;
  const deadline=new Promise((_,reject)=>{
    timer=setTimeout(()=>{
      reject(new Error(kind+'_source_timeout'));
      controller.abort();
    },timeoutMs);
  });
  async function request(){
    const response=await fetchImpl(SEARCH,{
      method:'POST',headers:{Accept:'application/json','Content-Type':'application/json','User-Agent':'Mongrels-Trader-Outpost/1.0'},
      body:JSON.stringify({...body,page}),signal:controller.signal,
    });
    if(!response.ok){
      controller.abort();
      throw new Error(kind+'_source_http_'+response.status);
    }
    const data=await response.json();
    if(!Array.isArray(data?.results)||data.results.length>body.size)throw new Error(kind+'_source_invalid_response');
    return data;
  }
  try{return await Promise.race([request(),deadline]);}
  catch(error){
    if(error?.name==='AbortError')throw new Error(kind+'_source_timeout');
    throw error;
  }finally{clearTimeout(timer);}
}

// Normalize one page at a time. In particular, never retain the full commodity
// lists for hundreds of stations when only one commodity was requested.
export async function readSpanshStations(body,{fetchImpl,timeoutMs,kind,normalize,expand,limit,wanted=null}){
  const end=Date.now()+timeoutMs;
  const selected=new Map(),seen=new Set();
  let reported=0,pages=0,firstSize=0,reason='',extraEnd=end;
  for(let page=0;page<(expand?PAGE_LIMIT:1);page++){
    const remaining=page?extraEnd-Date.now():timeoutMs;
    if(remaining<=0){if(!page)throw new Error(kind+'_source_timeout');reason='timeout';break;}
    let data;
    try{data=await readPage(body,page,fetchImpl,remaining,kind);}
    catch(error){
      if(!page)throw error;
      reason=error?.message===kind+'_source_timeout'?'timeout':'unavailable';
      break;
    }
    pages++;
    const initial=seen.size;
    const count=typeof data.count==='string'||typeof data.count==='number'?Number(data.count):0;
    if(Number.isSafeInteger(count)&&count>=0)reported=Math.max(reported,count);
    for(const row of data.results){
      const rawId=row?.market_id??row?.id;
      if(typeof rawId!=='string'&&!Number.isSafeInteger(rawId))continue;
      const id=String(rawId).trim();
      if(!id)continue;
      seen.add(id);
      let station;
      try{station=normalize(row);}catch{continue;}
      if(!station)continue;
      const previous=selected.get(id);
      if(previous){
        const same=key(station.systemName)===key(previous.systemName)&&key(station.stationName)===key(previous.stationName);
        if(!same&&!(station.carrier&&previous.carrier))continue;
        if(Date.parse(station.observedAt)<=Date.parse(previous.observedAt))continue;
      }else if(selected.size>=limit){reason='limit';continue;}
      selected.set(id,station);
    }
    if(!page){
      firstSize=selected.size;
      extraEnd=Math.min(end,Date.now()+EXTRA_TIME_MS);
    }
    reported=Math.max(reported,seen.size);
    if(seen.size>=reported)break;
    if(wanted?.size&&[...wanted].every(id=>selected.has(id))){reason='saved_stops';break;}
    if(seen.size===initial){reason='no_progress';break;}
    if(selected.size>=limit){reason='limit';break;}
  }
  if(!reason&&seen.size<reported)reason='limit';
  return {
    stations:[...selected.values()],
    coverage:{pages,reported,checked:seen.size,usable:selected.size,recovered:selected.size-firstSize,
      partial:Boolean(reason),reason},
  };
}

export function spanshCoverageNote(coverage){
  if(!coverage)return '';
  const {partial,reason,recovered,usable,reported}=coverage;
  const added=recovered?'Spansh added '+recovered+' market'+(recovered===1?'':'s')+' from later pages.':'';
  if(!partial)return added;
  const cause=reason==='timeout'?'The next page timed out.':
    reason==='unavailable'?'The next page was unavailable.':
    reason==='no_progress'?'The next page had no new stations.':'Narrow the search for more complete coverage.';
  return [added,'Partial Spansh results. Using '+usable+' markets from '+reported+' reported stations.',cause].filter(Boolean).join(' ');
}
