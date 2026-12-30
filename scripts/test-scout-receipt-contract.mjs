// C4: actual Python encoder/classifier <-> actual Pages receivers, inert KV.
// No network, live credentials, payment, or production storage.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createHash,webcrypto} from 'node:crypto';
import {onRequestPost as activityPost} from '../functions/api/operations/scout-activity.js';
import {onRequestPost as missionPost,onRequestGet as missionGet} from '../functions/api/operations/scout-mission-sync.js';
import {getEvents} from '../lib/frontier.js';
import {onRequestPost as ingestPost} from '../functions/api/operations/scout-ingest.js';
import {searchTradeLoops} from '../lib/trade-loop-finder.js';
import {matchVerifiedActivity} from '../lib/order-activity.js';
import {buildRewardPreview} from '../lib/reward-rules.js';
if(!globalThis.crypto)globalThis.crypto=webcrypto;
const python=process.platform==='win32'?'python':'python3';
function py(source,input){
  return JSON.parse(execFileSync(python,['-c',
    "import sys,json; sys.path.insert(0,'standalone/scout'); from report_delivery import prepare,classify; "+source],
    {input:JSON.stringify(input),encoding:'utf8'}));
}
function prepare(kind,payload){
  return py("x=json.load(sys.stdin); route,body=prepare(x['kind'],x['payload']); print(json.dumps({'route':route,'body':json.loads(body)}))",{kind,payload});
}
function classify(kind,payload,status,body){
  return py("x=json.load(sys.stdin); d=classify(x['kind'],x['payload'],x['status'],json.dumps(x['body']).encode()); print(json.dumps({'outcome':d.outcome,'reason':d.reason}))",{kind,payload,status,body});
}
const owner='synthetic-owner',commander='pilot',token='mscout_inert_c4',system='Diaba',faction='Synthetic Faction';
const kv=new Map([['wolf-bgs-scout-tokens-v1',JSON.stringify({tokens:{test:{
  id:'test',hash:createHash('sha256').update(token).digest('hex'),ownerId:owner,
  ownerCommander:commander,scope:'trusted',allowedSystems:[]}}})]]);
const marketKV=new Map();
const env={DAILY_ORDERS:{
  async get(key,{type}={}){const value=kv.get(key);return value===undefined?null:type==='json'?JSON.parse(value):value;},
  async put(key,value){kv.set(key,String(value));}
},TRADES:{
  async get(key,{type}={}){const value=marketKV.get(key);return value===undefined?null:type==='json'?JSON.parse(value):value;},
  async put(key,value){marketKV.set(key,String(value));}
}};
const now=Date.now(),ts=new Date(now-2000).toISOString();
const base={timestamp:ts,system,systemAddress:'123',station:'Synthetic Port',stationType:'Coriolis',stationFaction:faction};
async function roundtrip(kind,payload,{auth=token}={}){
  const encoded=prepare(kind,payload);
  const mission=encoded.route==='mission_sync',snapshot=encoded.route==='snapshot';
  assert.ok(['mission_sync','snapshot','activity'].includes(encoded.route));
  const request=new Request('https://example.invalid/api/operations/'+(mission?'scout-mission-sync':snapshot?'scout-ingest':'scout-activity'),{
    method:'POST',headers:{Authorization:'Bearer '+auth,'Content-Type':'application/json'},body:JSON.stringify(encoded.body)});
  const response=await (mission?missionPost:snapshot?ingestPost:activityPost)({request,env});
  const body=await response.json();
  return {status:response.status,body,decision:classify(kind,payload,response.status,body)};
}
const trade={...base,event:'MarketSell',commodity:'gold',count:100,total:15000000,avgPricePaid:50000,
  sellPrice:150000,tradeSource:'station_market',tradeSourceVerified:true,blackMarket:false,stolenGoods:false,saleOrdinal:1};
const inf={...base,event:'MissionCompleted',missionId:12345,faction,
  missionOrigin:{missionId:'12345',originSystem:system,originSystemAddress:'123',originStation:base.station,sourceFaction:faction},
  factionEffects:[{Faction:faction,Influence:[{SystemAddress:123,Influence:'++++'}]}]};
for(const payload of [trade,inf]){
  const result=await roundtrip('activity',payload);
  assert.equal(result.status,200);
  assert.deepEqual(result.decision,{outcome:'simulated',reason:'activity_normalized'});
  assert.equal(result.body.added,1);
  const replay=await roundtrip('activity',payload);
  assert.equal(replay.body.added,0);
  assert.equal(replay.decision.reason,'activity_normalized');
}
const excluded=await roundtrip('activity',{...base,event:'RedeemVoucher',timestamp:new Date(now-1000).toISOString(),
  stationType:'FleetCarrier',stationFaction:'FleetCarrier',voucherType:'bounty',amount:8000000,faction});
assert.equal(excluded.decision.reason,'activity_excluded_no_reward');
assert.equal(excluded.decision.outcome,'simulated');
assert.equal(excluded.body.excluded,1);
const mined=await roundtrip('activity',{...trade,tradeSource:'mined',timestamp:new Date(now-500).toISOString()});
assert.equal(mined.decision.reason,'activity_rejected');
const unauthorized=await roundtrip('activity',trade,{auth:'mscout_inert_wrong'});
assert.equal(unauthorized.status,401);
assert.equal(unauthorized.decision.reason,'authorization_rejected');
const events=await getEvents(env,owner);
assert.equal(events.length,2);
const workCycle={cycleId:'c4-test',cycleStartedAt:new Date(now-3600000).toISOString(),cycleEndsAt:new Date(now+3600000).toISOString()};
const orders=['trade','inf'].map(type=>({id:type,task:type,system,faction,status:'active',
  createdAt:workCycle.cycleStartedAt,reporting:{type,target:type==='trade'?10:25},workCycle}));
const totals=matchVerifiedActivity(events,{orders}).orderTotals;
const rewards=Object.fromEntries(buildRewardPreview(totals).map(row=>[row.type,row]));
assert.equal(rewards.trade.contribution,10);
assert.equal(rewards.trade.entitlementMillions,10);
assert.equal(rewards.inf.contribution,4);
assert.equal(rewards.inf.entitlementMillions,4);
// Actual mission receiver, then check the terminal record cannot resurrect.
const mission=py("from mission_observation import normalize_requirement; print(json.dumps(normalize_requirement(json.load(sys.stdin))))",{missionId:321,name:'Mission_Collect',localisedName:'Collect Cargo',commodity:'gold',
  commodityName:'Gold',faction,count:100,delivered:0,wing:false,destinationSystem:system,
  destinationStation:base.station,acceptedAt:ts,updatedAt:ts});
assert.ok(mission,'Synthetic mission must satisfy the actual Scout requirement normalizer');
const upsert={timestamp:ts,commander,operation:{kind:'upsert',missionId:321,occurredAt:ts,mission}};
const created=await roundtrip('mission_sync',upsert);
assert.equal(created.decision.reason,'mission_operation_accepted');
const closedAt=new Date(now-1000).toISOString();
const closed=await roundtrip('mission_sync',{timestamp:closedAt,commander,operation:{kind:'closed',missionId:321,occurredAt:closedAt}});
assert.equal(closed.decision.reason,'mission_operation_accepted');
assert.equal((await roundtrip('mission_sync',upsert)).body.changed,false);
const view=await missionGet({request:new Request('https://example.invalid/api/operations/scout-mission-sync?commander='+commander,
  {headers:{Authorization:'Bearer '+token}}),env});
assert.equal(view.status,200);
assert.equal((await view.json()).missions.length,0);
assert.equal((await getEvents(env,owner)).length,2,'Mission cargo sync must not create reward activities');
console.log('C4 actual Python report codec / website receiver / receipt / order reward units, replay and exclusions passed');


// Actual journal shape -> Python transport codec -> authenticated website
// ingest -> exact receipt classifier -> direct store -> loop optimization.
// All station names, IDs and market quotes are synthetic.
const settlement="Synthetic Research Settlement";
const dock={timestamp:ts,event:"Docked",StarSystem:system,SystemAddress:123,
  StationName:settlement,StationType:"OnFootSettlement",MarketID:10001,LandingPads:{Large:1}};
const marketEvent={timestamp:ts,event:"Market",StarSystem:system,StationName:settlement,
  StationType:"Odyssey Settlement",MarketID:10001};
const marketRows=[
  {Name:"$Gold_Name;",Name_Localised:"Gold",MeanPrice:100,BuyPrice:10,SellPrice:5,Stock:2000,Demand:0},
  {Name:"$Silver_Name;",Name_Localised:"Silver",MeanPrice:100,BuyPrice:100,SellPrice:200,Stock:0,Demand:6000}
];
const marketPayload=py("from snapshot_contract import SnapshotPreview; x=json.load(sys.stdin); p=SnapshotPreview(); p.observe('pilot',x['dock']); p.observe('pilot',x['market']); p.resolve_market(dict(x['market'],Items=x['rows'])); print(json.dumps(p.latest['market']))",{dock,market:marketEvent,rows:marketRows});
const staleAt=new Date(now-60*86400000).toISOString();
const externalStations=[
  {market_id:10001,name:settlement,system_name:system,type:"Settlement",large_pads:1,distance:0,market_updated_at:staleAt,
   market:[{commodity:"Gold",buy_price:150,sell_price:5,supply:1,demand:0},{commodity:"Silver",buy_price:100,sell_price:200,supply:0,demand:5}]},
  {market_id:10002,name:"Synthetic Orbital",system_name:system,type:"Coriolis Starport",large_pads:1,distance:0,market_updated_at:ts,
   market:[{commodity:"Gold",buy_price:150,sell_price:200,supply:0,demand:6000},{commodity:"Silver",buy_price:10,sell_price:5,supply:2000,demand:0}]}
];
const query={startSystem:system,scope:"same",cargoCapacity:1234,minPad:3};
const fetchImpl=async url=>String(url).includes("spansh.co.uk")?
  new Response(JSON.stringify({count:externalStations.length,results:externalStations})):new Response("[]");
assert.equal((await searchTradeLoops(env,query,{fetchImpl})).results[0].needsScouting,true);
const acceptedMarket=await roundtrip('market',marketPayload);
assert.equal(acceptedMarket.status,200);
assert.deepEqual(acceptedMarket.decision,{outcome:"simulated",reason:"snapshot_stored"});
assert.equal(acceptedMarket.body.commodityCount,2);
assert.equal(acceptedMarket.body.marketId,"10001");
assert.equal(acceptedMarket.body.updatedAt,ts);
const unauthorizedMarket=await roundtrip('market',marketPayload,{auth:"mscout_inert_wrong"});
assert.equal(unauthorizedMarket.status,401);
assert.equal(unauthorizedMarket.decision.reason,"authorization_rejected");
const replayMarket=await roundtrip('market',marketPayload);
assert.equal(replayMarket.decision.reason,"snapshot_accepted_not_stored");
const olderMarket=await roundtrip('market',{...marketPayload,timestamp:staleAt});
assert.equal(olderMarket.decision.reason,"snapshot_accepted_not_stored");
const refreshed=await searchTradeLoops(env,query,{fetchImpl});
assert.equal(refreshed.scoutMarketUpdates[0].stationName,settlement);
assert.equal(refreshed.scoutMarketUpdates[0].observedAt,ts);
assert.equal(refreshed.results[0].needsScouting,false);
assert.equal(refreshed.results[0].bulkDemandQualified,true);
const leg=refreshed.results[0].legs.find(x=>x.sourceStation===settlement);
assert.equal(leg.sourceMarketSource,"Mongrel Scout");
assert.equal(leg.sourceObservedAt,ts);
assert.equal(leg.quantity,1234);
assert.equal(leg.buyPrice,10);
assert.equal((await getEvents(env,owner)).length,2,"Market reports and excluded receipts cannot create reward activity");
console.log("Actual authenticated direct market endpoint / receipt / stale loop refresh / no reward side-effect passed");
