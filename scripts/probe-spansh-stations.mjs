// Exercise the actual pagination and query builders with fixed public searches.
// No member requests, site bindings, writes, raw station rows or names in logs.
import {buildSpanshLoopSnapshotBody,normalizeLoopSearch,normalizeSnapshotStation,selectLoopCandidates,optimizeTradeLoops} from '../lib/trade-loop-finder.js';
import {buildSpanshSearchBody,normalizeMarketSearch,normalizeSpanshObservation,buildSpanshOpportunityBody,filterAndSortObservations} from '../lib/trade-market.js';
import {readSpanshStations} from '../lib/trade-spansh.js';
import {setTimeout as wait} from 'node:timers/promises';

async function sample(label,body,normalize,limit,expectLocal=false,options={}){
  await wait(500);
  const started=Date.now();
  try{
    const {stations,coverage}=await readSpanshStations(body,{
      fetchImpl:fetch,timeoutMs:12000,kind:'probe',expand:true,limit,normalize,...options,
    });
    options.report?.(stations,coverage);
    const local=stations.filter(row=>row.systemName===body.reference_system).length;
    const large=stations.filter(row=>row.maxLandingPadSize>=3).length;
    const systems=new Set(stations.map(row=>row.systemName)).size;
    console.log('Station sample',label,JSON.stringify({...coverage,local,large,systems,elapsedMs:Date.now()-started}));
    if(!stations.length||(expectLocal&&local!==stations.length)||(body.filters.large_pads&&large!==stations.length))
      console.log('::warning::Verify station coverage for '+label+'.');
  }catch{
    console.log('::warning::Public station search unavailable for '+label+'.');
  }
}

const same=normalizeLoopSearch({scope:'same',startSystem:'Sol',minPad:0},{});
await sample('same system',buildSpanshLoopSnapshotBody(same),normalizeSnapshotStation,200,true);
const radius=normalizeLoopSearch({scope:'radius',radiusLy:25,startSystem:'Sol',minPad:3},{});
let baselineProfit=null;
await sample('large pad radius',buildSpanshLoopSnapshotBody(radius),normalizeSnapshotStation,300,false,{
  select:(stations,limit)=>{
    baselineProfit=optimizeTradeLoops(stations.slice(0,limit),radius)[0]?.loopProfit??null;
    return selectLoopCandidates(stations,radius,limit);
  },
  report:(stations,coverage)=>console.log('Loop shortlist comparison',JSON.stringify({
    nearestSampleProfit:baselineProfit,shortlistProfit:optimizeTradeLoops(stations,radius)[0]?.loopProfit??null,
    sampled:coverage.sampled??coverage.usable,ranked:coverage.usable,
  })),
});
const market=normalizeMarketSearch({referenceSystem:'Sol',direction:'sell',commodity:'Gold',radiusLy:50,
  minPad:3,maxAgeMinutes:20160},{});
let focusBody=null,before=null,focusedRows=0,matchingRows=0;
await sample('commodity',buildSpanshSearchBody(market),row=>{
  const observation=normalizeSpanshObservation(row,market);
  if(focusBody&&observation){
    focusedRows++;
    if(observation.sellPrice>=focusBody.filters.marketplace[0].sell_price.value[0])matchingRows++;
  }
  return observation;
},300,false,{
  focus:(body,rows)=>{
    before=filterAndSortObservations(rows,market)[0]?.sellPrice??null;
    focusBody=buildSpanshOpportunityBody(market,body,rows);
    return focusBody;
  },
  report:(stations,coverage)=>console.log('Commodity opportunity comparison',JSON.stringify({
    firstTwoPagesBest:before,focusedBest:filterAndSortObservations(stations,market)[0]?.sellPrice??null,
    focused:coverage.focused===true,focusedRows,matchingRows,
  })),
});
