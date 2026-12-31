// Read-only CI measurement. The only inputs to public lookups are at most
// five public system names. No site bindings, no writes and no raw CI logs.
import {createInterface} from 'node:readline';
import {setTimeout as wait} from 'node:timers/promises';
import {pathToFileURL} from 'node:url';
import {fetchTradeLoopSnapshot,normalizeLoopSearch,normalizeSnapshotStation,optimizeTradeLoops}
  from '../lib/trade-loop-finder.js';
import {comparePublicMarkets} from '../lib/trade-eddn.js';

const safe=s=>typeof s==='string'&&/^[A-Za-z0-9][A-Za-z0-9 +.'()_-]{0,99}$/.test(s);
const fields=['matched','compared','newerOrders','changedOrders','clearedOrders','exactMatches',
  'sameTime','sameTimePriceMismatch','sameTimeQuantityMismatch','existingNewer','newerByOverOneHour',
  'fromArdent','fromSpansh'];
const counts=()=>Object.fromEntries(fields.map(key=>[key,0]));
const totals=()=>({...counts(),systems:0,spanshAvailable:0,ardentAvailable:0,sourceFailures:0,
  partial:0,unmatched:0,unavailable:0,newerStations:0,routeChecks:0,withRoute:0,changedBest:0});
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

async function measure(station,result,fetchImpl,spanshOnly){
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
  // Project the direct quote on an isolated copy only. This fake binding
  // has no connection to a deployed listener, storage or website settings.
  const simulation={EDDN_MARKET_MODE:'live',EDDN_MARKETS:{fetch:async(_url,options)=>{
    const {ids}=JSON.parse(options.body);
    return Response.json({online:true,partial:false,stations:ids.includes(station.id)?[station]:[]});
  }}};
  if(primary){
    const {summary}=await comparePublicMarkets(simulation,primary);
    if(summary?.compared)add(spanshOnly,{...summary,fromSpansh:summary.compared});
  }
  const {stations,summary}=await comparePublicMarkets(simulation,snapshot.stations);
  if(summary?.status==='unavailable'){result.unavailable++;return;}
  if(!summary?.compared){result.unmatched++;return;}
  add(result,summary);
  result.newerStations+=summary.newerStations;
  // Bound the optimizer work. Incomplete rankings cannot show whether
  // the first choice changed, but the matched orders are still useful.
  if(snapshot.partial||summary.status==='partial'||stations.length>40)return;
  const before=decision(snapshot.stations,query);
  const after=summary.newerOrders?decision(stations,query):before;
  result.routeChecks++;
  result.withRoute+=Number(Boolean(before||after));
  result.changedBest+=Number(before!==after);
}

export async function compareSamples(lines,{fetchImpl=fetch,delay=wait}={}){
  const first=totals(),later=totals(),spanshOnly=counts();
  const systems=new Set(),pending=[];
  for await(const line of lines){
    if(systems.size===5)continue;
    const station=JSON.parse(line);
    if(!safe(station?.system))continue;
    const key=station.system.toLowerCase().replace(/\s+/g,' ').trim();
    if(systems.has(key))continue;
    systems.add(key);
    pending.push((async()=>{
      await measure(station,first,fetchImpl,spanshOnly);
      await delay(30000);
      await measure(station,later,fetchImpl);
    })());
  }
  await Promise.all(pending);
  return {first,later,spanshOnly};
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  const {first,later,spanshOnly}=await compareSamples(createInterface({input:process.stdin}));
  console.log('Public market comparison on receipt',JSON.stringify(first));
  console.log('Public market comparison after 30 s',JSON.stringify(later));
  console.log('Public market comparison with Spansh alone on receipt',JSON.stringify(spanshOnly));
  if(!first.compared||!later.compared)console.log('::warning::Insufficient comparable public markets. This sample is inconclusive.');
}
