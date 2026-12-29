// JSON-lines bridge used only by Python's two-PC integration test. Synthetic
// local SQLite; no real website or commander credentials are accessed.
import { DatabaseSync } from 'node:sqlite';
import { createHash } from 'node:crypto';
import { createInterface } from 'node:readline';
import { onRequestPost } from '../functions/api/hud/bookmarks-personal-sync.js';
const db=new DatabaseSync(':memory:');
const D1={
  prepare(sql){return {sql,args:[],bind(...args){return {...this,args}}}},
  async batch(stmts){
    db.exec('BEGIN IMMEDIATE');
    try{
      const results=stmts.map(({sql,args})=>{
        const stmt=db.prepare(sql);
        return /^SELECT/i.test(sql)?{results:stmt.all(...args)}:{success:true,meta:stmt.run(...args)};
      });
      db.exec('COMMIT');return results;
    }catch(e){db.exec('ROLLBACK');throw e}
  }
};
const token='mscout_'+'a'.repeat(43);
const env={SCOUT_AUTH_DB:D1,DAILY_ORDERS:{get:async()=>({tokens:{test:{hash:createHash('sha256').update(token).digest('hex'),ownerId:'owner-fixture',ownerCommander:'Pilot'}}})}};
for await(const line of createInterface({input:process.stdin})){
  try{
    const request=new Request('https://example.test/api/hud/bookmarks-personal-sync',{method:'POST',headers:{
      Authorization:'Bearer '+token,'Content-Type':'application/json'},body:line});
    const response=await onRequestPost({request,env});
    console.log(JSON.stringify({status:response.status,body:await response.json()}));
  }catch(e){console.log(JSON.stringify({status:500,body:{error:'fixture_failed'}}))}
}
