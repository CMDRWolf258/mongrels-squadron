// Private, isolated reporting pilot. No production routing, timers, provisioning
// or authority to change ordinary activity rewards/orders.
import {evidenceClock,validDigest} from './bgs-evidence.js';
import {normalizeScoutActivityBatch,MAX_SCOUT_ACTIVITY_BATCH,systemAuthorized} from './scout-activity.js';
import {SOURCE_PHYSICAL_MAX_BYTES} from './bgs-evidence-source-bridge.js';
export const REPORTING_MAX_OWNERS=3; // lifetime reservations, not reusable seats
export const REPORTING_DIRECTORY_BYTES=1024*1024;
export const REPORTING_RESERVED_BYTES=REPORTING_MAX_OWNERS*SOURCE_PHYSICAL_MAX_BYTES+REPORTING_DIRECTORY_BYTES;
export const REPORTING_COORDINATOR='mongrel-bgs-reporting-rehearsal-v1';
const LEASE=60000,HOUR=3600000,DAY=86400000,HOUR_LIMIT=120,DAY_LIMIT=480;
const cap=x=>Math.min(Number.MAX_SAFE_INTEGER,x+1);
const fail=x=>{throw new TypeError('report-'+x)};
const text=(v,max)=>typeof v==='string'&&v.length>0&&v.length<=max&&v.trim()===v&&!/[\u0000-\u001f\u007f]/.test(v);
const norm=v=>typeof v==='string'?v.trim().toLowerCase().replace(/\s+/g,' '):'';
const safeAddress=v=>{
  if(typeof v==='number')return Number.isSafeInteger(v)&&v>0?String(v):null;
  // Existing Scout normalizer only preserves safe integer addresses. Do not
  // silently round a uint64 or turn an unknown system into a credited claim.
  return typeof v==='string'&&/^[1-9][0-9]{0,19}$/.test(v)&&BigInt(v)<=BigInt(Number.MAX_SAFE_INTEGER)?v:null;
};
const has=v=>v!==null&&v!==undefined&&v!=='';
function targetProof(row,auth){
  const byAddress=new Map(),byName=new Map();
  function add(system,address){
    if(!has(address))return;
    const a=safeAddress(address),n=norm(system);
    if(!a)fail('address-unqualified');
    if(!n)return;
    if(byAddress.has(a)&&byAddress.get(a)!==n||byName.has(n)&&byName.get(n)!==a)fail('identity-conflict');
    byAddress.set(a,n);byName.set(n,a);
  }
  add(row.system,row.systemAddress);
  if(row.event!=='MissionCompleted')return null;
  const origin=row.missionOrigin;
  if(origin)add(origin.originSystem,origin.originSystemAddress);
  if(row.knownSystems!==undefined&&!Array.isArray(row.knownSystems)||row.knownSystems?.length>8)fail('mission-target-limit');
  for(const known of row.knownSystems??[])add(known?.system??known?.name,known?.systemAddress??known?.address);
  if(!Array.isArray(row.factionEffects)||row.factionEffects.length>16)fail('mission-target-limit');
  const targets=[];
  for(const effect of row.factionEffects){
    const list=effect?.Influence??effect?.influence;
    if(!Array.isArray(list)||list.length>16)fail('mission-target-limit');
    const faction=norm(effect?.Faction??effect?.faction);
    for(const entry of list){
      const amount=(String(entry?.Influence??entry?.influence??'').match(/\+/g)||[]).length;
      if(!amount)continue;
      const address=safeAddress(entry?.SystemAddress??entry?.systemAddress),name=byAddress.get(address);
      if(!address||!name||!faction||!systemAuthorized(auth,name))fail('mission-target-unqualified');
      targets.push([address,name,faction,amount]);
    }
  }
  if(!targets.length||targets.length>128)fail('mission-target-unqualified');
  return targets.map(x=>JSON.stringify(x)).sort();
}
// Preserve legacy normalizer behavior for ordinary reconciliation, but only
// admit a candidate Scout wave where its raw clock and positive mission
// recipient identity survive normalization exactly. No fabricated raw proof.
export function qualifyScoutReport(body,auth,now){
  if(!body||body.kind!=='activity_batch'||!Array.isArray(body.events)||body.events.length>MAX_SCOUT_ACTIVITY_BATCH)fail('input-unqualified');
  const clocks=[],targets=[];
  for(const row of body.events){
    const clock=evidenceClock(row?.timestamp);
    // Legacy normalizer currently emits milliseconds. An explicit UTC clock
    // with non-zero sub-ms precision needs a lossless adapter; hold instead.
    if(!clock?.utc||clock.utc.slice(-4,-1)!=='000'||clock.ms>now+300000)fail('clock-unqualified');
    clocks.push(clock.utc);targets.push(targetProof(row,auth));
    for(const [field,limit] of [['factions',20],['resourcesRequired',96],['contributions',64]])
      if(row[field]!==undefined&&(!Array.isArray(row[field])||row[field].length>limit))fail('nested-limit');
  }
  const normalized=normalizeScoutActivityBatch(body,auth,{now});
  if(!normalized||normalized.rejected!==0||normalized.events.length+normalized.excluded.length!==body.events.length)fail('normalization-held');
  // Compare clock and exact target tuple of each one-row normalization. This
  // avoids relying on the order of separate accepted/excluded collections.
  for(let i=0;i<body.events.length;i++){
    const one=normalizeScoutActivityBatch({kind:'activity_batch',events:[body.events[i]]},auth,{now});
    const event=one?.events[0]??one?.excluded[0];
    if(!event||evidenceClock(event.timestamp)?.utc!==clocks[i])fail('clock-normalization-loss');
    if(targets[i]){
      const actual=event.effects.filter(x=>x.infUnits>0).map(x=>JSON.stringify([safeAddress(x.systemAddress),norm(x.system),norm(x.faction),x.infUnits])).sort();
      if(JSON.stringify(actual)!==JSON.stringify(targets[i]))fail('mission-target-normalization-loss');
    }
  }
  clocks.sort();
  return {normalized,summary:{received:body.events.length,normalized:normalized.events.length,excluded:normalized.excluded.length,
    firstEventAt:clocks[0]??null,lastEventAt:clocks.at(-1)??null,clientCoverage:'no-durable-client-cursor',coverageComplete:false}};
}
const init=()=>({attempt:0,inFlight:null,ingest:{hour:-1,hourCount:0,day:-1,dayCount:0},drain:{hour:-1,hourCount:0,day:-1,dayCount:0},
  lastContactAt:null,lastConfirmedAt:null,lastEventAt:null,lastDrainAt:null,lastDeliveryAt:null,lastLedgerSequence:null,lastFailure:null,gapUnresolved:false,
  confirmedReportReceipts:0,confirmedNormalizedRows:0,confirmedExclusions:0,holds:0,deliveryReceipts:0});
const one=(sql,q,...a)=>sql.exec(q,...a).toArray()[0]??null;
const all=(sql,q,...a)=>sql.exec(q,...a).toArray();
const timestamp=n=>new Date(n).toISOString();
function gap(s,reason,now){s.lastFailure={reason,at:timestamp(now)};s.gapUnresolved=true;s.holds=cap(s.holds);}
export class BgsReportingDirectory{
  constructor(storage,{now=Date.now}={}){
    this.storage=storage;this.sql=storage.sql;this.now=now;
    storage.transactionSync(()=>{this.sql.exec('CREATE TABLE IF NOT EXISTS reporting_owner (owner_key TEXT PRIMARY KEY, owner_id TEXT NOT NULL UNIQUE, token_id TEXT NOT NULL UNIQUE, slot INTEGER NOT NULL UNIQUE, seed_hash TEXT NOT NULL, phase TEXT NOT NULL, status_json TEXT NOT NULL) WITHOUT ROWID');this.capacity();});
  }
  capacity(){const n=this.sql.databaseSize;if(!Number.isSafeInteger(n)||n>=REPORTING_DIRECTORY_BYTES)fail('directory-capacity-held');}
  row(key){return one(this.sql,'SELECT * FROM reporting_owner WHERE owner_key=?',key);}
  write(row,s){const raw=JSON.stringify(s);if(raw!==row.status_json)this.sql.exec('UPDATE reporting_owner SET status_json=? WHERE owner_key=?',raw,row.owner_key);this.capacity();}
  reserve({ownerKey,ownerId,tokenId,seedHash}){
    if(!validDigest(ownerKey)||!validDigest(seedHash)||!text(ownerId,120)||!text(tokenId,80))fail('enrollment-invalid');
    return this.storage.transactionSync(()=>{
      const prior=this.row(ownerKey);
      if(prior){
        if(prior.owner_id!==ownerId||prior.token_id!==tokenId||prior.seed_hash!==seedHash)fail('enrollment-conflict');
        return {phase:prior.phase,slot:prior.slot,unchanged:true};
      }
      if(one(this.sql,'SELECT 1 FROM reporting_owner WHERE owner_id=? OR token_id=?',ownerId,tokenId))fail('enrollment-conflict');
      const slot=one(this.sql,'SELECT count(*) n FROM reporting_owner').n+1;if(slot>REPORTING_MAX_OWNERS)fail('enrollment-capacity-held');
      this.sql.exec('INSERT INTO reporting_owner VALUES(?,?,?,?,?,?,?)',ownerKey,ownerId,tokenId,slot,seedHash,'reserved',JSON.stringify(init()));this.capacity();
      return {phase:'reserved',slot,unchanged:false};
    });
  }
  seedHold(key,reason){
    return this.storage.transactionSync(()=>{const row=this.row(key);if(row?.phase==='reserved'){const s=JSON.parse(row.status_json);gap(s,reason,this.now());this.write(row,s);}});
  }
  activate(key){
    return this.storage.transactionSync(()=>{
      const r=this.row(key);if(!r)fail('not-enrolled');
      if(r.phase==='reserved'){this.sql.exec('UPDATE reporting_owner SET phase=? WHERE owner_key=?','active',key);this.capacity();}
      return this.row(key).phase;
    });
  }
  phase(key,phase){
    if(!validDigest(key)||!['active','paused'].includes(phase))fail('phase-invalid');
    return this.storage.transactionSync(()=>{
      const row=this.row(key);if(!row||row.phase==='reserved')fail('not-enrolled');
      const s=JSON.parse(row.status_json),now=this.now();
      if(s.inFlight&&s.inFlight.until>now)fail('busy');
      if(s.inFlight){gap(s,'interrupted-attempt',now);s.inFlight=null;}
      if(row.phase!==phase){if(phase==='paused')gap(s,'operator-paused',now);this.sql.exec('UPDATE reporting_owner SET phase=? WHERE owner_key=?',phase,key);}
      this.write(row,s);return phase;
    });
  }
  // Claim BEFORE any source operation. Durable bounded counters survive restart.
  // No claim can be allocated to an unregistered/paused owner or mismatched token.
  claim(key,kind,auth=null){
    if(!validDigest(key)||!['ingest','drain'].includes(kind))fail('claim-invalid');
    return this.storage.transactionSync(()=>{
      const row=this.row(key);if(!row||row.phase!=='active'||(kind==='ingest'&&(!auth||auth.ownerId!==row.owner_id||auth.id!==row.token_id)))fail('not-enrolled-or-paused');
      const s=JSON.parse(row.status_json),now=this.now();
      if(!Number.isSafeInteger(now)||now<DAY)fail('receiver-clock-invalid');
      if(s.inFlight&&s.inFlight.until>now){if(kind==='ingest'&&s.lastFailure?.reason!=='busy') {gap(s,'busy',now);this.write(row,s);}return {allowed:false,reason:'busy',retryAfterSeconds:Math.max(1,Math.ceil((s.inFlight.until-now)/1000))};}
      if(s.inFlight){gap(s,'interrupted-attempt',now);s.inFlight=null;}
      const q=s[kind],hour=Math.floor(now/HOUR),day=Math.floor(now/DAY);
      // Wall-clock regression cannot reset quotas or shorten an active lease.
      if(hour<q.hour||day<q.day)fail('receiver-clock-regression');
      if(hour!==q.hour){q.hour=hour;q.hourCount=0;}
      if(day!==q.day){q.day=day;q.dayCount=0;}
      if(q.hourCount>=HOUR_LIMIT||q.dayCount>=DAY_LIMIT){
        const retry=q.dayCount>=DAY_LIMIT?(day+1)*DAY:(hour+1)*HOUR;
        if(s.lastFailure?.reason!=='operation-budget-held')gap(s,'operation-budget-held',now);
        this.write(row,s);return {allowed:false,reason:'operation-budget-held',retryAfterSeconds:Math.max(1,Math.ceil((retry-now)/1000))};
      }
      q.hourCount++;q.dayCount++;
      if(s.attempt>=Number.MAX_SAFE_INTEGER)fail('attempt-limit');
      const attempt=++s.attempt;s.inFlight={attempt,kind,until:now+LEASE};
      if(kind==='ingest')s.lastContactAt=timestamp(now);
      this.write(row,s);return {allowed:true,attempt,ownerId:row.owner_id,slot:row.slot};
    });
  }
  finish(key,attempt,result){
    return this.storage.transactionSync(()=>{
      const row=this.row(key);if(!row)fail('not-enrolled');
      const s=JSON.parse(row.status_json),now=this.now();
      if(s.inFlight?.attempt!==attempt)return false; // superseded lease; no false ack
      const {kind}=s.inFlight;s.inFlight=null;
      if(result.ok!==true){gap(s,result.reason,now);}
      else if(kind==='ingest'){
        const p=result.summary;
        if(!p||![p.received,p.normalized,p.excluded].every(n=>Number.isInteger(n)&&n>=0&&n<=MAX_SCOUT_ACTIVITY_BATCH)||p.received!==p.normalized+p.excluded)fail('receipt-invalid');
        s.confirmedReportReceipts=cap(s.confirmedReportReceipts);s.confirmedNormalizedRows=Math.min(Number.MAX_SAFE_INTEGER,s.confirmedNormalizedRows+p.normalized);
        s.confirmedExclusions=Math.min(Number.MAX_SAFE_INTEGER,s.confirmedExclusions+p.excluded);
        s.lastConfirmedAt=timestamp(now);if(p.lastEventAt&&(!s.lastEventAt||p.lastEventAt>s.lastEventAt))s.lastEventAt=p.lastEventAt;
      }else{
        s.lastDrainAt=timestamp(now);
        if(result.delivered){
          if(!Number.isSafeInteger(result.sequence)||result.sequence<1)fail('delivery-receipt-invalid');
          s.deliveryReceipts=cap(s.deliveryReceipts);s.lastDeliveryAt=timestamp(now);s.lastLedgerSequence=Math.max(s.lastLedgerSequence??0,result.sequence);
        }
        if(result.heldClockOrAge>0||result.disputed>0)gap(s,'ledger-evidence-held',now);
      }
      this.write(row,s);return true;
    });
  }
  status(){
    const owners=all(this.sql,'SELECT owner_key,slot,phase,status_json FROM reporting_owner ORDER BY owner_key').map(r=>{
      const s=JSON.parse(r.status_json);
      const expired=!!s.inFlight&&s.inFlight.until<=this.now();
      return {ownerKey:r.owner_key,slot:r.slot,phase:r.phase,...s,gapUnresolved:s.gapUnresolved||expired,interruptedAttempt:expired,coverageComplete:false,clientCoverage:'no-durable-client-cursor'};
    });
    return {owners,allocatedSlots:owners.length,maxSlots:REPORTING_MAX_OWNERS,sourceBudgetBytes:SOURCE_PHYSICAL_MAX_BYTES,
      reservedDatabaseBytes:owners.length*SOURCE_PHYSICAL_MAX_BYTES+REPORTING_DIRECTORY_BYTES,maximumReservedDatabaseBytes:REPORTING_RESERVED_BYTES,
      directoryDatabaseBytes:this.sql.databaseSize,maximumOperationsPerOwner:{ingestPerHour:HOUR_LIMIT,drainPerHour:HOUR_LIMIT,ingestPerDay:DAY_LIMIT,drainPerDay:DAY_LIMIT},
      calibrationEligible:false,tickConfirmed:false,productionAuthorized:false};
  }
}
