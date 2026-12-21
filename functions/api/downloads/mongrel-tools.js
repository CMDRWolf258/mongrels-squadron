import {RELEASE_INDEX,resolveToolReleases} from '../../../lib/mongrel-tool-releases.js';
const HEADERS={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'};
const json=(body,status=200,headers=HEADERS)=>new Response(JSON.stringify(body),{status,headers});
async function lookup(context){
  // Share a short-lived successful metadata lookup between download clicks.
  // No tokens, new KV namespaces or per-member state are needed.
  let cache;
  const cacheKey=new Request(new URL('/api/downloads/mongrel-tools?internal-release-cache=v1',context.request.url));
  try{cache=globalThis.caches?.default;const hit=await cache?.match(cacheKey);if(hit)return await hit.json();}catch{}
  const response=await fetch(RELEASE_INDEX,{headers:{Accept:'application/vnd.github+json','User-Agent':'Mongrel-Tools-Website'},redirect:'error',signal:AbortSignal.timeout(8000)});
  if(!response.ok)throw new Error('Release index unavailable');
  const index=await response.json();
  if(!Array.isArray(index))throw new Error('Unexpected release index');
  const releases=resolveToolReleases(index);
  if(cache&&releases.scout&&releases.hud){
    const write=cache.put(cacheKey,json(releases,200,{...HEADERS,'Cache-Control':'public, max-age=300'})).catch(()=>{});
    if(context.waitUntil)context.waitUntil(write);else await write;
  }
  return releases;
}
export async function onRequestGet(context){
  const params=new URL(context.request.url).searchParams;
  const product=params.get('product');
  if(product!==null&&!['scout','hud','scout-notes','hud-notes','scout-checksum','hud-notices'].includes(product))
    return json({error:'Unknown Mongrel tool'},400);
  try{
    const releases=await lookup(context);
    if(!product)return json(releases);
    const [key,kind]=product.split('-');
    const release=releases[key];
    if(!release)return new Response('A verified release is temporarily unavailable. Return to Mongrel Tools and try again later.',{status:503,headers:{'Content-Type':'text/plain; charset=utf-8','Cache-Control':'no-store'}});
    const destination=kind==='notes'?release.release:kind?release.supporting:release.download;
    return new Response(null,{status:302,headers:{Location:destination,'Cache-Control':'no-store'}});
  }catch{
    return product?new Response('The official release index is temporarily unavailable. Return to Mongrel Tools and try again later.',{status:503,headers:{'Content-Type':'text/plain; charset=utf-8','Cache-Control':'no-store'}}):json({error:'Official release index unavailable'},503);
  }
}
