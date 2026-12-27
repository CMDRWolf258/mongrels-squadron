import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { createHash } from 'node:crypto';
import { onRequestPost } from '../functions/api/hud/mining-personal-sync.js';
const hash=async t=>Buffer.from(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(t))).toString('hex');
const tokenA='mscout_'+'a'.repeat(43), tokenB='mscout_'+'b'.repeat(43), tokenC='mscout_'+'c'.repeat(43);
class D1{
  constructor(){this.db=new DatabaseSync(':memory:')}
  prepare(sql){return {sql,args:[],bind(...args){return {...this,args}}}}
  async batch(stmts){
    this.db.exec('BEGIN');
    try{
      const result=stmts.map(({sql,args})=>{
        const stmt=this.db.prepare(sql);
        return /^SELECT/i.test(sql)?{results:stmt.all(...args)}:{success:true,meta:stmt.run(...args)};
      });
      this.db.exec('COMMIT');return result;
    }catch(e){this.db.exec('ROLLBACK');throw e}
  }
}
const fixture=async()=>({SCOUT_AUTH_DB:new D1(),DAILY_ORDERS:{get:async()=>({tokens:{a:{hash:await hash(tokenA),ownerId:'owner-a',ownerCommander:'Wolf258'},b:{hash:await hash(tokenB),ownerId:'owner-b',ownerCommander:'Other'},c:{hash:await hash(tokenC),ownerId:'owner-a',ownerCommander:'Alt'}}})}});
function entry(suffix='1',kind='deposits',lat=10){
  const n=parseInt(suffix,16),r={systemName:'Example',systemAddress:'18446744073709551614',body:'Example 3 A',
    scopeKey:'18446744073709551614:example 3 a',signal:(n%999)+1,latitude:kind==='centers'?lat:(n%1800000)/10000-90,longitude:2,storage:'local_only',
    ...(kind==='deposits'?{commodity:'Platinum',rigs:2,notes:'local',planetRadius:null}:{})};
  const bits=v=>{const b=Buffer.alloc(8);b.writeDoubleBE(v||0);return b.toString('hex')};
  const id=[kind,r.scopeKey,String(r.signal),...(kind==='deposits'?[r.commodity.toLowerCase(),bits(r.latitude),bits(r.longitude)]:[])];
  return {key:createHash('sha256').update(JSON.stringify(id)).digest('hex'),kind,row:r};
}
const command=(rows=[],cursor=0,ownerId='owner-a',commander='Wolf258')=>({action:'exchange',expectedCommander:commander,expectedOwnerId:ownerId,cursor,rows});
async function send(env,body,token=tokenA){const request=new Request('https://example.test/api/hud/mining-personal-sync',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(body)});const r=await onRequestPost({env,request});return {status:r.status,body:await r.json(),cache:r.headers.get('Cache-Control')}}
test('owner-bound, append-only, conflict-safe and idempotent across two clients',async()=>{
  const env=await fixture();
  let r=await send(env,{action:'identity',expectedCommander:'Wolf258'});assert.equal(r.body.ownerId,'owner-a');assert.match(r.cache,/no-store/);
  const a=entry(), c=entry('2','centers');r=await send(env,command([a,c]));assert.equal(r.status,200);assert.deepEqual(r.body.acknowledged,[a.key,c.key]);assert.equal(r.body.rows.length,2);
  const firstCursor=r.body.nextCursor;
  r=await send(env,command([a,entry('2','centers',15)],firstCursor));assert.deepEqual(r.body.conflicts,[c.key]);assert.equal(r.body.rows.length,0);
  r=await send(env,command());assert.equal(r.body.rows.length,2);assert.equal(r.body.rows[1].row.latitude,10);
  r=await send(env,command([],0,'owner-b','Other'),tokenB);assert.equal(r.status,200);assert.equal(r.body.rows.length,0);
  r=await send(env,command([],0,'owner-a','Other'),tokenB);assert.equal(r.status,403);
  r=await send(env,command([],0,'owner-a','Alt'),tokenC);assert.equal(r.status,200);assert.equal(r.body.rows.length,0);
  r=await send(env,command([a],0,'owner-a','Wolf258'),tokenB);assert.equal(r.status,403);
});
test('strict fields, malformed values, revocation, capacity and paged recovery',async()=>{
  const env=await fixture();
  const bad=entry();bad.row.sharedStatus='approved';assert.equal((await send(env,command([bad]))).status,400);
  const raw=entry();raw.row.systemAddress='560820275507';assert.equal((await send(env,command([raw]))).status,400);
  const secret=entry();secret.row.notes=tokenA;assert.equal((await send(env,command([secret]))).status,400);
  const wrong=entry();wrong.key='0'.repeat(64);assert.equal((await send(env,command([wrong]))).body.error,'mining_sync_invalid_key');
  assert.equal((await send(env,command([],0), 'mscout_'+'z'.repeat(43))).status,401);
  let r=await send(env,command(Array.from({length:12},(_,i)=>entry((i+10).toString(16)))));assert.equal(r.status,200);assert.equal(r.body.more,false);
  r=await send(env,command([entry('ff')]));assert.equal(r.body.more,true);assert.equal(r.body.rows.length,12);
  r=await send(env,command([],r.body.nextCursor));assert.equal(r.body.rows.length,1);assert.equal(r.body.more,false);
  assert.equal((await send(env,command([],0,'other'))).status,403);
  const missing={...env,SCOUT_AUTH_DB:null};assert.equal((await send(missing,command())).status,503);
});
test('capacity never falsely acknowledges new rows; existing rows remain readable',async()=>{
  const env=await fixture();
  const e=entry();assert.equal((await send(env,command([e]))).status,200);
  const db=env.SCOUT_AUTH_DB.db;
  db.exec('BEGIN');
  const insert=db.prepare('INSERT INTO personal_mining_locations_v1(owner_id,commander,record_key,kind,payload) VALUES(?,?,?,?,?)');
  for(let i=2;i<=10000;i++){const v=entry(i.toString(16));insert.run('owner-a','wolf258',v.key,v.kind,JSON.stringify(v.row))}
  db.exec('COMMIT');
  const r=await send(env,command([e,entry('fffff')]));
  assert.equal(r.status,200);assert.equal(r.body.capacity,true);assert.deepEqual(r.body.acknowledged,[e.key]);assert.equal(r.body.rows.length,12);
});

test('all-system peers recover home-system locations without breaking older peers',async()=>{
  const env=await fixture(),home=entry('12'),r=home.row;
  r.systemName='NGC 2546 Sector UZ-G d10-16';r.systemAddress='560820275507';r.body=r.systemName+' 7 b';r.scopeKey=r.systemAddress+':'+r.body.toLowerCase();
  const bits=v=>{const b=Buffer.alloc(8);b.writeDoubleBE(v||0);return b.toString('hex')};
  home.key=createHash('sha256').update(JSON.stringify([home.kind,r.scopeKey,String(r.signal),r.commodity.toLowerCase(),bits(r.latitude),bits(r.longitude)])).digest('hex');
  const ordinary=entry('13');
  assert.equal((await send(env,command([home]))).status,400);
  const write=await send(env,{...command([home,ordinary]),allSystems:true});
  assert.equal(write.status,200);assert.deepEqual(write.body.acknowledged,[home.key,ordinary.key]);
  const old=await send(env,command());assert.deepEqual(old.body.rows.map(x=>x.key),[ordinary.key]);
  assert.equal((await send(env,command([],old.body.nextCursor))).body.rows.length,0);
  const upgraded=await send(env,{...command(),allSystems:true});
  assert.deepEqual(upgraded.body.rows.map(x=>x.key),[home.key,ordinary.key]);
  assert.equal((await send(env,{...command([],0,'owner-b','Other'),allSystems:true},tokenB)).body.rows.length,0);
});
