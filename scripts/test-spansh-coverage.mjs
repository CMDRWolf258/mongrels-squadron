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
