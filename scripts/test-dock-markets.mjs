import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {createSession,SESSION_COOKIE} from '../lib/auth.js';
import {finishFrontierFlow,getAccount,ensureAccessToken} from '../lib/frontier.js';
import {dockMarketStatus,dockCommodities} from '../lib/dock-markets.js';
import {onRequestPost as toggle} from '../functions/api/frontier/dock-markets.js';
import {onRequestPost as ingest} from '../functions/api/operations/scout-ingest.js';
import {onRequestPost as disconnect} from '../functions/api/frontier/disconnect.js';
import {recordScoutMarketSnapshot,readScoutMarketStations} from '../lib/trade-market.js';
import {searchTradeLoops} from '../lib/trade-loop-finder.js';
import {marketStoreCall} from '../lib/scout-market-storage.js';
import {MemberActivityStore} from '../workers/activity-store/index.js';

class KV{
  map=new Map();
  async get(k){return this.map.has(k)?JSON.parse(this.map.get(k)):null;}
  async put(k,v){this.map.set(k,v);}
  async delete(k){this.map.delete(k);}
}
const sql=new DatabaseSync(':memory:');
const d1={prepare(query){
  const statement=sql.prepare(query);let args=[];
  return {bind(...values){args=values;return this;},async first(){return statement.get(...args)||null;},
    async run(){return {meta:statement.run(...args)};}};
}};
const store=new DatabaseSync(':memory:');
const worker=new MemberActivityStore({storage:{
  sql:{exec(query,...args){
    const st=store.prepare(query);
    if(/^SELECT/i.test(query))return {toArray:()=>st.all(...args),[Symbol.iterator]:()=>st.iterate(...args)};
    st.run(...args);return {toArray:()=>[]};
  }},transactionSync(fn){store.exec('BEGIN');try{const r=fn();store.exec('COMMIT');return r;}
    catch(e){store.exec('ROLLBACK');throw e;}},async sync(){},
}});
const env={DAILY_ORDERS:new KV(),TRADES:new KV(),SCOUT_AUTH_DB:d1,SCOUT_MARKET_STORE_MODE:'durable',
  FRONTIER_CLIENT_ID:'fixture-client',SESSION_SECRET:'fixture-only',
  ACTIVITY_STORE:{idFromName:x=>x,get:()=>({fetch:(url,options)=>worker.fetch(new Request(url,options))})}};
await marketStoreCall(env,'finalize',{manifest:[]});
const owner='5001',site='https://example.test',cmdr='Synthetic Pilot',marketId='9901',system='Fixture System';
const name='Hara Astrophysics Expedition';
const session=await createSession(env,{id:owner},{access:'member',membershipVerified:true});
const token='mscout_fixture_1';
const auth={ownerId:owner,ownerCommander:cmdr,scope:'trusted',id:'test',label:'Pilot',
  hash:Buffer.from(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(token))).toString('hex')};
async function setToken(value){await env.DAILY_ORDERS.put('wolf-bgs-scout-tokens-v1',JSON.stringify({tokens:{test:value}}));}
await setToken(auth);
const oldFetch=globalThis.fetch,oldTime=Date.now;
let now=oldTime();
Date.now=()=>now;
const stamp=(offset=0)=>new Date(now+offset).toISOString();
const profile={commander:{id:57,name:cmdr,docked:true,balance:12345678},lastSystem:{name:system},
  lastStarport:{name:name+' +',id:9901,services:{commodities:'1'}},ship:{secret:'private'}};
const row={name:'Gold',categoryname:'Metals',stock:'2222',stockBracket:2,buyPrice:10,sellPrice:5,demand:5000,demandBracket:0,meanPrice:20};
const market={id:marketId,commodities:[row,{...row,name:'Silver',stock:1234,stockBracket:0,buyPrice:0,sellPrice:250,demand:6000,demandBracket:3},
  {...row,name:'Drones',categoryname:'NonMarketable'},{...row,name:'Private',legality:'prohibited'}]};
let mode='',calls=[],gate=null,renewals=0;
globalThis.fetch=async (url,init)=>{
  const path=new URL(url).pathname;
  if(path==='/token'&&init.body.get('grant_type')==='refresh_token'){
    renewals++;
    if(mode==='expired')return Response.json({error:'invalid_grant'},{status:401});
    if(mode==='unlink')await env.DAILY_ORDERS.delete('frontier-account:'+owner);
  }
  if(path==='/token')return Response.json({access_token:'fixture-access',refresh_token:'fixture-refresh',expires_in:14400});
  assert.equal(new URL(url).host,'companion.orerve.net');
  assert.equal(init.headers.Authorization,'Bearer fixture-access');
  calls.push(path);
  if(mode==='429')return new Response('',{status:429});
  if(mode==='offline')throw Error('secret should never escape');
  const data=structuredClone(path==='/profile'?profile:market);
  if(path==='/profile'){
    if(mode==='pilot')data.commander.id=24;
    if(mode==='system')data.lastSystem.name='Other';
    if(mode==='undocked')data.commander.docked=false;
    if(mode==='station')data.lastStarport.name='Other';
    if(mode==='service')data.lastStarport.services={};
  }else{
    assert.equal(path,'/market');
    if(mode==='mismatch')data.id=9902;
    if(mode==='empty')data.commodities=[];
    if(mode==='partial')delete data.commodities[0].stock;
    if(mode==='future')data.timestamp=stamp(60000);
    if(mode==='revoke')await setToken(null);
    if(mode==='disabled')await toggleFor(false);
    if(gate)await gate();
  }
  return Response.json(data,{headers:{Date:new Date(now-(mode==='old'?200000:0)).toUTCString()}});
};
async function link(){
  await env.DAILY_ORDERS.put('frontier-oauth-flow:flow',JSON.stringify({userId:owner,verifier:'fake'}));
  await finishFrontierFlow(new Request(site),env,{sub:owner},'flow','code');
  return await getAccount(env,owner);
}
let account=await link();calls=[];
const status=()=>dockMarketStatus(env,owner,account);
async function toggleFor(enabled,origin=site,authorizedAt=account.authorizedAt){
  return toggle({env,request:new Request(site+'/api/frontier/dock-markets',{method:'POST',
    headers:{Cookie:SESSION_COOKIE+'='+session,Origin:origin,'Content-Type':'application/json','X-Mongrels-Request':'mongrel-frontier'},
    body:JSON.stringify({enabled,authorizedAt,ownerId:'ignored'})})});
}
const visit=(extra={})=>({kind:'facility_visit',event:'Docked',timestamp:stamp(-10000),
  systemName:system,systemAddress:'560820275507',stationType:'OdysseySettlement',stationName:name,marketId,...extra});
const tasks=[];
async function dock(extra={},expected=200){
  const res=await ingest({env,request:new Request(site+'/api/operations/scout-ingest',{method:'POST',
    headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(visit(extra))}),
    waitUntil(task){tasks.push(task);}});
  assert.equal(res.status,expected);
  const receipt=await res.json();
  assert.ok(!JSON.stringify(receipt).includes('fixture-access'));
  if(expected===200)assert.equal(receipt.kind,'facility_visit');
}
async function finish(){await Promise.all(tasks.splice(0));}
const stored=async()=> (await readScoutMarketStations(env)).find(x=>x.marketId===marketId);
assert.equal((await status()).enabled,false);
await dock();await finish();assert.deepEqual(calls,[]);
assert.equal((await toggleFor(true,'https://other.test')).status,403);
assert.equal((await toggleFor(true,site,'old-link')).status,409);
assert.equal((await toggleFor(true)).status,200);
now+=61000;
await dock({event:'DockingRequested'});await dock({stationType:'FleetCarrier'});await dock({timestamp:stamp(-100000)});
await finish();assert.deepEqual(calls,[]);
await setToken({...auth,scope:'restricted',allowedSystems:['Elsewhere']});await dock({},403);await finish();assert.deepEqual(calls,[]);
await setToken(auth);
const pad={maxLandingPadSize:3,starPos:[4,5,6]};
await Promise.all([dock(pad),dock(pad)]);await finish();
assert.deepEqual(calls,['/profile','/market']);
const first=await stored();
assert.equal(first.observedPadSize,3);
assert.deepEqual([first.systemX,first.systemY,first.systemZ],[4,5,6]);
assert.equal(first.market[1].supply,0);assert.equal(first.market[1].demand,6000);
assert.equal(first.source,'Mongrel Scout · Frontier');assert.equal(first.market.length,2);
assert.equal(first.market[0].supply,2222);assert.equal(first.market[0].demand,0);
assert.equal((await status()).last.result,'stored');
assert.equal(first.observedAt,new Date(new Date(now).toUTCString()).toISOString());
const raw=JSON.stringify((await marketStoreCall(env,'read')).markets);
for(const secret of ['fixture-access','fixture-refresh','balance','Synthetic Pilot','private','Private','Drones'])assert.ok(!raw.includes(secret),secret);
await dock();await finish();assert.equal(calls.length,2);
const older=stamp(-60*86400000);
const community=[
  {market_id:9901,name,system_name:system,type:'Odyssey Settlement',large_pads:1,distance:0,market_updated_at:older,
    market:[{commodity:'Gold',buy_price:250,sell_price:1,supply:1,demand:0}]},
  {market_id:9902,name:'Second',system_name:system,type:'Coriolis Starport',large_pads:1,distance:0,market_updated_at:stamp(-3600000),
    market:[{commodity:'Gold',buy_price:0,sell_price:300,supply:0,demand:6000},{commodity:'Silver',buy_price:10,sell_price:1,supply:2000,demand:0}]}
];
const routes=await searchTradeLoops(env,{startSystem:system,scope:'same',cargoCapacity:1234,minPad:3},
  {fetchImpl:async url=>String(url).includes('spansh.co.uk')?Response.json({count:2,results:community}):Response.json([])});
const leg=routes.results.flatMap(r=>r.legs).find(l=>l.sourceStation===name);
assert.equal(leg?.sourceMarketSource,'Mongrel Scout · Frontier');
assert.equal(leg.quantity,1234);assert.equal(leg.buyPrice,10);assert.equal(leg.sourceObservedAt,first.observedAt);
for(const [test,reason] of Object.entries({old:'stale',future:'stale',pilot:'identity',station:'lag',system:'lag',undocked:'lag',
    service:'no_market',mismatch:'identity',empty:'invalid_market',partial:'invalid_market',offline:'frontier',429:'rate_limited',revoke:'changed'})){
  now+=61000;mode=test;await dock();await finish();
  assert.equal((await status()).last.result,reason,test);
  assert.equal((await stored()).observedAt,first.observedAt);
}
await setToken(auth);mode='';now+=61000;
const newer=stamp(-3000);
gate=()=>recordScoutMarketSnapshot(env,{marketId,systemName:system,stationName:name,stationType:'OdysseySettlement',observedAt:newer,maxLandingPadSize:3,
  commodities:[{name:'Gold',supply:0,buyPrice:12,sellPrice:10,demand:50}]});
await dock();await finish();gate=null;
assert.equal((await status()).last.result,'already_current');assert.equal((await stored()).observedAt,newer);
now+=61000;mode='disabled';await dock();await finish();
assert.equal((await status()).enabled,false);assert.equal((await stored()).observedAt,newer);
mode='';await toggleFor(true);now+=61000;account=await link();calls=[];
assert.equal((await status()).enabled,false);now+=61000;await dock();await finish();assert.deepEqual(calls,[]);
await toggleFor(true);now+=61000;
await env.DAILY_ORDERS.put('frontier-account:'+owner,JSON.stringify({...account,accessExpiresAt:stamp(-1)}));
const expired=await getAccount(env,owner);
await dock();await finish();
assert.deepEqual(calls,['/profile','/market']);assert.equal((await status()).last.result,'stored');
assert.equal(renewals,1);
const fresh=await getAccount(env,owner);
assert.equal(fresh.lastSyncAt,expired.lastSyncAt);
assert.equal((await stored()).observedPadSize,3);
assert.notEqual(fresh.accessToken,expired.accessToken);
await assert.rejects(ensureAccessToken(null,env,owner,expired),/refresh_pending/);
assert.equal(renewals,1);
mode='expired';calls=[];now+=91000;
await env.DAILY_ORDERS.put('frontier-account:'+owner,JSON.stringify({...fresh,accessExpiresAt:stamp(-1)}));
await dock();await finish();assert.deepEqual(calls,[]);assert.equal((await status()).last.result,'access');
assert.equal(renewals,2);
mode='unlink';now+=91000;
await dock();await finish();assert.deepEqual(calls,[]);assert.equal((await status()).last.result,'changed');
assert.equal(await getAccount(env,owner),null);
assert.equal(renewals,3);
const off=await disconnect({env,request:new Request(site+'/api/frontier/disconnect',{method:'POST',
  headers:{Cookie:SESSION_COOKIE+'='+session,Origin:site,'X-Mongrels-Request':'mongrel-frontier'}})});
assert.equal(off.status,200);assert.equal((await status()).enabled,false);
for(const value of [null,false,'',-1,1.5,undefined,Number.MAX_SAFE_INTEGER+1])assert.throws(()=>dockCommodities([{...row,stock:value}]));
assert.throws(()=>dockCommodities([row,row]));
for(const value of [null,undefined,'',4,-1,false])assert.throws(()=>dockCommodities([{...row,demandBracket:value}]));
assert.throws(()=>dockCommodities(Array.from({length:251},(_,i)=>({...row,name:'test'+i}))));
globalThis.fetch=oldFetch;Date.now=oldTime;
console.log('Dock markets: member consent, real Scout ingestion, D1 claims, mocked Frontier, durable SQLite and 1,234 t refresh passed.');
