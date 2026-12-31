// Optional private read-only service. Never write public prices to Scout's store.
import {ARDENT_SOURCE,marketSymbol} from './trade-ardent.js';
import {isRareTradeCommodity} from './trade-rares.js';

export const EDDN_SOURCE='Direct EDDN';
const LIMIT=2*1024*1024;
const validNumber=n=>Number.isSafeInteger(n)&&n>=0&&n<=2147483647;
const norm=s=>typeof s==='string'?s.trim().replace(/\s+/g,' ').toLowerCase():'';
const eligible=s=>!s.carrier&&!/carrier|mega[ -]?ship/i.test(s.stationType||'')
  &&/^[1-9][0-9]{0,18}$/.test(s.marketId)&&norm(s.stationName)&&norm(s.systemName);

async function lookup(service,ids,signal){
  const response=await service.fetch('https://eddn.internal/lookup',{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ids}),signal,
  });
  if(!response.ok||!response.body||Number(response.headers.get('Content-Length'))>LIMIT){
    await response.body?.cancel();
    throw Error('eddn_lookup_unavailable');
  }
  const reader=response.body.getReader(), decoder=new TextDecoder('utf-8',{fatal:true});
  let size=0, text='';
  try{
    while(true){
      const {done,value}=await reader.read();
      if(done)break;
      size+=value.byteLength;
      if(size>LIMIT){await reader.cancel();throw Error('eddn_oversize');}
      text+=decoder.decode(value,{stream:true});
    }
  }finally{reader.releaseLock();}
  const body=JSON.parse(text+decoder.decode());
  if(body.online!==true||typeof body.partial!=='boolean'||!Array.isArray(body.stations)||
     body.stations.length>ids.length)throw Error('eddn_unavailable');
  return body;
}

function checkedMarkets(report,ids,now){
  const markets=new Map();
  for(const row of report.stations){
    if(!ids.includes(row?.id)||markets.has(row.id)||!norm(row.system)||!norm(row.station)
        ||!Number.isSafeInteger(row.observed)||row.observed>now||row.observed<now-86400000
        ||!row.orders||Array.isArray(row.orders)||typeof row.orders!=='object')throw Error('eddn_invalid');
    const keys=Object.keys(row.orders);
    if(!keys.length||keys.length>512||keys.some(k=>!/^([a-z0-9]{1,100})$/.test(k)||
        !Array.isArray(row.orders[k])||row.orders[k].length!==4||!row.orders[k].every(validNumber)))
      throw Error('eddn_invalid_orders');
    markets.set(row.id,row);
  }
  return markets;
}

export async function comparePublicMarkets(env,stations,{timeoutMs=900}={}){
  const mode=env?.EDDN_MARKET_MODE;
  if(mode!=='compare'&&mode!=='live')return {stations};
  const all=[...new Set(stations.filter(eligible).map(s=>String(s.marketId)))];
  const ids=all.slice(0,200);
  if(!ids.length)return {stations};
  const controller=new AbortController();
  let timer;
  try{
    const deadline=new Promise((_,reject)=>{
      timer=setTimeout(()=>{controller.abort();reject(Error('eddn_timeout'));},Math.min(900,timeoutMs));
    });
    const report=await Promise.race([lookup(env.EDDN_MARKETS,ids,controller.signal),deadline]);
    const markets=checkedMarkets(report,ids,Date.now());
    const summary={mode,status:report.partial||all.length>ids.length?'partial':'checked',checked:ids.length,
      matched:0,newerStations:0,newerOrders:0,changedOrders:0,clearedOrders:0,
      compared:0,sameTime:0,sameTimePriceMismatch:0,sameTimeQuantityMismatch:0,
      exactMatches:0,existingNewer:0,newerByOverOneHour:0,fromArdent:0,fromSpansh:0};
    const result=stations.map(station=>{
      const row=markets.get(String(station.marketId));
      if(!row||!eligible(station)||norm(station.systemName)!==norm(row.system)
           ||norm(station.stationName)!==norm(row.station))return station;
      summary.matched++;
      let updated=false;
      const timestamp=new Date(row.observed).toISOString();
      // Only refresh existing, unambiguous public commodities. Missing orders
      // have no evidence of a new price. An explicit zero is authoritative.
      const ambiguous=new Set(), keys=new Set();
      for(const item of station.market){
        const key=marketSymbol(item.commodity);
        if(keys.has(key))ambiguous.add(key);
        keys.add(key);
      }
      const market=station.market.map(item=>{
        const key=marketSymbol(item.commodity);
        if(ambiguous.has(key)||!Object.hasOwn(row.orders,key)||isRareTradeCommodity(item.commodity))return item;
        const delta=row.observed-Date.parse(item.observedAt||station.observedAt);
        if(!Number.isFinite(delta))return item;
        const [buyPrice,sellPrice,supply,demand]=row.orders[key];
        const pricesDiffer=item.buyPrice!==buyPrice||item.sellPrice!==sellPrice;
        const quantitiesDiffer=item.supply!==supply||item.demand!==demand;
        summary.compared++;
        if(item.source===ARDENT_SOURCE)summary.fromArdent++;
        if(item.source==='Spansh')summary.fromSpansh++;
        if(delta===0){
          summary.sameTime++;
          if(pricesDiffer)summary.sameTimePriceMismatch++;
          if(quantitiesDiffer)summary.sameTimeQuantityMismatch++;
          if(!pricesDiffer&&!quantitiesDiffer)summary.exactMatches++;
          return item;
        }
        if(delta<0){summary.existingNewer++;return item;}
        if(delta>3600000)summary.newerByOverOneHour++;
        updated=true;
        summary.newerOrders++;
        if(pricesDiffer||quantitiesDiffer)summary.changedOrders++;
        if((item.supply>0&&supply===0)||(item.demand>0&&demand===0))summary.clearedOrders++;
        return mode==='compare'?item:{...item,buyPrice,sellPrice,supply,demand,observedAt:timestamp,source:EDDN_SOURCE};
      });
      if(updated)summary.newerStations++;
      if(!updated||mode==='compare')return station;
      // Never relabel an untouched order with this station's new timestamp.
      const dated=market.map(item=>item.observedAt?item:{...item,observedAt:station.observedAt});
      const oldest=Math.min(...dated.map(item=>Date.parse(item.observedAt)));
      return {...station,market:dated,observedAt:Number.isFinite(oldest)?new Date(oldest).toISOString():station.observedAt};
    });
    return {stations:mode==='compare'?stations:result,summary};
  }catch{
    return {stations,summary:{mode,status:'unavailable'}};
  }finally{clearTimeout(timer);}
}

export function publicMarketNote(summary){
  if(!summary)return '';
  if(summary.status==='unavailable')return 'Direct EDDN unavailable. Showing the other market sources.';
  const preview=summary.mode==='compare';
  const title=preview?'EDDN comparison':'Direct EDDN';
  const count=summary.compared?
    summary.newerOrders+' of '+summary.compared+' matching orders are newer across '+summary.matched+' matched stations.':
    'No matching orders for the '+summary.checked+' stations checked.';
  return [title+' · '+count,preview?'Rankings are unchanged.':'',summary.status==='partial'?'Partial coverage.':''].filter(Boolean).join(' ');
}
