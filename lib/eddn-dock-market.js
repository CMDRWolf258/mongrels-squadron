// CAPI network publication is limited to the Live commodity/3 schema. No
// credentials, private profile, raw CAPI response, or reward data leave this module.
const SCHEMA='https://eddn.edcd.io/schemas/commodity/3';
const GATEWAY='https://eddn.edcd.io:4430/upload/';
const SOFTWARE='Mongrel Scout Frontier Dock';
const VERSION='1.0.0';
const fail=reason=>{throw Object.assign(new Error('public dock market'),{reason});};
const text=(v,max=120)=>typeof v==='string'&&v.length<=max&&v.trim()&&!/[\x00-\x1f\x7f]/.test(v)?v.trim():null;
const symbol=v=>{const s=text(v,120)?.toLowerCase();return s&&/^[a-z0-9_]+$/.test(s)?s:null;};
function amount(v){
  if(typeof v==='string'&&/^\d+$/.test(v))v=Number(v);
  if(!Number.isSafeInteger(v)||v<0)fail('invalid_market');
  return v;
}
function bracket(v){
  if(v==='')return v;
  const n=amount(v);
  if(n>3)fail('invalid_market');
  return n;
}
// Only fresh native Scout Docked captures carry this marker. Optional flags
// are exactly the game's LoadGame booleans: missing does not mean false.
export function eddnDockContext(value){
  if(!value||typeof value!=='object'||Array.isArray(value)||value.version!==1||
     Object.keys(value).some(k=>!['version','horizons','odyssey'].includes(k)))return null;
  const result={};
  for(const k of ['horizons','odyssey'])if(Object.hasOwn(value,k)){
    if(typeof value[k]!=='boolean')return null;
    result[k]=value[k];
  }
  return result;
}

function publicCommodities(items){
  if(!Array.isArray(items)||!items.length||items.length>500)fail('invalid_market');
  const seen=new Set(),rows=[];
  for(const row of items){
    if(!row||typeof row!=='object'||Array.isArray(row)||!text(row.categoryname)||!text(row.name))fail('invalid_market');
    if(row.legality||row.categoryname.toLowerCase()==='nonmarketable'||['drones','limpets'].includes(row.name.toLowerCase()))continue;
    const name=symbol(row.name);
    if(!name||seen.has(name)||rows.length>=250)fail('invalid_market');
    seen.add(name);
    const clean={name,meanPrice:amount(row.meanPrice),buyPrice:amount(row.buyPrice),
      stock:amount(row.stock),stockBracket:bracket(row.stockBracket),sellPrice:amount(row.sellPrice),
      demand:amount(row.demand),demandBracket:bracket(row.demandBracket)};
    // The schema lists raw reported quantities and bracket states together;
    // do not substitute our website's executable supply/demand normalization.
    if(Array.isArray(row.statusFlags)&&row.statusFlags.length<=16&&row.statusFlags.every(v=>text(v,80))){
      const flags=[...new Set(row.statusFlags.map(v=>text(v,80)))];
      if(flags.length)clean.statusFlags=flags;
    }
    rows.push(clean);
  }
  if(!rows.length)fail('invalid_market'); // ordinary ports only; never invent an empty market
  return rows.sort((a,b)=>a.name.localeCompare(b.name));
}

function list(value){
  const rows=Array.isArray(value)?value:value&&typeof value==='object'?Object.values(value):null;
  return rows&&rows.length<=250?rows:null;
}
function optionalMarketMetadata(market){
  const out={};
  if(Object.hasOwn(market,'economies')){
    const rows=list(market.economies);
    if(rows&&rows.every(r=>r&&text(r.name)&&typeof r.proportion==='number'&&Number.isFinite(r.proportion)&&r.proportion>=0&&r.proportion<=1))
      out.economies=rows.map(r=>({name:text(r.name),proportion:r.proportion}));
  }
  if(Object.hasOwn(market,'prohibited')){
    const rows=list(market.prohibited);
    if(rows&&rows.every(r=>symbol(r)))out.prohibited=[...new Set(rows.map(symbol))].sort();
  }
  return out;
}

export function publicDockPayload(visit,market,time,claim){
  const flags=eddnDockContext(visit.eddnDock), marketId=Number(visit.marketId);
  if(flags===null||!Number.isSafeInteger(marketId)||marketId<=0||
     !text(visit.system,140)||!text(visit.stationName,180)||!text(visit.stationType,80)||
     !Number.isFinite(time)||time>Date.now()||Date.now()-time>120000||
     typeof claim.generation!=='string'||!/^[a-f0-9-]{36}$/i.test(claim.generation))fail('invalid_market');
  // CAPI-derived data use the CAPI source marker, never a journal game build.
  return {$schemaRef:SCHEMA,
    header:{uploaderID:claim.generation,softwareName:SOFTWARE,softwareVersion:VERSION,
      gameversion:'CAPI-Live-market',gamebuild:''},
    message:{systemName:visit.system,stationName:visit.stationName,stationType:visit.stationType,
      marketId,timestamp:new Date(time).toISOString(),commodities:publicCommodities(market.commodities),
      ...flags,...optionalMarketMetadata(market)}};
}

export async function publishPublicDock(payload){
  const body=JSON.stringify(payload);
  if(new TextEncoder().encode(body).length>512*1024)fail('invalid_market');
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),6500);
  try{
    const response=await fetch(GATEWAY,{method:'POST',headers:{'Content-Type':'application/json',
      'User-Agent':'MongrelScout-FrontierDock/'+VERSION},body,redirect:'manual',signal:controller.signal});
    // The response body is not a delivery receipt and is never logged.
    if(response.status!==200)fail(response.status===429?'eddn_rate_limited':response.status===400||response.status===426?'eddn_rejected':'eddn_unavailable');
    return {result:'accepted',observed:payload.message.timestamp,count:payload.message.commodities.length};
  }catch(e){fail(e?.reason||'eddn_unavailable');}
  finally{clearTimeout(timer);}
}
