import assert from 'node:assert/strict';
import {fetchTradeLoopSnapshot,normalizeLoopSearch,searchTradeLoops} from '../lib/trade-loop-finder.js';
import {searchTradeMarkets,recordScoutMarketSnapshot} from '../lib/trade-market.js';

const now=Date.now();
const time=minutes=>new Date(now-minutes*60000).toISOString();
const station=(id,origin=false,overrides={})=>({
  market_id:id,name:'Port '+id,system_name:'Home',distance:0,
  large_pads:1,type:'Coriolis Starport',market_updated_at:time(20),
  market:origin?[
    {commodity:'Gold',buy_price:10,sell_price:0,supply:2000,demand:0},
    {commodity:'Silver',buy_price:0,sell_price:200,supply:0,demand:6000},
  ]:[
    {commodity:'Gold',buy_price:0,sell_price:200,supply:0,demand:6000},
    {commodity:'Silver',buy_price:10,sell_price:0,supply:2000,demand:0},
  ],...overrides,
});
const a=station(1,true),b=station(2),c=station(3);
const page=(count,...results)=>({count,results});
const settings={startSystem:'Home',scope:'same',cargoCapacity:1234,minPad:3,priority:'high'};
const commodity={referenceSystem:'Home',commodity:'Gold',direction:'sell',minPad:3,sort:'price'};
const kv=new Map();
const env={TRADES:{get:async key=>kv.has(key)?JSON.parse(kv.get(key)):null,put:async(k,v)=>kv.set(k,v)}};

function provider(pages,ardent=[]){
  const requests=[];
  async function fetchImpl(url,options){
    if(!String(url).startsWith('https://spansh.co.uk/'))return Response.json(ardent);
    const body=JSON.parse(options.body);
    requests.push(body);
    const value=pages[body.page];
    if(typeof value==='function')return value(options);
    return value instanceof Response?value:Response.json(value);
  }
  return {fetchImpl,requests};
}
const search=async (pages,extra={},ardent=[])=>{
  const source=provider(pages,ardent);
  const data=await searchTradeLoops(env,{...settings,...extra},source);
  return {...data,requests:source.requests};
};

const one=await search([page(2,a,b)]);
assert.equal(one.requests.length,1);
assert.equal(one.partial,false);
const incomplete=await search([page(3,a,{...b,market_id:44,system_name:'Home II'}),page(3,b)]);
assert.equal(incomplete.stationCount,2);
assert.deepEqual(incomplete.results,one.results);
assert.equal(incomplete.results[0].loopProfit,468920);
assert.deepEqual(incomplete.requests.map(x=>x.page),[0,1]);
assert.deepEqual(incomplete.requests[1],{...incomplete.requests[0],page:1},'freeze filters and freshness window');
assert.deepEqual(incomplete.spanshCoverage,{pages:2,reported:3,checked:3,usable:2,recovered:1,partial:false,reason:''});
assert.match(incomplete.warning,/added 1 market/);
// Missing, invalid or contradictory totals cannot silently complete a page.
// A later page can restore a useful route even if the total remains unknown.
for(const count of [undefined,null,'',false,-1,1.5,'not a count',0]){
  const unknown=await search([{count,results:[a]},{results:[b]},{results:[]}]);
  assert.deepEqual(unknown.requests.map(x=>x.page),[0,1,2]);
  assert.deepEqual(unknown.results,one.results);
  assert.equal(unknown.spanshCoverage.checked,2);
  assert.equal(unknown.spanshCoverage.reported,2);
  assert.equal(unknown.spanshCoverage.countUncertain,true);
  assert.equal(unknown.spanshCoverage.reason,'unverified_count');
  assert.equal(unknown.partial,true);
  assert.match(unknown.warning,/total station count is uncertain/);
  assert.doesNotMatch(unknown.warning,/reported stations/);
}
const drifting=await search([page(3,a),page(1,b),page(1,c)]);
assert.equal(drifting.requests.length,3);
assert.equal(drifting.spanshCoverage.countUncertain,true);
assert.equal(drifting.spanshCoverage.checked,3);
assert.equal(drifting.partial,true);
const repeatedUnknown=await search([{results:[a,b]},{results:[a,b]},{results:[c]}]);
assert.equal(repeatedUnknown.requests.length,2);
assert.equal(repeatedUnknown.spanshCoverage.reason,'no_progress');
assert.equal(repeatedUnknown.spanshCoverage.countUncertain,true);
assert.deepEqual(repeatedUnknown.results,one.results);
const emptyUnknown=await search([{results:[]}]);
assert.equal(emptyUnknown.requests.length,1);
assert.equal(emptyUnknown.partial,true);
assert.equal(emptyUnknown.spanshCoverage.countUncertain,true);
const malformedZero=await search([page(0,{name:'Missing market ID'})]);
assert.equal(malformedZero.spanshCoverage.countUncertain,true);
assert.equal(malformedZero.partial,true);
const zeroKnown=await search([page(0)]);
assert.equal(zeroKnown.requests.length,1);
assert.equal(zeroKnown.partial,false);
const failedUnknown=await search([{results:[a,b]},new Response('',{status:503})]);
assert.deepEqual(failedUnknown.results,one.results);
assert.equal(failedUnknown.spanshCoverage.reason,'unavailable');
assert.match(failedUnknown.warning,/total station count is uncertain/);
assert.match(failedUnknown.warning,/next page was unavailable/);
// A scheduled lookup keeps its existing single request even without a total.
const unknownWatch=provider([{results:[b]}]);
const unknownWatchResult=await searchTradeMarkets(env,commodity,{...unknownWatch,expandPages:false});
assert.equal(unknownWatch.requests.length,1);
assert.equal(unknownWatchResult.partial,true);
assert.equal(unknownWatchResult.providers.spansh,'partial');
console.log('Missing, invalid and changing totals: bounded recovery, uncertain coverage, empty and repeated pages passed.');
// Incomplete Spansh listings still merge genuinely missing stations from
// independent sources; market IDs and source-specific timestamps survive.
const recoveryKV=new Map();
const recoveryEnv={TRADES:{get:async k=>recoveryKV.has(k)?JSON.parse(recoveryKV.get(k)):null,
  put:async(k,v)=>recoveryKV.set(k,v)}};
const ardentPort={marketId:6010,systemName:'Home',stationName:'Ardent Port',stationType:'Coriolis',
  maxLandingPadSize:3,updatedAt:time(4),distance:0};
const ardentOrders=[
  {...ardentPort,commodityName:'Gold',buyPrice:0,sellPrice:450,stock:0,demand:6000},
  {...ardentPort,commodityName:'Silver',buyPrice:10,sellPrice:0,stock:2000,demand:0},
];
assert.equal((await recordScoutMarketSnapshot(recoveryEnv,{marketId:'6011',systemName:'Home',stationName:'Scout Port',
  stationType:'Coriolis Starport',maxLandingPadSize:3,observedAt:time(2),commodities:[
    {name:'Gold',buyPrice:0,sellPrice:500,supply:0,demand:6000},
    {name:'Silver',buyPrice:10,sellPrice:0,supply:2000,demand:0},
  ]})).stored,true);
const absentStops=provider([{results:[a]},{results:[]}],ardentOrders);
const supplemented=await searchTradeLoops(recoveryEnv,settings,absentStops);
assert.equal(absentStops.requests.length,2);
assert.equal(supplemented.partial,true);
assert.equal(supplemented.stationCount,3);
assert.ok(supplemented.results.some(route=>route.legs[0].destinationMarketId==='6010'&&route.legs[0].destinationMarketSource==='Ardent Insight'));
assert.equal(supplemented.results[0].legs[0].destinationMarketId,'6011');
assert.equal(supplemented.results[0].legs[0].destinationMarketSource,'Mongrel Scout');
assert.equal(supplemented.results[0].legs[0].destinationObservedAt,time(2));
const missingMarket=await searchTradeMarkets(recoveryEnv,commodity,provider([{results:[]}],ardentOrders));
assert.equal(missingMarket.partial,true);
assert.equal(missingMarket.results[0].marketId,'6011');
assert.ok(missingMarket.results.some(row=>row.marketId==='6010'&&row.source==='Ardent Insight'));
console.log('Unknown-total coverage preserves missing Scout and Ardent stations in both search types.');


const tea={commodity:'Tea',buy_price:10,sell_price:0,supply:2000,demand:0};
const triangle=await search([page(3,a),page(3,{...b,market:[b.market[0],tea]}),
  page(3,{...c,market:[c.market[1],{...tea,sell_price:200,demand:6000,supply:0}]})],{legCount:3});
assert.equal(triangle.results[0].legs.length,3);
assert.equal(triangle.spanshCoverage.recovered,2);
assert.equal(triangle.partial,false);

const zero={...b,market_updated_at:time(5),market:[{...b.market[0],demand:0},b.market[1]]};
const inert=station(91,false,{market:[tea]});
for(const pages of [[page(3,a,b),page(3,zero,inert)],[page(3,a,zero),page(3,b,inert)]]){
  const answer=await search(pages);
  assert.equal(answer.stationCount,3);
  assert.equal(answer.results.length,0,'newest explicit zero overrides either page order');
}
const mismatch=await search([page(3,a,b),page(3,{...zero,name:'Other Port'},inert)]);
assert.equal(mismatch.results[0].loopProfit,468920,'do not attach a different port to the old market');
const noProgress=await search([page(9,a,b),page(9,a,b),page(9,c)]);
assert.equal(noProgress.requests.length,2);
assert.equal(noProgress.spanshCoverage.reason,'no_progress');
assert.equal(noProgress.stationCount,2);
for(const bad of [new Response('',{status:429}),{count:9,results:null},new Response('bad JSON')]){
  const failed=await search([page(9,a,b),bad]);
  assert.deepEqual(failed.results,one.results);
  assert.equal(failed.partial,true);
  assert.equal(failed.spanshCoverage.reason,'unavailable');
  assert.match(failed.warning,/next page was unavailable/);
}
let aborted=false;
const slow=provider([page(9,a,b),({signal})=>new Promise(()=>signal.addEventListener('abort',()=>{aborted=true;}))]);
const timed=await searchTradeLoops(env,settings,{fetchImpl:slow.fetchImpl,timeoutMs:60});
assert.equal(aborted,true);
assert.equal(timed.spanshCoverage.reason,'timeout');
assert.deepEqual(timed.results,one.results);
const bounded=await search([page(2000,a),page(2000,b),page(2000,c),page(2000,inert)]);
assert.equal(bounded.requests.length,3);
assert.equal(bounded.spanshCoverage.reason,'limit');

const multi=provider([page(999,b),page(999,b,{...c,market:[{...c.market[0],sell_price:450}]}),page(999,station(4))]);
const sell=await searchTradeMarkets(env,commodity,multi);
assert.deepEqual(multi.requests.map(x=>x.page),[0,1,2]);
assert.deepEqual(multi.requests[2],{...multi.requests[0],page:2});
assert.equal(sell.results[0].sellPrice,450);
assert.equal(sell.results.length,3);
assert.equal(sell.providers.spansh,'partial');
assert.equal(sell.spanshCoverage.recovered,2);
assert.match(sell.warning,/Partial Spansh/);
const retry=await searchTradeMarkets(env,commodity,provider([page(2,b),new Response('',{status:503})]));
assert.equal(retry.results[0].marketId,'2');
assert.equal(retry.spanshCoverage.reason,'unavailable');

const scheduled=provider([page(10,a,b)]);
await fetchTradeLoopSnapshot(normalizeLoopSearch(settings,{}),scheduled);
assert.equal(scheduled.requests.length,1);
assert.equal(scheduled.requests[0].filters.large_pads,undefined);
const watch=provider([page(10,b)]);
await searchTradeMarkets(env,commodity,{...watch,expandPages:false});
assert.equal(watch.requests.length,1);
const rare=provider([page(10,b)]);
await searchTradeMarkets(env,{...commodity,commodity:'Soontill Relics',direction:'buy'},rare);
assert.equal(rare.requests.length,1);

const newer=[{marketId:2,systemName:'Home',stationName:b.name,stationType:'Coriolis',
  commodityName:'Gold',buyPrice:0,sellPrice:300,stock:0,demand:5000,updatedAt:time(3)}];
const ardent=await search([page(2,a),page(2,b)],{},newer);
assert.equal(ardent.results[0].legs.find(x=>x.commodity==='Gold').sellPrice,300);
assert.equal((await recordScoutMarketSnapshot(env,{marketId:'2',systemName:'Home',stationName:b.name,
  stationType:b.type,maxLandingPadSize:3,observedAt:time(3),commodities:[
    {name:'Gold',buyPrice:0,sellPrice:310,supply:0,demand:5000},
    {name:'Silver',buyPrice:10,sellPrice:0,supply:2000,demand:0},
  ]})).stored,true);
const direct=await search([page(2,a),page(2,b)],{},newer);
const gold=direct.results[0].legs.find(x=>x.commodity==='Gold');
assert.equal(gold.sellPrice,310);
assert.equal(gold.destinationMarketSource,'Mongrel Scout');
assert.equal(gold.destinationObservedAt,time(3));
console.log('Spansh pagination, system scope, later-page loops, source precedence, overlap, request limits and fallback passed.');

// Managed routes retain the last confirmed observation if a page is lost.
// An observed zero still invalidates a route normally. No live notifications.
const {evaluateManagedTradeRoutes}=await import('../lib/trade-route-evaluator.js');
const {writeTradeRoutes,readTradeRoutes}=await import('../lib/trade-intelligence.js');
async function refresh(pages,extraRoute=false){
  const storage=new Map();
  const local={TRADES:{get:async k=>storage.has(k)?JSON.parse(storage.get(k)):null,put:async(k,v)=>storage.set(k,v)}};
  const source=provider(pages);
  const route={id:'loop-test',status:'active',legs:one.results[0].legs,estimatedLoopProfit:468920,
    optimizer:{...settings,managed:true,baselineProfit:468920,state:'healthy',currentProfit:468920}};
  const second={...route,id:'other-test',legs:route.legs.map(leg=>({...leg,
    sourceMarketId:leg.sourceMarketId==='2'?'3':leg.sourceMarketId,
    destinationMarketId:leg.destinationMarketId==='2'?'3':leg.destinationMarketId}))};
  await writeTradeRoutes(local,extraRoute?[route,second]:[route]);
  const report=await evaluateManagedTradeRoutes(local,source);
  return {report,stored:await readTradeRoutes(local),calls:source.requests.length};
}
assert.equal((await refresh([page(999,a,b)])).calls,1);
const shared=await refresh([page(999,a,b),page(999,c)],true);
assert.equal(shared.calls,2);
assert.equal(shared.report.succeeded,2);
assert.ok(shared.stored.every(route=>route.optimizer.state==='healthy'));
const unavailable=await refresh([page(9,a),new Response(null,{status:503})]);
assert.equal(unavailable.report.failed,1);
assert.match(unavailable.report.results[0].error,/Incomplete market coverage/);
assert.equal(unavailable.report.results[0].alert,'');
assert.equal(unavailable.stored[0].optimizer.state,'healthy');
assert.equal(unavailable.stored[0].estimatedLoopProfit,468920);
const depleted=await refresh([page(999,a),page(999,zero)]);
assert.equal(depleted.stored[0].optimizer.state,'unavailable');
assert.equal(depleted.stored[0].estimatedLoopProfit,0);
console.log('Shared managed-route pages, missing-stop protection and explicit depletion passed.');

// Exercise the real interactive station budget. The best distant stop is
// absent from page one, and the remaining page extends beyond the cap.
const ports=Array.from({length:400},(_,i)=>station(2000+i,i===0,
  i===0?{}:{system_name:'Away',distance:5,market:[
    {...b.market[0],sell_price:i===280?500:200},b.market[1]]}));
const wide=provider([page(400,...ports.slice(0,200)),page(400,...ports.slice(200))]);
const full=await searchTradeLoops(env,{...settings,scope:'radius',radiusLy:25},wide);
assert.equal(wide.requests.length,2);
assert.equal(full.spanshCoverage.usable,300);
assert.equal(full.spanshCoverage.recovered,100);
assert.equal(full.spanshCoverage.reason,'limit');
assert.equal(full.results.length,10);
assert.equal(full.results[0].legs[0].destinationMarketId,'2280');
assert.deepEqual(full.results.slice(1).map(r=>r.legs[0].destinationMarketId),
  Array.from({length:9},(_,i)=>String(2001+i)),'stable first-seen ordering for equal quotes');
console.log('300-station radius budget, later-page winner and stable top ten passed.');

// Oversized searches may look at three full pages, but never pass more
// than the established station budget to the final loop optimizer.
const morePorts=Array.from({length:600},(_,i)=>station(4000+i,i===0,
  i===0?{}:{system_name:'Away '+i,distance:5+i/100,
    market_updated_at:i===599?time(2400):time(20),market:[
      {...b.market[0],sell_price:i===555?700:i===599?9000:200},b.market[1]]}));
const threePages=Array.from({length:3},(_,i)=>page(1200,...morePorts.slice(i*200,(i+1)*200)));
const over=provider(threePages);
const ranked=await searchTradeLoops(env,{...settings,priority:'standard',scope:'radius',radiusLy:25},over);
assert.equal(over.requests.length,3);
assert.equal(ranked.spanshCoverage.sampled,600);
assert.equal(ranked.spanshCoverage.usable,300);
assert.equal(ranked.spanshCoverage.checked,600);
assert.equal(ranked.results[0].legs[0].destinationMarketId,'4555','retain the best fresh stop from page three');
assert.equal(ranked.results[0].needsScouting,false,'old jackpot price cannot outrank fresh route');
assert.match(ranked.warning,/Shortlisted 300 of 600/);

// Same budget and exact selection of a saved stop after the old cutoff,
// even when the station reports zero supply or has an unusable pad.
const savedPages=provider(threePages);
const saved=await fetchTradeLoopSnapshot(normalizeLoopSearch({...settings,scope:'radius',radiusLy:25},{}),{
  ...savedPages,expandPages:true,wanted:new Set(['4000','4555']),
});
assert.equal(savedPages.requests.length,3);
assert.ok(saved.stations.some(s=>s.marketId==='4555'));
assert.ok(saved.stations.some(s=>s.marketId==='4000'));
assert.equal(saved.spanshCoverage.usable,300);

const {normalizeSnapshotStation,selectLoopCandidates,optimizeTradeLoops}=await import('../lib/trade-loop-finder.js');
const origin=station(6000,true,{system_x:0,system_y:0,system_z:0});
const filler=Array.from({length:240},(_,i)=>station(6100+i,false,{system_name:'Filler '+i,distance:5,system_x:5,system_y:0,system_z:0,
  market:[{...b.market[0],sell_price:25},b.market[1]]}));
const outward=station(7000,false,{system_name:'Outward',distance:10,system_x:10,system_y:0,system_z:0,
  market:[{...b.market[0],sell_price:900},tea]});
const inward=station(7001,false,{system_name:'Inward',distance:12,system_x:12,system_y:0,system_z:0,
  market:[{...c.market[1],buy_price:1},{...tea,sell_price:900,demand:6000,supply:0}]});
const triangleQuery=normalizeLoopSearch({...settings,scope:'radius',radiusLy:25,legCount:3},{});
const selected=selectLoopCandidates([origin,...filler,outward,inward].map(normalizeSnapshotStation),triangleQuery,200);
assert.equal(selected.length,200);
assert.ok(selected.some(s=>s.marketId==='7000'));
assert.ok(selected.some(s=>s.marketId==='7001'));
const bestTriangle=optimizeTradeLoops(selected,triangleQuery)[0];
assert.equal(bestTriangle.legs[0].destinationMarketId,'7000');
assert.equal(bestTriangle.legs[1].destinationMarketId,'7001');
console.log('Oversized loop shortlist, fresh over stale, late saved stop and directional three-leg candidates passed.');

// Two distance pages and one opportunity-focused request, using the
// exact original search window. No additional network requests.
const {normalizeMarketSearch,buildSpanshSearchBody,buildSpanshOpportunityBody,normalizeSpanshObservation}=await import('../lib/trade-market.js');
const many=Array.from({length:300},(_,i)=>station(8000+i,false,{system_name:'Market '+i,distance:5+i/100,
  market:[{commodity:'Gold',buy_price:500-i,sell_price:300+i,supply:6000+i,demand:7000+i}]}));
const better=station(9999,false,{system_name:'Distant Jackpot',distance:45,market:[
  {commodity:'Gold',buy_price:50,sell_price:2000,supply:10000,demand:15000}]});
function opportunityProvider(last){
  const requests=[];
  return {requests,fetchImpl:async(url,options)=>{
    if(!String(url).startsWith('https://spansh.co.uk/'))return Response.json([]);
    const body=JSON.parse(options.body);
    requests.push(body);
    if(requests.length===3)return typeof last==='function'?last(body):Response.json(last);
    return Response.json(page(1200,...many.slice((requests.length-1)*100,requests.length*100)));
  }};
}
const unknownCommodity=provider([{results:many.slice(0,100)},{results:many.slice(100,200)},{results:[better]}]);
const unknownCommodityResult=await searchTradeMarkets(env,{...commodity,radiusLy:50},unknownCommodity);
assert.deepEqual(unknownCommodity.requests.map(x=>x.page),[0,1,2]);
assert.equal(unknownCommodityResult.results[0].marketId,'9999');
assert.equal(unknownCommodityResult.spanshCoverage.checked,201);
assert.equal(unknownCommodityResult.spanshCoverage.countUncertain,true);
assert.equal(unknownCommodityResult.spanshCoverage.focused,undefined);
assert.equal(unknownCommodityResult.partial,true);
const exactCommodity=provider([page('100',...many.slice(0,100))]);
const exactCommodityResult=await searchTradeMarkets(env,{...commodity,radiusLy:50},exactCommodity);
assert.equal(exactCommodity.requests.length,1);
assert.equal(exactCommodityResult.spanshCoverage.partial,false);
assert.equal(exactCommodityResult.spanshCoverage.countUncertain,undefined);
const focusSource=opportunityProvider(page(25,better));
const focused=await searchTradeMarkets(env,{...commodity,radiusLy:50},focusSource);
assert.equal(focusSource.requests.length,3);
assert.equal(focusSource.requests[2].page,0);
assert.equal(focusSource.requests[2].filters.marketplace[0].sell_price.value[0],490);
assert.deepEqual(focusSource.requests[2].filters.distance,focusSource.requests[0].filters.distance);
assert.deepEqual(focusSource.requests[2].filters.market_updated_at,focusSource.requests[0].filters.market_updated_at);
assert.equal(focused.spanshCoverage.reported,1200);
assert.equal(focused.spanshCoverage.checked,201);
assert.equal(focused.spanshCoverage.focused,true);
assert.equal(focused.spanshCoverage.partial,true);
assert.equal(focused.results[0].marketId,'9999');
const focusFailure=opportunityProvider(()=>new Response(null,{status:429}));
const failure=await searchTradeMarkets(env,{...commodity,radiusLy:50},focusFailure);
assert.equal(failure.spanshCoverage.pages,2);
assert.equal(failure.results[0].sellPrice,499);
assert.equal(failure.spanshCoverage.reason,'unavailable');
const near=opportunityProvider(page(1200,...many.slice(200)));
await searchTradeMarkets(env,{...commodity,sort:'distance',radiusLy:50},near);
assert.equal(near.requests[2].page,2);
assert.deepEqual(near.requests[2].filters,near.requests[0].filters);
for(const direction of ['buy','sell'])for(const sort of ['price','volume','freshness','distance']){
  const q=normalizeMarketSearch({...commodity,direction,sort,radiusLy:50},{});
  const body=buildSpanshSearchBody(q);
  const rows=many.slice(0,200).map(row=>normalizeSpanshObservation(row,q));
  const target=buildSpanshOpportunityBody(q,body,rows);
  if(sort==='distance'){assert.equal(target,null);continue;}
  assert.ok(target);
  assert.equal(body.page,0);
  assert.equal(target.page,0);
  assert.equal(target.size,body.size);
  assert.deepEqual(target.filters.distance,body.filters.distance);
  if(sort==='freshness')assert.equal(target.filters.market_updated_at.value[0],time(20));
  if(sort==='price'&&direction==='buy')assert.equal(target.filters.marketplace[0].buy_price.value[1],310);
  if(sort==='volume')assert.equal(target.filters.marketplace[0][direction==='buy'?'supply':'demand'].value[0],direction==='buy'?6190:7190);
}
console.log('Focused commodity price, volume and freshness filters, original count, distance paging and failure fallback passed.');
