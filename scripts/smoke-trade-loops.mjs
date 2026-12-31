import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { defaultTradeControl } from '../lib/trade-intelligence.js';
import {
  buildSpanshLoopSnapshotBody,
  evaluateSpecificLoop,
  mergeFreshestMarketStations,
  normalizeLoopSearch,
  optimizeTradeLoops,
} from '../lib/trade-loop-finder.js';

const control=defaultTradeControl();
const defaultLoopQuery=normalizeLoopSearch({startSystem:'Home'},control);
assert.equal(defaultLoopQuery.priority,'standard','routine loop searches should default to the Standard freshness profile');
assert.equal(defaultLoopQuery.freshMinutes,1440,'Standard loop searches should classify data as fresh through 24 hours');
assert.equal(defaultLoopQuery.maxAgeMinutes,null,'Standard loop searches must not hide older potential loops');
assert.equal(defaultLoopQuery.hardFreshnessWindow,false);

const twoQuery=normalizeLoopSearch({
  startSystem:'Home',
  scope:'radius',
  legCount:2,
  radiusLy:50,
  cargoCapacity:100,
  minPad:3,
  carrierMode:'exclude',
  priority:'standard',
  thresholdDropPercent:25,
  limit:10,
},control);
assert.equal(twoQuery.legCount,2);
assert.equal(twoQuery.radiusLy,50);
assert.equal(twoQuery.cargoCapacity,100);
assert.equal(twoQuery.mongrelOnly,false);

const triangleClamped=normalizeLoopSearch({
  startSystem:'Home',
  scope:'radius',
  legCount:3,
  radiusLy:250,
  cargoCapacity:100,
},control);
assert.equal(triangleClamped.radiusLy,100,'cross-system 3-leg searches must stay bounded to 100 ly');

const sameQuery=normalizeLoopSearch({
  startSystem:'Home',
  scope:'same',
  legCount:3,
  radiusLy:500,
  cargoCapacity:100,
},control);
assert.equal(sameQuery.radiusLy,0);

const station=(marketId,stationName,systemName,distanceLy,x,market,stationControllingFaction='Regiment of Imperial Mongrels')=>({
  marketId,stationName,systemName,distanceLy,stationControllingFaction,
  systemX:x,systemY:0,systemZ:0,
  distanceToArrivalLs:500,
  maxLandingPadSize:3,
  carrier:false,
  observedAt:new Date().toISOString(),
  market,
});
const row=(commodity,{buy=0,sell=0,supply=0,demand=0}={})=>({
  commodity,buyPrice:buy,sellPrice:sell,supply,demand,category:'Metals',
});

const A=station('A','Alpha Port','Home',0,0,[
  row('Gold',{buy:100,supply:1000}),
  row('Silver',{sell:200,demand:1000}),
  row('Tritium',{sell:180,demand:1000}),
]);
const B=station('B','Beta Port','Away',20,20,[
  row('Gold',{sell:300,demand:1000}),
  row('Silver',{buy:50,supply:1000}),
  row('Palladium',{buy:60,supply:1000}),
]);
const C=station('C','Gamma Port','Third',30,30,[
  row('Palladium',{sell:260,demand:1000}),
  row('Tritium',{buy:40,supply:1000}),
]);
const A2=station('A2','Home Two','Home',0,0,[
  row('Gold',{sell:180,demand:1000}),
  row('Silver',{buy:70,supply:1000}),
]);
const A3=station('A3','Home Three','Home',0,0,[
  row('Silver',{sell:250,demand:1000}),
  row('Tritium',{buy:30,supply:1000}),
]);

const two=optimizeTradeLoops([A,B,C,A2],twoQuery);
assert.ok(two.length>=1);
assert.equal(two[0].legCount,2);
assert.equal(two[0].legs[0].sourceSystem,'Home');
assert.equal(two[0].legs[0].destinationSystem,'Away');
assert.equal(two[0].legs[0].commodity,'Gold');
assert.equal(two[0].legs[0].tripProfit,20000);
assert.equal(two[0].legs[1].commodity,'Silver');
assert.equal(two[0].legs[1].tripProfit,15000);
assert.equal(two[0].loopProfit,35000);
assert.equal(two[0].totalDistanceLy,40);

const exact=evaluateSpecificLoop([A,B,C,A2],two[0].legs,twoQuery);
assert.equal(exact.valid,true);
assert.equal(exact.loopProfit,35000);

const threeQuery=normalizeLoopSearch({
  startSystem:'Home',
  scope:'radius',
  legCount:3,
  radiusLy:50,
  cargoCapacity:100,
  minPad:3,
  carrierMode:'exclude',
  priority:'standard',
  limit:10,
},control);
const three=optimizeTradeLoops([A,B,C,A2],threeQuery);
assert.ok(three.length>=1);
assert.equal(three[0].legCount,3);
assert.deepEqual(three[0].legs.map(leg=>leg.commodity),['Gold','Palladium','Tritium']);
assert.equal(three[0].loopProfit,54000);
assert.equal(three[0].totalDistanceLy,60);

const same=optimizeTradeLoops([A,A2,A3],sameQuery);
assert.ok(same.length>=1,'same-system optimizer should find loops between distinct stations in the work system');
assert.equal(same[0].totalDistanceLy,0);

const outsider=station('X','Outsider Port','Home',0,0,[
  row('Gold',{sell:999,demand:1000}),
  row('Silver',{buy:1,supply:1000}),
],'Some Other Faction');
const mongrelQuery=normalizeLoopSearch({
  startSystem:'Home',scope:'same',legCount:2,cargoCapacity:100,minPad:3,mongrelOnly:true,
},control);
const mongrelOnlyResults=optimizeTradeLoops([A,A2,outsider],mongrelQuery);
assert.ok(mongrelOnlyResults.length>=1);
assert.ok(mongrelOnlyResults.every(route=>route.legs.every(leg=>
  leg.sourceFaction==='Regiment of Imperial Mongrels'&&leg.destinationFaction==='Regiment of Imperial Mongrels'
)),'Mongrel Faction Routes must exclude non-Mongrel-controlled stations');

const ownershipChanged=[
  {...A,stationControllingFaction:'Some Other Faction'},
  A2,
];
const priorMongrelRoute=mongrelOnlyResults[0];
const invalidAfterOwnershipChange=evaluateSpecificLoop(ownershipChanged,priorMongrelRoute.legs,mongrelQuery);
assert.equal(invalidAfterOwnershipChange.valid,false,'managed Mongrel-only route must invalidate if a station changes faction ownership');

const body=buildSpanshLoopSnapshotBody(twoQuery,new Date('2026-09-25T12:00:00Z'));
assert.equal(body.reference_system,'Home');
assert.equal(body.filters.distance.max,'50');
assert.ok(Array.isArray(body.filters.services));
assert.ok(Array.isArray(body.filters.type.value));
assert.equal(body.size,200);
assert.equal(body.filters.market_updated_at,undefined,'routine Standard loop discovery must not hide markets older than 24 hours');

const highQuery=normalizeLoopSearch({startSystem:'Home',priority:'high'},control);
assert.equal(highQuery.freshMinutes,120);
assert.equal(highQuery.maxAgeMinutes,120,'High traffic loops should keep the 2-hour hard freshness window');
assert.equal(highQuery.hardFreshnessWindow,true);
const highBody=buildSpanshLoopSnapshotBody(highQuery,new Date('2026-09-25T12:00:00Z'));
assert.ok(highBody.filters.market_updated_at,'High traffic loop searches should enforce their hard age cutoff');

const sameBody=buildSpanshLoopSnapshotBody(sameQuery,new Date('2026-09-25T12:00:00Z'));
assert.equal(sameBody.filters.system_name.value,'Home');
assert.deepEqual(sameBody.filters.distance,{min:'0',max:'0.01'},'limit fuzzy name matches to the reference position');
assert.deepEqual(sameBody.filters.large_pads,{comparison:'<=>',value:[1,999]});
assert.equal(buildSpanshLoopSnapshotBody({...sameQuery,minPad:2}).filters.large_pads,undefined);

const staleTime=new Date(Date.now()-30*60*60000).toISOString();
const staleA={...A,observedAt:staleTime};
const staleB={...B,observedAt:staleTime};
const staleLoops=optimizeTradeLoops([staleA,staleB],twoQuery);
assert.ok(staleLoops.length>=1,'older routine loop candidates should remain visible');
assert.equal(staleLoops[0].needsScouting,true,'routine loops older than 24 hours should be marked for scouting instead of hidden');
assert.ok(staleLoops[0].scoutStops.some(stop=>stop.stationName==='Alpha Port'||stop.stationName==='Beta Port'));

const now=Date.now();
const staleExternal={
  ...A,
  observedAt:new Date(now-90*60000).toISOString(),
  market:[row('Gold',{buy:100,supply:50}),row('Silver',{sell:200,demand:50})],
};
const freshScout={
  ...A,
  stationControllingFaction:'',
  maxLandingPadSize:0,
  distanceLy:null,
  distanceToArrivalLs:null,
  observedAt:new Date(now-5*60000).toISOString(),
  source:'Mongrel Scout',
  directScout:true,
  market:[row('Gold',{buy:80,supply:900}),row('Silver',{sell:220,demand:900})],
};
const freshest=mergeFreshestMarketStations([staleExternal,B],[freshScout],twoQuery);
assert.equal(freshest.scoutOverlayCount,1,'newer direct Scout market should replace older external data for the same MarketID');
const freshA=freshest.stations.find(item=>item.marketId==='A');
assert.equal(freshA.observedAt,freshScout.observedAt);
assert.equal(freshA.market.find(item=>item.commodity==='Gold').buyPrice,80);
assert.equal(freshA.stationControllingFaction,'Regiment of Imperial Mongrels','fresh market data should preserve useful static metadata from the external station row');
assert.equal(freshA.maxLandingPadSize,3);
assert.equal(freshA.distanceLy,0);

// Albatross: demand threshold is about bulk sale pricing, not four-load supply.
const bulkQuery=normalizeLoopSearch({startSystem:'Home',scope:'same',cargoCapacity:1234},control);
const aBulk=station('A','Alpha','Home',0,0,[
  row('Gold',{buy:100,supply:1300}),row('Silver',{sell:300,demand:4936})
]);
const safeBulk=station('B','Safe Demand','Home',0,0,[
  row('Gold',{sell:200,demand:4936}),row('Silver',{buy:100,supply:1234})
]);
const lowBulk=station('C','Small Demand','Home',0,0,[
  row('Gold',{sell:20000,demand:200}),row('Silver',{buy:100,supply:1234})
]);
const routes=optimizeTradeLoops([aBulk,safeBulk,lowBulk],bulkQuery);
assert.equal(routes[0].legs[0].destinationStation,'Safe Demand');
assert.equal(routes[0].bulkDemandQualified,true);
assert.equal(routes[0].bulkPriceRisk,false);
assert.equal(routes[0].legs[0].quantity,1234,'one shipload source supply is sufficient');
const small=routes.find(route=>route.legs.some(leg=>leg.destinationStation==='Small Demand'));
assert.ok(small,'small market must remain discoverable');
assert.equal(small.bulkDemandQualified,false);
assert.equal(small.bulkPriceRisk,true);
assert.equal(small.legs.find(leg=>leg.destinationStation==='Small Demand').bulkSafeQuantity,50);
assert.equal(optimizeTradeLoops([aBulk,safeBulk,lowBulk],{...bulkQuery,rankingMode:'profit_per_ton'})[0].signature,small.signature);
const belowThreshold={...safeBulk,market:safeBulk.market.map(row=>row.commodity==='Gold'?{...row,demand:4935}:row)};
assert.equal(optimizeTradeLoops([aBulk,belowThreshold],bulkQuery)[0].bulkPriceRisk,true);
const staleSafe={...safeBulk,observedAt:staleTime};
assert.equal(optimizeTradeLoops([aBulk,staleSafe,lowBulk],bulkQuery)[0].signature,small.signature,'fresh observed market first');
const noCoords={...freshScout,marketId:'unknown',systemName:'Unknown',systemX:null,systemY:null,systemZ:null};
assert.equal(mergeFreshestMarketStations([A,B],[noCoords],twoQuery).stations.some(station=>station.marketId==='unknown'),false);

const html=readFileSync(new URL('../trading/index.html',import.meta.url),'utf8');
assert.match(html,/data-trade-loops/);
assert.match(html,/Trade Loop Finder/);
assert.match(html,/Same system only/);
assert.match(html,/3 legs · triangle/);
assert.match(html,/data-loop-threshold/);
assert.match(html,/data-loop-mongrel-only/);
assert.match(html,/Mongrel Faction Routes/);
assert.match(html,/trade-loops\.css\?v=3/);
assert.match(html,/trade-loops\.js\?v=7/);

const client=readFileSync(new URL('../js/trade-loops.js',import.meta.url),'utf8');
assert.match(client,/\/api\/trade-loops\/search/);
assert.match(client,/Post Managed Route/);
assert.match(client,/optimizer:/);
assert.match(client,/thresholdDropPercent/);
assert.match(client,/mongrelOnly/);
assert.match(client,/sourceFaction/);
assert.match(client,/destinationFaction/);
assert.match(client,/mongrels:trade-route-posted/);
assert.match(client,/FRESHNESS_POLICY_VERSION=5/);
assert.match(client,/NEEDS SCOUTING/);
assert.match(client,/Routine loops stay visible when older than the fresh window/);

const tradeApi=readFileSync(new URL('../functions/api/trades/index.js',import.meta.url),'utf8');
assert.match(tradeApi,/normalizeRouteLegs/);
assert.match(tradeApi,/normalizeRouteOptimizer/);

const evaluator=readFileSync(new URL('../lib/trade-route-evaluator.js',import.meta.url),'utf8');
assert.match(evaluator,/evaluateManagedTradeRoutes/);
assert.match(evaluator,/sendTradeThresholdAlert/);
assert.match(evaluator,/Better matching loop available/);

const internal=readFileSync(new URL('../functions/api/internal/trade-watch-evaluate.js',import.meta.url),'utf8');
assert.match(internal,/evaluateManagedTradeRoutes/);
assert.match(internal,/managedRoutes/);

console.log('Trade Loop Finder smoke checks passed.');

// A single refreshed commodity must not refresh other orders at the station.
// Hard freshness filters operate on the actual legs, not station timestamp.
const {mergeArdentOrders,fetchTradeLoopSnapshot}=await import('../lib/trade-loop-finder.js');
const freshAt=new Date(Date.now()-1000).toISOString(),oldAt=new Date(Date.now()-5*86400000).toISOString();
const localQuery=normalizeLoopSearch({startSystem:'Home',scope:'same',cargoCapacity:100,minPad:3,priority:'critical',maxAgeMinutes:60},control);
const localStation=(id,label,market)=>({...station(String(id),label,'Home',0,0,market),observedAt:oldAt});
const communityOrder=(commodity,buyPrice,sellPrice,supply=1000,demand=1000)=>({commodity,buyPrice,sellPrice,supply,demand});
const local=[localStation(1,'A',[communityOrder('Gold',10,5),communityOrder('Silver',90,100)]),localStation(2,'B',[communityOrder('Gold',90,100),communityOrder('Silver',20,5)])];
const external=(id,label,commodity,buyPrice,sellPrice,stamp=freshAt,demand=1000)=>({
  marketId:id,stationName:label,stationType:'Coriolis',systemName:'Home',commodityName:commodity,
  maxLandingPadSize:'L',systemX:0,systemY:0,systemZ:0,buyPrice,sellPrice,stock:1000,demand,updatedAt:stamp,
});
const updates=[external(1,'A','gold',10,5),external(2,'B','gold',90,100)];
const onlyGold=mergeArdentOrders(local,updates,localQuery);
assert.equal(onlyGold.ardentOverlayCount,2);
assert.equal(onlyGold.stations[0].observedAt,oldAt);
assert.equal(onlyGold.stations[0].market.find(x=>x.commodity==='Silver').observedAt,oldAt);
assert.equal(optimizeTradeLoops(onlyGold.stations,localQuery).length,0,'stale silver cannot qualify a fresh loop');
const both=mergeArdentOrders(local,[...updates,external(1,'A','silver',90,100),external(2,'B','silver',20,5)],localQuery);
const loops=optimizeTradeLoops(both.stations,localQuery);
assert.ok(loops.length);
assert.equal(loops[0].legs[0].sourceMarketSource,'Ardent Insight');
assert.equal(loops[0].legs[1].destinationObservedAt,freshAt);
const missing=mergeArdentOrders(local,[...updates,external(2,'B','silver',20,5,oldAt)],localQuery);
assert.equal(missing.ardentOverlayCount,2,'an old row cannot replace a newer station observation');
const directStation={...local[0],observedAt:new Date().toISOString(),directScout:true,source:'Mongrel Scout'};
const directMerged=mergeArdentOrders([directStation,...local.slice(1)],updates,localQuery);
assert.equal(directMerged.stations[0].market[0].source,'Mongrel Scout');
const ardentFallback=await fetchTradeLoopSnapshot(localQuery,{fetchImpl:async url=>String(url).includes('spansh.co.uk')?
  new Response('',{status:503}):new Response(JSON.stringify([...updates,external(1,'A','silver',90,100),external(2,'B','silver',20,5)]))});
assert.equal(ardentFallback.spanshAvailable,false);
assert.ok(optimizeTradeLoops(ardentFallback.stations,localQuery).length);
console.log('Ardent per-order freshness, direct Scout precedence, stale suppression and source fallback passed.');

// Full generated standalone journal payload -> direct website store -> loop
// search. Hara is the reported type of failure; all fixture IDs, prices,
// timestamp and volumes below are synthetic, no production write is made.
const {execFileSync}=await import('node:child_process');
const {recordScoutMarketSnapshot}=await import('../lib/trade-market.js');
const internalPayload=JSON.parse(execFileSync(process.env.PYTHON||'python3',['-c',`
import json,sys
from datetime import datetime,timezone
sys.path.insert(0,'standalone/scout')
from snapshot_contract import SnapshotPreview
p=SnapshotPreview()
ts=datetime.now(timezone.utc).isoformat()
identity=dict(StarSystem="Fixture System",SystemAddress=1234,StationName="Fixture Astrophysics Settlement",MarketID=1001)
p.observe("Fixture Pilot",dict(event="Docked",timestamp=ts,StationType="OnFootSettlement",LandingPads={"Large":1},**identity))
m=dict(event="Market",timestamp=ts,StationType="Odyssey Settlement",**identity)
p.observe("Fixture Pilot",m)
p.resolve_market(dict(m,Items=[
 dict(Name="$Gold_Name;",Name_Localised="Gold",MeanPrice=100,BuyPrice=10,SellPrice=5,Stock=2000,Demand=0),
 dict(Name="$Silver_Name;",Name_Localised="Silver",MeanPrice=100,BuyPrice=100,SellPrice=200,Stock=0,Demand=6000)]))
print(json.dumps(p.latest["market"]))
`],{cwd:new URL('..',import.meta.url),encoding:'utf8'}));
const kv=new Map();
const directEnv={TRADES:{get:async(k)=>kv.has(k)?JSON.parse(kv.get(k)):null,put:async(k,v)=>{kv.set(k,v)}}};
const staleAt=new Date(Date.now()-60*86400000).toISOString();
const fixtureCommunity=[
 {market_id:1001,name:"Fixture Astrophysics Settlement",system_name:"Fixture System",type:"Settlement",
  large_pads:1,distance:0,market_updated_at:staleAt,market:[
    {commodity:"Gold",buy_price:150,sell_price:5,supply:1,demand:0},
    {commodity:"Silver",buy_price:100,sell_price:200,supply:0,demand:5}]},
 {market_id:1002,name:"Fixture Port",system_name:"Fixture System",type:"Coriolis Starport",large_pads:1,distance:0,
  market_updated_at:freshAt,market:[
    {commodity:"Gold",buy_price:150,sell_price:200,supply:0,demand:6000},
    {commodity:"Silver",buy_price:10,sell_price:5,supply:2000,demand:0}]},
];
const {searchTradeLoops}=await import('../lib/trade-loop-finder.js');
const fixtureFetch=async url=>String(url).includes("spansh.co.uk")?new Response(JSON.stringify({
  count:fixtureCommunity.length,results:fixtureCommunity})):new Response('[]');
const fixtureQuery={startSystem:"Fixture System",scope:"same",cargoCapacity:1234,minPad:3};
const beforeMarket=await searchTradeLoops(directEnv,fixtureQuery,{fetchImpl:fixtureFetch});
assert.ok(beforeMarket.results.length&&beforeMarket.results[0].needsScouting);
assert.ok(beforeMarket.results[0].legs.some(x=>x.sourceObservedAt===staleAt||x.destinationObservedAt===staleAt));
assert.equal((await recordScoutMarketSnapshot(directEnv,internalPayload)).stored,true);
const refreshedMarket=await searchTradeLoops(directEnv,fixtureQuery,{fetchImpl:fixtureFetch});
assert.equal(refreshedMarket.scoutMarketUpdates[0].stationName,"Fixture Astrophysics Settlement");
assert.equal(refreshedMarket.scoutMarketUpdates[0].observedAt,new Date(internalPayload.timestamp).toISOString());
assert.equal(refreshedMarket.results[0].needsScouting,false);
assert.equal(refreshedMarket.results[0].bulkDemandQualified,true);
const fromSettlement=refreshedMarket.results[0].legs.find(x=>x.sourceStation==="Fixture Astrophysics Settlement");
assert.equal(fromSettlement.sourceMarketSource,"Mongrel Scout");
assert.equal(fromSettlement.quantity,1234);
assert.equal(fromSettlement.buyPrice,10);
assert.equal(fromSettlement.sourceObservedAt,new Date(internalPayload.timestamp).toISOString());
console.log("Direct settlement journal capture to stored snapshot to 60-day-old loop refresh passed.");
