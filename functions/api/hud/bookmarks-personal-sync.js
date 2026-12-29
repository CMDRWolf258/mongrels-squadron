// Owner- and commander-scoped mutable personal bookmarks. No squad/telemetry writes.
// A bounded current-state table retains tombstones; compare-and-set never uses clocks.
import { json } from '../../../lib/auth.js';
import { bookmarkCasefold } from '../../../lib/bookmark-casefold.js';

const TOKEN_KEY='wolf-bgs-scout-tokens-v1';
const PAGE=8, MAX_REQUEST=128*1024, ACTIVE_CAP=2000, KEY_CAP=10000;
const initializations=new WeakMap(), encoder=new TextEncoder();
const exact=(o,keys)=>o!==null&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k));
const keyOK=k=>typeof k==='string'&&/^[a-f0-9]{64}$/.test(k);
const revisionOK=n=>Number.isSafeInteger(n)&&n>=0;
const categories=['General','Mining','Exploration','Exobiology','Colonization','Scenic','Canyon','Racing','Engineering','Other'];
export const textOK=(s,max,required=false,multiline=false)=>typeof s==='string'&&(!required||s.length>0)&&
  [...s].length<=max&&s.trim()===s&&![...s].some(c=>c!==' '&&!(multiline&&c==='\n')&&/[\p{C}\p{Z}]/u.test(c))&&
  !/mscout_[A-Za-z0-9_-]{43}/.test(s);
const reply=(data,status=200)=>json(data,{status,headers:{'X-Content-Type-Options':'nosniff'}});
const fail=(error,status=400)=>reply({ok:false,error},status);
function equal(a,b){if(a.length!==b.length)return false;let d=0;for(let i=0;i<a.length;i++)d|=a.charCodeAt(i)^b.charCodeAt(i);return d===0;}
async function digest(s){return [...new Uint8Array(await crypto.subtle.digest('SHA-256',encoder.encode(s)))].map(n=>n.toString(16).padStart(2,'0')).join('');}
export async function authenticate(request,env){
  const token=(request.headers.get('Authorization')||'').match(/^Bearer (mscout_[A-Za-z0-9_-]{43})$/);
  if(!token)return null;
  const hash=await digest(token[1]), state=await env.DAILY_ORDERS.get(TOKEN_KEY,{type:'json'});
  const matches=Object.values(state?.tokens||{}).filter(r=>typeof r?.hash==='string'&&equal(r.hash,hash));
  if(matches.length!==1)return null;
  const row=matches[0];
  return textOK(row.ownerId,128,true)&&textOK(row.ownerCommander,160,true)?{ownerId:row.ownerId,commander:row.ownerCommander}:null;
}
export async function boundedJson(request,limit=MAX_REQUEST){
  if(request.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase()!=='application/json'||!request.body)throw Error('body');
  const length=request.headers.get('Content-Length');
  if(length!==null&&(!/^\d+$/.test(length)||Number(length)>limit))throw Error('size');
  const reader=request.body.getReader();
  let size=0;const chunks=[];
  try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>limit){await reader.cancel();throw Error('size')}chunks.push(value)}}
  finally{reader.releaseLock()}
  const raw=new Uint8Array(size);let at=0;for(const chunk of chunks){raw.set(chunk,at);at+=chunk.byteLength}
  return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));
}
const addressOK=s=>typeof s==='string'&&/^[1-9][0-9]{0,19}$/.test(s)&&BigInt(s)<2n**64n;
const bodyIdOK=s=>typeof s==='string'&&/^(0|[1-9][0-9]{0,9})$/.test(s)&&Number(s)<2**31;
export function rowOK(r){
  if(!exact(r,['system','body','name','category','notes','favorite','address','bodyId','coordinates']))return false;
  if(!textOK(r.system,160,true)||!textOK(r.body,160)||!textOK(r.name,160,true)||!textOK(r.category,40,true)||
    !textOK(r.notes,1000,false,true)||typeof r.favorite!=='boolean'||bookmarkCasefold(r.category)==='all categories')return false;
  const category=categories.find(c=>bookmarkCasefold(c)===bookmarkCasefold(r.category));
  if(category&&category!==r.category)return false;
  if(r.address!==null&&!addressOK(r.address))return false;
  if(r.bodyId!==null&&(!bodyIdOK(r.bodyId)||r.address===null||!r.body))return false;
  if(r.coordinates!==null&&(r.address===null||!Array.isArray(r.coordinates)||r.coordinates.length!==3||
    !r.coordinates.every(n=>typeof n==='number'&&Number.isFinite(n)&&Math.abs(n)<=1e6)))return false;
  return true;
}
export async function bookmarkWireKey(system,body){return digest(JSON.stringify([bookmarkCasefold(system),bookmarkCasefold(body)]));}
const payload=r=>r===null?null:JSON.stringify(r,Object.keys(r).sort());
async function mutationOK(m){
  return exact(m,['key','baseRevision','row'])&&keyOK(m.key)&&revisionOK(m.baseRevision)&&
    (m.row===null?m.baseRevision>0:rowOK(m.row)&&m.key===await bookmarkWireKey(m.row.system,m.row.body));
}
async function database(db){
  let pending=initializations.get(db);
  if(!pending){
    pending=db.batch([
      db.prepare('CREATE TABLE IF NOT EXISTS personal_bookmark_clock_v1 (owner_id TEXT NOT NULL, commander TEXT NOT NULL, revision INTEGER NOT NULL, PRIMARY KEY(owner_id,commander)) WITHOUT ROWID'),
      db.prepare('CREATE TABLE IF NOT EXISTS personal_bookmarks_v1 (owner_id TEXT NOT NULL, commander TEXT NOT NULL, record_key TEXT NOT NULL, revision INTEGER NOT NULL, payload TEXT, PRIMARY KEY(owner_id,commander,record_key)) WITHOUT ROWID'),
      db.prepare('CREATE INDEX IF NOT EXISTS personal_bookmarks_revision_v1 ON personal_bookmarks_v1(owner_id,commander,revision)'),
      db.prepare('CREATE INDEX IF NOT EXISTS personal_bookmarks_active_v1 ON personal_bookmarks_v1(owner_id,commander) WHERE payload IS NOT NULL')
    ]).catch(e=>{initializations.delete(db);throw e});
    initializations.set(db,pending);
  }
  await pending;
  return db;
}
const project=r=>({key:r.record_key,revision:r.revision,row:r.payload===null?null:JSON.parse(r.payload)});

export async function onRequestPost({request,env}){
  if(!env?.DAILY_ORDERS?.get||!env?.SCOUT_AUTH_DB?.prepare||!env.SCOUT_AUTH_DB.batch)return fail('bookmark_storage_unavailable',503);
  let auth;
  try{auth=await authenticate(request,env)}catch{return fail('bookmark_storage_unavailable',503)}
  if(!auth)return fail('bookmark_identity_required',401);
  let body;
  try{body=await boundedJson(request)}catch{return fail('bookmark_invalid_request')}
  if(!body||typeof body.expectedCommander!=='string'||bookmarkCasefold(body.expectedCommander)!==bookmarkCasefold(auth.commander))
    return fail('bookmark_identity_mismatch',403);
  const owner=auth.ownerId, commander=bookmarkCasefold(auth.commander);
  if(body.action==='identity'){
    if(!exact(body,['action','expectedCommander']))return fail('bookmark_invalid_request');
    return reply({ok:true,ownerId:owner,commander:auth.commander,protocol:1});
  }
  if(body.action!=='exchange'||body.expectedOwnerId!==owner)return fail('bookmark_identity_mismatch',403);
  if(!exact(body,['action','expectedCommander','expectedOwnerId','cursor','mutations'])||
    !revisionOK(body.cursor)||!Array.isArray(body.mutations)||body.mutations.length>PAGE)
    return fail('bookmark_invalid_request');
  try{
    if(!(await Promise.all(body.mutations.map(mutationOK))).every(Boolean)||
      new Set(body.mutations.map(m=>m.key)).size!==body.mutations.length)return fail('bookmark_invalid_request');
    const db=await database(env.SCOUT_AUTH_DB);
    // Use a read-only scope check for impossible/reset cursors before writing. A
    // concurrent increase is harmless; clocks never decrease and are never reset.
    const clockQuery=()=>db.prepare('SELECT revision FROM personal_bookmark_clock_v1 WHERE owner_id=? AND commander=?').bind(owner,commander);
    const currentClock=(await db.batch([clockQuery()]))[0].results[0]?.revision??0;
    if(!revisionOK(currentClock)||body.cursor>currentClock||currentClock>Number.MAX_SAFE_INTEGER-PAGE)
      return fail('bookmark_cursor_invalid',409);
    const stmts=[];
    for(const m of body.mutations){
      const desired=payload(m.row);
      // Bump the scope revision inside the same transaction as the conditional
      // write. Gaps (rejected/no-op attempts) are harmless; no history is kept.
      stmts.push(db.prepare('INSERT INTO personal_bookmark_clock_v1(owner_id,commander,revision) VALUES(?,?,1) ON CONFLICT(owner_id,commander) DO UPDATE SET revision=revision+1').bind(owner,commander));
      if(m.baseRevision===0){
        stmts.push(db.prepare(
          'INSERT INTO personal_bookmarks_v1(owner_id,commander,record_key,revision,payload) SELECT ?,?,?,revision,? FROM personal_bookmark_clock_v1 WHERE owner_id=? AND commander=? AND (SELECT count(*) FROM personal_bookmarks_v1 WHERE owner_id=? AND commander=?)<? AND (SELECT count(*) FROM personal_bookmarks_v1 WHERE owner_id=? AND commander=? AND payload IS NOT NULL)<? ON CONFLICT(owner_id,commander,record_key) DO NOTHING'
        ).bind(owner,commander,m.key,desired,owner,commander,owner,commander,KEY_CAP,owner,commander,ACTIVE_CAP));
      }else{
        stmts.push(db.prepare(
          'UPDATE personal_bookmarks_v1 SET revision=(SELECT revision FROM personal_bookmark_clock_v1 WHERE owner_id=? AND commander=?),payload=? WHERE owner_id=? AND commander=? AND record_key=? AND revision=? AND payload IS NOT ? AND (payload IS NOT NULL OR ? IS NULL OR (SELECT count(*) FROM personal_bookmarks_v1 WHERE owner_id=? AND commander=? AND payload IS NOT NULL)<?)'
        ).bind(owner,commander,desired,owner,commander,m.key,m.baseRevision,desired,desired,owner,commander,ACTIVE_CAP));
      }
      stmts.push(db.prepare('SELECT record_key,revision,payload FROM personal_bookmarks_v1 WHERE owner_id=? AND commander=? AND record_key=?').bind(owner,commander,m.key));
    }
    stmts.push(db.prepare('SELECT record_key,revision,payload FROM personal_bookmarks_v1 WHERE owner_id=? AND commander=? AND revision>? ORDER BY revision LIMIT ?').bind(owner,commander,body.cursor,PAGE+1));
    const results=await db.batch(stmts);
    const outcomes=body.mutations.map((m,i)=>{
      const r=results[i*3+2].results[0];
      // Exact desired state is an idempotent acknowledgement even if a
      // response was lost. Otherwise return the actual remote version intact.
      const status=r&&r.payload===payload(m.row)?'applied':
        (!r&&m.baseRevision===0||r&&r.revision===m.baseRevision)?'capacity':'conflict';
      return {key:m.key,status,record:r?project(r):null};
    });
    const page=results.at(-1).results, rows=page.slice(0,PAGE).map(project);
    return reply({ok:true,ownerId:owner,commander:auth.commander,protocol:1,outcomes,rows,
      nextCursor:rows.at(-1)?.revision??body.cursor,more:page.length>PAGE});
  }catch{return fail('bookmark_storage_unavailable',503)}
}
