// Exercise the actual pagination and query builders with fixed public searches.
// No member requests, site bindings, writes, raw station rows or names in logs.
import {buildSpanshLoopSnapshotBody,normalizeLoopSearch,normalizeSnapshotStation} from '../lib/trade-loop-finder.js';
import {buildSpanshSearchBody,normalizeMarketSearch,normalizeSpanshObservation} from '../lib/trade-market.js';
import {readSpanshStations} from '../lib/trade-spansh.js';
import {setTimeout as wait} from 'node:timers/promises';

async function sample(label,body,normalize,limit,expectLocal=false){
  await wait(500);
  const started=Date.now();
  try{
    const {stations,coverage}=await readSpanshStations(body,{
      fetchImpl:fetch,timeoutMs:12000,kind:'probe',expand:true,limit,normalize,
    });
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
await sample('large pad radius',buildSpanshLoopSnapshotBody(radius),normalizeSnapshotStation,300);
const market=normalizeMarketSearch({referenceSystem:'Sol',direction:'sell',commodity:'Gold',radiusLy:50,
  minPad:3,maxAgeMinutes:20160},{});
await sample('commodity',buildSpanshSearchBody(market),row=>normalizeSpanshObservation(row,market),300);
