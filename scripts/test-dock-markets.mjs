import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {createSession,SESSION_COOKIE} from '../lib/auth.js';
import {finishFrontierFlow,getAccount,ensureAccessToken} from '../lib/frontier.js';
import {dockMarketStatus,dockCommodities} from '../lib/dock-markets.js';
import {publicDockPayload,eddnDockContext} from '../lib/eddn-dock-market.js';
import {saveInventory} from '../lib/station-stock.js';
import {onRequestGet as searchStock} from '../functions/api/frontier/station-stock.js';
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
    async all(){return {results:statement.all(...args)};},async run(){return {meta:statement.run(...args)};}};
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
const oldFetch=globalThis.fetch,oldTime=Date.now,oldTimeout=globalThis.setTimeout;
let now=oldTime();
Date.now=()=>now;
// Simulate just the recovery delay. Network timeouts retain real timers.
let retryWaits=0,onRetry=null,retryError;
globalThis.setTimeout=(fn,delay,...args)=>delay===2500?oldTimeout(async()=>{
  retryWaits++;now+=delay;
  try{await onRetry?.();}catch(error){retryError=error;}
  fn(...args);
},0):oldTimeout(fn,delay,...args);
const stamp=(offset=0)=>new Date(now+offset).toISOString();
const profile={commander:{id:57,name:cmdr,docked:true,balance:12345678},lastSystem:{name:system},
  lastStarport:{name:name+' +',id:9901,services:{commodities:'1'}},ship:{secret:'private'}};
const row={name:'Gold',categoryname:'Metals',stock:'2222',stockBracket:2,buyPrice:10,sellPrice:5,demand:5000,demandBracket:0,meanPrice:20};
const market={id:marketId,commodities:[row,{...row,name:'Silver',stock:1234,stockBracket:0,buyPrice:0,sellPrice:250,demand:6000,demandBracket:3},
  {...row,name:'Drones',categoryname:'NonMarketable'},{...row,name:'Private',legality:'prohibited'}]};
let mode='',calls=[],gate=null,renewals=0,publicCalls=[],gatewayStatus=200;
globalThis.fetch=async (url,init)=>{
  const path=new URL(url).pathname;
  if(new URL(url).host==='eddn.edcd.io:4430'){
    assert.equal(url,'https://eddn.edcd.io:4430/upload/');
    assert.equal(init.method,'POST');assert.equal(init.redirect,'manual');
    assert.equal(init.headers.Authorization,undefined);
    publicCalls.push(JSON.parse(init.body));
    return new Response('',{status:gatewayStatus});
  }
  if(path==='/token'&&init.body.get('grant_type')==='refresh_token'){
    renewals++;
    if(mode==='expired')return Response.json({error:'invalid_grant'},{status:401});
    if(mode==='unlink')await env.DAILY_ORDERS.delete('frontier-account:'+owner);
  }
  if(path==='/token')return Response.json({access_token:'fixture-access',refresh_token:'fixture-refresh',expires_in:14400});
  assert.equal(new URL(url).host,'companion.orerve.net');
  assert.equal(init.headers.Authorization,'Bearer fixture-access');
  calls.push(path);
  const count=calls.filter(p=>p===path).length;
  if(mode==='429')return new Response('',{status:429});
  if(mode==='offline')throw Error('secret should never escape');
  if(path==='/shipyard'){
    if(mode==='yardDown')throw Error('offline');
    const data={id:9901,name,systemName:system,commander:cmdr,shipId:'PRIVATE',balance:222,
      ships:{shipyard_list:{first:{name:'PantherMkII',price:900,sku:'ELITE_V_PANTHER_MKII'},second:{name:'Type8'},third:{name:'Type8'}},
        unavailable_list:[{name:'Cutter'}]},modules:{a:{name:'Int_Hyperdrive_Size5_Class5'},
        b:{name:'Int_Hyperdrive_Overcharge_Size5_Class5',sku:'ELITE_HORIZONS_V_PLANETARY_LANDINGS'},
        c:{name:'Int_Hyperdrive_Size4_Class5',sku:'PRIVATE'},d:{name:'PaintJob'},e:{name:'Int_PlanetApproachSuite'}}};
    if(mode==='wrongYard')data.id=9902;
    if(mode==='otherSystem')data.systemName='Stale';
    if(mode==='staleYard')data.timestamp=stamp(-90000);
    if(mode==='emptyYard'){data.ships={shipyard_list:[]};data.modules=null;}
    if(mode==='partialYard'){data.ships.shipyard_list.first={};delete data.modules.a;}
    if(mode==='fewerShips')delete data.ships.shipyard_list.first;
    if(mode==='revokeStock')await preference(false);
    return Response.json(data,{headers:{Date:new Date(now).toUTCString()}});
  }
  const data=structuredClone(path==='/profile'?profile:market);
  if(path==='/profile'){
    if(mode==='pilot')data.commander.id=24;
    if((mode==='profileLagOnce'||mode==='twoStale')&&count===1)data.lastStarport.name='Previous port';
    if(mode==='system')data.lastSystem.name='Other';
    if(mode==='undocked')data.commander.docked=false;
    if(mode==='station')data.lastStarport.name='Other';
    if(mode==='service')data.lastStarport.services={};
    if(mode==='noServices')data.lastStarport.services={commodities:true};
  }else{
    assert.equal(path,'/market');
    if(mode==='mismatch')data.id=9902;
    if(mode==='empty')data.commodities=[];
    if(mode==='partial')delete data.commodities[0].stock;
    if(mode==='future')data.timestamp=stamp(60000);
    if(mode==='twoStale'||(['marketStaleOnce','retryRevoked','retryExpired'].includes(mode)&&count===1))data.timestamp=stamp(-20000);
    if(mode==='revoke')await setToken(null);
    if(mode==='disabled')await toggleFor(false);
    if(mode==='revokePublic')await preference(false,'public');
    if(mode==='badPublic')delete data.commodities[0].sellPrice;
    if(mode==='marketSystem')data.lastSystem={name:'Other'};
    if(gate)await gate();
  }
  return Response.json(data,{headers:{Date:new Date(now-(mode==='old'?200000:0)).toUTCString(),
    ...(mode==='marketCachedOnce'&&path==='/market'&&count===1?{Age:'5'}:{})}});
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
  now+=61000;mode=test;calls=[];const waits=retryWaits;await dock();await finish();
  assert.equal(retryWaits-waits,['old','station','system','undocked'].includes(test)?1:0,test);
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
// A price opt-in never enables inventories. Equipment can also run by itself.
const equipmentStatus=()=>dockMarketStatus(env,owner,account,'equipment');
const preference=(on,service='equipment',at=account.authorizedAt)=>toggle({env,
  request:new Request(site+'/api/frontier/dock-markets',{method:'POST',headers:{Cookie:SESSION_COOKIE+'='+session,
    Origin:site,'Content-Type':'application/json','X-Mongrels-Request':'mongrel-frontier'},
    body:JSON.stringify({enabled:on,service,authorizedAt:at})})});
async function stock(query,authenticated=true,expected=200){
  const res=await searchStock({env,request:new Request(site+'/api/frontier/station-stock?'+new URLSearchParams(query),
    {headers:authenticated?{Cookie:SESSION_COOKIE+'='+session}:{}})});
  assert.equal(res.status,expected);
  assert.match(res.headers.get('Cache-Control'),/no-store/);
  return res.json();
}
const ship={kind:'ships',item:'panthermkii'};
const moduleQuery={kind:'modules',item:'int_hyperdrive_size5_class5'};
const checkStock=async query=>(await stock(query)).stations;
assert.equal((await equipmentStatus()).enabled,false);
await stock(ship,false,401);
await stock({kind:'ships',item:'__proto__'},true,400);
await stock({kind:'modules',item:'%_'},true,400);
assert.deepEqual(await checkStock(ship),[]);
assert.equal((await preference(true,'other')).status,400);
assert.equal((await preference(true,'equipment','old')).status,409);
assert.equal((await preference(true)).status,200);
assert.equal((await status()).enabled,false);
assert.equal((await equipmentStatus()).enabled,true);
profile.lastStarport.services={shipyard:true,outfitting:'1',commodities:1};
async function visitAgain(test,extra=pad){
  mode=test;now+=61000;calls=[];await dock(extra);await finish();
  return (await equipmentStatus()).last;
}
const firstStock=await visitAgain('');
assert.deepEqual(calls,['/profile','/shipyard']);
assert.equal(firstStock.result,'stored');
assert.equal(firstStock.ships,2);assert.equal(firstStock.modules,2);
assert.equal((await stock(ship)).label,'Panther Clipper Mk II');
assert.equal((await stock(moduleQuery)).label,'5A Frame Shift Drive');
assert.deepEqual(await checkStock({...ship,pad:'3',system:system.toUpperCase()}),
  [{station:name,system,pad:3,observedAt:firstStock.observedAt}]);
assert.equal((await checkStock({...ship,system:'Other'})).length,0);
assert.equal((await checkStock({kind:'ships',item:'cutter'})).length,0);
assert.equal((await checkStock({kind:'modules',item:'int_hyperdrive_size4_class5'})).length,0);
const rawStock=JSON.stringify(sql.prepare('SELECT * FROM scout_station_stock_v1').all());
for(const secret of ['PRIVATE','unavailable_list','secret','fixture-access',cmdr,'owner','commander','shipId','balance','price','sku'])
  assert.ok(!rawStock.includes(secret),secret);
assert.equal((await status()).enabled,false);
await toggleFor(true);now+=61000;calls=[];
await Promise.all([dock(pad),dock(pad)]);await finish();
assert.deepEqual(calls.sort(),['/market','/profile','/shipyard']);
assert.equal((await status()).last.result,'stored');
assert.equal((await equipmentStatus()).last.result,'stored');
assert.equal((await visitAgain('empty')).result,'stored');
assert.equal((await status()).last.result,'invalid_market');
// Already having direct prices must not suppress the independent inventory lookup.
now+=61000;
await recordScoutMarketSnapshot(env,{marketId,systemName:system,stationName:name,stationType:'OdysseySettlement',observedAt:stamp(-1000),
  commodities:[{name:'Gold',supply:2,buyPrice:1,sellPrice:10,demand:0}]});
mode='';calls=[];await dock(pad);await finish();
assert.deepEqual(calls,['/profile','/shipyard']);
assert.equal((await status()).last.result,'already_current');
assert.equal((await equipmentStatus()).last.result,'stored');
const lastGood=await checkStock(ship);
const snapshotClaim=sql.prepare('SELECT * FROM scout_dock_equipment_v1 WHERE owner=?').get(owner);
assert.equal(await saveInventory(d1,{marketId,system,stationName:name},now-90000,'ships',['type8'],snapshotClaim),false);
assert.deepEqual(await checkStock(ship),lastGood);
assert.equal(await saveInventory(d1,{marketId:'9909',system,stationName:'Old'},now-31*86400000,'ships',['panthermkii'],snapshotClaim),true);
assert.deepEqual(await checkStock(ship),lastGood);
assert.equal(sql.prepare("SELECT COUNT(*) AS total FROM scout_station_stock_v1 WHERE market='9909'").get().total,0);
for(const [test,reason] of Object.entries({wrongYard:'identity',staleYard:'stale',emptyYard:'invalid_equipment',
    otherSystem:'identity',noServices:'no_equipment',station:'lag',pilot:'identity',undocked:'lag',yardDown:'frontier'})){
  assert.equal((await visitAgain(test)).result,reason,test);
  assert.deepEqual(await checkStock(ship),lastGood);
  if(test==='noServices')assert.ok(!calls.includes('/shipyard'));
  if(test==='yardDown')assert.equal((await status()).last.result,'stored');
}
const partial=await visitAgain('partialYard');
assert.equal(partial.result,'partial');
assert.equal(partial.ships,null);assert.equal(partial.modules,1);
assert.deepEqual(await checkStock(ship),lastGood);
assert.deepEqual(await checkStock(moduleQuery),[]);
assert.equal((await checkStock({kind:'modules',item:'int_hyperdrive_overcharge_size5_class5'})).length,1);
profile.lastStarport.services={shipyard:1};
const limited=await visitAgain('fewerShips');
assert.equal(limited.result,'stored');assert.equal(limited.modules,null);
assert.equal((await status()).last.result,'no_market');
assert.deepEqual(await checkStock(ship),[]);
assert.equal((await checkStock({kind:'modules',item:'int_hyperdrive_overcharge_size5_class5'})).length,1);
assert.equal((await visitAgain('revokeStock')),null);
assert.equal((await equipmentStatus()).enabled,false);
await assert.rejects(saveInventory(d1,{marketId,system,stationName:name},now,'ships',['panthermkii'],snapshotClaim),/inventory_not_confirmed/);
assert.deepEqual(await checkStock(ship),[]);
assert.equal((await status()).enabled,true);
await preference(true);profile.lastStarport.services={outfitting:true};
assert.equal((await visitAgain('')).modules,2);
assert.deepEqual(await checkStock(ship),[]);
assert.equal((await status()).last.result,'no_market');
profile.lastStarport.services={commodities:'1'};
await toggleFor(false);
console.log('Shipyard and outfitting: independent consent, dual collection, profile reuse, per-service replacement, filtering, privacy and search passed.');
// The Public service is a third account-bound consent. It requires a
// qualified native Scout marker but does not enable either private service.
await preference(false);
mode='';calls=[];now+=61000;
const publicStatus=()=>dockMarketStatus(env,owner,account,'public');
const marker={version:1,horizons:true,odyssey:true};
const marked={eddnDock:marker};
assert.equal((await publicStatus()).enabled,false);
await dock(marked);await finish();assert.deepEqual(calls,[]);assert.equal(publicCalls.length,0);
assert.equal((await preference(true,'public','old')).status,409);
assert.equal((await preference(true,'public')).status,200);
assert.equal((await status()).enabled,false);
assert.equal((await equipmentStatus()).enabled,false);
now+=61000;
await dock();await dock({eddnDock:{...marker,odyssey:"true"}});await dock({eddnDock:{...marker,secret:"PRIVATE"}});
await finish();assert.deepEqual(calls,[]);assert.equal(publicCalls.length,0);
row.statusFlags=['Producer','Producer'];market.economies={a:{name:'Industrial',proportion:1,Private:'PRIVATE'}};
market.prohibited={a:'ImperialSlaves'};
await Promise.all([dock(marked),dock(marked)]);await finish();
assert.deepEqual(calls,['/profile','/market']);assert.equal(publicCalls.length,1);
const firstPublic=publicCalls[0];
assert.equal(firstPublic.$schemaRef,'https://eddn.edcd.io/schemas/commodity/3');
assert.equal(firstPublic.header.gameversion,'CAPI-Live-market');assert.equal(firstPublic.header.gamebuild,'');
assert.match(firstPublic.header.uploaderID,/^[a-f0-9-]{36}$/i);
assert.equal(firstPublic.message.marketId,9901);
assert.equal(firstPublic.message.stationName,name);assert.equal(firstPublic.message.systemName,system);
assert.equal(firstPublic.message.horizons,true);assert.equal(firstPublic.message.odyssey,true);
assert.equal(firstPublic.message.timestamp,new Date(new Date(now).toUTCString()).toISOString());
assert.equal(firstPublic.message.commodities.length,2);
// Do not turn source quantities into our private executable supply/demand.
assert.equal(firstPublic.message.commodities[0].demand,5000);
assert.equal(firstPublic.message.commodities[0].demandBracket,0);
assert.deepEqual(firstPublic.message.commodities[0].statusFlags,['Producer']);
assert.deepEqual(firstPublic.message.economies,[{name:'Industrial',proportion:1}]);
assert.deepEqual(firstPublic.message.prohibited,['imperialslaves']);
assert.equal((await publicStatus()).last.result,'accepted');
for(const secret of [cmdr,'fixture-access','fixture-refresh',owner,'PRIVATE','Private','balance','Drones'])
  assert.ok(!JSON.stringify(firstPublic).includes(secret),secret);
// The shared private market request is still exactly one request on dual opt-in.
await toggleFor(true);now+=61000;calls=[];
await dock(marked);await finish();
assert.deepEqual(calls,['/profile','/market']);assert.equal(publicCalls.length,2);
assert.equal((await status()).last.result,'stored');assert.equal((await publicStatus()).last.result,'accepted');
// A direct panel capture skips the automatic path without claiming public acceptance.
now+=61000;calls=[];
await recordScoutMarketSnapshot(env,{marketId,systemName:system,stationName:name,stationType:'OdysseySettlement',observedAt:stamp(-1000),maxLandingPadSize:3,
  commodities:[{name:'Gold',supply:2,buyPrice:1,sellPrice:10,demand:0}]});
await dock(marked);await finish();assert.deepEqual(calls,[]);assert.equal(publicCalls.length,2);
assert.equal((await publicStatus()).last.result,'direct_market');
await toggleFor(false);
for(const [test,reason] of Object.entries({pilot:'identity',undocked:'lag',station:'lag',system:'lag',
  mismatch:'identity',marketSystem:'identity',old:'stale',future:'stale',badPublic:'invalid_market',empty:'invalid_market',service:'no_market'})){
  mode=test;now+=61000;calls=[];await dock(marked);await finish();
  assert.equal((await publicStatus()).last.result,reason,test);assert.equal(publicCalls.length,2);
}
mode='';gatewayStatus=429;now+=61000;await dock(marked);await finish();
assert.equal((await publicStatus()).last.result,'eddn_rate_limited');assert.equal(publicCalls.length,3);
gatewayStatus=302;now+=61000;await dock(marked);await finish();
assert.equal((await publicStatus()).last.result,'eddn_unavailable');assert.equal(publicCalls.length,4);
gatewayStatus=200;
mode='revokePublic';now+=61000;await dock(marked);await finish();assert.equal((await publicStatus()).enabled,false);assert.equal(publicCalls.length,4);
// Recover lagging/cached reads once, shared by private and public prices.
await preference(true,'public');await toggleFor(true);
for(const [test,expected] of Object.entries({profileLagOnce:['/profile','/profile','/market'],
    marketStaleOnce:['/profile','/market','/market'],marketCachedOnce:['/profile','/market','/market']})){
  mode=test;now+=61000;calls=[];const posts=publicCalls.length,waits=retryWaits;
  await dock(marked);await finish();
  assert.deepEqual(calls,expected,test);assert.equal(retryWaits-waits,1,test);
  assert.equal(publicCalls.length,posts+1,test);
  assert.equal((await status()).last.result,'stored');assert.equal((await publicStatus()).last.result,'accepted');
  assert.equal(publicCalls.at(-1).message.timestamp,new Date(new Date(now).toUTCString()).toISOString());
  assert.equal((await stored()).observedAt,publicCalls.at(-1).message.timestamp);
}
// Revoking only public sharing must not cancel the still-consented private retry.
mode='marketStaleOnce';now+=61000;calls=[];
const beforeWithdrawal=publicCalls.length;
onRetry=()=>preference(false,'public');
await dock(marked);await finish();onRetry=null;assert.ifError(retryError);
assert.deepEqual(calls,['/profile','/market','/market']);
assert.equal(publicCalls.length,beforeWithdrawal);
assert.equal((await status()).last.result,'stored');assert.equal((await publicStatus()).enabled,false);
await preference(true,'public');
mode='twoStale';now+=61000;calls=[];
const posts=publicCalls.length,waits=retryWaits,lastObserved=(await stored()).observedAt;
await dock(marked);await finish();
assert.deepEqual(calls,['/profile','/profile','/market']);assert.equal(retryWaits-waits,1);
assert.equal(publicCalls.length,posts);assert.equal((await stored()).observedAt,lastObserved);
assert.equal((await status()).last.result,'stale');assert.equal((await publicStatus()).last.result,'stale');
mode='retryRevoked';now+=61000;calls=[];
onRetry=async()=>{await preference(false,'public');await toggleFor(false);};
await dock(marked);await finish();onRetry=null;assert.ifError(retryError);
assert.deepEqual(calls,['/profile','/market']);assert.equal(publicCalls.length,posts);
assert.equal((await stored()).observedAt,lastObserved);
assert.equal((await status()).enabled,false);assert.equal((await publicStatus()).enabled,false);
await preference(true,'public');await toggleFor(true);
mode='retryExpired';now+=61000;calls=[];onRetry=()=>{now+=90000;};
await dock(marked);await finish();onRetry=null;
assert.deepEqual(calls,['/profile','/market']);assert.equal(publicCalls.length,posts);
assert.equal((await stored()).observedAt,lastObserved);
assert.equal((await status()).last.result,'stale');assert.equal((await publicStatus()).last.result,'stale');
await toggleFor(false);
console.log('Dock read recovery: lag, stale/cache, one shared retry, renewed consent, deadline and single EDDN submission passed.');
mode='';await preference(true,'public');now+=61000;account=await link();calls=[];
assert.equal((await publicStatus()).enabled,false);
await dock(marked);await finish();assert.deepEqual(calls,[]);
const context=eddnDockContext({version:1,odyssey:false});
assert.deepEqual(context,{odyssey:false});
assert.equal(eddnDockContext({version:1,odyssey:null}),null);
const claim={generation:crypto.randomUUID()};
const payload=publicDockPayload({...visit(),system,stationName:name,eddnDock:{version:1}},market,now,claim);
assert.ok(!('horizons' in payload.message)&&!('odyssey' in payload.message));
console.log('Public EDDN on docking: explicit member and native consent, shared CAPI request, source markers, privacy, gateway receipt and revocation passed.');
mode='';await toggleFor(true);now+=61000;account=await link();calls=[];
assert.equal((await equipmentStatus()).enabled,false);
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
globalThis.fetch=oldFetch;Date.now=oldTime;globalThis.setTimeout=oldTimeout;
console.log('Dock markets: member consent, real Scout ingestion, D1 claims, mocked Frontier, durable SQLite and 1,234 t refresh passed.');
