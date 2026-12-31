import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { MemberActivityStore } from '../workers/activity-store/index.js';
import { createSession, SESSION_COOKIE } from '../lib/auth.js';
import { recordScoutMarketSnapshot, readScoutMarketStations, searchTradeMarkets } from '../lib/trade-market.js';
import { searchTradeLoops } from '../lib/trade-loop-finder.js';
import { MARKET_OBJECT_NAME, LEGACY_SCOUT_MARKETS_KEY, MARKET_CAPACITY, marketStoreCall,
  marketReadSelection, readLegacyScoutMarkets, legacyMarketManifest, marketFingerprint } from '../lib/scout-market-storage.js';
import { onRequestGet, onRequestPost } from '../functions/api/operations/scout-market-migration.js';
import { onRequestPost as ingest } from '../functions/api/operations/scout-ingest.js';

class KV{
  constructor(){this.map=new Map();this.writes=[];}
  async get(k){return this.map.has(k)?JSON.parse(this.map.get(k)):null;}
  async put(k,v){this.writes.push(k);this.map.set(k,String(v));}
}
class SqliteStorage{
  constructor(db=new DatabaseSync(':memory:')){
    this.db=db;
    this.sql={exec:(q,...params)=>{
      if(this.fail&&q.includes(this.fail)){this.fail=null;throw Error('injected SQL failure');}
      const stmt=db.prepare(q);
      if(/^SELECT/i.test(q.trim()))return{toArray:()=>stmt.all(...params),[Symbol.iterator]:()=>stmt.iterate(...params)};
      stmt.run(...params);return{toArray:()=>[]};
    }};
  }
  transactionSync(fn){
    this.db.exec('BEGIN IMMEDIATE');
    try{const result=fn();this.db.exec('COMMIT');return result;}
    catch(error){this.db.exec('ROLLBACK');throw error;}
  }
  async sync(){if(this.syncGate)await this.syncGate;}
}
const store=new SqliteStorage();
let worker=new MemberActivityStore({storage:store});
const env={SESSION_SECRET:'fixture-only-secret',TRADES:new KV(),DAILY_ORDERS:new KV(),
  ACTIVITY_STORE:{idFromName:name=>{assert.equal(name,MARKET_OBJECT_NAME);return name;},get:id=>({
    fetch:(url,options)=>worker.fetch(new Request(url,options)),
  })}};
const now=Date.now();
const recentAt=new Date(now-1000).toISOString(),staleAt=new Date(now-60*86400000).toISOString();
const snap=(id,t=recentAt,supply=2000,system='Fixture System',extra={})=>({
  marketId:String(id),systemName:system,stationName:'Fixture '+id,stationType:'Coriolis Starport',
  maxLandingPadSize:3,starPos:[0,0,0],observedAt:t,commodities:[
    {name:'Gold',buyPrice:10,sellPrice:5,supply,demand:0},
    {name:'Silver',buyPrice:100,sellPrice:200,supply:0,demand:6000},
  ],...extra,
});
await recordScoutMarketSnapshot(env,snap(1001,staleAt,10));
await recordScoutMarketSnapshot(env,snap(1003,staleAt,20,'Other Legacy System',{starPos:[800,0,0]}));
const originalKV=env.TRADES.map.get(LEGACY_SCOUT_MARKETS_KEY);
const originalRows=await readLegacyScoutMarkets(env);
const manifest=await legacyMarketManifest(originalRows);
const sha256=await marketFingerprint(manifest);
const admin=await createSession(env,{id:'1',username:'Admin'},{access:'site_admin',membershipVerified:true});
const member=await createSession(env,{id:'2',username:'Member'},{access:'member',membershipVerified:true});
const adminRequest=(action=null,session=admin,hash=sha256,origin='https://example.test')=>new Request('https://example.test/api/operations/scout-market-migration',{
  ...(action?{method:'POST',body:JSON.stringify({action,sha256:hash})}:{}),
  headers:{'Cookie':SESSION_COOKIE+'='+session,'Origin':origin,'X-Mongrels-Request':'mongrel-market-migration','Content-Type':'application/json'}
});
assert.equal((await onRequestGet({request:adminRequest(null,member),env})).status,403);
assert.equal((await onRequestPost({request:adminRequest('migrate'),env})).status,409);
env.SCOUT_MARKET_STORE_MODE='durable';
await assert.rejects(recordScoutMarketSnapshot(env,snap(1001)),/scout_market_store_409/);
await assert.rejects(readScoutMarketStations(env),/scout_market_store_409/);
env.SCOUT_MARKET_STORE_MODE='freeze';
assert.equal((await recordScoutMarketSnapshot(env,snap(1001))).error,'scout_market_storage_readonly');
assert.equal((await readScoutMarketStations(env)).length,2);
assert.equal((await onRequestPost({request:adminRequest('migrate',admin,sha256,'https://bad.test'),env})).status,403);
assert.equal((await onRequestPost({request:adminRequest('migrate',admin,'0'.repeat(64)),env})).status,409);
assert.equal((await (await onRequestGet({request:adminRequest(),env})).json()).store.ready,false);
// Interrupted seed, exact replay, wrong manifest and staging rollback.
await marketStoreCall(env,'seed',{markets:[originalRows[0]]});
await assert.rejects(marketStoreCall(env,'finalize',{manifest}),/409/);
await marketStoreCall(env,'reset-staging');
assert.equal((await marketStoreCall(env,'status')).count,0);
await marketStoreCall(env,'seed',{markets:[originalRows[0]]});
await marketStoreCall(env,'seed',{markets:[originalRows[0]]});
const migration=await (await onRequestPost({request:adminRequest('migrate'),env})).json();
assert.deepEqual(migration,{ok:true,ready:true,count:2,sha256});
assert.equal((await marketStoreCall(env,'status')).seedSha256,sha256);
assert.equal((await (await onRequestPost({request:adminRequest('migrate'),env})).json()).count,2);
env.SCOUT_MARKET_STORE_MODE='durable-readonly';
const all=await marketStoreCall(env,'read');
assert.deepEqual(await legacyMarketManifest(all.markets),manifest);
assert.equal((await recordScoutMarketSnapshot(env,snap(1001))).error,'scout_market_storage_readonly');
assert.equal(env.TRADES.map.get(LEGACY_SCOUT_MARKETS_KEY),originalKV);

// Actual authorized HTTP endpoint, independent commanders, and real SQLite.
env.SCOUT_MARKET_STORE_MODE='durable';
const tokens={};
for(const i of [1,2]){
  const token='mscout_fixture_'+i;
  tokens['fixture'+i]={id:'fixture'+i,hash:[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(token)))].map(x=>x.toString(16).padStart(2,'0')).join(''),
    label:'Fixture '+i,ownerId:String(i),ownerCommander:'Fixture CMDR '+i,scope:'trusted'};
}
await env.DAILY_ORDERS.put('wolf-bgs-scout-tokens-v1',JSON.stringify({version:2,tokens}));
async function report(row,i=1){
  const response=await ingest({env,request:new Request('https://example.test/api/operations/scout-ingest',{
    method:'POST',headers:{Authorization:'Bearer mscout_fixture_'+i,'Content-Type':'application/json'},
    body:JSON.stringify({...row,event:'Market',timestamp:row.observedAt}),
  })});
  return {status:response.status,body:await response.json()};
}
const receipts=await Promise.all([report(snap(1001),1),report(snap(1002,recentAt,2000,'Fixture System', {
  commodities:[{name:'Gold',buyPrice:150,sellPrice:200,supply:0,demand:6000},{name:'Silver',buyPrice:10,sellPrice:5,supply:2000,demand:0}],
}),2)]);
assert.ok(receipts.every(x=>x.status===200&&x.body.stored===true),JSON.stringify(receipts));
assert.equal((await marketStoreCall(env,'status')).count,3);
await assert.rejects(marketStoreCall(env,'reset-staging'),/409/);
assert.equal((await report(snap(1001,staleAt,1),2)).body.stored,false);
assert.equal((await report(snap(1001,recentAt,1),2)).body.stored,false);
assert.equal((await report(snap(1001),3)).status,401);
const newest=new Date(now).toISOString(),older=new Date(now-500).toISOString();
await Promise.all([report(snap(1001,newest,2222)),report(snap(1001,older,1),2)]);
assert.equal((await readScoutMarketStations(env)).find(x=>x.marketId==='1001').market[0].supply,2222);
// Fail between the row insert and metadata update: no half-commit.
store.fail='SET count=count+1';
assert.equal((await report(snap(1004))).status,503);
assert.equal((await marketStoreCall(env,'status')).count,3);
assert.equal((await readScoutMarketStations(env)).some(x=>x.marketId==='1004'),false);
assert.equal((await report(snap(1004))).body.stored,true);
// ACK cannot leave before storage sync completes.
let release;store.syncGate=new Promise(r=>{release=r;});
let ack=false;
const pending=report(snap(1005)).then(x=>{ack=true;return x;});
await new Promise(r=>setTimeout(r,15));assert.equal(ack,false);release();store.syncGate=null;
assert.equal((await pending).body.stored,true);
// Restart using actual on-disk SQL state across new storage and Worker wrappers.
worker=new MemberActivityStore({storage:new SqliteStorage(store.db)});
assert.equal((await marketStoreCall(env,'status')).count,5);
assert.equal(env.TRADES.map.get(LEGACY_SCOUT_MARKETS_KEY),originalKV);

// More than 300 observations across other systems cannot evict the home data.
await Promise.all(Array.from({length:330},(_,i)=>recordScoutMarketSnapshot(env,snap(2000+i,recentAt,50,'Distant System '+i,{starPos:[700+i,0,0]}))));
assert.equal((await marketStoreCall(env,'status')).count,335);
assert.equal((await marketStoreCall(env,'read')).partial,true);
const home=await readScoutMarketStations(env,marketReadSelection({referenceSystem:'Fixture System',radiusLy:20}));
assert.deepEqual(home.map(x=>x.marketId).sort(),['1001','1002','1004','1005']);
assert.equal(home.partial,false);
const selected=await readScoutMarketStations(env,marketReadSelection({referenceSystem:'Different System',candidates:[{marketId:'1003'}]}));
assert.equal(selected[0].marketId,'1003');
const many=await marketStoreCall(env,'read',{selection:{systems:['fixture system'],marketIds:Array.from({length:200},(_,i)=>String(2000+i)),radiusLy:0}});
assert.equal(many.markets.length,204,'exact ID queries must work above SQLite bound parameter limit');
const community=[
  {market_id:1001,name:'Fixture 1001',system_name:'Fixture System',type:'Coriolis Starport',large_pads:1,distance:0,market_updated_at:staleAt,market:[
    {commodity:'Gold',buy_price:150,sell_price:5,supply:1,demand:0},{commodity:'Silver',buy_price:100,sell_price:200,supply:0,demand:5}]},
  {market_id:1002,name:'Fixture 1002',system_name:'Fixture System',type:'Coriolis Starport',large_pads:1,distance:0,market_updated_at:staleAt,market:[
    {commodity:'Gold',buy_price:150,sell_price:200,supply:0,demand:1},{commodity:'Silver',buy_price:10,sell_price:5,supply:1,demand:0}]},
];
const fetchImpl=async url=>String(url).includes('spansh.co.uk')?
  new Response(JSON.stringify({count:community.length,results:community})):new Response('[]');
const routes=await searchTradeLoops(env,{startSystem:'Fixture System',scope:'same',cargoCapacity:1234,minPad:3},{fetchImpl});
assert.ok(routes.results.length);
const leg=routes.results.flatMap(x=>x.legs).find(x=>x.sourceStation==='Fixture 1001'&&x.destinationStation==='Fixture 1002');
assert.equal(leg?.sourceObservedAt,newest);assert.equal(leg?.quantity,1234);
assert.equal(leg?.sourceMarketSource,'Mongrel Scout');
const market=await searchTradeMarkets(env,{referenceSystem:'Fixture System',commodity:'Gold',direction:'buy',radiusLy:20,minVolume:1234},{fetchImpl});
assert.equal(market.results.find(x=>x.marketId==='1001').supply,2222);
// The home coordinates may only be available from Ardent. Spansh has no
// record of the remote Scout market. A commodity row must never be mistaken
// for a station timestamp, or its array index for the current time.
const remoteOrigin='Relay Origin',remoteSystem='Relay Destination';
const nearby=await recordScoutMarketSnapshot(env,snap(1901,recentAt,2000,remoteSystem,{starPos:[103,204,300]}));
assert.equal(nearby.stored,true);
const remoteQuery={startSystem:remoteOrigin,scope:'radius',radiusLy:5,cargoCapacity:1234,minPad:3};
const originOrders=['Gold','Silver'].map((commodityName,i)=>({
  marketId:1900,systemName:remoteOrigin,stationName:'Origin Port',stationType:'Coriolis',
  maxLandingPadSize:'L',systemX:100,systemY:200,systemZ:300,commodityName,
  buyPrice:i?10:150,sellPrice:i?5:200,stock:i?2000:0,demand:i?0:6000,updatedAt:recentAt,
}));
const radiusSearch=(origin=originOrders,spansh=[],destination=[],options={})=>searchTradeLoops(env,
  {...remoteQuery,...options},{fetchImpl:async url=>{
    if(String(url).includes('spansh.co.uk'))return spansh.length?Response.json({count:spansh.length,results:spansh}):new Response(null,{status:503});
    return Response.json(decodeURIComponent(url).includes(remoteOrigin)?origin:destination);
  }});
const fromArdent=await radiusSearch();
assert.equal(fromArdent.results.length,1,'use the Ardent reference to find an in-range Scout market during a Spansh outage');
assert.match(fromArdent.warning,/Spansh unavailable/);
assert.match(fromArdent.warning,/Mongrel Scout supplied market data for 1 station\./);
assert.equal(fromArdent.results[0].totalDistanceLy,10);
assert.equal(fromArdent.results[0].loopProfit,2*190*1234);
assert.equal(fromArdent.results[0].legs[0].sourceMarketSource,'Ardent Insight');
assert.equal(fromArdent.results[0].legs[0].destinationMarketSource,'Mongrel Scout');
assert.equal((await radiusSearch(originOrders,[],[],{radiusLy:4})).results.length,0);
assert.equal((await radiusSearch(originOrders.map(x=>({...x,systemZ:null})))).results.length,0);
await assert.rejects(radiusSearch(originOrders.map(x=>({...x,updatedAt:new Date(now+600000).toISOString()}))),/loop_source_http_503/);
assert.equal((await radiusSearch([originOrders[0],{...originOrders[1],systemZ:301}])).results.length,0);

// A second Scout market has no coordinates. Only this exact station's
// Ardent metadata can place it. The newer Scout observation wins against
// old prices without inventing a position for another carrier or port.
assert.equal((await recordScoutMarketSnapshot(env,snap(1902,recentAt,2000,remoteSystem,{starPos:null}))).stored,true);
const marker=[{market_id:1903,name:'Marker',system_name:remoteSystem,type:'Outpost',distance:5,
  market_updated_at:recentAt,market:[{commodity:'Tea',buy_price:0,sell_price:0,supply:0,demand:0}]}];
const destinationOrders=originOrders.map((row,i)=>({...row,marketId:1902,stationName:'Fixture 1902',
  systemName:remoteSystem,systemX:103,systemY:204,buyPrice:i?100:120,sellPrice:i?110:5,
  stock:i?0:20,demand:i?30:0,updatedAt:staleAt}));
const destinationRoute=async rows=>(await radiusSearch(originOrders,marker,rows)).results.find(
  route=>route.legs[0].destinationMarketId==='1902');
const exactRemote=await destinationRoute(destinationOrders);
assert.equal(exactRemote?.legs[0].destinationMarketSource,'Mongrel Scout');
assert.equal(exactRemote.legs[0].destinationObservedAt,recentAt);
assert.equal(exactRemote.legs[0].quantity,1234);
assert.equal(exactRemote.legs[1].buyPrice,10);
for(const mismatch of [{stationName:'Another port'},{systemX:130},{systemY:null},{stationType:'Fleet Carrier'}]){
  const wrong=await destinationRoute(destinationOrders.map(row=>({...row,...mismatch})));
  assert.notEqual(wrong?.legs[0].destinationMarketSource,'Mongrel Scout');
}
const zero=destinationOrders.map(row=>({...row,updatedAt:newest,demand:0}));
assert.equal(await destinationRoute(zero),undefined,'newer explicit zero retires the route');
console.log('Ardent-only reference, durable Scout radius, exact station, fresh zeros and 1,234 t fallback passed.');
// Store outage explicitly degrades community read, rejects write, never writes legacy.
const binding=env.ACTIVITY_STORE;delete env.ACTIVITY_STORE;
assert.equal((await report(snap(1001))).status,503);
const degraded=await searchTradeLoops(env,{startSystem:'Fixture System',scope:'same',cargoCapacity:1234},{fetchImpl});
assert.match(degraded.warning,/Direct Scout market storage could not be checked/);
assert.equal(env.TRADES.map.get(LEGACY_SCOUT_MARKETS_KEY),originalKV);
env.ACTIVITY_STORE=binding;
// Capacity protection: no silent eviction or false successful receipt.
store.db.exec('UPDATE scout_market_meta SET count='+MARKET_CAPACITY+' WHERE id=1');
const full=await report(snap(1999));
assert.equal(full.status,503);assert.equal(full.body.error,'scout_market_capacity_reached');
assert.equal((await report(snap(1001,new Date(now+500).toISOString(),2345))).body.stored,true);
assert.equal(env.TRADES.map.get(LEGACY_SCOUT_MARKETS_KEY),originalKV);
console.log('Transactional market storage: authenticated migration, exact fingerprints, concurrency, SQL rollback, acknowledgment gating, restart, scoped reads, 300+ retained stations, real route refresh, capacity and outage passed.');

// Exercise the docking path through the same durable storage qualification.
await import('./test-dock-markets.mjs');
