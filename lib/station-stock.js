// Keep station inventories separate from the private member preference and
// from commodity prices. Each service has its own observation clock.
import {ships,modules} from '../js/station-stock-catalogue.js';

const catalogues={ships,modules};
// Some ordinary ship models carry their model code even in shipyard_list.
// Only the matching public catalogue code is recognized, never account data.
const shipCodes={
  "python_nx": "ELITE_V_PYTHON_NX",
  "type8": "ELITE_V_TYPE8",
  "mandalay": "ELITE_V_MANDALAY",
  "cobramkv": "ELITE_V_COBRA_MKV",
  "corsair": "ELITE_V_CORSAIR",
  "panthermkii": "ELITE_V_PANTHER_MKII",
  "lakonminer": "ELITE_V_LAKON_MINER",
  "explorer_nx": "ELITE_V_EXPLORER_NX",
  "smallcombat01_nx": "ELITE_V_SMALL_COMBAT_01",
  "mediumtransport01": "ELITE_V_MEDIUM_TRANSPORT_01",
  "anacondamkii": "ELITE_V_ANACONDA_MKII",
  "mediumsmuggler01": "ELITE_V_MEDIUM_SMUGGLER_01"
};
const ttl=30*86400000;
const maxStations=3000;
const validKind=k=>k==='ships'||k==='modules';
const table='scout_station_stock_v1';

export function observedItems(kind,raw){
  if(!validKind(kind)||!raw||typeof raw!=='object')return null;
  const rows=Object.values(raw);
  if(!rows.length||rows.length>4096)return null;
  const symbols=new Set();
  for(const row of rows){
    if(!row||typeof row.name!=='string'||!row.name.trim()||row.name.length>160)return null;
    const name=row.name.trim().toLowerCase().replace(/^\$(.+)_name;$/,'$1');
    if(!Object.hasOwn(catalogues[kind],name))continue;
    // Never read the commander's own loadout, unavailable_list, prices or
    // personal entitlements. Only generally sold module variants qualify.
    const sku=row.sku??row.SKU;
    if(sku&&sku!=='ELITE_HORIZONS_V_PLANETARY_LANDINGS'&&
        !(kind==='ships'&&sku===shipCodes[name]))continue;
    symbols.add(name);
  }
  return symbols.size?[...symbols].sort():null;
}

export async function prepareInventory(db){
  await db.prepare(`CREATE TABLE IF NOT EXISTS ${table} (
    market TEXT NOT NULL, kind TEXT NOT NULL, system TEXT NOT NULL,
    station TEXT NOT NULL, pad INTEGER, observed_ms INTEGER NOT NULL,
    items TEXT NOT NULL, PRIMARY KEY (market,kind))`).run();
  await db.prepare(`CREATE INDEX IF NOT EXISTS scout_station_stock_recent_v1 ON ${table}(kind,observed_ms DESC,market)`).run();
}

export async function saveInventory(db,visit,time,kind,items,claim){
  if(!validKind(kind)||!items?.length)throw Error('invalid_inventory');
  // Check the opt-in generation inside the same SQL statement as the write.
  const receipt=await db.prepare(`INSERT INTO ${table}(market,kind,system,station,pad,observed_ms,items)
    SELECT ?,?,?,?,?,?,? WHERE EXISTS (SELECT 1 FROM scout_dock_equipment_v1
      WHERE owner=? AND generation=? AND last_ms=? AND enabled=1)
    ON CONFLICT(market,kind) DO UPDATE SET system=excluded.system,station=excluded.station,
      pad=COALESCE(excluded.pad,pad),observed_ms=excluded.observed_ms,items=excluded.items
    WHERE observed_ms<excluded.observed_ms AND lower(system)=lower(excluded.system)
      AND lower(station)=lower(excluded.station)`)
    .bind(visit.marketId,kind,visit.system,visit.stationName,visit.maxLandingPadSize??null,
      time,'|'+items.join('|')+'|',claim.owner,claim.generation,claim.last_ms).run();
  if(receipt.meta?.changes!==1){
    const current=await db.prepare(`SELECT observed_ms FROM ${table} WHERE market=? AND kind=?
      AND lower(station)=lower(?) AND lower(system)=lower(?)`).bind(visit.marketId,kind,visit.stationName,visit.system).first();
    if(current?.observed_ms>=time)return false;
    throw Error('inventory_not_confirmed');
  }
  // The recency index keeps retention bounded even as coverage grows.
  await db.prepare(`DELETE FROM ${table} WHERE kind=? AND observed_ms<?`).bind(kind,Date.now()-ttl).run();
  await db.prepare(`DELETE FROM ${table} WHERE kind=? AND market IN
    (SELECT market FROM ${table} WHERE kind=? ORDER BY observed_ms DESC,market LIMIT -1 OFFSET ?)`)
    .bind(kind,kind,maxStations).run();
  return true;
}

export async function findInventory(db,params){
  const kind=params.get('kind'),item=params.get('item');
  const system=(params.get('system')||'').trim(),pad=params.get('pad')||'0';
  if(!validKind(kind)||!item||!Object.hasOwn(catalogues[kind],item)||system.length>140||
      !/^[0-3]$/.test(pad))return null;
  const result={kind,label:catalogues[kind][item],stations:[],more:false};
  if(!db?.prepare)throw Error('inventory_offline');
  if(!await db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name='scout_station_stock_v1'").first())return result;
  const rows=await db.prepare(`SELECT system,station,pad,observed_ms FROM ${table}
    WHERE kind=? AND observed_ms>=? AND (?='' OR lower(system)=lower(?))
    AND (?=0 OR pad>=?) AND instr(items,?)>0
    ORDER BY observed_ms DESC,market LIMIT 51`)
    .bind(kind,Date.now()-ttl,system,system,Number(pad),Number(pad),'|'+item+'|').all();
  if(!Array.isArray(rows.results))throw Error('inventory_unavailable');
  result.more=rows.results.length>50;
  result.stations=rows.results.slice(0,50).map(r=>({station:r.station,system:r.system,
    pad:r.pad,observedAt:new Date(r.observed_ms).toISOString()}));
  return result;
}
