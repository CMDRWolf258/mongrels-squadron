// Read-only station search checks. Fixed public systems, no member requests,
// credentials or site bindings. Never write raw responses to the CI log.
import {buildSpanshLoopSnapshotBody,normalizeLoopSearch,normalizeSnapshotStation} from '../lib/trade-loop-finder.js';
import {buildSpanshSearchBody,normalizeMarketSearch,normalizeSpanshObservation} from '../lib/trade-market.js';
import {setTimeout as wait} from 'node:timers/promises';

async function sample(label,body,previous=new Set(),normalize=normalizeSnapshotStation){
  await wait(400);
  const started=Date.now();
  let response;
  try{
    response=await fetch('https://spansh.co.uk/api/stations/search',{
      method:'POST',headers:{Accept:'application/json','Content-Type':'application/json','User-Agent':'Mongrels-Trader-Outpost/1.0'},
      body:JSON.stringify(body),signal:AbortSignal.timeout(9000),
    });
    if(!response.ok)throw Error();
    const data=await response.json();
    if(!Array.isArray(data.results))throw Error();
    const rows=data.results;
    const ids=new Set(rows.map(s=>String(s.market_id??s.id??'')).filter(Boolean));
    console.log('Station sample',label,JSON.stringify({
      requested:body.size,page:body.page??0,reported:Number(data.count),returned:rows.length,
      unique:ids.size,overlap:[...ids].filter(id=>previous.has(id)).length,
      sameSystem:rows.filter(s=>s.system_name===body.reference_system).length,
      systems:new Set(rows.map(s=>s.system_name)).size,usable:rows.filter(s=>normalize(s)).length,
      large:rows.filter(s=>s.large_pads>0||s.has_large_pad===true).length,
      elapsedMs:Date.now()-started,
    }));
    return ids;
  }catch{
    console.log('::warning::Station sample inconclusive for '+label+' (HTTP '+(response?.status||'unavailable')+').');
    return new Set();
  }
}
const same=buildSpanshLoopSnapshotBody(normalizeLoopSearch({scope:'same',startSystem:'Sol'},{}));
const radius=buildSpanshLoopSnapshotBody(normalizeLoopSearch({scope:'radius',radiusLy:25,startSystem:'Sol'},{}));
const first=await sample('radius first',{...radius,size:10,page:0});
await sample('radius second',{...radius,size:10,page:1},first);
await sample('name filter',same);
await sample('distance zero',{...radius,filters:{...radius.filters,distance:{min:'0',max:'0'}}});
await sample('large pads',{...radius,size:20,filters:{...radius.filters,large_pads:{value:[1,999],comparison:'<=>'}}});
const market=normalizeMarketSearch({referenceSystem:'Sol',direction:'sell',commodity:'Gold',radiusLy:50,maxAgeMinutes:20160},{});
const commodity=buildSpanshSearchBody(market);
const markets=await sample('commodity first',{...commodity,size:10},new Set(),s=>normalizeSpanshObservation(s,market));
await sample('commodity second',{...commodity,size:10,page:1},markets,s=>normalizeSpanshObservation(s,market));
