import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHmac} from 'node:crypto';
import {validatePair,readPair,serveSnapshot,publishSnapshot,SNAPSHOT_KEY} from '../lib/bgs-snapshot-store.js';
const fallback={presence:JSON.parse(readFileSync(new URL('../data/live-bgs.json',import.meta.url))),boards:JSON.parse(readFileSync(new URL('../data/live-bgs-boards.json',import.meta.url)))};
validatePair(fallback);
const token='test-only-secret-not-production-12345';
let stored=null,writes=0;
const env={SCOUT_DISCORD_CRON_TOKEN:token,DAILY_ORDERS:{async get(k){assert.equal(k,SNAPSHOT_KEY);return stored},async put(k,v){assert.equal(k,SNAPSHOT_KEY);stored=v;writes++}},ASSETS:{async fetch(u){return Response.json(u.endsWith('boards.json')?fallback.boards:fallback.presence)}}};
const url='https://example.test/api/internal/bgs-snapshots';
const req=new Request(url);
assert.equal((await readPair(env,req)).source,'bundled-fallback');
const t=new Date(Date.now()-60000).toISOString(),t2=new Date().toISOString();
const p={presence:{...fallback.presence,generatedAt:t},boards:{...fallback.boards,generatedAt:t2,sourcePresenceGeneratedAt:t}};
function signed(pair,secret=token){const body=JSON.stringify(pair);const sig=createHmac('sha256',secret).update('mongrel-bgs-publish-v1\n').update(body).digest('hex');return new Request(url,{method:'POST',headers:{'X-BGS-Signature':'v1='+sig},body})}
assert.equal((await publishSnapshot({request:signed(p,'incorrect'),env})).status,401);
assert.equal(writes,0);
assert.equal((await publishSnapshot({request:signed({...p,boards:{...p.boards,sourcePresenceGeneratedAt:'2000-01-01T00:00:00Z'}}),env})).status,422);
assert.equal(writes,0);
assert.equal((await publishSnapshot({request:signed(p),env})).status,200);
assert.equal(writes,1);
assert.equal((await publishSnapshot({request:signed(p),env})).status,200);
assert.equal(writes,1);
const old={presence:{...p.presence,generatedAt:new Date(Date.now()-120000).toISOString()},boards:{...p.boards,generatedAt:new Date(Date.now()-90000).toISOString(),sourcePresenceGeneratedAt:new Date(Date.parse(t)-60000).toISOString()}};
old.boards.sourcePresenceGeneratedAt=old.presence.generatedAt;
assert.equal((await publishSnapshot({request:signed(old),env})).status,409);
assert.equal(writes,1);
for(const k of ['presence','boards']){
 const r=await serveSnapshot({request:req,env},k);
 assert.equal(r.headers.get('X-BGS-Snapshot-Source'),'cloudflare-kv');assert.equal((await r.json()).generatedAt,p[k].generatedAt);
}
assert.equal((await serveSnapshot({request:req,env:{...env,DAILY_ORDERS:{get:async()=>{throw Error('outage')}}}},'presence')).status,503);
console.log('✓ BGS snapshot fallback, authenticated atomic pair, freshness and readback safeguards');
