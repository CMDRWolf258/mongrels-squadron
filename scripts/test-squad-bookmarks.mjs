import test from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { createHash } from 'node:crypto';
import { onRequestPost } from '../functions/api/hud/bookmarks-squad.js';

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
const A='mscout_'+'a'.repeat(43),B='mscout_'+'b'.repeat(43),C='mscout_'+'c'.repeat(43);
const a='100000000000000001',b='100000000000000002',c='100000000000000003',guild='200000000000000001',member='300000000000000001',officer='300000000000000002';
const fixture=t=>{
  const tokens={a:{hash:hash(A),ownerId:a,ownerCommander:'Wolf'},b:{hash:hash(B),ownerId:b,ownerCommander:'Peer'},c:{hash:hash(C),ownerId:c,ownerCommander:'Officer'}};
  const members={[a]:[member],[b]:[member],[c]:[officer]};
  const env={SCOUT_AUTH_DB:new D1(),DAILY_ORDERS:{get:async()=>({tokens})},GUILD_ID:guild,MEMBER_ROLE_ID:member,OFFICER_ROLE_IDS:officer,DISCORD_BOT_TOKEN:'fixture'};
  let unavailable=false;
  t.mock.method(globalThis,'fetch',async(url,opt)=>{
    assert.match(url,/^https:\/\/discord\.com\/api\/v10\/guilds\/\d+\/members\/\d+$/);
    assert.equal(opt.headers.Authorization,'Bot fixture');
    if(unavailable)return new Response('',{status:503});
    const id=url.split('/').at(-1);
    return members[id]?Response.json({user:{id},roles:members[id]}):new Response('',{status:404});
  });
  return {env,tokens,members,offline:()=>unavailable=true};
};
const row=(system='Diaba',extra={})=>({system,body:'',name:'Home',category:'General',notes:'Public only',address:'18446744073709551615',bodyId:null,coordinates:[1,2,3],...extra});
const list=(expectedCommander='Wolf',extra={})=>({action:'list',expectedCommander,cursor:'',query:'',category:'',kind:'',...extra});
const share=(r=row(),expectedCommander='Wolf',expectedOwnerId=a)=>({action:'share',expectedCommander,expectedOwnerId,row:r});
const mutate=(action,record,expectedCommander='Wolf',expectedOwnerId=a,extra={})=>({action,expectedCommander,expectedOwnerId,key:record.key,revision:record.revision,...extra});
async function send(env,body,token=A){
  const req=new Request('https://example.test/api/hud/bookmarks-squad',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(body)});
  const res=await onRequestPost({request:req,env});
  return {status:res.status,body:await res.json(),cache:res.headers.get('Cache-Control')};
}
test('current member/role authorization, bound commander and revocation',async t=>{
  const {env,tokens,members,offline}=fixture(t);
  assert.equal((await send(env,list('Peer'),B)).status,200);
  assert.equal((await send(env,list('Peer'),A)).status,403);
  assert.equal((await send(env,share(row(),'Peer',a),B)).status,403);
  const x=await send(env,share());assert.equal(x.status,200);assert.equal(x.cache,'no-store');
  const peer=await send(env,list('Peer'),B);assert.equal(peer.body.rows[0].contributor,'Wolf');assert.equal(peer.body.rows[0].canEdit,false);
  assert.equal((await send(env,list('Officer'),C)).body.rows[0].canEdit,true);
  members[c]=[member];assert.equal((await send(env,list('Officer'),C)).body.rows[0].canEdit,false);
  delete members[b];assert.equal((await send(env,list('Peer'),B)).status,403);
  tokens.a.ownerCommander='';assert.equal((await send(env,list())).status,401);
  tokens.a.ownerCommander='Wolf';offline();assert.equal((await send(env,list())).status,503);
  assert.equal((await send({...env,ADMIN_USER_ID:a},list())).status,200);
});
test('explicit data only, duplicate rejection, contributor and officer CAS',async t=>{
  const {env}=fixture(t);
  assert.equal((await send(env,share(row('Diaba',{favorite:true})))).status,400);
  assert.equal((await send(env,share(row('Diaba',{notes:A})))).status,400);
  const x=(await send(env,share())).body.record;
  assert.equal((await send(env,share())).body.status,'already_shared');
  assert.equal((await send(env,share(row('DIABA'),'Peer',b),B)).body.error,'location_exists');
  assert.equal((await send(env,mutate('delete',x,'Peer',b),B)).status,403);
  const resolved=await send(env,mutate('resolve',x,'Peer',b),B);assert.equal(resolved.body.status,'resolved');assert.equal(resolved.body.record.canEdit,false);
  assert.equal(resolved.body.record.key,x.key);
  assert.equal((await send(env,mutate('resolve',{...x,revision:'0'.repeat(32)},'Peer',b),B)).status,409);
  const upd=await send(env,mutate('edit',x,'Officer',c,{metadata:{name:'Edited',category:'Canyon',notes:'Shared'}}),C);
  assert.equal(upd.body.record.contributor,'Wolf');assert.equal(upd.body.record.row.address,row().address);
  assert.equal((await send(env,mutate('delete',x))).status,409);
  assert.equal((await send(env,mutate('delete',upd.body.record))).body.status,'deleted');
  const newRow=(await send(env,share())).body.record;assert.notEqual(x.revision,newRow.revision);
  assert.equal((await send(env,mutate('delete',x))).status,409);
  assert.equal(env.SCOUT_AUTH_DB.db.prepare("SELECT count(*) AS n FROM sqlite_master WHERE name LIKE 'personal_bookmark%'").get().n,0);
  assert.equal((await send(env,list())).body.rows[0].row.favorite,undefined);
});
test('filtered pagination, independent guild, bounds and validation',async t=>{
  const {env}=fixture(t);
  for(let i=0;i<14;i++)assert.equal((await send(env,share(row('System '+i,{body:'Body '+i,bodyId:'0',category:'Mining'})))).status,200);
  const x=(await send(env,list())).body;assert.equal(x.rows.length,12);assert.equal(x.more,true);
  assert.equal((await send(env,list('Wolf',{cursor:x.nextCursor}))).body.rows.length,2);
  assert.equal((await send(env,list('Wolf',{kind:'system'}))).body.rows.length,0);
  assert.equal((await send(env,list('Wolf',{category:'mining',query:'System 13'}))).body.rows.length,1);
  assert.equal((await send({...env,GUILD_ID:'200000000000000002'},list())).body.rows.length,0);
  for(const extra of [{notes:'x'.repeat(1001)},{name:'\u0000'},{address:null},{coordinates:[1,2,1e9]},{bodyId:'0'}])assert.equal((await send(env,share(row('Invalid',extra)))).status,400);
  assert.equal((await send(env,list('Wolf',{cursor:'bad'}))).status,400);
  const db=env.SCOUT_AUTH_DB.db,insert=db.prepare('INSERT INTO squad_bookmarks_v1 VALUES(?,?,?,?,?,?,?,?,?)');
  db.exec('BEGIN');for(let i=0;i<1986;i++)insert.run(guild,hash('cap'+i),'a'.repeat(32),a,'Wolf',JSON.stringify(row('Capacity '+i)),'general','system','capacity');db.exec('COMMIT');
  assert.equal((await send(env,share(row('Overflow')))).body.error,'capacity');
});
