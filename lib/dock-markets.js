// Optional member-authorized Frontier lookup for an accepted Scout Docked report.
// The journal writer does not wait on Frontier. Public EDDN is a separate member opt-in.
import { observedItems, prepareInventory, saveInventory } from './station-stock.js';
import { getAccount, ensureAccessToken, userAgent } from './frontier.js';
import { recordScoutMarketSnapshot } from './trade-market.js';
import { readScoutMarketRecords } from './scout-market-storage.js';
import { eddnDockContext, publicDockPayload, publishPublicDock } from './eddn-dock-market.js';

const key=s=>typeof s==='string'?s.trim().toLowerCase():'';
const id=v=>typeof v==='string'&&/^[1-9]\d{0,19}$/.test(v)?v:
  Number.isSafeInteger(v)&&v>0?String(v):'';
const station=s=>key(s).replace(/[ +]+$/,'');
const tables={prices:'scout_dock_markets_v1',equipment:'scout_dock_equipment_v1',public:'scout_dock_eddn_v1'};
const tracked={prices:new WeakSet(),equipment:new WeakSet(),public:new WeakSet()};
const fail=(reason,retryable=false)=>{throw Object.assign(new Error('dock market'),{reason,retryable});};
const eligible=account=>Boolean(id(account?.commanderId)&&key(account?.commander)&&
  key(account.commander)!=='unknown cmdr'&&Number.isFinite(Date.parse(account.authorizedAt)));
const match=(row,account)=>eligible(account)&&row?.linked===account.authorizedAt&&row.cmdr===id(account.commanderId);
const ready=env=>env.SCOUT_MARKET_STORE_MODE==='durable'&&!!env.ACTIVITY_STORE&&!!env.FRONTIER_CLIENT_ID;
const enabled=(row,account)=>match(row,account)&&row.enabled===1;

async function database(env,service,create=false){
  if(!Object.hasOwn(tables,service))fail('unavailable');
  const table=tables[service];
  const db=env.SCOUT_AUTH_DB;
  if(!db?.prepare)fail('unavailable');
  if(!tracked[service].has(db)){
    if(!create&&!await db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name=?").bind(table).first())return null;
    if(create)await db.prepare(`CREATE TABLE IF NOT EXISTS ${table} (
      owner TEXT PRIMARY KEY, cmdr TEXT NOT NULL, linked TEXT NOT NULL,
      enabled INTEGER NOT NULL, generation TEXT NOT NULL, since_ms INTEGER NOT NULL,
      last_ms INTEGER NOT NULL DEFAULT 0, dock_ms INTEGER NOT NULL DEFAULT 0,
      station TEXT, result TEXT, observed TEXT, count INTEGER${service==='equipment'?', ships INTEGER, modules INTEGER':''})`).run();
    tracked[service].add(db);
  }
  return db;
}
const lookup=(db,service,owner)=>db&&db.prepare(`SELECT * FROM ${tables[service]} WHERE owner=?`).bind(owner).first();

export async function dockMarketStatus(env,owner,account,service='prices'){
  if(!eligible(account)||!env.SCOUT_AUTH_DB?.prepare)return {available:false,enabled:false};
  try{
    const row=await lookup(await database(env,service),service,owner);
    const on=enabled(row,account);
    const last=on&&row.last_ms?{station:row.station,attempt:new Date(row.last_ms).toISOString(),
      result:row.result==='checking'&&Date.now()-row.last_ms>45000?'interrupted':row.result,
      observedAt:row.observed,...(service==='equipment'?{ships:row.ships,modules:row.modules}:{commodityCount:row.count})}:null;
    return {available:ready(env),enabled:on,last,authorizedAt:account.authorizedAt};
  }catch{return {available:false,enabled:null};}
}

export async function setDockMarkets(env,owner,account,on,expected,service='prices'){
  if(!Object.hasOwn(tables,service))return false;
  const table=tables[service];
  if(!eligible(account)||expected!==account.authorizedAt||typeof on!=='boolean')return false;
  if(on&&(!ready(env)||account.autoSyncReauthRequired))return false;
  const db=await database(env,service,on);
  if(!on){
    if(!db)return true;
    await db.prepare(`DELETE FROM ${table} WHERE owner=? AND linked=? AND cmdr=?`)
      .bind(owner,expected,id(account.commanderId)).run();
    return true;
  }
  if(service==='equipment')await prepareInventory(db);
  // Retry of an enable action must not reset a live cooldown or discard a receipt.
  await db.prepare(`INSERT INTO ${table}(owner,cmdr,linked,enabled,generation,since_ms)
    VALUES(?,?,?,1,?,?) ON CONFLICT(owner) DO UPDATE SET cmdr=excluded.cmdr, linked=excluded.linked,
    enabled=1,generation=excluded.generation,since_ms=excluded.since_ms,last_ms=0,dock_ms=0,
    station=NULL,result=NULL,observed=NULL,count=NULL
    WHERE linked<>excluded.linked OR cmdr<>excluded.cmdr OR enabled<>1`)
    .bind(owner,id(account.commanderId),expected,crypto.randomUUID(),Date.now()).run();
  return true;
}

export async function clearDockMarkets(env,owner){
  if(!env.SCOUT_AUTH_DB?.prepare)return;
  await Promise.all(Object.entries(tables).map(async ([service,table])=>{
    const db=await database(env,service);
    if(db)await db.prepare(`DELETE FROM ${table} WHERE owner=?`).bind(owner).run();
  }));
}

const MAX_SIZE=2*1024*1024;
const FETCH_TIMEOUT_MS=4500, RETRY_DELAY_MS=2500, VISIT_WINDOW_MS=90000;
// Conservative background budget, including the settle delay, downstream read
// and potential EDDN POST. Do not add another background job or retry a write.
const WORK_WINDOW_MS=28000, EDDN_TIMEOUT_MS=6500;
function dockReadRecovery(start,dock){
  let used=false;
  const within=(following=0)=>Date.now()+RETRY_DELAY_MS+FETCH_TIMEOUT_MS+following<=
    Math.min(start+WORK_WINDOW_MS,dock+VISIT_WINDOW_MS);
  return async (read,verify,following=0)=>{
    try{return await read();}
    catch(error){
      if(used||error?.retryable!==true||!within(following))throw error;
      used=true;
      await new Promise(resolve=>setTimeout(resolve,RETRY_DELAY_MS));
      if(Date.now()+FETCH_TIMEOUT_MS+following>Math.min(start+WORK_WINDOW_MS,dock+VISIT_WINDOW_MS))throw error;
      await verify();
      if(Date.now()+FETCH_TIMEOUT_MS+following>Math.min(start+WORK_WINDOW_MS,dock+VISIT_WINDOW_MS))throw error;
      return read();
    }
  };
}
async function getDocument(env,token,path,earliest){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),FETCH_TIMEOUT_MS);
  try{
    const reply=await fetch('https://companion.orerve.net'+path,{
      headers:{Authorization:'Bearer '+token,Accept:'application/json','User-Agent':userAgent(env),'Cache-Control':'no-cache'},
      redirect:'error',signal:controller.signal,cache:'no-store',
    });
    if(reply.status===401||reply.status===403)fail('access');
    if(reply.status===429)fail('rate_limited');
    if(reply.status!==200||!reply.body||Number(reply.headers.get('content-length'))>MAX_SIZE)fail('frontier');
    const reader=reply.body.getReader(), decoder=new TextDecoder('utf-8',{fatal:true});
    let text='',size=0;
    for(;;){
      const {value,done}=await reader.read();
      if(done)break;
      size+=value.byteLength;
      if(size>MAX_SIZE){controller.abort();fail('frontier');}
      text+=decoder.decode(value,{stream:true});
    }
    const data=JSON.parse(text+decoder.decode());
    const raw=data.timestamp??reply.headers.get('date');
    const time=typeof raw==='string'?Date.parse(raw):NaN;
    // Retry only a plausibly stale/cached response, not invalid/future time.
    const now=Date.now();
    if(!Number.isFinite(time)||time>now+5000)fail('stale');
    if(time<earliest||now-time>120000||Number(reply.headers.get('age'))>0)fail('stale',true);
    return {data,time};
  }catch(error){
    if(error?.reason)throw error;
    fail('frontier');
  }finally{clearTimeout(timer);}
}

function amount(v){
  if(typeof v==='string'&&/^\d+$/.test(v))v=Number(v);
  if(!Number.isSafeInteger(v)||v<0)fail('invalid_market');
  return v;
}

function quantity(value,bracket){
  const available=amount(value),level=amount(bracket);
  if(level>3)fail('invalid_market');
  // Frontier sometimes leaves a quantity on a side with no open orders.
  return level===0?0:available;
}

export function dockCommodities(items){
  if(!Array.isArray(items)||!items.length||items.length>500)fail('invalid_market');
  const names=new Set(),rows=[];
  for(const row of items){
    if(!row||typeof row!=='object'||!key(row.categoryname)||!key(row.name))fail('invalid_market');
    if(row.legality||key(row.categoryname)==='nonmarketable'||['drones','limpets'].includes(key(row.name)))continue;
    const name=row.name.trim(),symbol=key(name).replace(/[ _-]/g,'');
    if(!/[a-z0-9]/i.test(symbol)||name.length>100||names.has(symbol)||rows.length>=250)fail('invalid_market');
    names.add(symbol);
    rows.push({name,category:row.categoryname.trim(),buyPrice:amount(row.buyPrice),
      sellPrice:amount(row.sellPrice),supply:quantity(row.stock,row.stockBracket),demand:quantity(row.demand,row.demandBracket),
      meanPrice:amount(row.meanPrice)});
  }
  if(!rows.length)fail('invalid_market');
  return rows;
}

const offers=value=>[1,'1',true].includes(value);
function verifyStation(data,visit){
  if(id(data.id)!==visit.marketId||
     (data.name!=null&&station(data.name)!==station(visit.stationName))||
     (data.systemName!=null&&key(data.systemName)!==key(visit.system)))fail('identity');
}

async function priceReader(env,visit,dockTime){
  const read=async()=>{
    const {markets}=await readScoutMarketRecords(env,{marketIds:[visit.marketId]});
    const prior=markets.find(r=>r.marketId===visit.marketId);
    if(prior&&Date.parse(prior.observedAt)>=dockTime)fail('already_current');
    if(prior&&(key(prior.systemName)!==key(visit.system)||station(prior.stationName)!==station(visit.stationName)))fail('identity');
    return prior;
  };
  await read();
  return read;
}

async function collectPrices(env,visit,market,time,check,read){
  const commodities=dockCommodities(market.commodities);
  // Prefer a direct Market.json if one arrived during the two lookups.
  const prior=await read();
  await check();
  const result=await recordScoutMarketSnapshot(env,{
    systemName:visit.system,systemAddress:visit.systemId64,stationName:visit.stationName,
    marketId:visit.marketId,stationType:visit.stationType,distanceToArrivalLs:visit.distanceToArrivalLs,
    observedAt:new Date(time).toISOString(),commodities,
    starPos:visit.starPos??(prior?.systemCoordsSource==='scout'?[prior.systemX,prior.systemY,prior.systemZ]:null),
    maxLandingPadSize:visit.maxLandingPadSize??prior?.observedPadSize,
  },{frontierDock:true});
  if(result.error)fail(result.error==='invalid_market_snapshot'?'invalid_market':'storage');
  return {result:result.stored?'stored':'already_current',observed:result.observedAt,count:result.commodityCount};
}

async function noDirectMarket(env,visit,dock){
  const {markets}=await readScoutMarketRecords(env,{marketIds:[visit.marketId]});
  const prior=markets.find(r=>r.marketId===visit.marketId);
  if(prior&&(key(prior.systemName)!==key(visit.system)||station(prior.stationName)!==station(visit.stationName)))fail('identity');
  // A private receipt never proves EDDN acceptance. This only avoids
  // redundant automatic uploads when a newer direct panel was captured.
  if(prior?.source==='Mongrel Scout'&&Date.parse(prior.observedAt)>=dock)fail('direct_market');
}
async function collectPublic(env,visit,market,time,dock,check,claim){
  const payload=publicDockPayload(visit,market,time,claim);
  await noDirectMarket(env,visit,dock);
  await check();
  if(Date.now()-dock>VISIT_WINDOW_MS||time>Date.now()||Date.now()-time>120000)fail('stale');
  // Only this separately claimed service can send the schema allowlist.
  return publishPublicDock(payload);
}

async function collectEquipment(env,visit,token,dockTime,check,claim,services){
  const requested=[];
  if(offers(services?.shipyard))requested.push('ships');
  if(offers(services?.outfitting))requested.push('modules');
  if(!requested.length)fail('no_equipment');
  const {data,time}=await getDocument(env,token,'/shipyard',dockTime);
  verifyStation(data,visit);
  const counts={ships:null,modules:null};
  let incomplete=false,updated=false,current=false;
  for(const kind of requested){
    const rows=observedItems(kind,kind==='ships'?data.ships?.shipyard_list:data.modules);
    if(!rows){incomplete=true;continue;}
    await check();
    if(await saveInventory(claim.db,visit,time,kind,rows,claim)){
      updated=true;
      counts[kind]=rows.length;
    }else current=true;
  }
  if(!updated&&!current)fail('invalid_equipment');
  // Only count rows actually committed for this observation.
  return {result:incomplete?'partial':updated?'stored':'already_current',
    observed:updated?new Date(time).toISOString():null,...counts};
}

async function renew(env,owner,account){
  let token;
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),FETCH_TIMEOUT_MS);
  try{
    const access=await ensureAccessToken(null,env,owner,account,{signal:controller.signal});
    token=access.accessToken;
  }catch(error){
    if(error?.message==='frontier_refresh_pending')fail('renewing');
    if(error?.message==='frontier_account_changed')fail('changed');
    fail(error?.message==='frontier_reauthorization_required'?'access':'frontier');
  }finally{clearTimeout(timer);}
  return token;
}

async function reserve(env,service,owner,account,visit,start,dock){
  const db=await database(env,service);
  const row=await lookup(db,service,owner);
  if(!enabled(row,account)||dock<row.since_ms)return null;
  const table=tables[service];
  const permit=await db.prepare(`UPDATE ${table} SET last_ms=?,dock_ms=?,station=?,
      result='checking',observed=NULL,count=NULL${service==='equipment'?',ships=NULL,modules=NULL':''}
      WHERE owner=? AND generation=? AND enabled=1
      AND last_ms<=? AND dock_ms<?`).bind(start,dock,visit.stationName,owner,row.generation,start-60000,dock).run();
  return permit.meta?.changes===1?{db,service,owner,generation:row.generation,last_ms:start}:null;
}

async function finish(claim,status){
  const {db,service,owner,generation,last_ms}=claim;
  const extra=service==='equipment'?[status.ships??null,status.modules??null]:[];
  await db.prepare(`UPDATE ${tables[service]} SET result=?,observed=?,count=?${extra.length?',ships=?,modules=?':''}
    WHERE owner=? AND generation=? AND last_ms=?`).bind(status.result,status.observed??null,
      status.count??null,...extra,owner,generation,last_ms).run();
}

async function attempt(action){
  try{return await action();}
  catch(error){return {result:error?.reason||'storage'};}
}

// One shared profile lookup per dock (with at most one read retry). Each service has an independent consent,
// receipt, cooldown and error path. A direct market capture skips prices only.
export async function collectDockMarket(env,auth,visit,stillAuthorized){
  const owner=auth.ownerId, start=Date.now(),dock=Date.parse(visit.observedAt);
  if(!ready(env)||!owner||!key(auth.ownerCommander)||visit.event!=='Docked'||!id(visit.marketId)||
      !Number.isFinite(dock)||dock>start+5000||start-dock>VISIT_WINDOW_MS||!visit.stationType||
      /carrier|megaship|squadron|colonisation|colonization/i.test(visit.stationType))return;
  const original=await getAccount(env,owner);
  if(!eligible(original)||key(original.commander)!==key(auth.ownerCommander))return;
  const candidates=Object.keys(tables).filter(service=>service!=='public'||eddnDockContext(visit.eddnDock)!==null);
  const claims=(await Promise.all(candidates.map(service=>
    reserve(env,service,owner,original,visit,start,dock).catch(()=>null)))).filter(Boolean);
  if(!claims.length)return;
  const check=async claim=>{
    if(Date.now()-dock>VISIT_WINDOW_MS)fail('stale');
    const [account,current,valid]=await Promise.all([getAccount(env,owner),
      lookup(claim.db,claim.service,owner),stillAuthorized()]);
    if(!valid||!ready(env)||!enabled(current,account)||current.generation!==claim.generation||
        current.last_ms!==start||key(account.commander)!==key(auth.ownerCommander))fail('changed');
    if(account.autoSyncReauthRequired)fail('access');
    if(Date.now()-dock>VISIT_WINDOW_MS)fail('stale');
    return account;
  };
  const delay=dock+7000-Date.now();
  if(delay>0)await new Promise(resolve=>setTimeout(resolve,delay));
  let read;
  const prices=claims.find(c=>c.service==='prices');
  if(prices){
    const preflight=await attempt(async()=>{read=await priceReader(env,visit,dock);});
    if(preflight){
      await finish(prices,preflight).catch(()=>{});
      claims.splice(claims.indexOf(prices),1);
    }
  }
  const publicClaim=claims.find(c=>c.service==='public');
  if(publicClaim){
    const preflight=await attempt(()=>noDirectMarket(env,visit,dock));
    if(preflight){
      await finish(publicClaim,preflight).catch(()=>{});
      claims.splice(claims.indexOf(publicClaim),1);
    }
  }
  if(!claims.length)return;
  // A withdrawal on one service must not cancel the other valid claim.
  const activeFor=async group=>{
    const checked=await Promise.allSettled(group.map(check));
    const active=checked.find(r=>r.status==='fulfilled');
    if(!active)throw checked[0]?.reason??Object.assign(new Error('dock market'),{reason:'changed'});
    return active.value;
  };
  const anyActive=()=>activeFor(claims);
  const retryRead=dockReadRecovery(start,dock);
  const marketClaims=claims.filter(c=>c.service==='prices'||c.service==='public');
  let token,services;
  const failure=await attempt(async()=>{
    const account=await anyActive();
    token=await renew(env,owner,account);
    await anyActive();
    services=await retryRead(async()=>{
      const {data:profile}=await getDocument(env,token,'/profile',dock);
      const port=profile.lastStarport;
      if(id(profile.commander?.id)!==id(original.commanderId)||
         key(profile.commander?.name)!==key(original.commander))fail('identity');
      // A matching commander may still have a cached profile from the prior
      // station. Only a fresh exact same-visit profile can authorize the read.
      if(profile.commander.docked!==true||key(profile.lastSystem?.name)!==key(visit.system)||
         id(port?.id)!==visit.marketId||station(port?.name)!==station(visit.stationName))fail('lag',true);
      return port.services;
    },anyActive,FETCH_TIMEOUT_MS+EDDN_TIMEOUT_MS);
  });
  // Private and public market services share one /market lookup, including its retry,
  // but each independently verifies its consent and handles its own outcome.
  let marketPromise;
  async function getMarket(){
    if(!marketPromise)marketPromise=(async()=>{
      if(!offers(services?.commodities))fail('no_market');
      const observed=await retryRead(()=>getDocument(env,token,'/market',dock),
        ()=>activeFor(marketClaims),EDDN_TIMEOUT_MS);
      verifyStation(observed.data,visit);
      if(observed.data.lastSystem?.name!=null&&key(observed.data.lastSystem.name)!==key(visit.system))fail('identity');
      if(observed.data.lastStarport?.name!=null&&station(observed.data.lastStarport.name)!==station(visit.stationName))fail('identity');
      if(observed.data.lastStarport?.id!=null&&id(observed.data.lastStarport.id)!==visit.marketId)fail('identity');
      return observed;
    })();
    return marketPromise;
  }
  await Promise.allSettled(claims.map(async claim=>{
    const verify=()=>check(claim);
    const status=failure||await attempt(async()=>{
      await verify();
      if(claim.service==='equipment')return collectEquipment(env,visit,token,dock,verify,claim,services);
      const {data,time}=await getMarket();
      if(claim.service==='public')return collectPublic(env,visit,data,time,dock,verify,claim);
      return collectPrices(env,visit,data,time,verify,read);
    });
    await finish(claim,status);
  }));
}
