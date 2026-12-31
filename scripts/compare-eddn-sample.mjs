// Read-only pilot measurement. Receive sanitized station rows through stdin
// and send at most five public system names to the usual website providers.
import {readFileSync} from 'node:fs';
import {fetchTradeLoopSnapshot,normalizeLoopSearch} from '../lib/trade-loop-finder.js';
import {comparePublicMarkets} from '../lib/trade-eddn.js';
import {marketSymbol} from '../lib/trade-ardent.js';

const sample=JSON.parse(readFileSync(0,'utf8'));
const safe=s=>typeof s==='string'&&/^[A-Za-z0-9][A-Za-z0-9 +.'()_-]{0,99}$/.test(s);
const systems=[...new Set(sample.stations.map(s=>s.system).filter(safe))].slice(0,5);
const result={systems:systems.length,spanshAvailable:0,ardentAvailable:0,sourceFailures:0,
  comparedStations:0,overlappingOrders:0,directNewer:0,directChanged:0,directCleared:0,
  sameTime:0,existingNewer:0,newerByOverOneHour:0};
for(const system of systems){
  const query=normalizeLoopSearch({startSystem:system,scope:'same',carrierMode:'exclude',minPad:0},{});
  let snap;
  try{snap=await fetchTradeLoopSnapshot(query,{timeoutMs:5000});}
  catch{result.sourceFailures++;continue;}
  result.spanshAvailable+=Number(snap.spanshAvailable);
  result.ardentAvailable+=Number(!snap.ardentUnavailable);
  const env={EDDN_MARKET_MODE:'compare',EDDN_MARKETS:{
    fetch:async(_url,options)=>{
      const {ids}=JSON.parse(options.body);
      return Response.json({...sample,stations:sample.stations.filter(s=>ids.includes(s.id))});
    }
  }};
  const {summary}=await comparePublicMarkets(env,snap.stations);
  if(!summary||summary.status==='unavailable')continue;
  result.comparedStations+=summary.matched;
  result.directNewer+=summary.newerOrders;
  result.directChanged+=summary.changedOrders;
  result.directCleared+=summary.clearedOrders;
  const norm=s=>s.trim().replace(/\s+/g,' ').toLowerCase();
  for(const s of snap.stations){
    if(s.carrier||/carrier|mega[ -]?ship/i.test(s.stationType||''))continue;
    const market=sample.stations.find(m=>m.id===String(s.marketId)&&norm(m.system)===norm(s.systemName)
      &&norm(m.station)===norm(s.stationName));
    if(!market)continue;
    for(const order of s.market){
      if(!Object.hasOwn(market.orders,marketSymbol(order.commodity)))continue;
      const delta=market.observed-Date.parse(order.observedAt||s.observedAt);
      if(!Number.isFinite(delta))continue;
      result.overlappingOrders++;
      if(delta===0)result.sameTime++;
      if(delta<0)result.existingNewer++;
      if(delta>3600000)result.newerByOverOneHour++;
    }
  }
}
console.log('Public market comparison',JSON.stringify(result));
if(!result.comparedStations)console.log('::warning::No comparable public stations. This sample is inconclusive.');
