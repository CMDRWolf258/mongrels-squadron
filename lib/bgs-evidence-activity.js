// Dormant, I/O-free actual-work projection. This deliberately does not import
// the reward/order matcher or infer Frontier ticks or causal BGS effects.
import {reconcileActivityBeforeRetention} from './frontier.js';
import {evidenceClock,validDigest,vaultBoardIdentity,validProviderId,EVIDENCE_SOURCE} from './bgs-evidence.js';
import {validatePair} from './bgs-snapshot-store.js';
import {tradeJournalCommodityCode,tradeStoredAmountsValid} from './trade-sale-integrity.js';

export const ACTIVITY_EVIDENCE_VERSION=1;
const MAX_EVENTS=10000,MAX_COMPONENTS=128;
const known=new Set(['mission_inf','bounties_redeemed','combat_bonds_redeemed','market_sell','exploration_sale','cz_bond_awarded']);
const clean=(v,n=140)=>typeof v==='string'&&v.trim()&&v.trim().length<=n&&!/[\u0000-\u001f\u007f]/.test(v)?v.trim():null;
const norm=v=>typeof v==='string'?v.trim().toLowerCase().replace(/\s+/g,' '):'';
const pos=v=>typeof v==='number'&&Number.isSafeInteger(v)&&v>0;
const exactAddress=v=>{
  if(typeof v==='number')v=Number.isSafeInteger(v)&&v>0?String(v):null;
  return typeof v==='string'&&/^[1-9][0-9]{0,19}$/.test(v)&&BigInt(v)<=18446744073709551615n?v:null;
};
const fleet=e=>norm(e.stationType)==='fleetcarrier'||norm(e.stationFaction)==='fleetcarrier';
const ctx=(system,address,faction)=>({system:clean(system),systemAddress:exactAddress(address),faction:clean(faction,120)});
const component=(kind,unit,amount,target,status='reported',reason=null)=>({kind,unit,amount,...target,status,reason});
const blank=()=>ctx(null,null,null);

function components(e){
  const target=f=>ctx(e.system,e.systemAddress,f);
  const review=(kind,unit,reason,t=blank(),amount=null)=>[component(kind,unit,amount,t,'review',reason)];
  if(e.type==='mission_inf'){
    if(!Array.isArray(e.effects)||!e.effects.length||e.effects.length>MAX_COMPONENTS)return review('mission-inf','pips','mission-effects-unavailable');
    const seen=new Set(),out=[];
    for(const row of e.effects){
      const t=ctx(row?.system,row?.systemAddress,row?.faction);
      const id=JSON.stringify([t.systemAddress,norm(t.system),norm(t.faction)]);
      // The existing journal provides reward pips, not influence percentages.
      if(!pos(row?.infUnits)||row.infUnits>10||seen.has(id)){
        return review('mission-inf','pips','invalid-or-duplicate-mission-effect');
      }
      seen.add(id);
      out.push(component('mission-inf','pips',row.infUnits,t));
    }
    return out;
  }
  if(e.type==='market_sell'){
    const t=target(e.stationFaction);
    if(e.tradeReviewReason)return review('trade-profit','credits','trade-history-disputed',t);
    if(e.profitKnown!==true||typeof e.profit!=='number'||!Number.isSafeInteger(e.profit))return review('trade-profit','credits','profit-unavailable',t);
    if(fleet(e)||e.blackMarket===true||e.stolenGoods===true||e.tradeSource!=='station_market'||e.tradeSourceVerified!==true||e.bgsTradeEligible!==true||e.profit<=0){
      return [component('trade-result','credits',e.profit,t,'excluded','not-qualified-positive-station-trade')];
    }
    return [component('trade-profit','credits',e.profit,t)];
  }
  if(e.type==='exploration_sale'){
    if(!pos(e.amount))return review('exploration-sale','credits','sale-amount-unavailable');
    return [component('exploration-sale','credits',e.amount,target(e.stationFaction),fleet(e)?'excluded':'reported',fleet(e)?'carrier-sale':null)];
  }
  if(e.type==='cz_bond_awarded'){
    // A kill bond award is a different signal from a redeemed voucher; it
    // does not establish a completed conflict zone or conflict-day victory.
    return [component('combat-award','credits',pos(e.amount)?e.amount:null,target(e.awardingFaction),'informational','not-a-confirmed-conflict-win')];
  }
  if(e.type==='bounties_redeemed'||e.type==='combat_bonds_redeemed'){
    const kind=e.type==='bounties_redeemed'?'bounties-redeemed':'combat-bonds-redeemed';
    if(!pos(e.amount))return review(kind,'credits','voucher-total-unavailable');
    if(fleet(e))return [component(kind,'credits',e.amount,target(null),'excluded','carrier-redemption')];
    if(Array.isArray(e.factions)&&e.factions.length){
      const seen=new Set(),out=[];let total=0;
      if(e.factions.length>20)return review(kind,'credits','voucher-split-unqualified',target(null),e.amount);
      for(const split of e.factions){
        const faction=clean(split?.faction,120),n=norm(faction);
        if(!faction||!pos(split?.amount)||seen.has(n)||!Number.isSafeInteger(total+split.amount)||total+split.amount>e.amount)
          return review(kind,'credits','voucher-split-unqualified',target(null),e.amount);
        seen.add(n);total+=split.amount;out.push(component(kind,'credits',split.amount,target(faction)));
      }
      if(total<e.amount)out.push(component(kind,'credits',e.amount-total,target(null),'review','voucher-unallocated-remainder'));
      return out;
    }
    return [component(kind,'credits',e.amount,target(e.faction))];
  }
  return [];
}

const enc=new TextEncoder();
async function projector(secret,owner,ledger=null){
  if(typeof secret!=='string'||secret.length<32||secret.length>1024||!clean(owner,256))throw new TypeError('activity_projection_scope_required');
  const key=await crypto.subtle.importKey('raw',enc.encode(secret),{name:'HMAC',hash:'SHA-256'},false,['sign']);
  const sign=async (domain,value)=>{
    const bytes=await crypto.subtle.sign('HMAC',key,enc.encode(JSON.stringify([domain,owner,value])));
    return Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,'0')).join('');
  };
  const opaque=async id=>{
    if(!validDigest(id))throw new TypeError('activity_identity_unqualified');
    return sign('mongrel-bgs-activity-v1',id);
  };
  const tradeIdentity=async e=>{
    if(e.type!=='market_sell')return null;
    const time=evidenceClock(e.timestamp)?.utc,address=exactAddress(e.systemAddress),ordinal=Number(e.saleOrdinal??1);
    if(!time||!address||!clean(e.station)||!clean(e.system)||!clean(e.commodity)||!clean(e.stationFaction)||!clean(e.stationType)||
      !Number.isSafeInteger(ordinal)||ordinal<1||!tradeStoredAmountsValid(e))return null;
    return {group:await sign('mongrel-bgs-trade-occurrence-v1',[time,address,norm(e.system),norm(e.station),Number(e.count),Number(e.total),Number(e.sellPrice),ordinal]),
      proof:await sign('mongrel-bgs-trade-proof-v1',[norm(e.commodity),norm(e.stationFaction),norm(e.stationType),e.avgPricePaid,e.costBasis,e.profit,e.profitKnown]),
      coded:!!tradeJournalCommodityCode(e.commodityCode)};
  };
  return async (accepted,retired,existing=[])=>{
    if(accepted.length>MAX_EVENTS||retired.length>MAX_EVENTS)throw new TypeError('activity_projection_batch_too_large');
    const rows=[],tombstones=[];
    const prior=ledger&&!ledger.includeExisting?new Map(existing.map(e=>[e.id,JSON.stringify(e)])):null;
    for(const e of accepted){
      if(!known.has(e.type)||prior?.get(e.id)===JSON.stringify(e))continue;
      const clock=evidenceClock(e.timestamp);
      const items=components(e).map(c=>{
        if(c.status!=='reported')return c;
        if(!clock?.utc)return {...c,status:'review',reason:'event-clock-unqualified'};
        if(!c.systemAddress||!c.system||!c.faction)return {...c,status:'unassigned',reason:'recipient-identity-unqualified'};
        return c;
      });
      const trade=ledger?await tradeIdentity(e):null;
      rows.push({eventKey:await opaque(e.id),time:clock?.utc||null,
        evidence:e.provisional===true||e.ingestSource==='scout-realtime'?'scout-provisional':'reconciled-source',
        type:e.type,components:ledger&&e.type==='market_sell'&&!trade?items.map(c=>c.status==='reported'?{...c,status:'review',reason:'trade-occurrence-identity-unqualified'}:c):items,
        ...(ledger?{trade}:{})});
    }
    for(const id of retired)tombstones.push(await opaque(id));
    rows.sort((a,b)=>a.eventKey.localeCompare(b.eventKey));tombstones.sort();
    if(ledger)return {version:2,ownerKey:await sign('mongrel-bgs-ledger-owner-v1','scope'),rows,tombstones};
    return {version:ACTIVITY_EVIDENCE_VERSION,rows,tombstones,
      calibrationEligible:false,tickConfirmed:false,scope:'reconciled-input-before-retention'};
  };
}

// Only the offline/rehearsal caller uses this. The production worker invokes
// reconcileActivityState as before and receives no projection or new writes.
export async function projectReconciledActivity({previous,events,excluded=[],metadata={},secret,owner}){
  const project=await projector(secret,owner);
  const result=await reconcileActivityBeforeRetention(previous,events,excluded,metadata,project);
  return result.projection;
}

// Rehearsal-only compact delta: first seed explicitly includes prior retained
// events; subsequent merges omit unchanged retained rows. Replayed old events
// outside the rolling history still reach the durable ledger for deduplication.
export async function projectActivityLedgerDelta({previous,events,excluded=[],metadata={},secret,owner,includeExisting=false}){
  const result=await reconcileActivityBeforeRetention(previous,events,excluded,metadata,await projector(secret,owner,{includeExisting}));
  return result;
}

// Same private owner scope without processing or exposing activity.
export async function activityLedgerOwnerKey({secret,owner}){
  return (await (await projector(secret,owner,{includeExisting:false}))([],[],[])).ownerKey;
}

// Verify an independent event address against the complete provider pair.
// Local faction roster matching is advisory (no durable faction ID here).
// No system-name-only fallback even when the name happens to be unique.
export function attributeProjectedActivity(projection,pair){
  validatePair(pair);
  if(pair.presence.source!==EVIDENCE_SOURCE||pair.boards.source!==EVIDENCE_SOURCE)throw new TypeError('unqualified-activity-crosswalk-source');
  const presence=new Map(pair.presence.systems.filter(r=>r?.present===true&&r.formerPresence===false&&r.ok===true&&r.stale===false&&r.source===EVIDENCE_SOURCE).map(r=>[norm(r.name),r]));
  if(projection?.version!==ACTIVITY_EVIDENCE_VERSION||!Array.isArray(projection.rows))throw new TypeError('invalid-activity-projection');
  const ids=new Map(),addresses=new Map(),names=new Map();
  for(const [key,board] of Object.entries(pair.boards.systems)){
    const id=validProviderId(board?.systemId)?board.systemId.toLowerCase():null;
    const addr=vaultBoardIdentity(board);
    const name=norm(board?.name);
    if(id)ids.set(id,(ids.get(id)||0)+1);
    if(name)names.set(name,(names.get(name)||0)+1);
    if(addr){const rows=addresses.get(addr)||[];rows.push({board,valid:norm(key)===name&&presence.has(name)});addresses.set(addr,rows);}
  }
  return projection.rows.map(row=>({eventKey:row.eventKey,time:row.time,evidence:row.evidence,type:row.type,
    components:row.components.map(c=>{
      if(c.status!=='reported')return {...c,attribution:'not-assigned'};
      const matches=addresses.get(c.systemAddress)||[];
      if(!matches.length)return {...c,attribution:'unassigned-address',providerSystemId:null};
      const b=matches[0].board;
      if(matches.length!==1||!matches[0].valid||ids.get(String(b.systemId).toLowerCase())!==1||names.get(norm(b.name))!==1||
        norm(b.name)==='mandalore'||b.lab===true||b.synthetic===true||norm(b.name)!==norm(c.system))
        return {...c,attribution:'disputed-identity',providerSystemId:null};
      const factions=b.factions.filter(f=>norm(f?.name)===norm(c.faction));
      if(factions.length!==1)return {...c,attribution:'unassigned-faction',providerSystemId:null};
      return {...c,attribution:'address-and-current-roster-match',providerSystemId:b.systemId.toLowerCase(),faction:factions[0].name};
    }),calibrationEligible:false}));
}
