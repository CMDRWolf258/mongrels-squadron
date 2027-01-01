// Keep ordinary pages and the observation window stable for one search.
const SEARCH='https://spansh.co.uk/api/stations/search';
const PAGE_LIMIT=3;
const EXTRA_TIME_MS=4000;
const key=value=>String(value??'').trim().toLowerCase().replace(/\s+/g,' ');
const stationCount=value=>{
  if(typeof value!=='number'&&!(typeof value==='string'&&/^\d+$/.test(value.trim())))return null;
  const number=Number(value);
  return Number.isSafeInteger(number)&&number>=0?number:null;
};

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
export async function readSpanshStations(body,{fetchImpl,timeoutMs,kind,normalize,expand,limit,wanted=null,select=null,focus=null}){
  const end=Date.now()+timeoutMs;
  const selected=new Map(),seen=new Set();
  let reported=0,pages=0,firstIds=new Set(),reason='',extraEnd=end,focused=false,fullPages=true;
  let lastCount=null,countUncertain=false;
  for(let page=0;page<(expand?PAGE_LIMIT:1);page++){
    const remaining=page?extraEnd-Date.now():timeoutMs;
    if(remaining<=0){if(!page)throw new Error(kind+'_source_timeout');reason='timeout';break;}
    // For a genuinely overfilled commodity search, the final request can
    // refine a known filter across the whole radius. Keep the first two
    // distance pages and never confuse the focused count with the total.
    const refinement=focus&&page===PAGE_LIMIT-1&&fullPages&&!countUncertain&&reported>body.size*PAGE_LIMIT
      ?focus(body,[...selected.values()]):null;
    let data;
    try{data=await readPage(refinement||body,refinement?0:page,fetchImpl,remaining,kind);}
    catch(error){
      if(!page)throw error;
      reason=error?.message===kind+'_source_timeout'?'timeout':'unavailable';
      break;
    }
    pages++;
    if(refinement)focused=true;
    fullPages&&=data.results.length===body.size;
    const initial=seen.size;
    const count=refinement?null:stationCount(data.count);
    if(!refinement){
      // A missing/contradictory total is not a zero-result claim. Keep the
      // maximum valid count or checked count for compatibility, but never use an
      // uncertain total to declare this search complete.
      if(count===null||(lastCount!==null&&lastCount!==count))countUncertain=true;
      if(count!==null){reported=Math.max(reported,count);lastCount=count;}
    }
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
      }else if(!select&&selected.size>=limit){reason='limit';continue;}
      selected.set(id,station);
    }
    if(!page){
      firstIds=new Set(selected.keys());
      extraEnd=Math.min(end,Date.now()+EXTRA_TIME_MS);
    }
    if(!refinement&&count!==null&&count<Math.max(seen.size,data.results.length))countUncertain=true;
    reported=Math.max(reported,seen.size);
    if(!countUncertain&&seen.size>=reported)break;
    if(wanted?.size&&[...wanted].every(id=>selected.has(id))){reason='saved_stops';break;}
    if(seen.size===initial){
      reason=refinement?'limit':countUncertain&&!data.results.length?'unverified_count':'no_progress';
      break;
    }
    if(!select&&selected.size>=limit){reason='limit';break;}
  }
  const sampled=selected.size;
  const candidates=[...selected.values()];
  const stations=select&&sampled>limit?select(candidates,limit):candidates;
  if(!reason&&(seen.size<reported||stations.length<sampled))reason='limit';
  if(!reason&&countUncertain)reason='unverified_count';
  return {
    stations,
    coverage:{pages,reported,checked:seen.size,usable:stations.length,
      recovered:stations.filter(station=>!firstIds.has(String(station.marketId))).length,
      partial:Boolean(reason),reason,...(countUncertain?{countUncertain:true}:{}),...(sampled>stations.length?{sampled}:{}),...(focused?{focused:true}:{})},
  };
}

export function spanshCoverageNote(coverage){
  if(!coverage)return '';
  const {partial,reason,recovered,usable,reported}=coverage;
  const added=recovered?'Spansh added '+recovered+' market'+(recovered===1?'':'s')+' from later pages.':'';
  if(!partial)return added;
  const cause=reason==='timeout'?'The next page timed out.':
    reason==='unavailable'?'The next page was unavailable.':
    reason==='no_progress'?'The page had no new stations.':
    reason==='unverified_count'?'Search coverage could not be confirmed.':'Narrow the search for more complete coverage.';
  const selection=coverage.sampled?'Shortlisted '+usable+' of '+coverage.sampled+' sampled markets.':'';
  const refinement=coverage.focused?'Final lookup targeted better matches.':'';
  const countText=coverage.countUncertain
    ?'Partial Spansh results. Using '+usable+' markets from '+coverage.checked+' distinct station IDs checked; total station count is uncertain.'
    :'Partial Spansh results. Using '+usable+' markets from '+reported+' reported stations.';
  return [added,countText,selection,refinement,cause].filter(Boolean).join(' ');
}
