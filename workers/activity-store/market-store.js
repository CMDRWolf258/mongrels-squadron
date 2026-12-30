import { MARKET_CAPACITY, MARKET_QUERY_LIMIT, MARKET_READ_LIMIT_BYTES, MARKET_SEED_BATCH, marketCoord, marketSystemKey,
  validMarketId, validStoredMarket, marketFingerprint } from '../../lib/scout-market-storage.js';

const reply=(data,status=200)=>Response.json(data,{status,headers:{'Cache-Control':'no-store'}});
const initialized=new WeakSet();
const isHash=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
function one(sql,query,...params){return sql.exec(query,...params).toArray()[0]??null;}
function init(sql){
  sql.exec('CREATE TABLE IF NOT EXISTS scout_market_meta (id INTEGER PRIMARY KEY CHECK(id=1), ready INTEGER NOT NULL, count INTEGER NOT NULL, seed_sha256 TEXT, activated INTEGER NOT NULL DEFAULT 0)');
  if(!meta(sql))sql.exec('INSERT INTO scout_market_meta(id,ready,count) VALUES(1,0,0)');
  sql.exec('CREATE TABLE IF NOT EXISTS scout_markets (market_id TEXT PRIMARY KEY, system_key TEXT NOT NULL, observed_ms INTEGER NOT NULL, x REAL, y REAL, z REAL, sha256 TEXT NOT NULL, snapshot TEXT NOT NULL)');
  sql.exec('CREATE INDEX IF NOT EXISTS scout_markets_system ON scout_markets(system_key, observed_ms DESC)');
  sql.exec('CREATE INDEX IF NOT EXISTS scout_markets_observed ON scout_markets(observed_ms DESC)');
  sql.exec('CREATE INDEX IF NOT EXISTS scout_markets_x ON scout_markets(x)');
}
const meta=sql=>one(sql,'SELECT ready,count,seed_sha256,activated FROM scout_market_meta WHERE id=1');
async function encoded(row){
  if(!validStoredMarket(row))throw Error('invalid_market_record');
  return {row,raw:JSON.stringify(row),sha256:await marketFingerprint(row)};
}
function put(sql,entry,{seed=false}={}){
  const {row,raw,sha256}=entry;
  const stamp=Date.parse(row.observedAt);
  const existing=one(sql,'SELECT observed_ms,sha256 FROM scout_markets WHERE market_id=?',row.marketId);
  if(existing){
    if(seed){
      if(existing.sha256!==sha256)throw Error('market_seed_conflict');
      return false;
    }
    if(stamp<=existing.observed_ms)return false;
  }else if(meta(sql).count>=MARKET_CAPACITY)throw Error('market_capacity_reached');
  sql.exec(`INSERT INTO scout_markets(market_id,system_key,observed_ms,x,y,z,sha256,snapshot)
      VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(market_id) DO UPDATE SET system_key=excluded.system_key,
      observed_ms=excluded.observed_ms,x=excluded.x,y=excluded.y,z=excluded.z,sha256=excluded.sha256,snapshot=excluded.snapshot`,
    row.marketId,marketSystemKey(row.systemName),stamp,marketCoord(row.systemX),marketCoord(row.systemY),marketCoord(row.systemZ),sha256,raw);
  if(!existing)sql.exec('UPDATE scout_market_meta SET count=count+1 WHERE id=1');
  return true;
}
const exactManifest=sql=>sql.exec('SELECT market_id AS marketId,sha256 FROM scout_markets ORDER BY market_id').toArray();
function validManifest(items){
  return Array.isArray(items)&&items.length<=300&&new Set(items.map(x=>x?.marketId)).size===items.length
    &&items.every(x=>validMarketId(x?.marketId)&&isHash(x.sha256));
}
function verifyManifest(sql,items){
  const actual=exactManifest(sql);
  return actual.length===items.length&&actual.every((x,i)=>x.marketId===items[i].marketId&&x.sha256===items[i].sha256);
}
const placeholders=items=>items.map(()=>'?').join(',');
function read(sql,selection){
  const map=new Map();
  let bytes=0,partial=selection?.candidateLimit===true;
  const encoder=new TextEncoder();
  function add(rows){
    for(const r of rows){
      if(map.has(r.market_id))continue;
      if(map.size>=MARKET_QUERY_LIMIT){partial=true;break;}
      const size=encoder.encode(r.snapshot).length;
      if(bytes+size>MARKET_READ_LIMIT_BYTES){partial=true;continue;}
      bytes+=size;
      map.set(r.market_id,JSON.parse(r.snapshot));
    }
  }
  if(selection===null||selection===undefined){
    add(sql.exec('SELECT market_id,snapshot FROM scout_markets ORDER BY observed_ms DESC,market_id LIMIT ?',MARKET_QUERY_LIMIT+1));
    return {markets:[...map.values()],partial};
  }
  const systems=[...new Set((Array.isArray(selection.systems)?selection.systems:[]).map(marketSystemKey).filter(Boolean))].slice(0,8);
  const ids=[...new Set((Array.isArray(selection.marketIds)?selection.marketIds:[]).filter(validMarketId))].slice(0,MARKET_QUERY_LIMIT);
  // Exact candidate IDs take priority: global traffic cannot displace an
  // externally identified market. Bounded total output and indexed lookups.
  for(let start=0;start<ids.length;start+=80){
    const batch=ids.slice(start,start+80);
    add(sql.exec(`SELECT market_id,snapshot FROM scout_markets WHERE market_id IN (${placeholders(batch)})`,...batch));
  }
  if(systems.length)add(sql.exec(`SELECT market_id,snapshot FROM scout_markets WHERE system_key IN (${placeholders(systems)}) ORDER BY observed_ms DESC,market_id LIMIT ?`,...systems,MARKET_QUERY_LIMIT+1));
  let coords=selection.referenceCoords;
  const reference=marketSystemKey(selection.referenceSystem);
  if(!(Array.isArray(coords)&&coords.length===3&&coords.every(x=>marketCoord(x)!==null))){
    const row=reference?one(sql,'SELECT x,y,z FROM scout_markets WHERE system_key=? AND x IS NOT NULL AND y IS NOT NULL AND z IS NOT NULL ORDER BY observed_ms DESC LIMIT 1',reference):null;
    coords=row?[row.x,row.y,row.z]:null;
  }
  const r=Math.min(500,Math.max(0,Number(selection.radiusLy)||0));
  if(coords&&r>0){
    const [x,y,z]=coords;
    add(sql.exec(`SELECT market_id,snapshot FROM scout_markets WHERE x BETWEEN ? AND ? AND y BETWEEN ? AND ?
      AND z BETWEEN ? AND ? AND ((x-?)*(x-?)+(y-?)*(y-?)+(z-?)*(z-?))<=?
      ORDER BY observed_ms DESC,market_id LIMIT ?`,x-r,x+r,y-r,y+r,z-r,z+r,x,x,y,y,z,z,r*r,MARKET_QUERY_LIMIT+1));
  }
  return {markets:[...map.values()],partial};
}

// Every accepted write is committed in a synchronous SQLite transaction. The
// private DO fetch output gate and explicit sync prevent an early success.
export async function marketStoreRequest(ctx,action,body){
  if(!['status','seed','finalize','read','upsert','reset-staging'].includes(action))return reply({error:'not_found'},404);
  const storage=ctx.storage,sql=storage.sql;
  if(!sql||typeof storage.transactionSync!=='function')return reply({error:'sqlite_required'},503);
  // No await inside the SQL transactions.
  if(!initialized.has(storage)){storage.transactionSync(()=>init(sql));initialized.add(storage);}
  if(action==='status'){
    const m=meta(sql);
    return reply({ready:!!m.ready,count:m.count,capacity:MARKET_CAPACITY,version:2,seedSha256:m.seed_sha256,activated:!!m.activated});
  }
  let prepared=null;
  try{
    if(action==='upsert'){
      if(!validStoredMarket(body?.snapshot)||Date.parse(body.snapshot.observedAt)>Date.now()+15*60000)return reply({error:'invalid_snapshot'},400);
      prepared=await encoded(body.snapshot);
    }
    if(action==='seed'){
      if(!Array.isArray(body?.markets)||body.markets.length<1||body.markets.length>MARKET_SEED_BATCH)return reply({error:'invalid_seed_batch'},400);
      prepared=await Promise.all(body.markets.map(encoded));
    }
    if(action==='finalize'){
      if(!validManifest(body?.manifest))return reply({error:'invalid_manifest'},400);
      prepared=[...body.manifest].sort((a,b)=>a.marketId<b.marketId?-1:a.marketId>b.marketId?1:0);
    }
    const seedFingerprint=action==='finalize'?await marketFingerprint(prepared):null;
    const outcome=storage.transactionSync(()=>{
      const m=meta(sql);
      if(action==='reset-staging'){
        if(m.activated)return {status:409,data:{error:'market_store_already_active'}};
        sql.exec('DELETE FROM scout_markets');
        sql.exec('UPDATE scout_market_meta SET count=0,ready=0,seed_sha256=NULL WHERE id=1');
        return {status:200,data:{count:0}};
      }
      if(action==='seed'){
        if(m.ready){
          if(prepared.every(x=>one(sql,'SELECT sha256 FROM scout_markets WHERE market_id=?',x.row.marketId)?.sha256===x.sha256))
            return {status:200,data:{count:m.count}};
          return {status:409,data:{error:'market_store_already_initialized'}};
        }
        for(const row of prepared)put(sql,row,{seed:true});
        return {status:200,data:{count:meta(sql).count}};
      }
      if(action==='finalize'){
        if(!verifyManifest(sql,prepared))return {status:409,data:{error:'market_migration_mismatch'}};
        if(!m.ready)sql.exec('UPDATE scout_market_meta SET ready=1,seed_sha256=? WHERE id=1',seedFingerprint);
        return {status:200,data:{ready:true,count:m.count}};
      }
      if(!m.ready)return {status:409,data:{error:'market_migration_required'}};
      if(action==='read')return {status:200,data:read(sql,body?.selection)};
      const stored=put(sql,prepared);
      if(!m.activated)sql.exec('UPDATE scout_market_meta SET activated=1 WHERE id=1');
      return {status:200,data:{stored}};
    });
    await storage.sync();
    return reply(outcome.data,outcome.status);
  }catch(error){
    if(error.message==='market_seed_conflict')return reply({error:error.message},409);
    if(error.message==='market_capacity_reached')return reply({error:error.message},503);
    if(error.message==='invalid_market_record')return reply({error:error.message},400);
    return reply({error:'market_store_failed'},503);
  }
}
