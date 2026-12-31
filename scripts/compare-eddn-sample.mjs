// Read-only CI measurement. The only inputs to public lookups are at most
// five public system names. No site bindings, no writes and no raw CI logs.
import {createInterface} from 'node:readline';
import {setTimeout as wait} from 'node:timers/promises';
import {pathToFileURL} from 'node:url';
import {fetchTradeLoopSnapshot,normalizeLoopSearch,normalizeSnapshotStation,optimizeTradeLoops}
  from '../lib/trade-loop-finder.js';
import {comparePublicMarkets,EDDN_SOURCE} from '../lib/trade-eddn.js';
import {marketSymbol} from '../lib/trade-ardent.js';

const safe=s=>typeof s==='string'&&/^[A-Za-z0-9][A-Za-z0-9 +.'()_-]{0,99}$/.test(s);
const fields=['matched','compared','newerOrders','changedOrders','clearedOrders','exactMatches',
  'sameTime','sameTimePriceMismatch','sameTimeQuantityMismatch','existingNewer','newerByOverOneHour',
  'fromArdent','fromSpansh'];
const counts=()=>Object.fromEntries(fields.map(key=>[key,0]));
const routes=()=>({checks:0,withRoute:0,changedBest:0});
const totals=()=>({...counts(),systems:0,spanshAvailable:0,ardentAvailable:0,sourceFailures:0,
  partial:0,unmatched:0,unavailable:0,newerStations:0,complete:routes(),limited:routes(),skipped:0});
const add=(target,summary)=>{for(const key of fields)target[key]+=summary[key];};

// Ignore timestamps and labels when the actual hauling decision is unchanged.
function decision(stations,query){
  const [best]=optimizeTradeLoops(stations,query);
  if(!best)return null;
  return JSON.stringify([best.needsScouting,best.bulkSafeProfit,best.legs.map(leg=>[
    leg.sourceMarketId,leg.destinationMarketId,leg.commodity,leg.buyPrice,leg.sellPrice,
    leg.quantity,leg.bulkDemandQualified,leg.bulkPriceRisk,
  ])]);
}

function project(station,stations){
  // Project the direct quote on an isolated copy only. This fake binding
  // has no connection to a deployed listener, storage or website settings.
  const simulation={EDDN_MARKET_MODE:'live',EDDN_MARKETS:{fetch:async(_url,options)=>{
    const {ids}=JSON.parse(options.body);
    return Response.json({online:true,partial:false,stations:ids.includes(station.id)?[station]:[]});
  }}};
  return comparePublicMarkets(simulation,stations);
}

async function measure(station,result,fetchImpl,{spanshOnly,prior,paired}){
  const query=normalizeLoopSearch({startSystem:station.system,scope:'same',carrierMode:'exclude',
    cargoCapacity:1234,minPad:3,legCount:2,limit:1},{});
  result.systems++;
  // Reuse the same Spansh response for the outage comparison. No second
  // network request and no change to the website's source selection.
  let primary=null;
  const read=async(url,init)=>{
    const response=await fetchImpl(url,init);
    if(!spanshOnly||!response.ok||new URL(url).hostname!=='spansh.co.uk')return response;
    const body=await response.json();
    if(Array.isArray(body?.results))primary=body.results.map(normalizeSnapshotStation).filter(Boolean);
    return {ok:true,json:async()=>body};
  };
  let snapshot;
  try{snapshot=await fetchTradeLoopSnapshot(query,{timeoutMs:5000,fetchImpl:read});}
  catch{result.sourceFailures++;return;}
  result.spanshAvailable+=Number(snapshot.spanshAvailable);
  result.ardentAvailable+=Number(!snapshot.ardentUnavailable);
  result.partial+=Number(snapshot.partial);
  if(primary){
    const {summary}=await project(station,primary);
    if(summary?.compared)add(spanshOnly,{...summary,fromSpansh:summary.compared});
  }
  const {stations,summary}=await project(station,snapshot.stations);
  if(summary?.status==='unavailable'){result.unavailable++;return;}
  if(!summary?.compared){result.unmatched++;return;}
  add(result,summary);
  result.newerStations+=summary.newerStations;
  // Track only symbols that were strictly newer on receipt. A second
  // lookup can add or drop orders, so totals alone cannot show catch-up.
  if(prior){
    const follow=(await project(prior,snapshot.stations)).summary;
    if(follow?.compared)add(paired,follow);
  }
  // Keep the site's actual first page, even for large systems. Count
  // partial and degraded searches separately from complete results.
  if(stations.length<=200){
    const limited=snapshot.partial||summary.status==='partial'||!snapshot.spanshAvailable||snapshot.ardentUnavailable;
    const group=limited?result.limited:result.complete;
    const before=decision(snapshot.stations,query);
    const after=summary.newerOrders?decision(stations,query):before;
    group.checks++;
    group.withRoute+=Number(Boolean(before||after));
    group.changedBest+=Number(before!==after);
  }else result.skipped++;
  if(spanshOnly&&summary.newerOrders){
    const changed=stations.find(s=>String(s.marketId)===station.id).market
      .filter(item=>item.source===EDDN_SOURCE).map(item=>marketSymbol(item.commodity));
    return {...station,orders:Object.fromEntries(changed.map(key=>[key,station.orders[key]]))};
  }
}

export async function compareSamples(lines,{fetchImpl=fetch,delay=wait}={}){
  const first=totals(),later=totals(),spanshOnly=counts(),paired=counts();
  const systems=new Set(),pending=[];
  for await(const line of lines){
    if(systems.size===5)continue;
    const station=JSON.parse(line);
    if(!safe(station?.system))continue;
    const key=station.system.toLowerCase().replace(/\s+/g,' ').trim();
    if(systems.has(key))continue;
    systems.add(key);
    pending.push((async()=>{
      const prior=await measure(station,first,fetchImpl,{spanshOnly});
      await delay(30000);
      await measure(station,later,fetchImpl,{prior,paired});
    })());
  }
  await Promise.all(pending);
  const followUp={initiallyNewer:first.newerOrders,nowIdentical:paired.exactMatches,
    nowSuperseded:paired.existingNewer,stillAhead:paired.newerOrders,
    sameTimeMismatch:paired.sameTime-paired.exactMatches,missing:first.newerOrders-paired.compared};
  return {first,later,spanshOnly,followUp};
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  const {first,later,spanshOnly,followUp}=await compareSamples(createInterface({input:process.stdin}));
  console.log('Public market comparison on receipt',JSON.stringify(first));
  console.log('Public market comparison after 30 s',JSON.stringify(later));
  console.log('Public market comparison with Spansh alone on receipt',JSON.stringify(spanshOnly));
  console.log('Public market comparison of initially newer orders',JSON.stringify(followUp));
  if(!first.compared||!later.compared)console.log('::warning::Insufficient comparable public markets. This sample is inconclusive.');
}
