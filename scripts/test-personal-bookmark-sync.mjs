import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { createHash } from 'node:crypto';
import { onRequestPost, bookmarkWireKey } from '../functions/api/hud/bookmarks-personal-sync.js';

class D1 {
  constructor(){this.db=new DatabaseSync(':memory:')}
  prepare(sql){return {sql,args:[],bind(...args){return {...this,args}}}}
  async batch(stmts){
    this.db.exec('BEGIN IMMEDIATE');
    try{
      const results=stmts.map(({sql,args})=>{
        const stmt=this.db.prepare(sql);
        return /^SELECT/i.test(sql)?{results:stmt.all(...args)}:{success:true,meta:stmt.run(...args)};
      });
      this.db.exec('COMMIT');return results;
    }catch(e){this.db.exec('ROLLBACK');throw e}
  }
}
const hash=s=>createHash('sha256').update(s).digest('hex');
const A='mscout_'+'a'.repeat(43), B='mscout_'+'b'.repeat(43), C='mscout_'+'c'.repeat(43), D='mscout_'+'d'.repeat(43);
const fixture=()=>{
  const tokens={a:{hash:hash(A),ownerId:'owner-a',ownerCommander:'Wolf258'},b:{hash:hash(B),ownerId:'owner-b',ownerCommander:'Wolf258'},
    c:{hash:hash(C),ownerId:'owner-a',ownerCommander:'Alt'},d:{hash:hash(D),ownerId:'owner-a',ownerCommander:'WOLF258'}};
  return {tokens,env:{SCOUT_AUTH_DB:new D1(),DAILY_ORDERS:{get:async()=>({tokens})}}};
};
const row=(system='Diaba',overrides={})=>({system,body:'',name:'Home',category:'General',notes:'A note\nAnother line',favorite:false,
  address:'18446744073709551615',bodyId:null,coordinates:[1,-2.453125,3],...overrides});
const mutation=async(r,baseRevision=0,key=null)=>({key:key??await bookmarkWireKey(r.system,r.body),baseRevision,row:r});
const exchange=(mutations=[],cursor=0,expectedOwnerId='owner-a',expectedCommander='Wolf258')=>({action:'exchange',expectedCommander,expectedOwnerId,cursor,mutations});
async function send(env,body,token=A){
  const req=new Request('https://example.test/api/hud/bookmarks-personal-sync',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:typeof body==='string'?body:JSON.stringify(body)});
  const res=await onRequestPost({request:req,env});
  return {status:res.status,body:await res.json(),cache:res.headers.get('Cache-Control')};
}
test('private owner/commander fencing, no unbound access, independent peers, revocation',async()=>{
  const {env,tokens}=fixture();
  let r=await send(env,{action:'identity',expectedCommander:'wolf258'});
  assert.deepEqual(r.body,{ok:true,ownerId:'owner-a',commander:'Wolf258',protocol:1});
  assert.equal(r.cache,'no-store');
  const m=await mutation(row());r=await send(env,exchange([m]));assert.equal(r.status,200);assert.equal(r.body.outcomes[0].status,'applied');
  assert.equal((await send(env,exchange([],0,'owner-b'),B)).body.rows.length,0);
  assert.equal((await send(env,exchange([],0,'owner-a','Alt'),C)).body.rows.length,0);
  assert.equal((await send(env,exchange([],0,'owner-a'),B)).status,403);
  assert.equal((await send(env,exchange([],0,'owner-a'),C)).status,403);
  assert.equal((await send(env,exchange(),D)).body.rows.length,1);
  tokens.d.ownerCommander='';assert.equal((await send(env,exchange(),D)).status,401);
  delete tokens.a;assert.equal((await send(env,exchange())).status,401);
  assert.equal((await send({...env,SCOUT_AUTH_DB:null},exchange())).status,503);
});
test('clock-independent CAS: edits, duplicate imports, lost acknowledgements, delete and explicit restore',async()=>{
  const {env}=fixture(), first=await mutation(row()), key=first.key;
  let r=await send(env,exchange([first]));const v1=r.body.outcomes[0].record.revision;assert.equal(v1,1);
  r=await send(env,exchange([first]));assert.equal(r.body.outcomes[0].status,'applied');assert.equal(r.body.outcomes[0].record.revision,v1);
  const edit=await mutation(row('Diaba',{favorite:true,notes:'PC A'}),v1);
  r=await send(env,exchange([edit],v1));const v2=r.body.outcomes[0].record.revision;assert.ok(v2>v1);
  assert.equal(r.body.rows[0].revision,v2);
  const other=await mutation(row('DIABA',{notes:'PC B'}),v1);
  r=await send(env,exchange([other],v1));assert.equal(r.body.outcomes[0].status,'conflict');assert.equal(r.body.outcomes[0].record.row.notes,'PC A');
  r=await send(env,exchange([await mutation(row('DIABA',{notes:'independent initial creation'}))]));assert.equal(r.body.outcomes[0].status,'conflict');
  r=await send(env,exchange([{key,baseRevision:v1,row:null}]));assert.equal(r.body.outcomes[0].status,'conflict');
  r=await send(env,exchange([{key,baseRevision:v2,row:null}],v2));const v3=r.body.rows[0].revision;assert.equal(r.body.rows[0].row,null);
  r=await send(env,exchange([{key,baseRevision:v2,row:null}]));assert.equal(r.body.outcomes[0].status,'applied');assert.equal(r.body.outcomes[0].record.revision,v3);
  for(const m of [first,edit,other]){r=await send(env,exchange([m]));assert.equal(r.body.outcomes[0].status,'conflict');assert.equal(r.body.outcomes[0].record.row,null)}
  r=await send(env,exchange([await mutation(row('Diaba',{notes:'explicit restoration'}),v3)],v3));assert.equal(r.body.outcomes[0].status,'applied');assert.equal(r.body.rows[0].row.notes,'explicit restoration');
  assert.equal(env.SCOUT_AUTH_DB.db.prepare('SELECT count(*) AS n FROM personal_bookmarks_v1').get().n,1);
});
test('exact Unicode location identity, paging and strict wire validation',async()=>{
  const {env}=fixture();
  assert.equal(await bookmarkWireKey('Straße Σ','İ 𐐀'),hash(JSON.stringify(['strasse σ','i̇ 𐐨'])));
  const sample=await mutation(row('Straße',{body:'Straße 1',bodyId:'0',name:'Café 🚀',notes:'A\nB'}));
  assert.equal((await send(env,exchange([sample]))).status,200);
  const keys=await Promise.all(Array.from({length:8},(_,i)=>mutation(row('System '+i))));
  assert.equal((await send(env,exchange(keys))).body.more,true);
  let r=await send(env,exchange());assert.equal(r.body.rows.length,8);assert.equal(r.body.more,true);
  r=await send(env,exchange([],r.body.nextCursor));assert.equal(r.body.rows.length,1);assert.equal(r.body.more,false);
  assert.equal((await send(env,exchange([],999999))).status,409);
  const badRows=[{notes:A},{coordinates:[1,2,1000001]},{address:'18446744073709551616'},{bodyId:'0'},{favorite:1},{category:'mining'},{name:'\u0000'},{notes:'x'.repeat(1001)},{extra:'y'},{address:null,coordinates:[0,0,0]}];
  for(const fields of badRows){const m=await mutation(row('Invalid',fields));assert.equal((await send(env,exchange([m]))).status,400,JSON.stringify(fields))}
  assert.equal((await send(env,exchange([{...sample,key:'0'.repeat(64)}]))).status,400);
  assert.equal((await send(env,exchange([sample,sample]))).status,400);
  assert.equal((await send(env,exchange([{key:sample.key,baseRevision:0,row:null}]))).status,400);
  assert.equal((await send(env,'x'.repeat(128*1024+1))).status,400);
  assert.equal((await send(env,exchange(Array(9).fill(sample)))).status,400);
  assert.equal((await send(env,{...exchange(),unexpected:true})).status,400);
});
test('active and total retention caps are atomic; tombstones are never purged or silently resurrected',async()=>{
  const {env}=fixture(), existing=await mutation(row());
  let r=await send(env,exchange([existing]));const v=r.body.outcomes[0].record.revision;
  const db=env.SCOUT_AUTH_DB.db, insert=db.prepare('INSERT INTO personal_bookmarks_v1 VALUES(?,?,?,?,?)');
  db.exec('BEGIN');for(let i=0;i<1999;i++)insert.run('owner-a','wolf258',hash('active'+i),i+2,JSON.stringify(row('Active '+i)));
  db.prepare('UPDATE personal_bookmark_clock_v1 SET revision=2000').run();db.exec('COMMIT');
  const overflow=await mutation(row('Overflow'));
  r=await send(env,exchange([overflow],2000));assert.equal(r.body.outcomes[0].status,'capacity');assert.equal(r.body.outcomes[0].record,null);
  r=await send(env,exchange([{key:existing.key,baseRevision:v,row:null}],2000));const deleted=r.body.outcomes[0].record;assert.equal(deleted.row,null);
  r=await send(env,exchange([overflow]));assert.equal(r.body.outcomes[0].status,'applied');
  r=await send(env,exchange([{...existing,baseRevision:deleted.revision}]));assert.equal(r.body.outcomes[0].status,'capacity');
  db.exec('BEGIN');for(let i=0;i<7999;i++)insert.run('owner-a','wolf258',hash('deleted'+i),10000+i,null);
  db.prepare('UPDATE personal_bookmark_clock_v1 SET revision=20000').run();db.exec('COMMIT');
  const newest=await mutation(row('Newest'));r=await send(env,exchange([newest],20000));assert.equal(r.body.outcomes[0].status,'capacity');
  assert.equal(db.prepare('SELECT count(*) AS n FROM personal_bookmarks_v1').get().n,10000);
  assert.equal((await send(env,exchange([],0,'owner-b'),B)).body.rows.length,0);
});
