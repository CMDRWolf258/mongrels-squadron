// Stage B1: input qualification for an isolated, not-yet-bound evidence store.
// No fetch, KV, member activity, policy, order, reward or Frontier tick authority.
import { validatePair, MAX_BYTES } from './bgs-snapshot-store.js';
export const EVIDENCE_VERSION=1;
export const EVIDENCE_SOURCE='EliteHub Vault / EDDN';
export const MAX_SYSTEMS=1024;
export const MAX_REPORT_AGE_MS=36*3600000; // comparison eligibility, not a game clock
export const MAX_CAPTURE_AGE_MS=6*3600000; // existing publisher's live window
export const MAX_BODY_BYTES=MAX_BYTES+4096;
const MONGREL='regiment of imperial mongrels';
const text=(v,max=140)=>typeof v==='string'&&v.trim()&&v.trim().length<=max&&!/[\u0000-\u001f\u007f]/.test(v)?v.trim():null;
const lower=v=>v.trim().toLowerCase().replace(/\s+/g,' ');
const sort=(a,b)=>a<b?-1:a>b?1:0;
const unique=a=>[...new Set(a)].sort(sort);
const uuid=v=>typeof v==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v)?v.toLowerCase():null;
export const validProviderId=v=>uuid(v)!==null;
function address(v){
  // Frontier SystemAddress is a uint64; require canonical decimal TEXT
  // from the authenticated adapter rather than potentially rounded JS Number.
  if(typeof v!=='string'||!/^[1-9][0-9]{0,19}$/.test(v))return null;
  return BigInt(v)<=18446744073709551615n?v:null;
}
export const validDigest=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);
const enc=new TextEncoder();
export async function digest(value){
  const buf=await crypto.subtle.digest('SHA-256',enc.encode(JSON.stringify(value)));
  return [...new Uint8Array(buf)].map(x=>x.toString(16).padStart(2,'0')).join('');
}
// Parse actual explicit timestamps, preserving microsecond precision. Naive
// provider values are opaque local-clock labels, never assumed UTC. RFC3339
// -00:00 also means the original offset is unknown. Reject calendar rollover.
export function evidenceClock(value){
  if(typeof value!=='string'||value.length>40)return null;
  const m=/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?(Z|[+-]\d{2}:\d{2})?$/.exec(value);
  if(!m)return null;
  const [y,mo,d,h,mi,s]=m.slice(1,7).map(Number), frac=(m[7]||'').padEnd(6,'0'),z=m[8];
  if(y<1970||y>9998||mo<1||mo>12||d<1||d>31||h>23||mi>59||s>59)return null;
  const wall=new Date(Date.UTC(y,mo-1,d,h,mi,s));
  if(wall.getUTCFullYear()!==y||wall.getUTCMonth()!==mo-1||wall.getUTCDate()!==d)return null;
  const suffix='.'+frac;
  if(!z||z==='-00:00')return {raw:value,key:'unknown:'+wall.toISOString().slice(0,19)+suffix,utc:null,ms:null};
  let offset=0;
  if(z!=='Z'){
    const hh=Number(z.slice(1,3)),mm=Number(z.slice(4));
    if(hh>14||mm>59||(hh===14&&mm!==0))return null;
    offset=(z[0]==='-'?-1:1)*(hh*60+mm)*60000;
  }
  const utc=new Date(wall.getTime()-offset).toISOString().slice(0,19)+suffix+'Z';
  return {raw:value,key:'utc:'+utc,utc,ms:Date.parse(utc)};
}
// Connection coverage is independent of observation and address qualification.
export function vaultBoardCoverage(board){
  const proof=board?.observationEvidence,n=board?.factions?.length;
  return proof?.contract==='vault-board-v1'&&proof.connectionComplete===true&&Number.isInteger(n)&&n>0&&n<=12&&
    board.factionCount===n&&proof.nodeCount===n&&proof.totalCount===n&&validProviderId(board.systemId)&&board.ok===true&&board.stale===false;
}
// Same-query producer contract: completeness and consistent system metadata
// are required, not simply the existence of two newly named fields.
export function vaultBoardObservation(board){
  const proof=board?.observationEvidence;
  const complete=vaultBoardCoverage(board)&&proof.status==='qualified';
  const clock=complete?evidenceClock(board.factionsObservedAt):null;
  const systemAddress=complete?address(board.systemAddress):null;
  return {complete,clock,systemAddress,qualified:complete&&!!clock?.utc&&!!systemAddress,
    reason:!complete?'provider-board-contract-unqualified':!clock?.utc?'provider-observation-clock-unqualified':!systemAddress?'frontier-address-unverified':null};
}
// The provider address is usable as an identity claim without a time claim
// only when the complete, same-query projection was explicitly verified.
// Do not accept an arbitrary top-level address in legacy/held boards.
export function vaultBoardIdentity(board){
  const strict=vaultBoardObservation(board);
  const proof=board?.identityEvidence,coverage=board?.observationEvidence;
  if(proof==null)return strict.systemAddress;
  const name=text(board?.name),provenName=text(proof?.name),addr=address(proof?.systemAddress);
  if(!vaultBoardCoverage(board)||proof?.contract!=='vault-board-identity-v1'||proof.status!=='verified'||
    coverage.status!=='held'||coverage.reason!=='observation-clock-unqualified'||board?.systemAddress!=null||board?.factionsObservedAt!=null||
    !name||!provenName||lower(name)!==lower(provenName)||uuid(proof.systemId)!==uuid(board.systemId)||proof.nodeCount!==board.factionCount)
    return null;
  return addr;
}
function sourceNames(list){
  if(!Array.isArray(list)||list.length>32)return null;
  const a=[];
  for(const v of list){
    const s=text(v,80);if(!s)return null;
    if(lower(s)!=='none')a.push(lower(s));
  }
  return unique(a);
}
function reject(name,systemId,reasons){return {name,systemId,report:null,baseReasons:unique(reasons)};}
function normalizeBoard(p,b,mode,clock,received,ambiguous){
  const name=text(p.name),systemId=uuid(b?.systemId),errors=[];
  if(!name||!systemId||!text(b?.name)||lower(b.name)!==lower(name)||ambiguous)errors.push('ambiguous-system-identity');
  if(name&&lower(name)==='mandalore'||p.lab===true||b?.lab===true||p.synthetic===true||b?.synthetic===true)errors.push('isolated-lab');
  if(p.present!==true||p.formerPresence!==false||p.ok!==true||p.stale!==false||b?.ok!==true||b?.stale!==false)errors.push('source-row-unqualified');
  if(p.source!==EVIDENCE_SOURCE)errors.push('unexpected-presence-source');
  const boardClock=evidenceClock(b?.updatedAt), factions=b?.factions;
  if(!boardClock)errors.push('invalid-board-clock');
  // The provider query is capped at 12 without a completeness cursor.
  if(!Array.isArray(factions)||!factions.length||factions.length>12||b.factionCount!==factions.length)errors.push('incomplete-board');
  if(errors.length)return reject(name,systemId,errors);
  const rows=[],names=new Set();
  for(const f of factions){
    const label=text(f?.name),key=label?lower(label):null,when=evidenceClock(f?.updatedAt);
    const active=sourceNames(f?.activeStates),pending=sourceNames(f?.pendingStates),recovering=sourceNames(f?.recoveringStates);
    const state=text(f?.state,400),stateSet=state?sourceNames(state.split(',').map(s=>s.trim())):null;
    if(!label||names.has(key)||!when||!active||!pending||!recovering||!stateSet||
      JSON.stringify(stateSet)!==JSON.stringify(active)||f?.source!==EVIDENCE_SOURCE||
      typeof f.influence!=='number'||!Number.isFinite(f.influence)||f.influence<0||f.influence>100){
      errors.push('invalid-or-duplicate-faction-row');continue;
    }
    names.add(key);
    rows.push({name:label,key,influence:f.influence,active,pending,recovering,clock:when});
  }
  if(!names.has(MONGREL))errors.push('mongrel-presence-unverified');
  if(Math.abs(rows.reduce((a,r)=>a+r.influence,0)-100)>0.15000001)errors.push('influence-total-not-normalized');
  if(errors.length)return reject(name,systemId,errors);
  rows.sort((a,b)=>sort(a.key,b.key));
  const held=[];
  const verified=vaultBoardObservation(b);
  const coverage=vaultBoardCoverage(b);
  if(factions.length===12&&!coverage)held.push('provider-board-limit-reached');
  if(!coverage)held.push('provider-connection-coverage-unverified');
  if(!verified.complete)held.push('provider-board-contract-unqualified');
  if(mode==='archive')held.push('archive-not-live');
  if(mode==='live'&&(received-clock.presence.ms>MAX_CAPTURE_AGE_MS))held.push('capture-outside-live-window');
  // Provider source audit (e01e74b): factionStates.updatedAt changes
  // only on materialized state changes; systems.factionsObservedAt is the
  // timestamp of the last applied full faction message. Their difference
  // is NOT evidence of mixed-age observations. Existing published feeds
  // lack that second clock. Keep revision clocks as archival provenance.
  const observation=verified.clock,systemAddress=vaultBoardIdentity(b);
  const clockBasis=observation?'vault-faction-observation':'legacy-materialized-revision';
  if(!observation)held.push('provider-observation-clock-unavailable');
  if(!systemAddress)held.push('frontier-address-unverified');
  if(observation&&!observation.utc)held.push('ambiguous-observation-clock');
  if(!observation&&(!boardClock.utc||rows.some(f=>!f.clock.utc)))held.push('ambiguous-revision-time');
  if(observation?.utc){
    if(observation.utc>clock.boards.utc)held.push('future-source-observation');
    if(received-observation.ms>MAX_REPORT_AGE_MS)held.push('old-source-observation');
  }
  // An applied observation is the provider's materialized board, not a
  // raw game snapshot: its anti-revert rules may suppress some revisions.
  // No tick, controller, asset, activity, or calibration claim follows.
  // Controller is a separate observation: not in the board identity/hash
  // and not filled with faction sourceUpdated. Never used for comparison.
  const controller={name:text(p.control),clock:evidenceClock(p.systemReportedAt)};
  return {name,systemId,baseReasons:unique(held),controller,
    report:{source:EVIDENCE_SOURCE,systemId,systemAddress,name,nameKey:lower(name),clockBasis,clock:observation||boardClock,revisionClock:boardClock,rows}};
}
function canonicalReport(r){
  return [EVIDENCE_VERSION,r.source,r.systemId,r.systemAddress,r.nameKey,r.clockBasis,r.clock.key,r.revisionClock.key,r.rows.map(f=>[f.key,f.influence,f.active,f.pending,f.recovering,f.clock.key])];
}
export class EvidenceInputError extends Error{}
export async function prepareEvidenceCapture({pair,mode,sourceRef=null},receivedAt=new Date().toISOString()){
  if(!['live','archive'].includes(mode)||mode==='archive'&&!/^[a-f0-9]{40}$/.test(sourceRef||'')||mode==='live'&&sourceRef!==null)
    throw new EvidenceInputError('invalid-capture-provenance');
  // Only consider the coherent published-pair contract, not standalone,
  // mixed or fallback queries repaired/inferred in the UI.
  try{validatePair(pair)}catch{throw new EvidenceInputError('invalid-published-pair')}
  const p=pair.presence,b=pair.boards,received=evidenceClock(receivedAt),presence=evidenceClock(p.generatedAt),boards=evidenceClock(b.generatedAt),paired=evidenceClock(b.sourcePresenceGeneratedAt);
  if(p.source!==EVIDENCE_SOURCE||b.source!==EVIDENCE_SOURCE||!received?.utc||!presence?.utc||!boards?.utc||
    !paired?.utc||presence.key!==paired.key||boards.utc<presence.utc||boards.utc>received.utc||presence.utc>received.utc||
    p.systems.length>MAX_SYSTEMS*2||p.requestedSystems>MAX_SYSTEMS||Object.keys(b.systems).length!==p.requestedSystems)
    throw new EvidenceInputError('invalid-capture-clock-source-or-size');
  const boardMap=new Map(),ids=new Map(),addresses=new Map(),nameCounts=new Map();
  for(const [name,row] of Object.entries(b.systems)){
    const key=lower(name),id=uuid(row?.systemId);
    nameCounts.set(key,(nameCounts.get(key)||0)+1);
    if(id)ids.set(id,(ids.get(id)||0)+1);
    const addr=vaultBoardIdentity(row);if(addr)addresses.set(addr,(addresses.get(addr)||0)+1);
    boardMap.set(key,row);
  }
  const rows=[];
  for(const r of p.systems.filter(r=>r?.present!==false&&r?.formerPresence!==true)){
    const name=typeof r?.name==='string'?lower(r.name):'',board=boardMap.get(name),id=uuid(board?.systemId);
    const addr=vaultBoardIdentity(board);
    rows.push(normalizeBoard(r,board,mode,{presence,boards},received.ms,nameCounts.get(name)!==1||ids.get(id)!==1||!!addr&&addresses.get(addr)!==1||board?.identityEvidence!=null&&!addr));
  }
  rows.sort((a,b)=>sort(lower(a.name||''),lower(b.name||''))||sort(a.systemId||'',b.systemId||''));
  await Promise.all(rows.map(async r=>{
    if(!r.report)return;
    r.report.reportId=await digest(canonicalReport(r.report));
    r.report.reportKey=await digest([EVIDENCE_VERSION,EVIDENCE_SOURCE,r.systemId,r.report.clockBasis,r.report.clock.key,
      r.report.clockBasis==='legacy-materialized-revision'?r.report.rows.map(f=>[f.key,f.clock.key]):null]);
  }));
  // Fingerprint only the versioned evidence projection, not a timestamp
  // generated by this receiver or incidental order of provider rows.
  const identity=[EVIDENCE_VERSION,mode,sourceRef,presence.key,boards.key,rows.map(r=>[
    r.name?lower(r.name):null,r.systemId,r.report?.reportId||null,r.report?null:r.baseReasons,
    r.controller?.name?lower(r.controller.name):null,r.controller?.clock?.key||null,
  ])];
  return {version:EVIDENCE_VERSION,captureId:await digest(identity),mode,sourceRef,receivedAt:received.utc,
    presenceGeneratedAt:presence.utc,boardsGeneratedAt:boards.utc,rows};
}
// Deliberately not a tick detector, rate model, or publication authorization.
// The store supplies admission/dispute flags checked again at read time.
export function compareEvidenceReports(a,b){
  const hold=reason=>({comparable:false,reason,tickConfirmed:false,calibrationEligible:false});
  if(!a?.comparisonEligible||!b?.comparisonEligible)return hold('held-or-disputed-observation');
  if(a.source!==b.source||a.systemId!==b.systemId||!a.systemAddress||a.systemAddress!==b.systemAddress||a.nameKey!==b.nameKey||a.clockBasis!=='vault-faction-observation'||b.clockBasis!=='vault-faction-observation')return hold('identity-or-source-change');
  if(!a.clock?.utc||!b.clock?.utc||a.clock.utc>=b.clock.utc)return hold('not-strictly-newer');
  if(!Number.isSafeInteger(a.admissionSequence)||!Number.isSafeInteger(b.admissionSequence)||a.admissionSequence>=b.admissionSequence)return hold('arrival-order-unqualified');
  if(b.clock.ms-a.clock.ms>48*3600000)return hold('observation-gap');
  if(a.rows.length!==b.rows.length||a.rows.some((f,i)=>f.key!==b.rows[i].key))return hold('faction-roster-changed');
  return {comparable:true,tickConfirmed:false,calibrationEligible:false,from:a.clock.utc,to:b.clock.utc,
    differences:b.rows.map((f,i)=>({faction:f.name,percentagePoints:Math.round((f.influence-a.rows[i].influence)*1e6)/1e6}))};
}
