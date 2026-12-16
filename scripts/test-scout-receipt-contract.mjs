// C4: actual Python encoder/classifier <-> actual Pages receivers, inert KV.
// No network, live credentials, payment, or production storage.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createHash,webcrypto} from 'node:crypto';
import {onRequestPost as activityPost} from '../functions/api/operations/scout-activity.js';
import {onRequestPost as missionPost,onRequestGet as missionGet} from '../functions/api/operations/scout-mission-sync.js';
import {getEvents} from '../lib/frontier.js';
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
const env={DAILY_ORDERS:{
  async get(key,{type}={}){const value=kv.get(key);return value===undefined?null:type==='json'?JSON.parse(value):value;},
  async put(key,value){kv.set(key,String(value));}
}};
const now=Date.now(),ts=new Date(now-2000).toISOString();
const base={timestamp:ts,system,systemAddress:'123',station:'Synthetic Port',stationType:'Coriolis',stationFaction:faction};
async function roundtrip(kind,payload,{auth=token}={}){
  const encoded=prepare(kind,payload);
  const mission=encoded.route==='mission_sync';
  assert.equal(encoded.route,mission?'mission_sync':'activity');
  const request=new Request('https://example.invalid/api/operations/'+(mission?'scout-mission-sync':'scout-activity'),{
    method:'POST',headers:{Authorization:'Bearer '+auth,'Content-Type':'application/json'},body:JSON.stringify(encoded.body)});
  const response=await (mission?missionPost:activityPost)({request,env});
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
assert.equal(excluded.decision.reason,'activity_excluded');
assert.equal(excluded.decision.outcome,'review');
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
