// Read-only pilot measurement. Receive sanitized station rows through stdin
// and send at most five public system names to the usual website providers.
import {readFileSync} from 'node:fs';
import {fetchTradeLoopSnapshot,normalizeLoopSearch} from '../lib/trade-loop-finder.js';
import {comparePublicMarkets} from '../lib/trade-eddn.js';

const sample=JSON.parse(readFileSync(0,'utf8'));
const safe=s=>typeof s==='string'&&/^[A-Za-z0-9][A-Za-z0-9 +.'()_-]{0,99}$/.test(s);
const systems=[...new Set(sample.stations.map(s=>s.system).filter(safe))].slice(0,5);
const result={systems:systems.length,spanshAvailable:0,ardentAvailable:0,sourceFailures:0,
  matched:0,compared:0};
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
  for(const key of ['matched','compared','newerOrders','changedOrders','clearedOrders','exactMatches',
      'sameTime','sameTimePriceMismatch','sameTimeQuantityMismatch','existingNewer','newerByOverOneHour',
      'fromArdent','fromSpansh'])result[key]=(result[key]||0)+summary[key];
}
console.log('Public market comparison',JSON.stringify(result));
if(!result.compared)console.log('::warning::No comparable public stations. This sample is inconclusive.');
