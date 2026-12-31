import { readSpanshStations, spanshCoverageNote } from './trade-spansh.js';
import { marketReadSelection, marketSystemKey } from './scout-market-storage.js';
import { comparePublicMarkets, EDDN_SOURCE, publicMarketNote } from './trade-eddn.js';
import { ARDENT_SOURCE, ardentStationMetadata, fetchArdentSystemRows, validArdentRow } from './trade-ardent.js';
import { readTradeControl, tradePriorityProfile } from './trade-intelligence.js';
import { readScoutMarketStations } from './trade-market.js';

const STATIC_TRADE_TYPES=[
  'Asteroid base',
  'Coriolis Starport',
  'Dodec Starport',
  'Mega ship',
  'Ocellus Starport',
  'Orbis Starport',
  'Outpost',
  'Planetary Outpost',
  'Planetary Port',
  'Settlement',
];
const CARRIER_TRADE_TYPES=['Drake-Class Carrier'];
const MAX_TWO_LEG_RADIUS=500;
const MAX_THREE_LEG_RADIUS=100;
const MAX_STATIONS=200;
const DEFAULT_CARGO=784;
const DEFAULT_LIMIT=10;
const BULK_DEMAND_MULTIPLIER=4;
const MONGREL_FACTION='Regiment of Imperial Mongrels';

export async function searchTradeLoops(env,input,{fetchImpl=fetch,timeoutMs=20000}={}) {
  const control=await readTradeControl(env);
  const query=normalizeLoopSearch(input,control);
  const snapshot=await fetchTradeLoopSnapshot(query,{env,fetchImpl,timeoutMs,expandPages:true});
  // Direct EDDN is isolated to interactive searches.
  const {stations,summary}=await comparePublicMarkets(env,snapshot.stations);
  const results=optimizeTradeLoops(stations,query);
  const applied=summary?.mode==='live'&&summary.newerOrders>0;
  const staleCount=results.filter(route=>route.needsScouting).length;
  return {
    ok:true,
    source:[snapshot.spanshAvailable?'Spansh':'',snapshot.ardentOverlayCount?ARDENT_SOURCE:'',snapshot.scoutOverlayCount?'Mongrel Scout':'',applied?EDDN_SOURCE:''].filter(Boolean).join(' + ')||'Community markets',
    ...(summary?{eddnComparison:summary}:{}),
    fetchedAt:snapshot.fetchedAt,
    query:publicLoopQuery(query),
    stationCount:snapshot.stations.length,
    sourceResultCount:snapshot.sourceResultCount,
    spanshCoverage:snapshot.spanshCoverage,
    partial:snapshot.partial||snapshot.scoutMarketPartial,
    warning:[
      publicMarketNote(summary),
      spanshCoverageNote(snapshot.spanshCoverage),
      !snapshot.spanshAvailable?'Spansh unavailable. Coverage is limited to available Ardent and Scout markets.':'',
      snapshot.ardentUnavailable?'Ardent Insight coverage is temporarily incomplete.':'',
      snapshot.ardentLimited?'Ardent covers the start system and up to five nearby candidate systems. Other stations use Spansh or Scout.':'',
      snapshot.ardentOverlayCount?'Ardent Insight supplied '+snapshot.ardentOverlayCount+' newer or additional commodity order'+(snapshot.ardentOverlayCount===1?'':'s')+'.':'',
      snapshot.scoutMarketPartial?'Direct Scout selection exceeded its bounded result window; narrow the search for full coverage.':'',
      snapshot.scoutMarketUnavailable?'Direct Scout market storage could not be checked. Community observations may be older.':'',
      snapshot.scoutOverlayCount?'Mongrel Scout supplied market data for '+snapshot.scoutOverlayCount+' station'+(snapshot.scoutOverlayCount===1?'':'s')+'.':'',
      staleCount
        ?staleCount+' ranked loop'+(staleCount===1?' uses':'s use')+' market data older than '+(query.freshMinutes%60===0?query.freshMinutes/60+' hr':query.freshMinutes+' min')+'. Look for NEEDS SCOUTING.'
        :'',
    ].filter(Boolean).join(' '),
    scoutMarketUpdates:snapshot.scoutMarketUpdates,
    results,
  };
}

export function normalizeLoopSearch(input,control) {
  const source=input&&typeof input==='object'&&!Array.isArray(input)?input:{};
  const startSystem=clean(source.startSystem).replace(/\s+/g,' ').slice(0,140);
  if(!startSystem)throw new Error('start_system_required');

  const legCount=Number(source.legCount)===3?3:2;
  const scope=clean(source.scope).toLowerCase()==='same'?'same':'radius';
  const radiusCap=legCount===3?MAX_THREE_LEG_RADIUS:MAX_TWO_LEG_RADIUS;
  const radiusLy=scope==='same'?0:whole(source.radiusLy,1,radiusCap,Math.min(50,radiusCap));
  const cargoCapacity=whole(source.cargoCapacity,1,2000,DEFAULT_CARGO);
  const rankingMode=source.rankingMode==='profit_per_ton'?'profit_per_ton':'profit_per_run';
  const minPad=[0,1,2,3].includes(Number(source.minPad))?Number(source.minPad):3;
  const carrierMode=['exclude','include','only'].includes(clean(source.carrierMode).toLowerCase())
    ?clean(source.carrierMode).toLowerCase()
    :'exclude';
  const priority=['critical','high','standard','low'].includes(clean(source.priority).toLowerCase())
    ?clean(source.priority).toLowerCase()
    :'standard';
  const profile=tradePriorityProfile(control,priority);
  const explicitMaxAge=Number(source.maxAgeMinutes);
  const hardFreshnessWindow=priority==='critical'||priority==='high';
  const maxAgeMinutes=hardFreshnessWindow
    ?(Number.isFinite(explicitMaxAge)&&explicitMaxAge>0
      ?whole(explicitMaxAge,1,20160,profile.freshMinutes)
      :profile.freshMinutes)
    :null;
  const freshMinutes=Math.max(1,Number(profile.freshMinutes)||1440);
  const thresholdDropPercent=whole(source.thresholdDropPercent,5,90,25);
  const mongrelOnly=Boolean(source.mongrelOnly);
  const limit=whole(source.limit,1,10,DEFAULT_LIMIT);

  return {
    startSystem,
    legCount,
    scope,
    radiusLy,
    cargoCapacity,
    rankingMode,
    minPad,
    carrierMode,
    priority,
    freshMinutes,
    hardFreshnessWindow,
    maxAgeMinutes,
    thresholdDropPercent,
    mongrelOnly,
    limit,
  };
}

export async function fetchTradeLoopSnapshot(query,{env=null,fetchImpl=fetch,timeoutMs=20000,expandPages=false,wanted=null}={}) {
  // Keep CG searches to one request. The CG destination can have
  // smaller pads than the requested source and must stay in that snapshot.
  const body=buildSpanshLoopSnapshotBody(query,new Date(),{filterPads:expandPages});
  const localPromise=fetchArdentSystemRows(query.startSystem,{fetchImpl,timeoutMs}).then(rows=>({rows,available:true})).catch(()=>({rows:[],available:false}));
  let scoutMarketUnavailable=false,spanshError=null,spanshStations=[],coverage=null;
  const limit=expandPages&&query.scope==='radius'&&query.legCount===2?300:MAX_STATIONS;
  try{
    const page=await readSpanshStations(body,{fetchImpl,timeoutMs,kind:'loop',expand:expandPages,limit,wanted,
      select:expandPages?(stations,cap)=>selectLoopCandidates(stations,query,cap,wanted):null,
      normalize:row=>{
        if(query.scope==='same'&&marketSystemKey(row.system_name)!==marketSystemKey(query.startSystem))return null;
        return normalizeSnapshotStation(row);
      }});
    spanshStations=page.stations;
    coverage=page.coverage;
  }catch(error){spanshError=error;}
  const spanshAvailable=Boolean(coverage);
  const local=await localPromise;
  // Bounded nearby lookups. Prioritize nearest known candidate systems; avoid a
  // request per station or an unbounded galaxy-wide import.
  const candidates=query.scope==='radius'?[...new Set(spanshStations
    .filter(station=>norm(station.systemName)!==norm(query.startSystem))
    .sort((a,b)=>(a.distanceLy??Infinity)-(b.distanceLy??Infinity))
    .map(station=>station.systemName))]:[];
  const others=await Promise.all(candidates.slice(0,5).map(system=>fetchArdentSystemRows(system,{fetchImpl,timeoutMs})
    .then(rows=>({rows,available:true})).catch(()=>({rows:[],available:false}))));
  const ardentRows=[...local.rows,...others.flatMap(x=>x.rows)];
  const locations=ardentLocations(ardentRows);
  // Merge complete direct snapshots before supplementing per-commodity orders.
  // Direct snapshots are authoritative for omissions at the time of the snapshot.
  const scoutStations=env?await readScoutMarketStations(env,marketReadSelection({
    referenceSystem:query.startSystem,radiusLy:query.scope==='same'?0:query.radiusLy,
    candidates:[...Array.from(wanted||[],marketId=>({marketId})),...spanshStations,...locations.values()],
  })).catch(()=>{scoutMarketUnavailable=true;return [];}):[];
  const merged=mergeFreshestMarketStations(spanshStations,scoutStations,query,locations);
  const combined=mergeArdentOrders(merged.stations,ardentRows,query,locations);
  if(!spanshAvailable&&!local.available&&!combined.stations.length)throw spanshError||new Error('loop_source_unavailable');
  return {
    fetchedAt:new Date().toISOString(),sourceResultCount:coverage?.reported??0,partial:coverage?.partial??false,
    spanshCoverage:coverage,
    spanshStationCount:spanshStations.length,spanshAvailable,scoutOverlayCount:merged.scoutOverlayCount,
    scoutMarketUnavailable,scoutMarketPartial:scoutStations.partial===true,ardentOverlayCount:combined.ardentOverlayCount,
    ardentUnavailable:!local.available||others.some(x=>!x.available),ardentLimited:candidates.length>5,
    scoutMarketUpdates:merged.stations.filter(station=>station.directScout)
      .sort((a,b)=>Date.parse(b.observedAt)-Date.parse(a.observedAt)).slice(0,8)
      .map(({marketId,stationName,systemName,observedAt})=>({marketId,stationName,systemName,observedAt})),
    stations:combined.stations,
  };
}

const hasPosition=station=>station&&[station.systemX,station.systemY,station.systemZ].every(Number.isFinite);
const samePort=(a,b)=>marketSystemKey(a.systemName)===marketSystemKey(b.systemName)
  &&marketSystemKey(a.stationName)===marketSystemKey(b.stationName);
const mobile=station=>station.carrier||/carrier|mega[ -]?ship/i.test(station.stationType);

function scoutPosition(scout,primary,ardent){
  if(hasPosition(scout))return scout;
  if(hasPosition(primary)&&samePort(primary,scout))return primary;
  if(hasPosition(ardent)&&samePort(ardent,scout)&&!mobile(ardent)&&!mobile(scout))return ardent;
  return null;
}

// Keep one location per market, not a copy for every commodity. Never use
// conflicting identities or coordinates to place a Scout report.
function ardentLocations(rows){
  const locations=new Map(), conflicts=new Set();
  for(const row of rows){
    // validArdentRow takes an optional clock, not Array.filter's index.
    if(!validArdentRow(row))continue;
    const meta=ardentStationMetadata(row), id=meta.marketId;
    if(conflicts.has(id))continue;
    const prior=locations.get(id);
    if(prior&&(!samePort(prior,meta)||mobile(prior)!==mobile(meta)||
      (hasPosition(prior)&&hasPosition(meta)&&coordinateDistance(prior,meta)>0.001))){
      locations.delete(id);
      conflicts.add(id);
    }else if(!prior||(!hasPosition(prior)&&hasPosition(meta)))locations.set(id,meta);
  }
  return locations;
}

export function mergeArdentOrders(stations,rows,query,locations=ardentLocations(rows)){
  const map=new Map(stations.map(station=>[String(station.marketId),{
    ...station,market:station.market.map(row=>({...row,observedAt:row.observedAt||station.observedAt,
      source:row.source||(station.directScout?station.source||'Mongrel Scout':'Spansh')})),
  }]));
  // Only admit new stations in independently verified systems. For nearby
  // systems require a reference position and actual calculated radius.
  const reference=[...map.values(),...locations.values()]
    .find(s=>marketSystemKey(s.systemName)===marketSystemKey(query.startSystem)&&hasPosition(s));
  const indexes=new Map([...map].map(([id,station])=>[id,new Map(station.market.map((row,index)=>[commodityKey(row.commodity),index]))]));
  let ardentOverlayCount=0;
  for(const row of rows){
    if(!validArdentRow(row))continue;
    const meta=locations.get(String(row.marketId));
    if(!meta)continue;
    const id=meta.marketId;
    let station=map.get(id);
    // A carrier can have moved since the historical station observation. Do
    // not blend its old and new location or claim its old orders moved with it.
    if(station&&!samePort(station,meta))continue;
    const distance=norm(meta.systemName)===norm(query.startSystem)?0:reference?coordinateDistance(reference,meta):null;
    if(query.scope==='same'&&distance!==0)continue;
    if(query.scope==='radius'&&(distance===null||distance>query.radiusLy)&&!station)continue;
    if(!station){
      if(map.size>=MAX_STATIONS)continue;
      station={...meta,distanceLy:distance,observedAt:'',market:[],source:ARDENT_SOURCE};
      map.set(id,station);indexes.set(id,new Map());
    }
    const timestamp=iso(row.updatedAt);
    const key=commodityKey(row.commodityName);
    const index=indexes.get(id).get(key)??-1;
    const current=index>=0?station.market[index]:null;
    if(current&&Date.parse(timestamp)<=Date.parse(current.observedAt))continue;
    // If a complete Spansh/Scout market omitted a commodity, don't resurrect
    // an older external record of it.
    if(!current&&station.source!==ARDENT_SOURCE&&Date.parse(timestamp)<=Date.parse(station.observedAt))continue;
    const order={commodity:current?.commodity||clean(row.commodityName),category:current?.category||'',
      buyPrice:row.buyPrice,sellPrice:row.sellPrice,supply:row.stock,demand:row.demand,
      observedAt:timestamp,source:ARDENT_SOURCE};
    if(index>=0)station.market[index]=order;else{indexes.get(id).set(key,station.market.length);station.market.push(order);}
    ardentOverlayCount+=1;
  }
  return {stations:[...map.values()].filter(s=>s.market.length).map(s=>({...s,
    // Station age remains conservative; each leg uses the individual order.
    observedAt:oldestDate(s.market.map(row=>row.observedAt)),
  })),ardentOverlayCount};
}

export function buildSpanshLoopSnapshotBody(query,now=new Date(),{filterPads=true}={}) {
  const types=query.carrierMode==='only'
    ?CARRIER_TRADE_TYPES
    :query.carrierMode==='include'
      ?[...STATIC_TRADE_TYPES,...CARRIER_TRADE_TYPES]
      :STATIC_TRADE_TYPES;
  const end=new Date(now);
  const filters={
    type:{value:types},
    services:[{name:['Market']}],
  };
  if(Number.isFinite(Number(query.maxAgeMinutes))&&Number(query.maxAgeMinutes)>0){
    const start=new Date(end.getTime()-Number(query.maxAgeMinutes)*60000);
    filters.market_updated_at={min:start.toISOString(),max:end.toISOString()};
  }
  if(query.scope==='same'){
    filters.system_name={value:query.startSystem};
    // Name matching also returns other systems and a zero maximum can
    // disable the distance filter. Verify the exact system locally as well.
    filters.distance={min:'0',max:'0.01'};
  }else{
    filters.distance={min:'0',max:String(query.radiusLy)};
  }
  if(filterPads&&query.minPad===3)filters.large_pads={comparison:'<=>',value:[1,999]};
  return{
    filters,
    sort:[{distance:{direction:'asc'}}],
    size:MAX_STATIONS,
    reference_system:query.startSystem,
  };
}

export function normalizeSnapshotStation(item) {
  if(!item||typeof item!=='object')return null;
  const marketId=String(item.market_id??item.id??'').trim();
  const stationName=clean(item.name);
  const systemName=clean(item.system_name);
  const observedAt=iso(item.market_updated_at);
  if(!marketId||!stationName||!systemName||!observedAt)return null;

  const stationType=clean(item.type);
  const maxLandingPadSize=Number(item.large_pads)>0||item.has_large_pad===true
    ?3
    :Number(item.medium_pads)>0
      ?2
      :Number(item.small_pads)>0
        ?1
        :0;
  const market=(Array.isArray(item.market)?item.market:[])
    .map(row=>normalizeMarketRow(row))
    .filter(Boolean);
  if(!market.length)return null;

  return{
    marketId,
    stationName,
    systemName,
    stationType,
    stationControllingFaction:clean(item.controlling_minor_faction),
    carrier:isCarrierType(stationType),
    maxLandingPadSize,
    distanceLy:finite(item.distance),
    distanceToArrivalLs:finite(item.distance_to_arrival),
    systemX:finite(item.system_x),
    systemY:finite(item.system_y),
    systemZ:finite(item.system_z),
    observedAt,
    market,
  };
}

export function mergeFreshestMarketStations(primary,scout,query,locations=new Map()){
  const hardMaxAge=Number(query?.maxAgeMinutes);
  const cutoff=Number.isFinite(hardMaxAge)&&hardMaxAge>0?Date.now()-hardMaxAge*60000:null;
  const external=Array.isArray(primary)?primary:[];
  const direct=(Array.isArray(scout)?scout:[]).filter(item=>{
    const stamp=Date.parse(item?.observedAt||'');
    if(!Number.isFinite(stamp)||(cutoff!==null&&stamp<cutoff))return false;
    if(query?.scope==='same'&&norm(item?.systemName)!==norm(query?.startSystem))return false;
    return true;
  });
  const map=new Map(external.map(item=>[String(item.marketId),item]));
  const allForReference=[...external,...direct,...locations.values()];
  const reference=allForReference.find(item=>
    marketSystemKey(item?.systemName)===marketSystemKey(query?.startSystem)&&hasPosition(item)
  )||null;
  let scoutOverlayCount=0;

  for(const scoutStation of direct){
    const id=String(scoutStation.marketId||'');
    if(!id)continue;
    const current=map.get(id)||null;
    if(current&&norm(current.systemName)!==norm(scoutStation.systemName)&&!scoutStation.carrier)continue;
    if(current&&Date.parse(scoutStation.observedAt||0)<Date.parse(current.observedAt||0))continue;

    // A complete Scout quote can lack coordinates. Borrow a whole position
    // only, without inheriting another source's prices, ownership or time.
    const position=scoutPosition(scoutStation,current,locations.get(id));
    const merged={
      ...(current||{}),
      ...scoutStation,
      stationName:scoutStation.stationName||current?.stationName||'',
      systemName:scoutStation.systemName||current?.systemName||'',
      stationType:scoutStation.stationType||current?.stationType||'',
      stationControllingFaction:scoutStation.stationControllingFaction||current?.stationControllingFaction||'',
      maxLandingPadSize:Number(scoutStation.observedPadSize||0)||Number(current?.maxLandingPadSize||0)||Number(scoutStation.maxLandingPadSize||0),
      distanceToArrivalLs:current?.distanceToArrivalLs??scoutStation.distanceToArrivalLs??null,
      systemX:position?.systemX??null,
      systemY:position?.systemY??null,
      systemZ:position?.systemZ??null,
      market:Array.isArray(scoutStation.market)&&scoutStation.market.length?scoutStation.market:(current?.market||[]),
      source:scoutStation.source==='Mongrel Scout · Frontier'?scoutStation.source:'Mongrel Scout',
      directScout:true,
    };

    if(norm(merged.systemName)===norm(query?.startSystem)){
      merged.distanceLy=0;
    }else if(current&&norm(current.systemName)===norm(merged.systemName)&&current.distanceLy!==null&&current.distanceLy!==undefined){
      merged.distanceLy=current.distanceLy;
    }else if(reference){
      merged.distanceLy=coordinateDistance(reference,merged);
    }else{
      merged.distanceLy=null;
    }

    if(query?.scope==='radius'){
      if(finite(merged.distanceLy)===null||merged.distanceLy<0||merged.distanceLy>Number(query.radiusLy||0))continue;
    }
    map.set(id,merged);
    scoutOverlayCount+=1;
  }

  return{stations:[...map.values()],scoutOverlayCount};
}

function coordinateDistance(a,b){
  const ax=finite(a?.systemX), ay=finite(a?.systemY), az=finite(a?.systemZ);
  const bx=finite(b?.systemX), by=finite(b?.systemY), bz=finite(b?.systemZ);
  if(![ax,ay,az,bx,by,bz].every(Number.isFinite))return null;
  return Math.sqrt((ax-bx)**2+(ay-by)**2+(az-bz)**2);
}

function eligibleLoopStation(station,query) {
  if(!station?.marketId||!Array.isArray(station.market)||!station.market.length)return false;
  if(query.minPad>0&&Number(station.maxLandingPadSize||0)<query.minPad)return false;
  if(query.carrierMode==='exclude'&&station.carrier)return false;
  if(query.carrierMode==='only'&&!station.carrier)return false;
  if(query.mongrelOnly&&norm(station.stationControllingFaction)!==norm(MONGREL_FACTION))return false;
  if(query.scope==='same'&&norm(station.systemName)!==norm(query.startSystem))return false;
  if(query.scope==='radius'&&norm(station.systemName)!==norm(query.startSystem)&&(finite(station.distanceLy)===null||station.distanceLy>query.radiusLy))return false;
  if(query.maxAgeMinutes&&!station.market.some(row=>Date.parse(row.observedAt||station.observedAt)>=Date.now()-query.maxAgeMinutes*60000))return false;
  return true;
}

function indexLoopMarkets(stations){
  const markets=new Map();
  for(const station of stations){
    const orders=new Map(),offers=[];
    for(const row of station.market){
      const key=commodityKey(row.commodity);
      orders.set(key,row);
      if(row.buyPrice>0&&row.supply>0)offers.push({key,row});
    }
    markets.set(station.marketId,{orders,offers});
  }
  return markets;
}

// Limit the expensive final optimizer, rather than discarding a later
// page by position alone. Keep the origin and a nearby fallback pool
// for newer community/direct observations. Rank remote stations using
// the same cargo, demand, freshness and profit rules as actual routes.
// Three-leg searches consider each direction independently so a strong
// intermediate stop need not offer a profitable two-leg round trip.
export function selectLoopCandidates(stations,query,limit,wanted=null){
  if(stations.length<=limit)return stations;
  const selected=new Set();
  const add=station=>{
    if(station&&selected.size<limit)selected.add(String(station.marketId));
  };
  const finish=()=>{
    for(const station of stations)add(station);
    return stations.filter(station=>selected.has(String(station.marketId)));
  };
  if(wanted?.size){
    // A saved stop is required even if its newest observation has zero
    // stock or would fail a fresh route search. Preserve sharing across
    // routes with different cargo capacities and ranking preferences.
    for(const station of stations)if(wanted.has(String(station.marketId)))add(station);
    return finish();
  }
  const eligible=stations.filter(station=>eligibleLoopStation(station,query));
  const local=eligible.filter(station=>norm(station.systemName)===norm(query.startSystem));
  for(const station of local)add(station);
  if(query.scope!=='radius'||!local.length||selected.size>=limit)return finish();
  const remote=eligible.filter(station=>norm(station.systemName)!==norm(query.startSystem));
  const markets=indexLoopMarkets(eligible);
  const edge=(from,to)=>bestTradeEdge(from,to,markets.get(from.marketId).offers,markets.get(to.marketId).orders,query);
  const candidates=[];
  const better=(next,prior)=>next&&(!prior||compareRoute(next,prior,query)<0)?next:prior;
  for(const station of remote){
    let cycle=null,outbound=null,inbound=null;
    for(const home of local){
      const out=edge(home,station),back=edge(station,home);
      if(out&&back)cycle=better(routeResult([out,back],query,''),cycle);
      if(query.legCount===3||!cycle){
        if(out)outbound=better(routeResult([out],query,''),outbound);
        if(back)inbound=better(routeResult([back],query,''),inbound);
      }
    }
    candidates.push({station,cycle,outbound,inbound});
  }
  const ranked=field=>candidates.filter(row=>row[field]).sort((a,b)=>compareRoute(a[field],b[field],query)).map(row=>row.station);
  const cycles=ranked('cycle'),outbound=ranked('outbound'),inbound=ranked('inbound');
  // Protect the leading two-leg stops, retaining stable original order
  // on ties. Then reserve about one third of the remote budget for
  // nearby stations, including stations whose prices may be refreshed.
  if(query.legCount===2)for(const station of cycles.slice(0,query.limit||DEFAULT_LIMIT))add(station);
  const nearbyLimit=Math.min(limit,selected.size+Math.floor((limit-selected.size)/3));
  for(const station of remote){
    if(selected.size>=nearbyLimit)break;
    add(station);
  }
  const rankings=query.legCount===2?[cycles,outbound,inbound]:[outbound,inbound,cycles];
  for(let i=0;i<remote.length&&selected.size<limit;i++){
    for(const ranking of rankings)add(ranking[i]);
  }
  for(const station of remote)add(station);
  return finish();
}

export function optimizeTradeLoops(stations,query) {
  const normalizedQuery=query&&query.startSystem?query:normalizeLoopSearch(query||{},{});
  const eligible=(Array.isArray(stations)?stations:[]).filter(station=>eligibleLoopStation(station,normalizedQuery));
  const startStations=eligible.filter(station=>norm(station.systemName)===norm(normalizedQuery.startSystem));
  if(!startStations.length)return[];

  // Index each commodity once per search. Keep the original source order
  // for equal-profit ties and the last matching destination row as before.
  const markets=indexLoopMarkets(eligible);
  const edgeCache=new Map();
  const edge=(from,to)=>{
    const source=markets.get(from.marketId),destination=markets.get(to.marketId);
    // A two-leg radius search visits each directed pair exactly once.
    if(normalizedQuery.legCount===2&&normalizedQuery.scope==='radius')
      return bestTradeEdge(from,to,source.offers,destination.orders,normalizedQuery);
    const key=from.marketId+'>'+to.marketId;
    if(edgeCache.has(key))return edgeCache.get(key);
    const value=bestTradeEdge(from,to,source.offers,destination.orders,normalizedQuery);
    edgeCache.set(key,value);
    return value;
  };

  if(normalizedQuery.legCount===3){
    return optimizeThreeLeg(startStations,eligible,edge,normalizedQuery);
  }
  return optimizeTwoLeg(startStations,eligible,edge,normalizedQuery);
}

export function evaluateSpecificLoop(stations,routeLegs,query) {
  const list=Array.isArray(stations)?stations:[];
  const stationMap=new Map(list.map(station=>[String(station.marketId),station]));
  const legs=[];
  for(const prior of Array.isArray(routeLegs)?routeLegs:[]){
    const source=stationMap.get(String(prior?.sourceMarketId||''));
    const destination=stationMap.get(String(prior?.destinationMarketId||''));
    if(!source||!destination)return{valid:false,loopProfit:0,legs:[]};
    if(query?.mongrelOnly&&(
      norm(source.stationControllingFaction)!==norm(MONGREL_FACTION)
      ||norm(destination.stationControllingFaction)!==norm(MONGREL_FACTION)
    ))return{valid:false,loopProfit:0,legs:[]};
    const sourceRow=(source.market||[]).find(row=>commodityKey(row.commodity)===commodityKey(prior.commodity));
    const destinationRow=(destination.market||[]).find(row=>commodityKey(row.commodity)===commodityKey(prior.commodity));
    if(!sourceRow||!destinationRow)return{valid:false,loopProfit:0,legs:[]};
    const leg=tradeEdgeForCommodity(source,destination,sourceRow,destinationRow,query);
    if(!leg)return{valid:false,loopProfit:0,legs:[]};
    legs.push(leg);
  }
  if(!legs.length)return{valid:false,loopProfit:0,legs:[]};
  const observedAt=oldestDate(legs.map(leg=>leg.observedAt));
  const scoutStops=routeScoutStops(legs,query?.freshMinutes||1440);
  return{
    valid:true,
    loopProfit:legs.reduce((sum,leg)=>sum+leg.tripProfit,0),
    totalDistanceLy:round2(legs.reduce((sum,leg)=>sum+(Number(leg.distanceLy)||0),0)),
    observedAt,
    ageMinutes:ageMinutes(observedAt),
    needsScouting:scoutStops.length>0,
    scoutStops,
    legs,
  };
}

// Keep only the requested leaders instead of retaining every possible
// cycle. Insertion after equal scores preserves the original stable order.
function retainRoute(best,result,query){
  const limit=query.limit??DEFAULT_LIMIT;
  if(limit<=0)return;
  if(best.length>=limit&&compareRoute(result,best[best.length-1],query)>=0)return;
  const prior=best.findIndex(item=>item.signature===result.signature);
  if(prior>=0){
    if(compareRoute(result,best[prior],query)>=0)return;
    best.splice(prior,1);
  }
  const index=best.findIndex(item=>compareRoute(result,item,query)<0);
  best.splice(index<0?best.length:index,0,result);
  if(best.length>limit)best.pop();
}

function optimizeTwoLeg(startStations,stations,edge,query) {
  const best=[];
  for(const a of startStations){
    for(const b of stations){
      if(a.marketId===b.marketId)continue;
      if(query.scope==='radius'&&norm(b.systemName)===norm(query.startSystem))continue;
      const out=edge(a,b);
      if(!out)continue;
      const back=edge(b,a);
      if(!back)continue;
      const signature=[a.marketId,b.marketId].sort().join('|');
      const result=routeResult([out,back],query,signature);
      retainRoute(best,result,query);
    }
  }
  return best;
}

function optimizeThreeLeg(startStations,stations,edge,query) {
  const best=[];
  for(const a of startStations){
    for(const b of stations){
      if(b.marketId===a.marketId)continue;
      if(query.scope==='radius'&&!withinLegRadius(a,b,query.radiusLy))continue;
      const ab=edge(a,b);
      if(!ab)continue;
      for(const c of stations){
        if(c.marketId===a.marketId||c.marketId===b.marketId)continue;
        if(query.scope==='radius'){
          if(norm(b.systemName)===norm(query.startSystem)&&norm(c.systemName)===norm(query.startSystem))continue;
          if(!withinLegRadius(b,c,query.radiusLy)||!withinLegRadius(c,a,query.radiusLy))continue;
        }
        const bc=edge(b,c);
        if(!bc)continue;
        const ca=edge(c,a);
        if(!ca)continue;
        const signature=canonicalDirectedCycle([a.marketId,b.marketId,c.marketId]);
        const result=routeResult([ab,bc,ca],query,signature);
        retainRoute(best,result,query);
      }
    }
  }
  return best;
}

function bestTradeEdge(source,destination,offers,destinationMap,query) {
  if(!source||!destination||source.marketId===destination.marketId||!destinationMap)return null;
  let best=null;
  for(const {key,row:sourceRow} of offers){
    const destinationRow=destinationMap.get(key);
    if(!destinationRow||destinationRow.sellPrice<=sourceRow.buyPrice||destinationRow.demand<=0)continue;
    const candidate=tradeEdgeForCommodity(source,destination,sourceRow,destinationRow,query,best);
    if(candidate)best=candidate;
  }
  return best;
}

function tradeEdgeForCommodity(source,destination,sourceRow,destinationRow,query,best=null) {
  const sourceObservedAt=sourceRow.observedAt||source.observedAt;
  const destinationObservedAt=destinationRow.observedAt||destination.observedAt;
  if(query.maxAgeMinutes&&[sourceObservedAt,destinationObservedAt].some(stamp=>!(Date.parse(stamp)>=Date.now()-query.maxAgeMinutes*60000)))return null;
  const spread=Math.round(Number(destinationRow.sellPrice||0)-Number(sourceRow.buyPrice||0));
  if(spread<=0)return null;
  const quantity=Math.max(0,Math.min(
    Number(query.cargoCapacity)||DEFAULT_CARGO,
    Number(sourceRow.supply)||0,
    Number(destinationRow.demand)||0,
  ));
  if(quantity<=0)return null;
  const tripProfit=Math.round(quantity*spread);
  const bulkDemandTarget=Math.max(1,Number(query.cargoCapacity)||DEFAULT_CARGO)*BULK_DEMAND_MULTIPLIER;
  const bulkDemandQualified=Number(destinationRow.demand)>=bulkDemandTarget;
  const bulkSafeQuantity=Math.max(0,Math.min(quantity,Math.floor(Number(destinationRow.demand)/BULK_DEMAND_MULTIPLIER)));
  const bulkSafeProfit=bulkSafeQuantity*spread;
  if(best&&compareEdge({tripProfit,profitPerTon:spread,bulkDemandQualified,bulkSafeProfit},best,query)>=0)return null;
  const distanceLy=systemDistance(source,destination);
  if(query.scope==='radius'&&Number.isFinite(distanceLy)&&distanceLy>query.radiusLy)return null;
  return{
    commodity:clean(sourceRow.commodity).slice(0,100),
    sourceMarketId:String(source.marketId),
    sourceSystem:clean(source.systemName).slice(0,140),
    sourceStation:clean(source.stationName).slice(0,140),
    destinationMarketId:String(destination.marketId),
    destinationSystem:clean(destination.systemName).slice(0,140),
    destinationStation:clean(destination.stationName).slice(0,140),
    sourceFaction:clean(source.stationControllingFaction).slice(0,140),
    destinationFaction:clean(destination.stationControllingFaction).slice(0,140),
    buyPrice:Math.round(Number(sourceRow.buyPrice)||0),
    sellPrice:Math.round(Number(destinationRow.sellPrice)||0),
    profitPerTon:spread,
    quantity:Math.round(quantity),
    tripProfit,
    sourceSupply:Math.round(Number(sourceRow.supply)||0),
    destinationDemand:Math.round(Number(destinationRow.demand)||0),
    distanceLy:Number.isFinite(distanceLy)?round2(distanceLy):null,
    sourceArrivalLs:finite(source.distanceToArrivalLs),
    destinationArrivalLs:finite(destination.distanceToArrivalLs),
    bulkDemandTarget,bulkDemandQualified,bulkSafeQuantity,bulkSafeProfit,
    bulkPriceRisk:Number(destinationRow.demand)<quantity*BULK_DEMAND_MULTIPLIER,
    sourceMarketSource:sourceRow.source||(source.directScout?'Mongrel Scout':source.source||'Spansh'),
    destinationMarketSource:destinationRow.source||(destination.directScout?'Mongrel Scout':destination.source||'Spansh'),
    sourceObservedAt:sourceObservedAt||'',
    destinationObservedAt:destinationObservedAt||'',
    observedAt:oldestDate([sourceObservedAt,destinationObservedAt]),
  };
}

function routeResult(legs,query,signature) {
  const loopProfit=legs.reduce((sum,leg)=>sum+leg.tripProfit,0);
  const totalDistanceLy=round2(legs.reduce((sum,leg)=>sum+(Number(leg.distanceLy)||0),0));
  const observedAt=oldestDate(legs.map(leg=>leg.observedAt));
  const scoutStops=routeScoutStops(legs,query.freshMinutes||1440);
  return{
    signature,
    legCount:legs.length,
    loopProfit,
    equivalentProfitPerTon:Math.round(loopProfit/Math.max(1,query.cargoCapacity)),
    loopProfitPerTon:legs.reduce((sum,leg)=>sum+leg.profitPerTon,0),
    bulkDemandQualified:legs.every(leg=>leg.bulkDemandQualified),
    bulkPriceRisk:legs.some(leg=>leg.bulkPriceRisk),
    bulkSafeProfit:legs.reduce((sum,leg)=>sum+leg.bulkSafeProfit,0),
    bulkDemandMultiplier:BULK_DEMAND_MULTIPLIER,
    cargoCapacity:query.cargoCapacity,
    totalDistanceLy,
    observedAt,
    ageMinutes:ageMinutes(observedAt),
    needsScouting:scoutStops.length>0,
    scoutStops,
    legs,
  };
}

function compareEdge(a,b,query){
  return (query.rankingMode==='profit_per_ton'
    ?b.profitPerTon-a.profitPerTon
    :Number(b.bulkDemandQualified)-Number(a.bulkDemandQualified)||b.bulkSafeProfit-a.bulkSafeProfit)
    ||b.tripProfit-a.tripProfit;
}
function compareRoute(a,b,query) {
  // Unverified stale prices should never masquerade as current quotes.
  // Profit-per-ton deliberately exposes small, high-margin opportunities.
  // The four-times-demand threshold is a bulk price risk guard, not a
  // minimum source supply or number of repeat trips.
  return Number(a.needsScouting)-Number(b.needsScouting)
    ||(query.rankingMode==='profit_per_ton'
      ?b.loopProfitPerTon-a.loopProfitPerTon
      :Number(b.bulkDemandQualified)-Number(a.bulkDemandQualified)||b.bulkSafeProfit-a.bulkSafeProfit)
    ||Number(b.loopProfit||0)-Number(a.loopProfit||0)
    ||Number(b.equivalentProfitPerTon||0)-Number(a.equivalentProfitPerTon||0)
    ||Date.parse(b.observedAt||0)-Date.parse(a.observedAt||0)
    ||Number(a.totalDistanceLy||0)-Number(b.totalDistanceLy||0);
}

function normalizeMarketRow(row) {
  if(!row||typeof row!=='object')return null;
  const commodity=clean(row.commodity).replace(/\s+/g,' ').slice(0,100);
  if(!commodity)return null;
  return{
    commodity,
    category:clean(row.category).slice(0,80),
    buyPrice:whole(row.buy_price,0,2147483647,0),
    sellPrice:whole(row.sell_price,0,2147483647,0),
    supply:whole(row.supply,0,2147483647,0),
    demand:whole(row.demand,0,2147483647,0),
  };
}

function stationTypes(carrierMode) {
  if(carrierMode==='only')return CARRIER_TRADE_TYPES;
  if(carrierMode==='include')return[...STATIC_TRADE_TYPES,...CARRIER_TRADE_TYPES];
  return STATIC_TRADE_TYPES;
}

function isCarrierType(value){
  const key=norm(value);
  return key.includes('carrier')||key.includes('fleet carrier')||key.includes('drake');
}

function systemDistance(a,b) {
  if(norm(a?.systemName)===norm(b?.systemName))return 0;
  const ax=finite(a?.systemX), ay=finite(a?.systemY), az=finite(a?.systemZ);
  const bx=finite(b?.systemX), by=finite(b?.systemY), bz=finite(b?.systemZ);
  if([ax,ay,az,bx,by,bz].every(Number.isFinite)){
    return Math.sqrt((ax-bx)**2+(ay-by)**2+(az-bz)**2);
  }
  const ad=finite(a?.distanceLy), bd=finite(b?.distanceLy);
  if(ad===0&&bd!==null)return bd;
  if(bd===0&&ad!==null)return ad;
  return null;
}

function withinLegRadius(a,b,radius) {
  const distance=systemDistance(a,b);
  return distance!==null&&distance<=radius;
}

function canonicalDirectedCycle(ids) {
  const list=ids.map(String);
  const rotations=list.map((_,index)=>[...list.slice(index),...list.slice(0,index)].join('>'));
  return rotations.sort()[0];
}

function routeScoutStops(legs,freshMinutes) {
  const cutoff=Date.now()-Math.max(1,Number(freshMinutes)||1440)*60000;
  const map=new Map();
  for(const leg of Array.isArray(legs)?legs:[]){
    const stops=[
      {marketId:leg.sourceMarketId,systemName:leg.sourceSystem,stationName:leg.sourceStation,observedAt:leg.sourceObservedAt},
      {marketId:leg.destinationMarketId,systemName:leg.destinationSystem,stationName:leg.destinationStation,observedAt:leg.destinationObservedAt},
    ];
    for(const stop of stops){
      const stamp=Date.parse(stop.observedAt||'');
      if(!Number.isFinite(stamp)||stamp>=cutoff)continue;
      const key=String(stop.marketId||'')||norm(stop.systemName)+'::'+norm(stop.stationName);
      const current=map.get(key);
      if(!current||stamp<Date.parse(current.observedAt||0)){
        map.set(key,{...stop,ageMinutes:ageMinutes(stop.observedAt)});
      }
    }
  }
  return[...map.values()].sort((a,b)=>Number(b.ageMinutes||0)-Number(a.ageMinutes||0));
}

function ageMinutes(value) {
  const stamp=Date.parse(value||'');
  return Number.isFinite(stamp)?Math.max(0,Math.floor((Date.now()-stamp)/60000)):null;
}

function publicLoopQuery(query) {
  return{
    startSystem:query.startSystem,
    legCount:query.legCount,
    scope:query.scope,
    radiusLy:query.radiusLy,
    cargoCapacity:query.cargoCapacity,
    rankingMode:query.rankingMode,
    bulkDemandMultiplier:BULK_DEMAND_MULTIPLIER,
    minPad:query.minPad,
    carrierMode:query.carrierMode,
    priority:query.priority,
    freshMinutes:query.freshMinutes,
    hardFreshnessWindow:Boolean(query.hardFreshnessWindow),
    maxAgeMinutes:query.maxAgeMinutes,
    thresholdDropPercent:query.thresholdDropPercent,
    mongrelOnly:Boolean(query.mongrelOnly),
    limit:query.limit,
  };
}

function oldestDate(values) {
  const times=(Array.isArray(values)?values:[])
    .map(value=>Date.parse(value||''))
    .filter(Number.isFinite);
  return times.length?new Date(Math.min(...times)).toISOString():'';
}

function finite(value){
  if(value===null||value===undefined||value==='')return null;
  const number=Number(value);
  return Number.isFinite(number)?number:null;
}
function whole(value,min,max,fallback){
  const number=Number(value);
  if(!Number.isFinite(number))return fallback;
  return Math.min(max,Math.max(min,Math.round(number)));
}
function clean(value){return String(value??'').trim();}
function commodityKey(value){return clean(value).replace(/^\$(.+)_name;$/i,'$1').toLowerCase().replace(/[^a-z0-9]/g,'');}
function norm(value){return clean(value).toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();}
function iso(value){
  const time=Date.parse(value||'');
  return Number.isFinite(time)?new Date(time).toISOString():'';
}
function round2(value){return Math.round((Number(value)||0)*100)/100;}

