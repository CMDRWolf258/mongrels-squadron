import {RELEASE_INDEX,resolveToolReleases} from '../../../lib/mongrel-tool-releases.js';
import {LAST_VERIFIED_RELEASES} from '../../../lib/mongrel-tool-known-releases.js';
const HEADERS={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'};
const json=(body,status=200,headers=HEADERS)=>new Response(JSON.stringify(body),{status,headers});
// The selector permanently rejects held Build 330 and any older Advanced HUD.
// Keep the server redirect and browser fallback constrained to the same selector.
async function lookup(context){
  let cache,cacheKey;
  try{cacheKey=new Request(new URL('/api/downloads/mongrel-tools?internal-release-cache=v4',context.request.url));cache=globalThis.caches?.default;const hit=await cache?.match(cacheKey);if(hit)return await hit.json();}catch{}
  let releases;
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),3000);
  try{
    const response=await fetch(RELEASE_INDEX,{headers:{Accept:'application/vnd.github+json','User-Agent':'Mongrel-Tools-Website'},redirect:'error',signal:controller.signal});
    if(!response.ok)throw new Error('Release index unavailable: '+response.status);
    const index=await response.json();
    if(!Array.isArray(index))throw new Error('Unexpected release index');
    // A reachable index with invalid/ambiguous channel metadata does NOT
    // silently fall back. Only an actual index/network failure uses the
    // previously verified published release.
    releases={...resolveToolReleases(index),source:'live'};
  }catch{
    releases={...LAST_VERIFIED_RELEASES,source:'last-verified'};
  }finally{clearTimeout(timeout);}
  try{if(cache&&cacheKey&&releases.scout){
    const ttl=releases.source==='live'?300:30;
    const write=cache.put(cacheKey,json(releases,200,{...HEADERS,'Cache-Control':'public, max-age='+ttl})).catch(()=>{});
    if(context.waitUntil)context.waitUntil(write);else await write;
  }}catch{}
  return releases;
}
export async function onRequestGet(context){
  const params=new URL(context.request.url).searchParams;
  const product=params.get('product');
  if(product!==null&&!['scout','hud','scout-notes','hud-notes','scout-checksum','hud-notices'].includes(product))
    return json({error:'Unknown Mongrel tool'},400);
  let releases;
  try{releases=await lookup(context);}
  catch{releases={...LAST_VERIFIED_RELEASES,source:'last-verified'};}
  if(!product)return json(releases);
  const [key,kind]=product.split('-');
  const release=releases[key];
  if(!release)return new Response('A verified release is temporarily unavailable. Return to Mongrel Tools and try again later.',{status:503,headers:{'Content-Type':'text/plain; charset=utf-8','Cache-Control':'no-store'}});
  const destination=kind==='notes'?release.release:kind?release.supporting:release.download;
  return new Response(null,{status:302,headers:{Location:destination,'Cache-Control':'no-store'}});
}
