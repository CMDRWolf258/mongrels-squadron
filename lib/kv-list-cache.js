const CACHE_VERSION=1;

export async function listKeysCached(env,{
  prefix,
  cacheKey,
  maxAgeSeconds=3600,
  maxKeys=5000,
  pageLimit=1000,
  withCoverage=false,
}={}) {
  const kv=env?.DAILY_ORDERS;
  if(!kv||typeof kv.list!=='function'||typeof kv.get!=='function')return withCoverage?{keys:[],complete:false}:[];
  const cleanPrefix=String(prefix||'');
  const cleanCacheKey=String(cacheKey||'');
  const cap=Math.max(1,Math.min(10000,Math.floor(Number(maxKeys)||5000)));
  const maxAgeMs=Math.max(60,Math.floor(Number(maxAgeSeconds)||3600))*1000;

  if(cleanCacheKey){
    try{
      const cached=await kv.get(cleanCacheKey,{type:'json'});
      const cachedAt=Date.parse(cached?.cachedAt||'');
      if(
        cached?.version===CACHE_VERSION
        && cached?.prefix===cleanPrefix
        && Array.isArray(cached?.keys)
        && (!withCoverage||typeof cached.complete==='boolean')
        && Number.isFinite(cachedAt)
        && Date.now()-cachedAt<=maxAgeMs
      ){
        const keys=cached.keys
          .map(value=>String(value||''))
          .filter(key=>key.startsWith(cleanPrefix))
          .slice(0,cap);
        return withCoverage?{keys,complete:cached.complete===true&&cached.keys.length<=cap&&keys.length===cached.keys.length}:keys;
      }
    }catch(error){
      console.error('Could not read KV list cache',cleanCacheKey,error);
    }
  }

  const keys=[];
  let cursor,complete=false;
  do{
    const page=await kv.list({
      prefix:cleanPrefix,
      cursor,
      limit:Math.max(1,Math.min(1000,Math.floor(Number(pageLimit)||1000))),
    });
    keys.push(...(page?.keys||[]).map(item=>String(item?.name||'')).filter(Boolean));
    complete=page?.list_complete===true&&Array.isArray(page?.keys)&&keys.length<=cap;
    const next=page?.list_complete?undefined:page?.cursor;
    if(next===cursor){cursor=undefined;break;}
    cursor=next;
  }while(cursor&&keys.length<cap);

  const normalized=[...new Set(keys)].filter(key=>key.startsWith(cleanPrefix)).slice(0,cap);
  if(cleanCacheKey&&typeof kv.put==='function'){
    try{
      await kv.put(cleanCacheKey,JSON.stringify({
        version:CACHE_VERSION,
        prefix:cleanPrefix,
        cachedAt:new Date().toISOString(),
        keys:normalized,
        complete:complete&&normalized.length===keys.length,
      }));
    }catch(error){
      console.error('Could not write KV list cache',cleanCacheKey,error);
    }
  }
  return withCoverage?{keys:normalized,complete:complete&&normalized.length===keys.length}:normalized;
}

export async function invalidateKeyListCache(env,cacheKey){
  const kv=env?.DAILY_ORDERS;
  const key=String(cacheKey||'');
  if(!key||!kv||typeof kv.delete!=='function')return false;
  try{
    await kv.delete(key);
    return true;
  }catch(error){
    console.error('Could not invalidate KV list cache',key,error);
    return false;
  }
}

export async function rememberKeyInListCache(env,{
  cacheKey,
  prefix,
  key,
  maxAgeSeconds=3600,
  maxKeys=5000,
}={}){
  const kv=env?.DAILY_ORDERS;
  const cleanCacheKey=String(cacheKey||'');
  const cleanPrefix=String(prefix||'');
  const cleanKey=String(key||'');
  if(!kv||typeof kv.get!=='function'||typeof kv.put!=='function'||!cleanCacheKey||!cleanKey||!cleanKey.startsWith(cleanPrefix))return false;
  try{
    const cached=await kv.get(cleanCacheKey,{type:'json'});
    const cachedAt=Date.parse(cached?.cachedAt||'');
    const maxAgeMs=Math.max(60,Math.floor(Number(maxAgeSeconds)||3600))*1000;
    if(
      cached?.version!==CACHE_VERSION
      || cached?.prefix!==cleanPrefix
      || !Array.isArray(cached?.keys)
      || !Number.isFinite(cachedAt)
      || Date.now()-cachedAt>maxAgeMs
    )return false;
    const cap=Math.max(1,Math.min(10000,Math.floor(Number(maxKeys)||5000)));
    const keys=[
      cleanKey,
      ...cached.keys.map(value=>String(value||'')).filter(value=>value.startsWith(cleanPrefix)&&value!==cleanKey),
    ].slice(0,cap);
    await kv.put(cleanCacheKey,JSON.stringify({
      ...cached,
      version:CACHE_VERSION,
      prefix:cleanPrefix,
      cachedAt:new Date().toISOString(),
      keys,
    }));
    return true;
  }catch(error){
    console.error('Could not update KV list cache',cleanCacheKey,error);
    return false;
  }
}
