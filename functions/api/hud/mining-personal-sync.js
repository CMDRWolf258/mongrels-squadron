// Private, append-only location copies. No shared archive or activity writes.
import { json } from '../../../lib/auth.js';

const TOKENS_KEY='wolf-bgs-scout-tokens-v1';
const MAX_BODY=128*1024, PAGE=12, CAPACITY=10000;
const init=new WeakMap();
const clean=(x,n)=>typeof x==='string'&&x.length>0&&[...x].length<=n&&!/[\u0000-\u001f\u007f]/.test(x)&&!/mscout_[A-Za-z0-9_-]{43}/.test(x);
const reply=(body,status=200)=>json(body,{status,headers:{'Cache-Control':'private, no-store, no-cache, must-revalidate','X-Content-Type-Options':'nosniff'}});
const fail=(error,status=400)=>reply({ok:false,error},status);
const exact=(o,keys)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k));
const keyOK=k=>typeof k==='string'&&/^[a-f0-9]{64}$/.test(k);
const cursorOK=n=>Number.isSafeInteger(n)&&n>=0;
function constantTimeEqual(a,b){if(a.length!==b.length)return false;let d=0;for(let i=0;i<a.length;i++)d|=a.charCodeAt(i)^b.charCodeAt(i);return d===0;}
async function authenticate(request,env){
  const m=(request.headers.get('Authorization')||'').match(/^Bearer (mscout_[A-Za-z0-9_-]{43})$/);
  if(!m)return null;
  const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(m[1])))].map(x=>x.toString(16).padStart(2,'0')).join('');
  const stored=await env.DAILY_ORDERS.get(TOKENS_KEY,{type:'json'});
  for(const row of Object.values(stored?.tokens||{})){
    if(typeof row?.hash==='string'&&constantTimeEqual(row.hash,hash)&&clean(row.ownerId,128)&&clean(row.ownerCommander,128))
      return {ownerId:row.ownerId,commander:row.ownerCommander};
  }
  return null;
}
async function database(env){
  const db=env.SCOUT_AUTH_DB;
  let p=init.get(db);
  if(!p){
    p=db.batch([
      db.prepare('CREATE TABLE IF NOT EXISTS personal_mining_locations_v1 (seq INTEGER PRIMARY KEY AUTOINCREMENT, owner_id TEXT NOT NULL, commander TEXT NOT NULL, record_key TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, UNIQUE(owner_id,commander,record_key))'),
      db.prepare('CREATE INDEX IF NOT EXISTS personal_mining_locations_owner_v1 ON personal_mining_locations_v1(owner_id,commander,seq)')
    ]).catch(e=>{init.delete(db);throw e});
    init.set(db,p);
  }
  await p;
  return db;
}
async function boundedJson(request){
  if(request.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase()!=='application/json'||!request.body)throw Error('body');
  const length=request.headers.get('Content-Length');
  if(length!==null&&(!/^\d+$/.test(length)||Number(length)>MAX_BODY))throw Error('size');
  const reader=request.body.getReader();
  const chunks=[];let size=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>MAX_BODY){await reader.cancel();throw Error('size')}chunks.push(value)}}
  finally{reader.releaseLock()}
  const raw=new Uint8Array(size);let at=0;for(const chunk of chunks){raw.set(chunk,at);at+=chunk.byteLength}
  return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));
}
const coord=(n,max)=>typeof n==='number'&&Number.isFinite(n)&&Math.abs(n)<=max;
function validRow(e){
  if(!exact(e,['kind','key','row'])||!keyOK(e.key)||!['deposits','centers'].includes(e.kind))return false;
  const row=e.row, fields=['systemName','systemAddress','body','signal','latitude','longitude','scopeKey','storage'];
  if(e.kind==='deposits')fields.push('commodity','rigs','notes','planetRadius');
  if(!exact(row,fields)||!clean(row.systemName,160)||!clean(row.body,240)||!clean(row.scopeKey,750)||row.storage!=='local_only')return false;
  const address=row.systemAddress;
  if(typeof address!=='string'||!(/^[1-9][0-9]{0,19}$/).test(address)||BigInt(address)>=2n**64n)return false;
  if(!row.body.toLowerCase().startsWith(row.systemName.toLowerCase()+' ')||!row.scopeKey.startsWith(address+':'))return false;
  if(!Number.isInteger(row.signal)||row.signal<1||row.signal>999||!coord(row.latitude,90)||!coord(row.longitude,180))return false;
  return e.kind==='centers'||(clean(row.commodity,90)&&Number.isInteger(row.rigs)&&row.rigs>=1&&row.rigs<=7&&
    (row.notes===''||clean(row.notes,1600))&&(row.planetRadius===null||(typeof row.planetRadius==='number'&&Number.isFinite(row.planetRadius)&&row.planetRadius>0)));
}
function payload(row){return JSON.stringify(row,Object.keys(row).sort())}
const asciiLower=s=>s.replace(/[A-Z]/g,c=>c.toLowerCase());
function coordinateBits(n){
  const raw=new Uint8Array(8);new DataView(raw.buffer).setFloat64(0,n||0,false);
  return [...raw].map(x=>x.toString(16).padStart(2,'0')).join('');
}
async function verifyKey(entry){
  const r=entry.row;
  const id=[entry.kind,r.scopeKey,String(r.signal)];
  if(entry.kind==='deposits')id.push(asciiLower(r.commodity),coordinateBits(r.latitude),coordinateBits(r.longitude));
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(id)));
  return constantTimeEqual(entry.key,[...new Uint8Array(digest)].map(x=>x.toString(16).padStart(2,'0')).join(''));
}
export async function onRequestPost({request,env}){
  if(!env?.DAILY_ORDERS?.get||!env?.SCOUT_AUTH_DB?.prepare||!env.SCOUT_AUTH_DB.batch)return fail('mining_sync_storage_unavailable',503);
  let auth;
  try{auth=await authenticate(request,env)}catch{return fail('mining_sync_storage_unavailable',503)}
  if(!auth)return fail('mining_sync_identity_required',401);
  let body;
  try{body=await boundedJson(request)}catch{return fail('mining_sync_invalid_request')}
  if(!body||typeof body.expectedCommander!=='string'||body.expectedCommander.toLowerCase()!==auth.commander.toLowerCase())return fail('mining_sync_identity_mismatch',403);
  const owner=auth.ownerId, commander=auth.commander.toLowerCase();
  if(body.action==='identity'){
    if(!exact(body,['action','expectedCommander']))return fail('mining_sync_invalid_request');
    return reply({ok:true,ownerId:owner,commander:auth.commander});
  }
  const allSystems=body.allSystems===true;
  const fields=['action','expectedCommander','expectedOwnerId','cursor','rows'];
  if(allSystems)fields.push('allSystems');
  if(!exact(body,fields)||body.action!=='exchange'||body.expectedOwnerId!==owner)
    return fail('mining_sync_identity_mismatch',403);
  if(!cursorOK(body.cursor)||!Array.isArray(body.rows)||body.rows.length>PAGE||!body.rows.every(r=>validRow(r)&&(allSystems||r.row.systemAddress!=='560820275507'))||new Set(body.rows.map(r=>r.key)).size!==body.rows.length)
    return fail('mining_sync_invalid_request');
  try{
    if(!(await Promise.all(body.rows.map(verifyKey))).every(Boolean))return fail("mining_sync_invalid_key");
    const db=await database(env);
    const writes=body.rows.map(e=>db.prepare('INSERT INTO personal_mining_locations_v1 (owner_id,commander,record_key,kind,payload) SELECT ?,?,?,?,? WHERE (SELECT count(*) FROM personal_mining_locations_v1 WHERE owner_id=? AND commander=?)<? ON CONFLICT(owner_id,commander,record_key) DO NOTHING')
      .bind(owner,commander,e.key,e.kind,payload(e.row),owner,commander,CAPACITY));
    const checks=body.rows.length?[db.prepare('SELECT record_key,kind,payload FROM personal_mining_locations_v1 WHERE owner_id=? AND commander=? AND record_key IN ('+body.rows.map(()=>'?').join(',')+')').bind(owner,commander,...body.rows.map(e=>e.key))]:[];
    const pull=db.prepare('SELECT seq,record_key,kind,payload FROM personal_mining_locations_v1 WHERE owner_id=? AND commander=? AND seq>?'+(allSystems?'':" AND json_extract(payload,'$.systemAddress')<>'560820275507'")+' ORDER BY seq LIMIT ?').bind(owner,commander,body.cursor,PAGE+1);
    const results=await db.batch([...writes,...checks,pull]);
    const acknowledged=[],conflicts=[];
    if(checks.length){
      const stored=new Map(results[writes.length].results.map(r=>[r.record_key,r]));
      for(const row of body.rows){const entry=stored.get(row.key);if(!entry)continue;acknowledged.push(row.key);if(entry.kind!==row.kind||entry.payload!==payload(row.row))conflicts.push(row.key)}
    }
    const page=results.at(-1).results, more=page.length>PAGE;
    const rows=page.slice(0,PAGE).map(r=>({seq:r.seq,key:r.record_key,kind:r.kind,row:JSON.parse(r.payload)}));
    return reply({ok:true,ownerId:owner,commander:auth.commander,acknowledged,conflicts,rows,nextCursor:rows.at(-1)?.seq??body.cursor,more,capacity:acknowledged.length<body.rows.length});
  }catch{return fail('mining_sync_storage_unavailable',503)}
}
