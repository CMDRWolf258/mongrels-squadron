// Optional member-authorized Frontier lookup for an accepted Scout Docked report.
// The journal writer does not wait on Frontier. No CAPI payload goes to EDDN.
import { getAccount, ensureAccessToken, userAgent } from './frontier.js';
import { recordScoutMarketSnapshot } from './trade-market.js';
import { readScoutMarketRecords } from './scout-market-storage.js';

const key=s=>typeof s==='string'?s.trim().toLowerCase():'';
const id=v=>typeof v==='string'&&/^[1-9]\d{0,19}$/.test(v)?v:
  Number.isSafeInteger(v)&&v>0?String(v):'';
const station=s=>key(s).replace(/[ +]+$/,'');
const tracked=new WeakSet();
const fail=reason=>{throw Object.assign(new Error('dock market'),{reason});};
const eligible=account=>Boolean(id(account?.commanderId)&&key(account?.commander)&&
  key(account.commander)!=='unknown cmdr'&&Number.isFinite(Date.parse(account.authorizedAt)));
const match=(row,account)=>eligible(account)&&row?.linked===account.authorizedAt&&row.cmdr===id(account.commanderId);
const ready=env=>env.SCOUT_MARKET_STORE_MODE==='durable'&&!!env.ACTIVITY_STORE&&!!env.FRONTIER_CLIENT_ID;
const enabled=(row,account)=>match(row,account)&&row.enabled===1;

async function database(env,create=false){
  const db=env.SCOUT_AUTH_DB;
  if(!db?.prepare)fail('unavailable');
  if(!tracked.has(db)){
    if(!create&&!await db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name='scout_dock_markets_v1'").first())return null;
    if(create)await db.prepare(`CREATE TABLE IF NOT EXISTS scout_dock_markets_v1 (
      owner TEXT PRIMARY KEY, cmdr TEXT NOT NULL, linked TEXT NOT NULL,
      enabled INTEGER NOT NULL, generation TEXT NOT NULL, since_ms INTEGER NOT NULL,
      last_ms INTEGER NOT NULL DEFAULT 0, dock_ms INTEGER NOT NULL DEFAULT 0,
      station TEXT, result TEXT, observed TEXT, count INTEGER)`).run();
    tracked.add(db);
  }
  return db;
}
const lookup=(db,owner)=>db&&db.prepare('SELECT * FROM scout_dock_markets_v1 WHERE owner=?').bind(owner).first();

export async function dockMarketStatus(env,owner,account){
  if(!eligible(account)||!env.SCOUT_AUTH_DB?.prepare)return {available:false,enabled:false};
  try{
    const row=await lookup(await database(env),owner);
    const on=enabled(row,account);
    const last=on&&row.last_ms?{station:row.station,attempt:new Date(row.last_ms).toISOString(),
      result:row.result==='checking'&&Date.now()-row.last_ms>45000?'interrupted':row.result,
      observedAt:row.observed,commodityCount:row.count}:null;
    return {available:ready(env),enabled:on,last,authorizedAt:account.authorizedAt};
  }catch{return {available:false,enabled:null};}
}

export async function setDockMarkets(env,owner,account,on,expected){
  if(!eligible(account)||expected!==account.authorizedAt||typeof on!=='boolean')return false;
  if(on&&(!ready(env)||account.autoSyncReauthRequired))return false;
  const db=await database(env,on);
  if(!on){
    if(!db)return true;
    await db.prepare('DELETE FROM scout_dock_markets_v1 WHERE owner=? AND linked=? AND cmdr=?')
      .bind(owner,expected,id(account.commanderId)).run();
    return true;
  }
  // Retry of an enable action must not reset a live cooldown or discard a receipt.
  await db.prepare(`INSERT INTO scout_dock_markets_v1(owner,cmdr,linked,enabled,generation,since_ms)
    VALUES(?,?,?,1,?,?) ON CONFLICT(owner) DO UPDATE SET cmdr=excluded.cmdr, linked=excluded.linked,
    enabled=1,generation=excluded.generation,since_ms=excluded.since_ms,last_ms=0,dock_ms=0,
    station=NULL,result=NULL,observed=NULL,count=NULL
    WHERE linked<>excluded.linked OR cmdr<>excluded.cmdr OR enabled<>1`)
    .bind(owner,id(account.commanderId),expected,crypto.randomUUID(),Date.now()).run();
  return true;
}

export async function clearDockMarkets(env,owner){
  const db=env.SCOUT_AUTH_DB?.prepare&&await database(env);
  if(db)await db.prepare('DELETE FROM scout_dock_markets_v1 WHERE owner=?').bind(owner).run();
}

const MAX_SIZE=2*1024*1024;
async function getDocument(env,token,path,earliest){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),4500);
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
    if(!Number.isFinite(time)||time<earliest||time>Date.now()+5000||
        Date.now()-time>120000||Number(reply.headers.get('age'))>0)fail('stale');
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

async function collect(env,auth,visit,db,row,claimTime,stillAuthorized){
  const owner=auth.ownerId, dockTime=Date.parse(visit.observedAt);
  const check=async()=>{
    const [account,current,valid]=await Promise.all([getAccount(env,owner),lookup(db,owner),stillAuthorized()]);
    if(!valid||!ready(env)||!enabled(current,account)||current.generation!==row.generation||
        current.last_ms!==claimTime||key(account.commander)!==key(auth.ownerCommander))fail('changed');
    if(account.autoSyncReauthRequired)fail('access');
    return account;
  };
  const account=await check();
  const read=async()=>{
    const {markets}=await readScoutMarketRecords(env,{marketIds:[visit.marketId]});
    const prior=markets.find(r=>r.marketId===visit.marketId);
    if(prior&&Date.parse(prior.observedAt)>=dockTime)fail('already_current');
    if(prior&&(key(prior.systemName)!==key(visit.system)||station(prior.stationName)!==station(visit.stationName)))fail('identity');
    return prior;
  };
  await read();
  let token;
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),4500);
  try{
    const access=await ensureAccessToken(null,env,owner,account,{signal:controller.signal});
    token=access.accessToken;
  }catch(error){
    if(error?.message==='frontier_refresh_pending')fail('renewing');
    if(error?.message==='frontier_account_changed')fail('changed');
    fail(error?.message==='frontier_reauthorization_required'?'access':'frontier');
  }finally{clearTimeout(timer);}
  await check();
  const {data:profile}=await getDocument(env,token,'/profile',dockTime);
  const port=profile.lastStarport;
  if(id(profile.commander?.id)!==row.cmdr||key(profile.commander?.name)!==key(account.commander))fail('identity');
  if(profile.commander.docked!==true||key(profile.lastSystem?.name)!==key(visit.system)||
      id(port?.id)!==visit.marketId||station(port?.name)!==station(visit.stationName))fail('lag');
  if(![true,1,'1'].includes(port.services?.commodities))fail('no_market');
  await check();
  const {data:market,time}=await getDocument(env,token,'/market',dockTime);
  if(id(market.id)!==visit.marketId||(market.name!=null&&station(market.name)!==station(visit.stationName))||
      (market.systemName!=null&&key(market.systemName)!==key(visit.system)))fail('identity');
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

// One conditional D1 update reserves each visit across devices and concurrent
// Pages invocations. Keep only the most recent attempt for this authorization.
export async function collectDockMarket(env,auth,visit,stillAuthorized){
  const owner=auth.ownerId, start=Date.now(),dock=Date.parse(visit.observedAt);
  if(!ready(env)||!owner||!key(auth.ownerCommander)||visit.event!=='Docked'||!id(visit.marketId)||
      !Number.isFinite(dock)||dock>start+5000||start-dock>90000||!visit.stationType||
      /carrier|megaship|squadron|colonisation|colonization/i.test(visit.stationType))return;
  const db=await database(env);
  const row=await lookup(db,owner);
  if(!row?.enabled||dock<row.since_ms)return;
  const account=await getAccount(env,owner);
  if(!enabled(row,account)||key(auth.ownerCommander)!==key(account.commander))return;
  const permit=await db.prepare(`UPDATE scout_dock_markets_v1 SET last_ms=?,dock_ms=?,station=?,
      result='checking',observed=NULL,count=NULL WHERE owner=? AND generation=? AND enabled=1
      AND last_ms<=? AND dock_ms<?`).bind(start,dock,visit.stationName,owner,row.generation,start-60000,dock).run();
  if(permit.meta?.changes!==1)return;
  let status;
  try{
    // Allow Frontier to settle without holding the journal response open.
    const delay=dock+7000-Date.now();
    if(delay>0)await new Promise(resolve=>setTimeout(resolve,delay));
    status=await collect(env,auth,visit,db,row,start,stillAuthorized);
  }catch(error){
    status={result:error?.reason||'storage'};
  }
  await db.prepare(`UPDATE scout_dock_markets_v1 SET result=?,observed=?,count=?
    WHERE owner=? AND generation=? AND last_ms=?`).bind(status.result,status.observed??null,
      status.count??null,owner,row.generation,start).run();
}
