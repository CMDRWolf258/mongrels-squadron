import { reconcileActivityState } from '../../lib/frontier.js';

// One SQLite-backed object per owner. Chunked snapshot storage avoids the
// per-value size limit while preserving the existing event ordering/metadata.
// No external I/O occurs inside the transaction; only deterministic hashes
// and local durable storage. No in-memory locks or optimistic acknowledgments.
const MANIFEST='activity:manifest';
const CHUNK_SIZE=16384;
const MAX_CHUNKS=2048;
function chunkKey(i){return 'activity:chunk:'+i;}
function json(value,status=200){return Response.json(value,{status,headers:{'Cache-Control':'no-store'}});}
export async function loadState(tx){
  const n=await tx.get(MANIFEST);
  if(n===undefined)return null;
  if(!Number.isInteger(n)||n<1||n>MAX_CHUNKS)throw new Error('invalid_activity_manifest');
  const pieces=[];
  for(let start=0;start<n;start+=128){
    const keys=Array.from({length:Math.min(128,n-start)},(_,i)=>chunkKey(start+i));
    const values=await tx.get(keys);
    for(const key of keys){
      const piece=values.get(key);
      if(typeof piece!=='string')throw new Error('activity_chunk_missing');
      pieces.push(piece);
    }
  }
  return JSON.parse(pieces.join(''));
}
export async function writeState(tx,state){
  const raw=JSON.stringify(state);
  const n=Math.ceil(raw.length/CHUNK_SIZE);
  if(n<1||n>MAX_CHUNKS)throw new Error('activity_state_too_large');
  const old=await tx.get(MANIFEST)??0;
  for(let start=0;start<n;start+=128){
    const keys=Array.from({length:Math.min(128,n-start)},(_,i)=>chunkKey(start+i));
    const values=await tx.get(keys);
    const changed={};
    for(let j=0;j<keys.length;j++){
      const i=start+j,key=keys[j],part=raw.slice(i*CHUNK_SIZE,(i+1)*CHUNK_SIZE);
      if(values.get(key)!==part)changed[key]=part;
    }
    if(Object.keys(changed).length)await tx.put(changed);
  }
  for(let start=n;start<old;start+=128){
    await tx.delete(Array.from({length:Math.min(128,old-start)},(_,i)=>chunkKey(start+i)));
  }
  if(old!==n)await tx.put(MANIFEST,n);
}
export function validState(state){
  return state&&typeof state==='object'&&!Array.isArray(state)&&Array.isArray(state.events)
    &&state.events.length<=1000&&state.events.every(e=>e&&typeof e==='object'&&!Array.isArray(e));
}
export class MemberActivityStore{
  constructor(ctx){this.ctx=ctx;}
  async fetch(request){
    if(request.method!=='POST')return json({error:'method_not_allowed'},405);
    const action=new URL(request.url).pathname;
    if(!['/read','/merge','/initialize'].includes(action))return json({error:'not_found'},404);
    const body=await request.json();
    if(action==='/initialize'&&!validState(body.state))return json({error:'invalid_seed'},400);
    if(action==='/merge'&&(!Array.isArray(body.events)||!Array.isArray(body.excluded)
      ||!body.metadata||typeof body.metadata!=='object'))return json({error:'invalid_merge'},400);
    const outcome=await this.ctx.storage.transaction(async tx=>{
      const prior=await loadState(tx);
      if(action==='/initialize'){
        if(prior!==null){
          if(JSON.stringify(prior)===JSON.stringify(body.state))
            return {status:200,value:{initialized:false,eventCount:prior.events.length}};
          return {status:409,value:{error:'already_initialized'}};
        }
        await writeState(tx,body.state);
        return {status:200,value:{initialized:true,eventCount:body.state.events.length}};
      }
      if(prior===null)return {status:409,value:{error:'migration_required'}};
      if(action==='/read')return {status:200,value:prior};
      const {state,result}=await reconcileActivityState(prior,body.events,body.excluded,body.metadata);
      if(result.changed)await writeState(tx,state);
      return {status:200,value:result};
    });
    return json(outcome.value,outcome.status);
  }
}
// Worker is namespace-only. No public migration or activity endpoint.
export default {fetch(){return new Response('Not found',{status:404});}};
