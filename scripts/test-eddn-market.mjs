import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {comparePublicMarkets,EDDN_SOURCE} from '../lib/trade-eddn.js';
import {searchTradeLoops,fetchTradeLoopSnapshot,normalizeLoopSearch} from '../lib/trade-loop-finder.js';

const old=new Date(Date.now()-60*86400000).toISOString();
const stamp=Date.now()-1000;
const makeStation=id=>({market_id:id,name:'Station '+id,system_name:'Home',type:'Coriolis Starport',
  large_pads:1,market_updated_at:old,distance:0,market:[
    {commodity:'Gold',buy_price:id===1001?100:150,sell_price:id===1001?5:200,supply:id===1001?500:0,demand:id===1001?0:6000},
    {commodity:'Silver',buy_price:id===1001?100:50,sell_price:id===1001?200:5,supply:id===1001?0:2000,demand:id===1001?6000:0}
  ]});
const results=[makeStation(1001),makeStation(1002)];
const fetchImpl=async url=>String(url).includes('spansh.co.uk')?Response.json({count:2,results}):Response.json([]);
const query={startSystem:'Home',scope:'same',legCount:2,cargoCapacity:1234,priority:'standard',minPad:3};
const env={TRADES:{get:async()=>null,put:async()=>assert.fail('pilot wrote to KV')}};
const search=bindings=>searchTradeLoops({...env,...bindings},query,{fetchImpl});
const baseline=await search({EDDN_MARKETS:{fetch:()=>assert.fail('off must not fetch')}});
assert.equal(baseline.results[0].needsScouting,true);
assert.equal(baseline.eddnComparison,undefined);
const child=spawn('python3',['scripts/test_eddn_market.py','--serve'],{stdio:['ignore','pipe','inherit']});
const lines=createInterface({input:child.stdout});
try{
  const [port]=await Promise.race([once(lines,'line'),once(child,'exit').then(()=>{throw Error('fixture server exited');})]);
  assert.match(port,/^\d+$/);
  let calls=0;
  const service={fetch:async(url,init)=>{
    calls++;
    assert.equal(url,'https://eddn.internal/lookup');
    assert.deepEqual(JSON.parse(init.body),{ids:['1001','1002']});
    return fetch('http://127.0.0.1:'+port+'/lookup',init);
  }};
  const compare=await search({EDDN_MARKETS:service,EDDN_MARKET_MODE:'compare'});
  assert.deepEqual(compare.results,baseline.results);
  assert.equal(compare.eddnComparison.newerOrders,4);
  assert.equal(compare.eddnComparison.changedOrders,3);
  assert.equal(compare.eddnComparison.newerStations,2);
  assert.match(compare.warning,/unchanged/);
  const live=await search({EDDN_MARKETS:service,EDDN_MARKET_MODE:'live'});
  assert.equal(live.results[0].needsScouting,false);
  assert.equal(live.results[0].bulkDemandQualified,true);
  assert.equal(live.results[0].loopProfit,2*190*1234);
  for(const leg of live.results[0].legs){
    assert.equal(leg.sourceMarketSource,EDDN_SOURCE);
    assert.equal(leg.destinationMarketSource,EDDN_SOURCE);
    assert.equal(leg.quantity,1234);
  }
  const background=await fetchTradeLoopSnapshot(normalizeLoopSearch(query,{}),
    {env:{...env,EDDN_MARKETS:service,EDDN_MARKET_MODE:'live'},fetchImpl});
  assert.equal(background.stations[0].observedAt,old);
  assert.equal(calls,2);
}finally{
  lines.close();
  child.kill();
}

const market={id:'1001',station:'Station 1001',system:'Home',observed:stamp,orders:{gold:[1,2,1234,0],silver:[6,120,0,4935]}};
const feed=(rows=[market],status={})=>({EDDN_MARKET_MODE:'live',EDDN_MARKETS:{fetch:async()=>
  Response.json({online:true,partial:false,stations:rows,...status})}});
const half=await search(feed());
assert.equal(half.results[0].needsScouting,true);
assert.equal(half.results[0].bulkDemandQualified,false);
assert.equal(half.results[0].observedAt,old);
assert.equal(half.results[0].legs.find(x=>x.sourceMarketId==='1002').sourceMarketSource,'Spansh');
assert.equal(half.results[0].legs.find(x=>x.destinationMarketId==='1001').destinationMarketSource,EDDN_SOURCE);
const gone=await search(feed([{...market,orders:{gold:[10,1,0,0]}}]));
assert.equal(gone.results.length,0);
assert.equal(gone.eddnComparison.clearedOrders,1);
const row={marketId:'1001',stationName:'Station 1001',systemName:'Home',source:'Mongrel Scout',directScout:true,
  observedAt:old,scoutCommander:'PRIVATE',market:[{commodity:'Gold',observedAt:new Date(stamp).toISOString(),source:'Mongrel Scout'},
    {commodity:'Silver',observedAt:old,source:'Spansh'},{commodity:'Coffee',source:'Spansh'},
    {commodity:'Soontill Relics',observedAt:old}]};
const service=feed([{...market,orders:{...market.orders,soontillrelics:[9,9,9,9]}}]);
const merged=await comparePublicMarkets(service,[row]);
assert.equal(merged.stations[0].market[0].source,'Mongrel Scout');
assert.equal(merged.stations[0].market[1].source,EDDN_SOURCE);
assert.equal(merged.stations[0].market[2].observedAt,old);
assert.equal(merged.stations[0].market[3].observedAt,old);
assert.equal(merged.stations[0].observedAt,old);
assert.equal(merged.summary.newerOrders,1);
assert.equal(merged.summary.sameTime,1);
assert.equal(merged.summary.sameTimePriceMismatch,1);
assert.equal(merged.summary.sameTimeQuantityMismatch,1);
const tied=await comparePublicMarkets(service,[{...row,market:[
  {commodity:'Gold',source:'Spansh',observedAt:new Date(stamp).toISOString(),buyPrice:1,sellPrice:2,supply:1234,demand:0}
]}]);
assert.equal(tied.summary.exactMatches,1);
assert.equal(tied.summary.fromSpansh,1);
assert.equal(tied.summary.newerOrders,0);
const triangle=[1001,1002,1003].map(makeStation);
triangle[1].market.push({commodity:'Tea',buy_price:12,sell_price:2,supply:2000,demand:0});
triangle[2].market.push({commodity:'Tea',buy_price:100,sell_price:80,supply:0,demand:6000});
const triangleFeed=feed([market,{...market,id:'1002',station:'Station 1002',orders:{tea:[15,2,2000,0]}},
  {...market,id:'1003',station:'Station 1003',orders:{tea:[100,100,0,6000]}}]);
const tri=await searchTradeLoops({...env,...triangleFeed},{...query,legCount:3},
  {fetchImpl:async url=>String(url).includes('spansh.co.uk')?Response.json({count:3,results:triangle}):Response.json([])});
assert.equal(tri.results[0].legs.length,3);
assert.ok(tri.results[0].legs.some(leg=>leg.commodity==='Tea'&&leg.profitPerTon===85));
assert.equal(tri.results[0].needsScouting,true);
assert.equal((await comparePublicMarkets(service,[{...row,carrier:true}])).summary,undefined);
for(const change of [{system:'Elsewhere'},{station:'Wrong'}, {observed:Date.now()+30000},
    {observed:Date.now()-86400001},{orders:{gold:[1,-3,2,4]}},{orders:{gold:[1,2,true,4]}},{id:'9999'}]){
  const result=await search(feed([{...market,...change}]));
  assert.deepEqual(result.results,baseline.results);
}
for(const binding of [feed([market,market]),feed([],{online:false}),{EDDN_MARKET_MODE:'live'},
          {EDDN_MARKET_MODE:'live',EDDN_MARKETS:{fetch:async()=>new Response('x'.repeat(2097153))}}]){
  const result=await search(binding);
  assert.deepEqual(result.results,baseline.results);
  assert.equal(result.eddnComparison.status,'unavailable');
}
const hung={EDDN_MARKET_MODE:'live',EDDN_MARKETS:{fetch:()=>new Promise(()=>{})}};
const timeout=await comparePublicMarkets(hung,[row],{timeoutMs:10});
assert.equal(timeout.summary.status,'unavailable');
assert.equal(timeout.stations[0],row);
console.log('EDDN listener to 1,234 t loop passed, including compare-only mode, source ages, zero demand/supply, consent isolation and failure fallback.');

// The CI-only public sample compares the exact report twice. A temporary
// advantage over the public sources must not be counted again after catch-up.
const {compareSamples}=await import('./compare-eddn-sample.mjs');
const sampleRow={...market,orders:{gold:[1,2,0,0],silver:[6,120,0,4935]}};
const line=JSON.stringify(sampleRow);
const caughtUp=Object.entries(sampleRow.orders).map(([commodityName,[buyPrice,sellPrice,stock,demand]])=>({
  marketId:1001,stationName:market.station,stationType:'Coriolis',systemName:market.system,
  commodityName,buyPrice,sellPrice,stock,demand,updatedAt:new Date(stamp).toISOString(),
}));
let later=false,requests=0;
const measurement=await compareSamples([line,line,JSON.stringify({...market,system:'Home/unsafe'})],{
  fetchImpl:async url=>{
    requests++;
    if(new URL(url).hostname==='spansh.co.uk')return Response.json({count:2,results});
    return Response.json(later?caughtUp:[]);
  },
  delay:async ms=>{assert.equal(ms,30000);later=true;},
});
assert.equal(requests,4,'two providers twice, no extra request for the Spansh baseline');
assert.equal(measurement.first.newerOrders,2);
assert.equal(measurement.first.clearedOrders,1);
assert.equal(measurement.first.complete.changedBest,1);
assert.equal(measurement.first.complete.withRoute,1);
assert.equal(measurement.spanshOnly.newerOrders,2);
assert.equal(measurement.spanshOnly.fromSpansh,2);
assert.equal(measurement.later.newerOrders,0);
assert.equal(measurement.later.exactMatches,2);
assert.equal(measurement.later.complete.changedBest,0);
assert.equal(measurement.later.complete.withRoute,0);
assert.doesNotMatch(JSON.stringify(measurement),/Station 1001|Home|gold|silver/i);
const capped=await compareSamples(Array.from({length:8},(_,i)=>JSON.stringify({...market,system:'System '+i})),{
  fetchImpl:async()=>new Response(null,{status:503}),delay:async()=>{},
});
assert.equal(capped.first.systems,5);
assert.equal(capped.later.sourceFailures,5);
assert.equal(capped.later.complete.checks,0);
assert.equal(capped.later.limited.checks,0);
assert.deepEqual(measurement.followUp,{initiallyNewer:2,nowIdentical:2,nowSuperseded:0,
  stillAhead:0,sameTimeMismatch:0,missing:0});
let follow=false;
const limited=await compareSamples([line],{
  fetchImpl:async url=>new URL(url).hostname==='spansh.co.uk'?
    Response.json({count:201,results:follow?[]:results}):Response.json(follow?[caughtUp[0]]:[]),
  delay:async()=>{follow=true;},
});
assert.equal(limited.first.complete.checks,0);
assert.equal(limited.first.limited.withRoute,1);
assert.equal(limited.first.limited.changedBest,1);
assert.equal(limited.followUp.nowIdentical,1);
assert.equal(limited.followUp.missing,1);
const partialResult=await search(feed([market],{partial:true}));
assert.equal(partialResult.eddnComparison.status,'partial');
assert.match(partialResult.warning,/Partial coverage/);
assert.deepEqual(partialResult.results,half.results);
console.log('Paired public market probe passed including provider catch-up, route loss, partial coverage and request limits.');
